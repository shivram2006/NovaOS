# NOVAOS

Autonomous multi-brain AI workforce for one operator. Local-first, cost-controlled, built phase by phase.

> **Status:** Phase 0 (scaffold). Only health endpoints and a minimal frontend connectivity shell exist. See `PROGRESS.md` and `docs/KNOWN_LIMITATIONS.md`.

## Quick Start (`local` profile)

### Windows (PowerShell)
```powershell
.\start_novaos.ps1
```
Or double-click / run `start_novaos.bat`.

### macOS / Linux / Git Bash
```bash
./start_novaos.sh
```

This starts:
- **Backend API:** http://127.0.0.1:8000 (`/health/live`, `/health/ready`, `/api/status`)
- **Frontend UI:** http://127.0.0.1:5173

## Key Documents
- `AGENTS.md` — architecture summary, conventions, and hard rules for coding sessions
- `PROGRESS.md` — current phase, status, and exact next step
- `docs/MASTER_PROMPT.md` — full build specification
- `docs/ENVIRONMENT_REPORT.md` — inspected machine and tool inventory
- `docs/DECISIONS.md` — architectural decisions
- `docs/TEST_REPORT.md` — phase exit test evidence
- `docs/KNOWN_LIMITATIONS.md` — unavailable or deferred items
- `.env.example` — environment configuration template (never commit `.env`)

## Verification Commands
```powershell
# Backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check backend tests
.\.venv\Scripts\mypy.exe backend

# Frontend
cd frontend
npm run lint
npm run typecheck
npm run build
```
