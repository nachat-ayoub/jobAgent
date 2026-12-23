"""Owner-reviewed Wellfound imports, no requests to provider or Gmail."""
import pytest
from sqlalchemy.orm import Session

from app.discovery.api import listing_identity, wellfound_link
from app.discovery.rules import Config
from app.discovery.sources import SourceError, fetch_page
from app.gmail.classify import broadcast_category
from app.gmail.models import Message
from test_discovery import BASE, finish
from test_profile import client, directory, local, authorize

GMAIL = "/api/profile/gmail"
URL = "https://wellfound.com/jobs/123456-junior-backend-developer"
EXCERPT = f"Position: Junior Backend Developer · Company: Example · Location: Morocco {URL}?utm_source=alert"
SUBJECT = "New jobs matching your saved search"


def test_wellfound_independent_mode_and_no_automated_transport(client):
    assert client.get(BASE + "/config").json()["sources"]["wellfound"] == "Wellfound"
    state = client.get(BASE + "/sources").json()["wellfound"]
    assert state["access"] == "manual_only" and not state["configured"] and not state["allowed"]
    for mode in ("active", "paused", "disabled"):
        assert client.post(BASE + "/sources/wellfound/mode", json={"mode": mode}).is_success
        assert client.get(BASE + "/sources").json()["wellfound"]["mode"] == mode
    cfg = Config(sources=["wellfound"], location="Morocco")
    assert client.post(BASE + "/searches", json=cfg.model_dump()).status_code == 422
    with pytest.raises(SourceError, match="not authorized"):
        fetch_page("wellfound", cfg, None)

    async def mock_fetch(source, cfg):
        assert source == "jobicy"
        return {"rows": []}

    client.app.state.discovery.fetch = mock_fetch
    assert client.post(BASE + "/sources/wellfound/mode", json={"mode": "active"}).is_success
    cfg = cfg.model_copy(update={"sources": ["jobicy", "wellfound"]})
    assert client.post(BASE + "/searches", json=cfg.model_dump()).status_code == 202
    run = finish(client)
    assert run["status"] == "partial"
    assert any(r["source"] == "wellfound" and "No authorized automated search" in r["limit_reason"]
               for r in run["reports"])


def test_direct_listing_dedup_and_tracking_removed(client):
    data = {"url": URL + "?utm_source=email&ref=private#anchor", "title": "Junior Backend Developer",
            "company": "Example", "location": "Morocco"}
    one = client.post(BASE + "/jobs/manual", json=data).raise_for_status().json()
    two = client.post(BASE + "/jobs/manual", json={**data, "url": "https://www.wellfound.com/jobs/123456-renamed-title?other=tracking"}).raise_for_status().json()
    assert two == {"id": one["id"], "created": False}
    job = client.get(BASE + f"/jobs/{one['id']}").raise_for_status().json()
    assert job["url"] == URL and job["source"] == "wellfound"
    assert job["availability"] == "unverified" and job["published"] is None and job["last_seen"] is None
    assert job["description_is_snippet"]
    assert client.get(BASE + "/jobs", params={"source": "wellfound"}).json()["total"] == 1


@pytest.mark.parametrize("url", [
    "https://wellfound.com.example.test/jobs/123456-fake",
    "https://notwellfound.com/jobs/123456-fake",
    "https://wellfound.com@evil.example/jobs/123456-fake",
    "https://wellfound.com:444/jobs/123456-fake",
    "http://wellfound.com/jobs/123456-fake",
    "https://wellfound.com/role/l/software-engineer/morocco",
    "https://wellfound.com/click?url=/jobs/123456-fake",
    "https://wellfound.com/jobs/123456-foo/extra",
])
def test_non_direct_or_lookalike_urls_not_identified(url):
    assert wellfound_link(url) is None
    assert listing_identity(url)[1] != "wellfound"


def test_alert_import_only_after_review_with_exact_facts(client, monkeypatch):
    account = "owner@example.test"
    monkeypatch.setattr(client.app.state.gmail, "status", lambda: {"account": account})
    rows = [
        ("alerts@wellfound.com", EXCERPT),
        ("Wellfound <alerts@wellfound.com.example.test>", EXCERPT),
        ("alerts@wellfound.com", EXCERPT.replace(URL, "https://wellfound.com.evil.test/jobs/123456-fake")),
        ("alerts@wellfound.com", EXCERPT.replace("Location: Morocco ", "")),
        ("alerts@wellfound.com", EXCERPT + " https://wellfound.com/jobs/987654-another-job"),
        ("alerts@wellfound.com", EXCERPT.replace(URL, "https://wellfound.com/click?id=123456")),
    ]
    with Session(client.app.state.engine) as db, db.begin():
        for index, (sender, excerpt) in enumerate(rows):
            db.add(Message(account=account, remote=str(index), thread=str(index), sender=sender,
                           subject=SUBJECT, excerpt=excerpt, category="job_alert", confirmed=False,
                           received=1000 + index, facts={}))
    assert broadcast_category(rows[0][0], SUBJECT, EXCERPT, {}) == "job_alert"
    assert broadcast_category(rows[1][0], SUBJECT, EXCERPT, {}) is None
    messages = sorted(client.get(GMAIL + "/messages").raise_for_status().json(), key=lambda m: m["received"])
    lead = messages[0]["native_listing"]
    assert lead["url"] == URL and lead["title"] == "Junior Backend Developer"
    assert lead["company"] == "Example" and lead["location"] == "Morocco"
    assert lead["description"] == "" and lead["published"] is None
    assert client.get(BASE + "/jobs").json()["total"] == 0
    for item in messages[1:]:
        assert item["native_listing"] is None
        assert client.post(GMAIL + f"/messages/{item['id']}/import-listing").status_code == 422
    route = GMAIL + f"/messages/{messages[0]['id']}/import-listing"
    saved = client.post(route).raise_for_status().json()
    assert client.post(route).json() == {"id": saved["id"], "created": False}
    job = client.get(BASE + f"/jobs/{saved['id']}").raise_for_status().json()
    assert job["source"] == "wellfound" and job["company_source"] == "native_alert"
    assert job["description_source"] == "native_alert"
    assert job["description_is_snippet"] and job["published"] is None
