"""Comprehensive Phase 1 unit & integration tests (core engine, security, cache, scheduler)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.actions.approvals import (
    NEVER_AUTO_APPROVE,
    approve,
    approve_batch_selected,
    create_approval,
    edit_approval_payload,
    verify_approval_for_payload,
)
from backend.actions.ledger import (
    execute_external_action,
    prepare_external_action,
    resolve_unknown_action,
)
from backend.api.main import create_app
from backend.cache.memory import InMemoryCache
from backend.core.config import Settings
from backend.core.errors import (
    ApprovalError,
    AuthorizationError,
    EvidenceRequiredError,
    InvalidTransitionError,
    RateLimitError,
    SuppressedTargetError,
    UnknownActionRetryError,
)
from backend.database.migrate import run_migrations
from backend.database.models import AuditLog, SuppressionEntry, Task
from backend.database.session import Database, utcnow
from backend.orchestration.scheduler import (
    process_due_schedules,
    resolve_missed_schedule,
    seed_default_schedules,
)
from backend.orchestration.state_machine import TaskStatus
from backend.orchestration.task_engine import (
    claim_next_task,
    create_task,
    recover_expired_leases,
    transition_task,
)
from backend.security.audit import record_audit
from backend.security.auth import (
    create_user,
    login_user,
    verify_csrf,
)
from backend.security.backup import create_encrypted_backup, restore_encrypted_backup


def _make_db(tmp_path: Path) -> tuple[str, Database]:
    db_path = tmp_path / "core.db"
    url = f"sqlite:///{db_path.as_posix()}"
    run_migrations(url)
    return url, Database(url)


def test_task_state_machine_evidence_and_dependency_blocking(tmp_path: Path) -> None:
    _, db = _make_db(tmp_path)
    with db.session() as s:
        parent = create_task(s, description="parent", assigned_agent="a1")
        child = create_task(s, description="child", assigned_agent="a2", depends_on=[parent.id])
        unrelated = create_task(s, description="unrelated", assigned_agent="a3")

        # Disallowed transition rejected
        with pytest.raises(InvalidTransitionError):
            transition_task(s, parent.id, TaskStatus.COMPLETED.value)

        # Claim parent and try completing without evidence -> rejected
        claimed = claim_next_task(s, worker_id="w1", lease_seconds=30)
        assert claimed is not None and claimed.id == parent.id
        with pytest.raises(EvidenceRequiredError):
            transition_task(s, parent.id, TaskStatus.COMPLETED.value)

        # Completing with evidence succeeds
        transition_task(
            s,
            parent.id,
            TaskStatus.COMPLETED.value,
            evidence={"validator_passed": True},
        )

        # Now test failure cascade: fail child -> grandchild becomes BLOCKED, unrelated unaffected
        grandchild = create_task(s, description="gc", assigned_agent="a4", depends_on=[child.id])
        c_claimed = claim_next_task(s, worker_id="w1")
        assert c_claimed is not None and c_claimed.id == child.id
        transition_task(s, child.id, TaskStatus.FAILED.value, reason="boom")

        assert s.get(Task, grandchild.id).status == TaskStatus.BLOCKED.value  # type: ignore[union-attr]
        assert s.get(Task, unrelated.id).status == TaskStatus.PENDING.value  # type: ignore[union-attr]
    db.dispose()


def test_lease_expiry_and_concurrency_limits(tmp_path: Path) -> None:
    _, db = _make_db(tmp_path)
    with db.session() as s:
        t1 = create_task(s, description="t1", assigned_agent="agent_a", website_key="example.com")
        t2 = create_task(s, description="t2", assigned_agent="agent_a", website_key="example.com")
        t3 = create_task(s, description="t3", assigned_agent="agent_b", website_key="other.com")

        c1 = claim_next_task(
            s,
            worker_id="w1",
            lease_seconds=1,
            global_limit=4,
            per_agent_limit=2,
            per_website_limit=1,
        )
        assert c1 is not None and c1.id == t1.id
        # t2 shares website_key example.com -> blocked by per_website_limit=1
        c2 = claim_next_task(
            s,
            worker_id="w1",
            lease_seconds=60,
            global_limit=4,
            per_agent_limit=2,
            per_website_limit=1,
        )
        assert c2 is not None and c2.id == t3.id
        assert claim_next_task(s, worker_id="w1", per_website_limit=1) is None

        # Force expiry on t1
        row = s.get(Task, t1.id)
        assert row is not None
        row.lease_expires_at = utcnow() - timedelta(seconds=5)
        s.flush()
        recovered = recover_expired_leases(s)
        assert recovered == [t1.id]
        assert s.get(Task, t1.id).status == TaskStatus.RETRYING.value  # type: ignore[union-attr]
        assert t2.id != t3.id
    db.dispose()


def test_approvals_hash_binding_expiry_and_never_auto_approve(tmp_path: Path) -> None:
    _, db = _make_db(tmp_path)
    with db.session() as s:
        task = create_task(s, description="send bid", assigned_agent="freelance")

        # Hard block: payment/bid/etc. can NEVER be auto-approved
        for forbidden in sorted(NEVER_AUTO_APPROVE):
            ap = create_approval(
                s,
                task_id=task.id,
                action_type=forbidden,
                payload={"amount": 100},
                standing_rule_allowed=True,
                standing_rule_daily_limit=10,
            )
            assert ap.status == "PENDING"
            assert ap.auto_approved is False

        # Hash binding: approve, then edit payload -> resets to PENDING
        msg_ap = create_approval(
            s,
            task_id=task.id,
            action_type="email_send",
            payload={"to": "a@example.com", "body": "hello"},
        )
        approve(s, msg_ap.id, operator="owner")
        verify_approval_for_payload(
            s, approval_id=msg_ap.id, payload={"to": "a@example.com", "body": "hello"}
        )
        with pytest.raises(ApprovalError, match="hash mismatch"):
            verify_approval_for_payload(
                s, approval_id=msg_ap.id, payload={"to": "evil@example.com", "body": "hello"}
            )
        edited = edit_approval_payload(
            s, msg_ap.id, new_payload={"to": "a@example.com", "body": "edited"}, operator="owner"
        )
        assert edited.status == "PENDING"

        # Batch select approves only selected
        b1 = create_approval(
            s, task_id=task.id, action_type="draft", payload={"n": 1}, batch_id="b"
        )
        b2 = create_approval(
            s, task_id=task.id, action_type="draft", payload={"n": 2}, batch_id="b"
        )
        approve_batch_selected(s, approval_ids=[b1.id], operator="owner")
        assert b1.status == "APPROVED"
        assert b2.status == "PENDING"

        # Expiry never means yes
        exp = create_approval(s, task_id=task.id, action_type="draft", payload={"n": 3})
        exp.expires_at = utcnow() - timedelta(minutes=1)
        s.flush()
        with pytest.raises(ApprovalError, match="expired"):
            approve(s, exp.id, operator="owner")
        assert exp.status == "EXPIRED"
    db.dispose()


def test_ledger_idempotency_suppression_and_unknown_never_auto_retries(tmp_path: Path) -> None:
    _, db = _make_db(tmp_path)
    calls: list[str] = []

    def ok_sender(idem_key: str, _payload: dict[str, Any]) -> dict[str, Any]:
        calls.append(idem_key)
        return {"receipt_id": f"rcpt-{len(calls)}"}

    def timeout_sender(_idem_key: str, _payload: dict[str, Any]) -> dict[str, Any]:
        raise TimeoutError("network drop after sending")

    with db.session() as s:
        task = create_task(s, description="send email", assigned_agent="email")
        payload = {"to": "me@example.com", "subject": "hi"}
        ap = create_approval(s, task_id=task.id, action_type="email_send", payload=payload)
        approve(s, ap.id, operator="owner")
        action = prepare_external_action(
            s,
            task_id=task.id,
            action_type="email_send",
            target="me@example.com",
            payload=payload,
            approval_id=ap.id,
        )
        action_id = action.id

        # Suppressed target blocked before send
        s.add(SuppressionEntry(channel="email", value="blocked@example.com", reason="opt_out"))
        sp_payload = {"to": "blocked@example.com"}
        sp_ap = create_approval(s, task_id=task.id, action_type="email_send", payload=sp_payload)
        approve(s, sp_ap.id, operator="owner")
        sp_action = prepare_external_action(
            s,
            task_id=task.id,
            action_type="email_send",
            target="blocked@example.com",
            payload=sp_payload,
            approval_id=sp_ap.id,
        )
        sp_action_id = sp_action.id

        # Action that will time out -> UNKNOWN
        t_payload = {"to": "maybe@example.com"}
        t_ap = create_approval(s, task_id=task.id, action_type="email_send", payload=t_payload)
        approve(s, t_ap.id, operator="owner")
        t_action = prepare_external_action(
            s,
            task_id=task.id,
            action_type="email_send",
            target="maybe@example.com",
            payload=t_payload,
            approval_id=t_ap.id,
        )
        t_action_id = t_action.id

    # Execute ok_sender twice -> sent strictly once!
    out1 = execute_external_action(
        db.session_factory, action_id=action_id, sender=ok_sender, worker_id="w1"
    )
    out2 = execute_external_action(
        db.session_factory, action_id=action_id, sender=ok_sender, worker_id="w1"
    )
    assert out1.status == "CONFIRMED"
    assert out2.reused_existing is True
    assert len(calls) == 1

    with pytest.raises(SuppressedTargetError):
        execute_external_action(
            db.session_factory, action_id=sp_action_id, sender=ok_sender, worker_id="w1"
        )

    # Timeout transitions to UNKNOWN and auto-retry raises UnknownActionRetryError
    u_out = execute_external_action(
        db.session_factory, action_id=t_action_id, sender=timeout_sender, worker_id="w1"
    )
    assert u_out.status == "UNKNOWN"
    with pytest.raises(UnknownActionRetryError):
        execute_external_action(
            db.session_factory, action_id=t_action_id, sender=ok_sender, worker_id="w1"
        )
    with db.session() as s:
        resolved = resolve_unknown_action(
            s, action_id=t_action_id, confirmed=True, operator="owner", receipt_id="verified-123"
        )
        assert resolved.status == "CONFIRMED"
    db.dispose()


def test_scheduler_defaults_and_missed_run_policies(tmp_path: Path) -> None:
    _, db = _make_db(tmp_path)
    with db.session() as s:
        created = seed_default_schedules(s, tz_name="Asia/Kolkata")
        assert created == 5
        assert seed_default_schedules(s, tz_name="Asia/Kolkata") == 0

        # Simulate all 5 missed by 2 hours
        past = utcnow() - timedelta(hours=2)
        for row in s.query(
            __import__("backend.database.models", fromlist=["Schedule"]).Schedule
        ).all():
            row.next_run_at = past
        s.flush()

        res = process_due_schedules(s, tz_name="Asia/Kolkata")
        # morning_plan & evening_report run_once_now; deadline/follow_up skip; backup ask
        assert len(res["ran"]) == 2
        assert sorted(res["skipped"]) == ["deadline_check", "follow_up_check"]
        assert res["asked"] == ["nightly_backup"]

        # Running again must NOT duplicate any tasks
        res2 = process_due_schedules(s, tz_name="Asia/Kolkata")
        assert res2 == {"ran": [], "skipped": [], "asked": []}

        # Operator resolves asked backup
        from backend.database.models import Schedule

        backup_sched = s.query(Schedule).filter_by(name="nightly_backup").one()
        resolve_missed_schedule(s, schedule_id=backup_sched.id, run_now=True)
        assert backup_sched.needs_operator_decision is False
    db.dispose()


def test_auth_argon2id_csrf_rate_limit_and_append_only_audit(tmp_path: Path) -> None:
    _, db = _make_db(tmp_path)
    cache = InMemoryCache()
    with db.session() as s:
        u = create_user(s, username="operator", password="StrongPassword123!", role="owner")
        assert u.password_hash.startswith("$argon2id$")

        raw_token, principal = login_user(
            s, cache, username="operator", password="StrongPassword123!"
        )
        assert raw_token
        verify_csrf(principal, principal.csrf_token)
        with pytest.raises(AuthorizationError):
            verify_csrf(principal, "wrong-csrf")

        # Audit log rejects UPDATE and DELETE at the SQLite trigger layer
        record_audit(
            s,
            category="secret",
            action="secret_updated",
            actor="operator",
            details={"api_key": "x"},
        )
        s.commit()
        row = s.query(AuditLog).order_by(AuditLog.id.desc()).first()
        assert row is not None
        assert row.details_json["api_key"] == "[REDACTED]"
        audit_id = row.id

        with pytest.raises(IntegrityError):
            s.execute(text("UPDATE audit_log SET action='tampered' WHERE id=:id"), {"id": audit_id})
        s.rollback()
        with pytest.raises(IntegrityError):
            s.execute(text("DELETE FROM audit_log WHERE id=:id"), {"id": audit_id})
        s.rollback()

    # Login rate limit after 5 attempts
    with pytest.raises(RateLimitError):
        for _ in range(6):
            with db.session() as s:
                try:
                    login_user(
                        s,
                        cache,
                        username="nobody",
                        password="wrongpassword",
                        client_ip="10.0.0.1",
                        max_attempts=5,
                    )
                except RateLimitError:
                    raise
                except Exception as exc:
                    assert exc is not None
    db.dispose()


def test_encrypted_backup_and_verified_restore(tmp_path: Path) -> None:
    url, db = _make_db(tmp_path)
    with db.session() as s:
        t = create_task(s, description="backup verification task", assigned_agent="system")
        task_id = t.id
    db.dispose()

    backup_dir = tmp_path / "backups"
    key_path = tmp_path / "keys" / "backup.key"
    res = create_encrypted_backup(url, backup_dir=backup_dir, key_path=key_path)
    assert res.path.is_file()
    assert res.size_bytes > 0

    restored_path = tmp_path / "restored" / "novaos.db"
    restore_encrypted_backup(res.path, target_db_path=restored_path, key_path=key_path)

    r_db = Database(f"sqlite:///{restored_path.as_posix()}")
    with r_db.session() as s:
        restored = s.get(Task, task_id)
        assert restored is not None
        assert restored.description == "backup verification task"
    r_db.dispose()


def test_cache_flush_and_api_auth_flow(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'api.db').as_posix()}"
    app = create_app(
        Settings(profile="local", host="127.0.0.1", database_url=db_url, cookie_secure=False)
    )
    with TestClient(app) as client:
        assert client.get("/api/auth/status").json()["needs_setup"] is True
        # Phase 16: local loopback opens without login
        assert client.get("/api/auth/status").json()["auth_required"] is False
        assert client.get("/api/tasks").status_code == 200

        setup = client.post(
            "/api/auth/setup", json={"username": "admin", "password": "VeryStrongPassword99!"}
        )
        assert setup.status_code == 201
        csrf = setup.json()["csrf_token"]

        # Mutating without CSRF rejected
        no_csrf = client.post(
            "/api/tasks", json={"description": "x", "assigned_agent": "mock"}
        )
        assert no_csrf.status_code == 403

        # Mutating with CSRF succeeds
        created = client.post(
            "/api/tasks",
            json={"description": "from api", "assigned_agent": "mock"},
            headers={"X-CSRF-Token": csrf},
        )
        assert created.status_code == 201
        task_id = created.json()["id"]

        # Flush cache -> DB state completely intact
        app.state.cache.flush()
        listed = client.get("/api/tasks")
        assert listed.status_code == 200
        assert any(t["id"] == task_id for t in listed.json())

        # Schedules seeded automatically
        scheds = client.get("/api/schedules")
        assert scheds.status_code == 200
        assert len(scheds.json()) == 5
