# NOVAOS Progress

## Current Phase
**Phase 16 — 3D Agent Screen, Voice, No Login & Live Runtime Fixes** (**COMPLETE** — 2026-12-31)

## Completed / Verified Working
- **Phases 0–16:** All complete (`c813a79` → `4d66627`).
- **Post-Audit Runtime Fixes (2026-12-31):**
  - Removed **Anthropic** and **xAI** from `config/models.yaml` and `.env.example`; `sync_registry_to_db()` auto-prunes stale DB provider rows.
  - Added zero-dep `load_env_file()` in `backend/core/config.py` loading ALL `.env` keys (not just `NOVAOS_*`) on startup → live DB now shows **`ollama_local`, `ollama_cloud`, `gemini`, `openai` all `READY`**!
  - Added `backend/orchestration/agent_runner.py` (real universal handlers for `chief` + all 8 non-`test_only` plug-in agents), wired automatic in-process `TaskWorker` into `local` profile lifespan (`per_agent_limit=1`, `lease_seconds=120`, `timeout_seconds=120`, `max_output_tokens=200` for CPU-friendly Ollama), and added `main()` entrypoints to `worker.py` and `scheduler.py` for Docker Compose.
  - Connected live `BrainGateway` to `POST /api/chief/plan`.
  - Built all **5 missing dedicated React pages** (`PrivateJobsPage`, `GovtJobsPage`, `LeadsCrmPage`, `EmailCentrePage`, `MediaStudioPage`), wired all 6 API modules in `api.ts` (incl. `/api/voice/status` inside `VoiceSettingsModal`).
  - Verified: `ruff` (0), `mypy` (0 / 124 files), `evals` (**95/95 @ 100%**), full `pytest -q` (**75 passed**), frontend (`eslint=0`, `tsc=0`, `vite build=0`).

## Remaining External / Hardware Items
- Specialist platform tokens (`FREELANCER_API_TOKEN`, `UPWORK_CLIENT_ID`/`SECRET`, `BUFFER_ACCESS_TOKEN`, `WHATSAPP_ACCESS_TOKEN`/`PHONE_NUMBER_ID`, `GMAIL_CLIENT_ID`/`SECRET`, `OUTLOOK_CLIENT_ID`/`SECRET`, `TELEGRAM_BOT_TOKEN`, `CARTESIA_API_KEY`, `NOVAOS_PIPER_MODEL_PATH`) are optional user-supplied credentials (`AWAITING_CONFIGURATION`).
- Docker daemon stopped (live PostgreSQL 16 + Redis 7 container run untested); `pillow 13.0.0` `CVE-2026-137940` awaits upstream fix.
- Manual operator checks: real mic wake-word / Hinglish voice test, Chrome visual FPS readout at `http://127.0.0.1:2004`.

## Commands to Run
- Live URL: `http://127.0.0.1:2004` (start via `.\start_novaos.ps1 -Port 2004`)
- Backend check: `.\.venv\Scripts\python.exe -m pytest -q` ; `.\.venv\Scripts\ruff.exe check backend tests evals` ; `.\.venv\Scripts\mypy.exe backend evals`
- Frontend check: `cd frontend; npm run lint; npm run typecheck; npm run build`
