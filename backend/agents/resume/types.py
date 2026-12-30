"""Typed models for Resume and Career Documents agent (Part H4)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ExperienceEntry(BaseModel):
    employer: str
    title: str
    start_date: str
    end_date: str
    bullets: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class EducationEntry(BaseModel):
    institution: str
    degree: str
    year: str


class ProjectEntry(BaseModel):
    name: str
    summary: str
    tech: list[str] = Field(default_factory=list)
    url: str = ""


class MasterResume(BaseModel):
    full_name: str
    email: str = ""
    phone: str = ""
    location: str = ""
    headline: str = ""
    verified_skills: list[str] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)


class TailoredResume(BaseModel):
    target_title: str
    target_company: str
    full_name: str
    email: str
    phone: str
    location: str
    headline: str
    matched_skills: list[str]
    missing_skills: list[str]
    selected_skills: list[str]
    experience: list[ExperienceEntry]
    education: list[EducationEntry]
    projects: list[ProjectEntry]
    cover_letter: str
    valid: bool = True
    validation_errors: list[str] = Field(default_factory=list)
