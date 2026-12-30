"""Test-only Phase 3 agent: deterministic text summary (no model calls, zero fake claims)."""

from __future__ import annotations

from typing import Any

from backend.agents.base import AgentContext, AgentManifest


class EchoSummaryAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        raw_text = str(ctx.inputs.get("text") or ctx.description).strip()
        return {"text": raw_text}

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        del ctx
        text = str(prepared["text"])
        words = text.split()
        preview = " ".join(words[:20])
        return {"word_count": len(words), "summary": preview}

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        del ctx
        errors: list[str] = []
        if not isinstance(output.get("word_count"), int) or output["word_count"] < 0:
            errors.append("word_count must be a non-negative integer")
        if not str(output.get("summary") or "").strip():
            errors.append("summary must be non-empty")
        return (len(errors) == 0, errors)

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        del ctx
        return f"Summarized {output['word_count']} words: {output['summary']}"


def build_agent(manifest: AgentManifest) -> EchoSummaryAgent:
    return EchoSummaryAgent(manifest)
