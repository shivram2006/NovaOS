"""Tests verifying runtime fixes: .env loader, Anthropic/xAI removal, live TaskWorker."""

from __future__ import annotations

import os
import time
from pathlib import Path

from backend.brains.adapters.mock import MockAdapter
from backend.brains.gateway import BrainGateway
from backend.brains.registry import load_models_config, sync_registry_to_db
from backend.brains.types import AdapterResult, BrainRequest
from backend.cache.memory import InMemoryCache
from backend.core.config import load_env_file
from backend.database.migrate import run_migrations
from backend.database.models import Artifact, ModelRecord, Provider, Task
from backend.database.session import Database
from backend.orchestration.agent_runner import build_default_task_handlers
from backend.orchestration.scheduler import main as scheduler_main
from backend.orchestration.task_engine import create_task
from backend.orchestration.worker import TaskWorker
from backend.orchestration.worker import main as worker_main


def test_load_env_file_loads_non_prefixed_keys(tmp_path: Path, monkeypatch: object) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        '# comment\nTEST_NOVAOS_KEY_A="hello123"\nTEST_NOVAOS_KEY_B=world\nexport EMPTY_KEY=\n',
        encoding="utf-8",
    )
    os.environ.pop("TEST_NOVAOS_KEY_A", None)
    os.environ.pop("TEST_NOVAOS_KEY_B", None)
    loaded = load_env_file(env_file)
    assert loaded >= 2
    assert os.environ["TEST_NOVAOS_KEY_A"] == "hello123"
    assert os.environ["TEST_NOVAOS_KEY_B"] == "world"
    os.environ.pop("TEST_NOVAOS_KEY_A", None)
    os.environ.pop("TEST_NOVAOS_KEY_B", None)
    assert callable(worker_main) and callable(scheduler_main)
    assert monkeypatch is not None


def test_models_yaml_excludes_anthropic_and_xai_and_prunes_stale_db(tmp_path: Path) -> None:
    cfg = load_models_config()
    ids = {p["id"] for p in cfg["providers"]}
    assert "anthropic" not in ids
    assert "xai" not in ids
    assert {"ollama_local", "ollama_cloud", "gemini", "openai"} == ids

    db_url = f"sqlite:///{(tmp_path / 'prune.db').as_posix()}"
    run_migrations(db_url)
    db = Database(db_url)
    with db.session() as s:
        s.add(
            Provider(
                id="anthropic",
                name="Anthropic",
                kind="awaiting_adapter",
                enabled=True,
                status="AWAITING_ADAPTER",
                data_use_policy="unknown",
                allows_personal_data=False,
            )
        )
        s.flush()
        sync_registry_to_db(s)
        assert s.get(Provider, "anthropic") is None
        assert s.get(Provider, "ollama_local") is not None


def test_universal_agent_runner_executes_pending_research_task(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'worker.db').as_posix()}"
    run_migrations(db_url)
    db = Database(db_url)
    cache = InMemoryCache()

    with db.session() as s:
        s.add(
            Provider(
                id="mock_local",
                name="Mock Local",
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
                id="mock_local/m1",
                provider_id="mock_local",
                name="m1",
                tier="local",
                capabilities=["chat", "json"],
                input_cost_per_1k=0.0,
                output_cost_per_1k=0.0,
                free_tier_info="local",
                checked_date="2026-12-31",
                enabled=True,
            )
        )
        task = create_task(
            s,
            description="Plan questions, gather primary sources, and draft cited report",
            assigned_agent="research",
            data_class="PUBLIC",
        )
        task_id = task.id

    def _mock_resp(_m: str, _r: BrainRequest, _n: int) -> AdapterResult:
        return AdapterResult(
            text="Research Brief: Verify primary official docs first.",
            prompt_tokens=20,
            completion_tokens=10,
        )

    gw = BrainGateway(adapters={"mock_local": MockAdapter("mock_local", _mock_resp)})
    handlers = build_default_task_handlers(gw, cache)
    assert {
        "chief",
        "freelance",
        "social_media",
        "research",
        "resume",
        "private_jobs",
        "govt_jobs",
        "leads",
        "email",
    }.issubset(set(handlers.keys()))

    worker = TaskWorker(db, handlers, lease_seconds=10, global_limit=2)
    worker.run_once()
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        with db.session() as s:
            t = s.get(Task, task_id)
            if t is not None and t.status == "COMPLETED":
                assert t.evidence is not None and t.evidence.get("validator_passed") is True
                arts = s.query(Artifact).filter(Artifact.task_id == task_id).all()
                assert len(arts) == 1
                break
        time.sleep(0.1)
    else:
        raise AssertionError("Worker did not complete the pending research task in time")
    worker.stop()
