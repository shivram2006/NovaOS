"""Freelance Business Development agent plug-in (Part F4 & H1)."""

from __future__ import annotations

from typing import Any

from backend.agents.base import AgentContext, AgentManifest
from backend.agents.freelance.engine import draft_proposal, rank_projects
from backend.agents.freelance.types import FreelanceProject, OperatorFreelanceProfile


class FreelanceAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        raw_projects = ctx.inputs.get("projects") or []
        raw_profile = ctx.inputs.get("operator_profile") or {}
        projects = [FreelanceProject.model_validate(p) for p in raw_projects]
        profile = OperatorFreelanceProfile.model_validate(raw_profile)
        return {
            "projects": projects,
            "profile": profile,
            "top_n_matches": int(ctx.inputs.get("top_n_matches", 5)),
            "top_n_proposals": int(ctx.inputs.get("top_n_proposals", 3)),
        }

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        del ctx
        matches, scams = rank_projects(
            prepared["projects"],
            prepared["profile"],
            top_n=prepared["top_n_matches"],
        )
        proposals = [
            draft_proposal(m, prepared["profile"])
            for m in matches[: prepared["top_n_proposals"]]
        ]
        return {
            "ranked_matches": [m.model_dump() for m in matches],
            "scam_flagged": [s.model_dump() for s in scams],
            "proposals": [p.model_dump() for p in proposals],
        }

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        del ctx
        errors: list[str] = []
        for p in output.get("proposals") or []:
            if not p.get("valid", False):
                errors.append(
                    f"Proposal for {p.get('project_id')} invalid: {p.get('validation_errors')}"
                )
        return (len(errors) == 0, errors)

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        del ctx
        return (
            f"Ranked {len(output.get('ranked_matches', []))} match(es), "
            f"flagged {len(output.get('scam_flagged', []))} scam(s), "
            f"drafted {len(output.get('proposals', []))} verified proposal(s). "
            "No live bids sent."
        )


def build_agent(manifest: AgentManifest) -> FreelanceAgent:
    return FreelanceAgent(manifest)
