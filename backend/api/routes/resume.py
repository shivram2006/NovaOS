"""API routes for Resume and Career Documents agent (Part H4)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agents.resume.engine import export_resume_documents, tailor_resume
from backend.agents.resume.types import MasterResume
from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.database.models import Artifact
from backend.orchestration.task_engine import create_task
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/resume", tags=["resume"])


class TailorRequestBody(BaseModel):
    master_resume: MasterResume
    job_description: str = Field(min_length=1)
    job_title: str = Field(min_length=1)
    company: str = Field(min_length=1)


@router.post("/tailor", response_model=dict[str, Any])
def tailor_endpoint(
    body: TailorRequestBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    tailored = tailor_resume(
        body.master_resume,
        job_description=body.job_description,
        target_title=body.job_title,
        target_company=body.company,
    )
    if not tailored.valid:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported facts blocked: {tailored.validation_errors}",
        )
    exports = export_resume_documents(tailored)
    task = create_task(
        db,
        description=f"Tailor resume: {body.company} - {body.job_title}",
        assigned_agent="resume",
        data_class="PERSONAL",
        actor=principal.username,
    )
    artifact_ids: list[str] = []
    for fmt, path in exports.items():
        row = Artifact(
            task_id=task.id,
            kind=f"resume_{fmt}",
            name=f"{body.company} {body.job_title} ({fmt.upper()})",
            storage_path=path,
            metadata_json={
                "company": body.company,
                "title": body.job_title,
                "matched_skills": tailored.matched_skills,
                "missing_skills": tailored.missing_skills,
            },
        )
        db.add(row)
        db.flush()
        artifact_ids.append(row.id)

    return {
        "tailored": tailored.model_dump(),
        "exports": exports,
        "artifact_ids": artifact_ids,
    }


@router.get("/artifacts", response_model=list[dict[str, Any]])
def list_resume_artifacts(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Artifact)
        .where(Artifact.kind.like("resume_%"))
        .order_by(Artifact.created_at.desc())
        .limit(200)
    ).all()
    return [
        {
            "id": r.id,
            "kind": r.kind,
            "name": r.name,
            "storage_path": r.storage_path,
            "metadata": r.metadata_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
