"""Exercise authentication, production gating and the exact systemctl allowlist."""
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import autostart
from app.main import create_app
from test_profile import authorize, directory, local

PATH = "/api/profile/settings/autostart"


@pytest.fixture
def service(monkeypatch):
    state = {"enabled": False, "commands": [], "status": None, "failure": None}

    def run(args, **kwargs):
        assert args[:4] == ["/usr/bin/systemctl", "--user", "--no-pager", "--no-ask-password"]
        assert args[-1] == "jobagent.service" and len(args) == 6
        assert args[4] in {"is-enabled", "enable", "disable"}
        assert kwargs == dict(timeout=4, check=False, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        command = args[4]
        state["commands"].append(command)
        if state["failure"] == command:
            raise subprocess.TimeoutExpired(args, 4)
        if command == "is-enabled":
            if state["status"] is not None:
                return SimpleNamespace(returncode=1, stdout=state["status"])
            enabled = state["enabled"]
            return SimpleNamespace(returncode=0 if enabled else 1, stdout="enabled\n" if enabled else "disabled\n")
        state["enabled"] = command == "enable"
        return SimpleNamespace(returncode=0, stdout="")

    monkeypatch.setattr(autostart, "subprocess", SimpleNamespace(
        run=run, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE, SubprocessError=subprocess.SubprocessError,
    ))
    monkeypatch.setattr(autostart, "shutil", SimpleNamespace(which=lambda *_args, **_kwargs: "/usr/bin/systemctl"))
    return state


@pytest.fixture
def production(directory, tmp_path, monkeypatch, service):
    frontend = tmp_path / "dist"
    (frontend / "assets").mkdir(parents=True)
    (frontend / "index.html").write_text("<title>JobAgent</title>")
    monkeypatch.setenv("JOBAGENT_PRODUCTION", "1")
    with TestClient(create_app(directory, frontend=frontend), base_url="http://127.0.0.1:8000") as browser:
        yield browser


def test_startup_is_owner_only_and_verified(production, directory, service):
    assert production.get(PATH).status_code == 401
    assert production.post(PATH, json={"enabled": True}).status_code == 401
    assert service["commands"] == []
    authorize(production, directory)
    assert production.post(PATH, json={"enabled": True}, headers={"Origin": "https://untrusted.test"}).status_code == 403
    assert production.post(PATH, json={"enabled": True}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    for payload in ({"enabled": "true"}, {"enabled": True, "unit": "other.service"}, {"command": "start"}):
        assert production.post(PATH, json=payload).status_code == 422
    assert service["commands"] == []
    response = production.get(PATH)
    assert response.json() == {"available": True, "enabled": False, "message": None}
    assert response.headers["cache-control"] == "no-store"
    assert production.post(PATH, json={"enabled": True}).json()["enabled"] is True
    assert production.get(PATH).json()["enabled"] is True
    assert production.post(PATH, json={"enabled": True}).json()["enabled"] is True  # idempotent
    assert production.post(PATH, json={"enabled": False}).json()["enabled"] is False
    assert service["commands"] == [
        "is-enabled", "is-enabled", "enable", "is-enabled", "is-enabled",
        "is-enabled", "is-enabled", "disable", "is-enabled",
    ]


def test_development_never_invokes_systemctl(directory, service):
    with local(directory) as client:
        authorize(client, directory)
        assert client.get(PATH).json()["available"] is False
        assert client.post(PATH, json={"enabled": True}).status_code == 503
        assert service["commands"] == []


@pytest.mark.parametrize("status", ["not-found", "masked", "enabled-runtime", "static", ""])
def test_unavailable_or_nonstandard_units_do_not_change(production, directory, service, status):
    authorize(production, directory)
    service["status"] = status
    assert production.get(PATH).json()["available"] is False
    assert production.post(PATH, json={"enabled": True}).status_code == 503
    assert service["commands"] == ["is-enabled", "is-enabled"]


def test_missing_systemctl_and_timeout_are_safe(production, directory, service, monkeypatch):
    authorize(production, directory)
    monkeypatch.setattr(autostart.shutil, "which", lambda *_args, **_kwargs: None)
    assert production.get(PATH).json()["message"] == "systemd is not installed or accessible."
    monkeypatch.setattr(autostart.shutil, "which", lambda *_args, **_kwargs: "/usr/bin/systemctl")
    service["failure"] = "enable"
    result = production.post(PATH, json={"enabled": True})
    assert result.status_code == 503
    assert "verify" in result.json()["detail"]
    assert production.get(PATH).json()["enabled"] is False
    service["failure"] = "is-enabled"
    assert production.get(PATH).json()["available"] is False
    assert production.post(PATH, json={"enabled": True}).status_code == 503
