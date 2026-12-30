"""Response cache policy with data-class isolation and real hit metrics (Part E3).

Rules:
- Deterministic key = SHA-256(prompt_version, model_id, input_hash, settings, context_version).
- Default TTL = 7 days for deterministic calls.
- PERSONAL data is cached ONLY in the DB (`response_cache`), NEVER in Redis/memory.
- Never caches approvals, sending actions, secrets, or failed results.
"""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.brains.types import BrainRequest, DataClass
from backend.cache.base import CacheBackend
from backend.database.models import LLMCall, ResponseCache
from backend.database.session import utcnow

DEFAULT_RESPONSE_CACHE_TTL_SECONDS = 7 * 24 * 3600


def build_cache_key(request: BrainRequest, *, model_id: str) -> str:
    input_hash = hashlib.sha256(
        f"{request.system_prefix}\x00{request.user_content}".encode()
    ).hexdigest()
    settings_blob = json.dumps(
        {
            "temperature": request.temperature,
            "max_output_tokens": request.max_output_tokens,
            "json_mode": request.json_mode,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    raw = (
        f"{request.prompt_version}|{model_id}|{input_hash}|"
        f"{settings_blob}|{request.context_version}"
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def get_cached_response(
    db: Session,
    cache: CacheBackend,
    *,
    cache_key: str,
    data_class: DataClass,
) -> dict[str, Any] | None:
    # Fast L1 cache ONLY for non-PERSONAL data (Part E3).
    if data_class != DataClass.PERSONAL:
        raw = cache.get(f"llmresp:{cache_key}")
        if raw is not None:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass

    row = db.get(ResponseCache, cache_key)
    if row is None:
        return None
    if row.expires_at is not None and row.expires_at <= utcnow():
        db.delete(row)
        db.flush()
        return None

    row.hit_count += 1
    db.flush()
    return dict(row.value_json)


def store_cached_response(
    db: Session,
    cache: CacheBackend,
    *,
    cache_key: str,
    data_class: DataClass,
    value: dict[str, Any],
    tokens_saved_per_hit: int,
    ttl_seconds: int = DEFAULT_RESPONSE_CACHE_TTL_SECONDS,
) -> None:
    if data_class == DataClass.SECRET:
        return

    expires_at = utcnow() + timedelta(seconds=ttl_seconds)
    existing = db.get(ResponseCache, cache_key)
    if existing is None:
        db.add(
            ResponseCache(
                cache_key=cache_key,
                data_class=data_class.value,
                value_json=value,
                tokens_saved=tokens_saved_per_hit,
                hit_count=0,
                expires_at=expires_at,
            )
        )
    else:
        existing.value_json = value
        existing.tokens_saved = tokens_saved_per_hit
        existing.expires_at = expires_at
    db.flush()

    # Never place PERSONAL data in Redis / in-memory shared cache (Part E3).
    if data_class != DataClass.PERSONAL:
        cache.set(f"llmresp:{cache_key}", json.dumps(value), ttl_seconds=ttl_seconds)


def invalidate_response_cache(db: Session, cache: CacheBackend) -> int:
    """Clear all cached model responses when profile/prompt/brand changes."""
    rows = db.scalars(select(ResponseCache)).all()
    count = len(rows)
    for row in rows:
        cache.delete(f"llmresp:{row.cache_key}")
        db.delete(row)
    db.flush()
    return count


def get_cache_stats(db: Session) -> dict[str, Any]:
    """Compute real hit rate and tokens saved strictly from database records."""
    total_calls = int(db.scalar(select(func.count()).select_from(LLMCall)) or 0)
    cache_hits = int(
        db.scalar(
            select(func.count()).select_from(LLMCall).where(LLMCall.cache_hit.is_(True))
        )
        or 0
    )
    tokens_saved = int(
        db.scalar(
            select(func.coalesce(func.sum(ResponseCache.hit_count * ResponseCache.tokens_saved), 0))
        )
        or 0
    )
    hit_rate = round((cache_hits / total_calls) * 100.0, 2) if total_calls > 0 else 0.0
    return {
        "total_calls": total_calls,
        "cache_hits": cache_hits,
        "hit_rate_pct": hit_rate,
        "tokens_saved": tokens_saved,
    }
