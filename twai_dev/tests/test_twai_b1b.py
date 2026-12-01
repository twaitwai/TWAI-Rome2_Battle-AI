"""test_twai_b1b.py - B1b: hooks of twai_fatigue.py in twai_tactics.py (tired column, relief prefers fresh units,
walk instead of run). Synthetic situations, types from twai_units.json. Start: PYTHONPATH=. python3 test_twai_b1b.py
(exit code = number of fails)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_fatigue as F
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.2": ("3c_Ala_Alani_Axemen", "inf")}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False,
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}


def tactician(roles):
    t = T.Tactician(DB)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "battle", 0
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def tire(t, uid, pts, tick=1):
    t.fatigue.mem[uid] = F._Rec(float(pts), 0.0, 0.0, tick)


print("--- 1. switch and object")
check("FATIGUE_ON is on by default (game test 13.11.)", T.FATIGUE_ON is True)
check("Tactician has a Fatigue object", isinstance(tactician({}).fatigue, F.Fatigue))

print("--- 2. tired column in unit_line")
P = {"A1.2": (0, -40), "A1.3": (30, -90), "E1.1": (0, 400)}
for on in (False, True):
    T.FATIGUE_ON = on
    t = tactician({"A1.2": "line1", "A1.3": "line2"})
    t.step(scene(1, P))
    tire(t, "A1.2", 90)
    line = t.unit_line(scene(2, P)["by_id"]["A1.2"])
    if on:
        check("on: the line carries 'tired 4.5/5'", "tired 4.5/5" in line, line[-80:])
    else:
        check("off: no tired part", "tired" not in line, line[-80:])
T.FATIGUE_ON = True
t = tactician({"A1.2": "line1"})
check("on: unit without estimate gets no tired part", "tired" not in t.unit_line(scene(1, P)["by_id"]["A1.2"]))
T.FATIGUE_ON = False

print("--- 3. update hook in step")
for on in (False, True):
    T.FATIGUE_ON = on
    t = tactician({"A1.2": "line1", "A1.3": "line2"})
    t.step(scene(1, P))
    t.step(scene(2, P))
    check("%s: fatigue records %s" % ("on" if on else "off", "exist" if on else "stay empty"),
          bool(t.fatigue.mem) == on, list(t.fatigue.mem)[:3])
T.FATIGUE_ON = False

print("--- 4. relief picks the fresh reliever")
RP = {"A1.2": (0, -40), "A1.3": (-20, -90), "A1.4": (20, -90), "E1.1": (0, -20)}
NOW = 1000


def relief_pick(on, tired_id=None):
    T.FATIGUE_ON = on
    t = tactician({"A1.2": "line1", "A1.3": "line2", "A1.4": "line2"})
    st = scene(NOW, RP)
    t.fatigue.update(t, st)
    if tired_id:
        tire(t, tired_id, 90, NOW)
    t.assign["A1.2"] = ("E1.1", NOW - 200)
    t.melee_since["A1.2"] = NOW - 500
    by = st["by_id"]
    t.handle_relief(st, [by["A1.2"]], [by["A1.3"], by["A1.4"]], [by["E1.1"]])
    return t.relief.get("A1.2")


check("off: tie goes to the first candidate (as before)", relief_pick(False, "A1.3") == "A1.3")
check("on, both fresh: tie goes to the first candidate (as before)", relief_pick(True) == "A1.3")
check("on, A1.3 tired: A1.4 relieves", relief_pick(True, "A1.3") == "A1.4")
check("on, A1.4 tired: A1.3 relieves", relief_pick(True, "A1.4") == "A1.3")
T.FATIGUE_ON = False
check("relief_cost: 0 for a fresh or unknown unit", F.relief_cost(tactician({}), "A1.9") == 0.0)
t = tactician({})
tire(t, "A1.2", 60)
check("relief_cost: %.0f m per level" % F.RELIEF_PENALTY_M, abs(F.relief_cost(t, "A1.2") - 3 * F.RELIEF_PENALTY_M) < 1e-6)

print("--- 5. walk instead of run (calm_groups)")


def groups_run(ids=("A1.2",)):
    return [{"name": "g", "units": list(ids), "task": "attack", "target": "E1.1", "run": True}]


CP = {"A1.2": (0, -40), "A1.3": (0, -60), "A1.5": (0, -330), "E1.1": (0, 400), "E1.2": (80, 420)}
st = scene(5, CP)
foes = [u for u in st["units"] if u["side"] == "E"]
t = tactician({})
tire(t, "A1.2", 70, 5)   # level 3.5
g = groups_run()
check("level 3.5, enemy 440 m away: walks", F.calm_groups(t, st, g, foes) == ["g"] and g[0]["run"] is False, g)
t = tactician({})
tire(t, "A1.2", 58, 5)   # level 2.9
g = groups_run()
F.calm_groups(t, st, g, foes)
check("level 2.9: still runs", g[0]["run"] is True)
t = tactician({})
tire(t, "A1.2", 60, 5)   # level 3.0 exactly: not above
g = groups_run()
F.calm_groups(t, st, g, foes)
check("level 3.0 is not above 3: still runs", g[0]["run"] is True)
t = tactician({})
tire(t, "A1.2", 100, 5)
near = scene(5, dict(CP, **{"E1.1": (0, 150)}))
g = groups_run()
F.calm_groups(t, near, g, [u for u in near["units"] if u["side"] == "E"])
check("exhausted, enemy 190 m away: still runs", g[0]["run"] is True)
edge = scene(5, dict(CP, **{"E1.1": (0, -40.0 + F.WALK_FAR_M - 0.5), "E1.2": (80, 900)}))
g = groups_run()
F.calm_groups(t, edge, g, [u for u in edge["units"] if u["side"] == "E"])
check("enemy just inside 200 m: still runs", g[0]["run"] is True)
edge = scene(5, dict(CP, **{"E1.1": (0, -40 + F.WALK_FAR_M + 1), "E1.2": (80, 900)}))
g = groups_run()
F.calm_groups(t, edge, g, [u for u in edge["units"] if u["side"] == "E"])
check("enemy just outside 200 m: walks", g[0]["run"] is False)
t = tactician({})
tire(t, "A1.2", 90, 5)
g = groups_run(("A1.2", "A1.3", "A1.5"))   # 1 of 3 tired: under half
F.calm_groups(t, st, g, foes)
check("1 of 3 units tired: the group keeps running", g[0]["run"] is True)
tire(t, "A1.3", 90, 5)
g = groups_run(("A1.2", "A1.3", "A1.5"))   # 2 of 3 tired
F.calm_groups(t, st, g, foes)
check("2 of 3 units tired: the group walks", g[0]["run"] is False)
g = [{"name": "m", "units": ["A1.2"], "task": "move", "run": False}, {"name": "n", "units": ["A1.2"], "task": "halt"}]
check("groups without run True are not touched", F.calm_groups(t, st, g, foes) == [] and g[0]["run"] is False and "run" not in g[1])
g = groups_run(("A1.7",))
check("unknown unit ids: group untouched", F.calm_groups(t, st, g, foes) == [] and g[0]["run"] is True)
check("no fatigue object: nothing changes", F.calm_groups(type("X", (), {})(), st, groups_run(), foes) == [])

print("--- 6. hook call in step")
calls = []
orig = F.calm_groups
F.calm_groups = lambda *a, **k: calls.append(1) or orig(*a, **k)
for on in (False, True):
    T.FATIGUE_ON = on
    del calls[:]
    t = tactician({"A1.2": "line1", "A1.3": "line2"})
    t.step(scene(1, P))
    check("%s: calm_groups %s called" % ("on" if on else "off", "is" if on else "is not"), bool(calls) == on, calls)
F.calm_groups = orig
T.FATIGUE_ON = False

print("fails:", len(fails))
sys.exit(len(fails))
