"""Deep Research planner, primary-source scorer, contradiction/gap analyzer, & citation verifier."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlparse

import httpx

from backend.agents.research.types import (
    CitationCheckItem,
    CitationVerificationResult,
    ContradictionNote,
    ResearchClaim,
    ResearchReport,
    ResearchSource,
)
from backend.security.untrusted import scan_for_injection
from backend.tools.network import ResolverFn, validate_safe_url

_PRIMARY_DOMAIN_HINTS = (
    ".gov",
    ".gov.in",
    ".nic.in",
    ".edu",
    ".ac.in",
    "docs.",
    "developer.",
    "developers.",
    "rfc-editor.org",
    "w3.org",
    "python.org",
    "postgresql.org",
    "sqlite.org",
    "fastapi.tiangolo.com",
    "github.com",
)

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "into", "over", "under", "more", "than",
        "can", "will", "about", "when", "which", "their", "there", "also", "been",
    }
)


def classify_source_type(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if any(hint in host for hint in _PRIMARY_DOMAIN_HINTS):
        return "primary"
    return "secondary"


def plan_questions(topic: str, *, max_questions: int = 5) -> list[str]:
    clean = topic.strip()
    questions = [
        f"What is {clean} and how does it work according to primary documentation?",
        f"What are the measurable strengths and limitations of {clean}?",
        f"What are the security, privacy, or compliance implications of {clean}?",
        f"What costs, quotas, or operational constraints apply to {clean}?",
        f"Where do independent or official sources disagree about {clean}?",
    ]
    return questions[:max_questions]


def _extract_terms(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]{4,}", text.lower())
    return [t for t in dict.fromkeys(tokens) if t not in _STOPWORDS][:12]


def build_report(
    *,
    topic: str,
    sources: list[ResearchSource],
    claims: list[ResearchClaim],
    questions: list[str] | None = None,
) -> ResearchReport:
    """Assemble structured research report with primary-source preference, contradictions & gaps."""
    planned_qs = questions if questions else plan_questions(topic)

    # Scan every untrusted source excerpt for prompt injection and rank primary first
    checked_sources: list[ResearchSource] = []
    for src in sources:
        flagged = bool(scan_for_injection(src.excerpt))
        s_type = (
            "primary"
            if src.source_type == "primary" or classify_source_type(src.url) == "primary"
            else "secondary"
        )
        checked_sources.append(
            src.model_copy(update={"source_type": s_type, "injection_flagged": flagged})
        )
    checked_sources.sort(key=lambda s: (0 if s.source_type == "primary" else 1, s.id))

    source_map = {s.id: s for s in checked_sources}

    # Detect contradictions where two claims on the same question have opposite polarity
    contradictions: list[ContradictionNote] = []
    by_question: dict[str, list[ResearchClaim]] = {}
    for claim in claims:
        key = claim.question.strip() or "general"
        by_question.setdefault(key, []).append(claim)

    for q_text, q_claims in by_question.items():
        pos = [c for c in q_claims if c.polarity == "positive"]
        neg = [c for c in q_claims if c.polarity == "negative"]
        if pos and neg:
            a, b = pos[0], neg[0]
            contradictions.append(
                ContradictionNote(
                    question=q_text,
                    claim_a=a.statement,
                    claim_b=b.statement,
                    source_ids=list(dict.fromkeys([*a.source_ids, *b.source_ids])),
                )
            )

    # Identify unanswered planned questions (gaps)
    answered_qs = {c.question.strip().lower() for c in claims if c.question.strip()}
    gaps = [q for q in planned_qs if q.strip().lower() not in answered_qs]

    primary_count = sum(1 for s in checked_sources if s.source_type == "primary")
    overall_conf: Literal["high", "medium", "low"]
    if primary_count >= 3 and len(contradictions) == 0:
        overall_conf = "high"
    elif len(checked_sources) >= 4:
        overall_conf = "medium"
    else:
        overall_conf = "low"

    # Recompute per-claim confidence based on linked source types
    enriched_claims: list[ResearchClaim] = []
    for c in claims:
        linked = [source_map[sid] for sid in c.source_ids if sid in source_map]
        has_primary = any(s.source_type == "primary" for s in linked)
        c_conf: Literal["high", "medium", "low"] = (
            "high" if (has_primary and len(linked) >= 2) else ("medium" if linked else "low")
        )
        enriched_claims.append(c.model_copy(update={"confidence": c_conf}))

    summary = (
        f"Synthesized {len(enriched_claims)} cited claim(s) from {len(checked_sources)} source(s) "
        f"({primary_count} primary), {len(contradictions)} contradiction(s), "
        f"and {len(gaps)} gap(s)."
    )
    return ResearchReport(
        topic=topic,
        generated_at_utc=datetime.now(UTC).isoformat(),
        questions=planned_qs,
        sources=checked_sources,
        claims=enriched_claims,
        contradictions=contradictions,
        gaps=gaps,
        overall_confidence=overall_conf,
        summary=summary,
    )


def verify_citations(
    report: ResearchReport,
    *,
    transport: httpx.BaseTransport | None = None,
    resolver: ResolverFn | None = None,
    timeout_seconds: float = 10.0,
) -> CitationVerificationResult:
    """Verify every source URL opens (HTTP 200) and supports at least one linked claim."""
    claims_by_src: dict[str, list[ResearchClaim]] = {}
    for claim in report.claims:
        for sid in claim.source_ids:
            claims_by_src.setdefault(sid, []).append(claim)

    checks: list[CitationCheckItem] = []
    with httpx.Client(
        timeout=timeout_seconds, transport=transport, follow_redirects=True
    ) as client:
        for src in report.sources:
            try:
                if resolver is not None:
                    validate_safe_url(src.url, resolver=resolver)
                else:
                    validate_safe_url(src.url)
                resp = client.get(src.url)
                reachable = resp.status_code == 200
                body_text = resp.text.lower()
                linked = claims_by_src.get(src.id, [])
                matched: list[str] = []
                if linked:
                    for claim in linked:
                        for term in _extract_terms(claim.statement):
                            if term in body_text and term not in matched:
                                matched.append(term)
                    supports = reachable and len(matched) >= 1
                else:
                    supports = reachable
                checks.append(
                    CitationCheckItem(
                        source_id=src.id,
                        url=src.url,
                        reachable=reachable,
                        http_status=resp.status_code,
                        supports_claim=supports,
                        matched_terms=matched[:6],
                    )
                )
            except Exception as exc:
                checks.append(
                    CitationCheckItem(
                        source_id=src.id,
                        url=src.url,
                        reachable=False,
                        http_status=None,
                        supports_claim=False,
                        error=str(exc),
                    )
                )

    reachable_count = sum(1 for c in checks if c.reachable)
    supported_count = sum(1 for c in checks if c.supports_claim)
    all_ok = (
        len(checks) > 0 and reachable_count == len(checks) and supported_count == len(checks)
    )
    return CitationVerificationResult(
        total_sources=len(checks),
        reachable_count=reachable_count,
        supported_count=supported_count,
        all_passed=all_ok,
        checks=checks,
    )
