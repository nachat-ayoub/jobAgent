import json

import pytest

from app.profile.json_profile import JSON_LIMIT, profile_json_schema
from app.profile.schema import CATALOG, Fact
from test_profile import client, directory, save, snapshot


def fact(section, value, **fields):
    return {"section": section, "value": value, "fields": fields}


def upload(client, facts, filename="PROFILE.json"):
    return raw_upload(client, json.dumps({"version": 1, "facts": facts}), filename)


def raw_upload(client, content, filename="PROFILE.json", content_type="application/json"):
    return client.post("/api/profile/imports/json", content=content,
                       headers={"Content-Type": content_type, "X-Profile-Name": filename})


def test_json_schema_matches_catalog_and_requires_unlock(client):
    schema = profile_json_schema()
    for option, (key, spec) in zip(schema["properties"]["facts"]["items"]["oneOf"], CATALOG.items(), strict=True):
        assert option["properties"]["section"]["const"] == key
        assert set(option["properties"]["fields"]["properties"]) == set(spec["fields"])
        assert not option["additionalProperties"]
        assert not option["properties"]["fields"]["additionalProperties"]
    response = client.get("/api/profile/json/schema")
    assert response.json() == schema
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    del client.headers["x-jobagent-key"]
    assert client.get("/api/profile/json/schema").status_code == 401
    assert upload(client, [fact("name", "Example Person")]).status_code == 401


def test_json_import_only_approves_this_batch_and_preserves_conflicts(client):
    assert save(client, "name", "Verified Name").status_code == 204
    assert save(client, "skill", "Git").status_code == 204
    prior = client.post("/api/profile/imports/markdown", content="## Technical skills\n- SQL",
                        headers={"Content-Type": "text/markdown"})
    assert prior.status_code == 201
    unrelated = snapshot(client)["proposals"][0]["id"]
    result = upload(client, [
        fact("name", "Different Name"),
        fact("skill", "Git"),
        fact("skill", "Python"),
        fact("skill", "python"),
        fact("project", "Demo", responsibilities="Built tests", technologies="Python"),
    ])
    assert result.status_code == 201, result.text
    payload = result.json()
    assert payload["duplicates"] == 2
    assert payload["matched_pending"] == []
    proposals = payload["proposals"]
    assert len(proposals) == 3
    assert [p["status"] for p in proposals] == ["conflict", "ready", "ready"]
    state = snapshot(client)
    assert state["revision"] == payload["revision"]
    assert len(state["entries"]) == 2
    ready = [p["id"] for p in proposals if p["status"] == "ready"]
    assert unrelated not in ready
    path = "/api/profile/proposals/approve"
    assert client.post(path, json={"revision": state["revision"], "ids": [p["id"] for p in proposals]}).status_code == 409
    assert client.post(path, json={"revision": state["revision"], "ids": ready}).status_code == 204
    current = snapshot(client)
    assert {p["id"] for p in current["proposals"]} == {unrelated, proposals[0]["id"]}
    assert {r["value"] for r in current["entries"]} == {"Verified Name", "Git", "Python", "Demo"}
    assert client.post(path, json={"revision": state["revision"], "ids": ready}).status_code == 409



def test_json_import_reuses_only_exact_pending_facts(client):
    assert save(client, "name", "Verified Name").status_code == 204
    prior = client.post("/api/profile/imports/markdown", content=(
        "## Full name\n- Value: Other Name\n"
        "## Technical skills\n- Python\n- SQL\n"
        "## Projects\n### Demo\n- Features: Earlier release"),
        headers={"Content-Type": "text/markdown"})
    assert prior.status_code == 201
    before = snapshot(client)
    by_value = {p["value"]: p for p in before["proposals"]}
    result = upload(client, [
        fact("name", "Other Name"),
        fact("skill", "python"),
        fact("project", "Demo", features="New release"),
        fact("programming", "Go"),
    ])
    assert result.status_code == 201, result.text
    preview = result.json()
    assert set(preview["matched_pending"]) == {by_value["Other Name"]["id"], by_value["Python"]["id"]}
    statuses = {p["value"]: p["status"] for p in preview["proposals"]}
    assert statuses == {"Other Name": "conflict", "Python": "ready", "Demo": "conflict", "Go": "ready"}
    assert by_value["SQL"]["id"] not in {p["id"] for p in preview["proposals"]}
    assert by_value["Demo"]["id"] not in {p["id"] for p in preview["proposals"]}
    approval = client.post("/api/profile/proposals/approve", json={
        "revision": preview["revision"],
        "ids": [p["id"] for p in preview["proposals"] if p["status"] == "ready"],
    })
    assert approval.status_code == 204
    state = snapshot(client)
    assert {p["value"] for p in state["entries"]} == {"Verified Name", "Python", "Go"}
    assert {p["value"] for p in state["proposals"]} == {"Other Name", "SQL", "Demo"}

def test_json_import_roundtrips_all_supported_fields(client):
    records = []
    for key, spec in CATALOG.items():
        value = "synthetic@example.test" if key == "email" else "Synthetic " + key
        fields = {name: "Verified first line\nSecond line" for name in spec["fields"]}
        records.append(fact(key, value, **fields))
    result = upload(client, records)
    assert result.status_code == 201, result.text
    assert result.json()["duplicates"] == 0
    assert [Fact.model_validate({k: p[k] for k in ("section", "value", "fields")}).model_dump()
            for p in result.json()["proposals"]] == records


@pytest.mark.parametrize("content", [
    b'{"version":1,"version":1,"facts":[]}',
    b'{"version":true,"facts":[{"section":"name","value":"Demo","fields":{}}]}',
    b'{"version":1.0,"facts":[{"section":"name","value":"Demo","fields":{}}]}',
    b'{"version":2,"facts":[]}',
    b'{"version":1,"facts":[]}',
    b'{"version":1,"facts":{},"extra":"invalid"}',
    b'{"version":1,"facts":[{"section":"name","value":1,"fields":{}}]}',
    b'{"version":1,"facts":[{"section":"name","value":"Demo","fields":{"other":"test"}}]}',
    b'{"version":1,"facts":[{"section":"name","value":"Demo","fields":{},"verified":true}]}',
    b'{"version":1,"facts":[{"section":"unassigned","value":"Demo","fields":{}}]}',
    b'{"version":1,"facts":[{"section":"name","value":"\\ud800","fields":{}}]}',
    b'{"version":1,"facts":[{"section":"name","value":"foo\\u0000bar","fields":{}}]}',
    b'{"version":1,"facts":[{"section":"email","value":"not-email","fields":{}}]}',
    b'{"version":1,"facts":[{"section":"answer","value":"Can you work?","fields":{}}]}',
    b'{"version":1,"facts":[{"section":"project","value":"Demo","fields":{"technologies":[]}}]}',
    b'\xff',
    b'',
])
def test_invalid_json_is_atomic(client, content):
    assert raw_upload(client, content).status_code == 422
    state = snapshot(client)
    assert not state["entries"] and not state["proposals"]
    assert state["revision"] == 0


def test_json_limits_and_type(client):
    assert upload(client, [fact("skill", "Git")] * 501).status_code == 422
    assert raw_upload(client, b"x" * (JSON_LIMIT + 1)).status_code == 413
    assert raw_upload(client, b"{}", "../file.json").status_code == 422
    assert raw_upload(client, b"{}", "file.txt").status_code == 422
    assert raw_upload(client, b"{}", content_type="text/plain").status_code == 415
    assert snapshot(client)["revision"] == 0
