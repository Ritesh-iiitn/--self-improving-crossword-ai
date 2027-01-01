#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "Starting Crossword AI FastAPI backend on http://127.0.0.1:8000 ..."
"$ROOT/.venv/bin/uvicorn" app.api.server:app --host 127.0.0.1 --port 8000 --reload &
BACKEND_PID=$!

cleanup() {
  echo "Stopping servers..."
  pkill -P "$BACKEND_PID" 2>/dev/null || true
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting Crossword AI Next.js 16 frontend on http://localhost:3000 ..."
cd "$ROOT/frontend"
npm run dev
