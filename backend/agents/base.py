"""Plug-in agent contract (Part F4).

Every agent implements: prepare -> execute -> validate -> summarise.
Agents never talk to each other directly; they exchange artifacts via Chief of Staff.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel, Field


class AgentManifest(BaseModel):
    """Schema for `backend/agents/<name>/manifest.yaml`."""

    name: str = Field(min_length=1, max_length=64)
    version: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    capabilities: list[str] = Field(default_factory=list)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    tools: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    data_classes: list[str] = Field(default_factory=lambda: ["INTERNAL"])
    default_budget_tokens: int = Field(default=10000, ge=0)
    default_max_model_calls: int = Field(default=4, ge=0)
    test_only: bool = False


@dataclass
class AgentContext:
    """Ephemeral execution state for one agent step."""

    task_id: str
    description: str
    inputs: dict[str, Any] = field(default_factory=dict)
    shared_artifacts: dict[str, Any] = field(default_factory=dict)
    tools: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentRunResult:
    """Final verified output of an agent run."""

    prepared: dict[str, Any]
    raw_output: dict[str, Any]
    validated: bool
    validation_errors: list[str]
    summary: str
    evidence: dict[str, Any]


class AgentPlugin(Protocol):
    manifest: AgentManifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]: ...

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]: ...

    def validate(
        self, ctx: AgentContext, output: dict[str, Any]
    ) -> tuple[bool, list[str]]: ...

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str: ...


def run_agent_lifecycle(agent: AgentPlugin, ctx: AgentContext) -> AgentRunResult:
    """Execute the canonical `prepare -> execute -> validate -> summarise` lifecycle."""
    prepared = agent.prepare(ctx)
    raw_output = agent.execute(ctx, prepared)
    valid, errors = agent.validate(ctx, raw_output)
    summary = (
        agent.summarise(ctx, raw_output)
        if valid
        else f"Validation failed: {'; '.join(errors)}"
    )
    evidence = {
        "validator_passed": valid,
        "agent": agent.manifest.name,
        "summary": summary,
        "validation_errors": errors,
    }
    return AgentRunResult(
        prepared=prepared,
        raw_output=raw_output,
        validated=valid,
        validation_errors=errors,
        summary=summary,
        evidence=evidence,
    )
