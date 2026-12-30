"""Phase 4 integration tests: SSE stream catch-up, approvals UI API, pause/resume, and report."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings


def test_phase4_command_sse_approval_pause_resume_report(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'p4.db').as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup", json={"username": "owner", "password": "VeryStrongPassword99!"}
        )
        assert setup.status_code == 201
        csrf = setup.json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}

        # 1. Plan & enqueue via Command Centre API
        plan_resp = client.post(
            "/api/chief/plan",
            json={"instruction": "Draft proposals for top freelance Python projects on Upwork"},
        )
        assert plan_resp.status_code == 200
        plan = plan_resp.json()["plan"]
        exec_resp = client.post("/api/chief/execute", json=plan, headers=headers)
        assert exec_resp.status_code == 200
        task_id = exec_resp.json()["task_ids"][0]

        # 2. SSE stream emits created events and catches up by last_event_id
        sse_all = client.get("/api/events/stream?last_event_id=0&max_events=2")
        assert sse_all.status_code == 200
        assert "event: task_event" in sse_all.text
        assert task_id in sse_all.text

        # 3. Create -> edit (hash resets) -> approve action
        ap_create = client.post(
            "/api/approvals",
            json={
                "task_id": task_id,
                "action_type": "proposal",
                "recipient": "client-1",
                "account": "upwork",
                "reason": "Review proposal draft before submission",
                "payload": {"bid_usd": 500, "note": "initial"},
            },
            headers=headers,
        )
        assert ap_create.status_code == 201
        ap_id = ap_create.json()["id"]
        hash_before = ap_create.json()["payload_hash"]

        ap_edit = client.patch(
            f"/api/approvals/{ap_id}",
            json={"payload": {"bid_usd": 600, "note": "edited"}},
            headers=headers,
        )
        assert ap_edit.status_code == 200
        assert ap_edit.json()["status"] == "PENDING"
        assert ap_edit.json()["payload_hash"] != hash_before

        ap_ok = client.post(f"/api/approvals/{ap_id}/approve", json={}, headers=headers)
        assert ap_ok.status_code == 200
        assert ap_ok.json()["status"] == "APPROVED"

        # 4. Pause & resume task
        paused = client.post(f"/api/tasks/{task_id}/pause", headers=headers)
        assert paused.status_code == 200
        assert paused.json()["status"] == "PAUSED"

        resumed = client.post(f"/api/tasks/{task_id}/resume", headers=headers)
        assert resumed.status_code == 200
        assert resumed.json()["status"] == "RETRYING"

        # 5. Task detail includes depends_on + events
        detail = client.get(f"/api/tasks/{task_id}")
        assert detail.status_code == 200
        assert "depends_on" in detail.json()
        assert len(detail.json()["events"]) >= 3

        # 6. Daily report reflects real DB values
        report = client.get("/api/chief/report/daily")
        assert report.status_code == 200
        assert report.json()["usage"]["llm_calls"] == 0
        assert len(report.json()["suggested_next_actions"]) >= 1

        # 7. Non-billable provider test endpoint works for configured cloud provider
        t_resp = client.post("/api/brains/openai/test", headers=headers)
        assert t_resp.status_code == 200
        assert "ok" in t_resp.json()
