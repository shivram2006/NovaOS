# NOVAOS

Local-first autonomous multi-brain AI workforce for one operator (default timezone `Asia/Kolkata`, zero mandatory subscriptions, paid spend defaults to `$0.00`).

> **Status:** All build phases (**0–16**) implemented — including the **3D Holographic Agent Screen**, **local no-login mode** (with strict loopback `Host`/`Origin`/`Referer` guard), and **Hinglish Voice Engine**. See [PROGRESS.md](PROGRESS.md), [docs/TEST_REPORT.md](docs/TEST_REPORT.md), and [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) for exact verified vs pending items.

## Quick Start (`local` profile — no Docker, no login required)

### Windows (PowerShell)
```powershell
.\start_novaos.ps1 -Port 2004
```
Opens the **3D Agent Core** directly in a full app window (with no login on `127.0.0.1`). Default port is `5173` if `-Port` is omitted. Or use `start_novaos.bat` / `./start_novaos.sh`.

- **3D Agent Core UI:** `http://127.0.0.1:2004` (or `5173`)
- **Backend API:** `http://127.0.0.1:8000` (`/health/live`, `/health/ready`, `/metrics`, `/api/status`, `/api/voice/status`)

## Nine Plug-in Specialist Agents
| # | Agent | Folder | Purpose |
|---|---|---|---|
| 1 | Chief of Staff | `backend/orchestration/chief_of_staff.py` | Natural-language planning (EN/HI/Hinglish), recipes, reports |
| 2 | Freelance Business Dev | `backend/agents/freelance/` | Upwork/Freelancer/Fiverr filtering, scam flags, proposals, tracker |
| 3 | Social Media Factory | `backend/agents/social_media/` | 7-day calendars, HTML-rendered posts/carousels, QA, Buffer draft |
| 4 | Deep Research | `backend/agents/research/` | Source verification, contradictions/gaps, PDF/DOCX/XLSX/CSV export |
| 5 | Resume & Career Docs | `backend/agents/resume/` | Master resume tailoring, strict fact validator, ATS DOCX/PDF |
| 6 | Private & Remote Jobs | `backend/agents/private_jobs/` | Deduplication, scam filter, H4 application package |
| 7 | Government Job Intel | `backend/agents/govt_jobs/` | 9 official boards, hash diff, code-based age/category eligibility |
| 8 | Lead Generation & CRM | `backend/agents/leads/` | 100+ messy row dedup, opt-out drafts (max 10/day), WhatsApp gate |
| 9 | Email Management | `backend/agents/email/` | Gmail/Outlook adapters, G2 injection guard, follow-up auto-stop |

**Media Studio (`backend/media/`):** 11-stage checkpointed reel pipeline (`9:16`, `1:1`, `16:9`) using FFmpeg, Pillow code-rendered frames, Piper/Windows SAPI TTS, procedural CC0 ambient audio, and 8 automated QA checks.

## Documentation
- [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) — Clean-machine local & Docker production setup
- [docs/API_SETUP_GUIDE.md](docs/API_SETUP_GUIDE.md) — Optional LLM & platform API keys and scopes
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System design, profiles, source-of-truth & security
- [docs/PLATFORM_ACCESS.md](docs/PLATFORM_ACCESS.md) — Platform terms & allowed access methods
- [docs/TEST_REPORT.md](docs/TEST_REPORT.md) — Verification evidence for Phases 0–15
- [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) — Honestly recorded gaps/untested items
- [docs/DECISIONS.md](docs/DECISIONS.md) — Key engineering decisions
- [AGENTS.md](AGENTS.md) — Repo conventions and hard rules

## Verification Commands
```powershell
.\.venv\Scripts\python.exe -m evals.runner
.\.venv\Scripts\ruff.exe check backend tests evals
.\.venv\Scripts\mypy.exe backend evals
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\pip-audit.exe -r requirements.lock
cd frontend; npm run lint; npm run typecheck; npm run build; npm audit --audit-level=high
```
