"""Explicit, bounded local model setup: no inference, shell or remote API."""

import asyncio
import json
from pathlib import Path
import re
import shutil
import time
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.matching.provider import LocalModel, Unavailable

PULL_LIMIT_SECONDS = 7200
MAX_LINE = 16384
MAX_STREAM = 16 * 1024 * 1024
BASE = "http://127.0.0.1:11434"


class ModelChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: LocalModel


class PullProgress(BaseModel):
    model: LocalModel
    state: Literal["downloading", "complete", "cancelled", "failed"]
    phase: str
    completed: int | None = None
    total: int | None = None
    known_completed: int | None = None
    known_total: int | None = None
    elapsed_seconds: int = 0
    eta_seconds: int | None = None


class Transfer:
    """Deduplicate reported layer sizes by digest and estimate measured transfer rate."""

    def __init__(self):
        self.started = time.monotonic()
        self.layers: dict[str, tuple[int, int]] = {}
        self.sample_start: float | None = None
        self.sample_bytes = 0
        self.advances = 0

    def record(self, digest, completed: int, total: int):
        if not isinstance(digest, str) or not re.fullmatch(r"sha256:[a-fA-F0-9]{64}", digest):
            return
        if digest not in self.layers and len(self.layers) >= 128:
            raise Unavailable
        previous = self.layers.get(digest)
        self.layers[digest] = (completed, total)
        if previous is None or previous[1] != total or completed < previous[0]:
            return
        if completed > previous[0]:
            now = time.monotonic()
            if self.sample_start is None:
                # The first update establishes a baseline; cached initial bytes are not a rate.
                self.sample_start = now
            else:
                self.sample_bytes += completed - previous[0]
                self.advances += 1

    def counts(self):
        elapsed = max(0, int(time.monotonic() - self.started))
        if not self.layers:
            return dict(elapsed_seconds=elapsed)
        completed = sum(layer[0] for layer in self.layers.values())
        total = sum(layer[1] for layer in self.layers.values())
        rate_time = time.monotonic() - self.sample_start if self.sample_start is not None else 0
        eta = None
        if self.advances >= 2 and rate_time >= 3 and self.sample_bytes:
            eta = int(max(0, total - completed) * rate_time / self.sample_bytes)
        return dict(known_completed=completed, known_total=total, elapsed_seconds=elapsed, eta_seconds=eta)


class OllamaSetup:
    def __init__(self, state):
        self.state = state
        self.task: asyncio.Task | None = None
        self.progress: PullProgress | None = None
        self.transfer: Transfer | None = None

    async def installed(self) -> list[str]:
        # Reuse the inference adapter's bounded, non-redirected local tags request.
        async with asyncio.timeout(4):
            data = await self.state.ollama.request("/api/tags")
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise Unavailable
        models = []
        for row in data["models"]:
            if not isinstance(row, dict):
                continue
            name = row.get("name")
            if (isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9_.:-]{1,80}", name)
                    and "cloud" not in name.lower() and not row.get("remote_model") and not row.get("remote_host")):
                models.append(name)
        return sorted(set(models))

    async def status(self):
        try:
            models = await self.installed()
            reachable = True
        except (Unavailable, OSError, ValueError, TimeoutError):
            models, reachable = [], False
        progress = self.progress
        if progress and progress.state == "downloading" and self.transfer:
            progress = progress.model_copy(update=self.transfer.counts())
        return dict(
            binary_found=bool(shutil.which("ollama")), reachable=reachable, installed=models[:100],
            supported={name: name in models for name in ("qwen3:0.6b", "qwen3:1.7b")},
            configured_model=self.state.ollama.model, provider=self.state.cv_preference.provider,
            busy=self.state.cv_lock.locked(), pull=progress,
        )

    async def acquire(self):
        if self.state.cv_lock.locked():
            raise HTTPException(409, "Wait for the current CV selection or model download to finish.")
        await self.state.cv_lock.acquire()

    async def require_installed(self):
        try:
            return await self.installed()
        except (Unavailable, OSError, ValueError, TimeoutError):
            raise HTTPException(503, "Ollama is not reachable at 127.0.0.1:11434. Start it and refresh status.") from None

    async def start(self, model: LocalModel):
        await self.acquire()
        try:
            if model in await self.require_installed():
                raise HTTPException(409, "This model is already installed. Select it instead.")
            self.transfer = Transfer()
            self.progress = PullProgress(model=model, state="downloading", phase="Preparing model download")
            self.task = asyncio.create_task(self.pull(model))
            # The callback releases on success, failure, or cancellation before the task starts.
            self.task.add_done_callback(lambda _: self.state.cv_lock.release())
            return self.progress
        except BaseException:
            self.state.cv_lock.release()
            raise

    async def pull(self, model: LocalModel):
        try:
            async with asyncio.timeout(PULL_LIMIT_SECONDS):
                async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                              timeout=httpx.Timeout(60, connect=4)) as client:
                    async with client.stream("POST", BASE + "/api/pull",
                                             json={"model": model, "stream": True, "insecure": False}) as response:
                        response.raise_for_status()
                        buffer = bytearray()
                        received = 0
                        success = False
                        async for chunk in response.aiter_bytes():
                            received += len(chunk)
                            if received > MAX_STREAM:
                                raise Unavailable
                            buffer.extend(chunk)
                            while b"\n" in buffer:
                                line, _, remainder = buffer.partition(b"\n")
                                buffer = bytearray(remainder)
                                success = self.progress_line(model, line) or success
                            if len(buffer) > MAX_LINE:
                                raise Unavailable
                        if buffer:
                            success = self.progress_line(model, buffer) or success
                        if not success:
                            raise Unavailable
                if model not in await self.installed():
                    raise Unavailable
            self.progress = PullProgress(model=model, state="complete", phase="Model installed. Select it to use for CV generation.",
                                         elapsed_seconds=self.transfer.counts()["elapsed_seconds"])
        except asyncio.CancelledError:
            self.progress = PullProgress(model=model, state="cancelled",
                                         phase="Download request cancelled. Ollama may retain partial data.")
            raise
        except (Unavailable, OSError, ValueError, TimeoutError, httpx.HTTPError):
            self.progress = PullProgress(model=model, state="failed",
                                         phase="Download did not finish or could not be verified. Check Ollama, disk space and connectivity.")

    def progress_line(self, model: LocalModel, line: bytes) -> bool:
        if len(line) > MAX_LINE:
            raise Unavailable
        if not line.strip():
            return False
        row = json.loads(line)
        if not isinstance(row, dict) or row.get("error"):
            raise Unavailable
        status = row.get("status")
        if not isinstance(status, str):
            raise Unavailable
        if status == "success":
            return True
        done, total = row.get("completed"), row.get("total")
        if (type(done) is int and type(total) is int and 0 <= done <= total <= 2**44 and total > 0):
            if self.transfer:
                self.transfer.record(row.get("digest"), done, total)
            self.progress = PullProgress(model=model, state="downloading", phase="Downloading model layer", completed=done, total=total)
        else:
            phase = "Verifying model files" if "verif" in status.lower() or "writing" in status.lower() else "Preparing model files"
            self.progress = PullProgress(model=model, state="downloading", phase=phase)
        return False

    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            if self.progress and self.progress.state == "downloading":
                self.progress = PullProgress(model=self.progress.model, state="cancelled",
                                             phase="Download request cancelled. Ollama may retain partial data.")

    async def select(self, model: LocalModel):
        await self.acquire()
        try:
            if model not in await self.require_installed():
                raise HTTPException(409, "Install this local model before selecting it.")
            preference = self.state.cv_preference.model_copy(update={"provider": "ollama", "ollama_model": model})
            try:
                preference.save(Path(self.state.engine.url.database).parent)
            except OSError:
                raise HTTPException(503, "Could not save the CV provider preference.") from None
            self.state.cv_preference = preference
            self.state.ollama.model = model
            return preference
        finally:
            self.state.cv_lock.release()


router = APIRouter(prefix="/api/profile/settings/ollama", tags=["Ollama setup"])


@router.get("")
async def status(request: Request):
    return await request.app.state.ollama_setup.status()


@router.post("/pull", status_code=202)
async def pull(request: Request, body: ModelChoice):
    return await request.app.state.ollama_setup.start(body.model)


@router.post("/cancel")
async def cancel(request: Request):
    setup = request.app.state.ollama_setup
    await setup.stop()
    return setup.progress


@router.post("/select")
async def select(request: Request, body: ModelChoice):
    return await request.app.state.ollama_setup.select(body.model)
