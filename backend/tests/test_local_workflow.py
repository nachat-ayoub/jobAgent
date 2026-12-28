"""Offline smoke test covering the user's normal API workflow with only synthetic data."""
from test_profile import authorize, directory, local, save
from test_discovery import BASE as DISCOVERY, ROW, finish


def test_local_discovery_to_application_smoke(directory):
    docs = "/api/profile/documents"
    applications = "/api/profile/applications"
    with local(directory) as client:
        assert client.get("/api/health").json()["status"] == "ready"
        assert client.get(DISCOVERY + "/jobs").status_code == 401
        authorize(client, directory)
        save(client, "name", "Synthetic Candidate").raise_for_status()
        save(client, "email", "candidate@example.org").raise_for_status()
        save(client, "skill", "Python").raise_for_status()
        save(client, "project", "Synthetic API", fields={
            "technologies": "Python", "responsibilities": "Implemented REST API tests in Python.",
            "wording_en": "Implemented REST API tests in Python.",
        }).raise_for_status()
        client.post(DISCOVERY + "/agent/provider", json={"provider":"template"}).raise_for_status()
        async def fixture(source, config):
            assert source == "himalayas"
            row = ROW | {"plain":"Required: Python and Docker. Preferred: SQL. English. 6 months."}
            return {"rows":[row, row]}
        client.app.state.discovery.fetch = fixture
        config = {"sources":["himalayas"], "keyword":"Stage PFE", "location":"Morocco", "days":7}
        client.post(DISCOVERY+"/searches", json=config).raise_for_status()
        completed = finish(client)
        assert completed["status"] == "completed"
        assert completed["reports"][0]["added"] == 1
        assert completed["reports"][0]["existing"] == 1
        listing, = client.get(DISCOVERY+"/jobs").raise_for_status().json()["items"]
        job = listing["id"]
        client.post(DISCOVERY+f"/jobs/{job}/analyze", json={}).raise_for_status()
        detail = client.get(DISCOVERY+f"/jobs/{job}").raise_for_status().json()
        assert detail["analysis"]["score"] is not None
        client.post(DISCOVERY+f"/jobs/{job}/state",json={"state":"shortlisted"}).raise_for_status()
        options = {"job_id":job,"language":"en", "template":"engineeringresumes-compact"}
        draft = client.post(docs+"/draft",json=options).raise_for_status().json()
        cv = client.post(docs,json=options | {"revision":draft["revision"],"entries":draft["selected"]}).raise_for_status().json()
        pdf = client.get(docs+f"/{cv['id']}/file").raise_for_status()
        assert pdf.content.startswith(b"%PDF-")
        application = client.post(applications,json={"job_id":job}).raise_for_status().json()
        key = application["id"]
        row = client.get(applications+f"/{key}").raise_for_status().json()
        assert row["status"] != "applied"
        assert client.get(DISCOVERY+"/logs").raise_for_status().json()["entries"]
    with local(directory) as client:
        authorize(client, directory)
        assert client.get(DISCOVERY+"/jobs").raise_for_status().json()["total"] == 1
        assert client.get(docs+f"/{cv['id']}/file").raise_for_status().content == pdf.content
        assert client.get(applications+f"/{key}").raise_for_status().json()["status"] != "applied"
        assert client.get(DISCOVERY+"/agent").raise_for_status().json()["provider"] == "template"
