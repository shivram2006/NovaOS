# NOVAOS Progress

## Current Phase
**Phase 1 — Core engine** (**DONE** — exit test passed 2026-12-30)

## Completed / Verified Working
- **Phase 0:** Environment report, docs, folder layout, FastAPI + React/TS/Vite/Tailwind shell, CI, start scripts (`c813a79`).
- **Phase 1 Core Engine:**
  - SQLAlchemy 2.0 ORM (`backend/database/models.py`) covering all 26 Part C5 tables + `auth_sessions`, UTC `UTCDateTime`, SQLite WAL + `foreign_keys=ON`, Alembic migration `099366b5d696` with append-only `audit_log` triggers.
  - Task engine (`backend/orchestration/task_engine.py` + `state_machine.py`): 13 statuses, canonical `ALLOWED_TRANSITIONS`, atomic lease claiming, heartbeats, expired-lease recovery, checkpoints, concurrency limits, dependency-failure `BLOCKED` cascade, `COMPLETED` evidence gate, pause/resume/cancel/retry/edit.
  - Standalone `TaskWorker` (`backend/orchestration/worker.py`) with parallel execution & graceful shutdown.
  - Approval centre (`backend/actions/approvals.py`): payload SHA-256 hash binding, 48h expiry, edit resets approval, batch select, hard block preventing auto-approval of payments/subscriptions/bids/proposals/applications/destructive ops.
  - External action ledger (`backend/actions/ledger.py`): `PREPARED -> APPROVED -> SENDING -> CONFIRMED | FAILED | UNKNOWN`, idempotency keys, suppression check, `SENDING` committed before send, never auto-retries `UNKNOWN`.
  - DB-backed scheduler (`backend/orchestration/scheduler.py`): 5 default jobs, missed-run policies (`run_once_now`, `skip`, `ask`), zero duplicate backlogs.
  - Security & cache: Argon2id login + sessions + CSRF + rate limits (`backend/security/auth.py`), append-only audit log, secret masking & log scrubbing, encrypted backup + verified restore (`backend/security/backup.py`), `RedisCache` + `InMemoryCache` fallback (`backend/cache/`), multi-process-without-Redis startup refusal.
  - FastAPI routes wired: `/api/auth/*`, `/api/tasks/*`, `/api/approvals/*`, `/api/actions/*`, `/api/schedules/*`, `/api/audit`, DB+cache-backed `/health/ready`.
  - Local `.env` (git-ignored) configured with `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_API_KEY`, `OLLAMA_MODE=local_first`, and generated `NOVAOS_SECRET_KEY`. Local Ollama `0.40.26` detected running with `llama3.2:3b`.
  - Phase 1 verification: `mypy` (0 issues / 42 files), `pytest` (15 passed incl. 20-task real subprocess kill-twice chaos test), `pip-audit` (0 vulns), `ruff` clean after wrapping 4 lines.

## Known Issues / Missing Environment Items
- Redis not installed (optional in `local` single-process mode; required in `production` / multi-process).
- Docker daemon stopped (needed in Phase 15).
- `RedisCache` implementation was unit-checked for interface/startup rules, not yet tested against a live Redis server.
- System RAM is 7.75 GB total and C: has ~23 GB free (keep local models small; `llama3.2:3b` is 2.0 GB).

## Exact Next Step
Start a **new session** for **Phase 2: Brains, caching and cost**:
> Read `AGENTS.md` and `PROGRESS.md`, then sections E and D5 of `docs/MASTER_PROMPT.md`. Execute Phase 2 only.

Phase 2 scope: `BrainGateway`, model registry, cost-aware routing (local Ollama `llama3.2:3b` first, `OLLAMA_API_KEY` backup, Gemini, OpenAI, mock), token budgets, response caching, `PERSONAL` data-class guardrails & redaction, and failover/checkpoint resume exit test.

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
