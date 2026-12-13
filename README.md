# Serena + OpenUI Local Coder

**A fully local AI coder for the Jetson 8GB: [llama.cpp](https://github.com/ggml-org/llama.cpp) serving a small model, hosting [Serena](https://github.com/oraios/serena) as a native MCP tool server, and [OpenUI](https://github.com/wandb/openui) as the visual UI-generation front-end. No cloud API keys, no outbound calls.**

Verified working end-to-end 2026-12-12 on Jetson Orin Nano 8GB
(llama.cpp v1.1.1-dev, Serena 2.1.0, gemma-4-E4B-it-qat-UD-Q4_K_XL):
a 3-turn agent loop — model requested `create_text_file` → llama-server executed it
through the MCP bus → file written → model read it back and confirmed.
~16 tok/s generation, ~32 s wall for the whole loop.

## Why this stack

| Piece | Role | Port |
|---|---|---|
| `llama-server` | serves the model (OpenAI-compatible API) **and hosts Serena's 29 tools via MCP**, executes tool calls server-side | `:8091` |
| Serena | real code tools: `create_text_file`, `read_file`, `replace_content`, `search_for_pattern`, symbols, … | subprocess over stdio MCP |
| OpenUI | browser UI: describe UI in English, watch it render live, convert HTML → React/Svelte | `:7878` |
| Agent loop | thin client (`examples/agent_loop.py`) that chats and executes tools | — |

## The model: what actually works for Serena tool calls

Pick from measured behaviour, not marketing — a 56-model sweep (this machine,
2026-12-12, identical task + Serena bridge, `tiny-test-LLM` repo, `TTL-CLK-001`)
found only a handful of small models that can genuinely drive tools:

| Model | Score /10 | Agentic behaviour | Notes |
|---|---|---|---|
| **gemma-4-E4B-it-qat-UD-Q4_K_XL** ← default here | 7.25 | **only model to sustain a full 10-turn / 10-tool-call Serena run** | 4.0 GB, QAT 4-bit (trains the quant in); the plain `Q4_K_M` of the same model scored **0.0** — buy the quant that was trained, not just converted |
| NeoHorse-1-4B-Q4_K_M | 7.75 | highest score, but only 2 tool calls / 3 turns (mostly ignored tools) | 2.7 GB, f16 KV, ctx 16384 |
| smallthinker-3b | 7.55 | 1 turn, 0 tools (one-shot answer) | 23 tok/s |

**Default = gemma-4-E4B QAT**: sustained tool use is the trait that makes a coder,
and it was the only model that showed it at length. Swap the alias flags for
NeoHorse if you want the single-shot champion (it fits more context).

GGUFs used here (already in `~/models/` on this machine):
- `/home/walker/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf` — from HF `unsloth/gemma-4-E4B-it-qat-GGUF`
- `/home/walker/models/new-zoo/NeoHorse-1-4B-Q4_K_M.gguf`

## Full command-line setup — every step, in order

Copy-paste in this order. Lines marked `# ✓` are already done on this machine.
Debian/Ubuntu syntax; adjust for other distros.

**Step 0 — base tools (one-time):**

```bash
sudo apt update && sudo apt install -y git build-essential cmake curl pipx
pipx ensurepath && source ~/.bashrc                     # → ~/.local/bin on PATH
pip install --user "huggingface_hub[cli]"               # provides the `hf` CLI
curl -LsSf https://astral.sh/uv/install.sh | sh         # installs `uv`
```

**Step 1 — Serena, the MCP code-tool server:**

```bash
pipx install serena-agent                               # ✓ installed: v2.1.0
~/.local/bin/serena --version                           # → 2.1.0
```

Serena ships its own MCP server (`start-mcp-server`, transports:
`stdio`/`sse`/`streamable-http`). llama.cpp spawns Serena as a **stdio** MCP
subprocess — Cursor-compatible config format:

```json
{"mcpServers": {"serena": {
  "command": "/home/walker/.local/bin/serena",
  "args": ["start-mcp-server", "--project", "/path/to/your/project", "--transport", "stdio"],
  "timeout_ms": 60000}}}
```

See [`config/serena.mcp.json`](config/serena.mcp.json). Only `--project` changes:
point it at any repo you want the coder to work on.

**Step 2 — llama.cpp, build `llama-server` (v1.1+ required for the MCP flags):**

```bash
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp          # ✓
cmake -S ~/llama.cpp -B ~/llama.cpp/build -DGGML_CUDA=ON
cmake --build ~/llama.cpp/build --target llama-server -j
~/llama.cpp/build/bin/llama-server --version                         # v1.1.x verified
```

**Step 3 — model GGUF (verify the file lands; 4.2 GB):**

```bash
hf download unsloth/gemma-4-E4B-it-qat-GGUF \
  --include "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf" --local-dir ~/models

# resumable curl alternative:
curl -sL -C - -o ~/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf \
  https://huggingface.co/unsloth/gemma-4-E4B-it-qat-GGUF/resolve/main/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf

# load test (a corrupt file reports itself; desktop-held VRAM OOMs — stop GDM first):
llama-cli -m ~/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf -p hi -n 2 -c 512 -ngl 99 -fa on -st

# ✓ already on disk here: /home/walker/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf
```

**Step 4 — OpenUI, clone + install:**

```bash
gh repo clone wandb/openui ~/projects/openui                # ✓ (or: git clone https://github.com/wandb/openui)
cd ~/projects/openui/backend && uv sync --frozen --extra litellm   # ✓ creates .venv
```

**Step 5 — point Serena at a target project (one path in one line):**

```bash
cd ~/projects/serena-openui-coder
sed "s|/path/to/target/project|/home/you/some-project|" \
  config/serena.mcp.json > /tmp/serena.mcp.json     # throwaway dir for tests
# ✓ scripts/run_coder.sh does this sed automatically — no manual JSON edit needed
```

### 6. Launch the coder stack (llama-server hosting Serena)

```bash
sudo systemctl stop gdm      # free the ~2 GB the desktop holds (restore: sudo systemctl start gdm)

systemd-run --user --scope --unit=serena-coder \
  ~/llama.cpp/build/bin/llama-server \
  -m /home/walker/models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf \
  --alias gemma-4-E4B-qat \
  --host 127.0.0.1 --port 8091 \
  -ngl 999 -c 4096 -fa on -t 6 -b 512 -ub 512 \
  -ctk q4_0 -ctv q4_0 \
  --jinja --no-webui \
  --mcp-servers-config /home/walker/projects/serena-openui-coder/config/serena.mcp.json
```

or just: `scripts/run_coder.sh [project-dir]`

Verify the wiring ~10 s after launch:

```bash
curl -s http://127.0.0.1:8091/tools | head -c 300     # → 29 serena_* MCP tools
```

Verified on startup: `srv  start: MCP warmup: 'serena' discovered 29 tools`. ✓

**Flags that are load-bearing (discovered the hard way):**
- **Never pass `--chat-template`.** Explicit template names + `--jinja` render a
  3-token empty prompt in v1.1.1 — the model never sees your request. The GGUF's
  embedded template is right for every arch tested.
- `-ctk/-ctv q4_0` — Gemma-4 KV is big (35,840 B/token uncompressed); quantized KV
  is what makes ctx 4096+ fit beside 4 GB weights on 8 GB. Need a bigger brain?
  Memory maths: usable ctx ≈ (4.3 GB − weights) / 35,840 B → ~8–12k with the
  desktop off. Raise `-c`, watch MemAvailable.
- `systemd-run --user --scope` — Hermes-terminal backgrounds run in a ~5 GB
  memcg cgroup that kills model loads mid-staging (`NvMapMemAllocInternalTagged
  error 12`). The systemd scope escapes it.
- `--alias` — this is the model id OpenUI and the agent use; keep it short.

### 7. Smoke-test the coder (30 seconds)

```bash
python3 examples/agent_loop.py --project-dir /tmp/demo
```

Expect: `turn 1 … EXEC serena_create_text_file OK` → `turn 3 FINAL` → `countdown.py`
exists. That is the whole local-coder loop, proven.

### 8. OpenUI — point it at the local model and run it

```bash
~/projects/serena-openui-coder/scripts/run_openui.sh
# or manually:
export OPENAI_API_KEY=xxx \
OPENAI_BASE_URL=http://127.0.0.1:8091/v1
cd ~/projects/openui/backend && .venv/bin/python -m openui
```

- `OPENAI_API_KEY=xxx` — llama-server ignores it, but OpenUI requires it set
  (grounded in `backend/openui/config.py`).
- Model dropdown is populated by polling `OPENAI_BASE_URL` → you get
  `gemma-4-E4B-qat` from the `--alias`.

### 9. Shutdown / cleanup

```bash
systemctl --user stop serena-coder.scope    # llama-server + its Serena subprocess die together
sudo systemctl start gdm                    # desktop back
```

Now: browser → `http://localhost:7878` → describe a component → it renders live,
generated by the local model. **Two products from one server**: OpenUI for
interactive UI generation, the Serena agent loop for repository edits —
both off the same `llama-server`.

## How the agent loop works (the part OpenUI doesn't do)

OpenUI generates single components; it does not edit your repo. The coder
loop is ~80 lines of client (see [`examples/agent_loop.py`](examples/agent_loop.py)):

1. `GET /tools` → llama-server lists the 29 MCP tools (incl. everything
   `serena_*`) with OpenAI function schemas.
2. `POST /v1/chat/completions` with `tools:` set → model answers with
   structured `tool_calls` (finish_reason `tool_calls`).
3. For each call: `POST /tools {"tool":"serena_create_text_file","params":{...}}`
   → llama-server resolves it through its MCP transport → Serena does the work.
4. Append `role:"tool"` result, loop until `finish_reason: stop`.

**Gotchas we hit (all reproduced, then fixed):**
- GET `/tools` entries use the key `tool` (not `name`) — schemas live under
  `definition.function`. Passing the wrong key silently sent **no** tools and the
  model improvised tool-call text in plain content that nothing executed.
- Tool names are prefixed by server: `serena_create_text_file`. POST `/tools`
  takes `{"tool": <full name>, "params": {...}}` with MCP arg names
  (`relative_path`/`content`, not `file_path`/`text`).
- Context budget: 29 full tool schemas will not fit alongside anything useful at
  ctx 4096. Send a **subset** (2–4 tools), or raise `-c` per the KV maths above.
- No system prompt magic needed: a short "use the tools, stop when done" line is
  enough for the E4B QAT model to loop correctly.

### Staged builds — the standing protocol (learned from a real failure, 2026-12-12)

Asking E4B-QAT at ctx 8192 to write an entire game inside ONE
`create_text_file` arguments-string failed deterministically: the call hit
`finish=length` mid-JSON at 5,400 tokens (15.5 tok/s), llama-server logged
`Failed to parse tool call arguments as JSON`
(`json.exception.parse_error.101`), Serena created a **0-byte file** — and the
next turn, which replays the 5,400-token assistant message, overflowed ctx and
returned HTTP 500. Two compounding failure modes: truncation inside the
tool-call JSON, then context overflow from replay.

The driver (`scripts/run_quality_test.py`) now enforces the **staged-build
protocol** (first standardized in `lfm3-serena-html-test`):
1. Turn 1 creates a small working skeleton with named markers
   (`/*__OBSTACLES__*/`, `/*__COLLECT__*/`, …).
2. Every later turn swaps exactly ONE marker with one `replace_content` call —
   never rewrites the whole file.
3. If `prompt_tokens > 7300` (~0.89 × ctx 8192, measured context overflow from
   replay), the driver compacts history: system + original prompt + a
   compaction notice + the 3 most recent messages.

Measured at ctx 8192 (`-c 8192`, q4_0 KV = 293 MB, weights 4.03 GB): llama-server
+ Serena hold ~6.6 GB used, leaving **~945 MB headroom** on the 8 GB board with
GDM off — don't run OpenUI image generation in parallel during test builds.
Generation: 15.5 tok/s at ctx 8192 vs 16.1 at 4096 (KV quantization makes the
bigger window nearly free).

## Security notes

- `--mcp-servers-config` force-limits CORS to localhost — good; keep it that way.
- Serena's tools can write files **inside the project you pass to `--project`**.
  Use throwaway project dirs for experiments; don't point `--project` at repos
  with uncommitted work.
- Everything binds `127.0.0.1`. Don't flip to `0.0.0.0` without understanding
  `--allow-unauthenticated-tools`.
- Memory (Hermes): web-brief policy is https-only; this stack is loopback-only
  by design.

## File map

- `config/serena.mcp.json` — MCP server definition (edit `--project` arg)
- `scripts/run_coder.sh` — launches llama-server + Serena for a project dir
- `scripts/run_openui.sh` — launches OpenUI pointed at the local server
- `examples/agent_loop.py` — the verified 3-turn local coder loop
- `scripts/run_quality_test.py` — staged-build quality-test driver (skeleton +
  markers, compaction guard, 10-component programmatic grader)
- `scripts/run_scaffold_test.py` — fully-scaffolded variant (7 driver-authored
  steps, per-step reviews + fix loop, harness marker splices, resume flags)
- `config/run-llama-server.sh` — the verified server launch (E4B-QAT,
  ctx 8192, q4_0 KV, MCP Serena, :8091)
- `config/driver-base-cfg.json` — staged driver sampling/settings
- `config/scaffold-cfg.json` — scaffold driver sampling/settings
- `prompts/SOC-XMAS-001.txt` — the 2,399-char Christmas action-game test prompt
- `docs/setup.tex` / `docs/setup.pdf` — the same setup directions as a
  printable 4-page PDF (pdflatex; rebuild: `pdflatex docs/setup.tex` ×2)
- `Project_state.md` — living state doc

## Results: one-shot vs staged vs scaffolded (2026-12-12)

Same 2,399-char prompt (`prompts/SOC-XMAS-001.txt`), same model, same server,
same 10-point grader (`scripts/run_quality_test.py verify()`):

| Protocol | Grade | What happened |
|---|---|---|
| One-shot (one giant tool call) | 0.2/10 | Truncation mid-JSON → 0-byte artifact |
| Model self-staging (markers + own plan) | 6.7/10 | Post-compaction rewrites regressed features (enemies lost) |
| **Driver-scaffolded + per-step reviews** | **9.5/10** | 16,596 B artifact, `node --check` clean, all markers resolved |

- Driver: `scripts/run_scaffold_test.py` — 7 exact steps, one marker each.
- **The harness splices marker replacements itself**: Serena's
  `replace_content` is symbol-aware and needs a language server; none exists
  for HTML (reproduced: `ValueError: No language servers available`) — so
  model outputs stay small and serena's LSP-free `create_text_file` /
  `read_file` carry the rest.
- **Auto-marker-needle fallback**: after models failed to reproduce exact
  needle text 7× in a row (a marker gets a listing-comment duplicate), the
  harness stitches the step's own marker token at its last occurrence.
- Resume flags: `python3 scripts/run_scaffold_test.py <ws> config/scaffold-cfg.json [start_step] [only 1,6]`
- Per-step review gate (`node --check` + anchor-removed + feature greps) and
  ≤2-turn fix loop are what bought the reliability; run logs land in
  `<ws>/run-scaffold/`.

## Credits

- Model choice from the `tiny-test-LLM` 56-model Serena benchmark (TTL-CLK-001)
- llama.cpp MCP hosting: Cursor-compatible `--mcp-servers-config` (verified v1.1.1)
- OpenUI by W&B — `git clone https://github.com/wandb/openui`
