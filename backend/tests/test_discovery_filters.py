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

def test_result_filters(client):
    async def mocked(source, config):
        return {"rows":[ROW]}
    client.app.state.discovery.fetch = mocked
    client.post(BASE+"/searches",json={"sources":["himalayas"],"keyword":"Stage PFE","location":"Morocco"}).raise_for_status()
    finish(client)
    assert client.get(BASE+"/jobs?min_match=75").json()["total"] == 0
    assert client.get(BASE+"/jobs?max_age=7&hide_duplicates=true").json()["total"] == 1


def test_worldwide_duplicate_aliases_are_reviewable_not_auto_merged(client):
    from test_discovery import enable_index
    enable_index(client)
    from app.discovery.duplicates import same_city
    assert same_city("Worldwide", "Worldwide remote")
    assert not same_city("US only", "Worldwide")
    rows = {
        "himalayas": ROW | {"id": "123", "job_url": "https://remotive.com/remote-jobs/example-123",
                           "location": "Worldwide", "is_remote": True},
        "indeed": ROW | {"id": "456", "job_url": "https://jobicy.com/jobs/example-456",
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
    client.post(BASE + "/searches", json={"sources": ["himalayas"], "keyword": "backend",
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


def test_uncertain_eligibility_filters():
    config = Config(keyword="backend", location="Worldwide remote", minimum_months=4)
    eligible = ROW | {"location": "Everywhere", "is_remote": True, "plain": "Develop APIs using Python. Internship 4 months."}
    assert normalize(eligible, config, [])["eligibility_review"] is None
    for restriction in (
        "Candidates must be based in India/Pakistan.",
        "Hires remotely in India or Pakistan.",
        "Location: India/Pakistan.",
        "Work from anywhere in India.",
    ):
        assert normalize(eligible | {"plain": eligible["plain"] + "\n" + restriction},
                         config.model_copy(update={"allow_unknown_remote": True}), []) is None
    unknown = eligible | {"location": "Remote", "plain": "Develop APIs using Python."}
    assert normalize(unknown, config, []) is None
    review_config = config.model_copy(update={"allow_unknown_remote": True, "allow_unknown_duration": True})
    review = normalize(unknown, review_config, [])["eligibility_review"]
    assert set(review["reasons"]) == {"unknown_remote", "unknown_duration"}
    assert review["minimum_months"] == 4
    assert normalize(unknown | {"plain": "Develop APIs using Python for 3 months."}, review_config, []) is None
    assert normalize(eligible | {"min_months": 3, "max_months": 3}, review_config, []) is None
    assert normalize(eligible | {"plain": "Develop APIs for 6 months. Internship duration: 3 months."}, review_config, []) is None
    assert normalize(eligible | {"plain": "6 months of experience required."}, review_config, [])["eligibility_review"]["reasons"] == ["unknown_duration"]
    assert normalize(eligible | {"min_months": 6, "max_months": 6}, review_config, [])["eligibility_review"]["reasons"] == ["duration_conflict"]
    assert normalize(eligible | {"location": "Remote", "plain": "Worldwide remote. Develop APIs for 4 months."}, config, [])["location"] == "Worldwide remote"
    assert normalize(eligible | {"plain": "Develop APIs for 4 months. Our offices are in India."}, config, [])["eligibility_review"] is None


def test_review_lane_does_not_score_or_notify_and_owner_can_resolve(client):
    from sqlalchemy.orm import Session
    from app.discovery.models import Job
    from app.discovery.availability import active_opportunities
    from app.matching.api import strong_assessment
    from app.matching.rules import VERSION
    from app.discord_bot.messages import refresh_delivery
    from sqlalchemy import select
    import time

    unknown = ROW | {"location": "Remote", "is_remote": True, "plain": "Develop APIs using Python."}
    confirmed = ROW | {"id": "other", "job_url": "https://example.org/jobs/2", "location": "Worldwide remote",
                       "is_remote": True, "plain": "Develop APIs using Python for 4 months."}
    async def mocked(source, config):
        return {"rows": [unknown, confirmed]}
    client.app.state.discovery.fetch = mocked
    client.post(BASE + "/searches", json={"sources": ["himalayas"], "keyword": "backend", "location": "Worldwide remote",
                                        "minimum_months": 4, "allow_unknown_duration": True,
                                        "allow_unknown_remote": True}).raise_for_status()
    finish(client)
    active = client.get(BASE + "/jobs?relevance=useful").json()["items"]
    pending = client.get(BASE + "/jobs?relevance=eligibility_review").json()["items"]
    assert len(active) == len(pending) == 1
    key = pending[0]["id"]
    assert pending[0]["match_score"] is None
    assert client.post(BASE + f"/jobs/{key}/analyze").json()["score"] is None
    with Session(client.app.state.engine) as db, db.begin():
        job = db.get(Job, key)
        job.match_score = 99
        job.analysis = {"version": VERSION, "required_gaps": []}
    assert client.get(BASE + "/jobs?min_match=75").json()["total"] == 0
    assert client.get(BASE + f"/jobs/{key}").json()["match_score"] is None
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(Job.id).where(Job.id == key, *active_opportunities())) is None
        assert db.scalar(select(Job.id).where(Job.id == key, *strong_assessment(75))) is None
        assert refresh_delivery(db, f"job:{key}", time.time(), 75, "") is None
    client.post(BASE + f"/jobs/{key}/enrich", json={"location": "Worldwide remote", "duration_months": 3}).raise_for_status()
    assert client.get(BASE + f"/jobs/{key}").json()["eligibility_review"]["reasons"] == ["duration_incompatible"]
    client.post(BASE + f"/jobs/{key}/enrich", json={"duration_months": 4}).raise_for_status()
    resolved = client.get(BASE + f"/jobs/{key}").json()
    assert resolved["eligibility_review"] is None and resolved["match_score"] is None
    assert client.get(BASE + "/jobs?relevance=eligibility_review").json()["total"] == 0
