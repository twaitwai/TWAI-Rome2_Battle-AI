"""test_twai_pr1.py - PR1: frontal pairing of line 1 (twai_pairfront.py, owner rules 3 and 4, 21.11.). Before 100 m the
old pairing may pair by matchup and re-order; from 100 m the line order and the pairs are fixed and the line advances
straight ahead; at the first contact within 25 m all line units are paired by distance, nearest pair first.
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_pr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_pairfront as PRF
import twai_tactics as T
import twai_pairgreedy as PG1M; PG1M.PG1_ON = False   # PG1 pinned off (owner 23.11. lane pairing replaces 3c, 6b)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SWORD, CAV, GEN, BOW = "Gal_Shortswordsmen", "Gal_Medium_Cav", "Rom_General", "3c_Aux_Archers"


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


def tactician(logs, roles, st, phase="engage", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def slots_of(groups, st):
    plan = {"intent": "t", "groups": [dict(g) for g in groups]}
    ex = X.Executor()
    ex.set_plan(plan, st)
    out = {}
    for g in ex.groups:
        out.update(g.get("slots") or {})
    return out


def pairs(t, ids):
    return {u: (t.assign.get(u) or (None,))[0] for u in ids}


LINE = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1"}
OWN5 = ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6")   # a, b, c, d, e (left to right)


def owner_scene(tick=10, extra=(), move=None):
    """Owner example: phalanx line a..e against 1..5. d (A1.5) is 20 m from 4 (E1.4); then e-5 30 m, b-2 40 m,
    a-1 50 m, c-3 60 m."""
    move = move or {}
    us = [unit("A1.1", GEN, 0, -80, 100)]
    for k, uid in enumerate(OWN5):
        us.append(unit(uid, SWORD, -160 + 80 * k, 0))
    for eid, x, z in (("E1.1", -160, 50), ("E1.2", -80, 40), ("E1.3", 0, 60), ("E1.4", 80, 20), ("E1.5", 160, 30)):
        x, z = move.get(eid, (x, z))
        us.append(unit(eid, SWORD, x, z))
    for e in extra:
        us.append(e)
    return scene(tick, us)


print("--- 1. the owner's example through Tactician.step: d within 25 m of 4, the others by distance")
logs = []
st = owner_scene()
t = tactician(logs, LINE, st)
t.step(st)
got = pairs(t, OWN5)
check("1a: d-4, e-5, b-2, a-1, c-3 (A1.5-E1.4, A1.6-E1.5, A1.3-E1.2, A1.2-E1.1, A1.4-E1.3)",
      got == {"A1.5": "E1.4", "A1.6": "E1.5", "A1.3": "E1.2", "A1.2": "E1.1", "A1.4": "E1.3"}, got)
want = "PR1: contact A1.5 - E1.4 (20 m), assigned by distance: A1.6 - E1.5 (30 m), A1.3 - E1.2 (40 m), A1.2 - E1.1 " \
       "(50 m), A1.4 - E1.3 (60 m)"
check("1b: logged once, nearest pair first: '%s'" % want, logs.count(want) == 1, [l for l in logs if "PR1" in l])
check("1c: the line order is fixed and logged once: 'PR1: line order fixed at 100 m: A1.2, A1.3, A1.4, A1.5, A1.6'",
      logs.count("PR1: line order fixed at 100 m: A1.2, A1.3, A1.4, A1.5, A1.6") == 1 and PRF.owns(t),
      [l for l in logs if "PR1" in l])
o = gof(t.last_groups)
check("1d: each unit attacks its pair (Pair groups, the rest of the tactician reads tac.assign as today)",
      all(o.get(u, {}).get("task") == "attack" and o[u].get("target") == got[u] for u in OWN5),
      {u: (o.get(u, {}).get("name"), o.get(u, {}).get("target")) for u in OWN5})

print("--- 2. rechecked every tick: hysteresis 15 m, melee keeps its enemy")
st = owner_scene(11, extra=[unit("E1.7", SWORD, -80, 60)], move={"E1.2": (-80, 70)})
t.step(st)
check("2a: another enemy only 10 m nearer than its pair (E1.7 at 60 m, E1.2 at 70 m): b keeps E1.2",
      pairs(t, ["A1.3"]) == {"A1.3": "E1.2"}, pairs(t, OWN5))
st = owner_scene(12, extra=[unit("E1.7", SWORD, -80, 45)], move={"E1.2": (-80, 70)})
t.step(st)
check("2b: one 25 m nearer (E1.7 at 45 m): b switches, logged 'PR1: A1.3 - E1.7 (45 m) by distance, was E1.2 (70 m)'",
      pairs(t, ["A1.3"]) == {"A1.3": "E1.7"} and "PR1: A1.3 - E1.7 (45 m) by distance, was E1.2 (70 m)" in logs,
      (pairs(t, OWN5), [l for l in logs if "PR1" in l]))
st = owner_scene(13, extra=[unit("E1.7", SWORD, -80, 45), unit("E1.9", SWORD, 80, -12)], move={"E1.2": (-80, 70)})
t.step(st)
check("2c: d in melee keeps its enemy E1.4 (20 m) although E1.9 touches it nearer (12 m behind it)",
      pairs(t, ["A1.5"]) == {"A1.5": "E1.4"}, pairs(t, OWN5))

print("--- 3. from 100 m until contact: order fixed, straight ahead, no crossing")
LINE3 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1"}


def front_scene(tick, own=None):
    own = own or {"A1.2": (-80, 0), "A1.3": (0, 0), "A1.4": (80, 0)}
    us = [unit("A1.1", GEN, 0, -80, 100)] + [unit(u, SWORD, x, z) for u, (x, z) in own.items()]
    us += [unit("E1.1", SWORD, 80, 90), unit("E1.2", SWORD, -80, 90), unit("E1.3", SWORD, 0, 90)]
    return scene(tick, us)


logs = []
st = front_scene(20)
t = tactician(logs, LINE3, st)
t.assign = {"A1.2": ("E1.1", 0), "A1.4": ("E1.3", 0)}   # old matchup pairs (from before 100 m), A1.2's across the line
t.step(st)
o = gof(t.last_groups)
sl = slots_of(t.last_groups, st)
check("3a: 90 m from his foot, no contact: all three advance straight ahead in one 'Line 1' move (no attack)",
      all(o.get(u, {}).get("name") == "Line 1" and o[u].get("task") == "move" for u in ("A1.2", "A1.3", "A1.4")),
      {u: o.get(u, {}).get("name") for u in ("A1.2", "A1.3", "A1.4")})
check("3b: each slot lies straight ahead of the unit (lateral within 6 m), at his foot's depth (90 m)",
      all(u in sl and abs(sl[u][0] - st["by_id"][u]["x"]) <= 6.0 and abs(sl[u][1] - 90.0) <= 5.0
          for u in ("A1.2", "A1.3", "A1.4")), sl)
check("3c: pairs frozen: A1.4 keeps E1.3 (not straight ahead) but walks straight ahead; A1.3 without a pair gets the "
      "enemy straight ahead (E1.3); A1.2's pair across the line would cross: released for E1.2 straight ahead",
      pairs(t, ["A1.2", "A1.3", "A1.4"]) == {"A1.2": "E1.2", "A1.3": "E1.3", "A1.4": "E1.3"}
      and abs(sl.get("A1.4", (0, 0))[0] - 80.0) <= 6.0, (pairs(t, ["A1.2", "A1.3", "A1.4"]), sl.get("A1.4")))
st = front_scene(21, own={"A1.2": (10, 5), "A1.3": (-10, 5), "A1.4": (80, 5)})
t.step(st)
sl = slots_of(t.last_groups, st)
check("3d: no re-order after 100 m: A1.2 and A1.3 swapped places, each keeps its fixed place (A1.2 at -80, A1.3 at 0) "
      "and the fixed order A1.2, A1.3, A1.4", "A1.2" in sl and "A1.3" in sl and abs(sl["A1.2"][0] + 80.0) <= 0.01
      and abs(sl["A1.3"][0]) <= 0.01 and PRF.frozen_order(t) == ["A1.2", "A1.3", "A1.4"], (sl, PRF.frozen_order(t)))

print("--- 4. before 100 m the old pairing decides; the fixing comes at 100 m, the release at 150 m")
logs = []
st = front_scene(30)
for e in st["units"]:
    if e["side"] == "E":
        e["z"] = 140.0
t = tactician(logs, LINE3, st)
units = [st["by_id"][u] for u in ("A1.2", "A1.3", "A1.4")]
a_on = t.update_assign(st, units, t.foes(st))
PRF.PR1_ON = False
t2 = tactician([], LINE3, st)
a_off = t2.update_assign(st, units, t2.foes(st))
PRF.PR1_ON = True
check("4a: 140 m from his foot: PR1 does not own the pairing, the old pairing (matchup, re-order) gives the same "
      "pairs as with the switch off", not PRF.owns(t) and a_on == a_off and not any("PR1" in l for l in logs),
      (a_on, a_off, logs))
t3 = tactician(logs, LINE3, st, phase="hold")
gs = [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, 0], "shape": "line",
       "face": [0, 300], "order": ["A1.4", "A1.2", "A1.3"]}]
PRF.late(t3, st, gs, t3.foes(st))
before_fix = list(gs[0]["order"])
st4 = front_scene(31)
PRF.late(t3, st4, gs, t3.foes(st4))
check("4b: before 100 m the start plan order may re-arrange the line (kept as given); at 90 m the order is fixed "
      "from the slots and the 'Line 1' group gets it", before_fix == ["A1.4", "A1.2", "A1.3"] and PRF.owns(t3)
      and gs[0]["order"] == PRF.frozen_order(t3), (before_fix, gs[0].get("order"), PRF.frozen_order(t3)))
st5 = front_scene(40)
for e in st5["units"]:
    if e["side"] == "E":
        e["z"] = 170.0
PRF.late(t3, st5, gs, t3.foes(st5))
check("4c: his foot goes back beyond 150 m: the order is free again, logged once",
      not PRF.owns(t3) and sum(1 for l in logs if l.startswith("PR1: line order free again")) == 1,
      [l for l in logs if "PR1" in l])

print("--- 5. only line 1 foot; switch off; errors")
logs = []
st = owner_scene(10, extra=[unit("A1.7", BOW, 240, 0), unit("A1.8", CAV, -240, 0)])
t = tactician(logs, dict(LINE, **{"A1.7": "line1", "A1.8": "line1"}), st)
t.step(st)
fixed = next((l for l in logs if l.startswith("PR1: line order fixed")), "")
check("5a: missile foot and cavalry in line 1 are not in PR1's line (order of the five foot units only)",
      fixed == "PR1: line order fixed at 100 m: A1.2, A1.3, A1.4, A1.5, A1.6", fixed)
PRF.PR1_ON = False
logs = []
st = front_scene(20)
t = tactician(logs, LINE3, st)
t.step(st)
o = gof(t.last_groups)
check("5b: switch off: the old pairing as before (Pair attack groups at 90 m, no PR1 line)",
      all(o.get(u, {}).get("name") == "Pair %s" % u and o[u].get("task") == "attack" for u in ("A1.2", "A1.3", "A1.4"))
      and not any("PR1" in l for l in logs), {u: o.get(u, {}).get("name") for u in ("A1.2", "A1.3", "A1.4")})
PRF.PR1_ON = True
logs = []
t = tactician(logs, LINE3, st)
bad = scene(50, [unit("A1.2", SWORD, 0, 0), unit("E1.1", SWORD, 0, 20)])
bad["units"][0]["x"] = None
try:
    r = PRF.assign(t, bad, bad["units"][:1], bad["units"][1:])
    PRF.late(t, bad, [{"name": None, "units": ["A1.2", "A1.9"]}], bad["units"][1:])
    ok = r is None
except Exception as e:  # noqa
    ok = False
check("5c: broken input never raises (logged as PR1 error, the old pairing decides); switch on by default",
      ok and any(l.startswith("PR1 error") for l in logs) and PRF.PR1_ON is True, logs)

print("--- 6. fix 22.11.: no crossing pairs in contact (owner: paths never cross after 100 m)")
LINE6 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
logs = []
us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.2", SWORD, -50, 0), unit("A1.3", SWORD, 50, 0),
      unit("E1.1", SWORD, 40, 22), unit("E1.2", SWORD, 100, 60)]
st = scene(60, us)
t = tactician(logs, LINE6, st)
t.step(st)
check("6a: a greedy pick that would cross is skipped: A1.3 fights E1.1 (melee, 24 m); A1.2's only candidate E1.2 "
      "(161 m, far right of E1.1) would cross it, so A1.2 gets no pair",
      pairs(t, ["A1.2", "A1.3"]) == {"A1.2": None, "A1.3": "E1.1"}
      and PRF._crosses(t, st["by_id"], "A1.2", "E1.2", "A1.3", "E1.1"), pairs(t, ["A1.2", "A1.3"]))
logs = []
us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.2", SWORD, -50, 0), unit("A1.3", SWORD, 50, 0),
      unit("E1.1", SWORD, -50, 24), unit("E1.2", SWORD, 60, 80)]
st = scene(70, us)
t = tactician(logs, LINE6, st)
t.step(st)
first = pairs(t, ["A1.2", "A1.3"])
us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.2", SWORD, -50, 0), unit("A1.3", SWORD, 50, 0),
      unit("E1.1", SWORD, -50, 24), unit("E1.2", SWORD, -90, 80), unit("E1.3", SWORD, 60, 170)]
st = scene(71, us)
t.step(st)
check("6b: kept pair A1.3 - E1.2 starts to cross (E1.2 ran to the far left, 161 m, kept by the 15 m hysteresis "
      "against E1.3 at 170 m): released for E1.3; A1.2 in melee keeps E1.1",
      first == {"A1.2": "E1.1", "A1.3": "E1.2"} and pairs(t, ["A1.2", "A1.3"]) == {"A1.2": "E1.1", "A1.3": "E1.3"},
      (first, pairs(t, ["A1.2", "A1.3"])))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
