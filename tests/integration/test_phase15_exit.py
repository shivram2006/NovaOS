"""Phase 15 Production Hardening & Part L Final Scenario Exit Tests.

Covers:
1. J3 Load test: 10,000 real tasks in SQLite WAL; dashboard reads p95 < 300 ms.
2. J3 /metrics: Prometheus text format with real DB counts.
3. G3 Backup & restore drill: encrypted backup + verified restore integrity + row count.
4. J3 Retention policy: deletes stale temp files, never touches operator files/DB/backups.
5. Part L Final Scenario: 4-agent instruction, quota failover + restart resume without
   repeating finished work, unavailable website reported honestly, zero unapproved sends,
   approved action sent exactly once, $0.00 paid spend, real daily report with evidence.
"""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.actions.approvals import approve, create_approval
from backend.actions.ledger import execute_external_action, prepare_external_action
from backend.api.main import create_app
from backend.brains.adapters.mock import MockAdapter
from backend.brains.gateway import BrainGateway
from backend.brains.types import (
    AdapterResult,
    BrainRequest,
    DataClass,
    FailoverHandoff,
    ProviderQuotaExhaustedError,
)
from backend.cache.memory import InMemoryCache
from backend.core.config import Settings
from backend.core.errors import BackupError
from backend.core.retention import cleanup_old_temp_files
from backend.database.migrate import run_migrations
from backend.database.models import LLMCall, ModelRecord, Provider, Task
from backend.database.session import Database
from backend.orchestration.chief_of_staff import enqueue_plan, plan_instruction
from backend.orchestration.reports import build_daily_report
from backend.orchestration.state_machine import TaskStatus
from backend.orchestration.task_engine import (
    complete_step_with_checkpoint,
    create_task,
    is_step_completed,
    transition_task,
)
from backend.security.backup import create_encrypted_backup, restore_encrypted_backup


def _seed_brain_provider(
    db: Database, *, pid: str, model_id: str, tier: str, priority: int
) -> None:
    with db.session() as s:
        s.add(
            Provider(
                id=pid,
                name=pid,
                kind="mock",
                enabled=True,
                status="READY",
                data_use_policy="local_only",
                allows_personal_data=True,
                metadata_json={"priority": priority, "masked_key": "****test"},
            )
        )
        s.flush()
        s.add(
            ModelRecord(
                id=model_id,
                provider_id=pid,
                name=model_id,
                tier=tier,
                capabilities=["chat", "json"],
                input_cost_per_1k=0.0,
                output_cost_per_1k=0.0,
                free_tier_info="free_local",
                checked_date="2026-12-30",
                enabled=True,
            )
        )


def test_load_10k_tasks_dashboard_p95_under_300ms_and_metrics(tmp_path: Path) -> None:
    db_path = tmp_path / "load_10k.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))

    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup",
            json={"username": "op", "password": "StrongPassword123!"},
        )
        assert setup.status_code == 201

        # Bulk insert 10,000 real task rows directly via SQLite WAL transaction
        with app.state.db.session() as s:
            s.bulk_insert_mappings(
                Task.__mapper__,
                [
                    {
                        "id": f"load-{i:05d}",
                        "description": f"Benchmark task {i}",
                        "assigned_agent": "research",
                        "priority": (i % 5) + 1,
                        "status": "COMPLETED" if i % 2 == 0 else "PENDING",
                        "data_class": "PUBLIC",
                    }
                    for i in range(10_000)
                ],
            )
            s.commit()

        # Warm up once
        warm = client.get("/api/tasks?limit=100")
        assert warm.status_code == 200
        assert len(warm.json()) == 100

        # Measure 25 dashboard reads -> p95 must be < 300ms (Part J3)
        latencies_ms: list[float] = []
        for _ in range(25):
            t0 = time.perf_counter()
            r = client.get("/api/tasks?limit=100")
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            assert r.status_code == 200
        latencies_ms.sort()
        p95_ms = latencies_ms[int(len(latencies_ms) * 0.95) - 1]
        assert p95_ms < 300.0, f"Dashboard read p95={p95_ms:.1f}ms exceeded 300ms target"

        # Verify real Prometheus /metrics endpoint
        m = client.get("/metrics")
        assert m.status_code == 200
        body = m.text
        assert 'novaos_tasks_total{status="COMPLETED"} 5000' in body
        assert 'novaos_tasks_total{status="PENDING"} 5000' in body
        assert "novaos_approvals_pending 0" in body
        assert "novaos_llm_cost_usd_total 0.000000" in body


def test_encrypted_backup_and_verified_restore_drill(tmp_path: Path) -> None:
    db_path = tmp_path / "live.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    run_migrations(db_url)
    db = Database(db_url)

    with db.session() as s:
        for i in range(5):
            create_task(s, description=f"Important task {i}", assigned_agent="chief")

    backup_dir = tmp_path / "backups"
    key_dir = tmp_path / "keys"
    key_dir.mkdir()
    key_path = key_dir / "backup.key"

    # Key beside backups MUST be rejected (Part G3)
    with pytest.raises(BackupError, match="not be stored beside backups"):
        create_encrypted_backup(
            db_url,
            backup_dir=backup_dir,
            key_path=backup_dir / "bad.key",
        )

    backup = create_encrypted_backup(db_url, backup_dir=backup_dir, key_path=key_path)
    assert backup.path.is_file() and backup.size_bytes > 0

    restored_path = tmp_path / "restored" / "novaos_restored.db"
    restore_encrypted_backup(backup.path, target_db_path=restored_path, key_path=key_path)
    assert restored_path.is_file()

    conn = sqlite3.connect(str(restored_path))
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()
        count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()
    finally:
        conn.close()
    assert integrity == ("ok",)
    assert count == (5,)


def test_retention_policy_protects_operator_files(tmp_path: Path) -> None:
    root = tmp_path / "storage"
    temp_dir = root / "temp_media"
    uploads_dir = root / "uploads"
    backups_dir = root / "backups"
    temp_dir.mkdir(parents=True)
    uploads_dir.mkdir(parents=True)
    backups_dir.mkdir(parents=True)

    old_temp = temp_dir / "old_frame.png"
    fresh_temp = temp_dir / "fresh_frame.png"
    old_db_in_temp = temp_dir / "stray.db"
    operator_file = uploads_dir / "master_resume.pdf"
    backup_file = backups_dir / "novaos-daily.db.enc"

    for p in (old_temp, fresh_temp, old_db_in_temp, operator_file, backup_file):
        p.write_bytes(b"data")

    now_ts = time.time()
    old_ts = now_ts - (30 * 86400)
    os.utime(old_temp, (old_ts, old_ts))
    os.utime(old_db_in_temp, (old_ts, old_ts))
    os.utime(operator_file, (old_ts, old_ts))

    res = cleanup_old_temp_files(temp_dir, max_age_days=14, allowed_root=root, now_ts=now_ts)
    assert not old_temp.exists()
    assert fresh_temp.exists()
    assert old_db_in_temp.exists()
    assert len(res.skipped_protected) >= 1

    # Protected dirs MUST be skipped completely
    up_res = cleanup_old_temp_files(uploads_dir, max_age_days=1, allowed_root=root, now_ts=now_ts)
    assert operator_file.exists()
    assert up_res.deleted_files == []

    bk_res = cleanup_old_temp_files(backups_dir, max_age_days=1, allowed_root=root, now_ts=now_ts)
    assert backup_file.exists()
    assert bk_res.deleted_files == []


def test_part_l_final_scenario_four_agents_failover_restart_and_report(tmp_path: Path) -> None:
    """Part L Definition of Done: 4 agents, quota failover, restart resume, down website,
    approval gate, exactly-once external action, $0.00 spend, and evidence-backed report.
    """
    db_path = tmp_path / "final_scenario.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    run_migrations(db_url)
    db = Database(db_url)
    cache = InMemoryCache()

    # 1. Plan one Hinglish instruction covering 4 agents
    instruction = (
        "Aaj remote Python jobs dhundo, resume customize karo, "
        "CodeSarthi ke liye 2 posts banao, aur 5 achhe freelance projects ke proposals ready karo."
    )
    plan, validation = plan_instruction(instruction)
    assert validation.valid is True
    agents = {t.agent for t in plan.tasks}
    assert {"private_jobs", "resume", "social_media", "freelance"}.issubset(agents)

    with db.session() as s:
        created_tasks = enqueue_plan(s, plan, actor="op")
        assert len(created_tasks) >= 4
        by_agent = {row.assigned_agent: row.id for row in created_tasks}
        jobs_tid = by_agent["private_jobs"]
        resume_tid = by_agent["resume"]
        social_tid = by_agent["social_media"]
        freelance_tid = by_agent["freelance"]

        # Step 1 of freelance finishes before simulated restart & quota exhaustion
        complete_step_with_checkpoint(
            s,
            task_id=freelance_tid,
            step_key="s1_filter",
            step_order=1,
            output={"matched_count": 5},
            checkpoint_state={"stage": "filtered"},
            worker_id="w1",
        )
        # Resume task completes cleanly with evidence
        transition_task(s, resume_tid, TaskStatus.ASSIGNED, actor="worker")
        transition_task(s, resume_tid, TaskStatus.RUNNING, actor="worker")
        transition_task(
            s,
            resume_tid,
            TaskStatus.COMPLETED,
            actor="worker",
            evidence={
                "artifact_id": "resume_tailored.pdf",
                "validator_passed": True,
                "unsupported_facts": 0,
            },
        )
        # One website unavailable -> private_jobs honestly reports failure/degraded
        transition_task(s, jobs_tid, TaskStatus.ASSIGNED, actor="worker")
        transition_task(s, jobs_tid, TaskStatus.RUNNING, actor="worker")
        transition_task(
            s,
            jobs_tid,
            TaskStatus.FAILED,
            actor="worker",
            failure_info={"message": "Target website unavailable (HTTP 503); reported honestly."},
        )

    # 2. Simulate app restart (new Database handle) + quota failover mid-task
    db_restarted = Database(db_url)
    _seed_brain_provider(db_restarted, pid="prov_primary", model_id="m1", tier="local", priority=1)
    _seed_brain_provider(db_restarted, pid="prov_backup", model_id="m2", tier="mid", priority=2)

    def _quota_hit(_model: str, _req: BrainRequest, _n: int) -> AdapterResult:
        raise ProviderQuotaExhaustedError("Daily quota exhausted on prov_primary")

    def _backup_ok(_model: str, _req: BrainRequest, _n: int) -> AdapterResult:
        return AdapterResult(
            text="Tailored freelance proposal drafted.",
            prompt_tokens=40,
            completion_tokens=20,
        )

    gateway = BrainGateway(
        adapters={
            "prov_primary": MockAdapter("prov_primary", _quota_hit),
            "prov_backup": MockAdapter("prov_backup", _backup_ok),
        },
        daily_paid_limit_usd=0.0,
    )

    with db_restarted.session() as s:
        assert is_step_completed(s, freelance_tid, "s1_filter") is True
        brain_resp = gateway.generate(
            s,
            cache,
            BrainRequest(
                task_id=freelance_tid,
                agent_id="freelance",
                user_content="Draft freelance proposal from checkpointed matches.",
                data_class=DataClass.INTERNAL,
                preferred_tier="local",
            ),
            handoff=FailoverHandoff(
                goal="Prepare freelance proposals",
                constraints=["No generic filler"],
                completed_steps=["s1_filter"],
                artifact_links=[],
                next_step="s2_draft",
            ),
        )
    assert brain_resp.provider_id == "prov_backup"
    assert brain_resp.cost_usd == 0.0

    # 3. Complete freelance & social_media; send 1 approved external action strictly once
    send_calls = 0

    def _mock_buffer_send(_key: str, _payload: dict[str, Any]) -> dict[str, Any]:
        nonlocal send_calls
        send_calls += 1
        return {"receipt_id": "buf-final-1"}

    with db_restarted.session() as s:
        complete_step_with_checkpoint(
            s,
            task_id=freelance_tid,
            step_key="s2_draft",
            step_order=2,
            output={"proposal_count": 3},
            checkpoint_state={"stage": "drafted"},
            worker_id="w1",
        )
        transition_task(s, freelance_tid, TaskStatus.ASSIGNED, actor="worker")
        transition_task(s, freelance_tid, TaskStatus.RUNNING, actor="worker")
        transition_task(
            s,
            freelance_tid,
            TaskStatus.COMPLETED,
            actor="worker",
            evidence={
                "validator_passed": True,
                "proposals": 3,
                "provider_used": brain_resp.provider_id,
            },
        )

        # Social media post goes through approval + ledger exactly once
        post_payload = {"brand": "CodeSarthi", "caption": "Python tip — opt-in draft."}
        ap = create_approval(
            s,
            task_id=social_tid,
            action_type="social_post",
            recipient="CodeSarthi",
            account="buffer",
            reason="Approve Buffer draft post",
            payload=post_payload,
            actor="op",
        )
        approve(s, approval_id=ap.id, operator="op")
        action = prepare_external_action(
            s,
            task_id=social_tid,
            action_type="social_post",
            target="CodeSarthi",
            payload=post_payload,
            approval_id=ap.id,
            actor="op",
        )
        action_id = action.id

    out1 = execute_external_action(
        db_restarted.session, action_id=action_id, sender=_mock_buffer_send, worker_id="w1"
    )
    out2 = execute_external_action(
        db_restarted.session, action_id=action_id, sender=_mock_buffer_send, worker_id="w1"
    )
    assert out1.status == "CONFIRMED" and out2.reused_existing is True
    assert send_calls == 1

    with db_restarted.session() as s:
        transition_task(s, social_tid, TaskStatus.ASSIGNED, actor="worker")
        transition_task(s, social_tid, TaskStatus.RUNNING, actor="worker")
        transition_task(
            s,
            social_tid,
            TaskStatus.COMPLETED,
            actor="worker",
            evidence={"confirmation_id": out1.receipt_id},
        )
        report = build_daily_report(s)
        total_spend = sum(float(c.cost_usd or 0.0) for c in s.query(LLMCall).all())

    assert total_spend == 0.0
    assert len(report["completed"]) >= 3
    assert any("unavailable" in str(f.get("reason", "")).lower() for f in report["failures"])
