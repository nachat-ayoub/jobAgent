"""One opt-in Discord gateway connection and a durable private notification outbox."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import hashlib
from pathlib import Path
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.models import Control
from app.applications.workflow import write
from app.database import Activity
from app.discovery.models import Job
from app.gmail.models import Message
from app.discord_bot.messages import CATEGORY_BY_PREFIX, notification_events, refresh_delivery
from app.discord_bot.models import Delivery, DiscordCursor, DiscordSettings
from app.discord_bot.transport import Bot, BotError
from app.discord_bot.gateway import Gateway
from app.discord_bot.presentation import present_delivery

MAX_ATTEMPTS = 3


@dataclass(frozen=True)
class Config:
    token: str
    user_id: str
    guild_id: str
    enabled: bool
    minimum_score: int
    notifications: tuple[str, ...]

    @property
    def owner(self):
        return hashlib.sha256(f"discord\n{self.token}\n{self.user_id}\n{self.guild_id}".encode()).hexdigest()


def queue(db, owner, key, message, due):
    row = db.get(Delivery, (owner, key))
    if not row:
        row = Delivery(owner=owner, key=key, message=message, attempts=0, state="queued", due=due)
        db.add(row)
    return row


class DiscordWorker:
    def __init__(self, state):
        self.state = state
        self.engine = state.engine
        self.bot = Bot(Path(state.engine.url.database).parent)
        self.task = None
        self.lock = asyncio.Lock()
        self.error = None
        self.connected = False
        self.checked_owner = None
        self.retry_at = 0
        self.wake = asyncio.Event()
        self.gateway = None
        self.gateway_task = None
        self.gateway_config = None

    def config(self):
        token = self.bot.token()
        if token:
            with Session(self.engine) as db:
                row = db.get(DiscordSettings, 1)
                if row:
                    return Config(token, row.user_id, row.guild_id, row.enabled, row.minimum_score, tuple(row.notifications))
        return None

    def cursor(self, db, owner):
        row = db.get(DiscordCursor, owner)
        if not row:
            scans = {
                key: db.scalar(select(func.max(model.id))) or 0
                for key, model in (("jobs", Job), ("mail", Message), ("activity", Activity))
            }
            row = DiscordCursor(owner=owner, scans=scans)
            db.add(row)
        return row

    def update_settings(self, user_id, guild_id, enabled, minimum_score, notifications):
        token = self.bot.token() if enabled else None
        if enabled and not token:
            raise BotError("Install a private Discord token file before enabling the bot.")
        with write(self.engine) as db:
            db.merge(DiscordSettings(id=1, user_id=user_id, guild_id=guild_id, enabled=enabled,
                                      minimum_score=minimum_score, notifications=notifications))
            if token:
                cfg = Config(token, user_id, guild_id, enabled, minimum_score, tuple(notifications))
                self.cursor(db, cfg.owner)
        self.wake.set()

    def collect(self, cfg, scope=None):
        now = int(time.time())
        try:
            gmail_owner = self.state.gmail.status()["account"]
        except (ValueError, OSError):
            gmail_owner = None
        with write(self.engine) as db:
            cursor = self.cursor(db, cfg.owner)
            for key, message in notification_events(
                db, cfg, cursor, now, gmail_owner, self.state.match_error, scope
            ):
                queue(db, cfg.owner, key, message, now)

    async def deliver(self, cfg, key):
        async with self.lock:
            if self.config() != cfg:
                return "unavailable"
            now = int(time.time())
            with write(self.engine) as db:
                row = db.get(Delivery, (cfg.owner, key))
                if not row or row.state != "queued" or row.due > now:
                    return row.state if row else "unavailable"
                category = CATEGORY_BY_PREFIX.get(key.split(":", 1)[0])
                if category and category not in cfg.notifications:
                    row.state, row.message = "skipped", ""
                    return row.state
                text = refresh_delivery(db, key, now, cfg.minimum_score, row.message)
                if not text:
                    row.state, row.message = "skipped", ""
                    return row.state
                notice = present_delivery(db, key, now, text)
                row.state = "dispatching"
                row.attempts += 1
                attempts = row.attempts
            try:
                await self.bot.send(cfg, notice)
            except BotError as exc:
                self.error, self.connected = str(exc), False
                if exc.retry_after is not None:
                    self.retry_at = max(self.retry_at, now + exc.retry_after)
                if exc.retry_after is not None and attempts < MAX_ATTEMPTS:
                    status, due = "queued", now + exc.retry_after
                else:
                    status, due = ("uncertain" if exc.uncertain else "failed"), now
            except asyncio.CancelledError:
                # The persisted dispatch marker is deliberately never retried.
                raise
            else:
                status, due = "sent", now
                self.error = None
            with write(self.engine) as db:
                row = db.get(Delivery, (cfg.owner, key))
                row.state, row.due = status, due
                if status != "queued":
                    row.message = ""
            return status

    async def flush(self, cfg):
        with Session(self.engine) as db:
            keys = list(db.scalars(select(Delivery.key).where(
                Delivery.owner == cfg.owner, Delivery.state == "queued", Delivery.due <= int(time.time())
            ).order_by(Delivery.due, Delivery.key).limit(6)))
        for key in keys:
            active = self.config()
            if not active or active != cfg or time.time() < self.retry_at:
                break
            await self.deliver(cfg, key)

    async def cycle(self, cfg):
        if time.time() < self.retry_at:
            return
        with Session(self.engine) as db:
            control = db.get(Control, 1)
            scheduled = control and control.state != "disabled" and control.policy["mode"] != "manual"
        if not scheduled:
            self.collect(cfg)
        await self.flush(cfg)

    async def stop_gateway(self):
        if self.gateway is not None:
            await self.gateway.close()
        if self.gateway_task is not None:
            self.gateway_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await self.gateway_task
        self.gateway = self.gateway_task = self.gateway_config = None
        self.connected = False
        self.checked_owner = None

    async def maintain_gateway(self, cfg):
        if cfg != self.gateway_config or self.gateway_task is not None and self.gateway_task.done():
            await self.stop_gateway()
        if not cfg or not cfg.enabled or self.gateway is not None:
            return
        self.gateway = Gateway(self, cfg)
        self.gateway_config = cfg

        async def connect():
            try:
                await self.gateway.start(cfg.token, reconnect=True)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Do not serialize provider exceptions or credentials into local logs.
                self.error = "Discord gateway connection failed. Check the bot token and setup."
                self.retry_at = max(self.retry_at, time.time() + 15)
            finally:
                self.connected = False

        self.gateway_task = asyncio.create_task(connect())

    async def run(self):
        try:
            with write(self.engine) as db:
                # A crash after dispatch could already have delivered the message.
                from sqlalchemy import update
                db.execute(update(Delivery).where(Delivery.state == "dispatching").values(state="uncertain", message=""))
            while True:
                self.wake.clear()
                delay = 3
                try:
                    cfg = self.config()
                    if cfg and cfg.enabled:
                        if time.time() >= self.retry_at:
                            await self.maintain_gateway(cfg)
                            await self.cycle(cfg)
                        delay = 2
                    else:
                        await self.stop_gateway()
                        delay = None
                except BotError as exc:
                    self.error, self.connected = str(exc), False
                    await self.stop_gateway()
                    self.retry_at = max(self.retry_at, time.time() + (exc.retry_after or 15))
                except Exception:
                    self.error, self.connected = "Discord paused after a local or API error.", False
                    self.retry_at = max(self.retry_at, time.time() + 15)
                if delay is not None and self.retry_at > time.time():
                    delay = max(delay, min(30, self.retry_at - time.time()))
                with suppress(TimeoutError):
                    await asyncio.wait_for(self.wake.wait(), timeout=delay)
        finally:
            await self.stop_gateway()

    def start(self):
        self.task = asyncio.create_task(self.run())

    async def stop(self):
        self.task.cancel()
        with suppress(asyncio.CancelledError):
            await self.task
