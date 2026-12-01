#!/usr/bin/env python3
"""Imitation of 'claude -p' for tests: reads stream-json, answers with a plan. FAKE_MODE: ok|text|bad|slow|die"""
import json, os, re, sys, time
mode = os.environ.get("FAKE_MODE", "ok")
with open(os.environ.get("FAKE_ARGS", os.devnull), "w") as f:
    json.dump(sys.argv[1:], f)
def out(o):
    sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
out({"type": "system", "subtype": "init", "model": "fake"})
for line in sys.stdin:
    msg = json.loads(line)
    text = msg["message"]["content"][0]["text"]
    if mode == "die":
        sys.exit(1)
    if mode == "slow":
        time.sleep(30); continue
    ids = [m.group(1) for m in re.finditer(r"^(A\d+\.\d+) \|(.*)$", text, re.M) if "ROUTING" not in m.group(2) and "DESTROYED" not in m.group(2)]
    foes = re.findall(r"^(E\d+\.\d+) \|", text, re.M)
    groups = [{"name": "All", "units": ids, "task": "attack", "target": foes[0]}] if foes else [{"name": "All", "units": ids, "task": "halt"}]
    plan = {"intent": "Fake plan", "groups": groups}
    out({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "resetsAt": 1793000000, "rateLimitType": "five_hour",
        "unifiedWindows": {"five_hour": {"utilization": 0.13, "resetsAt": 1793000000, "status": "allowed"},
                           "seven_day": {"utilization": 0.74, "resetsAt": 1793300000, "status": "allowed"}}}})
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "..."}]}})
    if mode == "auth":
        out({"type": "result", "subtype": "success", "is_error": True, "result": "Invalid API key - Please run /login"})
        continue
    if mode == "bad":
        out({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "broken"})
    elif mode == "text":
        out({"type": "result", "subtype": "success", "is_error": False, "result": "Here: " + json.dumps(plan), "usage": {"output_tokens": 50}})
    else:
        out({"type": "result", "subtype": "success", "is_error": False, "result": "", "structured_output": plan, "usage": {"output_tokens": 50}})
