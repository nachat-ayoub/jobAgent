"""Synthetic tests; no real provider authorization or external network."""
from datetime import UTC, datetime
import json
import time

import httpx
import pytest

from app.discovery import tavily, permissions
from app.discovery.index_plan import GROUPS, groups_for, query_for
from app.discovery.rules import Config
from app.discovery.sources import fetch_page, SourceError
from test_profile import client, directory, local, authorize
from test_discovery import BASE
from test_tavily import KEY, owner_key, FIXTURE

def test_index_diversification_and_domain_boundary(tmp_path):
    assert groups_for("Morocco") == ("morocco-local", "major", "employers")
    assert groups_for("Worldwide remote") == ("remote", "major", "employers")
    assert "Backend Developer" in query_for("Backend Developer", "internship", "Morocco", "major")
    local_url = "https://www.emploi.ma/offre-emploi-maroc/stagiaire-developpeur-9018725"
    assert tavily.direct_listing(local_url)
    def reply(request):
        args = json.loads(request.content)
        assert args["include_domains"] == list(GROUPS["morocco-local"])
        return httpx.Response(200, json={"results":[FIXTURE, FIXTURE | {"url":local_url}]})
    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        result = tavily.request_page(owner_key(tmp_path), Config().model_dump(), index_group="morocco-local", client=http)
    assert len(result["rows"]) == 1 and result["rows"][0]["job_url"] == local_url

def test_permission_activation_test_and_revoke(client, monkeypatch):
    base = BASE + "/sources/linkedin"
    monkeypatch.delenv("JOBAGENT_LINKEDIN_LICENSED", raising=False)
    assert client.post(base + "/test").status_code == 403
    assert client.post(base + "/permission", json={"enabled":True,"confirmed":False,"reference":"synthetic"}).status_code == 422
    assert client.post(BASE + "/sources/indeed/permission", json={"enabled":True,"confirmed":True,"reference":"synthetic"}).status_code == 422
    response = client.post(base + "/permission", json={"enabled":True,"confirmed":True,"reference":"synthetic authorization"})
    assert response.is_success and response.json()["allowed"]
    assert "synthetic authorization" not in response.text
    state = client.get(BASE + "/sources").json()["linkedin"]
    assert state["allowed"] and state["mode"] == "active"
    calls = []
    async def mocked(source, cfg):
        calls.append((source,cfg.location,cfg.limit))
        return {"rows":[]}
    client.app.state.discovery.fetch = mocked
    result = client.post(base + "/test").raise_for_status().json()
    assert result["ok"] and calls == [("linkedin","Morocco",1)]
    assert client.get(BASE + "/jobs").json()["total"] == 0
    assert not client.post(base + "/test").json()["ok"]
    monkeypatch.setenv("JOBAGENT_LINKEDIN_LICENSED","1")
    assert client.post(base + "/permission",json={"enabled":False}).is_success
    assert client.post(base + "/test").status_code == 403
    store = client.app.state.discovery.workspace / permissions.FILENAME
    assert store.stat().st_mode & 0o777 == 0o600

def test_licensed_morocco_direct_parser_and_gate(monkeypatch):
    cfg = Config(keyword="developer",location="Morocco",sources=["emploi_ma"],days=7,limit=1)
    touched=[]
    detail={"@type":"JobPosting","title":"Backend Developer Intern","hiringOrganization":{"name":"Example"},
            "description":"Build REST APIs using Python for six months.","jobLocation":{"address":{"addressLocality":"Casablanca","addressCountry":"MA"}},
            "employmentType":"INTERN","datePosted":datetime.now(UTC).date().isoformat()}
    def handler(request):
        touched.append(str(request.url))
        if request.url.path.startswith("/recherche-jobs-maroc/"):
            return httpx.Response(200,text='<a href="https://invalid.example/offre-emploi-maroc/foo-123456">bad</a><a href="/offre-emploi-maroc/backend-123456">job</a>')
        assert request.url.host == "www.emploi.ma"
        return httpx.Response(200,text='<script type="application/ld+json">'+json.dumps(detail)+'</script>')
    monkeypatch.delenv("JOBAGENT_EMPLOI_MA_LICENSED",raising=False)
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(SourceError,match="not authorized"):
            fetch_page("emploi_ma",cfg,http)
        assert not touched
        monkeypatch.setenv("JOBAGENT_EMPLOI_MA_LICENSED","1")
        monkeypatch.setattr("app.discovery.sources.time.sleep",lambda _:None)
        result=fetch_page("emploi_ma",cfg,http)
    assert len(touched)==2
    assert result["rows"][0]["title"]=="Backend Developer Intern"

def test_absolute_publication_and_missing_closed_notice():
    from app.discovery.availability import explicit_closure
    assert tavily.explicit_publication("Date de publication : 24 décembre 2025") == "2025-12-24"
    assert tavily.explicit_publication("Publié le 2 janvier 2025") == "2025-01-02"
    assert tavily.explicit_publication("Il y a 3 jours") is None
    assert tavily.explicit_publication("Crawled today: 2025-12-24") is None
    assert tavily.explicit_publication("Date posted: 03/04/2025") is None
    assert explicit_closure("Offre non trouvée")
    assert not explicit_closure("If a job is not found, contact support.")

def test_fulltime_allows_senior_without_removing_junior_filter():
    from app.discovery.rules import normalize
    row = {"id":"senior-1","title":"Senior Backend Developer","location":"Casablanca, Morocco","company":"Example",
           "job_url":"https://example.com/jobs/12345","job_type":"Full time","plain":"Develop REST APIs with Python.",
           "date_posted":datetime.now(UTC).date().isoformat()}
    common=dict(keyword="backend",location="Morocco",sources=["jobicy"],minimum_months=4)
    result=normalize(row,Config(kind="fulltime",**common),[])
    assert result and result["contract_kind"]=="fulltime"
    assert normalize(row,Config(kind="junior_fulltime",**common),[]) is None

def test_same_api_benchmark_equal_credit_no_job_writes(client, monkeypatch):
    from app.discovery import tavily
    workspace = owner_key(client.app.state.discovery.workspace)
    called=[]
    async def mock(source, cfg):
        called.append((cfg.keyword,cfg.location,cfg._index_group))
        return tavily.parse_response({"results":[FIXTURE]},KEY)
    client.app.state.discovery.fetch=mock
    config=Config(sources=["tavily"],keywords=["backend","developer"],locations=["Morocco","Worldwide remote"],days=7)
    path=BASE+"/benchmark/index"
    assert client.post(path,json={"config":config.model_dump()}).status_code==422
    result=client.post(path,json={"config":config.model_dump(),"confirm_credits":True}).raise_for_status().json()
    assert result["ok"] and result["credits"]==8
    assert result["methods"]["broad"]["queries"]==result["methods"]["targeted"]["queries"]==4
    assert result["methods"]["broad"]["urls"]==result["methods"]["targeted"]["urls"]==1
    assert all(called[i][:2]==called[i+1][:2] and called[i][2] is None and called[i+1][2] for i in range(0,8,2))
    assert client.get(BASE+"/jobs").json()["total"]==0
    assert tavily.limits(workspace,__import__("time").time())["used"]==8

def test_opt_in_cached_native_alert_source_respects_account_and_privacy(client,monkeypatch):
    import time
    from sqlalchemy.orm import Session
    from app.gmail.models import Message
    from test_discovery import finish
    service=client.app.state.discovery
    monkeypatch.setattr(service.gmail,"status",lambda:{"account":"synthetic@example.invalid"})
    now=int(time.time()*1000)
    sample=dict(thread="thread",sender="Jobs <alerts@linkedin.com>",subject="New jobs matching your job alert",
                excerpt="Title: Backend Developer Intern | Company: Example | Location: Casablanca, Morocco | https://www.linkedin.com/jobs/view/123456789",
                received=now, category="job_alert",confirmed=False,application_id=None,facts={})
    with Session(service.engine) as db,db.begin():
        db.add(Message(account="synthetic@example.invalid",remote="alert1",**sample))
        db.add(Message(account="other@example.invalid",remote="alert2",**(sample|{"excerpt":sample["excerpt"].replace("123456789","987654321")})))
        db.add(Message(account="synthetic@example.invalid",remote="alert3",**(sample|{"category":"interview","excerpt":sample["excerpt"].replace("123456789","456789123")})))
    config=Config(sources=["native_alerts"],keyword="backend",location="Morocco",days=7,allow_unknown_duration=True)
    assert client.get(BASE+"/sources").json()["native_alerts"]["mode"]=="disabled"
    assert client.post(BASE+"/searches",json=config.model_dump()).status_code==422
    assert client.post(BASE+"/sources/native_alerts/mode",json={"mode":"active"}).is_success
    assert len(service.native_alert_rows()["rows"])==1
    assert client.post(BASE+"/searches",json=config.model_dump()).status_code==202
    run=finish(client)
    assert run["status"]=="completed"
    items=client.get(BASE+"/jobs").json()["items"]
    assert len(items)==1 and items[0]["description_source"]=="native_alert" and items[0]["availability"]=="unverified"
    assert "other@example.invalid" not in str(items)

def test_new_public_sources_require_permission_and_parse_realistic_jobposting(monkeypatch):
    for source, flag, host, path, href, location in [
        ("wellfound_direct", "JOBAGENT_WELLFOUND_DIRECT_LICENSED", "wellfound.com", "/role/r/software-engineer", "/jobs/1234567-backend-intern", "Worldwide remote"),
        ("wellfound_direct", "JOBAGENT_WELLFOUND_DIRECT_LICENSED", "wellfound.com", "/role/l/software-engineer/morocco", "/jobs/1234567-backend-intern", "Morocco"),
        ("indeed_direct", "JOBAGENT_INDEED_DIRECT_LICENSED", "ma.indeed.com", "/jobs", "/viewjob?jk=abcdef1234567890", "Morocco"),
    ]:
        cfg = Config(keyword="backend",location=location,sources=[source],days=7,limit=1)
        calls = []
        detail = {"@type":"JobPosting","title":"Backend Developer Intern","hiringOrganization":{"name":"Example"},
                  "description":"Build REST APIs using Python for six months.",
                  "jobLocation":{"address":{"addressLocality":"Casablanca","addressCountry":"MA"}},
                  "employmentType":"INTERN","datePosted":datetime.now(UTC).date().isoformat()}
        if source == "wellfound_direct":
            detail.update(jobLocationType="TELECOMMUTE", applicantLocationRequirements={"@type":"Country","name":"Morocco"})
        def handler(req):
            calls.append(req.url)
            assert req.url.host == host
            if req.url.path == path:
                return httpx.Response(200,text='<a href="https://invalid.example'+href+'">bad</a><a href="'+href+'">Backend Developer Intern</a>')
            return httpx.Response(200,text='<script type="application/ld+json">'+json.dumps(detail)+'</script>')
        monkeypatch.delenv(flag,raising=False)
        with httpx.Client(transport=httpx.MockTransport(handler)) as http:
            with pytest.raises(SourceError,match="not authorized"):
                fetch_page(source,cfg,http)
            assert not calls
            monkeypatch.setenv(flag,"1")
            monkeypatch.setattr("app.discovery.sources.time.sleep",lambda _:None)
            result=fetch_page(source,cfg,http)
        assert len(calls)==2
        row=result["rows"][0]
        assert row["title"]=="Backend Developer Intern" and row["company"]=="Example"
        if source == "wellfound_direct":
            assert "Applicant location requirements: Morocco" in row["plain"]
            assert row["is_remote"]
            assert row["location"]=="Remote, Morocco"


def test_rate_limited_connection_reserves_cooldown_and_never_retries(client):
    base=BASE+"/sources/linkedin"
    client.post(base+"/permission",json={"enabled":True,"confirmed":True,"reference":"fixture grant"}).raise_for_status()
    calls=[]
    async def mocked(source,cfg):
        calls.append(source)
        return {"error":"HTTP 429: provider rate limit","rate_limited":True,"cooldown":3600}
    client.app.state.discovery.fetch=mocked
    first=client.post(base+"/test").raise_for_status().json()
    assert first["rate_limited"] and not first["ok"] and first["retry_at"]>time.time()+3500
    second=client.post(base+"/test").raise_for_status().json()
    assert not second["ok"] and second["retry_at"]==first["retry_at"] and calls==["linkedin"]
    assert second["last_error"]=="HTTP 429: provider rate limit"

def test_canonical_direct_and_indexed_links_share_provider_identity():
    from app.discovery.rules import canonical_url
    assert canonical_url("https://wellfound.com/jobs/1234567-backend-developer?utm_source=search") == "https://wellfound.com/jobs/1234567"
    assert canonical_url("https://www.wellfound.com/jobs/1234567-backend-developer") == canonical_url("https://wellfound.com/jobs/1234567")
    assert canonical_url("https://ma.indeed.com/viewjob?jk=ABCDEF1234567890&from=search") == "https://www.indeed.com/viewjob?jk=abcdef1234567890"
    assert canonical_url("https://www.linkedin.com/jobs/view/backend-intern-1234567890?trackingId=foo") == "https://www.linkedin.com/jobs/view/1234567890"
    assert canonical_url("https://wellfound.com.example.org/jobs/1234567-backend-developer") != "https://wellfound.com/jobs/1234567"
    assert canonical_url("https://ma.indeed.com/viewjob?jk=abcdef1234567890&jk=1234567890abcdef") != "https://www.indeed.com/viewjob?jk=abcdef1234567890"
