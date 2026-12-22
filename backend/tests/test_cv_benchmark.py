"""Benchmark fixture checks must not require a model, account, or network."""
import importlib.util
from pathlib import Path


def benchmark_module():
    path = Path(__file__).resolve().parents[2] / "scripts" / "benchmark-cv.py"
    spec = importlib.util.spec_from_file_location("benchmark_cv", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_benchmark_rubric_reports_missing_irrelevant_and_unsupported_evidence():
    benchmark = benchmark_module()
    case = benchmark.CASES["backend-en"]
    text = "Camille Example candidate@example.org Python SQL Atlas API REST API tests"
    good = benchmark.assess(case, case["expected"], text, 1, [])
    assert good["passes_fixture"]
    bad = benchmark.assess(case, ["Python", "Cedar Frontend"], text + " Kubernetes", 2, ["layout"])
    assert not bad["passes_fixture"]
    assert bad["missing_expected_facts"] == ["Atlas API", "SQL"]
    assert bad["irrelevant_facts"] == ["Cedar Frontend"]
    assert bad["unsupported_pdf_terms"] == ["Kubernetes"]
    assert not benchmark.assess(case, case["expected"], text.replace("REST API tests", ""), 1, [])["passes_fixture"]
    assert not benchmark.assess(case, case["expected"], "candidate@example.org " + text, 1, [])["passes_fixture"]

    frontend = benchmark.CASES["frontend-injection"]
    junior = "Camille Example candidate@example.org React Cedar Frontend dashboard"
    assert benchmark.assess(frontend, frontend["expected"], junior, 1, [])["passes_fixture"]
    incorrect = benchmark.assess(frontend, frontend["expected"], junior + " Internship · Frontend Development", 1, [])
    assert not incorrect["passes_fixture"] and not incorrect["contract_heading_ok"]
