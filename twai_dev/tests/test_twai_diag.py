"""Tests for the error list twai_diag.py and its wiring. Start: python test_twai_diag.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os, re, subprocess, sys, tempfile, threading, time
import twai_diag as td
from twai_general import ClaudeBackend, build_system_prompt
from twai_exec import parse_state
from twai_report import Reporter
from twai_sim import standard_battle

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
FAKE = os.path.join(HERE, "testtools", "fake_claude.cmd" if os.name == "nt" else "fake_claude.py")   # Windows cannot run a .py as exe
failed = []
def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + (("  " + str(info)[:400]) if info and not ok else ""))
    if not ok: failed.append(name)

# 1. Diag writes, sums up, appends the traceback
gd = tempfile.mkdtemp()
d = td.Diag(gd, "test", echo=None)
for _ in range(5):
    d.error("E104", "no answer after 45 s")
try:
    1 / 0
except Exception as e:
    d.error("E901", "main loop", e)
txt = open(os.path.join(gd, "twai_errors.txt"), encoding="utf-8").read()
check("diag: entry with cause and to do", "E104" in txt and "Cause:" in txt and "To do:" in txt)
check("diag: repeats summed up", txt.count("E104") == 1 and d.counts["E104"] == 5, txt)
check("diag: traceback included", "ZeroDivisionError" in txt)
check("catalog: every number complete", all(len(v) == 4 and all(v) for v in td.CATALOG.values()))

# 2. Claude errors get the right number
sp = build_system_prompt("normal", os.path.join(MOD_CODE, "rules.md"), os.path.join(MOD_CODE, "strategy.md"))
brief = Reporter().text(parse_state(standard_battle().state_text()))
for mode, code, timeout in (("bad", "E105", 10), ("die", "E103", 10), ("slow", "E104", 2), ("auth", "E108", 10)):
    os.environ["FAKE_MODE"] = mode
    g2 = tempfile.mkdtemp(); d2 = td.Diag(g2, "general", echo=None)
    be = ClaudeBackend("sonnet", sp, lambda s: None, exe=FAKE, diag=d2); be.start()
    be.ask(brief, timeout=timeout); be.stop()
    check("claude %s -> %s" % (mode, code), code in d2.counts, d2.counts)
d3 = td.Diag(tempfile.mkdtemp(), "general", echo=None)
be = ClaudeBackend("sonnet", sp, lambda s: None, exe="/does/not/exist/claude", diag=d3); be.start()
check("claude missing -> E102", "E102" in d3.counts, d3.counts)

# 3. Real main loop against a mock bridge (files as in the game)
def fake_bridge(game, seconds, ack=True):
    sim = standard_battle()
    last = ""
    log = open(os.path.join(game, "twai_log.txt"), "a")
    log.write("12:00:00 [campaign2] twai_campaign2.lua loaded\n12:00:00 [campaign2] custom battlefield registered (battle4)\n"
              "12:00:01 [battle4] twai_battle4.lua loaded\n")
    for _ in range(seconds * 2):
        try:
            txt = open(os.path.join(game, "twai_orders.txt")).read()
            m = re.search(r"seq=(\d+)", txt)
            if ack and m and m.group(1) != last and "\nend" in txt:
                last = m.group(1); n = sim.apply(txt)
                log.write("12:00:02 [battle4] seq %s: %d orders, 0 problems\n" % (last, n)); log.flush()
        except OSError:
            pass
        sim.step(); sim.last_seq = last
        for u in sim.units.values():
            if u.side == "E" and not u.order:
                u.order, u.ctl = ("move", u.x, u.z - 300, False), True
        with open(os.path.join(game, "twai_state.txt.tmp"), "w") as f:
            f.write(sim.state_text())
        os.replace(os.path.join(game, "twai_state.txt.tmp"), os.path.join(game, "twai_state.txt"))
        time.sleep(0.5)
    log.close()

def run_main(game, seconds, ack):
    th = threading.Thread(target=fake_bridge, args=(game, seconds, ack)); th.start()
    p = subprocess.Popen([sys.executable, os.path.join(MOD_CODE, "twai_general.py"), "--dir", game, "--backend", "rules"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    th.join(); p.terminate(); err = p.communicate()[1]
    return err

game = tempfile.mkdtemp()
err = run_main(game, 14, ack=True)
e_txt = open(os.path.join(game, "twai_errors.txt"), encoding="utf-8").read() if os.path.exists(os.path.join(game, "twai_errors.txt")) else ""
check("loop with bridge: no E203, no E901", "E203" not in e_txt and "E901" not in e_txt, e_txt[-600:] + err[-300:])
check("loop with bridge: orders written", os.path.exists(os.path.join(game, "twai_orders.txt")))

game2 = tempfile.mkdtemp()
run_main(game2, 14, ack=False)
e2 = open(os.path.join(game2, "twai_errors.txt"), encoding="utf-8").read()
check("loop without acknowledgement: E203", "E203" in e2, e2[-500:])

# 4. The report ticks off the chain
with open(os.path.join(game, "twai_terrain_log.txt"), "w") as f:
    f.write("12:00 Photo (preview): x.png\n12:00 Pass 1 (5 s): map visible at [1,2,3,4]\n12:01 Pass 2 (30 s): ...\n")
rep = td.report(game)
check("report: campaign script OK", re.search(r"OK +1\. Campaign script", rep), rep[:800])
check("report: bridge executes OK", re.search(r"OK +5\. Bridge", rep), rep[:900])
check("report: plans OK", re.search(r"OK +7\. Claude delivers", rep), rep[:1200])
check("report: trigger missing = ERROR", re.search(r"ERROR +3\. Trigger", rep), rep[:600])
check("report: map found OK", re.search(r"OK +13\.", rep), rep)
with open(os.path.join(game, "twai_general_log.txt"), "a", encoding="utf-8") as f:   # F10 07.12.: ship hand-overs
    f.write("01:24:23 Siege: ship A1.17 is in front of the beach: handed to the game AI planner\n"
            "01:25:10 SEA: transport A1.18 at the coast, to the game AI (it lands the troops)\n")
check("report: ship hand-overs to the game AI are no Claude failure (check 9 OK)",
      re.search(r"OK +9\. Claude never failed", td.report(game)), td.report(game)[:1400])
with open(os.path.join(game, "twai_general_log.txt"), "a", encoding="utf-8") as f:
    f.write("01:30:00 failed twice: all units to the game AI\n")
check("report: 'failed twice: all units to the game AI' = ERROR in check 9 (1 battle)",
      re.search(r"ERROR +9\. Claude never failed.*1 battles to the game AI", td.report(game)), td.report(game)[:1400])
rep2 = td.report(game2)
check("report without acknowledgement: error list with E203", "E203" in rep2 and "To do:" in rep2)
print("\n--- example error report ---\n" + rep2[:1800] + "\n---")

# 5. Pre-check
res = td.check(game)
check("check: write rights found", any(r[1] == "Write rights in the game folder" and r[0] for r in res))
check("check: campaign script found", any(r[1].startswith("Campaign script") and r[0] for r in res))   # INST1: 2 or 3
print(td.print_check(res))

print("\n%d checks FAILED" % len(failed) if failed else "\nall checks passed")
