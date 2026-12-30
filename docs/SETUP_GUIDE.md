# NOVAOS Setup Guide

Follow this guide on a clean machine to reach a working dashboard using either the **`local`** profile (zero Docker, zero paid spend) or the **`production`** profile (Docker Compose with PostgreSQL + Redis + Caddy HTTPS).

## 1. Local Profile (Windows 10/11 — Default)

### Prerequisites
- **Python 3.11** (verify with `py -3.11 --version`)
- **Node.js 20.19+ or 22+** and `npm`
- **Git**
- **FFmpeg & ffprobe** on `PATH` (for Media Studio Phase 14 reels)
- **Optional:** [Ollama](https://ollama.com/) (`ollama pull llama3.2:3b`) for local offline LLM inference
- **Optional:** Piper `.onnx` voice model (Windows SAPI works out of the box with zero download)

### Step-by-step Install
```powershell
git clone <your-repo-url> NOVAOS
cd NOVAOS

# 1. Create Python 3.11 virtual environment & install pinned hashed dependencies
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install --require-hashes -r requirements.lock -r requirements-dev.lock

# 2. Install frontend dependencies
cd frontend
npm ci
cd ..

# 3. Create environment file (never commit .env)
Copy-Item .env.example .env
# Generate NOVAOS_SECRET_KEY (PowerShell):
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```
Paste the generated value into `NOVAOS_SECRET_KEY=` in `.env`. Keep `NOVAOS_DAILY_PAID_LIMIT_USD=0` until you explicitly approve paid API spend.

### Start the Stack
```powershell
.\start_novaos.ps1
```
(Or double-click `start_novaos.bat` on CMD, or `./start_novaos.sh` on macOS/Linux.)

Open:
- **Dashboard:** `http://127.0.0.1:5173` (create your owner account on first visit)
- **API health:** `http://127.0.0.1:8000/health/ready`
- **Metrics:** `http://127.0.0.1:8000/metrics`

### Run Verification
```powershell
.\.venv\Scripts\python.exe -m evals.runner
.\.venv\Scripts\ruff.exe check backend tests evals
.\.venv\Scripts\mypy.exe backend evals
.\.venv\Scripts\python.exe -m pytest -v
```

## 2. Production Profile (Docker Compose)

Requires Docker Engine + Docker Compose v2 running.

1. Copy `.env.example` → `.env` and set strong values for:
   - `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
   - `NOVAOS_SECRET_KEY`
   - `NOVAOS_DOMAIN` (your HTTPS domain for Caddy)
2. Start all services (`postgres`, `redis`, `api`, `worker`, `scheduler`, `proxy`):
   ```bash
   docker compose up -d --build
   ```
3. Check health:
   ```bash
   docker compose ps
   curl -fsS https://<your-domain>/health/ready
   ```

> **Note:** On the build laptop where Phase 15 was authored, the Docker Desktop Linux engine was stopped, so `docker compose config` was checked syntactically rather than against live containers. See `docs/KNOWN_LIMITATIONS.md`.

## 3. Backups & Verified Restore
- Encrypted nightly backups are stored under `storage/backups/` with the Fernet key stored separately at `config/.backup.key` (never store key beside backups).
- Retention: **7 daily** and **4 weekly** encrypted snapshots.
- Verify restoration by running `restore_encrypted_backup()` against a separate target file path and confirming `PRAGMA integrity_check == 'ok'`.
