"""Discovery v2: bounded source-diversified public index queries.

Only the search API is contacted. A result is an indexed lead, never proof
that the job is still available. Do not navigate provider URLs automatically.
"""
from __future__ import annotations
import re
import unicodedata

GROUPS = {
    "morocco-local": ("stagiaires.ma", "emploi.ma", "rekrute.com", "stage.ma", "pfedaba.ma", "jobsquare.ma", "onejob.ma", "marocannonces.com"),
    "major": ("linkedin.com", "indeed.com", "wellfound.com", "welcometothejungle.com", "bayt.com"),
    "remote": ("jobicy.com", "remotive.com", "remoteok.com", "weworkremotely.com", "workingnomads.com"),
    "employers": ("jobs.lever.co", "jobs.smartrecruiters.com", "boards.greenhouse.io", "job-boards.greenhouse.io", "myworkdayjobs.com", "careers.microsoft.com", "oracle.com"),
}
MOROCCO = re.compile(r"\b(?:morocco|maroc|casablanca|rabat|tanger|tangier|agadir|marrakech|fes|f[eè]z|mohammedia|kenitra|tetouan|benguerir|settat|meknes|oujda|beni mellal|khouribga)\b", re.I)
REMOTE = re.compile(r"\b(?:remote|worldwide|teletravail|international|anywhere)\b", re.I)

def groups_for(location: str) -> tuple[str, ...]:
    loc = unicodedata.normalize("NFKD", location).encode("ascii", "ignore").decode().casefold()
    if MOROCCO.search(loc):
        return ("morocco-local", "major", "employers")
    if REMOTE.search(loc):
        return ("remote", "major", "employers")
    return ("major", "employers")

def query_for(keyword: str, kind: str, location: str, group: str) -> str:
    # Preserve exact role, don't collapse all roles to a generic search.
    if group not in GROUPS:
        raise ValueError("Unknown index source group")
    contract = {
        "internship": "stage internship",
        "pfe": "stage PFE final year internship",
        "apprenticeship": "alternance apprenticeship",
        "junior_fulltime": "junior emploi CDI full time",
        "fulltime": "emploi CDI full time",
    }[kind]
    language = "offre emploi recrutement" if group == "morocco-local" else "job opening careers"
    return f"{keyword} {contract} {location} {language}".strip()[:340]

def benchmark_plan(terms: list[str], locations: list[str]):
    """Equal-credit A/B experiment: same queries, only source targeting changes.

    Use at most two markets and two distinct terms. A single term is repeated
    only when testing two different index groups; the old baseline is not
    allowed to reuse an identical query, so single-term plans use one group.
    """
    terms = list(dict.fromkeys(terms))[:2]
    locations = list(dict.fromkeys(locations))[:2]
    return [
        (term, location, groups_for(location)[i % len(groups_for(location))])
        for location in locations for i, term in enumerate(terms)
    ]
