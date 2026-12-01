"""test_twai_sit1.py - SIT1 (twai_situation.py): the order arbiter weighs a claim by the situation. Game test
20261123_151227: the pike wall's safety claim blocked every attack job for four minutes. Start: python twai_dev\tests\test_twai_sit1.py"""
import _twaipath  # noqa: F401,E402
import sys

import twai_arbclaim as AC
import twai_situation as SI

fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self):
        self.logs = []
        self.arb = {}

    def log(self, s):
        self.logs.append(s)


def mk(ez):
    """Own A1.2 at (0,0); enemy E1.1 at distance ez."""
    return {"tick": 100, "units": [
        {"id": "A1.2", "side": "A", "x": 0.0, "z": 0.0, "men": 100, "kind": "inf"},
        {"id": "A1.3", "side": "A", "x": 40.0, "z": 0.0, "men": 100, "kind": "inf"},
        {"id": "E1.1", "side": "E", "x": 0.0, "z": ez, "men": 100, "kind": "inf"}]}


def setup(ez, stand=False, src="MC1", why="Cover MC1"):
    t = Tac()
    AC.ARB1_ON = True
    AC.active = lambda tac: True
    SI.update(t, mk(ez))
    if stand:
        t.__dict__["_so1"] = {"since": 50}
        SI.update(t, mk(ez))
    cls = "safety"
    c = {"src": src, "cls": cls, "prio": 60, "why": why, "since": 90, "until": None, "seen": 100}
    t.arb["A1.2"] = c
    t.arb["A1.2"]["until"] = 108
    return t, c


print("--- weights")
t, c = setup(400.0)
check("1a no enemy within 150 m: the safety claim counts 45", SI.eff_old(t, "A1.2", c, 100) == 45)
check("1b logged once", sum("SIT1: A1.2" in l for l in t.logs) == 1 and SI.eff_old(t, "A1.2", c, 101) == 45
      and sum("SIT1: A1.2" in l for l in t.logs) == 1, t.logs)
t, c = setup(100.0)
check("1c an enemy 100 m away: the claim keeps 60", SI.eff_old(t, "A1.2", c, 100) == 60)
t, c = setup(400.0, src="SW1")
check("1d a KEEP_SAFE source (SW1) keeps 60", SI.eff_old(t, "A1.2", c, 100) == 60)
t, c = setup(400.0)
c2 = dict(c, cls="shape", prio=50)
check("1e a shape claim is not lowered", SI.eff_old(t, "A1.2", c2, 100) == 50)
t, c = setup(100.0, stand=False)
check("1f no stand-off: an attack writer keeps its class prio", SI.eff_new(t, "A1.2", "shape", 50) == 50)
t, c = setup(100.0, stand=True)
check("1g stand-off: an attack writer (shape) gets +15", SI.eff_new(t, "A1.2", "shape", 50) == 65)
check("1h stand-off: cycle too, a role writer not", SI.eff_new(t, "A1.2", "cycle", 40) == 55
      and SI.eff_new(t, "A1.2", "role", 10) == 10)
SI.SIT1_ON = False
t2, c2 = setup(400.0)
SI.SIT1_ON = False
check("1i switch off: class numbers", SI.eff_old(t2, "A1.2", c2, 100) == 60 and SI.eff_new(t2, "A1.2", "shape", 50) == 50)
SI.SIT1_ON = True

print("--- may_take")
t, c = setup(400.0)
check("2a H2 (shape 50) takes a unit whose wall claim has no danger", AC.may_take(t, "A1.2", "H2", 100))
t, c = setup(100.0)
check("2b the same with an enemy at 100 m: refused", not AC.may_take(t, "A1.2", "H2", 100))
t, c = setup(100.0, stand=True)
check("2c enemy at 100 m but a stand-off: H2 wins", AC.may_take(t, "A1.2", "H2", 100))
t, c = setup(100.0, stand=True)
check("2d a role writer (line) never wins by the bonus", not AC.may_take(t, "A1.2", "line", 100))
t, c = setup(400.0)
t, c = setup(400.0, src="safety", why="PKW1 pike wall")
check("2g the pike wall claim keeps 60 without danger: H2 may not take a wall unit (owner rule)",
      not AC.may_take(t, "A1.2", "H2", 100))
t, c = setup(400.0)
check("2e the holder itself may always rewrite", AC.may_take(t, "A1.2", "MC1", 100))
t, c = setup(100.0, stand=True)
check("2f a safety asker over a safety claim: not stronger", not AC.may_take(t, "A1.2", "CH1", 100))

print("--- update")
t = Tac()
SI.update(t, mk(120.0))
check("3a near distance of A1.2 is 120", abs(t._sit1["near"]["A1.2"] - 120.0) < 1e-6, t._sit1)
bad = Tac()
SI.update(bad, {"tick": 1})
check("3b broken state never raises, no snapshot", bad.__dict__.get("_sit1") is None)
check("3c defaults: on, 150 m, 45, +15", SI.SIT1_ON and SI.SIT1_DANGER_M == 150.0 and SI.SIT1_NODANGER_PRIO == 45
      and SI.SIT1_ATTACK_BONUS == 15)
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
