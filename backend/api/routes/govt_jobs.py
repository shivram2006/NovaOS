"""API routes for Government Job Intelligence agent (Part H6)."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.agents.govt_jobs.engine import (
    compute_deadline_reminders,
    evaluate_eligibility,
    load_govt_boards,
)
from backend.agents.govt_jobs.types import CandidateProfile, GovtNotice
from backend.api.deps import get_current_principal
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/jobs/govt", tags=["govt_jobs"])


class GovtEvalBody(BaseModel):
    notices: list[GovtNotice]
    candidate: CandidateProfile
    today: date = Field(default_factory=date.today)


@router.get("/boards", response_model=list[dict[str, object]])
def list_boards(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> list[dict[str, object]]:
    return load_govt_boards()


@router.post("/evaluate", response_model=dict[str, Any])
def evaluate_govt_notices(
    body: GovtEvalBody,
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> dict[str, Any]:
    results = [
        evaluate_eligibility(n, body.candidate).model_dump(mode="json") for n in body.notices
    ]
    reminders = [
        r.model_dump(mode="json")
        for r in compute_deadline_reminders(body.notices, today=body.today)
    ]
    return {"results": results, "reminders": reminders}
