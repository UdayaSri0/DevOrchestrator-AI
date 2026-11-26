#!/usr/bin/env bash
set -euo pipefail
data_dir="${DEVORCH_DATA_DIR:-$HOME/.local/share/devorchestrator-ai}"
pid_file="$data_dir/run.pid"
if [[ ! -f "$pid_file" ]]; then printf 'No script-managed service is recorded.\n'; exit 0; fi
read -r api_pid ui_pid < "$pid_file"
for pid in "$api_pid" "$ui_pid"; do
  if [[ "$pid" =~ ^[0-9]+$ ]] && [[ "$(ps -o user= -p "$pid" 2>/dev/null | xargs)" == "$(id -un)" ]]; then
    kill "$pid" 2>/dev/null || true
  fi
done
rm -f "$pid_file"
printf 'Stopped script-managed services.\n'
