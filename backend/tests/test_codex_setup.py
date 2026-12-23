import asyncio
import json
from pathlib import Path
import time

import httpx
import pytest

from app.matching import codex_setup as setup
from app.matching.provider import Codex, VERSION
from test_profile import client, directory

BASE = "/api/profile/discovery/agent/codex"


def synthetic_setup(client, tmp_path, monkeypatch, version=None, node_version="24.15.0", npm_version="11.12.1"):
    """Fictional executables are never invoked; all probes and installs are mocked."""
    bin_dir = tmp_path / "synthetic-bin"
    bin_dir.mkdir()
    for name in ("node", "npm", *((["codex"]) if version is not None else [])):
        path = bin_dir / name
        path.write_text("fake")
        path.chmod(0o700)
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.delenv("JOBAGENT_CODEX_BIN", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-secret")
    provider = client.app.state.provider = Codex()
    provider.home = tmp_path / "dedicated-auth"
    provider.install_root = tmp_path / ".local" / "jobagent-cli"
    provider.refresh_binary()
    probes = []

    async def fake_run(args, cwd, env, **kwargs):
        probes.append(list(args))
        assert "OPENAI_API_KEY" not in env and "CODEX_API_KEY" not in env
        assert args[1:] in (["--version"], ["login", "status"])
        name = Path(args[0]).name
        if name == "node":
            return f"v{node_version}".encode()
        if name == "npm":
            return npm_version.encode()
        if args[1:] == ["login", "status"]:
            return b"Logged in using ChatGPT"
        return f"codex-cli {version if Path(args[0]).parent == bin_dir else VERSION}".encode()

    monkeypatch.setattr(setup, "run", fake_run)
    return provider, bin_dir, probes


def completed(client):
    for _ in range(150):
        status = client.get(BASE + "/setup").raise_for_status().json()
        if not status["installing"]:
            return status
        time.sleep(0.02)
    pytest.fail("Synthetic install did not finish")


def test_protected_setup_and_explicit_version_confirmation(client):
    key = client.headers["X-JobAgent-Key"]
    del client.headers["X-JobAgent-Key"]
    assert client.get(BASE + "/setup").status_code == 401
    assert client.get(BASE + "/updates").status_code == 401
    assert client.post(BASE + "/install", json={"confirm": True, "version": VERSION}).status_code == 401
    client.headers["X-JobAgent-Key"] = key
    assert client.post(BASE + "/install", json={"confirm": True, "version": VERSION},
                       headers={"Origin": "https://example.org"}).status_code == 403
    assert client.post(BASE + "/install", json={"confirm": False, "version": VERSION}).status_code == 422
    assert client.post(BASE + "/install", json={"confirm": True, "version": "latest"}).status_code == 422
    assert client.post(BASE + "/install", json={"confirm": True, "version": VERSION, "package": "anything"}).status_code == 422
    assert not client.app.state.codex_setup.running


def test_missing_cli_install_dedicated_and_login_command(client, tmp_path, monkeypatch):
    provider, _, probes = synthetic_setup(client, tmp_path, monkeypatch)
    status = client.get(BASE + "/setup").raise_for_status().json()
    assert status["connection"] == "missing" and status["can_install"]
    assert status["supported_version"] == VERSION and not status["login_command"]
    assert not provider.install_root.exists()
    installed = []

    async def fake_install(npm, stage):
        installed.append((npm, stage))
        await asyncio.sleep(0.12)
        binary = stage / "node_modules" / ".bin" / "codex"
        binary.parent.mkdir(parents=True)
        binary.write_text("synthetic")
        binary.chmod(0o700)

    monkeypatch.setattr(setup, "install_npm", fake_install)
    assert client.post(BASE + "/install", json={"confirm": True, "version": VERSION}).status_code == 202
    assert client.post(BASE + "/install", json={"confirm": True, "version": VERSION}).status_code == 409
    during = client.get(BASE + "/setup").json()
    assert during["installing"] and during["connection"] == "busy"
    result = completed(client)
    assert result["connection"] == "login_required" and result["installed_version"] == VERSION
    assert result["stage"] == "Installation complete" and len(installed) == 1
    assert provider.binary == str(provider.managed_binary)
    assert provider.managed_binary.is_file() and not provider.home.exists()
    assert "forced_login_method" in result["login_command"] and "CODEX_HOME" in result["login_command"]
    assert "dummy-secret" not in json.dumps(result)
    assert all(arg[1:] == ["--version"] for arg in probes)


def test_login_status_and_insecure_auth_never_read_credentials(client, tmp_path, monkeypatch):
    provider, _, probes = synthetic_setup(client, tmp_path, monkeypatch, VERSION)
    assert client.get(BASE + "/setup").json()["connection"] == "login_required"
    provider.home.mkdir(mode=0o700)
    auth = provider.home / "auth.json"
    auth.write_text("sensitive imaginary token")
    auth.chmod(0o644)
    bad = client.get(BASE + "/setup").json()
    assert bad["connection"] == "unsafe_auth"
    assert not any(arg[1:] == ["login", "status"] for arg in probes)
    auth.chmod(0o600)
    good = client.get(BASE + "/setup").json()
    assert good["connection"] == "ready" and "sensitive imaginary token" not in json.dumps(good)
    assert any(arg[1:] == ["login", "status"] for arg in probes)


def test_existing_cli_is_not_replaced_by_isolated_installer(client, tmp_path, monkeypatch):
    provider, bin_dir, _ = synthetic_setup(client, tmp_path, monkeypatch, "0.178.0")
    status = client.get(BASE + "/setup").json()
    assert status["connection"] == "unsupported" and not status["can_install"]
    async def forbidden(*args):
        pytest.fail("Must not install a second copy")
    monkeypatch.setattr(setup, "install_npm", forbidden)
    client.post(BASE + "/install", json={"confirm": True, "version": VERSION}).raise_for_status()
    assert completed(client)["stage"] == "Installation failed"
    assert provider.binary == str(bin_dir / "codex")
    assert (bin_dir / "codex").read_text() == "fake" and not provider.managed_prefix.exists()


def test_custom_override_and_legacy_path(client, tmp_path, monkeypatch):
    provider, bin_dir, _ = synthetic_setup(client, tmp_path, monkeypatch, "0.178.0")
    provider.explicit_binary = str(bin_dir / "codex")
    assert provider.custom_override
    assert client.get(BASE + "/setup").json()["can_install"] is False
    provider.explicit_binary = str(provider.legacy_binary)
    assert not provider.custom_override
    assert not client.get(BASE + "/setup").json()["can_install"]


def test_working_path_cli_takes_precedence_over_unconfigured_legacy_path(client, tmp_path, monkeypatch):
    provider, bin_dir, _ = synthetic_setup(client, tmp_path, monkeypatch, VERSION)
    legacy = provider.legacy_binary
    legacy.parent.mkdir(parents=True)
    legacy.write_text("legacy")
    legacy.chmod(0o700)
    status = client.get(BASE + "/setup").json()
    assert provider.binary == str(bin_dir / "codex")
    assert status["installed_version"] == VERSION and status["can_install"] is False


def test_latest_registry_fixed_url_no_credentials(client, monkeypatch):
    def respond(req):
        assert str(req.url) == setup.LATEST_URL
        assert req.method == "GET" and "Authorization" not in req.headers
        return httpx.Response(200, json={"name": "@openai/codex", "version": "999.0.0"})
    factory = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: factory(transport=httpx.MockTransport(respond), **kw))
    result = client.get(BASE + "/updates").raise_for_status().json()
    assert result == {"latest_version": "999.0.0", "newer_release": True, "supported_version": VERSION}


def test_npm_command_sanitized_fixed_and_no_shell(tmp_path, monkeypatch):
    monkeypatch.setenv("NPM_TOKEN", "not inherited")
    monkeypatch.setenv("OPENAI_API_KEY", "not inherited")
    captured = []

    class FakeProcess:
        returncode = 0
        async def wait(self):
            return 0

    async def fake_exec(*args, **kwargs):
        captured.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    asyncio.run(setup.install_npm("/usr/bin/npm", tmp_path))
    args, kw = captured[0]
    assert args[:4] == ("/usr/bin/npm", "install", "--prefix", str(tmp_path))
    assert "--ignore-scripts" in args and "--include=optional" in args and args[-1] == "@openai/codex@" + VERSION
    assert setup.REGISTRY in args and kw["cwd"] == tmp_path
    assert args[args.index("--userconfig")+1] != args[args.index("--globalconfig")+1]
    assert "NPM_TOKEN" not in kw["env"] and "OPENAI_API_KEY" not in kw["env"]
    assert kw["stdout"] == asyncio.subprocess.DEVNULL and kw["stderr"] == asyncio.subprocess.DEVNULL


def test_display_caches_only_node_tools_and_refreshes_changed_executable(client, tmp_path, monkeypatch):
    provider, bin_dir, probes = synthetic_setup(client, tmp_path, monkeypatch, VERSION)
    provider.home.mkdir(mode=0o700)
    auth = provider.home / "auth.json"
    auth.write_text("fictional")
    auth.chmod(0o600)
    for _ in range(10):
        assert client.get(BASE + "/setup").json()["connection"] == "ready"
    # 10 status views: Node/npm inspected once, exact CLI version and login every time.
    assert sum(Path(args[0]).name in {"node", "npm"} for args in probes) == 2
    assert sum(args[1:] == ["login", "status"] for args in probes) == 10
    auth.chmod(0o644)
    assert client.get(BASE + "/setup").json()["connection"] == "unsafe_auth"
    assert sum(args[1:] == ["login", "status"] for args in probes) == 10
    assert client.get(BASE + "/setup?refresh=true").is_success
    assert sum(Path(args[0]).name in {"node", "npm"} for args in probes) == 4
    (bin_dir / "npm").write_text("changed executable")
    assert client.get(BASE + "/setup").is_success
    assert sum(Path(args[0]).name in {"node", "npm"} for args in probes) == 6


def test_install_rechecks_node_tools_even_after_cached_ready_status(client, tmp_path, monkeypatch):
    provider, _, _ = synthetic_setup(client, tmp_path, monkeypatch)
    assert client.get(BASE + "/setup").json()["can_install"]

    async def unavailable_tools(binary, pattern):
        return None

    monkeypatch.setattr(setup, "local_version", unavailable_tools)
    # A stale display cache cannot authorize installation after prerequisites changed.
    called = []
    async def forbidden_install(*args):
        called.append(args)
    monkeypatch.setattr(setup, "install_npm", forbidden_install)
    assert client.post(BASE + "/install", json={"confirm": True, "version": VERSION}).status_code == 202
    result = completed(client)
    assert result["stage"] == "Installation failed" and not called
    assert not provider.install_root.exists()

def test_older_cli_node_20_can_use_normal_update_instructions(client, tmp_path, monkeypatch):
    provider, _, probes = synthetic_setup(client, tmp_path, monkeypatch, "0.173.0", "20.20.2", "10.8.2")
    status = client.get(BASE + "/setup").raise_for_status().json()
    assert status["installed_version"] == "0.173.0" and status["supported_version"] == VERSION
    assert status["node_version"] == "20.20.2" and not status["requires_node"]
    assert status["connection"] == "unsupported" and not status["can_install"]
    assert status["install_blocker"] == "existing_cli" and status["update_blocker"] == "not_npm"
    assert not provider.install_root.exists()
    assert all(arg[1:] == ["--version"] for arg in probes)


def test_updates_same_global_npm_cli_after_confirmation(client, tmp_path, monkeypatch):
    provider, bin_dir, _ = synthetic_setup(client, tmp_path, monkeypatch, "0.173.0", "20.20.2", "10.8.2")
    prefix = tmp_path / "npm-global"
    package = prefix / "lib/node_modules/@openai/codex"
    executable = package / "bin/codex.js"
    executable.parent.mkdir(parents=True)
    executable.write_text("synthetic wrapper")
    executable.chmod(0o700)
    metadata = package / "package.json"
    metadata.write_text(json.dumps({"name":"@openai/codex", "version":"0.173.0"}))
    (prefix / "bin").mkdir()
    actual = prefix / "bin/codex"
    actual.symlink_to(executable)
    monkeypatch.setenv("PATH", str(prefix / "bin") + ":" + str(bin_dir))
    installed = ["0.173.0"]
    calls = []

    async def fake_run(args, cwd, env, **kw):
        name = Path(args[0]).name
        assert args[1:] == ["--version"]
        return {"node":b"v20.20.2","npm":b"10.8.2","codex":f"codex-cli {installed[0]}".encode()}[name]

    async def latest():
        return "0.180.0"

    async def fake_update(npm, destination, version):
        calls.append((npm,destination,version))
        installed[0] = version
        metadata.write_text(json.dumps({"name":"@openai/codex", "version":version}))

    monkeypatch.setattr(setup, "run", fake_run)
    monkeypatch.setattr(setup, "registry_latest", latest)
    monkeypatch.setattr(setup, "update_global_npm", fake_update)
    status = client.get(BASE + "/setup").raise_for_status().json()
    assert status["can_update_existing"] and status["cli_path"] == str(actual)
    assert client.post(BASE+"/update", json={"confirm":False,"version":"0.180.0"}).status_code==422
    assert not calls
    client.post(BASE+"/update", json={"confirm":True,"version":"0.180.0"}).raise_for_status()
    result=completed(client)
    assert calls == [(str(bin_dir/"npm"),prefix,"0.180.0")]
    assert result["installed_version"]=="0.180.0" and result["connection"]=="unsupported"
    assert provider.binary==str(actual) and not provider.install_root.exists()
    assert result["stage"]=="Codex CLI update complete"


def test_unknown_install_method_never_runs_an_update(client, tmp_path, monkeypatch):
    provider, _, _ = synthetic_setup(client, tmp_path, monkeypatch, "0.173.0")
    assert not client.get(BASE+"/setup").json()["can_update_existing"]
    async def forbidden(*args):
        pytest.fail("Unverified installation must not be updated")
    monkeypatch.setattr(setup, "update_global_npm", forbidden)
    client.post(BASE+"/update", json={"confirm":True,"version":VERSION}).raise_for_status()
    assert completed(client)["stage"]=="Codex CLI update failed"
    assert not provider.install_root.exists()


def test_global_update_command_uses_exact_prefix_and_no_inherited_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY","dummy")
    captured=[]
    class Process:
        returncode=0
        async def wait(self): return 0
    async def create(*args,**kwargs):
        captured.append((args,kwargs)); return Process()
    monkeypatch.setattr(asyncio,"create_subprocess_exec",create)
    asyncio.run(setup.update_global_npm("/fake/npm",tmp_path,"0.180.0"))
    args,kw=captured[0]
    assert args[:5]==("/fake/npm","install","--global","--prefix",str(tmp_path))
    assert args[-1]=="@openai/codex@0.180.0" and "--ignore-scripts" in args
    assert "OPENAI_API_KEY" not in kw["env"]
    assert args[args.index("--userconfig")+1] != args[args.index("--globalconfig")+1]
