"""Typed models for Deep Research agent (Part H3)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ResearchSource(BaseModel):
    id: str
    title: str
    url: str
    published_date: str | None = None
    accessed_date: str
    excerpt: str
    source_type: Literal["primary", "secondary"] = "secondary"
    injection_flagged: bool = False


class ResearchClaim(BaseModel):
    claim_id: str
    statement: str
    source_ids: list[str] = Field(min_length=1)
    confidence: Literal["high", "medium", "low"] = "medium"
    question: str = ""
    polarity: Literal["positive", "negative", "neutral"] = "neutral"


class ContradictionNote(BaseModel):
    question: str
    claim_a: str
    claim_b: str
    source_ids: list[str]


class ResearchReport(BaseModel):
    topic: str
    generated_at_utc: str
    questions: list[str]
    sources: list[ResearchSource]
    claims: list[ResearchClaim]
    contradictions: list[ContradictionNote] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    overall_confidence: Literal["high", "medium", "low"] = "medium"
    summary: str = ""


class CitationCheckItem(BaseModel):
    source_id: str
    url: str
    reachable: bool
    http_status: int | None
    supports_claim: bool
    matched_terms: list[str] = Field(default_factory=list)
    error: str | None = None


class CitationVerificationResult(BaseModel):
    total_sources: int
    reachable_count: int
    supported_count: int
    all_passed: bool
    checks: list[CitationCheckItem]
