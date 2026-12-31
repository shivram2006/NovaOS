<div align="center">

<img src="docs/assets/novaos-hero.svg" alt="NOVAOS — Autonomous Multi-Brain AI Workforce" width="100%" />

<br />

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/React_18-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev/)
[![Three.js](https://img.shields.io/badge/Three.js-3D_Core-000000?style=for-the-badge&logo=threedotjs&logoColor=22d3ee)](https://threejs.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)
[![Tests](https://img.shields.io/badge/Tests-75%2F75_Passing-22c55e?style=for-the-badge)](#verification)
[![Golden Evals](https://img.shields.io/badge/Golden_Evals-95%2F95_(100%25)-f59e0b?style=for-the-badge)](#verification)
[![Default Spend](https://img.shields.io/badge/Paid_Spend-%240.00_Default-0ea5e9?style=for-the-badge)](#-multi-brain-routing--cost-control)

<p>
  <strong>Give one instruction in English, Hindi, or Hinglish.</strong><br />
  NOVA plans it, dispatches 8 specialist agents in parallel, recovers from crashes &amp; quota failures, asks approval only where it matters, speaks updates in Hinglish, and reports back with real evidence.
</p>

[Quick Start](#-quick-start) • [3D Agent Core](#-9-agent-orbital-workforce) • [Voice & Safety](#-hinglish-voice--safety) • [Architecture](#-architecture) • [Docs](#-documentation)

</div>

---

## ✨ Highlights

- **🌌 3D Holographic Agent Core:** Single-canvas **Three.js + React Three Fiber** interface with dark navy depth, geodesic neural spheres, tilted amber orbital rings, radial voice-waveform bars, live SSE-driven states, slim task panel, agent inspector (`Esc` returns), and an automatic **2D WebGL fallback**.
- **⚡ Open Straight In (No Local Login):** In the `local` profile, `start_novaos` opens directly in a full app window on `127.0.0.1` — guarded by strict loopback `Host`, `Origin`, and `Referer` checks (`403` on any non-local request). `production` mode enforces login, Argon2id, HttpOnly cookies, and CSRF.
- **🧠 Multi-Brain Gateway (`$0.00` default spend):** Priority routing across **Ollama Local (`llama3.2:3b`)**, **Ollama Cloud (backup)**, **Google Gemini**, and **OpenAI** — with automatic `.env` loading, response caching, PII placeholder redaction, token budgets, and checkpointed failover. *(Anthropic and xAI removed by design.)*
- **🎙️ Hinglish Voice Engine:** Mic button, local `"Hey Nova"` wake phrase, typing, and clicked-agent direct commands. Captions stay in **Roman Hinglish** while Hindi words convert to **Devanagari** for proper TTS pronunciation. Voice can **never** approve bids, emails, payments, posts, or deletions.
- **🎬 Media Studio (11-Stage Reels Pipeline):** Generates verified `9:16` / `1:1` / `16:9` MP4 reels using **free local tools** (FFmpeg, Pillow code-rendered frames, Piper/Windows SAPI TTS, procedural CC0 audio) with 8 automated `ffprobe` QA checks and checkpoint resume across failed renders.
- **🛡️ Crash-Proof & Idempotent:** Durable SQLite WAL (local) / PostgreSQL (production) task engine with atomic leases, heartbeats, an append-only `audit_log`, Fernet-encrypted backups, suppression-list enforcement, and an **External Action Ledger** (`PREPARED → APPROVED → SENDING → CONFIRMED | FAILED | UNKNOWN`) that never retries `UNKNOWN` actions automatically.

---

## 🚀 Quick Start

### Local Profile (Windows — No Docker, No Login Required)

```powershell
git clone https://github.com/shivram2006/NovaOS.git
cd NovaOS

# 1. Create Python 3.11 venv & install hashed pinned dependencies
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install --require-hashes -r requirements.lock -r requirements-dev.lock

# 2. Install frontend dependencies
cd frontend
npm ci
cd ..

# 3. Configure environment (never commit .env)
Copy-Item .env.example .env

# 4. Launch backend + frontend & open the 3D Agent Core window
.\start_novaos.ps1 -Port 2004
```

> Or use `start_novaos.bat` (Windows CMD) / `./start_novaos.sh` (Linux/macOS/Git Bash). Default port is `5173` if `-Port` is omitted.

| Endpoint | URL |
|---|---|
| 3D Agent Core UI | `http://127.0.0.1:2004` |
| Backend Health | `http://127.0.0.1:8000/health/ready` |
| Prometheus Metrics | `http://127.0.0.1:8000/metrics` |
| Brains & API Status | `http://127.0.0.1:2004/api/brains` |
| Voice Engine Status | `http://127.0.0.1:2004/api/voice/status` |

<details>
<summary><b>🐳 Production Profile (Docker Compose — PostgreSQL 16 + Redis 7 + Caddy HTTPS)</b></summary>

```bash
cp .env.example .env
# Set strong POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, NOVAOS_SECRET_KEY, NOVAOS_DOMAIN
docker compose up -d --build
```

Services: `postgres`, `redis` (`256mb`, `allkeys-lru`), `api`, `worker`, `scheduler`, and `proxy` (Caddy automatic HTTPS).
*Note: Docker daemon was stopped on the build host, so `docker compose config` is syntax-validated; live container run is documented in [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).*

</details>

---

## 🌌 9-Agent Orbital Workforce

<div align="center">
  <img src="docs/assets/novaos-agents-orbit.svg" alt="NOVAOS 9-Agent Orbital Architecture" width="100%" />
</div>

<br />

| # | Agent | Accent | 3D Core Shape | Voice Character | Key Capabilities |
|---|---|---|---|---|---|
| 1 | **NOVA** *(Chief of Staff)* | Cyan & Amber | Star | Calm, confident | EN/HI/Hinglish planning, recipes, BrainGateway, daily reports |
| 2 | **Freelance** *(H1)* | Green | Linked nodes | Energetic | Official Upwork/Freelancer adapters, scam filter, proof-backed proposals |
| 3 | **Social Media** *(H2)* | Pink | Pulse waves | Lively | 7-day calendars, code-rendered HTML posts/carousels, QA, Buffer draft |
| 4 | **Research** *(H3)* | Blue | Layered rings | Thoughtful | Citation verification, contradiction/gap detection, PDF/DOCX/XLSX/CSV |
| 5 | **Resume** *(H4)* | White | Stacked sheets | Clear, professional | Master CV tailoring, strict zero-fabrication validator, ATS DOCX/PDF |
| 6 | **Private Jobs** *(H5)* | Teal | Radar sweep | Friendly | Allowed-source dedup (no LinkedIn scraping), scam filter, H4 package |
| 7 | **Government Jobs** *(H6)* | Gold | Column lattice | Formal, steady | 9 official boards, SHA-256 hash diff, code-only age/category eligibility |
| 8 | **Leads & CRM** *(H7)* | Orange | Hexagon grid | Warm | 100+ messy row dedup, max 10/day opt-out drafts, WhatsApp opt-in gate |
| 9 | **Email** *(H8)* | Violet | Folding planes | Quick, polite | Gmail/Outlook minimal scopes, G2 injection guard, follow-up auto-stop |

All 9 agents have dedicated routes **and** full React UI pages reachable from the compact **Menu** inside the 3D Core (`Private Jobs`, `Government Jobs`, `Leads & CRM`, `Email Centre`, `Media Studio`, `Applications`, `Content Calendar`, `Research Library`, `Resume Manager`, `Overview`, `Command Centre`, `Tasks`, `Approvals`, `Agents`, `Brains & API`, `Memory`, `First-Run Setup`, `Logs`, `Settings`).

---

## 🏗️ Architecture

```mermaid
flowchart LR
    U["Operator (3D Core / Voice / Menu)"] -->|"HTTP + SSE"| API["FastAPI API (127.0.0.1 guard)"]
    API --> COS["Chief of Staff (Recipes + BrainGateway)"]
    COS --> TE["Task Engine (Leases + Checkpoints)"]
    TE --> WK["In-Process / Standalone Worker"]
    WK --> AG["9 Plug-in Agents (manifest.yaml)"]
    AG --> BG["BrainGateway (Cache + Budgets + Privacy)"]
    BG --> LLM["Ollama Local → Cloud → Gemini → OpenAI"]
    AG --> G2["Tool Registry + G2 Untrusted Reader"]
    AG --> LED["Approval Centre + Action Ledger"]
    API --> DB[("SQLite WAL / PostgreSQL 16")]
    WK --> DB
    LED --> DB
    API -.-> RD[("Redis 7 / InMemory Fallback")]
```

**Source-of-truth contract:**
- **Database** owns all durable state (tasks, steps, checkpoints, events, approvals, external actions, ledger receipts, audit log, CRM, suppression list, memories, usage).
- **Redis** owns nothing permanent (flushing Redis never loses work or repeats an external action).
- **Agent steps** are ephemeral; useful results persist as DB checkpoints.

---

## 🎙️ Hinglish Voice & Safety

- **4 Input Modes:** Mic button, local `"Hey Nova"` wake phrase, typing, and clicked-agent direct commands.
- **Zero Audio Saved While Waiting:** Wake listening and Web Audio API mic level metering stay local in the browser.
- **Dual-Script Output:** Captions stay clean in **Roman Hinglish**; Hindi words convert to **Devanagari** for proper TTS pronunciation while preserving English & technical terms (`Python`, `API`, `resume`, `freelance`).
- **Single-Speaker Priority Queue:** Interrupt anytime with **`Esc`**, **Stop** button, or **`"Nova, stop"`**. Echo suppression prevents the app from hearing its own voice.
- **Hard Voice Safety:** Voice can **start work, check status, pause, or cancel** — it can **never** approve an email, bid, application, public post, payment, or file deletion. Those always require a click in the Approval panel.

---

## 🧠 Multi-Brain Routing & Cost Control

1. Plain code → 2. Cache → 3. Local model (**`ollama_local/llama3.2:3b`**) → 4. Cloud backup (**`ollama_cloud`**, **`gemini`**) → 5. Strong (**`openai`**).
- All `.env` keys load automatically on startup via zero-dependency `load_env_file()`.
- `NOVAOS_DAILY_PAID_LIMIT_USD` defaults to **`0`** — paid spend stays blocked until you explicitly raise it.
- `SECRET` data never leaves the machine or hits any LLM; `PERSONAL` data is refused by non-cleared providers or PII-redacted with reversible placeholders.

---

<details>
<summary><b>🎬 Media Studio (11-Stage Checkpointed Reel Pipeline)</b></summary>

`topic → script → scenes → visuals → voiceover → subtitles → assembly → licensed_audio → render → inspection → export`

- Supports **`9:16` (`1080×1920`)**, **`1:1` (`1080×1080`)**, and **`16:9` (`1920×1080`)**.
- Each stage writes `checkpoint.json` — a failed render **never** regenerates the voiceover.
- Automated `ffprobe` + FFmpeg `ebur128` + `silencedetect` QA checks: `duration`, `resolution`, `aspect_ratio`, `loudness`, `silence`, `audio_sync`, `subtitle_match`, `cta`.
- Uses free local tools: FFmpeg `9.0.2`, Pillow code-rendered frames, Windows SAPI / Piper TTS, and procedural CC0 ambient bed.

</details>

<details>
<summary><b>🗺️ Build History (Phases 0–16 Complete)</b></summary>

| Phase | Summary |
|---|---|
| 0 | Environment inspection, scaffold, pinned hashed lockfiles, CI & start scripts |
| 1 | Core engine: SQLite WAL / Alembic, task state machine, leases, approvals, ledger, Argon2id, backup |
| 2 | `BrainGateway`, Ollama + OpenAI-compat adapters, caching, budgets, data classes & PII redaction |
| 3 | Chief of Staff planner, recipe engine, plug-in agent contract, daily report, golden eval runner |
| 4 | Core 8-page dashboard, SSE live stream with catch-up, voice input, dark/light theme |
| 5 | Tool registry (files/terminal/browser/MCP), G2 untrusted-content reader, memory, setup, `PLATFORM_ACCESS.md` |
| 6–13 | All 8 specialist agents (`freelance`, `social_media`, `research`, `resume`, `private_jobs`, `govt_jobs`, `leads`, `email`) |
| 14 | 11-stage Media Studio & verified 45s `9:16` reel pipeline |
| 15 | Production hardening: Docker Compose, Caddy, `/metrics`, retention policy, 10k-task load test, backup drill |
| 16 | 3D Holographic Agent Core, local no-login mode (`127.0.0.1` guard), Hinglish voice engine & live runtime fixes |

</details>

---

## Verification

```powershell
# Backend
.\.venv\Scripts\python.exe -m evals.runner          # 95/95 golden commands @ 100.0%
.\.venv\Scripts\ruff.exe check backend tests evals  # 0 errors
.\.venv\Scripts\mypy.exe backend evals              # 0 issues across 124 source files
.\.venv\Scripts\python.exe -m pytest -q             # 75/75 tests passing

# Frontend
cd frontend
npm run lint                                        # 0 errors
npm run typecheck                                   # 0 errors
npm run build                                       # clean production build
```

---

## 📚 Documentation

- [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) — Clean-machine local & Docker production setup
- [docs/API_SETUP_GUIDE.md](docs/API_SETUP_GUIDE.md) — Optional LLM & platform API keys / minimal scopes
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System design, profiles, source-of-truth & security boundaries
- [docs/PLATFORM_ACCESS.md](docs/PLATFORM_ACCESS.md) — Platform terms & allowed access methods
- [docs/TEST_REPORT.md](docs/TEST_REPORT.md) — Phase-by-phase exit test evidence
- [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) — Honestly tracked pending/untested items
- [docs/DECISIONS.md](docs/DECISIONS.md) — Architectural decision log
- [PROGRESS.md](PROGRESS.md) — Latest status & verification summary
- [AGENTS.md](AGENTS.md) — Repo conventions & hard rules

---

<div align="center">
  <sub>Built local-first with honesty, safety gates, and zero mandatory subscriptions.</sub>
</div>
