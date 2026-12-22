from pathlib import Path

from test_profile import authorize, directory, local, save, snapshot

BASE = "/api/profile/documents"


def test_review_prompt_exact_saved_version_and_privacy(directory):
    with local(directory) as c:
        assert c.get(BASE + "/1/review-prompt").status_code == 401
        authorize(c, directory)
        key = (Path(directory) / "profile.key").read_text().strip()
        for section, value, fields in [
            ("name", "Original Candidate", {}),
            ("email", "old@example.org", {}),
            ("phone", "+212 612 345 678", {}),
            ("website", "https://example.org/private-portfolio", {}),
            ("skill", "Python", {}),
            ("skill", "React", {}),
            ("skill", "COBOL", {}),
            ("project", "Synthetic API", {"responsibilities": "Implemented REST APIs", "technologies": "Python", "details": "API integration; key " + key}),
            ("answer", "Private screening question", {"answer": "Private screening response"}),
            ("repository", "Unrelated private repository", {"url": "https://example.org/private-repo"}),
        ]:
            assert save(c, section, value, fields=fields).is_success
        jobs = []
        for title, description in [("Backend role", "Required: Python and React. Build REST APIs."),
                                   ("Separate frontend role", "TypeScript and unrelated requirements.")]:
            response = c.post("/api/profile/discovery/jobs/manual", json={
                "title": title, "company": "Synthetic Employer", "url": "https://example.org/" + title.split()[0],
                "description": description,
            })
            assert response.is_success, response.text
            jobs.append(response.json()["id"])
        options = {"job_id": jobs[0], "language": "en"}
        draft = c.post(BASE + "/draft", json=options).json()
        entries = {entry["value"]: entry["id"] for entry in draft["entries"]}
        chosen = [entries[value] for value in ("Original Candidate", "old@example.org", "+212 612 345 678", "https://example.org/private-portfolio", "Python")]
        first = c.post(BASE, json=options | {"revision": draft["revision"], "entries": chosen})
        assert first.is_success, first.text
        row = first.json()
        second = c.post(BASE, json=options | {"revision": draft["revision"], "entries": chosen + [entries["React"]]})
        assert second.is_success and second.json()["version"] == 2
        assert save(c, "name", "Updated Candidate", entry_id=entries["Original Candidate"]).is_success
        assert save(c, "email", "new@example.org", entry_id=entries["old@example.org"]).is_success
        response = c.get(f"{BASE}/{row['id']}/review-prompt")
        assert response.is_success, response.text
        assert response.headers["cache-control"] == "no-store"
        prompt = response.json()["prompt"]
        cv = prompt.split("EXACT SAVED CV VERSION 1", 1)[1].split("CURRENT RELEVANT VERIFIED PROFILE EVIDENCE", 1)[0]
        assert "Python" in cv and "React" not in cv
        # The missing-but-verified skill is available for improving the older CV.
        assert "React" in prompt.split("CURRENT RELEVANT VERIFIED PROFILE EVIDENCE", 1)[1]
        assert "Backend role" in prompt and "Separate frontend role" not in prompt
        assert "score out of 10" in prompt and "NOT an ATS score" in prompt
        assert "changed since this CV" in prompt
        for excluded in ("Original Candidate", "Updated Candidate", "old@example.org", "new@example.org",
                         "+212 612 345 678", "private-portfolio", key, "Private screening", "Unrelated private repository", "COBOL"):
            assert excluded not in prompt
        assert c.get(f"{BASE}/{row['id']}/review-prompt", headers={"Origin": "https://outside.example"}).status_code == 403
        assert c.get(BASE + "/99999/review-prompt").status_code == 404
        assert c.post(f"{BASE}/{row['id']}/delete", json={}).is_success
        assert c.get(f"{BASE}/{row['id']}/review-prompt").status_code == 404
        assert len(snapshot(c)["entries"]) > 0


def test_only_saved_tailored_cv_rejected(directory):
    with local(directory) as client:
        authorize(client, directory)
        assert save(client, "name", "Synthetic Candidate").is_success
        assert save(client, "skill", "Python").is_success
        for options in ({}, {"kind": "email"}):
            draft = client.post(BASE + "/draft", json=options).json()
            document = client.post(BASE, json=options | {"revision": draft["revision"], "entries": draft["selected"]})
            assert document.is_success, document.text
            assert client.get(f"{BASE}/{document.json()['id']}/review-prompt").status_code == 422
