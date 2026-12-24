"""Local matching for manual discovery and all saved active opportunities."""
from sqlalchemy.orm import Session
from app.discovery.models import Job
from test_discovery import BASE, ROW, finish
from test_profile import client, directory, save


def test_manual_discovery_automatically_analyzes_new_complete_jobs(client):
    save(client, "skill", "Python")
    async def mocked(source, config):
        return {"rows": [ROW | {"plain": "Responsibilities: Build APIs. Required: Python."}]}
    client.app.state.discovery.fetch = mocked
    cfg = {"sources": ["arbeitnow"], "keyword": "backend", "location": "Morocco", "days": 30}
    client.post(BASE + "/searches", json=cfg).raise_for_status()
    assert finish(client)["status"] == "completed"
    job = client.get(BASE + "/jobs").json()["items"][0]
    assert job["analysis_state"] == "current"
    result = client.get(BASE + f"/jobs/{job['id']}").json()["analysis"]
    assert result["model"] is None and result["status"] == "Rules only"
    assert "Python" in result["matching"]
    assert client.post(BASE + "/jobs/analyze-pending", json={}).json() == {
        "analyzed": 0, "remaining": 0, "no_profile": False,
    }


def test_bulk_crosses_pages_and_estimates_provisional_leads(client):
    save(client, "skill", "Python")
    ids = []
    for idx in range(30):
        result = client.post(BASE + "/jobs/manual", json={
            "url": f"https://example.org/career/{idx}",
            "title": f"Backend developer internship {idx}", "company": "Synthetic",
            "location": "Morocco", "description": "Responsibilities: Build APIs. Required: Python.",
        }).raise_for_status().json()
        ids.append(result["id"])
    with Session(client.app.state.engine) as db, db.begin():
        db.get(Job, ids[-1]).state = "dismissed"
        db.get(Job, ids[-2]).unavailable = True
        db.get(Job, ids[-3]).description_is_snippet = True
        db.get(Job, ids[-4]).eligibility_review = {"reasons": ["unknown_duration"]}
    first = client.post(BASE + "/jobs/analyze-pending", json={}).raise_for_status().json()
    assert first == {"analyzed": 25, "remaining": 3, "no_profile": False}
    second = client.post(BASE + "/jobs/analyze-pending", json={}).raise_for_status().json()
    assert second == {"analyzed": 3, "remaining": 0, "no_profile": False}
    assert client.get(BASE + "/jobs?analysis_state=current&relevance=all").json()["total"] == 28
    for key in ids[-4:-2]:
        result = client.get(BASE + f"/jobs/{key}").json()
        assert result["analysis"]["fit_status"] == "provisional"
        assert result["fit_estimate"] is not None and result["match_score"] is None
    for key in ids[-2:]:
        assert client.get(BASE + f"/jobs/{key}").json()["analysis"] is None
    assert client.post(BASE + "/jobs/analyze-pending", json={}).json()["analyzed"] == 0


def test_bulk_without_verified_profile_is_explicit(client):
    assert client.post(BASE + "/jobs/analyze-pending", json={}).json() == {
        "analyzed": 0, "remaining": 0, "no_profile": True,
    }
