"""Bounded, private discovery diagnostics. Never include provider payloads or credentials."""
from collections import deque
from datetime import UTC, datetime
import json
import os
from pathlib import Path
from threading import Lock

from app.workspace import private


def error_category(response):
    message = str(response.get("error", "")).casefold()
    if response.get("rate_limited") or "429" in message or "rate limit" in message:
        return "rate_limit"
    if "403" in message or "access denied" in message:
        return "access_denied"
    if "401" in message or "authentication" in message or "credential" in message:
        return "authentication"
    if "deadline" in message or "timeout" in message:
        return "timeout"
    if "404" in message:
        return "not_found"
    return "worker_error"


class DiscoveryLogs:
    """Five rotating files; default 10 MB each. Storage failures never stop discovery."""
    slots = 5

    def __init__(self, workspace, *, segment_bytes=None):
        try:
            total_mb = max(5, min(100, int(os.getenv("JOBAGENT_DISCOVERY_LOG_MB", "50"))))
        except ValueError:
            total_mb = 50
        self.segment_bytes = segment_bytes or total_mb * 1_000_000 // self.slots
        self.root = Path(workspace) / "discovery-logs"
        self.lock = Lock()

    def path(self, index):
        return self.root / f"discovery.{index}.jsonl"

    def prepare(self):
        self.root.mkdir(mode=0o700, exist_ok=True)
        private(self.root, directory=True)
        for index in range(self.slots):
            path = self.path(index)
            if path.exists() or path.is_symlink():
                private(path)
                if path.stat().st_size > self.segment_bytes:
                    path.unlink()

    def write(self, event, *, source=None, run=None, **details):
        # All caller-provided details are numeric or fixed internal enums, not raw error text.
        row = {"time": datetime.now(UTC).isoformat(), "event": event, "source": source, "run": run, **details}
        data = (json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n").encode()
        if len(data) > min(self.segment_bytes, 8192):
            return
        try:
            with self.lock:
                self.prepare()
                path = self.path(0)
                if path.exists() and path.stat().st_size + len(data) > self.segment_bytes:
                    self.path(self.slots - 1).unlink(missing_ok=True)
                    for index in reversed(range(self.slots - 1)):
                        if self.path(index).exists():
                            self.path(index).replace(self.path(index + 1))
                fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "ab") as stream:
                    stream.write(data)
        except (OSError, RuntimeError):
            return

    def recent(self, limit=100, source=None):
        entries = []
        try:
            with self.lock:
                self.prepare()
                for index in range(self.slots):
                    path = self.path(index)
                    if not path.exists():
                        continue
                    # A bounded tail scan per segment keeps large logs cheap to inspect.
                    with path.open("rb") as stream:
                        size = path.stat().st_size
                        stream.seek(max(0, size - 512 * 1024))
                        if size > 512 * 1024:
                            stream.readline()
                        tail = deque(maxlen=limit)
                        for line in stream:
                            try:
                                row = json.loads(line)
                            except (ValueError, UnicodeError):
                                continue
                            if isinstance(row, dict) and (not source or row.get("source") == source):
                                tail.append(row)
                        entries.extend(reversed(tail))
                    if len(entries) >= limit:
                        break
        except (OSError, RuntimeError):
            return {"entries": [], "cap_bytes": self.segment_bytes * self.slots, "available": False}
        return {"entries": entries[:limit], "cap_bytes": self.segment_bytes * self.slots, "available": True}
