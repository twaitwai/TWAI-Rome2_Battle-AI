"""Offline tests for twai_general.py with a mock claude process. Start: python test_twai_general.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json, os, sys, tempfile, time
from twai_general import (build_system_prompt, rule_lines, ClaudeBackend, RuleBackend, General, parse_json_text)
from twai_exec import parse_state
from twai_sim import standard_battle
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "testtools", "fake_claude.cmd" if os.name == "nt" else "fake_claude.py")   # Windows cannot start a .py directly
failed = []
def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + (("  " + str(info)) if info and not ok else ""))
    if not ok: failed.append(name)
logs = []
def log(s): logs.append(s)

# 1. System prompt
sp = build_system_prompt("normal", os.path.join(MOD_CODE, "rules.md"), os.path.join(MOD_CODE, "strategy.md"))
nr, ns = len(rule_lines(os.path.join(MOD_CODE, "rules.md"))), len(rule_lines(os.path.join(MOD_CODE, "strategy.md")))
check("prompt: rules and tactics loaded", nr > 20 and ns > 50, (nr, ns))
check("prompt: '* ' lines not included", "\n* " not in sp)
check("prompt: difficulty included", "Difficulty: normal" in sp)
print("   system prompt %d characters, about %d tokens, %d rules, %d tactics" % (len(sp), len(sp) // 4, nr, ns))

def battle_text():
    sim = standard_battle()
    return parse_state(sim.state_text())

from twai_report import Reporter
st = battle_text()
briefing = Reporter().text(st)

# 2. Backend with the fake: normal run
argf = tempfile.mktemp()
os.environ["FAKE_ARGS"] = argf
os.environ["FAKE_MODE"] = "ok"
be = ClaudeBackend("sonnet", sp, log, exe=FAKE)
be.start()
plan, err = be.ask(briefing, timeout=10)
args = json.load(open(argf))
check("backend: plan from structured_output", plan and plan["intent"] == "Fake plan", err)
check("backend: subscription usage 5 h and week", be.usage and be.usage["session_pct"] == 13 and be.usage["week_pct"] == 74, be.usage)
check("backend: flags are right", all(a in args for a in ("-p", "--json-schema", "--system-prompt-file", "--strict-mcp-config", "--verbose"))
      and args[args.index("--tools") + 1] == "" and "--bare" not in args and args[args.index("--model") + 1] == "sonnet", args)
plan2, err2 = be.ask(briefing, timeout=10)
check("backend: second question in the same process", plan2 is not None, err2)
check("backend: first event per type in the log", any("rate_limit_event" in l for l in logs))
be.stop()

# 3. Fallback text, error, timeout, crash
for mode, expect_plan in (("text", True), ("bad", False), ("die", False)):
    os.environ["FAKE_MODE"] = mode
    be = ClaudeBackend("sonnet", sp, log, exe=FAKE); be.start()
    p, e = be.ask(briefing, timeout=10); be.stop()
    check("backend: mode %s" % mode, (p is not None) == expect_plan, e)
os.environ["FAKE_MODE"] = "slow"
be = ClaudeBackend("sonnet", sp, log, exe=FAKE); be.start()
t0 = time.time(); p, e = be.ask(briefing, timeout=2); dt = time.time() - t0; be.stop()
check("backend: time limit works", p is None and "no answer" in e and dt < 3, (e, dt))

# a late answer must not count as the answer to the next question
os.environ["FAKE_MODE"] = "ok"
be = ClaudeBackend("sonnet", sp, log, exe=FAKE); be.start()
be.outstanding = 1  # pretend an earlier question timed out and its answer is still on the way
be.proc.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "old"}]}}) + "\n"); be.proc.stdin.flush()
p, e = be.ask(briefing, timeout=10); be.stop()
check("backend: stale answer dropped", p is not None and p["groups"][0]["units"] and any("stale answer" in l for l in logs), (p, e))
check("json from text", parse_json_text('bla {"a": 1} bla') == {"a": 1})

def run_general(gen, ticks, delay=0.0):
    sim = standard_battle()
    seq, lines_all = 5000, []
    for _ in range(ticks):
        sim.step()
        st = parse_state(sim.state_text())
        lines = gen.tick(st)
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
            lines_all += lines
        gen.feed(st)
        if delay:
            time.sleep(delay)
    return sim, lines_all

# 4. Whole battle with the fake Claude in the background
os.environ["FAKE_MODE"] = "ok"
gen = General(ClaudeBackend("sonnet", sp, log, exe=FAKE), "normal", log)
sim, lines = run_general(gen, 120, delay=0.02)
gen.close()
check("battle (fake Claude): plans received", gen.plans >= 3, gen.plans)
check("battle (fake Claude): orders in the bridge format", lines and not sim.bad_lines, sim.bad_lines[:3])
check("battle (fake Claude): not given up", not gen.given_up)
fd = gen.feed(parse_state(sim.state_text()))
check("feed: intent, groups, usage", fd["intent"] == "Fake plan" and fd["groups"] and fd["usage"]["week_pct"] == 74, fd)

# 5. Two failures -> game AI
os.environ["FAKE_MODE"] = "bad"
gen = General(ClaudeBackend("sonnet", sp, log, exe=FAKE), "normal", log, sync=True)
sim, lines = run_general(gen, 60)
gen.close()
check("failure: given up after two errors", gen.given_up)
check("failure: feed reports game AI", "Game AI" in (gen.feed(parse_state(sim.state_text()))["status"] or ""))

# 6. Rule general over 300 s, levels
counts = {}
for lvl in ("easy", "normal"):
    gen = General(RuleBackend(), lvl, log, sync=True)
    sim, lines = run_general(gen, 300)
    counts[lvl] = gen.plans
    check("rule general %s: without errors" % lvl, not sim.bad_lines and gen.plans > 0, sim.bad_lines[:3])
check("level easy plans less often", counts["easy"] < counts["normal"], counts)
print("   plans in 300 s:", counts)

print("\n%d checks FAILED" % len(failed) if failed else "\nall checks passed")
