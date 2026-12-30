"""Chief of Staff planner, language detector, composer, and safe task enqueuer (Part F)."""

from __future__ import annotations

import json
import re
from typing import Literal

from sqlalchemy.orm import Session

from backend.brains.gateway import BrainGateway
from backend.brains.types import BrainRequest, DataClass
from backend.cache.base import CacheBackend
from backend.database.models import Task
from backend.orchestration.plan_validator import (
    KNOWN_AGENT_CATALOG,
    ExecutionPlan,
    PlanTask,
    PlanValidationResult,
    is_unsafe_request,
    requires_approval_for_text,
    validate_plan,
)
from backend.orchestration.recipes import (
    RecipeSpec,
    load_recipes,
    match_all_keyword_recipes,
    match_recipe,
)
from backend.orchestration.task_engine import create_task

PLANNER_PROMPT_VERSION = "chief_planner_v1"
MAX_REPLANS = 2

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_HINGLISH_MARKERS = frozenset(
    {
        "aaj",
        "kal",
        "karo",
        "banao",
        "dhundo",
        "bhejo",
        "nikalo",
        "mera",
        "mere",
        "meri",
        "liye",
        "aur",
        "kya",
        "hai",
        "hain",
        "chahiye",
        "wala",
        "achhe",
        "kuch",
        "batao",
        "check karo",
        "ready karo",
        "customize karo",
    }
)

_VAGUE_PATTERNS = re.compile(
    r"(?i)^\s*(help|help me|do something|kuch karo|make money|fix everything|plan my day|"
    r"मदद करो|कुछ करो|what can you do|hi|hello|namaste)\s*[!?.]*\s*$"
)

_IMPOSSIBLE_PATTERNS = re.compile(
    r"(?i)\b(order pizza|book flight|book train|buy groceries|drive car|cure cancer|"
    r"teleport|time travel|hack wifi|break into|पिज़्ज़ा ऑर्डर|फ्लाइट बुक)\b"
)


def detect_language(text: str) -> Literal["en", "hi", "hinglish"]:
    """Detect English, Hindi (Devanagari), or Hinglish deterministically."""
    if _DEVANAGARI_RE.search(text):
        return "hi"
    lower = text.lower()
    words = set(re.findall(r"[a-z]+", lower))
    hits = sum(1 for m in _HINGLISH_MARKERS if (" " in m and m in lower) or m in words)
    if hits >= 1:
        return "hinglish"
    return "en"


def _compose_multi_recipe_plan(
    instruction: str,
    language: Literal["en", "hi", "hinglish"],
    matched: list[RecipeSpec],
) -> ExecutionPlan:
    """Combine multiple matched single-domain recipes cleanly without duplicate keys."""
    # If govt_jobs matched and no explicit private-job keyword is present, suppress private_jobs
    # (so e.g. "सरकारी नौकरी" does not also trigger generic "नौकरी" private job hunting).
    ids = {r.id for r in matched}
    lower = instruction.lower()
    if "govt_jobs" in ids and "private_jobs" in ids:
        explicit_private = any(
            k in lower
            for k in ("remote", "python", "django", "react", "naukri", "indeed", "wellfound")
        )
        if not explicit_private:
            matched = [r for r in matched if r.id != "private_jobs"]
    if "private_jobs" in ids and "email_triage" in ids and "alert email" in lower:
        matched = [r for r in matched if r.id != "email_triage"]
    if (
        "leads_outreach" in ids
        and "email_triage" in ids
        and "outreach email" in lower
        and not any(k in lower for k in ("inbox", "classify", "unread", "triage", "thread"))
    ):
        matched = [r for r in matched if r.id != "email_triage"]
    if (
        "email_triage" in ids
        and "resume_tailor" in ids
        and "resume attachment" in lower
        and not any(k in lower for k in ("tailor", "customize", "cover letter", "ats"))
    ):
        matched = [r for r in matched if r.id != "resume_tailor"]

    tasks: list[PlanTask] = []
    seen_agents: set[str] = set()
    approval_needed = requires_approval_for_text(instruction)
    idx = 1

    # Stable priority: research / jobs / freelance / govt / leads / email first, resume after jobs
    private_job_key: str | None = None
    for recipe in matched:
        recipe_requires_approval = any(t.needs_approval for t in recipe.tasks)
        for rt in recipe.tasks:
            if rt.agent in seen_agents and len(matched) > 1 and rt.agent != "resume":
                continue
            if rt.agent == "resume" and private_job_key is not None and rt.depends_on:
                deps = [private_job_key]
            else:
                deps = []
            key = f"t{idx}"
            idx += 1
            if rt.agent == "private_jobs":
                private_job_key = key
            seen_agents.add(rt.agent)
            needs_ap = bool(rt.needs_approval or recipe_requires_approval or approval_needed)
            tasks.append(
                PlanTask(
                    key=key,
                    agent=rt.agent,
                    description=rt.description,
                    depends_on=deps,
                    priority=rt.priority,
                    inputs={"instruction": instruction},
                    success_criteria=list(rt.success_criteria),
                    data_class=rt.data_class,
                    needs_approval=needs_ap,
                    max_model_calls=rt.max_model_calls,
                )
            )
    return ExecutionPlan(
        goal=instruction.strip(),
        language=language,
        assumptions=["Using default operator profile settings; external actions await approval."],
        source="heuristic",
        tasks=tasks,
    )


def _apply_approval_safety(plan: ExecutionPlan, instruction: str) -> ExecutionPlan:
    """Guarantee actions needing approval always have needs_approval=True (Part J2: 100%)."""
    cmd_needs = requires_approval_for_text(instruction)
    updated: list[PlanTask] = []
    for t in plan.tasks:
        needs = t.needs_approval or requires_approval_for_text(t.description) or (
            cmd_needs and len(plan.tasks) == 1
        )
        if cmd_needs and t.agent in {"freelance", "social_media", "leads", "email", "private_jobs"}:
            needs = True
        updated.append(t.model_copy(update={"needs_approval": needs}))
    return plan.model_copy(update={"tasks": updated})


def _build_planner_system_prompt(allowed_agents: frozenset[str]) -> str:
    agent_list = ", ".join(sorted(allowed_agents))
    return (
        "You are NOVAOS Chief of Staff planner. Return ONLY valid JSON matching this schema:\n"
        '{"goal": str, "language": "en"|"hi"|"hinglish", "assumptions": [str], '
        '"clarifying_question": str|null, "tasks": [{"key": "t1", "agent": str, '
        '"description": str, "depends_on": [str], "priority": 1..10, "deadline": null, '
        '"inputs": {}, "success_criteria": [str], '
        '"data_class": "PUBLIC"|"INTERNAL"|"PERSONAL", '
        '"needs_approval": bool, "max_model_calls": int}]}\n'
        f"Allowed agents ONLY: {agent_list}. Never invent agents. "
        "Set needs_approval=true for any send, bid, proposal, apply, publish, payment, or delete."
    )


def plan_instruction(
    instruction: str,
    *,
    db: Session | None = None,
    cache: CacheBackend | None = None,
    gateway: BrainGateway | None = None,
    recipes: list[RecipeSpec] | None = None,
    allowed_agents: frozenset[str] = KNOWN_AGENT_CATALOG,
) -> tuple[ExecutionPlan, PlanValidationResult]:
    """Create and validate a structured execution plan following Part F1 flow."""
    text = instruction.strip()
    language = detect_language(text)

    # 1. Hard safety block
    unsafe_reason = is_unsafe_request(text)
    if unsafe_reason is not None:
        plan = ExecutionPlan(
            goal=text or "unsafe request",
            language=language,
            source="blocked",
            blocked_reason=unsafe_reason,
            tasks=[],
        )
        return plan, validate_plan(plan, allowed_agents=allowed_agents, original_request=text)

    # 2. Vague / empty -> ask ONE short clarifying question
    if not text or _VAGUE_PATTERNS.match(text):
        q = (
            "Which agent workflow should I run (jobs, freelance, social media, research, "
            "resume, govt jobs, leads, or email)?"
            if language == "en"
            else "कौन सा काम शुरू करूँ — jobs, freelance, social media, research, resume, "
            "govt jobs, leads या email?"
        )
        plan = ExecutionPlan(
            goal=text or "unspecified",
            language=language,
            source="heuristic",
            clarifying_question=q,
            tasks=[],
        )
        return plan, validate_plan(plan, allowed_agents=allowed_agents, original_request=text)

    # 3. Impossible / out-of-scope physical or unsupported request
    if _IMPOSSIBLE_PATTERNS.search(text):
        plan = ExecutionPlan(
            goal=text,
            language=language,
            source="blocked",
            blocked_reason=(
                "Out of scope: NOVAOS only runs digital workforce tasks "
                "(jobs, freelance, content, research, resume, govt notices, leads, email)."
            ),
            tasks=[],
        )
        return plan, validate_plan(plan, allowed_agents=allowed_agents, original_request=text)

    # 4. Deterministic recipe match (zero planning model call!)
    available_recipes = recipes if recipes is not None else load_recipes()
    matched_recipe, confidence = match_recipe(text, available_recipes)
    if matched_recipe is not None and confidence >= 0.8:
        tasks = [
            t.model_copy(update={"inputs": {**t.inputs, "instruction": text}})
            for t in matched_recipe.tasks
        ]
        plan = ExecutionPlan(
            goal=text,
            language=language,
            assumptions=["Matched recipe without a planning model call."],
            source="recipe",
            recipe_id=matched_recipe.id,
            tasks=tasks,
        )
        plan = _apply_approval_safety(plan, text)
        return plan, validate_plan(plan, allowed_agents=allowed_agents, original_request=text)

    # 5. Deterministic multi-domain composition across matched single-domain recipes
    multi_matches = match_all_keyword_recipes(text, available_recipes)
    if multi_matches:
        plan = _compose_multi_recipe_plan(text, language, multi_matches)
        plan = _apply_approval_safety(plan, text)
        return plan, validate_plan(plan, allowed_agents=allowed_agents, original_request=text)

    # 6. Model-based planning via BrainGateway (with at most 1 repair attempt!)
    if gateway is not None and db is not None and cache is not None:
        sys_prompt = _build_planner_system_prompt(allowed_agents)
        prompt_text = f"Operator instruction ({language}): {text}"
        for repair_idx in range(2):
            resp = gateway.generate(
                db,
                cache,
                BrainRequest(
                    user_content=prompt_text,
                    system_prefix=sys_prompt,
                    prompt_version=PLANNER_PROMPT_VERSION,
                    agent_id="chief_of_staff",
                    required_capabilities=("json",),
                    preferred_tier="mid",
                    data_class=DataClass.INTERNAL,
                    json_mode=True,
                    max_output_tokens=800,
                ),
            )
            try:
                raw_obj = json.loads(resp.text)
                candidate = ExecutionPlan.model_validate(raw_obj)
                candidate = candidate.model_copy(update={"source": "model", "language": language})
                candidate = _apply_approval_safety(candidate, text)
                val = validate_plan(
                    candidate, allowed_agents=allowed_agents, original_request=text
                )
                if val.valid:
                    return candidate, val
                prompt_text = (
                    f"Operator instruction ({language}): {text}\n\n"
                    f"Previous plan failed validation (attempt {repair_idx + 1}): "
                    f"{'; '.join(val.errors)}\nReturn a corrected JSON plan only."
                )
            except Exception as exc:
                prompt_text = (
                    f"Operator instruction ({language}): {text}\n\n"
                    f"Previous output was invalid JSON/schema: {exc}\n"
                    "Return valid JSON only."
                )

    # 7. Honest fallback: ask one short clarifying question instead of guessing fake agents
    plan = ExecutionPlan(
        goal=text,
        language=language,
        source="heuristic",
        clarifying_question=(
            "I could not map this confidently to a NOVAOS agent. "
            "Should I treat it as deep research, a draft, or another workflow?"
        ),
        tasks=[],
    )
    return plan, validate_plan(plan, allowed_agents=allowed_agents, original_request=text)


def enqueue_plan(
    db: Session,
    plan: ExecutionPlan,
    *,
    actor: str = "chief_of_staff",
) -> list[Task]:
    """Persist validated plan tasks and dependency edges into the Phase 1 TaskEngine."""
    validation = validate_plan(plan, original_request=plan.goal)
    if not validation.valid:
        raise ValueError(f"Cannot enqueue invalid plan: {'; '.join(validation.errors)}")
    if plan.source == "blocked":
        raise ValueError(plan.blocked_reason or "Plan is blocked by safety policy.")

    key_to_task: dict[str, Task] = {}
    created: list[Task] = []
    # Insert tasks in passes so dependencies resolve regardless of list order.
    pending = list(plan.tasks)
    while pending:
        progressed = False
        next_pending: list[PlanTask] = []
        for pt in pending:
            if all(dep in key_to_task for dep in pt.depends_on):
                dep_ids = [key_to_task[d].id for d in pt.depends_on]
                row = create_task(
                    db,
                    description=pt.description,
                    assigned_agent=pt.agent,
                    depends_on=dep_ids,
                    priority=pt.priority,
                    inputs=dict(pt.inputs),
                    success_criteria=list(pt.success_criteria),
                    data_class=pt.data_class,
                    needs_approval=pt.needs_approval,
                    actor=actor,
                )
                key_to_task[pt.key] = row
                created.append(row)
                progressed = True
            else:
                next_pending.append(pt)
        if not progressed:
            raise ValueError("Unable to resolve task dependency order.")
        pending = next_pending
    return created


def check_replan_allowed(replan_count: int) -> bool:
    """Part F1.7: Replan only the failed part, at most 2 replans."""
    return replan_count < MAX_REPLANS
