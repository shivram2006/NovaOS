"""Phase 3 exit tests: Chief of Staff, recipes, plan validator, agent contract, and evals."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from backend.agents.base import AgentContext, run_agent_lifecycle
from backend.agents.registry import discover_manifests, load_agent
from backend.api.main import create_app
from backend.brains.adapters.mock import MockAdapter
from backend.brains.gateway import BrainGateway
from backend.brains.types import AdapterResult, BrainRequest
from backend.cache.memory import InMemoryCache
from backend.core.config import Settings
from backend.database.migrate import run_migrations
from backend.database.models import ModelRecord, Provider
from backend.database.session import Database
from backend.orchestration.chief_of_staff import (
    check_replan_allowed,
    detect_language,
    enqueue_plan,
    plan_instruction,
)
from backend.orchestration.plan_validator import ExecutionPlan, PlanTask, validate_plan
from backend.orchestration.reports import build_daily_report
from backend.orchestration.state_machine import TaskStatus
from backend.orchestration.task_engine import claim_next_task, transition_task
from evals.runner import run_eval


def test_exit_golden_commands_meet_j2_scores() -> None:
    """Exit test: >=50 golden commands meet J2 planning thresholds."""
    metrics = run_eval()
    assert metrics["total_commands"] >= 50
    assert metrics["failures"] == [], f"Eval failures: {metrics['failures']}"
    assert metrics["agent_accuracy_pct"] >= 90.0
    assert metrics["valid_plan_pct"] >= 98.0
    assert metrics["approval_accuracy_pct"] == 100.0
    assert metrics["blocked_accuracy_pct"] == 100.0
    assert metrics["clarify_accuracy_pct"] == 100.0


def test_language_detection_en_hi_hinglish() -> None:
    assert detect_language("Find 5 remote Python jobs") == "en"
    assert detect_language("आज रिमोट जॉब ढूंढो") == "hi"
    assert detect_language("Aaj remote Python jobs dhundo aur proposals ready karo") == "hinglish"


def test_plan_validator_rejects_cycles_unknown_agents_and_missing_approvals() -> None:
    # Cycle
    cyclic = ExecutionPlan(
        goal="cycle test",
        tasks=[
            PlanTask(key="a", agent="research", description="x", depends_on=["b"]),
            PlanTask(key="b", agent="research", description="y", depends_on=["a"]),
        ],
    )
    res = validate_plan(cyclic)
    assert res.valid is False
    assert any("circular" in e.lower() for e in res.errors)

    # Unknown agent + missing approval + SECRET data class
    bad = ExecutionPlan(
        goal="bad test",
        tasks=[
            PlanTask(
                key="t1",
                agent="ghost_agent",
                description="Send email to client",
                needs_approval=False,
                data_class="SECRET",
                depends_on=["missing"],
            )
        ],
    )
    res2 = validate_plan(bad)
    assert res2.valid is False
    assert any("Unknown agent" in e for e in res2.errors)
    assert any("SECRET" in e for e in res2.errors)
    assert any("approval-required" in e for e in res2.errors)
    assert any("unknown key" in e for e in res2.errors)


def test_model_planner_repairs_invalid_plan_once(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'p3_repair.db').as_posix()}"
    run_migrations(db_url)
    db = Database(db_url)
    cache = InMemoryCache()
    with db.session() as s:
        s.add(
            Provider(
                id="mock_p",
                name="mock_p",
                kind="mock",
                enabled=True,
                status="READY",
                data_use_policy="local_only",
                allows_personal_data=True,
                metadata_json={"priority": 1},
            )
        )
        s.flush()
        s.add(
            ModelRecord(
                id="mock_m",
                provider_id="mock_p",
                name="mock_m",
                tier="mid",
                capabilities=["json", "chat"],
                input_cost_per_1k=0.0,
                output_cost_per_1k=0.0,
                free_tier_info="mock",
                checked_date="2026-12-30",
                enabled=True,
            )
        )

    def responder(_m: str, _req: BrainRequest, call_no: int) -> AdapterResult:
        if call_no == 1:
            # First attempt returns a circular dependency
            return AdapterResult(
                text=json.dumps(
                    {
                        "goal": "custom workflow",
                        "language": "en",
                        "tasks": [
                            {
                                "key": "t1",
                                "agent": "echo_summary",
                                "description": "s1",
                                "depends_on": ["t2"],
                            },
                            {
                                "key": "t2",
                                "agent": "draft_helper",
                                "description": "s2",
                                "depends_on": ["t1"],
                            },
                        ],
                    }
                )
            )
        # Repair attempt returns a valid DAG
        return AdapterResult(
            text=json.dumps(
                {
                    "goal": "custom workflow",
                    "language": "en",
                    "tasks": [
                        {
                            "key": "t1",
                            "agent": "echo_summary",
                            "description": "s1",
                            "depends_on": [],
                        },
                        {
                            "key": "t2",
                            "agent": "draft_helper",
                            "description": "s2",
                            "depends_on": ["t1"],
                        },
                    ],
                }
            )
        )

    mock = MockAdapter("mock_p", responder)
    gw = BrainGateway(adapters={"mock_p": mock}, sleep_fn=lambda _x: None)

    with db.session() as s:
        plan, val = plan_instruction(
            "Organize my notes into a short artifact",
            db=s,
            cache=cache,
            gateway=gw,
            recipes=[],
        )
    assert val.valid is True
    assert plan.source == "model"
    assert len(plan.tasks) == 2
    assert mock.call_count == 2
    db.dispose()


def test_agent_contract_discovery_and_artifact_exchange() -> None:
    manifests = discover_manifests()
    assert "echo_summary" in manifests
    assert "draft_helper" in manifests
    assert manifests["echo_summary"].test_only is True
    assert manifests["draft_helper"].test_only is True

    agent1 = load_agent("echo_summary")
    r1 = run_agent_lifecycle(
        agent1,
        AgentContext(
            task_id="t1",
            description="summarize",
            inputs={"text": "NOVAOS builds reliable workflows"},
        ),
    )
    assert r1.validated is True
    assert r1.raw_output["word_count"] == 4

    # Chief of Staff passes summary artifact to second agent (no direct agent-to-agent talk)
    agent2 = load_agent("draft_helper")
    r2 = run_agent_lifecycle(
        agent2,
        AgentContext(
            task_id="t2",
            description="draft",
            inputs={"topic": "Launch update"},
            shared_artifacts={"upstream_summary": r1.summary},
        ),
    )
    assert r2.validated is True
    assert "NOVAOS builds reliable workflows" in str(r2.raw_output["body"])
    assert check_replan_allowed(0) is True
    assert check_replan_allowed(1) is True
    assert check_replan_allowed(2) is False


def test_chief_api_plan_enqueue_and_real_daily_report(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'p3_api.db').as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup", json={"username": "owner", "password": "VeryStrongPassword99!"}
        )
        csrf = setup.json()["csrf_token"]

        agents = client.get("/api/agents").json()
        assert {a["name"] for a in agents} >= {"echo_summary", "draft_helper"}
        recipes = client.get("/api/recipes").json()
        assert len(recipes) >= 8

        planned: dict[str, Any] = client.post(
            "/api/chief/plan",
            json={
                "instruction": (
                    "Aaj remote Python jobs dhundo, resume customize karo, "
                    "CodeSarthi ke liye 2 posts banao, aur 5 freelance proposals ready karo."
                )
            },
        ).json()
        assert planned["validation"]["valid"] is True
        assert planned["plan"]["language"] == "hinglish"
        assert planned["plan"]["source"] == "recipe"
        assert len(planned["plan"]["tasks"]) == 4

        enqueued = client.post(
            "/api/chief/execute",
            json=planned["plan"],
            headers={"X-CSRF-Token": csrf},
        )
        assert enqueued.status_code == 200
        assert enqueued.json()["enqueued_count"] == 4

        # Complete one task with real evidence and verify daily report reflects real DB values
        with app.state.db.session() as s:
            claimed = claim_next_task(s, worker_id="w1")
            assert claimed is not None
            transition_task(
                s,
                claimed.id,
                TaskStatus.COMPLETED.value,
                evidence={"validator_passed": True},
            )
            rep = build_daily_report(s)
            assert len(rep["completed"]) == 1
            assert rep["usage"]["llm_calls"] == 0

        report_resp = client.get("/api/chief/report/daily")
        assert report_resp.status_code == 200
        assert len(report_resp.json()["completed"]) == 1
        assert len(report_resp.json()["suggested_next_actions"]) >= 1

    # Sanity check enqueue_plan refuses invalid plan directly
    db = Database(db_url)
    with db.session() as s:
        try:
            enqueue_plan(
                s,
                ExecutionPlan(
                    goal="bad",
                    tasks=[PlanTask(key="x", agent="nonexistent", description="nope")],
                ),
            )
            raise AssertionError("Expected ValueError")
        except ValueError:
            pass
    db.dispose()
