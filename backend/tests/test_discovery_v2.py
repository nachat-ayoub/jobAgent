"""Synthetic tests; no real provider authorization or external network."""
from datetime import UTC, datetime
import json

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
