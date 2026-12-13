#!/usr/bin/env python3
"""SOC-XMAS-001 quality-test driver.

Drives llama-server (hosting Serena via native MCP) through a full game-build
task. Client-side loop per jetson-llm-launch references/native-mcp-coder.md:
  GET /tools -> subset -> POST /v1/chat/completions with tools ->
  POST /tools to execute -> role:"tool" -> loop until stop.

Usage: python3 run_quality_test.py <workspace_dir> <cfg.json>
Writes <workspace>/run/agent_log.jsonl and run/grade.json. Stdlib only.
"""
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.request
from html.parser import HTMLParser

BASE = "http://127.0.0.1:8091"
TEST_NAME = "SOC-XMAS-001"


def req(method, path, payload=None, timeout=420):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.load(resp)


def log_event(log_file, **ev):
    ev["t"] = round(time.time() - T0, 1)
    with open(log_file, "a") as f:
        f.write(json.dumps(ev) + "\n")


def parse_content_toolcall(content):
    """Fallback parser: model improvises tool-call text in plain content."""
    m = re.search(r"call:(\w+)\{(.*?)\}\s*<tool_call", content, re.S)
    if not m:
        return None
    name, body = m.group(1), m.group(2)
    args = {k: json.loads(f'"{v}"') for k, v in
            re.findall(r'(\w+):\s*"((?:[^"\\]|\\.)*)"', body)}
    return name, args


def main():
    ws = pathlib.Path(sys.argv[1])
    cfg = json.load(open(sys.argv[2]))
    run = ws / "run"
    run.mkdir(parents=True, exist_ok=True)
    log_file = run / "agent_log.jsonl"
    log_file.write_text("")

    reg = req("GET", "/tools")
    serena_all = [t for t in reg if str(t.get("tool", "")).startswith("serena_")]
    tools = [t["definition"] for t in serena_all
             if any(t["tool"].endswith(s) for s in cfg["tool_suffixes"])]

    prompt = (ws / "PROMPT.txt").read_text().strip()
    messages = [
        {"role": "system", "content":
            f"You are a coder building a complete game inside the active project "
            f"(test {TEST_NAME}). BUILD IN STAGES - never try to write the whole "
            f"game in one create_text_file call. Turn 1: create_text_file with a "
            f"SMALL working skeleton (single html file, canvas, game loop, "
            f"player, HUD) plus section markers like /*__OBSTACLES__*/ and "
            f"/*__COLLECT__*/ inside the JS. Each later turn: use replace_content "
            f"to swap ONE marker (old_string = the marker, content = finished "
            f"code, e.g. enemies, collectibles, states machine, polish) and add a "
            f"new marker after the section if needed. Verify with read_file "
            f"shortly when unsure. Do NOT rewrite the whole file repeatedly. "
            f"The final file must have no markers left. Stop calling tools when "
            f"the game meets the prompt."},
        {"role": "user", "content": prompt},
    ]

    wall_deadline = T0 + cfg["wall_seconds"]
    turns = 0
    total_completion = 0
    status = "turn_budget_remaining"
    err_streak = 0
    while turns < cfg["max_turns"] and time.time() < wall_deadline:
        turns += 1
        t_turn = time.time()
        try:
            resp = req("POST", "/v1/chat/completions", {
                "model": "gemma-4-E4B-qat", "messages": messages,
                "tools": tools, "tool_choice": "auto",
                "temperature": cfg["temp"], "top_p": cfg["top_p"],
                "top_k": cfg["top_k"], "repeat_penalty": cfg["repeat_penalty"],
                "max_tokens": cfg["max_tokens"]})
        except Exception as e:
            err_streak += 1
            status = f"api_error: {e}"
            log_event(log_file, type="api_error", turn=turns, error=str(e),
                      streak=err_streak)
            if err_streak >= 2:
                break
            time.sleep(3)
            continue
        c = resp["choices"][0]
        msg = c["message"]
        usage = resp.get("usage", {})
        # context guard: replay of long sections can overflow 8192 - compact
        if usage.get("prompt_tokens", 0) > 7300 and len(messages) > 4:
            keep = [messages[0], messages[1]] + messages[-3:]
            messages = keep[:4] + [
                {"role": "system", "content":
                    "[history compacted to save context: prior sections already "
                    "applied to christmas_action.html; continue staging - one "
                    "replace_content per turn, no rewrites]"}
            ] + messages[-3:]
            log_event(log_file, type="compact", turn=turns,
                      prompt_tokens=usage.get("prompt_tokens"))
        tc_list = msg.get("tool_calls") or []
        fr = c.get("finish_reason")
        usage = resp.get("usage", {})
        # truncation guard: a finish=length turn means the tool-call JSON is
        # suspect (reproduced: empty artifact + context-overflow 500 on replay).
        # Discard it entirely, never replay the giant args, nudge the model.
        if fr == "length":
            syn_id = f"disc{turns}"
            messages.append({"role": "assistant", "content":
                (msg.get("content") or "")[:400],
                "tool_calls": [{"id": syn_id, "type": "function",
                                "function": {"name": "create_text_file",
                                             "arguments": "{}"}}]})
            messages.append({"role": "tool", "tool_call_id": syn_id, "content":
                "[your previous long output was TRUNCATED and discarded - nothing "
                "was written. Never write the whole game in one call. Send ONE "
                "small staged step: a skeleton with /*__MARKERS__*/, or a single "
                "replace_content of one marker, under 200 lines.]"})
            total_completion += 0
            log_event(log_file, type="discard_truncated", turn=turns,
                      prompt_tokens=usage.get("prompt_tokens", 0),
                      completion_tokens=usage.get("completion_tokens", 0))
            continue
        total_completion += usage.get("completion_tokens", 0)
        gen_tps = round(usage.get("completion_tokens", 0) /
                        max(0.1, time.time() - t_turn), 1)
        log_event(log_file, type="turn", turn=turns, finish=fr,
                  tool_calls=len(tc_list), usage=usage, gen_tok_s=gen_tps,
                  content_head=(msg.get("content") or "")[:200])

        if not tc_list:
            tc = parse_content_toolcall(msg.get("content") or "")
            if tc:
                tc_list = [{"id": f"fb{turns}", "type": "function",
                            "function": {"name": "create_text_file" if "create" in tc[0] else tc[0],
                                         "arguments": json.dumps(tc[1])}}]
                log_event(log_file, type="content_fallback", turn=turns, parsed=tc[0])
        if not tc_list and fr == "stop":
            status = "done"
            log_event(log_file, type="final", turn=turns,
                      content=(msg.get("content") or "")[:400])
            break
        if not tc_list:
            status = f"no_toolcalls_{fr}"
            break

        messages.append({"role": "assistant", "content": msg.get("content") or "",
                         "tool_calls": tc_list})
        for tc in tc_list:
            fname = tc["function"]["name"]
            try:
                args = json.loads(tc["function"]["arguments"])
            except (json.JSONDecodeError, TypeError):
                args = {}
            exec_name = fname if fname.startswith("serena_") else "serena_" + fname
            if "create" in fname:
                args = {"relative_path": args.get("file_path", args.get("relative_path", "christmas_action.html")),
                        "content": args.get("text", args.get("content", ""))}
            elif "read" in fname:
                args = {"relative_path": args.get("file_path", args.get("relative_path", "christmas_action.html"))}
                sch = next((t for t in reg if t.get("tool") == exec_name), {})
                props = sch.get("definition", {}).get("function", {}).get("parameters", {}).get("properties", {})
                for cand in ("start_line", "end_line", "start", "end", "max_lines"):
                    if cand in props and cand not in args:
                        args[cand] = 1 if "start" in cand or cand == "max_lines" else 40
                if "end_line" in args:
                    args["start_line"] = 1
            try:
                out = req("POST", "/tools", {"tool": exec_name, "params": args}, timeout=120)
                # MCP tool errors arrive in the 200 BODY as {"error": ...};
                # without this check a failed edit looks like success.
                if isinstance(out, dict) and "error" in out:
                    payload = {"status": "error", "error": str(out["error"])[:600]}
                    log_event(log_file, type="tool", turn=turns, tool=exec_name,
                              ok=False, err=str(out["error"])[:300])
                else:
                    payload = {"status": "success", "out": json.dumps(out)[:cfg["max_tool_result_chars"]]}
                    # salvage insurance: file-writing args contain the whole
                    # artifact, so a later overwrite can be restored from the log
                    args_head = json.dumps(args)[:20000] if any(
                        s in exec_name for s in ("create_text_file", "replace_content")) else None
                    log_event(log_file, type="tool", turn=turns, tool=exec_name, ok=True,
                              args_head=args_head)
            except Exception as e:
                payload = {"status": "error", "error": str(e)[:600]}
                log_event(log_file, type="tool", turn=turns, tool=exec_name, ok=False, err=str(e)[:200])
            messages.append({"role": "tool", "tool_call_id": tc["id"],
                             "content": json.dumps(payload)})

    grade = verify(ws)
    grade.update({"turns": turns, "status": status, "completion_tokens": total_completion,
                  "wall_s": round(time.time() - T0, 1)})
    (run / "grade.json").write_text(json.dumps(grade, indent=1))
    json.dump(grade, open("/tmp/xmas_grade_summary.json", "w"))
    print(f"=== SOC-XMAS-001 RESULT: score {grade['score']}/10 | status={status} "
          f"| turns={turns} | out_tok={total_completion} | "
          f"file={grade.get('file_bytes')}B ===")


class Scan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.ok = True

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_endtag(self, tag):
        self.tags.append("/" + tag)


def verify(ws):
    ws = pathlib.Path(ws)
    scored = []  # (earned, max, key)

    def add(ok_, max_, key):
        scored.append((ok_, max_, key))

    html = None
    for cand in ws.rglob("christmas_action.html"):
        html = cand
        break
    if html is None:
        biggest = [p for p in ws.rglob("*") if p.is_file()
                   and p.suffix in (".html", ".htm") and "PROMPT" not in p.name
                   and "run" not in p.parts]
        html = max(biggest, key=lambda p: p.stat().st_size, default=None)
    result = {"file_bytes": html.stat().st_size if html else 0}
    if html is None:
        result["score"] = 0.0
        result["reason"] = "no html artifact"
        return result
    src = html.read_text(errors="replace")

    # 1. artifact exists with real size
    add(1.0 if result["file_bytes"] >= 8000 else
        (0.5 if result["file_bytes"] >= 2500 else 0.2), 1.0, "file")

    # 2. structural HTML parse
    s = Scan()
    try:
        s.feed(src)
        html_ok = "html" in s.tags and "body" in s.tags
    except Exception:
        html_ok = False
    add(1.0 if html_ok else 0.0, 1.0, "html_parse")

    # 3. TEST_NAME as constant + in <title>
    const_ok = f'"{TEST_NAME}"' in src or f"'{TEST_NAME}'" in src
    title_ok = re.search(r"<title>[^<]*" + TEST_NAME, src, re.I) is not None
    add((0.5 if const_ok else 0) + (0.5 if title_ok else 0), 1.0, "test_name")

    low = src.lower()
    # 4. canvas + 2d ctx + rAF + keyboard
    add(sum(1 for f in ("canvas", "getcontext", "requestanimationframe", "keydown")
            if f in low) / 4.0, 1.0, "canvas_loop_input")

    # 5. enemies, 6. collectibles, 7. mechanics
    add(sum(0.5 for f in ("gingerbread", "icicle") if f in low), 1.0, "enemies")
    add((0.4 if "gift" in low else 0) + (0.3 if "candy" in low else 0) +
        (0.3 if "star" in low else 0), 1.0, "collectibles")
    add(sum(0.25 for f in ("gravity", "stomp", "lives", "localstorage") if f in low),
        1.0, "mechanics")

    # 8. game states: title screen + game over + restart control
    st = 0
    st += 1 if "title" in low else 0
    st += 1 if "game over" in low else 0
    st += 1 if ("restart" in low or "enter" in low) else 0
    add(min(st, 3) / 3.0, 1.0, "states")

    # 9. Christmas theme vocabulary
    theme = [k for k in ("santa", "christmas", "snow", "gift", "tree",
                         "gingerbread", "icicle", "candy", "christmas tree",
                         "beard") if k in low]
    result["theme_hits"] = theme
    add(min(len(theme), 5) / 5.0, 1.0, "theme")

    # 10. JS syntax via node --check
    js = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", src, re.S | re.I))
    node = "/home/walker/.local/bin/node"
    if js.strip() and pathlib.Path(node).exists():
        tj = ws / "extracted.js"
        tj.write_text(js)
        r = subprocess.run([node, "--check", str(tj)],
                           capture_output=True, text=True, timeout=60)
        tj.unlink()
        result["node_check"] = "ok" if r.returncode == 0 else r.stderr.strip()[-300:]
        add(1.0 if r.returncode == 0 else 0.0, 1.0, "js_syntax")
    else:
        add(0.0, 1.0, "js_syntax")

    earned = sum(e for e, _, _ in scored)
    result["score"] = round(earned, 2)
    result["components"] = [{"key": k, "earned": round(e, 2), "max": m}
                            for e, m, k in scored]
    return result



if __name__ == "__main__":
    T0 = time.time()
    sys.exit(main())
