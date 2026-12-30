"""Code-based eligibility calculator, hash diffing, and deadline reminders (Part H6)."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Literal

import yaml

from backend.agents.govt_jobs.types import (
    CandidateProfile,
    DeadlineReminder,
    EligibilityResult,
    GovtNotice,
)
from backend.core.config import PROJECT_ROOT

DEFAULT_BOARDS_YAML = PROJECT_ROOT / "config" / "govt_boards.yaml"


def load_govt_boards(path: Path | None = None) -> list[dict[str, object]]:
    cfg_path = path or DEFAULT_BOARDS_YAML
    if not cfg_path.is_file():
        return []
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("boards"), list):
        return list(raw["boards"])
    return []


def compute_content_hash(content: bytes) -> str:
    """Compute SHA-256 hash of a notice page or PDF bytes."""
    return hashlib.sha256(content).hexdigest()


def detect_changed_notices(
    previous_hashes: dict[str, str],
    fetched: list[tuple[str, bytes]],
) -> tuple[list[str], dict[str, str]]:
    """Return `(changed_notice_ids, updated_hashes)` — only changed content hits a model."""
    changed: list[str] = []
    updated = dict(previous_hashes)
    for notice_id, raw_bytes in fetched:
        digest = compute_content_hash(raw_bytes)
        if previous_hashes.get(notice_id) != digest:
            changed.append(notice_id)
            updated[notice_id] = digest
    return changed, updated


def exact_age_on_date(dob: date, as_of: date) -> tuple[int, int]:
    """Calculate exact `(completed_years, remaining_months)` of `dob` on `as_of`."""
    years = as_of.year - dob.year
    if (as_of.month, as_of.day) < (dob.month, dob.day):
        years -= 1
    months = (as_of.month - dob.month) % 12
    if as_of.day < dob.day:
        months = (months - 1) % 12
    return years, months


def evaluate_eligibility(
    notice: GovtNotice,
    candidate: CandidateProfile,
) -> EligibilityResult:
    """Compute eligibility strictly in code (NEVER by an LLM)."""
    cat = candidate.category.strip().upper()
    relaxation = notice.category_relaxation_years.get(cat)
    reasons: list[str] = []

    if relaxation is None:
        effective_max = notice.max_age
        cat_uncertain = cat != "UR"
        if cat_uncertain:
            reasons.append(
                f"Relaxation rule for category '{cat}' not listed in notice; manual check needed."
            )
    else:
        effective_max = notice.max_age + relaxation
        cat_uncertain = False
        if relaxation > 0:
            reasons.append(f"Applied +{relaxation} yr relaxation for category '{cat}'.")

    if candidate.dob is None:
        reasons.append("Candidate date of birth is missing.")
        return EligibilityResult(
            notice_id=notice.notice_id,
            board=notice.board,
            title=notice.title,
            status="NEEDS_CHECK",
            age_on_cutoff_years=None,
            age_on_cutoff_months=None,
            effective_max_age=effective_max,
            pdf_page_ref=notice.pdf_page_ref,
            official_url=notice.official_url,
            last_date=notice.last_date,
            reasons=reasons,
        )

    if candidate.dob > notice.cutoff_date:
        return EligibilityResult(
            notice_id=notice.notice_id,
            board=notice.board,
            title=notice.title,
            status="NOT_ELIGIBLE",
            age_on_cutoff_years=0,
            age_on_cutoff_months=0,
            effective_max_age=effective_max,
            pdf_page_ref=notice.pdf_page_ref,
            official_url=notice.official_url,
            last_date=notice.last_date,
            reasons=["Date of birth is after the notice cut-off date."],
        )

    years, months = exact_age_on_date(candidate.dob, notice.cutoff_date)
    reasons.append(
        f"Age on cut-off ({notice.cutoff_date.isoformat()}): {years}y {months}m "
        f"(allowed {notice.min_age}–{effective_max} yrs)."
    )

    if years < notice.min_age:
        reasons.append(f"Below minimum age {notice.min_age}.")
        return EligibilityResult(
            notice_id=notice.notice_id,
            board=notice.board,
            title=notice.title,
            status="NOT_ELIGIBLE",
            age_on_cutoff_years=years,
            age_on_cutoff_months=months,
            effective_max_age=effective_max,
            pdf_page_ref=notice.pdf_page_ref,
            official_url=notice.official_url,
            last_date=notice.last_date,
            reasons=reasons,
        )

    if years > effective_max:
        reasons.append(f"Exceeds maximum age {effective_max}.")
        return EligibilityResult(
            notice_id=notice.notice_id,
            board=notice.board,
            title=notice.title,
            status="NOT_ELIGIBLE",
            age_on_cutoff_years=years,
            age_on_cutoff_months=months,
            effective_max_age=effective_max,
            pdf_page_ref=notice.pdf_page_ref,
            official_url=notice.official_url,
            last_date=notice.last_date,
            reasons=reasons,
        )

    # Qualification check
    cand_quals = {q.strip().lower() for q in candidate.qualifications if q.strip()}
    req_quals = [q.strip().lower() for q in notice.required_qualifications if q.strip()]
    status: Literal["ELIGIBLE", "NOT_ELIGIBLE", "NEEDS_CHECK"]
    if not cand_quals and req_quals:
        reasons.append("Candidate qualifications missing; manual check needed.")
        status = "NEEDS_CHECK"
    elif req_quals and not any(req in cq or cq in req for req in req_quals for cq in cand_quals):
        reasons.append(
            f"Qualification mismatch: requires {notice.required_qualifications}."
        )
        status = "NOT_ELIGIBLE"
    elif cat_uncertain:
        status = "NEEDS_CHECK"
    else:
        reasons.append("Meets age and qualification criteria.")
        status = "ELIGIBLE"

    if notice.is_corrigendum:
        reasons.append(f"Corrigendum notice (supersedes {notice.supersedes_notice_id or 'prior'}).")

    return EligibilityResult(
        notice_id=notice.notice_id,
        board=notice.board,
        title=notice.title,
        status=status,
        age_on_cutoff_years=years,
        age_on_cutoff_months=months,
        effective_max_age=effective_max,
        pdf_page_ref=notice.pdf_page_ref,
        official_url=notice.official_url,
        last_date=notice.last_date,
        reasons=reasons,
    )


def compute_deadline_reminders(
    notices: list[GovtNotice],
    *,
    today: date,
) -> list[DeadlineReminder]:
    """Emit 7-day, 3-day, and 1-day reminders before official notice deadlines."""
    superseded = {n.supersedes_notice_id for n in notices if n.supersedes_notice_id}
    reminders: list[DeadlineReminder] = []
    for n in notices:
        if n.notice_id in superseded:
            continue
        days = (n.last_date - today).days
        window: Literal["7_day", "3_day", "1_day"]
        if days == 7:
            window = "7_day"
        elif days == 3:
            window = "3_day"
        elif days == 1:
            window = "1_day"
        else:
            continue
        reminders.append(
            DeadlineReminder(
                notice_id=n.notice_id,
                board=n.board,
                title=n.title,
                last_date=n.last_date,
                days_remaining=days,
                window=window,
            )
        )
    return reminders
