"""Chief of Staff, agents, recipes, and daily report API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.agents.registry import discover_manifests
from backend.api.deps import get_cache, get_current_principal, get_db_session, require_owner_csrf
from backend.cache.base import CacheBackend
from backend.orchestration.chief_of_staff import enqueue_plan, plan_instruction
from backend.orchestration.plan_validator import ExecutionPlan
from backend.orchestration.recipes import load_recipes, serialize_recipes_summary
from backend.orchestration.reports import build_daily_report
from backend.security.audit import record_audit
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api", tags=["chief"])


class PlanRequestBody(BaseModel):
    instruction: str = Field(min_length=1)


@router.post("/chief/plan", response_model=dict[str, Any])
def create_plan_endpoint(
    body: PlanRequestBody,
    request: Request,
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
    cache: CacheBackend = Depends(get_cache),
) -> dict[str, Any]:
    gateway = getattr(request.app.state, "brain_gateway", None)
    plan, validation = plan_instruction(body.instruction, db=db, cache=cache, gateway=gateway)
    return {
        "plan": plan.model_dump(),
        "estimated_model_calls": plan.estimated_model_calls,
        "validation": validation.model_dump(),
    }


@router.post("/chief/execute", response_model=dict[str, Any])
def execute_plan_endpoint(
    plan: ExecutionPlan,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        tasks = enqueue_plan(db, plan, actor=principal.username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        db,
        category="chief",
        action="plan_enqueued",
        actor=principal.username,
        details={"task_count": len(tasks), "goal": plan.goal[:120]},
    )
    return {
        "enqueued_count": len(tasks),
        "task_ids": [t.id for t in tasks],
    }


@router.get("/chief/report/daily", response_model=dict[str, Any])
def daily_report_endpoint(
    lookback_hours: int = Query(default=24, ge=1, le=720),
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    return build_daily_report(db, lookback_hours=lookback_hours)


@router.get("/agents", response_model=list[dict[str, Any]])
def list_agents_endpoint(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> list[dict[str, Any]]:
    manifests = discover_manifests()
    return [m.model_dump() for m in manifests.values()]


@router.get("/recipes", response_model=list[dict[str, Any]])
def list_recipes_endpoint(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> list[dict[str, Any]]:
    return serialize_recipes_summary(load_recipes())
