#!/bin/bash
# llama-server launcher for the Serena + OpenUI local coder stack (Jetson 8GB).
# Canonically verified 2026-12-12: health :8091, "Serena discovered 29 tools",
# ctx 8192, q4_0 KV (293 MB) + 4.22 GB weights -> ~945 MB RAM headroom with GDM off.
# 15.5 tok/s at ctx 8192 (vs 16.1 at 4096). Never --chat-template together with --jinja.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
exec env -u PYTHONPATH -u PYTHONHOME systemd-run --user --scope \
  --unit=xmas-coder-serve \
  /home/walker/llama.cpp/build/bin/llama-server \
  -m /home/walker/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf \
  --alias gemma-4-E4B-qat \
  --host 127.0.0.1 --port 8091 \
  -ngl 999 -c 8192 -fa on -np 1 -t 6 -b 512 -ub 512 \
  --jinja --no-webui \
  -ctk q4_0 -ctv q4_0 \
  --mcp-servers-config "${HERE}/serena.mcp.json"
# verify:  curl -s http://127.0.0.1:8091/health
# tools:   curl -s http://127.0.0.1:8091/tools | python3 -c "import sys,json;print(len(json.load(sys.stdin)))"
