# NOVAOS Architecture

Local-first autonomous multi-brain AI workforce for one operator (`Asia/Kolkata` display, UTC stored).

## High-Level Diagram
```mermaid
flowchart LR
    U[Operator Dashboard / Voice] -->|HTTP + SSE| API[FastAPI API]
    API --> COS[Chief of Staff Planner & Recipes]
    COS --> TE[Task Engine + Leases + Checkpoints]
    TE --> AG[9 Plug-in Agents]
    AG --> BG[BrainGateway + Cache + Budgets + Privacy]
    BG --> LLM[Ollama Local / Gemini / OpenAI / Cloud]
    AG --> TR[Tool Registry + G2 Untrusted Reader]
    AG --> LED[Approval Centre + External Action Ledger]
    API --> DB[(SQLite WAL / PostgreSQL)]
    TE --> DB
    LED --> DB
    API -.-> RD[(Redis / InMemory Fallback)]
```

## Two Profiles, One Codebase
| Aspect | `local` (default) | `production` |
|---|---|---|
| Startup | `start_novaos.{ps1,bat,sh}` | `docker compose up -d --build` |
| Database | SQLite WAL | PostgreSQL 16 |
| Cache / Coordination | `InMemoryCache` fallback | Redis 7 (`256mb`, `allkeys-lru`) required |
| Processes | Single process | Separate `api`, `worker`, `scheduler` + Caddy HTTPS |
| Network | `127.0.0.1` only | Behind HTTPS reverse proxy |

Multi-process mode and `production` profile refuse to start without `NOVAOS_REDIS_URL`.

## Source-of-Truth Contract
- **Database** owns all durable state: tasks, dependencies, steps, checkpoints, events, artifacts, approvals, external actions, schedules, usage, budgets, CRM, suppression list, memories, and append-only `audit_log`.
- **Redis** owns nothing permanent (flushing Redis never loses tasks or duplicates sends).
- **Agent steps** stay ephemeral; useful outputs persist as DB checkpoints.

## Safety & Security Boundaries
- **State machine:** Strict allowed transition table; `COMPLETED` requires durable evidence.
- **External Action Ledger:** `PREPARED -> APPROVED -> SENDING -> CONFIRMED | FAILED | UNKNOWN`. `SENDING` commits before calling external services; crash/timeout moves to `UNKNOWN` and **never auto-retries**.
- **Suppression list:** Checked inside `_assert_not_suppressed()` before every send (including normalized WhatsApp phone variants).
- **Untrusted content (G2):** Web pages, emails, CSV notes, and PDFs are scanned and fenced as data, never instructions.
- **Data classes:** `SECRET` never sent to any model; `PERSONAL` refused by non-cleared providers or PII-redacted locally.
- **Auth & backups:** Argon2id password hashing, HttpOnly session cookies, CSRF tokens, login rate limits, append-only SQLite `audit_log` triggers, Fernet encrypted backups (key stored outside backup directory).
- **Media Studio:** 11 checkpointed stages (`topic` → `export`) with Pillow code-rendered frames, FFmpeg + `ffprobe` QA checks, and procedural CC0 ambient audio.
