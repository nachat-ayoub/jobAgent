"""Reviewable clipboard batches. No fetching, credential handling or status updates."""
import hashlib
import re
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from typing import Literal
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.discovery.boards import parse_response
from app.discovery.models import Job
from app.discovery.rules import job_identity, relevance_priority
from app.discovery.service import event

router = APIRouter()


@router.get("/collector/extension.zip")
def download_extension():
    root = Path(__file__).resolve().parents[3] / "chrome-extension"
    archive = BytesIO()
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        for name in ("manifest.json", "launch.js", "collector.html", "collector.js", "style.css",
                     "icon16.png", "icon32.png", "icon48.png", "icon128.png"):
            path = root / name
            if root.is_symlink() or path.is_symlink() or not path.is_file():
                raise HTTPException(404, "Extension files are missing. Update the JobAgent checkout.")
            package.write(path, name)
    return Response(archive.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="JobAgent-Collector.zip"'})


class Capture(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: Literal["linkedin", "indeed", "wellfound", "stagiaires", "himalayas"]
    url: str = Field(min_length=1, max_length=2048)
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=3500)
    company: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    published: date | None = None

    @field_validator("published", mode="before")
    @classmethod
    def valid_date(cls, value):
        if value is not None and (not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
                                  or date.fromisoformat(value) > datetime.now(UTC).date()):
            raise ValueError("Invalid publication date")
        return value


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["jobagent-collector-v1"]
    jobs: list[Capture] = Field(min_length=1, max_length=100)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch: Batch
    selected: list[StrictInt] = Field(min_length=1, max_length=100, strict=True)


def prepare(item: Capture, index: int):
    title, company, location = item.title, item.company, item.location
    if item.source == "himalayas":
        if not re.fullmatch(r"https://himalayas\.app/companies/[\w-]+/jobs/[\w-]+", item.url):
            raise HTTPException(422, f"Invalid Himalayas listing at row {index + 1}.")
        url = canonical = item.url
        external = hashlib.sha256(url.encode()).hexdigest()
    else:
        rows = parse_response({"results": [{"url": item.url, "title": title, "content": item.description}]},
                              item.source)["rows"]
        if not rows or not rows[0]["title"]:
            raise HTTPException(422, f"Check the board and direct listing link at row {index + 1}.")
        row, = rows
        title = row["title"]
        company = company or row["company"][:200]
        location = location or row["location"][:200]
        url, canonical, external = row["job_url"], row["web_canonical"], row["id"]
    return dict(source=item.source, url=url, canonical_url=canonical, listing_url=url, external_id=external,
                title=title, company=company, original_company=company, location=location,
                published=item.published, description=item.description, original_description=item.description,
                description_source="chrome_import", company_source="chrome_import" if company else None,
                description_is_snippet=True, identity=job_identity(title, company, location),
                priority=relevance_priority(title, item.description), skills=[])


def review(db, batch):
    fields = [prepare(item, i) for i, item in enumerate(batch.jobs)]
    urls = {item[key] for item in fields for key in ("canonical_url", "url")}
    ids = {item["external_id"] for item in fields}
    matches = db.execute(select(Job.canonical_url, Job.listing_url, Job.url, Job.employer_canonical,
                                Job.source, Job.external_id).where(or_(
        Job.canonical_url.in_(urls), Job.listing_url.in_(urls), Job.url.in_(urls),
        Job.employer_canonical.in_(urls), Job.external_id.in_(ids))))
    saved, identities, seen = set(), set(), set()
    for canonical, listing, url, employer, source, external in matches:
        saved.update((canonical, listing, url, employer))
        identities.add((source, external))
    for i, item in enumerate(fields):
        key = item["canonical_url"]
        exists = key in saved or item["url"] in saved or (item["source"], item["external_id"]) in identities
        status = "saved" if exists else "duplicate" if key in seen else "new"
        seen.add(key)
        yield i, item, status


@router.post("/collector/preview")
def preview(batch: Batch, request: Request):
    with Session(request.app.state.engine) as db:
        return [{"index": i, "status": status, **{key: item[key] for key in (
            "source", "title", "company", "location", "url", "published", "description")}}
                for i, item, status in review(db, batch)]


@router.post("/collector/import")
def import_batch(body: Selection, request: Request):
    selected = set(body.selected)
    if len(selected) != len(body.selected) or min(selected) < 0 or max(selected) >= len(body.batch.jobs):
        raise HTTPException(422, "Select distinct rows from this batch.")
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        added = 0
        for index, fields, status in review(db, body.batch):
            if index in selected and status == "new":
                db.add(Job(**fields, discovered_at=datetime.now(UTC).replace(tzinfo=None)))
                added += 1
        if added:
            event(db, f"Chrome import saved {added} listings")
    return {"added": added, "skipped": len(selected) - added}
