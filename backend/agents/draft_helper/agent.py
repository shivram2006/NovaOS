"""Test-only Phase 3 agent: formats a draft using Chief-of-Staff-mediated artifacts."""

from __future__ import annotations

from typing import Any

from backend.agents.base import AgentContext, AgentManifest


class DraftHelperAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        topic = str(ctx.inputs.get("topic") or ctx.description).strip()
        upstream = str(ctx.shared_artifacts.get("upstream_summary", "")).strip()
        return {"topic": topic, "upstream_summary": upstream}

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        del ctx
        title = f"Draft: {prepared['topic'][:60]}"
        body = (
            f"Topic: {prepared['topic']}\n"
            f"Context: {prepared['upstream_summary'] or 'none provided'}"
        )
        return {"title": title, "body": body}

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        del ctx
        errors: list[str] = []
        if not str(output.get("title") or "").strip():
            errors.append("title must be non-empty")
        if not str(output.get("body") or "").strip():
            errors.append("body must be non-empty")
        return (len(errors) == 0, errors)

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        del ctx
        return f"Created draft '{output['title']}' ({len(str(output['body']))} chars)"


def build_agent(manifest: AgentManifest) -> DraftHelperAgent:
    return DraftHelperAgent(manifest)
