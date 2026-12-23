"""Synthetic provider fixtures only; never contact restricted sites."""
import json
from datetime import UTC, datetime

import httpx
import pytest
from jobspy.model import Site

from app.discovery.jobspy_catalog import JOBSPY
from app.discovery.rules import Config, normalize
from app.discovery.sources import SourceError, fetch_page
from test_discovery import BASE, finish
from test_profile import client, directory, local, authorize

TODAY = datetime.now(UTC).date().isoformat()
LINKEDIN_CARD = '''<div class="base-search-card" data-entity-urn="urn:li:jobPosting:42">
<h3 class="base-search-card__title">Backend Developer Intern</h3>
<h4 class="base-search-card__subtitle">Example Co</h4>
<span class="job-search-card__location">Casablanca, Morocco</span>
<time datetime="%s"></time></div>''' % TODAY
LINKEDIN_DETAIL = '''<div class="show-more-less-html__markup"><p>Build REST APIs for six months.</p></div>
<h3 class="description__job-criteria-subheader">Employment type</h3>
<span class="description__job-criteria-text">Internship</span>'''


@pytest.fixture(autouse=True)
def isolated_flags(monkeypatch):
    for meta in JOBSPY.values():
        if meta["license"]:
            monkeypatch.delenv(meta["license"], raising=False)


def config(source, place="Morocco", **kwargs):
    return Config(keyword="backend", location=place, days=0, sources=[source], **kwargs)


def test_all_pinned_sites_are_independent_cards(client, monkeypatch):
    assert set(JOBSPY) == {site.value for site in Site}
    metadata = client.get(BASE + "/sources").json()
    names = client.get(BASE + "/config").json()["sources"]
    assert set(JOBSPY) <= set(names)
    for source, item in JOBSPY.items():
        assert metadata[source]["access"] == ("license_required" if item["license"] else "manual_only")
        assert not metadata[source]["allowed"] and not metadata[source]["configured"]
        assert metadata[source]["mode"] == "disabled"
        assert metadata[source]["geography"] and metadata[source]["website"].startswith("https://")
        assert client.post(BASE + f"/sources/{source}/mode", json={"mode":"paused"}).is_success
    monkeypatch.setenv("JOBAGENT_LINKEDIN_LICENSED", "1")
    status = client.get(BASE + "/sources").json()
    assert status["linkedin"]["access"] == "licensed" and status["linkedin"]["mode"] == "paused"
    assert not status["bayt"]["allowed"] and status["bayt"]["mode"] == "paused"


def test_manual_only_and_market_guard_before_network(monkeypatch):
    def forbidden(_):
        pytest.fail("Unauthorized source sent a request")
    with httpx.Client(transport=httpx.MockTransport(forbidden)) as transport:
        for source in JOBSPY:
            with pytest.raises(SourceError, match="not authorized"):
                fetch_page(source, config(source), transport)
        for source in ("zip_recruiter", "bdjobs", "seek", "hellowork"):
            monkeypatch.setenv(JOBSPY[source]["license"], "1")
            with pytest.raises(SourceError, match="requires"):
                fetch_page(source, config(source, "Worldwide remote"), transport)


def test_linkedin_normal_endpoint_dedup_and_fixed_transport(client, monkeypatch):
    monkeypatch.setenv("JOBAGENT_LINKEDIN_LICENSED", "1")
    requests = []
    def handler(request):
        requests.append(request)
        assert request.url.host == "www.linkedin.com"
        if request.url.path.endswith("/search"):
            assert request.url.params["location"] == "Morocco"
            return httpx.Response(200, text=LINKEDIN_CARD * 2)
        assert request.url.path == "/jobs/view/42"
        return httpx.Response(200, text=LINKEDIN_DETAIL)
    async def mocked(source, cfg):
        with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
            return fetch_page(source, cfg, transport)
    client.app.state.discovery.fetch = mocked
    assert client.post(BASE + "/searches", json=config("linkedin").model_dump()).status_code == 202
    report = finish(client)
    assert report["reports"][0]["added"] == 1
    assert len(requests) == 2
    job = client.get(BASE + "/jobs").json()["items"][0]
    assert job["location"] == "Casablanca, Morocco" and not job["description_is_snippet"]


def test_linkedin_no_redirect_or_wrong_geography(monkeypatch):
    monkeypatch.setenv("JOBAGENT_LINKEDIN_LICENSED", "1")
    calls = []
    with httpx.Client(transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(302, headers={"Location":"https://example.invalid"})), follow_redirects=True) as transport:
        with pytest.raises(SourceError, match="HTTP 302"):
            fetch_page("linkedin", config("linkedin"), transport)
    assert len(calls) == 1
    for place in ("Boston, MA", "Casablanca, Morocco"):
        card = LINKEDIN_CARD.replace("Casablanca, Morocco", place)
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=card if r.url.path.endswith("/search") else LINKEDIN_DETAIL))) as transport:
            row = fetch_page("linkedin", config("linkedin"), transport)["rows"][0]
            assert normalize(row, config("linkedin", "Worldwide remote"), []) is None
            if place.startswith("Boston"):
                assert normalize(row, config("linkedin"), []) is None


def test_bayt_publication_and_listing_bound(monkeypatch):
    monkeypatch.setenv("JOBAGENT_BAYT_LICENSED", "1")
    card = '''<li data-js-job="" data-job-id="42"><h2><a href="/en/morocco/jobs/backend-developer-42/">Backend Developer Intern</a></h2>
    <div class="job-company-location-wrapper">Example Co</div><dt class="jb-label-location"><span>Casablanca</span><span>Morocco</span></dt></li>'''
    detail = '<script type="application/ld+json">' + json.dumps({"@type":"JobPosting","description":"Build REST APIs.","datePosted":TODAY}) + '</script>'
    requests = []
    def handler(request):
        requests.append(request)
        assert request.url.host == "www.bayt.com"
        return httpx.Response(200, text=detail if request.url.path.endswith("-42/") else card)
    with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
        row = fetch_page("bayt", config("bayt"), transport)["rows"][0]
    assert len(requests) == 2
    assert row["date_posted"] == TODAY and row["description_complete"]
    assert normalize(row, config("bayt"), []) is not None
    assert normalize(row, config("bayt", "Worldwide remote"), []) is None


@pytest.mark.parametrize("source,place,payload", [
    ("bdjobs", "Bangladesh", {"common":{"totalpages":1},"data":[{"Jobid":"42","publishDate":TODAY+"T00:00:00Z","WorkPlace":"Office","location":"Dhaka","jobTitle":"Backend Developer Intern","companyName":"Example","JobType":"Internship","Salary":"","logoUrl":None,"Vacancies":None,"experience":None}]}),
    ("seek", "Australia", {"data":[{"id":"42","title":"Backend Developer Intern","companyName":"Example","advertiser":{"description":"Example"},"listingDate":TODAY+"T00:00:00Z","locations":[{"label":"Sydney, NSW"}],"salaryLabel":None,"workTypes":["Contract/Temp"],"workArrangements":{"data":[]}}],"totalCount":1}),
])
def test_regional_parsers_return_incomplete_evidence(monkeypatch, source, place, payload):
    monkeypatch.setenv(JOBSPY[source]["license"], "1")
    calls = []
    with httpx.Client(transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200, json=payload))) as transport:
        rows = fetch_page(source, config(source, place), transport)["rows"]
    assert len(calls) == 1 and len(rows) == 1
    assert not rows[0]["description_complete"]
    assert normalize(rows[0], config(source, "Worldwide remote"), []) is None


def test_ziprecruiter_search_page_fixture(monkeypatch):
    monkeypatch.setenv("JOBAGENT_ZIP_RECRUITER_LICENSED", "1")
    raw = {
        "listingKey": "42", "title": "Backend Developer Intern",
        "status": {"postedAtUtc": TODAY + "T00:00:00Z"},
        "employmentTypes": [{"name":"EMPLOYMENT_TYPE_NAME_INTERNSHIP"}],
        "location": {"countryCode":"CA","city":"Toronto","stateCode":"ON"},
        "applyButtonConfig": {}, "company": {"name":"Example"}, "companyUrl": None,
        "rawCanonicalZipJobPageUrl": "/job/42", "locationTypes": [], "pay": {},
    }
    page = '<script>self.__next_f.push([1,' + json.dumps(json.dumps({"jobCards":[raw],"jobCount":1}, separators=(",",":"))) + '])</script>'
    calls = []
    with httpx.Client(transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200, text=page))) as transport:
        rows = fetch_page("zip_recruiter", config("zip_recruiter", "Canada"), transport)["rows"]
    assert len(calls) == 1 and len(rows) == 1
    assert calls[0].url.host == "www.ziprecruiter.com"
    assert rows[0]["location"] == "Toronto, ON, Canada"
    assert not rows[0]["description_complete"]
