"""Approval centre API routes (Part D3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.actions.approvals import (
    approve,
    approve_batch_selected,
    create_approval,
    edit_approval_payload,
    reject,
)
from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.core.errors import ApprovalError
from backend.database.models import Approval
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


class DecisionBody(BaseModel):
    note: str = ""


class EditPayloadBody(BaseModel):
    payload: dict[str, Any]


class BatchApproveBody(BaseModel):
    approval_ids: list[str] = Field(min_length=1)
    note: str = ""


class CreateApprovalBody(BaseModel):
    task_id: str = Field(min_length=1)
    action_type: str = Field(min_length=1, max_length=64)
    recipient: str = ""
    account: str = ""
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    reason: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)


def _out(a: Approval) -> dict[str, Any]:
    return {
        "id": a.id,
        "task_id": a.task_id,
        "batch_id": a.batch_id,
        "action_type": a.action_type,
        "recipient": a.recipient,
        "account": a.account,
        "estimated_cost_usd": a.estimated_cost_usd,
        "reason": a.reason,
        "evidence": a.evidence_json,
        "payload": a.payload_json,
        "payload_hash": a.payload_hash,
        "status": a.status,
        "auto_approved": a.auto_approved,
        "expires_at": a.expires_at.isoformat(),
        "decided_by": a.decided_by,
        "decided_at": a.decided_at.isoformat() if a.decided_at else None,
    }


@router.get("", response_model=list[dict[str, Any]])
def list_approvals(
    status_filter: str | None = Query(default=None, alias="status"),
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(Approval).order_by(Approval.created_at.desc()).limit(200)
    if status_filter:
        stmt = stmt.where(Approval.status == status_filter)
    return [_out(a) for a in db.scalars(stmt).all()]


@router.post("", response_model=dict[str, Any], status_code=201)
def create_one(
    body: CreateApprovalBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    row = create_approval(
        db,
        task_id=body.task_id,
        action_type=body.action_type,
        payload=body.payload,
        recipient=body.recipient,
        account=body.account,
        estimated_cost_usd=body.estimated_cost_usd,
        reason=body.reason,
        actor=principal.username,
    )
    return _out(row)


@router.post("/{approval_id}/approve", response_model=dict[str, Any])
def approve_one(
    approval_id: str,
    body: DecisionBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        return _out(approve(db, approval_id, operator=principal.username, note=body.note))
    except ApprovalError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{approval_id}/reject", response_model=dict[str, Any])
def reject_one(
    approval_id: str,
    body: DecisionBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        return _out(reject(db, approval_id, operator=principal.username, note=body.note))
    except ApprovalError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.patch("/{approval_id}", response_model=dict[str, Any])
def edit_one(
    approval_id: str,
    body: EditPayloadBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        return _out(
            edit_approval_payload(
                db, approval_id, new_payload=body.payload, operator=principal.username
            )
        )
    except ApprovalError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/batch-approve", response_model=list[dict[str, Any]])
def batch_approve(
    body: BatchApproveBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    try:
        rows = approve_batch_selected(
            db, approval_ids=body.approval_ids, operator=principal.username, note=body.note
        )
        return [_out(a) for a in rows]
    except ApprovalError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
