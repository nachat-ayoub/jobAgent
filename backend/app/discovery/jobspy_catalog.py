"""Source metadata and explicit access policy for pinned JobSpy 1.5.0.

Importing this module never imports JobSpy or makes a network request.
Owner modes and permission to automate a provider are separate.
"""
import os
import re
import unicodedata

# Native page parsers are usable *only* under an owner's explicit permission
# for the stated provider interface. Do not infer permission from open URLs.
JOBSPY = {
    "linkedin": dict(label="LinkedIn", scope="Global listings; verify remote location",
                     website="https://www.linkedin.com/jobs/", license="JOBAGENT_LINKEDIN_LICENSED",
                     reason="Guest listing and public job pages; explicit permission required."),
    "indeed": dict(label="Indeed", scope="Country-specific listings, including Morocco; verify remote location",
                   website="https://ma.indeed.com/", license=None,
                   reason="Pinned adapter uses a mobile-client API key and impersonation. No authorized search API configured."),
    "zip_recruiter": dict(label="ZipRecruiter", scope="United States and Canada only",
                          website="https://www.ziprecruiter.com/", license="JOBAGENT_ZIP_RECRUITER_LICENSED",
                          reason="One licensed search page using a fixed HTTP client, no browser impersonation."),
    "glassdoor": dict(label="Glassdoor", scope="Supported regional Glassdoor markets",
                      website="https://www.glassdoor.com/Job/", license=None,
                      reason="Pinned adapter uses an internal GraphQL interface and browser transport. No authorized search API configured."),
    "google": dict(label="Google Jobs", scope="Global search; verify remote eligibility",
                   website="https://www.google.com/", license=None,
                   reason="Pinned adapter uses internal search callbacks and browser-style requests. No authorized search API configured."),
    "bayt": dict(label="Bayt", scope="Middle East and North Africa, including Morocco; some other regions",
                 website="https://www.bayt.com/", license="JOBAGENT_BAYT_LICENSED",
                 reason="Licensed search and listing pages only; no TLS impersonation or widened searches."),
    "naukri": dict(label="Naukri", scope="India only",
                   website="https://www.naukri.com/", license=None,
                   reason="Pinned adapter generates a request token for a protected interface. No authorized search API configured."),
    "bdjobs": dict(label="BDJobs", scope="Bangladesh only",
                   website="https://bdjobs.com/", license="JOBAGENT_BDJOBS_LICENSED",
                   reason="Licensed search API page; no private detail requests."),
    "hellowork": dict(label="HelloWork · licensed JobSpy access", scope="France only",
                      website="https://www.hellowork.com/", license="JOBAGENT_HELLOWORK_LICENSED",
                      reason="Licensed search-page access using a fixed HTTP client."),
    "seek": dict(label="SEEK", scope="Australia, New Zealand, Hong Kong, Thailand, Indonesia, Malaysia, Philippines, Singapore",
                 website="https://www.seek.com.au/", license="JOBAGENT_SEEK_LICENSED",
                 reason="Licensed regional search interface; no TLS impersonation or internal detail queries."),
}

# Additional provider is independent of the pinned JobSpy enum.
CONTROLLED_SOURCES = {
    **JOBSPY,
    "emploi_ma": dict(label="Emploi.ma · authorized direct", scope="Morocco",
                      website="https://www.emploi.ma/recherche-jobs-maroc/web", license="JOBAGENT_EMPLOI_MA_LICENSED",
                      reason="Authorized public search and JobPosting detail pages; fixed HTTP transport."),
    "stagiaires_ma": dict(label="Stagiaires.ma · authorized direct", scope="Morocco internships",
                          website="https://www.stagiaires.ma/", license="JOBAGENT_STAGIAIRES_MA_LICENSED",
                          reason="Authorized public listing index and JobPosting detail pages; fixed HTTP transport."),
    "rekrute_ma": dict(label="ReKrute · authorized direct", scope="Morocco jobs and internships",
                        website="https://www.rekrute.com/emploi-stagiaires", license="JOBAGENT_REKRUTE_MA_LICENSED",
                        reason="Authorized public listing index and JobPosting detail pages; fixed HTTP transport."),
    "wellfound_direct": dict(label="Wellfound · authorized public pages", scope="Worldwide remote and Morocco; verify remote eligibility",
                           website="https://wellfound.com/role/r/software-engineer", license="JOBAGENT_WELLFOUND_DIRECT_LICENSED",
                           reason="Written provider authorization for the public Morocco/remote software-engineer role indexes and JobPosting detail pages. No browser or proxy bypass; actual access must be tested."),
    "indeed_direct": dict(label="Indeed Morocco · authorized public pages", scope="Morocco only; verify remote eligibility",
                        website="https://ma.indeed.com/", license="JOBAGENT_INDEED_DIRECT_LICENSED",
                        reason="Written provider authorization for Morocco public search and job detail pages. Uses JobSpy data models, not its restricted mobile-client transport. Actual access must be tested."),
    "wellfound": dict(label="Wellfound", scope="Startup roles worldwide, including Morocco; verify remote eligibility",
                      website="https://help.wellfound.com/article/782-saved-searches", license=None,
                      reason="Native saved-search alerts and reviewed direct links. No authorized automated search interface verified."),
}

COUNTRY_ALIASES = {
    "USA": {"usa", "us", "united states", "united states of america"},
    "Canada": {"canada"},
    "Bangladesh": {"bangladesh", "dhaka", "chattogram", "chittagong"},
    "Australia": {"australia", "sydney", "melbourne", "brisbane", "perth", "adelaide"},
    "New Zealand": {"new zealand", "auckland", "wellington", "christchurch"},
    "Hong Kong": {"hong kong"},
    "Thailand": {"thailand", "bangkok"},
    "Indonesia": {"indonesia", "jakarta"},
    "Malaysia": {"malaysia", "kuala lumpur"},
    "Philippines": {"philippines", "manila"},
    "Singapore": {"singapore"},
}
SEEK_MARKETS = ("Australia", "New Zealand", "Hong Kong", "Thailand", "Indonesia", "Malaysia", "Philippines", "Singapore")


def norm(value):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", value.casefold())
                            if not unicodedata.combining(c)).split())


def licensed(source):
    info = CONTROLLED_SOURCES[source]
    key = info["license"]
    if not key:
        return False
    from app.discovery.permissions import permission_state
    saved = permission_state(source, info["reason"])
    return bool(saved if saved is not None else os.getenv(key) == "1")


def access(source):
    """Stable, owner-facing status; a license flag does not verify provider access."""
    info = CONTROLLED_SOURCES[source]
    flag = info["license"]
    configured = licensed(source)
    if not flag:
        message = info["reason"] + " Use native alerts or manual import."
        kind = "manual_only"
    elif not configured:
        message = "Automation disabled. Obtain provider authorization for this exact interface, then enable it in Settings → Source permissions."
        kind = "license_required"
    else:
        message = None
        kind = "licensed"
    return dict(allowed=configured, configured=configured, access=kind, geography=info["scope"],
                setup=message, detail=info["reason"], website=info["website"], permission_supported=bool(flag))


def explicit_country(location, supported):
    """Never convert generic remote/worldwide into a country-specific market."""
    parts = [norm(part) for part in re.split(r"[,/()]", location) if part.strip()]
    if not parts:
        return None
    # The final explicit country wins; only recognized single-city aliases are allowed.
    last = parts[-1]
    return next((country for country in supported if last in COUNTRY_ALIASES[country]), None)


def location_problem(source, location):
    if source == "wellfound_direct":
        from app.discovery.rules import location_matches
        return None if location_matches("Morocco", location) or location_matches("Worldwide remote", location) else "Wellfound direct supports Morocco and worldwide remote searches."
    if source in {"emploi_ma", "stagiaires_ma", "rekrute_ma", "indeed_direct"}:
        from app.discovery.rules import location_matches
        return None if location_matches("Morocco", location) else "Moroccan listing source requires a Moroccan location."
    if source not in JOBSPY:
        return None
    if source == "zip_recruiter" and not explicit_country(location, ("USA", "Canada")):
        return "ZipRecruiter requires a United States or Canadian location; not worldwide remote."
    if source == "bdjobs" and not explicit_country(location, ("Bangladesh",)):
        return "BDJobs requires a Bangladesh location; not worldwide remote."
    if source == "seek" and not explicit_country(location, SEEK_MARKETS):
        return "SEEK requires a supported Asia-Pacific market; not worldwide remote."
    if source == "hellowork":
        # Import lazily: rules imports this catalog.
        from app.discovery.rules import location_matches
        if not location_matches("France", location):
            return "HelloWork requires a French location; not worldwide remote."
    return None
