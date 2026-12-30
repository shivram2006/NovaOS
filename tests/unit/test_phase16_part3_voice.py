"""Phase 16 Part 3 tests: VoiceProvider status, Hinglish Devanagari prep, and safety gates."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings
from backend.media.voice import (
    classify_voice_safety,
    prepare_short_hinglish_speech,
    roman_hinglish_to_devanagari,
)


def test_hinglish_keeps_english_tech_words_and_converts_hindi() -> None:
    out = roman_hinglish_to_devanagari("Main aapka Python freelance kaam shuru kar raha hoon.")
    assert "मैं" in out
    assert "आपका" in out
    assert "काम" in out
    assert "शुरू" in out
    assert "Python" in out
    assert "freelance" in out


def test_prepare_speech_caps_two_sentences_and_redacts_secrets() -> None:
    raw = (
        "Main aapka task ready kar raha hoon. "
        "Key sk-proj-1234567890abcdef mil gayi. "
        "Third sentence should be truncated."
    )
    prep = prepare_short_hinglish_speech(raw)
    caption = str(prep["caption_roman"])
    tts = str(prep["tts_devanagari"])
    assert "sk-proj-" not in caption
    assert "secret key" in caption
    assert "Third sentence" not in caption
    assert prep["truncated"] is True
    assert "मैं" in tts


def test_voice_safety_blocks_approvals_sends_bids_payments_deletes() -> None:
    for phrase in [
        "approve",
        "Hey Nova approve this email",
        "send the email now",
        "place bid on Freelancer",
        "submit application",
        "pay now",
        "delete file report.pdf",
        "publish post",
    ]:
        res = classify_voice_safety(phrase)
        assert res["allowed"] is False, f"Expected voice safety block for: {phrase}"

    for safe in [
        "mere liye 3 Python freelance projects dhundo",
        "status kya hai",
        "pause task",
        "ek Instagram post ka draft banao",
    ]:
        assert classify_voice_safety(safe)["allowed"] is True


def test_voice_api_endpoints(tmp_path: object) -> None:
    app = create_app(
        Settings(
            profile="local",
            host="127.0.0.1",
            database_url=f"sqlite:///{tmp_path}/voice.db",
        )
    )
    with TestClient(app) as client:
        st = client.get("/api/voice/status")
        assert st.status_code == 200
        names = {e["name"] for e in st.json()}
        assert {"piper", "kokoro", "windows_sapi", "custom_tts"}.issubset(names)

        prep = client.post(
            "/api/voice/prepare-speech",
            json={"text": "Aaj Python jobs ka kaam shuru ho gaya hai."},
        )
        assert prep.status_code == 200
        assert "आज" in prep.json()["tts_devanagari"]
        assert "Python" in prep.json()["tts_devanagari"]

        chk = client.post("/api/voice/safety-check", json={"text": "approve this bid"})
        assert chk.status_code == 200
        assert chk.json()["allowed"] is False
