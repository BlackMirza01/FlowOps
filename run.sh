#!/usr/bin/env bash
set -euo pipefail
# "pwd -W" gives a native path under Git Bash on Windows
ROOT="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
PYTHON=python3
"$PYTHON" -c "" 2>/dev/null || PYTHON=python
cd "$ROOT"

if [[ ! -d .venv ]]; then
  "$PYTHON" -m venv .venv
fi
# virtualenvs keep their programs in Scripts/ on Windows and bin/ elsewhere
VENV_BIN=.venv/bin
[[ -d .venv/Scripts ]] && VENV_BIN=.venv/Scripts
# shellcheck disable=SC1091
source "$VENV_BIN/activate"
python -m pip install -q -r requirements.txt

mkdir -p data outbox files alerts

if [[ ! -f .env ]]; then
  {
    printf 'FLOWOPS_SECRET_KEY=%s\n' "$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(48))')"
    printf 'FLOWOPS_WEBHOOK_SECRET=%s\n' "$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(48))')"
    printf 'FLOWOPS_DEMO_PASSWORD=%s\n' "$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(12))')"
    printf 'FLOWOPS_SEED_DEMO_DATA=true\n'
  } > .env
fi

# API
# started from the project root so that .env is found
uvicorn flowops.main:app --app-dir backend --host 127.0.0.1 --port 8105 --reload &
API_PID=$!

# UI
(
  cd frontend
  if [[ ! -d node_modules ]]; then
    npm install
  fi
  exec npm run dev -- --host 127.0.0.1 --port 5205
) &
UI_PID=$!

cleanup() {
  kill "$API_PID" "$UI_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "FlowOps API  http://127.0.0.1:8105"
echo "FlowOps UI   http://127.0.0.1:5205"
echo "Demo users: ops@bottega.local, approver@bottega.local (password: FLOWOPS_DEMO_PASSWORD in .env)"
wait
