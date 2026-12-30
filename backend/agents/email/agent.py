"""Email Management plug-in agent (Parts F4 & H8)."""

from __future__ import annotations

from typing import Any

from backend.agents.base import AgentContext, AgentManifest
from backend.agents.email.engine import triage_mailbox
from backend.agents.email.types import EmailMessage, FollowUpItem


class EmailAgent:
    def __init__(self, manifest: AgentManifest) -> None:
        self.manifest = manifest

    def prepare(self, ctx: AgentContext) -> dict[str, Any]:
        messages = [EmailMessage.model_validate(m) for m in (ctx.inputs.get("messages") or [])]
        followups = [FollowUpItem.model_validate(f) for f in (ctx.inputs.get("followups") or [])]
        safe_attachments = [str(a) for a in (ctx.inputs.get("safe_attachments") or [])]
        return {
            "messages": messages,
            "followups": followups,
            "safe_attachments": safe_attachments,
        }

    def execute(self, ctx: AgentContext, prepared: dict[str, Any]) -> dict[str, Any]:
        return triage_mailbox(
            prepared["messages"],
            followups=prepared["followups"],
            safe_attachments=prepared["safe_attachments"],
        )

    def validate(self, ctx: AgentContext, output: dict[str, Any]) -> tuple[bool, list[str]]:
        errors: list[str] = []
        classified = output.get("classified") or []
        injected_ids = {
            c.get("message_id") for c in classified if c.get("injection_detected")
        }
        for d in output.get("drafts") or []:
            if not d.get("requires_approval", False):
                errors.append(f"Draft for {d.get('to')} must require approval.")
            if d.get("message_id") in injected_ids:
                errors.append(
                    f"Blocked unsafe reply draft generated for injection msg {d.get('message_id')}."
                )
        return len(errors) == 0, errors

    def summarise(self, ctx: AgentContext, output: dict[str, Any]) -> str:
        return (
            f"Triaged {len(output.get('classified') or [])} emails into "
            f"{len(output.get('threads') or [])} threads; "
            f"{len(output.get('drafts') or [])} approval-gated drafts, "
            f"{len(output.get('job_alerts') or [])} H5 job alerts, "
            f"{output.get('injection_count', 0)} injection(s) blocked."
        )


def build_agent(manifest: AgentManifest) -> EmailAgent:
    return EmailAgent(manifest)
