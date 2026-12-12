# Project State: serena-openui-coder

> **Last updated:** 2026-12-12
> **Current phase:** spike (verified) → build
> **Overall health:** green

---

## 1. Goal (1–2 sentences)
A fully local AI coder on the Jetson: llama.cpp serving the best small model for
Serena tool calls, hosting Serena as a native MCP server, with OpenUI as the
visual UI front-end. Deliverable = setup instructions + verified scripts.

## 2. Current Status
### Done
- [x] docs/setup.tex + compiled docs/setup.pdf (4 pp., letter) — mirrored README steps 0-9, rendered via pdflatex TeX Live 2022; layout visually verified pp. 1+3 (tables, listings, no clipping)
- [x] Pushed to GitHub: drwjkirkpatrick-web/serena-openui-coder — 2 commits (ad9da7c stack, ed1635c README setup steps 0-9); push verified `git ls-remote origin main` == HEAD; topics: jetson/serena/mcp/llama-cpp/openui/local-llm; remote = SSH alias github.com-hermes
- [x] Model choice grounded in 56-model Serena sweep (tiny-test-LLM, TTL-CLK-001): gemma-4-E4B-it-qat-UD-Q4_K_XL default (only full 10-turn agentic run); NeoHorse-1-4B documented as single-shot alternative
- [x] llama-server hosting Serena via `--mcp-servers-config` (Cursor format) — verified: "MCP warmup: 'serena' discovered 29 tools"
- [x] End-to-end 3-turn agent loop verified live: create_text_file → read_file → stop; countdown.py written correctly (~32 s wall)
- [x] OpenUI cloned to ~/projects/openui; local wiring grounded in backend/openui/config.py (OPENAI_BASE_URL env)
- [x] README with full setup instructions + gotchas; scripts/run_coder.sh, scripts/run_openui.sh; examples/agent_loop.py (verified logic)

### In Progress
- [ ] (none)

### Not Started
- [ ] Raise ctx beyond 4096 (KV maths in README; test 8k–12k with GDM off)
- [ ] Optional: NeoHorse-1-4B profile (more ctx, f16 KV, 2.7 GB)
- [ ] Optional: run OpenUI generate + Serena loop chained on one prompt

## 3. Architecture & Key Decisions
| Decision | Rationale | Date |
|---|---|---|
| llama-server hosts Serena (stdio MCP), not a separate agent daemon | native `--mcp-servers-config` + `/tools` execution bus; one process | 2026-12-12 |
| Default model gemma-4-E4B QAT (UD-Q4_K_XL) | only sustained 10/10 agentic run in sweep; plain Q4_K_M same model scored 0.0 | 2026-12-12 |
| Client-side agent loop (examples/agent_loop.py) | sweep-proven pattern; server does tool execution, client does turns | 2026-12-12 |
| Tool subset (2–4) per request | 29 schemas don't fit ctx 4096 with any useful payload | 2026-12-12 |

## 4. Blockers & Risks
- **Risk:** /tools entries are keyed `tool` + `definition.function` — a rename or version bump in llama.cpp breaks the loop client (watch changelogs).
- **Risk:** plain-QAT confusion — only `-qat-GGUF` repos (unsloth) carry the Q4_K_XL UD file.

## 5. Next Step (only ONE)
> **Next:** raise ctx beyond 4096 (KV maths in README; test 8k-12k with GDM off) — first candidate for the "Not Started" list above.

## 6. Environment & Tooling Notes
- llama.cpp v1.1.1-dev at ~/llama.cpp/build/bin/llama-server (MCP flags verified)
- Serena 2.1.0 at ~/.local/bin/serena
- Model: /home/walker/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf (4.0 GB)
- OpenUI: ~/projects/openui (wandb/openui); backend venv via uv
- Ports: llama-server :8091, OpenUI :7878, both loopback
- GDM must be stopped for RAM; systemd-run --user --scope to dodge Hermes memcg

## 7. Recent Session Log
- 2026-12-12: created repo, verified llama-server+Serena MCP end-to-end (3-turn countdown demo), OpenUI cloned+grounded, README/scripts/example written
- 2026-12-12: README full from-scratch CLI setup (steps 0-9) grounded in live installs; gh re-auth via device flow; repo created + pushed to drwjkirkpatrick-web/serena-openui-coder (verified read-back); topics set

## 8. References
- Sweep data: ~/projects/tiny-test-LLM/ (leaderboard.md, manifest.json)
- llama.cpp MCP parser: ~/llama.cpp/tools/server/server-mcp.cpp (Cursor format), routes in server.cpp ~line 319
- OpenUI endpoint wiring: ~/projects/openui/backend/openui/config.py (OPENAI_BASE_URL)
