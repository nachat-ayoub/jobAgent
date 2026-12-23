"""Exercise dashboard authentication through the public loopback API."""
import json
import stat
from types import SimpleNamespace

import pytest

from app.profile import session
from test_profile import authorize, directory, local


def dashboard(token):
    return {"X-JobAgent-Client": "dashboard", "Cookie": f"{session.SESSION_COOKIE}={token}"}


def unlock(client, directory):
    authorize(client, directory)
    response = client.post("/api/profile/unlock")
    assert response.status_code == 204
    del client.headers["x-jobagent-key"]
    return response, client.cookies.get(session.SESSION_COOKIE)


def test_session_survives_restart_and_lock_revokes_it_durably(directory):
    with local(directory) as client:
        response, token = unlock(client, directory)
        cookie = response.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie
        assert "path=/api/profile" in cookie and f"max-age={session.SESSION_TTL}" in cookie
        persisted = directory / session.SESSION_FILE
        assert stat.S_IMODE(persisted.stat().st_mode) == 0o600
        assert token not in persisted.read_text()
        assert (directory / "profile.key").read_text().strip() not in persisted.read_text()
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 200
    with local(directory) as client:
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 200
        assert client.get("/api/profile", headers={"Cookie": f"{session.SESSION_COOKIE}={token}"}).status_code == 401
        assert client.get("/api/profile", headers={**dashboard(token), "Origin": "https://untrusted.test"}).status_code == 403
        assert client.get("/api/profile", headers={**dashboard(token), "Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert client.post("/api/profile/unlock", headers=dashboard(token)).status_code == 401
        assert client.post("/api/profile/lock", headers=dashboard(token)).status_code == 204
        assert not persisted.exists()
    with local(directory) as client:
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 401
        _, new = unlock(client, directory)
        assert new != token
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 401
        assert client.get("/api/profile", headers=dashboard(new)).status_code == 200


def test_expiry_is_absolute_across_restarts_even_with_replayed_cookie(directory, monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr(session, "time", SimpleNamespace(time=lambda: now))
    with local(directory) as client:
        _, token = unlock(client, directory)
        expiry = json.loads((directory / session.SESSION_FILE).read_text())["expires_at"]
        assert expiry == now + session.SESSION_TTL
    now = expiry - 1
    with local(directory) as client:
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 200
        assert json.loads((directory / session.SESSION_FILE).read_text())["expires_at"] == expiry
        now = expiry
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 401
    with local(directory) as client:
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 401
        _, new = unlock(client, directory)
        assert client.get("/api/profile", headers=dashboard(new)).status_code == 200


@pytest.mark.parametrize("change", ["permissions", "symlink", "malformed", "key_rotation"])
def test_invalid_persisted_session_fails_closed_and_can_be_replaced(directory, change):
    with local(directory) as client:
        _, token = unlock(client, directory)
    path = directory / session.SESSION_FILE
    if change == "permissions":
        path.chmod(0o644)
    elif change == "symlink":
        target = directory / "session-other"
        path.rename(target)
        path.symlink_to(target)
    elif change == "malformed":
        path.write_text("not JSON")
    else:
        (directory / "profile.key").write_text("B" * 43)
    with local(directory) as client:
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 401
        _, new = unlock(client, directory)
        assert client.get("/api/profile", headers=dashboard(new)).status_code == 200
        assert stat.S_IMODE(path.stat().st_mode) == 0o600 and not path.is_symlink()
        assert client.get("/api/profile", headers=dashboard(token)).status_code == 401


def test_explicit_unlock_rotates_session_token(directory):
    with local(directory) as client:
        _, old = unlock(client, directory)
        _, new = unlock(client, directory)
        assert old != new
        assert client.get("/api/profile", headers=dashboard(old)).status_code == 401
        assert client.get("/api/profile", headers=dashboard(new)).status_code == 200
