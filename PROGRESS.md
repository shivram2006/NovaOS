# NOVAOS Progress

## Current Phase
**Phase 8 — Deep Research Agent (H3)** (**DONE** — exit test passed 2026-12-30)

## Completed / Verified Working
- **Phases 0–7:** Scaffold (`c813a79`), Core engine (`ace4488`), BrainGateway (`8486ad7`), Chief of Staff/evals (`504db07`), 8-page Dashboard/SSE (`0c8eccc`), Tools/Memory/Setup/`PLATFORM_ACCESS.md` (`475ca9b`), Freelance H1 (`13cf36d`), Social Media H2 (`4f998d4`).
- **Phase 8 Deep Research Agent (H3):**
  - Added hashed deps: `python-docx`, `openpyxl`, `reportlab` in `requirements.lock`.
  - Plug-in `backend/agents/research/` (`manifest.yaml`, `types.py`, `engine.py`, `exporters.py`, `agent.py`).
  - Question planner, primary-source classifier, untrusted-content injection scanner, contradiction/confidence/gap analyzer, SSRF-guarded citation verifier (`verify_citations`).
  - PDF/DOCX/XLSX/CSV exporters (`exporters.py`) + API (`backend/api/routes/research.py`) + UI (`frontend/src/pages/ResearchLibraryPage.tsx`).
  - Golden commands expanded to **70** (+5 Research commands), hitting **100%** across all J2 metrics.
  - Verification: `pytest` (42 passed incl. 8/8 verified citations & all 4 export formats), frontend `lint`/`typecheck`/`build` (all 0 errors), `ruff` & `mypy` clean after small typing/wrapping fixes.

## Known Issues / Missing Environment Items
- Live web search API is not configured yet; `research` agent accepts supplied/collected sources and verifies URLs through SSRF-guarded `httpx` (mock-transport tested in CI).
- `BUFFER_ACCESS_TOKEN`, `FREELANCER_API_TOKEN`, `UPWORK_ACCESS_TOKEN` remain unset (`AWAITING_CONFIGURATION`).
- Phase 4/5 interactive Chrome click-through remains pending user clicking "Allow" on Chrome's remote debugging dialog.
- Python `playwright` not yet installed in `.venv` (Chromium cached); Redis optional locally; Docker daemon stopped (Phase 15).

## Exact Next Step
Start a **new session** for **Phase 9: Resume and Career Documents Agent (H4)**:
> Read `AGENTS.md` and `PROGRESS.md`, then sections F4, H0, H4, and G2 of `docs/MASTER_PROMPT.md`. Execute Phase 9 only.

Phase 9 scope: `backend/agents/resume/` (`manifest.yaml` + agent), structured master resume, keyword extraction & honest skill-gap report, ATS-readable DOCX & PDF resumes and cover letters (`python-docx`, `reportlab`), strict fact validator comparing every employer/date/title/skill/number against the master profile, Resume Manager dashboard page, ≥5 new golden commands, and H4 exit test (3 JDs → 3 tailored resumes with zero unsupported facts, and a deliberately false claim is blocked).

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
