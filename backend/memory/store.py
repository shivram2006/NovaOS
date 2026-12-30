"""Memory storage, provenance, FTS search, and lightweight vector scoring (Part G4).

Rules:
- Categories: personal_profile, business_profile, task, knowledge, agent.
- Facts found by a model are suggestions (`confirmed=False`) and NEVER overwrite
  operator-entered facts (`source='operator'`).
- Never store passwords, OTPs, or API keys.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.brains.privacy import contains_secret_like_content
from backend.core.errors import NovaOSError
from backend.database.models import Memory
from backend.database.session import utcnow

VALID_MEMORY_CATEGORIES = frozenset(
    {"personal_profile", "business_profile", "task", "knowledge", "agent"}
)


class MemoryPolicyError(NovaOSError):
    """Raised when attempting to store secrets or overwrite operator-entered facts."""


def _tokenize(text: str) -> Counter[str]:
    return Counter(re.findall(r"[a-z0-9\u0900-\u097f]+", text.lower()))


def _cosine_similarity(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a).intersection(b)
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def add_memory(
    db: Session,
    *,
    category: str,
    content: str,
    source: str = "operator",
    confidence: float = 1.0,
    data_class: str = "INTERNAL",
    expires_at: datetime | None = None,
) -> Memory:
    """Create a memory entry. Model-derived facts stay unconfirmed suggestions."""
    if category not in VALID_MEMORY_CATEGORIES:
        raise ValueError(
            f"Invalid category '{category}'. Must be one of {sorted(VALID_MEMORY_CATEGORIES)}."
        )
    if data_class == "SECRET" or contains_secret_like_content(content):
        raise MemoryPolicyError("Never store passwords, API keys, or OTPs in memory (Part G4).")

    is_operator = source == "operator"
    row = Memory(
        category=category,
        content=content.strip(),
        source=source,
        confidence=1.0 if is_operator else max(0.0, min(1.0, confidence)),
        data_class=data_class,
        confirmed=is_operator,
        expires_at=expires_at,
    )
    db.add(row)
    db.flush()
    return row


def update_memory(
    db: Session,
    memory_id: str,
    *,
    content: str | None = None,
    confirmed: bool | None = None,
    actor: str = "operator",
) -> Memory:
    """Update a memory; non-operator actors can NEVER overwrite operator-entered facts."""
    row = db.get(Memory, memory_id)
    if row is None:
        raise KeyError(f"Memory '{memory_id}' not found.")
    if row.source == "operator" and actor != "operator":
        raise MemoryPolicyError("Model/agent cannot overwrite operator-entered memory (Part G4).")
    if content is not None:
        if contains_secret_like_content(content):
            raise MemoryPolicyError("Refusing to store secret-like content in memory.")
        row.content = content.strip()
    if confirmed is not None and actor == "operator":
        row.confirmed = confirmed
    db.flush()
    return row


def delete_memory(db: Session, memory_id: str) -> None:
    row = db.get(Memory, memory_id)
    if row is None:
        raise KeyError(f"Memory '{memory_id}' not found.")
    db.delete(row)
    db.flush()


def search_memories(
    db: Session,
    query: str = "",
    *,
    category: str | None = None,
    include_unconfirmed: bool = True,
    limit: int = 20,
) -> list[Memory]:
    """SQL keyword pre-filter followed by lightweight local cosine similarity ranking."""
    now = utcnow()
    stmt = select(Memory).where(or_(Memory.expires_at.is_(None), Memory.expires_at > now))
    if category:
        stmt = stmt.where(Memory.category == category)
    if not include_unconfirmed:
        stmt = stmt.where(Memory.confirmed.is_(True))

    rows = list(db.scalars(stmt.order_by(Memory.created_at.desc()).limit(200)).all())
    q = query.strip()
    if not q:
        return rows[:limit]

    q_vec = _tokenize(q)
    scored: list[tuple[float, Memory]] = []
    for row in rows:
        score = _cosine_similarity(q_vec, _tokenize(row.content))
        if q.lower() in row.content.lower():
            score += 0.5
        if score > 0:
            scored.append((score, row))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [row for _, row in scored[:limit]]


def export_memories(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(Memory).order_by(Memory.created_at.asc())).all()
    return [
        {
            "id": r.id,
            "category": r.category,
            "content": r.content,
            "source": r.source,
            "confidence": r.confidence,
            "data_class": r.data_class,
            "confirmed": r.confirmed,
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
