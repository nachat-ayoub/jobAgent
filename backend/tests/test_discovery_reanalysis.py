"""Regressions for a rediscovered provisional opportunity's assessment state."""
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.discovery.models import Job, SourceLimit
from test_discovery import BASE, ROW, finish
from test_profile import client, directory


def test_same_provisional_rediscovery_does_not_leave_analysis_permanently_stale(client):
    row = ROW | {"location": "Remote", "is_remote": True, "plain": "Develop APIs using Python."}

    async def mocked(source, config):
        return {"rows": [row]}

    client.app.state.discovery.fetch = mocked
    config = {"sources": ["himalayas"], "keyword": "backend", "location": "Worldwide remote",
              "minimum_months": 4, "allow_unknown_duration": True, "allow_unknown_remote": True}
    client.post(BASE + "/searches", json=config).raise_for_status()
    finish(client)
    key = client.get(BASE + "/jobs?relevance=eligibility_review").json()["items"][0]["id"]
    path = BASE + f"/jobs/{key}"
    first = client.post(path + "/analyze", json={}).raise_for_status().json()
    assert first["score"] is None
    assert client.get(path).json()["analysis_state"] == "current"

    with Session(client.app.state.engine) as db, db.begin():
        db.execute(delete(SourceLimit))
    client.post(BASE + "/searches", json=config).raise_for_status()
    finish(client)
    # Repeated unchanged evidence shouldn't invalidate the saved analysis.
    assert client.get(path).json()["analysis_state"] == "current"

    # Recover an already-stuck analysis created by older builds with an unchanged cache key.
    with Session(client.app.state.engine) as db, db.begin():
        db.get(Job, key).analysis_stale_reason = "Eligibility needs review"
    assert client.get(path).json()["analysis_state"] == "stale"
    result = client.post(path + "/analyze", json={}).raise_for_status().json()
    detail = client.get(path).json()
    assert result == first and detail["analysis_state"] == "current"
    assert detail["analysis_stale_reason"] is None and detail["match_score"] is None

    # Adding only an employer link is not new eligibility evidence.
    client.post(path + "/enrich", json={"employer_url": "https://company.org/jobs/1"}).raise_for_status()
    assert client.get(path).json()["analysis_state"] == "current"

    # A stricter discovery criterion is a meaningful change and must still
    # invalidate, while preserving the original review and candidate history.
    with Session(client.app.state.engine) as db, db.begin():
        db.execute(delete(SourceLimit))
    client.post(BASE + "/searches", json={**config, "minimum_months": 6}).raise_for_status()
    finish(client)
    changed = client.get(path).json()
    assert changed["analysis_state"] == "stale"
    assert changed["eligibility_review"]["minimum_months"] == 6
    assert changed["previous_analysis"] == first and changed["match_score"] is None
    client.post(path + "/analyze", json={}).raise_for_status()
    assert client.get(path).json()["analysis_state"] == "current"
