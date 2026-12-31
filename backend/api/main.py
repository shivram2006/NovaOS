"""NOVAOS FastAPI application entrypoint (Phase 1 core engine)."""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import func, select, text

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
from backend.api.routes.voice import router as voice_router
from backend.brains.gateway import BrainGateway
from backend.brains.registry import sync_registry_to_db
from backend.cache.manager import build_cache
from backend.core.config import Settings, get_settings, load_env_file
from backend.core.logging import configure_logging, request_id_var
from backend.database.migrate import run_migrations
from backend.database.models import Approval, ExternalAction, LLMCall, Task
from backend.database.session import Database
from backend.orchestration.agent_runner import build_default_task_handlers
from backend.orchestration.scheduler import seed_default_schedules
from backend.orchestration.task_engine import recover_expired_leases
from backend.orchestration.worker import TaskWorker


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
    auth_required: bool = True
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
        "production_ready",
    ]
    timestamp_utc: str


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def create_app(
    settings: Settings | None = None,
    *,
    auto_migrate: bool = True,
    start_worker: bool | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    load_env_file()
    cfg = settings or get_settings()
    cfg.validate_startup()
    configure_logging(cfg.log_level)

    cache = build_cache(cfg)
    db = Database(cfg.database_url)
    gateway = BrainGateway(
        daily_paid_limit_usd=cfg.daily_paid_limit_usd,
        timeout_seconds=120.0 if cfg.profile == "local" else 45.0,
    )

    should_start_worker = (
        start_worker
        if start_worker is not None
        else (
            cfg.profile == "local"
            and os.getenv("NOVAOS_DISABLE_WORKER", "").strip() != "1"
            and not os.getenv("PYTEST_CURRENT_TEST")
        )
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if auto_migrate:
            run_migrations(cfg.database_url)
        with db.session() as session:
            recover_expired_leases(session)
            recover_stuck_sending_actions(session)
            seed_default_schedules(session, tz_name=cfg.timezone)
            sync_registry_to_db(session)

        worker: TaskWorker | None = None
        worker_thread: threading.Thread | None = None
        if should_start_worker:
            handlers = build_default_task_handlers(gateway, cache)
            worker = TaskWorker(
                db,
                handlers,
                lease_seconds=(
                    max(cfg.lease_seconds, 120) if cfg.profile == "local" else cfg.lease_seconds
                ),
                global_limit=cfg.global_concurrency_limit,
                per_agent_limit=1 if cfg.profile == "local" else cfg.per_agent_concurrency_limit,
                per_website_limit=cfg.per_website_concurrency_limit,
            )
            worker_thread = threading.Thread(
                target=worker.run_forever,
                kwargs={"recover_sending": False},
                name="novaos-inproc-worker",
                daemon=True,
            )
            worker_thread.start()
            app.state.worker = worker

        try:
            yield
        finally:
            if worker is not None:
                worker.stop()
            if worker_thread is not None:
                worker_thread.join(timeout=5.0)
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
    app.state.brain_gateway = gateway

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    )

    _LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

    def _extract_hostname(host_header: str) -> str:
        raw = host_header.strip().lower()
        if not raw:
            return ""
        if raw.startswith("["):
            end = raw.find("]")
            return raw[1:end] if end != -1 else raw
        if raw.count(":") == 1:
            return raw.split(":", 1)[0]
        return raw

    @app.middleware("http")
    async def _local_origin_guard(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not cfg.auth_required:
            client_host = (request.client.host if request.client else "").lower()
            host_only = _extract_hostname(request.headers.get("host", ""))
            is_testclient = client_host == "testclient"

            if client_host and client_host not in _LOOPBACK_HOSTS and not is_testclient:
                return JSONResponse(
                    status_code=403,
                    content={"detail": f"Non-local client '{client_host}' refused."},
                )
            if host_only and host_only not in _LOOPBACK_HOSTS and not (
                is_testclient and host_only == "testserver"
            ):
                return JSONResponse(
                    status_code=403,
                    content={"detail": f"Non-local Host header '{host_only}' refused."},
                )

            origin = request.headers.get("origin", "").strip()
            if origin:
                parsed = urlparse(origin)
                o_host = (parsed.hostname or "").lower()
                if parsed.scheme not in {"http", "https"} or o_host not in _LOOPBACK_HOSTS:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": f"Non-local Origin '{origin}' refused."},
                    )

            referer = request.headers.get("referer", "").strip()
            if referer and request.method not in {"GET", "HEAD", "OPTIONS"}:
                r_host = (urlparse(referer).hostname or "").lower()
                if r_host and r_host not in _LOOPBACK_HOSTS:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": f"Non-local Referer '{referer}' refused."},
                    )

        return await call_next(request)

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

    @app.get("/metrics", response_class=PlainTextResponse, tags=["health"])
    async def metrics() -> PlainTextResponse:
        lines: list[str] = [
            "# HELP novaos_tasks_total Total tasks by status",
            "# TYPE novaos_tasks_total gauge",
        ]
        with db.session() as session:
            task_counts = session.execute(
                select(Task.status, func.count(Task.id)).group_by(Task.status)
            ).all()
            for status_name, count in sorted(task_counts):
                lines.append(f'novaos_tasks_total{{status="{status_name}"}} {count}')

            pending_approvals = (
                session.scalar(
                    select(func.count(Approval.id)).where(Approval.status == "PENDING")
                )
                or 0
            )
            lines.extend(
                [
                    "# HELP novaos_approvals_pending Pending approvals count",
                    "# TYPE novaos_approvals_pending gauge",
                    f"novaos_approvals_pending {pending_approvals}",
                    "# HELP novaos_external_actions_total External actions by status",
                    "# TYPE novaos_external_actions_total gauge",
                ]
            )
            action_counts = session.execute(
                select(ExternalAction.status, func.count(ExternalAction.id)).group_by(
                    ExternalAction.status
                )
            ).all()
            for act_status, count in sorted(action_counts):
                lines.append(f'novaos_external_actions_total{{status="{act_status}"}} {count}')

            llm_total = session.scalar(select(func.count(LLMCall.id))) or 0
            llm_cost = float(session.scalar(select(func.sum(LLMCall.cost_usd))) or 0.0)
            lines.extend(
                [
                    "# HELP novaos_llm_calls_total Total recorded LLM calls",
                    "# TYPE novaos_llm_calls_total counter",
                    f"novaos_llm_calls_total {llm_total}",
                    "# HELP novaos_llm_cost_usd_total Total recorded LLM spend USD",
                    "# TYPE novaos_llm_cost_usd_total counter",
                    f"novaos_llm_cost_usd_total {llm_cost:.6f}",
                ]
            )
        return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")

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
            auth_required=cfg.auth_required,
            status="production_ready",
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
    app.include_router(voice_router)
    app.include_router(core_router)

    return app


app = create_app()
