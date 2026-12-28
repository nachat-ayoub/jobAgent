"""Deterministic performance guards: counts/plans, never wall-clock timing gates."""
from datetime import UTC, datetime
import sqlite3

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.database import make_engine
from app.discovery.models import Job
from app.discovery.rules import Config, normalize, SOURCE_COOLDOWNS
from app.discovery.service import ResponseJobCache, store_job
from test_discovery import BASE, ROW, finish
from test_profile import client, directory


def test_listing_lookup_index_upgrade_and_downgrade(directory):
    engine = make_engine(directory)
    cfg = Config(keyword="backend", location="Morocco", sources=["linkedin"])
    with Session(engine) as db, db.begin():
        fields = normalize(ROW, cfg, [])
        job, created = store_job(db, "arbeitnow", fields)
        assert created
        ident = job.id
    engine.dispose()

    def inspect():
        with sqlite3.connect(directory / "workspace.sqlite3") as db:
            indexes = {item[1] for item in db.execute("PRAGMA index_list(discovered_job)")}
            plan = db.execute(
                "EXPLAIN QUERY PLAN SELECT id FROM discovered_job WHERE canonical_url IN (?, ?) "
                "OR listing_url IN (?, ?) OR employer_canonical = ? OR (source = ? AND external_id = ?) "
                "ORDER BY id LIMIT 1",
                ("one", "two", "one", "two", "one", "arbeitnow", "missing"),
            ).fetchall()
            stored = db.execute("SELECT id, title, state FROM discovered_job").fetchall()
        return indexes, [row[3] for row in plan], stored

    indexes, plan, stored = inspect()
    assert "ix_discovered_job_listing_url" in indexes
    assert "ix_discovered_job_requisition" in indexes  # existing migration 0019
    assert any("ix_discovered_job_listing_url" in step for step in plan)
    assert not any("SCAN discovered_job" in step for step in plan)
    assert stored == [(ident, ROW["title"], "discovered")]
    config = AlembicConfig("alembic.ini")
    command.downgrade(config, "0027_eligibility_review")
    indexes, old_plan, old_rows = inspect()
    assert "ix_discovered_job_listing_url" not in indexes
    assert any("SCAN discovered_job" in step for step in old_plan)
    assert old_rows == stored
    command.upgrade(config, "head")
    restored_indexes, restored_plan, restored_rows = inspect()
    assert "ix_discovered_job_listing_url" in restored_indexes
    assert any("ix_discovered_job_listing_url" in step for step in restored_plan)
    assert restored_rows == stored


def test_shared_response_keeps_query_reports_and_avoids_redundant_job_updates(client):
    from test_discovery import enable_index
    enable_index(client)
    rows = [ROW | {"id": f"synthetic-{i}", "job_url": f"https://example.org/jobs/{i}"} for i in range(5)]
    requests = []
    async def mocked(source, config):
        requests.append(source)
        return {"rows": rows}

    client.app.state.discovery.fetch = mocked
    counts = {"job_lookup": 0, "report_update": 0}
    engine = client.app.state.engine

    def count_sql(conn, cursor, statement, params, context, executemany):
        if statement.startswith("SELECT") and "FROM discovered_job" in statement:
            counts["job_lookup"] += 1
        if statement.startswith("UPDATE discovery_search") and "reports" in statement:
            counts["report_update"] += 1

    event.listen(engine, "before_cursor_execute", count_sql)
    try:
        keywords = [f"backend developer intern {n}" for n in range(10)]
        assert client.post(BASE + "/searches", json={"sources": ["linkedin"], "keywords": keywords,
                           "location": "Morocco", "days": 30, "limit": 20}).status_code == 202
        run = finish(client)
    finally:
        event.remove(engine, "before_cursor_execute", count_sql)
    assert requests == ["linkedin"] and run["status"] == "completed"
    assert len(run["reports"]) == 10
    assert sum(r["added"] for r in run["reports"]) == 5
    assert sum(r["existing"] for r in run["reports"]) == 45
    assert sum(r["distinct"] for r in run["reports"]) == 5
    assert counts == {"job_lookup": 5, "report_update": 1}
    assert [r["keyword"] for r in run["reports"]] == keywords


def test_response_cache_invalidates_changed_and_alias_observations(directory):
    engine = make_engine(directory)
    cfg = Config(keyword="backend", location="Morocco", sources=["linkedin"])
    fields = normalize(ROW, cfg, [])
    with Session(engine) as db, db.begin():
        cache = ResponseJobCache()
        initial, created = cache.store(db, "arbeitnow", fields)
        assert created
        assert cache.store(db, "arbeitnow", fields) == (initial, False)
        # Alternate URL with the same external ID points to the same record.
        changed = fields | {
            "url": "https://example.org/jobs/renamed",
            "listing_url": "https://example.org/jobs/renamed",
            "canonical_url": "https://example.org/jobs/renamed",
            "description": "Different verified posting content",
        }
        assert cache.store(db, "arbeitnow", changed) == (initial, False)
        assert initial.description == changed["description"]
        # The old cache entry must not suppress a later observation after the
        # alias changed that record's description.
        assert cache.store(db, "arbeitnow", fields) == (initial, False)
        assert initial.description == fields["description"]
        assert len(cache.entries) == 1
        assert db.scalar(select(Job.id)) == initial.id
    engine.dispose()


def test_dashboard_aggregates_job_counts_in_one_statement(client):
    engine = client.app.state.engine
    counts = []
    def capture(conn, cursor, sql, params, context, executemany):
        if sql.startswith("SELECT") and "FROM discovered_job" in sql:
            counts.append(sql)
    event.listen(engine, "before_cursor_execute", capture)
    try:
        result = client.get(BASE + "/stats").raise_for_status().json()
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert all(result[key] == 0 for key in ("total", "strong", "review", "relevant", "irrelevant", "unanalyzed", "stale"))
    aggregate = [statement for statement in counts if "FILTER" in statement]
    assert len(aggregate) == 1
    assert len(counts) == 3  # source breakdown, aggregate counters and recent page


def test_tavily_access_is_checked_once_per_source_not_per_pending_query(client, monkeypatch):
    monkeypatch.setitem(SOURCE_COOLDOWNS, "himalayas", 0)
    discovery = client.app.state.discovery
    checks = []
    access = discovery.tavily_access
    def counted(now):
        checks.append(now)
        return access(now)
    monkeypatch.setattr(discovery, "tavily_access", counted)
    async def mocked(source, config):
        assert source == "himalayas"  # unconfigured credential never dispatches
        return {"rows": []}
    discovery.fetch = mocked
    config = {"sources": ["himalayas", "linkedin"], "keywords": [f"backend {i}" for i in range(10)],
              "locations": ["Morocco", "France"], "days": 30, "limit": 20}
    assert client.post(BASE + "/searches", json=config).status_code == 202
    run = finish(client)
    assert run["status"] == "partial"
    assert sum(row["source"] == "linkedin" for row in run["reports"]) == 20
    assert len(checks) <= 3  # start validation plus one pending-source snapshot



def test_response_cache_rechecks_other_rows_after_employer_identity_changes(directory):
    engine = make_engine(directory)
    cfg = Config(keyword="backend", location="Morocco", sources=["himalayas"])
    fields = normalize(ROW, cfg, [])
    old_fields = fields | {
        "external_id": "older", "url": "https://example.org/older",
        "listing_url": "https://example.org/older", "canonical_url": "https://example.org/older",
        "description_is_snippet": True,
    }
    with Session(engine) as db, db.begin():
        older, _ = store_job(db, "theodo", old_fields)
        cache = ResponseJobCache()
        newer, created = cache.store(db, "theodo", fields)
        assert created and newer.id > older.id
        # Matching an older snippet by external ID changes its employer URL
        # to the newer listing's URL. Both rows now match the same key and
        # regular dedup chooses the older row.
        updated, created = cache.store(db, "theodo", fields | {"external_id": "older"})
        assert updated.id == older.id and not created
        assert updated.employer_canonical == newer.employer_canonical
        assert cache.store(db, "theodo", fields)[0].id == older.id
    engine.dispose()
