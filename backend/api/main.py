"""NOVAOS FastAPI application entrypoint (Phase 1 core engine)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import text

from backend.actions.ledger import recover_stuck_sending_actions
from backend.api.routes.approvals import router as approvals_router
from backend.api.routes.auth import router as auth_router
from backend.api.routes.brains import router as brains_router
from backend.api.routes.chief import router as chief_router
from backend.api.routes.core import router as core_router
from backend.api.routes.email import router as email_router
from backend.api.routes.events import router as events_router
from backend.api.routes.freelance import router as freelance_router
from backend.api.routes.govt_jobs import router as govt_jobs_router
from backend.api.routes.leads import router as leads_router
from backend.api.routes.media import router as media_router
from backend.api.routes.phase5 import router as phase5_router
from backend.api.routes.private_jobs import router as private_jobs_router
from backend.api.routes.research import router as research_router
from backend.api.routes.resume import router as resume_router
from backend.api.routes.social import router as social_router
from backend.api.routes.tasks import router as tasks_router
from backend.brains.registry import sync_registry_to_db
from backend.cache.manager import build_cache
from backend.core.config import Settings, get_settings
from backend.core.logging import configure_logging, request_id_var
from backend.database.migrate import run_migrations
from backend.database.session import Database
from backend.orchestration.scheduler import seed_default_schedules
from backend.orchestration.task_engine import recover_expired_leases


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    timestamp_utc: str


class ReadyResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "error"]
    cache_backend: str
    cache: Literal["ok", "degraded"]
    timestamp_utc: str


class StatusResponse(BaseModel):
    app: str
    version: str
    profile: Literal["local", "production"]
    phase: int
    timezone: str
    paid_limit_usd: float
    cache_backend: str
    status: Literal[
        "core_engine",
        "brains_ready",
        "chief_ready",
        "dashboard_ready",
        "tools_ready",
        "agent_freelance_ready",
        "agent_social_ready",
        "agent_research_ready",
        "agent_resume_ready",
        "agent_private_jobs_ready",
        "agent_govt_jobs_ready",
        "agent_leads_ready",
        "agent_email_ready",
        "media_studio_ready",
    ]
    timestamp_utc: str


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def create_app(settings: Settings | None = None, *, auto_migrate: bool = True) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()
    cfg.validate_startup()
    configure_logging(cfg.log_level)

    cache = build_cache(cfg)
    db = Database(cfg.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if auto_migrate:
            run_migrations(cfg.database_url)
        with db.session() as session:
            recover_expired_leases(session)
            recover_stuck_sending_actions(session)
            seed_default_schedules(session, tz_name=cfg.timezone)
            sync_registry_to_db(session)
        yield
        db.dispose()

    app = FastAPI(
        title=f"{cfg.app_name} API",
        version=cfg.version,
        docs_url="/docs" if cfg.profile == "local" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.cache = cache
    app.state.db = db

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    )

    @app.middleware("http")
    async def _request_id_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_var.reset(token)

    @app.get("/health/live", response_model=HealthResponse, tags=["health"])
    async def health_live() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service=cfg.app_name.lower(),
            timestamp_utc=_now_utc_iso(),
        )

    @app.get("/health/ready", response_model=ReadyResponse, tags=["health"])
    async def health_ready() -> ReadyResponse:
        db_ok = True
        try:
            with db.session() as session:
                session.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        cache_ok = cache.ping()
        if not db_ok:
            raise HTTPException(status_code=503, detail="Database unavailable")
        overall: Literal["ok", "degraded"] = "ok" if cache_ok else "degraded"
        return ReadyResponse(
            status=overall,
            database="ok",
            cache_backend=cache.backend_name,
            cache="ok" if cache_ok else "degraded",
            timestamp_utc=_now_utc_iso(),
        )

    @app.get("/api/status", response_model=StatusResponse, tags=["system"])
    async def api_status() -> StatusResponse:
        return StatusResponse(
            app=cfg.app_name,
            version=cfg.version,
            profile=cfg.profile,
            phase=cfg.phase,
            timezone=cfg.timezone,
            paid_limit_usd=cfg.daily_paid_limit_usd,
            cache_backend=cache.backend_name,
            status="media_studio_ready",
            timestamp_utc=_now_utc_iso(),
        )

    app.include_router(auth_router)
    app.include_router(tasks_router)
    app.include_router(approvals_router)
    app.include_router(brains_router)
    app.include_router(chief_router)
    app.include_router(events_router)
    app.include_router(phase5_router)
    app.include_router(freelance_router)
    app.include_router(social_router)
    app.include_router(research_router)
    app.include_router(resume_router)
    app.include_router(private_jobs_router)
    app.include_router(govt_jobs_router)
    app.include_router(leads_router)
    app.include_router(email_router)
    app.include_router(media_router)
    app.include_router(core_router)

    return app


app = create_app()
