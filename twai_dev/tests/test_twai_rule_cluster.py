"""test_twai_rule_cluster.py - the rule cluster prefilter (twai_dev/tools/rule_cluster.py), stage 1 of the two-stage
rule check. Start: python twai_dev\\tests\\test_twai_rule_cluster.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import io
import contextlib
import subprocess
import sys
import time

import rule_cluster as RC

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


t0 = time.time()
d = RC.Data()
SEED = "fn:twai_fatigue.calm_groups"
check("seed function resolves", d.resolve("twai_fatigue.calm_groups") == SEED)
check("unknown function gives None", d.resolve("twai_fatigue.no_such_fn") is None)
check("class method resolves", d.resolve("twai_tactics.Tactician.general_groups") is not None)
text, out = RC.render(d, [SEED], [], {}, 40, "fn twai_fatigue.calm_groups")
lines = text.splitlines()
nseed = len(d.ann[SEED]["rules"])
check("seed has rules", nseed > 0)
check("seed rules come first", all(o[3] for o in out[:nseed]) and not any(o[3] for o in out[nseed:]), [o[3] for o in out[:5]])
check("header names the seed", lines[0].startswith("# rule cluster: fn twai_fatigue.calm_groups"), lines[0][:60])
check("footer is the last line", lines[-1].startswith("# tables:"), lines[-1][:30])
check("one line per rule plus header and footer", len(lines) == len(out) + 2)
check("every rule line has rule id, scope and 4 fields", all(l.count(" | ") >= 4 and "#" in l.split(" | ")[0] for l in lines[1:-1]))
check("lines are short (under 330 chars)", max(len(l) for l in lines[1:-1]) < 330, max(len(l) for l in lines))
check("whole output small (under 12000 chars)", len(text) < 12000, len(text))
check("footer lists a T table row", "T06" in lines[-1], lines[-1])

# cap
for cap in (5, 15):
    _, o2 = RC.render(d, [SEED], [], {}, cap, "fn x")
    check("cap %d holds" % cap, len(o2) <= cap, len(o2))
_, o3 = RC.render(d, [SEED], [], {}, 40, "fn x")
per = {}
for _, f, _, sd in o3:
    if not sd:
        per[f] = per.get(f, 0) + 1
check("at most 3 rules per non-seed function", max(per.values()) <= 3, per)

# scope filter: a field foot filter drops siege-only rules, keeps the seed
_, o4 = RC.render(d, [SEED], [], {"kind": ["field"], "unit": ["foot"]}, 200, "fn x")
bad = [(f, r["n"]) for _, f, r, sd in o4 if not sd and not RC.P.scopes_overlap(r["scope"], {"kind": ["field"], "unit": ["foot"]})[0]]
check("scope filter drops every non-overlapping rule", not bad, bad[:3])
_, o5 = RC.render(d, [SEED], [], {"kind": ["sgA"], "unit": ["rider"]}, 200, "fn x")
check("seed stays under a non-overlapping filter", any(sd for _, _, _, sd in o5))
n_all = len(RC.rule_rows(d, [SEED], [], {})[0])
n_f = len(RC.rule_rows(d, [SEED], [], {"kind": ["village"], "unit": ["rider"]})[0])
check("a filter removes candidates", n_f < n_all, (n_f, n_all))

# words mode
tw, ow = RC.render(d, [], ["tired", "walk"], {"kind": ["field"]}, 40, "words")
check("words mode returns rules", len(ow) > 0)
check("words mode: every rule hits a word", all(("tired" in (r.get("when", "") + r.get("does", "")).lower() or "walk" in (r.get("when", "") + r.get("does", "")).lower()
                                                or "tired" in (d.ann[f].get("summary") or "").lower() or "walk" in (d.ann[f].get("summary") or "").lower()
                                                or "tired" in (r.get("tags") or []) or "tired" in (d.ann[f].get("tags") or []))
                                               for _, f, r, _ in ow))

# diff: a pure parse test, and the real command on whatever tree is there
n = d.nodes[SEED]
fake = "+++ b/%s\n@@ -%d,0 +%d,2 @@\n+x\n" % (n["file"], n["line"] + 3, n["line"] + 3)
check("diff parser maps a changed line to its function", RC.changed_functions(d, fake) == [SEED], RC.changed_functions(d, fake))
check("diff parser on empty diff is empty", RC.changed_functions(d, "") == [])
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = RC.main(["diff"]) if not RC.git_diff() else 0
check("diff on a clean code tree: exit 0, empty result", rc == 0 and (not RC.git_diff() and "no changed functions" in buf.getvalue() or bool(RC.git_diff())), buf.getvalue()[:80])
p = subprocess.run([sys.executable, RC.__file__, "fn", "twai_fatigue.calm_groups"], capture_output=True, text=True)
check("command line run works", p.returncode == 0 and p.stdout.startswith("# rule cluster"), p.stderr[-200:])
p = subprocess.run([sys.executable, RC.__file__, "fn", "twai_fatigue.nope"], capture_output=True, text=True)
check("unknown function exits 2", p.returncode == 2)
check("run time under 15 s", time.time() - t0 < 15, time.time() - t0)

if fails:
    print("RESULT rule_cluster: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT rule_cluster: OK (0 errors)")
