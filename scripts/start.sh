#!/usr/bin/env bash
set -euo pipefail
repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_dir"
if [[ ! -x backend/.venv/bin/uvicorn || ! -d frontend/node_modules ]]; then
  printf 'Run scripts/setup.sh first.\n' >&2; exit 1
fi
export DEVORCH_DATA_DIR="${DEVORCH_DATA_DIR:-$HOME/.local/share/devorchestrator-ai}"
mkdir -p "$DEVORCH_DATA_DIR"
port="${DEVORCH_PORT:-7860}"
backend_port="${DEVORCH_BACKEND_PORT:-8000}"
if ss -ltn "( sport = :$port or sport = :$backend_port )" | tail -n +2 | grep -q .; then
  printf 'Configured port already in use.\n' >&2; exit 1
fi
cleanup() { kill "${api_pid:-0}" "${ui_pid:-0}" 2>/dev/null || true; rm -f "$DEVORCH_DATA_DIR/run.pid"; }
trap cleanup EXIT INT TERM
(cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$backend_port") & api_pid=$!
(cd frontend && npm run dev -- --host 127.0.0.1 --port "$port" --strictPort) & ui_pid=$!
printf "%s %s\n" "$api_pid" "$ui_pid" > "$DEVORCH_DATA_DIR/run.pid"
printf 'Dashboard: http://127.0.0.1:%s\n' "$port"
printf 'API token stored privately at %s/api-token\n' "$DEVORCH_DATA_DIR"
wait -n "$api_pid" "$ui_pid"
