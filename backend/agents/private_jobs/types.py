"""Typed models for Private and Remote Job Hunter agent (Part H5)."""

from __future__ import annotations

from pydantic import BaseModel, Field

DEFAULT_ROLES: list[str] = [
    "Python",
    "Django",
    "full-stack",
    "React",
    "software engineer",
    "AI developer",
    "remote",
    "work from home",
]


class JobListing(BaseModel):
    id: str
    source: str
    title: str
    company: str
    location: str = "Remote"
    is_remote: bool = True
    url: str
    description: str
    min_salary_lpa: float | None = None
    max_salary_lpa: float | None = None
    experience_years: float = 0.0
    recruiter_email: str = ""
    skills: list[str] = Field(default_factory=list)


class JobPreferences(BaseModel):
    roles: list[str] = Field(default_factory=lambda: list(DEFAULT_ROLES))
    min_salary_lpa: float = 4.0
    max_experience_years: float = 3.0
    remote_only: bool = False
    verified_skills: list[str] = Field(default_factory=list)


class RankedJob(BaseModel):
    listing: JobListing
    score: float
    matched_skills: list[str]
    reasons: list[str]
    duplicate_sources: list[str] = Field(default_factory=list)


class FlaggedScamJob(BaseModel):
    listing: JobListing
    flags: list[str]
    risk_score: int


class ApplicationPackage(BaseModel):
    job_id: str
    company: str
    title: str
    url: str
    tailored_resume_valid: bool
    matched_skills: list[str]
    missing_skills: list[str]
    cover_letter: str
    form_answers: dict[str, str]
    requires_approval: bool = True
