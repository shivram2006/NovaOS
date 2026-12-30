"""Unit tests for Phase 0 health and status endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings


def test_health_live() -> None:
    app = create_app(Settings(profile="local", host="127.0.0.1"))
    client = TestClient(app)
    resp = client.get("/health/live")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "novaos"
    assert data["timestamp_utc"].endswith("+00:00")


def test_health_ready() -> None:
    app = create_app(Settings(profile="local", host="127.0.0.1"))
    client = TestClient(app)
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_api_status_returns_real_config() -> None:
    app = create_app(
        Settings(
            profile="local",
            host="127.0.0.1",
            timezone="Asia/Kolkata",
            daily_paid_limit_usd=0.0,
        )
    )
    client = TestClient(app)
    resp = client.get("/api/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["app"] == "NOVAOS"
    assert data["profile"] == "local"
    assert data["phase"] == 0
    assert data["timezone"] == "Asia/Kolkata"
    assert data["paid_limit_usd"] == 0.0
    assert data["status"] == "scaffold"


def test_local_profile_rejects_public_host() -> None:
    with pytest.raises(RuntimeError, match="non-loopback host"):
        create_app(Settings(profile="local", host="0.0.0.0"))  # noqa: S104 - negative test
