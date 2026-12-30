"""Typed models for Social Media Content Factory agent (Part H2)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BrandProfile(BaseModel):
    name: str
    audience: str
    tone: str
    language: str = "en"
    primary_color: str = "#4f46e5"
    accent_color: str = "#0ea5e9"
    background_color: str = "#0f172a"
    cta: str
    safe_margin_px: int = Field(default=72, ge=36)


DEFAULT_BRANDS: dict[str, BrandProfile] = {
    "CodeSarthi": BrandProfile(
        name="CodeSarthi",
        audience="Students and beginner-to-mid developers in India",
        tone="Clear, practical, encouraging",
        language="hinglish",
        primary_color="#4f46e5",
        accent_color="#22c55e",
        background_color="#0f172a",
        cta="Follow CodeSarthi for daily practical coding guides.",
        safe_margin_px=72,
    ),
    "CodingNovas": BrandProfile(
        name="CodingNovas",
        audience="Web developers, freelancers, and tech builders",
        tone="Sharp, concise, builder-focused",
        language="en",
        primary_color="#0284c7",
        accent_color="#f59e0b",
        background_color="#09090b",
        cta="Save this post and follow CodingNovas for engineering playbooks.",
        safe_margin_px=72,
    ),
}


class CalendarDayItem(BaseModel):
    day_index: int = Field(ge=1, le=7)
    brand: str
    format: Literal["post", "carousel"]
    topic: str
    hook: str
    caption: str
    cta: str
    hashtags: list[str]
    slides: list[str] = Field(default_factory=list)
    media_rights: Literal["original_code_template", "licensed", "unknown"] = (
        "original_code_template"
    )
    script_note: str = ""


class RenderedPost(BaseModel):
    day_index: int
    brand: str
    format: Literal["post", "carousel"]
    title: str
    caption: str
    hashtags: list[str]
    html_paths: list[str]
    render_mode: Literal["html_template", "png"] = "html_template"
    qa_passed: bool = True
    qa_errors: list[str] = Field(default_factory=list)
    media_rights: str = "original_code_template"
