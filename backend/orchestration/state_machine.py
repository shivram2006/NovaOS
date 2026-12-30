"""Canonical task state machine (Part D1).

All allowed task status transitions live in ONE table: `ALLOWED_TRANSITIONS`.
Any transition not listed here is rejected and logged.
"""

from __future__ import annotations

from enum import StrEnum

from backend.core.errors import InvalidTransitionError


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    PLANNING = "PLANNING"
    ASSIGNED = "ASSIGNED"
    RUNNING = "RUNNING"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    WAITING_FOR_QUOTA = "WAITING_FOR_QUOTA"
    BLOCKED = "BLOCKED"
    PAUSED = "PAUSED"
    RETRYING = "RETRYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL_STATUSES: frozenset[TaskStatus] = frozenset(
    {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED}
)

CLAIMABLE_STATUSES: tuple[str, ...] = (
    TaskStatus.PENDING.value,
    TaskStatus.ASSIGNED.value,
    TaskStatus.RETRYING.value,
)

ALLOWED_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.PENDING: frozenset(
        {
            TaskStatus.PLANNING,
            TaskStatus.ASSIGNED,
            TaskStatus.RUNNING,
            TaskStatus.BLOCKED,
            TaskStatus.PAUSED,
            TaskStatus.WAITING_FOR_APPROVAL,
            TaskStatus.WAITING_FOR_USER,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.PLANNING: frozenset(
        {
            TaskStatus.ASSIGNED,
            TaskStatus.BLOCKED,
            TaskStatus.PAUSED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.ASSIGNED: frozenset(
        {
            TaskStatus.RUNNING,
            TaskStatus.BLOCKED,
            TaskStatus.PAUSED,
            TaskStatus.WAITING_FOR_APPROVAL,
            TaskStatus.WAITING_FOR_USER,
            TaskStatus.WAITING_FOR_QUOTA,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.RUNNING: frozenset(
        {
            TaskStatus.ASSIGNED,
            TaskStatus.WAITING_FOR_APPROVAL,
            TaskStatus.WAITING_FOR_USER,
            TaskStatus.WAITING_FOR_QUOTA,
            TaskStatus.BLOCKED,
            TaskStatus.PAUSED,
            TaskStatus.RETRYING,
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.WAITING_FOR_APPROVAL: frozenset(
        {
            TaskStatus.ASSIGNED,
            TaskStatus.RUNNING,
            TaskStatus.PAUSED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.WAITING_FOR_USER: frozenset(
        {
            TaskStatus.ASSIGNED,
            TaskStatus.RUNNING,
            TaskStatus.PAUSED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.WAITING_FOR_QUOTA: frozenset(
        {
            TaskStatus.RETRYING,
            TaskStatus.ASSIGNED,
            TaskStatus.PAUSED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.BLOCKED: frozenset(
        {
            TaskStatus.PENDING,
            TaskStatus.ASSIGNED,
            TaskStatus.PAUSED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.PAUSED: frozenset(
        {
            TaskStatus.PENDING,
            TaskStatus.ASSIGNED,
            TaskStatus.RETRYING,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.RETRYING: frozenset(
        {
            TaskStatus.RUNNING,
            TaskStatus.BLOCKED,
            TaskStatus.PAUSED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.COMPLETED: frozenset(),
    TaskStatus.FAILED: frozenset(
        {
            TaskStatus.RETRYING,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.CANCELLED: frozenset(),
}


def validate_transition(current: str, target: str) -> None:
    """Validate a status transition against `ALLOWED_TRANSITIONS`."""
    try:
        cur_enum = TaskStatus(current)
        tgt_enum = TaskStatus(target)
    except ValueError as exc:
        raise InvalidTransitionError(
            f"Unknown task status transition: {current} -> {target}"
        ) from exc
    if tgt_enum not in ALLOWED_TRANSITIONS[cur_enum]:
        raise InvalidTransitionError(f"Disallowed task status transition: {current} -> {target}")
