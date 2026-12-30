"""Task CRUD and operator control routes (Part D1)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.core.errors import EvidenceRequiredError, InvalidTransitionError
from backend.database.models import Checkpoint, Task, TaskDependency, TaskEvent, TaskStep
from backend.orchestration.state_machine import TaskStatus
from backend.orchestration.task_engine import create_task, edit_task, transition_task
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskCreateRequest(BaseModel):
    description: str = Field(min_length=1)
    assigned_agent: str = Field(min_length=1, max_length=64)
    depends_on: list[str] = Field(default_factory=list)
    priority: int = Field(default=5, ge=1, le=10)
    website_key: str | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    success_criteria: list[str] = Field(default_factory=list)
    data_class: str = "INTERNAL"
    needs_approval: bool = False


class TaskEditRequest(BaseModel):
    description: str | None = None
    priority: int | None = Field(default=None, ge=1, le=10)
    inputs: dict[str, Any] | None = None


class TaskOut(BaseModel):
    id: str
    description: str
    assigned_agent: str
    status: str
    priority: int
    attempt_count: int
    needs_approval: bool
    blocked_reason: str | None
    evidence: dict[str, Any] | None
    result_summary: str | None
    created_at: str
    updated_at: str


def _to_out(task: Task) -> TaskOut:
    return TaskOut(
        id=task.id,
        description=task.description,
        assigned_agent=task.assigned_agent,
        status=task.status,
        priority=task.priority,
        attempt_count=task.attempt_count,
        needs_approval=task.needs_approval,
        blocked_reason=task.blocked_reason,
        evidence=task.evidence,
        result_summary=task.result_summary,
        created_at=task.created_at.isoformat(),
        updated_at=task.updated_at.isoformat(),
    )


@router.get("", response_model=list[TaskOut])
def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    agent: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[TaskOut]:
    stmt = select(Task).order_by(Task.created_at.desc()).limit(limit)
    if status_filter:
        stmt = stmt.where(Task.status == status_filter)
    if agent:
        stmt = stmt.where(Task.assigned_agent == agent)
    return [_to_out(t) for t in db.scalars(stmt).all()]


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task_endpoint(
    body: TaskCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> TaskOut:
    task = create_task(
        db,
        description=body.description,
        assigned_agent=body.assigned_agent,
        depends_on=body.depends_on,
        priority=body.priority,
        website_key=body.website_key,
        inputs=body.inputs,
        success_criteria=body.success_criteria,
        data_class=body.data_class,
        needs_approval=body.needs_approval,
        actor=principal.username,
    )
    return _to_out(task)


@router.get("/{task_id}", response_model=dict[str, Any])
def get_task_detail(
    task_id: str,
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    steps = db.scalars(
        select(TaskStep).where(TaskStep.task_id == task_id).order_by(TaskStep.step_order.asc())
    ).all()
    checkpoints = db.scalars(
        select(Checkpoint).where(Checkpoint.task_id == task_id).order_by(Checkpoint.seq.asc())
    ).all()
    events = db.scalars(
        select(TaskEvent).where(TaskEvent.task_id == task_id).order_by(TaskEvent.id.asc())
    ).all()
    return {
        "task": _to_out(task).model_dump(),
        "depends_on": list(
            db.scalars(
                select(TaskDependency.depends_on_id).where(TaskDependency.task_id == task_id)
            ).all()
        ),
        "steps": [
            {"step_key": s.step_key, "status": s.status, "attempt_count": s.attempt_count}
            for s in steps
        ],
        "checkpoints": [
            {"seq": c.seq, "step_key": c.step_key, "created_at": c.created_at.isoformat()}
            for c in checkpoints
        ],
        "events": [
            {
                "event_type": e.event_type,
                "from_status": e.from_status,
                "to_status": e.to_status,
                "actor": e.actor,
                "message": e.message,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


@router.patch("/{task_id}", response_model=TaskOut)
def edit_task_endpoint(
    task_id: str,
    body: TaskEditRequest,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> TaskOut:
    try:
        task = edit_task(
            db,
            task_id,
            description=body.description,
            priority=body.priority,
            inputs=body.inputs,
            actor=principal.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _to_out(task)


def _control(
    task_id: str,
    target: TaskStatus,
    principal: AuthenticatedPrincipal,
    db: Session,
    reason: str,
) -> TaskOut:
    try:
        task = transition_task(db, task_id, target.value, actor=principal.username, reason=reason)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (InvalidTransitionError, EvidenceRequiredError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _to_out(task)


@router.post("/{task_id}/pause", response_model=TaskOut)
def pause_task(
    task_id: str,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> TaskOut:
    return _control(task_id, TaskStatus.PAUSED, principal, db, "Paused by operator")


@router.post("/{task_id}/resume", response_model=TaskOut)
def resume_task(
    task_id: str,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> TaskOut:
    return _control(task_id, TaskStatus.RETRYING, principal, db, "Resumed by operator")


@router.post("/{task_id}/cancel", response_model=TaskOut)
def cancel_task(
    task_id: str,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> TaskOut:
    return _control(task_id, TaskStatus.CANCELLED, principal, db, "Cancelled by operator")


@router.post("/{task_id}/retry", response_model=TaskOut)
def retry_task(
    task_id: str,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> TaskOut:
    return _control(task_id, TaskStatus.RETRYING, principal, db, "Retry requested by operator")
