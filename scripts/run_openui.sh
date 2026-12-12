#!/usr/bin/env bash
# Launch OpenUI pointed at the local llama-server (Serena coder).
# Prereq: llama-server running on :8091 (scripts/run_coder.sh) and OpenUI cloned
# at $OPENUI_DIR with uv available.
set -euo pipefail

LLAMA_BASE="${LLAMA_BASE:-http://127.0.0.1:8091/v1}"
OPENUI_DIR="${OPENUI_DIR:-$HOME/projects/openui/backend}"

cd "$OPENUI_DIR"
if [ ! -d .venv ]; then
  echo "Creating OpenUI venv (uv sync --frozen --extra litellm) ..."
  uv sync --frozen --extra litellm
fi
source .venv/bin/activate

export OPENAI_API_KEY="${OPENAI_API_KEY:-xxx}"        # llama-server ignores it; OpenUI requires it
export OPENAI_BASE_URL="$LLAMA_BASE"
exec python -m openui
