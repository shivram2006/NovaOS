"""API routes for Phase 14 Media Studio and Reels."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import get_current_principal, require_owner_csrf
from backend.media.pipeline import DEFAULT_MEDIA_ROOT, MediaPipelineError, run_reel_pipeline
from backend.media.tts import inspect_media_tools
from backend.media.types import ReelRequest
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/media", tags=["media"])


@router.get("/status", response_model=dict[str, Any])
def media_status(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> dict[str, Any]:
    st = inspect_media_tools()
    return {
        "ffmpeg_available": st.ffmpeg_available,
        "ffprobe_available": st.ffprobe_available,
        "piper_binary": st.piper_binary,
        "piper_model_configured": st.piper_model_configured,
        "windows_sapi_available": st.windows_sapi_available,
        "cartesia_status": st.cartesia_status,
    }


@router.post("/reels", response_model=dict[str, Any])
def generate_reel(
    body: ReelRequest,
    _principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
) -> dict[str, Any]:
    try:
        result = run_reel_pipeline(body)
    except MediaPipelineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return result.model_dump()


@router.get("/reels", response_model=list[dict[str, Any]])
def list_reels(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> list[dict[str, Any]]:
    if not DEFAULT_MEDIA_ROOT.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for manifest_file in sorted(DEFAULT_MEDIA_ROOT.glob("*/manifest.json")):
        try:
            items.append(json.loads(manifest_file.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            # Ignore unreadable or partial manifests written mid-pipeline.
            continue
    return items
