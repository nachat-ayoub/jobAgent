"""Bounded, revocable dashboard sessions for the single-owner loopback server."""
import hmac
import json
import os
import re
import secrets
import tempfile
import time
from pathlib import Path
from threading import Lock

from app.workspace import read_private

SESSION_FILE = "profile-session.json"
SESSION_COOKIE = "jobagent_profile"
SESSION_TTL = 7 * 24 * 60 * 60
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
FINGERPRINT = re.compile(r"[0-9a-f]{64}")


def sync_directory(directory: Path):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def clear_session(directory: Path):
    """Invalidate persisted sessions on explicit lock or offline restore."""
    (directory / SESSION_FILE).unlink(missing_ok=True)
    sync_directory(directory)


class BrowserSession:
    def __init__(self, directory: Path, access_key: str):
        self.directory = directory
        self.path = directory / SESSION_FILE
        self.key = access_key.encode()
        self.lock = Lock()
        # Proposal previews remain process-local and invalidated on lock.
        self.preview_secret = secrets.token_urlsafe(32)
        self.fingerprint = ""
        self.expires_at = 0
        try:
            data = json.loads(read_private(self.path, 512))
            fingerprint, expires = data["fingerprint"], data["expires_at"]
            if (isinstance(fingerprint, str) and FINGERPRINT.fullmatch(fingerprint)
                    and type(expires) is int and time.time() < expires <= time.time() + SESSION_TTL):
                self.fingerprint, self.expires_at = fingerprint, expires
        except (OSError, ValueError, TypeError, KeyError):
            # Missing, unsafe or malformed session storage never grants access.
            pass

    def _fingerprint(self, token: str) -> str:
        # Store only a keyed digest; neither the cookie nor the access key
        # is recoverable from the session file. Replacing profile.key also
        # invalidates cookies issued with the previous key.
        return hmac.digest(self.key, ("dashboard-session:" + token).encode(), "sha256").hex()

    def valid(self, token: str) -> bool:
        if not TOKEN.fullmatch(token):
            return False
        with self.lock:
            return time.time() < self.expires_at and hmac.compare_digest(
                self.fingerprint, self._fingerprint(token))

    def issue(self) -> str:
        with self.lock:
            token = secrets.token_urlsafe(32)
            fingerprint = self._fingerprint(token)
            expires = int(time.time()) + SESSION_TTL
            # Atomic owner-only replacement under the workspace lock; a
            # partial write must never be accepted after a restart.
            path = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", dir=self.directory,
                                                 prefix=".profile-session-", delete=False) as handle:
                    path = Path(handle.name)
                    json.dump({"fingerprint": fingerprint, "expires_at": expires}, handle)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(path, self.path)
                sync_directory(self.directory)
            finally:
                if path is not None:
                    path.unlink(missing_ok=True)
            self.fingerprint, self.expires_at = fingerprint, expires
            self.preview_secret = secrets.token_urlsafe(32)
            return token

    def revoke(self):
        with self.lock:
            self.fingerprint, self.expires_at = "", 0
            self.preview_secret = secrets.token_urlsafe(32)
            clear_session(self.directory)
