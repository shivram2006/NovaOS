"""DB-backed scheduler with missed-run policies and default NOVAOS jobs (Part D4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.models import Schedule, Task
from backend.database.session import utcnow
from backend.orchestration.task_engine import create_task

DEFAULT_SCHEDULES: list[dict[str, Any]] = [
    {
        "name": "morning_plan",
        "kind": "daily",
        "agent": "chief_of_staff",
        "task_description": "Generate daily morning plan",
        "daily_time_hhmm": "08:00",
        "missed_run_policy": "run_once_now",
    },
    {
        "name": "evening_report",
        "kind": "daily",
        "agent": "chief_of_staff",
        "task_description": "Compile daily evening report",
        "daily_time_hhmm": "20:00",
        "missed_run_policy": "run_once_now",
    },
    {
        "name": "deadline_check",
        "kind": "interval",
        "agent": "chief_of_staff",
        "task_description": "Check upcoming task and application deadlines",
        "interval_seconds": 3600,
        "missed_run_policy": "skip",
    },
    {
        "name": "follow_up_check",
        "kind": "daily",
        "agent": "chief_of_staff",
        "task_description": "Check pending follow-ups",
        "daily_time_hhmm": "11:00",
        "missed_run_policy": "skip",
    },
    {
        "name": "nightly_backup",
        "kind": "daily",
        "agent": "system",
        "task_description": "Run encrypted nightly database backup",
        "daily_time_hhmm": "02:00",
        "missed_run_policy": "ask",
    },
]


def _next_daily_utc(hhmm: str, *, tz_name: str, after_utc: datetime) -> datetime:
    hour_s, min_s = hhmm.split(":", 1)
    tz = ZoneInfo(tz_name)
    local_now = after_utc.astimezone(tz)
    candidate = local_now.replace(hour=int(hour_s), minute=int(min_s), second=0, microsecond=0)
    if candidate <= local_now:
        candidate += timedelta(days=1)
    return candidate.astimezone(UTC)


def compute_next_run(schedule: Schedule, *, after_utc: datetime, tz_name: str) -> datetime | None:
    if schedule.kind == "interval" and schedule.interval_seconds:
        return after_utc + timedelta(seconds=schedule.interval_seconds)
    if schedule.kind == "daily" and schedule.daily_time_hhmm:
        return _next_daily_utc(schedule.daily_time_hhmm, tz_name=tz_name, after_utc=after_utc)
    if schedule.kind in {"one_time", "deadline"}:
        return None
    return None


def seed_default_schedules(db: Session, *, tz_name: str = "Asia/Kolkata") -> int:
    """Insert missing default jobs without overwriting operator customizations."""
    now = utcnow()
    created = 0
    for spec in DEFAULT_SCHEDULES:
        existing = db.scalar(select(Schedule).where(Schedule.name == spec["name"]))
        if existing is not None:
            continue
        sched = Schedule(
            name=spec["name"],
            kind=spec["kind"],
            agent=spec["agent"],
            task_description=spec["task_description"],
            interval_seconds=spec.get("interval_seconds"),
            daily_time_hhmm=spec.get("daily_time_hhmm"),
            missed_run_policy=spec["missed_run_policy"],
            enabled=True,
        )
        sched.next_run_at = compute_next_run(sched, after_utc=now, tz_name=tz_name)
        db.add(sched)
        created += 1
    db.flush()
    return created


def process_due_schedules(
    db: Session,
    *,
    tz_name: str = "Asia/Kolkata",
    now: datetime | None = None,
) -> dict[str, list[str]]:
    """Process due or missed schedules strictly once per schedule (no duplicate backlogs)."""
    ts = now or utcnow()
    due = db.scalars(
        select(Schedule).where(
            Schedule.enabled.is_(True),
            Schedule.needs_operator_decision.is_(False),
            Schedule.next_run_at.is_not(None),
            Schedule.next_run_at <= ts,
        )
    ).all()

    ran: list[str] = []
    skipped: list[str] = []
    asked: list[str] = []

    for sched in due:
        # Advance next_run_at first so duplicates never pile up.
        is_missed = (ts - (sched.next_run_at or ts)) > timedelta(minutes=5)
        if is_missed and sched.missed_run_policy == "skip":
            sched.next_run_at = compute_next_run(sched, after_utc=ts, tz_name=tz_name)
            skipped.append(sched.name)
            continue

        if is_missed and sched.missed_run_policy == "ask":
            sched.needs_operator_decision = True
            asked.append(sched.name)
            continue

        task: Task = create_task(
            db,
            description=sched.task_description,
            assigned_agent=sched.agent,
            inputs={"schedule_name": sched.name, **sched.payload_json},
            actor="scheduler",
        )
        sched.last_run_at = ts
        sched.next_run_at = compute_next_run(sched, after_utc=ts, tz_name=tz_name)
        if sched.kind in {"one_time", "deadline"}:
            sched.enabled = False
        ran.append(f"{sched.name}:{task.id}")

    db.flush()
    return {"ran": ran, "skipped": skipped, "asked": asked}


def resolve_missed_schedule(
    db: Session,
    *,
    schedule_id: str,
    run_now: bool,
    tz_name: str = "Asia/Kolkata",
) -> Schedule:
    sched = db.get(Schedule, schedule_id)
    if sched is None:
        raise ValueError(f"Schedule '{schedule_id}' not found.")
    ts = utcnow()
    sched.needs_operator_decision = False
    if run_now:
        create_task(
            db,
            description=sched.task_description,
            assigned_agent=sched.agent,
            inputs={"schedule_name": sched.name, **sched.payload_json},
            actor="operator",
        )
        sched.last_run_at = ts
    sched.next_run_at = compute_next_run(sched, after_utc=ts, tz_name=tz_name)
    db.flush()
    return sched


def main() -> None:
    """Standalone scheduler loop (used by Docker Compose `scheduler` service)."""
    import logging
    import time

    from backend.core.config import get_settings, load_env_file
    from backend.core.logging import configure_logging
    from backend.database.session import Database

    load_env_file()
    cfg = get_settings()
    cfg.validate_startup()
    configure_logging(cfg.log_level)
    log = logging.getLogger(__name__)
    db = Database(cfg.database_url)

    with db.session() as session:
        seed_default_schedules(session, tz_name=cfg.timezone)
        result = process_due_schedules(session, tz_name=cfg.timezone)
        log.info("Scheduler startup missed-run check: %s", result)

    log.info("Starting NOVAOS scheduler loop (timezone=%s)", cfg.timezone)
    while True:
        try:
            with db.session() as session:
                res = process_due_schedules(session, tz_name=cfg.timezone)
                if res["ran"] or res["asked"]:
                    log.info("Scheduler tick: %s", res)
        except Exception:
            log.exception("Scheduler tick failed")
        time.sleep(30.0)


if __name__ == "__main__":
    main()
