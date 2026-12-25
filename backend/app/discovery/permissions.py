"""Owner-attested direct-source permissions, kept outside the repository.

An attestation records the owner's actual provider authorization. It does not
grant permission, validate contractual scope, or bypass access restrictions.
Workers reread it before transport. Invalid storage fails closed.
"""
from __future__ import annotations

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import tempfile

from app.workspace import data_path, read_private, private

FILENAME = "discovery-source-permissions.json"
LIMIT = 64 * 1024

def load(workspace: Path | None = None) -> dict:
    path = (workspace or data_path()) / FILENAME
    try:
        data = json.loads(read_private(path, LIMIT))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("Invalid source permission record")
    for source, row in data.items():
        if not re.fullmatch(r"[a-z0-9_]{1,50}", source) or not isinstance(row, dict):
            raise ValueError("Invalid source permission record")
        if set(row) != {"enabled", "scope", "reference", "updated_at"} or type(row["enabled"]) is not bool:
            raise ValueError("Invalid source permission record")
        if any(not isinstance(row[k], str) or len(row[k]) > 500 for k in ("scope", "reference", "updated_at")):
            raise ValueError("Invalid source permission record")
    return data

def permission_state(source: str, scope: str) -> bool | None:
    """None means no record; malformed or superseded scope means disabled."""
    try:
        row = load().get(source)
    except (OSError, ValueError, TypeError, RuntimeError):
        return False
    if row is None:
        return None
    return row["enabled"] and row["scope"] == scope

def record(workspace: Path, source: str, scope: str, reference: str, enabled: bool) -> None:
    private(workspace, directory=True)
    data = load(workspace)
    if enabled and not reference.strip():
        raise ValueError("Enter the provider authorization reference.")
    data[source] = {"enabled": enabled, "scope": scope, "reference": reference.strip(),
                    "updated_at": datetime.now(UTC).isoformat()}
    raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    if len(raw.encode()) > LIMIT:
        raise ValueError("Permission records exceed size limit.")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=workspace, delete=False, encoding="utf-8") as handle:
            temporary = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        temporary.replace(workspace / FILENAME)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
