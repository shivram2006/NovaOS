"""Typed models and constants for the Phase 14 Media Studio pipeline."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ReelFormat = Literal["9:16", "1:1", "16:9"]

FORMAT_DIMENSIONS: dict[ReelFormat, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}

PIPELINE_STAGES: tuple[str, ...] = (
    "topic",
    "script",
    "scenes",
    "visuals",
    "voiceover",
    "subtitles",
    "assembly",
    "licensed_audio",
    "render",
    "inspection",
    "export",
)


class SceneSpec(BaseModel):
    index: int
    label: str
    headline: str
    narration: str
    bullets: list[str] = Field(default_factory=list)
    duration_sec: float
    is_cta: bool = False


class ReelRequest(BaseModel):
    job_id: str = Field(min_length=1, max_length=64)
    topic: str = Field(min_length=3, max_length=200)
    brand: str = "CodeSarthi"
    format: ReelFormat = "9:16"
    target_duration_sec: float = Field(default=45.0, ge=10.0, le=180.0)
    cta: str = "Follow CodeSarthi for daily Python & AI build tips."
    primary_color: str = "#0F172A"
    accent_color: str = "#38BDF8"
    text_color: str = "#F8FAFC"


class QACheck(BaseModel):
    name: str
    passed: bool
    value: str
    threshold: str
    detail: str = ""


class InspectionReport(BaseModel):
    passed: bool
    duration_sec: float
    width: int
    height: int
    aspect_ratio: float
    integrated_lufs: float | None
    max_silence_sec: float
    audio_sync_delta_sec: float
    checks: list[QACheck]


class ReelPipelineResult(BaseModel):
    job_id: str
    format: ReelFormat
    output_mp4: str
    subtitles_srt: str
    inspection_json: str
    tts_adapter: str
    audio_license: str
    executed_stages: list[str]
    resumed_stages: list[str]
    inspection: InspectionReport
    metadata: dict[str, Any] = Field(default_factory=dict)
