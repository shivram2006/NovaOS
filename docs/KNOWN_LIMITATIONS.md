# NOVAOS Known Limitations

Items that are unavailable, untested, or deferred. Nothing listed here is described as finished.

## Environment (as of Phase 0, 2026-12-30)
- **Ollama installed locally (verified 2026-12-30):** `ollama 0.40.26` running at `http://127.0.0.1:11434` with `llama3.2:3b` (2.0 GB); live `OllamaAdapter` smoke test returned `'READY'`. `OLLAMA_API_KEY` cloud backup, Gemini, and OpenAI adapters are mock-contract tested only (not called live in automated tests).
- **Anthropic adapter not yet implemented:** Marked `AWAITING_ADAPTER` in `config/models.yaml` until needed/configured.
- **LiteLLM not installed yet (see D011):** Phase 2 uses thin `httpx` adapters behind `BrainGateway` to keep memory/disk lean on this laptop.
- **Model pricing/context windows:** Fields not verified from current per-model billing tables are stored as `null` (`"unknown"`) in `config/models.yaml` and never guessed.
- **Redis not installed:** `local` profile uses `InMemoryCache` fallback; `RedisCache` is implemented but untested against a live Redis server. Multi-process mode and `production` profile refuse to start without `NOVAOS_REDIS_URL`.
- **Docker daemon not running:** Docker CLI `29.10.2` is installed, but the Docker Desktop Linux engine is stopped. Containerized `production` profile is untested until Phase 15.
- **API credentials in `.env` (updated 2026-12-30):** `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_API_KEY`, and `NOVAOS_SECRET_KEY` are set locally in git-ignored `.env`. External provider adapters are not built yet (Phase 2+). Specialist integrations (Freelancer, Upwork, Buffer, Gmail, Outlook, WhatsApp, etc.) remain unconfigured.
- **System RAM is 7.75 GB (0.76 GB free at inspection):** Limits running heavy local models alongside browser/dev servers.
- **Disk C: has ~23 GB free:** Monitor venv, Playwright, and media storage growth.

## Implementation Scope (Phase 0)
- Only project scaffolding, configuration, `/health/live`, `/health/ready`, `/api/status`, minimal frontend connectivity shell, CI workflow, and start scripts exist.
- Database, task engine, approvals, ledger, brains, Chief of Staff, tools, memory, and all 9 agents are not yet built (Phases 1–14).
- Migration check in CI is currently a Phase 0 stub because Alembic migrations are introduced in Phase 1.
- Piper TTS binary is present, but no voice model has been downloaded or verified yet (deferred to Phase 14).
- `start_novaos.bat` and `start_novaos.sh` are untested on CMD/POSIX shells (only `start_novaos.ps1` was smoke-tested on Windows PowerShell).
- Minor warnings: `eslint-visitor-keys@5.0.1` prints `EBADENGINE` on Node `v20.18.1` (shell PATH; `C:\Program Files\nodejs\node.exe` is `v26.13.1`), and `starlette.testclient` logs a deprecation warning favoring `httpx2`.
- **Phase 4 interactive browser walkthrough pending:** Automated API/SSE integration tests and frontend lint/typecheck/build passed, and `start_novaos.ps1` is verified live via HTTP checks, but automated Chrome click-through timed out waiting for approval on Chrome's "Allow remote debugging?" dialog.
- **Playwright Python package not installed in `.venv`:** Chromium binary (`chromium-1260`) is cached locally, and `BrowserTool` is tested with a mock driver; install `playwright` when live browser capture is needed.
