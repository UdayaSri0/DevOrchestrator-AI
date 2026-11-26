#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/devorchestrator-ai"
mkdir -p "$LOG_DIR"
exec 9>"$LOG_DIR/launcher.lock"
if ! flock -n 9; then
  xdg-open "http://127.0.0.1:${DEVORCH_PORT:-7860}" >/dev/null 2>&1 || true
  exit 0
fi
"$ROOT/scripts/start.sh" --open-browser >>"$LOG_DIR/launcher.log" 2>&1
