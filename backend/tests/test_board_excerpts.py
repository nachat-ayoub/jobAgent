from datetime import UTC, datetime
import pytest

from app.discovery import boards
from app.discovery.rules import Config, normalize
TODAY = datetime.now(UTC).date().isoformat()
LINK = "https://wellfound.com/jobs/123456-backend-developer-intern"
FIXTURE = {
    "url": LINK + "?utm_source=search",
    "title": "Backend Developer Intern at Example • Casablanca, Morocco | Wellfound",
    "content": f"Location: Casablanca, Morocco\nEmployment type: Internship\nDate posted: {TODAY}\nBuild REST APIs in Python for 6 months.",
    "score": 0.94,
}


def cfg(**changes):
    return Config(keyword="backend", location="Morocco", sources=["wellfound"], kind="internship", days=30, **changes)


def test_parser_rejects_nonlisting_wrong_region_conflict_and_keeps_unknown_date():
    remote = {"url": "https://wellfound.com/jobs/123457-backend-developer-intern",
              "title": "Backend Developer Intern at Example • Everywhere | Wellfound",
              "content": "Location: Everywhere\nHires remotely in: United States\nEmployment type: Internship"}
    unknown = FIXTURE | {"url": "https://wellfound.com/jobs/123458-backend-developer-intern",
                        "content": "Location: Casablanca, Morocco\nEmployment type: Internship\nBuild Python APIs.",
                        "published_date": TODAY}
    results = boards.parse_response({"results": [
        FIXTURE, FIXTURE | {"url": LINK + "?ref=test2"},
        {"url": "https://wellfound.com/role/l/software-engineer/morocco", "title": "Job category"},
        {"url": "https://example.com/blog/jobs/1234-backend-engineer", "title": "Job guide"},
        remote, unknown,
    ]}, "wellfound")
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
    "https://stagiaires.ma/stage-emploi-maroc/1234-recrutement-developpeur",
    "https://www.stagiaires.ma/stage-emploi-maroc/1234",
    "https://ma.linkedin.com/jobs/view/offre-de-stage-pr%C3%A9-embauche-123456",
])
def test_direct_job_path_variants(url):
    assert boards.direct_listing(url)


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
    assert boards.direct_listing(url) is None


def test_boards_preserves_shared_eligibility_review_opt_ins():
    base = cfg().model_copy(update={"location": "Worldwide remote", "minimum_months": 4})
    remote = FIXTURE | {
        "title": "Backend Developer Intern at Example • Remote | Wellfound",
        "content": "Location: Remote\nEmployment type: Internship\nBuild Python APIs.",
    }
    row = boards.parse_response({"results":[remote]}, "wellfound")["rows"][0]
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
    row = boards.parse_response({"results":[restricted]}, "wellfound")["rows"][0]
    assert normalize(row, remote_only.model_copy(update={"allow_unknown_duration": True}), []) is None
    too_short = remote | {"content": "Location: Remote\nEmployment type: Internship\nBuild Python APIs for 2 months."}
    row = boards.parse_response({"results":[too_short]}, "wellfound")["rows"][0]
    assert normalize(row, remote_only.model_copy(update={"allow_unknown_duration": True}), []) is None



def test_stagiaires_bare_numeric_and_slug_share_listing_identity():
    bare = "https://www.stagiaires.ma/stage-emploi-maroc/123456"
    slug = "https://stagiaires.ma/stage-emploi-maroc/123456-stage-developpeur-backend"
    first, second = boards.direct_listing(bare), boards.direct_listing(slug + "?utm_source=search")
    assert first is not None and second is not None
    assert first[0] == bare and second[0] == slug
    assert first[1:] == second[1:] and first[1] == bare
    result = boards.parse_response({"results": [FIXTURE | {"url": bare}, FIXTURE | {"url": slug}]}, "stagiaires")
    assert len(result["rows"]) == 1 and result["non_listing"] == 1
