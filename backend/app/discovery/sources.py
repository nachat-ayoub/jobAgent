"""Bounded worker for the public Himalayas Remote Jobs API."""
import hashlib
import json
import re
import sys
import time
from datetime import UTC, datetime
from html.parser import HTMLParser

import httpx

from app.discovery import boards
from app.discovery.rules import INDEXED, COUNTRIES, WORLDWIDE, Config, fold


class Description(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def posting(item, now):
    url = item["guid"]
    if not re.fullmatch(r"https://himalayas\.app/companies/[\w-]+/jobs/[\w-]+", url):
        return None
    expiry = int(item.get("expiryDate") or 0)
    if expiry and expiry <= now:
        return None
    locations = item["locationRestrictions"]
    if not isinstance(locations, list) or not all(isinstance(item[k], str) for k in ("title", "companyName")):
        return None
    location = ", ".join(locations) or "Worldwide remote"
    description = (item.get("description") or item.get("excerpt") or "")[:60000]
    parser = Description()
    parser.feed(description)
    parser.close()
    return {
        "id": hashlib.sha256(url.encode()).hexdigest(), "job_url": url,
        "title": item["title"], "company": item["companyName"],
        "location": location, "is_remote": True,
        "job_type": " ".join([item.get("employmentType") or "", *item.get("seniority", [])]),
        "description": description, "plain": " ".join(parser.parts),
        "date_posted": datetime.fromtimestamp(int(item["pubDate"]), UTC).date().isoformat(),
        "feed_verified": True,
        "provider_expires_at": datetime.fromtimestamp(expiry, UTC).isoformat() if expiry else None,
    }


def fetch_page(source, cfg, client):
    if source in INDEXED:
        return boards.search(source, cfg, client)
    if source != "himalayas" or source not in cfg.sources:
        raise ValueError("Unknown or unselected feed")
    params = {"q": cfg.keyword, "page": cfg._page_offset + 1, "sort": "recent"}
    place = fold(cfg.location)
    if place in WORLDWIDE:
        params["worldwide"] = "true"
    elif place in COUNTRIES["Morocco"]:
        params["country"] = "MA"
    elif place in COUNTRIES["France"]:
        params["country"] = "FR"
    with client.stream("GET", "https://himalayas.app/jobs/api/search",
                       params=params, follow_redirects=False) as response:
        if response.status_code == 429:
            retry = response.headers.get("retry-after", "")
            return {"error": "HTTP 429: provider rate limit", "rate_limited": True,
                    "cooldown": max(60, int(retry)) if retry.isdigit() else 3600}
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_bytes(16384):
            body.extend(chunk)
            if len(body) > 4 * 1024 * 1024:
                raise ValueError("Response too large")
    data = json.loads(body)
    jobs = data["jobs"]
    if not isinstance(jobs, list) or len(jobs) > 20:
        raise ValueError("Invalid page")
    rows = []
    now = time.time()
    for item in jobs:
        try:
            if isinstance(item, dict) and (row := posting(item, now)):
                rows.append(row)
        except (ValueError, TypeError, KeyError, OSError, OverflowError, AttributeError):
            continue
    result = {"rows": rows, "non_listing": len(jobs) - len(rows)}
    if jobs and params["page"] * 20 < int(data.get("totalCount", 0)):
        result["next_offset"] = params["page"]
    return result


def main():
    try:
        request = json.load(sys.stdin)
        cfg = Config(**request["config"])
        cfg._page_offset = request.get("offset", 0)
        with httpx.Client(timeout=12, trust_env=False, headers={"User-Agent": "JobAgent personal search"}) as client:
            result = fetch_page(request["source"], cfg, client)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        result = {"error": "Source unavailable or returned an invalid page", "cooldown": 60}
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
