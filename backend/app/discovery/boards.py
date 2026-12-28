"""Public listing discovery through the local SearXNG JSON API."""
import hashlib
import json
import re
from urllib.parse import parse_qs, unquote, urlsplit, urlunsplit

import httpx

from app.discovery.rules import INDEXED, fold

ENDPOINT = "http://127.0.0.1:8889/search"
PATHS = {
    "linkedin": "linkedin.com/jobs/view/",
    "indeed": "indeed.com/viewjob",
    "wellfound": "wellfound.com/jobs/",
    "stagiaires": "stagiaires.ma/stage-emploi-maroc/",
}


def text_field(value, limit):
    if not isinstance(value, str):
        return ""
    return "".join(ch for ch in value[:limit]
                   if ch.isprintable() or ch == "\n")[:limit].strip()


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
        ident, canonical = None, None
        query = parse_qs(p.query)
        if host in {"wellfound.com", "www.wellfound.com"}:
            match = re.fullmatch(r"/jobs/([0-9]{1,18})(?:-[a-zA-Z0-9-]{1,250})?", path)
            if match:
                ident, canonical, host = "wellfound:" + match[1], "https://wellfound.com/jobs/" + match[1], "wellfound.com"
        elif host == "linkedin.com" or host.endswith(".linkedin.com"):
            match = re.fullmatch(r"/jobs/view/(?:[^/]+-)?([0-9]{1,18})", path)
            if match:
                ident, canonical = "linkedin:" + match[1], "https://www.linkedin.com/jobs/view/" + match[1]
        elif host == "indeed.com" or re.fullmatch(r"(?:www|[a-z]{2})\.indeed\.com", host):
            jk = query.get("jk", [""])[0]
            if path == "/viewjob" and re.fullmatch(r"[a-fA-F0-9]{8,32}", jk):
                ident, canonical = "indeed:" + jk.lower(), "https://www.indeed.com/viewjob?jk=" + jk.lower()
        elif host in {"stagiaires.ma", "www.stagiaires.ma"}:
            if match := re.fullmatch(r"/stage-emploi-maroc/([0-9]{1,18})(?:-[^/]+)?", path):
                ident = "stagiaires:" + match[1]
                canonical = "https://www.stagiaires.ma/stage-emploi-maroc/" + match[1]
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


def linkedin(title):
    match = (re.fullmatch(r"(.+?) hiring (.+) in ([^|]{1,120})", title, re.I)
             or re.fullmatch(r"(.+?) recrute (?:pour des postes de )?(.+?) \(([^()]{1,120})\)", title, re.I))
    if match:
        return match[2], match[1], match[3].strip()
    return title, "", ""


def indeed(title):
    parts = re.split(r"\s+[-–—]\s+", title)
    if len(parts) > 1:
        return " - ".join(parts[:-1]), "", parts[-1]
    return title, "", ""


def wellfound(title):
    role = re.split(r"\s+[•·|]\s+", title)[0]
    match = re.fullmatch(r"(.+?) at (.+)", role, re.I)
    return (match[1], match[2], "") if match else (role, "", "")


def stagiaires(title):
    city = re.search(r"(?i)\b(Casablanca|Rabat|Tanger|Fès|Marrakech|Agadir|Maroc)\b", title)
    return title, "", city[0] if city else ""


ADAPTERS = {"linkedin": linkedin, "indeed": indeed, "wellfound": wellfound, "stagiaires": stagiaires}


def parse_response(body, source):
    if not isinstance(body, dict) or not isinstance(body.get("results"), list):
        raise ValueError("Malformed local search response")
    if not body["results"] and body.get("unresponsive_engines"):
        return {"error": "Search engines did not respond. Try later or open the board directly.", "cooldown": 60}
    rows, rejected, seen = [], 0, set()
    for item in body["results"][:100]:
        if not isinstance(item, dict):
            rejected += 1
            continue
        raw_url = item.get("url")
        link = direct_listing(raw_url)
        title = text_field(item.get("title"), 300)
        content = text_field(item.get("content"), 2500)
        if not link or not title:
            rejected += 1
            continue
        url, canonical, external_id = link
        host = urlsplit(raw_url).hostname
        if not (host == INDEXED[source] or host.endswith("." + INDEXED[source])):
            rejected += 1
            continue
        if external_id in seen:
            rejected += 1
            continue
        seen.add(external_id)
        title = re.sub(r"\s*(?:\||-)[\s]*(?:Wellfound|LinkedIn|Indeed(?:\.com)?|Stagiaires\.ma)\s*$", "", title, flags=re.I)
        location, conflict = location_evidence(title, content)
        title, employer, place = ADAPTERS[source](title)
        location = location or place
        company = field(content, "company|employer|entreprise|employeur") or employer
        role = re.split(r"\s+[•·|]\s+", title)[0]
        if match := re.fullmatch(r"(.{1,200}?)\s+(?:at|chez)\s+(.{1,150})", role, re.I):
            role = match[1]
            company = company or match[2]
        contract = field(content, "employment type|contract type|job type|type de contrat|contrat")
        # A web result's time-range and metadata describe the index, not the
        # job's original publication. Only explicit ISO publication evidence
        # in the listing snippet is accepted.
        posted = field(content, "date posted|posted date|publication date|date de publication")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", posted):
            posted = None
        rows.append({"id": external_id, "title": role.strip(), "company": company, "location": location,
                     "job_type": contract, "date_posted": posted, "job_url": url,
                     "description": content, "plain": content, "web_search": True,
                     "web_canonical": canonical, "web_geo_conflict": conflict})
    return {"rows": rows, "non_listing": rejected, "limited": len(body["results"]) > 100}


def search_query(source, cfg):
    # Only terms, location and job type go to the local search service.
    # Strip search operators supplied as free text.
    def clean(value):
        return " ".join(re.findall(r"[\w+#.-]+", value))[:150]
    location = clean(cfg.location)
    if source == "stagiaires" and fold(location) in {"morocco", "ma"}:
        location = "Maroc"
    kind = {"internship": "stage" if source == "stagiaires" else "intern",
            "pfe": "stage PFE", "junior_fulltime": "junior", "apprenticeship": "alternance"}[cfg.kind]
    keyword = clean(cfg.keyword)
    if source == "stagiaires":
        keyword = keyword.replace("software developer", "développeur").replace("software engineering", "informatique")
    return f"site:{PATHS[source]} {keyword} {kind} {location}"


def search(source, cfg, client):
    if source not in cfg.sources or source not in INDEXED:
        raise ValueError("Unselected board")
    data = {"q": search_query(source, cfg), "format": "json", "categories": "general"}
    try:
        with client.stream("POST", ENDPOINT, data=data, follow_redirects=False) as response:
            if response.status_code == 403:
                return {"error": "Enable JSON results in local SearXNG."}
            if response.status_code == 429:
                wait = response.headers.get("retry-after", "")
                return {"error": "Local search rate limited", "cooldown": max(60, int(wait)) if wait.isdigit() else 300}
            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_bytes(16384):
                body.extend(chunk)
                if len(body) > 2 * 1024 * 1024:
                    raise ValueError("Response too large")
        return parse_response(json.loads(body), source)
    except httpx.ConnectError:
        return {"error": "Start local SearXNG with ./jobagent search-start, then retry."}
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return {"error": "Local SearXNG search failed or returned invalid results."}
