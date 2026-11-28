#!/usr/bin/env bash
# Runs the Robot Framework E2E suite (Linux / macOS / CI / Git Bash). Mirrors e2e/run.ps1.
#
#   e2e/run.sh                      build the frontend and run everything
#   SKIP_BUILD=1 e2e/run.sh         reuse frontend/dist
#   HEADLESS=False e2e/run.sh       watch the browser
#   e2e/run.sh --include smoke      extra arguments go to robot
#
# Environment:
#   TEST_DATABASE_URL   PostgreSQL URL of the TEST database (required; never DATABASE_URL of the app)
#   E2E_PYTHON          python with the e2e requirements (default: e2e/.venv, or `python` when E2E_PYTHON=python)
#   BACKEND_PYTHON      python with backend/requirements.txt (default: backend/.venv, else `python`)
#   APP_PORT / MOCK_PORT   default 8765 / 4010
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
E2E="$ROOT/e2e"
BACKEND="$ROOT/backend"
RESULTS="$E2E/results"
APP_PORT="${APP_PORT:-8765}"
MOCK_PORT="${MOCK_PORT:-4010}"
export PYTHONIOENCODING=utf-8

if [ -z "${TEST_DATABASE_URL:-}" ] && [ -f "$BACKEND/.env" ]; then
  TEST_DATABASE_URL="$(grep -E '^TEST_DATABASE_URL=' "$BACKEND/.env" | head -1 | cut -d= -f2- | tr -d '"')"
fi
case "${TEST_DATABASE_URL:-}" in postgresql*) ;; *) echo "TEST_DATABASE_URL (a PostgreSQL URL for the test database) is required" >&2; exit 2;; esac
if [ "${DATABASE_URL:-}" = "$TEST_DATABASE_URL" ]; then echo "TEST_DATABASE_URL must differ from DATABASE_URL" >&2; exit 2; fi

pick_python() { # $1 = override, $2 = venv dir
  if [ -n "$1" ]; then echo "$1"
  elif [ -x "$2/bin/python" ]; then echo "$2/bin/python"
  elif [ -x "$2/Scripts/python.exe" ]; then echo "$2/Scripts/python.exe"
  else echo python; fi
}
PY="$(pick_python "${E2E_PYTHON:-}" "$E2E/.venv")"
BPY="$(pick_python "${BACKEND_PYTHON:-}" "$BACKEND/.venv")"

if [ -z "${SKIP_BUILD:-}" ] || [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  (cd "$ROOT/frontend" && { [ -d node_modules ] || npm ci; } && npm run build)
fi

mkdir -p "$RESULTS"
rm -rf "$RESULTS/app-data"

# the backend runs against the TEST database; AI providers and Open Food Facts never leave the machine
export DATABASE_URL="$TEST_DATABASE_URL"
export SECRET_KEY="e2e-secret-key-0123456789-abcdefghijklmnop"
export DATA_DIR="$RESULTS/app-data"
export DISABLE_SCHEDULER=true
export COOKIE_SECURE=false
export GOOGLE_CLIENT_ID=""
export FRONTEND_DIST="$ROOT/frontend/dist"
export ANTHROPIC_BASE_URL="http://127.0.0.1:$MOCK_PORT"
export GOOGLE_GEMINI_BASE_URL="http://127.0.0.1:$MOCK_PORT"
export HTTPS_PROXY="http://127.0.0.1:9" HTTP_PROXY="http://127.0.0.1:9" NO_PROXY="127.0.0.1,localhost"

PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT

(cd "$BACKEND" && "$BPY" -m alembic upgrade head)

"$PY" "$E2E/mock_ai/server.py" --port "$MOCK_PORT" >"$RESULTS/mock-ai.log" 2>&1 &
PIDS+=($!)
# exactly one worker: APScheduler runs in-process in production (the scheduler itself is disabled here)
(cd "$BACKEND" && exec "$BPY" -m uvicorn app.main:app --host 127.0.0.1 --port "$APP_PORT" --workers 1) >"$RESULTS/backend.log" 2>&1 &
PIDS+=($!)

wait_for() {
  for _ in $(seq 1 60); do
    if curl -fsS --max-time 2 "$1" >/dev/null 2>&1; then return 0; fi
    sleep 0.5
  done
  echo "$1 did not come up, see e2e/results/*.log" >&2
  return 1
}
wait_for "http://127.0.0.1:$MOCK_PORT/__mock/health"
wait_for "http://127.0.0.1:$APP_PORT/api/health"

"$PY" "$E2E/scripts/check_test_names.py"

set +e
"$PY" -m robot --outputdir "$RESULTS" \
  --variable "BASE_URL:http://127.0.0.1:$APP_PORT" --variable "MOCK_URL:http://127.0.0.1:$MOCK_PORT" \
  --variable "HEADLESS:${HEADLESS:-True}" "$@" "$E2E/tests"
code=$?
exit $code
