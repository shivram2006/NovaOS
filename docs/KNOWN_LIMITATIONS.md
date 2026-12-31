# NOVAOS Known Limitations

Items that are unavailable, untested, or deferred. Nothing listed here is described as finished.

## Runtime & Environment (as of Phase 15, 2026-12-30)
- **Docker daemon stopped:** Docker CLI `29.10.2` is installed, but the Docker Desktop Linux engine was stopped during Phase 15. `Dockerfile`, `docker-compose.yml`, and `Caddyfile` are authored and syntax-checked (where CLI permits), but **live containerized PostgreSQL 16 + Redis 7 execution is untested** on this machine.
- **Redis server not installed locally:** `local` profile runs cleanly with `InMemoryCache`. `RedisCache` is implemented and startup guards reject multi-process/`production` mode without `NOVAOS_REDIS_URL`, but live Redis integration is untested.
- **Live external API calls not executed in CI/tests:** `GEMINI_API_KEY`, `OPENAI_API_KEY`, and `OLLAMA_API_KEY` exist in git-ignored `.env`, and local **Ollama (`llama3.2:3b`)** passed a live smoke test returning `'READY'`. Specialist tokens (`FREELANCER_API_TOKEN`, `UPWORK_CLIENT_ID`/`SECRET`, `BUFFER_ACCESS_TOKEN`, `WHATSAPP_ACCESS_TOKEN`/`PHONE_NUMBER_ID`, `GMAIL_CLIENT_ID`/`SECRET`, `OUTLOOK_CLIENT_ID`/`SECRET`, `CARTESIA_API_KEY`) remain unset (`AWAITING_CONFIGURATION`) and are contract-tested against `httpx.MockTransport`.
- **Anthropic & xAI removed (2026-12-31):** Per operator decision, Anthropic and xAI are not used in NOVAOS and were removed from `config/models.yaml` and `.env.example`.
- **Active brain providers (auto-loaded from `.env`):** `ollama_local`, `ollama_cloud`, `gemini`, and `openai` are all detected as `READY` live. Note: `openai` returned HTTP 429 quota exhausted when hit as fallback during a live CPU-timeout test (`NOVAOS_DAILY_PAID_LIMIT_USD=0` remains enforced).
- **LiteLLM omitted (see D011):** Thin `httpx` adapters sit behind `BrainGateway` to keep memory/disk lean on this laptop.
- **Model pricing/context windows:** Unverified billing/context fields are stored as `null` (`"unknown"`), never guessed.
- **System resources:** `7.75 GB` RAM and `~23 GB` free on `C:` constrain heavy local LLMs alongside browsers/builds.

## Deferred / Partially Tested Items
- **Phase 4 interactive Chrome walkthrough:** Backend API, SSE stream catch-up, and frontend build/lint/typecheck passed, and `start_novaos.ps1` responded HTTP 200 live, but automated Chrome click-through timed out waiting for user approval on Chrome's "Allow remote debugging?" dialog.
- **Playwright Python package:** Chromium (`chromium-1260`) is cached locally, but the `playwright` Python package is not installed in `.venv`; `BrowserTool` is verified with a mock driver.
- **Piper `.onnx` voice model:** `piper.exe` is installed without a downloaded `.onnx` model. Phase 14 Media Studio defaults to the free built-in offline Windows SAPI (`System.Speech.Synthesis`) TTS adapter on Windows and passes all 8 FFmpeg/ffprobe QA checks on a real 45s 9:16 reel.
- **Cross-shell start scripts:** `start_novaos.bat` and `start_novaos.sh` match `start_novaos.ps1` but were only executed via PowerShell on Windows.
- **Dashboard sub-pages:** Core 8 dashboard pages (`Overview`, `Command Centre`, `Tasks`, `Approvals`, `Agents`, `Brains`, `Logs`, `Settings`) are built in React; specialist agent endpoints (`/api/freelance`, `/api/social`, `/api/research`, `/api/resume`, `/api/jobs/private`, `/api/jobs/govt`, `/api/leads`, `/api/email`, `/api/media`) are fully tested and live. Dedicated per-agent UI screens beyond the core 8 pages are deferred for iterative polish.
- **Minor warnings & dependency advisory:** `eslint-visitor-keys@5.0.1` prints `EBADENGINE` on Node `v20.18.1` (`C:\Program Files\nodejs\node.exe` is `v26.13.1`); `starlette.testclient` logs a deprecation warning favoring `httpx2`; `pip-audit` reported `pillow 13.0.0` (`CVE-2026-137940`) with no fix version listed yet (monitor for patched Pillow release and re-lock).

## Phase 16 (3D Screen, Voice & No Login) — Honestly Pending Hardware/Browser Tests
- **Live screenshots in `docs/ui/` & measured live FPS:** Automated Chrome capture timed out earlier waiting for user click on Chrome's "Allow remote debugging?" dialog, so screenshots and live GPU FPS readings were **not** captured automatically. Open `http://127.0.0.1:2004` directly to inspect the real FPS badge in the top HUD bar.
- **Physical microphone / speaker tests:** Wake-phrase accuracy over 20 live spoken tries, end-of-speech-to-first-response latency, physical voice interruption, and hearing all 9 Hinglish voices aloud require a human speaking into a real mic/speaker (automated unit/API tests cover the parser, safety blockers, Devanagari conversion, and backend routes).
- **Local Hindi TTS models:** `piper.exe` is installed without a downloaded `hi_IN` `.onnx` model (`AWAITING_MODEL`), and optional Kokoro (`Apache-2.0`) is not installed (`OPTIONAL_NOT_INSTALLED`). Browser `SpeechSynthesis` fallback labels online voices `[Online]`, and Windows SAPI (`David`, `Zira`) is ready offline (English voices).
- **Local Whisper STT:** Not installed in `.venv` (to protect 7.75 GB RAM); voice input currently uses the browser's `SpeechRecognition` API locally with zero audio saved while waiting.
- **Live Ollama-alongside-3D GPU stress check:** Needs manual observation while running a local `llama3.2:3b` prompt with the 3D screen open (`powerPreference: "low-power"` and auto-quality drop are already enabled).
