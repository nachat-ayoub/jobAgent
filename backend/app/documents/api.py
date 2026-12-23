from datetime import UTC, datetime
import hashlib
import json
import os
import stat
import re
import unicodedata
from pathlib import Path
from uuid import UUID, uuid4
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, or_, select, text
from app.applications.models import Application
from sqlalchemy.orm import Session

from app.discovery.models import Job
from app.documents.content import (
    Generation,
    Options,
    SECTIONS,
    build_plan,
    cv_data,
    draft,
    selection,
    localization_review,
)
from app.documents.models import Document
from app.documents.knowledge import PreferenceEdit, WritingPreference, preference, retrieve, rules
from app.documents.render import render_pdf
from app.documents.review_prompt import review_prompt
from app.documents.latex import render_latex
from app.matching.provider import Limit, ModelError, Unavailable
from app.documents.quality import document_quality, layout_warnings, pdf_pages, public_text, quality_review
from app.profile.session import SESSION_COOKIE
from app.profile.store import verified_entries
from app.matching.rules import VERSION as MATCH_VERSION, evaluate
from app.profile.languages import needs_language_review

router = APIRouter(prefix="/api/profile/documents", tags=["Documents"])


def inputs(db, options):
    job = db.get(Job, options.job_id) if options.job_id else None
    if options.job_id and not job:
        raise HTTPException(404, "Internship not found")
    records = verified_entries(
        db, SECTIONS | {"destination", "duration", "availability"}
    )
    context = [job.title, job.company, job.location, job.description, job.contract_kind] if job else None
    checksum = hashlib.sha256(
        json.dumps(
            ["document-v8", MATCH_VERSION, retrieve(job, options.language)["version"], preference(db).style, context, [r.model_dump() for r in records]], sort_keys=True
        ).encode()
    ).hexdigest()
    return job, records, checksum


def metadata(row):
    return {
        k: getattr(row, k)
        for k in ("id", "version", "kind", "language", "template", "job_id", "created")
    } | {
        "pdf_available": row.kind == "cv" or bool(row.pdf_sha256),
        "quality_issues": quality_review(row)["blocking"],
        "quality_suggestions": quality_review(row)["suggestions"],
        "evidence_references": quality_review(row)["references"],
    }


def root(request):
    directory = Path(request.app.state.engine.url.database).parent / "documents"
    directory.mkdir(mode=0o700, exist_ok=True)
    if (
        directory.is_symlink()
        or not directory.is_dir()
        or directory.stat().st_mode & 0o077
    ):
        raise HTTPException(503, "Document storage requires a private directory")
    return directory


def filename(row):
    return f"{row.kind}-{row.language}-v{row.version}." + (
        "pdf" if row.kind == "cv" else "txt"
    )


def recruiter_filename(name: str, kind: str, company: str, extension: str = "pdf"):
    def safe_part(value, fallback):
        ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
        return re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-")[:45].rstrip("-") or fallback

    label = {"cv": "CV", "letter": "Motivation-Letter"}[kind]
    return f"{safe_part(name, 'Candidate')}_{label}_{safe_part(company, 'Employer')}.{extension}"


def write_file(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(data)


@router.get("/writing-preference")
def get_writing_preference(request: Request):
    with Session(request.app.state.engine) as db:
        return preference(db)


@router.post("/writing-preference")
def save_writing_preference(body: PreferenceEdit, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        previous = preference(db)
        if previous.revision != body.revision:
            raise HTTPException(409, "Writing preference changed. Reload first.")
        db.merge(WritingPreference(id=1, revision=body.revision + 1, style=body.style))
        return PreferenceEdit(revision=body.revision + 1, style=body.style)


def wording_warnings(options, chosen, plan):
    if options.kind != "cv" and plan.evidence:
        return []
    missing = set(localization_review(chosen, options.language))
    candidates = [r.value.split("|", 1)[0].strip() for r in chosen if r.id in missing]
    if not candidates:
        return []
    language = "French" if options.language == "fr" else "English"
    return [f"Add reviewed {language} wording for " + ", ".join(candidates)
            + ". For projects and experience, describe the candidate’s own contribution and any team or AI-assisted scope."]


@router.post("/draft")
def prepare(options: Options, request: Request):
    with Session(request.app.state.engine) as db:
        job, records, revision = inputs(db, options)
        analysis = evaluate(job, records) if job else None
        records = [r for r in records if r.section in SECTIONS]
        reasons = selection(records, job, analysis, language=options.language, kind=options.kind)
        selected = list(reasons)
        indexed = {r.id: r for r in records}
        chosen = [indexed[i] for i in selected]
        style = preference(db).style
        plan = build_plan(options, chosen, job, style=style)
        value = draft(options, chosen, job, style=style, plan=plan) if options.kind != "cv" else None
        blockers, _ = document_quality(options, chosen, job, plan, text=value or "",
                                         limits=rules()["documents"][options.kind]) if value else ([], [])
        if options.kind != "cv":
            blockers.extend(wording_warnings(options, chosen, plan))
        return dict(
            revision=revision,
            entries=records,
            selected=selected,
            reasons=reasons,
            knowledge=retrieve(job, options.language, options.kind),
            evidence_references=plan.references(options.kind),
            localization_review=localization_review(records, options.language),
            language_review=[r.id for r in records if r.section == "language" and needs_language_review(r.value)],
            draft=value,
            draft_warnings=blockers,
        )


@router.post("/{provider}-draft")
async def assisted_draft(provider: Literal["codex", "ollama"], options: Options, request: Request):
    state = request.app.state
    if provider != state.cv_preference.provider:
        raise HTTPException(409, "CV provider changed. Refresh CV Studio before continuing.")
    if state.cv_lock.locked():
        raise HTTPException(409, "CV selection is busy.")
    async with state.cv_lock:
        return await select_evidence(provider, options, request)


async def select_evidence(provider, options, request):
    if options.kind != "cv" or not options.job_id:
        raise HTTPException(422, "Select a saved opportunity for a tailored CV.")
    result = prepare(options, request)
    with Session(request.app.state.engine) as db:
        job, _, revision = inputs(db, options)
        if revision != result["revision"]:
            raise HTTPException(409, "Profile or job changed. Prepare again.")
        role = [job.title[:120], job.description[:1400]]
    # Only rank verified evidence, never contact details, imported proposals or notes.
    candidates = {"project", "experience", "skill", "framework", "programming", "certification"}
    rows = [r for r in result["entries"] if r.section in candidates and public_text(r.value)]
    facts = []
    local = provider == "ollama"
    if local:
        # Small models rank a deterministic shortlist, never the whole profile.
        # Keep the baseline facts even if the model omits IDs in its ranking.
        baseline_order = {fact_id: rank for rank, fact_id in enumerate(result["selected"])}
        rows = sorted((r for r in rows if r.id in baseline_order), key=lambda r: baseline_order[r.id])
        role[1] = role[1][:600]
    else:
        rows.sort(key=lambda r: r.id not in result["selected"])
    for row in rows[:12 if local else 32]:
        detail = row.fields.get("responsibilities", "") or row.fields.get("technologies", "")
        facts.append([row.id, row.section, row.value[:80], detail[:70 if local else 140] if public_text(detail) else ""])
    if not facts:
        raise HTTPException(422, "No relevant verified evidence to rank. Use Prepare draft and review your profile."
                            if local else "Add verified skills, projects or experience first.")
    payload = dict(role=role, language=options.language, facts=facts)
    try:
        if local:
            ids = await request.app.state.ollama.select(payload)
        else:
            ids = await request.app.state.provider.select(
                root(request).parent / "codex", [options.job_id, revision, options.template], payload,
            )
    except ModelError:
        raise HTTPException(503, "Configured Codex model unavailable. Check model access. No other model was requested.") from None
    except Limit:
        raise HTTPException(429, "Codex usage limit or workspace cap reached. Use Prepare draft. The workspace cap resets at midnight UTC.") from None
    except (Unavailable, OSError, ValueError, RuntimeError, TimeoutError):
        if local:
            raise HTTPException(503, "Local selection failed. Check Ollama and the installed model or use Prepare draft.") from None
        raise HTTPException(503, "Codex draft unavailable. Check CLI version, ChatGPT login, model access and usage. No fallback was requested.") from None
    with Session(request.app.state.engine) as db:
        if inputs(db, options)[2] != revision:
            raise HTTPException(409, "Profile or job changed. Prepare again.")
    keep = {r.id for r in result["entries"] if r.section not in candidates}
    if local:
        eligible = {fact[0] for fact in facts}
        if len(ids) != len(set(ids)) or not set(ids) <= eligible:
            raise HTTPException(503, "Local selection failed. Use Prepare draft.")
        original = result["selected"]
        result["selected"] = [i for i in original if i in keep] + ids + [
            i for i in original if i not in keep and i not in ids
        ]
        result["reasons"].update({i: "Ollama ranked verified shortlist · review relevance" for i in ids})
    else:
        result["selected"] = [i for i in result["selected"] if i in keep] + ids
        result["reasons"] = {i: text for i, text in result["reasons"].items() if i in keep}
        result["reasons"].update({i: f"{provider.title()} selection · verify relevance" for i in ids})
    chosen = {r.id: r for r in result["entries"]}
    plan = build_plan(options, [chosen[i] for i in result["selected"]], job)
    result["evidence_references"] = plan.references("cv")
    return result


@router.post("", status_code=201)
async def generate(options: Generation, request: Request):
    state = request.app.state
    if state.document_lock.locked():
        raise HTTPException(409, "Document generation is busy")
    async with state.document_lock:
        with Session(state.engine) as db:
            job, records, revision = inputs(db, options)
            if revision != options.revision:
                raise HTTPException(
                    409, "Profile or job changed. Prepare a fresh draft."
                )
            indexed = {r.id: r for r in records if r.section in SECTIONS}
            if (
                len(options.entries) != len(set(options.entries))
                or not set(options.entries) <= indexed.keys()
            ):
                raise HTTPException(422, "Select distinct verified profile entries")
            chosen = [indexed[i] for i in options.entries]
            plan = build_plan(options, chosen, job, style=preference(db).style)
            payload = None
            edited = False
            value = ""
            if options.kind == "cv":
                if not any(r.section == "name" for r in chosen):
                    raise HTTPException(422, "Select a verified name for the CV")
                payload = cv_data(options, chosen, job, plan=plan)
                if not payload["cv"]["sections"]:
                    raise HTTPException(422, "Select at least one CV section")
            else:
                generated = draft(options, chosen, job, plan=plan)
                value = options.draft or generated
                edited = bool(options.draft and options.draft.strip() != generated)
                if not public_text(value):
                    raise HTTPException(422, "Remove private notes, unresolved placeholders and raw field separators.")
                data = value.encode()
            issues, suggestions = document_quality(
                options, chosen, job, plan, payload=payload, text=value, edited=edited,
                limits=rules()["documents"][options.kind],
            )
            issues.extend(wording_warnings(options, chosen, plan))
            references = {} if edited else plan.references(options.kind)
        directory = root(request)
        pdf = None
        if options.kind in {"cv", "letter"}:
            try:
                if options.kind == "cv":
                    latex = options.template == "latex-ats"
                    data = await (render_latex(payload, directory) if latex else render_pdf(payload, directory))
                    pages = await pdf_pages(data)
                    if len(pages) > 1 and not latex and not options.template.endswith("-compact"):
                        compact = options.model_copy(update={"template": "engineeringresumes-compact"})
                        shorter = await render_pdf(cv_data(compact, chosen, job, plan=plan), directory)
                        shorter_pages = await pdf_pages(shorter)
                        if len(shorter_pages) < len(pages):
                            data, pages = shorter, shorter_pages
                    issues.extend(layout_warnings(pages, options.kind))
                else:
                    header = [record.value for section in ("name", "email", "phone")
                              for record in chosen if record.section == section and public_text(record.value)]
                    pdf = await render_pdf({
                        "letter": value, "header": header, "employer": plan.employer, "language": options.language,
                        "date": datetime.now(UTC).date().isoformat(),
                    }, directory)
                    issues.extend(layout_warnings(await pdf_pages(pdf), options.kind))
            except (ValueError, TimeoutError, OSError):
                raise HTTPException(
                    422,
                    "Could not render these entries. Check the template dependencies and supported characters.",
                ) from None
        token = uuid4().hex
        path = directory / token
        companion = path.with_suffix(".pdf")
        series = f"{options.job_id or 0}:{options.kind}:{options.language}"
        try:
            with Session(state.engine) as db, db.begin():
                db.execute(text("BEGIN IMMEDIATE"))
                if inputs(db, options)[2] != revision:
                    raise HTTPException(
                        409,
                        "Profile or job changed during generation. Prepare a fresh draft.",
                    )
                version = (
                    db.scalar(
                        select(func.max(Document.version)).where(
                            Document.series == series
                        )
                    )
                    or 0
                )
                row = Document(
                    token=token,
                    series=series,
                    version=version + 1,
                    kind=options.kind,
                    language=options.language,
                    template=options.template,
                    job_id=options.job_id,
                    created=datetime.now(UTC),
                    input_revision=revision,
                    quality_issues={"blocking": issues, "suggestions": suggestions, "references": references},
                    pdf_sha256=hashlib.sha256(pdf).hexdigest() if pdf else None,
                )
                write_file(path, data)
                if pdf is not None:
                    write_file(companion, pdf)
                db.add(row)
                db.flush()
                result = metadata(row)
        except Exception:
            path.unlink(missing_ok=True)
            companion.unlink(missing_ok=True)
            raise
        return result


@router.get("")
def history(request: Request, before: int | None = None):
    stmt = (
        select(Document)
        .where(Document.deleted.is_(False))
        .order_by(Document.id.desc())
        .limit(20)
    )
    if before is not None:
        stmt = stmt.where(Document.id < before)
    with Session(request.app.state.engine) as db:
        return [metadata(row) for row in db.scalars(stmt)]


def get_document(db, key):
    row = db.get(Document, key)
    if row is None or row.deleted:
        raise HTTPException(404, "Document not found")
    return row


def read_document(row, request, *, pdf=False):
    try:
        path = root(request) / UUID(row.token).hex
        if pdf:
            path = path.with_suffix(".pdf")
        with os.fdopen(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise OSError
            data = handle.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            raise OSError
    except (OSError, ValueError):
        raise HTTPException(404, "Document file unavailable") from None
    if pdf and hashlib.sha256(data).hexdigest() != row.pdf_sha256:
        raise HTTPException(409, "The saved letter PDF has changed. Generate a new version.")
    return data


@router.get("/{key}/file")
async def file(key: int, request: Request, download: bool = False, format: Literal["pdf", "text"] | None = None):
    state = request.app.state
    with Session(state.engine) as db:
        row = get_document(db, key)
        stored_pdf = format == "pdf" and row.kind == "letter" and bool(row.pdf_sha256)
        data, name, kind = read_document(row, request, pdf=stored_pdf), filename(row), row.kind
    if stored_pdf:
        name = name.removesuffix(".txt") + ".pdf"
    elif format == "pdf" and kind == "letter":
        if state.document_lock.locked():
            raise HTTPException(409, "Document generation is busy")
        async with state.document_lock:
            try:
                data = await render_pdf({"letter": data.decode()}, root(request))
            except (ValueError, TimeoutError, OSError):
                raise HTTPException(422, "Could not render the letter PDF") from None
        name = name.removesuffix(".txt") + ".pdf"
    return Response(
        data,
        media_type="application/pdf" if name.endswith(".pdf") else "text/plain",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{"attachment" if download else "inline"}; filename="{name}"',
        },
    )


@router.get("/{key}/review-prompt")
async def cv_review_prompt(key: int, request: Request):
    """Local, read-only prompt for an explicitly selected saved tailored CV."""
    state = request.app.state
    if state.document_lock.locked():
        raise HTTPException(409, "Document generation is busy.")
    async with state.document_lock:
        with Session(state.engine) as db:
            row = get_document(db, key)
            if row.kind != "cv" or row.job_id is None:
                raise HTTPException(422, "Choose a saved tailored CV.")
            options = Options(job_id=row.job_id, language=row.language, template=row.template)
            job, _, revision = inputs(db, options)
            current = verified_entries(db, SECTIONS)
            data = read_document(row, request)
            try:
                pages = await pdf_pages(data)
                prompt = review_prompt(row, job, current, pages, changed=revision != row.input_revision,
                                       sensitive=(state.profile_key, request.cookies.get(SESSION_COOKIE, "")))
            except (ValueError, TimeoutError, OSError, UnicodeError) as error:
                # Do not echo extracted private text or tool output in error messages.
                message = str(error) if isinstance(error, ValueError) and str(error) in {
                    "Saved CV text exceeds the review prompt limit.",
                    "Could not safely identify the CV body. Generate a new version.",
                    "The saved posting has no description. Add it before reviewing this CV.",
                    "Saved posting exceeds the review prompt limit.",
                } else "Could not safely extract this saved CV. Generate a new version and retry."
                raise HTTPException(422, message) from None
    return {"prompt": prompt}


@router.post("/{key}/delete", status_code=204)
def delete(key: int, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        row = get_document(db, key)
        if db.scalar(
            select(Application.id)
            .where(
                or_(
                    Application.cv_id == key,
                    Application.letter_id == key,
                    Application.email_id == key,
                )
            )
            .limit(1)
        ):
            raise HTTPException(409, "This version is attached to an application.")
        if db.scalar(text(
            "SELECT 1 FROM application_event, json_each(approval, '$.package.documents') AS item "
            "WHERE json_extract(item.value, '$.id') = :key LIMIT 1"
        ), {"key": key}):
            raise HTTPException(409, "This version belongs to a historical application approval.")
        path = root(request) / UUID(row.token).hex
        path.unlink(missing_ok=True)
        if row.pdf_sha256:
            path.with_suffix(".pdf").unlink(missing_ok=True)
        row.deleted = True
