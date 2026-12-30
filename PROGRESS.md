# NOVAOS Progress

## Current Phase
**Phase 7 — Social Media Content Factory Agent (H2)** (**DONE** — exit test passed 2026-12-30)

## Completed / Verified Working
- **Phases 0–6:** Scaffold (`c813a79`), Core engine (`ace4488`), BrainGateway/caching/budgets/privacy (`8486ad7`), Chief of Staff/evals (`504db07`), 8-page Dashboard/SSE (`0c8eccc`), Tools/Memory/Setup/`PLATFORM_ACCESS.md` (`475ca9b`), Freelance H1 agent & tracker (`13cf36d`).
- **Phase 7 Social Media Agent (H2 — static posts & carousels; reels arrive in Phase 14):**
  - Plug-in `backend/agents/social_media/` (`manifest.yaml`, `types.py`, `engine.py`, `buffer.py`, `agent.py`).
  - Brand defaults for `CodeSarthi` & `CodingNovas`, 7-day content calendar generator, code-rendered HTML post/carousel templates (`1080x1080` / `1080x1350`, saved inside `storage/artifacts/social/`).
  - QA checks: brand rules/CTA, duplicate captions, safe margins (`>=36px`), media rights.
  - `BufferAdapter` (official GraphQL API `https://api.buffer.com`, `AWAITING_CONFIGURATION` when token missing, mock-contract tested) & optional `MetaInstagramAdapter` (`AWAITING_CONFIGURATION`).
  - API (`backend/api/routes/social.py`) + UI (`frontend/src/pages/ContentCalendarPage.tsx`).
  - Golden commands expanded to **65** (+5 Social commands), hitting **100%** across all J2 metrics.
  - Verification: `ruff` (0 errors), `mypy` (0 issues / 84 files), `pytest` (41 passed), frontend `lint`/`typecheck`/`build` (all 0 errors).

## Known Issues / Missing Environment Items
- `BUFFER_ACCESS_TOKEN`, `META_IG_ACCESS_TOKEN`, `FREELANCER_API_TOKEN`, and `UPWORK_ACCESS_TOKEN` are not set (adapters report `AWAITING_CONFIGURATION`).
- Rendered posts are HTML templates (`render_mode: "html_template"`); automated PNG rasterization waits for Python `playwright` installation in `.venv`.
- Phase 4/5 interactive Chrome click-through remains pending user clicking "Allow" on Chrome's remote debugging dialog.
- Redis not installed (optional locally); Docker daemon stopped (Phase 15).

## Exact Next Step
Start a **new session** for **Phase 8: Deep Research Agent (H3)**:
> Read `AGENTS.md` and `PROGRESS.md`, then sections F4, H0, H3, and G2 of `docs/MASTER_PROMPT.md`. Execute Phase 8 only.

Phase 8 scope: `backend/agents/research/` (`manifest.yaml` + agent), question planner, multi-source evidence collector with URL/date/claim links, contradiction/confidence/gap analysis, PDF/DOCX/XLSX/CSV export (`reportlab`, `python-docx`, `openpyxl`), citation verification script, dashboard Research Library page, ≥5 new golden commands, and H3 exit test (≥8 sources where every citation is verified to open and support its claim in a sampled check).

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
