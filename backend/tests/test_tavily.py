"""Synthetic Tavily responses only: no live requests or real credentials."""
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from app.discovery import tavily
from app.discovery.rules import Config, normalize
from test_discovery import BASE, finish
from test_profile import client, directory, local, authorize

KEY = "tvly-synthetic-test-only"
TODAY = datetime.now(UTC).date().isoformat()
LINK = "https://wellfound.com/jobs/123456-backend-developer-intern"
FIXTURE = {
    "url": LINK + "?utm_source=search",
    "title": "Backend Developer Intern at Example • Casablanca, Morocco | Wellfound",
    "content": f"Location: Casablanca, Morocco\nEmployment type: Internship\nDate posted: {TODAY}\nBuild REST APIs in Python for 6 months.",
    "score": 0.94,
}


def owner_key(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    (path / tavily.KEY_FILE).write_text(KEY + "\n")
    (path / tavily.KEY_FILE).chmod(0o600)
    return path


def cfg(**changes):
    return Config(keyword="backend", location="Morocco", sources=["tavily"], kind="internship", days=30, **changes)


def test_official_request_fixed_basic_only(tmp_path):
    workspace = owner_key(tmp_path)
    requests = []
    def handler(request):
        requests.append(request)
        assert request.url == tavily.URL
        assert request.method == "POST" and request.headers["Authorization"] == "Bearer " + KEY
        payload = json.loads(request.content)
        assert payload == {
            "query": "backend internship stage Morocco job opening apply", "search_depth": "basic",
            "auto_parameters": False, "topic": "general", "max_results": 10,
            "include_answer": False, "include_raw_content": False,
            "include_images": False, "include_usage": True, "time_range": "month",
        }
        return httpx.Response(200, json={"results": [FIXTURE], "usage": {"credits": 1}})
    with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
        rows = tavily.request_page(workspace, cfg().model_dump(), client=transport)["rows"]
    assert len(requests) == len(rows) == 1
    row = normalize(rows[0], cfg(), ["Python"])
    assert row and row["description_is_snippet"] and row["description_source"] == "tavily"
    assert row["location"] == "Casablanca, Morocco" and row["published"].isoformat() == TODAY
    assert row["url"] == LINK and row["canonical_url"] == "https://wellfound.com/jobs/123456"


def test_parser_rejects_nonlisting_wrong_region_conflict_and_keeps_unknown_date():
    remote = {"url": "https://wellfound.com/jobs/123457-backend-developer-intern",
              "title": "Backend Developer Intern at Example • Everywhere | Wellfound",
              "content": "Location: Everywhere\nHires remotely in: United States\nEmployment type: Internship"}
    unknown = FIXTURE | {"url": "https://wellfound.com/jobs/123458-backend-developer-intern",
                        "content": "Location: Casablanca, Morocco\nEmployment type: Internship\nBuild Python APIs.",
                        "published_date": TODAY}
    results = tavily.parse_response({"results": [
        FIXTURE, FIXTURE | {"url": LINK + "?ref=test2"},
        {"url": "https://wellfound.com/role/l/software-engineer/morocco", "title": "Job category"},
        {"url": "https://example.com/blog/jobs/1234-backend-engineer", "title": "Job guide"},
        remote, unknown,
    ]}, KEY)
    assert results["non_listing"] == 3 and len(results["rows"]) == 3
    rows = results["rows"]
    assert rows[1]["web_geo_conflict"] and normalize(rows[1], cfg(), []) is None
    worldwide = cfg().model_copy(update={"location": "Worldwide remote"})
    assert normalize(rows[1], worldwide, []) is None
    assert normalize(rows[0], worldwide, []) is None
    lead = normalize(rows[2], cfg(), [])
    assert lead and lead["priority"] == 0 and lead["published"] is None
    assert lead["description_is_snippet"]
    assert normalize(rows[2], cfg(minimum_months=4), []) is None


@pytest.mark.parametrize("url", [
    "https://wellfound.com/jobs/123456-backend-developer-intern",
    "https://www.linkedin.com/jobs/view/backend-developer-123456?trk=search",
    "https://ma.indeed.com/viewjob?jk=abc123def4&from=search",
    "https://job-boards.greenhouse.io/example/jobs/12345",
    "https://jobs.lever.co/example/11111111-2222-3333-4444-555555555555",
    "https://jobs.smartrecruiters.com/example/123456789-backend",
    "https://example.wd1.myworkdayjobs.com/External/job/Morocco/Backend-Intern_R-123456",
    "https://www.bayt.com/en/morocco/jobs/backend-developer-intern-12345/",
    "https://www.jobsquare.ma/job/12345/stage-d%C3%A9veloppeur-web",
    "https://www.onejob.ma/job/12345/stage-pfe-developpeur-web",
    "https://www.rekrute.com/offre-emploi-stagiaire-developpeur-backend-123456.html",
    "https://www.welcometothejungle.com/fr/companies/example/jobs/software-engineer-casablanca",
    "https://stagiaires.ma/stage-emploi-maroc/1234-recrutement-developpeur",
    "https://www.stagiaires.ma/stage-emploi-maroc/1234",
    "https://pfedaba.ma/stages/stage-pfe-developpeur-example-e9e80ef9",
    "https://ma.linkedin.com/jobs/view/offre-de-stage-pr%C3%A9-embauche-123456",
])
def test_direct_job_path_variants(url):
    assert tavily.direct_listing(url)


@pytest.mark.parametrize("url", [
    "https://wellfound.com/role/r/software-engineer",
    "https://www.linkedin.com/jobs/search?keywords=internship",
    "https://wellfound.com.example.com/jobs/123456-backend-intern",
    "https://notwellfound.com/jobs/123456-backend-intern",
    "https://www.jobsquare.ma/job/12345/stage%2fbackend",
    "https://www.onejob.ma/job/12345/../career",
    "https://wellfound.com/jobs?search=backend",
    "https://www.indeed.com/viewjob?jk=not-a-real-id",
    "http://wellfound.com/jobs/123456-backend-intern",
    "https://wellfound.com:8443/jobs/123456-backend-intern",
    "https://user@wellfound.com/jobs/123456-backend-intern",
    "https://example.com/blog/jobs/123456-backend-developer",
    "https://example.com/careers",
    "https://example.com/search/jobs/backend-intern",
    "https://www.stagiaires.ma/stage-emploi-maroc",
    "https://www.stagiaires.ma/stage-emploi-maroc/developpeur",
])
def test_reject_non_direct_and_spoof_urls(url):
    assert tavily.direct_listing(url) is None


def test_private_quota_ledger_daily_monthly_and_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBAGENT_TAVILY_DAILY_BUDGET", "2")
    now = datetime(2026, 12, 23, 12, tzinfo=UTC).timestamp()
    path = owner_key(tmp_path)
    assert tavily.reserve(path, now, "run1") is None
    assert tavily.reserve(path, now, "run1") is None
    assert "daily" in tavily.reserve(path, now, "run2")
    assert tavily.limits(path, now)["used"] == 2
    assert tavily.limits(path, now)["monthly_used"] == 2
    assert (path / tavily.LEDGER).stat().st_mode & 0o077 == 0
    assert KEY not in (path / tavily.LEDGER).read_text()
    assert tavily.reserve(path, now + 86400, "run2") is None
    assert tavily.limits(path, now + 86400)["monthly_used"] == 3
    january = datetime(2027, 1, 1, tzinfo=UTC).timestamp()
    assert tavily.reserve(path, january, "run3") is None
    assert tavily.limits(path, january)["monthly_used"] == 1
    raw = json.loads((path / tavily.LEDGER).read_text())
    raw["monthly"] = tavily.MONTH_LIMIT
    tavily.atomic_private(path / tavily.LEDGER, json.dumps(raw))
    assert "monthly" in tavily.reserve(path, january, "run4")
    assert tavily.reserve(path, january - 86400, "run4") is not None
    (path / tavily.LEDGER).write_text("bad data")
    assert tavily.limits(path, january)["quota_error"]
    assert "unreadable" in tavily.reserve(path, january, "run4")


def test_per_run_limit_and_key_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBAGENT_TAVILY_DAILY_BUDGET", "100")
    path = owner_key(tmp_path)
    now = datetime.now(UTC).timestamp()
    assert all(tavily.reserve(path, now, "same run") is None for _ in range(tavily.RUN_LIMIT))
    assert "search reached" in tavily.reserve(path, now, "same run")
    assert tavily.limits(path, now)["used"] == tavily.RUN_LIMIT
    assert tavily.credential(path) == (KEY, None)
    (path / tavily.KEY_FILE).chmod(0o644)
    assert tavily.credential(path)[0] is None


def test_provider_error_no_redirect_or_key_leak(tmp_path):
    workspace = owner_key(tmp_path)
    requests = []
    with httpx.Client(transport=httpx.MockTransport(lambda r: requests.append(r) or httpx.Response(
            302, headers={"Location": "https://example.com"}, text=KEY)), follow_redirects=True) as transport:
        response = tavily.request_page(workspace, cfg().model_dump(), client=transport)
    assert "302" in response["error"] and KEY not in str(response) and len(requests) == 1
    response = tavily.parse_response({"results": [FIXTURE | {"content": KEY, "url": LINK + "?secret=" + KEY}]}, KEY)
    assert response["rows"] == [] and KEY not in str(response)


def test_normal_endpoint_source_budget_probe_and_dedup(client, monkeypatch):
    assert not client.get(BASE + "/sources").json()["tavily"]["configured"]
    assert client.post(BASE + "/searches", json=cfg().model_dump()).status_code == 422
    workspace = owner_key(client.app.state.discovery.workspace)
    calls = []
    async def mocked(source, config):
        assert source == "tavily"
        calls.append((config.keyword, config._index_group))
        return tavily.parse_response({"results": [FIXTURE], "usage": {"credits": 1}}, KEY)
    client.app.state.discovery.fetch = mocked
    status = client.get(BASE + "/sources").json()["tavily"]
    assert status["configured"] and status["monthly_budget"] == 1000 and status["used"] == 0
    result = client.post(BASE + "/sources/tavily/test").raise_for_status().json()
    assert result["ok"] and result["used"] == 1
    assert client.get(BASE + "/jobs").json()["total"] == 0
    query = cfg().model_copy(update={"keywords": ["Backend Developer Intern", "Stage développeur backend"]})
    assert client.post(BASE + "/searches", json=query.model_dump()).status_code == 202
    report = finish(client)
    assert report["status"] == "completed"
    assert len(calls) == 7  # one probe, then three groups for each role language
    assert {group for _, group in calls} == {"morocco-local", "major", "employers"}
    assert all(row["index_groups"] == ["morocco-local", "major", "employers"] for row in report["reports"])
    assert client.get(BASE + "/jobs").json()["total"] == 1
    job = client.get(BASE + "/jobs").json()["items"][0]
    assert job["source"] == "tavily" and job["description_is_snippet"]
    assert job["availability"] == "unverified" and job["match_score"] is None
    assert client.get(BASE + "/sources").json()["tavily"]["monthly_used"] == 7
    # The same numeric Wellfound listing submitted by the owner uses the original record.
    imported = client.post(BASE + "/jobs/manual", json={"url": LINK+"?utm_source=other", "title": "Backend Developer Intern"}).raise_for_status().json()
    assert imported == {"id": job["id"], "created": False}
    assert client.post(BASE + "/sources/tavily/mode", json={"mode":"disabled"}).is_success
    assert not client.post(BASE + "/sources/tavily/test").raise_for_status().json()["ok"]
    assert client.get(BASE + "/sources").json()["tavily"]["used"] == 7
    assert (workspace / tavily.LEDGER).exists()


def test_normal_search_stops_at_ten_and_marks_other_queries_limited(client, monkeypatch):
    monkeypatch.setenv("JOBAGENT_TAVILY_DAILY_BUDGET", "100")
    owner_key(client.app.state.discovery.workspace)
    calls = []
    async def empty(source, config):
        calls.append((config.keyword, config.location))
        return {"rows": []}
    client.app.state.discovery.fetch = empty
    query = cfg().model_copy(update={"keywords": [f"synthetic role {i}" for i in range(6)],
                                     "locations": ["Morocco", "France"]})
    assert client.post(BASE + "/searches", json=query.model_dump()).status_code == 202
    report = finish(client)
    assert report["status"] == "partial" and len(report["reports"]) == 12
    assert len(calls) == tavily.RUN_LIMIT
    assert sum("budget for this search" in r.get("limit_reason", "") for r in report["reports"]) == 8
    assert {location for _, location in calls} == {"Morocco", "France"}
    assert client.get(BASE + "/sources").json()["tavily"]["monthly_used"] == tavily.RUN_LIMIT


def test_failed_probe_counts_credit_and_disabled_quota_never_dispatches(client, monkeypatch):
    monkeypatch.setenv("JOBAGENT_TAVILY_DAILY_BUDGET", "1")
    owner_key(client.app.state.discovery.workspace)
    calls = []
    async def failed(source, cfg):
        calls.append(source)
        raise RuntimeError("Synthetic timeout")
    client.app.state.discovery.fetch = failed
    one = client.post(BASE + "/sources/tavily/test").raise_for_status().json()
    assert not one["ok"] and one["used"] == 1
    two = client.post(BASE + "/sources/tavily/test").raise_for_status().json()
    assert not two["ok"] and two["used"] == 1
    assert calls == ["tavily"]


def test_tavily_preserves_shared_eligibility_review_opt_ins():
    base = cfg().model_copy(update={"location": "Worldwide remote", "minimum_months": 4})
    remote = FIXTURE | {
        "title": "Backend Developer Intern at Example • Remote | Wellfound",
        "content": "Location: Remote\nEmployment type: Internship\nBuild Python APIs.",
    }
    row = tavily.parse_response({"results":[remote]}, KEY)["rows"][0]
    rejection = {}
    assert normalize(row, base, [], rejections=rejection) is None
    assert rejection == {"unknown_remote": 1}
    remote_only = base.model_copy(update={"allow_unknown_remote": True})
    rejection = {}
    assert normalize(row, remote_only, [], rejections=rejection) is None
    assert rejection == {"unknown_duration": 1}
    review = normalize(row, remote_only.model_copy(update={"allow_unknown_duration": True}), [])
    assert review and review["description_is_snippet"] and review["priority"] == 0
    assert set(review["eligibility_review"]["reasons"]) == {"unknown_remote", "unknown_duration"}
    restricted = remote | {"content": "Location: Everywhere\nHires remotely in: United States\nEmployment type: Internship"}
    row = tavily.parse_response({"results":[restricted]}, KEY)["rows"][0]
    assert normalize(row, remote_only.model_copy(update={"allow_unknown_duration": True}), []) is None
    too_short = remote | {"content": "Location: Remote\nEmployment type: Internship\nBuild Python APIs for 2 months."}
    row = tavily.parse_response({"results":[too_short]}, KEY)["rows"][0]
    assert normalize(row, remote_only.model_copy(update={"allow_unknown_duration": True}), []) is None



def test_stagiaires_bare_numeric_and_slug_share_listing_identity():
    bare = "https://www.stagiaires.ma/stage-emploi-maroc/123456"
    slug = "https://stagiaires.ma/stage-emploi-maroc/123456-stage-developpeur-backend"
    first, second = tavily.direct_listing(bare), tavily.direct_listing(slug + "?utm_source=search")
    assert first is not None and second is not None
    assert first[0] == bare and second[0] == slug
    assert first[1:] == second[1:] and first[1] == bare
    result = tavily.parse_response({"results": [FIXTURE | {"url": bare}, FIXTURE | {"url": slug}]}, KEY)
    assert len(result["rows"]) == 1 and result["non_listing"] == 1
