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
