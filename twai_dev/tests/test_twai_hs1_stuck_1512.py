"""test_twai_hs1_stuck_1512.py - HS1 fix 15.12. (session 20261215_083702, village roman_minor_city_c): riders stood for
minutes with "HS1: rides round the spears of E1.5 ...". The side points of E1.5 in the East gap mouth, (92, -143) and
(230, -165), lay in houses; the engine did not carry the move out and nothing noticed. New in twai_hammerside (switch
HS1_STUCK_ON): open_point moves a point in a house to an open point on its circle; _stuck drops the rear way for
SP2_SET_S when the rider stood still HS1_STUCK_S under it. Full steps through Executor.step. Synthetic states.
Start: python twai_dev/tests/test_twai_hs1_stuck_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math

import twai_cavspear as CSP
import twai_exec as X
import twai_hammerside as HS
import twai_spearguard as SPG

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, spear=False, bearing=0.0):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": 120, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": False, "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": spear}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(extra or {})
    return st


def rear():
    return {"name": "Flank A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.1", "attack_from": "rear",
            "run": True, "on_target_lost": "nearest", "cycle": False}


def still(dz=22.0, tid="E1.1"):
    """rider dz metres in front of the spears (E1.1 at (0, 200) faces -z), standing where it stands"""
    return lambda t: [unit("A1.4", "cav", 0, 200 - dz), unit("A1.3", "inf", 0, -200),
                      unit(tid, "inf", 0, 200, spear=True, bearing=180.0)]


def walking(t):
    """the rider rides 5 m a tick across his front (no standstill)"""
    return [unit("A1.4", "cav", -60 + 5.0 * t, 160), unit("A1.3", "inf", 0, -200),
            unit("E1.1", "inf", 0, 200, spear=True, bearing=180.0)]


class House:
    def __init__(self, fn):
        self.in_house = fn


LOG = []


def run(mk, ticks, extra=None, stuck=True, ex=None):
    HS.HS1_STUCK_ON = DEFAULT if stuck else False
    if ex is None:
        ex = X.Executor()
        ex.set_plan({"intent": "t", "groups": [rear()]}, scene(ticks[0], mk(ticks[0]), extra))
    ex.pj2.log = LOG.append
    out = {}
    for t in ticks:
        out[t] = (ex.step(scene(t, mk(t), extra)).get("A1.4"), ex.status.get("A1.4", ""))
    HS.HS1_STUCK_ON = DEFAULT
    return out, ex


def hs1(o):
    return o[1].startswith("HS1: rides round")


def off_front(p, tgt=(0.0, 200.0)):
    return math.degrees(math.acos(max(-1.0, min(1.0, -(p[1] - tgt[1]) / max(1e-6, math.hypot(p[0] - tgt[0], p[1] - tgt[1]))))))


_sp2, CSP.SP2_ON = CSP.SP2_ON, False   # SP2 sends a side charge on free spears to the rear itself (test_twai_sp2)
DEFAULT = HS.HS1_STUCK_ON
check("switch HS1_STUCK_ON exists, default ON", DEFAULT is True)
check("HS1_STUCK_S 10 s lies between twai_exec STUCK_TICKS and STUCK_REPORT_TICKS",
      X.STUCK_TICKS < HS.HS1_STUCK_S <= X.STUCK_REPORT_TICKS, (X.STUCK_TICKS, HS.HS1_STUCK_S))
check("HS1_STUCK_M is twai_exec STUCK_REPORT_DIST", HS.HS1_STUCK_M == X.STUCK_REPORT_DIST)

# --- A. the bug: a rider (40 m off) that stands still under the rear way (the engine does not carry the move out)
T = list(range(1, 46))
o, ex = run(still(40.0), T)
check("tick 1 to 10: the rear way as before (move, HS1 status)", all(o[t][0][0] == "move" and hs1(o[t]) for t in range(1, 11)),
      [o[t] for t in (1, 10)])
check("tick 11 (10 s still): the rear way is dropped", not hs1(o[11]), o[11])
check("... the old chain decides (no HS1 move to the side point any more)", o[11][0] != o[10][0], (o[10][0], o[11][0]))
oc, _ = run(still(22.0), list(range(1, 21)))
check("22 m in front of the spears (inside SP1_CONTACT_M of the old chain): never dropped, no attack into the front",
      all(oc[t][0][0] == "move" and hs1(oc[t]) for t in range(1, 21)), [oc[t] for t in (11, 20)])
line = [x for x in LOG if x.startswith("HS1 fix: A1.4 stuck on the rear way to E1.1")]
check("one log line 'HS1 fix: A1.4 stuck on the rear way to E1.1 ...'", len(line) == 1, LOG)
check("the ban lasts SP2_SET_S (tick 40 still no HS1)", not hs1(o[40]), o[40])
check("after SP2_SET_S the rear way may come back (tick 42)", hs1(o[42]) or hs1(o[41]), (o[41], o[42]))
check("ban memory sits on the executor (ex._hs1w), not in the unit memory", "_hs1w" in ex.__dict__)

# --- B. switch off: the old behaviour (the rider stays under the rear way)
LOG[:] = []
o, _ = run(still(40.0), list(range(1, 21)), stuck=False)
check("switch off: still HS1 at tick 20", all(hs1(o[t]) for t in range(1, 21)), o[20])
check("switch off: no HS1 fix log line", not [x for x in LOG if x.startswith("HS1 fix")], LOG)

# --- C. a moving rider is not stuck
LOG[:] = []
o, _ = run(walking, list(range(1, 16)))
check("a rider that rides on keeps the rear way (tick 15)", hs1(o[15]), o[15])
check("... and no stuck line", not [x for x in LOG if x.startswith("HS1 fix")], LOG)

# --- D. a break under the rear way starts a new clock
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": [rear()]}, scene(1, still(40.0)(1)))
for t in range(1, 8):
    ex.step(scene(t, still(40.0)(t)))
ex.__dict__["_hs1w"]["run"]["A1.4"][3] -= 10   # last seen long ago (another order ruled meanwhile)
o, ex = run(still(40.0), [8, 9, 10, 11], ex=ex)
check("a gap of more than HS1_STUCK_GAP_S restarts the clock", hs1(o[11]), o[11])

# --- E. village: a side point in a house goes to an open point on its circle
p0 = SPG._side_point(still()(1)[2], still()(1)[0])
inh = House(lambda x, z: abs(x - p0[0]) < 20 and abs(z - p0[1]) < 20)   # one house over the first side point
o, _ = run(still(), [1], extra={"vil1": True, "vil1_model": inh})
pt = o[1][0][1:3]
check("the ordered point is no longer in the house", o[1][0][0] == "move" and not inh.in_house(*pt), (p0, o[1][0]))
check("... it stays off the spear front (side or rear)", off_front(pt) >= SPG.SP1_FRONT_DEG, off_front(pt))
check("... on the same circle round the target", abs(math.hypot(pt[0], pt[1] - 200) - math.hypot(p0[0], p0[1] - 200)) < 1.0, pt)
o, _ = run(still(40.0), [1], extra={"vil1": True, "vil1_model": House(lambda x, z: True)})
check("every point in houses: no rear way (None, the old chain)", not hs1(o[1]), o[1])
o, _ = run(still(), [1], extra={"vil1_model": House(lambda x, z: True)})
check("no village tick (st['vil1'] missing): the model is not read", hs1(o[1]) and tuple(o[1][0][1:3]) == tuple(p0), o[1])
o, _ = run(still(), [1], extra={"vil1": True, "vil1_model": House(lambda x, z: True)}, stuck=False)
check("switch off: the house point is ordered as before", hs1(o[1]) and tuple(o[1][0][1:3]) == tuple(p0), o[1])

# --- F. session points: E1.5 at (150.8, -156) in the East gap mouth, side points as logged by E503R
e15 = {"id": "E1.5", "x": 150.8, "z": -156.0, "bearing": 0.0, "width": 30.0}
check("open_point without a village model returns the point unchanged",
      HS.open_point({}, e15, {"x": 153.0, "z": 78.0}, (92.0, -143.0)) == (92.0, -143.0))

CSP.SP2_ON = _sp2
print("\n%d checks failed" % len(fails) if fails else "\nAll checks passed")
raise SystemExit(len(fails))
