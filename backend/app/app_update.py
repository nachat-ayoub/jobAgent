"""Authenticated, consent-based updates for the installed local user service."""
import os
from pathlib import Path
import json
import subprocess
from threading import Lock
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.models import Run
from app.version import VERSION
from app.workspace import read_private
from app import update_worker as updater

router = APIRouter(prefix="/api/profile/settings/app-update", tags=["Settings"])
ROOT = Path(__file__).resolve().parents[2]


class Install(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    confirm: StrictBool


class AppUpdate:
    def __init__(self, workspace, production, root=ROOT):
        self.root, self.workspace, self.production = root, workspace, production
        self.lock = Lock()
        self.checked = None
        self.summary_checked = None

    def last(self):
        try:
            value = json.loads(read_private(self.workspace/updater.STATE, 8192))
            if isinstance(value, dict):
                return value
        except (OSError, ValueError):
            pass
        return None

    def active(self):
        last = self.last()
        if last and last.get("state") == "running":
            if isinstance(last.get("updated"), int) and time.time() - last.get("updated", 0) < 12:
                return True
            try:
                result = updater.command([updater.SYSTEMCTL, "--user", "is-active", "--quiet", updater.UNIT],
                    root=self.root, env=updater.local_env(), timeout=3)
                return result.returncode == 0
            except (OSError, subprocess.SubprocessError):
                return False
        return False

    def inspect(self):
        if not self.production:
            raise updater.UpdateError("The app updater requires the installed production user service.")
        if any(character in str(self.root)+str(self.workspace) for character in ("%", "$", "\n", "\r")):
            raise updater.UpdateError("This checkout path requires a terminal update.")
        env = updater.local_env()
        result = updater.command([updater.SYSTEMCTL, "--user", "show", updater.SERVICE, "-p", "MainPID", "--value"],
            root=self.root, env=env, timeout=4)
        if result.returncode or result.stdout.strip() != str(os.getpid()):
            raise updater.UpdateError("JobAgent is not running as its installed systemd user service.")
        current, remote = updater.inspect(self.root, env)
        updater.prerequisites(self.root, env)
        return current, remote, env

    def status(self, check=False):
        last = self.last()
        active = self.active()
        if last and last.get("state") == "running" and not active:
            last = last | {"state":"failed","message":"Updater stopped before confirming completion. Check the recovery command."}
        result = {"version":VERSION,"available":False,"running":active,"last":last,"current":None,"latest":None,"latest_version":None,"reason":None}
        if active:
            return result
        try:
            current, remote, env = self.inspect()
            result.update(available=True,current=current)
            if check:
                self.checked = None
                try:
                    latest = updater.latest(self.root, env, remote)
                except (updater.UpdateError, OSError, subprocess.SubprocessError):
                    raise updater.UpdateError("Could not check GitHub main. Check your connection and try again.") from None
                latest_version = VERSION if latest == current else updater.release_version(remote, latest)
                self.checked = (current, remote, latest, time.monotonic(), latest_version)
            if self.checked and self.checked[:2] == (current, remote) and time.monotonic()-self.checked[3]<600:
                result["latest"] = self.checked[2]
                result["latest_version"] = self.checked[4]
        except (updater.UpdateError, OSError, subprocess.SubprocessError) as error:
            result["reason"] = str(error) if isinstance(error, updater.UpdateError) else "Could not verify app update availability."
        return result

    def check(self, automatic=False):
        # One bounded background check across all dashboard tabs. Manual checks
        # always revalidate checkout and remote before offering an installation.
        with self.lock:
            if self.active():
                return self.status()
            now = time.monotonic()
            if automatic and self.summary_checked and now - self.summary_checked[0] < 600:
                return self.summary_checked[1]
            result = self.status(check=True)
            self.summary_checked = (time.monotonic(), result)
            return result

    def install(self, revision):
        with self.lock:
            if self.active():
                raise HTTPException(409,"A JobAgent update is already running.")
            try:
                current, remote, env = self.inspect()
                if not self.checked or self.checked[:3] != (current,remote,revision) or time.monotonic()-self.checked[3]>=600 or current==revision:
                    raise HTTPException(409,"Check for updates again and confirm the currently offered revision.")
                updater.write_state(self.workspace, state="running", stage="queued", message="Update accepted.",
                                    base=current,target=revision,backup=None)
                result = updater.command([updater.SYSTEMD_RUN, "--user", "--quiet", "--collect",
                    "--unit="+updater.UNIT, "--property=Type=exec", "--property=RuntimeMaxSec=2400",
                    "--working-directory="+str(self.root), "--setenv=PATH="+env["PATH"],
                    "--setenv=JOBAGENT_DATA_DIR="+str(self.workspace),
                    updater.PYTHON, "-I", str(Path(updater.__file__).resolve()),
                    str(self.root),str(self.workspace),current,revision,remote],
                    root=self.root,env=env,timeout=10)
                if result.returncode:
                    updater.write_state(self.workspace,state="failed",stage="queued",message="Could not launch the detached updater.",base=current,target=revision,backup=None)
                    raise HTTPException(503,"Could not launch the user-service updater.")
                return {"running":True,"target":revision}
            except (updater.UpdateError, OSError, subprocess.SubprocessError) as error:
                raise HTTPException(503,str(error) if isinstance(error,updater.UpdateError) else "Could not start the update. Refresh status before trying again.") from None


@router.get("")
def status(request: Request):
    return request.app.state.app_update.status()


@router.get("/summary")
def summary(request: Request):
    return request.app.state.app_update.check(automatic=True)


@router.post("/check")
def check(request: Request):
    return request.app.state.app_update.check()


@router.post("/install",status_code=202)
def install(request: Request, body: Install):
    if not body.confirm:
        raise HTTPException(422,"Confirm the update and temporary service interruption.")
    state = request.app.state
    if ((state.discovery.task and not state.discovery.task.done()) or state.cv_lock.locked()
            or state.suggestion_lock.locked() or state.document_lock.locked() or state.import_lock.locked()
            or state.codex_setup.running or (state.ollama_setup.task and not state.ollama_setup.task.done())):
        raise HTTPException(409,"Finish the active search, model setup or document operation first.")
    with Session(state.engine) as db:
        if db.scalar(select(Run.id).where(Run.status.in_(["queued","running"])).limit(1)):
            raise HTTPException(409,"Finish the active agent workflow first.")
    return state.app_update.install(body.revision)
