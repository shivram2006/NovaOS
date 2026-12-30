"""API routes for Deep Research agent (Part H3) and Research Library."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agents.research.engine import build_report
from backend.agents.research.exporters import export_report
from backend.agents.research.types import ResearchClaim, ResearchSource
from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.database.models import Artifact
from backend.orchestration.task_engine import create_task
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/research", tags=["research"])


class ResearchRunBody(BaseModel):
    topic: str = Field(min_length=1)
    questions: list[str] = Field(default_factory=list)
    sources: list[ResearchSource] = Field(default_factory=list)
    claims: list[ResearchClaim] = Field(default_factory=list)
    export_formats: list[str] = Field(default_factory=lambda: ["pdf", "docx", "xlsx", "csv"])


@router.post("/build", response_model=dict[str, Any])
def build_and_export_research(
    body: ResearchRunBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    report = build_report(
        topic=body.topic,
        sources=body.sources,
        claims=body.claims,
        questions=body.questions or None,
    )
    exports = export_report(report, formats=tuple(body.export_formats))
    task = create_task(
        db,
        description=f"Deep research: {body.topic}",
        assigned_agent="research",
        data_class="PUBLIC",
        actor=principal.username,
    )
    artifact_ids: list[str] = []
    for fmt, path in exports.items():
        row = Artifact(
            task_id=task.id,
            kind=f"research_{fmt}",
            name=f"{body.topic} ({fmt.upper()})",
            storage_path=path,
            metadata_json={
                "topic": body.topic,
                "source_count": len(report.sources),
                "claim_count": len(report.claims),
                "confidence": report.overall_confidence,
            },
        )
        db.add(row)
        db.flush()
        artifact_ids.append(row.id)

    return {
        "report": report.model_dump(),
        "exports": exports,
        "artifact_ids": artifact_ids,
    }


@router.get("/library", response_model=list[dict[str, Any]])
def list_research_library(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Artifact)
        .where(Artifact.kind.like("research_%"))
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
