"""Validate and install a local Desktop OAuth client; never initiate authorization."""
import json
import os
import re
import tempfile
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.workspace import private

CLIENT_LIMIT = 65536
AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"


def parse_client(raw: bytes) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError
            result[key] = value
        return result

    try:
        config = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
        if not isinstance(config, dict) or set(config) != {"installed"}:
            raise ValueError
        installed = config["installed"]
        if not isinstance(installed, dict):
            raise ValueError
        cid, secret = installed["client_id"], installed["client_secret"]
        if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}\.apps\.googleusercontent\.com", cid):
            raise ValueError
        if not isinstance(secret, str) or not re.fullmatch(r"[A-Za-z0-9._~-]{1,256}", secret):
            raise ValueError
        if installed.get("auth_uri", AUTH_URI) not in (AUTH_URI, "https://accounts.google.com/o/oauth2/v2/auth"):
            raise ValueError
        if installed.get("token_uri", TOKEN_URI) != TOKEN_URI:
            raise ValueError
        redirects = installed.get("redirect_uris", [])
        if not isinstance(redirects, list) or len(redirects) > 10:
            raise ValueError
        for address in redirects:
            parts = urlsplit(address)
            if (parts.scheme != "http" or parts.hostname not in {"localhost", "127.0.0.1", "::1"}
                    or parts.username is not None or parts.password is not None
                    or parts.query or parts.fragment or parts.path not in {"", "/", "/callback"}):
                raise ValueError
        # Ignore unneeded metadata, scopes and any other fields from the export.
        # The OAuth implementation uses fixed Google endpoints and loopback redirects.
        return {"installed": {"client_id": cid, "client_secret": secret}}
    except (KeyError, TypeError, AttributeError, UnicodeError, ValueError, RecursionError):
        raise HTTPException(422, "Choose the JSON downloaded for a Google OAuth Desktop app (not an API key, web app or service account).") from None


def install_client_file(provider, data):
    with provider.lock:
        private(provider.directory, directory=True)
        destination = provider.directory / "client.json"
        token = provider.directory / "token.json"
        if provider.pending or os.path.lexists(destination) or os.path.lexists(token):
            raise HTTPException(409, "A local client or authorization already exists. Nothing was replaced; see the local file instructions.")
        # A fully written 0600 file becomes visible atomically, without overwriting
        # even a destination created by another process after the initial check.
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=provider.directory, delete=False) as handle:
                name = handle.name
                os.fchmod(handle.fileno(), 0o600)
                json.dump(data, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(name, destination, follow_symlinks=False)
            provider.error = None
        except FileExistsError:
            raise HTTPException(409, "A local client already exists. Nothing was replaced.") from None
        finally:
            if name is not None:
                os.unlink(name)


async def upload_client(request: Request, provider):
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
        raise HTTPException(415, "Upload a Desktop OAuth JSON file.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > CLIENT_LIMIT:
            raise HTTPException(413, "Desktop OAuth JSON must be smaller than 64 KiB.")
        raw.extend(chunk)
    data = parse_client(raw)
    try:
        # Tiny bounded filesystem operation; never fetches tokens or opens a URL.
        await run_in_threadpool(install_client_file, provider, data)
    except (OSError, RuntimeError):
        raise HTTPException(503, "Could not safely save the local OAuth client file. Check workspace permissions.") from None
    return {"configured": True}
