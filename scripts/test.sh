#!/usr/bin/env bash
set -euo pipefail
repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_dir"
backend/.venv/bin/python -m pytest -q backend/tests bridge/tests scripts/tests
npm --prefix frontend run build
