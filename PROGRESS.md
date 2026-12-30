# NOVAOS Progress

## Current Phase
**Phase 2 — Brains, caching and cost** (**DONE** — exit test passed 2026-12-30)

## Completed / Verified Working
- **Phase 0:** Environment report, docs, layout, FastAPI + React/TS/Vite/Tailwind shell, CI, start scripts (`c813a79`).
- **Phase 1:** SQLAlchemy 2.0 (26 core tables + `auth_sessions`), Alembic migration `099366b5d696` with append-only `audit_log` triggers, task engine/leases/checkpoints/worker, approvals, external action ledger, scheduler, Argon2id auth/CSRF/rate-limit, encrypted backup/restore, `RedisCache` + `InMemoryCache` fallback (`ace4488`).
- **Phase 2 Brains, Caching & Cost:**
  - Model & provider config in `config/models.yaml` (verified official docs `2026-12-30`; unknown prices/context left `null` → `"unknown"`).
  - `BrainGateway` (`backend/brains/gateway.py`): local Ollama first (`llama3.2:3b`), `OLLAMA_API_KEY` cloud backup, Gemini (OpenAI-compat, free tier marked `allows_personal_data: false`), OpenAI (`api_no_training`, paid limit `0.0` guarded), Mock adapter.
  - `backend/brains/privacy.py`: hard-blocks `SECRET`, enforces `PERSONAL` data-class policy, reversible PII placeholder redaction/restoration.
  - `backend/brains/budgets.py`: reservations, 80% warning switches to cheaper tier, 100% hard pause, `daily_paid_limit_usd=0` protection.
  - `backend/brains/cache_policy.py`: deterministic 7-day response cache, DB-only for `PERSONAL` (never Redis/memory), real `hit_rate_pct` & `tokens_saved` stats.
  - Resilience (D5): exponential backoff+jitter (3 attempts), 429 cooldowns, quota failover with compact handoff, 1-shot JSON repair, full `llm_calls` telemetry.
  - API routes wired: `/api/brains`, `/api/brains/{provider_id}/toggle`, `/api/brains/budgets`, `/api/brains/cache/invalidate` (masked keys only).
  - Verification: `ruff` (0 errors), `mypy` (0 issues / 54 files), `pytest` (22 passed), `pip-audit` (0 vulns), live local Ollama smoke test (`'READY'`, zero paid spend).

## Known Issues / Missing Environment Items
- Redis not installed (optional in `local` single-process mode; required in `production` / multi-process).
- Docker daemon stopped (needed in Phase 15).
- `ollama_cloud`, `gemini`, and `openai` adapters are contract-tested against `httpx.MockTransport` (not called live in automated tests to protect quota/spend).
- Anthropic adapter is marked `AWAITING_ADAPTER` (endpoint/key slot ready).
- System RAM is 7.75 GB total and C: has ~23 GB free.

## Exact Next Step
Start a **new session** for **Phase 3: Chief of Staff**:
> Read `AGENTS.md` and `PROGRESS.md`, then sections F, E5, and J2 of `docs/MASTER_PROMPT.md`. Execute Phase 3 only.

Phase 3 scope: Chief of Staff planner, plan validator (agents exist, no cycles, permissions, budget, approvals), YAML recipes in `recipes/`, agent contract (`manifest.yaml`, `prepare → execute → validate → summarise`), daily reports from real DB values, 2 small test-only agents, eval runner + ≥50 golden commands in `evals/` (EN/HI/Hinglish) meeting J2 thresholds.

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
