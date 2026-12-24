import pytest
from test_profile import client, directory

BASE = "/api/profile/integration-keys/"
KEYS = [
    ("tavily", "tavily.key", "tvly-syntheticKey12345"),
    ("jooble", "jooble.key", "syntheticJooble12345"),
    ("discord", "discord/token", "syntheticTokenPart012345.abcdef.syntheticSignature0123456789"),
]


@pytest.mark.parametrize("service,filename,secret", KEYS)
def test_write_only_settings(client, directory, service, filename, secret):
    path = BASE + service
    file = directory / filename
    body = {"action": "save", "key": secret, "confirm": True, "replace": False}
    auth = client.headers.pop("X-JobAgent-Key")
    assert client.post(path, json=body).status_code == 401
    client.headers["X-JobAgent-Key"] = auth
    assert client.post(path, json=body, headers={"Origin": "https://other.test"}).status_code == 403
    assert not client.get(path).json()["present"]
    for invalid in [body | {"confirm": False}, body | {"key": "invalid!"}, body | {"key": [secret]}, body | {"unexpected": secret}]:
        result = client.post(path, json=invalid)
        assert result.status_code == 422 and secret not in result.text
    malformed = client.post(path, content='{"key":"' + secret, headers={"Content-Type": "application/json"})
    assert malformed.status_code == 422 and secret not in malformed.text
    assert not file.exists()
    result = client.post(path, json=body)
    assert result.json() == {"present": True, "configured": True, "unsafe": False}
    assert file.stat().st_mode & 0o777 == 0o600
    assert file.read_text().strip() == secret
    assert secret not in client.get(path).text
    if service == "discord":
        actual = client.get("/api/profile/discord/status").json()
        assert actual["token_configured"]
    else:
        actual = client.get("/api/profile/discovery/sources").json()[service]
        assert actual["configured"]
    assert secret not in str(actual)
    assert client.post(path, json=body).status_code == 409
    assert client.post(path, json=body | {"replace": True}).status_code == 200
    assert client.post(path, json={"action": "remove", "confirm": False}).status_code == 422
    assert client.post(path, json={"action": "remove", "confirm": True}).json()["configured"] is False
    assert not file.exists()


@pytest.mark.parametrize("service,filename,secret", KEYS)
def test_unsafe_file_is_never_replaced_or_read(client, directory, service, filename, secret):
    file = directory / filename
    file.parent.mkdir(mode=0o700, exist_ok=True)
    target = directory / "unrelated"
    target.write_text("retained")
    file.symlink_to(target)
    url = BASE + service
    assert client.get(url).json()["unsafe"]
    assert client.post(url, json={"action":"save","key":secret,"confirm":True,"replace":True}).status_code == 409
    assert client.post(url, json={"action":"remove","confirm":True}).status_code == 409
    assert target.read_text() == "retained" and file.is_symlink()


def test_tavily_change_keeps_quota_ledger(client, directory):
    ledger = directory / "tavily-credits.json"
    ledger.write_text("existing ledger")
    result = client.post(BASE + "tavily", json={"action": "save", "key": KEYS[0][2], "confirm":True, "replace":False})
    assert result.status_code == 200
    assert ledger.read_text() == "existing ledger"
    from unittest.mock import Mock
    client.app.state.discovery.task = Mock(done=lambda: False)
    assert client.post(BASE+"tavily", json={"action":"remove","confirm":True}).status_code == 409
    client.app.state.discovery.task = None


def test_discord_token_requires_disabled_bot(client, directory):
    from app.discord_bot.models import DiscordSettings
    from sqlalchemy.orm import Session
    # No token exists, so an enabled but incomplete configuration cannot contact Discord.
    with Session(client.app.state.engine) as db, db.begin():
        db.add(DiscordSettings(id=1, user_id="123456789012345678",
                               guild_id="223456789012345678", enabled=True,
                               minimum_score=80, notifications=[]))
    assert client.post(BASE+"discord", json={"action":"save","key":KEYS[2][2],
                       "confirm":True,"replace":False}).status_code == 409
    assert not (directory / "discord" / "token").exists()
