"""Lead Generation and CRM plug-in agent (Parts F4 & H7)."""

from __future__ import annotations

from typing import Any

from backend.agents.base import AgentContext, AgentManifest
from backend.agents.leads.engine import (
    clean_and_deduplicate_leads,
    parse_csv_rows,
    qualify_and_draft_outreach,
)
from backend.agents.leads.types import DEFAULT_DAILY_FIRST_CONTACT_LIMIT, OutreachChannel


class LeadsAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        raw_rows = list(ctx.inputs.get("rows") or [])
        csv_text = ctx.inputs.get("csv_text")
        if not raw_rows and isinstance(csv_text, str) and csv_text.strip():
            raw_rows = parse_csv_rows(csv_text)
        channel_raw = str(ctx.inputs.get("channel") or "email").lower()
        channel: OutreachChannel = "whatsapp" if channel_raw == "whatsapp" else "email"
        daily_limit = int(ctx.inputs.get("daily_limit") or DEFAULT_DAILY_FIRST_CONTACT_LIMIT)
        suppressed = {str(v) for v in (ctx.inputs.get("suppressed_values") or [])}
        return {
            "rows": raw_rows,
            "channel": channel,
            "daily_limit": daily_limit,
            "suppressed_values": suppressed,
        }

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        imported = clean_and_deduplicate_leads(prepared["rows"])
        qualified, drafts, skipped = qualify_and_draft_outreach(
            imported.cleaned_leads,
            daily_limit=prepared["daily_limit"],
            suppressed_values=prepared["suppressed_values"],
            channel=prepared["channel"],
        )
        return {
            "import_summary": imported.model_dump(exclude={"cleaned_leads"}),
            "qualified_leads": [q.model_dump() for q in qualified],
            "drafts": [d.model_dump() for d in drafts],
            "skipped": skipped,
        }

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        errors: list[str] = []
        drafts = output.get("drafts") or []
        daily_limit = int(ctx.inputs.get("daily_limit") or DEFAULT_DAILY_FIRST_CONTACT_LIMIT)
        if len(drafts) > daily_limit:
            errors.append(f"Draft count {len(drafts)} exceeds daily cap {daily_limit}.")
        for d in drafts:
            if not d.get("compliance_passed", False):
                errors.append(
                    f"Non-compliant draft for {d.get('lead_business_name')}: "
                    f"{'; '.join(d.get('compliance_issues') or [])}"
                )
        return len(errors) == 0, errors

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        imp = output.get("import_summary") or {}
        qualified = output.get("qualified_leads") or []
        drafts = output.get("drafts") or []
        return (
            f"Imported {imp.get('total_rows', 0)} rows "
            f"(deduped {imp.get('duplicates_removed', 0)}, "
            f"invalid {imp.get('invalid_rows', 0)}, "
            f"injection flagged {imp.get('injection_flagged_count', 0)}); "
            f"qualified {len(qualified)} leads with {len(drafts)} compliant drafts."
        )


def build_agent(manifest: AgentManifest) -> LeadsAgent:
    return LeadsAgent(manifest)
