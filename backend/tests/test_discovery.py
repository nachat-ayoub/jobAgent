import asyncio
import time
from datetime import UTC, datetime
import httpx
import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.discovery.models import Search, SourceLimit
from app.discovery.rules import Config, normalize
from app.discovery import tavily
from test_profile import client, directory, local, authorize, save

BASE = "/api/profile/discovery"
ROW = {
    "id": "synthetic",
    "title": "Stage PFE développeur backend",
    "company": "Synthetic employer",
    "location": "Casablanca, Maroc",
    "date_posted": str(datetime.now(UTC).date()),
    "job_url": "https://example.org/jobs/1?utm_source=test",
    "description": "<p>Python · 6 mois</p>",
    "plain": "Python · 6 mois",
}


def finish(c):
    for _ in range(100):
        row = c.get(BASE + "/searches").json()[0]
        if row["status"] != "running":
            return row
        time.sleep(0.01)
    pytest.fail("Search did not finish")


def enable_index(client):
    tavily.atomic_private(client.app.state.discovery.workspace / tavily.KEY_FILE, "tvly-syntheticKey12345")


def test_api_discovery(client):
    enable_index(client)
    assert save(client, "skill", "Python").is_success
    assert save(client, "destination", "Morocco").is_success
    cfg = client.get(BASE + "/config").json()
    assert cfg["defaults"]["location"] == "Morocco" and cfg["skills"] == ["Python"]

    async def mocked(source, config):
        if source == "himalayas":
            return {"error": "Source returned HTTP 429", "cooldown": 120}
        return {"rows": [ROW, ROW, ROW | {"job_url": "javascript:invalid"}]}

    client.app.state.discovery.fetch = mocked
    config = cfg["defaults"] | {
        "keywords": ["Stage PFE"],
        "locations": ["Morocco"],
        "sources": ["linkedin", "himalayas"],
    }
    assert client.post(BASE + "/searches", json=config).status_code == 202
    r = finish(client)
    assert r["status"] == "partial" and r["reports"][0] == {
        "source": "linkedin",
        "keyword": "Stage PFE",
        "location": "Morocco",
        "distinct": 1, "relevant": 1,
        "seen": 3,
        "added": 1,
        "existing": 1,
        "filtered": 1,
        "rejections": {"duplicate": 1, "missing_fields": 1},
    }
    job = client.get(
        BASE + "/jobs", params={"q": "backend", "location": "Casa"}
    ).json()["items"][0]
    assert job["skills"] == ["Python"] and job["priority"] > 0
    assert job["availability"] == "unverified" and job["last_seen"] and job["availability_verified_at"] is None
    path = BASE + f"/jobs/{job['id']}"
    assert client.post(path + "/availability", json={"unavailable": True}).json()["availability"] == "closed"
    assert client.get(path).json()["availability"] == "closed"
    assert client.post(path + "/availability", json={"unavailable": False}).json()["availability"] == "open"

    path = BASE + "/jobs/" + str(job["id"])
    assert client.get(path).json()["original_description"] == ROW["description"]
    assert client.post(path + "/state", json={"state": "shortlisted"}).is_success
    assert client.get(BASE + "/jobs?state=shortlisted").json()["total"] == 1
    assert client.get(BASE + "/jobs?page=2").json()["items"] == []
    assert client.post(BASE + "/searches", json=config).status_code == 202
    queued = client.get(BASE + "/searches").json()[0]
    assert queued["status"] == "running"
    assert (
        client.get(BASE + "/sources").json()["himalayas"]["available"] > time.time()
    )
    assert client.post(f"{BASE}/searches/{queued['id']}/cancel", json={}).is_success
    with Session(client.app.state.engine) as db, db.begin():
        db.execute(delete(SourceLimit))
    client.post(BASE + "/searches", json=config)
    assert finish(client)["reports"][0]["added"] == 0
    assert client.get(path).json()["state"] == "shortlisted"
    client.post(path + "/state", json={"state": "dismissed"})
    assert client.get(BASE + "/stats").json()["relevant"] == 0


def test_cancel_and_recovery(directory):
    with local(directory) as c:
        authorize(c, directory)

        async def slow(*args):
            await asyncio.sleep(20)

        c.app.state.discovery.fetch = slow
        key = c.post(BASE + "/searches", json={}).json()["id"]
        assert c.post(BASE + "/searches", json={}).status_code == 409
        assert c.post(f"{BASE}/searches/{key}/cancel", json={}).is_success
        assert finish(c)["status"] == "cancelled"
        with Session(c.app.state.engine) as db, db.begin():
            db.add(
                Search(
                    started=datetime.now(UTC), status="running", config={}, reports=[]
                )
            )
    with local(directory) as c:
        authorize(c, directory)
        assert finish(c)["status"] == "interrupted"


def test_validation(client):
    assert (
        client.post(BASE + "/searches", json={"sources": ["linkedin"]}).status_code
        == 422
    )
    assert client.post(BASE + "/searches", json={"sources": []}).status_code == 422
    assert client.get(BASE + "/jobs?size=5000").status_code == 422
    del client.headers["X-JobAgent-Key"]
    assert client.get(BASE + "/config").status_code == 401
    assert client.post(BASE + "/searches", json={}).status_code == 401


@pytest.mark.parametrize(
    "params",
    [
        {"days": 1},
        {"kind": "apprenticeship"},
        {"skill": "Java"},
        {"location": "France"},
        {"months": 4},
    ],
)
def test_filters(params):
    cfg = Config(**({"location": "Morocco"} | params))
    assert (
        normalize(
            ROW | {"date_posted": "2001-01-01"} if "days" in params else ROW, cfg, []
        )
        is None
    )


def test_saved_queries_and_manual_links(directory):
    with local(directory) as c:
        authorize(c, directory)
        save(c, "framework", "FastAPI")
        defaults = c.get(BASE + "/config").json()["defaults"]
        assert "Backend Developer Intern" in defaults["keywords"]
        assert defaults["locations"][:3] == ["Morocco", "France", "Remote"]
        body = {"name": "Morocco and remote", "config": defaults}
        saved = c.post(BASE + "/presets", json=body)
        assert saved.status_code == 201
        assert c.post(BASE + "/presets", json=body).status_code == 409
        assert (
            c.post(
                BASE + "/presets", json=body | {"config": {"keywords": [" "]}}
            ).status_code
            == 422
        )
        for url in [
            "javascript:alert(1)",
            "https://user:pass@example.org/a",
            "file:///tmp/x",
        ]:
            assert c.post(BASE + "/jobs/manual", json={"url": url}).status_code == 422
        link = "https://example.org/job/manual"
        result = c.post(
            BASE + "/jobs/manual", json={"url": link + "?utm_source=test"}
        ).json()
        assert result["created"]
        c.post(f"{BASE}/jobs/{result['id']}/state", json={"state": "shortlisted"})
        assert c.post(BASE + "/jobs/manual", json={"url": link}).json() == result | {
            "created": False
        }
    with local(directory) as c:
        authorize(c, directory)
        assert c.get(f"{BASE}/jobs/{result['id']}").json()["state"] == "shortlisted"
        preset = c.get(BASE + "/presets").json()[0]
        assert preset["config"] == defaults
        assert c.post(f"{BASE}/presets/{preset['id']}/remove", json={}).is_success
        assert c.get(BASE + "/presets").json() == []


def test_query_api_dispatch_and_retry_after(client, monkeypatch):
    from types import SimpleNamespace

    enable_index(client)
    clock = [time.time()]
    monkeypatch.setattr(
        "app.discovery.service.time", SimpleNamespace(time=lambda: clock[0])
    )
    calls = []

    async def fake(source, cfg):
        calls.append((source, cfg.keyword, cfg.location, clock[0]))
        if len(calls) == 1:
            return {
                "error": "HTTP 429: provider rate limit",
                "cooldown": 90,
                "rate_limited": True,
            }
        return {"rows": [ROW]}

    client.app.state.discovery.fetch = fake
    client.post(
        BASE + "/searches",
        json=dict(
            sources=["himalayas", "indeed"],
            keywords=["stage", "backend"],
            locations=["Morocco", "Remote"],
            days=0,
        ),
    )
    # Advance a virtual provider clock only after a different board has been served.
    for _ in range(200):
        if len(calls) >= 2:
            break
        time.sleep(0.01)
    assert [c[0] for c in calls[:2]] == ["himalayas", "indeed"]
    assert client.get(BASE + "/sources").json()["himalayas"]["available"] == clock[0] + 90
    # Interrupt this waiter and exercise the remaining combinations using a fresh
    # run with an advancing clock. Real waits are covered by the queue-resume test.
    key = client.get(BASE + "/searches").json()[0]["id"]
    assert client.post(f"{BASE}/searches/{key}/cancel", json={}).is_success

    def advance():
        clock[0] += 120
        return clock[0]

    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=advance))
    calls.clear()
    client.post(
        BASE + "/searches",
        json=dict(
            sources=["himalayas"],
            keywords=["stage", "backend"],
            locations=["Morocco", "Remote"],
            days=0,
        ),
    )
    run = finish(client)
    assert run["status"] == "completed" and len(run["reports"]) == 4
    assert [(k, loc) for _, k, loc, _ in calls] == [
        ("stage", "Morocco"),
        ("stage", "Morocco"),
        ("backend", "Morocco"),
        ("stage", "Remote"),
        ("backend", "Remote"),
    ]
    assert sum(r["distinct"] for r in run["reports"]) == 1


def test_discovery_resumes_unfinished_units_without_replaying_completed_queries(client):
    enable_index(client)
    from datetime import UTC, datetime

    cfg = Config(sources=["linkedin"], keywords=["Stage PFE","backend"], locations=["Morocco"])
    completed = {"source":"linkedin","keyword":"Stage PFE","location":"Morocco","added":0}
    with Session(client.app.state.engine) as db, db.begin():
        row = Search(started=datetime.now(UTC), config=cfg.model_dump(), reports=[completed], status="paused")
        db.add(row)
        db.flush()
        key = row.id
    calls = []
    async def fetch(_, config):
        calls.append(config.keyword)
        return {"rows":[ROW]}
    client.app.state.discovery.fetch = fetch
    assert client.post(f"{BASE}/searches/{key}/resume",json={}).raise_for_status().json()["id"] == key
    result = finish(client)
    assert result["status"] == "completed" and len(result["reports"]) == 2
    assert calls == ["backend software developer"]


def test_manual_linkedin_lead_completes_existing_canonical_listing(client):
    path = BASE + "/jobs/manual"
    initial = client.post(path,json={"url":"https://www.linkedin.com/jobs/view/example-12345/?trackingId=secret"}).raise_for_status().json()
    new = client.post(path,json={"url":"https://linkedin.com/jobs/view/12345", "title":"Backend internship",
        "company":"Synthetic Lab","location":"Casablanca, Morocco","description":"Python API work.",
        "published":datetime.now(UTC).date().isoformat()}).raise_for_status().json()
    assert initial["id"] == new["id"] and not new["created"]
    details = client.get(f"{BASE}/jobs/{initial['id']}").json()
    assert details["description"] == "Python API work." and details["source"] == "linkedin-manual"


def test_resume_provider_cursor_keeps_results_and_deduplicates(client):
    cfg = Config(sources=["himalayas"], keywords=["stage"], locations=["Morocco"], days=0, limit=100)
    with Session(client.app.state.engine) as db, db.begin():
        from app.discovery.service import record_batch
        row = Search(started=datetime.now(UTC), config=cfg.model_dump(), reports=[], status="paused")
        db.add(row)
        db.flush()
        unit = cfg.model_copy(update={"location": "Morocco", "keyword": "stage"})
        record_batch(db, row, "himalayas", unit, {"rows": [ROW], "next_offset": 20}, [], set())
        key = row.id

    calls = []

    async def next_page(source, config):
        calls.append((source, config._page_offset))
        return {"rows": [ROW, ROW | {"id": "page-two", "title": "Stage PFE backend page two",
                                     "job_url": "https://example.org/jobs/2"}]}

    client.app.state.discovery.fetch = next_page
    assert client.post(f"{BASE}/searches/{key}/resume", json={}).is_success
    run = finish(client)
    assert run["status"] == "completed" and calls == [("himalayas", 20)]
    report, = run["reports"]
    assert report["pages"] == 2 and report["added"] == 2 and report["distinct"] == 2
    assert report["rejections"]["duplicate"] == 1 and "next_offset" not in report
    assert "job_ids" not in report


def test_paging_budget_reports_partial_results(client, monkeypatch):
    from types import SimpleNamespace

    clock = [datetime.now(UTC).timestamp()]
    calls = []

    def advance():
        clock[0] += 120
        return clock[0]

    async def fake(source, cfg):
        calls.append(cfg._page_offset)
        return {"rows": [ROW | {"location": "Paris, France"}], "next_offset": cfg._page_offset + 20}

    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=advance))
    client.app.state.discovery.fetch = fake
    client.post(BASE + "/searches", json={"sources": ["himalayas"], "location": "Morocco", "limit": 100}).raise_for_status()
    run = finish(client)
    assert run["status"] == "partial"
    assert calls == list(range(0, 160, 20))
    report, = run["reports"]
    assert report["pages"] == 8 and report["filtered"] == 8
    assert report["limit_reason"] == "Provider page budget reached" and "next_offset" not in report


def test_overview_metrics_use_local_search_and_source_records(client):
    from app.agent.models import Control
    from app.discovery.service import record_batch

    cfg = Config(location="Morocco", days=0, sources=["himalayas"])
    with Session(client.app.state.engine) as db, db.begin():
        report = Search(started=datetime.now(UTC), status="completed", config=cfg.model_dump(), reports=[])
        db.add(report)
        db.flush()
        record_batch(db, report, "himalayas", cfg, {"rows": [ROW]}, [], set())
        policy = db.get_one(Control, 1)
        policy.policy = {**policy.policy, "timezone": "UTC"}
    values = client.get(BASE + "/stats").raise_for_status().json()
    assert values["today"] == 1
    assert values["activity"][-1] == {"date": datetime.now(UTC).date().isoformat(), "searches": 1, "added": 1}
    assert values["sources"] == [{"label": "Himalayas", "count": 1}]
    assert values["review"] == 1 and values["strong"] == 0
