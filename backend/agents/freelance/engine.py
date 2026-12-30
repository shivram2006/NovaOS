"""Code-first filtering, scam detection, batch scoring, bid estimation, and proposal validator."""

from __future__ import annotations

import re

from backend.agents.freelance.types import (
    FreelanceProject,
    OperatorFreelanceProfile,
    ProposalDraft,
    RankedMatch,
    ScamAssessment,
)

_SCAM_RULES: list[tuple[str, re.Pattern[str], int]] = [
    (
        "off_platform_payment",
        re.compile(
            r"(?i)\b(telegram|whatsapp|western union|crypto only|direct bank|wire transfer|"
            r"outside platform|pay outside|off[- ]platform)\b"
        ),
        50,
    ),
    (
        "upfront_fee",
        re.compile(
            r"(?i)\b(registration fee|security deposit|upfront fee|pay to apply|processing fee)\b"
        ),
        60,
    ),
    (
        "free_sample_demand",
        re.compile(
            r"(?i)\b(free sample work|work for free first|unpaid test project|free prototype)\b"
        ),
        35,
    ),
    (
        "unclear_identity",
        re.compile(r"(?i)\b(no company name|dm me on @|contact\s+\w+@gmail\.com)\b"),
        30,
    ),
]

_GENERIC_PHRASES = (
    "dear sir/madam",
    "i am a hardworking",
    "100% satisfaction guaranteed",
    "i am very interested in your project",
    "please hire me",
    "look no further",
)


def detect_scam(project: FreelanceProject) -> ScamAssessment:
    """Detect scam signals deterministically in code before ranking or drafting."""
    combined = f"{project.title}\n{project.description}"
    flags: list[str] = []
    risk = 0
    for name, pattern, weight in _SCAM_RULES:
        if pattern.search(combined):
            flags.append(name)
            risk += weight
    if not project.client_payment_verified and project.budget_max_usd >= 5000:
        flags.append("high_budget_unverified_client")
        risk += 25
    return ScamAssessment(is_scam=(risk >= 40), risk_score=min(100, risk), flags=flags)


def filter_projects(
    projects: list[FreelanceProject],
    profile: OperatorFreelanceProfile,
) -> tuple[list[FreelanceProject], list[RankedMatch]]:
    """Filter projects by code first (budget, skills, excluded keywords, age, bids, scams)."""
    passed: list[FreelanceProject] = []
    scam_flagged: list[RankedMatch] = []
    excluded = [k.lower() for k in profile.excluded_keywords]
    my_skills = {s.lower() for s in profile.verified_skills}

    for proj in projects:
        scam = detect_scam(proj)
        if scam.is_scam:
            scam_flagged.append(
                RankedMatch(
                    project=proj,
                    score=0.0,
                    skill_overlap=[],
                    reason=f"Flagged as scam: {', '.join(scam.flags)}",
                    scam=scam,
                    suggested_bid_usd=0.0,
                    bid_reasoning="Do not bid on flagged scam listing.",
                )
            )
            continue

        if proj.budget_max_usd < profile.min_budget_usd:
            continue
        if proj.age_hours > profile.max_age_hours:
            continue
        if proj.bid_count > profile.max_bids:
            continue

        text_lower = f"{proj.title} {proj.description}".lower()
        if any(ex in text_lower for ex in excluded):
            continue

        proj_skills = {s.lower() for s in proj.skills}
        if my_skills and not my_skills.intersection(proj_skills):
            if not any(sk in text_lower for sk in my_skills):
                continue

        passed.append(proj)

    return passed, scam_flagged


def suggest_bid(
    project: FreelanceProject,
    profile: OperatorFreelanceProfile,
) -> tuple[float, str]:
    """Compute a grounded bid recommendation with transparent reasoning."""
    low = max(profile.min_budget_usd, project.budget_min_usd)
    high = max(low, project.budget_max_usd)
    midpoint = (low + high) / 2.0
    if project.bid_count <= 10:
        bid = round(min(high, midpoint * 1.05), 0)
        reason = (
            f"Low competition ({project.bid_count} bids); anchored slightly above midpoint "
            f"of ${low:.0f}–${high:.0f}."
        )
    elif project.bid_count <= 25:
        bid = round(midpoint, 0)
        reason = (
            f"Moderate competition ({project.bid_count} bids); priced at midpoint "
            f"of ${low:.0f}–${high:.0f}."
        )
    else:
        bid = round(max(low, midpoint * 0.9), 0)
        reason = (
            f"Higher competition ({project.bid_count} bids); priced competitively below midpoint "
            f"of ${low:.0f}–${high:.0f}."
        )
    return float(bid), reason


def rank_projects(
    projects: list[FreelanceProject],
    profile: OperatorFreelanceProfile,
    *,
    top_n: int = 5,
) -> tuple[list[RankedMatch], list[RankedMatch]]:
    """Filter, scam-check, score, and return `(top_matches, scam_flagged)`."""
    eligible, scam_flagged = filter_projects(projects, profile)
    my_skills = {s.lower(): s for s in profile.verified_skills}
    matches: list[RankedMatch] = []

    for proj in eligible:
        scam = detect_scam(proj)
        overlap = [my_skills[s.lower()] for s in proj.skills if s.lower() in my_skills]
        text_lower = f"{proj.title} {proj.description}".lower()
        for sk_low, sk_orig in my_skills.items():
            if sk_orig not in overlap and sk_low in text_lower:
                overlap.append(sk_orig)

        skill_score = min(40.0, len(overlap) * 14.0)
        budget_score = min(25.0, (proj.budget_max_usd / max(1.0, profile.min_budget_usd)) * 8.0)
        client_score = (15.0 if proj.client_payment_verified else 4.0) + (
            (proj.client_rating or 0.0) * 1.5
        )
        competition_score = max(0.0, 12.0 - proj.bid_count * 0.3)
        recency_score = max(0.0, 8.0 - (proj.age_hours / 12.0))
        raw_score = (
            skill_score
            + budget_score
            + client_score
            + competition_score
            + recency_score
            - scam.risk_score * 0.3
        )
        total = round(max(0.0, raw_score), 1)
        bid, bid_reason = suggest_bid(proj, profile)
        reason = (
            f"Matched skills: {', '.join(overlap) or 'general'}; "
            f"budget ${proj.budget_min_usd:.0f}–${proj.budget_max_usd:.0f}; "
            f"bids: {proj.bid_count}; "
            f"payment {'verified' if proj.client_payment_verified else 'unverified'}."
        )
        matches.append(
            RankedMatch(
                project=proj,
                score=total,
                skill_overlap=overlap,
                reason=reason,
                scam=scam,
                suggested_bid_usd=bid,
                bid_reasoning=bid_reason,
            )
        )

    matches.sort(key=lambda m: m.score, reverse=True)
    return matches[:top_n], scam_flagged


def validate_proposal(
    draft: ProposalDraft,
    profile: OperatorFreelanceProfile,
) -> list[str]:
    """Block generic filler text and any invented portfolio URLs or unverified claims."""
    errors: list[str] = []
    lower_body = draft.body.lower()
    for phrase in _GENERIC_PHRASES:
        if phrase in lower_body:
            errors.append(f"Blocked generic filler phrase: '{phrase}'.")

    if len(draft.body.strip()) < 80:
        errors.append("Proposal body is too short to address the client's specific problem.")

    if "?" not in draft.body:
        errors.append("Proposal must include at least one useful clarifying question.")

    allowed_urls = {
        item.get("url", "").strip() for item in profile.portfolio_items if item.get("url")
    }
    for link in draft.proof_links:
        if link not in allowed_urls:
            errors.append(f"Blocked unverified proof link not in operator portfolio: '{link}'.")

    return errors


def draft_proposal(
    match: RankedMatch,
    profile: OperatorFreelanceProfile,
) -> ProposalDraft:
    """Draft a specific, evidence-backed proposal tied strictly to operator profile facts."""
    proj = match.project
    skills_used = ", ".join(match.skill_overlap) if match.skill_overlap else "relevant engineering"
    relevant_proof = [
        item
        for item in profile.portfolio_items
        if any(
            s.lower() in (item.get("title", "") + " " + item.get("summary", "")).lower()
            for s in match.skill_overlap
        )
    ]
    if not relevant_proof and profile.portfolio_items:
        relevant_proof = profile.portfolio_items[:1]

    proof_lines = [
        f"- {item.get('title', 'Project')}: {item.get('summary', '')} ({item.get('url', '')})"
        for item in relevant_proof[:2]
    ]
    proof_links = [item["url"] for item in relevant_proof[:2] if item.get("url")]

    est_days = max(
        3, min(30, int(round(match.suggested_bid_usd / max(1.0, profile.hourly_rate_usd * 5))))
    )
    problem_excerpt = proj.description.strip().splitlines()[0][:180]
    proof_block = (
        chr(10).join(proof_lines) if proof_lines else "- Portfolio details available on request."
    )

    body = (
        f"Hi — regarding '{proj.title}':\n\n"
        f"Problem I see: {problem_excerpt}\n\n"
        f"Approach: I would deliver this cleanly using {skills_used}, starting with a scoped "
        "milestone, clear acceptance checks, and tested handoff documentation.\n\n"
        f"Relevant proof:\n"
        f"{proof_block}\n\n"
        f"Timeline & Bid: Estimated {est_days} day(s) at ${match.suggested_bid_usd:.0f} "
        f"({match.bid_reasoning})\n\n"
        "Quick question: Do you already have an existing codebase/API schema I should build on, "
        "or is this starting from scratch?"
    )
    draft = ProposalDraft(
        project_id=proj.id,
        platform=proj.platform,
        title=proj.title,
        url=proj.url,
        suggested_bid_usd=match.suggested_bid_usd,
        bid_reasoning=match.bid_reasoning,
        timeline_days=est_days,
        body=body,
        proof_links=proof_links,
    )
    errs = validate_proposal(draft, profile)
    draft.validation_errors = errs
    draft.valid = len(errs) == 0
    return draft
