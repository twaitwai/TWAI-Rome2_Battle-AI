"""test_twai_l4c.py - L4c: elephants and chariots as shock units (twai_large.py). Situation of session
20261111_005834 battle 5: archer elephant A1.9 in reserve, levies E1.18 behind the own front, Greek Citizens A1.17 as
second reserve. Start: PYTHONPATH=. python3 test_twai_l4c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_exec as X
import twai_large as LG
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


ELE = "MERC_Syri_Mercenary_Elephants_Start"   # Bhrtya Kavachita Gajavahini, arrow 180 m, mass 380
CIT = "GAR_Gre_Armed_Citizens"                # Greek Citizens, mass 5
LEV = "AOR_9_Italian_Levies"                  # Italici Milites, mass 24
CAV = "AOR_9_Campanian_Cav"                   # Equites Campaniae, mass 80
ARC = "GAR_Gre_Local_Archers"                 # Greek Archers
TYPES = {"A1.1": ("Rom_General", "cav", 35), "A1.2": ("Rom_Hastati", "inf", 80),
         "A1.9": (ELE, "ranged", 13), "A1.17": (CIT, "inf", 70), "A1.18": (ARC, "ranged", 80),
         "E1.18": (LEV, "inf", 103), "E1.6": (CAV, "cav", 34), "E1.2": ("Rom_Hastati", "inf", 70)}


def unit(uid, x, z):
    typ, kind, men = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": 180.0 if kind == "ranged" else None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.9": "reserve", "A1.17": "reserve", "A1.18": "missile"}
    t.phase = "engage"
    t.phase_since = 0
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def m(a_typ, a_men, e_typ, e_men):
    a = {"id": "A", "type": a_typ, "men": a_men, "kind": "inf"}
    e = {"id": "E", "type": e_typ, "men": e_men, "kind": "inf"}
    return T.matchup(DB, a, DB.role_of(a), e, DB.role_of(e))


# --- 1. mass_bonus
de, dl, dc, dk = DB.get(ELE), DB.get(LEV), DB.get(CIT), DB.get(CAV)
check("roles from the variant json: elephant / melee_inf", DB.role_of({"type": ELE}) == "elephant"
      and DB.role_of({"type": CIT}) == "melee_inf", (DB.role_of({"type": ELE}), DB.role_of({"type": CIT})))
b = LG.mass_bonus(de, "elephant", dl, "spear_inf")
check("mass bonus elephant vs levies = 6*log(380/24)", abs(b - 6 * math.log(380.0 / 24.0)) < 0.01, b)
check("mass bonus capped at MASS_CAP vs light citizens", abs(LG.mass_bonus(de, "elephant", dc, "melee_inf")
                                                             - 6 * math.log(LG.MASS_CAP)) < 0.01)
check("no mass bonus for foot", LG.mass_bonus(dc, "melee_inf", dl, "spear_inf") == 0.0)
check("no mass bonus elephant vs elephant", LG.mass_bonus(de, "elephant", de, "elephant") == 0.0)
check("no mass bonus when the target is heavier or missing mass",
      LG.mass_bonus(de, "elephant", {"mass": 500.0}, "melee_inf") == 0.0
      and LG.mass_bonus(de, "elephant", {}, "melee_inf") == 0.0)

# --- 2. matchup: elephant now beats citizens as the better answer to levies and cavalry
T.LARGE_ON = False
old_e, old_c = m(ELE, 13, LEV, 103), m(CIT, 70, LEV, 103)
T.LARGE_ON = True
new_e, new_c = m(ELE, 13, LEV, 103), m(CIT, 70, LEV, 103)
check("switch off: old ranking (elephant worse than citizens vs levies)", old_e < old_c, (old_e, old_c))
check("switch on: elephant better than citizens vs levies", new_e > new_c, (new_e, new_c))
check("switch on: citizens unchanged", abs(new_c - old_c) < 1e-9)
check("switch on: elephant better than citizens vs Campanian cavalry", m(ELE, 13, CAV, 34) > m(CIT, 70, CAV, 34))

# --- 3. reserve picks the elephant against levies behind the front (battle 5, 01:42:44)
logs = []
t = tactician(logs)
st = scene(500, {"A1.1": (0, -150), "A1.2": (0, 0), "A1.9": (10, -60), "A1.17": (-10, -70), "A1.18": (40, 0),
                 "E1.18": (15, -110), "E1.2": (0, 30)})
fwd, lat = t.axes()
foes = [u for u in st["units"] if u["side"] == "E"]
used = set()
gs = t.reserve_groups(st, foes, (0.0, 0.0), fwd, lat, used)
g18 = [g for g in gs if g.get("target") == "E1.18"]
check("reserve against E1.18 is the elephant A1.9", g18 and g18[0]["units"] == ["A1.9"], gs)
t.reserve_groups(st, foes, (0.0, 0.0), fwd, lat, set())
check("reserve log once per unit and threat (no line every tick)",
      sum(1 for l in logs if l.startswith("Reserve A1.9 against threat E1.18")) == 1,
      [l for l in logs if l.startswith("Reserve")])

# --- 4. melee flag on attack groups
grp = {"name": "Claude: A1.9", "units": ["A1.9"], "task": "attack", "target": "E1.18", "run": True}
check("elephant attack group needs melee", LG.needs_melee(t, st, grp))
check("not with keep_range_m", not LG.needs_melee(t, st, dict(grp, keep_range_m=70)))
check("not for normal archers", not LG.needs_melee(t, st, dict(grp, units=["A1.18"])))
check("not for a mixed group archers + elephant", not LG.needs_melee(t, st, dict(grp, units=["A1.9", "A1.18"])))
check("not for foot (kind inf)", not LG.needs_melee(t, st, dict(grp, units=["A1.17"])))
check("not for a move group", not LG.needs_melee(t, st, {"units": ["A1.9"], "task": "move", "to": [0, 0]}))
t.roles["A1.9"] = "missile"
check("not when Claude made the elephant a missile unit", not LG.needs_melee(t, st, grp))
t.roles["A1.9"] = "reserve"
groups = [dict(grp), {"name": "M", "units": ["A1.18"], "task": "attack", "target": "E1.2", "keep_range_m": 80}]
n = LG.melee_groups(t, st, groups)
LG.melee_groups(t, st, groups)
check("melee_groups sets the flag only on the elephant group", n == 1 and groups[0].get("melee") is True
      and not groups[1].get("melee"), groups)
check("melee_groups logs a unit and target once",
      sum(1 for l in logs if l.startswith("Large unit A1.9 attacks E1.18")) == 1)

# --- 5. Claude's directive (plan 6: A1.9 attack E1.18 from the flank) ends as a melee attack line
t.directives = {}
t.set_directives([{"unit": "A1.9", "action": "attack", "target": "E1.18", "attack_from": "flank", "seconds": 60}], st) \
    if hasattr(t, "set_directives") else None
if not t.directives:
    t.directives["A1.9"] = ({"unit": "A1.9", "action": "attack", "target": "E1.18", "attack_from": "flank",
                             "seconds": 60}, st["tick"] + 60, st["tick"])
dg = t.directive_groups(st, foes, set())
LG.melee_groups(t, st, dg)
gd = [g for g in dg if "A1.9" in g["units"]]
check("directive group of the elephant carries melee", gd and gd[0].get("melee") is True, dg)
ex = X.Executor()
ex.set_plan({"intent": "x", "groups": gd}, st)
orders = ex.step(st)
o = orders.get("A1.9")
check("executor first goes round to the flank (attack_from flank)", o and o[0] == "move", o)
for k in range(1, 8):   # the elephant walks along its run-up until the executor gives the attack line
    if not o or o[0] != "move":
        break
    st["by_id"]["A1.9"]["x"], st["by_id"]["A1.9"]["z"] = o[1], o[2]
    st["tick"] += 3
    o = ex.step(st).get("A1.9")
line = X.fmt("A1.9", o) if o else ""
check("executor line for the elephant is attack ... ,melee", line.startswith("o=A1.9,attack,E1.18") and
      line.endswith(",melee"), line)
check("attack_mode: archers keep fire, foot None", X.Executor.attack_mode(st["by_id"]["A1.18"], {}) == "fire"
      and X.Executor.attack_mode(st["by_id"]["A1.17"], {}) is None)

print("%d FAIL" % len(fails))
raise SystemExit(len(fails))
