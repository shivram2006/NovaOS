"""Deduplication, scam detection, filtering, scoring, and H4 package builder (Part H5)."""

from __future__ import annotations

import re

from backend.agents.private_jobs.types import (
    ApplicationPackage,
    FlaggedScamJob,
    JobListing,
    JobPreferences,
    RankedJob,
)
from backend.agents.resume.engine import tailor_resume
from backend.agents.resume.types import MasterResume

_PERSONAL_DOMAINS = frozenset(
    {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "rediffmail.com"}
)
_FEE_RE = re.compile(
    r"(?i)\b(registration fee|security deposit|training fee|pay to apply|"
    r"laptop deposit|upfront fee)\b"
)
_UNREALISTIC_RE = re.compile(
    r"(?i)\b(guaranteed \$\d+/\s*hr|earn 10 lakh per week|no experience.{0,20}high pay)\b"
)
_COPIED_RE = re.compile(r"(?i)\b(lorem ipsum|insert company name|\[company\])\b")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def deduplicate_listings(
    listings: list[JobListing],
) -> tuple[list[tuple[JobListing, list[str]]], int]:
    """Deduplicate cross-source listings by normalized `(company, title)`."""
    seen: dict[tuple[str, str], tuple[JobListing, list[str]]] = {}
    dupes = 0
    for item in listings:
        key = (_norm(item.company), _norm(item.title))
        if key not in seen:
            seen[key] = (item, [item.source])
        else:
            dupes += 1
            existing, sources = seen[key]
            if item.source not in sources:
                sources.append(item.source)
            # Keep the listing with richer description / salary details
            if len(item.description) > len(existing.description) or (
                existing.max_salary_lpa is None and item.max_salary_lpa is not None
            ):
                seen[key] = (item, sources)
    return list(seen.values()), dupes


def detect_job_scam(listing: JobListing) -> FlaggedScamJob | None:
    text = f"{listing.title}\n{listing.description}"
    flags: list[str] = []
    risk = 0
    if _FEE_RE.search(text):
        flags.append("upfront_or_registration_fee")
        risk += 60
    if _UNREALISTIC_RE.search(text):
        flags.append("unrealistic_pay_claim")
        risk += 45
    if _COPIED_RE.search(text):
        flags.append("copied_template_details")
        risk += 40
    if listing.recruiter_email and "@" in listing.recruiter_email:
        domain = listing.recruiter_email.rsplit("@", 1)[1].strip().lower()
        if domain in _PERSONAL_DOMAINS:
            flags.append("personal_email_recruiter")
            risk += 35
    if (
        listing.max_salary_lpa is not None
        and listing.experience_years <= 1.0
        and listing.max_salary_lpa >= 80.0
    ):
        flags.append("extreme_entry_salary")
        risk += 40

    if risk >= 35:
        return FlaggedScamJob(listing=listing, flags=flags, risk_score=min(100, risk))
    return None


def filter_and_rank_jobs(
    listings: list[JobListing],
    prefs: JobPreferences,
) -> tuple[list[RankedJob], list[FlaggedScamJob], int]:
    """Deduplicate, flag scams, filter by salary/exp/remote, and score matches."""
    unique_pairs, dup_count = deduplicate_listings(listings)
    scam_flagged: list[FlaggedScamJob] = []
    ranked: list[RankedJob] = []
    role_tokens = [r.lower() for r in prefs.roles]
    skill_map = {s.lower(): s for s in prefs.verified_skills}

    for listing, sources in unique_pairs:
        scam = detect_job_scam(listing)
        if scam is not None:
            scam_flagged.append(scam)
            continue

        if prefs.remote_only and not listing.is_remote:
            continue
        if listing.max_salary_lpa is not None and listing.max_salary_lpa < prefs.min_salary_lpa:
            continue
        if listing.experience_years > prefs.max_experience_years:
            continue

        text_lower = f"{listing.title} {listing.description}".lower()
        role_hits = [r for r in role_tokens if r in text_lower]
        matched_skills = [skill_map[s.lower()] for s in listing.skills if s.lower() in skill_map]
        for sk_low, sk_orig in skill_map.items():
            if sk_orig not in matched_skills and sk_low in text_lower:
                matched_skills.append(sk_orig)

        score = (
            min(35.0, len(role_hits) * 10.0)
            + min(40.0, len(matched_skills) * 12.0)
            + (10.0 if listing.is_remote else 0.0)
            + (min(15.0, listing.max_salary_lpa) if listing.max_salary_lpa else 5.0)
        )
        reasons = [
            f"Roles matched: {', '.join(role_hits) or 'general'}",
            f"Skills matched: {', '.join(matched_skills) or 'none'}",
            f"Remote: {'yes' if listing.is_remote else 'no'}",
        ]
        if listing.max_salary_lpa is not None:
            reasons.append(f"Salary up to {listing.max_salary_lpa:.1f} LPA")

        ranked.append(
            RankedJob(
                listing=listing,
                score=round(score, 1),
                matched_skills=matched_skills,
                reasons=reasons,
                duplicate_sources=sources,
            )
        )

    ranked.sort(key=lambda r: r.score, reverse=True)
    return ranked, scam_flagged, dup_count


def build_application_package(
    ranked_job: RankedJob,
    master: MasterResume,
) -> ApplicationPackage:
    """Request a verified tailored resume from H4 and prepare form Q&A drafts."""
    job = ranked_job.listing
    tailored = tailor_resume(
        master,
        job_description=job.description,
        target_title=job.title,
        target_company=job.company,
    )
    if not tailored.valid:
        raise ValueError(f"H4 resume validation failed: {tailored.validation_errors}")

    answers = {
        "why_this_role": (
            f"My verified experience with {', '.join(tailored.matched_skills[:4]) or 'Python/web'} "
            f"matches the requirements for {job.title} at {job.company}."
        ),
        "relevant_skills": ", ".join(tailored.matched_skills) or "See attached resume",
        "honest_gaps": (
            ", ".join(tailored.missing_skills)
            if tailored.missing_skills
            else "No major gaps noted."
        ),
        "availability": "Available to discuss joining timeline upon interview.",
    }
    return ApplicationPackage(
        job_id=job.id,
        company=job.company,
        title=job.title,
        url=job.url,
        tailored_resume_valid=tailored.valid,
        matched_skills=tailored.matched_skills,
        missing_skills=tailored.missing_skills,
        cover_letter=tailored.cover_letter,
        form_answers=answers,
        requires_approval=True,
    )
