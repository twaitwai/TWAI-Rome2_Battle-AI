"""Z13t checks: record mode of twai_general2 (no orders, state ticks to twai_record_log.txt) and sticky carriers
in twai_siege.Flaming (a carrier flickering out of the list keeps flaming missiles on for FLAME_STICKY_S)."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os, shutil, subprocess, sys, tempfile, time
import twai_siege as SG

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []


def check(ok, name):
    print(("PASS  " if ok else "FAIL  ") + name)
    if not ok:
        fails.append(name)


# 1. Flaming: sticky carriers
class DB:
    def get(self, t):
        return {"missile": {"type": "arrow", "range": 150}} if t == "Archers" else {}


class Tac:
    db = DB()
    logs = []

    def own(self, st):
        return [u for u in st["units"] if u["id"].startswith("A")]

    def foes(self, st):
        return [u for u in st["units"] if u["id"].startswith("E")]

    def log(self, s):
        self.logs.append(s)


def st(tick):
    return {"tick": tick, "units": [{"id": "A1.10", "type": "Archers", "x": 0, "z": 0, "ammo": 100},
                                    {"id": "E1.20", "type": "Levies", "x": 0, "z": 100}]}


tac, fl = Tac(), SG.Flaming()
car = {"E1.20": {"kind": "ram", "why": "narrow (engine)"}}
a = fl.lines(tac, st(100), [], car)
check(a == ["o=A1.10,ammo,flaming,small_arm_flaming"], "carrier in range: flaming on (Z13y: as shot type)")
b = fl.lines(tac, st(120), [], {})
check(b == [], "carrier drops out of the list 20 s later: flaming stays on (sticky)")
c = fl.lines(tac, st(100 + SG.FLAME_STICKY_S + 1), [], {})
check(c == ["o=A1.10,ammo,normal,small_arm_default"], "after FLAME_STICKY_S without carrier: back to normal (shot type)")

# 2. Record mode
tmp = tempfile.mkdtemp()
try:
    src = os.path.join(HERE, "testdata", "twai_state.txt")
    stxt = open(src, encoding="utf-8").read()
    open(os.path.join(tmp, "twai_record.txt"), "w").close()

    def write_state(tick):
        import re
        open(os.path.join(tmp, "twai_state.txt"), "w", encoding="utf-8").write(re.sub(r"tick=\d+", "tick=%d" % tick, stxt, count=1))

    write_state(1)
    p = subprocess.Popen([sys.executable, os.path.join(MOD_CODE, "twai_general2.py"), "--dir", tmp, "--backend", "rules",
                          "--level", "hard"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=HERE)
    for t in range(2, 8):
        time.sleep(1.0)
        write_state(t)
    time.sleep(1.5)
    p.kill()
    p.wait()
    rec = os.path.join(tmp, "twai_record_log.txt")
    rtxt = open(rec, encoding="utf-8").read() if os.path.exists(rec) else ""
    check(rtxt.count("tick=") >= 4, "record log holds the state ticks (%d)" % rtxt.count("tick="))
    check(not os.path.exists(os.path.join(tmp, "twai_orders.txt")), "record mode writes no orders")
    glog = open(os.path.join(tmp, "twai_general_log.txt"), encoding="utf-8").read()
    check("Record mode ON" in glog, "general log says Record mode ON")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\nall checks passed" if not fails else "\n%d FAILED" % len(fails))
sys.exit(1 if fails else 0)
