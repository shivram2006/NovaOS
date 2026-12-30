"""Consolidated daily report built strictly from real database values (Part F3)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.brains.cache_policy import get_cache_stats
from backend.database.models import Approval, LLMCall, Task
from backend.database.session import utcnow
from backend.orchestration.state_machine import TaskStatus


def build_daily_report(db: Session, *, lookback_hours: int = 24) -> dict[str, Any]:
    """Generate the Chief of Staff daily report from real DB rows only (no fake numbers)."""
    now = utcnow()
    since = now - timedelta(hours=lookback_hours)

    completed_rows = db.scalars(
        select(Task)
        .where(Task.status == TaskStatus.COMPLETED.value, Task.completed_at >= since)
        .order_by(Task.completed_at.desc())
    ).all()

    waiting_approvals = db.scalars(
        select(Approval)
        .where(Approval.status == "PENDING")
        .order_by(Approval.created_at.asc())
    ).all()

    failed_rows = db.scalars(
        select(Task)
        .where(
            Task.status.in_([TaskStatus.FAILED.value, TaskStatus.BLOCKED.value]),
            Task.updated_at >= since,
        )
        .order_by(Task.updated_at.desc())
    ).all()

    deadlines = db.scalars(
        select(Task)
        .where(
            Task.deadline.is_not(None),
            Task.status.not_in(
                [TaskStatus.COMPLETED.value, TaskStatus.CANCELLED.value, TaskStatus.FAILED.value]
            ),
        )
        .order_by(Task.deadline.asc())
        .limit(20)
    ).all()

    usage_row = db.execute(
        select(
            func.count(LLMCall.id),
            func.coalesce(func.sum(LLMCall.prompt_tokens), 0),
            func.coalesce(func.sum(LLMCall.completion_tokens), 0),
            func.coalesce(func.sum(LLMCall.cost_usd), 0.0),
        ).where(LLMCall.created_at >= since)
    ).one()

    next_actions: list[str] = []
    if waiting_approvals:
        next_actions.append(f"Review {len(waiting_approvals)} pending approval(s).")
    if failed_rows:
        next_actions.append(f"Inspect {len(failed_rows)} failed/blocked task(s) and retry or fix.")
    if deadlines:
        next_actions.append(f"Prioritize upcoming deadline: {deadlines[0].description[:80]}.")
    if not next_actions:
        next_actions.append("Queue a new instruction in the Command Centre.")

    return {
        "generated_at_utc": now.isoformat(),
        "window_hours": lookback_hours,
        "completed": [
            {
                "task_id": t.id,
                "agent": t.assigned_agent,
                "description": t.description,
                "evidence": t.evidence,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in completed_rows
        ],
        "waiting_approvals": [
            {
                "approval_id": a.id,
                "task_id": a.task_id,
                "action_type": a.action_type,
                "recipient": a.recipient,
                "expires_at": a.expires_at.isoformat(),
            }
            for a in waiting_approvals
        ],
        "failures": [
            {
                "task_id": t.id,
                "agent": t.assigned_agent,
                "status": t.status,
                "reason": t.blocked_reason or (t.failure_info or {}).get("message") or "unknown",
            }
            for t in failed_rows
        ],
        "upcoming_deadlines": [
            {
                "task_id": t.id,
                "description": t.description,
                "deadline": t.deadline.isoformat() if t.deadline else None,
            }
            for t in deadlines
        ],
        "usage": {
            "llm_calls": int(usage_row[0] or 0),
            "prompt_tokens": int(usage_row[1] or 0),
            "completion_tokens": int(usage_row[2] or 0),
            "cost_usd": round(float(usage_row[3] or 0.0), 6),
            "cache": get_cache_stats(db),
        },
        "suggested_next_actions": next_actions[:3],
    }
