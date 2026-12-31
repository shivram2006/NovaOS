"""Task worker with parallel execution, heartbeats, and graceful shutdown (Part D1 & J3)."""

from __future__ import annotations

import logging
import signal
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from backend.actions.ledger import recover_stuck_sending_actions
from backend.database.models import Task
from backend.database.session import Database
from backend.orchestration.state_machine import TaskStatus
from backend.orchestration.task_engine import (
    claim_next_task,
    recover_expired_leases,
    release_lease,
    renew_lease,
    transition_task,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkerContext:
    worker_id: str
    db: Database
    task: Task
    stop_event: threading.Event


TaskHandler = Callable[[WorkerContext], dict[str, Any]]


class TaskWorker:
    """Claims eligible tasks in parallel up to configured limits and renews leases."""

    def __init__(
        self,
        db: Database,
        handlers: dict[str, TaskHandler],
        *,
        worker_id: str | None = None,
        lease_seconds: int = 60,
        poll_interval: float = 0.2,
        global_limit: int = 4,
        per_agent_limit: int = 2,
        per_website_limit: int = 1,
    ) -> None:
        self.db = db
        self.handlers = handlers
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.lease_seconds = lease_seconds
        self.poll_interval = poll_interval
        self.global_limit = global_limit
        self.per_agent_limit = per_agent_limit
        self.per_website_limit = per_website_limit
        self._stop = threading.Event()
        self._executor = ThreadPoolExecutor(
            max_workers=global_limit, thread_name_prefix=self.worker_id
        )
        self._active: dict[str, Future[None]] = {}
        self._lock = threading.Lock()

    def stop(self) -> None:
        self._stop.set()

    def recover_on_start(self) -> None:
        with self.db.session() as db:
            recover_expired_leases(db)
            recover_stuck_sending_actions(db)

    def _run_task(self, task_id: str, assigned_agent: str) -> None:
        hb_stop = threading.Event()

        def _heartbeat() -> None:
            interval = max(0.2, self.lease_seconds / 3.0)
            while not hb_stop.wait(interval):
                try:
                    with self.db.session() as db:
                        renew_lease(
                            db,
                            task_id=task_id,
                            worker_id=self.worker_id,
                            lease_seconds=self.lease_seconds,
                        )
                except Exception:
                    break

        hb_thread = threading.Thread(target=_heartbeat, daemon=True)
        hb_thread.start()

        try:
            with self.db.session() as db:
                task = db.get(Task, task_id)
                if task is None:
                    return
                handler = self.handlers.get(assigned_agent)
                if handler is None:
                    transition_task(
                        db,
                        task_id,
                        TaskStatus.FAILED.value,
                        actor=self.worker_id,
                        reason=f"No handler registered for agent '{assigned_agent}'",
                        failure_info={"reason": "missing_handler", "agent": assigned_agent},
                    )
                    return

            evidence = handler(
                WorkerContext(
                    worker_id=self.worker_id,
                    db=self.db,
                    task=task,
                    stop_event=self._stop,
                )
            )
            if self._stop.is_set():
                with self.db.session() as db:
                    release_lease(db, task_id=task_id, worker_id=self.worker_id)
                return

            with self.db.session() as db:
                current = db.get(Task, task_id)
                if current is not None and current.status == TaskStatus.RUNNING.value:
                    transition_task(
                        db,
                        task_id,
                        TaskStatus.COMPLETED.value,
                        actor=self.worker_id,
                        evidence=evidence,
                        result_summary=str(evidence.get("summary", "Completed")),
                    )
        except Exception as exc:
            logger.exception("Task %s failed on worker %s", task_id, self.worker_id)
            with self.db.session() as db:
                current = db.get(Task, task_id)
                if current is not None and current.status == TaskStatus.RUNNING.value:
                    transition_task(
                        db,
                        task_id,
                        TaskStatus.FAILED.value,
                        actor=self.worker_id,
                        reason=str(exc),
                        failure_info={"exception": type(exc).__name__, "message": str(exc)},
                    )
        finally:
            hb_stop.set()
            hb_thread.join(timeout=1.0)
            with self._lock:
                self._active.pop(task_id, None)

    def run_once(self) -> int:
        """Recover expired leases and dispatch up to capacity of claimable tasks."""
        claimed = 0
        with self.db.session() as db:
            recover_expired_leases(db)

        while not self._stop.is_set():
            claimed_info: tuple[str, str] | None = None
            with self.db.session() as db:
                task = claim_next_task(
                    db,
                    worker_id=self.worker_id,
                    lease_seconds=self.lease_seconds,
                    global_limit=self.global_limit,
                    per_agent_limit=self.per_agent_limit,
                    per_website_limit=self.per_website_limit,
                )
                if task is not None:
                    claimed_info = (task.id, task.assigned_agent)
            if claimed_info is None:
                break
            claimed += 1
            with self._lock:
                fut = self._executor.submit(self._run_task, claimed_info[0], claimed_info[1])
                self._active[claimed_info[0]] = fut
        return claimed

    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    def run_forever(self, *, recover_sending: bool = True) -> None:
        if recover_sending:
            self.recover_on_start()

        def _handle_sig(_signum: int, _frame: Any) -> None:
            self.stop()

        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGINT, _handle_sig)
            signal.signal(signal.SIGTERM, _handle_sig)

        try:
            while not self._stop.is_set():
                self.run_once()
                time.sleep(self.poll_interval)
        finally:
            # Graceful shutdown: stop claiming and wait briefly for checkpoints/releases.
            self._executor.shutdown(wait=True, cancel_futures=False)


def main() -> None:
    """Standalone worker entrypoint (used by Docker Compose `worker` service)."""
    from backend.brains.gateway import BrainGateway
    from backend.brains.registry import sync_registry_to_db
    from backend.cache.manager import build_cache
    from backend.core.config import get_settings, load_env_file
    from backend.core.logging import configure_logging
    from backend.orchestration.agent_runner import build_default_task_handlers

    load_env_file()
    cfg = get_settings()
    cfg.validate_startup()
    configure_logging(cfg.log_level)
    db = Database(cfg.database_url)
    cache = build_cache(cfg)
    with db.session() as session:
        sync_registry_to_db(session)
    gateway = BrainGateway(daily_paid_limit_usd=cfg.daily_paid_limit_usd)
    handlers = build_default_task_handlers(gateway, cache)
    worker = TaskWorker(
        db,
        handlers,
        lease_seconds=cfg.lease_seconds,
        global_limit=cfg.global_concurrency_limit,
        per_agent_limit=cfg.per_agent_concurrency_limit,
        per_website_limit=cfg.per_website_concurrency_limit,
    )
    logger.info("Starting NOVAOS standalone worker (%s)", worker.worker_id)
    worker.run_forever()


if __name__ == "__main__":
    main()
