from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.discovery.models import Job
from app.discovery.rules import Config, relevance_label, relevance_priority
from test_discovery import BASE, ROW, finish
from test_discovery import enable_index
LINK = "https://ma.jooble.org/jdp/8319274"


def historical(cfg, **changes):
    from app.discovery.rules import normalize
    row = ROW | {"job_url": LINK, "plain": "Develop a web API.", "description": "<p>Develop a web API.</p>"} | changes
    return normalize(row, cfg, []) | {"published": None, "jooble_url": LINK, "description_is_snippet": True,
        "jooble_updated": datetime(2026, 12, 12, 6, 15, 35), "jooble_updated_local": True}
from test_profile import client, directory


@pytest.mark.parametrize(("title", "description", "expected"), [
    ("Stage PFE en fiscalité", "Préparer des déclarations et des dossiers fiscaux.", "irrelevant"),
    ("Legal Intern", "Prepare legal paperwork for a software company.", "irrelevant"),
    ("Stage gestion administrative", "Suivi administratif et organisation des réunions.", "irrelevant"),
    ("Stage contrôle interne", "Audit des procédures administratives.", "irrelevant"),
    ("Supply Chain Internship", "Coordinate logistics and inventory.", "irrelevant"),
    ("Industrial Engineering Intern", "Improve assembly and mechanical tooling.", "irrelevant"),
    ("Stage informatique pour la supply chain", "Développer une API pour piloter le stock.", "relevant"),
    ("Automotive Engineering Intern", "Implement test scripts for an FPGA platform.", "relevant"),
    ("Ingénieur logiciel embarqué PFE", "", "relevant"),
    ("Stage assurance qualité", "Tester des logiciels et automatiser les campagnes.", "relevant"),
    ("Stage PFE 2027", "An opportunity to explore several departments.", "uncertain"),
    ("Industrial Engineering Junior", "A prior internship is welcome.", "not_internship"),
])
def test_role_classification(title, description, expected):
    assert relevance_label(relevance_priority(title, description)) == expected


def test_discovery_quality_filters_and_jooble_timestamp(client):
    from app.discovery.rules import normalize
    from app.discovery.service import store_job

    cfg = Config(location="Morocco", keyword="Stage PFE informatique")
    with Session(client.app.state.engine) as db, db.begin():
        job, _ = store_job(db, "jooble", historical(cfg, title="Embedded Systems Intern"))
        key = job.id
    client.post(BASE + "/jobs/manual", json={"title":"Legal Intern", "url":"https://example.org/legal"}).raise_for_status()
    query = BASE + "/jobs?relevance=useful&source=jooble&date_status=unknown&completeness=incomplete&analysis_state=pending"
    result = client.get(query).raise_for_status().json()
    assert result["total"] == 1 and result["items"][0]["id"] == key
    detail = client.get(BASE + f"/jobs/{key}").json()
    assert detail["published"] is None and detail["jooble_updated"] == "2026-12-12T06:15:35"
    assert detail["jooble_updated_local"] and detail["discovered_at"]
    assert client.get(BASE + "/jobs?relevance=useful").json()["total"] == 1
    assert client.get(BASE + "/jobs?relevance=irrelevant").json()["total"] == 1


def test_possible_duplicates_keep_independent_records_and_can_be_reviewed(client):

    direct = ROW | {"title": "Stage PFE Backend APIs", "job_url":"https://jobs.smartrecruiters.com/Scalian/744000123456789"}
    enable_index(client)
    excerpt = [direct | {"job_url": "https://wellfound.com/jobs/123456-stage", "company": "Synthetic Employer Maroc",
                         "web_search": True}]

    async def fetch(provider, _):
        return {"rows": [direct] if provider == "himalayas" else excerpt}

    client.app.state.discovery.fetch = fetch
    client.post(BASE + "/searches", json={"sources":["himalayas","wellfound"],"location":"Morocco","days":0}).raise_for_status()
    assert finish(client)["status"] == "completed"
    jobs = client.get(BASE + "/jobs").json()["items"]
    assert len(jobs) == 2
    direct_id = next(job["id"] for job in jobs if job["source"] == "himalayas")
    wellfound_id = next(job["id"] for job in jobs if job["source"] == "wellfound")
    detail = BASE + f"/jobs/{wellfound_id}"
    a, = client.get(detail).json()["duplicate_candidates"]
    assert a["id"] == direct_id and a["status"] == "possible"
    assert client.post(detail + "/duplicate-review", json={"job_id":999, "same_opportunity":True}).status_code == 409
    client.post(detail + "/state", json={"state":"shortlisted"}).raise_for_status()
    client.post(detail + "/duplicate-review", json={"job_id":direct_id, "same_opportunity":True}).raise_for_status()
    assert client.get(detail).json()["duplicate_candidates"][0]["status"] == "confirmed"
    assert client.get(detail).json()["state"] == "shortlisted" and client.get(BASE + "/jobs").json()["total"] == 2
    assert client.get(BASE + "/jobs?hide_duplicates=true").json()["total"] == 2
    client.post(detail + "/state", json={"state":"discovered"}).raise_for_status()
    assert client.get(BASE + "/jobs?hide_duplicates=true").json()["total"] == 1
    assert client.get(BASE + "/jobs?hide_duplicates=true&source=wellfound").json()["total"] == 1

    # A pasted canonical employer link opens the existing direct source record.
    response = client.post(BASE + "/jobs/manual", json={"url":direct["job_url"] + "?utm_campaign=sample"})
    assert response.raise_for_status().json() == {"id":direct_id, "created":False}


def test_authorized_direct_listing_enriches_existing_confirmed_aggregator(client):
    from app.discovery.rules import normalize
    from app.discovery.service import store_job

    cfg = Config(location="Morocco")
    employer_url = "https://jobs.smartrecruiters.com/Scalian/744000123456789-role"
    with Session(client.app.state.engine) as db, db.begin():
        item, _ = store_job(db, "jooble", historical(cfg))
        job_id = item.id
    client.post(BASE + f"/jobs/{job_id}/enrich", json={"employer_url":employer_url}).raise_for_status()
    with Session(client.app.state.engine) as db, db.begin():
        item, created = store_job(db, "scalian", normalize(ROW | {"job_url":employer_url, "date_posted":str(datetime.now(UTC).date())}, cfg, []))
        assert not created and item.id == job_id
    stored = client.get(BASE + f"/jobs/{job_id}").json()
    assert stored["jooble_url"] == LINK and stored["description_source"] == "scalian"
    assert not stored["description_is_snippet"] and stored["description"] == ROW["plain"]
    assert "Develop a web API" in stored["original_description"]
