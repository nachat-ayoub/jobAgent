"""Write-only credential configuration for the unlocked local dashboard.

Saving or removing a key never performs a provider request or changes quota
accounting. Existing CLI-installed files remain the single source of truth.
"""
import json
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.orm import Session

from app.discovery import jooble, tavily
from app.discord_bot.transport import TOKEN
from app.discord_bot.models import DiscordSettings
from app.workspace import private, read_private

router = APIRouter(prefix="/api/profile/integration-keys", tags=["Integrations"])
FORMATS = {"tavily": tavily.KEY_FORMAT, "jooble": jooble.KEY_FORMAT, "discord": TOKEN}


def destination(request, service):
    root = Path(request.app.state.engine.url.database).parent
    if service not in FORMATS:
        raise HTTPException(404, "Unknown integration.")
    return root / {"tavily": tavily.KEY_FILE, "jooble": jooble.KEY_FILE, "discord": "discord/token"}[service]


def metadata(path, service):
    if not os.path.lexists(path.parent):
        return {"present": False, "configured": False, "unsafe": False}
    try:
        private(path.parent, directory=True)
        if not os.path.lexists(path):
            return {"present": False, "configured": False, "unsafe": False}
        private(path)
        key = read_private(path, 300).strip()
        return {"present": True, "configured": bool(FORMATS[service].fullmatch(key)), "unsafe": False}
    except (OSError, RuntimeError, ValueError):
        return {"present": True, "configured": False, "unsafe": True}


@router.get("/{service}")
def status(service: str, request: Request):
    return metadata(destination(request, service), service)


async def payload(request):
    # Do not use FastAPI's normal validation error response: it can echo input.
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
        raise HTTPException(415, "Use a JSON credential request.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 2048:
            raise HTTPException(413, "Credential request too large.")
        raw.extend(chunk)
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError
        return data
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(422, "Invalid credential request.") from None


def change(path, service, data):
    current = metadata(path, service)
    if current["unsafe"]:
        raise HTTPException(409, "Check the private credential file and directory ownership and permissions first.")
    if data == {"action": "remove", "confirm": True} and data.get("confirm") is True:
        path.unlink(missing_ok=True)
    else:
        if (set(data) != {"action", "key", "confirm", "replace"} or data.get("action") != "save"
                or data.get("confirm") is not True or type(data.get("replace")) is not bool
                or not isinstance(data.get("key"), str)):
            raise HTTPException(422, "Confirm the credential setup and enter a valid key.")
        key = data["key"].strip()
        if not FORMATS[service].fullmatch(key):
            raise HTTPException(422, "Credential format is invalid. Check the key from your provider.")
        if current["present"] != data["replace"]:
            raise HTTPException(409, "Credential status changed. Refresh before saving or replacing it.")
        path.parent.mkdir(mode=0o700, parents=False, exist_ok=True)
        private(path.parent, directory=True)
        tavily.atomic_private(path, key + "\n")
    return metadata(path, service)


@router.post("/{service}")
async def configure(service: str, request: Request):
    path = destination(request, service)
    data = await payload(request)
    state = request.app.state
    try:
        if service == "discord":
            worker = state.discord
            async with worker.lock:
                with Session(worker.engine) as db:
                    row = db.get(DiscordSettings, 1)
                    if row and row.enabled:
                        raise HTTPException(409, "Disable the Discord bot and save its settings before changing the token.")
                await worker.stop_gateway()
                result = change(path, service, data)
                worker.error = None
                worker.connected = False
                worker.checked_owner = None
                worker.wake.set()
                return result
        runner = state.discovery
        if runner.transport_lock.locked() or (runner.task and not runner.task.done()):
            raise HTTPException(409, "Finish the active discovery search or connection test first.")
        async with runner.transport_lock:
            return change(path, service, data)
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(503, "Could not safely update private credential storage.") from None
