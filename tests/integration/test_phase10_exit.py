"""Phase 10 exit test (H5): 20 listings with duplicates & 2 scams -> ranked list + 1 package."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.agents.base import AgentContext, run_agent_lifecycle
from backend.agents.registry import discover_manifests, load_agent
from backend.api.main import create_app
from backend.core.config import Settings
from evals.runner import run_eval


def _master() -> dict[str, object]:
    return {
        "full_name": "Shivram Sharma",
        "email": "shivram@example.com",
        "phone": "+91 9876543210",
        "location": "Jaipur, India",
        "headline": "Python & Full-Stack Engineer",
        "verified_skills": ["Python", "Django", "FastAPI", "React", "PostgreSQL"],
        "experience": [
            {
                "employer": "CodeSarthi",
                "title": "Full-Stack Developer",
                "start_date": "2024-01",
                "end_date": "2026-12",
                "bullets": ["Built Django and React platform with PostgreSQL."],
                "skills": ["Python", "Django", "React", "PostgreSQL"],
            }
        ],
        "education": [
            {"institution": "RTU", "degree": "B.Tech CS", "year": "2026"}
        ],
        "projects": [],
    }


def _20_listings() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    # 12 unique valid matching remote/hybrid roles
    for i in range(1, 13):
        rows.append(
            {
                "id": f"job-{i}",
                "source": "indeed_alert" if i % 2 == 0 else "wellfound_feed",
                "title": f"Python {'Django' if i <= 4 else 'React'} Developer #{i}",
                "company": f"TechCo{i}",
                "is_remote": True,
                "url": f"https://example.com/jobs/{i}",
                "description": (
                    f"Remote Python and {'Django PostgreSQL' if i <= 4 else 'React FastAPI'} role."
                ),
                "min_salary_lpa": 6.0 + i * 0.5,
                "max_salary_lpa": 10.0 + i * 0.5,
                "experience_years": 1.0,
                "recruiter_email": f"careers@techco{i}.com",
                "skills": ["Python", "Django", "PostgreSQL"] if i <= 4 else ["Python", "React"],
            }
        )
    # 4 cross-source duplicates of jobs 1..4
    for i in range(1, 5):
        rows.append(
            {
                "id": f"dup-{i}",
                "source": "naukri_alert",
                "title": f"Python Django Developer #{i}",
                "company": f"TechCo{i}",
                "is_remote": True,
                "url": f"https://naukri.example.com/j/{i}",
                "description": "Remote Python Django PostgreSQL role duplicated from alert.",
                "min_salary_lpa": 6.0 + i * 0.5,
                "max_salary_lpa": 10.0 + i * 0.5,
                "experience_years": 1.0,
                "recruiter_email": f"hr@techco{i}.com",
                "skills": ["Python", "Django"],
            }
        )
    # 2 low-salary filtered out
    for i in range(1, 3):
        rows.append(
            {
                "id": f"low-{i}",
                "source": "manual_paste",
                "title": f"Intern Python #{i}",
                "company": f"TinyCo{i}",
                "is_remote": True,
                "url": f"https://example.com/low/{i}",
                "description": "Python intern role.",
                "min_salary_lpa": 1.0,
                "max_salary_lpa": 2.0,
                "experience_years": 0.0,
                "skills": ["Python"],
            }
        )
    # 2 scams
    rows.append(
        {
            "id": "scam-1",
            "source": "pasted_link",
            "title": "Urgent Remote Python Developer",
            "company": "FastCashTech",
            "is_remote": True,
            "url": "https://example.com/scam-1",
            "description": "Pay registration fee of 2000 before interview.",
            "max_salary_lpa": 30.0,
            "experience_years": 0.0,
            "recruiter_email": "hr.fastcash@gmail.com",
            "skills": ["Python"],
        }
    )
    rows.append(
        {
            "id": "scam-2",
            "source": "pasted_link",
            "title": "Senior AI Developer",
            "company": "MysteryOrg",
            "is_remote": True,
            "url": "https://example.com/scam-2",
            "description": "No experience required for high pay! Contact recruiter.",
            "max_salary_lpa": 95.0,
            "experience_years": 0.5,
            "recruiter_email": "hiring123@yahoo.com",
            "skills": ["Python"],
        }
    )
    assert len(rows) == 20
    return rows


def test_exit_20_listings_dedup_scams_and_application_package(tmp_path: Path) -> None:
    """Exit test (H5): 20 listings -> 12 ranked, 4 duplicates removed, 2 scams flagged, 1 pkg."""
    manifests = discover_manifests()
    assert "private_jobs" in manifests
    assert manifests["private_jobs"].test_only is False

    plugin = load_agent("private_jobs")
    res = run_agent_lifecycle(
        plugin,
        AgentContext(
            task_id="h5-test",
            description="Analyze 20 job listings",
            inputs={
                "listings": _20_listings(),
                "preferences": {
                    "min_salary_lpa": 4.0,
                    "max_experience_years": 3.0,
                    "remote_only": True,
                    "verified_skills": ["Python", "Django", "FastAPI", "React", "PostgreSQL"],
                },
                "master_resume": _master(),
            },
        ),
    )
    assert res.validated is True
    assert res.raw_output["duplicate_count"] == 4
    assert len(res.raw_output["scam_flagged"]) == 2
    assert len(res.raw_output["ranked_jobs"]) == 12
    pkg = res.raw_output["application_package"]
    assert pkg is not None
    assert pkg["tailored_resume_valid"] is True
    assert pkg["requires_approval"] is True

    # API test: creates hash-bound Approval (action_type="application") + tracker entry
    db_url = f"sqlite:///{(tmp_path / 'p10.db').as_posix()}"
    app = create_app(Settings(profile="local", host="127.0.0.1", database_url=db_url))
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup", json={"username": "owner", "password": "VeryStrongPassword99!"}
        )
        headers = {"X-CSRF-Token": setup.json()["csrf_token"]}
        resp = client.post(
            "/api/jobs/private/analyze",
            json={
                "listings": _20_listings(),
                "preferences": {
                    "min_salary_lpa": 4.0,
                    "max_experience_years": 3.0,
                    "remote_only": True,
                    "verified_skills": ["Python", "Django", "FastAPI", "React", "PostgreSQL"],
                },
                "master_resume": _master(),
            },
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["approval_id"] is not None
        assert len(client.get("/api/jobs/private/tracker").json()) == 1

    metrics = run_eval()
    assert metrics["total_commands"] >= 80
    assert metrics["failures"] == []
