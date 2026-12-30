"""Phase 16 Part 1 tests: local no-login mode + strict loopback Host/Origin/Referer guard."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings


def _local_app(tmp_path_str: str) -> object:
    return create_app(
        Settings(
            profile="local",
            host="127.0.0.1",
            database_url=f"sqlite:///{tmp_path_str}/p16_local.db",
        )
    )


def test_local_mode_opens_without_login(tmp_path: object) -> None:
    app = _local_app(str(tmp_path))
    with TestClient(app) as client:  # type: ignore[arg-type]
        st = client.get("/api/status")
        assert st.status_code == 200
        assert st.json()["auth_required"] is False

        ast = client.get("/api/auth/status")
        assert ast.status_code == 200
        assert ast.json()["auth_required"] is False

        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["username"] == "local-operator"
        assert me.json()["role"] == "owner"

        assert client.get("/api/tasks").status_code == 200
        assert client.get("/api/approvals").status_code == 200
        assert client.get("/api/audit").status_code == 200
        assert client.get("/api/events/stream?max_events=1").status_code == 200

        # Mutating local call works with no session cookie or CSRF token when Host/Origin are local
        plan = client.post(
            "/api/chief/plan",
            json={"instruction": "Find 3 Python freelance projects"},
            headers={"Origin": "http://127.0.0.1:2004"},
        )
        assert plan.status_code == 200


def test_local_mode_refuses_non_local_host_origin_and_referer(tmp_path: object) -> None:
    app = _local_app(str(tmp_path))
    with TestClient(app) as client:  # type: ignore[arg-type]
        r_host = client.get("/api/tasks", headers={"Host": "evil.example.com"})
        assert r_host.status_code == 403
        assert "Non-local Host" in r_host.json()["detail"]

        r_origin = client.get("/api/tasks", headers={"Origin": "https://attacker.example"})
        assert r_origin.status_code == 403
        assert "Non-local Origin" in r_origin.json()["detail"]

        r_ref = client.post(
            "/api/chief/plan",
            json={"instruction": "hi"},
            headers={"Referer": "https://attacker.example/exploit"},
        )
        assert r_ref.status_code == 403
        assert "Non-local Referer" in r_ref.json()["detail"]

        # Valid localhost origin passes
        assert (
            client.get("/api/tasks", headers={"Origin": "http://localhost:2004"}).status_code == 200
        )


def test_local_non_loopback_host_refuses_to_start() -> None:
    with pytest.raises(RuntimeError, match="non-loopback host"):
        create_app(Settings(profile="local", host="0.0.0.0"))  # noqa: S104 - negative test


def test_production_mode_still_requires_login(tmp_path: object) -> None:
    app = create_app(
        Settings(
            profile="production",
            host="0.0.0.0",  # noqa: S104 - test production profile
            redis_url="redis://127.0.0.1:6379/0",
            database_url=f"sqlite:///{tmp_path}/p16_prod.db",
        )
    )
    with TestClient(app) as client:
        assert client.get("/api/status").json()["auth_required"] is True
        assert client.get("/api/auth/status").json()["auth_required"] is True
        assert client.get("/api/tasks").status_code == 401
        assert client.get("/api/approvals").status_code == 401
