import hashlib
import os
import re
import unicodedata
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, PrivateAttr, field_validator
from app.profile.store import verified_entries
from app.discovery.jobspy_catalog import CONTROLLED_SOURCES, licensed

KEYWORDS = [
    "Stage PFE",
    "Stage informatique",
    "Stage développement logiciel",
    "Stage développeur backend",
    "Stage développeur full stack",
    "Software Engineer Intern",
    "Backend Developer Intern",
    "Full Stack Developer Intern",
    "DevOps Intern",
    "Software Development Internship",
    "Stage développement frontend",
    "Frontend Development Internship",
    "Stage programmation système C++",
    "Systems Programming Internship",
    "Stage DevOps Cloud",
    "Cloud Engineering Internship",
    "Stage bases de données",
    "Database Development Internship",
    "Stage développement applications IA",
    "AI Application Development Internship",
    "Stage logiciel embarqué",
    "Embedded Software Internship",
    "Stage agents IA et automatisation",
    "AI Agents and Automation Internship",
    "Infrastructure Engineering Internship",
    "Stage PFE informatique",
    "Stage systèmes embarqués",
    "Stage intelligence artificielle",
    "Stage automatisation informatique",
]
SMART_TENANTS = {
    "inetum": "Inetum2", "alten": "ALTEN", "devoteam": "Devoteam", "sqli": "SQLI1",
    "coface": "Coface", "scalian": "Scalian", "trigo": "trigo", "talan": "Talan",
    "digitalvirgo": "DigitalVirgo", "wavestone": "Wavestone1", "forvismazars": "MAZARS",
}
LEVER_BOARDS = {"scaleway": ("Scaleway", None), "theodo": ("Theodo", "Casablanca")}
FIXED_FEEDS = {"nuitee", "arbeitnow", "jobicy", "remotive", "native_alerts", *LEVER_BOARDS}
# Provider minimum intervals, reserved before dispatch and persisted across restarts.
SOURCE_COOLDOWNS = {"jobicy": 3600, "remotive": 6 * 3600}

SOURCES = {
    "inetum": "Inetum · SmartRecruiters",
    "alten": "ALTEN · SmartRecruiters",
    "nuitee": "Nuitée · Greenhouse",
    "scaleway": "Scaleway · Lever",
    "devoteam": "Devoteam · SmartRecruiters",
    "sqli": "SQLI · SmartRecruiters",
    "coface": "Coface · SmartRecruiters",
    "scalian": "Scalian · SmartRecruiters",
    "trigo": "TRIGO · SmartRecruiters",
    "talan": "Talan · SmartRecruiters",
    "digitalvirgo": "Digital Virgo · SmartRecruiters",
    "wavestone": "Wavestone · SmartRecruiters",
    "theodo": "Theodo Maroc · Lever",
    "screeningpass": "Screeningpass · France",
    "arbeitnow": "Arbeitnow · Europe",
    "jobicy": "Jobicy · Worldwide remote",
    "remotive": "Remotive · Remote software jobs (24h delayed)",
    "forvismazars": "Forvis Mazars · SmartRecruiters",
    "jooble": "Jooble Morocco · official REST API",
    "tavily": "Tavily · Web search",
    "native_alerts": "Native job alerts · local Gmail inbox",
    **{source: entry["label"] for source, entry in CONTROLLED_SOURCES.items()},
}


def allowed():
    return [
        s
        for s in SOURCES
        if s not in CONTROLLED_SOURCES or licensed(s)
    ]


def default_age():
    try:
        return max(0, min(365, int(os.getenv("JOBAGENT_DISCOVERY_DAYS", "30"))))
    except ValueError:
        return 30


Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)]


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keyword: Short = "Stage PFE"
    location: Short = "France"
    keywords: list[Short] | None = Field(None, min_length=1, max_length=10)
    locations: list[Short] | None = Field(None, min_length=1, max_length=8)
    kind: Literal["internship", "pfe", "apprenticeship", "junior_fulltime", "fulltime"] = "internship"
    days: int = Field(default_factory=default_age, ge=0, le=365)
    months: int = Field(0, ge=0, le=36)
    minimum_months: int = Field(0, ge=0, le=36)
    allow_unknown_duration: bool = False
    allow_unknown_remote: bool = False
    skill: Short = ""
    limit: int = Field(20, ge=1, le=100)
    _page_offset: int = PrivateAttr(default=0)
    _index_group: str | None = PrivateAttr(default=None)
    _workspace: str | None = PrivateAttr(default=None)
    _status_ids: list[str] = PrivateAttr(default_factory=list)
    sources: list[str] = Field(
        default_factory=lambda: ["devoteam"], min_length=1, max_length=len(SOURCES)
    )

    @field_validator("keywords", "locations")
    @classmethod
    def distinct(cls, values):
        if values is None:
            return None
        result = {}
        for value in values:
            if not value:
                raise ValueError("Search values must contain text")
            result.setdefault(fold(value), value)
        return list(result.values())

    def combinations(self):
        places = self.locations or [self.location]
        terms = self.keywords or [self.keyword]
        # One national Jooble query covers the explicitly selected Moroccan cities.
        national = next((place for place in places if fold(place) in COUNTRIES["Morocco"]), None)
        return [
            (source, keyword, place)
            for keyword in terms
            for place in places
            for source in self.sources
            if source != "jooble" or (place == national if national else location_matches("Morocco", place))
        ]

    @field_validator("sources")
    @classmethod
    def permitted(cls, v):
        if len(set(v)) != len(v) or not set(v) <= set(SOURCES):
            raise ValueError("Select distinct known sources")
        return v


def fold(value):
    return " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFKD", str(value or "").casefold())
            if not unicodedata.combining(c)
        ).split()
    )


def preferences(db):
    records = verified_entries(db)

    def values(keys):
        return list(
            dict.fromkeys(
                r.value for r in records if r.section in keys and len(r.value) <= 150
            )
        )

    skills = values({"skill", "programming", "framework"})
    locations = destination_list(r.value for r in records if r.section == "destination")
    prefs = fold(" ".join(values({"preference"})))
    keyword = next((k for k in KEYWORDS if fold(k) in prefs), None)
    if not keyword:
        keyword = next(
            (
                k
                for tag, k in [
                    ("pfe", KEYWORDS[0]),
                    ("backend", KEYWORDS[3]),
                    ("full stack", KEYWORDS[4]),
                    ("devops", KEYWORDS[8]),
                ]
                if tag in prefs
            ),
            KEYWORDS[0],
        )
    durations = " ".join(values({"duration"}))
    match = re.fullmatch(r"\s*(\d{1,2})\s*(?:mois|months?)\s*", durations, re.I)
    # Only generate role/technology search terms, never send a profile paragraph.
    evidence = fold(" ".join(skills) + " " + prefs)
    roles = [
        (
            "backend|fastapi|django|spring",
            "Stage développeur backend",
            "Backend Developer Intern",
        ),
        (
            "react|vue|angular|full.stack",
            "Stage développeur full stack",
            "Full Stack Developer Intern",
        ),
        ("devops|kubernetes|terraform", "Stage DevOps", "DevOps Intern"),
        ("data science|machine learning", "Stage data science", "Data Science Intern"),
    ]
    pair = next(
        ((fr, en) for pattern, fr, en in roles if re.search(pattern, evidence)),
        ("Stage développement logiciel", "Software Engineer Intern"),
    )
    terms = list(dict.fromkeys([keyword, *pair, "Stage PFE informatique", "Software Engineering Internship"]))
    places = locations or ["Morocco", "Worldwide remote"]
    places = sorted(places, key=lambda place: next((i for i, region in enumerate(("Morocco", "France", "Remote"))
                                                  if location_matches(region, place)), 3))
    config = Config(
        keywords=terms,
        locations=places[:8],
        sources=["tavily", "jooble", "jobicy", "remotive", "inetum", "alten", "devoteam", "nuitee", "sqli", "theodo"],
        keyword=keyword,
        location=places[0],
        months=min(36, int(match[1])) if match else 0,
    )
    return (
        config,
        skills,
        places,
    )


def safe_url(value):
    if not isinstance(value, str):
        return None
    try:
        u = urlsplit(value)
        if (
            u.scheme not in {"https", "http"}
            or not u.hostname
            or u.username is not None
            or u.password is not None
            or any(
                ord(c) < 32 or ord(c) == 127 or c.isspace() or c == "\\" for c in value
            )
        ):
            return None
        _ = u.port
        return value
    except ValueError:
        return None


def word(term, text):
    return re.search(r"(?<!\w)" + re.escape(fold(term)) + r"(?!\w)", text) is not None


COUNTRIES = {
    "Morocco": {"maroc", "morocco", "ma"},
    "France": {"france", "fr"},
}
CITIES = {
    "Morocco": "casablanca rabat marrakech tanger tangier agadir fes oujda meknes kenitra tetouan sale mohammedia bouskoura safi settat el-jadida nador berrechid temara beni-mellal".split(),
    "France": "paris lyon lille bordeaux toulouse nantes marseille rennes grenoble montpellier nice strasbourg".split(),
}
REMOTE = {"remote", "teletravail", "a distance", "full remote", "100% remote"}
WORLDWIDE = {"worldwide", "everywhere", "anywhere", "worldwide remote", "remote worldwide", "global remote", "work from anywhere"}


def destination_list(values):
    places = {}
    for value in values:
        groups = re.split(r"[;/|\n]+|\s+(?:et|and|ou|or)\s+", value, flags=re.I)
        for item in (part for group in groups for part in split_location_group(group)):
            item = item.strip(" -•")
            key = fold(item)
            if not key or len(item) > 150:
                continue
            country = next((name for name, aliases in COUNTRIES.items() if key in aliases), None)
            label = country or ("Remote" if key in REMOTE else item)
            places.setdefault(fold(label), label)
    return list(places.values())


def split_location_group(group):
    parts = [part.strip() for part in group.split(",")]
    if len(parts) == 2 and any(
        fold(parts[0]) in cities and fold(parts[1]) in COUNTRIES[country]
        for country, cities in CITIES.items()
    ):
        return [parts[0]]
    return parts


def location_matches(preference, location, remote=False):
    place, actual = fold(preference), fold(location)
    if place in WORLDWIDE:
        return actual in WORLDWIDE
    if place in REMOTE:
        return remote or actual in WORLDWIDE or actual in REMOTE or any(word(label, actual) for label in ("full remote", "fully remote", "100% remote"))
    parts = set(re.split(r"[,()/]", actual))
    for country, aliases in COUNTRIES.items():
        if place in aliases:
            countries = {part.strip() for part in parts}
            if countries & aliases:
                return True
            if countries & set.union(*(v for k, v in COUNTRIES.items() if k != country)):
                return False
            return any(word(city, actual) for city in CITIES[country])
    return bool(place and word(place, actual))


SOFTWARE = re.compile(
    r"\b(?:software|logiciels?|backend|back.end|frontend|front.end|full.stack|devops|"
    r"developpeu(?:r|se)s?|developpement (?:web|informatique|logiciel|d.applications?)|"
    r"web (?:developer|development|engineering)|programming|programmation|genie logiciel|"
    r"data engineer|machine learning|"
    r"intelligence artificielle|(?:ai|ia) (?:application|engineer(?:ing)?|developer)|cloud (?:engineer|engineering)|"
    r"bases? de donnees|databases?|database development|ingenierie informatique|informatique|"
    r"embedded(?: software| systems?)?|logiciel embarque|systemes embarques?|(?:ai|ia) agents?|agents? (?:ia|intelligents?)|infrastructure engineering)\b"
    r"|(?<![\w+])c\+\+(?![\w+])"
)
NON_SOFTWARE = re.compile(
    r"\b(?:comptab\w*|accounting|accountant|paie|payroll|audit\w* financier\w*|"
    r"controle (?:de gestion|interne)|internal control|risk management|finance|fiscal\w*|tax(?:ation)?|"
    r"ressources humaines|human resources|rh|recrutement|talent acquisition|charge\w? de formation|"
    r"agent de caserne|business development|marketing|communication|juridique|legal|droit|"
    r"administrati(?:f|ve|ves|fs|on)|administrative management|sales|commercial\w*|customer care|pmo|"
    r"achats?|procurement|supply chain|logistique|logistics|genie (?:industriel|des procedes|mecanique)|"
    r"industrial engineering|mechanical engineering|automotive engineering)\b"
)
# These titles describe a technical setting without establishing software work.
RELATED = re.compile(r"\b(?:audit (?:it|si)|conseil technologique|sap|it infrastructure|infrastructure it|"
                     r"transformation digitale|telecom\w*|cio advisory data|data analyst|"
                     r"automation|automatisation|cloud|quality assurance|assurance qualite|cybersecurite|cybersecurity|data science|servicenow|informatique industrielle)\b")
SOFTWARE_EXTRA = re.compile(
    r"\b(?:software (?:testing|quality|verification|validation)|test(?:s|eur|euse)? (?:de )?logiciel\w*|"
    r"qa (?:automation|engineer)|data engineering|systemes d.information developpement|"
    r"developpement (?:et )?applicatif|administration (?:de|des) bases? de donnees|"
    r"ingenieur(?:e)? (?:logiciel|devops)|automatisation informatique|"
    r"(?:ai|ia) (?:agents?|engineer(?:ing)?|developer|quality)|(?:reseaux|telecoms?) (?:software|informatique))\b"
)
DUTIES = re.compile(
    r"\b(?:develop(?:per|ing|pement)?|implement(?:er|ing)?|concevoir|programmer|build|design|"
    r"maintain|ecrire|creer|coder|write|integrat\w*|deploy\w*|deployer|verif\w*|tester|validate)\b"
    r".{0,95}\b(?:apis?|applications? (?:web|logicielles?|internes?)|logiciels?|software|"
    r"fonctionnalite[s]?|web|code|pipelines?|firmware|microservices?|scripts?|fpga|rtl|vhdl|"
    r"bases? de donnees|sql|tests? (?:automatises?|unitaires?)|automated tests?)\b"
)
# Provider snippets may mention what the employer does rather than what the intern will do.
COMPANY_CLAIM = re.compile(r"\b(?:we (?:design|develop|build)|nous (?:concevons|developpons)|"
                           r"(?:leader|specialis\w*) (?:dans|in)|partner ecosystem)\b")
INTERN = re.compile(r"\b(?:stages?|stagiaires?|interns?|internship|praktikum|pfe|final.year internship)\b")
APPRENTICE = re.compile(r"\b(?:apprenti\w*|apprentice\w*|alternance)\b")
PFE = re.compile(r"\bpfe\b|fin d.etudes|final.year internship")
JUNIOR = re.compile(r"\b(?:junior|entry.level|graduate|new grad|debutant|early.career)\b")
FULL_TIME = re.compile(r"\b(?:full[ -]?time|permanent|cdi|temps (?:plein|complet))\b")
SENIOR = re.compile(r"\b(?:senior|staff|principal|lead|manager)\b")
OTHER_CONTRACT = re.compile(r"\b(?:junior|senior|permanent|cdi|cdd|full.time|temps (?:plein|complet))\b")


TRANSITION = re.compile(r"\b(?:audit (?:it|si|informatique)|it audit|cybersecurity audit|"
                        r"sap (?:functional|fonctionnel)|(?:functional|fonctionnel)\w* .*sap|"
                        r"cio advisory|gouvernance it|it governance|erp consulting)\b")
TITLE_METADATA = re.compile(r"\s*[·|]\s*")
UNKNOWN_EMPLOYER = re.compile(r"(?:unknown|inconnu[e]?|not specified|non renseigne|confidential|"
                              r"confidentiel|n/a|none|null|company|the company|us|nous|our company|entreprise|employer|employeur|-+)")
NAMED_EMPLOYER = re.compile(
    r"(?:^|[.!?]\s+|\n)(?:About|À propos de|A propos de)\s+"
    r"([\w][\w &.'’-]{1,75}?)(?=\s*[\n:]|\s+is\b|\s+est\b)", re.I
)


def normalized_employer(company, title, description):
    """Discard category/contract labels. Extract only explicitly attributed names."""
    raw = " ".join(company.split())[:200] if isinstance(company, str) else ""
    folded = fold(raw)
    if (raw and not UNKNOWN_EMPLOYER.fullmatch(folded) and fold(title) != folded
            and not INTERN.search(folded) and not TITLE_METADATA.search(raw)
            and folded not in {"software engineering", "information technology", "human resources", "engineering"}
            and not re.match(r"(?i)^(?:https?://|www\.)", raw)
            and any(c.isalpha() for c in raw)):
        return raw, "source_field"
    names = {match[1].strip() for match in NAMED_EMPLOYER.finditer(description[:30000])
             if not UNKNOWN_EMPLOYER.fullmatch(fold(match[1]))}
    if len(names) == 1:
        return names.pop(), "source_description"
    return "", None


def relevance_priority(title, description, *, junior_fulltime=False):
    """Rank direct software work, related work and adjacent career paths separately."""
    role = fold(title)
    if not junior_fulltime and OTHER_CONTRACT.search(role) and not (INTERN.search(role) or APPRENTICE.search(role) or PFE.search(role)):
        return -2
    off_topic = bool(NON_SOFTWARE.search(role))
    transition = bool(TRANSITION.search(role))
    role_for_technical = re.sub(r"\binformatique\b|\bdeveloppeu(?:r|se)s? commercial\w*\b", "", role)
    technical = bool(SOFTWARE.search(role_for_technical) or SOFTWARE_EXTRA.search(role_for_technical))
    excerpts = (fold(line) for line in re.split(r"[\n;]|(?<=[.!?])\s+", description[:30000]))
    duties = any(DUTIES.search(line) and not COMPANY_CLAIM.search(line) for line in excerpts)
    if duties or technical and not re.search(r"\bfacebook|marketing|commercial|sales\b", role):
        return 6 if PFE.search(role) else 4
    if off_topic:
        return -1
    if transition:
        return 1
    if RELATED.search(role) or re.search(r"\b(?:systemes embarques|embedded systems|informatique industrielle)\b", role):
        return 2
    return 0


def relevance_label(priority):
    return ("relevant" if priority >= 4 else "potential" if priority >= 2 else
            "transition" if priority == 1 else "uncertain" if priority == 0 else
            "not_internship" if priority == -2 else "irrelevant")


def freshness(published):
    if published is None:
        return "unknown"
    days = default_age()
    return "stale" if days and published < datetime.now(UTC).date() - timedelta(days=days) else "recent"


# Examine explicit applicant requirements, not arbitrary company addresses or
# country mentions. A restriction in the body overrides a broad source header.
REMOTE_RESTRICTION = re.compile(
    r"\b(?:must (?:be based|be located|reside|live|be resident|work remotely) (?:in|within|from)|"
    r"(?:only|exclusively) (?:open to |available to |accepting |hiring )?(?:candidates |applicants )?(?:in|from|within)|"
    r"(?:open to (?:candidates|applicants)|(?:candidates|applicants) (?:based|located)) (?:in|from|within)|"
    r"(?:remote|work from anywhere) (?:only )?(?:in|from|within)|"
    r"(?:hiring|hires remotely|eligible) (?:only )?(?:in|from|within)|"
    r"(?:location|eligible countries|hiring countries|remote location|remote)\s*:)\s*([^.!;\n]{2,100})"
)
UNRESTRICTED = re.compile(r"^(?:(?:the )?world(?:wide)?|everywhere|anywhere|all countries|any country|globally|any location|worldwide remote)\b")
RESTRICTED_WORLD = re.compile(r"\b(?:not (?:available |open )?worldwide|no international (?:applicants|candidates)|"
                              r"no applicants (?:outside|from outside)|country restrictions apply)\b")


def worldwide_eligibility(location, description, remote=False):
    actual = fold(location)
    lines = [fold(line) for line in re.split(r"[\n;]|(?<=[.!?])\s+", description[:30000])]
    unrestricted_evidence = False
    for line in lines:
        if RESTRICTED_WORLD.search(line):
            return "restricted"
        for match in REMOTE_RESTRICTION.finditer(line):
            region = match[1].strip()
            # A generic remote-work label provides no geographic region.
            # It is unknown, not a country restriction; only the explicit
            # worldwide opt-in may retain it as an eligibility review lead.
            if region in REMOTE or re.fullmatch(r"(?:fully remote|remote work|remote position|remote \(work from home\)|not specified|unknown|n/a)", region):
                continue
            if not UNRESTRICTED.match(region) or re.search(r"\b(?:except|excluding|only in|within|anywhere in)\b", region):
                return "restricted"
            unrestricted_evidence = True
    if actual in WORLDWIDE:
        return "confirmed"
    # A named/geographic source region is not a worldwide job. A generic
    # remote marker says nothing about eligible countries.
    if actual and actual not in REMOTE and not re.fullmatch(r"(?:fully remote|remote work|remote position|not specified|unknown|n/a)", actual):
        return "restricted"
    if unrestricted_evidence or any(re.search(r"\b(?:work from anywhere|worldwide remote|remote worldwide|remote anywhere|"
                     r"open to candidates worldwide|no (?:geographical|country|location) restrictions)\b", line)
           for line in lines):
        return "confirmed"
    if actual in REMOTE or remote or any(word("remote", line) for line in lines):
        return "unknown"
    return "restricted"


def duration_eligibility(corpus, minimum, low=None, high=None, exact=0):
    from app.matching.rules import DURATION
    periods = [(int(match[1]), int(match[2] or match[1]))
               for match in DURATION.finditer(corpus)
               if not re.match(r"\s*(?:of |d.)?experience\b", corpus[match.end():])]
    low = low if type(low) is int and low > 0 else None
    high = high if type(high) is int and high > 0 else None
    ranges = periods + ([(low or high, high or low)] if low or high else [])
    if any(end < minimum or exact and not start <= exact <= end for start, end in ranges):
        return "short" if minimum and any(end < minimum for _, end in ranges) else "incompatible"
    if not ranges:
        return "unknown"
    if any(start > end for start, end in ranges):
        return "conflict"
    if len(ranges) > 1 and max(start for start, _ in ranges) > min(end for _, end in ranges):
        return "conflict"
    return "confirmed"


def recheck_eligibility_review(job):
    """Only reviewed employer evidence can resolve a saved provisional lead."""
    review = job.eligibility_review
    if not review:
        return
    reasons = []
    if review.get("worldwide"):
        status = worldwide_eligibility(job.location, job.description)
        if status != "confirmed":
            reasons.append("remote_restricted" if status == "restricted" else "unknown_remote")
        elif fold(job.location) not in WORLDWIDE:
            job.location = "Worldwide remote"
    minimum, exact = review.get("minimum_months", 0), review.get("exact_months", 0)
    if minimum or exact:
        status = duration_eligibility(fold(job.title + " " + job.description), minimum, job.duration_months, job.duration_months, exact)
        if status != "confirmed":
            reasons.append("duration_conflict" if status == "conflict" else "unknown_duration" if status == "unknown" else "duration_incompatible")
    updated = {**review, "reasons": sorted(set(reasons))} if reasons else None
    comparable_review = {**review, "reasons": sorted(set(review.get("reasons", [])))}
    # Do not dirty an existing assessment on a no-op review (e.g. the
    # owner adds an employer URL but no new eligibility evidence).
    if updated != comparable_review:
        job.eligibility_review = updated
        if job.analysis_version or job.match_key or job.match_score is not None:
            job.analysis_stale_reason = "Eligibility evidence changed"
            job.match_key = job.match_score = None


def normalize(row, config, skills, *, rejections=None):
    def reject(reason):
        if rejections is not None:
            rejections[reason] = rejections.get(reason, 0) + 1
        return None

    title, company, location = [
        " ".join(str(row.get(k) or "").split())
        for k in ("title", "company", "location")
    ]
    url = safe_url(row.get("job_url_direct")) or safe_url(row.get("job_url"))
    if not location and row.get("is_remote"):
        location = "Remote"
    jooble = bool(row.get("jooble_url"))
    web = bool(row.get("web_search"))
    web_review = False
    if web and row.get("web_geo_conflict"):
        return reject("location")
    if not title or not url:
        return reject("missing_fields")
    desc = row.get("plain") or ""
    original_company = row.get("company")
    original_company = original_company[:200] if isinstance(original_company, str) else None
    company, company_source = normalized_employer(original_company, title, desc)
    corpus = fold(title + " " + desc)
    role = fold(title + " " + str(row.get("job_type") or "")).replace("_", " ")
    internship = bool(INTERN.search(role))
    pfe = bool(PFE.search(role) or (internship and PFE.search(corpus)))
    apprentice = bool(APPRENTICE.search(role))
    fulltime = bool(FULL_TIME.search(role) and not internship and not apprentice)
    junior = bool(fulltime and JUNIOR.search(role) and not SENIOR.search(role))
    employment_search = config.kind in {"junior_fulltime", "fulltime"}
    if not {"internship": internship or pfe, "pfe": pfe, "apprenticeship": apprentice,
            "junior_fulltime": junior, "fulltime": fulltime}[config.kind]:
        # A search snippet may omit employment type or seniority. Keep only
        # plausible unknowns as review leads, not verified contract matches.
        uncertain_contract = (web and (config.kind == "fulltime" or not SENIOR.search(role)) and not apprentice
                              and (not internship or config.kind == "pfe")
                              and not (FULL_TIME.search(role) and not employment_search))
        if not uncertain_contract:
            return reject("contract")
        web_review = True
    review = {"reasons": [], "worldwide": fold(config.location) in WORLDWIDE,
              "minimum_months": config.minimum_months if not employment_search else 0,
              "exact_months": config.months if not employment_search else 0}
    if fold(config.location) in WORLDWIDE:
        remote_status = worldwide_eligibility(location, desc, bool(row.get("is_remote")))
        if remote_status == "restricted":
            return reject("location")
        if remote_status == "unknown":
            if not config.allow_unknown_remote:
                return reject("unknown_remote")
            review["reasons"].append("unknown_remote")
        elif fold(location) not in WORLDWIDE:
            # Evidence in the body establishes scope; canonical location enables
            # the existing deterministic location filters without guessing a country.
            location = "Worldwide remote"
    elif config.location and not location_matches(config.location, location, bool(row.get("is_remote"))):
        return reject("location" if location else "unknown_location")
    try:
        posted = date.fromisoformat(str(row.get("date_posted"))[:10])
    except ValueError:
        posted = None
    if posted and posted > datetime.now(UTC).date():
        posted = None
    priority = relevance_priority(title, desc, junior_fulltime=employment_search)
    if priority < 0:
        return reject("contract" if priority == -2 else "irrelevant_role")
    if jooble and priority == 0 and config.days:
        return reject("insufficient_relevance")
    if config.days and (posted is None and not jooble and not web
                        or posted is not None and posted < datetime.now(UTC).date() - timedelta(days=config.days)):
        return reject("stale" if posted else "unknown_date")
    if web and not posted:
        web_review = True
    if config.minimum_months and not employment_search:
        status = duration_eligibility(corpus, config.minimum_months, row.get("min_months"), row.get("max_months"))
        if status in {"short", "incompatible"}:
            return reject("duration")
        if status != "confirmed":
            reason = "duration_conflict" if status == "conflict" else "unknown_duration"
            if not config.allow_unknown_duration:
                return reject(reason)
            review["reasons"].append(reason)
    if config.months and not employment_search:
        status = duration_eligibility(corpus, 0, row.get("min_months"), row.get("max_months"), exact=config.months)
        if status != "confirmed":
            reason = "duration_conflict" if status == "conflict" else "unknown_duration"
            if status not in {"unknown", "conflict"} or not config.allow_unknown_duration:
                return reject(reason if status in {"unknown", "conflict"} else "duration")
            if reason not in review["reasons"]:
                review["reasons"].append(reason)
    tokens = [
        t
        for t in re.findall(r"[\w+#]+", fold(config.keyword))
        if t not in {"stage", "stagiaire", "intern", "internship", "de", "en", "and", "et", "in", "pfe", "developer", "developpeur", "developpement", "engineer"}
    ]
    generic = set(tokens) <= {"pfe", "informatique", "software", "engineering"}
    if web and priority < 2:
        return reject("insufficient_relevance")
    if jooble and priority == 0 and (not tokens or generic) and not config.days:
        # Generic Jooble PFE results without software evidence are a review case, not a search match.
        return reject("insufficient_relevance")
    if tokens and not (generic and priority > 0) and not any(word(t, corpus) for t in tokens):
        return reject("keyword")
    if config.skill and not word(config.skill, corpus):
        return reject("skill")
    from app.matching.rules import skill_key, technologies

    terms = technologies(title + "\n" + desc, skills)
    matches = [skill for skill in skills if skill_key(skill) in terms]
    canon = safe_url(row.get("web_canonical")) if web else None
    canon = canon or canonical_url(url)
    identity = job_identity(title, company, location)
    provenance = {}
    if jooble:
        updated = datetime.fromisoformat(row["jooble_updated"]) if row.get("jooble_updated") else None
        provenance = {
            "jooble_url": row["jooble_url"], "jooble_origin": row.get("jooble_origin") or None,
            "jooble_updated": updated.replace(tzinfo=None) if updated else None,
            "jooble_updated_local": bool(updated and updated.tzinfo is None),
            "description_is_snippet": True,
        }
    if web:
        provenance["description_is_snippet"] = True
        provenance["description_source"] = "native_alert" if row.get("native_alert") else "tavily"
        if not company or web_review or review["reasons"]:
            priority = 0
    if row.get("licensed_jobspy") and not row.get("description_complete"):
        provenance["description_is_snippet"] = True
    if row.get("jobicy_verified"):
        try:
            expiry = datetime.fromisoformat(row["provider_expires_at"]).astimezone(UTC).replace(tzinfo=None) if row.get("provider_expires_at") else None
        except (ValueError, TypeError):
            return reject("invalid_expiry")
        if expiry and expiry <= datetime.now(UTC).replace(tzinfo=None):
            return reject("expired")
        row = {**row, "provider_expires_at": expiry}
    return dict(
        **provenance,
        eligibility_review=review if review["reasons"] else None,
        title=title,
        contract_kind="fulltime" if fulltime and config.kind == "fulltime" else "junior_fulltime" if junior else "apprenticeship" if apprentice else "pfe" if pfe else "internship" if internship or not web else None,
        **({"provider_status": "active", "provider_expires_at": row.get("provider_expires_at")} if row.get("jobicy_verified") else {}),
        company=company,
        original_company=original_company,
        company_source=company_source,
        location=location,
        published=posted,
        url=url,
        canonical_url=canon,
        external_id=row.get("id"),
        listing_url=safe_url(row.get("job_url")) or url,
        identity=identity,
        description=desc,
        original_description=row.get("description") or "",
        priority=priority,
        skills=matches,
    )


def job_identity(title, company, location):
    return hashlib.sha256("\x1f".join(map(fold, (title, company, location))).encode()).hexdigest()


def moroccan_city_aliases(location):
    city, _, country = fold(location).partition(",")
    if city not in CITIES["Morocco"] or (country and country.strip() not in COUNTRIES["Morocco"]):
        return ()
    return (city, *(f"{city}, {country}" for country in sorted(COUNTRIES["Morocco"])))


def canonical_url(url):
    split = urlsplit(url)
    # Stable identity across direct authorized pages, manual imports and
    # indexed results; retain the exact public listing URL separately.
    host = split.hostname or ""
    if split.scheme in {"https", "http"} and not split.username and not split.password and split.port in (None, 443, 80):
        if host in {"wellfound.com", "www.wellfound.com"}:
            match = re.fullmatch(r"/jobs/([0-9]{1,18})(?:-[a-zA-Z0-9][a-zA-Z0-9-]{0,249})?", split.path.rstrip("/"))
            if match:
                return "https://wellfound.com/jobs/" + match[1]
        if host in {"indeed.com", "www.indeed.com", "ma.indeed.com", "fr.indeed.com", "www.indeed.fr"} and split.path.rstrip("/") == "/viewjob":
            keys = [value for key, value in parse_qsl(split.query) if key == "jk"]
            if len(keys) == 1 and re.fullmatch(r"[a-fA-F0-9]{8,32}", keys[0]):
                return "https://www.indeed.com/viewjob?jk=" + keys[0].lower()
        if host in {"linkedin.com", "www.linkedin.com", "ma.linkedin.com", "fr.linkedin.com"}:
            match = re.fullmatch(r"/jobs/view/(?:[^/]+-)?([0-9]{1,20})", split.path.rstrip("/"))
            if match:
                return "https://www.linkedin.com/jobs/view/" + match[1]
    return urlunsplit(
        (
            split.scheme,
            split.netloc.lower(),
            split.path.rstrip("/"),
            urlencode(
                sorted(
                    (k, v)
                    for k, v in parse_qsl(split.query, keep_blank_values=True)
                    if not k.startswith("utm_")
                )
            ),
            "",
        )
    )
