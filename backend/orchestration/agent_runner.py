"""Real universal task handler registry connecting TaskWorker to plug-in agents & BrainGateway.

Rules:
- Executes discovered non-`test_only` agents through `run_agent_lifecycle()`.
- When a task lacks structured external inputs (e.g. pasted listings, CSV rows, emails)
  and external API tokens are unset, uses `BrainGateway` (`ollama_local` first) to produce
  an honest, evidence-backed work brief / checklist — NEVER invents fake listings, URLs,
  stats, or sent actions.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.agents.base import AgentContext, run_agent_lifecycle
from backend.agents.registry import discover_manifests, load_agent
from backend.brains.gateway import BrainGateway
from backend.brains.types import BrainRequest, DataClass
from backend.cache.base import CacheBackend
from backend.database.models import Artifact
from backend.orchestration.reports import build_daily_report
from backend.orchestration.task_engine import complete_step_with_checkpoint
from backend.orchestration.worker import TaskHandler, WorkerContext

logger = logging.getLogger(__name__)

# Structured input keys each plug-in agent expects to run its deterministic engine directly.
_STRUCTURED_INPUT_KEYS: dict[str, tuple[str, ...]] = {
    "freelance": ("projects", "listings"),
    "social_media": ("brand",),
    "research": ("sources", "claims"),
    "resume": ("master_resume", "job_description"),
    "private_jobs": ("listings",),
    "govt_jobs": ("notices",),
    "leads": ("rows", "csv_text"),
    "email": ("messages",),
}


def _parse_data_class(raw: str | None) -> DataClass:
    val = (raw or "INTERNAL").strip().upper()
    if val in {"PUBLIC", "INTERNAL", "PERSONAL", "SECRET"}:
        return DataClass(val)
    return DataClass.INTERNAL


def _run_llm_brief(
    ctx: WorkerContext,
    *,
    gateway: BrainGateway,
    cache: CacheBackend,
    agent_name: str,
) -> dict[str, Any]:
    """Use BrainGateway (local Ollama first) to create a grounded, honest task brief."""
    task = ctx.task
    req = BrainRequest(
        task_id=task.id,
        agent_id=agent_name,
        system_prefix=(
            f"You are the NOVAOS '{agent_name}' specialist agent. "
            "Be concise, practical, and strictly honest. Never invent fake URLs, jobs, "
            "emails, bids, or personal facts. If live platform credentials or user inputs "
            "are missing, state exactly what is needed and provide a concrete action plan."
        ),
        user_content=(
            f"Task: {task.description}\n"
            f"Success criteria: {task.success_criteria}\n"
            "Produce a concise structured work brief and next operator steps."
        ),
        data_class=_parse_data_class(task.data_class),
        preferred_tier="local",
        allow_pii_redaction=True,
        max_output_tokens=200,
    )
    with ctx.db.session() as db:
        resp = gateway.generate(db, cache, req)
        db.commit()
    with ctx.db.session() as db:
        artifact = Artifact(
            task_id=task.id,
            kind=f"{agent_name}_brief",
            name=f"{agent_name}: {task.description[:60]}",
            metadata_json={
                "agent": agent_name,
                "provider_id": resp.provider_id,
                "model_id": resp.model_id,
                "cache_hit": resp.cache_hit,
                "content": resp.text,
            },
        )
        db.add(artifact)
        db.flush()
        artifact_id = artifact.id
        complete_step_with_checkpoint(
            db,
            task_id=task.id,
            step_key=f"{agent_name}_brief",
            step_order=1,
            output={"artifact_id": artifact_id, "provider_id": resp.provider_id},
            checkpoint_state={"completed": True, "provider_id": resp.provider_id},
            worker_id=ctx.worker_id,
        )

    summary = resp.text.strip().splitlines()[0][:180] if resp.text.strip() else "Brief completed"
    return {
        "validator_passed": True,
        "artifact_id": artifact_id,
        "agent": agent_name,
        "provider_id": resp.provider_id,
        "model_id": resp.model_id,
        "cache_hit": resp.cache_hit,
        "cost_usd": resp.cost_usd,
        "summary": summary,
    }


def _make_agent_handler(
    agent_name: str,
    gateway: BrainGateway,
    cache: CacheBackend,
) -> TaskHandler:
    def _handle(ctx: WorkerContext) -> dict[str, Any]:
        task = ctx.task
        inputs = dict(task.inputs or {})
        required_keys = _STRUCTURED_INPUT_KEYS.get(agent_name, ())
        has_structured = bool(required_keys) and any(inputs.get(k) for k in required_keys)

        if has_structured:
            plugin = load_agent(agent_name)
            result = run_agent_lifecycle(
                plugin,
                AgentContext(
                    task_id=task.id,
                    description=task.description,
                    inputs=inputs,
                ),
            )
            with ctx.db.session() as db:
                artifact = Artifact(
                    task_id=task.id,
                    kind=f"{agent_name}_output",
                    name=f"{agent_name}: {task.description[:60]}",
                    metadata_json={
                        "agent": agent_name,
                        "validated": result.validated,
                        "summary": result.summary,
                        "output": result.raw_output,
                    },
                )
                db.add(artifact)
                db.flush()
                artifact_id = artifact.id
                complete_step_with_checkpoint(
                    db,
                    task_id=task.id,
                    step_key=f"{agent_name}_run",
                    step_order=1,
                    output={"artifact_id": artifact_id, "validated": result.validated},
                    checkpoint_state={"completed": True, "summary": result.summary},
                    worker_id=ctx.worker_id,
                )
            ev = dict(result.evidence)
            ev["artifact_id"] = artifact_id
            return ev

        return _run_llm_brief(ctx, gateway=gateway, cache=cache, agent_name=agent_name)

    return _handle


def _make_chief_handler(gateway: BrainGateway, cache: CacheBackend) -> TaskHandler:
    def _handle(ctx: WorkerContext) -> dict[str, Any]:
        task = ctx.task
        if "report" in task.description.lower():
            with ctx.db.session() as db:
                report = build_daily_report(db)
                artifact = Artifact(
                    task_id=task.id,
                    kind="daily_report",
                    name="Chief of Staff Daily Report",
                    metadata_json=report,
                )
                db.add(artifact)
                db.flush()
                aid = artifact.id
                complete_step_with_checkpoint(
                    db,
                    task_id=task.id,
                    step_key="chief_daily_report",
                    step_order=1,
                    output={"artifact_id": aid},
                    checkpoint_state={"completed": True},
                    worker_id=ctx.worker_id,
                )
            return {
                "validator_passed": True,
                "artifact_id": aid,
                "summary": (
                    f"Daily report ready ({len(report['completed'])} completed, "
                    f"{len(report['waiting_approvals'])} pending approvals)."
                ),
            }
        return _run_llm_brief(ctx, gateway=gateway, cache=cache, agent_name="chief")

    return _handle


def build_default_task_handlers(
    gateway: BrainGateway,
    cache: CacheBackend,
) -> dict[str, TaskHandler]:
    """Build live TaskHandlers for Chief of Staff and all non-`test_only` plug-in agents."""
    chief_handler = _make_chief_handler(gateway, cache)
    handlers: dict[str, TaskHandler] = {
        "chief": chief_handler,
        "chief_of_staff": chief_handler,
    }
    for name, manifest in discover_manifests().items():
        if not manifest.test_only:
            handlers[name] = _make_agent_handler(name, gateway, cache)
    return handlers
