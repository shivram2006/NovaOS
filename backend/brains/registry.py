"""Model & provider registry synced from `config/models.yaml` into the database (Part E1)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import PROJECT_ROOT
from backend.database.models import ModelRecord, Provider
from backend.security.secrets import mask_secret

DEFAULT_MODELS_YAML = PROJECT_ROOT / "config" / "models.yaml"


@dataclass(frozen=True)
class ModelCandidate:
    provider_id: str
    provider_name: str
    provider_priority: int
    allows_personal_data: bool
    data_use_policy: str
    model_id: str
    model_name: str
    tier: str
    capabilities: tuple[str, ...]
    input_cost_per_1k: float | None
    output_cost_per_1k: float | None
    free_tier_info: str
    checked_date: str | None


def load_models_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or DEFAULT_MODELS_YAML
    if not cfg_path.is_file():
        return {"providers": [], "models": []}
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else {"providers": [], "models": []}


def resolve_provider_status(spec: dict[str, Any]) -> tuple[str, str]:
    """Return `(status, masked_key)` without ever exposing raw credentials."""
    kind = str(spec.get("kind", ""))
    api_key_env = spec.get("api_key_env")
    if kind == "awaiting_adapter":
        key_val = os.getenv(str(api_key_env), "") if api_key_env else ""
        return "AWAITING_ADAPTER", mask_secret(key_val)
    if not api_key_env:
        return "READY", ""
    key_val = os.getenv(str(api_key_env), "").strip()
    if not key_val:
        return "AWAITING_CONFIGURATION", ""
    return "READY", mask_secret(key_val)


def sync_registry_to_db(db: Session, *, config_path: Path | None = None) -> None:
    """Upsert providers and models from YAML config into DB tables."""
    cfg = load_models_config(config_path)
    providers = cfg.get("providers") or []
    models = cfg.get("models") or []

    configured_ids = {str(spec["id"]) for spec in providers}
    for row in db.scalars(select(Provider)).all():
        if row.id not in configured_ids:
            db.delete(row)
    db.flush()

    for spec in providers:
        pid = str(spec["id"])
        status, masked_key = resolve_provider_status(spec)
        existing = db.get(Provider, pid)
        meta = {
            "base_url_env": spec.get("base_url_env"),
            "default_base_url": spec.get("default_base_url"),
            "api_key_env": spec.get("api_key_env"),
            "masked_key": masked_key,
            "priority": int(spec.get("priority", 100)),
            "free_tier": bool(spec.get("free_tier", False)),
            "checked_date": spec.get("checked_date"),
            "docs_url": spec.get("docs_url"),
        }
        if existing is None:
            db.add(
                Provider(
                    id=pid,
                    name=str(spec["name"]),
                    kind=str(spec["kind"]),
                    enabled=True,
                    status=status,
                    data_use_policy=str(spec.get("data_use_policy", "unknown")),
                    allows_personal_data=bool(spec.get("allows_personal_data", False)),
                    metadata_json=meta,
                )
            )
        else:
            existing.name = str(spec["name"])
            existing.kind = str(spec["kind"])
            existing.status = status
            existing.data_use_policy = str(spec.get("data_use_policy", "unknown"))
            existing.allows_personal_data = bool(spec.get("allows_personal_data", False))
            existing.metadata_json = meta

    db.flush()

    for mspec in models:
        mid = str(mspec["id"])
        existing_m = db.get(ModelRecord, mid)
        if existing_m is None:
            db.add(
                ModelRecord(
                    id=mid,
                    provider_id=str(mspec["provider_id"]),
                    name=str(mspec["name"]),
                    tier=str(mspec.get("tier", "mid")),
                    capabilities=list(mspec.get("capabilities") or []),
                    context_window=mspec.get("context_window"),
                    input_cost_per_1k=mspec.get("input_cost_per_1k"),
                    output_cost_per_1k=mspec.get("output_cost_per_1k"),
                    free_tier_info=str(mspec.get("free_tier_info", "unknown")),
                    checked_date=mspec.get("checked_date"),
                    enabled=True,
                )
            )
        else:
            existing_m.name = str(mspec["name"])
            existing_m.tier = str(mspec.get("tier", "mid"))
            existing_m.capabilities = list(mspec.get("capabilities") or [])
            existing_m.context_window = mspec.get("context_window")
            existing_m.input_cost_per_1k = mspec.get("input_cost_per_1k")
            existing_m.output_cost_per_1k = mspec.get("output_cost_per_1k")
            existing_m.free_tier_info = str(mspec.get("free_tier_info", "unknown"))
            existing_m.checked_date = mspec.get("checked_date")
    db.flush()


def list_candidates(db: Session) -> list[ModelCandidate]:
    """Return all enabled provider/model pairs from DB."""
    providers = {
        p.id: p
        for p in db.scalars(select(Provider).where(Provider.enabled.is_(True))).all()
        if p.status == "READY"
    }
    models = db.scalars(select(ModelRecord).where(ModelRecord.enabled.is_(True))).all()
    items: list[ModelCandidate] = []
    for m in models:
        p = providers.get(m.provider_id)
        if p is None:
            continue
        meta = p.metadata_json or {}
        items.append(
            ModelCandidate(
                provider_id=p.id,
                provider_name=p.name,
                provider_priority=int(meta.get("priority", 100)),
                allows_personal_data=p.allows_personal_data,
                data_use_policy=p.data_use_policy,
                model_id=m.id,
                model_name=m.name,
                tier=m.tier,
                capabilities=tuple(m.capabilities or []),
                input_cost_per_1k=m.input_cost_per_1k,
                output_cost_per_1k=m.output_cost_per_1k,
                free_tier_info=m.free_tier_info,
                checked_date=m.checked_date,
            )
        )
    return items
