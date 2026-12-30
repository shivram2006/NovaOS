"""API routes for Lead Generation and CRM agent (Part H7)."""

from __future__ import annotations

import base64
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.actions.approvals import create_approval
from backend.agents.leads.crm import (
    add_suppression,
    count_first_contacts_today,
    get_suppressed_set,
    persist_leads_to_crm,
)
from backend.agents.leads.engine import (
    clean_and_deduplicate_leads,
    parse_csv_rows,
    parse_excel_rows,
    qualify_and_draft_outreach,
)
from backend.agents.leads.types import DEFAULT_DAILY_FIRST_CONTACT_LIMIT, OutreachChannel
from backend.agents.leads.whatsapp_adapter import get_whatsapp_status
from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.database.models import Company, Contact, Outreach, SuppressionEntry
from backend.orchestration.task_engine import create_task
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/leads", tags=["leads"])


class LeadsImportBody(BaseModel):
    rows: list[dict[str, Any]] = Field(default_factory=list)
    csv_text: str | None = None
    excel_base64: str | None = None
    channel: OutreachChannel = "email"
    daily_limit: int = Field(default=DEFAULT_DAILY_FIRST_CONTACT_LIMIT, ge=1, le=50)
    persist: bool = True
    create_approvals: bool = True


class SuppressionBody(BaseModel):
    channel: OutreachChannel = "email"
    value: str = Field(min_length=3, max_length=255)
    reason: str = "opt_out"


@router.post("/import", response_model=dict[str, Any])
def import_leads(
    body: LeadsImportBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    raw_rows = list(body.rows)
    if not raw_rows and body.csv_text:
        raw_rows = parse_csv_rows(body.csv_text)
    elif not raw_rows and body.excel_base64:
        try:
            raw_bytes = base64.b64decode(body.excel_base64)
            raw_rows = parse_excel_rows(raw_bytes)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid Excel payload: {exc}") from exc

    imported = clean_and_deduplicate_leads(raw_rows)
    suppressed = get_suppressed_set(db, channel=body.channel)
    used_today = count_first_contacts_today(db) if body.persist else 0
    qualified, drafts, skipped = qualify_and_draft_outreach(
        imported.cleaned_leads,
        daily_limit=body.daily_limit,
        already_contacted_today=used_today,
        suppressed_values=suppressed,
        channel=body.channel,
    )

    approval_ids: list[str] = []
    if body.persist and qualified:
        persisted = persist_leads_to_crm(db, qualified, drafts)
        if body.create_approvals:
            for contact, outreach in persisted:
                target = (
                    (contact.phone or "") if body.channel == "whatsapp" else (contact.email or "")
                )
                task = create_task(
                    db,
                    description=f"Outreach draft ({body.channel}): {contact.name}",
                    assigned_agent="leads",
                    data_class="PERSONAL",
                    needs_approval=True,
                    actor=principal.username,
                )
                ap = create_approval(
                    db,
                    task_id=task.id,
                    action_type=f"outreach_{body.channel}",
                    recipient=target,
                    account="operator",
                    reason="Review personalised first-contact draft (opt-out included)",
                    payload={
                        "outreach_id": outreach.id,
                        "contact_id": contact.id,
                        "channel": body.channel,
                        "recipient": target,
                        "body": outreach.body,
                    },
                    actor=principal.username,
                )
                approval_ids.append(ap.id)

    return {
        "import_summary": imported.model_dump(exclude={"cleaned_leads"}),
        "qualified_leads": [q.model_dump() for q in qualified],
        "drafts": [d.model_dump() for d in drafts],
        "skipped": skipped,
        "approval_ids": approval_ids,
        "used_today": used_today,
        "daily_limit": body.daily_limit,
    }


@router.get("", response_model=list[dict[str, Any]])
def list_leads(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    suppressed_email = get_suppressed_set(db, channel="email")
    suppressed_wa = get_suppressed_set(db, channel="whatsapp")
    contacts = db.scalars(select(Contact).order_by(Contact.created_at.desc()).limit(200)).all()
    items: list[dict[str, Any]] = []
    for c in contacts:
        company = db.get(Company, c.company_id) if c.company_id else None
        outreach_count = len(
            db.scalars(select(Outreach).where(Outreach.contact_id == c.id)).all()
        )
        items.append(
            {
                "id": c.id,
                "name": c.name,
                "company": company.name if company else "",
                "category": company.category if company else "",
                "website": company.website if company else None,
                "email": c.email,
                "phone": c.phone,
                "source": c.source,
                "consent_basis": c.consent_basis,
                "whatsapp_opt_in": c.whatsapp_opt_in,
                "suppressed": bool(
                    (c.email and c.email.lower() in suppressed_email)
                    or (c.phone and c.phone.lower() in suppressed_wa)
                ),
                "outreach_count": outreach_count,
                "details": c.details_json,
            }
        )
    return items


@router.get("/suppression", response_model=list[dict[str, Any]])
def list_suppression(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = db.scalars(select(SuppressionEntry).order_by(SuppressionEntry.created_at.desc())).all()
    return [
        {
            "id": r.id,
            "channel": r.channel,
            "value": r.value,
            "reason": r.reason,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/suppression", response_model=dict[str, Any])
def create_suppression(
    body: SuppressionBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    entry = add_suppression(
        db,
        channel=body.channel,
        value=body.value,
        reason=body.reason,
        actor=principal.username,
    )
    return {
        "id": entry.id,
        "channel": entry.channel,
        "value": entry.value,
        "reason": entry.reason,
    }


@router.get("/whatsapp/status", response_model=dict[str, Any])
def whatsapp_status(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> dict[str, Any]:
    st = get_whatsapp_status()
    return {
        "configured": st.configured,
        "status": st.status,
        "missing_env": st.missing_env,
    }
