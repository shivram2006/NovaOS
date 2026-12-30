"""Phase 14 exit test — Media Studio and 45-second 9:16 reel (Part K Phase 14).

Exit test requirement:
  One command produces a 45-second 9:16 reel using free tools, and it passes
  every automated check (duration, resolution, aspect ratio, loudness, silence,
  audio sync, subtitle match, CTA). Also proves a failed render resumes without
  regenerating the voiceover.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings
from backend.media.pipeline import MediaPipelineError, run_reel_pipeline
from backend.media.tts import CartesiaTTSAdapter, TTSAdapterError, inspect_media_tools
from backend.media.types import FORMAT_DIMENSIONS, ReelRequest


def test_phase14_exit_45s_9x16_reel_passes_all_checks(tmp_path: Path) -> None:
    tools = inspect_media_tools()
    assert tools.ffmpeg_available is True
    assert tools.ffprobe_available is True
    assert tools.cartesia_status == "AWAITING_CONFIGURATION"

    req = ReelRequest(
        job_id="exit-45s-reel",
        topic="Local-First AI Workflows in Python",
        brand="CodeSarthi",
        format="9:16",
        target_duration_sec=45.0,
        cta="Follow CodeSarthi for daily Python & AI build tips.",
    )
    result = run_reel_pipeline(req, output_root=tmp_path)

    mp4 = Path(result.output_mp4)
    srt = Path(result.subtitles_srt)
    insp_file = Path(result.inspection_json)
    assert mp4.is_file() and mp4.stat().st_size > 20_000
    assert srt.is_file() and "-->" in srt.read_text(encoding="utf-8")
    assert insp_file.is_file()
    assert result.audio_license == "procedural_cc0_generated"
    assert len(result.executed_stages) == 11
    assert result.resumed_stages == []

    report = result.inspection
    failed = [c for c in report.checks if not c.passed]
    assert report.passed is True, f"QA checks failed: {failed}"
    assert abs(report.duration_sec - 45.0) <= 1.0
    assert (report.width, report.height) == (1080, 1920)
    assert abs(report.aspect_ratio - (9 / 16)) <= 0.01
    assert {c.name for c in report.checks} == {
        "duration",
        "resolution",
        "aspect_ratio",
        "loudness",
        "silence",
        "audio_sync",
        "subtitle_match",
        "cta",
    }


def test_failed_render_resumes_without_regenerating_voiceover(tmp_path: Path) -> None:
    req = ReelRequest(
        job_id="resume-test-reel",
        topic="Checkpoint Safety Demo",
        brand="CodingNovas",
        format="1:1",
        target_duration_sec=12.0,
        cta="Subscribe to CodingNovas for clean engineering tips.",
    )
    with pytest.raises(MediaPipelineError, match="Simulated render failure"):
        run_reel_pipeline(req, output_root=tmp_path, simulate_render_failure=True)

    vo_path = tmp_path / "resume-test-reel" / "voiceover_raw.wav"
    assert vo_path.is_file()
    vo_mtime_before = vo_path.stat().st_mtime_ns

    resumed = run_reel_pipeline(req, output_root=tmp_path, simulate_render_failure=False)
    assert "voiceover" in resumed.resumed_stages
    assert "voiceover" not in resumed.executed_stages
    assert "render" in resumed.executed_stages
    assert vo_path.stat().st_mtime_ns == vo_mtime_before
    assert (resumed.inspection.width, resumed.inspection.height) == (1080, 1080)
    assert resumed.inspection.passed is True


def test_formats_and_cartesia_adapter_contract(tmp_path: Path) -> None:
    assert FORMAT_DIMENSIONS["9:16"] == (1080, 1920)
    assert FORMAT_DIMENSIONS["1:1"] == (1080, 1080)
    assert FORMAT_DIMENSIONS["16:9"] == (1920, 1080)

    unconf = CartesiaTTSAdapter(api_key="")
    assert unconf.status == "AWAITING_CONFIGURATION"
    with pytest.raises(TTSAdapterError, match="AWAITING_CONFIGURATION"):
        unconf.synthesize("hi", tmp_path / "out.wav")

    def _handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.cartesia.ai"
        return httpx.Response(200, content=b"RIFFmockwavbytes")

    conf = CartesiaTTSAdapter(api_key="mock-key", transport=httpx.MockTransport(_handler))
    out = conf.synthesize("hello", tmp_path / "cartesia.wav")
    assert out.read_bytes() == b"RIFFmockwavbytes"


def test_media_api_status_endpoint(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            profile="local",
            host="127.0.0.1",
            database_url=f"sqlite:///{tmp_path}/media.db",
        )
    )
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup",
            json={"username": "op", "password": "StrongPassword123!"},
        )
        assert setup.status_code == 201
        st = client.get("/api/media/status")
        assert st.status_code == 200
        data = st.json()
        assert data["ffmpeg_available"] is True
        assert data["ffprobe_available"] is True
        assert data["cartesia_status"] == "AWAITING_CONFIGURATION"
        reels = client.get("/api/media/reels")
        assert reels.status_code == 200
