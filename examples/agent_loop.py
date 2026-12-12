#!/usr/bin/env python3
"""Local coder loop: chat with llama-server, execute its tool calls via /tools.

Verified 2026-12-12: gemma-4-E4B-qat + serena MCP, 3 turns, file created+read back.

Usage:
  python3 agent_loop.py --project-dir /tmp/demo [--task "describe what to build"]
  Requires a running llama-server started with --mcp-servers-config pointing
  Serena at the same project dir (see scripts/run_coder.sh).

Stdlib only.
"""
import argparse
import json
import pathlib
import re
import sys
import urllib.request

BASE = "http://127.0.0.1:8091"
MAX_TURNS = 6
TOOL_KEYS = ("create_text_file", "read_file")  # small subset: 29 schemas > ctx 4096


def req(method, path, payload=None, timeout=120):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.load(resp)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", default="/tmp/serena-coder-demo")
    ap.add_argument("--task", help="what to build; default = countdown.py demo")
    args = ap.parse_args()

    reg = req("GET", "/tools")
    serena = [t for t in reg if str(t.get("tool", "")).startswith("serena_")]
    tools = [t["definition"] for t in serena if t["tool"].endswith(TOOL_KEYS)]
    if not tools:
        print("No serena_* tools in /tools — was llama-server started with "
              "--mcp-servers-config? See scripts/run_coder.sh")
        return 1
    print(f"wired {len(tools)}/{len(serena)} serena tools via MCP")

    task = args.task or (f"Use create_text_file to create countdown.py: a Python 3 "
                         f"program that prints 5 down to 1, one per line. Then "
                         f"read it back to confirm, then finish.")
    messages = [
        {"role": "system", "content":
            "You are a coding assistant. Use the provided tools to create and "
            "verify files. When done, stop calling tools."},
        {"role": "user", "content": task},
    ]

    for turn in range(1, MAX_TURNS + 1):
        resp = req("POST", "/v1/chat/completions", {
            "model": "gemma-4-E4B-qat", "messages": messages, "tools": tools,
            "tool_choice": "auto", "temperature": 0.3, "max_tokens": 900})
        msg = resp["choices"][0]["message"]
        tool_calls = msg.get("tool_calls") or []
        print(f"[turn {turn}] tool_calls={len(tool_calls)}")
        if not tool_calls:
            print("FINAL:", (msg.get("content") or "")[:300])
            break
        messages.append({"role": "assistant", "content": msg.get("content") or "",
                         "tool_calls": tool_calls})
        for tc in tool_calls:
            args = json.loads(tc["function"]["arguments"])
            exec_name = tc["function"]["name"]
            if not exec_name.startswith("serena_"):
                exec_name = "serena_" + exec_name
            if "create" in exec_name:  # map model arg-name drift -> MCP arg names
                args = {"relative_path": args.get("file_path",
                        args.get("relative_path", "code.py")),
                        "content": args.get("text", args.get("content", ""))}
            elif "read" in exec_name:
                args = {"relative_path": args.get("file_path",
                        args.get("relative_path", "code.py"))}
            body = {"tool": exec_name, "params": args}
            try:
                out = req("POST", "/tools", body)
                print(f"    EXEC {exec_name} OK: {str(out)[:100]}")
                result = {"status": "success", "result": json.dumps(out)[:2800]}
            except Exception as e:  # surface tool errors back into the loop
                print(f"    EXEC {exec_name} ERR: {e}")
                result = {"status": "error", "error": str(e)}
            messages.append({"role": "tool", "tool_call_id": tc["id"],
                             "content": json.dumps(result)})
    else:
        print("(turn budget reached)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
