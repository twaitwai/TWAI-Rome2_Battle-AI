"""test_twai_fa1.py - FA1: holding units turn to face enemies that come at their flank or rear, the most dangerous one
first, with a minimum hold and hysteresis (twai_faceflank.py, hooks in twai_tactics and twai_exec). Synthetic states
(positions in metres, bearing 0 = facing +z, types from twai_units.json). Start: python twai_dev/tests/test_twai_fa1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_faceflank as FFL
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
FFL.FA1_ON = True   # the test pins the switch (passes with the module default off too; D4 checks off)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"sword": ("3c_Ala_Alani_Swordsmen", "inf"), "spear": ("Rom_Hastati_Early_Allied", "inf"),
         "axe": ("3c_Ala_Alani_Axemen", "inf"), "lancer": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "horse": ("3c_Ala_Alani_Horsemen", "cav"), "archer": ("3c_Aux_Archers", "ranged")}


def unit(uid, what, x, z, bearing=0.0, moving=False, routing=False, men=120):
    typ, kind = TYPES[what]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": routing, "moving": moving, "visible": True, "ammo": None, "general": False,
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}
    st.update(extra or {})
    return st


class H1:
    def __init__(self, scores):
        self.scores = scores

    def score(self, uid):
        return self.scores.get(uid)


class Tac:
    def __init__(self, h1=None):
        self.db, self.h1, self.logs = DB, h1, []

    def log(self, text):
        self.logs.append(text)


HOLD = [{"name": "others", "units": ["A1.2"], "task": "halt"}]


def run(mk, ticks, groups=None, tac=None, extra=None):
    """FFL.apply over the ticks; mk(tick) -> units. Returns ({tick: st["fa1_face"]}, tac)."""
    tac = tac or Tac()
    out = {}
    for t in ticks:
        st = scene(t, mk(t), extra)
        foes = [u for u in st["units"] if u["side"] == "E"]
        out[t] = dict(FFL.apply(tac, st, groups or HOLD, foes))
    return out, tac


def faced(res, t, uid="A1.2"):
    f = res[t].get(uid)
    return f[1] if f else None


# --- A. one threat: side, front, standing, out of range
def cav_right(t):   # shock cavalry charges in from the right (+x) at 10 m/s
    return [unit("A1.2", "sword", 0, 0), unit("E1.3", "lancer", 110 - 10 * t, 0)]


r, tac = run(cav_right, (1, 2))
check("A1 shock cavalry closing on the flank: the holder turns to it", faced(r, 2) == "E1.3" and
      abs(r[2]["A1.2"][0] - 90.0) < 1, r)
check("A2 log line names the turn", any(s.startswith("FA1: A1.2 turns to face E1.3 (shock_cav, flank") for s in tac.logs),
      tac.logs)
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.3", "lancer", 0, 110 - 10 * t)], (1, 2))
check("A3 the same charge from the front: no turn (it is already faced)", faced(r, 2) is None, r)
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.3", "lancer", 90, 0)], (1, 2, 3))
check("A4 cavalry standing on the flank (not closing): no turn", faced(r, 3) is None, r)
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.3", "lancer", 170 - 5 * t, 0)], (1, 2))
check("A5 cavalry closing beyond its radius (160 m): no turn yet", faced(r, 2) is None, r)
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.4", "axe", 100 - 2 * t, 0)], (1, 2))
r2, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.4", "axe", 62 - 2 * t, 0)], (1, 2))
check("A6 foot has a smaller radius than cavalry: 96 m no turn, 58 m turn", faced(r, 2) is None and
      faced(r2, 2) == "E1.4", (r, r2))
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.5", "archer", 70 - 3 * t, 0),
                      unit("E1.3", "lancer", -100 + 10 * t, 0, routing=True)], (1, 2))
check("A7 missile foot at range and a routing rider are ignored", faced(r, 2) is None, r)
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.4", "axe", 0, 20), unit("E1.3", "lancer", 110 - 10 * t, 0)],
           (1, 2))
check("A8 in melee (enemy 20 m in front): no turn even with a flank charge", faced(r, 2) is None, r)

# --- B. choice among several threats
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.4", "axe", 60 - 3 * t, 0),
                      unit("E1.3", "lancer", -70 + 10 * t, 0)], (1, 2))
check("B1 foot on the right, cavalry on the left: faces the charging cavalry", faced(r, 2) == "E1.3", r)
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.3", "lancer", 100 - 10 * t, 0),
                      unit("E1.6", "lancer", -100 + 10 * t, 0)], (1, 2), tac=Tac(H1({"E1.3": 95, "E1.6": 0})))
check("B2 two equal charges: the one near its break (H1 score 95) counts less", faced(r, 2) == "E1.6", r)
tc, sw, sp = Tac(), unit("A1.2", "sword", 0, 0), unit("A1.2", "spear", 0, 0)
e3 = unit("E1.3", "lancer", 80, 0)
k_sw = FFL.danger(tc, sw, e3, "shock_cav", 80.0, 120.0, 10.0, 90.0, False)
k_sp = FFL.danger(tc, sp, e3, "shock_cav", 80.0, 120.0, 10.0, 90.0, True)
k_rr = FFL.danger(tc, sw, e3, "shock_cav", 80.0, 120.0, 10.0, 150.0, False)
check("B3 own spears facing cavalry: priority factor; rear counts more than flank",
      k_sp / FFL.strength(tc, e3, sp) > 1.4 * k_sw / FFL.strength(tc, e3, sw) and k_rr > k_sw, (k_sw, k_sp, k_rr))
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("E1.4", "axe", 0, 50 - 3 * t),
                      unit("E1.7", "axe", 66 - 1 * t, 0)], (1, 2))
check("B4 a weaker flank threat than the frontal one: the unit keeps its front", faced(r, 2) is None, r)


# --- C. hold, hysteresis, release, no spinning
def two(t):   # horsemen walk in slowly from the right; from tick 3 lancers charge from the left
    us = [unit("A1.2", "sword", 0, 0, bearing=90.0 if t > 2 else 0.0), unit("E1.3", "horse", 101 - t, 0)]
    if t >= 3:
        us.append(unit("E1.6", "lancer", -100 + 8 * (t - 3), 0))
    return us


r, _ = run(two, range(1, 11))
check("C1 the turned unit keeps facing its threat although it is now in front (no spin back)",
      faced(r, 2) == "E1.3" and faced(r, 4) == "E1.3", r)
check("C2 a worse threat inside the hold time does not take over", faced(r, 8) == "E1.3", r[8])
check("C3 after the hold time the much worse threat takes over", faced(r, 10) == "E1.6", r[10])


def stop(t):   # charges to 90 m on the right, then stands
    return [unit("A1.2", "sword", 0, 0), unit("E1.3", "lancer", 110 - 10 * min(t, 2), 0)]


r, _ = run(stop, range(1, 13))
check("C4 a threat that stops is still faced during the hold", faced(r, 6) == "E1.3", r[6])
check("C5 ... and released after FA1_HOLD_S without closing in", faced(r, 12) is None, r[12])

# --- D. coordination and who turns
cov = HOLD + [{"name": "Flank fill", "units": ["A1.5"], "task": "attack", "target": "E1.3"}]
r, _ = run(lambda t: cav_right(t) + [unit("A1.5", "sword", 60, 30)], (1, 2), groups=cov)
check("D1 an own unit already sent against the threat (H2b, SP1): the holder does not turn", faced(r, 2) is None, r)
h2b = HOLD + [{"name": "H2b cover A1.5", "units": ["A1.5"], "task": "move", "to": [60, 30], "face": [90, 0]}]
r, _ = run(lambda t: cav_right(t) + [unit("A1.5", "sword", 60, 30)], (1, 2), groups=h2b)
check("D2 an H2b cover group facing the threat covers it too", faced(r, 2) is None, r)
grp = [{"name": "Att", "units": ["A1.2"], "task": "attack", "target": "E1.9"},
       {"name": "Wall", "units": ["A1.3"], "task": "halt", "face": [0, 100]},
       {"name": "Skirm", "units": ["A1.4"], "task": "move", "to": [0, 0], "keep_range_m": 80}]
r, _ = run(lambda t: [unit("A1.2", "sword", 0, 0), unit("A1.3", "sword", 0, 5), unit("A1.4", "sword", 0, -5),
                      unit("E1.3", "lancer", 110 - 10 * t, 0)], (1, 2), groups=grp)
check("D3 attackers, fixed facings and keep_range units are left alone", r[2] == {}, r)
r, _ = run(cav_right, (1, 2), extra={"phase": "deploy"})
FFL.FA1_ON = False
r_off, _ = run(cav_right, (1, 2))
FFL.FA1_ON = True
check("D4 deployment and switch off: no FA1 facing", r[2] == {} and r_off[2] == {}, (r, r_off))


# --- E. executor: halt and on-slot moves use the angle, marching units do not
def ex_order(groups, units, fa1):
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": groups}, scene(1, units))
    st = scene(1, units, {"fa1_face": fa1} if fa1 is not None else None)
    return ex.step(st), ex


us = [unit("A1.2", "sword", 0, 0), unit("E1.3", "lancer", 90, 0), unit("E1.4", "axe", 0, 150)]
o_on, ex = ex_order(HOLD, us, {"A1.2": (90.0, "E1.3")})
o_off, _ = ex_order(HOLD, us, None)
check("E1 halt: the FA1 angle replaces the default facing, status says so", o_on["A1.2"][0] == "halt" and
      abs(o_on["A1.2"][3] - 90.0) < 0.1 and "FA1: faces E1.3" in ex.status["A1.2"], (o_on, ex.status))
check("E2 halt without FA1 data: the old facing towards the nearest enemies", o_off["A1.2"][3] != 90.0 and
      ex.status["A1.2"].startswith("holds"), o_off)
slot = [{"name": "Line 1", "units": ["A1.2"], "task": "move", "shape": "free", "run": False,
         "positions": [{"unit": "A1.2", "x": 0, "z": 0}], "to": [0, 0]}]
far = [dict(slot[0], positions=[{"unit": "A1.2", "x": 0, "z": 300}], to=[0, 300])]
o_slot, ex2 = ex_order(slot, us, {"A1.2": (90.0, "E1.3")})
o_far, _ = ex_order(far, us, {"A1.2": (90.0, "E1.3")})
check("E3 move order on its slot turns to the threat, a marching unit does not",
      abs(o_slot["A1.2"][4] - 90.0) < 0.1 and ex2.status["A1.2"].startswith("on slot, FA1") and
      (o_far["A1.2"][4] is None or abs(o_far["A1.2"][4] - 90.0) > 1), (o_slot, o_far))
fixed = [{"name": "Wall", "units": ["A1.2"], "task": "halt", "face": [0, 100]}]
o_fix, _ = ex_order(fixed, us, {"A1.2": (90.0, "E1.3")})
check("E4 a fixed facing (wall) is kept by the executor", abs(o_fix["A1.2"][3]) < 0.1, o_fix)

print("%d checks, %d failed" % (25, len(fails)))
raise SystemExit(len(fails))
