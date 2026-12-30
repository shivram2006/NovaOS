# NOVAOS Progress

## Current Phase
**Phase 11 — Government Job Intelligence Agent (H6)** (**DONE** — exit test passed 2026-12-30)

## Completed / Verified Working
- **Phases 0–10:** Scaffold (`c813a79`), Core engine (`ace4488`), BrainGateway (`8486ad7`), Chief of Staff (`504db07`), Dashboard/SSE (`0c8eccc`), Tools/Memory/Setup/`PLATFORM_ACCESS.md` (`475ca9b`), Freelance H1 (`13cf36d`), Social Media H2 (`4f998d4`), Deep Research H3 (`a32ead8`), Resume H4 (`7684cd1`), Private Jobs H5 (`3576477`).
- **Phase 11 Government Job Intelligence (H6):**
  - Plug-in `backend/agents/govt_jobs/` (`manifest.yaml`, `types.py`, `engine.py`, `agent.py`) + 9 official boards in `config/govt_boards.yaml` (SSC, UPSC, RSSB, RPSC, ISRO, DRDO, BARC, CSIR, ICAR).
  - SHA-256 hash-diff change detection (only changed pages/PDFs go to model extraction), **code-based eligibility calculator** (exact age on cut-off date, leap-year DOB handling, category relaxation, qualification match -> `ELIGIBLE`/`NOT_ELIGIBLE`/`NEEDS_CHECK` with reasons & PDF page refs).
  - Deadline reminder engine (`7_day`/`3_day`/`1_day`) suppressing superseded notices on corrigenda.
  - API (`backend/api/routes/govt_jobs.py`): `/api/jobs/govt/boards`, `/api/jobs/govt/evaluate`; status `agent_govt_jobs_ready` (`v0.12.0`, `phase=11`).
  - Golden commands expanded to **85** (+5 Phase 11 commands `g01`–`g05`), hitting **100%** across all J2 metrics (`failures: []`).
  - Verification: `ruff` (0 errors), `mypy` (0 issues / 101 files), full `pytest` (**47 passed**), post-fix targeted `pytest` (**9 passed**).

## Known Issues / Missing Environment Items
- Phase 4/5 interactive Chrome click-through remains pending user clicking "Allow" on Chrome's remote debugging dialog.
- External integration keys (`FREELANCER_API_TOKEN`, `UPWORK_ACCESS_TOKEN`, `BUFFER_ACCESS_TOKEN`, etc.) remain unset (`AWAITING_CONFIGURATION`).
- Python `playwright` not yet installed in `.venv` (Chromium cached); Redis optional locally; Docker daemon stopped (Phase 15).

## Exact Next Step
Start a **new session** for **Phase 12: Lead Generation and CRM Agent (H7)**:
> Read `AGENTS.md` and `PROGRESS.md`, then sections F4, H0, H7, and G2 of `docs/MASTER_PROMPT.md`. Execute Phase 12 only.

Phase 12 scope: `backend/agents/leads/` (`manifest.yaml` + agent), CSV/Excel/manual messy-row import, phone normalisation & deduplication, business-category tagging, evidence-based need research & lead scoring, personalised draft outreach with opt-out line & source/consent recording, daily reviewed first-contact cap (default 10/day, **no bulk unsolicited messaging**), suppression list enforcement checked by the action ledger, WhatsApp opt-in-only gate, ≥5 new golden commands, and H7 exit test (100 messy rows -> clean dedup, 10 qualified leads with evidence & drafts, suppressed contact blocked).

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
