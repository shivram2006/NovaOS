"""Phase 8 exit test (H3): >=8 verified citations, contradictions/gaps, PDF/DOCX/XLSX/CSV."""

from __future__ import annotations

import csv
from pathlib import Path

import httpx
from docx import Document
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend.agents.base import AgentContext, run_agent_lifecycle
from backend.agents.registry import discover_manifests, load_agent
from backend.api.main import create_app
from backend.core.config import Settings
from evals.runner import run_eval


def _sources_and_pages() -> tuple[list[dict[str, object]], dict[str, str]]:
    items = [
        (
            "s1",
            "SQLite WAL Docs",
            "https://www.sqlite.org/wal.html",
            "SQLite WAL enables concurrent readers with a single writer locally.",
        ),
        (
            "s2",
            "PostgreSQL Docs",
            "https://www.postgresql.org/docs/current/",
            "PostgreSQL supports multi-writer concurrency and pgvector extensions.",
        ),
        (
            "s3",
            "FastAPI Docs",
            "https://fastapi.tiangolo.com/",
            "FastAPI provides async Python API performance and Pydantic validation.",
        ),
        (
            "s4",
            "Python Docs",
            "https://docs.python.org/3.11/",
            "Python 3.11 delivers faster runtime execution and typing improvements.",
        ),
        (
            "s5",
            "SQLAlchemy Docs",
            "https://docs.sqlalchemy.org/en/20/",
            "SQLAlchemy ORM works across both SQLite and PostgreSQL backends.",
        ),
        (
            "s6",
            "Alembic Docs",
            "https://github.com/sqlalchemy/alembic",
            "Alembic manages versioned schema migrations safely across databases.",
        ),
        (
            "s7",
            "Bench Blog A",
            "https://example.com/bench-a",
            "SQLite delivers lower latency than PostgreSQL for single-user desktop apps.",
        ),
        (
            "s8",
            "Bench Blog B",
            "https://example.com/bench-b",
            "SQLite slows down under heavy multi-writer web traffic compared to PostgreSQL.",
        ),
    ]
    sources = [
        {
            "id": sid,
            "title": title,
            "url": url,
            "accessed_date": "2026-12-30",
            "excerpt": excerpt,
        }
        for sid, title, url, excerpt in items
    ]
    pages = {
        url: f"<html><body><h1>{title}</h1><p>{excerpt}</p></body></html>"
        for _, title, url, excerpt in items
    }
    return sources, pages


def _sample_claims() -> list[dict[str, object]]:
    return [
        {
            "claim_id": "c1",
            "question": "Concurrency model",
            "statement": "SQLite WAL enables concurrent readers with a single writer.",
            "source_ids": ["s1", "s5"],
            "polarity": "positive",
        },
        {
            "claim_id": "c2",
            "question": "Concurrency model",
            "statement": "SQLite slows down under heavy multi-writer web traffic.",
            "source_ids": ["s8"],
            "polarity": "negative",
        },
        {
            "claim_id": "c3",
            "question": "Production database",
            "statement": "PostgreSQL supports multi-writer concurrency and pgvector.",
            "source_ids": ["s2", "s5"],
            "polarity": "positive",
        },
        {
            "claim_id": "c4",
            "question": "Backend framework",
            "statement": "FastAPI provides async Python validation and Alembic handles migrations.",
            "source_ids": ["s3", "s4", "s6"],
            "polarity": "neutral",
        },
        {
            "claim_id": "c5",
            "question": "Local latency",
            "statement": "SQLite delivers lower latency for single-user desktop apps.",
            "source_ids": ["s7"],
            "polarity": "positive",
        },
    ]


def test_exit_deep_research_8_verified_sources_and_exports(tmp_path: Path) -> None:
    """Exit test (H3): 8 sources verified open & claim-supported, exported PDF/DOCX/XLSX/CSV."""
    manifests = discover_manifests()
    assert "research" in manifests
    assert manifests["research"].test_only is False

    sources, pages = _sources_and_pages()
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, text=pages[str(req.url)])
        if str(req.url) in pages
        else httpx.Response(404, text="not found")
    )

    plugin = load_agent("research")
    res = run_agent_lifecycle(
        plugin,
        AgentContext(
            task_id="h3-test",
            description="SQLite vs PostgreSQL for local-first apps",
            inputs={
                "topic": "SQLite vs PostgreSQL",
                "questions": [
                    "Concurrency model",
                    "Production database",
                    "Unanswered cost question",
                ],
                "sources": sources,
                "claims": _sample_claims(),
                "output_dir": str(tmp_path),
            },
            tools={
                "verify_transport": transport,
                "verify_resolver": lambda _h: ["93.184.216.34"],
            },
        ),
    )
    assert res.validated is True
    ver = res.raw_output["verification"]
    assert ver["total_sources"] == 8
    assert ver["reachable_count"] == 8
    assert ver["supported_count"] == 8
    assert ver["all_passed"] is True

    rep = res.raw_output["report"]
    assert len(rep["contradictions"]) == 1
    assert "Unanswered cost question" in rep["gaps"]

    exports = res.raw_output["exports"]
    assert Path(exports["pdf"]).read_bytes().startswith(b"%PDF-")

    docx_doc = Document(exports["docx"])
    assert any("SQLite vs PostgreSQL" in p.text for p in docx_doc.paragraphs)

    wb = load_workbook(exports["xlsx"])
    assert "Claims" in wb.sheetnames and "Sources" in wb.sheetnames
    assert wb["Sources"].max_row == 9  # header + 8 sources

    with Path(exports["csv"]).open(encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert len(rows) == 6  # header + 5 claims

    # API library route test
    db_url = f"sqlite:///{(tmp_path / 'p8.db').as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup", json={"username": "owner", "password": "VeryStrongPassword99!"}
        )
        headers = {"X-CSRF-Token": setup.json()["csrf_token"]}
        built = client.post(
            "/api/research/build",
            json={
                "topic": "SQLite vs PostgreSQL",
                "sources": sources,
                "claims": _sample_claims(),
            },
            headers=headers,
        )
        assert built.status_code == 200
        assert len(built.json()["artifact_ids"]) == 4

        lib = client.get("/api/research/library").json()
        assert len(lib) == 4

    metrics = run_eval()
    assert metrics["total_commands"] >= 70
    assert metrics["failures"] == []
