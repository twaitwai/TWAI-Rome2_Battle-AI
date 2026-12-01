"""test_twai_wr1.py - WR1 (twai_chaserun.py): a rider that moves away from an enemy rider runs, it does not walk.
Replay of game test 20261123_151227 battle 1 (15:16:42 to 15:16:48): A1.5 (javelin riders, no ammunition) walked in
"Hammer right waits" (run False) with E1.1 behind it. Synthetic states, 4 game ticks per Python step as in the session.
Start: python twai_dev/tests/test_twai_wr1.py"""
import _twaipath  # noqa: F401,E402
import copy
import os
import sys
import types

import twai_chaserun as WR
import twai_skirmevade as SV

# the scene helpers of test_twai_sv1.py (everything before its first check), without running its checks
_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "test_twai_sv1.py"), encoding="utf-8").read()
S = types.SimpleNamespace()
_ns = {"__file__": os.path.join(_here, "test_twai_sv1.py"), "__name__": "sv1_helpers"}
exec(compile(_src.split("# --- 1. Replay")[0], "test_twai_sv1_helpers", "exec"), _ns)
S.__dict__.update(_ns)

fails = []
n = [0]


def check(name, ok, info=""):
    n[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


RIDER = (6.0, 103.0)
WAIT = dict(S.WAIT, to=[6.0, 160.0], face=[6.0, 460.0])   # the wait slot lies 57 m away from E1.1 (behind the rider)


def run_step(t, tick, us, groups, hist=None, sv=True):
    """SV1 then WR1 on a copy of groups (the order of Tactician.step). hist: {id: [(dt ago, x, z)]}, dt in ticks."""
    st = S.scene(tick, us)
    t.tick, t.notes = tick, {}
    for uid, h in (hist or {}).items():
        t.poshist[uid] = [(tick - a, x, z) for a, x, z in h]
    gs = copy.deepcopy(groups)
    foes = t.foes(st)
    if sv:
        SV.apply(t, st, gs, foes)
    WR.apply(t, st, gs, foes)
    return st, {x: g for g in gs for x in g["units"]}, gs


def chase(e_now, speed, secs=8, step=4):
    """History of an enemy rider that rides at the rider with speed m/s, one sample per Python step of `step` ticks."""
    return S.towards(e_now, RIDER, speed, secs)[::step]


print("--- 1. Session replay: no ammunition, hammer wait walk, E1.1 behind")
E11 = (10.0, 43.0)   # 60 m behind the rider (the slot is in front of it)
for on in (True, False):
    WR.WR1_ON = on
    logs = []
    t = S.tactician(logs)
    us = [S.rider(*RIDER, ammo=0.0), S.unit("E1.1", *E11, men=75)] + S.own_rest()
    st, gof, _ = run_step(t, 223, us, [WAIT], {"E1.1": chase(E11, 3.0)})
    g = gof.get("A1.5") or {}
    if on:
        check("1a SV1 leaves the empty rider alone (no evade without ammunition)", not str(g.get("name")).startswith(
            "Escape"), g)
        check("1b the hammer wait move runs now", g.get("name") == "Hammer right waits" and g.get("run") is True, g)
        check("1c log line WR1 names the rider, the group and the enemy rider",
              any(l.startswith("WR1: A1.5 runs (Hammer right waits): enemy rider E1.1 60 m away") for l in logs), logs)
        check("1d destination unchanged (only the pace)", g.get("to") == WAIT["to"], g.get("to"))
    else:
        check("1e switch off: the walk of the session (run False)", g.get("run") is False and not logs, (g, logs))
WR.WR1_ON = True

print("--- 2. Triggers")
t = S.tactician([])
far = (10.0, -27.0)   # 130 m behind
us = [S.rider(*RIDER, ammo=0.0), S.unit("E1.1", *far, men=75)] + S.own_rest()
_, gof, _ = run_step(t, 300, us, [WAIT], {"E1.1": chase(far, 4.0)})
check("2a 130 m behind and closing at 4 m/s (4 ticks per step): runs", gof["A1.5"].get("run") is True, gof["A1.5"])
t = S.tactician([])
_, gof, _ = run_step(t, 300, us, [WAIT], {"E1.1": [(8, far[0], far[1]), (4, far[0], far[1]), (0, far[0], far[1])]})
check("2b 130 m behind and standing: walks on (beyond the near ring, no closing)", gof["A1.5"].get("run") is False,
      gof["A1.5"])
near = (8.0, 33.0)    # 70 m, standing
t = S.tactician([])
us2 = [S.rider(*RIDER, ammo=0.0), S.unit("E1.1", *near, men=75)] + S.own_rest()
_, gof, _ = run_step(t, 300, us2, [WAIT], {"E1.1": [(8, near[0], near[1]), (0, near[0], near[1])]})
check("2c 70 m behind and standing: runs (within the near ring)", gof["A1.5"].get("run") is True, gof["A1.5"])
out = (10.0, -80.0)   # 183 m
t = S.tactician([])
us3 = [S.rider(*RIDER, ammo=0.0), S.unit("E1.1", *out, men=75)] + S.own_rest()
_, gof, _ = run_step(t, 300, us3, [WAIT], {"E1.1": chase(out, 8.0)})
check("2d beyond WR1_SEE_M: walks on", gof["A1.5"].get("run") is False, gof["A1.5"])

print("--- 3. No trigger")
t = S.tactician([])
toward = dict(WAIT, to=[8.0, 0.0])   # the slot lies toward E1.1
_, gof, _ = run_step(t, 300, us, [toward], {"E1.1": chase(far, 4.0)})
check("3a a move toward the enemy rider stays a walk", gof["A1.5"].get("run") is False, gof["A1.5"])
t = S.tactician([])
short = dict(WAIT, to=[6.0, 110.0])
_, gof, _ = run_step(t, 300, us2, [short], {"E1.1": [(0, near[0], near[1])]})
check("3b a destination 7 m away is no march away", gof["A1.5"].get("run") is False, gof["A1.5"])
t = S.tactician([])
bound = [S.rider(*RIDER, ammo=0.0), S.unit("E1.1", *near, men=75), S.unit("A1.1", near[0] + 3, near[1] + 3, 75)] \
    + S.own_rest()[1:]
_, gof, _ = run_step(t, 300, bound, [WAIT], {"E1.1": [(0, near[0], near[1])]})
check("3c an enemy rider bound in melee with an own unit is no chaser", gof["A1.5"].get("run") is False, gof["A1.5"])
t = S.tactician([])
foot = [S.rider(*RIDER, ammo=0.0), S.unit("E1.3", *near, men=150)] + S.own_rest()
_, gof, _ = run_step(t, 300, foot, [WAIT], {"E1.3": chase(near, 3.0)})
check("3d enemy foot closing in: no run (WR1 is about riders)", gof["A1.5"].get("run") is False, gof["A1.5"])
t = S.tactician([])
halt = {"name": "others", "units": ["A1.5"], "task": "halt", "engage_within_m": 40}
_, gof, _ = run_step(t, 300, us2, [halt], {"E1.1": [(0, near[0], near[1])]})
check("3e a halt is not touched", "run" not in gof["A1.5"] and gof["A1.5"]["task"] == "halt", gof["A1.5"])
t = S.tactician([])
mixed = dict(WAIT, units=["A1.5", "A1.3"])
_, gof, gs = run_step(t, 300, us2, [mixed], {"E1.1": [(0, near[0], near[1])]})
check("3f a group with foot keeps its pace", gof["A1.5"].get("run") is False, gof["A1.5"])
t = S.tactician([])
hidden = [S.rider(*RIDER, ammo=0.0), S.unit("E1.1", *near, men=75, visible=False)] + S.own_rest()
_, gof, _ = run_step(t, 300, hidden, [WAIT], {"E1.1": [(0, near[0], near[1])]})
check("3g an enemy rider not visible is no chaser", gof["A1.5"].get("run") is False, gof["A1.5"])
t = S.tactician([])
rout = [dict(S.rider(*RIDER, ammo=0.0), routing=True), S.unit("E1.1", *near, men=75)] + S.own_rest()
_, gof, _ = run_step(t, 300, rout, [WAIT], {"E1.1": [(0, near[0], near[1])]}, sv=False)
check("3h a routing rider is not touched", gof["A1.5"].get("run") is False, gof["A1.5"])

print("--- 4. Log, robustness, hook")
logs = []
t = S.tactician(logs)
for k in range(4):
    run_step(t, 300 + 4 * k, us2, [WAIT], {"E1.1": [(0, near[0], near[1])]})
check("4a one log line per episode (4 steps, 1 line)", sum(1 for l in logs if l.startswith("WR1:")) == 1, logs)
run_step(t, 340, us2, [WAIT], {"E1.1": [(0, near[0], near[1])]})
check("4b a new episode after a quiet gap logs again", sum(1 for l in logs if l.startswith("WR1:")) == 2, logs)
logs = []
t = S.tactician(logs)
try:
    WR.apply(t, {"tick": 5, "units": [{"id": "A1.5"}], "by_id": {}}, [{"task": "move", "units": ["A1.5"]}], None)
    WR.apply(t, S.scene(5, us2), None, [])
    ok = True
except Exception as ex:  # noqa: BLE001
    ok = ex
check("4c broken input never raises", ok is True, ok)
src = open(os.path.join(os.path.dirname(os.path.abspath(sys.modules["twai_skirmevade"].__file__)), "twai_tactics.py"),
           encoding="utf-8").read()
i_ir, i_wr, i_arb = src.find("IR.apply(self, st, groups, foes)"), src.find("WR.apply(self, st, groups, foes)"), \
    src.find("ARB.meter(self).update(self, st, groups)")
check("4d hook in Tactician.step after IR1 and before ARB0", 0 < i_ir < i_wr < i_arb, (i_ir, i_wr, i_arb))
check("4e switch on by default, values", WR.WR1_ON is True and WR.WR1_SEE_M == 150.0 and WR.WR1_NEAR_M == 80.0
      and WR.WR1_CLOSE_MPS == 1.5)

print("%d checks, %d failed" % (n[0], len(fails)))
sys.exit(len(fails))
