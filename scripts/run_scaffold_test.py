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
import os
import pathlib
import re
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8091"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from run_quality_test import verify  # single source of truth for grading

GAME = "christmas_action.html"
REPLACE_CALL = ('exactly one serena_replace_content call, with EXACT parameters: '
                'relative_path="christmas_action.html", needle="<the marker>", '
                'repl="<the replacement code>", mode="literal" - needle, repl and '
                'mode are the only parameter names (not old_string/content)')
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
     "text": "STEP 2/7 - WORLD. " + REPLACE_CALL.replace("<the marker>", "/*__WORLD__")
             + " The replacement code draws the parallax world every frame: "
             "night sky + moon, three depths of recycled falling snow, two "
             "snowy hill layers, decorated scenery trees - drawn before the player."},
    {"marker": "/*__PHYSICS__*/",
     "text": "STEP 3/7 - PHYSICS. " + REPLACE_CALL.replace("<the marker>", "/*__PHYSICS__")
             + " The replacement code holds Santa physics: gravity, Space jump "
             "with double jump, S slide (smaller hitbox), Left/Right or A/D "
             "speed nudge, ground clamping."},
    {"marker": "/*__OBSTACLES__*/",
     "text": "STEP 4/7 - OBSTACLES. " + REPLACE_CALL.replace("<the marker>", "/*__OBSTACLES__")
             + " The replacement code holds obstacles: gingerbread men walkers "
             "(stomp by landing on top for +25) and falling icicles; axis-aligned "
             "box collisions; side/below hit costs one life, red flash, 1 s "
             "invincibility."},
    {"marker": "/*__COLLECT__*/",
     "text": "STEP 5/7 - COLLECTIBLES. " + REPLACE_CALL.replace("<the marker>", "/*__COLLECT__*/")
             + " The replacement code holds collectibles: wrapped gifts +10, "
             "candy canes +5, rare stars +50; they add to the HUD score; best "
             "score saves to localStorage key \"SOC-XMAS-001\"."},
    {"marker": "/*__LEVELS__*/",
     "text": "STEP 6/7 - LEVELS. " + REPLACE_CALL.replace("<the marker>", "/*__LEVELS__*/")
             + " The replacement code holds difficulty: every 30 s scroll speed "
             "+10% and spawn rate up; every 500 m a \"LEVEL n\" banner with a "
             "decorated checkpoint tree."},
    {"marker": "/*__STATES__*/",
     "text": "STEP 7/7 - STATES. " + REPLACE_CALL.replace("<the marker>", "/*__STATES__*/")
             + " The replacement code holds the state machine: TITLE screen "
             "(press Enter; name, SOC-XMAS-001, controls), PLAYING, GAME OVER "
             "(final score/distance/best; R or Enter restarts). After this step "
             "NO markers may remain."},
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
    # marker steps: the ONLY real success signal is the marker GONE
    if step_idx is not None and step_idx >= 1:
        mk = STEPS[step_idx]["marker"]
        out["marker_removed"] = (mk not in src)
        if not out["marker_removed"]:
            out.setdefault("issues", []).append(
                f"FILE UNCHANGED for this step: {mk} still present - your "
                f"replace_content did NOT apply; use params needle/repl/mode "
                f"exactly as given in the STEP text")
    return out


def subprocess_run(node, args):
    import subprocess
    r = subprocess.run([node] + args, capture_output=True, text=True, timeout=60)
    return "" if r.returncode == 0 else (r.stderr or "syntax error")


def main():
    ws = pathlib.Path(sys.argv[1])
    cfg = json.load(open(sys.argv[2]))
    start_step = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    only = (set(int(x) for x in sys.argv[4].split(","))
            if len(sys.argv) > 4 else None)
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
            "whole file. Do not jump ahead. The harness executes your "
            "serena_replace_content calls (HTML has no language server, so the "
            "harness splices the marker). When the last step passes review, "
            "stop calling tools."},
        {"role": "user", "content":
            (ws / "PROMPT.txt").read_text().strip() +
            "\n\nA harness will now drive you through 7 scaffolded steps with "
            "a review after each. Wait for each STEP message."}]

    wall_deadline = T0 + cfg["wall_seconds"]
    api_fail_streak = 0
    if start_step > 0:
        log_ev(type="resume", start=start_step)
        messages.append({"role": "user", "content":
            f"[RESUME: christmas_action.html already exists with steps before "
            f"STEP {start_step + 1}/7 already applied and reviewed. Continue "
            f"with the next STEP message.]"})
    for step_idx, step in enumerate(STEPS):
        if step_idx < start_step or (only and step_idx not in only):
            continue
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
                api_fail_streak += 1
                log_ev(type="api_error", step=step_idx, error=str(e)[:200],
                       streak=api_fail_streak)
                if api_fail_streak >= 3:
                    log_ev(type="api_abort", step=step_idx,
                           note="3 consecutive API failures - aborting run")
                    break
                time.sleep(min(60, 5 * api_fail_streak ** 2))
                continue
            api_fail_streak = 0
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
                if "replace" in fname:
                    # serena's replace_content is symbol-aware and needs a
                    # language server - none exists for HTML (reproduced:
                    # "ValueError: No language servers available"). The
                    # harness performs the marker splice in-process; the
                    # model only supplies small replacement code.
                    rel = os.path.normpath(str(args.get("relative_path", GAME))).lstrip("/")
                    target = (ws / rel).resolve()
                    if os.path.commonpath([str(target), str(ws.resolve())]) != str(ws.resolve()):
                        out = {"error": "path escapes workspace"}
                    else:
                        needle = (args.get("needle") or args.get("old_string")
                                  or args.get("old_str") or args.get("pattern") or "")
                        repl = (args.get("repl") or args.get("new_string")
                                or args.get("new_str") or args.get("text") or "")
                        if not needle:
                            out = {"error": "empty needle"}
                        else:
                            src_f = target.read_text(errors="replace")
                            lines = src_f.split("\n")
                            own_line = [i for i, l in enumerate(lines)
                                        if l.strip() == needle]
                            cnt = src_f.count(needle)
                            if len(own_line) == 1:
                                # the marker lives on exactly one line by
                                # itself - replace that whole line
                                lines[own_line[0]] = repl.replace("\r\n", "\n")
                                target.write_text("\n".join(lines))
                                out = {"ok": True,
                                       "action": "marker line replaced by harness",
                                       "bytes_delta": len(repl) - len(needle)}
                            elif cnt == 1:
                                target.write_text(src_f.replace(needle, repl, 1))
                                out = {"ok": True,
                                       "action": "marker replaced by harness",
                                       "bytes_delta": len(repl) - len(needle)}
                            else:
                                # needle unmatched (bare marker duplicated by a
                                # listing comment, or wrong needle text): fall
                                # back to the LAST occurrence of this step's
                                # own marker token - small models reliably fail
                                # to reproduce exact needles (observed 7x)
                                mk = STEPS[step_idx]["marker"] if step_idx is not None else None
                                if mk and mk in src_f:
                                    at = src_f.rfind(mk)
                                    target.write_text(src_f[:at] + repl
                                                      + src_f[at + len(mk):])
                                    out = {"ok": True,
                                           "action": "auto: replaced last "
                                                     "occurrence of step marker",
                                           "bytes_delta": len(repl) - len(mk)}
                                else:
                                    out = {"error": f"needle appears {cnt}x "
                                            f"and {len(own_line)}x on its own "
                                            f"line - no step marker left to "
                                            f"stitch either; file may already "
                                            f"be done"}
                        log_ev(type="harness_splice", step=step_idx,
                               tool=fname, out=out, repl_chars=len(repl or ""))
                    tool_out = out
                    executed = True
                    messages.append({"role": "assistant", "content":
                                     (msg.get("content") or "")[:600],
                                     "tool_calls": [tc]})
                    messages.append({"role": "tool", "tool_call_id": tc["id"],
                                     "content": json.dumps(
                                         {"result": tool_out})[:2500]})
                    continue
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
                                     {"result": ok[:2400]})[:2500]})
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
            rev = review_file(ws, step_idx if (step["marker"] or step_idx == 0)
                              else None)
            anchor_ok = (rev.get("marker_removed") if step["marker"]
                         else (rev.get("markers_missing") == []))
            ok = (rev.get("js_ok") and anchor_ok and not rev.get("issues"))
            log_ev(type="review", step=step_idx, attempt=turns, ok=ok, **{
                k: rev.get(k) for k in
                ("file_bytes", "lines", "js_ok", "markers_left",
                 "markers_missing", "marker_removed", "greps", "issues")
                if k in rev})
            if ok:
                if step["marker"]:
                    passmsg = (f"REVIEW PASSED - {step['marker']} removed; file "
                               f"now {rev['lines']} lines, JS syntax OK."
                               + (f" Open markers: {rev['markers_left']}."
                                  if rev.get("markers_left") else ""))
                else:
                    passmsg = (f"REVIEW PASSED - skeleton valid (JS syntax OK), "
                               f"{rev['file_bytes']}B.")
                messages.append({"role": "user", "content": passmsg})
                break
            if turns > FIX_MAX:
                log_ev(type="review_giveup", step=step_idx, review=rev)
                messages.append({"role": "user", "content":
                    f"REVIEW FAILED after fixes ({rev.get('issues')}). "
                    f"Advancing anyway."})
                break
            messages.append({"role": "user", "content":
                f"REVIEW FAILED: {rev.get('issues')}. RE-SEND the same step, "
                f"ONE tool call: {step['text']}"})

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
