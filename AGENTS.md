# AGENTS.md — NOVAOS Agent Guide

Read this file and `PROGRESS.md` at the start of every session, then read only the sections of `docs/MASTER_PROMPT.md` listed for the current phase. Work on **one phase only**.

## Architecture Summary
Local-first autonomous multi-brain AI workforce for one operator (default timezone `Asia/Kolkata`, zero mandatory subscriptions).
- **Backend:** Python 3.11, FastAPI, Pydantic (SQLAlchemy + Alembic in Phase 1, LiteLLM + BrainGateway in Phase 2, LangGraph inside steps in Phase 3+).
- **Frontend:** React, TypeScript, Vite, Tailwind CSS (SSE live updates in Phase 4).
- **Profiles:** `local` (default, `127.0.0.1` only, SQLite WAL, in-memory cache fallback, single process) and `production` (PostgreSQL, Redis required, separate processes, Docker Compose).
- **Source of truth:** Database owns durable state; Redis owns nothing permanent; LangGraph state is ephemeral inside one step.

## Folder Map
```
backend/
  api/            # FastAPI routes, SSE, auth
  core/           # config, logging, errors, events
  database/       # models, migrations, repositories (Phase 1+)
  orchestration/  # planner, task engine, scheduler, recovery (Phase 1+)
  brains/         # gateway, registry, router, budgets, adapters (Phase 2+)
  cache/          # redis client, memory fallback, policies (Phase 1+)
  actions/        # approvals, external action ledger (Phase 1+)
  memory/         # storage, retrieval, provenance (Phase 5+)
  security/       # secrets, permissions, data classes, untrusted content (Phase 1/5+)
  tools/          # browser, files, terminal, media, mcp (Phase 5+)
  agents/         # one folder per agent with manifest.yaml (Phase 3/6–13)
frontend/         # React + TypeScript + Vite + Tailwind app
recipes/          # reusable YAML workflow templates
evals/            # golden commands & scoring
tests/            # unit/, integration/, e2e/, chaos/
storage/          # artifacts, uploads, backups (git-ignored)
scripts/ config/ docs/
```

## Conventions
- Python 3.11 via `.venv` (never install globally). Always pin hashed deps in `requirements.lock` / `requirements-dev.lock`.
- UTC timestamps in backend/DB; display in `NOVAOS_TIMEZONE` (`Asia/Kolkata`).
- Record important decisions in `docs/DECISIONS.md` (2–4 lines each).
- Update `PROGRESS.md` and `docs/TEST_REPORT.md` at the end of every phase, then commit `phase-N: summary`.
- Keep `PROGRESS.md` < 150 lines and `AGENTS.md` < 100 lines.

## Commands
- Start local stack: `.\start_novaos.ps1` (or `start_novaos.bat` / `./start_novaos.sh`)
- Backend tests: `.venv\Scripts\python.exe -m pytest`
- Backend lint & types: `.venv\Scripts\ruff.exe check backend tests` and `.venv\Scripts\mypy.exe backend`
- Frontend check: `cd frontend && npm run lint && npm run typecheck && npm run build`
- Backend vuln scan: `.venv\Scripts\pip-audit.exe -r requirements.lock`

## Hard Rules
- No fake agents, fake stats, mocked integrations presented as real, or TODOs in required features.
- Never invent API endpoints, credentials, prices, quotas, or package names; verify official docs and cite URL + date checked.
- Missing credentials: build adapter, mock-test, add to `.env.example`, mark `AWAITING_CONFIGURATION`, continue.
- Never bypass CAPTCHA, OTP, MFA, paywalls, rate limits, or anti-bot gates.
- Never buy, send, or delete user files without recorded approval.
- Never touch files outside `NOVAOS/`.
- Never claim something works unless you ran it and saw it work.
