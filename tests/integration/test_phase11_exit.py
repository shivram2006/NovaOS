"""Phase 11 exit test (H6): 5 notices, hash diff, corrigenda, reminders, age boundaries."""

from __future__ import annotations

from datetime import date

from backend.agents.base import AgentContext, run_agent_lifecycle
from backend.agents.govt_jobs.engine import (
    compute_deadline_reminders,
    detect_changed_notices,
    evaluate_eligibility,
    load_govt_boards,
)
from backend.agents.govt_jobs.types import CandidateProfile, GovtNotice
from backend.agents.registry import discover_manifests, load_agent
from evals.runner import run_eval


def _five_notices() -> list[GovtNotice]:
    return [
        GovtNotice(
            notice_id="ssc-1",
            board="SSC",
            title="SSC Scientific Assistant",
            official_url="https://ssc.gov.in/notices/sa.pdf",
            pdf_page_ref=4,
            required_qualifications=["B.Tech CS", "B.Sc CS"],
            min_age=18,
            max_age=30,
            cutoff_date=date(2026, 8, 1),
            category_relaxation_years={"UR": 0, "OBC": 3, "SC": 5, "ST": 5},
            application_fee_inr=100,
            start_date=date(2026, 12, 1),
            last_date=date(2027, 1, 6),  # 7 days from 2026-12-30
        ),
        GovtNotice(
            notice_id="upsc-1",
            board="UPSC",
            title="UPSC Programmer",
            official_url="https://upsc.gov.in/notices/prog.pdf",
            pdf_page_ref=2,
            required_qualifications=["MCA", "B.Tech CS"],
            min_age=21,
            max_age=30,
            cutoff_date=date(2026, 8, 1),
            category_relaxation_years={"UR": 0, "OBC": 3, "SC": 5},
            start_date=date(2026, 12, 1),
            last_date=date(2027, 1, 2),  # 3 days from 2026-12-30
        ),
        GovtNotice(
            notice_id="rpsc-1",
            board="RPSC",
            title="RPSC Programmer 2026",
            official_url="https://rpsc.rajasthan.gov.in/prog.pdf",
            pdf_page_ref=6,
            required_qualifications=["B.Tech CS"],
            min_age=21,
            max_age=40,
            cutoff_date=date(2027, 1, 1),
            category_relaxation_years={"UR": 0, "OBC": 5},
            start_date=date(2026, 12, 1),
            last_date=date(2026, 12, 31),  # 1 day from 2026-12-30
        ),
        GovtNotice(
            notice_id="isro-1",
            board="ISRO",
            title="ISRO Scientist/Engineer SC",
            official_url="https://www.isro.gov.in/sc.pdf",
            pdf_page_ref=3,
            required_qualifications=["B.Tech Mechanical"],
            min_age=18,
            max_age=28,
            cutoff_date=date(2026, 8, 1),
            category_relaxation_years={"UR": 0, "OBC": 3},
            start_date=date(2026, 12, 1),
            last_date=date(2027, 1, 20),
        ),
        GovtNotice(
            notice_id="drdo-1-corr",
            board="DRDO",
            title="DRDO Scientist B (Corrigendum)",
            official_url="https://www.drdo.gov.in/drdo-corr.pdf",
            pdf_page_ref=1,
            required_qualifications=["B.Tech CS"],
            min_age=18,
            max_age=28,
            cutoff_date=date(2026, 8, 1),
            category_relaxation_years={"UR": 0, "OBC": 3},
            start_date=date(2026, 12, 1),
            last_date=date(2027, 1, 25),
            is_corrigendum=True,
            supersedes_notice_id="drdo-1",
        ),
    ]


def test_exit_5_govt_notices_corrigenda_hashes_and_reminders() -> None:
    """Exit test (H6): 5 notices checked in code, reminders at 7/3/1 days, hash diff works."""
    assert len(load_govt_boards()) >= 9
    manifests = discover_manifests()
    assert "govt_jobs" in manifests
    assert manifests["govt_jobs"].test_only is False

    notices = _five_notices()
    plugin = load_agent("govt_jobs")
    res = run_agent_lifecycle(
        plugin,
        AgentContext(
            task_id="h6-test",
            description="Check 5 official notices",
            inputs={
                "notices": [n.model_dump(mode="json") for n in notices],
                "candidate": {
                    "dob": "2000-05-10",
                    "category": "UR",
                    "qualifications": ["B.Tech CS"],
                },
                "today": "2026-12-30",
            },
        ),
    )
    assert res.validated is True
    by_id = {r["notice_id"]: r for r in res.raw_output["results"]}
    assert by_id["ssc-1"]["status"] == "ELIGIBLE"
    assert by_id["upsc-1"]["status"] == "ELIGIBLE"
    assert by_id["rpsc-1"]["status"] == "ELIGIBLE"
    assert by_id["isro-1"]["status"] == "NOT_ELIGIBLE"  # qualification mismatch
    assert by_id["drdo-1-corr"]["status"] == "ELIGIBLE"
    assert by_id["ssc-1"]["pdf_page_ref"] == 4

    windows = {r["notice_id"]: r["window"] for r in res.raw_output["reminders"]}
    assert windows == {"ssc-1": "7_day", "upsc-1": "3_day", "rpsc-1": "1_day"}

    # Hash diff skips unchanged PDFs
    changed, updated = detect_changed_notices({}, [("ssc-1", b"pdf-v1")])
    assert changed == ["ssc-1"]
    changed2, _ = detect_changed_notices(updated, [("ssc-1", b"pdf-v1")])
    assert changed2 == []
    changed3, _ = detect_changed_notices(updated, [("ssc-1", b"pdf-v2-corrigendum")])
    assert changed3 == ["ssc-1"]

    # Superseded notice suppressed from reminders
    old = notices[4].model_copy(
        update={
            "notice_id": "drdo-1",
            "is_corrigendum": False,
            "supersedes_notice_id": None,
            "last_date": date(2027, 1, 2),
        }
    )
    rems = compute_deadline_reminders([*notices, old], today=date(2026, 12, 30))
    assert not any(r.notice_id == "drdo-1" for r in rems)


def test_age_boundary_cases_and_needs_check() -> None:
    notice = GovtNotice(
        notice_id="edge-1",
        board="SSC",
        title="Edge Test",
        official_url="https://ssc.gov.in/edge.pdf",
        required_qualifications=["B.Tech CS"],
        min_age=18,
        max_age=30,
        cutoff_date=date(2026, 8, 1),
        category_relaxation_years={"UR": 0, "OBC": 3},
        start_date=date(2026, 7, 1),
        last_date=date(2026, 8, 15),
    )

    # Exactly 18 years old on cut-off -> ELIGIBLE
    r1 = evaluate_eligibility(
        notice, CandidateProfile(dob=date(2008, 8, 1), category="UR", qualifications=["B.Tech CS"])
    )
    assert r1.status == "ELIGIBLE" and r1.age_on_cutoff_years == 18

    # 1 day shy of 18 -> NOT_ELIGIBLE
    r2 = evaluate_eligibility(
        notice, CandidateProfile(dob=date(2008, 8, 2), category="UR", qualifications=["B.Tech CS"])
    )
    assert r2.status == "NOT_ELIGIBLE" and r2.age_on_cutoff_years == 17

    # 31 years old UR -> NOT_ELIGIBLE; OBC (+3 yr relaxation) -> ELIGIBLE
    r3 = evaluate_eligibility(
        notice, CandidateProfile(dob=date(1995, 1, 1), category="UR", qualifications=["B.Tech CS"])
    )
    assert r3.status == "NOT_ELIGIBLE"
    r4 = evaluate_eligibility(
        notice, CandidateProfile(dob=date(1995, 1, 1), category="OBC", qualifications=["B.Tech CS"])
    )
    assert r4.status == "ELIGIBLE" and r4.effective_max_age == 33

    # Missing DOB or unknown category relaxation -> NEEDS_CHECK
    assert evaluate_eligibility(
        notice, CandidateProfile(dob=None, category="UR", qualifications=["B.Tech CS"])
    ).status == "NEEDS_CHECK"
    assert evaluate_eligibility(
        notice,
        CandidateProfile(dob=date(2000, 1, 1), category="PwBD", qualifications=["B.Tech CS"]),
    ).status == "NEEDS_CHECK"

    # Leap-year birthday (Feb 29, 2008) checked on Aug 1, 2026 -> 18 yrs
    assert evaluate_eligibility(
        notice, CandidateProfile(dob=date(2008, 2, 29), category="UR", qualifications=["B.Tech CS"])
    ).status == "ELIGIBLE"


def test_golden_eval_includes_phase11_commands() -> None:
    metrics = run_eval()
    assert metrics["total_commands"] >= 85
    assert metrics["failures"] == []
