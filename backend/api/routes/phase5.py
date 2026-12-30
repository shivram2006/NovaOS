"""API routes for Memory store, First-Run Setup profile fields, and Tools catalog (Part G)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.database.models import ProfileField
from backend.memory.store import (
    MemoryPolicyError,
    add_memory,
    delete_memory,
    export_memories,
    search_memories,
    update_memory,
)
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api", tags=["phase5"])

# Required profile keys per specialist agent (Part G5).
REQUIRED_PROFILE_FIELDS: dict[str, list[str]] = {
    "resume": ["master_resume", "skills", "education", "experience"],
    "freelance": ["freelance_rates", "min_budget", "portfolio"],
    "private_jobs": ["job_roles", "salary_expectation", "job_location"],
    "govt_jobs": ["dob", "category", "qualifications"],
    "social_media": ["brand_codesarthi", "brand_codingnovas"],
    "leads": ["services", "business_details"],
    "chief_of_staff": ["working_hours", "timezone", "daily_limits"],
}


class MemoryCreateBody(BaseModel):
    category: str = Field(min_length=1)
    content: str = Field(min_length=1)
    source: str = "operator"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    data_class: str = "INTERNAL"


class MemoryUpdateBody(BaseModel):
    content: str | None = None
    confirmed: bool | None = None


class ProfileFieldsBody(BaseModel):
    fields: dict[str, Any]
    category: str = "setup"


@router.get("/memory", response_model=list[dict[str, Any]])
def list_memory(
    q: str = Query(default=""),
    category: str | None = Query(default=None),
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = search_memories(db, q, category=category)
    return [
        {
            "id": r.id,
            "category": r.category,
            "content": r.content,
            "source": r.source,
            "confidence": r.confidence,
            "data_class": r.data_class,
            "confirmed": r.confirmed,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/memory", response_model=dict[str, Any], status_code=201)
def create_memory_endpoint(
    body: MemoryCreateBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        r = add_memory(
            db,
            category=body.category,
            content=body.content,
            source=body.source if body.source != "operator" else principal.username
            if principal.role != "owner"
            else body.source,
            confidence=body.confidence,
            data_class=body.data_class,
        )
    except (ValueError, MemoryPolicyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": r.id, "category": r.category, "confirmed": r.confirmed}


@router.patch("/memory/{memory_id}", response_model=dict[str, Any])
def patch_memory_endpoint(
    memory_id: str,
    body: MemoryUpdateBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        r = update_memory(
            db,
            memory_id,
            content=body.content,
            confirmed=body.confirmed,
            actor="operator" if principal.role == "owner" else principal.username,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MemoryPolicyError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"id": r.id, "content": r.content, "confirmed": r.confirmed}


@router.delete("/memory/{memory_id}", status_code=204)
def delete_memory_endpoint(
    memory_id: str,
    _principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> None:
    try:
        delete_memory(db, memory_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/memory/export", response_model=list[dict[str, Any]])
def export_memory_endpoint(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    return export_memories(db)


@router.get("/setup/profile", response_model=dict[str, Any])
def get_setup_profile(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    rows = db.scalars(select(ProfileField)).all()
    values = {r.key: r.value_json for r in rows}
    missing: dict[str, list[str]] = {}
    for agent, req_keys in REQUIRED_PROFILE_FIELDS.items():
        absent = [k for k in req_keys if not values.get(k)]
        if absent:
            missing[agent] = absent
    return {"fields": values, "missing_by_agent": missing}


@router.post("/setup/profile", response_model=dict[str, Any])
def save_setup_profile(
    body: ProfileFieldsBody,
    _principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    for key, val in body.fields.items():
        existing = db.get(ProfileField, key)
        if existing is None:
            db.add(
                ProfileField(key=key, category=body.category, value_json=val, source="operator")
            )
        else:
            existing.value_json = val
            existing.source = "operator"
    db.flush()
    return {"saved": sorted(body.fields.keys())}
