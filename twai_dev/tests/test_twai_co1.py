"""test_twai_co1.py - CO1: line 1 and line 2 advance closed, no line unit more than 10 s of march ahead of the main
army (twai_formation.py, owner foot.13 / common.8, Plan_IV.md I9). Synthetic scenes in metres, bearing 0 = facing +z,
the line faces +z from the anchor (0, 0), types from twai_units.json (Rom_Triarii walks 1.25 m/s, the others 1.5).
Start: python twai_dev\\tests\\test_twai_co1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_formation as CO
import twai_linekeep as LK
import twai_tactics as T
import twai_linefront as LF1M; LF1M.LF1_ON = False   # LF1 pinned off (owner 23.11. rule changes the checked line and post)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SLOW, SWORD, CAV, GEN, JAV = "Rom_Triarii", "Gal_Shortswordsmen", "Rom_Equites", "Rom_General", "Rom_Velites"
LEAD = CO.CO1_AHEAD_S * 1.25   # the main army walks at the Triarii's 1.25 m/s: 12.5 m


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
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "hammer_left",
         "A1.7": "line1"}


def tactician(logs, st, phase="advance"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def line(name, uids, z=50.0):
    return {"name": name, "units": list(uids), "task": "move", "to": [0, z], "shape": "line", "face": [0, z + 300],
            "run": False}


def attack(uid, eid, name=None, **kw):
    g = {"name": name or "Pair %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def units(z3=20.0, z5=-50.0, extra=()):
    return [unit("A1.1", GEN, 0, -90, 100), unit("A1.2", SLOW, -50, 0), unit("A1.3", SWORD, 0, z3),
            unit("A1.4", SWORD, 50, 5), unit("A1.5", SWORD, 0, z5), unit("A1.6", CAV, -200, 120),
            unit("E1.1", SWORD, 0, 400)] + list(extra)


def run(groups, us, phase="advance", t=None, logs=None, tick=30, prep=None):
    logs = [] if logs is None else logs
    st = scene(tick, us)
    if t is None:
        t = tactician(logs, st, phase)
    t.tick = tick
    if prep:
        prep(t, st)
    gs = [dict(g) for g in groups]
    CO.apply(t, st, gs, t.foes(st))
    return t, st, gs, {u: g for g in gs for u in g["units"]}, logs


print("--- 1. a fast unit waits for the line")
t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.3", "A1.4"]), line("Line 2", ["A1.5"], -20)], units())
g3 = o.get("A1.3", {})
check("1a: A1.3 20 m ahead of the slowest line 1 unit (lead 12.5 m = 10 s at the Triarii's walk) waits: halt "
      "'Line 1 CO1 waits A1.3'", g3.get("name") == "Line 1 CO1 waits A1.3" and g3.get("task") == "halt", g3)
check("1b: logged once 'CO1: A1.3 waits for the line (would be 40 s ahead)' (slot 50 m, reference 0 m, 1.25 m/s)",
      logs == ["CO1: A1.3 waits for the line (would be 40 s ahead)"], logs)
check("1c: A1.4 5 m ahead walks on in Line 1, the slowest unit A1.2 too, line 2 behind too",
      [o.get(u, {}).get("name") for u in ("A1.2", "A1.4", "A1.5")] == ["Line 1", "Line 1", "Line 2"], o)
check("1d: the wait faces forward and holds where it stands (no walk back)", g3.get("face", [0, 0])[1] > 200
      and "to" not in g3, g3)
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": gs}, st)
sl = next(g for g in ex.groups if g["name"] == "Line 1")["slots"]
xs = sorted(sl[u][0] for u in sl)
check("1e: line 1 keeps its executor spacing: neighbour gaps at most CO1_GAP_M", all(b - a - 40.0 <= CO.CO1_GAP_M
                                                                                  for a, b in zip(xs, xs[1:])), xs)
check("1f: the waiting unit's idle clock and pairing progress clock start again (it waits on purpose)",
      "A1.3" not in t.idle_since, t.idle_since)
t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.3", "A1.4"])], units(z3=10.0), t=t, logs=logs, tick=31)
check("1g: 10 m ahead (more than half the lead) it still waits", o.get("A1.3", {}).get("name") == "Line 1 CO1 waits A1.3", o)
t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.3", "A1.4"])], units(z3=5.0), t=t, logs=logs, tick=32)
check("1h: 5 m ahead (at most half the lead) it walks on in Line 1", o.get("A1.3", {}).get("name") == "Line 1", o)
t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.3", "A1.4"], z=10.0)], units(z3=20.0))
check("1i: a target behind the unit (slot at 10 m, unit at 20 m) is no march ahead: no wait",
      o.get("A1.3", {}).get("name") == "Line 1", o)
t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.3", "A1.4"]), line("Line 2", ["A1.5"], 60)], units(z5=30.0))
check("1j: a line 2 unit 30 m ahead of the slowest line 1 unit waits too ('Line 2 CO1 waits A1.5')",
      o.get("A1.5", {}).get("name") == "Line 2 CO1 waits A1.5", o)

def standing(secs):
    def prep(t, st):
        t.poshist["A1.2"] = [(st["tick"] - k, -50.0, 0.0) for k in range(secs, -1, -1)]
    return prep


t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.3", "A1.4"])], units(z3=15.0), prep=standing(10))
w10 = o.get("A1.3", {}).get("name")
t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.3", "A1.4"])], units(z3=15.0), prep=standing(16))
check("1k: the rear unit A1.2 stands with its slot ahead: after 10 s it still holds A1.3 (15 m ahead), after 15 s it "
      "does not hold the line (logged once), the next rearmost A1.4 does: A1.3 walks on",
      w10 == "Line 1 CO1 waits A1.3" and o.get("A1.3", {}).get("name") == "Line 1"
      and logs == ["CO1: A1.2 does not hold the line (stuck or sideways for 15 s)"], (w10, o.get("A1.3"), logs))

print("--- 2. not touched: cavalry, missile foot before contact, melee, directives, plan, emergency, exit, pursuit")
us = units(z3=60.0, extra=[unit("A1.7", JAV, 100, 60)])
gs0 = [line("Line 1", ["A1.2", "A1.4", "A1.7"], z=100), {"name": "Hammer left", "units": ["A1.6"], "task": "move",
       "to": [-200, 300], "shape": "line", "face": [-200, 600]}, attack("A1.3", "E1.1", "Claude: A1.3")]
t, st, gs, o, logs = run(gs0, us)
check("2a: the cavalry hammer far ahead, the javelin foot (role line1) before contact and a Claude directive: untouched",
      [o.get(u, {}).get("name") for u in ("A1.6", "A1.7", "A1.3")] == ["Hammer left", "Line 1", "Claude: A1.3"], o)
gs0 = [line("Line 1", ["A1.2", "A1.4"], z=100), attack("A1.3", "E1.1", "Plan: A1.3"),
       attack("A1.5", "E1.1", "Guard general GE3 A1.5"), {"name": "Withdraw A1.7", "units": ["A1.7"], "task": "withdraw"}]
t, st, gs, o, logs = run(gs0, units(z3=60.0, z5=60.0, extra=[unit("A1.7", SWORD, 100, 60)]))
check("2b: a plan task, an emergency guard and an exit group far ahead: untouched",
      [o.get(u, {}).get("name") for u in ("A1.3", "A1.5", "A1.7")] == ["Plan: A1.3", "Guard general GE3 A1.5", "Withdraw A1.7"], o)
t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.4"]), attack("A1.3", "E1.9")],
                         units(z3=40.0, extra=[unit("E1.9", SWORD, 0, 60)]), phase="engage")
check("2c: a unit in melee (enemy 20 m away) is not touched", o.get("A1.3", {}).get("name") == "Pair A1.3", o)
t, st, gs, o, logs = run([line("Line 1", ["A1.2", "A1.3", "A1.4"])], units(), phase="pursuit")
check("2d: pursuit phase: untouched", o.get("A1.3", {}).get("name") == "Line 1", o)

print("--- 3. pairs: a held unit keeps its pair target, in contact and before")


def prep(t, st):
    t.assign["A1.3"] = ("E1.1", 10)
    t.pair_track["A1.3"] = ("E1.1", 10, 400.0)


fight = [unit("E1.2", SWORD, -50, 20), unit("E1.3", SWORD, 50, 25)]
t, st, gs, o, logs = run([attack("A1.2", "E1.2"), attack("A1.3", "E1.1"), attack("A1.4", "E1.3")],
                         units(z3=30.0, extra=fight), phase="engage", prep=prep)
check("3a: in contact A1.3 30 m beyond the fight runs to E1.1 at 400 m: it waits and keeps its pair (no block), "
      "logged 'CO1: A1.3 waits for the line (would be 320 s ahead)'", o.get("A1.3", {}).get("name") == "Line 1 CO1 waits A1.3"
      and ("A1.3", "E1.1") not in t.block and t.assign.get("A1.3", (None,))[0] == "E1.1"
      and logs == ["CO1: A1.3 waits for the line (would be 320 s ahead)"], (o.get("A1.3"), t.block, t.assign, logs))


t, st, gs, o, logs = run([attack("A1.2", "E1.2"), attack("A1.3", "E1.1"), attack("A1.4", "E1.3")],
                         units(z3=30.0, extra=fight), t=t, logs=logs, tick=31)
check("3b: the next tick the pairing pairs the held A1.3 with E1.1 again: its pairing time becomes now (the pairing's "
      "own hold rule keeps the pair through the wait), it still waits", t.assign.get("A1.3") == ("E1.1", 31)
      and o.get("A1.3", {}).get("name") == "Line 1 CO1 waits A1.3", (t.assign.get("A1.3"), o.get("A1.3")))
t, st, gs, o, logs = run([attack("A1.2", "E1.1"), attack("A1.3", "E1.1"), attack("A1.4", "E1.1")],
                         units(z3=30.0), phase="engage", prep=prep)
check("3c: before contact (nobody in melee) the fast pair waits, its pairing stays, its no-progress clock restarts",
      o.get("A1.3", {}).get("name") == "Line 1 CO1 waits A1.3" and t.assign.get("A1.3", (None,))[0] == "E1.1"
      and t.pair_track["A1.3"][1] == 30, (o.get("A1.3"), t.assign, t.pair_track))

print("--- 4. full Tactician.step, switch off, siege, deployment, errors")
logs = []
st = scene(30, units())
t = tactician(logs, st, phase="advance")
t.anchor, t.face = (0.0, 50.0), (0.0, 350.0)
t.step(st)
o = {u: g["name"] for g in t.last_groups for u in g["units"]}
check("4a: through Tactician.step: the fast A1.3 waits for the line", o.get("A1.3") == "Line 1 CO1 waits A1.3", o)
CO.CO1_ON = False
t.step(dict(st, tick=31))
o = {u: g["name"] for g in t.last_groups for u in g["units"]}
check("4b: switch off: A1.3 marches in Line 1 as before", o.get("A1.3") == "Line 1", o)
CO.CO1_ON = True
base = [line("Line 1", ["A1.2", "A1.3", "A1.4"])]
t, st, gs, o, logs = run(base, units(), prep=lambda t, st: setattr(t, "siege_att", lambda: True))
t2, st2, gs2, o2, l2 = run(base, units(), prep=lambda t, st: st.update(phase="deploy"))
check("4c: siege attack and deployment: groups unchanged", gs == base and gs2 == base, (gs, gs2))
logs = []
t = tactician(logs, scene(30, []))
try:
    CO.apply(t, scene(30, [dict(unit("A1.2", SLOW, 0, 0), x=None)]), None, [])
    ok = True
except Exception:  # noqa
    ok = False
check("4d: broken input never raises (logged as CO1 error); switch on by default", ok and CO.CO1_ON is True
      and any(l.startswith("CO1 error") for l in logs), logs)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
