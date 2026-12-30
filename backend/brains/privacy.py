"""Data-class enforcement and reversible PII placeholder redaction (Part E7)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.brains.types import DataClass, DataClassPolicyError

_SECRET_DETECT_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"AQ\.[A-Za-z0-9_\-\.]{16,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"(?i)\b(api[_-]?key|password|otp|secret[_-]?key)\s*[:=]\s*\S{4,}"),
]

_PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")),
    ("PHONE", re.compile(r"(?:\+91[\-\s]?)?[6-9]\d{9}\b|\+\d{1,3}[\-\s]?\d{7,12}\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("AADHAAR", re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")),
]


@dataclass(frozen=True)
class RedactionResult:
    text: str
    mapping: dict[str, str]

    @property
    def count(self) -> int:
        return len(self.mapping)


def contains_secret_like_content(text: str) -> bool:
    """Return True if text appears to contain API keys, passwords, or OTP assignments."""
    return any(pattern.search(text) for pattern in _SECRET_DETECT_PATTERNS)


def assert_not_secret(data_class: DataClass, *texts: str) -> None:
    """Hard-block SECRET data from ever being sent to any model."""
    if data_class == DataClass.SECRET:
        raise DataClassPolicyError("SECRET data may never be sent to any model (Part E7).")
    for text in texts:
        if contains_secret_like_content(text):
            raise DataClassPolicyError(
                "Prompt appears to contain SECRET-class material (key/password/OTP); blocked."
            )


def redact_pii(text: str) -> RedactionResult:
    """Replace emails, phones, PAN, and Aadhaar-like IDs with reversible placeholders."""
    mapping: dict[str, str] = {}
    reverse: dict[str, str] = {}
    counters: dict[str, int] = {}

    def _replace_for(kind: str, current: str, pattern: re.Pattern[str]) -> str:
        def _sub(match: re.Match[str]) -> str:
            original = match.group(0)
            if original in reverse:
                return reverse[original]
            idx = counters.get(kind, 0) + 1
            counters[kind] = idx
            placeholder = f"[{kind}_{idx}]"
            mapping[placeholder] = original
            reverse[original] = placeholder
            return placeholder

        return pattern.sub(_sub, current)

    out = text
    for kind, pattern in _PII_PATTERNS:
        out = _replace_for(kind, out, pattern)
    return RedactionResult(text=out, mapping=mapping)


def restore_pii(text: str, mapping: dict[str, str]) -> str:
    """Restore local PII placeholders in a model response."""
    out = text
    for placeholder, original in mapping.items():
        out = out.replace(placeholder, original)
    return out
