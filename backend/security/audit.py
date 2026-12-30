"""Append-only audit log service (Part G3)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.core.logging import scrub_secrets
from backend.database.models import AuditLog

_SENSITIVE_KEYS = ("password", "secret", "token", "api_key", "otp", "cookie")


def _clean_details(details: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, val in details.items():
        if any(part in key.lower() for part in _SENSITIVE_KEYS):
            cleaned[key] = "[REDACTED]"
        elif isinstance(val, str):
            cleaned[key] = scrub_secrets(val)
        elif isinstance(val, dict):
            cleaned[key] = _clean_details(val)
        else:
            cleaned[key] = val
    return cleaned


def record_audit(
    db: Session,
    *,
    category: str,
    action: str,
    actor: str,
    target_type: str | None = None,
    target_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable entry to `audit_log`."""
    entry = AuditLog(
        category=category,
        action=action,
        actor=actor,
        target_type=target_type,
        target_id=target_id,
        details_json=_clean_details(details or {}),
    )
    db.add(entry)
    db.flush()
    return entry
