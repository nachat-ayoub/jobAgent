"""Time the synthetic local baseline. See CODEX_CV.md for manual comparisons."""
import json
import sys
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

TASKS = (
    ("backend-fr", "French", "Backend Internship", "Tester les API REST et valider les requêtes.",
     "J’ai écrit des tests pour les requêtes de l’API REST."),
    ("backend-en", "English", "Backend Internship", "Validate incoming API requests and write tests.",
     "I implemented input validation for the REST API."),
    ("devops-fr", "French", "DevOps Internship", "Automatiser le déploiement des services avec Docker.",
     "J’ai préparé des images Docker pour les services du projet."),
    ("devops-en", "English", "DevOps Internship", "Automate deployments and document the release process.",
     "I automated test runs in the GitHub Actions workflow."),
)


def benchmark(task):
    from app.documents.content import Options, draft
    from app.profile.schema import Record

    label, language, title, duty, fact = task
    locale = "fr" if language == "French" else "en"
    heading = "Vos missions" if locale == "fr" else "Responsibilities"
    job = SimpleNamespace(title=title, company="Example Lab", description=f"{heading}: {duty}")
    records = [Record(section="project", id=1, source="synthetic", value="Atlas",
                      fields={f"wording_{locale}": fact})]
    start = perf_counter()
    baseline = draft(Options(kind="letter", language=locale), records, job)
    elapsed = round((perf_counter() - start) * 1000, 2)
    return dict(case=label, baseline=baseline, milliseconds=elapsed)


if __name__ == "__main__":
    target = Path(sys.argv[1])
    with target.open("x") as output:
        for task in TASKS:
            output.write(json.dumps(benchmark(task), ensure_ascii=False) + "\n")
            output.flush()
