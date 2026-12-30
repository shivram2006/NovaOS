"""API routes for Freelance Business Development agent (H1) and Application Tracker."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.actions.approvals import create_approval
from backend.agents.freelance.adapters import FreelancerAdapter, UpworkAdapter
from backend.agents.freelance.engine import draft_proposal, rank_projects
from backend.agents.freelance.types import FreelanceProject, OperatorFreelanceProfile
from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.database.models import Application
from backend.orchestration.task_engine import create_task
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/freelance", tags=["freelance"])

VALID_TRACKER_STATUSES = frozenset(
    {"DRAFT", "AWAITING_APPROVAL", "SUBMITTED", "REPLIED", "WON", "LOST"}
)


class AnalyzeBody(BaseModel):
    projects: list[FreelanceProject]
    operator_profile: OperatorFreelanceProfile
    top_n_matches: int = Field(default=5, ge=1, le=20)
    top_n_proposals: int = Field(default=3, ge=0, le=10)
    create_tracker_entries: bool = True


class StatusUpdateBody(BaseModel):
    status: str
    receipt_id: str | None = None


@router.get("/platforms", response_model=list[dict[str, str]])
def list_platforms(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> list[dict[str, str]]:
    return [
        {
            "platform": "freelancer",
            "mode": "Official REST API",
            "status": FreelancerAdapter().status,
        },
        {
            "platform": "upwork",
            "mode": "Official GraphQL API / MCP",
            "status": UpworkAdapter().status,
        },
        {"platform": "fiverr_manual", "mode": "Manual brief input only", "status": "READY"},
    ]


@router.post("/analyze", response_model=dict[str, Any])
def analyze_projects(
    body: AnalyzeBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    matches, scams = rank_projects(
        body.projects, body.operator_profile, top_n=body.top_n_matches
    )
    proposals = [
        draft_proposal(m, body.operator_profile) for m in matches[: body.top_n_proposals]
    ]

    created_apps: list[str] = []
    created_approvals: list[str] = []
    if body.create_tracker_entries:
        for prop in proposals:
            if not prop.valid:
                continue
            task = create_task(
                db,
                description=f"Freelance proposal: {prop.title}",
                assigned_agent="freelance",
                data_class="INTERNAL",
                needs_approval=True,
                actor=principal.username,
            )
            ap = create_approval(
                db,
                task_id=task.id,
                action_type="proposal",
                recipient=prop.platform,
                account="operator",
                reason=prop.bid_reasoning,
                payload=prop.model_dump(),
                actor=principal.username,
            )
            app_row = Application(
                kind="freelance_bid",
                platform=prop.platform,
                title=prop.title,
                company_or_client=prop.platform,
                url=prop.url,
                status="AWAITING_APPROVAL",
                details_json={
                    "project_id": prop.project_id,
                    "suggested_bid_usd": prop.suggested_bid_usd,
                    "timeline_days": prop.timeline_days,
                    "approval_id": ap.id,
                    "task_id": task.id,
                    "proposal_body": prop.body,
                },
            )
            db.add(app_row)
            db.flush()
            created_apps.append(app_row.id)
            created_approvals.append(ap.id)

    return {
        "ranked_matches": [m.model_dump() for m in matches],
        "scam_flagged": [s.model_dump() for s in scams],
        "proposals": [p.model_dump() for p in proposals],
        "tracker_application_ids": created_apps,
        "approval_ids": created_approvals,
    }


@router.get("/tracker", response_model=dict[str, Any])
def get_tracker(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    rows = db.scalars(
        select(Application)
        .where(Application.kind == "freelance_bid")
        .order_by(Application.created_at.desc())
        .limit(200)
    ).all()
    submitted = sum(1 for r in rows if r.status in {"SUBMITTED", "REPLIED", "WON", "LOST"})
    won = sum(1 for r in rows if r.status == "WON")
    replied = sum(1 for r in rows if r.status in {"REPLIED", "WON"})
    win_rate = round((won / submitted) * 100.0, 1) if submitted > 0 else 0.0
    return {
        "stats": {
            "total": len(rows),
            "submitted": submitted,
            "replied": replied,
            "won": won,
            "win_rate_pct": win_rate,
        },
        "items": [
            {
                "id": r.id,
                "platform": r.platform,
                "title": r.title,
                "url": r.url,
                "status": r.status,
                "receipt_id": r.receipt_id,
                "details": r.details_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.patch("/tracker/{app_id}/status", response_model=dict[str, Any])
def update_tracker_status(
    app_id: str,
    body: StatusUpdateBody,
    _principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    status_val = body.status.upper()
    if status_val not in VALID_TRACKER_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status '{status_val}'. Allowed: {sorted(VALID_TRACKER_STATUSES)}.",
        )
    row = db.get(Application, app_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Application not found.")
    row.status = status_val
    if body.receipt_id:
        row.receipt_id = body.receipt_id
    db.flush()
    return {"id": row.id, "status": row.status, "receipt_id": row.receipt_id}
