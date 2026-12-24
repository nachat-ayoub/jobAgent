"""Native embed payloads and explicit private-DM opportunity actions."""
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
import json
import time

import discord
import httpx
from sqlalchemy.orm import Session

from app.applications.workflow import write
from app.discovery.models import Job, SourceLimit
from app.discord_bot.models import Delivery
from app.discord_bot.presentation import present_delivery, opportunity_action, job_card, RichNotice
from app.discord_bot.gateway import Gateway
from app.discord_bot.worker import queue
from test_profile import client, directory
from test_discord import configured, USER, GUILD, SECRET
from test_applications import job


def test_native_embed_transport_and_incomplete_match(client, configured, monkeypatch):
    worker,_=configured
    cfg=worker.config()
    ident=job(client,"Frontend Software Internship")
    with write(worker.engine) as db:
        row=db.get(Job,ident)
        row.description_is_snippet=True
        row.match_score=95
        row.source="jooble"
        row.published=None
        row.jooble_url="https://ma.jooble.org/jdp/12345"
        row.description="PRIVATE DESCRIPTION MUST NOT SEND"
        notice=present_delivery(db,f"job:{ident}",int(time.time()),"old plain summary")
    assert isinstance(notice,RichNotice)
    payload=notice.payload()
    embed=payload["embeds"][0]
    assert embed["author"]["name"]=="Incomplete internship lead"
    fields={field["name"]:field["value"] for field in embed["fields"]}
    assert fields["Estimated match"]=="Insufficient evidence"
    assert fields["Published"]=="Unknown"
    assert fields["Source"]=="Jooble Morocco"
    assert "PRIVATE DESCRIPTION" not in json.dumps(payload)
    buttons=payload["components"][0]["components"]
    assert {button["label"] for button in buttons}=={"Details","Shortlist","Dismiss","Open posting","Review locally"}
    assert next(button for button in buttons if button["label"]=="Open posting")["url"]=="https://ma.jooble.org/jdp/12345"
    assert "flags" not in payload and payload["allowed_mentions"]=={"parse":[]}
    calls=[]
    channel="323456789012345678";message="423456789012345678"
    def response(request):
        calls.append(request)
        if "/guilds/" in request.url.path:return httpx.Response(200,json={"id":GUILD,"owner_id":USER})
        if request.url.path.endswith("/users/@me/channels"):return httpx.Response(200,json={"type":1,"id":channel,"recipients":[{"id":USER}]})
        assert json.loads(request.content)==payload
        return httpx.Response(200,json={"id":message,"channel_id":channel})
    real=httpx.AsyncClient
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kwargs:real(transport=httpx.MockTransport(response),**kwargs))
    assert client.portal.call(worker.bot.send,cfg,notice)["id"]==message
    assert len(calls)==3


def test_error_embed_includes_safe_category_not_raw_error(client, configured):
    worker,_=configured
    now=int(time.time())
    with write(worker.engine) as db:
        db.merge(SourceLimit(source="jooble",available=now+60,last_error="HTTP 429 secret-token"))
        result=present_delivery(db,"error:jooble:1",now,"A discovery source failed. Check http://127.0.0.1:5173/activity").payload()
    assert "Jooble Morocco" in result["embeds"][0]["description"]
    assert "Provider request limit" in str(result)
    assert "secret-token" not in str(result)
    assert result["components"][0]["components"][0]["url"].endswith("#search-history")


def test_explicit_actions_recheck_owner_delivery_and_current_state(client,configured,monkeypatch):
    worker,_=configured
    cfg=replace(worker.config(),enabled=True)
    monkeypatch.setattr(worker,"config",lambda:cfg)
    verify=AsyncMock()
    monkeypatch.setattr(worker.bot,"verify_owner",verify)
    ident=job(client,"Backend Software Internship")
    with write(worker.engine) as db:
        row=queue(db,cfg.owner,f"job:{ident}","test",0)
        row.state="sent"
    async def run():
        gateway=Gateway(worker,cfg)
        gateway._connection.user=SimpleNamespace(id=123)
        def interaction(user=USER, guild=None, author=123, action="shortlist", expected="discovered"):
            return SimpleNamespace(type=discord.InteractionType.component,
                user=SimpleNamespace(id=int(user),bot=False),guild_id=guild,
                context=SimpleNamespace(dm_channel=True,private_channel=False),
                channel=SimpleNamespace(type=discord.ChannelType.private),
                message=SimpleNamespace(author=SimpleNamespace(id=author)),
                data={"component_type":2,"custom_id":f"jobagent:job:{ident}:{action}:{expected}"},
                response=SimpleNamespace(send_message=AsyncMock(),defer=AsyncMock()),followup=SimpleNamespace(send=AsyncMock()))
        for invalid in [interaction(user="999999999999999999"),interaction(guild=GUILD),interaction(author=999)]:
            await gateway.on_interaction(invalid)
            invalid.response.send_message.assert_awaited_once()
            invalid.followup.send.assert_not_awaited()
        verify.assert_not_awaited()
        ok=interaction()
        await gateway.on_interaction(ok)
        assert "shortlisted" in ok.followup.send.call_args.args[0]
        assert ok.followup.send.call_args.kwargs["ephemeral"]
        with Session(worker.engine) as db:
            assert db.get(Job,ident).state=="shortlisted"
        stale=interaction(action="dismiss")
        await gateway.on_interaction(stale)
        assert "has changed" in stale.followup.send.call_args.args[0]
        with Session(worker.engine) as db:
            assert db.get(Job,ident).state=="shortlisted"
        await gateway.close()
    client.portal.call(run)


def test_definite_rejected_local_button_retains_rich_embed_without_duplicate(client, configured, monkeypatch):
    worker,_=configured
    cfg=worker.config()
    from app.discord_bot.presentation import generic_card
    notice=generic_card("error:1","Discovery search failed\nCheck the activity log: http://127.0.0.1:5173/activity")
    calls=[]
    channel="323456789012345678";message="423456789012345678"
    def response(request):
        if "/guilds/" in request.url.path:return httpx.Response(200,json={"id":GUILD,"owner_id":USER})
        if request.url.path.endswith("/users/@me/channels"):return httpx.Response(200,json={"type":1,"id":channel,"recipients":[{"id":USER}]})
        payload=json.loads(request.content)
        calls.append(payload)
        if len(calls)==1:return httpx.Response(400,json={"message":"Invalid URL"})
        assert payload["embeds"] and "components" not in payload
        return httpx.Response(200,json={"id":message,"channel_id":channel})
    real=httpx.AsyncClient
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kwargs:real(transport=httpx.MockTransport(response),**kwargs))
    assert client.portal.call(worker.bot.send,cfg,notice)["id"]==message
    assert len(calls)==2
