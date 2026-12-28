from test_profile import client, directory
from test_discovery import BASE
from test_boards import LINKS

PREVIEW = BASE + "/collector/preview"
IMPORT = BASE + "/collector/import"
POST = {"source":"linkedin", "url":LINKS["linkedin"], "title":"Acme hiring Backend Intern in Rabat, Morocco",
        "description":"Develop backend software."}
BATCH = {"format":"jobagent-collector-v1", "jobs":[POST, POST, {"source":"indeed","url":LINKS["indeed"],
                                                               "title":"Stage Backend - Casablanca"}]}


def test_batch_selection_and_replay(client):
    rows = client.post(PREVIEW, json=BATCH).raise_for_status().json()
    assert [r["status"] for r in rows] == ["new", "duplicate", "new"]
    assert rows[0]["company"] == "Acme" and rows[0]["location"] == "Rabat, Morocco"
    assert client.get(BASE + "/jobs").json()["total"] == 0
    body = {"batch":BATCH, "selected":[0]}
    assert client.post(IMPORT, json=body).json() == {"added":1, "skipped":0}
    job, = client.get(BASE + "/jobs").json()["items"]
    assert job["source"] == "linkedin" and job["description_is_snippet"]
    path = BASE + f"/jobs/{job['id']}"
    client.post(path+"/state",json={"state":"dismissed"}).raise_for_status()
    assert client.post(IMPORT, json=body).json() == {"added":0,"skipped":1}
    assert client.get(path).json()["state"] == "dismissed"
    assert client.post(PREVIEW,json=BATCH).json()[0]["status"] == "saved"


def test_batch_rejects_invalid_and_unauthorized(client):
    for bad in [POST | {"source":"indeed"}, POST | {"url":"javascript:alert(1)"},
                POST | {"published":"2099-05-22"}, POST | {"title":" "}, POST | {"source":"himalayas"}]:
        batch = BATCH | {"jobs":[POST,bad]}
        assert client.post(IMPORT,json={"batch":batch,"selected":[0,1]}).status_code == 422
    for ids in ([],[3],[-1],[1,1]):
        assert client.post(IMPORT,json={"batch":BATCH,"selected":ids}).status_code == 422
    assert client.get(BASE + "/jobs").json()["total"] == 0
    del client.headers["X-JobAgent-Key"]
    assert client.post(PREVIEW,json=BATCH).status_code == 401
    assert client.post(IMPORT,json={"batch":BATCH,"selected":[0]}).status_code == 401


def test_large_batch_and_existing_manual_link(client):
    client.post(BASE + "/jobs/manual",json={"url":POST["url"],"title":"Manual"}).raise_for_status()
    batch = BATCH | {"jobs":[POST] + [{"title":"Backend Intern", "source":"himalayas",
        "url":f"https://himalayas.app/companies/example/jobs/intern-{i}", "description":"a"*3000} for i in range(99)]}
    assert client.post(PREVIEW,json=batch).raise_for_status().json()[0]["status"] == "saved"
    assert client.post(IMPORT,json={"batch":batch,"selected":list(range(100))}).json() == {"added":99,"skipped":1}
    assert client.post(PREVIEW,json=batch | {"jobs":batch["jobs"]+[POST]}).status_code == 422


def test_download_contains_only_extension_files(client):
    from io import BytesIO
    from zipfile import ZipFile
    import json

    result = client.get(BASE + "/collector/extension.zip").raise_for_status()
    with ZipFile(BytesIO(result.content)) as archive:
        assert set(archive.namelist()) == {"manifest.json","launch.js","collector.html","collector.js","style.css",
                                           "icon16.png","icon32.png","icon48.png","icon128.png"}
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["manifest_version"] == 3
        for size, name in manifest["icons"].items():
            assert int.from_bytes(archive.read(name)[16:20], "big") == int(size)
        assert manifest["icons"] == manifest["action"]["default_icon"]
        assert "clipboardRead" not in manifest["permissions"]
    del client.headers["X-JobAgent-Key"]
    assert client.get(BASE + "/collector/extension.zip").status_code == 401
