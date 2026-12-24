import asyncio
import hashlib
import json
from pathlib import Path

from app.matching.provider import ProviderChoice
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session
from app.discovery.models import Job
from app.discovery.availability import active_opportunities
from app.profile.store import verified_entries
from app.matching.rules import VERSION, evaluate

router = APIRouter(prefix="/api/profile/discovery", tags=["Matching"])


def strong_assessment(minimum):
    return (
        Job.eligibility_review.is_(None), Job.priority >= 4, ~Job.description_is_snippet, Job.match_score >= minimum,
        Job.analysis_version == VERSION, Job.analysis_stale_reason.is_(None),
        func.coalesce(Job.analysis["priority_label"].as_string(), "Strong opportunity") == "Strong opportunity",
        func.coalesce(func.json_array_length(Job.analysis["required_gaps"]), 0) == 0,
    )


def matching_records(db):
    return verified_entries(
        db,
        {
            "skill", "framework", "programming", "education", "experience",
            "project", "language", "availability", "duration", "destination",
        },
    )


def match_signature(job, records):
    facts = [(r.section, r.value, r.fields) for r in records]
    data = [
        VERSION,
        job.title,
        job.location,
        job.description,
        job.duration_months,
        facts,
    ]
    if job.description_is_snippet:
        data.append("snippet")
    if job.eligibility_review:
        data.append(job.eligibility_review)
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def inputs(db, key):
    job = db.get(Job, key)
    if not job:
        raise HTTPException(404, "Opportunity not found")
    records = matching_records(db)
    return job, records, match_signature(job, records)


@router.get("/agent/provider")
def cv_preference(request: Request):
    return request.app.state.cv_preference


@router.post("/agent/provider")
async def choose_provider(body: ProviderChoice, request: Request):
    state = request.app.state
    if state.cv_lock.locked():
        raise HTTPException(409, "Wait for the current CV selection to finish.")
    preference = state.cv_preference.model_copy(update={"provider": body.provider})
    preference.save(Path(state.engine.url.database).parent)
    state.cv_preference = preference
    return preference


@router.get("/agent")
async def status(request: Request):
    state = request.app.state
    name = state.cv_preference.provider
    adapter = {"codex": state.provider, "ollama": state.ollama}.get(name)
    try:
        available = adapter is None or await adapter.available()
    except Exception:
        available = False
    return dict(
        provider=name,
        model=adapter.model if adapter else "None",
        effort=getattr(adapter, "effort", None),
        daily_cap=getattr(adapter, "cap", None),
        connection=("Ready" if not adapter else "Connected") if available else "Unavailable",
        busy=state.cv_lock.locked(),
        job=state.match_job,
        error=state.match_error,
    )


def analyze_local(engine, key):
    """Deterministic local analysis with an optimistic evidence snapshot."""
    with Session(engine) as db:
        db.execute(text("BEGIN"))
        job, records, signature = inputs(db, key)
        # A matching cache key alone cannot clear an explicit stale marker.
        # Older discovery runs could mark eligibility stale without changing
        # that key. Re-evaluate these entries so Analyze actually recovers.
        if (job.match_key == signature and job.analysis
                and job.analysis_version == VERSION and not job.analysis_stale_reason):
            return job.analysis
        result = evaluate(job, records)
        if job.eligibility_review:
            result.update(score=None, fit_status="provisional" if result["fit_estimate"] is not None else "needs_details",
                          assessment_scope="Provisional · eligibility review",
                          basis="Discovery eligibility is not established.",
                          eligibility="Verify duration or worldwide remote scope against the employer posting",
                          priority_label="Eligibility review",
                          recommendation="Use the provisional fit to rank this lead; confirm eligibility before applying.")
        elif job.description_is_snippet or not job.description.strip():
            result.update(score=None, fit_status="provisional" if result["fit_estimate"] is not None else "needs_details",
                          assessment_scope="Provisional · incomplete listing",
                          basis="The available text does not establish the scope of the complete posting.",
                          eligibility="Academic eligibility needs confirmation from the full listing",
                          priority_label="Provisional opportunity",
                          recommendation="Use the provisional fit to rank this lead; review the full listing to improve confidence.")
    result.update(status="Rules only", highlights=[], model=None,
                  method="Deterministic section parsing and verified profile comparison. Matching uses no model.")
    with Session(engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        job, _, current = inputs(db, key)
        if current != signature:
            raise HTTPException(
                409, "Profile or opportunity changed. Analyze again."
            )
        if job.analysis and job.analysis_stale_reason:
            job.previous_analysis = job.analysis
        elif job.analysis and job.analysis.get("version") != VERSION:
            job.previous_analysis = job.analysis
        job.analysis_stale_reason = None
        job.match_key, job.match_score, job.analysis = (
            signature,
            result["score"],
            result,
        )
    return result


BATCH_SIZE = 25


def pending_analysis(db, ids=None):
    query = select(Job.id).where(
        *active_opportunities(include_eligibility_review=True),
        or_(func.coalesce(Job.analysis_version, "") != VERSION,
            Job.analysis_stale_reason.is_not(None), Job.match_key.is_(None)),
    )
    if ids is not None:
        query = query.where(Job.id.in_(ids))
    return query.order_by(Job.id)


def analyze_pending(engine, ids=None):
    """Process a small batch without network, model calls, or document generation.

    Both discovery and the explicit bulk action use this path. Already current,
    closed or dismissed listings are not re-scored. Incomplete and eligibility-review leads get provisional estimates.
    """
    with Session(engine) as db:
        if not matching_records(db):
            return {"analyzed": 0, "remaining": 0, "no_profile": True}
        query = pending_analysis(db, ids)
        keys = list(db.scalars(query.limit(BATCH_SIZE)))
    analyzed = 0
    for key in keys:
        try:
            analyze_local(engine, key)
        except HTTPException as error:
            # Listing or verified evidence changed since the snapshot. The next
            # pass can retry; never claim a successful analysis for a conflict.
            if error.status_code not in {404, 409}:
                raise
            continue
        analyzed += 1
    with Session(engine) as db:
        remaining = db.scalar(select(func.count()).select_from(pending_analysis(db, ids).subquery()))
    return {"analyzed": analyzed, "remaining": remaining, "no_profile": False}


@router.post("/jobs/analyze-pending")
async def analyze_all_pending(request: Request):
    state = request.app.state
    if state.suggestion_lock.locked():
        raise HTTPException(409, "Local analysis is busy. Try again shortly.")
    async with state.suggestion_lock:
        return await asyncio.to_thread(analyze_pending, state.engine)


@router.post("/jobs/{key}/analyze")
async def analyze(key: int, request: Request):
    state = request.app.state
    if state.suggestion_lock.locked():
        raise HTTPException(409, "Local analysis is busy")
    async with state.suggestion_lock:
        return await asyncio.to_thread(analyze_local, state.engine, key)
