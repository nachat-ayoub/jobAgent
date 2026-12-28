"""Offline, synthetic discovery/dashboard benchmark.

Run with backend/.venv/bin/python scripts/benchmark-discovery.py.
Never opens your real database or calls any discovery provider.
"""
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
import os
import sys
import tempfile
import time

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import event, insert
from sqlalchemy.orm import Session

from app.discovery.models import Job
from app.main import create_app

BASE = "/api/profile/discovery"


def main():
    os.chdir(BACKEND)
    with tempfile.TemporaryDirectory(prefix="jobagent-discovery-benchmark-") as directory:
        workspace = Path(directory)
        os.environ["JOBAGENT_DATA_DIR"] = str(workspace)
        command.upgrade(Config("alembic.ini"), "head")
        today = datetime.now(UTC).date()
        with TestClient(create_app(workspace), base_url="http://localhost") as client:
            client.headers["X-JobAgent-Key"] = (workspace / "profile.key").read_text().strip()
            engine = client.app.state.engine
            with Session(engine) as db, db.begin():
                db.execute(insert(Job), [
                    dict(title=f"Synthetic backend developer {i}", company=f"Example {i % 100}",
                         location="Morocco", published=today - timedelta(days=i % 40),
                         url=f"https://example.org/jobs/{i}", listing_url=f"https://example.org/listing/{i}",
                         canonical_url=f"https://example.org/jobs/{i}", identity=str(i), external_id=str(i),
                         source="linkedin", description="Synthetic job description " * 30,
                         original_description="Synthetic job description " * 30, requisition=str(i) if i % 5 == 0 else None,
                         skills=[], priority=i % 6, state="dismissed" if i % 8 == 0 else "discovered")
                    for i in range(10000)
                ])
            count = Counter()

            @event.listens_for(engine, "before_cursor_execute")
            def count_sql(conn, cursor, sql, parameters, context, executemany):
                count[sql.split()[0].upper()] += 1
                if sql.startswith("UPDATE discovery_search") and "reports" in sql:
                    count["report_updates"] += 1
                if sql.startswith("SELECT") and "FROM discovered_job" in sql:
                    count["job_selects"] += 1

            start = time.perf_counter()
            for _ in range(3):
                result = client.get(BASE + "/stats").raise_for_status().json()
            print("STATS", round((time.perf_counter() - start) * 1000, 1), "ms", dict(count), {
                key: result[key] for key in ("total", "strong", "review", "relevant", "irrelevant", "unanalyzed", "stale")
            })

            count.clear()
            response = {"rows": [
                {"id": f"synthetic-new-{i}", "title": "Backend Developer Intern",
                 "company": f"Example {i}", "location": "Casablanca, Morocco", "date_posted": str(today),
                 "job_url": f"https://example.org/new/{i}", "description": "Python REST APIs for 6 months.",
                 "plain": "Python REST APIs for 6 months."}
                for i in range(20)
            ]}

            async def mocked(source, config):
                assert source == "linkedin"
                return response

            client.app.state.discovery.fetch = mocked
            start = time.perf_counter()
            client.post(BASE + "/searches", json={
                "sources": ["linkedin"], "locations": ["Morocco"],
                "keywords": ["backend", "backend developer", "backend intern", "backend developer intern",
                             "backend engineer", "stage backend", "stage développeur backend",
                             "backend software engineer", "backend internship", "stage PFE backend"],
                "kind": "internship", "days": 30, "limit": 20,
            }).raise_for_status()
            for _ in range(500):
                report = client.get(BASE + "/searches").raise_for_status().json()[0]
                if report["status"] != "running":
                    break
                time.sleep(0.01)
            else:
                raise RuntimeError("Synthetic search did not finish")
            print("SEARCH", round((time.perf_counter() - start) * 1000, 1), "ms", dict(count),
                  report["status"], len(report["reports"]),
                  sum(row["added"] for row in report["reports"]),
                  sum(row["existing"] for row in report["reports"]))


if __name__ == "__main__":
    main()
