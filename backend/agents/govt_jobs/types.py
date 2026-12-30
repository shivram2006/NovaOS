"""Typed models for Government Job Intelligence agent (Part H6)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class GovtNotice(BaseModel):
    notice_id: str
    board: str
    title: str
    official_url: str
    pdf_page_ref: int = Field(default=1, ge=1)
    content_sha256: str = ""
    posts: int = 1
    required_qualifications: list[str] = Field(default_factory=list)
    min_age: int = Field(ge=14, le=70)
    max_age: int = Field(ge=14, le=75)
    cutoff_date: date
    category_relaxation_years: dict[str, int] = Field(default_factory=dict)
    application_fee_inr: int | None = None
    start_date: date
    last_date: date
    syllabus_summary: str = ""
    is_corrigendum: bool = False
    supersedes_notice_id: str | None = None


class CandidateProfile(BaseModel):
    dob: date | None = None
    category: str = "UR"
    qualifications: list[str] = Field(default_factory=list)


class EligibilityResult(BaseModel):
    notice_id: str
    board: str
    title: str
    status: Literal["ELIGIBLE", "NOT_ELIGIBLE", "NEEDS_CHECK"]
    age_on_cutoff_years: int | None
    age_on_cutoff_months: int | None
    effective_max_age: int
    pdf_page_ref: int
    official_url: str
    last_date: date
    reasons: list[str]


class DeadlineReminder(BaseModel):
    notice_id: str
    board: str
    title: str
    last_date: date
    days_remaining: int
    window: Literal["7_day", "3_day", "1_day"]
