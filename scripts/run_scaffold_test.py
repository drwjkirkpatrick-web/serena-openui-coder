#!/usr/bin/env python3
"""SOC-XMAS fully-scaffolded quality test (run: 'scaffold').

Driver-AUTHORED micro-prompts: the task is decomposed into 7 exact steps, each
with one marker anchor; after EVERY step the driver runs a programmatic review
(node --check on the extracted JS, marker accounting, feature greps, size) and
feeds the verdict back. Failed reviews get up to 2 fix turns before advancing.

Builds the same overall project (same spec + same 10-component grader as
run_quality_test.py) so the two protocols are comparable:
  run 3 = model self-stages (markers suggested, model picks order/size)
  run 4 = driver scaffolds every step + reviews each step

Usage: python3 run_scaffold_test.py <workspace_dir> <cfg.json>
Writes <workspace>/run-scaffold/scaffold_log.jsonl + grade.json. Stdlib only.
"""
import json
import pathlib
import re
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8091"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from run_quality_test import verify  # single source of truth for grading

GAME = "christmas_action.html"
STEPS = [
    {"kind": "create", "marker": None,
     "text": "STEP 1/7 - SKELETON. create_text_file christmas_action.html: "
             "complete runnable skeleton - <!DOCTYPE html>, <title> with "
             "SOC-XMAS-001, const SOC_XMAS_001 = \"SOC-XMAS-001\", canvas "
             "960x540, rAF loop with delta-time, ground line, a rect-drawn "
             "Santa that runs right, HUD text (score/lives/distance), keyboard "
             "listeners (arrows/A-D/Space/S/Enter/R), and these EXACT six JS "
             "comment markers, each on its own line inside the <script>: "
             "/*__WORLD__*/ /*__PHYSICS__*/ /*__OBSTACLES__*/ /*__COLLECT__*/ "
             "/*__LEVELS__*/ /*__STATES__*/"},
    {"marker": "/*__WORLD__*/",
     "text": "STEP 2/7. replace_content with old_string = the exact marker "
             "/*__WORLD__*/ and content = parallax world code: night sky + "
             "moon, three depths of recycled falling snow, two snowy hill "
             "layers, decorated scenery trees; drawn each frame before the player."},
    {"marker": "/*__PHYSICS__*/",
     "text": "STEP 3/7. replace_content, old_string = /*__PHYSICS__*: content = "
             "Santa physics - gravity, Space jump with double jump, S slide "
             "(smaller hitbox), Left/Right or A/D speed nudge, ground clamping."},
    {"marker": "/*__OBSTACLES__*/",
     "text": "STEP 4/7. replace_content, old_string = /*__OBSTACLES__*/: content = "
             "obstacles - gingerbread men walkers (stomp by landing on top for "
             "+25) and falling icicles; axis-aligned box collisions; side or "
             "below hit costs one life, red flash, 1 s invincibility."},
    {"marker": "/*__COLLECT__*/",
     "text": "STEP 5/7. replace_content, old_string = /*__COLLECT__*/: content = "
             "collectibles - wrapped gifts +10, candy canes +5, rare stars +50; "
             "add to score in the HUD; best score saved to localStorage key "
             "\"SOC-XMAS-001\"."},
    {"marker": "/*__LEVELS__*/",
     "text": "STEP 6/7. replace_content, old_string = /*__LEVELS__*/: content = "
             "difficulty - every 30 s scroll speed +10% and spawn rate up; "
             "every 500 m a \"LEVEL n\" banner with a decorated checkpoint tree."},
    {"marker": "/*__STATES__*/",
     "text": "STEP 7/7. replace_content, old_string = /*__STATES__*/: content = "
             "states - TITLE screen (press Enter; shows name, SOC-XMAS-001, "
             "controls), PLAYING, GAME OVER (final score/distance/best; R or "
             "Enter restarts). After this step NO markers may remain."},
]
FEATURE_GREPS = [
    ["snow", "moon"], ["gravity", "slide"], ["gingerbread", "icicle"],
    ["gift", "candy", "localstorage"], ["level", "banner"], ["game over", "title"],
]
FIX_MAX = 2


def req(method, path, payload=None, timeout=420):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.load(resp)


def review_file(ws, step_idx):
    """Programmatic per-step review: syntax + anchoring + step features."""
    html = next((p for p in ws.rglob(GAME) if p.is_file()), None)
    out = {"step": step_idx, "file_bytes": 0, "js_ok": False,
           "markers_left": None, "lines": 0, "greps": []}
    if html is None:
        out["issues"] = [f"{GAME} missing"]
        return out
    src = html.read_text(errors="replace")
    out["file_bytes"] = html.stat().st_size
    out["lines"] = src.count("\n") + 1
    js = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", src, re.S | re.I))
    node = "/home/walker/.local/bin/node"
    if js.strip() and pathlib.Path(node).exists():
        tj = ws / "extracted_scaffold.js"
        tj.write_text(js)
        r = subprocess_run(node, ["--check", str(tj)])
        tj.unlink()
        out["js_ok"] = (r == "")
        if not out["js_ok"]:
            out.setdefault("issues", []).append("JS syntax: " + r[-220:])
    left = [STEPS[i]["marker"] for i in range(1, len(STEPS))
            if STEPS[i]["marker"] in src]
    out["markers_left"] = left
    if step_idx is not None and 1 <= step_idx <= len(FEATURE_GREPS):
        low = src.lower()
        missing = [k for k in FEATURE_GREPS[step_idx - 1] if k not in low]
        out["greps"] = {"found": [k for k in FEATURE_GREPS[step_idx - 1]
                                  if k in low], "missing": missing}
        if missing:
            out.setdefault("issues", []).append(f"missing features: {missing}")
    # step-0 special: the six markers must exist after skeleton
    if step_idx == 0:
        need = ["/*__WORLD__*/", "/*__PHYSICS__*/", "/*__OBSTACLES__*/",
                "/*__COLLECT__*/", "/*__LEVELS__*/", "/*__STATES__*/"]
        miss = [m for m in need if m not in src]
        out["markers_required"] = need
        out["markers_missing"] = miss
        if miss:
            out.setdefault("issues", []).append(f"markers missing: {miss}")
    return out


def subprocess_run(node, args):
    import subprocess
    r = subprocess.run([node] + args, capture_output=True, text=True, timeout=60)
    return "" if r.returncode == 0 else (r.stderr or "syntax error")


def main():
    ws = pathlib.Path(sys.argv[1])
    cfg = json.load(open(sys.argv[2]))
    run = ws / "run-scaffold"
    run.mkdir(parents=True, exist_ok=True)
    log_file = run / "scaffold_log.jsonl"
    log_file.write_text("")

    def log_ev(**ev):
        ev["t"] = round(time.time() - T0, 1)
        with open(log_file, "a") as f:
            f.write(json.dumps(ev) + "\n")

    reg = req("GET", "/tools")
    serena_all = [t for t in reg if str(t.get("tool", "")).startswith("serena_")]
    tools = [t["definition"] for t in serena_all
             if any(t["tool"].endswith(s) for s in cfg["tool_suffixes"])]

    messages = [
        {"role": "system", "content":
            "You are a coder improving christmas_action.html step by step under "
            "a harness that reviews every step. Follow the current STEP exactly: "
            "one tool call per step, one marker at a time. Do not rewrite the "
            "whole file. Do not jump ahead. When the last step passes review, "
            "stop calling tools."},
        {"role": "user", "content":
            (ws / "PROMPT.txt").read_text().strip() +
            "\n\nA harness will now drive you through 7 scaffolded steps with "
            "a review after each. Wait for each STEP message."}]

    wall_deadline = T0 + cfg["wall_seconds"]
    for step_idx, step in enumerate(STEPS):
        if time.time() > wall_deadline:
            log_ev(type="wall_stop", step=step_idx)
            break
        turns = 0
        while True:
            turns += 1
            try:
                resp = req("POST", "/v1/chat/completions", {
                    "model": "gemma-4-E4B-qat", "messages": messages,
                    "tools": tools, "tool_choice": "auto",
                    "temperature": cfg["temp"], "top_p": cfg["top_p"],
                    "top_k": cfg["top_k"],
                    "repeat_penalty": cfg["repeat_penalty"],
                    "max_tokens": cfg["max_tokens"]})
            except Exception as e:
                log_ev(type="api_error", step=step_idx, error=str(e)[:200])
                time.sleep(3)
                continue
            usage = resp.get("usage", {})
            if usage.get("prompt_tokens", 0) > 7300 and len(messages) > 4:
                messages = messages[:2] + [
                    {"role": "system", "content":
                     "[history compacted; christmas_action.html keeps all "
                     "applied steps; continue with the current STEP]"}] + \
                    messages[-3:]
            msg = resp["choices"][0]["message"]
            tc_list = msg.get("tool_calls") or []
            fr = resp["choices"][0].get("finish_reason")
            log_ev(type="turn", step=step_idx, attempt=turns, finish=fr,
                   usage=usage,
                   content_head=(msg.get("content") or "")[:160])
            if fr == "length":
                log_ev(type="discard_truncated", step=step_idx, attempt=turns)
                if turns >= 3:
                    log_ev(type="length_giveup", step=step_idx)
                    break
                messages.append({"role": "assistant", "content":
                    "[previous output was truncated and NOT applied - nothing "
                    "was written]"})
                messages.append({"role": "user", "content":
                    "Send the SAME step again in ONE small tool call under "
                    "~180 lines. " + step["text"][:120]})
                continue
            executed = False
            for tc in tc_list:
                fname = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"])
                except (json.JSONDecodeError, TypeError):
                    args = {}
                exec_name = fname if fname.startswith("serena_") else "serena_" + fname
                if "create" in fname:
                    args = {"relative_path": args.get("file_path", args.get(
                        "relative_path", GAME)),
                        "content": args.get("text", args.get("content", ""))}
                try:
                    out = req("POST", "/tools",
                              {"tool": exec_name, "params": args}, timeout=120)
                    ok = json.dumps(out)
                    executed = True
                except Exception as e:
                    ok = str(e)
                messages.append({"role": "assistant", "content":
                                 (msg.get("content") or "")[:600],
                                 "tool_calls": [tc]})
                messages.append({"role": "tool", "tool_call_id": tc["id"],
                                 "content": json.dumps(
                                     {"result": ok[:900]})[:1000]})
            if not executed:
                # model answered without a tool call: re-ask this step
                messages.append({"role": "assistant", "content":
                                 (msg.get("content") or "")[:400]})
                messages.append({"role": "user", "content":
                                 f"No tool call received for {step['text'][:28]}... "
                                 f"Send the tool call for this exact step now."})
                if turns >= 2:
                    log_ev(type="no_toolcall_giveup", step=step_idx)
                    break
                continue
            # REVIEW at each step
            rev = review_file(ws, step_idx if step["marker"] or step_idx == 0
                              else None)
            ok = (rev.get("js_ok") and not rev.get("issues"))
            log_ev(type="review", step=step_idx, attempt=turns, ok=ok, **{
                k: rev.get(k) for k in
                ("file_bytes", "lines", "js_ok", "markers_left",
                 "markers_missing", "greps", "issues") if k in rev})
            if ok or (not step["marker"]) and rev.get("markers_missing") == []:
                messages.append({"role": "user", "content":
                    f"REVIEW PASSED for {step['text'][:40]}... file "
                    f"{rev['file_bytes']}B/{rev['lines']} lines, JS syntax OK."
                    + (f" Markers still open: {rev['markers_left']}."
                       if rev.get("markers_left") else "")})
                break
            if turns > FIX_MAX:
                log_ev(type="review_giveup", step=step_idx, review=rev)
                messages.append({"role": "user", "content":
                    f"REVIEW FAILED after 2 fixes ({rev.get('issues')}). "
                    f"Advancing anyway; next step still applies."})
                break
            messages.append({"role": "user", "content":
                f"REVIEW FAILED: {rev.get('issues')}. Send a fix tool call now "
                f"for the same step. " + step["text"][:90]})

    rev = review_file(ws, len(STEPS) - 1)
    grade = verify(ws)
    grade.update({"protocol": "scaffold", "final_markers_left": rev.get("markers_left"),
                  "final_lines": rev.get("lines")})
    (run / "grade.json").write_text(json.dumps(grade, indent=1))
    print(f"=== SCAFFOLD RESULT: score {grade['score']}/10 | markers_left="
          f"{rev.get('markers_left')} | file={grade.get('file_bytes')}B ===")


if __name__ == "__main__":
    T0 = time.time()
    sys.exit(main())
