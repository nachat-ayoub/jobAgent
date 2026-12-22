from test_profile import client, directory, local, authorize
from test_discovery import BASE, ROW, finish
from app.discovery.logs import DiscoveryLogs, error_category


def test_source_control_persists_and_skips_requests(directory):
    with local(directory) as c:
        authorize(c, directory)
        assert c.post(BASE + "/sources/arbeitnow/mode", json={"mode": "paused"}).is_success
        assert c.post(BASE + "/sources/screeningpass/mode", json={"mode": "disabled"}).is_success
        assert c.post(BASE + "/sources/unknown/mode", json={"mode": "active"}).status_code == 404
        assert c.post(BASE + "/sources/arbeitnow/mode", json={"mode": "invalid"}).status_code == 422
    with local(directory) as c:
        authorize(c, directory)
        states = c.get(BASE + "/sources").json()
        assert states["arbeitnow"]["mode"] == "paused"
        assert states["screeningpass"]["mode"] == "disabled"
        called = []

        async def fetch(source, config):
            called.append(source)
            return {"rows": [ROW]}

        c.app.state.discovery.fetch = fetch
        assert c.post(BASE + "/searches", json={
            "sources": ["arbeitnow", "screeningpass", "alten"],
            "keywords": ["Stage PFE"], "locations": ["Morocco"],
        }).status_code == 202
        run = finish(c)
        assert run["status"] == "partial"
        assert called == ["alten"]
        assert {r["source"] for r in run["reports"]} == {"arbeitnow", "screeningpass", "alten"}
        assert "Source paused by owner" in [r.get("limit_reason") for r in run["reports"]]
        logs = c.get(BASE + "/logs").json()
        assert logs["cap_bytes"] == 50_000_000
        assert {r["event"] for r in logs["entries"]} >= {
            "search_started", "source_skipped", "request_started", "request_finished", "query_results", "search_finished"
        }
        assert all(row["source"] == "alten" for row in c.get(BASE + "/logs?source=alten").json()["entries"])
        assert c.post(BASE + "/sources/arbeitnow/mode", json={"mode": "active"}).is_success
        assert c.get(BASE + "/sources").json()["arbeitnow"]["mode"] == "active"
        del c.headers["X-JobAgent-Key"]
        assert c.get(BASE + "/logs").status_code == 401
        assert c.post(BASE + "/sources/arbeitnow/mode", json={"mode": "disabled"}).status_code == 401


def test_logs_rotate_under_cap(tmp_path):
    log = DiscoveryLogs(tmp_path, segment_bytes=500)
    for i in range(100):
        log.write("request_finished", source="alten", run=i, status="completed", rows=2)
    files = list(log.root.glob("*.jsonl"))
    assert len(files) == 5
    assert sum(path.stat().st_size for path in files) <= 2500
    assert all(path.stat().st_mode & 0o077 == 0 for path in files)
    latest = log.recent()["entries"]
    assert latest[0]["run"] == 99
    assert all(row["run"] > 0 for row in latest)
    assert error_category({"error": "HTTP 429: test confidential text"}) == "rate_limit"
    assert error_category({"error": "some internal confidential text"}) == "worker_error"


def test_jooble_control_blocks_manual_test(client):
    assert client.post(BASE + "/sources/jooble/mode", json={"mode": "disabled"}).is_success
    result = client.post(BASE + "/sources/jooble/test", json={}).json()
    assert not result["ok"]
    assert result["error"] == "Activate Jooble before testing."
