"""Fixed-origin Discord REST and owner-only local bot credential file."""
import os
import re
import stat
from pathlib import Path

import httpx

ROOT = "https://discord.com/api/v10"
TOKEN = re.compile(r"[A-Za-z0-9_-]{15,100}\.[A-Za-z0-9_-]{4,20}\.[A-Za-z0-9_-]{15,120}")
SNOWFLAKE = re.compile(r"[1-9][0-9]{16,19}")


def valid_id(value):
    return isinstance(value, str) and bool(SNOWFLAKE.fullmatch(value)) and int(value) < 2**64


class BotError(Exception):
    def __init__(self, message, *, retry_after=None, uncertain=False):
        super().__init__(message)
        self.retry_after, self.uncertain = retry_after, uncertain


class Bot:
    def __init__(self, directory):
        self.directory = Path(directory) / "discord"

    def token(self):
        if not self.directory.exists() and not self.directory.is_symlink():
            return None
        if self.directory.is_symlink() or not self.directory.is_dir() or self.directory.stat().st_mode & 0o077:
            raise BotError("The Discord directory must have private permissions (0700).")
        try:
            descriptor = os.open(self.directory / "token", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        except OSError:
            raise BotError("Check the local Discord token file.") from None
        with os.fdopen(descriptor, "rb") as file:
            mode = os.fstat(file.fileno()).st_mode
            if not stat.S_ISREG(mode) or mode & 0o077:
                raise BotError("The Discord token must be a private regular file (0600).")
            try:
                value = file.read(300).decode("ascii").strip()
            except UnicodeError:
                raise BotError("The Discord bot token format is invalid.") from None
        if not TOKEN.fullmatch(value):
            raise BotError("The Discord bot token format is invalid.")
        return value

    async def _call(self, token, method, path, payload=None, *, dispatch=False):
        try:
            async with httpx.AsyncClient(timeout=8, trust_env=False, follow_redirects=False) as client:
                response = await client.request(method, ROOT+path, headers={"Authorization": "Bot "+token},
                                                json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise BotError("Discord connection failed.", retry_after=15) from None
        except httpx.HTTPError:
            raise BotError("Discord response was interrupted.", uncertain=dispatch,
                           retry_after=None if dispatch else 15) from None
        if response.status_code == 429:
            try:
                delay = int(float(response.json().get("retry_after", 30))) + 1
            except (ValueError, TypeError, AttributeError, OverflowError):
                delay = 30
            raise BotError("Discord rate limit. Waiting before retrying.", retry_after=max(1, min(delay, 3600)))
        if response.status_code >= 500:
            raise BotError("Discord service error.", uncertain=dispatch, retry_after=None if dispatch else 30)
        if not response.is_success:
            raise BotError("Discord rejected the request. Check the bot token, server ownership, and DM settings.")
        try:
            body = response.json()
        except ValueError:
            raise BotError("Discord returned an invalid response.", uncertain=dispatch) from None
        if not isinstance(body, dict):
            raise BotError("Discord returned an invalid response.", uncertain=dispatch)
        return body

    async def verify_owner(self, cfg):
        if not valid_id(cfg.user_id) or not valid_id(cfg.guild_id):
            raise BotError("Use valid Discord user and server IDs.")
        guild = await self._call(cfg.token, "GET", "/guilds/"+cfg.guild_id)
        if guild.get("id") != cfg.guild_id or guild.get("owner_id") != cfg.user_id:
            raise BotError("The authorized Discord user must own the configured server.")

    async def send(self, cfg, text):
        # The configured owner must own the guild in which the bot is installed.
        # Messages never go to a server channel, regardless of channel settings.
        await self.verify_owner(cfg)
        dm = await self._call(cfg.token, "POST", "/users/@me/channels", {"recipient_id": cfg.user_id})
        channel = dm.get("id")
        recipients = dm.get("recipients", [])
        if (dm.get("type") != 1 or not valid_id(channel) or not isinstance(recipients, list)
                or len(recipients) != 1 or not isinstance(recipients[0], dict)
                or recipients[0].get("id") != cfg.user_id):
            raise BotError("Discord did not confirm a private conversation with the owner.")
        result = await self._call(cfg.token, "POST", "/channels/"+channel+"/messages",
                                  {"content": text[:1900], "allowed_mentions": {"parse": []}, "flags": 4},
                                  dispatch=True)
        if not valid_id(result.get("id")) or result.get("channel_id") != channel:
            raise BotError("Discord did not confirm delivery.", uncertain=True)
        return result
