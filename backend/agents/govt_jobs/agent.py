"""Government Job Intelligence agent plug-in (Part F4 & H6)."""

from __future__ import annotations

from datetime import date
from typing import Any

from backend.agents.base import AgentContext, AgentManifest
from backend.agents.govt_jobs.engine import compute_deadline_reminders, evaluate_eligibility
from backend.agents.govt_jobs.types import CandidateProfile, GovtNotice


class GovtJobsAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        notices = [GovtNotice.model_validate(n) for n in (ctx.inputs.get("notices") or [])]
        candidate = CandidateProfile.model_validate(ctx.inputs.get("candidate") or {})
        today_raw = ctx.inputs.get("today")
        today = date.fromisoformat(str(today_raw)) if today_raw else date.today()
        return {"notices": notices, "candidate": candidate, "today": today}

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        del ctx
        results = [
            evaluate_eligibility(n, prepared["candidate"]).model_dump(mode="json")
            for n in prepared["notices"]
        ]
        reminders = [
            r.model_dump(mode="json")
            for r in compute_deadline_reminders(prepared["notices"], today=prepared["today"])
        ]
        return {"results": results, "reminders": reminders}

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        del ctx
        errors: list[str] = []
        valid_statuses = {"ELIGIBLE", "NOT_ELIGIBLE", "NEEDS_CHECK"}
        for r in output.get("results") or []:
            if r.get("status") not in valid_statuses:
                errors.append(f"Invalid eligibility status on {r.get('notice_id')}")
            if not r.get("official_url"):
                errors.append(f"Missing official_url on {r.get('notice_id')}")
        return (len(errors) == 0, errors)

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        del ctx
        results = output.get("results") or []
        elig = sum(1 for r in results if r.get("status") == "ELIGIBLE")
        check = sum(1 for r in results if r.get("status") == "NEEDS_CHECK")
        return (
            f"Evaluated {len(results)} govt notice(s) in code: "
            f"{elig} ELIGIBLE, {check} NEEDS_CHECK, "
            f"{len(output.get('reminders', []))} reminder(s)."
        )


def build_agent(manifest: AgentManifest) -> GovtJobsAgent:
    return GovtJobsAgent(manifest)
