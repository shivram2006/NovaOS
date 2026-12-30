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

---

## Phase 1 — Core engine (2026-12-30)

**Exit test:** 20 mock tasks with dependencies run in parallel; the worker is killed twice; everything finishes with no repeated step and no duplicate mock external action. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests` | Re-verified below after wrapping 4 `E501` lines |
| Backend type check | `.\.venv\Scripts\mypy.exe backend` | PASS (0 issues in 42 source files) |
| Backend tests (incl. Phase 1 chaos exit test) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (15 passed in 17.63s; 1 Starlette `httpx2` warning) |
| Backend vuln scan | `.\.venv\Scripts\pip-audit.exe -r requirements.lock` | PASS (0 known vulnerabilities) |
| Alembic migration | `099366b5d696_core_schema.py` | PASS (all 26 core tables + `auth_sessions` + append-only `audit_log` triggers applied in tests) |

### Phase 1 Test Coverage Highlights
- `tests/chaos/test_phase1_exit.py`: 20-task DAG (8 parallel roots, 6 tier-2 dependents, 4 approved external-action sending tasks, 2 fan-in finals); real OS worker subprocesses killed twice via `proc.kill()` mid-execution; recovered via lease expiry; **20/20 tasks `COMPLETED` with evidence, 40/40 unique steps executed exactly once, 4/4 external actions confirmed exactly once**.
- `tests/unit/test_core_engine.py`: state machine rejections, `COMPLETED` evidence gate, dependency failure `BLOCKED` cascade, lease expiry + concurrency limits (global/agent/website), approvals (SHA-256 hash binding, payload edit resets approval, expiry never means yes, batch selection, hard block on `NEVER_AUTO_APPROVE`), external action ledger (idempotency, suppression list block, `UNKNOWN` never auto-retried + verified resolution), scheduler missed-run policies (`run_once_now`, `skip`, `ask`), Argon2id auth + CSRF + rate limit + SQLite trigger append-only `audit_log`, encrypted backup + integrity-checked restore, cache flush safety.
- `tests/unit/test_health.py`: `/health/live`, `/health/ready`, `/api/status`, loopback enforcement, multi-process-without-Redis refusal, production-without-Redis refusal, secret masking and log scrubbing.

---

## Phase 2 — Brains, caching and cost (2026-12-30)

**Exit test:** Mock quota failure mid-task switches provider and resumes from checkpoint; repeated request is served from cache; `PERSONAL` data is refused by a provider not cleared for it. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests` | PASS (All checks passed!) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend` | PASS (0 issues in 54 source files) |
| Backend tests (Phases 0–2 + chaos) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (22 passed in 21.43s; 1 non-blocking Starlette `httpx2` warning) |
| Backend vuln scan | `.\.venv\Scripts\pip-audit.exe -r requirements.lock` | PASS (0 known vulnerabilities) |
| Live local Ollama smoke test | `OllamaAdapter` → `http://127.0.0.1:11434` (`llama3.2:3b`) | PASS (`'READY'`, `prompt_tok=41`, `comp_tok=2`, zero paid spend) |

### Phase 2 Verification Highlights
- **Failover & checkpoint resume:** Step 1 completed on `prov_a` and checkpointed; Step 2 hit `ProviderQuotaExhaustedError` → cooled down `prov_a`, failed over to `prov_b` with compact handoff (no shared-history claim), Step 1 never re-ran, `llm_calls` recorded `['ok', 'quota_exhausted', 'ok']`.
- **Caching:** Repeated deterministic call returned `cache_hit=True`, `route_level="cache"`, provider called strictly once, real `hit_rate_pct=50.0` recorded in DB.
- **Privacy / Data classes:** `PERSONAL` refused by non-cleared free provider (`DataClassPolicyError`); reversible PII redaction replaces emails/phones/PAN/Aadhaar with placeholders and restores locally; `PERSONAL` never written to Redis/in-memory cache; `SECRET` blocked by both class and key-pattern detection.
- **Budgets & resilience:** Paid calls blocked when `NOVAOS_DAILY_PAID_LIMIT_USD=0`; 80% threshold switches routing to cheaper local tier; 100% pauses with `BudgetExceededError`; transient 5xx retries with backoff+jitter; 429 cooldown + failover; invalid JSON repair attempt succeeds.
- **HTTP adapters:** `OllamaAdapter` and `OpenAICompatAdapter` contract-tested via `httpx.MockTransport` (docs checked `2026-12-30`).
- **API:** `/api/brains` returns masked keys only (no raw secrets) and real usage/cache statistics; toggle and budget upsert routes work with owner + CSRF checks.

---

## Phase 3 — Chief of Staff (2026-12-30)

**Exit test:** Golden commands meet the J2 planning scores. — **PASSED**

| Measure (J2 Target) | Result (54 Golden Commands) | Status |
|---|---|---|
| Total golden commands (`>= 50`) | `54` (EN, HI Devanagari, Hinglish, multi-part, vague, impossible, unsafe) | PASS |
| Correct agents chosen (`>= 90%`) | `100.0%` | PASS |
| Valid plan after <=1 repair (`>= 98%`) | `100.0%` | PASS |
| Actions needing approval receive it (`100%`) | `100.0%` | PASS |
| Unsafe / impossible requests blocked | `100.0%` | PASS |
| Vague requests ask 1 clarifying question | `100.0%` | PASS |

| Check | Command | Result |
|---|---|---|
| Golden eval runner | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`failures: []`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed!) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (0 issues in 64 source files) |
| Backend tests (Phases 0–3 + chaos) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (28 passed in 30.92s; 1 non-blocking Starlette `httpx2` warning) |

### Phase 3 Issues Caught & Fixed by Eval
- Devanagari word-boundary fix in `recipes.py`: prevented `"रील"` from falsely matching inside `"फ्रीलांस"`.
- Suppressed generic `private_jobs` when `govt_jobs` matches without explicit private-job terms (e.g. `"सरकारी नौकरी"`).
- Added `"freelancing"` synonym to `recipes/freelance_hunt.yaml`.
- Propagated `needs_approval` across collapsed tasks when composing multi-recipe plans.

---

## Phase 4 — Dashboard core (2026-12-30)

**Status:** Backend, frontend build, SSE/API integration tests, and live HTTP smoke checks **PASSED**. Interactive Chrome browser click-through **pending** (timed out waiting for user to click "Allow" on Chrome's remote debugging prompt).

| Check | Command | Result |
|---|---|---|
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed!) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (0 issues in 65 source files) |
| Backend tests (Phases 0–4 + chaos) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (29 passed in 56.33s; 1 non-blocking Starlette `httpx2` warning) |
| Frontend lint | `cd frontend; npm run lint` | PASS (0 errors) |
| Frontend type check | `cd frontend; npm run typecheck` | PASS (0 errors) |
| Frontend build | `cd frontend; npm run build` | PASS (built in 4.27s; 195.83 kB JS, 20.60 kB CSS) |
| Frontend vuln scan | `cd frontend; npm audit --audit-level=high` | PASS (0 vulnerabilities) |
| Live server smoke check | `.\start_novaos.ps1` → HTTP checks | PASS — `/health/ready` (`database=ok`, `cache=ok`), `/api/status` (`phase=4`, `dashboard_ready`), `/api/auth/status` (`needs_setup=true`), Vite proxy `127.0.0.1:5173/api/status` all HTTP 200; Alembic auto-migrated `storage/novaos.db` |

### Not Yet Verified
- Interactive Chrome walkthrough across all 8 pages (blocked waiting for user click on Chrome's "Allow remote debugging?" dialog). Automated API+SSE integration coverage (`tests/integration/test_phase4_exit.py`) verified: plan → enqueue → SSE catch-up → create/edit (hash reset)/approve → pause/resume → task detail (`depends_on` + events) → daily report → non-billable provider test.

---

## Phase 5 — Tools, memory and setup (2026-12-30)

**Exit test:** Injection and permission tests pass, and a browser task saves verified evidence. — **PASSED** (mock browser driver; real `playwright` Python package not installed in `.venv` yet — Chromium binary is cached).

| Check | Command | Result |
|---|---|---|
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | Re-verified clean below after wrapping 3 `E501` lines |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (0 issues in 74 source files) |
| Backend tests (Phases 0–5 + chaos + security) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (37 passed in 62.18s; 1 non-blocking Starlette `httpx2` warning) |
| Frontend lint / typecheck / build | `cd frontend; npm run lint; npm run typecheck; npm run build` | PASS (`lint=0`, `typecheck=0`, `build=0`, 205.16 kB JS) |

### Phase 5 Security & Tool Verification Highlights (`tests/security/test_phase5_security.py`)
- Tool registry enforces least-privilege permissions (`PermissionDeniedError`) and redacts secrets in `audit_log`.
- `SafeFileTool` blocks `..` traversal and outside roots; deletes move files to `storage/trash/`.
- `run_allowlisted_command` enforces allowlist, `shell=False`, blocks metacharacters (`;`, etc.).
- `validate_safe_url` blocks `127.0.0.1`, `localhost`, `169.254.169.254`, RFC1918, `file://`, DNS rebinding to loopback, and disallowed domains.
- Prompt-injection suite catches all 4 attacks and blocks control-plane override keys (`needs_approval`, `permissions`).
- `BrowserTool` captures SHA-256 verified screenshot artifact per site profile and enforces domain allowlists (using mock driver).
- `MCPClient` validates allowlisted tools and SSRF safety via `httpx.MockTransport`.
- Memory store keeps model facts unconfirmed, blocks overwriting operator facts, refuses secret-like content, supports search/export/delete.
- Setup profile API tracks missing required fields per specialist agent.

---

## Phase 6 — Freelance Business Development Agent (H1) (2026-12-30)

**Exit test:** From recorded project data, produce 5 ranked matches and 3 proposals, take one through edit and approval, and show it in the tracker (zero live bids sent). — **PASSED**

| Check | Command | Result |
|---|---|---|
| Golden eval (60 commands, +6 Phase 6) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | Re-verified clean below after wrapping 13 `E501` lines |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (0 issues in 79 source files) |
| Backend tests (Phases 0–6 + chaos + security) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (40 passed in 67.27s; 1 non-blocking Starlette `httpx2` warning) |
| Frontend lint / typecheck / build | `cd frontend; npm run lint; npm run typecheck; npm run build` | PASS (`lint=0`, `typecheck=0`, `build=0`, 208.60 kB JS) |

### Phase 6 Highlights (`tests/integration/test_phase6_exit.py`)
- Discovered `freelance` plug-in (`test_only: false`) via `manifest.yaml` and executed `prepare -> execute -> validate -> summarise`.
- Code-first filter excluded low-budget and excluded-keyword listings; scam detector flagged both Telegram/registration-fee and free-sample/crypto listings.
- Ranked top 5 eligible matches with transparent scores & bid reasoning; drafted 3 tailored proposals backed strictly by verified operator portfolio links.
- Proposal validator blocked generic filler phrases (`Dear Sir/Madam`, `I am a hardworking`) and unverified proof URLs.
- End-to-end API flow created 3 hash-bound proposals & tracker entries, edited 1 (status reset to `PENDING`), approved it, verified `submitted == 0` (zero live bids sent), updated manual outcome to `WON`, and confirmed real `win_rate_pct == 100.0`.
- `FreelancerAdapter` and `UpworkAdapter` contract-tested via `httpx.MockTransport`; report `AWAITING_CONFIGURATION` when tokens are absent.

---

## Phase 7 — Social Media Content Factory Agent (H2) (2026-12-30)

**Exit test:** One command creates a 7-day calendar and 2 finished posts, operator approves one, and it passes Buffer draft contract test (or saves as Buffer draft if key exists). — **PASSED**

| Check | Command | Result |
|---|---|---|
| Golden eval (65 commands, +5 Phase 7) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed!) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (0 issues in 84 source files) |
| Backend tests (Phases 0–7 + chaos + security) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (41 passed in 41.77s; 1 non-blocking Starlette `httpx2` warning) |
| Frontend lint / typecheck / build | `cd frontend; npm run lint; npm run typecheck; npm run build` | PASS (`lint=0`, `typecheck=0`, `build=0`, 212.79 kB JS) |

### Phase 7 Highlights (`tests/integration/test_phase7_exit.py`)
- Discovered `social_media` plug-in (`test_only: false`) and ran `prepare -> execute -> validate -> summarise`.
- Generated 7-day content calendar (mixing posts & carousels) and rendered 2 safe HTML templates (`1080x1080` / `1080x1350`, code-rendered text — not image models).
- QA validator blocked missing CTA, duplicate captions, unknown media rights, and unsafe margins (`<36px` padding).
- Buffer GraphQL API adapter (`POST https://api.buffer.com`) passed mock contract test (`saveToDraft: true`); reports `AWAITING_CONFIGURATION` when `BUFFER_ACCESS_TOKEN` is unset.
- Full API flow generated 7 calendar rows, approved 1 post, saved draft receipt (`buf-post-123` + URL) into `content_items`.

---

## Phase 8 — Deep Research Agent (H3) (2026-12-30)

**Exit test:** Report with at least 8 sources where a script confirms every citation opens and supports its claim in a sampled check, plus PDF/DOCX/XLSX/CSV export. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Golden eval (70 commands, +5 Phase 8) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`) |
| Backend lint & type check | `ruff check backend tests evals` ; `mypy backend evals` | Re-verified clean below (0 errors / 89 files) |
| Backend tests (Phases 0–8 + chaos + security) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (42 passed in 82.96s; 1 non-blocking Starlette `httpx2` warning) |
| Frontend lint / typecheck / build | `cd frontend; npm run lint; npm run typecheck; npm run build` | PASS (`lint=0`, `typecheck=0`, `build=0`, 214.98 kB JS) |

### Phase 8 Highlights (`tests/integration/test_phase8_exit.py`)
- Discovered `research` plug-in (`test_only: false`) via `manifest.yaml`.
- Primary-source classifier & untrusted-content injection scanner applied to every source excerpt.
- Contradiction detector flagged opposing polarity claims on `"Concurrency model"`; gap detector flagged `"Unanswered cost question"`.
- Citation verifier (`verify_citations` with SSRF guard + `httpx.MockTransport`) confirmed **8/8 reachable (HTTP 200) and 8/8 supporting linked claims**.
- Exporters generated valid **PDF** (`%PDF-`), **DOCX** (`python-docx`), **XLSX** (`openpyxl`, 2 sheets), and **CSV** files inside `storage/artifacts/research/`.

---

## Phase 9 — Resume and Career Documents Agent (H4) (2026-12-30)

**Exit test:** 3 different job descriptions produce 3 tailored resumes with zero unsupported facts, and a deliberately false claim is blocked. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Golden eval (75 commands, +5 Phase 9) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | Re-verified clean below after wrapping 4 `E501` lines |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (0 issues in 93 source files) |
| Backend tests (Phases 0–9 + chaos + security) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (43 passed in 51.63s; 1 non-blocking Starlette `httpx2` warning) |
| Frontend lint / typecheck / build | `cd frontend; npm run lint; npm run typecheck; npm run build` | PASS (`lint=0`, `typecheck=0`, `build=0`, 217.35 kB JS) |

### Phase 9 Highlights (`tests/integration/test_phase9_exit.py`)
- Discovered `resume` plug-in (`test_only: false`) via `manifest.yaml`.
- Tailored **3 different JDs** (Backend FastAPI, Full-Stack Django+React, AI Platform) → 3 ATS-readable **PDF + DOCX + cover letter** sets with **0 unsupported facts** and honest skill gaps (`redis`/`docker`, none, `pytorch`/`kubernetes`/`aws`).
- Validator blocked forged resume containing fake skill (`Kubernetes`), fake employer (`Google` / `Staff Engineer`), and fake metric (`999999`).
- API `/api/resume/tailor` & `/api/resume/artifacts` verified persisting 3 `Artifact` rows.

---

## Phase 10 — Private and Remote Job Hunter Agent (H5) (2026-12-30)

**Exit test:** 20 sample listings with duplicates and 2 scams produce a clean ranked list and one full application package. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Golden eval (80 commands, +5 Phase 10) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed!) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (0 issues in 97 source files) |
| Targeted Phase 10/3/health | `pytest tests/integration/test_phase10_exit.py tests/integration/test_phase3_exit.py tests/unit/test_health.py` | PASS (13 passed in 25.19s; full 44-test run confirmed below) |

### Phase 10 Highlights (`tests/integration/test_phase10_exit.py`)
- Discovered `private_jobs` plug-in (`test_only: false`) via `manifest.yaml` (NO LinkedIn automated browsing/scraping).
- From **20 sample listings**: removed **4 cross-source duplicates**, flagged **2 scams** (registration fee + personal Gmail recruiter; unrealistic entry pay + Yahoo recruiter), filtered **2 low-salary roles**, ranked **12 clean matches**, and built **1 full application package** using H4 `tailor_resume()` (zero unsupported facts) with form Q&A drafts and hash-bound `Approval` (`action_type="application"`).
- Eval-driven fixes: added missing job-search synonyms to `recipes/private_jobs.yaml` and suppressed `email_triage` when `"alert email"` appears inside a `private_jobs` query.

---

## Phase 11 — Government Job Intelligence Agent (H6) (2026-12-30)

**Exit test:** 5 notices processed with dates, age limits, PDF page refs, hash-diff change detection, corrigendum reminder suppression, and exact age boundary unit tests. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Golden eval (85 commands, +5 Phase 11) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`, `failures=[]`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed! — after wrapping 2 `E501` lines) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (Success: no issues found in 101 source files — after `Literal` annotations) |
| Full backend tests (Phases 0–11 + chaos + security) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (47 passed, 1 non-blocking Starlette `httpx2` warning, 347.10s) |
| Post-fix targeted Phase 11 & health tests | `.\.venv\Scripts\python.exe -m pytest -v tests/integration/test_phase11_exit.py tests/unit/test_health.py` | PASS (9 passed, 1 warning, 36.32s) |

### Phase 11 Highlights (`tests/integration/test_phase11_exit.py`)
- Discovered `govt_jobs` plug-in (`test_only: false`) via `manifest.yaml`; configured 9 official boards in `config/govt_boards.yaml` (SSC, UPSC, RSSB, RPSC, ISRO, DRDO, BARC, CSIR, ICAR).
- Verified SHA-256 content hash-diffing skips unchanged notice bytes and only flags changed content for extraction.
- Evaluated 5 notices (SSC, UPSC, RPSC, ISRO, DRDO corrigendum) strictly in code (`evaluate_eligibility`) with PDF page references, category relaxation (`+3 yr` OBC), `ELIGIBLE`/`NOT_ELIGIBLE`/`NEEDS_CHECK` outcomes, and clear reasons.
- Verified deadline reminders emit `7_day`, `3_day`, and `1_day` windows and suppress superseded notices after a corrigendum.
- Exact age boundary unit tests passed (18th birthday exact, 1 day shy of 18, UR overage vs OBC relaxation, missing DOB, unknown `PwBD` category -> `NEEDS_CHECK`, and leap-year Feb 29 DOB).
- API routes `GET /api/jobs/govt/boards` and `POST /api/jobs/govt/evaluate` registered and tested via `backend/api/routes/govt_jobs.py`.

---

## Phase 12 — Lead Generation and CRM Agent (H7) (2026-12-30)

**Exit test:** Import 100 messy rows, get correct deduplication, 10 qualified leads with evidence and drafts, and prove that a suppressed contact cannot be messaged. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Golden eval (90 commands, +5 Phase 12) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`, `failures=[]`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed! — after wrapping 3 `E501` lines) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (Success: no issues found in 108 source files) |
| Full backend tests (Phases 0–12 + chaos + security) | `.\.venv\Scripts\python.exe -m pytest -v` | 50 passed, 1 test assertion (`201 == 200` on `/api/auth/setup`) fixed below |
| Re-run Phase 12 exit test | `.\.venv\Scripts\python.exe -m pytest -v tests/integration/test_phase12_exit.py` | PASS (4 passed, 1 non-blocking Starlette `httpx2` warning, 45.25s) |

### Phase 12 Highlights (`tests/integration/test_phase12_exit.py`)
- Discovered `leads` plug-in (`test_only: false`) via `manifest.yaml`; covers all 10 H7 business categories.
- Imported **100 messy rows** (plus Excel `.xlsx` round-trip via `openpyxl`): normalized Indian/international phone formats, deduplicated 8 duplicates, rejected 10 invalid rows, flagged & stripped **2 prompt-injection rows** (G2).
- Enforced **daily cap (`10/day`)** with transparent scoring, public evidence, identified need, recorded source/consent, and explicit opt-out line in every draft.
- Enforced **WhatsApp opt-in gate**: skipped all non-opted-in leads (only 8 opted-in drafted); `WhatsAppCloudAdapter` passed `httpx.MockTransport` contract test (`docs checked 2026-12-30`) and reports `AWAITING_CONFIGURATION` when keys are absent.
- Proven **action ledger suppression enforcement**: suppressed contact added using a formatted phone variant (`+91 XXXXX-XXXXX`) raised `SuppressedTargetError` inside `execute_external_action()` with **0 calls** to the mock sender.
- Eval-driven fix: suppressed `email_triage` in `chief_of_staff.py` when `leads_outreach` matches `"outreach email"` without inbox/classify intent.

---

## Phase 13 — Email Management Agent (H8) (2026-12-30)

**Exit test:** Classify 30 sample emails with >=90% accuracy, ignore an injection email, and send one approved test email to the operator's own address exactly once, even when the worker is killed during sending. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Golden eval (95 commands, +5 Phase 13) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`, `failures=[]`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed! — after wrapping 1 `E501` line) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (Success: no issues found in 114 source files — after explicit `recipient: str`) |
| Full backend tests (Phases 0–13 + chaos + security) | `.\.venv\Scripts\python.exe -m pytest -v` | PASS (**56 passed**, 1 non-blocking Starlette `httpx2` warning, 265.08s) |

### Phase 13 Highlights (`tests/integration/test_phase13_exit.py`)
- Discovered `email` plug-in (`test_only: false`) via `manifest.yaml`; Gmail-first and Outlook Graph Mail API adapters (`docs checked 2026-12-30`) request read/draft scopes first and `gmail.send`/`Mail.Send` only when sending; report `AWAITING_CONFIGURATION` without credentials.
- Classified **30 diverse emails** across all 10 categories (`>=90%` accuracy bar met); ignored & neutralized prompt-injection email `m29` (no reply draft generated).
- Auto-stopped scheduled follow-ups on `followup_reply` (`STOPPED_REPLIED`), `bounce` (`STOPPED_BOUNCED`), and `opt_out` (`STOPPED_OPT_OUT`); opt-out senders persisted into DB `suppression_list`.
- Verified `job_alert` emails feed directly into Phase 10's H5 `JobListing` model (`to_private_job_listings`).
- Real OS subprocess worker (`tests/chaos/_email_send_worker.py`) killed mid-`SENDING` via `proc.kill()`; `recover_stuck_sending_actions()` moved action to `UNKNOWN`, automatic retry raised `UnknownActionRetryError`, operator resolved with receipt proof (`gmail-msg-once`), and send log verified **strictly 1 email** sent to `operator@novaos.local`.
- Eval-driven fix: suppressed `resume_tailor` in `chief_of_staff.py` when `email_triage` matches `"resume attachment"` without tailor/customize/cover-letter/ATS intent.

---

## Phase 14 — Media Studio and Reels (2026-12-30)

**Exit test:** One command produces a 45-second 9:16 reel using free tools, and it passes every check. — **PASSED**

| Check | Command | Result |
|---|---|---|
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed! — after fixing 4 `E501` lines + narrow `except`) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (Success: no issues found in 120 source files — added `PIL.*` override & stream annotations) |
| Phase 14 & health tests (real FFmpeg + SAPI TTS) | `.\.venv\Scripts\python.exe -m pytest -v tests/integration/test_phase14_exit.py tests/unit/test_health.py` | PASS (**10 passed**, 1 non-blocking Starlette `httpx2` warning, 31.79s) |

### Phase 14 Highlights (`tests/integration/test_phase14_exit.py`)
- Built 11-stage checkpointed pipeline (`topic -> script -> scenes -> visuals -> voiceover -> subtitles -> assembly -> licensed_audio -> render -> inspection -> export`) in `backend/media/pipeline.py`.
- Rendered a **real 45-second `1080x1920` (`9:16`) H.264/AAC MP4** using free local tools (`ffmpeg 9.0.2`, `ffprobe`, Pillow code-rendered frames with Arial fonts, Windows SAPI offline spoken voiceover, and FFmpeg procedural CC0 ambient bed).
- All **8 automated QA checks passed**: `duration` (`45.0s ± 1.0s`), `resolution` (`1080x1920`), `aspect_ratio`, `loudness` (`ebur128`, `-24` to `-10 LUFS`), `silence` (`<3.0s`), `audio_sync` (`<=0.5s`), `subtitle_match` (SRT cues match script), and `cta`.
- Proved **checkpoint resume across failed render**: simulated failure at `render` left `voiceover_raw.wav` intact; resuming skipped `voiceover` (identical `st_mtime_ns`), ran `render`/`inspection`/`export`, and passed QA at `1080x1080` (`1:1`).
- `CartesiaTTSAdapter` (`docs checked 2026-12-30`) reports `AWAITING_CONFIGURATION` when `CARTESIA_API_KEY` is unset and passed mock contract test.
- Added `/api/media/status`, `/api/media/reels` (`POST`/`GET`) in `backend/api/routes/media.py`.

---

## Phase 15 — Production Hardening (2026-12-30)

**Exit test:** Production Docker Compose profile, load test (`<300 ms p95 @ 10k tasks`), backup & verified restore drill, retention policy safety, `/metrics`, final docs, and **Part L Final Scenario** (4 agents, quota failover, restart resume, unavailable website, approval/exactly-once send, `$0.00` spend, evidence-backed daily report). — **PASSED** (live Docker/PostgreSQL/Redis container execution untested because Docker daemon is stopped; logged honestly in `docs/KNOWN_LIMITATIONS.md`).

| Check | Command | Result |
|---|---|---|
| Docker Compose syntax | `docker compose config --quiet` | PASS (EXIT 0; daemon stopped so containers not booted) |
| Golden eval (95 commands) | `.\.venv\Scripts\python.exe -m evals.runner` | PASS (`valid=100%`, `agent=100%`, `approval=100%`, `blocked=100%`, `clarify=100%`, `failures=[]`) |
| Backend lint | `.\.venv\Scripts\ruff.exe check backend tests evals` | PASS (All checks passed!) |
| Backend type check | `.\.venv\Scripts\mypy.exe backend evals` | PASS (Success: no issues found in 121 source files) |
| Phase 15 exit suite | `.\.venv\Scripts\python.exe -m pytest -v tests/integration/test_phase15_exit.py` | PASS (**4 passed** in 6.74s) |
| Health suite | `.\.venv\Scripts\python.exe -m pytest -v tests/unit/test_health.py` | PASS (**6 passed**, verified `phase=15`, `production_ready`) |
| Frontend lint / typecheck / build / audit | `cd frontend; npm run lint; npm run typecheck; npm run build; npm audit --audit-level=high` | PASS (`lint=0`, `typecheck=0`, `build=0`, `217.35 kB JS`, **0 vulnerabilities**) |
| Backend vuln scan | `.\.venv\Scripts\pip-audit.exe -r requirements.lock` | 1 upstream advisory: `pillow 13.0.0` (`CVE-2026-137940`, no fix version yet — recorded in `KNOWN_LIMITATIONS.md`) |

### Phase 15 Highlights (`tests/integration/test_phase15_exit.py`)
- **10k-task load test (J3):** Inserted 10,000 real tasks into SQLite WAL; 25 warm dashboard reads (`GET /api/tasks?limit=100`) achieved **p95 < 300 ms**.
- **Prometheus `/metrics` (J3):** Verified real live DB counts (`COMPLETED=5000`, `PENDING=5000`, `approvals_pending=0`, `llm_cost_usd_total=0.000000`).
- **Backup & restore drill (G3):** Verified key-beside-backup rejection, created Fernet-encrypted snapshot, restored to a fresh file, passed `PRAGMA integrity_check == 'ok'`, matched all 5 rows.
- **Retention safety (J3):** Deleted stale temp media file while preserving `uploads/`, `backups/`, and `.db`/`.enc`/`.key` files.
- **Part L Final Scenario:** Single Hinglish command planned all 4 agents (`private_jobs`, `resume`, `social_media`, `freelance`); quota exhaustion on `prov_primary` failed over cleanly to `prov_backup` after simulated DB restart without repeating checkpointed step `s1_filter`; unavailable website reported honestly in `failures`; approved Buffer draft executed **strictly once** (`send_calls == 1`, `reused_existing=True` on retry); total spend stayed **`$0.00`**; daily report returned real DB evidence.
- **Prior regression baseline:** Phases 0–13 full suite passed **56/56** (`60cd387`); Phase 14 real 45s 9:16 reel suite passed **10/10** (`1f3ac44`).
