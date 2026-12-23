"""Bounded, metadata-only dashboard events derived from committed activity rows."""
from sqlalchemy import select

from app.database import Activity

MAX_LIVE_EVENTS = 64

FIXED_CODES = {
    "Discovery search started": "discovery.started",
    "Discovery search completed": "discovery.completed",
    "Discovery search partial": "discovery.partial",
    "Discovery search failed": "discovery.failed",
    "Discovery search paused": "discovery.paused",
    "Discovery search cancelled": "discovery.cancelled",
    "Discovery search interrupted": "discovery.interrupted",
    "Manual job link saved": "discovery.changed",
    "Incomplete job listing supplemented": "discovery.changed",
    "Opportunity enriched with owner-reviewed information": "discovery.changed",
    "Opportunity duplicate review saved": "discovery.changed",
    "Discovery decision updated": "discovery.changed",
    "Application shortlisted": "applications.changed",
    "Application status updated": "applications.changed",
    # Legacy generic error is still consumed by Discord; typed agent messages supply live notices.
    "Agent workflow failed": "agent.changed",
    "Agent controls updated": "agent.changed",
    "Verified profile updated": "profile.changed",
    "Verified profile entry removed": "profile.changed",
    "Profile cleared": "profile.changed",
    "Profile proposals verified": "profile.changed",
}
AGENT_TASKS = ("workflow", "discovery", "analysis", "gmail", "calendar", "reminders", "notifications", "preparation")
AGENT_OUTCOMES = ("started", "completed", "partial", "failed", "cancelled", "interrupted", "skipped", "previewed")
FIXED_CODES.update({
    f"Agent task {task} {outcome}": f"agent.{task}.{outcome}"
    for task in AGENT_TASKS for outcome in AGENT_OUTCOMES
})


def activity_delta(session, previous: int, latest: int):
    """Never pass free-form journal text, IDs of jobs, or integration payloads to the socket."""
    rows = session.execute(
        select(Activity.id, Activity.message)
        .where(Activity.id > previous, Activity.id <= latest)
        .order_by(Activity.id.desc()).limit(MAX_LIVE_EVENTS + 1)
    ).all()
    events = [
        {"id": key, "code": FIXED_CODES[message]}
        for key, message in reversed(rows[:MAX_LIVE_EVENTS])
        if message in FIXED_CODES
    ]
    return {"type": "activity", "latest": latest, "events": events, "truncated": len(rows) > MAX_LIVE_EVENTS}
