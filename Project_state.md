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
- [x] README with full setup instructions + gotchas; scripts/run_coder.sh, scripts/run_openui.sh; examples/agent_loop.py (verified logic)
- [x] OpenUI cloned to ~/projects/openui; local wiring grounded in backend/openui/config.py (OPENAI_BASE_URL env); venv built (uv sync), server VERIFIED serving :7878 (HTTP 200) on the local model
- [x] ctx 8192 profile verified on the board: KV 293 MB (q4_0), ~945 MB headroom after load with GDM off, 15.5 tok/s generation vs 16.1 at 4096
- [x] Staged-build quality-test driver scripts/run_quality_test.py (skeleton + markers, one replace_content per turn, compaction guard at prompt_tokens>7300, 10-component grader incl. node --check); prompt versioned at prompts/SOC-XMAS-001.txt (2,387 chars)
- [x] README staged-build failure doc: single-shot whole-file tool-call → finish=length mid-JSON → 0-byte artifact + replay-overflow 500 (reproduced)

### In Progress
- [ ] SOC-XMAS-001 run 3 (model self-stages; staged protocol verified: turn 1 skeleton finish=tool_calls, 2,669 tok, 8,651 B artifact) — driver PID 18235, ≤14 turns / 40-min wall
- [ ] SOC-XMAS fully-scaffolded run 4 prepared: scripts/run_scaffold_test.py — driver authors every step (7 exact micro-prompts, exact 6-marker anchors), programmatic review after EVERY step (node --check + markers + step-feature greps), ≤2 fix turns per step, 3-strike length giveup; reuses verify() from run_quality_test for the same 10-point grade

### Not Started
- [ ] Test ctx 12288 (KV 440 MB — compute-buffer fit is the question; headroom check first)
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
- **Risk:** ctx-8192 headroom is thin (~945 MB after load) — don't co-run OpenUI generation or a second model during agent builds; watch MemAvailable.
- **Risk (mitigated):** long single-tool-call outputs truncate mid-JSON → staged-build protocol is the counter (enforced in run_quality_test.py).

## 5. Next Step (only ONE)
> **Next:** collect the SOC-XMAS-001 result when the driver exits (grade.json + agent_log.jsonl), record score + per-component breakdown in README/state, and commit run artifacts (PROMPT.txt already tracked; workspace/ stays gitignored).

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
- 2026-12-12: setup directions PDF (docs/setup.pdf, 4 pp.) committed + pushed
- 2026-12-12: quality test launched at ctx 8192: run 1 failed (single-shot whole-game tool-call JSON truncation → 0-byte artifact → replay-overflow 500); driver rewritten to staged-build protocol (skeleton + markers, compaction guard); OpenUI installed + verified serving :7878; run 2 in flight; findings mirrored into tiny-test-LLM + lfm3-serena-html-test READMEs

## 8. References
- Sweep data: ~/projects/tiny-test-LLM/ (leaderboard.md, manifest.json)
- llama.cpp MCP parser: ~/llama.cpp/tools/server/server-mcp.cpp (Cursor format), routes in server.cpp ~line 319
- OpenUI endpoint wiring: ~/projects/openui/backend/openui/config.py (OPENAI_BASE_URL)
