"""The local upload routes never contact Google or expose credentials."""
import json
import os

import pytest

from test_profile import client, directory

@pytest.fixture(params=["gmail", "calendar"])
def service(request):
    return request.param


def sample():
    return {"installed": {
        "client_id": "synthetic-client.apps.googleusercontent.com",
        "client_secret": "synthetic-private-secret",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": ["http://localhost"],
        "project_id": "synthetic-project",
    }}


def test_upload_protected_atomic_and_no_authorization(client, directory, service, monkeypatch):
    provider = getattr(client.app.state, service)
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected Google authorization or network access")
    monkeypatch.setattr(provider, "begin", forbidden)
    monkeypatch.setattr(provider, "credentials", forbidden)
    path = "/api/profile/" + service
    file = directory / service / "client.json"
    key = client.headers["X-JobAgent-Key"]
    del client.headers["X-JobAgent-Key"]
    assert client.post(path + "/client", json=sample()).status_code == 401
    client.headers["X-JobAgent-Key"] = key
    assert client.post(path + "/client", json=sample(), headers={"Origin":"https://outside.test"}).status_code == 403
    before = client.get(path + "/status").raise_for_status().json()
    assert not before["configured"] and before["client_path"] == str(file)
    assert "install -m 600" in before["client_install_command"]
    assert not file.exists()
    response = client.post(path + "/client", json=sample())
    assert response.status_code == 200 and response.json() == {"configured":True}
    assert file.stat().st_mode & 0o777 == 0o600
    assert json.loads(file.read_text()) == {"installed": {k:sample()["installed"][k] for k in ("client_id","client_secret")}}
    assert not (file.parent / "token.json").exists()
    after = client.get(path + "/status").raise_for_status()
    assert after.json()["configured"] and after.json()["account"] is None and not after.json()["pending"]
    assert "synthetic-private-secret" not in response.text + after.text
    original = file.read_bytes()
    other = sample(); other["installed"]["client_secret"] = "another-secret"
    assert client.post(path + "/client", json=other).status_code == 409
    assert file.read_bytes() == original


def test_reject_invalid_exports_and_preserve_existing_files(client, directory, service):
    path = "/api/profile/" + service
    file = directory / service / "client.json"
    for invalid in [
        {"web":sample()["installed"]}, {"type":"service_account","private_key":"bogus"},
        {"installed":{"client_id":"api-key","client_secret":"private"}},
        {"installed":sample()["installed"] | {"token_uri":"https://outside.test"}},
        {"installed":sample()["installed"] | {"redirect_uris":["https://outside.test"]}},
        {"installed":sample()["installed"] | {"client_secret":"private\nsecret"}},
    ]:
        reply = client.post(path + "/client", json=invalid)
        assert reply.status_code == 422
        assert "private" not in reply.text and "outside.test" not in reply.text
    assert client.post(path+"/client", content=b"not-json", headers={"Content-Type":"application/json"}).status_code == 422
    assert client.post(path+"/client", content=b"{}").status_code == 415
    assert client.post(path+"/client", content=b"x"*65537, headers={"Content-Type":"application/json"}).status_code == 413
    assert not file.exists()
    target = directory / "unrelated"
    target.write_bytes(b"unchanged")
    file.symlink_to(target)
    info = client.get(path+"/status").raise_for_status().json()
    assert info["client_present"] and not info["configured"]
    assert client.post(path+"/client", json=sample()).status_code == 409
    assert target.read_bytes() == b"unchanged" and file.is_symlink()
    file.unlink()
    token = file.parent / "token.json"
    token.write_text(json.dumps({"account":"fictional@example.test"}))
    os.chmod(token,0o600)
    assert client.post(path+"/client", json=sample()).status_code == 409
    assert token.exists() and not file.exists()
