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
from uuid import uuid4
from urllib.parse import urlsplit

from sqlalchemy import inspect, or_, select, text, update
from sqlalchemy.orm import Session
from app.database import Activity
from app.discovery import jooble, tavily
from app.discovery.index_plan import groups_for, benchmark_plan
from app.discovery.availability import explicit_closure, record_evidence
from app.discovery.duplicates import TRUSTED_SOURCES, canonical_employer, employer_name
from app.discovery.enrichment import workday_reference
from app.discovery.models import Job, JoobleUsage, Search, SourceLimit, SourceControl
from app.discovery.logs import DiscoveryLogs, error_category
from app.discovery.jobspy_catalog import JOBSPY, CONTROLLED_SOURCES, access, location_problem
from app.discovery.rules import (
    COUNTRIES, FIXED_FEEDS, SMART_TENANTS, SOURCE_COOLDOWNS, Config, canonical_url, fold, normalize, safe_url,
)


def event(db, message):
    db.add(Activity(message=message, created_at=datetime.now(UTC)))


def provider_keyword(source, keyword):
    if source == jooble.SOURCE:
        if fold(keyword) in {"stage pfe", "stage informatique", "stage pfe informatique"}:
            return "Stage PFE informatique"
        return keyword or "Stage PFE informatique"
    if source == tavily.SOURCE:
        return keyword
    if source in SMART_TENANTS:
        generic = {"stage pfe", "stage informatique", "stage pfe informatique",
                   "stage developpement logiciel", "software development internship",
                   "software engineer intern", "software engineering internship"}
        term = fold(keyword)
        if term in generic:
            return "stage" if term.startswith("stage") else "intern"
        for short, equivalents in {
            "backend": {"stage developpeur backend", "backend developer intern"},
            "frontend": {"stage developpement frontend", "frontend development internship"},
            "full stack": {"stage developpeur full stack", "full stack developer intern"},
            "devops": {"stage devops cloud", "devops intern"},
        }.items():
            if term in equivalents:
                return short
    return keyword


async def fetch_source(source, cfg):
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.discovery.jooble" if source == jooble.SOURCE else "app.discovery.tavily" if source == tavily.SOURCE else "app.discovery.sources",
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
             **({"JOBAGENT_DATA_DIR": cfg._workspace} if cfg._workspace else {})},
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(20 if source in {jooble.SOURCE, tavily.SOURCE} else 55):
            output, _ = await proc.communicate(
                json.dumps({"source": source, "config": cfg.model_dump(), "offset": cfg._page_offset, "status_ids": cfg._status_ids, "index_group": cfg._index_group}).encode()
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
    if source != jooble.SOURCE:
        keys.append(Job.employer_canonical == canonical_employer(fields["url"]))
    if fields["external_id"]:
        keys.append((Job.source == source) & (Job.external_id == fields["external_id"]))
    reference = fields.get("requisition")
    if source in TRUSTED_SOURCES:
        fields = fields | {
            "employer_url": fields["url"], "employer_canonical": canonical_employer(fields["url"]),
            "requisition": reference or workday_reference(fields["url"]) or
                           (fields["external_id"] if source in SMART_TENANTS else None),
            "description_source": source,
        }
        reference = fields["requisition"]
    if employer_key := fields.get("employer_canonical"):
        keys.append(Job.employer_canonical == employer_key)
    if reference and fields["company"]:
        for candidate in db.scalars(select(Job).where(Job.requisition == reference).limit(20)):
            if employer_name(candidate.company) == employer_name(fields["company"]):
                keys.append(Job.id == candidate.id)
    automated = source not in {"manual", "linkedin-manual", "indeed-manual", "wellfound"}
    observed = datetime.now(UTC).replace(tzinfo=None) if automated else None
    old = db.scalar(select(Job).where(or_(*keys)).order_by(Job.id).limit(1))
    closed = source not in {tavily.SOURCE, "native_alerts"} and explicit_closure(fields["description"])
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
        if source == "jobicy" and old.source == source:
            old.provider_status = fields.get("provider_status")
            old.provider_expires_at = fields.get("provider_expires_at")
        if closed:
            record_evidence(old, closed=True, source=source, observed=observed)
        elif (source in TRUSTED_SOURCES or source == "jobicy" and old.source == source) and not old.unavailable:
            record_evidence(old, closed=False, source=source, observed=observed)
        if source in TRUSTED_SOURCES and fields["company"] and old.company_source != "owner" and (
                not old.company or old.description_is_snippet):
            old.company, old.company_source = fields["company"], source
        if not old.company and fields["company"] and old.company_source != "owner" and old.source == source:
            old.company, old.company_source = fields["company"], fields.get("company_source")
        if fields.get("jooble_url"):
            old.jooble_url = fields["jooble_url"]
            old.jooble_origin = fields["jooble_origin"] or old.jooble_origin
            if fields["jooble_updated"] and (not old.jooble_updated or fields["jooble_updated"] >= old.jooble_updated):
                old.jooble_updated = fields["jooble_updated"]
                old.jooble_updated_local = fields.get("jooble_updated_local", False)
        if automated:
            old.last_seen = observed
        if automated and old.source == source:
            old.contract_kind = fields.get('contract_kind') or old.contract_kind
            if old.description_source != "owner" and source in JOBSPY:
                if fields["description"] and not fields.get("description_is_snippet", False):
                    old.description = fields["description"]
                    old.description_source = source
                    old.description_is_snippet = False
                    old.skills, old.priority = fields["skills"], fields["priority"]
                elif old.description_is_snippet:
                    old.skills, old.priority = fields["skills"], fields["priority"]
            elif old.description_source != "owner" and (source not in {jooble.SOURCE, tavily.SOURCE} or old.description_is_snippet):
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
    if closed or source in TRUSTED_SOURCES or source == "jobicy":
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
    keep_ids = source == jooble.SOURCE or "next_offset" in response or previous and "job_ids" in previous
    job_ids = set(report.get("job_ids", []))
    if response.get("deferred"):
        report["deferred"] = response["deferred"]
        report["deferred_until"] = response["available"]
        report["next_offset"] = previous.get("next_offset", 0) if previous else 0
    elif response.get("run_limit"):
        report["limit_reason"] = response.get("limit_reason") or "Jooble request budget for this search reached"
    elif "error" in response:
        report["error"] = response["error"]
    else:
        if response.get("index_groups"):
            report["index_groups"] = response["index_groups"]
            report["indexed_hosts"] = response.get("indexed_hosts", {})
        if response.get("partial_reason"):
            report["partial_reason"] = response["partial_reason"]
        for reason in ("unavailable_details", "restricted_origin", "non_listing"):
            if skipped := response.get(reason, 0):
                report["seen"] += skipped
                report["filtered"] += skipped
                report["rejections"][reason] = report["rejections"].get(reason, 0) + skipped
        for row in response["rows"]:
            report["seen"] += 1
            if source in {tavily.SOURCE, "native_alerts"} and explicit_closure(row.get("plain") or ""):
                report["filtered"] += 1
                report["rejections"]["closed_excerpt"] = report["rejections"].get("closed_excerpt", 0) + 1
                continue
            fields = normalize(row, cfg, skills, rejections=report["rejections"])
            if fields is None:
                if source not in {tavily.SOURCE, "native_alerts"} and explicit_closure(row.get("plain") or ""):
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
            if source == jooble.SOURCE and len(job_ids) >= cfg.limit:
                report["filtered"] += 1
                report["rejections"]["accepted_limit"] = report["rejections"].get("accepted_limit", 0) + 1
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
                if source in {jooble.SOURCE, tavily.SOURCE, "native_alerts"}:
                    bucket = ("review" if job.eligibility_review or source in {tavily.SOURCE, "native_alerts"} and job.priority == 0
                              else "relevant" if job.priority >= 4 else "potential")
                    report[bucket] = report.get(bucket, 0) + 1
                    if job.description_is_snippet or not job.description:
                        report["incomplete"] = report.get("incomplete", 0) + 1
            report["added" if created else "existing"] += 1
            if not created:
                report["rejections"]["duplicate"] = report["rejections"].get("duplicate", 0) + 1
            if source != jooble.SOURCE and len(job_ids) >= cfg.limit:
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
                report["limit_reason"] = response.get("partial_reason") or "Source returned its supported result limit"
        elif source == jooble.SOURCE and (response.get("next_offset") or report["rejections"].get("accepted_limit")):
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
    def __init__(self, engine, fetch=fetch_source, analysis_lock=None, gmail=None):
        self.engine = engine
        self.fetch = fetch
        self.task = None
        self.active = None
        self.gmail = gmail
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

    def jooble_status(self, now=None):
        now = time.time() if now is None else now
        day, reset = jooble.quota_window(now)
        _, issue = jooble.credential(self.workspace)
        with Session(self.engine) as db:
            usage = db.get(JoobleUsage, day)
            gate = db.get(SourceLimit, jooble.SOURCE)
            return {
                "configured": issue is None, "setup": issue, "error": gate.last_error if gate else None,
                "checked": gate.checked if gate else None, "available": gate.available if gate else 0,
                "budget": jooble.daily_budget(), "used": usage.requests if usage else 0, "resets_at": reset,
            }

    def tavily_access(self, now):
        _, issue = tavily.credential(self.workspace)
        quota = tavily.limits(self.workspace, now)
        issue = issue or quota.get("quota_error")
        return quota | {
            "configured": issue is None, "allowed": issue is None, "setup": issue,
            "detail": "Market-specific indexed searches across Moroccan, major, remote and employer source groups; each uses one credit. Indexed leads require independent eligibility and availability review.",
            "geography": "Global web index; verify job eligibility",
            "website": "https://app.tavily.com/",
        }

    def tavily_status(self, now=None):
        now = time.time() if now is None else now
        authorization = self.tavily_access(now)
        with Session(self.engine) as db:
            gate = db.get(SourceLimit, tavily.SOURCE)
            return authorization | {
                "error": gate.last_error if gate else None,
                "checked": gate.checked if gate else None,
                "available": gate.available if gate else 0,
            }

    async def query_tavily(self, cfg, search_id=None):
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
            # One credit per focused group. Probes remain a single request.
            # Use independent region groups rather than one broad query whose
            # top ten results can all belong to a single popular site.
            groups = groups_for(cfg.location) if search_id is not None else groups_for(cfg.location)[:1]
            response = {"rows": [], "index_groups": [], "indexed_hosts": {}}
            seen = set()
            for group in groups:
                if problem := tavily.reserve(self.workspace, time.time(), run_id):
                    if not response["index_groups"]:
                        return {"run_limit": True, "limit_reason": problem}
                    response["limited"] = True
                    response["partial_reason"] = problem
                    break
                cfg._workspace = str(self.workspace)
                cfg._index_group = group
                try:
                    result = await self.fetch(tavily.SOURCE, cfg)
                except Exception:
                    result = {"error": "Tavily worker failed. Attempted credit counted."}
                if result.get("error"):
                    if not response["index_groups"]:
                        response = result
                    else:
                        response["partial_reason"] = result["error"]
                        response["provider_error"] = result["error"]
                        response["limited"] = True
                    break
                response["index_groups"].append(group)
                for row in result.get("rows", []):
                    ident = row.get("web_canonical") or row.get("job_url")
                    if ident and ident not in seen:
                        seen.add(ident)
                        response["rows"].append(row)
                        host = urlsplit(str(row.get("job_url") or "")).hostname or "unknown"
                        response["indexed_hosts"][host] = response["indexed_hosts"].get(host, 0) + 1
                for key in ("non_listing", "restricted_origin"):
                    response[key] = response.get(key, 0) + result.get(key, 0)
                response["limited"] = response.get("limited", False) or result.get("limited", False)
            with Session(self.engine) as db, db.begin():
                gate = db.get(SourceLimit, tavily.SOURCE)
                if gate is None:
                    gate = SourceLimit(source=tavily.SOURCE, available=0)
                    db.add(gate)
                gate.checked = time.time()
                gate.last_error = response.get("error") or response.get("provider_error")
                gate.available = gate.checked + (response.get("cooldown", 60) if gate.last_error else 0)
                event(db, "Discovery source Tavily " + ("failed" if gate.last_error else "completed"))
            return response

    async def test_tavily(self):
        if self.source_mode(tavily.SOURCE) != "active":
            return {**self.tavily_status(), "ok": False, "error": "Enable Tavily before testing."}
        if self.transport_lock.locked() or self.task and not self.task.done():
            return {**self.tavily_status(), "ok": False, "error": "Finish the active search or connection test first."}
        response = await self.query_tavily(Config(keyword="software engineering", location="Morocco", sources=[tavily.SOURCE]))
        error = response.get("error") or response.get("limit_reason")
        return {**self.tavily_status(), "ok": not error, "error": error}

    async def query_jooble(self, cfg, search_id=None):
        async with self.transport_lock:
            now = time.time()
            day, reset = jooble.quota_window(now)
            _, issue = jooble.credential(self.workspace)
            if issue:
                return {"error": issue}
            with Session(self.engine) as db, db.begin():
                db.execute(text("BEGIN IMMEDIATE"))
                usage = db.get(JoobleUsage, day)
                db_run = db.get(Search, search_id) if search_id else None
                if db_run and db_run.jooble_requests >= jooble.RUN_LIMIT:
                    return {"run_limit": True}
                if usage and usage.requests >= jooble.daily_budget():
                    return {"deferred": "Jooble daily budget exhausted until midnight UTC", "available": reset}
                gate = db.get(SourceLimit, jooble.SOURCE)
                if gate and gate.available > now:
                    return {"deferred": "Jooble is cooling down", "available": gate.available}
                if usage is None:
                    db.add(JoobleUsage(day=day, requests=1))
                else:
                    usage.requests += 1
                if db_run:
                    db_run.jooble_requests += 1
                if gate is None:
                    gate = SourceLimit(source=jooble.SOURCE, available=0)
                    db.add(gate)
                # Reserve the request and cooldown before network I/O, including timeouts and interrupted requests.
                gate.available = now + 60
            cfg._workspace = str(self.workspace)
            if fold(cfg.location) in COUNTRIES["Morocco"]:
                cfg = cfg.model_copy(update={"location": "Maroc"})
            try:
                batch = await self.fetch(jooble.SOURCE, cfg)
            except Exception:
                batch = {"error": f"Jooble worker failed ({jooble.REDACTED_URL})."}
            with Session(self.engine) as db, db.begin():
                gate = db.get_one(SourceLimit, jooble.SOURCE)
                gate.checked = time.time()
                gate.last_error = batch.get("error")
                gate.available = available = gate.checked + max(60, batch.get("cooldown", 60))
                label = "failed" if gate.last_error else "completed"
                event(db, f"Discovery source {jooble.SOURCE} {label}")
            if batch.get("rate_limited"):
                return {"deferred": "Jooble reported a rate limit", "available": available}
            return batch

    def native_alert_status(self):
        try:
            configured = bool(self.gmail and self.gmail.status().get("account"))
        except Exception:
            configured = False
        return {"configured":configured, "allowed":configured, "available":0, "checked":None, "error":None,
                "detail":"Reads only already-synced job alert excerpts for the current connected Gmail account. No external site request, no email sent.",
                "setup":None if configured else "Connect and sync Gmail before enabling native alerts."}

    def native_alert_rows(self):
        """Only explicit current-account job alert fields; never whole inbox or bodies."""
        from app.gmail.models import Message
        from app.gmail.api import native_lead
        account = self.gmail.status().get("account") if self.gmail else None
        if not account:
            return {"error":"Connect Gmail and sync job alerts first."}
        cutoff = int(time.time() - 30 * 86400) * 1000
        with Session(self.engine) as db:
            messages = db.scalars(select(Message).where(Message.account == account,Message.category=="job_alert",
                Message.received >= cutoff).order_by(Message.received.desc()).limit(100)).all()
            rows = []
            seen = set()
            for message in messages:
                if not (lead := native_lead(message)):
                    continue
                if not (link := tavily.direct_listing(lead.url)):
                    continue
                url, canonical, ident = link
                if ident in seen:
                    continue
                seen.add(ident)
                rows.append({"title":lead.title,"company":lead.company,"location":lead.location,
                             "id":ident,"job_url":url,"web_canonical":canonical,"web_search":True,"native_alert":True,
                             "date_posted":None,"plain":"","description":""})
            return {"rows":rows,"limited":len(messages)>=100}

    def source_mode(self, source):
        with Session(self.engine) as db:
            row = db.get(SourceControl, source)
            return row.mode if row else "disabled" if source == "native_alerts" else "active"

    async def benchmark_index(self, cfg):
        """No writes to the job database; equal-credit public-index A/B test."""
        plan = benchmark_plan(cfg.keywords or [cfg.keyword], cfg.locations or [cfg.location])
        cost = 2 * len(plan)
        if cost < 2:
            return {"ok": False, "error": "No benchmark queries selected."}
        async with self.transport_lock:
            if self.source_mode(tavily.SOURCE) != "active":
                return {"ok": False, "error": "Tavily must be active."}
            _, issue = tavily.credential(self.workspace)
            if issue:
                return {"ok": False, "error": issue}
            now = time.time()
            limit = tavily.limits(self.workspace, now)
            if limit.get("quota_error") or cost > min(limit["budget"] - (limit.get("used") or 0),
                                                     limit["monthly_budget"] - (limit.get("monthly_used") or 0)):
                return {"ok": False, "error": "Insufficient free credit budget for the complete benchmark."}
            with Session(self.engine) as db:
                gate = db.get(SourceLimit, tavily.SOURCE)
                if gate and gate.available > now:
                    return {"ok": False, "error": "Tavily is cooling down; try again later."}
            run_id = f"benchmark:{uuid4()}"
            outcomes = {name: {"urls":set(), "passed":set(), "dated_and_eligible":set(), "rejections":{}, "queries":0}
                        for name in ("broad", "targeted")}
            credits = 0
            failure = None
            for term, location, group in plan:
                # Interleave A and B so a credit/connection problem cannot
                # silently favor one method at the end of the experiment.
                for name in ("broad", "targeted"):
                    if problem := tavily.reserve(self.workspace, time.time(), run_id):
                        failure = problem
                        break
                    credits += 1
                    query = cfg.model_copy(update={"keyword":term, "location":location,"keywords":None,"locations":None})
                    query._workspace = str(self.workspace)
                    query._index_group = group if name == "targeted" else None
                    try:
                        response = await self.fetch(tavily.SOURCE, query)
                    except Exception:
                        response = {"error": "Tavily worker failed. Attempted credit counted."}
                    if response.get("error"):
                        failure = response["error"]
                        with Session(self.engine) as db, db.begin():
                            db.merge(SourceLimit(source=tavily.SOURCE, checked=time.time(),
                                                 available=time.time()+response.get("cooldown",60), last_error=failure))
                        break
                    result = outcomes[name]
                    result["queries"] += 1
                    for row in response.get("rows", []):
                        ident = row.get("web_canonical") or row.get("job_url")
                        if not ident:
                            continue
                        result["urls"].add(ident)
                        if explicit_closure(row.get("plain") or ""):
                            reasons=result["rejections"]
                            reasons["closed_excerpt"]=reasons.get("closed_excerpt",0)+1
                            continue
                        fields = normalize(row, query, [], rejections=result["rejections"])
                        if not fields:
                            continue
                        result["passed"].add(ident)
                        if fields["published"] and fields["priority"]>0 and not fields.get("eligibility_review"):
                            result["dated_and_eligible"].add(ident)
                if failure:
                    break
            return {"ok": failure is None, "error":failure, "credits":credits, "planned_credits":cost,
                    "methods":{name:{key:len(value) if isinstance(value,set) else value for key,value in result.items()}
                               for name,result in outcomes.items()},
                    "note":"Indexed leads only; neither method confirms that listings remain open. No job records stored."}

    async def test_licensed(self, source):
        """One bounded connection probe; never persists any returned jobs."""
        markets = {"linkedin": "Morocco", "bayt": "Morocco", "hellowork": "France",
                   "zip_recruiter": "United States", "bdjobs": "Bangladesh", "seek": "Australia",
                   "emploi_ma": "Morocco", "stagiaires_ma": "Morocco", "rekrute_ma": "Morocco",
                   "wellfound_direct": "Worldwide remote", "indeed_direct": "Morocco"}
        if source not in markets:
            return {"ok": False, "error": "No authorized direct connector test."}
        async with self.transport_lock:
            if not access(source)["allowed"] or self.source_mode(source) != "active":
                return {"ok": False, "error": "Enable authorized direct access before testing."}
            now = time.time()
            with Session(self.engine) as db, db.begin():
                gate = db.get(SourceLimit, source)
                if gate and gate.available > now:
                    return {"ok": False, "error": "Source is cooling down. No provider request was made.",
                            "retry_at": gate.available, "source": source,
                            "last_error": gate.last_error}
                db.merge(SourceLimit(source=source, available=now + 60))
            cfg = Config(keyword="software developer", location=markets[source], sources=[source], days=7, limit=1)
            cfg._workspace = str(self.workspace)
            try:
                result = await self.fetch(source, cfg)
            except Exception:
                result = {"error": "Connector failed or exceeded its deadline."}
            with Session(self.engine) as db, db.begin():
                gate = db.get_one(SourceLimit, source)
                gate.checked = time.time()
                gate.last_error = result.get("error")
                gate.available = gate.checked + max(60, result.get("cooldown", 60))
                retry_at = gate.available
            return {"ok": not result.get("error"), "error": result.get("error"),
                    "rows": len(result.get("rows", [])), "source": source,
                    "retry_at": retry_at, "rate_limited": bool(result.get("rate_limited"))}

    async def test_jooble(self):
        if self.source_mode(jooble.SOURCE) != "active":
            return {**self.jooble_status(), "ok": False, "error": "Activate Jooble before testing."}
        if self.transport_lock.locked() or self.task and not self.task.done():
            return {**self.jooble_status(), "ok": False, "error": "Finish the active search or connection test first."}
        response = await self.query_jooble(Config(keyword="Stage PFE informatique", location="Maroc", sources=[jooble.SOURCE]))
        error = response.get("error") or response.get("deferred")
        return {**self.jooble_status(), "ok": not error, "error": error}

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
                    authorization_by_source = {}
                    # Preserve presets/history, but never dispatch new requests to paused or disabled sources.
                    for item in pending[:]:
                        source, term, location = item
                        mode = modes.get(source, "disabled" if source == "native_alerts" else "active")
                        if source not in authorization_by_source:
                            authorization_by_source[source] = (
                                self.tavily_access(now) if source == tavily.SOURCE else
                                self.native_alert_status() if source == "native_alerts" else
                                access(source) if source in CONTROLLED_SOURCES else None
                            )
                        authorization = authorization_by_source[source]
                        blocked = authorization and not authorization["allowed"]
                        wrong_market = location_problem(source, location) if not blocked else None
                        if source == tavily.SOURCE and gates.get(source, 0) > now:
                            wrong_market = "Tavily is cooling down; try later."
                        if mode == "active" and not blocked and not wrong_market:
                            continue
                        skipped = True
                        query = cfg.model_copy(update={"keyword": term, "location": location})
                        report = record_batch(db, run, source, query, {"rows": []}, skills, found[source])
                        report["limit_reason"] = (f"Source {mode} by owner" if mode != "active" else
                                                  authorization["setup"] if blocked else wrong_market)
                        saved[item] = report
                        run.reports = [report if report_key(row) == item else row for row in run.reports]
                        pending.remove(item)
                        self.logs.write("source_skipped", source=source, run=key, status=mode if mode != "active" else "not_authorized" if blocked else "unsupported_location")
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
                            day, reset = jooble.quota_window(now)
                            usage = db.get(JoobleUsage, day)
                            if usage and usage.requests >= jooble.daily_budget() and jooble.SOURCE in gates:
                                gates[jooble.SOURCE] = max(gates[jooble.SOURCE], reset)
                            for deferred_source, term, location in pending:
                                report = record_batch(db, run, deferred_source, cfg.model_copy(update={
                                    "keyword": term, "location": location,
                                }), {"deferred": "Waiting for provider cooldown",
                                     "available": gates[deferred_source]}, skills, found[deferred_source])
                                saved[deferred_source, term, location] = report
                            run.status, run.current = "paused", None
                            event(db, "Discovery search paused")
                            return
                        if delay >= 120:
                            unit = next((item for item in pending if item[0] == jooble.SOURCE
                                         and gates[item[0]] - now >= 120), None)
                    if unit is not None:
                        source, keyword, place = unit
                        run.current = f"{source} · {keyword} · {place}"
                        if source not in {jooble.SOURCE, tavily.SOURCE, "native_alerts"}:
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
                provider_query = query.model_copy(update={"keyword": effective})
                provider_query._page_offset = cursor
                if source == "jobicy":
                    with Session(self.engine) as db:
                        provider_query._status_ids = [
                            value for value in db.scalars(select(Job.external_id).where(
                                Job.source == "jobicy", Job.external_id.is_not(None), ~Job.unavailable
                            ).order_by(Job.availability_verified_at.asc(), Job.id).limit(100))
                            if value and value.isdigit()]
                self.logs.write("request_started", source=source, run=key, offset=cursor)
                started = monotonic()
                if source == jooble.SOURCE:
                    response = await self.query_jooble(provider_query, key)
                elif source == tavily.SOURCE:
                    response = await self.query_tavily(provider_query, key)
                elif source == "native_alerts":
                    try:
                        response = self.native_alert_rows() if self.source_mode(source) == "active" else {"error":"Native alerts disabled"}
                    except Exception:
                        response = {"error":"Could not read cached job alerts; check Gmail connection."}
                else:
                    try:
                        async with self.transport_lock:
                            if source in CONTROLLED_SOURCES and not access(source)["allowed"]:
                                response = {"error": "Direct source authorization was revoked before transport"}
                            else:
                                provider_query._workspace = str(self.workspace)
                                response = await self.fetch(source, provider_query)
                    except Exception:
                        response = {
                            "error": "Source worker failed or exceeded its 55-second deadline"
                        }
                    with Session(self.engine) as db, db.begin():
                        gate = db.get(SourceLimit, source)
                        gate.checked = time.time()
                        gate.last_error = response.get("error")
                        gate.available = gate.checked + max(
                            SOURCE_COOLDOWNS.get(source, 60), response.get("cooldown", 60)
                        )
                        if source == "jobicy":
                            statuses = response.get("provider_statuses", {})
                            for job in db.scalars(select(Job).where(Job.source == "jobicy",
                                                                   Job.external_id.in_(statuses))):
                                status = statuses[job.external_id]
                                job.provider_status = status
                                if status in {"closed", "active"} and job.availability_source != "owner":
                                    record_evidence(job, closed=status == "closed", source=source)
                                elif status == "unknown":
                                    job.availability_verified_at = datetime.now(UTC).replace(tzinfo=None)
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
                # A fixed board lists the same snapshot regardless of search terms.
                # Apply each local query to one response, then release it.
                batch = [
                    item for item in pending if item[0] == source and (
                        "error" in response or response.get("deferred") or response.get("run_limit") or (
                            saved.get(item, {}).get("next_offset", 0) == cursor and (
                                source in FIXED_FEEDS or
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
                        elif source == jooble.SOURCE:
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
