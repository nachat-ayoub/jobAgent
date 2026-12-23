"""Keep the API, locked package metadata and displayed release version synchronized."""
import json
import tomllib
from pathlib import Path

from app.main import create_app
from app.version import VERSION

ROOT = Path(__file__).resolve().parents[2]


def test_release_metadata_is_consistent():
    pyproject = tomllib.loads((ROOT / "backend/pyproject.toml").read_text())
    uv_lock = tomllib.loads((ROOT / "backend/uv.lock").read_text())
    frontend = json.loads((ROOT / "frontend/package.json").read_text())
    npm_lock = json.loads((ROOT / "frontend/package-lock.json").read_text())
    assert VERSION == pyproject["project"]["version"] == create_app().version == frontend["version"]
    assert npm_lock["version"] == npm_lock["packages"][""]["version"] == VERSION
    assert next(p["version"] for p in uv_lock["package"] if p["name"] == "jobagent") == VERSION
    assert f"## {VERSION} " in (ROOT / "CHANGELOG.md").read_text()
