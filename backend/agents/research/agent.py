"""Deep Research agent plug-in (Part F4 & H3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.agents.base import AgentContext, AgentManifest
from backend.agents.research.engine import build_report, verify_citations
from backend.agents.research.exporters import export_report
from backend.agents.research.types import ResearchClaim, ResearchSource


class DeepResearchAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        topic = str(ctx.inputs.get("topic") or ctx.description).strip()
        sources = [ResearchSource.model_validate(s) for s in (ctx.inputs.get("sources") or [])]
        claims = [ResearchClaim.model_validate(c) for c in (ctx.inputs.get("claims") or [])]
        questions = ctx.inputs.get("questions")
        out_dir_raw = ctx.inputs.get("output_dir")
        return {
            "topic": topic,
            "sources": sources,
            "claims": claims,
            "questions": list(questions) if questions else None,
            "output_dir": Path(str(out_dir_raw)) if out_dir_raw else None,
            "verify_transport": ctx.tools.get("verify_transport"),
            "verify_resolver": ctx.tools.get("verify_resolver"),
        }

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        del ctx
        report = build_report(
            topic=prepared["topic"],
            sources=prepared["sources"],
            claims=prepared["claims"],
            questions=prepared["questions"],
        )
        verification = verify_citations(
            report,
            transport=prepared["verify_transport"],
            resolver=prepared["verify_resolver"],
        )
        exports = export_report(report, output_dir=prepared["output_dir"])
        return {
            "report": report.model_dump(),
            "verification": verification.model_dump(),
            "exports": exports,
        }

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        del ctx
        errors: list[str] = []
        ver = output.get("verification") or {}
        if not ver.get("all_passed", False):
            errors.append(
                f"Citation verification failed: "
                f"{ver.get('supported_count')}/{ver.get('total_sources')} supported."
            )
        return (len(errors) == 0, errors)

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        del ctx
        rep = output.get("report") or {}
        ver = output.get("verification") or {}
        return (
            f"Research report for '{rep.get('topic')}': {ver.get('supported_count')}/"
            f"{ver.get('total_sources')} citations verified; "
            f"exported {list((output.get('exports') or {}).keys())}."
        )


def build_agent(manifest: AgentManifest) -> DeepResearchAgent:
    return DeepResearchAgent(manifest)
