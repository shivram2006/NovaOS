# NOVAOS Progress

## Current Phase
**Phase 16 — 3D Agent Screen, Voice & No Local Login** (**Parts 1–2 DONE**, starting Part 3)

## Phase 16 Baseline (2026-12-30)
- Live app verified at `http://127.0.0.1:2004` (`v1.0.0`, `phase=15`, `production_ready`).
- Baseline `pytest -q`: **64 passed**, 1 non-blocking Starlette `httpx2` warning (89s).

## Completed / Verified Working
- **Phases 0–15:** All complete (`c813a79` → `437b3f8`).
- **Phase 16 Part 1 (`11a640a`):** Local no-login mode (`auth_required=False`), strict loopback `Host`/`Origin`/`Referer` middleware (`403` on non-local), `start_novaos.ps1` `-Port` + app-window launch. Verified 18/18 tests.
- **Phase 16 Part 2 — 3D Holographic Agent Screen:**
  - Single-canvas Three.js + React Three Fiber scene (`frontend/src/scene/agents.ts`, `AgentSphere.tsx`, `NovaScene.tsx`, `AgentFallback2D.tsx`) + new default home page `frontend/src/pages/NovaCorePage.tsx`.
  - Original NOVAOS holographic style: dark navy space, geodesic neural sphere mesh + glowing vertices, tilted amber/accent orbit rings with sweeping beads, instanced radial voice-waveform ring, concentric center HUD ticks, 9 unique core shapes (`star`, `linked_nodes`, `pulse_waves`, `layered_rings`, `stacked_sheets`, `radar_sweep`, `column_lattice`, `hexagon_grid`, `folding_planes`), always-facing crisp `<Html>` labels, and NOVA → agent beams driven strictly by real backend tasks/approvals/SSE events.
  - Low-power GPU, capped DPR `<= 1.5`, hidden-tab pause, `prefers-reduced-motion`, Low/Medium/High quality selector + auto-drop on low FPS, real FPS readout, and WebGL 2D fallback.
  - Slim live tasks panel, clicked agent inspector panel (`Esc` returns, inline click-only Edit/Approve/Reject, direct command input), compact Menu for all 14 existing pages.
  - Verified: `eslint` (0 errors after cleanup), `tsc --noEmit` (0 errors), `vite build` clean.

## Known Issues / Missing Environment Items
- Docker daemon stopped; live Chrome debug dialog approval pending; Python `playwright` not in `.venv` (Chromium cached).
- `pip-audit`: `pillow 13.0.0` (`CVE-2026-137940`, no fix version yet).
- Specialist third-party keys remain `AWAITING_CONFIGURATION`.

## Exact Next Step
Complete **Phase 16 Part 3** (Voice: local wake-phrase `"Hey Nova"`, mic/typed/agent-targeted input, `VoiceProvider` interface + Hinglish Roman-caption/Devanagari-TTS engine, per-agent voice/speed/pitch/volume settings & test button, priority queue, interrupt via `Esc`/Stop/`"Nova, stop"`, and strict voice safety blocking approval actions), then **Part 4** (live verification, screenshots in `docs/ui/`, metrics, final docs).

## Commands to Run
- Start backend + frontend: `.\start_novaos.ps1`
- Backend health check: `http://127.0.0.1:8000/health/live`
- Frontend UI: `http://127.0.0.1:5173`
- Backend tests: `.\.venv\Scripts\python.exe -m pytest`
- Backend lint / types: `.\.venv\Scripts\ruff.exe check backend tests` ; `.\.venv\Scripts\mypy.exe backend`
- Frontend build / lint / types: `cd frontend; npm run lint; npm run typecheck; npm run build`
