# NOVAOS Progress

## Current Phase
**Phase 16 — 3D Agent Screen, Voice & No Local Login** (**Part 1 DONE**, starting Part 2)

## Phase 16 Baseline (2026-12-30)
- Live app verified at `http://127.0.0.1:2004` (`v1.0.0`, `phase=15`, `production_ready`).
- Baseline `pytest -q`: **64 passed**, 1 non-blocking Starlette `httpx2` warning (89s).

## Completed / Verified Working
- **Phases 0–15:** All complete (`c813a79` → `437b3f8`).
- **Phase 16 Part 1 — No Local Login + Loopback Guard:**
  - `local` loopback mode opens straight into the app (`auth_required=False`, `LOCAL_OPERATOR_PRINCIPAL`); `production` or non-loopback host still requires login / refuses to start.
  - Added strict `_local_origin_guard` middleware in `backend/api/main.py` rejecting non-local client IP, `Host`, `Origin`, and `Referer` with `403`.
  - Updated `start_novaos.ps1` with `-Port` and automatic full app-window launch (`chrome/msedge --app=...`).
  - Kept encrypted secrets, audit log, and approval centre untouched.
  - Verified: `ruff` (0 errors), `mypy` (0 issues / 121 files), `pytest` (**18 passed**: `test_phase16_part1_local_auth`, `test_core_engine`, `test_health`).

## Known Issues / Missing Environment Items
- Docker daemon stopped on build laptop (live PostgreSQL 16 + Redis 7 container run untested).
- Phase 4/5 interactive Chrome click-through pending user clicking "Allow" on Chrome's remote debugging dialog; Python `playwright` package not in `.venv` (Chromium cached).
- `pip-audit` advisory: `pillow 13.0.0` (`CVE-2026-137940`, no fix version yet).
- Specialist keys (`FREELANCER_API_TOKEN`, `UPWORK_CLIENT_ID`, `BUFFER_ACCESS_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, `GMAIL_CLIENT_ID`, `OUTLOOK_CLIENT_ID`, `CARTESIA_API_KEY`) remain `AWAITING_CONFIGURATION`.

## Exact Next Step
Complete **Phase 16 Part 2** (3D holographic agent screen with Three.js + React Three Fiber, 9 named spheres matching the reference aesthetic, real SSE-driven states, slim task panel, clicked agent inspector panel, 2D WebGL fallback), then **Part 3** (voice input + Hinglish TTS), then **Part 4** (tests, screenshots in `docs/ui/`, metrics, final docs).

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
