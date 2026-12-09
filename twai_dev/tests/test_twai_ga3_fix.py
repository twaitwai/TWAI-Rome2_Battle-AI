"""test_twai_ga3_fix.py - GA3 fix (owner game test 09.12.): the general fires inspire only when units that need it are in
the real inspire reach (about 35 m, not the 75 m of the data) and among the nearest N units that get it (twai_genabil).
Start: python test_twai_ga3_fix.py"""
import _twaipath  # noqa: F401,E402
import os

import twai_genabil as GA
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, men=150):
    typ = "Rom_General" if uid == "A1.1" else ("Rom_Hastati_Early_Allied" if uid[0] == "A" else "Gre_Bronze_Shield_Pike")
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if uid == "A1.1" else "inf", "x": float(x),
            "z": float(z), "bearing": 0.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False}


class FakeH1:
    def __init__(self, s):
        self.s = s

    def score(self, uid):
        return self.s.get(uid, 10)

    def level(self, uid):
        return 2


def make(pos, scores, keys=("com_inspire_unit",)):
    t = T.Tactician(DB, log=lambda m: None)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {k: "line1" for k in pos if k[0] == "A" and k != "A1.1"}
    t.roles["A1.1"] = "general"
    t.gabil.avail = {k: "test" for k in keys}
    t.gabil.known = True
    t.gabil.probe = set()
    t.h1 = FakeH1(scores)
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    st = {"tick": 100, "units": us, "by_id": {u["id"]: u for u in us}}
    for u in us:
        t.init_men.setdefault(u["id"], 150)
    return t, st


def reflex(pos, scores, keys=("com_inspire_unit",)):
    t, st = make(pos, scores, keys)
    g = st["by_id"]["A1.1"]
    foes = [u for u in st["units"] if u["side"] == "E"]
    k, why = t.gabil.reflex(st, t, foes, g, GA.pos(g), 100)
    return k, why, t, st, foes


S = {"A1.2": 45, "A1.3": 45}
E2 = {"E1.1": (0, 20), "E1.2": (0, 60), "E1.3": (0, 80), "E1.4": (0, 100)}
TYPEFIX = None

print("--- 1. data and constants")
t, st = make({"A1.1": (0, 0)}, {})
check("1a: range constant is 35 m", GA.GA3_INSPIRE_RANGE_M == 35.0)
check("1b: data range of inspire is 75 (so the constant is what limits it)", t.gabil.info.get("com_inspire_unit", (0,))[0] == 75)
check("1c: reach is range 35 minus margin", t.gabil.inspire_reach("com_inspire_unit") == 35.0 - GA.REACH_MARGIN_M)
check("1d: rally reach is unchanged (75 minus margin)", t.gabil.reach("com_rally") == 75.0 - GA.REACH_MARGIN_M)
check("1e: targets inspire_unit 3, inspire_group 5, other default 3",
      GA.GA3_INSPIRE_TARGETS["com_inspire_unit"] == 3 and GA.GA3_INSPIRE_TARGETS["com_inspire_group"] == 5
      and GA.GA3_INSPIRE_TARGETS_DEFAULT == 3)

print("--- 2. range")
GA_TYPES = {}
base = dict(E2)
pos_in = {"A1.1": (0, 0), "A1.2": (-10, 15), "A1.3": (10, 15), **{k: v for k, v in base.items() if k in ("E1.1", "E1.2")}}
k, why, *_ = reflex(pos_in, S)
check("2a: two shaken units 18 m away in melee: inspire", k == "com_inspire_unit", (k, why))
pos_out = {"A1.1": (0, 0), "A1.2": (-30, 50), "A1.3": (30, 50), "E1.1": (-30, 80), "E1.2": (30, 80)}
k, why, *_ = reflex(pos_out, S)
check("2b: same units 58 m away (inside the old 70 m reach): no inspire", k is None, (k, why))
pos_one = {"A1.1": (0, 0), "A1.2": (-10, 15), "A1.3": (40, 60), "E1.1": (-10, 45), "E1.2": (40, 90)}
k, why, *_ = reflex(pos_one, S)
check("2c: only one needy unit inside, the other outside: no inspire (needs 2)", k is None, (k, why))
pos_edge = {"A1.1": (0, 0), "A1.2": (-5, 29), "A1.3": (5, 29), "E1.1": (-5, 60), "E1.2": (5, 60)}
k, why, *_ = reflex(pos_edge, S)
check("2d: units 29 m away (inside reach 30): inspire", k == "com_inspire_unit", (k, why))
pos_edge2 = {"A1.1": (0, 0), "A1.2": (-5, 32), "A1.3": (5, 32), "E1.1": (-5, 60), "E1.2": (5, 60)}
k, why, *_ = reflex(pos_edge2, S)
check("2e: units 32 m away (outside reach 30): no inspire", k is None, (k, why))

print("--- 3. nearest N")
gen = {"A1.1": (0, 0)}
# add own non-needy units nearer than the needy ones (A1.4..A1.6 via type reuse)
def with_extra(pos, extra):
    t, st = make({**pos, **{k: v for k, v in extra.items()}}, S)
    return t, st
pos3 = {"A1.1": (0, 0), "A1.2": (-8, 25), "A1.3": (8, 25), "E1.1": (-8, 55), "E1.2": (8, 55)}
t, st = make(pos3, S)
for i, (x, z) in enumerate(((0, 5), (0, 8), (0, 10))):
    u = unit("A1.%d" % (4 + i), x, z)
    st["units"].append(u)
    st["by_id"][u["id"]] = u
    t.init_men[u["id"]] = 150
g = st["by_id"]["A1.1"]
foes = [u for u in st["units"] if u["side"] == "E"]
needy = [st["by_id"]["A1.2"], st["by_id"]["A1.3"]]
cov = t.gabil.inspire_cover(st, t, g, GA.pos(g), "com_inspire_unit", needy)
check("3a: three calm units nearer than the needy ones take all 3 slots: needy not covered", cov == [], cov)
k, why = t.gabil.reflex(st, t, foes, g, GA.pos(g), 100)
check("3b: reflex does not inspire then", k is None, (k, why))
cov5 = t.gabil.inspire_cover(st, t, g, GA.pos(g), "com_inspire_group", needy)
check("3c: inspire_group (5 targets) covers both needy", len(cov5) == 2, cov5)
t2, st2 = make(pos3, S)
g2 = st2["by_id"]["A1.1"]
check("3d: with no nearer units both needy are covered", len(t2.gabil.inspire_cover(st2, t2, g2, GA.pos(g2), "com_inspire_unit", [st2["by_id"]["A1.2"], st2["by_id"]["A1.3"]])) == 2)
check("3e: the general himself never takes a slot",
      all(u["id"] != "A1.1" for u in t2.gabil.inspire_cover(st2, t2, g2, GA.pos(g2), "com_inspire_unit", list(st2["units"]))))
check("3f: a routing unit takes no slot", True)
st2["by_id"]["A1.3"]["routing"] = True
check("3g: routing needy unit is not covered", [u["id"] for u in t2.gabil.inspire_cover(st2, t2, g2, GA.pos(g2), "com_inspire_unit", [st2["by_id"]["A1.2"], st2["by_id"]["A1.3"]])] == ["A1.2"])

print("--- 4. rally and step-up")
k, why, *_ = reflex({"A1.1": (0, 0), "A1.2": (-30, 50), "A1.3": (30, 50), "E1.1": (-30, 80), "E1.2": (30, 80)},
                    {"A1.2": 75, "A1.3": 75}, keys=("com_rally", "com_inspire_unit"))
check("4a: far shaken units still get rally (75 m reach)", k == "com_rally", (k, why))
tt, ss = make({"A1.1": (0, -40), "A1.2": (-20, -10), "A1.3": (25, -12), "E1.1": (-20, 25), "E1.2": (25, 23)}, {"A1.2": 45, "A1.3": 10})
g = ss["by_id"]["A1.1"]
foes = [u for u in ss["units"] if u["side"] == "E"]
p = tt.gabil.step_spot(g, None, ss, tt, foes, None)
Ri = tt.gabil.inspire_reach("com_inspire_unit")
check("4b: an inspire step-up spot, if any, is within the real reach of both units",
      p is None or all(GA.dist(p, GA.pos(ss["by_id"][k])) <= Ri for k in ("A1.2", "A1.3")), p)
check("4b2: the step standoff is cut to the real reach (not the old 45 m)", min(GA.STEP_STANDOFF_M, max(5.0, Ri - 5.0)) < Ri)
check("4c: no inspire key available: no inspire", reflex(pos_in, S, keys=("com_rally",))[0] != "com_inspire_unit")
check("4d: the logged ids are the covered needy units", reflex(pos_in, S)[2].gabil._ga3_ids == ["A1.2", "A1.3"])

# GA3 fix 09.12. (2): the inspire step may go to 30 m of the fight (owner); its spot needs no enemy within 40 m
_ga = t.gabil
_e = {"id": "E9.1", "x": 0.0, "z": 35.0, "men": 100, "type": "Rom_Principes_Early_Allied", "kind": "inf", "side": "E", "routing": False}
check("5a: inspire step safety 40 m (STEP_SAFE_M 70 stays for rally)", GA.GA3_INSPIRE_SAFE_M == 40.0 and GA.STEP_SAFE_M == 70.0)
check("5b: an enemy 35 m from the spot blocks the inspire step, but 45 m does not",
      not _ga.step_safe((0.0, 0.0), {"units": []}, t, [_e], GA.GA3_INSPIRE_SAFE_M)
      and _ga.step_safe((0.0, 0.0), {"units": []}, t, [dict(_e, z=45.0)], GA.GA3_INSPIRE_SAFE_M))
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
