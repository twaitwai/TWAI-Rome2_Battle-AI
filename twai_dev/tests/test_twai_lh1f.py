"""test_twai_lh1f.py - LH1f (fix of LH1b, owner rule 05.12., game test 20261205_130221): a line 1 unit in a quiet
sector may leave its slot for a relief directive (twai_lhdirect._relief). Synthetic scenes in metres, the line faces
+z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_lh1f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_lhdirect as LHD
import twai_lineintact as LH
import twai_plantask as PT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, CAV, GEN, SWORD = "Gre_Bronze_Shield_Pike", "Gal_Medium_Cav", "Rom_General", "Gal_Shortswordsmen"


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


def scene(tick, typ=SWORD, free=(300, 300), e3=True, a5=(120, 0), extra=()):
    """Line A1.2..A1.5 at x -120, -40, 40, 120 (z 0). A1.2 fights E1.2 and E1.3 (outnumbered) at its front. The
    free enemy E1.6 keeps LH1's line closed (default 350 m from A1.5: A1.5's sector is quiet)."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", typ, -120, 0), unit("A1.3", typ, -40, 0),
          unit("A1.4", typ, 40, 0), unit("A1.5", typ, a5[0], a5[1]), unit("A1.6", CAV, 220, -20),
          unit("E1.2", SWORD, -120, 12), unit("E1.6", SWORD, free[0], free[1])]
    if e3:
        us.append(unit("E1.3", SWORD, -100, 12))
    us += [unit(*x) for x in extra]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1",
         "A1.6": "hammer_right"}


def tactician(logs, st):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def late(t, st, swap):
    """LH1's late pass on the tactician's final groups with some groups swapped in (uid -> group)."""
    gs = copy.deepcopy(t.last_groups)
    for uid, g in swap.items():
        gs = [dict(x, units=[u for u in x["units"] if u != uid]) for x in gs]
        gs = [x for x in gs if x["units"]] + [g]
    LH.apply(t, st, gs, t.foes(st))
    return gof(gs)


def ready(**kw):
    logs = []
    st = scene(10, **kw)
    t = tactician(logs, st)
    t.step(st)
    return logs, t, st


def claude(uid="A1.5", eid="E1.2", name="Claude:"):
    return {"name": "%s %s" % (name, uid), "units": [uid], "task": "attack", "target": eid, "run": True,
            "attack_from": "flank"}


def started(logs, uid="A1.5"):
    return [x for x in logs if x.startswith("LH1f: %s leaves its slot" % uid)]


print("--- 1. quiet sector: A1.5 may leave its slot to relieve the outnumbered A1.2")
logs, t, st = ready()
lm = t.__dict__.get("_lh1") or {}
check("1a: LH1 closed the line (free enemy E1.6 far out)", lm.get("closed"), lm.get("closed"))
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("1b: Claude's attack A1.5 -> E1.2 (out of its lane) is kept", g.get("name") == "Claude: A1.5"
      and g.get("target") == "E1.2", g)
check("1c: logged 'LH1f: A1.5 leaves its slot to relieve A1.2 ...'", len(started(logs)) == 1
      and "relieve A1.2" in started(logs)[0], [x for x in logs if "LH1" in x])
check("1d: no LH1b refusal for A1.5", not any(x.startswith("LH1b: A1.5") for x in logs))
rec = (t.__dict__.get("_lh1b") or {}).get("relief", {}).get("A1.5") or {}
check("1e: relief record (friend A1.2, target E1.2, its slot near (120, 0))", rec.get("friend") == "A1.2"
      and rec.get("target") == "E1.2" and abs(rec["slot"][0] - 120) < 20, rec)
st = scene(11, a5=(60, 40))   # it walks off towards A1.2: 40 m ahead of the line now
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("1f: next second, 40 m ahead of the line: still kept (no LH1c pull back), started once only",
      g.get("name") == "Claude: A1.5" and len(started(logs)) == 1, (g, [x for x in logs if "LH1" in x]))

print("--- 2. no relief: sector not quiet, in melee, friend not outnumbered, switch off, siege")
logs, t, st = ready(free=(180, 60))   # a free enemy 85 m from A1.5
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("2a: a free enemy 85 m away: refused as before (Line 1 LH1 A1.5, LH1b log, no LH1f)",
      g.get("name") == "Line 1 LH1 A1.5" and any(x.startswith("LH1b: A1.5 directive attack E1.2") for x in logs)
      and not started(logs), (g, [x for x in logs if "LH1" in x]))
logs, t, st = ready(extra=[("E1.7", SWORD, 120, 15)])   # E1.7 touches A1.5
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("2b: A1.5 itself in melee: no relief", g.get("name") != "Claude: A1.5" and not started(logs), g)
logs, t, st = ready(e3=False)   # A1.2 fights E1.2 alone
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("2c: friend not outnumbered (one enemy): refused as before", g.get("name") == "Line 1 LH1 A1.5"
      and not started(logs), g)
logs, t, st = ready()
PT.state(t)["tasks"]["A1.5"] = {"kind": "attack", "target": "E1.2", "then": None, "then_from": None, "prio": 1,
                                "until": None, "src": 1, "t0": 1, "status": "running", "group": True, "part": 1,
                                "started": None, "t1": None}
g = late(t, st, {"A1.5": claude(name="Plan:")}).get("A1.5") or {}
check("2d: a PT1 relief task is kept too, its status stays running", g.get("name") == "Plan: A1.5"
      and PT.state(t)["tasks"]["A1.5"]["status"] == "running", (g, PT.state(t)["tasks"]["A1.5"]))
LHD.LH1F_ON = False
logs, t, st = ready()
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
LHD.LH1F_ON = True
check("2e: switch LH1F_ON off: refused as before (old fault)", g.get("name") == "Line 1 LH1 A1.5"
      and not started(logs), g)
logs, t, st = ready()
t.siege_def = lambda: True   # not a field battle (pa1 field gate): LH1 and LH1f change nothing
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("2f: not a field battle: the directive is untouched and no LH1f log", g.get("name") == "Claude: A1.5"
      and not started(logs), g)

print("--- 3. the relief ends (ARB7b premise rule) and LH1b takes the unit back")


def running(**kw):
    logs, t, st = ready()
    late(t, st, {"A1.5": claude()})
    st = scene(12, **kw)
    g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
    return logs, t, g


def ended(logs):
    return [x for x in logs if x.startswith("LH1f: A1.5 relief of A1.2 ends")]


logs, t, g = running(free=(160, 70))   # a free enemy 80 m from its old slot
check("3a: a free enemy comes within 100 m of its slot: relief ends, back to the line (Line 1 LH1 A1.5)",
      g.get("name") == "Line 1 LH1 A1.5" and ended(logs) and "from its slot" in ended(logs)[0],
      (g, [x for x in logs if "LH1" in x]))
logs, t, g = running(e3=False)
check("3b: A1.2 no longer outnumbered (E1.3 gone): relief ends", g.get("name") == "Line 1 LH1 A1.5"
      and ended(logs) and "no longer outnumbered" in ended(logs)[0], (g, ended(logs)))
logs, t, st = ready()
late(t, st, {"A1.5": claude()})
st = scene(12)
st["by_id"]["A1.2"]["routing"] = True
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("3c: A1.2 routs: relief ends", ended(logs) and "routs" in ended(logs)[0], ended(logs))
st = scene(14)   # quiet again and outnumbered again 2 s later
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("3d: the same relief does not start again within %d s" % LHD.LH1F_AGAIN_S,
      g.get("name") == "Line 1 LH1 A1.5" and len(started(logs)) == 1, (g, started(logs)))
st = scene(14 + LHD.LH1F_AGAIN_S)
g = late(t, st, {"A1.5": claude()}).get("A1.5") or {}
check("3e: after %d s at its slot it may start again" % LHD.LH1F_AGAIN_S,
      g.get("name") == "Claude: A1.5" and len(started(logs)) == 2, (g, started(logs)))

print("--- 4. full Tactician.step (sword line): LR1's relief directive reaches the orders, CO1 does not hold it")


def step_directive(on, steps=((11, (120, 0)), (12, (100, 25)), (13, (80, 50)))):
    LHD.LH1F_ON = on
    logs = []
    st = scene(10)
    t = tactician(logs, st)
    t.step(st)
    t.directives["A1.5"] = ({"unit": "A1.5", "action": "attack", "target": "E1.2"}, 200, 10)
    names = []
    for tick, p in steps:
        st = scene(tick, a5=p)
        t.step(st)
        names.append((gof(t.last_groups).get("A1.5") or {}).get("name"))
    LHD.LH1F_ON = True
    return logs, names, t


logs, names, t = step_directive(True)
check("4a: Tactician.step: A1.5 runs Claude's relief directive on E1.2 (LH1f logged)",
      names[0] == "Claude: A1.5" and started(logs), (names, [x for x in logs if "LH1" in x or "Directive" in x]))
check("4b: 25 and 50 m ahead of the line it keeps the directive, no LH1b refusal (CO1 skips directive groups by "
      "class, twai_formation line 'LK.owner(g)[1] != \"role\"'; this scene has the target behind it)",
      names[1:] == ["Claude: A1.5", "Claude: A1.5"] and not any(x.startswith("CO1: A1.5") for x in logs)
      and not any(x.startswith("LH1b: A1.5") for x in logs), (names, [x for x in logs if "A1.5" in x][:8]))
logs0, names0, t0 = step_directive(False)
check("4c: control, switch off: the directive is refused (Line 1 LH1 A1.5), the old fault",
      names0[0] == "Line 1 LH1 A1.5" and any(x.startswith("LH1b: A1.5") for x in logs0), names0)

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
raise SystemExit(len(fails))
