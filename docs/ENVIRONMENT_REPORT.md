# NOVAOS Environment Report

**Checked:** 2026-12-30 (local time `Asia/Kolkata`, UTC `2026-12-30T08:31Z`)
**Workspace:** `c:\Users\shivr\Desktop\NovaOS` (empty before Phase 0)

## Hardware

| Component | Details |
|---|---|
| OS | Microsoft Windows 11 Home Single Language, v10.0.26300, 64-bit (Build 26300) |
| CPU | 11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz (4 cores, 8 logical processors) |
| RAM | 7.75 GB total (0.76 GB free at inspection time) |
| GPU (integrated) | Intel(R) Iris(R) Xe Graphics (~1 GB reported), driver 31.0.101.4502 |
| GPU (discrete) | NVIDIA GeForce MX450 (~2 GB VRAM), driver 32.0.16.1091 |
| Disk C: | 149.43 GB used / 22.94 GB free |
| Disk D: | 0.10 GB used / 302.63 GB free |

### Hardware Notes
- Available RAM is tight (7.75 GB total). Keep the `local` profile single-process with SQLite + in-memory cache fallback; avoid heavy local LLMs (>3B) or concurrent Docker stacks during routine development.
- Disk C: has ~23 GB free. Keep `.venv`, `node_modules`, and `storage/` lean; consider moving large media/model caches to D: if needed later.
- NVIDIA MX450 (2 GB VRAM) is useful for tiny local models/accelerated Whisper later, not large local LLMs.

## Installed Tools & Runtimes

| Tool | Status | Version / Path |
|---|---|---|
| Git | FOUND | `2.56.1.windows.1` (`C:\Program Files\Git\cmd\git.exe`) — global user `shivram2006` |
| Python (`python`) | FOUND | `3.11.9` (`C:\Users\shivr\AppData\Local\Programs\Python\Python311\python.exe`) — **selected for `.venv`** |
| Python (`python3`) | FOUND | `3.15.2` (WindowsApps alias) — avoid for now due to wheel availability |
| Python launcher (`py`) | FOUND | Lists `3.15` (default) and `3.11` |
| pip | FOUND | `24.0` (Python 3.11) |
| uv | NOT FOUND | Using `venv` + `pip` + pinned hashed lockfile |
| Node.js (`node`) | FOUND | `v20.18.1` (shell PATH first: `C:/Users/shivr/.gemini/antigravity/bin\node.exe`); also `v26.13.1` at `C:\Program Files\nodejs\node.exe` and `v20.18.1` at `C:\Users\shivr\nodejs\node-v20.18.1-win-x64\node.exe` |
| npm | FOUND | `10.8.2` |
| pnpm | NOT FOUND | Using `npm` with `package-lock.json` |
| FFmpeg | FOUND | `9.0.2-full_build` (WinGet Gyan.FFmpeg) |
| Piper TTS | FOUND | `C:\Users\shivr\AppData\Local\Programs\Python\Python311\Scripts\piper.exe` (no voice model checked yet) |
| Docker | FOUND (daemon stopped) | `29.10.2, build 57d3ebd`; Docker Desktop Linux engine pipe not running |
| Ollama | NOT FOUND | Optional; needed only for local LLM inference (Phase 2+) |
| Redis (`redis-server` / `redis-cli`) | NOT FOUND | Optional for `local` profile (in-memory fallback); required for `production` / multi-process (Phase 1+) |

## Browsers & Playwright

| Item | Status | Path |
|---|---|---|
| Google Chrome | FOUND | `C:\Program Files\Google\Chrome\Application\chrome.exe` |
| Microsoft Edge | FOUND | `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` |
| Playwright cache | FOUND | `C:\Users\shivr\AppData\Local\ms-playwright` (`chromium-1260`, `chromium_headless_shell-1260`, `ffmpeg-1013`, `firefox-1589`, `winldd-1007`) |

## Credential Environment Variables (Names Only — Values Never Logged)

No external LLM, cloud, email, messaging, or marketplace credential environment variables were detected in the process environment.

Only IDE/agent runtime variables matched the scan filter:
- `AGY_REQUIRE_AUTHENTICATED_UI_BOOTSTRAP`
- `ANTIGRAVITY_AGENTAPI_EXE`
- `ANTIGRAVITY_AUTH_SUCCESS_APP`
- `ANTIGRAVITY_CSRF_TOKEN`

## Actionable Recommendations
1. Always invoke Python 3.11 explicitly when creating/using `.venv` (avoid `python3` which resolves to 3.15).
2. Defer Docker, Redis, and Ollama installation/startup until their respective phases (or run `local` profile without them).
3. Add API credentials via `.env` (git-ignored) or OS credential store when reaching Phase 2 and agent phases.
