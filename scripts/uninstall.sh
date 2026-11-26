#!/usr/bin/env bash
set -euo pipefail
"$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/stop.sh" || true
rm -f "$HOME/.local/bin/devorchestrator-ai" "${XDG_DATA_HOME:-$HOME/.local/share}/applications/devorchestrator-ai.desktop" "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/128x128/apps/devorchestrator-ai.svg"
rm -rf "${XDG_DATA_HOME:-$HOME/.local/share}/devorchestrator-ai/app"
echo 'Application removed; user data was preserved.'
