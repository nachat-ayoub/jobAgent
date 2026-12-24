"""Fit ranking is distinct from strict evidence and has no external inference."""
from datetime import UTC, datetime
from sqlalchemy.orm import Session
from app.discovery.models import Job
from app.matching.rules import VERSION
from app.matching.api import strong_assessment
from sqlalchemy import select
from test_profile import client, directory, save
from test_discovery import BASE


def create(client, slug, title, description, *, snippet=False, review=False):
    ident=client.post(BASE+"/jobs/manual",json={
        "url":f"https://example.org/{slug}","title":title,"company":"Example",
        "location":"Casablanca, Morocco","description":description,
    }).raise_for_status().json()["id"]
    with Session(client.app.state.engine) as db, db.begin():
        job=db.get(Job,ident)
        job.description_is_snippet=snippet
        if review:
            job.eligibility_review={"reasons":["unknown_duration"]}
    return ident


def test_role_only_and_excerpt_have_useful_estimates_without_strong_match(client):
    for section, label in [("programming","JavaScript"),("framework","React"),("framework","Next.js"),
                           ("skill","REST API"),("skill","PostgreSQL")]:
        save(client,section,label).raise_for_status()
    role=create(client,"role","Backend Developer Intern","Responsibilities: Build APIs and database services.")
    excerpt=create(client,"excerpt","Frontend React Internship","Develop web user interfaces.",snippet=True,review=True)
    generic=create(client,"generic","Stage PFE","An internship opportunity.")
    for key in (role,excerpt,generic):
        client.post(BASE+f"/jobs/{key}/analyze",json={}).raise_for_status()
    role_row=client.get(BASE+f"/jobs/{role}").json()
    partial=client.get(BASE+f"/jobs/{excerpt}").json()
    missing=client.get(BASE+f"/jobs/{generic}").json()
    assert role_row["fit_estimate"]>=75 and role_row["match_score"] is None
    assert 65 <= partial["fit_estimate"] < 100 and partial["fit_confidence"]<=35
    assert partial["fit_status"]=="provisional" and partial["match_score"] is None
    assert missing["fit_estimate"] is None
    listed=client.get(BASE+"/jobs?relevance=all&sort=match_score&match_scope=estimate&min_match=70").json()
    assert {row["id"] for row in listed["items"]}=={role,excerpt}
    assert client.get(BASE+"/jobs?relevance=all&match_scope=strict&min_match=75").json()["total"]==0
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(Job.id).where(*strong_assessment(75))) is None


def test_transferable_skill_has_partial_credit_not_verified_proficiency(client):
    save(client,"programming","JavaScript").raise_for_status()
    save(client,"framework","React").raise_for_status()
    direct=create(client,"direct","Frontend developer internship","Required: React. Responsibilities: Build frontend software.")
    related=create(client,"related","Frontend developer internship","Required: Angular. Responsibilities: Build frontend software.")
    different=create(client,"other","Embedded software internship","Required: FPGA. Responsibilities: Embedded hardware verification.")
    scores=[]
    for ident in (direct,related,different):
        result=client.post(BASE+f"/jobs/{ident}/analyze",json={}).raise_for_status().json()
        scores.append(result)
    assert scores[0]["fit_estimate"]>scores[1]["fit_estimate"]>scores[2]["fit_estimate"]
    assert scores[1]["technical_groups"][0]["status"]=="transferable"
    assert "Angular" in scores[1]["required_gaps"] and "Angular" not in scores[1]["matching"]
    listed=client.get(BASE+"/jobs?relevance=all&sort=match_score&match_scope=estimate").json()["items"]
    assert [row["id"] for row in listed]==[direct,related,different]


def test_stale_fit_hidden_until_reanalysis(client):
    save(client,"programming","Python").raise_for_status()
    key=create(client,"old","Python backend internship","Required: Python.")
    with Session(client.app.state.engine) as db, db.begin():
        job=db.get(Job,key)
        job.analysis={"version":"matching-v9","fit_estimate":95,"fit_confidence":90}
        job.match_score=95
    row=client.get(BASE+f"/jobs/{key}").json()
    assert row["fit_estimate"] is None and row["match_score"] is None
    client.post(BASE+f"/jobs/{key}/analyze",json={}).raise_for_status()
    row=client.get(BASE+f"/jobs/{key}").json()
    assert row["analysis"]["version"]==VERSION and row["fit_estimate"] is not None


def test_ai_engineering_title_without_description_gets_bounded_estimate(client):
    save(client,"skill","REST API").raise_for_status()
    save(client,"programming","JavaScript").raise_for_status()
    key=create(client,"ai-title","Delivery AI Engineering Intern","",snippet=True)
    result=client.post(BASE+f"/jobs/{key}/analyze",json={}).raise_for_status().json()
    assert result["fit_estimate"] is not None and result["fit_confidence"] <= 25
    assert result["fit_status"]=="provisional" and result["score"] is None
    assert any(item["topic"]=="AI application development" and item["scope"]=="transferable" for item in result["role_evidence"])
