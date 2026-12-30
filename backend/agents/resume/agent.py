"""Resume and Career Documents agent plug-in (Part F4 & H4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.agents.base import AgentContext, AgentManifest
from backend.agents.resume.engine import export_resume_documents, tailor_resume
from backend.agents.resume.types import MasterResume


class ResumeAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        master = MasterResume.model_validate(ctx.inputs["master_resume"])
        out_dir_raw = ctx.inputs.get("output_dir")
        return {
            "master": master,
            "job_description": str(ctx.inputs.get("job_description") or ctx.description),
            "target_title": str(ctx.inputs.get("job_title") or "Software Engineer"),
            "target_company": str(ctx.inputs.get("company") or "Company"),
            "output_dir": Path(str(out_dir_raw)) if out_dir_raw else None,
        }

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        del ctx
        tailored = tailor_resume(
            prepared["master"],
            job_description=prepared["job_description"],
            target_title=prepared["target_title"],
            target_company=prepared["target_company"],
        )
        exports = (
            export_resume_documents(tailored, output_dir=prepared["output_dir"])
            if tailored.valid
            else {}
        )
        return {
            "tailored": tailored.model_dump(),
            "validation_errors": tailored.validation_errors,
            "exports": exports,
        }

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        del ctx
        errs = list(output.get("validation_errors") or [])
        return (len(errs) == 0, errs)

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        del ctx
        t = output.get("tailored") or {}
        return (
            f"Tailored resume for {t.get('target_title')} at {t.get('target_company')}: "
            f"{len(t.get('matched_skills', []))} matched, "
            f"{len(t.get('missing_skills', []))} gap(s), "
            f"{len(output.get('validation_errors', []))} unsupported fact(s)."
        )


def build_agent(manifest: AgentManifest) -> ResumeAgent:
    return ResumeAgent(manifest)
