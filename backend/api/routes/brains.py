"""API routes for Brains registry, real usage/cache stats, and budgets."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.api.deps import get_cache, get_current_principal, get_db_session, require_owner_csrf
from backend.brains.budgets import upsert_budget
from backend.brains.cache_policy import get_cache_stats, invalidate_response_cache
from backend.cache.base import CacheBackend
from backend.database.models import Budget, LLMCall, ModelRecord, Provider
from backend.security.audit import record_audit
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/brains", tags=["brains"])


class ToggleProviderBody(BaseModel):
    enabled: bool


class BudgetUpsertBody(BaseModel):
    scope: str = Field(pattern="^(day|agent|provider|task)$")
    scope_key: str = Field(min_length=1, max_length=128)
    token_limit: int = Field(ge=0)
    usd_limit: float = Field(default=0.0, ge=0.0)


@router.get("", response_model=dict[str, Any])
def get_brains_overview(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    providers = db.scalars(select(Provider).order_by(Provider.id.asc())).all()
    models = db.scalars(select(ModelRecord).order_by(ModelRecord.id.asc())).all()

    usage_rows = db.execute(
        select(
            LLMCall.provider_id,
            func.count(LLMCall.id),
            func.coalesce(func.sum(LLMCall.prompt_tokens + LLMCall.completion_tokens), 0),
            func.coalesce(func.sum(LLMCall.cost_usd), 0.0),
        ).group_by(LLMCall.provider_id)
    ).all()
    usage_by_provider = {
        str(r[0]): {"calls": int(r[1]), "tokens": int(r[2]), "cost_usd": float(r[3])}
        for r in usage_rows
    }

    return {
        "providers": [
            {
                "id": p.id,
                "name": p.name,
                "kind": p.kind,
                "enabled": p.enabled,
                "status": p.status,
                "data_use_policy": p.data_use_policy,
                "allows_personal_data": p.allows_personal_data,
                "masked_key": (p.metadata_json or {}).get("masked_key", ""),
                "checked_date": (p.metadata_json or {}).get("checked_date"),
                "cooldown_until": p.cooldown_until.isoformat() if p.cooldown_until else None,
                "last_success_at": p.last_success_at.isoformat() if p.last_success_at else None,
                "last_error": p.last_error,
                "usage": usage_by_provider.get(p.id, {"calls": 0, "tokens": 0, "cost_usd": 0.0}),
            }
            for p in providers
        ],
        "models": [
            {
                "id": m.id,
                "provider_id": m.provider_id,
                "name": m.name,
                "tier": m.tier,
                "capabilities": m.capabilities,
                "context_window": m.context_window if m.context_window is not None else "unknown",
                "input_cost_per_1k": (
                    m.input_cost_per_1k if m.input_cost_per_1k is not None else "unknown"
                ),
                "output_cost_per_1k": (
                    m.output_cost_per_1k if m.output_cost_per_1k is not None else "unknown"
                ),
                "free_tier_info": m.free_tier_info,
                "checked_date": m.checked_date,
                "enabled": m.enabled,
            }
            for m in models
        ],
        "cache_stats": get_cache_stats(db),
    }


@router.post("/{provider_id}/toggle", response_model=dict[str, Any])
def toggle_provider(
    provider_id: str,
    body: ToggleProviderBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    row = db.get(Provider, provider_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Provider '{provider_id}' not found.")
    row.enabled = body.enabled
    db.flush()
    record_audit(
        db,
        category="brain",
        action="provider_toggled",
        actor=principal.username,
        target_type="provider",
        target_id=provider_id,
        details={"enabled": body.enabled},
    )
    return {"id": row.id, "enabled": row.enabled}


@router.post("/{provider_id}/test", response_model=dict[str, Any])
def test_provider(
    provider_id: str,
    _principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    """Run a non-billable connectivity check for a provider."""
    row = db.get(Provider, provider_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Provider '{provider_id}' not found.")
    if row.status != "READY":
        return {"id": provider_id, "ok": False, "detail": f"Status is {row.status}."}
    if row.kind == "ollama_local":
        base_url = str((row.metadata_json or {}).get("default_base_url") or "http://127.0.0.1:11434")
        try:
            resp = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=3.0)
            ok = resp.status_code == 200
            return {
                "id": provider_id,
                "ok": ok,
                "detail": "Local Ollama reachable" if ok else f"HTTP {resp.status_code}",
            }
        except Exception as exc:
            return {"id": provider_id, "ok": False, "detail": f"Unreachable: {exc}"}
    return {
        "id": provider_id,
        "ok": True,
        "detail": "Credentials present (skipped live billable call to protect quota).",
    }


@router.get("/budgets", response_model=list[dict[str, Any]])
def list_budgets(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = db.scalars(select(Budget).order_by(Budget.scope.asc(), Budget.scope_key.asc())).all()
    return [
        {
            "scope": b.scope,
            "scope_key": b.scope_key,
            "token_limit": b.token_limit,
            "tokens_used": b.tokens_used,
            "usd_limit": b.usd_limit,
            "usd_used": b.usd_used,
        }
        for b in rows
    ]


@router.post("/budgets", response_model=dict[str, Any])
def set_budget(
    body: BudgetUpsertBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    row = upsert_budget(
        db,
        scope=body.scope,
        scope_key=body.scope_key,
        token_limit=body.token_limit,
        usd_limit=body.usd_limit,
    )
    record_audit(
        db,
        category="budget",
        action="budget_updated",
        actor=principal.username,
        target_type="budget",
        target_id=row.id,
        details=body.model_dump(),
    )
    return {
        "scope": row.scope,
        "scope_key": row.scope_key,
        "token_limit": row.token_limit,
        "usd_limit": row.usd_limit,
    }


@router.post("/cache/invalidate", response_model=dict[str, Any])
def clear_response_cache(
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
    cache: CacheBackend = Depends(get_cache),
) -> dict[str, Any]:
    cleared = invalidate_response_cache(db, cache)
    record_audit(
        db,
        category="cache",
        action="response_cache_invalidated",
        actor=principal.username,
        details={"cleared_entries": cleared},
    )
    return {"cleared": cleared}
