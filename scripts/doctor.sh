#!/usr/bin/env bash
set -euo pipefail
for tool in python3 node npm git codex; do
  if command -v "$tool" >/dev/null 2>&1; then printf '%s: available\n' "$tool"; else printf '%s: missing\n' "$tool"; fi
done
if codex login status >/dev/null 2>&1; then printf 'Codex login: available\n'; else printf 'Codex login: unavailable\n'; fi
if [[ -x backend/.venv/bin/python ]]; then printf 'Backend venv: available\n'; else printf 'Backend venv: missing\n'; fi
if [[ -d frontend/node_modules ]]; then printf 'Frontend deps: available\n'; else printf 'Frontend deps: missing\n'; fi
port="${DEVORCH_PORT:-7860}"
if ss -ltn "( sport = :$port )" | tail -n +2 | grep -q .; then printf 'Dashboard port %s: busy\n' "$port"; else printf 'Dashboard port %s: free\n' "$port"; fi
