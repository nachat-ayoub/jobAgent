import asyncio
from contextlib import suppress
import json
import os
import re
import sys
import time
from time import monotonic
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import inspect, or_, select, text, update
from sqlalchemy.orm import Session
from app.database import Activity
from app.discovery import tavily
from app.discovery.availability import explicit_closure, record_evidence
from app.discovery.duplicates import TRUSTED_SOURCES, canonical_employer, employer_name
from app.discovery.enrichment import workday_reference
from app.discovery.models import Job, Search, SourceLimit, SourceControl
from app.discovery.logs import DiscoveryLogs, error_category
from app.discovery.rules import (
    INDEXED, SOURCES, SOURCE_COOLDOWNS, canonical_url, fold, normalize, safe_url,
)


def event(db, message):
    db.add(Activity(message=message, created_at=datetime.now(UTC)))


def provider_keyword(source, keyword):
    if source in INDEXED:
        term = fold(keyword)
        for key, shared in (
            (r"\bbackend\b|back.end", "backend software developer"),
            (r"\bfrontend\b|front.end", "frontend software developer"),
            (r"full.stack", "full stack software developer"),
            (r"devops|cloud", "DevOps cloud engineer"),
            (r"pfe|software engineering|software engineer|informatique|logiciel", "software engineering développeur logiciel"),
        ):
            if re.search(key, term):
                return shared
    return keyword


async def fetch_source(source, cfg):
    if source not in cfg.sources or source not in SOURCES:
        raise ValueError("Unknown or unselected source")
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m",
        "app.discovery.tavily" if source in INDEXED else "app.discovery.sources",
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
             **({"JOBAGENT_DATA_DIR": cfg._workspace} if cfg._workspace else {})},
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(20):
            output, _ = await proc.communicate(
                json.dumps({"source": source, "config": cfg.model_dump(), "offset": cfg._page_offset}).encode()
            )
        if proc.returncode:
            raise RuntimeError("Worker stopped")
        return json.loads(output)
    finally:
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()


def store_job(db, source, fields):
    links = {
        fields["canonical_url"],
        fields["url"],
        fields["listing_url"],
        canonical_url(fields["listing_url"]),
    }
    keys = [Job.canonical_url.in_(links), Job.listing_url.in_(links)]
    keys.append(Job.employer_canonical == canonical_employer(fields["url"]))
    if fields["external_id"]:
        keys.append((Job.source == source) & (Job.external_id == fields["external_id"]))
    reference = fields.get("requisition")
    if source in TRUSTED_SOURCES:
        fields = fields | {
            "employer_url": fields["url"], "employer_canonical": canonical_employer(fields["url"]),
            "requisition": reference or workday_reference(fields["url"]) or
                           fields["external_id"],
            "description_source": source,
        }
        reference = fields["requisition"]
    if employer_key := fields.get("employer_canonical"):
        keys.append(Job.employer_canonical == employer_key)
    if reference and fields["company"]:
        for candidate in db.scalars(select(Job).where(Job.requisition == reference).limit(20)):
            if employer_name(candidate.company) == employer_name(fields["company"]):
                keys.append(Job.id == candidate.id)
    automated = source not in {"manual", "linkedin-manual", "indeed-manual", "wellfound"} or fields.get("description_source") == "tavily"
    observed = datetime.now(UTC).replace(tzinfo=None) if automated else None
    old = db.scalar(select(Job).where(or_(*keys)).order_by(Job.id).limit(1))
    closed = source not in INDEXED and explicit_closure(fields["description"])
    if old:
        if fields.get("eligibility_review"):
            # A weaker later query cannot clear previously unresolved criteria.
            prior = old.eligibility_review or {}
            new = fields["eligibility_review"]
            merged_review = {
                **prior, **new,
                "worldwide": prior.get("worldwide", False) or new.get("worldwide", False),
                "minimum_months": max(prior.get("minimum_months", 0), new.get("minimum_months", 0)),
                "exact_months": prior.get("exact_months", 0) or new.get("exact_months", 0),
                "reasons": sorted(set(prior.get("reasons", []) + new["reasons"])),
            }
            # Order of reasons is not evidence. In particular, the first
            # observation may list remote before duration whereas merging sorts
            # them. Keep an unchanged review and its analysis/cache identity.
            comparable_prior = {**prior, "reasons": sorted(set(prior.get("reasons", [])))}
            if comparable_prior != merged_review:
                old.eligibility_review = merged_review
                if old.analysis_version or old.match_key or old.match_score is not None:
                    old.match_key = old.match_score = None
                    old.analysis_stale_reason = "Eligibility needs review"
        if source == "himalayas" and old.source == source:
            old.provider_status = fields.get("provider_status")
            old.provider_expires_at = fields.get("provider_expires_at")
        if closed:
            record_evidence(old, closed=True, source=source, observed=observed)
        elif (source in TRUSTED_SOURCES or source == "himalayas" and old.source == source) and not old.unavailable:
            record_evidence(old, closed=False, source=source, observed=observed)
        if source in TRUSTED_SOURCES and fields["company"] and old.company_source != "owner" and (
                not old.company or old.description_is_snippet):
            old.company, old.company_source = fields["company"], source
        if not old.company and fields["company"] and old.company_source != "owner" and old.source == source:
            old.company, old.company_source = fields["company"], fields.get("company_source")
        if automated:
            old.last_seen = observed
        if automated and old.source == source:
            old.contract_kind = fields.get('contract_kind') or old.contract_kind
            if old.description_source != "owner" and (source not in INDEXED or old.description_is_snippet):
                old.skills, old.priority = fields["skills"], fields["priority"]
                if fields["description"]:
                    old.description = fields["description"]

            if not old.enriched_at:
                old.published = fields["published"] or old.published
        if source in TRUSTED_SOURCES and old.description_is_snippet and fields["description"]:
            old.description = fields["description"]
            old.description_source = source
            old.description_is_snippet = False
            old.employer_url = fields["url"]
            old.employer_canonical = fields["employer_canonical"]
            old.requisition = reference or old.requisition
            old.published = fields["published"] or old.published
            old.last_seen = observed
            old.priority, old.skills = fields["priority"], fields["skills"]
        return old, False
    job = Job(source=source, last_seen=observed, discovered_at=datetime.now(UTC).replace(tzinfo=None), **fields)
    if closed or source in TRUSTED_SOURCES or source == "himalayas":
        record_evidence(job, closed=closed, source=source, observed=observed)
    db.add(job)
    db.flush()
    return job, True


def report_key(report):
    return report["source"], report["keyword"], report["location"]


MAX_PAGES = 8


class ResponseJobCache:
    """Reuse exact observations only within one provider-response transaction.

    Different URLs/requisitions may resolve to the same stored row. Invalidating
    a prior key on any write to that row avoids reusing stale observations when
    the response includes contradictory or differently enriched records.
    """
    def __init__(self):
        self.entries = {}
        self.keys_by_id = {}

    def clear(self):
        self.entries.clear()
        self.keys_by_id.clear()

    def store(self, db, source, fields):
        key = (source, fields["canonical_url"], fields["external_id"])
        if (cached := self.entries.get(key)) is not None and cached[0] == fields:
            return cached[1], False
        job, created = store_job(db, source, fields)
        # Updating a stored employer identity may change which of two rows is
        # the oldest match for a *different* cached URL/requisition. In that
        # case invalidate the entire response cache, not only this row's key.
        if not created and any(inspect(job).attrs[name].history.has_changes()
                               for name in ("employer_canonical", "requisition", "company")):
            self.clear()
        previous = self.keys_by_id.pop(job.id, None)
        if previous is not None:
            self.entries.pop(previous, None)
        # Bound retained ORM rows and normalized fields even when a feed returns
        # more candidates than a single configured match limit.
        if len(self.entries) >= 128:
            self.clear()
        # If this key resolved to a different row, remove its reverse mapping.
        if old := self.entries.get(key):
            self.keys_by_id.pop(old[1].id, None)
        self.entries[key] = (fields, job)
        self.keys_by_id[job.id] = key
        return job, created


def record_batch(db, run, source, cfg, response, skills, found, *, report_cache=None, job_cache=None, accepted_ids=None):
    unit = (source, cfg.keyword, cfg.location)
    previous = (report_cache.get(unit) if report_cache is not None
                else next((item for item in run.reports if report_key(item) == unit), None))
    report = dict(previous) if previous else dict(
        source=source, keyword=cfg.keyword, location=cfg.location, distinct=0, seen=0, added=0,
        existing=0, filtered=0, rejections={},
    )
    report["rejections"] = dict(report["rejections"])
    report.pop("next_offset", None)
    report.pop("deferred", None)
    report.pop("deferred_until", None)
    report.pop("error", None)
    if not response.get("deferred"):
        report.pop("rate_retries", None)
    keep_ids = "next_offset" in response or previous and "job_ids" in previous
    job_ids = set(report.get("job_ids", []))
    if response.get("deferred"):
        report["deferred"] = response["deferred"]
        report["deferred_until"] = response["available"]
        report["next_offset"] = previous.get("next_offset", 0) if previous else 0
    elif response.get("run_limit"):
        report["limit_reason"] = response.get("limit_reason") or "Provider request budget for this search reached"
    elif "error" in response:
        report["error"] = response["error"]
    else:
        for reason in ("unavailable_details", "restricted_origin", "non_listing"):
            if skipped := response.get(reason, 0):
                report["seen"] += skipped
                report["filtered"] += skipped
                report["rejections"][reason] = report["rejections"].get(reason, 0) + skipped
        for row in response["rows"]:
            report["seen"] += 1
            if source in INDEXED and explicit_closure(row.get("plain") or ""):
                report["filtered"] += 1
                report["rejections"]["closed_excerpt"] = report["rejections"].get("closed_excerpt", 0) + 1
                continue
            fields = normalize(row, cfg, skills, rejections=report["rejections"])
            if fields is None:
                if source not in INDEXED and explicit_closure(row.get("plain") or ""):
                    urls = {canonical_url(url) for key in ("job_url", "job_url_direct")
                            if (url := safe_url(row.get(key)))}
                    filters = [Job.canonical_url.in_(urls), Job.employer_canonical.in_(urls)]
                    if provider_id := row.get("id"):
                        filters.append((Job.source == source) & (Job.external_id == provider_id))
                    if job_cache is not None:
                        job_cache.clear()
                    for job in db.scalars(select(Job).where(or_(*filters))):
                        record_evidence(job, closed=True, source=source)
                report["filtered"] += 1
                continue
            job, created = (job_cache.store(db, source, fields) if job_cache is not None
                            else store_job(db, source, fields))
            if accepted_ids is not None:
                accepted_ids.add(job.id)
            if keep_ids and job.id in job_ids:
                report["filtered"] += 1
                report["rejections"]["duplicate"] = report["rejections"].get("duplicate", 0) + 1
                continue
            job_ids.add(job.id)
            if job.id not in found:
                found.add(job.id)
                report["distinct"] += 1
                if source in INDEXED:
                    bucket = ("review" if job.eligibility_review or job.priority == 0
                              else "relevant" if job.priority >= 4 else "potential")
                    report[bucket] = report.get(bucket, 0) + 1
                    if job.description_is_snippet or not job.description:
                        report["incomplete"] = report.get("incomplete", 0) + 1
            report["added" if created else "existing"] += 1
            if not created:
                report["rejections"]["duplicate"] = report["rejections"].get("duplicate", 0) + 1
            if len(job_ids) >= cfg.limit:
                break
        if keep_ids:
            report["pages"] = report.get("pages", 0) + 1
            report["job_ids"] = sorted(job_ids)
        if len(job_ids) < cfg.limit:
            if (cursor := response.get("next_offset")) is not None:
                if report["pages"] < MAX_PAGES:
                    report["next_offset"] = cursor
                else:
                    report["limit_reason"] = "Provider page budget reached"
            if response.get("limited"):
                report["limit_reason"] = "Source returned its supported result limit"
        elif response.get("next_offset"):
            report["limit_reason"] = "Accepted-match limit reached; additional provider coverage remains"
    if report_cache is None:
        run.reports = [*(item for item in run.reports if report_key(item) != unit), report]
    else:
        # Preserve the original update-to-end order. Persist the complete report
        # list once per shared-response transaction rather than autoflushing a
        # progressively growing JSON list before each job lookup.
        report_cache.pop(unit, None)
        report_cache[unit] = report
    return report


class Discovery:
    def __init__(self, engine, fetch=fetch_source, analysis_lock=None):
        self.engine = engine
        self.fetch = fetch
        self.task = None
        self.active = None
        self.transport_lock = asyncio.Lock()
        self.analysis_lock = analysis_lock or asyncio.Lock()
        self.workspace = Path(engine.url.database).parent
        self.logs = DiscoveryLogs(self.workspace)
        with Session(engine) as db, db.begin():
            db.execute(
                update(Search)
                .where(Search.status == "running")
                .values(status="interrupted", current=None)
            )

    def now(self):
        return time.time()

    def finish(self, key, status):
        with Session(self.engine) as db, db.begin():
            row = db.get(Search, key)
            if row.status == "running":
                row.status, row.current = status, None
                event(db, "Discovery search " + status)
                self.logs.write("search_finished", run=key, status=status)

    async def stop(self, status="cancelled"):
        if self.task and not self.task.done():
            task, key = self.task, self.active
            self.finish(key, status)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def tavily_access(self, now):
        _, issue = tavily.credential(self.workspace)
        quota = tavily.limits(self.workspace, now)
        issue = issue or quota.get("quota_error")
        return quota | {
            "configured": issue is None, "allowed": issue is None, "setup": issue,
            "detail": "Tavily index · verify excerpts on the original posting.",
        }

    def tavily_status(self, now=None):
        now = time.time() if now is None else now
        authorization = self.tavily_access(now)
        with Session(self.engine) as db:
            gate = db.get(SourceLimit, tavily.SOURCE)
            return authorization | {
                "available": gate.available if gate else 0,
            }

    async def query_tavily(self, source, cfg, search_id=None):
        async with self.transport_lock:
            now = time.time()
            _, issue = tavily.credential(self.workspace)
            if issue:
                return {"error": issue}
            with Session(self.engine) as db:
                gate = db.get(SourceLimit, tavily.SOURCE)
                if gate and gate.available > now:
                    return {"run_limit": True, "limit_reason": "Tavily is cooling down; try later."}
                run = db.get(Search, search_id) if search_id else None
                run_id = f"{run.id}:{run.started.isoformat()}" if run else None
            # Atomically reserve before network I/O. Cancelled/timeouts and
            # tests also consume local credits; backups do not roll this back.
            if problem := tavily.reserve(self.workspace, now, run_id):
                return {"run_limit": True, "limit_reason": problem}
            cfg._workspace = str(self.workspace)
            try:
                response = await self.fetch(source, cfg)
            except Exception:
                response = {"error": "Tavily worker failed. Attempted credit counted."}
            with Session(self.engine) as db, db.begin():
                gate = db.get(SourceLimit, tavily.SOURCE)
                if gate is None:
                    gate = SourceLimit(source=tavily.SOURCE, available=0)
                    db.add(gate)
                gate.checked = time.time()
                gate.last_error = response.get("error")
                gate.available = gate.checked + (response.get("cooldown", 60) if gate.last_error else 0)
                db.merge(SourceLimit(source=source, available=0, checked=gate.checked, last_error=gate.last_error))
                event(db, f"Discovery source {source} " + ("failed" if gate.last_error else "completed"))
            return response

    async def run(self, key, cfg, skills, *, yield_cooldown=False):
        units = list(dict.fromkeys(cfg.combinations()))
        with Session(self.engine) as db:
            reports = db.get_one(Search, key).reports
        saved = {report_key(item): item for item in reports}
        pending = [unit for unit in units if unit not in saved or "next_offset" in saved[unit]]
        pending.sort(key=lambda unit: saved.get(unit, {}).get("pages", 0))
        total = len(units)
        deferred = False
        skipped = False
        self.logs.write("search_started", run=key, planned=total)
        if not total:
            self.finish(key, "partial")
            return
        failures = sum("error" in item for item in reports)
        found = {source: set() for source in cfg.sources}
        for report in reports:
            found[report["source"]].update(report.get("job_ids", ()))
        try:
            while pending:
                now = time.time()
                with Session(self.engine) as db, db.begin():
                    gates = {
                        g.source: g.available for g in db.scalars(select(SourceLimit))
                    }
                    modes = {row.source: row.mode for row in db.scalars(select(SourceControl))}
                    run = db.get(Search, key)
                    # Source authorization changes at dispatch boundaries, not per keyword.
                    # Re-read it on each loop and reserve credits independently before transport.
                    indexed_access = None
                    # Preserve presets/history, but never dispatch new requests to paused or disabled sources.
                    for item in pending[:]:
                        source, term, location = item
                        mode = modes.get(source, "active")
                        if source in INDEXED and indexed_access is None:
                            indexed_access = self.tavily_access(now)
                        authorization = indexed_access if source in INDEXED else None
                        blocked = authorization and not authorization["allowed"]
                        cooldown = None
                        if source in INDEXED:
                            # Old direct adapters may have left an unrelated cooldown.
                            gates.pop(source, None)
                        if source in INDEXED and gates.get(tavily.SOURCE, 0) > now:
                            cooldown = "Tavily is cooling down; try later."
                        if mode == "active" and not blocked and not cooldown:
                            continue
                        skipped = True
                        query = cfg.model_copy(update={"keyword": term, "location": location})
                        report = record_batch(db, run, source, query, {"rows": []}, skills, found[source])
                        report["limit_reason"] = (f"Source {mode} by owner" if mode != "active" else
                                                  authorization["setup"] if blocked else cooldown)
                        saved[item] = report
                        run.reports = [report if report_key(row) == item else row for row in run.reports]
                        pending.remove(item)
                        self.logs.write("source_skipped", source=source, run=key, status=mode if mode != "active" else "not_authorized" if blocked else "cooldown")
                    if not pending:
                        break
                    unit = next(
                        (item for item in pending if gates.get(item[0], 0) <= now), None
                    )
                    if unit is None:
                        source, _, _ = min(pending, key=lambda item: gates[item[0]])
                        delay = gates[source] - now
                        run.current = f"Queued for {source} cooldown"
                        if yield_cooldown or (delay >= 120 and source in SOURCE_COOLDOWNS):
                            for deferred_source, term, location in pending:
                                report = record_batch(db, run, deferred_source, cfg.model_copy(update={
                                    "keyword": term, "location": location,
                                }), {"deferred": "Waiting for provider cooldown",
                                     "available": gates[deferred_source]}, skills, found[deferred_source])
                                saved[deferred_source, term, location] = report
                            run.status, run.current = "paused", None
                            event(db, "Discovery search paused")
                            return
                    if unit is not None:
                        source, keyword, place = unit
                        run.current = f"{source} · {keyword} · {place}"
                        if source not in INDEXED:
                            db.merge(SourceLimit(source=source, available=now + SOURCE_COOLDOWNS.get(source, 60)))
                if unit is None:
                    await asyncio.sleep(min(delay, 60))
                    continue

                query = cfg.model_copy(
                    update=dict(
                        keyword=keyword, location=place, keywords=None, locations=None
                    )
                )
                effective = provider_keyword(source, keyword)
                cursor = saved.get(unit, {}).get("next_offset", 0)
                provider_query = query.model_copy(update={"keyword": effective, "sources": [source]})
                provider_query._page_offset = cursor
                self.logs.write("request_started", source=source, run=key, offset=cursor)
                started = monotonic()
                if source in INDEXED:
                    response = await self.query_tavily(source, provider_query, key)
                else:
                    try:
                        async with self.transport_lock:
                            response = await self.fetch(source, provider_query)
                    except Exception:
                        response = {
                            "error": "Source worker failed or exceeded its 20-second deadline"
                        }
                    with Session(self.engine) as db, db.begin():
                        gate = db.get(SourceLimit, source)
                        gate.checked = time.time()
                        gate.last_error = response.get("error")
                        gate.available = gate.checked + max(
                            SOURCE_COOLDOWNS.get(source, 60), response.get("cooldown", 0)
                        )
                        event(
                            db,
                            f"Discovery source {source} "
                            + ("failed" if gate.last_error else "completed"),
                        )
                    if response.get("rate_limited") and not saved.get(unit, {}).get("rate_retries"):
                        with Session(self.engine) as db, db.begin():
                            run = db.get_one(Search, key)
                            report = record_batch(db, run, source, query, {
                                "deferred": "Provider rate limit. One retry is queued.",
                                "available": db.get_one(SourceLimit, source).available,
                            }, skills, found[source])
                            saved[unit] = report | {"rate_retries": 1}
                            run.reports = [saved[unit] if report_key(item) == unit else item for item in run.reports]
                        self.logs.write("request_retry_queued", source=source, run=key, status="rate_limit")
                        continue
                outcome = ("deferred" if response.get("deferred") else
                           "limited" if response.get("run_limit") else
                           error_category(response) if response.get("error") else "completed")
                self.logs.write("request_finished", source=source, run=key, status=outcome,
                                duration_ms=round((monotonic() - started) * 1000),
                                rows=len(response.get("rows", [])))
                batch = [
                    item for item in pending if item[0] == source and (
                        "error" in response or response.get("deferred") or response.get("run_limit") or (
                            saved.get(item, {}).get("next_offset", 0) == cursor and (
                                (item[2] == place and provider_keyword(source, item[1]) == effective)
                            )
                        )
                    )
                ]
                accepted_ids = set()
                with Session(self.engine) as db, db.begin():
                    run = db.get(Search, key)
                    report_cache = {report_key(item): item for item in run.reports}
                    job_cache = ResponseJobCache() if len(batch) > 1 else None
                    for item in batch:
                        _, term, location = item
                        query = query.model_copy(
                            update={"keyword": term, "location": location}
                        )
                        result = response
                        if item != unit and "error" in response:
                            result = {
                                "error": "Skipped after source failure: "
                                + response["error"]
                            }
                        saved[item] = record_batch(db, run, source, query, result, skills, found[source],
                                                   report_cache=report_cache, job_cache=job_cache, accepted_ids=accepted_ids)
                        report = saved[item]
                        self.logs.write("query_results", source=source, run=key,
                                        seen=report["seen"], added=report["added"], existing=report["existing"],
                                        filtered=report["filtered"])
                        if result.get("deferred"):
                            deferred = True
                        if "next_offset" not in saved[item] or result.get("deferred"):
                            pending.remove(item)
                        else:
                            pending.remove(item)
                            pending.append(item)
                    run.reports = list(report_cache.values())
                if accepted_ids and not yield_cooldown:
                    with Session(self.engine) as db, db.begin():
                        db.get_one(Search, key).current = "Analyzing saved listings locally"
                    await self.analyze_saved(key, accepted_ids)
                await asyncio.sleep(0)
                if "error" in response:
                    failures += len(batch)
                del response, result
            self.finish(
                key,
                "paused" if deferred else "failed"
                if failures == total and not any(row["seen"] for row in saved.values())
                else "partial"
                if failures or skipped or any(row.get("limit_reason") for row in saved.values())
                else "completed",
            )
        except asyncio.CancelledError:
            self.finish(key, "cancelled")
            raise
        except Exception:
            self.logs.write("search_error", run=key, status="internal_error")
            self.finish(key, "partial" if len(pending) < total else "failed")

    async def analyze_saved(self, key, ids):
        # Manual searches get matching automatically; scheduled searches retain
        # the owner's explicitly configured analysis schedule and limits.
        from app.matching.api import analyze_pending
        try:
            # A source response can touch many jobs. Bound each request and
            # release the write lock between chunks; no repeated scoring.
            ordered = sorted(ids)
            for offset in range(0, len(ordered), 400):
                chunk = ordered[offset:offset + 400]
                while True:
                    async with self.analysis_lock:
                        result = await asyncio.to_thread(analyze_pending, self.engine, chunk)
                    if result["no_profile"] or not result["remaining"] or not result["analyzed"]:
                        break
        except Exception:
            # Discovery has already committed the listings: analysis failure
            # must not turn a successful fetch into a failed search.
            self.logs.write("analysis_deferred", run=key, status="local_analysis_pending")

    def start(self, key, cfg, skills, *, yield_cooldown=False):
        self.active = key
        self.task = asyncio.create_task(self.run(key, cfg, skills, yield_cooldown=yield_cooldown))
