from datetime import UTC, datetime, timedelta
import httpx
from app.discovery.rules import Config, normalize
from app.discovery.sources import fetch_page
from test_profile import client, directory
from test_discovery import BASE, ROW, finish

def test_junior_duration_and_worldwide_filters():
    base = ROW | {"title": "Junior Backend Engineer", "job_type": "Full-Time Junior",
                  "location": "Worldwide remote", "is_remote": True}
    cfg = Config(kind="junior_fulltime", location="Worldwide remote", keyword="backend")
    assert normalize(base, cfg, [])["contract_kind"] == "junior_fulltime"
    assert normalize(base | {"title": "Senior Backend Engineer"}, cfg, []) is None
    assert normalize(base | {"location": "US only"}, cfg, []) is None
    assert normalize(base, Config(location="Worldwide remote", keyword="backend"), []) is None
    cfg = Config(location="Morocco", minimum_months=4, keyword="backend")
    assert normalize(ROW, cfg, [])
    assert normalize(ROW | {"plain": "Python 3 months"}, cfg, []) is None
    assert normalize(ROW | {"plain": "Python"}, cfg, []) is None
    assert normalize(ROW | {"plain": "Python"}, cfg.model_copy(update={"allow_unknown_duration":True}), [])

def test_jobicy_feed_and_status_with_protected_public_links():
    expires = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    item = {"id": 123, "url":"https://jobicy.com/jobs/example", "jobTitle":"Backend Engineer",
            "companyName":"Synthetic Company", "jobType":["Full-Time"], "jobGeo":"Anywhere",
            "jobLevel":"Entry-Level, Junior", "jobDescription":"<p>Develop APIs with Python.</p>",
            "pubDate":datetime.now(UTC).isoformat(), "expiryDate":expires}
    calls = []
    def responder(request):
        calls.append(request.url.path)
        assert request.url.host == "jobicy.com"
        assert "authorization" not in request.headers
        if request.url.path.endswith("/status"):
            assert request.url.params["ids"] == "44"
            return httpx.Response(200, json={"success":True, "jobs":[{"id":44,"status":"closed"}]})
        return httpx.Response(200,json={"success":True, "hasMore":True,
                                        "jobs":[item, item | {"id":124, "jobGeo":"USA"}, item | {"id":125,"url":"https://example.org/jobs/1"}]})
    cfg = Config(sources=["jobicy"], kind="junior_fulltime", location="Worldwide remote", keyword="backend")
    cfg._status_ids = ["44"]
    with httpx.Client(transport=httpx.MockTransport(responder)) as transport:
        result = fetch_page("jobicy", cfg, transport)
    assert len(result["rows"]) == 1
    fields = normalize(result["rows"][0], cfg, ["Python"])
    assert fields and fields["contract_kind"] == "junior_fulltime"
    assert fields["url"] == item["url"]
    assert result["cooldown"] == 3600 and result["provider_statuses"] == {"44":"closed"}
    assert calls == ["/api/jobs","/api/jobs/status"]
    assert normalize(result["rows"][0] | {"provider_expires_at":(datetime.now(UTC)-timedelta(days=1)).isoformat()}, cfg, []) is None

def test_result_filters(client):
    async def mocked(source, config):
        return {"rows":[ROW]}
    client.app.state.discovery.fetch = mocked
    client.post(BASE+"/searches",json={"sources":["alten"],"keyword":"Stage PFE","location":"Morocco"}).raise_for_status()
    finish(client)
    assert client.get(BASE+"/jobs?min_match=75").json()["total"] == 0
    assert client.get(BASE+"/jobs?max_age=7&hide_duplicates=true").json()["total"] == 1


def test_jobicy_status_and_expiry_excluded_from_active_results(client):
    from sqlalchemy import delete
    from sqlalchemy.orm import Session
    from app.discovery.models import SourceLimit
    expires = (datetime.now(UTC) + timedelta(days=4)).isoformat()
    row = ROW | {"title":"Junior Backend Developer", "job_type":"Full-Time Junior",
                 "job_url":"https://jobicy.com/jobs/synthetic", "id":"44",
                 "location":"Worldwide remote", "is_remote":True,
                 "jobicy_verified":True, "provider_expires_at":expires}
    calls = []
    async def fake(source, config):
        calls.append(config._status_ids)
        return {"rows":[row]} if len(calls) == 1 else {"rows":[], "provider_statuses":{"44":"closed"}}
    client.app.state.discovery.fetch = fake
    config = {"sources":["jobicy"], "keyword":"backend", "location":"Worldwide remote", "kind":"junior_fulltime"}
    client.post(BASE+"/searches",json=config).raise_for_status()
    assert finish(client)["status"] == "completed"
    assert client.get(BASE+"/jobs?relevance=useful").json()["total"] == 1
    with Session(client.app.state.engine) as db, db.begin():
        db.execute(delete(SourceLimit))
    client.post(BASE+"/searches",json=config).raise_for_status()
    assert finish(client)["status"] == "completed"
    assert calls == [[],["44"]]
    assert client.get(BASE+"/jobs?relevance=useful").json()["total"] == 0
    job, = client.get(BASE+"/jobs").json()["items"]
    assert job["availability"] == "closed"


def test_remotive_public_feed_preserves_explicit_remote_eligibility_and_links():
    item = {"id": 123, "url": "https://remotive.com/remote-jobs/software-dev/example-123",
            "title": "Junior Backend Developer", "company_name": "Synthetic company",
            "job_type": "full_time", "candidate_required_location": "Worldwide",
            "publication_date": datetime.now(UTC).isoformat(), "description": "<p>Required: Python.</p>"}
    def responder(request):
        assert request.url.host == "remotive.com"
        assert request.url.params["category"] == "software-dev"
        assert request.url.params["limit"] == "50"
        assert "authorization" not in request.headers
        return httpx.Response(200, json={"jobs": [
            item, item | {"id": 124, "url": "https://remotive.com/remote-jobs/example-124",
                          "candidate_required_location": "USA only"},
            item | {"id": 125, "candidate_required_location": ""},
            item | {"id": 126, "url": "https://example.org/private"},
            item | {"id": 127, "url": "https://remotive.com/remote-jobs/example-127", "publication_date": "invalid"},
        ]})
    config = Config(sources=["remotive"], kind="junior_fulltime", keyword="backend", location="Worldwide remote", days=7)
    with httpx.Client(transport=httpx.MockTransport(responder)) as http:
        response = fetch_page("remotive", config, http)
    assert response["cooldown"] == 21600 and len(response["rows"]) == 3
    accepted = [fields for row in response["rows"] if (fields := normalize(row, config, ["Python"]))]
    only, = accepted
    assert only["url"] == item["url"] and only["contract_kind"] == "junior_fulltime"
    assert only["location"] == "Worldwide" and only["skills"] == ["Python"]


def test_remotive_cooldown_reserved_and_manual_search_pauses(client):
    import time
    from sqlalchemy.orm import Session
    from app.discovery.models import SourceLimit
    row = ROW | {"id": "123", "title": "Junior Backend Developer", "job_type": "full_time",
                 "job_url": "https://remotive.com/remote-jobs/example-123",
                 "location": "Worldwide", "is_remote": True}
    calls = []
    async def mocked(source, config):
        with Session(client.app.state.engine) as db:
            gate = db.get(SourceLimit, source)
            assert gate and gate.available - time.time() > 21500
        calls.append(source)
        return {"rows": [row]}
    client.app.state.discovery.fetch = mocked
    config = {"sources": ["remotive"], "keywords": ["backend", "software"], "locations": ["Worldwide remote"],
              "kind": "junior_fulltime", "days": 7}
    client.post(BASE + "/searches", json=config).raise_for_status()
    assert finish(client)["status"] == "completed" and calls == ["remotive"]
    assert client.get(BASE + "/jobs").json()["total"] == 1
    client.post(BASE + "/searches", json=config).raise_for_status()
    report = finish(client)
    assert report["status"] == "paused" and calls == ["remotive"]
    assert all(r["deferred_until"] > time.time() for r in report["reports"])
    with Session(client.app.state.engine) as db, db.begin():
        db.get(SourceLimit, "remotive").available = 0
    client.post(f"{BASE}/searches/{report['id']}/resume", json={}).raise_for_status()
    assert finish(client)["status"] == "completed" and calls == ["remotive", "remotive"]
    assert client.get(BASE + "/jobs").json()["total"] == 1
    assert client.get(BASE + "/jobs").json()["items"][0]["availability"] == "unverified"


def test_worldwide_duplicate_aliases_are_reviewable_not_auto_merged(client):
    from app.discovery.duplicates import same_city
    assert same_city("Worldwide", "Worldwide remote")
    assert not same_city("US only", "Worldwide")
    rows = {
        "remotive": ROW | {"id": "123", "job_url": "https://remotive.com/remote-jobs/example-123",
                           "location": "Worldwide", "is_remote": True},
        "jobicy": ROW | {"id": "456", "job_url": "https://jobicy.com/jobs/example-456",
                         "location": "Worldwide remote", "is_remote": True},
    }
    async def mocked(source, config):
        return {"rows": [rows[source]]}
    client.app.state.discovery.fetch = mocked
    client.post(BASE + "/searches", json={"sources": list(rows), "keyword": "backend",
                                        "location": "Worldwide remote"}).raise_for_status()
    finish(client)
    jobs = client.get(BASE + "/jobs").json()["items"]
    assert len(jobs) == 2
    detail = client.get(f"{BASE}/jobs/{jobs[0]['id']}").json()
    assert any(candidate["id"] == jobs[1]["id"] for candidate in detail["duplicate_candidates"])


def test_match_and_age_filters_use_current_analyses_and_verified_profile(client):
    from test_profile import save
    for value in ("Python", "SQL"):
        save(client, "skill", value).raise_for_status()
    save(client, "project", "Example API", fields={
        "technologies": "Python, SQL",
        "responsibilities": "Implemented backend REST API endpoints and tested SQL queries.",
    }).raise_for_status()
    day = datetime.now(UTC).date()
    base = ROW | {"title": "Junior Backend Developer", "job_type": "full_time",
                  "location": "Worldwide", "is_remote": True,
                  "plain": "Required: Python and SQL. Preferred: Docker.",
                  "job_url": "https://remotive.com/remote-jobs/example-123"}
    async def mocked(source, config):
        return {"rows": [base | {"id": "123", "date_posted": str(day)},
                         base | {"id": "124", "date_posted": str(day - timedelta(days=15)),
                                 "job_url": "https://remotive.com/remote-jobs/example-124"}]}
    client.app.state.discovery.fetch = mocked
    client.post(BASE + "/searches", json={"sources": ["remotive"], "keyword": "backend",
                "kind": "junior_fulltime", "location": "Worldwide remote", "days": 30}).raise_for_status()
    finish(client)
    jobs = client.get(BASE + "/jobs").json()["items"]
    assert len(jobs) == 2
    for job in jobs:
        match = client.post(f"{BASE}/jobs/{job['id']}/analyze", json={}).raise_for_status().json()
        assert match["score"] is not None and match["score"] >= 75
    assert client.get(BASE + "/jobs?min_match=75").json()["total"] == 2
    assert client.get(BASE + "/jobs?min_match=75&max_age=7").json()["total"] == 1
    save(client, "skill", "Docker").raise_for_status()
    assert client.get(BASE + "/jobs?min_match=75").json()["total"] == 0
