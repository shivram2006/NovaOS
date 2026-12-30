"""Task engine with atomic leases, heartbeats, checkpoints, and evidence gates (Part D1)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from backend.core.errors import (
    EvidenceRequiredError,
    InvalidTransitionError,
    LeaseError,
)
from backend.database.models import Checkpoint, Task, TaskDependency, TaskEvent, TaskStep
from backend.database.session import utcnow
from backend.orchestration.state_machine import (
    CLAIMABLE_STATUSES,
    TaskStatus,
    validate_transition,
)


def _has_valid_evidence(evidence: dict[str, Any] | None) -> bool:
    """COMPLETED requires an artifact, confirmation ID, or passed validator."""
    if not evidence or not isinstance(evidence, dict):
        return False
    return bool(
        evidence.get("artifact_id")
        or evidence.get("confirmation_id")
        or evidence.get("validator_passed") is True
    )


def record_event(
    db: Session,
    *,
    task_id: str,
    event_type: str,
    actor: str = "system",
    from_status: str | None = None,
    to_status: str | None = None,
    message: str = "",
    payload: dict[str, Any] | None = None,
) -> TaskEvent:
    event = TaskEvent(
        task_id=task_id,
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        actor=actor,
        message=message,
        payload_json=payload or {},
    )
    db.add(event)
    db.flush()
    return event


def create_task(
    db: Session,
    *,
    description: str,
    assigned_agent: str,
    depends_on: list[str] | None = None,
    parent_id: str | None = None,
    website_key: str | None = None,
    priority: int = 5,
    inputs: dict[str, Any] | None = None,
    success_criteria: list[str] | None = None,
    required_permissions: list[str] | None = None,
    data_class: str = "INTERNAL",
    needs_approval: bool = False,
    max_attempts: int = 3,
    actor: str = "operator",
) -> Task:
    """Create a task with optional dependency edges."""
    task = Task(
        parent_id=parent_id,
        description=description,
        assigned_agent=assigned_agent,
        website_key=website_key,
        priority=priority,
        status=TaskStatus.PENDING.value,
        inputs=inputs or {},
        success_criteria=success_criteria or [],
        required_permissions=required_permissions or [],
        data_class=data_class,
        needs_approval=needs_approval,
        max_attempts=max_attempts,
    )
    db.add(task)
    db.flush()

    for dep_id in depends_on or []:
        db.add(TaskDependency(task_id=task.id, depends_on_id=dep_id))
    db.flush()

    record_event(
        db,
        task_id=task.id,
        event_type="task_created",
        to_status=task.status,
        actor=actor,
        message=description,
    )
    return task


def transition_task(
    db: Session,
    task_id: str,
    target_status: str,
    *,
    actor: str = "system",
    reason: str = "",
    evidence: dict[str, Any] | None = None,
    failure_info: dict[str, Any] | None = None,
    result_summary: str | None = None,
) -> Task:
    """Transition a task using the canonical state table and enforce evidence on COMPLETED."""
    task = db.get(Task, task_id)
    if task is None:
        raise ValueError(f"Task '{task_id}' not found.")
    old_status = task.status
    try:
        validate_transition(old_status, target_status)
    except InvalidTransitionError:
        record_event(
            db,
            task_id=task_id,
            event_type="invalid_transition_rejected",
            from_status=old_status,
            to_status=target_status,
            actor=actor,
            message=f"Rejected {old_status} -> {target_status}",
        )
        raise

    if target_status == TaskStatus.COMPLETED.value:
        final_evidence = evidence if evidence is not None else task.evidence
        if not _has_valid_evidence(final_evidence):
            record_event(
                db,
                task_id=task_id,
                event_type="completion_rejected_no_evidence",
                from_status=old_status,
                to_status=target_status,
                actor=actor,
                message="COMPLETED requires artifact_id, confirmation_id, or validator_passed=True",
            )
            raise EvidenceRequiredError(
                "Task cannot move to COMPLETED without artifact_id, confirmation_id, "
                "or validator_passed=True."
            )
        task.evidence = final_evidence
        task.completed_at = utcnow()
        if result_summary is not None:
            task.result_summary = result_summary

    if target_status == TaskStatus.BLOCKED.value:
        task.blocked_reason = reason
    if target_status == TaskStatus.FAILED.value and failure_info is not None:
        task.failure_info = failure_info

    if target_status in {
        TaskStatus.COMPLETED.value,
        TaskStatus.FAILED.value,
        TaskStatus.CANCELLED.value,
        TaskStatus.PAUSED.value,
        TaskStatus.BLOCKED.value,
        TaskStatus.RETRYING.value,
        TaskStatus.WAITING_FOR_APPROVAL.value,
        TaskStatus.WAITING_FOR_USER.value,
        TaskStatus.WAITING_FOR_QUOTA.value,
    }:
        task.lease_owner = None
        task.lease_expires_at = None

    task.status = target_status
    task.updated_at = utcnow()
    db.flush()

    record_event(
        db,
        task_id=task_id,
        event_type="status_changed",
        from_status=old_status,
        to_status=target_status,
        actor=actor,
        message=reason,
    )

    if target_status == TaskStatus.FAILED.value:
        propagate_dependency_failure(db, task_id, reason=reason or "dependency failed")

    return task


def propagate_dependency_failure(db: Session, failed_task_id: str, *, reason: str) -> list[str]:
    """Mark direct and transitive non-terminal dependents as BLOCKED."""
    blocked_ids: list[str] = []
    queue = [failed_task_id]
    seen = {failed_task_id}

    while queue:
        current_id = queue.pop(0)
        dep_rows = db.scalars(
            select(TaskDependency.task_id).where(TaskDependency.depends_on_id == current_id)
        ).all()
        for child_id in dep_rows:
            if child_id in seen:
                continue
            seen.add(child_id)
            child = db.get(Task, child_id)
            if child is None or child.status in {
                TaskStatus.COMPLETED.value,
                TaskStatus.FAILED.value,
                TaskStatus.CANCELLED.value,
                TaskStatus.BLOCKED.value,
            }:
                continue
            old_status = child.status
            child.status = TaskStatus.BLOCKED.value
            child.blocked_reason = f"Dependency {failed_task_id} failed: {reason}"
            child.lease_owner = None
            child.lease_expires_at = None
            child.updated_at = utcnow()
            record_event(
                db,
                task_id=child.id,
                event_type="blocked_by_dependency",
                from_status=old_status,
                to_status=TaskStatus.BLOCKED.value,
                actor="system",
                message=child.blocked_reason,
            )
            blocked_ids.append(child.id)
            queue.append(child.id)

    db.flush()
    return blocked_ids


def dependencies_satisfied(db: Session, task_id: str) -> bool:
    dep_ids = db.scalars(
        select(TaskDependency.depends_on_id).where(TaskDependency.task_id == task_id)
    ).all()
    if not dep_ids:
        return True
    incomplete = db.scalar(
        select(func.count())
        .select_from(Task)
        .where(Task.id.in_(dep_ids), Task.status != TaskStatus.COMPLETED.value)
    )
    return int(incomplete or 0) == 0


def recover_expired_leases(db: Session) -> list[str]:
    """Return tasks whose lease expired to RETRYING so workers resume from last checkpoint."""
    now = utcnow()
    expired = db.scalars(
        select(Task).where(
            Task.status == TaskStatus.RUNNING.value,
            Task.lease_expires_at.is_not(None),
            Task.lease_expires_at <= now,
        )
    ).all()
    recovered: list[str] = []
    for task in expired:
        prev_owner = task.lease_owner
        if task.attempt_count >= task.max_attempts:
            task.status = TaskStatus.FAILED.value
            task.failure_info = {"reason": "max_attempts_exceeded_after_lease_expiry"}
            task.lease_owner = None
            task.lease_expires_at = None
            task.updated_at = now
            record_event(
                db,
                task_id=task.id,
                event_type="lease_expired_failed",
                from_status=TaskStatus.RUNNING.value,
                to_status=TaskStatus.FAILED.value,
                actor="recovery",
                message=f"Lease expired for {prev_owner}; max attempts reached",
            )
            propagate_dependency_failure(db, task.id, reason="max attempts exceeded")
        else:
            task.status = TaskStatus.RETRYING.value
            task.lease_owner = None
            task.lease_expires_at = None
            task.updated_at = now
            record_event(
                db,
                task_id=task.id,
                event_type="lease_expired_requeued",
                from_status=TaskStatus.RUNNING.value,
                to_status=TaskStatus.RETRYING.value,
                actor="recovery",
                message=f"Lease expired for {prev_owner}; requeued at last checkpoint",
            )
        recovered.append(task.id)
    db.flush()
    return recovered


def claim_next_task(
    db: Session,
    *,
    worker_id: str,
    lease_seconds: int = 60,
    global_limit: int = 4,
    per_agent_limit: int = 2,
    per_website_limit: int = 1,
) -> Task | None:
    """Atomically claim one eligible task respecting global, per-agent, and per-website limits."""
    now = utcnow()
    running_tasks = db.scalars(select(Task).where(Task.status == TaskStatus.RUNNING.value)).all()
    if len(running_tasks) >= global_limit:
        return None

    agent_counts: dict[str, int] = {}
    website_counts: dict[str, int] = {}
    for rt in running_tasks:
        agent_counts[rt.assigned_agent] = agent_counts.get(rt.assigned_agent, 0) + 1
        if rt.website_key:
            website_counts[rt.website_key] = website_counts.get(rt.website_key, 0) + 1

    candidates = db.scalars(
        select(Task)
        .where(Task.status.in_(CLAIMABLE_STATUSES), Task.attempt_count < Task.max_attempts)
        .order_by(Task.priority.asc(), Task.created_at.asc())
    ).all()

    for candidate in candidates:
        if agent_counts.get(candidate.assigned_agent, 0) >= per_agent_limit:
            continue
        if (
            candidate.website_key
            and website_counts.get(candidate.website_key, 0) >= per_website_limit
        ):
            continue
        if not dependencies_satisfied(db, candidate.id):
            continue

        expires_at = now + timedelta(seconds=lease_seconds)
        result = db.execute(
            update(Task)
            .where(
                and_(
                    Task.id == candidate.id,
                    Task.status.in_(CLAIMABLE_STATUSES),
                    or_(Task.lease_owner.is_(None), Task.lease_expires_at <= now),
                )
            )
            .values(
                status=TaskStatus.RUNNING.value,
                lease_owner=worker_id,
                lease_expires_at=expires_at,
                heartbeat_at=now,
                attempt_count=Task.attempt_count + 1,
                updated_at=now,
            )
        )
        if result.rowcount == 1:  # type: ignore[attr-defined]
            db.refresh(candidate)
            record_event(
                db,
                task_id=candidate.id,
                event_type="lease_claimed",
                from_status="QUEUE",
                to_status=TaskStatus.RUNNING.value,
                actor=worker_id,
                message=f"Claimed attempt {candidate.attempt_count} until {expires_at.isoformat()}",
            )
            return candidate
    return None


def renew_lease(
    db: Session,
    *,
    task_id: str,
    worker_id: str,
    lease_seconds: int = 60,
) -> None:
    """Extend a running task's lease if still owned by `worker_id`."""
    now = utcnow()
    expires_at = now + timedelta(seconds=lease_seconds)
    result = db.execute(
        update(Task)
        .where(
            Task.id == task_id,
            Task.status == TaskStatus.RUNNING.value,
            Task.lease_owner == worker_id,
        )
        .values(heartbeat_at=now, lease_expires_at=expires_at, updated_at=now)
    )
    if result.rowcount != 1:  # type: ignore[attr-defined]
        raise LeaseError(f"Worker '{worker_id}' no longer holds lease for task '{task_id}'.")


def release_lease(db: Session, *, task_id: str, worker_id: str) -> None:
    """Gracefully release a lease on shutdown so another worker can resume cleanly."""
    now = utcnow()
    result = db.execute(
        update(Task)
        .where(
            Task.id == task_id,
            Task.status == TaskStatus.RUNNING.value,
            Task.lease_owner == worker_id,
        )
        .values(
            status=TaskStatus.RETRYING.value,
            lease_owner=None,
            lease_expires_at=None,
            updated_at=now,
        )
    )
    if result.rowcount == 1:  # type: ignore[attr-defined]
        record_event(
            db,
            task_id=task_id,
            event_type="lease_released",
            from_status=TaskStatus.RUNNING.value,
            to_status=TaskStatus.RETRYING.value,
            actor=worker_id,
            message="Graceful shutdown release",
        )


def is_step_completed(db: Session, task_id: str, step_key: str) -> bool:
    step = db.scalar(
        select(TaskStep).where(TaskStep.task_id == task_id, TaskStep.step_key == step_key)
    )
    return step is not None and step.status == "COMPLETED"


def complete_step_with_checkpoint(
    db: Session,
    *,
    task_id: str,
    step_key: str,
    step_order: int,
    output: dict[str, Any],
    checkpoint_state: dict[str, Any],
    worker_id: str,
) -> Checkpoint:
    """Mark a step COMPLETED and persist its checkpoint atomically in the same transaction."""
    step = db.scalar(
        select(TaskStep).where(TaskStep.task_id == task_id, TaskStep.step_key == step_key)
    )
    now = utcnow()
    if step is None:
        step = TaskStep(
            task_id=task_id,
            step_key=step_key,
            step_order=step_order,
            status="COMPLETED",
            attempt_count=1,
            output_json=output,
            started_at=now,
            completed_at=now,
        )
        db.add(step)
    else:
        step.status = "COMPLETED"
        step.attempt_count += 1
        step.output_json = output
        step.completed_at = now

    max_seq = db.scalar(
        select(func.max(Checkpoint.seq)).where(Checkpoint.task_id == task_id)
    )
    checkpoint = Checkpoint(
        task_id=task_id,
        step_key=step_key,
        seq=int(max_seq or 0) + 1,
        state_json=checkpoint_state,
    )
    db.add(checkpoint)
    record_event(
        db,
        task_id=task_id,
        event_type="step_completed",
        actor=worker_id,
        message=f"Completed step '{step_key}' (checkpoint #{checkpoint.seq})",
        payload={"step_key": step_key, "seq": checkpoint.seq},
    )
    db.flush()
    return checkpoint


def get_latest_checkpoint(db: Session, task_id: str) -> Checkpoint | None:
    return db.scalar(
        select(Checkpoint)
        .where(Checkpoint.task_id == task_id)
        .order_by(Checkpoint.seq.desc())
        .limit(1)
    )


def edit_task(
    db: Session,
    task_id: str,
    *,
    description: str | None = None,
    priority: int | None = None,
    inputs: dict[str, Any] | None = None,
    actor: str = "operator",
) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise ValueError(f"Task '{task_id}' not found.")
    if description is not None:
        task.description = description
    if priority is not None:
        task.priority = priority
    if inputs is not None:
        task.inputs = inputs
    task.updated_at = utcnow()
    db.flush()
    record_event(
        db,
        task_id=task_id,
        event_type="task_edited",
        actor=actor,
        message="Operator edited task fields",
    )
    return task
