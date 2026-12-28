from urllib.parse import parse_qs
import time

import httpx
import pytest
from sqlalchemy.orm import Session

from app.discovery.models import Search
from app.discovery.rules import Config, INDEXED, normalize
from app.discovery.sources import fetch_page
from app.discovery.boards import ENDPOINT, PATHS
from test_discovery import BASE, finish
from test_profile import client, directory
from test_board_excerpts import FIXTURE

LINKS = {
    "linkedin": "https://ma.linkedin.com/jobs/view/backend-intern-123456",
    "indeed": "https://ma.indeed.com/viewjob?jk=abcd12345678",
    "wellfound": "https://wellfound.com/jobs/123456-backend-intern",
    "stagiaires": "https://www.stagiaires.ma/stage-emploi-maroc/123456",
}


@pytest.mark.parametrize("board", LINKS)
def test_request_and_response_are_both_scoped(tmp_path, board):
    def respond(request):
        assert request.url == ENDPOINT and "authorization" not in request.headers
        params = parse_qs(request.content.decode())
        assert params["format"] == ["json"]
        assert params["q"][0].startswith(f"site:{PATHS[board]} backend ")
        assert "Morocco" in params["q"][0] or "Maroc" in params["q"][0]
        return httpx.Response(200, json={"results": [FIXTURE | {"url": url} for url in LINKS.values()]})
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        config = Config(sources=[board], keyword="backend", location="Morocco")
        page = fetch_page(board, config, transport)
    assert page["non_listing"] == 3
    row, = page["rows"]
    assert INDEXED[board] in row["job_url"]
    assert normalize(row, config, [])["description_is_snippet"]


def test_board_dispatch_and_legacy_search(client):
    calls = []

    async def fetch(source, cfg):
        assert cfg.sources == [source]
        calls.append(source)
        return {"rows": []}

    client.app.state.discovery.fetch = fetch
    assert set(client.get(BASE + "/sources").json()) == {*LINKS, "himalayas"}
    client.post(BASE + "/sources/indeed/mode", json={"mode": "disabled"}).raise_for_status()
    cfg = {"sources": ["linkedin", "indeed", "wellfound"], "keyword": "backend", "location": "Morocco"}
    client.post(BASE + "/searches", json=cfg).raise_for_status()
    run = finish(client)
    assert calls == ["linkedin", "wellfound"]
    states = client.get(BASE + "/sources").json()
    assert "budget" not in states["linkedin"] and states["linkedin"]["checked"]
    assert states["indeed"]["checked"] is None
    assert client.post(BASE + "/searches", json={"sources": ["jooble"]}).status_code == 422
    with Session(client.app.state.engine) as db, db.begin():
        old = db.get(Search, run["id"])
        old.config = cfg | {"sources": ["alten"]}
        old.status = "interrupted"
    assert client.post(BASE + f"/searches/{run['id']}/resume", json={}).status_code == 409
    assert calls == ["linkedin", "wellfound"]


def test_himalayas_paging_expiry_and_location():
    item = {"guid": "https://himalayas.app/companies/fixture/jobs/backend-intern",
            "pubDate": int(time.time()), "expiryDate": int(time.time()) + 3600,
            "locationRestrictions": [], "title": "Backend Intern", "companyName": "Fixture",
            "description": "<p>Develop backend software</p>", "employmentType": "Internship"}
    def respond(request):
        assert request.url.params["page"] == "2" and request.url.params["worldwide"] == "true"
        assert "authorization" not in request.headers
        return httpx.Response(200, json={"jobs": [item, item | {"expiryDate": 1},
            item | {"locationRestrictions": ["Canada"]}, item | {"guid": "https://example.org"}],
            "totalCount": 55})
    cfg = Config(keyword="backend", location="Worldwide remote")
    cfg._page_offset = 1
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        page = fetch_page("himalayas", cfg, transport)
    assert page["next_offset"] == 2 and page["non_listing"] == 2
    remote, local = page["rows"]
    assert normalize(remote, cfg, [])["description"] == "Develop backend software"
    assert normalize(local, cfg, []) is None


def test_no_public_fallback_when_local_service_offline():
    def offline(request):
        assert request.url == ENDPOINT
        raise httpx.ConnectError("offline")
    with httpx.Client(transport=httpx.MockTransport(offline)) as transport:
        result = fetch_page("linkedin", Config(sources=["linkedin"]), transport)
    assert "./jobagent search-start" in result["error"]


@pytest.mark.parametrize("board,title,role,company,location", [
    ("linkedin", "Acme recrute pour des postes de Stage Backend (Rabat, Maroc) | LinkedIn",
     "Stage Backend", "Acme", "Rabat, Maroc"),
    ("indeed", "Backend Developer Intern - Casablanca - Indeed.com",
     "Backend Developer Intern", "", "Casablanca"),
    ("wellfound", "Backend Intern at Acme • Everywhere | Wellfound",
     "Backend Intern", "Acme", "Worldwide remote"),
    ("stagiaires", "Stage Backend à Rabat | Stagiaires.ma", "Stage Backend à Rabat", "", "Rabat"),
])
def test_board_specific_titles(board, title, role, company, location):
    from app.discovery.boards import parse_response
    row, = parse_response({"results": [{"url": LINKS[board], "title": title}]}, board)["rows"]
    assert (row["title"], row["company"], row["location"]) == (role, company, location)


def test_custom_keyword_preserves_stack():
    from app.discovery.service import provider_keyword
    assert provider_keyword("linkedin", "Backend TypeScript") == "Backend TypeScript"
