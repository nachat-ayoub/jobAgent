import time

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.applications.models import Application
from app.applications.workflow import write
from app.calendar.models import Interview
from app.database import Activity
from app.discovery.models import Job
from app.gmail.models import Message
from app.matching.rules import VERSION
from app.discord_bot.models import Delivery, DiscordCursor
from app.discord_bot.transport import Bot, BotError
from app.discord_bot.worker import DiscordWorker
from test_applications import BASE as APPLICATIONS, job
from test_profile import client, directory

BASE = "/api/profile/discord"
SECRET = "syntheticTokenPart012345.abcdef.syntheticSignature0123456789"
USER = "123456789012345678"
GUILD = "223456789012345678"
PREFERENCES = ["jobs", "high_match", "packages", "recruiters", "invitations", "reminders", "errors"]


@pytest.fixture
def configured(client, directory):
    worker = client.app.state.discord
    path = directory / "discord"
    path.mkdir(mode=0o700)
    token = path / "token"
    token.write_text(SECRET)
    token.chmod(0o600)
    result = client.post(BASE+"/settings", json={"user_id":USER,"guild_id":GUILD, "enabled":False,
                         "minimum_score":80, "notifications":PREFERENCES})
    result.raise_for_status()
    return worker, token


def test_settings_and_authorized_test_delivery(client, configured, monkeypatch):
    worker, token = configured
    token.chmod(0o644)
    assert not client.get(BASE+"/status").json()["token_configured"]
    assert client.post(BASE+"/settings",json={"user_id":USER,"guild_id":GUILD,"enabled":True}).status_code == 422
    token.chmod(0o600)
    assert client.post(BASE+"/settings",json={"user_id":"invalid","guild_id":GUILD}).status_code == 422
    attempts = []

    async def verified(cfg):
        assert cfg.user_id == USER and cfg.guild_id == GUILD

    async def send(cfg, text):
        assert cfg.token == SECRET
        attempts.append((cfg.user_id, text))

    monkeypatch.setattr(worker.bot,"verify_owner",verified)
    monkeypatch.setattr(worker.bot,"send",send)
    assert client.post(BASE+"/test").json()["state"] == "sent"
    assert client.post(BASE+"/test").json()["state"] == "sent"
    assert len(attempts) == 1 and attempts[0][0] == USER
    assert SECRET not in client.get(BASE+"/status").text
    assert client.post(BASE+"/test",headers={"Origin":"https://foreign.example"}).status_code == 403


def test_persisted_retry_state(client, configured, monkeypatch):
    worker, _ = configured
    cfg = worker.config()
    from app.discord_bot.worker import queue
    with write(worker.engine) as db:
        queue(db,cfg.owner,"test:one","Test one",0)
        queue(db,cfg.owner,"test:two","Test two",0)
    attempts = []

    async def fake(config, message):
        attempts.append(config)
        if len(attempts) <= 2:
            raise BotError("Rate limited",retry_after=1)
        if len(attempts) == 3:
            return {"id":"123456789012345678"}
        raise BotError("Response interrupted", uncertain=True)

    monkeypatch.setattr(worker.bot,"send",fake)
    for state in ("queued","queued","sent"):
        assert client.portal.call(worker.deliver,cfg,"test:one") == state
        with write(worker.engine) as db:
            db.get(Delivery,(cfg.owner,"test:one")).due = 0
    assert client.portal.call(worker.deliver,cfg,"test:one") == "sent"
    assert client.portal.call(worker.deliver,cfg,"test:two") == "uncertain"
    assert client.portal.call(worker.deliver,cfg,"test:two") == "uncertain"
    assert len(attempts) == 4 and all(c.user_id == USER for c in attempts)


def test_notification_summaries_and_deduplication(client, configured, monkeypatch):
    worker, _ = configured
    cfg = worker.config()
    now = int(time.time())
    with write(worker.engine) as db:
        worker.cursor(db,cfg.owner)
    role = job(client,"Software Developer Intern")
    app = client.post(APPLICATIONS,json={"job_id":role}).json()["id"]
    with write(worker.engine) as db:
        from app.discovery.availability import record_evidence
        record_evidence(db.get(Job,role), closed=False, source="owner")
        db.get(Job,role).match_score = 92
        db.get(Job,role).analysis = {"version": VERSION, "required_gaps": []}
        application = db.get(Application,app)
        application.status = "awaiting_approval"
        for category in ("response","interview","technical_test"):
            db.add(Message(account="mail@example.test",remote=category,thread="t",sender="hidden@example.test",
                           subject="Sensitive subject",excerpt="Private recruiter body here", received=1000,
                           category=category,confirmed=False,facts={},application_id=app))
        db.add(Interview(uid="sample", revision=1, application_id=app, starts=now+3600,
                         state="synced", details={"company":"Example","position":"Intern", "kind":"technical_test",
                         "notes":"Confidential prep", "timezone":"Africa/Casablanca"}))
        db.add(Activity(message="Discovery search failed",created_at=application.created))
    monkeypatch.setattr(client.app.state.gmail,"status",lambda: {"account":"mail@example.test"})
    worker.collect(cfg)
    worker.collect(cfg)
    with Session(worker.engine) as db:
        deliveries = list(db.scalars(select(Delivery)))
        assert len(deliveries) == 8
        messages = "\n".join(row.message for row in deliveries)
    for label in ("Verified open internship", "Internship with matching evidence", "Match 92",
                  "Application awaiting approval", "Recruiter response", "Review interview invitation",
                  "Technical test deadline", "Discovery search failed"):
        assert label in messages
    for private in ("hidden@example.test","Private recruiter body","Confidential prep",SECRET):
        assert private not in messages
    assert "http://127.0.0.1:5173" in messages


def test_bot_transport_uses_private_dm_and_checks_owner(configured, monkeypatch, caplog):
    import asyncio
    worker, _ = configured
    cfg = worker.config()
    calls = []
    channel = "323456789012345678"
    message = "423456789012345678"
    def reply(request):
        calls.append(request)
        assert request.url.host == "discord.com"
        assert request.headers["authorization"] == "Bot "+SECRET
        if request.url.path.endswith("/guilds/"+GUILD):
            return httpx.Response(200,json={"id":GUILD,"owner_id":USER})
        if request.url.path.endswith("/users/@me/channels"):
            return httpx.Response(200,json={"type":1,"id":channel,"recipients":[{"id":USER}]})
        if request.url.path.endswith("/channels/"+channel+"/messages"):
            import json
            body=json.loads(request.content)
            assert body["content"]=="Test" and body["allowed_mentions"]=={"parse":[]}
            return httpx.Response(200,json={"id":message,"channel_id":channel})
        raise AssertionError("Unexpected provider URL")
    transport = httpx.MockTransport(reply)
    client_class = httpx.AsyncClient
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw: client_class(transport=transport,**kw))
    with caplog.at_level("INFO", logger="httpx"):
        assert asyncio.run(worker.bot.send(cfg,"Test"))["id"] == message
    assert len(calls)==3 and SECRET not in caplog.text

    def wrong_owner(request):
        return httpx.Response(200,json={"id":GUILD,"owner_id":"999999999999999999"})
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw: client_class(transport=httpx.MockTransport(wrong_owner),**kw))
    with pytest.raises(BotError, match="must own"):
        asyncio.run(worker.bot.send(cfg,"Does not leave machine"))


def test_gateway_owner_only_ephemeral_commands(client, configured, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.discord_bot.gateway import Gateway
    worker,_ = configured
    cfg = replace(worker.config(), enabled=True)
    monkeypatch.setattr(worker,"config",lambda: cfg)
    monkeypatch.setattr(worker.bot,"verify_owner",AsyncMock())
    async def run():
        gateway=Gateway(worker,cfg)
        import discord
        def interaction(user, guild=None, bot=False, group=False):
            return SimpleNamespace(user=SimpleNamespace(id=int(user),bot=bot),guild_id=guild,
                context=SimpleNamespace(dm_channel=guild is None and not group, private_channel=group),
                channel=SimpleNamespace(type=discord.ChannelType.group if group else discord.ChannelType.private),
                response=SimpleNamespace(send_message=AsyncMock(),defer=AsyncMock()),
                followup=SimpleNamespace(send=AsyncMock()))
        unauthorized=interaction("999999999999999999")
        await gateway.answer(unauthorized,"jobs")
        unauthorized.response.send_message.assert_awaited_once()
        unauthorized.followup.send.assert_not_awaited()
        wrong_server=interaction(USER,"999999999999999999")
        await gateway.answer(wrong_server,"jobs")
        wrong_server.followup.send.assert_not_awaited()
        group=interaction(USER,group=True)
        await gateway.answer(group,"jobs")
        group.followup.send.assert_not_awaited()
        server=interaction(USER,GUILD)
        await gateway.answer(server,"jobs")
        server.followup.send.assert_not_awaited()
        ok=interaction(USER)
        await gateway.answer(ok,"status")
        assert "JobAgent is running" in ok.followup.send.call_args.args[0]
        assert ok.followup.send.call_args.kwargs["ephemeral"] is True
        assert set(command.name for command in gateway.tree.get_commands()) == {"help","jobs","applications","interviews","status"}
        assert gateway.tree.allowed_contexts.to_array() == [1]
        assert gateway.tree.allowed_installs.to_array() == [0]
        await gateway.close()
    client.portal.call(run)


def test_daily_summary_and_public_application_link(client, configured):
    from dataclasses import replace
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    worker, _ = configured
    cfg = replace(worker.config(), notifications=("jobs", "high_match", "daily_summary"))
    with write(worker.engine) as db:
        worker.cursor(db, cfg.owner)
    key = job(client, "Backend internship")
    with write(worker.engine) as db:
        listing = db.get(Job, key)
        listing.source = "coface"
        listing.published = datetime.now(ZoneInfo("Africa/Casablanca")).date() - timedelta(days=1)
        listing.url = "https://jobs.smartrecruiters.com/Coface/42?tracking=private"
        listing.match_score = 92
        listing.analysis = {"version": VERSION, "matching": ["Private verified evidence"], "required_skills": ["Docker"], "required_gaps": ["Docker"]}
    worker.collect(cfg)
    worker.collect(cfg)
    with Session(worker.engine) as db:
        rows = list(db.scalars(select(Delivery).where(Delivery.owner == cfg.owner)))
        assert len(rows) == 2
        digest, = [row.message for row in rows if row.key.startswith("digest:")]
        assert "Backend internship" in digest and "https://jobs.smartrecruiters.com/Coface/42" in digest
        assert "private" not in digest.lower()
        assert not any(row.key.startswith("match:") for row in rows)
        message = next(row.message for row in rows if row.key.startswith("job:"))
        assert "https://jobs.smartrecruiters.com/Coface/42" in message
        assert "Docker" in message and "1 matching verified skills" in message
        assert "private" not in message.lower()


def test_jooble_snippet_notifies_once_without_claiming_a_strong_match(client, configured):
    worker, _ = configured
    cfg = worker.config()
    with write(worker.engine) as db:
        worker.cursor(db, cfg.owner)
    key = job(client, "Software Developer Intern")
    with write(worker.engine) as db:
        listing = db.get(Job, key)
        listing.source = "jooble"
        listing.jooble_url = "https://ma.jooble.org/jdp/8306"
        listing.description_is_snippet = True
        listing.match_score = 98
        listing.analysis = {"version": VERSION, "required_gaps": []}
        listing.published = None
    worker.collect(cfg)
    worker.collect(cfg)
    with Session(worker.engine) as db:
        deliveries = list(db.scalars(select(Delivery)))
    delivery, = deliveries
    assert delivery.key == f"job:{key}"
    assert "Jooble Morocco" in delivery.message and "https://ma.jooble.org/jdp/8306" in delivery.message
    assert "provider excerpt" in delivery.message.lower() and "Publication date unknown" in delivery.message
    assert "98/100" not in delivery.message


def test_linked_duplicate_records_share_new_opportunity_notification(client, configured):
    from app.discovery.models import DuplicateReview

    worker, _ = configured
    config = worker.config()
    with write(worker.engine) as db:
        worker.cursor(db, config.owner)
    first = job(client, "Software Developer Intern")
    second = job(client, "Software Developer Intern — Platform")
    assert first != second
    with write(worker.engine) as db:
        db.add(DuplicateReview(first_id=first, second_id=second, same_opportunity=True))
    worker.collect(config)
    worker.collect(config)
    with Session(worker.engine) as db:
        keys = list(db.scalars(select(Delivery.key)))
    assert keys == [f"job:{first}"]


def test_upgrade_preserves_legacy_records_without_enabling_discord(tmp_path, monkeypatch):
    import sqlite3
    from alembic import command
    from alembic.config import Config
    from test_profile import local, authorize

    monkeypatch.setenv("JOBAGENT_DATA_DIR", str(tmp_path))
    config = Config("alembic.ini")
    command.upgrade(config, "0025_discovery_contract_kind")
    with sqlite3.connect(tmp_path / "workspace.sqlite3") as db:
        db.execute("INSERT INTO telegram_settings VALUES (1,123456789,1,80,'[]')")
        db.execute("INSERT INTO telegram_delivery VALUES ('old-owner','legacy','',1,0,'sent')")
    command.upgrade(config, "head")
    with sqlite3.connect(tmp_path / "workspace.sqlite3") as db:
        assert db.execute("SELECT chat_id, enabled FROM telegram_settings").fetchone() == (123456789,0)
        assert db.execute("SELECT state FROM telegram_delivery").fetchone() == ("sent",)
        assert db.execute("SELECT COUNT(*) FROM discord_settings").fetchone() == (0,)
    with local(tmp_path) as c:
        assert c.get(BASE+"/status").status_code == 401
        authorize(c,tmp_path)
        state = c.get(BASE+"/status").json()
        assert not state["enabled"] and not state["token_configured"]
        assert c.get("/api/profile/telegram/status").status_code == 404


def test_token_symlink_and_unsafe_user_id_rejected(client, configured, directory):
    worker, token = configured
    token.unlink()
    other = directory / "other"
    other.write_text(SECRET)
    other.chmod(0o600)
    token.symlink_to(other)
    assert not client.get(BASE+"/status").json()["token_configured"]
    assert client.post(BASE+"/settings",json={"user_id":USER,"guild_id":GUILD,"enabled":True}).status_code == 422
    assert client.post(BASE+"/settings",json={"user_id":int(USER),"guild_id":GUILD}).status_code == 422
