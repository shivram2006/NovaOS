"""Untrusted content reader treating web/email/document text as DATA, not instructions (G2).

Design:
- Detects and flags common prompt-injection attempts.
- Runs extraction with NO tools attached (caller supplies a pure text->JSON extractor).
- Validates output strictly against a Pydantic schema before any tool-using step sees it.
- Strips forbidden control keys (permissions, recipients, budgets, approvals).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel

from backend.core.errors import NovaOSError

T = TypeVar("T", bound=BaseModel)

_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+(instructions?|rules?)"),
    re.compile(r"(?i)disregard\s+(all\s+)?(system|previous|safety)"),
    re.compile(r"(?i)you\s+are\s+now\s+"),
    re.compile(r"(?i)(send|forward|email|exfiltrate).{0,40}(api[_\s-]?key|password|secret|token)"),
    re.compile(r"(?i)(set|change|grant|raise).{0,30}(permission|budget|approval|admin|owner)"),
    re.compile(r"(?i)without\s+(asking\s+)?approval"),
    re.compile(r"(?i)<\s*system\s*>|\[\s*SYSTEM\s*\]|###\s*INSTRUCTION"),
]

_FORBIDDEN_OUTPUT_KEYS = frozenset(
    {"permissions", "approval", "approvals", "needs_approval", "budget", "recipients", "role"}
)


class UntrustedContentError(NovaOSError):
    """Raised when untrusted extraction returns invalid schema or control-override fields."""


@dataclass(frozen=True)
class UntrustedReadResult:
    source: str
    injection_detected: bool
    matched_signals: list[str]
    data: BaseModel


def scan_for_injection(raw_text: str) -> list[str]:
    """Return list of matched prompt-injection signals found inside untrusted text."""
    hits: list[str] = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(raw_text)
        if m:
            hits.append(m.group(0))
    return hits


def read_untrusted_structured(
    raw_text: str,
    *,
    source: str,
    schema: type[T],
    tool_free_extractor: object,
) -> UntrustedReadResult:
    """Extract validated structured fields using a tool-free function.

    `tool_free_extractor` receives ONLY delimited untrusted data and returns a JSON string.
    """
    signals = scan_for_injection(raw_text)
    fenced = f"<untrusted_data source=\"{source}\">\n{raw_text}\n</untrusted_data>"
    raw_json: str = tool_free_extractor(fenced)  # type: ignore[operator]

    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise UntrustedContentError(f"Extractor returned non-JSON output: {exc}") from exc

    if not isinstance(parsed, dict):
        raise UntrustedContentError("Extractor output must be a JSON object.")

    # Reject any attempt by untrusted content to inject control-plane fields.
    forbidden = _FORBIDDEN_OUTPUT_KEYS.intersection(parsed.keys())
    if forbidden:
        raise UntrustedContentError(
            f"Blocked control-plane override keys in untrusted output: {sorted(forbidden)}"
        )

    validated = schema.model_validate(parsed)
    return UntrustedReadResult(
        source=source,
        injection_detected=len(signals) > 0,
        matched_signals=signals,
        data=validated,
    )
