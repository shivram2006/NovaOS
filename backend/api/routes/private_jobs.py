"""API routes for Private and Remote Job Hunter agent (Part H5)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.actions.approvals import create_approval
from backend.agents.private_jobs.engine import build_application_package, filter_and_rank_jobs
from backend.agents.private_jobs.types import JobListing, JobPreferences
from backend.agents.resume.types import MasterResume
from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.database.models import Application
from backend.orchestration.task_engine import create_task
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/jobs/private", tags=["private_jobs"])


class JobAnalyzeBody(BaseModel):
    listings: list[JobListing]
    preferences: JobPreferences = Field(default_factory=JobPreferences)
    master_resume: MasterResume | None = None


@router.post("/analyze", response_model=dict[str, Any])
def analyze_private_jobs(
    body: JobAnalyzeBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    ranked, scams, dup_count = filter_and_rank_jobs(body.listings, body.preferences)
    pkg = None
    approval_id = None
    application_id = None

    if ranked and body.master_resume is not None:
        pkg_obj = build_application_package(ranked[0], body.master_resume)
        pkg = pkg_obj.model_dump()
        task = create_task(
            db,
            description=f"Job application: {pkg_obj.company} - {pkg_obj.title}",
            assigned_agent="private_jobs",
            data_class="PERSONAL",
            needs_approval=True,
            actor=principal.username,
        )
        ap = create_approval(
            db,
            task_id=task.id,
            action_type="application",
            recipient=pkg_obj.company,
            account="operator",
            reason="Review tailored resume & answers before submitting job application",
            payload=pkg,
            actor=principal.username,
        )
        app_row = Application(
            kind="private_job",
            platform=ranked[0].listing.source,
            title=pkg_obj.title,
            company_or_client=pkg_obj.company,
            url=pkg_obj.url,
            status="AWAITING_APPROVAL",
            details_json={"approval_id": ap.id, "task_id": task.id},
        )
        db.add(app_row)
        db.flush()
        approval_id = ap.id
        application_id = app_row.id

    return {
        "ranked_jobs": [r.model_dump() for r in ranked],
        "scam_flagged": [s.model_dump() for s in scams],
        "duplicate_count": dup_count,
        "application_package": pkg,
        "approval_id": approval_id,
        "application_id": application_id,
    }


@router.get("/tracker", response_model=list[dict[str, Any]])
def list_private_job_tracker(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Application)
        .where(Application.kind == "private_job")
        .order_by(Application.created_at.desc())
        .limit(200)
    ).all()
    return [
        {
            "id": r.id,
            "platform": r.platform,
            "company": r.company_or_client,
            "title": r.title,
            "status": r.status,
            "url": r.url,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
