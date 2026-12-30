"""Types, enums, and failure classes for NOVAOS BrainGateway (Part E & D5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from backend.core.errors import NovaOSError


class DataClass(StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    PERSONAL = "PERSONAL"
    SECRET = "SECRET"  # noqa: S105 - data class enum label, not a credential


class RouteLevel(StrEnum):
    CODE = "code"
    CACHE = "cache"
    LOCAL = "local"
    SMALL = "small"
    MID = "mid"
    STRONG = "strong"


TIER_ORDER: dict[str, int] = {
    RouteLevel.LOCAL.value: 0,
    RouteLevel.SMALL.value: 1,
    RouteLevel.MID.value: 2,
    RouteLevel.STRONG.value: 3,
}


class BrainError(NovaOSError):
    """Base error for BrainGateway operations."""


class DataClassPolicyError(BrainError):
    """Raised when sending data violates provider data-class rules (Part E7)."""


class BudgetExceededError(BrainError):
    """Raised when a budget reaches 100% and the task must pause (Part E5)."""


class NoEligibleProviderError(BrainError):
    """Raised when no configured/healthy/cleared provider can serve the request."""


class ProviderTransientError(BrainError):
    """Network error or HTTP 5xx (retriable with exponential backoff + jitter)."""


class ProviderRateLimitError(BrainError):
    """HTTP 429 rate limit with optional Retry-After."""

    def __init__(self, message: str, *, retry_after_seconds: int = 60) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class ProviderQuotaExhaustedError(BrainError):
    """Daily or account quota exhausted; failover or wait until reset."""


class InvalidModelOutputError(BrainError):
    """Model returned output that failed validation/JSON parsing."""


@dataclass(frozen=True)
class BrainRequest:
    """Normalized request sent through BrainGateway.

    `system_prefix` is kept stable and placed first so provider prompt caching works (E3).
    """

    user_content: str
    system_prefix: str = "You are a helpful NOVAOS assistant."
    prompt_version: str = "v1"
    context_version: str = "v1"
    task_id: str | None = None
    agent_id: str = "system"
    required_capabilities: tuple[str, ...] = ("chat",)
    preferred_tier: str = RouteLevel.LOCAL.value
    data_class: DataClass = DataClass.INTERNAL
    deterministic: bool = True
    json_mode: bool = False
    max_output_tokens: int = 512
    temperature: float = 0.0
    allow_pii_redaction: bool = False
    estimated_input_tokens: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AdapterResult:
    """Raw output returned by one provider adapter."""

    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BrainResponse:
    """Normalized response returned by BrainGateway."""

    text: str
    provider_id: str
    model_id: str
    route_level: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    cache_hit: bool
    budget_warning: bool = False
    failover_used: bool = False
    repair_attempts: int = 0
    redacted_count: int = 0


@dataclass(frozen=True)
class FailoverHandoff:
    """Compact handoff sent when switching providers mid-task (Part E6).

    Never claims providers share conversation history.
    """

    goal: str
    constraints: list[str]
    completed_steps: list[str]
    artifact_links: list[str]
    next_step: str

    def render_prompt(self) -> str:
        lines = [
            f"Goal: {self.goal}",
            f"Constraints: {', '.join(self.constraints) if self.constraints else 'none'}",
            f"Completed steps: "
            f"{', '.join(self.completed_steps) if self.completed_steps else 'none'}",
            f"Artifacts: {', '.join(self.artifact_links) if self.artifact_links else 'none'}",
            f"Next step: {self.next_step}",
        ]
        return "\n".join(lines)
