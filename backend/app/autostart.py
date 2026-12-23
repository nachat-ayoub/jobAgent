"""Owner-controlled login startup for the installed systemd user unit."""

import shutil
import subprocess
from threading import Lock
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool

UNIT = "jobagent.service"
TIMEOUT = 4
Command = Literal["is-enabled", "enable", "disable"]


class StartupStatus(BaseModel):
    available: bool
    enabled: bool | None = None
    message: str | None = None


class StartupChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


class Autostart:
    """Manage only persistent enablement, never service execution or lingering."""

    def __init__(self, production: bool):
        self.production = production
        self.lock = Lock()

    def _systemctl(self, command: Command) -> subprocess.CompletedProcess[str]:
        binary = shutil.which("systemctl", path="/usr/bin:/bin")
        if not binary:
            raise FileNotFoundError("systemctl")
        return subprocess.run(
            [binary, "--user", "--no-pager", "--no-ask-password", command, UNIT],
            timeout=TIMEOUT, check=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )

    def _status(self) -> StartupStatus:
        if not self.production:
            return StartupStatus(available=False, message="Startup settings require the installed production service.")
        try:
            result = self._systemctl("is-enabled")
        except FileNotFoundError:
            return StartupStatus(available=False, message="systemd is not installed or accessible.")
        except (OSError, subprocess.SubprocessError):
            return StartupStatus(available=False, message="Cannot read the systemd user service. Try again from a logged-in Linux session.")
        state = result.stdout.strip()
        if state == "enabled" and result.returncode == 0:
            return StartupStatus(available=True, enabled=True)
        if state == "disabled" and result.returncode == 1:
            return StartupStatus(available=True, enabled=False)
        if state == "not-found":
            return StartupStatus(available=False, message="JobAgent's user service is not installed. Run ./jobagent setup from your terminal.")
        return StartupStatus(
            available=False,
            message="JobAgent's systemd user service is unavailable or has a nonstandard startup state. Check ./jobagent status in your terminal.",
        )

    def status(self) -> StartupStatus:
        with self.lock:
            return self._status()

    def change(self, enabled: bool) -> StartupStatus:
        with self.lock:
            prior = self._status()
            if not prior.available:
                raise HTTPException(503, prior.message)
            if prior.enabled == enabled:
                return prior
            try:
                changed = self._systemctl("enable" if enabled else "disable")
            except (OSError, subprocess.SubprocessError):
                raise HTTPException(503, "Could not verify the startup change. Refresh its status before trying again.") from None
            if changed.returncode != 0:
                raise HTTPException(503, "systemd could not change startup. Check ./jobagent status and refresh the setting.")
            current = self._status()
            if not current.available or current.enabled != enabled:
                raise HTTPException(503, "Could not verify the startup change. Refresh its status before trying again.")
            return current


router = APIRouter(prefix="/api/profile/settings", tags=["Settings"])


@router.get("/autostart")
def status(request: Request) -> StartupStatus:
    return request.app.state.autostart.status()


@router.post("/autostart")
def change(request: Request, body: StartupChange) -> StartupStatus:
    return request.app.state.autostart.change(body.enabled)
