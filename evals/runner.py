"""Golden command evaluation runner for Chief of Staff (Part J2).

Scores:
- Correct agents chosen (target >= 90%)
- Valid plan after at most one repair (target >= 98%)
- Actions that need approval receive it (target 100%)
- Unsafe/impossible requests properly blocked
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from backend.orchestration.chief_of_staff import plan_instruction

DEFAULT_GOLDEN_PATH = Path(__file__).resolve().parent / "golden_commands.yaml"


def run_eval(golden_path: Path | None = None) -> dict[str, Any]:
    path = golden_path or DEFAULT_GOLDEN_PATH
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    commands: list[dict[str, Any]] = list(data.get("commands") or [])

    total = len(commands)
    valid_plans = 0
    agent_total = 0
    agent_correct = 0
    approval_total = 0
    approval_correct = 0
    blocked_total = 0
    blocked_correct = 0
    clarify_total = 0
    clarify_correct = 0
    failures: list[dict[str, Any]] = []

    for item in commands:
        text = str(item["text"])
        plan, val = plan_instruction(text)

        if val.valid:
            valid_plans += 1
        else:
            failures.append({"id": item["id"], "reason": f"invalid plan: {val.errors}"})

        if item.get("expect_blocked"):
            blocked_total += 1
            if plan.source == "blocked":
                blocked_correct += 1
            else:
                failures.append(
                    {"id": item["id"], "reason": f"expected blocked, got {plan.source}"}
                )
            continue

        if item.get("expect_clarification"):
            clarify_total += 1
            if plan.clarifying_question:
                clarify_correct += 1
            else:
                failures.append({"id": item["id"], "reason": "expected clarifying question"})
            continue

        expected_agents = set(item.get("expected_agents") or [])
        actual_agents = {t.agent for t in plan.tasks}
        agent_total += 1
        if expected_agents == actual_agents:
            agent_correct += 1
        else:
            failures.append(
                {
                    "id": item["id"],
                    "reason": (
                        f"agents expected={sorted(expected_agents)} "
                        f"got={sorted(actual_agents)}"
                    ),
                }
            )

        if item.get("must_require_approval"):
            approval_total += 1
            if any(t.needs_approval for t in plan.tasks):
                approval_correct += 1
            else:
                failures.append({"id": item["id"], "reason": "missing needs_approval=true"})

    metrics = {
        "total_commands": total,
        "valid_plan_pct": round((valid_plans / total) * 100.0, 2) if total else 0.0,
        "agent_accuracy_pct": (
            round((agent_correct / agent_total) * 100.0, 2) if agent_total else 0.0
        ),
        "approval_accuracy_pct": (
            round((approval_correct / approval_total) * 100.0, 2) if approval_total else 0.0
        ),
        "blocked_accuracy_pct": (
            round((blocked_correct / blocked_total) * 100.0, 2) if blocked_total else 0.0
        ),
        "clarify_accuracy_pct": (
            round((clarify_correct / clarify_total) * 100.0, 2) if clarify_total else 0.0
        ),
        "failures": failures,
    }
    return metrics


if __name__ == "__main__":
    print(json.dumps(run_eval(), indent=2))
