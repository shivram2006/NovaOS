"""Phase 2 exit tests: BrainGateway, failover, caching, data-class rules, budgets, and adapters.

All automated tests run strictly offline without spending paid quota.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.brains.adapters.mock import MockAdapter
from backend.brains.adapters.ollama import OllamaAdapter
from backend.brains.adapters.openai_compat import OpenAICompatAdapter
from backend.brains.budgets import upsert_budget
from backend.brains.cache_policy import get_cache_stats
from backend.brains.gateway import BrainGateway
from backend.brains.privacy import redact_pii, restore_pii
from backend.brains.types import (
    AdapterResult,
    BrainRequest,
    BudgetExceededError,
    DataClass,
    DataClassPolicyError,
    FailoverHandoff,
    ProviderQuotaExhaustedError,
    ProviderRateLimitError,
    ProviderTransientError,
    RouteLevel,
)
from backend.cache.memory import InMemoryCache
from backend.core.config import Settings
from backend.database.migrate import run_migrations
from backend.database.models import LLMCall, ModelRecord, Provider
from backend.database.session import Database
from backend.orchestration.task_engine import (
    complete_step_with_checkpoint,
    create_task,
    is_step_completed,
)


def _setup_db(tmp_path: Path) -> tuple[Database, InMemoryCache]:
    url = f"sqlite:///{(tmp_path / 'p2.db').as_posix()}"
    run_migrations(url)
    return Database(url), InMemoryCache()


def _seed_provider(
    db: Database,
    *,
    pid: str,
    model_id: str,
    tier: str,
    priority: int,
    allows_personal: bool,
    cost_in: float = 0.0,
    cost_out: float = 0.0,
) -> None:
    with db.session() as s:
        s.add(
            Provider(
                id=pid,
                name=pid,
                kind="mock",
                enabled=True,
                status="READY",
                data_use_policy="local_only" if allows_personal else "free_tier_may_train",
                allows_personal_data=allows_personal,
                metadata_json={"priority": priority, "masked_key": "****test"},
            )
        )
        s.flush()
        s.add(
            ModelRecord(
                id=model_id,
                provider_id=pid,
                name=model_id,
                tier=tier,
                capabilities=["chat", "json"],
                input_cost_per_1k=cost_in,
                output_cost_per_1k=cost_out,
                free_tier_info="mock",
                checked_date="2026-12-30",
                enabled=True,
            )
        )


def test_exit_quota_failover_mid_task_resumes_from_checkpoint(tmp_path: Path) -> None:
    """Exit criterion 1: mock quota failure mid-task switches provider & resumes checkpoint."""
    db, cache = _setup_db(tmp_path)
    _seed_provider(db, pid="prov_a", model_id="m_a", tier="local", priority=1, allows_personal=True)
    _seed_provider(db, pid="prov_b", model_id="m_b", tier="mid", priority=2, allows_personal=True)

    step1_runs = 0
    step2_fail_once = {"failed": False}

    def resp_a(_model: str, _req: BrainRequest, call_no: int) -> AdapterResult:
        if call_no == 1:
            return AdapterResult(text="step1-output", prompt_tokens=10, completion_tokens=5)
        step2_fail_once["failed"] = True
        raise ProviderQuotaExhaustedError("prov_a daily quota exhausted")

    def resp_b(_model: str, req: BrainRequest, _call_no: int) -> AdapterResult:
        assert "Completed steps: step_1" in req.user_content
        assert "no prior chat history shared" in req.user_content
        return AdapterResult(text="step2-output-from-b", prompt_tokens=20, completion_tokens=8)

    mock_a = MockAdapter("prov_a", resp_a)
    mock_b = MockAdapter("prov_b", resp_b)
    gw = BrainGateway(adapters={"prov_a": mock_a, "prov_b": mock_b}, sleep_fn=lambda _x: None)

    with db.session() as s:
        task = create_task(s, description="two-step job", assigned_agent="mock")
        task_id = task.id

    # Step 1 completes on prov_a and checkpoints.
    with db.session() as s:
        if not is_step_completed(s, task_id, "step_1"):
            step1_runs += 1
            r1 = gw.generate(
                s,
                cache,
                BrainRequest(user_content="do step 1", task_id=task_id, preferred_tier="local"),
            )
            assert r1.provider_id == "prov_a"
            complete_step_with_checkpoint(
                s,
                task_id=task_id,
                step_key="step_1",
                step_order=1,
                output={"text": r1.text},
                checkpoint_state={"completed": ["step_1"]},
                worker_id="w1",
            )

    # Step 2 hits quota exhaustion on prov_a -> automatically fails over to prov_b with handoff.
    with db.session() as s:
        assert is_step_completed(s, task_id, "step_1") is True
        handoff = FailoverHandoff(
            goal="two-step job",
            constraints=["zero paid spend"],
            completed_steps=["step_1"],
            artifact_links=["artifact://step1"],
            next_step="step_2",
        )
        r2 = gw.generate(
            s,
            cache,
            BrainRequest(
                user_content="do step 2",
                task_id=task_id,
                preferred_tier="local",
                deterministic=False,
            ),
            handoff=handoff,
        )
        assert r2.provider_id == "prov_b"
        assert r2.failover_used is True
        assert r2.text == "step2-output-from-b"

        statuses = [
            c.status
            for c in s.query(LLMCall).filter_by(task_id=task_id).order_by(LLMCall.created_at).all()
        ]
        assert statuses == ["ok", "quota_exhausted", "ok"]

    assert step1_runs == 1
    assert step2_fail_once["failed"] is True
    assert cache.is_cooling_down("prov_a") is True
    db.dispose()


def test_exit_repeated_request_served_from_cache(tmp_path: Path) -> None:
    """Exit criterion 2: repeated deterministic request served from cache with real stats."""
    db, cache = _setup_db(tmp_path)
    _seed_provider(db, pid="prov_a", model_id="m_a", tier="local", priority=1, allows_personal=True)

    mock_a = MockAdapter(
        "prov_a",
        lambda _m, _r, _n: AdapterResult(
            text="cached answer", prompt_tokens=30, completion_tokens=15
        ),
    )
    gw = BrainGateway(adapters={"prov_a": mock_a}, sleep_fn=lambda _x: None)
    req = BrainRequest(user_content="summarize python", deterministic=True, preferred_tier="local")

    with db.session() as s:
        r1 = gw.generate(s, cache, req)
        r2 = gw.generate(s, cache, req)
        stats = get_cache_stats(s)

    assert r1.cache_hit is False
    assert r2.cache_hit is True
    assert r2.route_level == RouteLevel.CACHE.value
    assert r2.text == "cached answer"
    assert mock_a.call_count == 1
    assert stats["total_calls"] == 2
    assert stats["cache_hits"] == 1
    assert stats["hit_rate_pct"] == 50.0
    assert stats["tokens_saved"] >= 0
    db.dispose()


def test_exit_personal_data_refused_redacted_and_never_in_redis(tmp_path: Path) -> None:
    """Exit criterion 3: PERSONAL refused by non-cleared provider; SECRET blocked everywhere."""
    db, cache = _setup_db(tmp_path)
    _seed_provider(
        db, pid="free_prov", model_id="m_free", tier="mid", priority=1, allows_personal=False
    )
    mock_free = MockAdapter(
        "free_prov",
        lambda _m, r, _n: AdapterResult(
            text=f"Echo: {r.user_content}", prompt_tokens=5, completion_tokens=5
        ),
    )
    gw = BrainGateway(adapters={"free_prov": mock_free}, sleep_fn=lambda _x: None)

    personal_req = BrainRequest(
        user_content="Contact me at rahul@example.com or +91 9876543210",
        data_class=DataClass.PERSONAL,
        preferred_tier="mid",
        allow_pii_redaction=False,
    )
    with db.session() as s:
        with pytest.raises(DataClassPolicyError, match="PERSONAL data refused"):
            gw.generate(s, cache, personal_req)
    assert mock_free.call_count == 0

    # With reversible redaction opted in: provider only sees placeholders; restored locally!
    redact_req = BrainRequest(
        user_content="Contact me at rahul@example.com or +91 9876543210",
        data_class=DataClass.PERSONAL,
        preferred_tier="mid",
        allow_pii_redaction=True,
    )
    with db.session() as s:
        res = gw.generate(s, cache, redact_req)
    assert "rahul@example.com" not in mock_free.received_prompts[0]
    assert "9876543210" not in mock_free.received_prompts[0]
    assert "rahul@example.com" in res.text
    assert "+91 9876543210" in res.text
    assert res.redacted_count == 2

    # PERSONAL response must NEVER be stored in Redis/in-memory cache!
    assert not any(k.startswith("novaos:") and "llmresp:" in k for k in cache._values.keys())

    # SECRET data blocked by class AND by content detection
    with db.session() as s:
        with pytest.raises(DataClassPolicyError, match="SECRET"):
            gw.generate(s, cache, BrainRequest(user_content="hi", data_class=DataClass.SECRET))
        with pytest.raises(DataClassPolicyError, match="SECRET"):
            gw.generate(
                s,
                cache,
                BrainRequest(user_content="OPENAI_API_KEY=sk-proj-1234567890abcdefgh"),
            )

    red = redact_pii("PAN ABCDE1234F email a@b.co")
    assert "[PAN_1]" in red.text and "[EMAIL_1]" in red.text
    assert restore_pii(red.text, red.mapping) == "PAN ABCDE1234F email a@b.co"
    db.dispose()


def test_budgets_80pct_warning_100pct_pause_and_paid_limit(tmp_path: Path) -> None:
    db, cache = _setup_db(tmp_path)
    _seed_provider(
        db, pid="local_p", model_id="m_loc", tier="local", priority=1, allows_personal=True
    )
    _seed_provider(
        db,
        pid="paid_p",
        model_id="m_paid",
        tier="strong",
        priority=2,
        allows_personal=True,
        cost_in=0.01,
        cost_out=0.02,
    )
    gw = BrainGateway(
        adapters={
            "local_p": MockAdapter(
                "local_p",
                lambda _m, _r, _n: AdapterResult(
                    text="cheap", prompt_tokens=5, completion_tokens=5
                ),
            ),
            "paid_p": MockAdapter(
                "paid_p",
                lambda _m, _r, _n: AdapterResult(
                    text="paid", prompt_tokens=5, completion_tokens=5
                ),
            ),
        },
        daily_paid_limit_usd=0.0,
        sleep_fn=lambda _x: None,
    )

    with db.session() as s:
        # Paid call blocked when daily_paid_limit_usd=0
        with pytest.raises(BudgetExceededError, match="DAILY_PAID_LIMIT_USD"):
            gw.generate(
                s,
                cache,
                BrainRequest(user_content="hello", preferred_tier="strong", deterministic=False),
            )

        # 80% warning switches router to cheaper local model!
        upsert_budget(db=s, scope="agent", scope_key="planner", token_limit=1000)
        from backend.database.models import Budget

        b = s.query(Budget).filter_by(scope="agent", scope_key="planner").one()
        b.tokens_used = 700
        s.flush()
        resp = gw.generate(
            s,
            cache,
            BrainRequest(
                user_content="plan",
                agent_id="planner",
                preferred_tier="strong",
                max_output_tokens=150,
                deterministic=False,
            ),
        )
        assert resp.budget_warning is True
        assert resp.provider_id == "local_p"

        # 100% hard pause
        with pytest.raises(BudgetExceededError, match="exceeded"):
            gw.generate(
                s,
                cache,
                BrainRequest(
                    user_content="over limit",
                    agent_id="planner",
                    max_output_tokens=500,
                    deterministic=False,
                ),
            )
    db.dispose()


def test_retries_429_cooldown_and_json_repair(tmp_path: Path) -> None:
    db, cache = _setup_db(tmp_path)
    _seed_provider(db, pid="p1", model_id="m1", tier="local", priority=1, allows_personal=True)
    _seed_provider(db, pid="p2", model_id="m2", tier="mid", priority=2, allows_personal=True)

    def flaky_p1(_m: str, _r: BrainRequest, n: int) -> AdapterResult:
        if n == 1:
            raise ProviderTransientError("503 temporary")
        if n == 2:
            return AdapterResult(text="not valid json", prompt_tokens=5, completion_tokens=5)
        return AdapterResult(text=json.dumps({"ok": True}), prompt_tokens=6, completion_tokens=4)

    gw = BrainGateway(
        adapters={
            "p1": MockAdapter("p1", flaky_p1),
            "p2": MockAdapter(
                "p2",
                lambda _m, _r, _n: AdapterResult(
                    text='{"fallback":true}', prompt_tokens=3, completion_tokens=3
                ),
            ),
        },
        sleep_fn=lambda _x: None,
    )
    with db.session() as s:
        res = gw.generate(
            s, cache, BrainRequest(user_content="give json", json_mode=True, deterministic=False)
        )
    assert res.provider_id == "p1"
    assert res.repair_attempts == 1
    assert json.loads(res.text) == {"ok": True}

    # Now p1 returns 429 -> cooldown + failover to p2
    gw2 = BrainGateway(
        adapters={
            "p1": MockAdapter(
                "p1",
                lambda _m, _r, _n: (_ for _ in ()).throw(
                    ProviderRateLimitError("429", retry_after_seconds=30)
                ),
            ),
            "p2": MockAdapter(
                "p2",
                lambda _m, _r, _n: AdapterResult(
                    text="from p2", prompt_tokens=3, completion_tokens=3
                ),
            ),
        },
        sleep_fn=lambda _x: None,
    )
    with db.session() as s:
        res2 = gw2.generate(s, cache, BrainRequest(user_content="hi", deterministic=False))
    assert res2.provider_id == "p2"
    assert cache.is_cooling_down("p1") is True
    db.dispose()


def test_http_adapters_contract_mock_transport() -> None:
    def ollama_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = json.loads(request.content.decode())
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={
                "message": {"content": "ollama ok"},
                "prompt_eval_count": 12,
                "eval_count": 7,
            },
        )

    ol = OllamaAdapter(
        provider_id="ollama_local",
        base_url="http://127.0.0.1:11434",
        transport=httpx.MockTransport(ollama_handler),
    )
    out = ol.generate(model_name="llama3.2:3b", request=BrainRequest(user_content="ping"))
    assert out.text == "ollama ok"
    assert out.prompt_tokens == 12

    def openai_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "compat ok"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 9, "completion_tokens": 4},
            },
        )

    oa = OpenAICompatAdapter(
        provider_id="openai",
        base_url="https://api.openai.com/v1",
        api_key="test-key",
        transport=httpx.MockTransport(openai_handler),
    )
    out2 = oa.generate(model_name="gpt-4o-mini", request=BrainRequest(user_content="ping"))
    assert out2.text == "compat ok"
    assert out2.completion_tokens == 4


def test_brains_api_masks_secrets_and_reports_real_stats(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'api_brains.db').as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup", json={"username": "owner", "password": "VeryStrongPassword99!"}
        )
        csrf = setup.json()["csrf_token"]
        data: dict[str, Any] = client.get("/api/brains").json()
        assert len(data["providers"]) >= 4
        assert data["cache_stats"]["total_calls"] == 0
        # No raw API key leaks anywhere in /api/brains response
        dumped = json.dumps(data)
        assert "sk-proj-" not in dumped
        assert "AQ.Ab8" not in dumped

        toggle = client.post(
            "/api/brains/ollama_local/toggle",
            json={"enabled": False},
            headers={"X-CSRF-Token": csrf},
        )
        assert toggle.status_code == 200
        assert toggle.json()["enabled"] is False
