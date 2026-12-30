# NOVAOS Architectural Decisions

Concise record of key engineering decisions (2–4 lines each).

## D001 — Python 3.11.9 with `venv` + `pip` + hashed lockfile
Selected Python 3.11.9 (`py -3.11`) instead of WindowsApps Python 3.15.2 for reliable binary wheels across FastAPI, SQLAlchemy, LangGraph, and Playwright. Because `uv` is not installed, Phase 0 uses `.venv` + `pip` with `pip-compile --generate-hashes` (or hashed `requirements.lock`) for reproducible installs.

## D002 — `npm` with `package-lock.json` for frontend
`pnpm` is not installed, while `npm 10.8.2` and `node v20.18.1` are ready. Using React + TypeScript + Vite + Tailwind CSS with `npm` and committed `package-lock.json` satisfies reproducible pinning without extra tooling.

## D003 — `local` profile binds strictly to `127.0.0.1` without Redis/Docker
RAM is 7.75 GB and Docker daemon/Redis/Ollama are absent or stopped. Phase 0 defaults to `NOVAOS_PROFILE=local`, binding API (`127.0.0.1:8000`) and Vite UI (`127.0.0.1:5173`) locally with zero external services required.

## D004 — Minimal backend & frontend dependencies in Phase 0
Phase 0 installs only what the empty scaffold, tests, linting, type checks, and security scan need (`fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `httpx`, `pytest`, `ruff`, `mypy`, `pip-audit`, `pip-tools`). SQLAlchemy, Alembic, LangGraph, LiteLLM, Playwright, and Redis client are added in the phases that use them.

## D005 — Tailwind CSS v3 for stable Vite + PostCSS setup
Using Tailwind CSS v3.4 with explicit `tailwind.config.js` / `postcss.config.js` ensures predictable compatibility across Node 20 and future dashboard tooling with zero experimental plugin quirks.

## D006 — Start scripts support Windows PowerShell, CMD, and Bash
`start_novaos.ps1` launches backend and frontend cleanly in one command on Windows, `start_novaos.bat` wraps it for double-click/CMD users, and `start_novaos.sh` supports Unix-like shells (WSL/Git Bash/Linux).

## D007 — Sync SQLAlchemy 2.0 + Alembic + custom `UTCDateTime` for Phase 1
Using synchronous SQLAlchemy 2.0 with SQLite WAL (`PRAGMA foreign_keys=ON`, `busy_timeout=10000`) and a custom `UTCDateTime` decorator avoids Windows `aiosqlite`/greenlet issues while keeping column types compatible with PostgreSQL in Phase 15.

## D008 — Database triggers enforce append-only `audit_log`
SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers created in Alembic migration `099366b5d696` guarantee `audit_log` rows cannot be mutated or deleted even by direct SQL.

## D009 — Custom DB-backed scheduler and `tzdata` for Windows IANA zones
Implemented `one_time`, `interval`, `daily`, and `deadline` scheduling directly on the `schedules` table with `run_once_now` / `skip` / `ask` missed-run policies and zero extra scheduler dependencies. Added `tzdata` so `ZoneInfo("Asia/Kolkata")` works reliably on Windows.

## D010 — Ollama routing preference: local first, API key backup
Per operator instruction, Phase 2 BrainGateway will prioritize local Ollama (`http://127.0.0.1:11434`, currently `llama3.2:3b` on Ollama `0.40.26`) and fall back to `OLLAMA_API_KEY` cloud access only when local is unavailable or insufficient. Credentials live only in git-ignored `.env`.

## D011 — Lean `httpx` provider adapters behind `BrainGateway`
To keep `.venv` small and avoid heavy transitive dependencies on a 7.75 GB RAM laptop, Phase 2 implements thin, verified `httpx` adapters (Ollama local/cloud, OpenAI-compatible for OpenAI/Gemini, and Mock) behind the `BrainAdapter` protocol. LiteLLM can be added behind the same interface later if a measured need appears.
