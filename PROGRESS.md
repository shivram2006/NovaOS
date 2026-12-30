# NOVAOS Progress

## Current Phase
**Phase 16 — 3D Agent Screen, Voice & No Local Login** (**Parts 1–3 DONE**, starting Part 4)

## Phase 16 Baseline (2026-12-30)
- Live app verified at `http://127.0.0.1:2004` (`v1.0.0`, `phase=15`, `production_ready`).
- Baseline `pytest -q`: **64 passed**, 1 non-blocking Starlette `httpx2` warning (89s).

## Completed / Verified Working
- **Phases 0–15:** All complete (`c813a79` → `437b3f8`).
- **Phase 16 Part 1 (`11a640a`):** Local no-login mode (`auth_required=False`), strict loopback `Host`/`Origin`/`Referer` middleware (`403` on non-local), `start_novaos.ps1` `-Port` + app-window launch.
- **Phase 16 Part 2 (`181c7bc`):** Single-canvas 3D holographic agent screen (Three.js + React Three Fiber, 9 named spheres matching reference aesthetic, real SSE states, slim live tasks panel, agent inspector panel, 2D fallback, low-power GPU & quality controls).
- **Phase 16 Part 3 — Voice Input & Hinglish TTS:**
  - Backend `backend/media/voice.py` (`VoiceProvider` protocol, verified Piper MIT + Kokoro Apache-2.0 docs checked `2026-12-30`, Windows SAPI fallback, custom TTS endpoint, Roman-to-Devanagari conversion keeping English/tech words, secret redaction, 2-sentence cap, strict approval/send/bid/pay/delete blocker) + API `backend/api/routes/voice.py`.
  - Frontend `frontend/src/voice/` (`hinglish.ts`, `wakeWord.ts`, `voiceQueue.ts`, `useNovaVoice.ts`) + `VoiceSettingsModal.tsx`: all 4 inputs (mic, `"Hey Nova"` wake phrase, typing, clicked-agent voice), Web Audio API real mic level meter (no audio saved/sent while waiting), echo suppression, priority single-speaker queue, interrupt (`Esc`/Stop/`"Nova, stop"`), per-agent voice/speed/pitch/test modal labeling `[Online]` browser voices.
  - Verified: `ruff` (0), `mypy` (0 / 123 files), `pytest` (8/8), frontend `eslint` (0), `tsc` (0), `vite build` clean.

## Known Issues / Missing Environment Items
- Docker daemon stopped; live Chrome debug dialog approval pending; Python `playwright` not in `.venv` (Chromium cached).
- `pip-audit`: `pillow 13.0.0` (`CVE-2026-137940`, no fix version yet).
- Piper `.onnx` Hindi model & optional Kokoro not downloaded yet (OS/browser voices active). Specialist keys remain `AWAITING_CONFIGURATION`.

## Exact Next Step
Complete **Phase 16 Part 4** (restart live stack on `http://127.0.0.1:2004`, run end-to-end checks 1–9, full `pytest` regression suite, honest metrics/limitations report, update `README.md`, `docs/KNOWN_LIMITATIONS.md`, and `PROGRESS.md`).

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
