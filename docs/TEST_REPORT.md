# NOVAOS Test Report

## Phase 0 — Inspect and scaffold (2026-12-30)

**Exit test:** One command starts an empty backend and frontend, and tests run. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests` | PASS (0 errors) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend` | PASS (0 issues in 14 source files) |
| Backend tests | `.\.venv\Scripts\python.exe -m pytest` | PASS (4 passed in 1.25s; 1 deprecation warning from Starlette re: `httpx2`) |
| Backend vuln scan | `.\.venv\Scripts\pip-audit.exe -r requirements.lock` | PASS (0 known vulnerabilities) |
| Frontend lint | `cd frontend; npm run lint` | PASS (0 errors) |
| Frontend type check | `cd frontend; npm run typecheck` | PASS (0 errors) |
| Frontend build | `cd frontend; npm run build` | PASS (built in 2.59s) |
| Frontend vuln scan | `cd frontend; npm audit --audit-level=high` | PASS (0 vulnerabilities) |
| One-command startup | `.\start_novaos.ps1` | PASS — `/health/live`, `/health/ready`, `/api/status`, frontend `http://127.0.0.1:5173/`, and proxied `/api/status` all returned HTTP 200; stopping freed ports `8000` and `5173` |

### Sample Live Smoke Output
- `GET http://127.0.0.1:8000/health/ready` → `{"status":"ok","service":"novaos","timestamp_utc":"2026-12-30T08:43:44.752014+00:00"}`
- `GET http://127.0.0.1:8000/api/status` → `{"app":"NOVAOS","version":"0.1.0","profile":"local","phase":0,"timezone":"Asia/Kolkata","paid_limit_usd":0.0,"status":"scaffold","timestamp_utc":"2026-12-30T08:43:44.778369+00:00"}`
- `GET http://127.0.0.1:5173/api/status` → `{"app":"NOVAOS","version":"0.1.0","profile":"local","phase":0,"timezone":"Asia/Kolkata","paid_limit_usd":0.0,"status":"scaffold","timestamp_utc":"2026-12-30T08:43:48.580082+00:00"}`
- `FRONTEND_TITLE_PRESENT: True`
- `PORTS_AFTER_STOP: none`

### Minor Warnings Observed (Non-Blocking)
- `npm` prints `EBADENGINE` for `eslint-visitor-keys@5.0.1` (expects Node `^20.19.0 || ^22.13.0 || >=24`, shell PATH resolves `v20.18.1`; system `C:\Program Files\nodejs\node.exe` is `v26.13.1`).
- `pytest` prints a `StarletteDeprecationWarning` noting `starlette.testclient` prefers `httpx2` over `httpx`.
- `start_novaos.bat` and `start_novaos.sh` were created and match `start_novaos.ps1`, but only `start_novaos.ps1` was executed on this Windows host.
