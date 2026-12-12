#!/bin/bash
set -Eeuo pipefail
umask 077

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

pause_and_exit() {
  printf "\n%s\n" "$1" >&2
  if [[ -t 0 ]]; then
    read -r -p "Press Return to close this window..." _
  fi
  exit 1
}

if [[ "$(uname -s)" != "Darwin" ]]; then
  pause_and_exit "This launcher is for macOS."
fi

if ! command -v brew >/dev/null 2>&1; then
  pause_and_exit "Homebrew is required. Install it from https://brew.sh, then double-click start.command again."
fi

ensure_formula() {
  local formula="$1"
  if ! brew list --versions "$formula" >/dev/null 2>&1; then
    printf "\nInstalling %s with Homebrew...\n" "$formula"
    brew install "$formula"
  fi
}

ensure_formula uv
ensure_formula postgresql@16
ensure_formula pgvector

UV_BIN="$(command -v uv || true)"
if [[ -z "$UV_BIN" ]]; then
  export PATH="$(brew --prefix uv)/bin:$PATH"
  UV_BIN="$(command -v uv || true)"
fi
if [[ -z "$UV_BIN" ]]; then
  pause_and_exit "uv was installed but could not be found in PATH."
fi

if ! "$UV_BIN" python find 3.12 >/dev/null 2>&1; then
  printf "\nInstalling Python 3.12 with uv...\n"
  "$UV_BIN" python install 3.12
fi
PYTHON_BIN="$("$UV_BIN" python find 3.12)"

NODE_MAJOR=0
if command -v node >/dev/null 2>&1; then
  NODE_MAJOR="$(node -p 'Number(process.versions.node.split(".")[0])')"
fi
if [[ "$NODE_MAJOR" -lt 22 ]]; then
  ensure_formula node@22
  export PATH="$(brew --prefix node@22)/bin:$PATH"
fi
if ! command -v npm >/dev/null 2>&1; then
  pause_and_exit "Node.js and npm are required. Install Node.js 22 or newer and try again."
fi

if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
  printf "\nCreated .env from .env.example. Existing .env files are never overwritten.\n"
fi

VENV="$ROOT_DIR/api/.venv"
if [[ ! -x "$VENV/bin/python" ]]; then
  printf "\nCreating the API Python environment...\n"
  "$UV_BIN" venv --python "$PYTHON_BIN" "$VENV"
fi
if ! "$VENV/bin/python" -c 'import sys; raise SystemExit(sys.version_info[:2] != (3, 12))'; then
  pause_and_exit "api/.venv is not using Python 3.12. Remove that virtual environment and try again."
fi

printf "\nInstalling API dependencies...\n"
"$UV_BIN" pip install --python "$VENV/bin/python" -e "$ROOT_DIR/api[dev]"

printf "\nInstalling Web dependencies...\n"
(cd "$ROOT_DIR/web" && npm ci)

printf "\nStarting PostgreSQL 16...\n"
brew services start postgresql@16
PG_BIN="$(brew --prefix postgresql@16)/bin"
DATABASE_READY=0
for attempt in $(seq 1 60); do
  if "$PG_BIN/pg_isready" -q; then
    DATABASE_READY=1
    break
  fi
  sleep 1
done
if [[ "$DATABASE_READY" -ne 1 ]]; then
  pause_and_exit "PostgreSQL did not become ready. Check the Homebrew PostgreSQL service and try again."
fi

DB_NAME="jobcopilot"
if ! "$PG_BIN/psql" -d postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname = '${DB_NAME}'" | grep -q '^1$'; then
  "$PG_BIN/createdb" "$DB_NAME"
fi
"$PG_BIN/psql" -d "$DB_NAME" -v ON_ERROR_STOP=1 \
  -c "CREATE EXTENSION IF NOT EXISTS vector" >/dev/null

export DATABASE_URL="postgresql+asyncpg:///${DB_NAME}"
export DATABASE_URL_SYNC="postgresql+psycopg:///${DB_NAME}"

printf "\nApplying database migrations...\n"
(cd "$ROOT_DIR/api" && "$VENV/bin/alembic" upgrade head)

API_PID=""
WEB_PID=""
cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM
  if [[ -n "$WEB_PID" ]] && kill -0 "$WEB_PID" 2>/dev/null; then
    kill "$WEB_PID" 2>/dev/null || true
  fi
  if [[ -n "$API_PID" ]] && kill -0 "$API_PID" 2>/dev/null; then
    kill "$API_PID" 2>/dev/null || true
  fi
  if [[ -n "$WEB_PID" ]]; then
    wait "$WEB_PID" 2>/dev/null || true
  fi
  if [[ -n "$API_PID" ]]; then
    wait "$API_PID" 2>/dev/null || true
  fi
  printf "\nStopped the JobCopilot API and Web processes. PostgreSQL remains running.\n"
  if [[ "$exit_code" -ne 0 && -t 0 ]]; then
    read -r -p "Press Return to close this window..." _
  fi
  exit "$exit_code"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

printf "\nStarting the API and Web app...\n"
(
  cd "$ROOT_DIR"
  export PYTHONPATH="$ROOT_DIR/api"
  exec "$VENV/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000
) &
API_PID=$!
(
  cd "$ROOT_DIR/web"
  exec node "$ROOT_DIR/web/node_modules/next/dist/bin/next" dev \
    --hostname 127.0.0.1 --port 3000
) &
WEB_PID=$!

wait_for_http() {
  local service="$1"
  local url="$2"
  local pid="$3"
  for attempt in $(seq 1 60); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      printf "%s is ready.\n" "$service"
      return 0
    fi
    if ! kill -0 "$pid" 2>/dev/null; then
      printf "%s stopped before becoming ready.\n" "$service" >&2
      return 1
    fi
    sleep 1
  done
  printf "Timed out waiting for %s at %s.\n" "$service" "$url" >&2
  return 1
}

wait_for_http "API" "http://127.0.0.1:8000/health/ready" "$API_PID"
wait_for_http "Web" "http://127.0.0.1:3000" "$WEB_PID"

printf "\nJobCopilot is running at http://localhost:3000\n"
printf "Press Ctrl+C here to stop the API and Web app. PostgreSQL data is preserved.\n\n"
open http://localhost:3000 || printf "Open http://localhost:3000 in your browser.\n"

while kill -0 "$API_PID" 2>/dev/null && kill -0 "$WEB_PID" 2>/dev/null; do
  sleep 1
done
printf "A JobCopilot process stopped unexpectedly.\n" >&2
exit 1
