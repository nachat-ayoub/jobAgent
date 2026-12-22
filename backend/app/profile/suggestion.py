"""Suggest a known heading locally. Unreviewed imports never go to Codex."""
from app.profile.markdown import SECTIONS, label
from app.profile.schema import CATALOG, Input


class Suggestion(Input):
    section: str | None = None


async def suggest_section(value: str) -> Suggestion:
    prefix, _, _ = value[:120].partition(":")
    section = SECTIONS.get(label(prefix))
    return Suggestion(section=section if section in CATALOG else None)
