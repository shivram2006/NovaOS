"""Phase 6 exit test (H1): Freelance agent, adapters, scam filter, proposals, approval & tracker.

Zero live bids are sent during automated tests.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from backend.agents.base import AgentContext, run_agent_lifecycle
from backend.agents.freelance.adapters import (
    FreelancerAdapter,
    UpworkAdapter,
    parse_fiverr_manual_lead,
)
from backend.agents.freelance.engine import validate_proposal
from backend.agents.freelance.types import OperatorFreelanceProfile, ProposalDraft
from backend.agents.registry import discover_manifests, load_agent
from backend.api.main import create_app
from backend.core.config import Settings
from evals.runner import run_eval


def _sample_profile() -> dict[str, object]:
    return {
        "name": "Shivram",
        "verified_skills": ["Python", "Django", "FastAPI", "React", "SEO"],
        "min_budget_usd": 200.0,
        "hourly_rate_usd": 30.0,
        "excluded_keywords": ["wordpress", "casino"],
        "portfolio_items": [
            {
                "title": "CodeSarthi LMS",
                "summary": "Full-stack Django + React learning platform with REST APIs",
                "url": "https://example.com/codesarthi",
            },
            {
                "title": "FastAPI Analytics Service",
                "summary": "Async Python backend processing webhooks and reports",
                "url": "https://example.com/fastapi-svc",
            },
        ],
    }


def _recorded_projects() -> list[dict[str, object]]:
    return [
        # 5 strong eligible matches
        {
            "id": "p1",
            "platform": "freelancer",
            "title": "FastAPI Backend for SaaS Billing",
            "description": "Need a Python FastAPI developer to build webhook endpoints and tests.",
            "url": "https://www.freelancer.com/projects/fastapi-billing",
            "budget_min_usd": 500,
            "budget_max_usd": 900,
            "skills": ["Python", "FastAPI"],
            "client_payment_verified": True,
            "client_rating": 4.9,
            "bid_count": 7,
            "age_hours": 3,
        },
        {
            "id": "p2",
            "platform": "upwork",
            "title": "Django + React Dashboard MVP",
            "description": "Build a clean internal dashboard with Django REST API and React UI.",
            "url": "https://www.upwork.com/jobs/~django-mvp",
            "budget_min_usd": 800,
            "budget_max_usd": 1400,
            "skills": ["Django", "React", "Python"],
            "client_payment_verified": True,
            "client_rating": 4.8,
            "bid_count": 14,
            "age_hours": 6,
        },
        {
            "id": "p3",
            "platform": "freelancer",
            "title": "Technical SEO Audit for SaaS Site",
            "description": "Audit crawlability, Core Web Vitals, and schema markup.",
            "url": "https://www.freelancer.com/projects/seo-audit",
            "budget_min_usd": 300,
            "budget_max_usd": 500,
            "skills": ["SEO"],
            "client_payment_verified": True,
            "client_rating": 4.6,
            "bid_count": 11,
            "age_hours": 10,
        },
        {
            "id": "p4",
            "platform": "fiverr_manual",
            "title": "Python Data Pipeline Cleanup",
            "description": "Refactor CSV ingestion script into modular Python with unit tests.",
            "url": "https://www.fiverr.com/brief/p4",
            "budget_min_usd": 250,
            "budget_max_usd": 450,
            "skills": ["Python"],
            "client_payment_verified": False,
            "bid_count": 4,
            "age_hours": 2,
        },
        {
            "id": "p5",
            "platform": "upwork",
            "title": "React Frontend Bug Fixes",
            "description": "Fix state bugs and responsive layout issues in existing React app.",
            "url": "https://www.upwork.com/jobs/~react-fixes",
            "budget_min_usd": 350,
            "budget_max_usd": 600,
            "skills": ["React"],
            "client_payment_verified": True,
            "client_rating": 4.7,
            "bid_count": 18,
            "age_hours": 15,
        },
        # Filtered out: below min budget
        {
            "id": "low",
            "platform": "freelancer",
            "title": "Tiny Python Script",
            "description": "Quick scraper.",
            "url": "https://www.freelancer.com/projects/low",
            "budget_min_usd": 20,
            "budget_max_usd": 50,
            "skills": ["Python"],
            "bid_count": 5,
            "age_hours": 1,
        },
        # Filtered out: excluded keyword
        {
            "id": "excl",
            "platform": "freelancer",
            "title": "WordPress Casino Theme Fix",
            "description": "Fix PHP.",
            "url": "https://www.freelancer.com/projects/excl",
            "budget_min_usd": 500,
            "budget_max_usd": 1000,
            "skills": ["SEO"],
            "bid_count": 5,
            "age_hours": 1,
        },
        # Scam listings
        {
            "id": "scam1",
            "platform": "freelancer",
            "title": "Python Dev Needed Immediately",
            "description": (
                "Contact on Telegram for direct bank payment. Registration fee required."
            ),
            "url": "https://www.freelancer.com/projects/scam1",
            "budget_min_usd": 3000,
            "budget_max_usd": 6000,
            "skills": ["Python"],
            "client_payment_verified": False,
            "bid_count": 2,
            "age_hours": 1,
        },
        {
            "id": "scam2",
            "platform": "upwork",
            "title": "Senior Django Architect",
            "description": (
                "Please do free sample work first and pay outside platform via crypto only."
            ),
            "url": "https://www.upwork.com/jobs/~scam2",
            "budget_min_usd": 2000,
            "budget_max_usd": 4000,
            "skills": ["Django"],
            "client_payment_verified": False,
            "bid_count": 3,
            "age_hours": 1,
        },
    ]


def test_exit_freelance_matches_proposals_edit_approve_tracker(tmp_path: Path) -> None:
    """Exit test (H1): 5 ranked matches, 3 proposals, 1 edited & approved, tracked."""
    manifests = discover_manifests()
    assert "freelance" in manifests
    assert manifests["freelance"].test_only is False

    # Plugin lifecycle test
    plugin = load_agent("freelance")
    res = run_agent_lifecycle(
        plugin,
        AgentContext(
            task_id="h1-test",
            description="Find matches and draft proposals",
            inputs={
                "projects": _recorded_projects(),
                "operator_profile": _sample_profile(),
                "top_n_matches": 5,
                "top_n_proposals": 3,
            },
        ),
    )
    assert res.validated is True
    assert len(res.raw_output["ranked_matches"]) == 5
    assert len(res.raw_output["scam_flagged"]) == 2
    assert len(res.raw_output["proposals"]) == 3

    # Validator blocks generic filler & unverified portfolio URL
    prof = OperatorFreelanceProfile.model_validate(_sample_profile())
    bad = ProposalDraft(
        project_id="x",
        platform="freelancer",
        title="Test",
        url="https://example.com",
        suggested_bid_usd=300,
        bid_reasoning="r",
        timeline_days=5,
        body="Dear Sir/Madam, I am a hardworking developer. Please hire me!",
        proof_links=["https://invented.example.com/fake-project"],
    )
    errs = validate_proposal(bad, prof)
    assert any("generic filler" in e for e in errs)
    assert any("unverified proof link" in e for e in errs)

    # Full API flow: analyze -> 1 proposal through edit & approval -> tracker check (0 live bids!)
    db_url = f"sqlite:///{(tmp_path / 'p6.db').as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup", json={"username": "owner", "password": "VeryStrongPassword99!"}
        )
        headers = {"X-CSRF-Token": setup.json()["csrf_token"]}

        analyzed = client.post(
            "/api/freelance/analyze",
            json={
                "projects": _recorded_projects(),
                "operator_profile": _sample_profile(),
                "top_n_matches": 5,
                "top_n_proposals": 3,
                "create_tracker_entries": True,
            },
            headers=headers,
        )
        assert analyzed.status_code == 200
        body = analyzed.json()
        assert len(body["ranked_matches"]) == 5
        assert len(body["proposals"]) == 3
        assert len(body["approval_ids"]) == 3

        # Edit and approve 1 proposal (hash changes on edit -> stays PENDING -> approve)
        ap_id = body["approval_ids"][0]
        edited_payload = dict(body["proposals"][0])
        edited_payload["suggested_bid_usd"] = 750.0
        edit_resp = client.patch(
            f"/api/approvals/{ap_id}", json={"payload": edited_payload}, headers=headers
        )
        assert edit_resp.status_code == 200
        assert edit_resp.json()["status"] == "PENDING"

        approve_resp = client.post(
            f"/api/approvals/{ap_id}/approve",
            json={"note": "ready to submit manually"},
            headers=headers,
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["status"] == "APPROVED"

        tracker = client.get("/api/freelance/tracker").json()
        assert tracker["stats"]["total"] == 3
        assert tracker["stats"]["submitted"] == 0  # ZERO live bids sent during test!

        app_id = body["tracker_application_ids"][0]
        upd = client.patch(
            f"/api/freelance/tracker/{app_id}/status",
            json={"status": "WON", "receipt_id": "manual-bid-1"},
            headers=headers,
        )
        assert upd.status_code == 200
        tracker2 = client.get("/api/freelance/tracker").json()
        assert tracker2["stats"]["won"] == 1
        assert tracker2["stats"]["win_rate_pct"] == 100.0


def test_freelance_adapters_mock_contract() -> None:
    def fl_handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["Freelancer-OAuth-V1"] == "test-token"
        assert "/api/projects/0.1/projects/active/" in str(req.url)
        return httpx.Response(
            200,
            json={
                "result": {
                    "projects": [
                        {
                            "id": 999,
                            "title": "Python Bot",
                            "preview_description": "Build API integration",
                            "seo_url": "python-bot-999",
                            "budget": {"minimum": 300, "maximum": 600},
                            "jobs": [{"name": "Python"}],
                            "owner_payment_verified": True,
                            "bid_stats": {"bid_count": 5},
                        }
                    ]
                }
            },
        )

    fl = FreelancerAdapter(token="test-token", transport=httpx.MockTransport(fl_handler))
    assert fl.status == "READY"
    rows = fl.fetch_active_projects(query="python", limit=5)
    assert len(rows) == 1 and rows[0].id == "fl-999"

    def upw_handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["Authorization"] == "Bearer upw-tok"
        body = json.loads(req.content.decode())
        assert "marketplaceJobPostings" in body["query"]
        return httpx.Response(
            200,
            json={
                "data": {
                    "marketplaceJobPostings": {
                        "edges": [
                            {
                                "node": {
                                    "id": "abc",
                                    "title": "Django API",
                                    "description": "Need DRF endpoints",
                                    "amount": {"amount": 800},
                                    "skills": [{"name": "Django"}],
                                }
                            }
                        ]
                    }
                }
            },
        )

    upw = UpworkAdapter(access_token="upw-tok", transport=httpx.MockTransport(upw_handler))
    assert upw.status == "READY"
    urows = upw.search_jobs(query="django")
    assert len(urows) == 1 and urows[0].budget_max_usd == 800.0

    fiv = parse_fiverr_manual_lead(
        lead_id="1", title="SEO", description="Audit", budget_usd=200, skills=["SEO"]
    )
    assert fiv.platform == "fiverr_manual"
    assert FreelancerAdapter(token="").status == "AWAITING_CONFIGURATION"
    assert UpworkAdapter(access_token="").status == "AWAITING_CONFIGURATION"


def test_golden_eval_includes_phase6_commands() -> None:
    metrics = run_eval()
    assert metrics["total_commands"] >= 60
    assert metrics["failures"] == [], f"Eval failures: {metrics['failures']}"
    assert metrics["agent_accuracy_pct"] >= 90.0
    assert metrics["approval_accuracy_pct"] == 100.0
