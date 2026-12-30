"""Typed models for Freelance Business Development agent (Part H1)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FreelanceProject(BaseModel):
    id: str
    platform: str
    title: str
    description: str
    url: str
    budget_min_usd: float = Field(ge=0.0)
    budget_max_usd: float = Field(ge=0.0)
    skills: list[str] = Field(default_factory=list)
    client_payment_verified: bool = False
    client_rating: float | None = None
    client_completed_jobs: int = 0
    bid_count: int = 0
    age_hours: float = 0.0
    category: str = "development"


class OperatorFreelanceProfile(BaseModel):
    name: str = "Operator"
    verified_skills: list[str] = Field(default_factory=list)
    min_budget_usd: float = 100.0
    hourly_rate_usd: float = 25.0
    excluded_keywords: list[str] = Field(default_factory=list)
    portfolio_items: list[dict[str, str]] = Field(default_factory=list)
    max_age_hours: float = 72.0
    max_bids: int = 60


class ScamAssessment(BaseModel):
    is_scam: bool
    risk_score: int
    flags: list[str] = Field(default_factory=list)


class RankedMatch(BaseModel):
    project: FreelanceProject
    score: float
    skill_overlap: list[str]
    reason: str
    scam: ScamAssessment
    suggested_bid_usd: float
    bid_reasoning: str


class ProposalDraft(BaseModel):
    project_id: str
    platform: str
    title: str
    url: str
    suggested_bid_usd: float
    bid_reasoning: str
    timeline_days: int
    body: str
    proof_links: list[str] = Field(default_factory=list)
    validation_errors: list[str] = Field(default_factory=list)
    valid: bool = True
