"""Phase 9 exit test (H4): 3 JDs -> 3 tailored resumes, zero unsupported facts, false blocked."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient

from backend.agents.base import AgentContext, run_agent_lifecycle
from backend.agents.registry import discover_manifests, load_agent
from backend.agents.resume.engine import validate_tailored_resume
from backend.agents.resume.types import ExperienceEntry, MasterResume, TailoredResume
from backend.api.main import create_app
from backend.core.config import Settings
from evals.runner import run_eval


def _master() -> dict[str, object]:
    return {
        "full_name": "Shivram Sharma",
        "email": "shivram@example.com",
        "phone": "+91 9876543210",
        "location": "Jaipur, India",
        "headline": "Python & Full-Stack Software Engineer",
        "verified_skills": [
            "Python",
            "Django",
            "FastAPI",
            "React",
            "TypeScript",
            "SQLite",
            "PostgreSQL",
            "Git",
        ],
        "experience": [
            {
                "employer": "CodeSarthi",
                "title": "Full-Stack Developer",
                "start_date": "2024-01",
                "end_date": "2026-12",
                "bullets": [
                    "Built Django and React web platform serving 500 students.",
                    "Reduced API response latency by 35% using PostgreSQL indexes.",
                ],
                "skills": ["Python", "Django", "React", "PostgreSQL"],
            },
            {
                "employer": "CodingNovas",
                "title": "Backend Engineer",
                "start_date": "2023-06",
                "end_date": "2023-12",
                "bullets": [
                    "Developed FastAPI REST endpoints with 20 automated pytest checks.",
                ],
                "skills": ["Python", "FastAPI", "SQLite"],
            },
        ],
        "education": [
            {"institution": "Rajasthan Technical University", "degree": "B.Tech CS", "year": "2026"}
        ],
        "projects": [
            {
                "name": "NOVAOS",
                "summary": "Local-first multi-brain workflow engine built with Python and React.",
                "tech": ["Python", "FastAPI", "React", "TypeScript"],
                "url": "https://example.com/novaos",
            }
        ],
    }


def test_exit_3_tailored_resumes_zero_unsupported_and_false_claim_blocked(tmp_path: Path) -> None:
    """Exit test (H4): 3 JDs produce 3 verified resumes; deliberately false claim is blocked."""
    manifests = discover_manifests()
    assert "resume" in manifests
    assert manifests["resume"].test_only is False

    jds = [
        (
            "Acme API",
            "Python FastAPI Backend Engineer",
            "Need Python, FastAPI, PostgreSQL, Redis, and Docker experience.",
            {"redis", "docker"},
        ),
        (
            "WebLabs",
            "Full-Stack Django React Developer",
            "Looking for Django, React, TypeScript, and PostgreSQL skills.",
            set(),
        ),
        (
            "CloudAI",
            "AI Platform Engineer",
            "Requires Python, FastAPI, PyTorch, Kubernetes, and AWS.",
            {"pytorch", "kubernetes", "aws"},
        ),
    ]

    plugin = load_agent("resume")
    for company, title, jd, expected_gaps in jds:
        res = run_agent_lifecycle(
            plugin,
            AgentContext(
                task_id=f"jd-{company}",
                description=jd,
                inputs={
                    "master_resume": _master(),
                    "job_description": jd,
                    "job_title": title,
                    "company": company,
                    "output_dir": str(tmp_path),
                },
            ),
        )
        assert res.validated is True
        assert res.validation_errors == []
        tailored = res.raw_output["tailored"]
        assert expected_gaps.issubset(set(tailored["missing_skills"]))
        exports = res.raw_output["exports"]
        assert Path(exports["pdf"]).read_bytes().startswith(b"%PDF-")
        doc = Document(exports["docx"])
        assert any("Shivram Sharma" in p.text for p in doc.paragraphs)
        assert Path(exports["cover_letter"]).is_file()

    # Deliberately false claims MUST be blocked by validator!
    master_obj = MasterResume.model_validate(_master())
    forged = TailoredResume(
        target_title="Fake Role",
        target_company="EvilCorp",
        full_name="Shivram Sharma",
        email="shivram@example.com",
        phone="+91 9876543210",
        location="Jaipur, India",
        headline="Principal Engineer",
        matched_skills=["Kubernetes"],
        missing_skills=[],
        selected_skills=["Python", "Kubernetes"],
        experience=[
            ExperienceEntry(
                employer="Google",
                title="Staff Engineer",
                start_date="2020-01",
                end_date="2022-01",
                bullets=["Scaled system to 999999 users."],
                skills=["Kubernetes"],
            )
        ],
        education=master_obj.education,
        projects=master_obj.projects,
        cover_letter="test",
    )
    errs = validate_tailored_resume(forged, master_obj)
    assert any("Unsupported skill" in e and "Kubernetes" in e for e in errs)
    assert any("Unsupported experience entry" in e and "Google" in e for e in errs)
    assert any("Unsupported numeric claim" in e and "999999" in e for e in errs)

    # API test
    db_url = f"sqlite:///{(tmp_path / 'p9.db').as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup", json={"username": "owner", "password": "VeryStrongPassword99!"}
        )
        headers = {"X-CSRF-Token": setup.json()["csrf_token"]}
        resp = client.post(
            "/api/resume/tailor",
            json={
                "master_resume": _master(),
                "job_description": "Python FastAPI PostgreSQL",
                "job_title": "Backend Engineer",
                "company": "Acme",
            },
            headers=headers,
        )
        assert resp.status_code == 200
        assert len(resp.json()["artifact_ids"]) == 3
        assert len(client.get("/api/resume/artifacts").json()) == 3

    metrics = run_eval()
    assert metrics["total_commands"] >= 75
    assert metrics["failures"] == []
