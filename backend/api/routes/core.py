"""External action ledger, schedules, and audit log routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.actions.ledger import resolve_unknown_action
from backend.api.deps import (
    get_app_settings,
    get_current_principal,
    get_db_session,
    require_owner_csrf,
)
from backend.core.config import Settings
from backend.core.errors import LedgerError
from backend.database.models import AuditLog, ExternalAction, Schedule
from backend.orchestration.scheduler import resolve_missed_schedule
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api", tags=["core"])


class ResolveUnknownBody(BaseModel):
    confirmed: bool
    receipt_id: str | None = None
    note: str = ""


class ResolveScheduleBody(BaseModel):
    run_now: bool


@router.get("/actions", response_model=list[dict[str, Any]])
def list_actions(
    status_filter: str | None = Query(default=None, alias="status"),
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(ExternalAction).order_by(ExternalAction.created_at.desc()).limit(200)
    if status_filter:
        stmt = stmt.where(ExternalAction.status == status_filter)
    return [
        {
            "id": a.id,
            "task_id": a.task_id,
            "approval_id": a.approval_id,
            "action_type": a.action_type,
            "target": a.target,
            "idempotency_key": a.idempotency_key,
            "status": a.status,
            "attempts": a.attempts,
            "receipt_id": a.receipt_id,
            "error_text": a.error_text,
            "created_at": a.created_at.isoformat(),
        }
        for a in db.scalars(stmt).all()
    ]


@router.post("/actions/{action_id}/resolve", response_model=dict[str, Any])
def resolve_action(
    action_id: str,
    body: ResolveUnknownBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        act = resolve_unknown_action(
            db,
            action_id=action_id,
            confirmed=body.confirmed,
            operator=principal.username,
            receipt_id=body.receipt_id,
            note=body.note,
        )
    except LedgerError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"id": act.id, "status": act.status, "receipt_id": act.receipt_id}


@router.get("/schedules", response_model=list[dict[str, Any]])
def list_schedules(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = db.scalars(select(Schedule).order_by(Schedule.name.asc())).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "kind": s.kind,
            "missed_run_policy": s.missed_run_policy,
            "enabled": s.enabled,
            "needs_operator_decision": s.needs_operator_decision,
            "last_run_at": s.last_run_at.isoformat() if s.last_run_at else None,
            "next_run_at": s.next_run_at.isoformat() if s.next_run_at else None,
        }
        for s in rows
    ]


@router.post("/schedules/{schedule_id}/resolve-missed", response_model=dict[str, Any])
def resolve_missed(
    schedule_id: str,
    body: ResolveScheduleBody,
    _principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    try:
        s = resolve_missed_schedule(
            db, schedule_id=schedule_id, run_now=body.run_now, tz_name=settings.timezone
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": s.id, "name": s.name, "needs_operator_decision": s.needs_operator_decision}


@router.get("/audit", response_model=list[dict[str, Any]])
def list_audit_log(
    category: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if category:
        stmt = stmt.where(AuditLog.category == category)
    return [
        {
            "id": row.id,
            "category": row.category,
            "action": row.action,
            "actor": row.actor,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "details": row.details_json,
            "created_at": row.created_at.isoformat(),
        }
        for row in db.scalars(stmt).all()
    ]
