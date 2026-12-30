#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [[ -x "$ROOT/.venv/bin/python" ]]; then
  VENV_PY="$ROOT/.venv/bin/python"
elif [[ -x "$ROOT/.venv/Scripts/python.exe" ]]; then
  VENV_PY="$ROOT/.venv/Scripts/python.exe"
else
  echo "Error: .venv not found. Create it with Python 3.11 and install requirements.lock." >&2
  exit 1
fi

if [[ ! -d "$ROOT/frontend/node_modules" ]]; then
  echo "Error: frontend/node_modules not found. Run 'npm ci' inside frontend/." >&2
  exit 1
fi

export NOVAOS_PROFILE="local"
export NOVAOS_HOST="127.0.0.1"
export NOVAOS_PORT="8000"

cleanup() {
  echo "Stopping NOVAOS services..."
  if [[ -n "${BACKEND_PID:-}" ]]; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  if [[ -n "${FRONTEND_PID:-}" ]]; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "Starting NOVAOS backend at http://127.0.0.1:8000 ..."
"$VENV_PY" -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

echo "Starting NOVAOS frontend at http://127.0.0.1:5173 ..."
(cd "$ROOT/frontend" && npm run dev) &
FRONTEND_PID=$!

echo "NOVAOS is running. Press Ctrl+C to stop both services."
wait -n "$BACKEND_PID" "$FRONTEND_PID"
