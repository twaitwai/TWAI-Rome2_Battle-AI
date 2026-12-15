"""R2 (owner 11.11. 10:12): hopeless battle: surrounded units fight on (last stand), missile cavalry skirmishes and
shoots in skirmish mode to the map edge, then routs. Run: PYTHONPATH=. python3 test_twai_r2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = [0]


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS[0] += 1


import twai_paths as P    # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_exec as X     # noqa: E402
import twai_tactics as T  # noqa: E402

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS:
    print("SKIP  (no twai_units.json)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
WALL, GROUND = 17.1, 2.4


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0, bearing=0.0, routing=False):
    t = typ.lower()
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": bearing,
            "general": uid == "A1.1", "spear": any(w in t for w in X.SPEAR_WORDS)}


def mkst(units, tick, vehicles=None, buildings=None, caps=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {},
          "vehicles": vehicles or {}, "caps": set(CAPS if caps is None else caps)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp_of(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])




def field_tac(roles, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (4.0, 391.0), (4.0, 100.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    t.start_center, t.foe_start_center = (0.0, 600.0), (0.0, 100.0)    # own way off the field: +z
    t.hopeless = True
    return t


HA = "3c_Ala_Alani_Horse_Skirmishers"
L = []
t = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "missile", "A1.5": "line1"}, L)
G = un("A1.1", "Rom_General", 0, 700, 40, kind="cav")
SUR = un("A1.2", "Rom_Principes", 0, 300, 100)          # enemies left and right
ONE = un("A1.3", "Rom_Principes", 200, 300, 100)        # one enemy in front
HAU = un("A1.4", HA, -300, 450, 60, kind="cav", ammo=300.0, rng=85)   # database range 85 m counts (owner 12.12.)
FRE = un("A1.5", "Rom_Principes", 300, 500, 100)        # out of melee
FO = [un("E1.1", "Rom_Hastati", -20, 300), un("E1.2", "Rom_Hastati", 20, 300), un("E1.3", "Rom_Hastati", 200, 320),
      un("E1.4", "Rom_Hastati", -300, 380)]


def step(units, k, foes=FO):
    st = mkst(units + foes, k)
    st["caps"] |= {"rout"}
    t.caps = st["caps"]
    t.extra_lines = []
    gs = t.hopeless_groups(st, [u for u in st["units"] if u["side"] == "E"], set())
    return {g["units"][0]: g for g in gs}, list(t.extra_lines)


print("--- 1. last stand and flight")
g, ex = step([G, SUR, ONE, HAU, FRE], 100)
check("surrounded from two sides: fights on (last stand)", g["A1.2"]["task"] == "attack" and g["A1.2"]["name"].startswith("Last stand"), g["A1.2"])
check("one enemy in front only: flees (withdraw task = rout line)", g["A1.3"]["task"] == "withdraw", g["A1.3"])
check("out of melee: flees", g["A1.5"]["task"] == "withdraw", g["A1.5"])
check("the general flees", g["A1.1"]["task"] == "withdraw", g["A1.1"])
print("--- 2. missile cavalry")
h = g["A1.4"]
check("an enemy in range: shoots at it with keep_range (fire mode), not a flight", h["task"] == "attack" and h["target"] == "E1.4"
      and h.get("keep_range_m") == 68, h)
check("skirmish mode on, once", "o=A1.4,skirmish,1" in ex and "A1.4" not in t.withdrawn, ex)
g2, ex2 = step([G, SUR, ONE, dict(HAU, x=-300, z=560), FRE], 101)
check("next tick no second skirmish line", "o=A1.4,skirmish,1" not in ex2, ex2)
far = dict(HAU, x=-300, z=700)
g3, _ = step([G, SUR, ONE, far, FRE], 102)
check("nothing in range: rides away from the enemy towards the own edge (+z)", g3["A1.4"]["task"] == "move"
      and g3["A1.4"]["to"][1] > 700 + 100, g3["A1.4"])
g4, _ = step([G, SUR, ONE, dict(far, z=960), FRE], 103)
check("near the map edge (|z| >= 950): routs", g4["A1.4"]["task"] == "withdraw" and any("routs (at the map edge)" in s for s in L), g4["A1.4"])
t.withdrawn.discard("A1.4")
t.hcav = T.HCAV.HopelessCav()
g5, _ = step([G, SUR, ONE, dict(HAU, ammo=0.0), FRE], 104)
check("no ammunition: routs", g5["A1.4"]["task"] == "withdraw", g5["A1.4"])
t.withdrawn.discard("A1.4")
t.hcav = T.HCAV.HopelessCav()
g6, _ = step([G, SUR, ONE, dict(HAU, x=-300, z=360), FRE], 105)   # 20 m from E1.4
check("in melee (not surrounded): routs", g6["A1.4"]["task"] == "withdraw", g6["A1.4"])
t.withdrawn.discard("A1.4")
t.hcav = T.HCAV.HopelessCav()
step([G, SUR, ONE, far, FRE], 200)
g7, _ = step([G, SUR, ONE, dict(far, z=703), FRE], 216)
check("stuck while riding (3 m in 16 s): routs", g7["A1.4"]["task"] == "withdraw", g7["A1.4"])
t.withdrawn.discard("A1.4")
t.hcav = T.HCAV.HopelessCav()
step([G, SUR, ONE, HAU, FRE], 300)
g8, _ = step([G, SUR, ONE, HAU, FRE], 300 + T.HCAV.HC_MAX_S)
check("time limit: routs", g8["A1.4"]["task"] == "withdraw", g8["A1.4"])
T.HOPELESS_CAV_ON = False
t.withdrawn.discard("A1.4")
g9, _ = step([G, SUR, ONE, HAU, FRE], 500)
check("switch off: missile cavalry flees at once as before", g9["A1.4"]["task"] == "withdraw", g9["A1.4"])
T.HOPELESS_CAV_ON = True
print("\nRESULT r2: %s (%d errors)" % ("OK" if not FAILS[0] else "ERRORS", FAILS[0]))
sys.exit(FAILS[0])
