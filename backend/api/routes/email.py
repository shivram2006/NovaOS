"""API routes for Email Management agent (Part H8)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.actions.approvals import create_approval
from backend.agents.email.adapters import get_email_providers_status
from backend.agents.email.engine import triage_mailbox
from backend.agents.email.types import EmailMessage, FollowUpItem
from backend.agents.leads.crm import add_suppression
from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.orchestration.task_engine import create_task
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/email", tags=["email"])


class EmailTriageBody(BaseModel):
    messages: list[EmailMessage]
    followups: list[FollowUpItem] = Field(default_factory=list)
    safe_attachments: list[str] = Field(default_factory=list)
    persist_opt_outs: bool = True


class DraftApproveBody(BaseModel):
    to: str = Field(min_length=3, max_length=255)
    subject: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1)
    attachments: list[str] = Field(default_factory=list)
    provider: str = "gmail"


@router.get("/status", response_model=list[dict[str, Any]])
def email_providers_status(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> list[dict[str, Any]]:
    return [
        {
            "provider": s.provider,
            "configured": s.configured,
            "status": s.status,
            "missing_env": s.missing_env,
            "default_scopes": s.default_scopes,
            "send_scope": s.send_scope,
        }
        for s in get_email_providers_status()
    ]


@router.post("/triage", response_model=dict[str, Any])
def triage_emails(
    body: EmailTriageBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    result = triage_mailbox(
        body.messages,
        followups=body.followups,
        safe_attachments=body.safe_attachments,
    )
    if body.persist_opt_outs:
        for sender in result["opt_out_senders"]:
            add_suppression(
                db,
                channel="email",
                value=sender,
                reason="email_opt_out",
                actor=principal.username,
            )
    return result


@router.post("/drafts/request-approval", response_model=dict[str, Any])
def request_email_send_approval(
    body: DraftApproveBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    recipient = body.to.strip().lower()
    payload: dict[str, Any] = {
        "provider": body.provider,
        "to": recipient,
        "subject": body.subject,
        "body": body.body,
        "attachments": body.attachments,
    }
    task = create_task(
        db,
        description=f"Send approved email to {recipient}: {body.subject}",
        assigned_agent="email",
        data_class="PERSONAL",
        needs_approval=True,
        actor=principal.username,
    )
    ap = create_approval(
        db,
        task_id=task.id,
        action_type="email_send",
        recipient=recipient,
        account=body.provider,
        reason="Review recipient, subject, body, and attachments before sending email",
        payload=payload,
        actor=principal.username,
    )
    return {"task_id": task.id, "approval_id": ap.id, "status": ap.status}
