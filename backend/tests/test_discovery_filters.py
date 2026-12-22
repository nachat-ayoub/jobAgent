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
