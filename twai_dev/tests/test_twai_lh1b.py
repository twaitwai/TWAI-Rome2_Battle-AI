"""test_twai_lh1b.py - LH1b: Claude directives and PT1 plan tasks keep LH1's closed line intact (twai_lhdirect.py,
owner 23.11.). Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_lh1b.py"""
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


def scene(tick, ez=70.0, wing=(320, 80), typ=PIKE):
    """Pike line A1.2..A1.5 at x -120, -40, 40, 120 (z 0), rider A1.6 on the right wing. Enemy line E1.2..E1.5 in
    front of them at z ez, the wing enemy E1.6 far out on the right. typ: the own line type."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", typ, -120, 0), unit("A1.3", typ, -40, 0),
          unit("A1.4", typ, 40, 0), unit("A1.5", typ, 120, 0), unit("A1.6", CAV, 220, -20),
          unit("E1.2", PIKE, -120, ez), unit("E1.3", PIKE, -40, ez), unit("E1.4", PIKE, 40, ez),
          unit("E1.5", PIKE, 120, ez), unit("E1.6", PIKE, wing[0], wing[1])]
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


def plan_task(t, uid, eid):
    PT.state(t)["tasks"][uid] = {"kind": "attack", "target": eid, "then": None, "then_from": None, "prio": 1,
                                 "until": None, "src": 1, "t0": 1, "status": "running", "group": True, "part": 1,
                                 "started": None, "t1": None}


def ready(ez=70.0, wing=(320, 80), tick=10):
    logs = []
    st = scene(tick, ez, wing)
    t = tactician(logs, st)
    t.step(st)
    return logs, t, st


PLAN = {"name": "Plan: A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.6", "run": True,
        "on_target_lost": "nearest"}

print("--- 1. a PT1 attack on the far wing enemy by a line pike, line closed")
logs, t, st = ready()
lm = t.__dict__.get("_lh1") or {}
check("1a: LH1 closed the line (A1.2..A1.5 members, free enemies)", lm.get("closed") and
      {"A1.2", "A1.3", "A1.4", "A1.5"} <= lm.get("members", set()), lm.get("members"))
plan_task(t, "A1.2", "E1.6")
g = late(t, st, {"A1.2": dict(PLAN)}).get("A1.2") or {}
check("1b: the plan attack on E1.6 (440 m beside its lane) is refused: A1.2 runs a Line 1 LH1 group",
      g.get("name") == "Line 1 LH1 A1.2" and not (g.get("task") == "attack" and g.get("target") == "E1.6"), g)
check("1c: it keeps LH1's lane job: attacks E1.2 in its lane (or holds its slot)",
      (g.get("task") == "attack" and g.get("target") == "E1.2") or g.get("task") == "move", g)
want = "LH1b: A1.2 directive attack E1.6 (PT1) refused (line closed, free enemy E1.6)"
check("1d: logged '%s'" % want, want in logs, [x for x in logs if "LH1b" in x])
check("1e: the PT1 task is marked '%s' (kept, not ended)" % LHD.LH1B_STATUS,
      PT.state(t)["tasks"]["A1.2"]["status"] == LHD.LH1B_STATUS, PT.state(t)["tasks"]["A1.2"])
n = sum(1 for x in logs if x.startswith("LH1b: A1.2"))
st2 = scene(11)
late(t, st2, {"A1.2": dict(PLAN)})
check("1f: next second refused again but not logged again (20 s)",
      sum(1 for x in logs if x.startswith("LH1b: A1.2")) == n, [x for x in logs if "LH1b" in x])
st3 = scene(31)
late(t, st3, {"A1.2": dict(PLAN)})
check("1g: logged again after 20 s", sum(1 for x in logs if x.startswith("LH1b: A1.2")) == n + 1,
      [x for x in logs if "LH1b" in x])

print("--- 2. Claude directives")
logs, t, st = ready()
cl = lambda uid, **kw: dict({"name": "Claude: %s" % uid, "units": [uid], "run": True}, **kw)   # noqa: E731
r = late(t, st, {"A1.3": cl("A1.3", task="attack", target="E1.3", on_target_lost="nearest"),
                 "A1.6": cl("A1.6", task="attack", target="E1.6", on_target_lost="nearest"),
                 "A1.4": cl("A1.4", task="move", to=[40, -160], shape="free",
                            positions=[{"unit": "A1.4", "x": 100, "z": -160}]),
                 "A1.5": cl("A1.5", task="move", to=[260, 10], shape="free",
                            positions=[{"unit": "A1.5", "x": 260, "z": 10}])})
check("2a: an in-lane attack directive is kept (A1.3 on E1.3)",
      r["A1.3"].get("name") == "Claude: A1.3" and r["A1.3"].get("target") == "E1.3", r["A1.3"])
check("2b: a cavalry directive is kept (A1.6 is no line member)",
      r["A1.6"].get("name") == "Claude: A1.6" and r["A1.6"].get("target") == "E1.6", r["A1.6"])
check("2c: a fall back move 160 m behind the line is kept", r["A1.4"].get("name") == "Claude: A1.4", r["A1.4"])
check("2d: a move 140 m sideways is refused (A1.5 back to LH1)", r["A1.5"].get("name") == "Line 1 LH1 A1.5", r["A1.5"])
check("2e: logged 'LH1b: A1.5 directive move 140 m sideways refused (line closed, free enemy E1.5)'",
      "LH1b: A1.5 directive move 140 m sideways refused (line closed, free enemy E1.5)" in logs,
      [x for x in logs if "LH1b" in x])
check("2f: no refusal log for the kept directives",
      not any(x.startswith(("LH1b: A1.3", "LH1b: A1.6", "LH1b: A1.4")) for x in logs), [x for x in logs if "LH1b" in x])
r = late(t, st, {"A1.4": {"name": "Withdraw A1.4", "units": ["A1.4"], "task": "withdraw"},
                 "A1.3": cl("A1.3", task="attack", target="E1.6", on_target_lost="nearest")})
check("2g: a withdraw group is kept", r["A1.4"].get("name") == "Withdraw A1.4" and r["A1.4"].get("task") == "withdraw",
      r["A1.4"])
check("2h: a Claude attack beside the lane is refused (A1.3 on E1.6)", r["A1.3"].get("name") == "Line 1 LH1 A1.3",
      r["A1.3"])

print("--- 3. after the line dissolved (every enemy land unit bound)")
logs, t, st = ready(ez=20.0, wing=(230, 0))
lm = t.__dict__.get("_lh1") or {}
check("3a: LH1 dissolved the line", not lm.get("closed") and any("line dissolves" in x for x in logs),
      [x for x in logs if "LH1" in x])
plan_task(t, "A1.2", "E1.6")
g = late(t, st, {"A1.2": dict(PLAN)}).get("A1.2") or {}
check("3b: the same plan attack on E1.6 is kept", g.get("name") == "Plan: A1.2" and g.get("target") == "E1.6", g)
check("3c: no LH1b log, PT1 status untouched", not any("LH1b" in x for x in logs)
      and PT.state(t)["tasks"]["A1.2"]["status"] == "running", PT.state(t)["tasks"]["A1.2"])

print("--- 4. switch off and the full tactician step")
LHD.LH1B_ON = False
logs, t, st = ready()
plan_task(t, "A1.2", "E1.6")
g = late(t, st, {"A1.2": dict(PLAN)}).get("A1.2") or {}
LHD.LH1B_ON = True
check("4a: switch off: the plan attack on E1.6 is kept (old behaviour), no LH1b log, status untouched",
      g.get("name") == "Plan: A1.2" and not any("LH1b" in x for x in logs)
      and PT.state(t)["tasks"]["A1.2"]["status"] == "running", g)


def step_directive(on):
    LHD.LH1B_ON = on
    logs = []
    st = scene(10, typ=SWORD)   # pikes: PKW1 already drops Claude's directive (owner rule 21.11.)
    t = tactician(logs, st)
    t.step(st)
    t.directives["A1.2"] = ({"unit": "A1.2", "action": "attack", "target": "E1.6"}, 200, 10)
    st = scene(11, typ=SWORD)
    t.step(st)
    LHD.LH1B_ON = True
    return logs, gof(t.last_groups).get("A1.2") or {}, t


logs, g, t = step_directive(True)
check("4b: Tactician.step (sword line): Claude's directive A1.2 -> E1.6 is built before LH1's pass and refused there",
      g.get("name") == "Line 1 LH1 A1.2" and any(x.startswith("LH1b: A1.2 directive attack E1.6 refused") for x in logs),
      (g, [x for x in logs if "LH1b" in x or "Directive" in x]))
check("4c: Claude's directive stays registered (runs again once the line dissolves)", "A1.2" in t.directives,
      t.directives)
logs0, g0, t0 = step_directive(False)
check("4d: switch off, Tactician.step: A1.2 attacks E1.6 by Claude's directive (old behaviour)",
      g0.get("name") == "Claude: A1.2" and g0.get("target") == "E1.6" and not any("LH1b" in x for x in logs0), g0)

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
raise SystemExit(len(fails))
