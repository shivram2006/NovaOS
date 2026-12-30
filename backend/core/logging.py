"""Structured JSON logging with task/request IDs and secret scrubbing (Part J3)."""

from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
task_id_var: ContextVar[str | None] = ContextVar("task_id", default=None)

_SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_\-]{12,})"),
    re.compile(r"(AQ\.[A-Za-z0-9_\-\.]{12,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9_\-\.]{12,})", re.IGNORECASE),
]
_SENSITIVE_KEY_PARTS = ("api_key", "secret", "token", "password", "authorization", "cookie", "otp")


def scrub_secrets(value: str) -> str:
    """Redact common credential shapes from log messages."""
    redacted = value
    for pattern in _SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def _scrub_mapping(data: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, val in data.items():
        lower_key = key.lower()
        if any(part in lower_key for part in _SENSITIVE_KEY_PARTS):
            clean[key] = "[REDACTED]"
        elif isinstance(val, str):
            clean[key] = scrub_secrets(val)
        elif isinstance(val, dict):
            clean[key] = _scrub_mapping(val)
        else:
            clean[key] = val
    return clean


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON with UTC timestamps."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_secrets(record.getMessage()),
        }
        req_id = request_id_var.get()
        t_id = task_id_var.get()
        if req_id:
            payload["request_id"] = req_id
        if t_id:
            payload["task_id"] = t_id

        extra_fields = getattr(record, "fields", None)
        if isinstance(extra_fields, dict):
            payload["fields"] = _scrub_mapping(extra_fields)

        if record.exc_info:
            payload["exception"] = scrub_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger for structured JSON output."""
    root = logging.getLogger()
    root.setLevel(level.upper())
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.handlers.clear()
    root.addHandler(handler)
