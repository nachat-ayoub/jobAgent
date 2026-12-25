"""Short-lived JobSpy worker. A process handles one source, then releases pandas and NumPy."""

import html
import json
import re
import sys
import time
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from uuid import UUID
from urllib.parse import urlsplit, urljoin, quote, urlunsplit, parse_qs, urlencode

import httpx
from bs4 import BeautifulSoup
from jobspy.hellowork import HelloWork
from jobspy.model import Country, JobPost, JobType, Location, Scraper, ScraperInput
from app.discovery.rules import LEVER_BOARDS, SMART_TENANTS, SOURCE_COOLDOWNS, Config, allowed, fold, safe_url, WORLDWIDE, REMOTE, CITIES, COUNTRIES
from app.discovery.jobspy_catalog import JOBSPY, explicit_country, location_problem, SEEK_MARKETS


class SourceError(Exception):
    def __init__(self, message, cooldown=60, rate_limited=False, status=None):
        super().__init__(message)
        self.cooldown = cooldown
        self.rate_limited = rate_limited
        self.status = status


class PublicBoard(Scraper):
    def __init__(self, client, config):
        super().__init__()
        self.client = client
        self.config = config
        self.next_offset = None
        self.unavailable_details = 0
        self.limited = False

    def read(self, url, params=None, html=False):
        with self.client.stream("GET", url, params=params, follow_redirects=False) as response:
            if response.status_code != 200:
                delay = response.headers.get("retry-after", "")
                try:
                    wait = (
                        int(delay)
                        if delay.isdecimal()
                        else int(parsedate_to_datetime(delay).timestamp() - time.time())
                    )
                except (TypeError, ValueError, OverflowError):
                    wait = 3600 if response.status_code in (401, 403, 429) else 60
                raise SourceError(
                    f"HTTP {response.status_code}: "
                    + {
                        429: "provider rate limit",
                        401: "authentication required",
                        403: "access denied",
                        404: "board or listing unavailable",
                    }.get(response.status_code, "provider request failed"),
                    max(60, wait),
                    response.status_code == 429,
                    response.status_code,
                )
            body = bytearray()
            for chunk in response.iter_bytes(16384):
                body.extend(chunk)
                if len(body) > 4 * 1024 * 1024:
                    raise SourceError("Response exceeded the local size limit")
            return bytes(body) if html else json.loads(body)


class DatedInternship(JobPost):
    min_months: int | None = None
    max_months: int | None = None


class Screeningpass(PublicBoard):
    def scrape(self, scraper_input):
        cfg = self.config
        if cfg.kind in {"junior_fulltime", "fulltime"}:
            return []
        base = "https://www.screeningpass.ai/api/v1/agent/jobs/"
        params = {
            "query": cfg.keyword,
            "contract_type": "apprenticeship"
            if cfg.kind == "apprenticeship"
            else "internship",
            "limit": min(10, scraper_input.results_wanted),
            "countries": "FR",
            "sort": "recent",
        }
        if cfg.location.casefold() in {"remote", "télétravail"}:
            params["remote"] = "remote"
        elif cfg.location:
            params["location"] = cfg.location
        if cfg.kind == "pfe":
            params["internship_kind"] = "final_year"
        if cfg.months:
            params["duration_includes_months"] = cfg.months
        jobs = []
        summaries = self.read(base, params)["jobs"]
        self.limited = cfg.limit > 10 and len(summaries) >= 10
        for summary in summaries[:min(cfg.limit, 10)]:
            time.sleep(1)
            r = self.read(base + str(UUID(summary["id"])) + "/")
            jobs.append(
                DatedInternship(
                    title=r["title"],
                    company=r["company"],
                    id=r["id"],
                    job_url=r["url"],
                    description=r.get("description") or r.get("description_summary"),
                    job_type=[JobType.INTERNSHIP]
                    if cfg.kind != "apprenticeship"
                    else [JobType.OTHER],
                    location=Location(city=r["location"], country="France"),
                    date_posted=(r.get("published_at") or "")[:10] or None,
                    is_remote=r.get("remote_mode") == "remote",
                    listing_type=r["contract_type"],
                    min_months=r.get("contract_duration_min_months"),
                    max_months=r.get("contract_duration_max_months"),
                )
            )
        return jobs


class SmartPosting(JobPost):
    plain_description: str


class SmartRecruiters(PublicBoard):
    """Public employer Posting API. Fetch the original description using the posting ID."""

    def __init__(self, client, config, tenant):
        super().__init__(client, config)
        self.tenant = tenant

    def scrape(self, scraper_input):
        cfg = self.config
        base = f"https://api.smartrecruiters.com/v1/companies/{self.tenant}/postings"
        offset = cfg._page_offset
        size = min(20, max(5, cfg.limit))
        params = {"q": cfg.keyword, "limit": size, "offset": offset}
        countries = {"france": "fr", "morocco": "ma", "maroc": "ma"}
        if cfg.location.casefold() in countries:
            params["country"] = countries[cfg.location.casefold()]
        elif cfg.location and cfg.location.casefold() not in {"remote", "télétravail"}:
            params["city"] = cfg.location
        payload = self.read(base, params)
        summaries = payload["content"][:size]
        ending = offset + len(summaries)
        total = payload.get("totalFound")
        if summaries and (ending < total if isinstance(total, int) else len(summaries) == size):
            self.next_offset = ending
        jobs = []
        seen = set()
        for summary in summaries:
            key = str(summary["id"])
            if key in seen:
                continue
            seen.add(key)
            if not key.isdecimal():
                raise SourceError("Unexpected posting identifier")
            time.sleep(1)
            try:
                r = self.read(base + "/" + key)
            except SourceError as exc:
                if exc.status != 404:
                    raise
                self.unavailable_details += 1
                continue
            loc = r.get("location") or {}
            country = loc.get("country", "")
            labels = {"companyDescription": "About the company", "qualifications": "Qualifications",
                      "additionalInformation": "Additional information"}
            sections = [(labels.get(section, ""), str(block.get("text") or ""))
                        for section, block in r["jobAd"]["sections"].items() if isinstance(block, dict)]
            jobs.append(
                SmartPosting(
                    plain_description="\n".join(
                        (label + ":\n" if label else "") + BeautifulSoup(block, "html.parser").get_text("\n", strip=True)
                        for label, block in sections if block
                    ),
                    title=r["name"],
                    company=r["company"]["name"],
                    id=key,
                    job_url=r.get("postingUrl") or r["applyUrl"],
                    job_url_direct=r.get("applyUrl"),
                    location=Location(
                        city=loc.get("city"),
                        country={"fr": "France", "ma": "Morocco"}.get(
                            country.lower(), country
                        ),
                    ),
                    listing_type=(r.get("typeOfEmployment") or {}).get("label"),
                    description="\n".join(block for _, block in sections),
                    date_posted=r["releasedDate"][:10],
                    is_remote=loc.get("remote", False),
                )
            )
        return jobs



class Nuitee(PublicBoard):
    def scrape(self, scraper_input):
        rows = self.read(
            "https://boards-api.greenhouse.io/v1/boards/nuitee/jobs",
            {"content": "true"},
        )["jobs"]
        return [
            JobPost(
                id=str(r["id"]),
                title=r["title"],
                company="Nuitée",
                job_url=r["absolute_url"],
                description=html.unescape(r.get("content") or ""),
                location=Location(city=r["location"]["name"]),
                date_posted=(r.get("first_published") or "")[:10] or None,
                is_remote="remote" in r["location"]["name"].lower(),
            )
            for r in rows
        ]


class Lever(PublicBoard):
    def __init__(self, client, config, tenant):
        super().__init__(client, config)
        self.tenant = tenant

    def scrape(self, scraper_input):
        company, location = LEVER_BOARDS[self.tenant]
        offset = self.config._page_offset
        size = 50
        params = {"mode": "json", "limit": size, "skip": offset}
        if location:
            params["location"] = location
        rows = self.read(f"https://api.lever.co/v0/postings/{self.tenant}", params)[:size]
        if len(rows) == size:
            self.next_offset = offset + len(rows)
        jobs = []
        for r in rows:
            categories = r.get("categories") or {}
            description = "\n".join(
                filter(
                    None,
                    [
                        r.get("description"),
                        *(b.get("content") for b in r.get("lists", [])),
                        r.get("additional"),
                    ],
                )
            )
            jobs.append(
                JobPost(
                    id=r["id"],
                    title=r["text"],
                    company=company,
                    job_url=r["hostedUrl"],
                    job_url_direct=r.get("applyUrl"),
                    location=Location(
                        city=categories.get("location"), country=r.get("country")
                    ),
                    description=description,
                    listing_type=categories.get("commitment"),
                    is_remote=r.get("workplaceType") == "remote",
                    date_posted=datetime.fromtimestamp(
                        r["createdAt"] / 1000, UTC
                    ).date()
                    if r.get("createdAt")
                    else None,
                )
            )
        return jobs


class Arbeitnow(PublicBoard):
    def scrape(self, scraper_input):
        # This public feed has no keyword query. Filter one page locally.
        jobs = []
        for r in self.read("https://www.arbeitnow.com/api/job-board-api", {"page": 1})[
            "data"
        ][:100]:
            jobs.append(
                JobPost(
                    id=r["slug"],
                    title=r["title"],
                    company=r["company_name"],
                    job_url=r["url"],
                    location=Location(city=r["location"]),
                    description=r["description"],
                    date_posted=datetime.fromtimestamp(r["created_at"], UTC).date(),
                    is_remote=r["remote"],
                    listing_type=" ".join(r.get("job_types") or []),
                )
            )
        return jobs


class Remotive(PublicBoard):
    """Public attributed remote software feed, delayed by 24 hours."""

    def scrape(self, scraper_input):
        from urllib.parse import urlsplit, urljoin, quote, urlunsplit, parse_qs, urlencode
        payload = self.read("https://remotive.com/api/remote-jobs", {
            "category": "software-dev", "limit": 50,
        })
        rows = payload.get("jobs")
        if not isinstance(rows, list):
            raise SourceError("Invalid Remotive response", cooldown=SOURCE_COOLDOWNS["remotive"])
        self.limited = len(rows) >= 50
        jobs = []
        for row in rows[:50]:
            if not isinstance(row, dict):
                continue
            url = safe_url(row.get("url"))
            geo = row.get("candidate_required_location")
            if (not url or urlsplit(url).scheme != "https" or urlsplit(url).hostname not in {"remotive.com", "www.remotive.com"}
                    or not isinstance(geo, str) or not geo.strip()
                    or not str(row.get("id", "")).isdigit()
                    or not isinstance(row.get("title"), str) or not row["title"].strip()
                    or not isinstance(row.get("company_name"), str) or not row["company_name"].strip()):
                continue
            try:
                posted = date.fromisoformat(str(row.get("publication_date") or "")[:10])
            except ValueError:
                posted = None
            # Preserve the actual eligibility region. Remote does not mean worldwide.
            jobs.append(JobPost(
                id=str(row["id"]), title=row["title"], company=row["company_name"],
                job_url=url, location=Location(city=geo.strip()[:300]), is_remote=True,
                description=str(row.get("description") or "")[:30000],
                date_posted=posted,
                listing_type=str(row.get("job_type") or "").replace("_", " "),
            ))
        return jobs


class JobicyListing(JobPost):
    provider_expires_at: str | None = None
    jobicy_verified: bool = True


class Jobicy(PublicBoard):
    """Free, attributed worldwide job feed; no authentication or paid ATS links."""

    def scrape(self, scraper_input):
        payload = self.read("https://jobicy.com/api/jobs", {
            "count": 100, "geo": "anywhere", "industry": "engineering",
        })
        if payload.get("success") is not True or not isinstance(payload.get("jobs"), list):
            raise SourceError("Invalid Jobicy response", cooldown=3600)
        self.limited = bool(payload.get("hasMore"))
        self.statuses = {}
        if self.config._status_ids:
            status = self.read("https://jobicy.com/api/jobs/status", {
                "ids": ",".join(self.config._status_ids[:100]),
            })
            if status.get("success") is not True:
                raise SourceError("Invalid Jobicy status response", cooldown=3600)
            self.statuses = {str(row["id"]): row["status"] for row in status.get("jobs", [])
                             if str(row.get("id")) in self.config._status_ids and row.get("status") in {"active", "closed", "unknown"}}
        jobs = []
        for row in payload["jobs"][:100]:
            if fold(row.get("jobGeo")) not in {"anywhere", "worldwide"}:
                continue
            url = safe_url(row.get("url"))
            from urllib.parse import urlsplit, urljoin, quote, urlunsplit, parse_qs, urlencode
            if not url or urlsplit(url).hostname not in {"jobicy.com", "www.jobicy.com"}:
                continue
            if row.get("id") is None or not str(row["id"]).isdigit():
                continue
            if self.statuses.get(str(row["id"])) in {"closed", "unknown"}:
                continue
            jobs.append(JobicyListing(
                id=str(row["id"]), title=row["jobTitle"], company=row["companyName"],
                job_url=url, location=Location(city="Worldwide remote"), is_remote=True,
                description=str(row.get("jobDescription") or row.get("jobExcerpt") or "")[:30000],
                date_posted=str(row.get("pubDate") or "")[:10] or None,
                listing_type=" ".join([*row.get("jobType", []), str(row.get("jobLevel") or "")]),
                provider_expires_at=row.get("expiryDate"),
            ))
        return jobs


class LicensedHelloWork(PublicBoard):
    def scrape(self, scraper_input):
        # Use upstream's query and card parser with a fixed, non-rotating HTTP transport.
        adapter = HelloWork()
        adapter.scraper_input = scraper_input
        page = self.read(adapter.search_url, adapter._search_params(), html=True)
        soup = BeautifulSoup(page, "html.parser")
        cards = soup.select("li[data-id-storage-target=item]")
        if not cards and not soup.select_one("input[type=number][max]"):
            raise SourceError(
                "No recognizable listings page; access or page structure may have changed"
            )
        self.limited = scraper_input.results_wanted > 10 and len(cards) > 10
        return [
            job
            for card in cards[: min(10, scraper_input.results_wanted)]
            if (job := adapter._process_job(card))
        ]



class LicensedBoard(PublicBoard):
    """Use only source-specific upstream parsing on fixed provider interfaces.

    Never invoke upstream scrape(), sessions, impersonation, proxy rotation,
    cookies, generated tokens or retry paths. One search page per work unit,
    at most ten cards and three sequential details from fixed provider hosts.
    """
    card_limit = 10
    detail_limit = 3

    def collect(self, rows, parser, *, more=False):
        cap = min(self.card_limit, self.config.limit)
        self.limited = more or len(rows) > cap
        results = []
        malformed = 0
        for index, row in enumerate(rows[:cap]):
            try:
                job = parser(row, index)
            except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
                malformed += 1
                continue
            if job is not None:
                results.append(job)
        if malformed:
            self.limited = True
            if not results:
                raise SourceError("No recognizable licensed listing records; provider structure may have changed")
        return results

    def detail(self, url):
        # The caller must construct or validate an exact provider-owned URL.
        time.sleep(1)
        try:
            return self.read(url, html=True)
        except SourceError as exc:
            if exc.status == 404:
                return None
            raise  # Permission errors and rate limits stop the entire source.


def published_date(value):
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


class LicensedMoroccoBoard(LicensedBoard):
    """Known first-party index pages and structured listing details only.

    The permission gate is checked by fetch_page before any HTTP request.
    A provider returning no recognizable JobPosting is a connection/format
    failure rather than successful zero coverage.
    """
    INDEXES = {
        "emploi_ma": ("https://www.emploi.ma/recherche-jobs-maroc/", r"/offre-emploi-maroc/[^/]+-([0-9]{4,18})"),
        "stagiaires_ma": ("https://www.stagiaires.ma/", r"/stage-emploi-maroc/([0-9]{1,18})(?:-[^/]+)?"),
        "rekrute_ma": ("https://www.rekrute.com/emploi-stagiaires", r"/offre-emploi-[^/]+-([0-9]{4,18})\.html"),
    }

    def __init__(self, client, config, source):
        super().__init__(client, config)
        self.source = source

    @staticmethod
    def postings(value):
        if isinstance(value, list):
            for member in value:
                yield from LicensedMoroccoBoard.postings(member)
        elif isinstance(value, dict):
            kind = value.get("@type")
            if kind == "JobPosting" or isinstance(kind, list) and "JobPosting" in kind:
                yield value
            if "@graph" in value:
                yield from LicensedMoroccoBoard.postings(value["@graph"])

    def parse_posting(self, document, url, key):
        soup = BeautifulSoup(document, "html.parser")
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                rows = list(self.postings(json.loads(script.string or script.get_text())))
            except (ValueError, TypeError, RecursionError):
                continue
            for row in rows:
                title = row.get("title")
                company = (row.get("hiringOrganization") or {}).get("name") if isinstance(row.get("hiringOrganization"), dict) else None
                desc = row.get("description")
                if not isinstance(title, str) or not isinstance(company, str) or not isinstance(desc, str):
                    continue
                expires = published_date(row.get("validThrough"))
                if expires and expires < datetime.now(UTC).date():
                    return None
                raw_places = row.get("jobLocation") or []
                places = raw_places if isinstance(raw_places, list) else [raw_places]
                details = []
                for place in places:
                    address = place.get("address", {}) if isinstance(place, dict) else {}
                    if not isinstance(address, dict):
                        continue
                    region = address.get("addressCountry")
                    if isinstance(region, dict):
                        region = region.get("name")
                    if isinstance(region, str) and fold(region) in {"ma", "maroc", "morocco"}:
                        region = "Morocco"
                    parts = [address.get("addressLocality"), region]
                    details.append(", ".join(p for p in parts if isinstance(p, str) and p))
                location = next((x for x in details if x), "")
                if self.source == "wellfound_direct" and row.get("jobLocationType") == "TELECOMMUTE":
                    areas = row.get("applicantLocationRequirements") or []
                    if not isinstance(areas, list):
                        areas = [areas]
                    countries = [v.get("name") for v in areas if isinstance(v, dict) and isinstance(v.get("name"), str)]
                    if countries:
                        # These are explicitly named by the provider; do not
                        # equate a generic remote listing with worldwide access.
                        desc += "\nApplicant location requirements: " + ", ".join(countries)
                        location = "Remote, " + ", ".join(countries)
                    elif not location:
                        location = "Remote"
                employment = row.get("employmentType")
                if isinstance(employment, list):
                    employment = " ".join(x for x in employment if isinstance(x, str))
                if isinstance(employment, str):
                    employment = employment.replace("_", " ").replace("INTERN", "Internship").replace("FULL TIME", "Full time")
                else:
                    employment = ""
                return JobPost(id=key, title=title[:300], company=company[:200], job_url=url,
                               description=desc[:100000], location=Location(city=location),
                               date_posted=published_date(row.get("datePosted")),
                               listing_type=employment, is_remote=row.get("jobLocationType") == "TELECOMMUTE")
        raise SourceError("Listing lacks a recognizable JobPosting format; no incomplete record accepted.")

    def scrape(self, scraper_input):
        base, pattern = self.INDEXES[self.source]
        query = base + quote(self.config.keyword, safe="") if self.source == "emploi_ma" else base
        soup = BeautifulSoup(self.read(query, html=True), "html.parser")
        host = urlsplit(base).hostname
        links = {}
        for a in soup.select("a[href]"):
            raw = urljoin(base, a.get("href"))
            part = urlsplit(raw)
            if part.scheme != "https" or part.hostname != host or part.username or part.password or part.port not in (None, 443):
                continue
            match = re.fullmatch(pattern, part.path.rstrip("/"))
            if match:
                links.setdefault(match[1], urlunsplit(("https", host, part.path.rstrip("/"), "", "")))
        if not links:
            raise SourceError("No recognizable public listing index; access or format may have changed.")
        tokens = {t for t in fold(self.config.keyword).split() if t not in {"stage", "pfe", "internship", "intern", "de", "en"}}
        candidates = sorted(links.items(), key=lambda item: -sum(t in fold(item[1]) for t in tokens))
        cap = min(6, self.config.limit)
        self.limited = len(candidates) > cap
        results = []
        for key, url in candidates[:cap]:
            document = self.detail(url)
            if document is None:
                self.unavailable_details += 1
                continue
            try:
                job = self.parse_posting(document, url, key)
            except SourceError:
                self.unavailable_details += 1
                continue
            if job is not None:
                results.append(job)
        if not results and self.unavailable_details:
            raise SourceError("No recognized structured listing details; source needs adapter verification.")
        return results


class LicensedPublicJobs(LicensedMoroccoBoard):
    """Public role/search indexes and schema.org details only. No hidden APIs,
    browser impersonation, proxies, access retries, or credentials in requests.
    Provider permissions are enforced by fetch_page before any transport.
    """

    def scrape(self, scraper_input):
        if self.source == "wellfound_direct":
            base = "https://wellfound.com"
            # Role page known to publish a software engineering index. Apply
            # the existing exact role, location and eligibility filters to
            # the retrieved records rather than inventing narrow route slugs.
            from app.discovery.rules import location_matches
            remote = location_matches("Worldwide remote", self.config.location)
            url = base + ("/role/r/software-engineer" if remote else "/role/l/software-engineer/morocco")
            params = None
        else:
            base = "https://ma.indeed.com"
            url = base + "/jobs"
            params = {"q": self.config.keyword, "l": "Maroc", "sort": "date"}
        soup = BeautifulSoup(self.read(url, params, html=True), "html.parser")
        host = urlsplit(base).hostname
        links = {}
        for anchor in soup.select("a[href]"):
            try:
                part = urlsplit(urljoin(base, anchor.get("href")))
                if (part.scheme != "https" or part.hostname != host or part.username or part.password
                    or part.port not in (None, 443)):
                    continue
            except (TypeError, ValueError):
                continue
            if self.source == "wellfound_direct":
                match = re.fullmatch(r"/jobs/([0-9]{1,18})(?:-[^/]+)?", part.path.rstrip("/"))
                if not match:
                    continue
                key = match[1]
                link = base + part.path.rstrip("/")
            else:
                if part.path != "/viewjob":
                    continue
                ids = parse_qs(part.query).get("jk", [])
                if len(ids) != 1 or not re.fullmatch(r"[a-fA-F0-9]{8,32}", ids[0]):
                    continue
                key = ids[0]
                link = base + "/viewjob?" + urlencode({"jk": key})
            links.setdefault(key, (link, anchor.get_text(" ", strip=True)))
        if not links:
            raise SourceError("No recognizable public listing index; access or format may have changed.", cooldown=3600)
        tokens = {t for t in fold(self.config.keyword).split() if t not in {"stage", "pfe", "intern", "de", "en"}}
        candidates = sorted(links.items(), key=lambda item: -sum(t in fold(" ".join(item[1])) for t in tokens))
        cap = min(6, self.config.limit)
        self.limited = len(candidates) > cap
        results = []
        for key, (link, _) in candidates[:cap]:
            document = self.detail(link)
            if document is None:
                self.unavailable_details += 1
                continue
            try:
                job = self.parse_posting(document, link, key)
            except SourceError:
                self.unavailable_details += 1
                continue
            if job is not None:
                results.append(job)
        if not results and self.unavailable_details:
            raise SourceError("No recognized structured listing details; access or format may have changed.", cooldown=3600)
        return results


class LicensedLinkedIn(LicensedBoard):
    def scrape(self, scraper_input):
        from jobspy.linkedin import LinkedIn
        from jobspy.linkedin.util import criteria
        from jobspy.linkedin.constant import empty_page
        from jobspy.util import get_enum_from_job_type

        adapter = LinkedIn()
        location = "Worldwide" if fold(self.config.location) in WORLDWIDE | REMOTE else self.config.location
        adapter.scraper_input = scraper_input.model_copy(update={"location": location, "fetch_description": False})
        page = self.read(adapter.base_url + "/jobs-guest/jobs/api/seeMoreJobPostings/search",
                         adapter._search_params() | {"start": 0}, html=True)
        soup = BeautifulSoup(page, "html.parser")
        cards = soup.find_all(class_="base-search-card")
        if not cards and page.decode("utf-8", errors="replace").strip() != empty_page.strip():
            raise SourceError("No recognizable LinkedIn listings page; access or structure may have changed")
        seen = set()

        def parse(card, index):
            key = str(card.get("data-entity-urn", "")).split(":")[-1]
            if not key.isdecimal():
                raise ValueError("Invalid listing ID")
            if key in seen:
                return None
            seen.add(key)
            job = adapter._process_job(card, key)
            # Avoid the upstream location parser's US-state inference on two
            # letter country suffixes such as MA. Keep the provider's text.
            raw_location = card.find("span", class_="job-search-card__location").get_text(strip=True)
            if any(fold(raw_location.split(",")[0]) in cities for cities in CITIES.values()) or any(
                    fold(raw_location.split(",")[-1]) in aliases - {"ma", "fr"} for aliases in COUNTRIES.values()):
                job = job.model_copy(update={"location": Location(city=raw_location)})
            elif job.location and job.location.country == Country.USA and fold(job.location.state or "") == "ma":
                job = job.model_copy(update={"location": Location(city=job.location.city, state="Massachusetts", country=Country.USA)})
            if index < self.detail_limit:
                detail = self.detail(adapter.base_url + "/jobs/view/" + key)
                if detail is not None:
                    body = BeautifulSoup(detail, "html.parser")
                    block = body.find("div", class_="show-more-less-html__markup")
                    employment = criteria(body, "Employment type")
                    kind = get_enum_from_job_type(re.sub(r"[ -]", "", employment.lower())) if employment else None
                    if block is None and not employment:
                        raise SourceError("No recognizable LinkedIn listing detail; access or structure may have changed")
                    job = job.model_copy(update={
                        "description": str(block)[:30000] if block else None,
                        "job_type": [kind] if kind else None,
                        "job_level": criteria(body, "Seniority level"),
                    })
            return job

        return self.collect(cards, parse, more=len(cards) >= 10)


class LicensedBayt(LicensedBoard):
    def scrape(self, scraper_input):
        from jobspy.bayt import Bayt
        from jobspy.bayt.constant import job_type_labels, jobs_per_page

        adapter = Bayt()
        place = self.config.location
        if fold(place) in WORLDWIDE | REMOTE:
            place = ""
        elif fold(place) in COUNTRIES["Morocco"]:
            place = "Morocco"
        elif fold(place) in CITIES["Morocco"]:
            place += ", Morocco"
        elif fold(place) in CITIES["France"]:
            place += ", France"
        adapter.scraper_input = scraper_input.model_copy(update={"location": place, "fetch_description": False,
                                                                  "is_remote": False})
        adapter.country, adapter.city = adapter._location(place)
        adapter.hybrid_ids = None
        page = self.read(adapter._search_url(1, False), html=True)
        soup = BeautifulSoup(page, "html.parser")
        cards = soup.select("li[data-js-job]")
        if not cards:
            # Do not mistake a block, challenge or unknown page for 0 jobs.
            title = fold(soup.title.get_text() if soup.title else "")
            if not ("bayt" in title and "no jobs found" in fold(soup.get_text(" ", strip=True))):
                raise SourceError("No recognizable Bayt listings page; access or structure may have changed")
        seen = set()

        def parse(card, index):
            key = str(card.get("data-job-id", ""))
            if not key.isdecimal():
                raise ValueError("Invalid listing ID")
            if key in seen:
                return None
            seen.add(key)
            job = adapter._process_job(card)
            if job is None:
                return None
            # Card timestamp is an active/modification date, not established publication.
            job = job.model_copy(update={"date_posted": None})
            parts = urlsplit(job.job_url)
            if (parts.scheme != "https" or parts.hostname != "www.bayt.com"
                    or parts.username is not None or parts.password is not None
                    or parts.port not in (None, 443) or not parts.path.startswith("/en/")
                    or "/jobs/" not in parts.path or not re.search(rf"(?:-|/){re.escape(key)}/?$", parts.path)):
                raise ValueError("Unexpected listing URL")
            if index < self.detail_limit:
                detail = self.detail("https://www.bayt.com" + parts.path)
                if detail is not None:
                    body = BeautifulSoup(detail, "html.parser")
                    posting = None
                    for script in body.select('script[type="application/ld+json"]'):
                        try:
                            value = json.loads(script.string or "")
                        except ValueError:
                            continue
                        if isinstance(value, dict) and value.get("@type") == "JobPosting":
                            posting = value
                            break
                    if posting is None:
                        raise SourceError("No recognizable Bayt listing detail; access or structure may have changed")
                    type_tag = body.select_one('[data-automation-id="id_type_level_experience"]')
                    label = type_tag.get_text().split("·")[0].strip() if type_tag else ""
                    kind = job_type_labels.get(label)
                    # Do not infer full-time from schema employmentType or worldwide
                    # eligibility from TELECOMMUTE (can describe hybrid work).
                    desc = posting.get("description")
                    job = job.model_copy(update={"description": desc[:30000] if isinstance(desc, str) else None,
                                                 "date_posted": published_date(posting.get("datePosted")),
                                                 "job_type": [kind] if kind else None})
            return job

        return self.collect(cards, parse, more=len(cards) >= jobs_per_page)


class LicensedZipRecruiter(LicensedBoard):
    def scrape(self, scraper_input):
        from jobspy.ziprecruiter import ZipRecruiter
        from jobspy.ziprecruiter.model import JobSearch
        from jobspy.ziprecruiter.util import page_values

        adapter = ZipRecruiter()
        adapter.scraper_input = scraper_input.model_copy(update={"fetch_description": False})
        page = self.read(adapter.base_url + "/jobs-search", adapter._search_params(), html=True)
        search = JobSearch.model_validate(page_values(page.decode("utf-8"), "jobKeysMap", "jobCards", "jobCount"))
        # The upstream parser assumes missing country = USA. Require explicit
        # market metadata and preserve the original provider location.
        rows = [row for row in search.jobs if isinstance(row.get("location"), dict)
                and row["location"].get("countryCode") in {"US", "CA"}]
        if search.jobs and not rows:
            raise SourceError("ZipRecruiter results did not identify a supported market")
        return self.collect(rows, lambda row, _: adapter._process_job(row),
                            more=search.jobCount > len(rows))


class LicensedBDJobs(LicensedBoard):
    def scrape(self, scraper_input):
        from jobspy.bdjobs import BDJobs
        from jobspy.bdjobs.model import JobSearch

        adapter = BDJobs()
        # BDJobs only understands a known city or the Bangladesh market.
        adapter.scraper_input = scraper_input.model_copy(update={"fetch_description": False})
        response = self.read(adapter.search_url, adapter._search_params() | {"pg": 1})
        search = JobSearch.model_validate(response)
        rows = [*(search.premiumData or []), *search.data]
        unique = list({str(row.get("Jobid")): row for row in rows}.values())
        return self.collect(unique, lambda row, _: adapter._process_job(row), more=search.totalpages > 1)


class LicensedSEEK(LicensedBoard):
    def scrape(self, scraper_input):
        from jobspy.seek import Seek
        from jobspy.seek.constant import markets
        from jobspy.seek.model import JobSearch

        adapter = Seek()
        market = explicit_country(self.config.location, SEEK_MARKETS)
        if not market:
            raise SourceError("SEEK requires an explicit supported regional market")
        adapter.country = Country(market)
        adapter.market = markets[adapter.country]
        adapter.scraper_input = scraper_input.model_copy(update={"country_indeed": adapter.country,
                                                                  "fetch_description": False})
        result = JobSearch.model_validate(self.read(adapter.search_url, adapter._search_params() | {"page": 1}))
        return self.collect(result.data, lambda row, _: adapter._process_job(row),
                            more=result.totalCount > len(result.data))


def fetch_page(source, cfg, client):
    if source not in allowed():
        raise SourceError("Automated source is not authorized; use native alerts or manual import")
    if problem := location_problem(source, cfg.location):
        raise SourceError(problem)
    if source in SMART_TENANTS:
        board = SmartRecruiters(client, cfg, SMART_TENANTS[source])
    elif source in LEVER_BOARDS:
        board = Lever(client, cfg, source)
    elif source in {"wellfound_direct", "indeed_direct"}:
        board = LicensedPublicJobs(client, cfg, source)
    elif source in LicensedMoroccoBoard.INDEXES:
        board = LicensedMoroccoBoard(client, cfg, source)
    else:
        board = {
            "nuitee": Nuitee,
            "screeningpass": Screeningpass,
            "arbeitnow": Arbeitnow,
            "jobicy": Jobicy,
            "remotive": Remotive,
            "hellowork": LicensedHelloWork,
            "linkedin": LicensedLinkedIn,
            "bayt": LicensedBayt,
            "zip_recruiter": LicensedZipRecruiter,
            "bdjobs": LicensedBDJobs,
            "seek": LicensedSEEK,
        }[source](client, cfg)
    inputs = ScraperInput(
        search_term=cfg.keyword,
        location=cfg.location,
        results_wanted=cfg.limit,
        hours_old=cfg.days * 24 or None,
        job_type="fulltime" if cfg.kind in {"junior_fulltime", "fulltime"} else "internship" if cfg.kind != "apprenticeship" else None,
    )
    result = []
    for job in board.scrape(inputs):
        row = job.model_dump(mode="json")
        row["job_type"] = " ".join(filter(None, [row["job_type"], row["listing_type"]]))
        if isinstance(job, SmartPosting):
            row["plain"] = row.pop("plain_description")
        else:
            row["plain"] = BeautifulSoup(row["description"] or "", "html.parser").get_text("\n", strip=True)
        if source in JOBSPY:
            row["licensed_jobspy"] = True
            row["description_complete"] = bool(job.description)
        if isinstance(job, DatedInternship):
            low, high = job.min_months, job.max_months
            row.update(min_months=low or high or 0, max_months=high or low or -1)
        result.append(row)
    response = {"rows": result}
    if source in SOURCE_COOLDOWNS:
        response["cooldown"] = SOURCE_COOLDOWNS[source]
    if isinstance(board, Jobicy):
        response["provider_statuses"] = board.statuses
    if board.next_offset is not None:
        response["next_offset"] = board.next_offset
    if board.unavailable_details:
        response["unavailable_details"] = board.unavailable_details
    if board.limited:
        response["limited"] = True
    return response


def fetch(source, cfg, client):
    return fetch_page(source, cfg, client)["rows"]


def main():
    try:
        request = json.load(sys.stdin)
        with httpx.Client(
            timeout=10,
            trust_env=False,
            headers={"User-Agent": "JobAgent/0.3 personal internship discovery"},
        ) as client:
            config = Config(**request["config"])
            config._page_offset = request.get("offset", 0)
            config._status_ids = [str(value) for value in request.get("status_ids", [])[:100]
                                  if str(value).isdigit()]
            response = fetch_page(request["source"], config, client)
    except SourceError as exc:
        response = {
            "error": str(exc),
            "cooldown": exc.cooldown,
            "rate_limited": exc.rate_limited,
        }
    except httpx.TimeoutException:
        response = {"error": "Source request timed out", "cooldown": 60}
    except (httpx.HTTPError, KeyError, ValueError, TypeError, OverflowError):
        response = {
            "error": "Source unavailable or returned an unexpected listing format",
            "cooldown": 60,
        }
    json.dump(response, sys.stdout)


if __name__ == "__main__":
    main()
