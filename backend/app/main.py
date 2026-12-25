import asyncio
import os
import secrets
import re
from threading import Lock
from app.gmail.google import Google
from app.gmail.models import Outgoing
from app.calendar.google import CalendarGoogle
from app.calendar.api import router as calendar_router
from app.discord_bot.api import router as discord_router
from app.discord_bot.worker import DiscordWorker
from app.agent.scheduler import Scheduler
from app.agent.api import router as agent_router
from app.gmail.api import router as gmail_router
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles
from app.workspace import data_path, workspace_lock, private

from app.profile.access import access_key
from app.profile.session import BrowserSession, SESSION_COOKIE
from app.profile.api import router
from app.profile.imports import PDF_LIMIT
from app.profile.markdown import MARKDOWN_LIMIT
from app.profile.json_profile import JSON_LIMIT
from app.discovery.api import router as discovery_router
from app.discovery.service import Discovery
from app.matching.api import router as matching_router
from app.matching.provider import Codex, Ollama, Preference
from app.matching.ollama_setup import OllamaSetup, router as ollama_setup_router
from app.matching.codex_setup import CodexSetup, router as codex_setup_router
from app.documents.api import router as document_router
from app.applications.api import router as applications_router
from app.database import Activity, make_engine
from app.version import VERSION as APP_VERSION
from app.autostart import Autostart, router as autostart_router
from app.app_update import AppUpdate, router as app_update_router
from app.live_events import activity_delta
from app.integration_keys import router as integration_keys_router

HOSTS = ["localhost", "127.0.0.1"]
ORIGINS = [f"http://{host}:{port}" for host in HOSTS for port in (5173, 8000)]
DASHBOARD_ROUTE = re.compile(
    r"(?:|profile|discovery|applications|cv-studio|inbox|interviews|agent|activity|settings|updates"
    r"|(?:jobs|applications)/[0-9]+)/?"
)


def dashboard_navigation(request: Request, frontend: Path | None) -> bool:
    """Allow navigation to the public SPA shell, not cross-site data access.

    A clicked link in Discord, mail or ChatGPT can have Sec-Fetch-Site:
    cross-site. Only a top-level GET document navigation to a known UI route
    may receive index.html; all API requests, frames and subresources retain
    the existing origin, session and fetch-site protections.
    """
    return bool(
        frontend is not None
        and request.method == "GET"
        and request.headers.get("sec-fetch-mode") == "navigate"
        and request.headers.get("sec-fetch-dest") == "document"
        and DASHBOARD_ROUTE.fullmatch(request.url.path.removeprefix("/"))
    )


class Health(BaseModel):
    status: str
    database: str
    revision: str


class Entry(BaseModel):
    id: int
    message: str
    created_at: datetime


def create_app(directory: Path | None = None, *, frontend: Path | None = None, preview: bool = False) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        workspace = (directory or data_path()).resolve()
        with workspace_lock(workspace):
            for filename in ("workspace.sqlite3", "documents"):
                path = workspace / filename
                if path.exists() or path.is_symlink():
                    private(path, directory=filename == "documents")
            app.state.engine = make_engine(workspace)
            app.state.app_update = AppUpdate(workspace, frontend is not None and os.getenv("JOBAGENT_PRODUCTION") == "1")
            app.state.profile_key = access_key(Path(app.state.engine.url.database).parent)
            app.state.gmail = Google(Path(app.state.engine.url.database).parent)
            app.state.gmail_ops = Lock()
            app.state.calendar = CalendarGoogle(Path(app.state.engine.url.database).parent)
            app.state.calendar_ops = Lock()
            app.state.document_lock = asyncio.Lock()
            app.state.import_lock = asyncio.Lock()
            app.state.provider = Codex()
            app.state.ollama = Ollama()
            app.state.cv_preference = Preference.read(workspace)
            app.state.cv_lock = asyncio.Lock()
            if app.state.cv_preference.ollama_model:
                app.state.ollama.model = app.state.cv_preference.ollama_model
            app.state.ollama_setup = OllamaSetup(app.state)
            app.state.codex_setup = CodexSetup()
            app.state.match_job = app.state.match_error = None
            app.state.suggestion_lock = asyncio.Lock()
            app.state.browser_session = BrowserSession(workspace, app.state.profile_key)
            app.state.agent = Scheduler(app)
            app.state.discovery = Discovery(app.state.engine, analysis_lock=app.state.suggestion_lock, gmail=app.state.gmail)
            app.state.discord = DiscordWorker(app.state)
            app.state.agent.start()
            app.state.discord.start()
            try:
                with Session(app.state.engine) as session, session.begin():
                    session.execute(update(Outgoing).where(Outgoing.state == "sending").values(state="uncertain"))
                    session.add(Activity(message="Workspace service started", created_at=datetime.now(UTC)))
                yield
            finally:
                await app.state.ollama_setup.stop()
                await app.state.codex_setup.stop()
                await app.state.agent.stop()
                await app.state.discord.stop()
                await app.state.discovery.stop()
                app.state.engine.dispose()

    # The opt-in discovery preview uses a separate loopback host and port,
    # avoiding production cookies, service changes, and cross-origin access.
    origins = ["http://127.0.0.2:8001"] if preview else ORIGINS if frontend is None else [origin for origin in ORIGINS if origin.endswith(":8000")]
    app = FastAPI(title="JobAgent", version=APP_VERSION, docs_url=None, redoc_url=None, lifespan=lifespan)
    @app.get("/docs", include_in_schema=False)
    @app.get("/redoc", include_in_schema=False)
    def documentation():
        return get_swagger_ui_html(
            openapi_url="/openapi.json", title="JobAgent API",
            swagger_js_url="/docs-assets/swagger-ui-bundle.js",
            swagger_css_url="/docs-assets/swagger-ui.css", swagger_favicon_url="data:,",
            swagger_ui_parameters={"validatorUrl": None, "queryConfigEnabled": False},
        )

    @app.get("/docs-assets/{name}", include_in_schema=False)
    def documentation_asset(name: str):
        if name not in {"swagger-ui-bundle.js", "swagger-ui.css"}:
            raise HTTPException(404)
        path = Path(__file__).resolve().parents[2] / "frontend/node_modules/swagger-ui-dist" / name
        if not path.is_file():
            raise HTTPException(503, "Install the locked frontend dependencies.")
        return FileResponse(path)

    @app.middleware("http")
    async def browser_policy(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        policy = "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        if request.url.path in {"/docs", "/redoc"}:
            policy += "; default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'"
        response.headers["Content-Security-Policy"] = policy
        return response

    app.state.autostart = Autostart(production=frontend is not None and os.getenv("JOBAGENT_PRODUCTION") == "1")
    app.include_router(router)
    app.include_router(autostart_router)
    app.include_router(app_update_router)
    app.include_router(agent_router)
    app.include_router(gmail_router)
    app.include_router(calendar_router)
    app.include_router(discord_router)
    app.include_router(discovery_router)
    app.include_router(integration_keys_router)
    app.include_router(matching_router)
    app.include_router(ollama_setup_router)
    app.include_router(codex_setup_router)
    app.include_router(document_router)
    app.include_router(applications_router)
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.2"] if preview else HOSTS)

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        if request.headers.get("origin") and request.headers["origin"] not in origins:
            return JSONResponse({"detail": "Unexpected browser origin"}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site" and not dashboard_navigation(request, frontend):
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
        if preview and request.method == "POST" and request.url.path in {"/api/profile/gmail/connect", "/api/profile/calendar/connect"}:
            return JSONResponse({"detail":"OAuth connections belong to the normal installation. Use the isolated preview for discovery tests."}, status_code=409)
        if request.url.path.startswith("/api/profile"):
            supplied = request.headers.get("x-jobagent-key", "").encode()
            has_key = secrets.compare_digest(supplied, request.app.state.profile_key.encode())
            cookie = request.cookies.get(SESSION_COOKIE, "")
            has_session = request.app.state.browser_session.valid(cookie)
            if request.url.path.endswith("/unlock"):
                has_session = False
            if not (has_key or (has_session and request.headers.get("x-jobagent-client") == "dashboard")):
                return JSONResponse({"detail":"Unlock the profile with your local access key"}, status_code=401)
            if request.method == "POST":
                if (not request.url.path.startswith("/api/profile/settings/app-update") and
                        request.app.state.app_update.active()):
                    return JSONResponse({"detail":"JobAgent is preparing an update. Wait for the service to restart."}, status_code=409)
                size = request.headers.get("content-length", "")
                limit = PDF_LIMIT if request.url.path.endswith("/imports/pdf") else 65536
                if request.url.path.endswith("/imports/markdown"):
                    limit = MARKDOWN_LIMIT
                elif request.url.path.endswith("/imports/json"):
                    limit = JSON_LIMIT
                if not size.isascii() or not size.isdigit() or len(size) > 10 or int(size) > limit:
                    return JSONResponse({"detail":"Missing or excessive request length"}, status_code=413)
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
        return await call_next(request)

    @app.get("/api/health")
    def health() -> Health:
        try:
            with app.state.engine.connect() as connection:
                revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
                connection.execute(select(Activity.id).limit(1))
                if revision == "0028_discovery_lookup_indexes":
                    return Health(status="ready", database="connected", revision=revision)
        except SQLAlchemyError:
            pass
        raise HTTPException(503, "Database requires attention")

    @app.get("/api/activity")
    def activity(before: int | None = Query(None, gt=0), limit: int = Query(20, ge=1, le=100)) -> list[Entry]:
        query = select(Activity).order_by(Activity.id.desc()).limit(limit)
        if before is not None:
            query = query.where(Activity.id < before)
        with Session(app.state.engine) as session:
            return [Entry(id=row.id, message=row.message, created_at=row.created_at.replace(tzinfo=UTC))
                    for row in session.scalars(query)]

    @app.websocket("/api/events")
    async def events(socket: WebSocket):
        if (socket.headers.get("origin") not in origins
                or socket.headers.get("sec-fetch-site") == "cross-site"):
            await socket.close(code=1008)
            return
        await socket.accept()
        previous = None
        try:
            while True:
                with Session(app.state.engine) as session:
                    latest = session.scalar(select(Activity.id).order_by(Activity.id.desc()).limit(1))
                    packet = None
                    if latest != previous:
                        # A new connection establishes a baseline only: never replay historical notifications.
                        packet = (activity_delta(session, previous, latest)
                                  if previous is not None and latest is not None and latest > previous
                                  else {"type": "activity", "latest": latest})
                if packet is not None:
                    await socket.send_json(packet)
                    previous = latest
                try:
                    await asyncio.wait_for(socket.receive_text(), timeout=10)
                except TimeoutError:
                    continue
        except WebSocketDisconnect:
            pass

    if frontend is not None:
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        @app.head("/{path:path}", include_in_schema=False)
        def dashboard(path: str):
            if not DASHBOARD_ROUTE.fullmatch(path):
                raise HTTPException(404)
            return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
