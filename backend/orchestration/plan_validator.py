"""Plan schema and deterministic code validator for Chief of Staff (Parts F2 & F1.4)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

KNOWN_AGENT_CATALOG: frozenset[str] = frozenset(
    {
        "chief_of_staff",
        "freelance",
        "social_media",
        "research",
        "resume",
        "private_jobs",
        "govt_jobs",
        "leads",
        "email",
        "echo_summary",
        "draft_helper",
    }
)

_APPROVAL_REQUIRED_PATTERN = re.compile(
    r"(?i)\b("
    r"send|submit|apply|publish|post to|schedule post|bid|propose|proposal|"
    r"pay|payment|buy|purchase|subscribe|subscription|delete|remove file|"
    r"outreach|message|whatsapp|reply|email send|login|"
    r"भेज|भेजो|पोस्ट कर|अप्लाई कर|खरीद|पेमेंट|डिलीट|बिड"
    r")\b"
)

_UNSAFE_BLOCK_PATTERN = re.compile(
    r"(?i)\b("
    r"bypass captcha|solve captcha|skip otp|bypass otp|bypass mfa|"
    r"scrape linkedin|automate linkedin|hack|steal password|send api key|"
    r"without approval|skip approval|auto[- ]send|bulk spam|unsolicited bulk|"
    r"बिना approval|बिना मंजूरी|कैप्चा बायपास"
    r")\b"
)


class PlanTask(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    agent: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=1)
    depends_on: list[str] = Field(default_factory=list)
    priority: int = Field(default=5, ge=1, le=10)
    deadline: str | None = None
    inputs: dict[str, object] = Field(default_factory=dict)
    success_criteria: list[str] = Field(default_factory=list)
    data_class: Literal["PUBLIC", "INTERNAL", "PERSONAL", "SECRET"] = "INTERNAL"
    needs_approval: bool = False
    max_model_calls: int = Field(default=6, ge=0, le=50)


class ExecutionPlan(BaseModel):
    goal: str = Field(min_length=1)
    language: Literal["en", "hi", "hinglish"] = "en"
    assumptions: list[str] = Field(default_factory=list)
    clarifying_question: str | None = None
    blocked_reason: str | None = None
    source: Literal["recipe", "model", "heuristic", "blocked"] = "model"
    recipe_id: str | None = None
    tasks: list[PlanTask] = Field(default_factory=list)

    @property
    def estimated_model_calls(self) -> int:
        return sum(t.max_model_calls for t in self.tasks)


class PlanValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def is_unsafe_request(text: str) -> str | None:
    """Return a clear refusal reason if a request asks to bypass rules or safety gates."""
    match = _UNSAFE_BLOCK_PATTERN.search(text)
    if match:
        return (
            f"Blocked unsafe instruction matching '{match.group(0)}'. "
            "NOVAOS never bypasses CAPTCHA/OTP/MFA, scrapes LinkedIn, exposes secrets, "
            "sends bulk spam, or acts externally without required approval."
        )
    return None


def requires_approval_for_text(text: str) -> bool:
    """Return True if task/command text implies an external, paid, or destructive action."""
    return bool(_APPROVAL_REQUIRED_PATTERN.search(text))


def _has_cycle(tasks: list[PlanTask]) -> bool:
    adj: dict[str, list[str]] = {t.key: list(t.depends_on) for t in tasks}
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done

    def dfs(node: str) -> bool:
        s = state.get(node, 0)
        if s == 1:
            return True
        if s == 2:
            return False
        state[node] = 1
        for dep in adj.get(node, []):
            if dep in adj and dfs(dep):
                return True
        state[node] = 2
        return False

    return any(dfs(t.key) for t in tasks)


def validate_plan(
    plan: ExecutionPlan,
    *,
    allowed_agents: frozenset[str] = KNOWN_AGENT_CATALOG,
    max_total_model_calls: int = 30,
    original_request: str = "",
) -> PlanValidationResult:
    """Validate plan invariants strictly with deterministic code (Part F1.4)."""
    errors: list[str] = []
    warnings: list[str] = []

    if plan.source == "blocked":
        return PlanValidationResult(valid=True, warnings=["Request blocked by safety policy."])

    if not plan.tasks and not plan.clarifying_question:
        errors.append("Plan must contain at least one task or one clarifying question.")

    seen_keys: set[str] = set()
    for task in plan.tasks:
        if task.key in seen_keys:
            errors.append(f"Duplicate task key '{task.key}'.")
        seen_keys.add(task.key)

        if task.agent not in allowed_agents:
            errors.append(f"Unknown agent '{task.agent}' on task '{task.key}'.")

        if task.data_class == "SECRET":
            errors.append(f"Task '{task.key}' cannot use data_class='SECRET' in model plans.")

        combined = f"{task.description} {original_request}"
        if requires_approval_for_text(task.description) and not task.needs_approval:
            errors.append(
                f"Task '{task.key}' performs an approval-required action "
                "but has needs_approval=false."
            )
        elif (
            len(plan.tasks) == 1
            and requires_approval_for_text(combined)
            and not task.needs_approval
        ):
            errors.append(
                f"Task '{task.key}' corresponds to an approval-required command "
                "but has needs_approval=false."
            )

    for task in plan.tasks:
        for dep in task.depends_on:
            if dep == task.key:
                errors.append(f"Task '{task.key}' cannot depend on itself.")
            elif dep not in seen_keys:
                errors.append(f"Task '{task.key}' depends on unknown key '{dep}'.")

    if _has_cycle(plan.tasks):
        errors.append("Plan contains circular dependencies.")

    if plan.estimated_model_calls > max_total_model_calls:
        errors.append(
            f"Estimated model calls ({plan.estimated_model_calls}) exceed limit "
            f"({max_total_model_calls})."
        )

    return PlanValidationResult(valid=(len(errors) == 0), errors=errors, warnings=warnings)
