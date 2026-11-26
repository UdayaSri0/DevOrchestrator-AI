#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX="${XDG_DATA_HOME:-$HOME/.local/share}/devorchestrator-ai/app"
BIN="${HOME}/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/128x128/apps"
command -v python3 >/dev/null || { echo 'python3 is required' >&2; exit 1; }
command -v node >/dev/null || { echo 'node is required' >&2; exit 1; }
command -v npm >/dev/null || { echo 'npm is required' >&2; exit 1; }
if [[ ! -x "$ROOT/backend/.venv/bin/uvicorn" || ! -x "$ROOT/frontend/node_modules/.bin/vite" ]]; then "$ROOT/scripts/setup.sh"; fi
(cd "$ROOT/frontend" && npm run build)
mkdir -p "$PREFIX/backend" "$PREFIX/frontend/dist" "$PREFIX/scripts" "$BIN" "$APPS"
cp -a "$ROOT/backend/." "$PREFIX/backend/"
rm -rf "$PREFIX/frontend/dist"
cp -a "$ROOT/frontend/dist" "$PREFIX/frontend/dist"
cp -a "$ROOT/scripts/." "$PREFIX/scripts/"
install -m 755 "$ROOT/scripts/launcher.sh" "$PREFIX/scripts/launcher.sh"
cat >"$BIN/devorchestrator-ai" <<EOF
#!/usr/bin/env bash
exec "$PREFIX/scripts/launcher.sh" "\$@"
EOF
chmod 755 "$BIN/devorchestrator-ai"
cat >"$APPS/devorchestrator-ai.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=DevOrchestrator AI
Comment=Local development workspace
Exec=$BIN/devorchestrator-ai
Icon=devorchestrator-ai
Terminal=false
Categories=Development;IDE;
EOF
if mkdir -p "$ICONS" 2>/dev/null && [[ -w "$ICONS" ]]; then
  install -m 644 "$ROOT/assets/devorchestrator-ai.svg" "$ICONS/devorchestrator-ai.svg"
  DESKTOP_ICON=devorchestrator-ai
else
  install -m 644 "$ROOT/assets/devorchestrator-ai.svg" "$PREFIX/devorchestrator-ai.svg"
  DESKTOP_ICON="$PREFIX/devorchestrator-ai.svg"
fi
sed -i "s|^Icon=.*|Icon=$DESKTOP_ICON|" "$APPS/devorchestrator-ai.desktop"
echo "Installed. Launch from the Applications menu or: $BIN/devorchestrator-ai"
