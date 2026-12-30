# NOVAOS Progress

## Current Phase
**Phase 16 — 3D Agent Screen, Voice & No Local Login** (**ALL PARTS 1–4 COMPLETE** — 2026-12-30)

## Phase 16 Baseline (2026-12-30)
- Live app verified at `http://127.0.0.1:2004` (`v1.0.0`, `phase=15`, `production_ready`).
- Baseline `pytest -q`: **64 passed** (89s). Post-Phase 16 full `pytest -q`: **72 passed** (84s).

## Completed / Verified Working
- **Phases 0–15:** All complete (`c813a79` → `437b3f8`).
- **Phase 16 Part 1 (`11a640a`):** Local no-login mode (`auth_required=False`), strict loopback `Host`/`Origin`/`Referer` guard (`403`), `start_novaos.ps1` `-Port` + app-window launch.
- **Phase 16 Part 2 (`181c7bc`):** Single-canvas 3D holographic agent screen (Three.js + React Three Fiber, 9 named geodesic spheres, tilted amber/accent orbit rings, radial voice-wave ring, unique inner cores, NOVA → agent beams, real SSE states, slim live tasks panel, agent inspector with click-only approvals, quality selector + auto-drop, 2D WebGL fallback).
- **Phase 16 Part 3 (`6886bed`):** `VoiceProvider` (`piper`, `kokoro`, `windows_sapi`, `custom_tts`), Roman-caption / Devanagari-TTS Hinglish engine, `"Hey Nova"` wake parser, real mic-level meter, echo suppression, priority queue, interrupt (`Esc`/Stop/`"Nova, stop"`), per-agent voice modal labeling `[Online]` voices, strict voice approval blocker.
- **Phase 16 Part 4 (live checks passed on `http://127.0.0.1:2004`):**
  - No login `/api/tasks` → `200`; `Host: evil.example.com` & `Origin: https://evil.example.com` → `403`.
  - Hinglish plan `"mere liye 3 Python freelance projects dhundo aur ek Instagram post ka draft banao"` → `freelance,social_media` (`valid=True`).
  - Voice `"approve"` → `allowed: false`.
  - Full regression `pytest -q`: **72 passed**, 1 non-blocking Starlette `httpx2` warning (84s).

## Known Issues / Pending Hardware Checks
- Physical mic/speaker tests (20-try wake-word accuracy, speech-to-response timing, audible 9-voice test) and Chrome screenshots in `docs/ui/` + live FPS readout require operator browser/mic (logged honestly in `docs/KNOWN_LIMITATIONS.md`).
- Docker daemon stopped; `pillow 13.0.0` `CVE-2026-137940` awaits upstream fix; Piper `hi_IN` `.onnx` model & optional Kokoro not downloaded yet; specialist third-party keys remain `AWAITING_CONFIGURATION`.

## Exact Next Step
Open **http://127.0.0.1:2004** in your browser to see the live **3D NOVAOS Agent Core**, test the voice settings modal & real FPS badge, and click through any sphere!

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
