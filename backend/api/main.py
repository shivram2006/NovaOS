"""NOVAOS FastAPI application entrypoint (Phase 0 scaffold)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.core.config import Settings, get_settings


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    timestamp_utc: str


class StatusResponse(BaseModel):
    app: str
    version: str
    profile: Literal["local", "production"]
    phase: int
    timezone: str
    paid_limit_usd: float
    status: Literal["scaffold"]
    timestamp_utc: str


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()

    if cfg.profile == "local" and cfg.host not in {"127.0.0.1", "localhost", "::1"}:
        msg = (
            f"Refusing to start in local profile on non-loopback host '{cfg.host}'. "
            "Use 127.0.0.1 or switch to production profile."
        )
        raise RuntimeError(msg)

    app = FastAPI(
        title=f"{cfg.app_name} API",
        version=cfg.version,
        docs_url="/docs" if cfg.profile == "local" else None,
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.get("/health/live", response_model=HealthResponse, tags=["health"])
    async def health_live() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service=cfg.app_name.lower(),
            timestamp_utc=_now_utc_iso(),
        )

    @app.get("/health/ready", response_model=HealthResponse, tags=["health"])
    async def health_ready() -> HealthResponse:
        # Phase 0 has no database/Redis dependencies yet; checks expand in Phase 1.
        return HealthResponse(
            status="ok",
            service=cfg.app_name.lower(),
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
            status="scaffold",
            timestamp_utc=_now_utc_iso(),
        )

    return app


app = create_app()
