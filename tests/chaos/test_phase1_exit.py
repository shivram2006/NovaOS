"""Phase 1 exit test (Part K):

20 mock tasks with dependencies run in parallel; the real worker subprocess is
killed TWICE mid-flight; everything finishes with zero repeated completed steps
and zero duplicate mock external actions.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from sqlalchemy import select

from backend.actions.approvals import approve, create_approval
from backend.actions.ledger import prepare_external_action, resolve_unknown_action
from backend.database.migrate import run_migrations
from backend.database.models import ExternalAction, Task
from backend.database.session import Database
from backend.orchestration.state_machine import TaskStatus
from backend.orchestration.task_engine import create_task


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    if not path.is_file():
        return []
    rows: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _spawn_worker(
    db_url: str, step_log: Path, send_log: Path, worker_id: str
) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "tests.chaos._chaos_worker",
            "--db-url",
            db_url,
            "--step-log",
            str(step_log),
            "--send-log",
            str(send_log),
            "--worker-id",
            worker_id,
            "--lease-seconds",
            "2",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _wait_until(predicate: object, timeout_s: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():  # type: ignore[operator]
            return True
        time.sleep(0.1)
    return False


def test_phase1_exit_20_tasks_killed_twice_no_duplicates(tmp_path: Path) -> None:
    db_path = tmp_path / "phase1_chaos.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    step_log = tmp_path / "steps.jsonl"
    send_log = tmp_path / "sends.jsonl"

    run_migrations(db_url)
    db = Database(db_url)

    # Build a 20-task DAG:
    # - 8 parallel root tasks (t1..t8)
    # - 6 dependent tier-2 tasks (t9..t14)
    # - 4 approved external-action sending tasks (t15..t18)
    # - 2 final fan-in tasks (t19..t20)
    with db.session() as s:
        roots = [
            create_task(
                s,
                description=f"root-{i}",
                assigned_agent="chaos_mock",
                inputs={"label": f"t{i}", "step_sleep": 0.25},
            ).id
            for i in range(1, 9)
        ]
        tier2 = [
            create_task(
                s,
                description=f"tier2-{i}",
                assigned_agent="chaos_mock",
                depends_on=[roots[i - 1], roots[i % 8]],
                inputs={"label": f"t{8 + i}", "step_sleep": 0.2},
            ).id
            for i in range(1, 7)
        ]
        send_tasks: list[str] = []
        for i in range(1, 5):
            t = create_task(
                s,
                description=f"send-{i}",
                assigned_agent="chaos_mock",
                depends_on=[tier2[i - 1]],
                inputs={"label": f"t{14 + i}", "step_sleep": 0.15, "send_sleep": 0.15},
            )
            payload = {"target": f"recipient-{i}@example.com", "body": f"hello {i}"}
            ap = create_approval(s, task_id=t.id, action_type="email_send", payload=payload)
            approve(s, ap.id, operator="owner")
            act = prepare_external_action(
                s,
                task_id=t.id,
                action_type="email_send",
                target=f"recipient-{i}@example.com",
                payload=payload,
                approval_id=ap.id,
            )
            t.inputs = {**t.inputs, "external_action_id": act.id}
            send_tasks.append(t.id)

        create_task(
            s,
            description="final-1",
            assigned_agent="chaos_mock",
            depends_on=send_tasks[:2],
            inputs={"label": "t19", "step_sleep": 0.1},
        )
        create_task(
            s,
            description="final-2",
            assigned_agent="chaos_mock",
            depends_on=send_tasks[2:],
            inputs={"label": "t20", "step_sleep": 0.1},
        )

    # Worker #1: wait until at least 3 step records exist, then KILL HARD!
    w1 = _spawn_worker(db_url, step_log, send_log, "worker-1")
    try:
        assert _wait_until(lambda: len(_read_jsonl(step_log)) >= 3, timeout_s=15.0)
        w1.kill()
        w1.wait(timeout=5)
    finally:
        if w1.poll() is None:
            w1.kill()

    # Wait for lease expiry (2s lease + buffer)
    time.sleep(2.4)

    # Worker #2: wait until more progress occurs (>= 14 steps), then KILL HARD again!
    w2 = _spawn_worker(db_url, step_log, send_log, "worker-2")
    try:
        assert _wait_until(lambda: len(_read_jsonl(step_log)) >= 14, timeout_s=20.0)
        w2.kill()
        w2.wait(timeout=5)
    finally:
        if w2.poll() is None:
            w2.kill()

    # Wait for lease expiry again
    time.sleep(2.4)

    # Worker #3: recover and finish all remaining work!
    w3 = _spawn_worker(db_url, step_log, send_log, "worker-3")
    try:
        def all_terminal() -> bool:
            with db.session() as s:
                rows = s.scalars(select(Task)).all()
                return len(rows) == 20 and all(
                    r.status
                    in {
                        TaskStatus.COMPLETED.value,
                        TaskStatus.FAILED.value,
                        TaskStatus.BLOCKED.value,
                    }
                    for r in rows
                )

        assert _wait_until(all_terminal, timeout_s=30.0)
    finally:
        w3.terminate()
        w3.wait(timeout=5)

    # If a kill landed squarely in SENDING, verify it became UNKNOWN and resolve strictly from log.
    sends_recorded = _read_jsonl(send_log)
    with db.session() as s:
        unknowns = s.scalars(select(ExternalAction).where(ExternalAction.status == "UNKNOWN")).all()
        for act in unknowns:
            matched = [r for r in sends_recorded if r["action_id"] == act.id]
            assert len(matched) <= 1
            if matched:
                resolve_unknown_action(
                    s,
                    action_id=act.id,
                    confirmed=True,
                    operator="owner",
                    receipt_id=f"rcpt-{str(matched[0]['idempotency_key'])[:12]}",
                )
            else:
                resolve_unknown_action(s, action_id=act.id, confirmed=False, operator="owner")

    # Verify results!
    with db.session() as s:
        tasks = s.scalars(select(Task)).all()
        assert len(tasks) == 20
        completed = [t for t in tasks if t.status == TaskStatus.COMPLETED.value]
        assert len(completed) == 20, [(t.description, t.status, t.failure_info) for t in tasks]
        for t in completed:
            assert t.evidence is not None

        actions = s.scalars(select(ExternalAction)).all()
        assert len(actions) == 4
        assert all(a.status == "CONFIRMED" for a in actions)

    # Ground-truth disk audit: zero repeated steps!
    steps = _read_jsonl(step_log)
    step_counts = Counter((str(r["task_id"]), str(r["step"])) for r in steps)
    assert len(step_counts) == 40, f"Expected 40 unique steps, got {len(step_counts)}"
    repeated_steps = {k: v for k, v in step_counts.items() if v > 1}
    assert not repeated_steps, f"Repeated steps detected: {repeated_steps}"

    # Ground-truth disk audit: zero duplicate external actions!
    send_counts = Counter(str(r["idempotency_key"]) for r in sends_recorded)
    assert len(send_counts) == 4, f"Expected 4 unique external actions, got {len(send_counts)}"
    duplicates = {k: v for k, v in send_counts.items() if v > 1}
    assert not duplicates, f"Duplicate external actions detected: {duplicates}"

    db.dispose()
