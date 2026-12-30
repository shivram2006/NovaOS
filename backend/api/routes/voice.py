"""API routes for Phase 16 Part 3 voice status, Hinglish prep, safety, and local TTS."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from backend.api.deps import get_current_principal
from backend.media.voice import (
    VoiceProviderError,
    classify_voice_safety,
    get_voice_engines_status,
    prepare_short_hinglish_speech,
    select_voice_provider,
)
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/voice", tags=["voice"])


class TextBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.get("/status", response_model=list[dict[str, Any]])
def voice_status(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> list[dict[str, Any]]:
    return [
        {
            "name": s.name,
            "is_local": s.is_local,
            "status": s.status,
            "license": s.license,
            "hindi_support": s.hindi_support,
            "detail": s.detail,
        }
        for s in get_voice_engines_status()
    ]


@router.post("/prepare-speech", response_model=dict[str, Any])
def prepare_speech(
    body: TextBody,
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> dict[str, Any]:
    return prepare_short_hinglish_speech(body.text)


@router.post("/safety-check", response_model=dict[str, Any])
def safety_check(
    body: TextBody,
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> dict[str, Any]:
    return classify_voice_safety(body.text)


@router.post("/synthesize")
def synthesize_speech(
    body: TextBody,
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> Response:
    prep = prepare_short_hinglish_speech(body.text)
    tts_text = str(prep["tts_devanagari"])
    try:
        provider = select_voice_provider()
        wav_bytes = provider.synthesize_wav(tts_text)
    except (VoiceProviderError, Exception) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={"X-Voice-Provider": provider.name},
    )
