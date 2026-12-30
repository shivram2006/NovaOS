# NOVAOS Progress

## Current Phase
**Phase 0 — Inspect and scaffold** (**DONE** — exit test passed 2026-12-30)

## Completed / Verified Working
- Environment inspected and recorded in `docs/ENVIRONMENT_REPORT.md` (Windows 11, i5-1135G7, 7.75 GB RAM, MX450 2 GB, Python 3.11.9, Node 20.18.1 / 26.13.1, Git 2.56.1, FFmpeg 9.0.2, Piper, Docker CLI 29.10.2, Chrome/Edge/Playwright cache).
- Core docs created: `docs/MASTER_PROMPT.md`, `docs/ENVIRONMENT_REPORT.md`, `docs/DECISIONS.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/TEST_REPORT.md`, `AGENTS.md`, `README.md`, `.env.example`.
- Folder layout scaffolded per Part C4 with `.gitignore`, `config/settings.yaml`, `docker-compose.yml` stub, and `.github/workflows/ci.yml`.
- Python 3.11 `.venv` with SHA-256 hashed `requirements.lock` and `requirements-dev.lock` installed with `--require-hashes`.
- FastAPI backend (`/health/live`, `/health/ready`, `/api/status`) passes `ruff`, `mypy`, `pytest` (4 passed), and `pip-audit` (0 vulns).
- React/TS/Vite/Tailwind frontend shell passes `eslint`, `tsc --noEmit`, `vite build`, and `npm audit` (0 vulns).
- One-command startup verified via `.\start_novaos.ps1` (backend + frontend + proxy returned HTTP 200; stop freed ports 8000 and 5173).

## Known Issues / Missing Environment Items
- Ollama not installed (optional, local LLMs).
- Redis not installed (optional for `local` profile; required for `production`).
- Docker daemon stopped (CLI present; needed for Phase 15).
- No external API credentials configured yet (expected at Phase 0).
- System RAM is tight (7.75 GB total) and C: has ~23 GB free.

## Exact Next Step
Start a **new session** for **Phase 1: Core engine**:
> Read `AGENTS.md` and `PROGRESS.md`, then sections C, D, G3, and J1 of `docs/MASTER_PROMPT.md`. Execute Phase 1 only.

Phase 1 scope: SQLAlchemy/Alembic database + migrations, task engine with allowed transitions, atomic lease claiming & heartbeats, checkpoints, scheduler, approvals, external action ledger, append-only audit log, Argon2id login/sessions, Redis layer with in-memory fallback, and Phase 1 exit test (20 parallel mock tasks with dependencies, worker killed twice, no repeated step or duplicate external action).

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
