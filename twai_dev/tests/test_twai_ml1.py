"""test_twai_ml1.py - ML1 (owner 22.11.): escorts stay in the line, skirmishers at most their range ahead of it, behind
the own foot while enemy cavalry is free (twai_escortleash.py inside twai_mcover, game test 20261122_133832: A1.8 ran
as the escort of the javelins A1.10 about 270 m ahead of the block). Synthetic scenes in metres, bearing 0 = facing +z,
the line faces +z from the anchor (0, 0), types from twai_units.json (Rom_Velites throw 90 m).
Start: python twai_dev\\tests\\test_twai_ml1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_escortleash as ML
import twai_mcover as MC
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
ML.ML1_ON = True   # the package test runs with the switch on (switch off: checks 1e, 2d, 3e, 5b)
fails = []
N = [0]
SPEAR, SWORD, CAV, GEN, JAV = "Rom_Hastati", "Gal_Shortswordsmen", "Rom_Equites", "Rom_General", "Rom_Velites"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle"}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.8": "line2", "A1.9": "reserve",
         "A1.10": "missile", "A1.6": "hammer_left"}


def tactician(logs, st, phase="advance"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def line(name, uids, z=0.0):
    return {"name": name, "units": list(uids), "task": "move", "to": [0, z], "shape": "line", "face": [0, z + 300],
            "run": False}


def slot(uid, x, z):
    return {"name": "Missiles", "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}], "face": [x, z + 300], "run": False}


def army(extra=(), z10=40.0, x10=0.0):
    return [unit("A1.1", GEN, 0, -90, 100), unit("A1.2", SPEAR, -60, 0), unit("A1.3", SWORD, 0, 0),
            unit("A1.4", SWORD, 60, 0), unit("A1.8", SPEAR, 0, -30), unit("A1.10", JAV, x10, z10, 80)] + list(extra)


def base_groups(missile_group, reserve=False):
    gs = [line("Line 1", ["A1.2", "A1.3", "A1.4"]), line("Line 2", ["A1.8"], -30.0), missile_group]
    if reserve:
        gs.append(line("Reserve", ["A1.9"], -40.0))
    return gs


def run(us, groups, on=True, tick=60, t=None, logs=None, prep=None):
    logs = [] if logs is None else logs
    st = scene(tick, [dict(u) for u in us])
    if t is None:
        t = tactician(logs, st)
    t.tick = tick
    if prep:
        prep(t, st)
    gs = [dict(g, units=list(g["units"])) for g in groups]
    old = ML.ML1_ON
    ML.ML1_ON = on
    try:
        MC.cover_groups(t, st, gs, t.foes(st))
    finally:
        ML.ML1_ON = old
    return t, st, gs, {u: g for g in gs for u in g["units"]}, logs


def ml(logs):
    return [x for x in logs if x.startswith("ML1")]


print("--- 1. battle 2 scene: free cavalry E1.5 365 m from the firing place, A1.8 was sent ahead as escort")
B2 = army([unit("E1.5", CAV, 0, 465), unit("E1.1", SWORD, 0, 600)])
t, st, gs, o, logs = run(B2, base_groups(slot("A1.10", 0.0, 100.0)))
g10 = o.get("A1.10", {})
check("1a: on: A1.10 stands behind the own foot ('Missiles covered A1.10' 20 m behind A1.3, z -20)",
      g10.get("name") == "Missiles covered A1.10" and abs(g10["to"][1] + 20.0) < 0.01 and abs(g10["to"][0]) < 0.01, g10)
check("1b: on: logged 'ML1: enemy cavalry E1.5 free: A1.10 stands behind the own foot'",
      ml(logs) == ["ML1: enemy cavalry E1.5 free: A1.10 stands behind the own foot"], logs)
check("1c: on: A1.8 stays in Line 2, no 'Escort of' group, no escort record",
      o.get("A1.8", {}).get("name") == "Line 2" and not any(g["name"].startswith("Escort of") for g in gs)
      and not t.__dict__.get("mc_escort"), (o.get("A1.8"), t.__dict__.get("mc_escort")))
t, st, gs, o, logs = run(B2, base_groups(slot("A1.10", 0.0, 100.0)),
                         prep=lambda t, st: setattr(t, "mc_escort", {"A1.10": "A1.8"}))
check("1d: on: a remembered escort A1.8 (from an earlier tick) is dropped and stays in the line",
      o.get("A1.8", {}).get("name") == "Line 2" and not t.mc_escort, (o.get("A1.8"), t.mc_escort))
t, st, gs, o, logs = run(B2, base_groups(slot("A1.10", 0.0, 100.0)), on=False)
check("1e: off: the old MS1 rule, A1.8 goes ahead as 'Escort of A1.10' (as in the game test)",
      o.get("A1.8", {}).get("name") == "Escort of A1.10" and any("A1.8 goes with it as escort" in x for x in logs)
      and not ml(logs), (o.get("A1.8"), logs))

print("--- 2. rule 1: enemy foot threatens the firing place, no free cavalry")
FOOT = army([unit("E1.2", SWORD, 0, 150)])
t, st, gs, o, logs = run(FOOT, base_groups(slot("A1.10", 0.0, 80.0)))
check("2a: on: A1.8 (line 2) is refused as escort: logged 'ML1: A1.8 stays in the line (no escort ahead of the line "
      "for A1.10)'", o.get("A1.8", {}).get("name") == "Line 2"
      and "ML1: A1.8 stays in the line (no escort ahead of the line for A1.10)" in logs, (o.get("A1.8"), logs))
check("2b: on: without an escort MS1's rule 2 puts A1.10 behind the own foot ('Missiles covered A1.10')",
      o.get("A1.10", {}).get("name") == "Missiles covered A1.10" and o["A1.10"]["to"][1] < 0, o.get("A1.10"))
RES = FOOT + [unit("A1.9", SWORD, 40, -40)]
t, st, gs, o, logs = run(RES, base_groups(slot("A1.10", 0.0, 80.0), reserve=True))
check("2c: on: a reserve unit A1.9 may still escort ahead (rule 1 is for line units): 'Escort of A1.10'",
      o.get("A1.9", {}).get("name") == "Escort of A1.10" and o.get("A1.8", {}).get("name") == "Line 2",
      (o.get("A1.9"), o.get("A1.8")))
t, st, gs, o, logs = run(RES, base_groups(slot("A1.10", 0.0, 80.0), reserve=True), on=False)
check("2d: off: the nearer line 2 unit A1.8 escorts as before", o.get("A1.8", {}).get("name") == "Escort of A1.10",
      o.get("A1.8"))

import twai_missiletarget as MT  # noqa: E402
MTP1_WAS, MT.MTP1_ON = MT.MTP1_ON, False   # pinned (MTP1, owner 06.12.): it pulls the uncovered places of 3a (z 90, A1.3 95 m) and 4b (z 80, 80 m) back to 55 m from the foot; ML1 rules 2 and 3 alone here
print("--- 3. rule 2: at most the throwing range (90 m) ahead of the line before the lines meet")
DEEP = army([unit("E1.4", SWORD, 30, 400)], z10=20.0, x10=30.0)
PLAN = {"name": "Plan: A1.10", "units": ["A1.10"], "task": "attack", "target": "E1.4", "run": False}
t, st, gs, o, logs = run(DEEP, base_groups(PLAN))
g10 = o.get("A1.10", {})
check("3a: on: the PT1 firing place 320 m ahead (target E1.4 at z 400) is clamped to z 90 ('Missiles covered ML1 "
      "A1.10', move)", g10.get("name") == "Missiles covered ML1 A1.10" and g10.get("task") == "move"
      and abs(g10["to"][1] - 90.0) < 0.01, g10)
check("3b: on: the lateral place is kept (x 30) and it faces its target E1.4", abs(g10.get("to", [0])[0] - 30.0) < 0.01
      and g10.get("face") == [30.0, 400.0], g10)
check("3c: on: logged 'ML1: A1.10 firing place clamped to 90 m ahead of the line (was 320 m)'",
      ml(logs) == ["ML1: A1.10 firing place clamped to 90 m ahead of the line (was 320 m)"], logs)
t, st, gs, o, logs = run(DEEP, base_groups(PLAN), t=t, logs=logs, tick=61)
check("3d: on: the next tick keeps the clamp and logs nothing new", len(ml(logs)) == 1
      and o.get("A1.10", {}).get("name") == "Missiles covered ML1 A1.10", logs)
t, st, gs, o, logs = run(DEEP, base_groups(PLAN), on=False)
check("3e: off: the old MS1 rule (battle 1): A1.8 runs as 'Escort of A1.10' to the firing place deep in the enemy",
      o.get("A1.8", {}).get("name") == "Escort of A1.10" and o["A1.8"]["to"][1] > 300.0 and not ml(logs), o.get("A1.8"))
t, st, gs, o, logs = run(DEEP + [unit("E1.6", SWORD, -60, 15)], base_groups(PLAN))
check("3f: on: the lines met (A1.2 in melee with E1.6): no range clamp, but A1.8 still stays in the line (rule 1)",
      not any("clamped" in x for x in logs) and o.get("A1.8", {}).get("name") == "Line 2"
      and "ML1: A1.8 stays in the line (no escort ahead of the line for A1.10)" in logs, (o.get("A1.10"), logs))
t, st, gs, o, logs = run(army([unit("E1.1", SWORD, 0, 600)]), base_groups(slot("A1.10", 0.0, 60.0)))
check("3g: on: a slot 60 m ahead (within range, no threat) stays as it was", o.get("A1.10", {}).get("name") == "Missiles"
      and not ml(logs), (o.get("A1.10"), logs))

print("--- 4. rule 3: memory after the cavalry is bound, a place at the line")
logs = []
t, st, gs, o, logs = run(B2, base_groups(slot("A1.10", 0.0, 80.0)), logs=logs)
BOUND = army([unit("E1.5", CAV, 0, 465), unit("A1.6", CAV, 0, 450), unit("E1.1", SWORD, 0, 600)])
t, st, gs, o, logs = run(BOUND, base_groups(slot("A1.10", 0.0, 80.0)), t=t, logs=logs, tick=65)
check("4a: on: E1.5 bound by A1.6 5 s later: A1.10 still behind the foot (ML1_CALM_S 10 s)",
      o.get("A1.10", {}).get("name") == "Missiles covered A1.10", o.get("A1.10"))
t, st, gs, o, logs = run(BOUND, base_groups(slot("A1.10", 0.0, 80.0)), t=t, logs=logs, tick=60 + ML.ML1_CALM_S)
check("4b: on: 10 s without free cavalry: A1.10 takes its slot 80 m ahead again", o.get("A1.10", {}).get("name") ==
      "Missiles", o.get("A1.10"))
t, st, gs, o, logs = run(B2 + [], base_groups(slot("A1.10", 120.0, 0.0)), prep=None)
check("4c: on: free cavalry, but the firing place lies beside the line end (120, 0), not ahead: unchanged",
      o.get("A1.10", {}).get("name") == "Missiles" and not ml(logs), (o.get("A1.10"), logs))

MT.MTP1_ON = MTP1_WAS
print("--- 5. siege, switch off, errors, hook")
t1, st1, gs1, o1, l1 = run(B2, base_groups(slot("A1.10", 0.0, 100.0)),
                           prep=lambda t, st: setattr(t, "siege_def", lambda: True))
t2, st2, gs2, o2, l2 = run(B2, base_groups(slot("A1.10", 0.0, 100.0)), on=False,
                           prep=lambda t, st: setattr(t, "siege_def", lambda: True))
check("5a: siege (siege_def): ML1 on gives the same groups and logs as ML1 off", gs1 == gs2 and l1 == l2, (gs1, gs2))
logs = []
st = scene(60, [dict(u) for u in B2])
t = tactician(logs, st)
old = ML.ML1_ON
ML.ML1_ON = False
try:
    sp = (1.0, 2.0)
    same = ML.place(t, st, [], {}, st["by_id"]["A1.10"], slot("A1.10", 0, 100), sp, [], []) is sp
    ok = ML.escort_ok(t, st, st["by_id"]["A1.8"], (0.0, 100.0), st["by_id"]["E1.5"], "A1.10")
finally:
    ML.ML1_ON = old
check("5b: switch off: place returns the firing place unchanged, escort_ok says yes", same and ok is True)
bad = dict(st["by_id"]["A1.10"])
bad.pop("type")
r = ML.place(t, st, [], {}, bad, slot("A1.10", 0, 200), (0.0, 200.0), [], [st["by_id"]["A1.3"]])
check("5c: a broken unit (no type) never raises: the firing place stays, 'ML1 error' logged", r == (0.0, 200.0)
      and any(x.startswith("ML1 error") for x in logs), (r, logs))
src = inspect.getsource(MC._cover_groups)
check("5d: hooks inside twai_mcover: ML.place after the firing place, ML.escort_ok for the kept and the new escort",
      "ML.place(" in src and src.count("ML.escort_ok(") == 2
      and src.index("sp = firing_place(") < src.index("ML.place("), "")

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
