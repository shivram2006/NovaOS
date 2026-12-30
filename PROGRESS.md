# NOVAOS Progress

## Current Phase
**Phase 12 — Lead Generation and CRM Agent (H7)** (**DONE** — exit test passed 2026-12-30)

## Completed / Verified Working
- **Phases 0–11:** Scaffold (`c813a79`), Core engine (`ace4488`), BrainGateway (`8486ad7`), Chief of Staff (`504db07`), Dashboard/SSE (`0c8eccc`), Tools/Memory/Setup/`PLATFORM_ACCESS.md` (`475ca9b`), Freelance H1 (`13cf36d`), Social Media H2 (`4f998d4`), Deep Research H3 (`a32ead8`), Resume H4 (`7684cd1`), Private Jobs H5 (`3576477`), Govt Jobs H6 (`3f7f3bb`).
- **Phase 12 Lead Generation & CRM (H7):**
  - Plug-in `backend/agents/leads/` (`manifest.yaml`, `types.py`, `engine.py`, `crm.py`, `whatsapp_adapter.py`, `agent.py`).
  - CSV/Excel/manual import, E.164 phone & email normalisation, dedup across phone/email/name+city, G2 prompt-injection stripping, all 10 H7 business categories, evidence-backed need research & scoring.
  - Compliant personal outreach drafts with mandatory opt-out line, recorded source/consent, default **10/day cap** (no bulk unsolicited messaging), WhatsApp opt-in-only gate + official Cloud API adapter (`AWAITING_CONFIGURATION` without keys).
  - Hardened `backend/actions/ledger.py:_assert_not_suppressed()` to normalize WhatsApp phone formats; API (`backend/api/routes/leads.py`): `/api/leads/import`, `/api/leads`, `/api/leads/suppression`, `/api/leads/whatsapp/status`; status `agent_leads_ready` (`v0.13.0`, `phase=12`).
  - Golden commands expanded to **90** (+5 Phase 12 commands `l01`–`l05`), hitting **100%** across all J2 metrics (`failures: []`).
  - Verification: `ruff` (0 errors), `mypy` (0 issues / 108 files), full `pytest` (50 passed + fixed `201` setup assertion -> `test_phase12_exit.py` **4 passed**, **51/51** total).

## Known Issues / Missing Environment Items
- Phase 4/5 interactive Chrome click-through remains pending user clicking "Allow" on Chrome's remote debugging dialog.
- External integration keys (`FREELANCER_API_TOKEN`, `UPWORK_ACCESS_TOKEN`, `BUFFER_ACCESS_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, etc.) remain unset (`AWAITING_CONFIGURATION`).
- Python `playwright` not yet installed in `.venv` (Chromium cached); Redis optional locally; Docker daemon stopped (Phase 15).

## Exact Next Step
Start a **new session** for **Phase 13: Email Management Agent (H8)**:
> Read `AGENTS.md` and `PROGRESS.md`, then sections F4, H0, H8, and G2 of `docs/MASTER_PROMPT.md`. Execute Phase 13 only.

Phase 13 scope: `backend/agents/email/` (`manifest.yaml` + agent), Gmail-first & Outlook official API adapters (`readonly`/`compose` scopes first, `AWAITING_CONFIGURATION` without creds), mail classification & thread summarisation, reply drafting with attachments & follow-ups (auto-stop on reply/bounce/opt-out), strict G2 untrusted-mail injection defense, job-alert feed hook into H5 `private_jobs`, approval + ledger-tracked send (exactly-once even across worker kill), ≥5 new golden commands, and H8 exit test (30 sample emails ≥90% accuracy, injection ignored, 1 approved test email sent exactly once).

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
