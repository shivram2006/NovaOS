"""Standalone subprocess worker used by Phase 1 chaos exit test.

Writes append-only ground-truth logs outside process memory so killing the process
with SIGKILL / TerminateProcess still proves zero repeated steps and zero duplicate
external actions.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

from backend.actions.ledger import execute_external_action
from backend.database.session import Database
from backend.orchestration.task_engine import (
    complete_step_with_checkpoint,
    is_step_completed,
)
from backend.orchestration.worker import TaskWorker, WorkerContext


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    line = json.dumps(record, sort_keys=True) + "\n"
    # Atomic-ish append for small lines on Windows/POSIX during test
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line)
        fh.flush()
        os.fsync(fh.fileno())


def make_handler(step_log: Path, send_log: Path, *, worker_tag: str) -> Any:
    def handler(ctx: WorkerContext) -> dict[str, Any]:
        task_id = ctx.task.id
        inputs = dict(ctx.task.inputs or {})
        sleep_step = float(inputs.get("step_sleep", 0.15))
        action_id = inputs.get("external_action_id")

        # Step 1 (checkpointed atomically in DB before writing external proof log)
        with ctx.db.session() as db:
            step1_done = is_step_completed(db, task_id, "step_1")
        if not step1_done:
            time.sleep(sleep_step)
            with ctx.db.session() as db:
                complete_step_with_checkpoint(
                    db,
                    task_id=task_id,
                    step_key="step_1",
                    step_order=1,
                    output={"ok": True},
                    checkpoint_state={"step_1": "done"},
                    worker_id=ctx.worker_id,
                )
            _append_jsonl(step_log, {"task_id": task_id, "step": "step_1", "worker": worker_tag})

        # Optional mock external action strictly via External Action Ledger
        receipt_id: str | None = None
        if action_id:
            def mock_sender(idem_key: str, payload: dict[str, Any]) -> dict[str, Any]:
                _append_jsonl(
                    send_log,
                    {
                        "action_id": action_id,
                        "idempotency_key": idem_key,
                        "payload": payload,
                        "worker": worker_tag,
                    },
                )
                time.sleep(float(inputs.get("send_sleep", 0.1)))
                return {"receipt_id": f"rcpt-{idem_key[:12]}"}

            outcome = execute_external_action(
                ctx.db.session_factory,
                action_id=str(action_id),
                sender=mock_sender,
                worker_id=ctx.worker_id,
            )
            receipt_id = outcome.receipt_id

        # Step 2 (checkpointed atomically in DB before writing external proof log)
        with ctx.db.session() as db:
            step2_done = is_step_completed(db, task_id, "step_2")
        if not step2_done:
            time.sleep(sleep_step)
            with ctx.db.session() as db:
                complete_step_with_checkpoint(
                    db,
                    task_id=task_id,
                    step_key="step_2",
                    step_order=2,
                    output={"ok": True, "receipt_id": receipt_id},
                    checkpoint_state={"step_1": "done", "step_2": "done"},
                    worker_id=ctx.worker_id,
                )
            _append_jsonl(step_log, {"task_id": task_id, "step": "step_2", "worker": worker_tag})

        return {
            "validator_passed": True,
            "confirmation_id": receipt_id,
            "summary": f"Completed {inputs.get('label', task_id)}",
        }

    return handler


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-url", required=True)
    parser.add_argument("--step-log", required=True)
    parser.add_argument("--send-log", required=True)
    parser.add_argument("--worker-id", required=True)
    parser.add_argument("--lease-seconds", type=int, default=2)
    args = parser.parse_args()

    db = Database(args.db_url)
    handler = make_handler(Path(args.step_log), Path(args.send_log), worker_tag=args.worker_id)
    worker = TaskWorker(
        db,
        {"chaos_mock": handler},
        worker_id=args.worker_id,
        lease_seconds=args.lease_seconds,
        poll_interval=0.05,
        global_limit=4,
        per_agent_limit=4,
        per_website_limit=4,
    )
    worker.run_forever(recover_sending=True)


if __name__ == "__main__":
    main()
