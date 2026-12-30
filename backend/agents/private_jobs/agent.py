"""Private and Remote Job Hunter agent plug-in (Part F4 & H5)."""

from __future__ import annotations

from typing import Any

from backend.agents.base import AgentContext, AgentManifest
from backend.agents.private_jobs.engine import build_application_package, filter_and_rank_jobs
from backend.agents.private_jobs.types import JobListing, JobPreferences
from backend.agents.resume.types import MasterResume


class PrivateJobsAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        listings = [JobListing.model_validate(x) for x in (ctx.inputs.get("listings") or [])]
        prefs = JobPreferences.model_validate(ctx.inputs.get("preferences") or {})
        raw_master = ctx.inputs.get("master_resume")
        master = MasterResume.model_validate(raw_master) if raw_master else None
        return {"listings": listings, "prefs": prefs, "master": master}

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        del ctx
        ranked, scams, dup_count = filter_and_rank_jobs(prepared["listings"], prepared["prefs"])
        package = None
        if ranked and prepared["master"] is not None:
            package = build_application_package(ranked[0], prepared["master"]).model_dump()
        return {
            "ranked_jobs": [r.model_dump() for r in ranked],
            "scam_flagged": [s.model_dump() for s in scams],
            "duplicate_count": dup_count,
            "application_package": package,
        }

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        del ctx
        errors: list[str] = []
        pkg = output.get("application_package")
        if pkg is not None and not pkg.get("tailored_resume_valid", False):
            errors.append("Tailored resume inside application package failed H4 validation.")
        return (len(errors) == 0, errors)

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        del ctx
        return (
            f"Ranked {len(output.get('ranked_jobs', []))} unique job(s), "
            f"removed {output.get('duplicate_count', 0)} duplicate(s), "
            f"flagged {len(output.get('scam_flagged', []))} scam(s)."
        )


def build_agent(manifest: AgentManifest) -> PrivateJobsAgent:
    return PrivateJobsAgent(manifest)
