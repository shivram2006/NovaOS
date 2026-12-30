"""Interchangeable TTS adapters: Piper (primary), Windows SAPI (free local), Cartesia (optional).

Official docs checked 2026-12-30:
- Piper TTS: https://github.com/rhasspy/piper
- Cartesia API: https://docs.cartesia.ai/api-reference/tts/bytes
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx

from backend.core.errors import NovaOSError


class TTSAdapterError(NovaOSError):
    """Raised when a TTS adapter cannot synthesize speech."""


class TTSAdapter(Protocol):
    name: str

    def synthesize(self, text: str, output_wav: Path) -> Path: ...


@dataclass(frozen=True)
class MediaToolStatus:
    ffmpeg_available: bool
    ffprobe_available: bool
    piper_binary: str | None
    piper_model_configured: bool
    windows_sapi_available: bool
    cartesia_status: str


def _has_windows_sapi() -> bool:
    return os.name == "nt" and shutil.which("powershell.exe") is not None


def inspect_media_tools() -> MediaToolStatus:
    piper_bin = shutil.which("piper")
    piper_model = os.getenv("NOVAOS_PIPER_MODEL_PATH", "").strip()
    model_ok = bool(piper_model and Path(piper_model).is_file())
    cartesia_key = os.getenv("CARTESIA_API_KEY", "").strip()
    return MediaToolStatus(
        ffmpeg_available=shutil.which("ffmpeg") is not None,
        ffprobe_available=shutil.which("ffprobe") is not None,
        piper_binary=piper_bin,
        piper_model_configured=model_ok,
        windows_sapi_available=_has_windows_sapi(),
        cartesia_status="CONFIGURED" if cartesia_key else "AWAITING_CONFIGURATION",
    )


class PiperTTSAdapter:
    """Local neural TTS using `piper.exe` + configured `.onnx` voice model."""

    name = "piper"

    def __init__(self, model_path: str | Path, piper_binary: str | None = None) -> None:
        self._model_path = Path(model_path)
        self._bin = piper_binary or shutil.which("piper")

    def synthesize(self, text: str, output_wav: Path) -> Path:
        if not self._bin or not self._model_path.is_file():
            raise TTSAdapterError(
                "Piper binary or .onnx voice model is missing; set NOVAOS_PIPER_MODEL_PATH."
            )
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(  # noqa: S603 - fixed local binary, shell=False
            [self._bin, "--model", str(self._model_path), "--output_file", str(output_wav)],
            input=text,
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0 or not output_wav.is_file():
            raise TTSAdapterError(f"Piper failed: {proc.stderr[-300:]}")
        return output_wav


class WindowsSapiTTSAdapter:
    """Zero-cost, offline local TTS fallback using Windows `System.Speech.Synthesis`."""

    name = "windows_sapi"

    def synthesize(self, text: str, output_wav: Path) -> Path:
        ps = shutil.which("powershell.exe")
        if not ps:
            raise TTSAdapterError("Windows PowerShell not available for SAPI TTS.")
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        safe_path = str(output_wav.resolve()).replace("'", "''")
        safe_text = text.replace("'", "''").replace("\n", " ")
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Rate = 0; "
            f"$s.SetOutputToWaveFile('{safe_path}'); "
            f"$s.Speak('{safe_text}'); "
            "$s.Dispose()"
        )
        proc = subprocess.run(  # noqa: S603 - fixed local PowerShell, shell=False
            [ps, "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0 or not output_wav.is_file() or output_wav.stat().st_size == 0:
            raise TTSAdapterError(f"Windows SAPI TTS failed: {proc.stderr[-300:]}")
        return output_wav


class CartesiaTTSAdapter:
    """Optional cloud TTS adapter (Cartesia Sonic API — `AWAITING_CONFIGURATION` without key)."""

    name = "cartesia"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        voice_id: str = "a0e99841-438c-4a64-b679-ae501e7d6091",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = (
            api_key if api_key is not None else os.getenv("CARTESIA_API_KEY", "")
        ).strip()
        self._voice_id = voice_id
        self._transport = transport

    @property
    def status(self) -> str:
        return "CONFIGURED" if self._api_key else "AWAITING_CONFIGURATION"

    def synthesize(self, text: str, output_wav: Path) -> Path:
        if not self._api_key:
            raise TTSAdapterError("Cartesia is AWAITING_CONFIGURATION (CARTESIA_API_KEY unset).")
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        with httpx.Client(timeout=30.0, transport=self._transport) as client:
            resp = client.post(
                "https://api.cartesia.ai/tts/bytes",
                headers={
                    "X-API-Key": self._api_key,
                    "Cartesia-Version": "2024-06-10",
                    "Content-Type": "application/json",
                },
                json={
                    "model_id": "sonic-english",
                    "transcript": text,
                    "voice": {"mode": "id", "id": self._voice_id},
                    "output_format": {
                        "container": "wav",
                        "encoding": "pcm_s16le",
                        "sample_rate": 24000,
                    },
                },
            )
            resp.raise_for_status()
            output_wav.write_bytes(resp.content)
        return output_wav


def select_local_tts_adapter() -> TTSAdapter:
    """Choose the best zero-cost local TTS adapter available on this machine."""
    status = inspect_media_tools()
    if status.piper_binary and status.piper_model_configured:
        return PiperTTSAdapter(os.environ["NOVAOS_PIPER_MODEL_PATH"], status.piper_binary)
    if status.windows_sapi_available:
        return WindowsSapiTTSAdapter()
    raise TTSAdapterError(
        "No local TTS engine available (set NOVAOS_PIPER_MODEL_PATH or run on Windows with SAPI)."
    )
