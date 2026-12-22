from test_profile import client, directory, save
from test_cv_benchmark import benchmark_module
from app.documents.content import role_positioning
from types import SimpleNamespace
import pytest


@pytest.mark.parametrize("case_name", tuple(benchmark_module().CASES))
def test_template_selects_relevant_evidence_and_honest_heading(client, case_name):
    bench = benchmark_module()
    for section, value, fields in bench.FACTS:
        save(client, section, value, fields=fields).raise_for_status()
    case = bench.CASES[case_name]
    job = client.post("/api/profile/discovery/jobs/manual", json={
        "url": f"https://example.org/{case_name}", "title": case["title"],
        "description": case["description"], "company": "Example Employer",
    }).raise_for_status().json()["id"]
    options = {"job_id": job, "language": case["language"], "template": "engineeringresumes-compact"}
    base = "/api/profile/documents"
    draft = client.post(base + "/draft", json=options).raise_for_status().json()
    selected = {row["value"] for row in draft["entries"] if row["id"] in draft["selected"]}
    assert set(case["expected"]) <= selected
    assert not selected & set(case["irrelevant"])
    # Omitted facts remain visible to the owner for manual selection.
    assert "Dune Payroll" in {row["value"] for row in draft["entries"]}
    cv = client.post(base, json=options | {"revision": draft["revision"], "entries": draft["selected"]}).raise_for_status().json()
    pdf = client.get(f"{base}/{cv['id']}/file").raise_for_status().content
    from subprocess import check_output
    extracted = check_output(["pdftotext", "-", "-"], input=pdf).decode()
    assert bench.assess(case, selected, extracted, 1, cv["quality_issues"])["passes_fixture"]


@pytest.mark.parametrize("title,contract,expected_en,expected_fr", [
    ("Junior API engineer", "junior_fulltime", "Junior", "Junior"),
    ("Junior API engineer", None, "Junior", "Junior"),
    ("Developer", "apprenticeship", "Apprenticeship", "Alternance"),
    ("Stage PFE informatique", None, "Final-year internship", "Stage PFE"),
    ("Software intern", None, "Internship", "Stage"),
    ("Software engineer", None, "Backend", "Backend"),
])
def test_contract_positioning(title, contract, expected_en, expected_fr):
    job = SimpleNamespace(title=title, contract_kind=contract)
    assert role_positioning(job, "Backend", True, False).startswith(expected_en)
    assert role_positioning(job, "Backend", True, True).startswith(expected_fr)


def test_ollama_ranks_only_relevant_shortlist_without_dropping_verified_evidence(client, monkeypatch):
    bench = benchmark_module()
    for section, value, fields in bench.FACTS:
        save(client, section, value, fields=fields).raise_for_status()
    case = bench.CASES["backend-en"]
    job = client.post("/api/profile/discovery/jobs/manual", json={
        "url": "https://example.org/ollama-ranking", "title": case["title"],
        "description": case["description"],
    }).raise_for_status().json()["id"]
    route = "/api/profile/documents"
    options = {"job_id": job}
    original = client.post(route + "/draft", json=options).raise_for_status().json()
    expected = set(original["selected"])
    assert client.get("/api/profile/discovery/agent/provider").json()["provider"] == "template"
    client.post("/api/profile/discovery/agent/provider", json={"provider": "ollama"}).raise_for_status()

    async def choose_one(payload):
        facts = payload["facts"]
        assert all(row[0] in expected for row in facts)
        assert not {"Dune Payroll", "Cedar Frontend", "VBA", "Camille Example", "candidate@example.org"} & {
            row[2] for row in facts
        }
        # Simulate a small model omitting a relevant fact.
        return [facts[-1][0]]

    monkeypatch.setattr(client.app.state.ollama, "select", choose_one)
    result = client.post(route + "/ollama-draft", json=options).raise_for_status().json()
    assert set(result["selected"]) == expected
    assert any("Ollama ranked" in value for value in result["reasons"].values())
