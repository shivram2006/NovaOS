"""VoiceProvider interface, Hinglish Devanagari conversion, and voice safety (Phase 16 Part 3).

Official engine docs & licenses checked 2026-12-30:
- Piper TTS: https://github.com/rhasspy/piper (MIT License; archived, continuation
  `OHF-Voice/piper1-gpl`). Hindi `hi_IN` ONNX voices (`rohan`, `priyamvada`, `pratham`)
  under `rhasspy/piper-voices` (note dataset-specific terms on academic sources).
- Kokoro TTS: https://github.com/hexgrad/kokoro (Apache License 2.0, 82M weights).
  Supports Hindi (`lang_code='h'`) with voices `hf_alpha`, `hf_beta`, `hm_omega`, `hm_psi`.
  Kept optional to protect 7.75 GB laptop RAM shared with Ollama.
- Browser SpeechSynthesis fallback labels any non-local voice as `[Online]`.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

import httpx

from backend.core.errors import NovaOSError
from backend.media.tts import PiperTTSAdapter, WindowsSapiTTSAdapter

_HINDI_MAP: dict[str, str] = {
    "main": "मैं",
    "hoon": "हूँ",
    "aapka": "आपका",
    "aapki": "आपकी",
    "aapke": "आपके",
    "mere": "मेरे",
    "mera": "मेरा",
    "meri": "मेरी",
    "liye": "लिए",
    "hai": "है",
    "hain": "हैं",
    "ho": "हो",
    "gaya": "गया",
    "gaye": "गए",
    "raha": "रहा",
    "rahi": "रही",
    "rahe": "रहे",
    "kaam": "काम",
    "shuru": "शुरू",
    "kar": "कर",
    "karo": "करो",
    "kijiye": "कीजिए",
    "kripya": "कृपया",
    "nahi": "नहीं",
    "aaj": "आज",
    "abhi": "अभी",
    "dhundo": "ढूंढो",
    "banao": "बनाओ",
    "taiyaar": "तैयार",
    "bhejo": "भेजो",
    "bhejne": "भेजने",
    "hota": "होता",
    "sirf": "सिर्फ़",
    "saath": "साथ",
    "aur": "और",
    "ya": "या",
    "mein": "में",
    "se": "से",
    "ko": "को",
    "ka": "का",
    "ki": "की",
    "ke": "के",
    "ek": "एक",
    "do": "दो",
    "teen": "तीन",
    "achhe": "अच्छे",
    "maaf": "माफ़",
    "aawaz": "आवाज़",
    "bolo": "बोलो",
    "ruko": "रुको",
}

_BLOCKED_APPROVAL_RE = re.compile(
    r"(?i)\b(approve|confirm send|send the email|send email|send message|place bid|"
    r"submit bid|submit application|pay now|make payment|delete file|delete all|"
    r"publish post|confirm payment)\b"
)

_SECRET_RE = re.compile(
    r"\b(sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{12,}|AQ\.[A-Za-z0-9_-]{12,})\b"
)


class VoiceProviderError(NovaOSError):
    """Raised when no configured VoiceProvider can synthesize speech."""


class VoiceProvider(Protocol):
    name: str
    is_local: bool

    def available(self) -> bool: ...

    def synthesize_wav(self, text: str) -> bytes: ...


@dataclass(frozen=True)
class VoiceEngineStatus:
    name: str
    is_local: bool
    status: str
    license: str
    hindi_support: str
    detail: str


def roman_hinglish_to_devanagari(text: str) -> str:
    """Convert common Hindi words in Roman Hinglish to Devanagari; keep English/tech words."""
    tokens = re.split(r"(\s+|[.,!?;:()—–-]+)", text)
    out: list[str] = []
    for tok in tokens:
        mapped = _HINDI_MAP.get(tok.lower())
        out.append(mapped if mapped is not None else tok)
    return "".join(out)


def prepare_short_hinglish_speech(raw_text: str) -> dict[str, object]:
    """Return Roman Hinglish caption + Devanagari TTS text capped at 2 short sentences."""
    cleaned = _SECRET_RE.sub("secret key", re.sub(r"\s+", " ", raw_text).strip())
    sentences = re.split(r"(?<=[.!?।])\s+", cleaned)
    short = " ".join(sentences[:2]).strip()
    truncated = len(sentences) > 2 or len(short) > 240
    if len(short) > 240:
        short = short[:240].rstrip() + "…"
    return {
        "caption_roman": short,
        "tts_devanagari": roman_hinglish_to_devanagari(short),
        "truncated": truncated,
    }


def classify_voice_safety(utterance: str) -> dict[str, object]:
    """Block voice commands that attempt approvals, sends, bids, payments, or deletions."""
    hit = _BLOCKED_APPROVAL_RE.search(utterance)
    if hit:
        return {
            "allowed": False,
            "matched": hit.group(0),
            "reason": (
                "Approval, email send, bid, payment ya delete aawaz se nahi hota — "
                "kripya Approval panel mein click karein."
            ),
        }
    return {"allowed": True, "matched": None, "reason": ""}


class PiperVoiceProvider:
    name = "piper"
    is_local = True

    def __init__(self) -> None:
        self._model = os.getenv("NOVAOS_PIPER_MODEL_PATH", "").strip()
        self._bin = shutil.which("piper")

    def available(self) -> bool:
        return bool(self._bin and self._model and Path(self._model).is_file())

    def synthesize_wav(self, text: str) -> bytes:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            out_path = Path(tmp.name)
        try:
            PiperTTSAdapter(self._model, self._bin).synthesize(text, out_path)
            return out_path.read_bytes()
        finally:
            out_path.unlink(missing_ok=True)


class WindowsSapiVoiceProvider:
    name = "windows_sapi"
    is_local = True

    def available(self) -> bool:
        return os.name == "nt" and shutil.which("powershell.exe") is not None

    def synthesize_wav(self, text: str) -> bytes:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            out_path = Path(tmp.name)
        try:
            WindowsSapiTTSAdapter().synthesize(text, out_path)
            return out_path.read_bytes()
        finally:
            out_path.unlink(missing_ok=True)


class CustomTtsEndpointProvider:
    name = "custom_tts"
    is_local = True

    def __init__(self, endpoint_url: str | None = None) -> None:
        self._url = (
            endpoint_url if endpoint_url is not None else os.getenv("NOVAOS_CUSTOM_TTS_URL", "")
        ).strip()
        host = (urlparse(self._url).hostname or "").lower() if self._url else ""
        self.is_local = host in {"127.0.0.1", "localhost", "::1"}

    def available(self) -> bool:
        return bool(self._url)

    def synthesize_wav(self, text: str) -> bytes:
        if not self._url:
            raise VoiceProviderError("NOVAOS_CUSTOM_TTS_URL is not configured.")
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(self._url, json={"text": text})
            resp.raise_for_status()
            return resp.content


def get_voice_engines_status() -> list[VoiceEngineStatus]:
    piper = PiperVoiceProvider()
    sapi = WindowsSapiVoiceProvider()
    custom = CustomTtsEndpointProvider()
    return [
        VoiceEngineStatus(
            name="piper",
            is_local=True,
            status="READY" if piper.available() else "AWAITING_MODEL",
            license="MIT (engine); check individual ONNX voice dataset terms",
            hindi_support="Yes (hi_IN ONNX: rohan, priyamvada, pratham)",
            detail="Set NOVAOS_PIPER_MODEL_PATH to a downloaded .onnx voice model.",
        ),
        VoiceEngineStatus(
            name="kokoro",
            is_local=True,
            status="OPTIONAL_NOT_INSTALLED",
            license="Apache-2.0 (82M weights)",
            hindi_support="Yes (lang_code='h': hf_alpha, hf_beta, hm_omega, hm_psi)",
            detail="Optional; omitted by default to save RAM alongside Ollama.",
        ),
        VoiceEngineStatus(
            name="windows_sapi",
            is_local=True,
            status="READY" if sapi.available() else "UNAVAILABLE",
            license="OS Built-in",
            hindi_support="English voices installed (David, Zira)",
            detail="Zero-download offline fallback on Windows.",
        ),
        VoiceEngineStatus(
            name="custom_tts",
            is_local=custom.is_local,
            status="READY" if custom.available() else "AWAITING_CONFIGURATION",
            license="User-managed endpoint",
            hindi_support="Depends on self-hosted server",
            detail="Set NOVAOS_CUSTOM_TTS_URL (e.g. local Kokoro/Coqui server).",
        ),
    ]


def select_voice_provider() -> VoiceProvider:
    for provider in (PiperVoiceProvider(), CustomTtsEndpointProvider(), WindowsSapiVoiceProvider()):
        if provider.available():
            return provider
    raise VoiceProviderError("No local VoiceProvider is available.")
