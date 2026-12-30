"""Unit tests for health, status, and startup safety guards."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings
from backend.core.logging import scrub_secrets
from backend.security.secrets import mask_secret


def _local_settings(tmp_path_str: str) -> Settings:
    return Settings(
        profile="local",
        host="127.0.0.1",
        database_url=f"sqlite:///{tmp_path_str}/test.db",
        timezone="Asia/Kolkata",
        daily_paid_limit_usd=0.0,
    )


def test_health_live_and_ready(tmp_path: object) -> None:
    app = create_app(_local_settings(str(tmp_path)))
    with TestClient(app) as client:
        live = client.get("/health/live")
        assert live.status_code == 200
        assert live.json()["status"] == "ok"
        assert live.json()["timestamp_utc"].endswith("+00:00")

        ready = client.get("/health/ready")
        assert ready.status_code == 200
        data = ready.json()
        assert data["status"] == "ok"
        assert data["database"] == "ok"
        assert data["cache_backend"] == "memory"


def test_api_status_returns_real_config(tmp_path: object) -> None:
    app = create_app(_local_settings(str(tmp_path)))
    with TestClient(app) as client:
        resp = client.get("/api/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["app"] == "NOVAOS"
        assert data["profile"] == "local"
        assert data["phase"] == 10
        assert data["timezone"] == "Asia/Kolkata"
        assert data["paid_limit_usd"] == 0.0
        assert data["status"] == "agent_private_jobs_ready"


def test_local_profile_rejects_public_host() -> None:
    with pytest.raises(RuntimeError, match="non-loopback host"):
        create_app(Settings(profile="local", host="0.0.0.0"))  # noqa: S104 - negative test


def test_multiprocess_without_redis_refuses_to_start() -> None:
    with pytest.raises(RuntimeError, match="NOVAOS_REDIS_URL"):
        create_app(Settings(profile="local", host="127.0.0.1", worker_processes=2, redis_url=""))


def test_production_without_redis_refuses_to_start() -> None:
    with pytest.raises(RuntimeError, match="Redis is required in production"):
        create_app(Settings(profile="production", host="0.0.0.0", redis_url=""))  # noqa: S104 - test


def test_secret_masking_and_log_scrubbing() -> None:
    assert mask_secret("sk-proj-1234567890abcd") == "********abcd"
    assert mask_secret("") == ""
    scrubbed = scrub_secrets("header Authorization: Bearer supersecrettoken123456789")
    assert "supersecrettoken" not in scrubbed
    assert "[REDACTED]" in scrubbed
    scrubbed_openai = scrub_secrets("bad key sk-proj-abcdefghijklmnop")
    assert "abcdefghijklmnop" not in scrubbed_openai
