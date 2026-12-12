#!/usr/bin/env bash
# Launch the local Serena coder: llama-server hosting Serena as an MCP server.
# Usage: scripts/run_coder.sh [project-dir]  (default: ./workspace)
#   PORT=8091 CTX=4096 MODEL=/path/to/model.gguf ./scripts/run_coder.sh
set -euo pipefail

PROJ_DIR="${1:-$PWD/workspace}"
PORT="${PORT:-8091}"
CTX="${CTX:-4096}"
MODEL="${MODEL:-/home/walker/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf}"
ALIAS="${ALIAS:-gemma-4-E4B-qat}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LLAMA_SERVER="${LLAMA_SERVER:-$HOME/llama.cpp/build/bin/llama-server}"

# serena.mcp.json ships with a placeholder project path; generate the real one
MCP_CFG="$(mktemp -t serena-mcp-XXXX.json)"
sed "s|/path/to/target/project|$PROJ_DIR|g" "$REPO/config/serena.mcp.json" > "$MCP_CFG"

mkdir -p "$PROJ_DIR"

if ! sudo -n systemctl stop gdm 2>/dev/null; then
  echo "NOTE: could not stop GDM (sudo). Free RAM manually: sudo systemctl stop gdm" >&2
fi

exec systemd-run --user --scope --unit=serena-coder \
  "$LLAMA_SERVER" \
  -m "$MODEL" --alias "$ALIAS" \
  --host 127.0.0.1 --port "$PORT" \
  -ngl 999 -c "$CTX" -fa on -t 6 -b 512 -ub 512 \
  -ctk q4_0 -ctv q4_0 \
  --jinja --no-webui \
  --mcp-servers-config "$MCP_CFG"
