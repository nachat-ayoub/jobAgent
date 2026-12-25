"""Official Tavily Search API: one bounded, basic request; no page fetching.

Credentials and the atomic attempt ledger stay in the private workspace, outside
backups so restoring an old database does not roll back consumed credits.
"""
import getpass
import hashlib
import json
import os
import re
import sys
import tempfile
import warnings
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit, urlunsplit

import httpx

from app.workspace import data_path, read_private, workspace_lock
from app.discovery.index_plan import GROUPS, query_for

SOURCE = "tavily"
URL = "https://api.tavily.com/search"
KEY_FILE = "tavily.key"
LEDGER = "tavily-credits.json"
KEY_FORMAT = re.compile(r"tvly-[A-Za-z0-9_-]{6,200}")
RUN_LIMIT = 10
MONTH_LIMIT = 1000
MAX_BODY = 1024 * 1024
MAX_LEDGER = 1024 * 1024


def daily_budget():
    try:
        return max(1, min(100, int(os.getenv("JOBAGENT_TAVILY_DAILY_BUDGET", "30"))))
    except ValueError:
        return 30


def monthly_budget():
    try:
        return max(1, min(MONTH_LIMIT, int(os.getenv("JOBAGENT_TAVILY_MONTHLY_BUDGET", str(MONTH_LIMIT)))))
    except ValueError:
        return MONTH_LIMIT


def atomic_private(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
            temporary.replace(path)
            fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)


def credential(workspace):
    try:
        key = read_private(workspace / KEY_FILE, 220).strip()
    except FileNotFoundError:
        return None, "Add your free Tavily API key in Settings → Discovery APIs."
    except (OSError, ValueError):
        return None, "Tavily credential must be an owner-only regular file."
    return (key, None) if KEY_FORMAT.fullmatch(key) else (None, "Tavily credential has an invalid format.")


def quota_window(now):
    day = datetime.fromtimestamp(now, UTC).date()
    month = day.replace(day=1)
    next_month = (month + timedelta(days=32)).replace(day=1)
    return day, month, datetime.combine(day + timedelta(days=1), datetime.min.time(), UTC).timestamp(), datetime.combine(next_month, datetime.min.time(), UTC).timestamp()


def read_ledger(workspace, now):
    day, month, _, _ = quota_window(now)
    try:
        raw = json.loads(read_private(workspace / LEDGER, MAX_LEDGER))
    except FileNotFoundError:
        raw = {"day": str(day), "month": str(month), "daily": 0, "monthly": 0, "runs": {}}
    if not isinstance(raw, dict) or set(raw) != {"day", "month", "daily", "monthly", "runs"}:
        raise ValueError("Invalid ledger")
    prior_day, prior_month = date.fromisoformat(raw["day"]), date.fromisoformat(raw["month"])
    if (prior_day > day or prior_month > month or prior_month != prior_day.replace(day=1)
            or type(raw["daily"]) is not int or not 0 <= raw["daily"] <= 100
            or type(raw["monthly"]) is not int or not raw["daily"] <= raw["monthly"] <= MONTH_LIMIT
            or not isinstance(raw["runs"], dict) or len(raw["runs"]) > 12000
            or any(not isinstance(k, str) or not re.fullmatch(r"[a-f0-9]{64}", k)
                   or type(v) is not int or not 1 <= v <= RUN_LIMIT for k, v in raw["runs"].items())):
        raise ValueError("Invalid ledger")
    if prior_month < month:
        raw["month"], raw["monthly"] = str(month), 0
    if prior_day < day:
        raw["day"], raw["daily"] = str(day), 0
    return raw


def limits(workspace, now):
    _, _, day_reset, month_reset = quota_window(now)
    result = {"budget": daily_budget(), "monthly_budget": monthly_budget(), "resets_at": day_reset,
              "month_resets_at": month_reset, "run_budget": RUN_LIMIT}
    try:
        raw = read_ledger(workspace, now)
    except (OSError, ValueError, TypeError):
        return result | {"used": None, "monthly_used": None, "quota_error": "Tavily quota ledger is unreadable; requests disabled."}
    return result | {"used": raw["daily"], "monthly_used": raw["monthly"]}


def reserve(workspace, now, run_id=None):
    """Called only inside server's serialized transport lock, before network I/O."""
    try:
        raw = read_ledger(workspace, now)
        run = hashlib.sha256(run_id.encode()).hexdigest() if run_id else None
        if run and raw["runs"].get(run, 0) >= RUN_LIMIT:
            return "Tavily request budget for this search reached"
        if raw["daily"] >= daily_budget():
            return "Tavily daily credit limit reached; resumes after midnight UTC"
        if raw["monthly"] >= monthly_budget():
            return "Tavily monthly free-tier credit limit reached"
        if run and run not in raw["runs"] and len(raw["runs"]) >= 12000:
            return "Tavily run accounting storage limit reached; requests disabled."
        if run:
            raw["runs"][run] = raw["runs"].pop(run, 0) + 1
        raw["daily"] += 1
        raw["monthly"] += 1
        atomic_private(workspace / LEDGER, json.dumps(raw, separators=(",", ":")))
    except (OSError, ValueError, TypeError):
        return "Tavily quota ledger is unreadable; requests disabled."
    return None


def text_field(value, key, limit):
    if not isinstance(value, str):
        return ""
    return "".join(ch for ch in value[:MAX_BODY].replace(key, "[redacted]")
                   if ch.isprintable() or ch == "\n")[:limit].strip()


# Recognize direct provider listing pages, not result lists/search redirects.
# Generic career paths require a numeric/UUID identifier and a role-specific
# slug, rather than accepting any "/jobs" link.
ROLE_SLUG = re.compile(r"(?:software|developer|developpeur|backend|frontend|full[-_]?stack|engineer|ingenieur|devops|informatique|programmer|stage|intern|pfe)", re.I)
NON_LISTING = re.compile(r"/(?:blogs?|news|articles?|guides?|search|category|categories|roles?|about|salary|salaries|companies|company|login|signin)(?:/|$)", re.I)
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def direct_listing(value):
    if not isinstance(value, str) or len(value) > 2048 or any(ord(c) < 33 or c.isspace() or c == "\\" for c in value):
        return None
    try:
        p = urlsplit(value)
        host, path = p.hostname or "", p.path.rstrip("/")
        if (p.scheme != "https" or p.username is not None or p.password is not None or
                p.port not in {None, 443} or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,24}", host)
                or host.endswith((".local", ".test", ".invalid"))):
            return None
        decoded = unquote(path)
        if (any(ord(c) < 32 or c == "\\" for c in decoded) or len(decoded.split("/")) != len(path.split("/"))
                or any(part in {".", ".."} for part in decoded.split("/"))
                or re.search(r"%(?:2f|5c|25)", path, re.I)):
            return None
        if any(provider in host and not (host == provider or host.endswith("." + provider))
               for provider in ("wellfound.com", "linkedin.com", "indeed.com", "greenhouse.io", "lever.co", "smartrecruiters.com")):

            return None
        ident, canonical = None, None
        query = parse_qs(p.query)
        if host in {"wellfound.com", "www.wellfound.com"}:
            match = re.fullmatch(r"/jobs/([0-9]{1,18})-[a-zA-Z0-9-]{1,250}", path)
            if match:
                ident, canonical, host = "wellfound:" + match[1], "https://wellfound.com/jobs/" + match[1], "wellfound.com"
        elif host == "linkedin.com" or host.endswith(".linkedin.com"):
            match = re.fullmatch(r"/jobs/view/(?:[^/]+-)?([0-9]{1,18})", path)
            if match:
                ident, canonical = "linkedin:" + match[1], "https://www.linkedin.com/jobs/view/" + match[1]
        elif host in {"indeed.com", "www.indeed.com", "ma.indeed.com", "fr.indeed.com", "www.indeed.fr"}:
            jk = query.get("jk", [""])[0]
            if path == "/viewjob" and re.fullmatch(r"[a-fA-F0-9]{8,32}", jk):
                ident, canonical = "indeed:" + jk.lower(), "https://www.indeed.com/viewjob?jk=" + jk.lower()
        elif host in {"boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io"}:
            if match := re.fullmatch(r"/(?:[^/]+/)?jobs/([0-9]{1,18})", path):
                ident = "greenhouse:" + host + ":" + path
        elif host in {"jobs.lever.co", "jobs.eu.lever.co"}:
            if re.fullmatch(r"/[^/]+/" + UUID, path, re.I):
                ident = "lever:" + path
        elif host == "jobs.smartrecruiters.com":
            if re.fullmatch(r"/[^/]+/[0-9]{5,20}(?:-[a-zA-Z0-9-]+)?", path):
                ident = "smartrecruiters:" + path
        elif host.endswith(".myworkdayjobs.com"):
            if re.search(r"/job/[^?#]+(?:_R[-0-9A-Za-z]+|_[A-Z]{2,}[0-9]+)$", path):
                ident = host + ":" + path
        elif host in {"jobsquare.ma", "www.jobsquare.ma", "onejob.ma", "www.onejob.ma"}:
            if re.fullmatch(r"/job/[0-9]{1,18}/[^/]{1,600}", path) and ROLE_SLUG.search(decoded):
                ident = host.removeprefix("www.") + ":" + path.split("/")[2]
        elif host in {"rekrute.com", "www.rekrute.com", "dimension.rekrute.com"}:
            if re.fullmatch(r"/(?:fr/|en/)?offre-emploi-[^/]+-[0-9]{4,18}\.html", path) and ROLE_SLUG.search(decoded):
                ident = "rekrute:" + re.search(r"-([0-9]+)\.html$", path)[1]
        elif host in {"weworkremotely.com", "www.weworkremotely.com"}:
            if re.fullmatch(r"/remote-jobs/[a-zA-Z0-9-]{15,250}", path) and ROLE_SLUG.search(decoded):
                ident = "weworkremotely:" + path
        elif host in {"emploi.ma", "www.emploi.ma"}:
            if match := re.fullmatch(r"/offre-emploi-maroc/[^/]+-([0-9]{4,18})", path):
                ident = "emploi-ma:" + match[1]
        elif host in {"stagiaires.ma", "www.stagiaires.ma"}:
            if match := re.fullmatch(r"/stage-emploi-maroc/([0-9]{1,18})(?:-[^/]+)?", path):
                ident = "stagiaires:" + match[1]
                canonical = "https://www.stagiaires.ma/stage-emploi-maroc/" + match[1]
        elif host in {"pfedaba.ma", "www.pfedaba.ma"}:
            if match := re.fullmatch(r"/stages/[^/]+-([a-f0-9]{8})", path):
                ident = "pfedaba:" + match[1]
        elif host in {"welcometothejungle.com", "www.welcometothejungle.com"}:
            if re.fullmatch(r"/(?:fr|en)/companies/[^/]+/jobs/[^/]+", path) and ROLE_SLUG.search(decoded.rsplit("/", 1)[-1]):
                ident = "wttj:" + path
        elif not NON_LISTING.search(path) and re.search(r"/(?:jobs?|careers?|job-details|jobdetail|vacanc(?:y|ies)|offres?-emploi|annonces?)/", path, re.I):
            terminal = path.rsplit("/", 1)[-1]
            if (ROLE_SLUG.search(unquote(terminal)) and re.search(r"(?:^|[-_])[0-9]{4,}(?:$|[-_])", terminal)
                    or re.fullmatch(UUID, terminal, re.I)):
                ident = host + ":" + path
        if not ident:
            return None
        url = canonical if ident.startswith(("linkedin:", "indeed:")) else urlunsplit(("https", host, path, "", ""))
        return url, canonical or url, hashlib.sha256(ident.encode()).hexdigest()
    except (ValueError, UnicodeError):
        return None


def field(content, labels):
    pattern = rf"(?im)(?:^|[\n•·|])\s*[-*# ]*(?:{labels})\s*\*{{0,2}}:\s*\*{{0,2}}\s*([^\n•·|]{{1,150}})"
    values = {" ".join(x.strip("* ").split()) for x in re.findall(pattern, content)}
    return next(iter(values)) if len(values) == 1 else ""


def location_evidence(title, content):
    from app.discovery.rules import COUNTRIES, CITIES, fold, location_matches
    location = field(content, "location|job location|lieu|localisation|ville|based in")
    segments = re.split(r"\s+[•·|]\s+", title)
    if not location and len(segments) > 1:
        # Providers often append both location and work arrangement; choose
        # the explicit geography, never remote metadata over a local city.
        candidates = [part.strip() for part in segments[1:] if not re.search(r"(?i)^(?:remote|hybrid|on.site|full.time|part.time)", part)]
        if candidates:
            location = candidates[0]
        elif any(re.match(r"(?i)^remote", part) for part in segments[1:]):
            location = "Remote"
    if not location:
        # Explicit country/city in a title's location suffix, not query words or general body.
        suffix = re.split(r"\s+[-–—]\s+", title)[-1]
        if suffix != title and (any(location_matches(country, suffix) for country in COUNTRIES)
                                or fold(suffix) in {"worldwide", "everywhere", "remote"}):
            location = suffix
    if not location:
        # Wellfound often presents a standalone "Hires remotely in" label.
        match = re.search(r"(?im)^hires remotely in\s*(?:\n|:)\s*([^\n•·|]{1,150})", content)
        if match:
            location = match[1].strip()
    # Explicit worldwide evidence can be contradicted by local eligibility limits.
    loc = fold(location)
    worldwide = loc in {"worldwide", "everywhere", "anywhere", "worldwide remote", "remote worldwide", "global remote", "work from anywhere"}
    restriction = re.search(r"(?i)\b(?:only (?:in|within|from)|must (?:be (?:located|based)|reside|live) (?:in|within)|"
                            r"candidates? (?:must be|based) in|(?:US|USA|U\.S\.|United States|UK|EU|Europe|Canada|India)(?:[- ]based (?:candidates?|applicants?))? only|"
                            r"(?:authorized to work|right to work|work authorization) (?:in|for)|"
                            r"restricted to|not available (?:in|to)|excluding|hires remotely in)\b", content)
    if worldwide and restriction:
        eligibility = re.search(r"(?im)^hires remotely in\s*(?:\n|:)\s*([^\n•·|]{1,150})", content)
        if not eligibility or fold(eligibility[1]) not in {"worldwide", "everywhere", "anywhere"}:
            return "", True
    if worldwide:
        return "Worldwide remote", False
    if loc in {"remote", "fully remote", "100% remote", "teletravail"}:
        return "Remote", False
    if location:
        # Do not treat company names or arbitrary metadata as a known geography.
        if any(location_matches(country, location) for country in COUNTRIES) or any(
                fold(location).split(",")[0] in cities for cities in CITIES.values()):
            return location, False
        if re.search(r"\b(?:remote|hybrid|on.?site|usa|united states|uk|europe|canada|india|germany|spain|australia|netherlands|portugal|belgium)\b", loc):
            return location, False
        # Explicit label still provides evidence; local matching rejects mismatches.
        return location, False
    return "", False


def explicit_publication(content):
    """Accept only explicitly labeled absolute dates, never relative index ages."""
    plain = content[:2500]
    match = re.search(r"(?im)^\s*(?:date posted|posted date|publication date|date de publication|publi[ée]e? le|post[ée]e? le)\s*[:–-]?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[/.]\d{1,2}[/.]\d{4}|\d{1,2} [\wÀ-ÿ]+ \d{4})\b", plain)
    if not match:
        return None
    value = match[1]
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            parsed = date.fromisoformat(value)
        elif re.fullmatch(r"\d{1,2}[/.]\d{1,2}[/.]\d{4}", value):
            # Numeric non-ISO dates are ambiguous across regions; accept only
            # a day > 12 or identical day/month.
            day, month, year = map(int, re.split(r"[/.]", value))
            if day <= 12 and day != month:
                return None
            parsed = date(year, month, day)
        else:
            import unicodedata
            day, month, year = value.split()
            month = unicodedata.normalize("NFKD", month).encode("ascii", "ignore").decode().casefold()
            names = {"janvier":1,"january":1,"fevrier":2,"february":2,"mars":3,"march":3,"avril":4,"april":4,"mai":5,"may":5,"juin":6,"june":6,"juillet":7,"july":7,"aout":8,"august":8,"septembre":9,"september":9,"octobre":10,"october":10,"novembre":11,"november":11,"decembre":12,"december":12}
            parsed = date(int(year), names[month], int(day))
        return parsed.isoformat() if parsed <= datetime.now(UTC).date() else None
    except (ValueError, KeyError):
        return None


def parse_response(body, key, index_group=None):
    if not isinstance(body, dict) or not isinstance(body.get("results"), list) or len(body["results"]) > 20:
        raise ValueError("Malformed Tavily response")
    usage = body.get("usage")
    if isinstance(usage, dict) and (isinstance(usage.get("credits"), bool) or usage.get("credits") != 1):
        return {"error": "Unexpected Tavily credit cost; stop using this key and check provider usage.", "cooldown": 31 * 86400}
    rows, rejected, seen = [], 0, set()
    for item in body["results"]:
        if not isinstance(item, dict):
            rejected += 1
            continue
        raw_url = item.get("url")
        if index_group is not None:
            try:
                host = urlsplit(raw_url).hostname or "" if isinstance(raw_url, str) else ""
            except ValueError:
                host = ""
            if not any(host == domain or host.endswith("." + domain) for domain in GROUPS[index_group]):
                rejected += 1
                continue
        link = direct_listing(raw_url) if isinstance(raw_url, str) and key not in raw_url else None
        title = text_field(item.get("title"), key, 300)
        content = text_field(item.get("content"), key, 2500)
        if not link or not title:
            rejected += 1
            continue
        url, canonical, external_id = link
        if external_id in seen:
            rejected += 1
            continue
        seen.add(external_id)
        title = re.sub(r"\s*(?:\||-)[\s]*(?:Wellfound|LinkedIn|Indeed(?:\.com)?|Glassdoor|Greenhouse|Lever|SmartRecruiters|Bayt|Jobsquare\.ma|ReKrute|Welcome to the Jungle|Stagiaires\.ma|Emploi\.ma|PFE Daba|Onejob\.ma)\s*$", "", title, flags=re.I)
        location, conflict = location_evidence(title, content)
        company = field(content, "company|employer|entreprise|employeur")
        role = re.split(r"\s+[•·|]\s+", title)[0]
        if match := re.fullmatch(r"(.{1,200}?)\s+(?:at|chez)\s+(.{1,150})", role, re.I):
            role = match[1]
            company = company or match[2]
        contract = field(content, "employment type|contract type|job type|type de contrat|contrat")
        # A web result's time-range and metadata describe the index, not the
        # job's original publication. Only explicit ISO publication evidence
        # in the listing snippet is accepted.
        posted = explicit_publication(content)
        rows.append({"id": external_id, "title": role.strip(), "company": company, "location": location,
                     "job_type": contract, "date_posted": posted, "job_url": url,
                     "description": content, "plain": content, "web_search": True,
                     "web_canonical": canonical, "web_geo_conflict": conflict})
    return {"rows": rows, "non_listing": rejected, "limited": len(body["results"]) >= 10}


def search_query(config):
    kind = {"internship": "internship stage", "pfe": "stage PFE final year internship",
            "apprenticeship": "alternance apprenticeship", "junior_fulltime": "junior full-time emploi CDI", "fulltime": "full-time emploi CDI"}[config["kind"]]
    # Search terms only, never verified profile contents, provider key or private data.
    return f"{config['keyword']} {kind} {config['location']} job opening apply".strip()[:340]


def request_page(workspace, config, *, client=None, index_group=None):
    key, issue = credential(workspace)
    if issue:
        return {"error": issue}
    args = {"query": search_query(config), "search_depth": "basic", "auto_parameters": False,
            "topic": "general", "max_results": 10, "include_answer": False,
            "include_raw_content": False, "include_images": False, "include_usage": True}
    if index_group is not None:
        if index_group not in GROUPS:
            return {"error": "Unknown index source group"}
        args["query"] = query_for(config["keyword"], config["kind"], config["location"], index_group)
        args["include_domains"] = list(GROUPS[index_group])
    days = config.get("days", 0)
    if days:
        args["time_range"] = "week" if days <= 7 else "month" if days <= 30 else "year"
    owned = client is None
    client = client or httpx.Client(timeout=12, trust_env=False, follow_redirects=False)
    try:
        with client.stream("POST", URL, headers={"Authorization": "Bearer " + key,
                           "X-Client-Name": "jobagent-personal-search"}, json=args, follow_redirects=False) as response:
            if response.status_code != 200:
                return {"error": f"Tavily HTTP {response.status_code}: " + {
                    401: "check API key", 403: "access denied", 429: "rate limit reached", 432: "provider credit limit reached",
                    433: "provider plan limit reached", 434: "free-tier capacity unavailable",
                }.get(response.status_code, "search failed"), "cooldown": 3600}
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > MAX_BODY:
                    raise ValueError("Large response")
            return parse_response(json.loads(body), key, index_group)
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return {"error": "Tavily search failed or returned an unexpected response; attempted credit counted."}
    finally:
        if owned:
            client.close()


def install():
    if not sys.stdin.isatty():
        raise SystemExit("Run this command in your own interactive terminal.")
    print("Use a free Tavily key with no payment/overage enabled, and check the provider's terms.")
    if input("Type YES after checking: ").strip() != "YES":
        raise SystemExit("Credential installation cancelled.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            key = getpass.getpass("Tavily API key (hidden): ").strip()
        except (getpass.GetPassWarning, EOFError):
            raise SystemExit("A terminal with hidden input is required.") from None
    if not KEY_FORMAT.fullmatch(key):
        raise SystemExit("Invalid Tavily key format.")
    workspace = data_path()
    try:
        with workspace_lock(workspace):
            atomic_private(workspace / KEY_FILE, key + "\n")
    except (OSError, RuntimeError):
        raise SystemExit("Could not install the credential. Check private storage and stop the backend first.") from None
    print("Tavily key installed in owner-only storage.")


def main():
    if sys.argv[1:] == ["install"]:
        install()
        return
    try:
        request = json.load(sys.stdin)
        response = request_page(data_path(), request["config"], index_group=request.get("index_group"))
    except Exception:
        response = {"error": "Tavily worker failed. Attempted credit counted."}
    json.dump(response, sys.stdout)


if __name__ == "__main__":
    main()
