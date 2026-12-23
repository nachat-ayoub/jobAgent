"""Owner-confirmed local Ollama pull and activation tests; no real downloads."""
import asyncio
import json
import time

import httpx
import pytest

from app.matching.provider import Preference
from test_profile import authorize, directory, local

PATH = "/api/profile/settings/ollama"
PROVIDER = "/api/profile/discovery/agent/provider"


def poll(client, state, timeout=4):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        result = client.get(PATH).raise_for_status().json()
        if result["pull"] and result["pull"]["state"] == state:
            return result
        time.sleep(0.02)
    raise AssertionError(f"Expected {state}: {result}")


@pytest.fixture
def server(monkeypatch):
    values = dict(models=[], calls=[], mode="success", closed=False, metadata={})
    class Stream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"status":"pulling manifest"}\n{"status":"pulling blob","completed":5,"total":10}\n'
            if values["mode"] == "pause":
                await asyncio.Event().wait()
            elif values["mode"] == "malformed":
                yield b"invalid-json\n"
            else:
                values["models"].append("qwen3:0.6b")
                yield b'{"status":"success"}\n'

        async def aclose(self):
            values["closed"] = True

    async def respond(req):
        assert req.url.host == "127.0.0.1" and req.url.port == 11434
        values["calls"].append((req.method, req.url.path))
        if req.url.path == "/api/tags":
            if values["mode"] == "unreachable":
                raise httpx.ConnectError("offline", request=req)
            return httpx.Response(200, json={"models": [
                *({"name": name} for name in values["models"]),
                {"name": "qwen3:1.7b", "remote_host": "external.test"},
                {"name": "some:cloud"},
            ]})
        if req.url.path == "/api/show":
            assert req.method == "POST"
            name = json.loads(req.content)["model"]
            return httpx.Response(200, json=values["metadata"].get(name, {"capabilities": ["completion"]}))
        assert req.url.path == "/api/pull" and req.method == "POST"
        assert json.loads(req.content) == {"model": "qwen3:0.6b", "stream": True, "insecure": False}
        if values["mode"] == "redirect":
            return httpx.Response(302, headers={"Location": "https://external.test"})
        return httpx.Response(200, stream=Stream())

    factory = httpx.AsyncClient
    def client(**kw):
        assert kw["trust_env"] is False
        return factory(transport=httpx.MockTransport(respond), **kw)
    monkeypatch.setattr(httpx, "AsyncClient", client)
    return values


def test_pull_is_explicit_local_only_and_selection_persists(directory, server):
    with local(directory) as client:
        assert client.get(PATH).status_code == 401
        assert client.post(PATH + "/pull", json={"model": "qwen3:0.6b"}).status_code == 401
        assert server["calls"] == []
        authorize(client, directory)
        assert client.get(PATH).json()["installed"] == []
        assert all(path == "/api/tags" for _, path in server["calls"])
        assert client.post(PATH + "/pull", json={"model": "qwen3:0.6b"}, headers={"Origin": "https://external.test"}).status_code == 403
        for body in [{"model": "qwen3:cloud"}, {"model": "some/remote"}, {"model": "qwen3:0.6b", "url": "external.test"}]:
            assert client.post(PATH + "/pull", json=body).status_code == 422
        assert client.post(PATH + "/select", json={"model": "qwen3:1.7b"}).status_code == 409
        assert client.post(PATH + "/pull", json={"model": "qwen3:0.6b"}).status_code == 202
        finished = poll(client, "complete")
        assert finished["installed"] == ["qwen3:0.6b"] and finished["provider"] == "template"
        assert client.get(PROVIDER).json()["provider"] == "template"
        assert client.post(PATH + "/pull", json={"model": "qwen3:0.6b"}).status_code == 409
        assert client.post(PATH + "/select", json={"model": "qwen3:0.6b"}).json()["provider"] == "ollama"
        assert Preference.read(directory).ollama_model == "qwen3:0.6b"
        assert client.post(PROVIDER, json={"provider": "template"}).json()["ollama_model"] == "qwen3:0.6b"
        assert client.post(PROVIDER, json={"provider": "ollama", "ollama_model": "qwen3:1.7b"}).status_code == 422
        assert server["calls"].count(("POST", "/api/pull")) == 1
    with local(directory) as client:
        authorize(client, directory)
        assert client.get(PATH).json()["configured_model"] == "qwen3:0.6b"
        assert client.get(PROVIDER).json()["provider"] == "template"


def test_cancel_closes_stream_and_releases_model_lock(directory, server):
    server["mode"] = "pause"
    with local(directory) as client:
        authorize(client, directory)
        assert client.post(PATH + "/pull", json={"model": "qwen3:0.6b"}).status_code == 202
        pending = poll(client, "downloading")
        assert pending["busy"]
        assert client.post(PATH + "/pull", json={"model": "qwen3:1.7b"}).status_code == 409
        assert client.post(PROVIDER, json={"provider": "ollama"}).status_code == 409
        assert client.post(PATH + "/cancel", json={}).is_success
        result = poll(client, "cancelled")
        assert not result["busy"] and server["closed"] and result["provider"] == "template"


@pytest.mark.parametrize("mode", ["redirect", "malformed", "unreachable"])
def test_setup_errors_fail_closed(directory, server, mode):
    server["mode"] = mode
    with local(directory) as client:
        authorize(client, directory)
        response = client.post(PATH + "/pull", json={"model": "qwen3:0.6b"})
        if mode == "unreachable":
            assert response.status_code == 503 and not client.get(PATH).json()["reachable"]
        else:
            assert response.status_code == 202
            assert not poll(client, "failed")["busy"]
        assert client.get(PROVIDER).json()["provider"] == "template"

def test_transfer_deduplicates_layers_and_estimates_only_measured_bytes(monkeypatch):
    from app.matching import ollama_setup
    now = [0.0]
    monkeypatch.setattr(ollama_setup.time, "monotonic", lambda: now[0])
    transfer = ollama_setup.Transfer()
    one, two = "sha256:" + "a" * 64, "sha256:" + "b" * 64
    transfer.record(one, 100, 500)  # Initial cached bytes not included in throughput.
    transfer.record(two, 200, 1000)
    assert transfer.counts()["known_completed"] == 300
    now[0] = 1
    transfer.record(one, 200, 500)
    transfer.record(one, 200, 500)  # Duplicate status.
    assert transfer.counts()["known_completed"] == 400
    assert transfer.counts()["eta_seconds"] is None
    now[0] = 3
    transfer.record(two, 300, 1000)
    now[0] = 5
    transfer.record(one, 300, 500)
    counts = transfer.counts()
    assert counts == dict(known_completed=600, known_total=1500, elapsed_seconds=5, eta_seconds=18)


def test_status_inventory_shared_and_refresh_selection_recheck(directory, server):
    with local(directory) as client:
        authorize(client, directory)
        assert client.get(PATH).json()["installed"] == []
        for _ in range(19):
            assert client.get(PATH).json()["installed"] == []
        assert server["calls"].count(("GET", "/api/tags")) == 1
        server["models"] = ["qwen3:0.6b"]
        assert client.get(PATH + "?refresh=true").json()["installed"] == ["qwen3:0.6b"]
        assert server["calls"].count(("GET", "/api/tags")) == 2
        server["models"] = []
        assert client.post(PATH + "/select", json={"model": "qwen3:0.6b"}).status_code == 409
        assert server["calls"].count(("GET", "/api/tags")) == 3
        assert client.get(PATH).json()["installed"] == []


def test_generation_never_uses_cached_model_inventory(monkeypatch):
    from app.matching.provider import Ollama, Unavailable
    adapter = Ollama()
    adapter.model = "qwen3:0.6b"
    calls = []
    rows = [{"name": adapter.model}]

    async def request(route, body=None):
        calls.append(route)
        assert route == "/api/tags"  # no inference must be reached
        return {"models": rows}

    monkeypatch.setattr(adapter, "request", request)

    async def exercise():
        assert await adapter.available()
        assert await adapter.available()
        assert calls == ["/api/tags"]
        rows[0] = {"name": adapter.model, "remote_host": "external.test"}
        with pytest.raises(Unavailable):
            await adapter.select({"facts": [[1, "synthetic"]]})
        assert not await adapter.available()
        assert calls == ["/api/tags", "/api/tags"]

    asyncio.run(exercise())


def test_selects_any_verified_installed_local_chat_model(directory, server):
    server["models"] = ["custom/llama:small", "all-minilm:latest", "renamed-remote:latest", "gemma:cloud"]
    server["metadata"] = {
        "all-minilm:latest": {"capabilities": ["embedding"]},
        "renamed-remote:latest": {"remote_host": "https://external.test", "capabilities": ["completion"]},
    }
    with local(directory) as client:
        authorize(client, directory)
        status = client.get(PATH).raise_for_status().json()
        assert "custom/llama:small" in status["installed"] and "gemma:cloud" not in status["installed"]
        for model in ["all-minilm:latest", "renamed-remote:latest", "gemma:cloud", "https://external.test/model", "../secret"]:
            assert client.post(PATH + "/select", json={"model": model}).status_code == 422
        assert client.post(PATH + "/select", json={"model": "not-installed:latest"}).status_code == 409
        assert client.post(PATH + "/pull", json={"model": "custom/llama:small"}).status_code == 422
        chosen = client.post(PATH + "/select", json={"model": "custom/llama:small"}).raise_for_status().json()
        assert chosen == {"provider": "ollama", "ollama_model": "custom/llama:small"}
        assert client.get(PATH).json()["configured_model"] == "custom/llama:small"
        assert all(path in {"/api/tags", "/api/show"} for _, path in server["calls"])
        assert Preference.read(directory).ollama_model == "custom/llama:small"
    with local(directory) as client:
        authorize(client, directory)
        assert client.get(PATH).json()["configured_model"] == "custom/llama:small"


def test_custom_generation_rechecks_local_metadata_before_profile_data(monkeypatch):
    from app.matching.provider import Ollama, Unavailable
    adapter = Ollama()
    adapter.model = "custom/llama:small"
    calls = []
    remote = False

    async def request(route, body=None):
        calls.append((route, body))
        if route == "/api/tags":
            return {"models": [{"name": adapter.model}]}
        if route == "/api/show":
            return {"capabilities": ["completion"], **({"remote_model": "example:cloud"} if remote else {})}
        assert route == "/api/chat" and body["model"] == adapter.model and "think" not in body
        return {"done": True, "message": {"content": '{"fact_ids":[1]}'}}

    monkeypatch.setattr(adapter, "request", request)

    async def exercise():
        nonlocal remote
        assert await adapter.select({"facts": [[1, "synthetic"]]}) == [1]
        assert [path for path, _ in calls] == ["/api/tags", "/api/show", "/api/chat"]
        remote = True
        with pytest.raises(Unavailable):
            await adapter.select({"facts": [[1, "synthetic"]]})
        assert [path for path, _ in calls][-2:] == ["/api/tags", "/api/show"]

    asyncio.run(exercise())
