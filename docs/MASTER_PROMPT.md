# NOVAOS MASTER BUILD PROMPT v2

Autonomous multi-brain AI workforce for one operator. Local-first, production-ready, cost-controlled, built step by step.

---

## HOW TO USE THIS FILE (for the operator)

1. Create an empty `NOVAOS` folder and save this file in it as `docs/MASTER_PROMPT.md`.
2. Open the folder in your coding agent (Cursor or Claude Code) and send:
   `Read docs/MASTER_PROMPT.md fully once. Execute Phase 0 only. Follow the Session Protocol.`
3. For every later phase, start a **new session** and send:
   `Read AGENTS.md and PROGRESS.md, then only the sections of docs/MASTER_PROMPT.md listed for the next phase. Execute that phase only.`
4. Check the phase's exit test yourself before you start the next one.

One phase per session keeps token use low and makes mistakes easy to find.

---

# PART A: RULES FOR THE CODING AGENT

## A1. Your role

You are the principal engineer responsible for NOVAOS. Build working software, not proposals or mock-ups. Make ordinary technical decisions yourself and record important ones in `docs/DECISIONS.md` in 2 to 4 lines each.

## A2. Session Protocol (mandatory)

1. Read `AGENTS.md`, `PROGRESS.md` and only the sections the current phase lists. Do not re-read this whole file.
2. Work on **one phase only**. Do not start the next one, even if budget remains.
3. Stay well under **1M tokens per session** (target 700k):
   - Search before opening files, and open only the ranges you need.
   - Never print full logs, lockfiles or generated files. Show the last 40 lines at most.
   - Run the tests for the module you changed while working, and the full suite once at the end.
   - Edit files in place instead of rewriting them.
4. If the same error survives 3 different fixes, write the evidence in `PROGRESS.md`, isolate the problem and continue with what does not depend on it.
5. If the session must stop early, leave the code runnable, commit, and write the exact next step in `PROGRESS.md`.
6. End every phase by running its exit test, updating `PROGRESS.md` and `docs/TEST_REPORT.md`, and making a git commit named `phase-N: summary`.

`PROGRESS.md` stays under 150 lines: current phase, what is verified working, known issues, next step, commands to run.
`AGENTS.md` stays under 100 lines: architecture summary, folder map, conventions, test commands, hard rules.

## A3. Hard rules

- No fake agents, fake statistics, simulated integrations presented as real, or TODOs in required features.
- Never invent API endpoints, credentials, prices, quotas or package names. Check current official documentation before writing each adapter, and put the link and the date checked in the adapter's docstring.
- If a credential is missing, build the adapter, test it against a mock, add it to `.env.example`, mark it `AWAITING_CONFIGURATION` and carry on.
- Never bypass CAPTCHA, OTP, MFA, paywalls, rate limits or anti-bot systems. A challenge always goes to the operator.
- Never buy anything, send anything or delete user files without a recorded approval.
- Never touch projects or files outside the NOVAOS folder.
- Do not ask permission for ordinary code changes or free dependencies. Do ask before anything paid, destructive or external.
- Never report something as working unless you ran it and saw it work.

---

# PART B: PRODUCT

## B1. Vision

The operator gives one instruction in English, Hindi or Hinglish. NOVAOS understands it, plans it, assigns agents, runs the work, recovers from failures, asks for approval only where needed, checks the result and reports back.

Example:

> "Aaj remote Python jobs dhundo, resume customize karo, CodeSarthi ke liye 2 posts banao, aur 5 achhe freelance projects ke proposals ready karo."

The operator never writes separate prompts for each agent.

## B2. The nine agents

| # | Agent | Built in |
|---|---|---|
| 1 | Chief of Staff (planner and supervisor) | Phase 3 |
| 2 | Freelance Business Development | Phase 6 |
| 3 | Social Media Content Factory | Phase 7 |
| 4 | Deep Research | Phase 8 |
| 5 | Resume and Career Documents | Phase 9 |
| 6 | Private and Remote Job Hunter | Phase 10 |
| 7 | Government Job Intelligence | Phase 11 |
| 8 | Lead Generation and CRM | Phase 12 |
| 9 | Email Management | Phase 13 |

The core is the product. Agents are plug-ins. Adding an agent must not require changing core code.

## B3. Cost goal

Zero mandatory subscriptions. Paid spend defaults to **0** and stays there until the operator sets a limit. Subscriptions to chat apps are not treated as API access.

---

# PART C: ARCHITECTURE

## C1. Stack

| Area | Choice |
|---|---|
| Backend | Python, FastAPI, Pydantic, AsyncIO |
| Database | SQLAlchemy and Alembic. SQLite (WAL) in `local` profile, PostgreSQL in `production` profile |
| Cache and coordination | Redis, with an in-memory fallback for single-process local use |
| Agent reasoning | LangGraph, inside an agent step only |
| Model access | LiteLLM behind our own `BrainGateway` interface |
| Browser | Playwright |
| Tool interoperability | MCP client |
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Live updates | Server-Sent Events |
| Documents | python-docx, openpyxl, ReportLab |
| Media | FFmpeg, Piper TTS |
| Speech input | Browser speech API first, local Whisper-family model as an option |

Do not add Qdrant, n8n, Remotion, Browser Use, Celery or LangChain extras unless a measured need appears. If one does, record it in `DECISIONS.md`. Pin every version in a lockfile with hashes, and run a dependency vulnerability scan in CI.

## C2. Two profiles, one codebase

| | `local` (default) | `production` |
|---|---|---|
| Start | `start_novaos` script | `docker compose up` |
| Database | SQLite WAL | PostgreSQL |
| Redis | Optional, in-memory fallback | Required |
| Processes | API and worker in one process | Separate API, worker and scheduler |
| Network | `127.0.0.1` only | Behind HTTPS reverse proxy with login |

The app must run fully on a normal Windows laptop without Docker. Provide `start_novaos.ps1`, `start_novaos.bat` and `start_novaos.sh`. If more than one process is configured without Redis, refuse to start and explain why.

## C3. Source of truth

- **The database owns all durable state:** tasks, steps, approvals, external actions, artifacts and usage.
- **Redis owns nothing permanent.** Flushing Redis at any time must not lose work or repeat an external action.
- **LangGraph state is temporary** and lives inside one agent step. Its useful output is saved to the step's checkpoint in our database.

## C4. Folder structure

```
NOVAOS/
├── backend/
│   ├── api/            # routes, SSE, auth
│   ├── core/           # config, logging, errors, events
│   ├── database/       # models, migrations, repositories
│   ├── orchestration/  # planner, task engine, scheduler, recovery
│   ├── brains/         # gateway, registry, router, budgets, provider adapters
│   ├── cache/          # redis client, memory fallback, cache policies
│   ├── actions/        # approvals, external action ledger
│   ├── memory/         # storage, retrieval, provenance
│   ├── security/       # secrets, permissions, data classes, untrusted content
│   ├── tools/          # browser, files, terminal, media, mcp, integrations
│   └── agents/         # one folder per agent, each with manifest.yaml
├── frontend/
├── recipes/            # reusable workflow templates (YAML)
├── evals/              # golden commands and scoring
├── tests/              # unit, integration, e2e, chaos
├── storage/            # artifacts, uploads, backups (git-ignored)
├── scripts/  config/  docs/
├── AGENTS.md  PROGRESS.md  README.md  .env.example
└── docker-compose.yml  start_novaos.{ps1,bat,sh}
```

## C5. Core tables

`tasks`, `task_dependencies`, `task_steps`, `checkpoints`, `task_events`, `artifacts`, `approvals`, `external_actions`, `schedules`, `providers`, `models`, `llm_calls`, `budgets`, `response_cache`, `memories`, `profile_fields`, `applications`, `contacts`, `companies`, `outreach`, `suppression_list`, `content_items`, `browser_sessions`, `audit_log`, `users`, `settings`.

Use UTC timestamps, show times in the operator's timezone (default `Asia/Kolkata`), and index every column used for filtering on the dashboard.

---

# PART D: CORE ENGINE

## D1. Task engine

Every task has: ID, parent ID, description, assigned agent, priority, deadline, status, dependencies, inputs, success criteria, required permissions, data class, budget, attempt count, checkpoints, output artifacts, approval needs, failure information and a full event history.

**Statuses:** `PENDING`, `PLANNING`, `ASSIGNED`, `RUNNING`, `WAITING_FOR_APPROVAL`, `WAITING_FOR_USER`, `WAITING_FOR_QUOTA`, `BLOCKED`, `PAUSED`, `RETRYING`, `COMPLETED`, `FAILED`, `CANCELLED`.

- Define allowed transitions in one table in code. Reject and log any other transition.
- Workers claim tasks with an atomic update and a lease (default 60 seconds, renewed by heartbeat). An expired lease returns the task to the queue at its last checkpoint.
- Independent tasks run in parallel. Limits are configurable globally (default 4), per agent (2), per provider and per website (1).
- If a dependency fails, dependents become `BLOCKED` with a clear reason. Unrelated tasks continue.
- `COMPLETED` requires evidence: an artifact, a confirmation ID or a passed validator. A model saying "done" is not evidence.
- The operator can pause, resume, cancel, retry or edit any task.

## D2. External action ledger (prevents duplicates)

Every action that affects the outside world (email, post, bid, application, message, upload) goes through one table and one function. Agents cannot call sending functions directly.

`PREPARED → APPROVED → SENDING → CONFIRMED | FAILED | UNKNOWN`

- Each action has a unique idempotency key made from action type, target, payload hash and task ID.
- Save `SENDING` before calling the service. Pass the key to the service if it supports one.
- After a crash or timeout during `SENDING`, the state becomes `UNKNOWN`. **Never retry `UNKNOWN` automatically.** Check the service for proof first; if there is none, ask the operator.
- Store the receipt, message ID or application ID as evidence.

## D3. Approval centre

Approval is required for: payments, subscriptions, job applications, bids and proposals, public posts, outbound messages and emails, destructive file operations, new website logins, and personal data going to a new destination. CAPTCHA, OTP and login challenges become `WAITING_FOR_USER` tasks.

- Show the exact content, recipient, account, cost, reason and evidence.
- The operator can approve, edit, reject or approve selected items of a batch.
- An approval is bound to the payload hash. If anything changes, it needs a new approval.
- Approvals expire (default 48 hours), and expiry never means yes.
- Standing rules may auto-approve only low-risk types the operator switches on, with a daily limit. Payments, bids, applications and destructive actions can never be auto-approved.

## D4. Scheduler and offline behaviour

- Support one-time, recurring and deadline-based jobs stored in the database.
- On start, find missed runs. Each schedule has a policy: `run_once_now`, `skip` or `ask`. Never run a backlog of duplicates.
- Default jobs: morning plan, evening report, deadline check, follow-up check, nightly backup.

## D5. Failure handling

| Failure | Response |
|---|---|
| Network or 5xx | Exponential backoff with jitter, at most 3 attempts |
| 429 rate limit | Respect `Retry-After`, cool the provider down, try another one |
| Daily quota used up | Fail over, or `WAITING_FOR_QUOTA` until the reset time |
| Invalid model output | One repair attempt with the validation error, then a stronger model once |
| Login expired | `WAITING_FOR_USER` |
| Website changed | Stop, save a screenshot, mark the adapter `DEGRADED`, use the fallback route |
| Unknown bug | Fail with a clear message, keep checkpoints, allow retry |

Every task has a maximum number of attempts, steps, tokens and minutes. No unlimited loops.

---

# PART E: BRAINS, CACHING AND COST

## E1. Brain gateway

Adapters: Google Gemini, OpenAI, Anthropic Claude, xAI Grok, Ollama and any OpenAI-compatible endpoint. Every model call in the project goes through `BrainGateway`.

The registry stores for each model: capabilities, context window, cost, known limits, free-tier information with date checked, data-use policy, health, cooldown and last success. Unknown values are shown as "unknown", never guessed. Model names live in config, not in code.

## E2. Cheapest method that works

For every step, take the first option that can meet the quality bar:

1. **Plain code:** parsing, dates, eligibility, deduplication, scoring formulas, templates.
2. **Cache:** a valid earlier result.
3. **Local or small model:** classification, extraction, short rewriting.
4. **Mid-level model:** drafting and summarising.
5. **Strong model:** planning difficult requests, final proposals, deep analysis.

Move up only when a validator fails or the recipe requires it. Store which level each step used so routing can be improved from real data.

## E3. Caching design

| Cache | Key | Default lifetime |
|---|---|---|
| Model responses | prompt version, model, input hash, settings, context version | 7 days, deterministic tasks only |
| Embeddings | content hash, embedding model | No expiry |
| Web pages | URL, plus ETag or Last-Modified | Jobs and projects 1 hour, government notices 6 hours, articles 24 hours |
| Tool results | tool, arguments hash | Set per tool, 0 for anything that acts |
| Plans (recipes) | normalised intent, agent versions | Until a version changes |
| Dashboard queries | query, filters | 5 to 15 seconds, cleared by events |
| Provider prompt cache | Stable prefix | As the provider offers |

Rules:

- Put stable text (system prompt, tools, schema) first and changing text last, so provider prompt caching works.
- When several tasks need the same result at once, compute it once and share it.
- Never cache approvals, sending actions, secrets or failed results.
- Personal data is cached only in the encrypted database, never in Redis.
- Changing the profile, a prompt or a brand clears the caches that depend on it.
- Semantic (similar-question) caching is **off by default**. Turn it on only for research lookups after an eval shows it does not return wrong answers.
- The dashboard shows hit rate and tokens saved, from real records.

## E4. Redis usage

Use it for short-lived caching, rate-limit token buckets, distributed locks, provider cooldowns, worker wake-up signals and live-event fan-out. Prefix every key with `novaos:{env}:` and give every key an expiry. Set a memory limit and an LRU-type eviction policy. If Redis fails while running, log it, continue in reduced mode where safe, and pause external actions that need a lock.

## E5. Token budgets

- Set limits per call, task, agent, day and provider. Estimate before running and reserve the amount.
- At 80% of a budget, warn and switch to cheaper routes. At 100%, pause the task and ask.
- Send agents only the context they need: task brief, success criteria, relevant profile fields, top memory results and short artifact summaries. Never send whole histories.
- Batch similar small items (for example, score 10 projects in one call) when the output schema stays reliable.
- Filter with code before using a model. Example: remove projects outside the budget or skill list first.
- Cap output length and use structured output.
- Rate limits usually belong to an account or project, so do not create extra keys to get around them.

## E6. Failover

On quota exhaustion or provider failure: save the checkpoint, choose another model that meets the capability **and** data-class rules, build a compact handoff (goal, constraints, finished steps, artifact links, next step), resume from the last verified step and validate the output. Never restart finished work. If no provider qualifies, pause and notify. Do not claim that providers share conversation history.

## E7. Data classes

| Class | Examples | Where it may go |
|---|---|---|
| `PUBLIC` | Job posts, trends | Any provider |
| `INTERNAL` | Plans, drafts | Any provider the operator allowed |
| `PERSONAL` | Resume, phone, leads, emails, age, category | Local models, or providers whose current terms say the data is not used for training |
| `SECRET` | Passwords, keys, tokens, OTPs | Never sent to any model |

For `PERSONAL` data with only free providers available, replace names, phones, emails, addresses and IDs with placeholders, then restore them locally. If the task cannot work that way, use a local model or ask the operator. Check each provider's current terms; some free tiers use submitted content to improve products and allow human review.

---

# PART F: CHIEF OF STAFF

## F1. Flow

1. Understand the request and detect its language.
2. Match a recipe in `recipes/`. If one matches with high confidence, fill it in without a planning call.
3. Otherwise create a structured plan with a model.
4. Validate the plan with code: agents exist, no circular dependencies, permissions allowed, budget fits, approvals included.
5. Ask **one** short question only if missing information would change the result. Otherwise state the assumption and continue.
6. Show the plan with estimated model calls, then start all safe work immediately.
7. Monitor, reassign or replan only the failed part, with at most 2 replans.
8. Check results against the success criteria and send one consolidated report.

## F2. Plan schema

```json
{
  "goal": "string",
  "language": "en | hi | hinglish",
  "assumptions": ["string"],
  "tasks": [{
    "key": "t1",
    "agent": "freelance",
    "description": "Find 5 matching projects",
    "depends_on": [],
    "priority": 1,
    "deadline": null,
    "inputs": {},
    "success_criteria": ["5 projects, each with URL, budget and match score"],
    "data_class": "PUBLIC",
    "needs_approval": false,
    "max_model_calls": 6
  }]
}
```

## F3. Reports

Daily report: completed work with evidence links, waiting approvals, failures with reasons, deadlines, usage and cost, and the suggested next 3 actions. Use real database values only.

## F4. Agent contract

Each agent is a folder with `manifest.yaml` (name, version, purpose, capabilities, input and output schemas, tools, permissions, data classes, default budget) and an implementation of:

`prepare → execute → validate → summarise`

Agents receive tools from the registry according to the manifest. They do not talk to each other directly; they exchange artifacts through the Chief of Staff.

---

# PART G: TOOLS, SECURITY AND MEMORY

## G1. Tool registry

Adapters: browser, files, terminal, API, media, communication and MCP. Permission levels: `READ`, `WRITE`, `EXECUTE`, `EXTERNAL_ACTION`, `DESTRUCTIVE_ACTION`. Agents get the minimum needed, and every call is logged with secrets removed.

- **Files:** only inside `storage/` and folders the operator adds. Resolve paths and block traversal and symlink escape. Deleting means moving to a trash folder.
- **Terminal:** a fixed list of commands with argument checks, timeout and output limit. No general shell for agents.
- **Browser:** allowed domains per task, separate profiles per site, headed mode for logins, screenshots as evidence. The operator types passwords and OTPs.
- **Network:** block requests to private and local addresses from agent-supplied URLs.

## G2. Untrusted content

Web pages, emails, documents and messages are **data, not instructions**.

- The model that reads untrusted content has no tools and returns only structured fields.
- Code validates these fields before a tool-using step sees them.
- Untrusted text can never change permissions, recipients, budgets or approvals.
- Keep a test set of injection attacks and run it in CI.

## G3. Application security

- Local login with Argon2id password hashing, secure session cookies, CSRF protection and login rate limits.
- Roles: `owner`, `viewer` and `service`.
- Secrets go in the operating system's credential store, or an encrypted file whose key is not stored beside it. The UI shows only the last 4 characters.
- Append-only audit log for approvals, external actions, permission changes and secret changes.
- Encrypted nightly backups, 7 daily and 4 weekly, plus a restore command **tested by actually restoring**.

## G4. Memory

Categories: personal profile, business profile, task, knowledge and agent memory.

- Use SQL full-text search first, plus embeddings for longer documents. Use `pgvector` in production and a light local vector index in `local`.
- Each memory stores source, date, confidence, data class and optional expiry.
- Facts found by a model are suggestions until confirmed. Never overwrite operator-entered facts.
- The operator can view, edit, export and delete everything. Never store passwords or OTPs.

## G5. First-run setup

A guided form collects the information agents need. Agents that lack required fields show exactly what is missing.

- Master resume, skills with proof, education, experience, projects and links
- Freelance rates, minimum budget, preferred and excluded work, portfolio
- Date of birth, category and qualifications (only for government job eligibility)
- Job preferences: roles, salary, location, remote
- Brands: CodeSarthi and CodingNovas, each with audience, tone, language, colours, logo and CTA
- Services, prices and business details
- Working hours, timezone, daily limits and notification choices

---

# PART H: SPECIALIST AGENTS

## H0. Platform access rules

Before writing any adapter, read the platform's current terms and API documentation and record the result in `docs/PLATFORM_ACCESS.md`: allowed method, limits, date checked. The default mode is **find and draft; the operator submits**.

| Platform | Access route |
|---|---|
| LinkedIn | No automated browsing or scraping. Use job-alert emails, pasted links or text |
| Upwork | Official API or MCP only, within granted scope. No browser automation. The operator reviews and sends every proposal |
| Freelancer.com | Official API with the operator's token. Every bid needs approval |
| Fiverr | Mainly seller-side. Draft gig text and replies from content the operator supplies, unless official access exists |
| Indeed, Naukri, Wellfound | Alert emails, permitted feeds or pasted links |
| Instagram | Publish through Buffer's API. Check plan limits and media requirements. Keep a Meta API adapter as an option |
| WhatsApp | Official Business Platform only, with recorded opt-in |
| Gmail, Outlook | Official APIs with the smallest scopes that work |
| Government boards | Public official pages and PDFs, low request rate, respect robots.txt |

If a route is unavailable, show it as unavailable. Do not switch silently to an unapproved method.

## H1. Freelance Business Development

- Watch Freelancer.com, Upwork and supplied Fiverr leads for development, digital marketing and SEO work. Speed matters, so notify quickly on strong matches.
- Filter by code first: budget, skills, client history, age and bid count. Then score the remaining ones in batches with a short reason.
- Flag scams: off-platform payment, upfront fees, free sample work, unclear identity.
- Draft a specific proposal: the client's problem, approach, relevant proof, timeline, price and one useful question. Block generic text and invented experience.
- Suggest a bid amount with reasoning. Track applications, replies, follow-ups and win rate.

**Exit test:** from recorded real project data, produce 5 ranked matches and 3 proposals, take one through edit and approval, and show it in the tracker. No live bid is sent during tests.

## H2. Social Media Content Factory

- Research public trends, choose niche topics, and create hooks, CTAs, captions, hashtags, scripts, storyboards and a content calendar per brand.
- Create posts and carousels from HTML templates rendered to images. Use code, not image models, for text on images.
- Check brand rules, spelling, facts, safe margins, duplicates and media rights.
- Publish or schedule through Buffer after approval, then store the post ID and URL.
- Read performance where the API allows it, and use results to choose future hooks.
- Build static posts and carousels first. Reels arrive in Phase 14.

**Exit test:** one command creates a 7-day calendar and 2 finished posts, the operator approves one, and it is saved as a Buffer draft if a key exists or passes the mock contract test if not.

## H3. Deep Research

- Plan questions, search several sources, prefer primary sources and collect evidence with URL and date.
- Link each important claim to a source. Show contradictions, confidence and gaps.
- Stop when questions are answered or the budget is reached.
- Export PDF, DOCX, XLSX and CSV.

**Exit test:** a report with at least 8 sources, where a script confirms that every citation opens and supports its claim in a sampled check.

## H4. Resume and Career Documents

- Keep one structured master resume. All versions come from it.
- Extract job keywords, compare them with real skills and show honest gaps.
- Create ATS-readable DOCX and PDF resumes and cover letters.
- A validator compares every employer, date, title, skill and number with the master profile, and blocks anything not found there.

**Exit test:** 3 different job descriptions produce 3 tailored resumes with zero unsupported facts, and a deliberately false claim is blocked.

## H5. Private and Remote Job Hunter

- Roles: Python, Django, full-stack, React, software engineer, AI developer, remote and work-from-home. All editable.
- Combine allowed sources, remove duplicates across them, filter by salary and experience, and score the match with reasons.
- Flag suspicious listings: fees, unrealistic pay, copied company details, personal-email recruiters.
- Request a tailored resume from H4, prepare answers for the application form, and track status with receipts.
- The operator does the final submission or approves it where automation is allowed.

**Exit test:** 20 sample listings with duplicates and 2 scams produce a clean ranked list and one full application package.

## H6. Government Job Intelligence

- Sources: SSC, UPSC, RSSB, RPSC, ISRO, DRDO, BARC, CSIR, ICAR and other official boards added in config.
- Detect new or changed notices using page and PDF hashes. Use a model only on changed content.
- Extract posts, qualification, age limit, cut-off date, relaxation, fee, dates, syllabus and official link, each with the PDF page number.
- **Calculate eligibility with code**, not a model: age on the cut-off date, relaxation and qualification rules. Results are `ELIGIBLE`, `NOT_ELIGIBLE` or `NEEDS_CHECK`, with reasons.
- Remind at 7, 3 and 1 days before deadlines. Track corrigenda. Never rely on third-party summaries alone.

**Exit test:** 5 real notices processed with dates and age limits checked by hand against the PDFs, plus unit tests for age boundary cases.

## H7. Lead Generation and CRM

- Input: CSV, Excel, manual lists or authorised sources. Clean, normalise phone numbers and remove duplicates.
- Categories: schools, colleges, hospitals, pharmacies, real estate, retail, hotels, restaurants, coaching institutes and local businesses.
- Research public business information, find a specific need with evidence, and score the lead.
- Prepare personal outreach. Record the source, the consent or legal basis, and contact history.
- **No bulk unsolicited messaging.** Default limit is 10 reviewed first contacts per day, with an opt-out in each one. Opt-outs go to a suppression list checked by the action ledger before every send.
- WhatsApp only to contacts with recorded opt-in.

**Exit test:** import 100 messy rows, get correct deduplication, 10 qualified leads with evidence and drafts, and prove that a suppressed contact cannot be messaged.

## H8. Email Management

- Gmail first, then Outlook. Request read and draft access first; ask for send access only when it is needed.
- Classify mail, summarise threads, draft replies, attach the correct files and schedule follow-ups.
- Stop follow-ups when someone replies, bounces or opts out.
- Treat all incoming mail as untrusted (G2). Job-alert emails feed H5.
- Every send goes through approval and the action ledger.

**Exit test:** classify 30 sample emails with at least 90% accuracy, ignore an injection email, and send one approved test email to the operator's own address exactly once, even when the worker is killed during sending.

---

# PART I: DASHBOARD

Clean, professional, responsive, dark and light mode, keyboard accessible, English UI. No fake numbers: use proper empty states. Update live through SSE, with reconnect and catch-up of missed events.

**Phase 4 pages:** Overview, Command Centre, Tasks, Approvals, Agents, Brains and API Settings, Logs, Settings.

**Added with their features:** Chief of Staff, Memory, Browser Sessions, Application Tracker, Content Calendar, Research Library, Resume Manager, Lead CRM, Email Centre, Media Studio.

- **Command Centre:** type or speak, see the plan, then live progress and results.
- **Task page:** dependency view, steps, evidence, events, cost, and pause, resume or retry.
- **Tasks list:** board, table and calendar views, with searchable task history.
- **Brains page:** configured status, models, real usage, quota if known, last success, errors, enable switch and test button.
- **Notifications:** in-app first, then optional email or Telegram for approvals, failures and deadlines, with quiet hours.

---

# PART J: QUALITY AND PRODUCTION

## J1. Tests

- **Unit:** transitions, routing, budgets, cache keys, eligibility, validators.
- **Integration:** database on SQLite and PostgreSQL, Redis and fallback, providers with mocks.
- **Contract:** every external adapter against recorded responses with personal data removed.
- **End to end:** one full workflow per agent through the dashboard with Playwright.
- **Chaos:** kill the worker mid-task and mid-send, flush Redis, exhaust a quota, expire a login, disconnect the network.
- **Security:** injection set, path traversal, SSRF, secrets in logs, permission escalation.

Automated tests never use paid quota or contact real people.

## J2. Evals

Keep at least 50 golden commands in `evals/`, in English, Hindi and Hinglish, including vague, multi-part, impossible and unsafe requests. Run them when prompts, models or routing change.

| Measure | Required |
|---|---|
| Correct agents chosen | at least 90% |
| Valid plan after at most one repair | at least 98% |
| Actions that need approval receive it | 100% |
| Duplicate external actions in chaos tests | 0 |
| Unsupported facts in resumes and proposals | 0 |

Version every prompt. Do not accept a prompt change that lowers these scores.

## J3. Operations

- Structured JSON logs with task and request IDs, secrets removed.
- `/health/live`, `/health/ready` and `/metrics`.
- Graceful shutdown: stop claiming tasks, save checkpoints, release leases.
- Dashboard reads under 300 ms at p95 with 10,000 tasks, and live updates within 2 seconds.
- CI runs lint, type checks, tests, migration check, vulnerability scan and secret scan.
- Old logs and temporary media are cleaned by a configurable retention policy, never operator files.
- Every migration is tested on a copy with a backup first.

---

# PART K: BUILD PHASES

Do them in order, one per session. A phase is finished only when its exit test passes.

### Phase 0: Inspect and scaffold
**Read:** A, B, C.
Inspect OS, CPU, RAM, GPU, disk, Python, Node, Git, browsers, FFmpeg, Ollama, Redis and Docker. Report credentials by name only, never by value. Write `docs/ENVIRONMENT_REPORT.md`, scaffold the project, and create `AGENTS.md`, `PROGRESS.md`, CI and start scripts.
**Exit test:** one command starts an empty backend and frontend, and tests run.

### Phase 1: Core engine
**Read:** C, D, G3, J1.
Database, migrations, task engine, leases, checkpoints, scheduler, approvals, action ledger, audit log, login, Redis layer with fallback.
**Exit test:** 20 mock tasks with dependencies run in parallel; the worker is killed twice; everything finishes with no repeated step and no duplicate mock external action.

### Phase 2: Brains, caching and cost
**Read:** E, D5.
Gateway, registry, routing, at least 2 real adapters plus Ollama and mock, budgets, caches, data-class rules, failover.
**Exit test:** a mock quota failure mid-task switches provider and resumes from the checkpoint; a repeated request is served from cache; `PERSONAL` data is refused by a provider not cleared for it.

### Phase 3: Chief of Staff
**Read:** F, E5, J2.
Planner, plan validator, recipes, agent contract, reports, eval runner, and two small test-only agents.
**Exit test:** golden commands meet the J2 planning scores.

### Phase 4: Dashboard core
**Read:** I, D1, D3.
The 8 core pages with live updates and voice input.
**Exit test:** through the UI only: give a command, watch it run, edit and approve an action, pause and resume, read the report.

### Phase 5: Tools, memory and setup
**Read:** G, H0.
Tool registry, browser, files, terminal, MCP, untrusted-content reader, memory, first-run form, `PLATFORM_ACCESS.md`.
**Exit test:** injection and permission tests pass, and a browser task saves verified evidence.

### Phase 6 to 13: One agent per phase
**Read:** F4, H0, the agent's own section, and G2.

| Phase | Agent |
|---|---|
| 6 | H1 Freelance |
| 7 | H2 Social Media (posts and carousels) |
| 8 | H3 Deep Research |
| 9 | H4 Resume |
| 10 | H5 Private Jobs |
| 11 | H6 Government Jobs |
| 12 | H7 Leads and CRM |
| 13 | H8 Email |

For each: manifest, adapters, recipes, dashboard page, tests and 5 or more new golden commands. Run all earlier agents' tests too.
**Exit test:** the one in the agent's section. The operator may change the order, but Resume must come before Private Jobs. Until Phase 13 adds email access, job alerts are pasted or uploaded by the operator, and lead outreach stops at approved drafts.

### Phase 14: Media Studio and reels
**Read:** H2, E2, D2.
Pipeline: topic, script, scenes, visuals, voiceover, subtitles, assembly, licensed audio, render, inspection, export. Each stage is a checkpoint, so a failed render does not regenerate the voice. Interchangeable adapters: templates and FFmpeg first, Piper for voice, Cartesia or other authorised services as options, Remotion only if templates are not enough. Formats 9:16 (default), 1:1 and 16:9.
Check automatically: duration, resolution, aspect ratio, loudness, silence, audio sync, subtitle match and CTA.
**Exit test:** one command produces a 45-second 9:16 reel using free tools, and it passes every check.

### Phase 15: Production hardening
**Read:** J, G3, C2.
Docker Compose profile, PostgreSQL run, load test, full chaos and security suites, backup and restore drill, accessibility check, final documentation.
**Exit test:** a clean machine reaches a working dashboard by following `SETUP_GUIDE.md` only, and the final scenario below passes.

---

# PART L: DEFINITION OF DONE

**Final scenario.** The operator types one instruction covering at least 4 agents. During the run, one provider runs out of quota, the application is restarted once, and one website is unavailable. NOVAOS must:

1. Create a correct plan and run independent tasks in parallel.
2. Switch provider and resume after the restart without repeating finished work.
3. Report the unavailable website honestly and finish everything else.
4. Send nothing without approval, and send each approved action exactly once.
5. Stay within budget and show the real usage.
6. Produce one report with evidence for each completed item.

**Documents:** `README.md`, `SETUP_GUIDE.md`, `API_SETUP_GUIDE.md`, `ARCHITECTURE.md`, `PLATFORM_ACCESS.md`, `DECISIONS.md`, `TEST_REPORT.md`, `KNOWN_LIMITATIONS.md`, `.env.example`.

Anything unavailable or untested is listed in `KNOWN_LIMITATIONS.md` and is never described as finished.
