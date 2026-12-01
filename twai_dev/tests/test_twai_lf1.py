"""test_twai_lf1.py - LF1 (owner 23.11.): the phalanx units are line 1 (twai_linefront.py): before the block attack or
contact no other line 1 unit stands more than 5 m in front of the block; it is sent back to a slot flush with the
block. Plus the SP3b wing guard changes of the package (twai_wingguard.py): post 15 m behind the line end, a change of
ends only after 15 s and when the other threat is 60 m nearer, the way between the ends behind the block.
Game test G-FX23 (20261122_231325): axemen A1.7 17 to 28 m (battle 1) and 30 to 45 m (battle 2) ahead of the block,
the guard A1.8 flipped ends 13 and 11 times on the hovering E1.1 and walked round in front of the block.
Synthetic scenes in metres, the line faces +z, types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_lf1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_genrescue2 as R5
import twai_linefront as LF
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_tactics as T
import twai_wingguard as WG

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
LF1_DEFAULT = LF.LF1_ON
LF.LF1_ON = True
PIKE, HOP, AXE, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Axewarriors", "Rom_General"
BOW, CAV, SPEAR, LCAV = "3c_Aux_Archers", "Gal_Medium_Cav", "Rom_Principes_Early_Allied", "Gre_Light_Cav"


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
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, roles, st, phase="engage", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line1", "A1.9": "line1"}
BLOCK = {"members": {"A1.3", "A1.2", "A1.6"}, "phal": {"A1.3", "A1.2", "A1.6"}}


def battle(tick, a7=(84.0, 20.0), typ7=AXE, enemy=((0.0, 220.0),), extra=()):
    """Battle 1, t=183: block A1.3 (hoplites), A1.2 (pike), A1.6 (hoplites) at z 0, the axemen A1.7 right of it and
    ahead (Claude put them into line 1)."""
    us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.3", HOP, -42, 0), unit("A1.2", PIKE, 0, 0),
          unit("A1.6", HOP, 42, 0), unit("A1.7", typ7, *a7)]
    us += [unit("E1.%d" % (k + 2), SPEAR, x, z) for k, (x, z) in enumerate(enemy)] + list(extra)
    return scene(tick, us)


def groups(slot7=(85.0, 40.0), g7=None):
    return [{"name": PKW.WALL, "units": ["A1.3", "A1.2", "A1.6"], "task": "move", "shape": "line", "gap": 2.0,
             "to": [0.0, 40.0], "face": [0.0, 340.0], "run": False},
            g7 or {"name": "Line 1 right", "units": ["A1.7"], "task": "move", "shape": "free", "to": list(slot7),
                   "positions": [{"unit": "A1.7", "x": slot7[0], "z": slot7[1]}], "face": [85.0, 2000.0],
                   "run": False}]


def lf(t, st, gs, mem=None):
    LF.apply(t, st, gs, t.foes(st), mem if mem is not None else BLOCK)
    return gs


print("--- 1. battle 1: the axemen 20 m ahead of the block are sent back flush with it")
logs = []
st = battle(10)
t = tactician(logs, ROLES, st)
gs = lf(t, st, groups())
g = gof(gs).get("A1.7", {})
pos = (g.get("positions") or [{}])[0]
check("1a: switch on by default; A1.7 20 m ahead: a move 'Line 1 LF1 back A1.7' (not a halt)",
      LF1_DEFAULT is True and g.get("name") == "Line 1 LF1 back A1.7" and g.get("task") == "move", g)
check("1b: its slot is flush with the block: its own side slot lateral (x 85) at the block front depth (z 0)",
      abs(pos.get("x", 0) - 85.0) < 0.5 and abs(pos.get("z", 99) - 0.0) < 0.5, pos)
check("1c: logged once 'LF1: A1.7 back level with the phalanx block (20 m ahead of the block front)'",
      logs.count("LF1: A1.7 back level with the phalanx block (20 m ahead of the block front)") == 1, logs)
st = battle(11, a7=(84.0, 3.0))
gs = lf(t, st, groups())
check("1d: hysteresis: 3 m ahead after the pull it keeps walking back (until flush)",
      gof(gs)["A1.7"]["name"] == "Line 1 LF1 back A1.7", gof(gs)["A1.7"]["name"])
st = battle(12, a7=(84.0, -1.0))
gs = lf(t, st, groups(slot7=(85.0, -1.0)))   # LF1b: released by its slot, here flush with the block too
check("1e: flush (1 m behind the block front): back in its group, logged 'LF1: A1.7 level with the phalanx block "
      "again'", gof(gs)["A1.7"]["name"] == "Line 1 right"
      and "LF1: A1.7 level with the phalanx block again" in logs, (gof(gs)["A1.7"]["name"], logs))
logs = []
st = battle(10, a7=(84.0, 4.0))
t = tactician(logs, ROLES, st)
gs = lf(t, st, groups())
check("1f: only 4 m ahead (not more than LF1_AHEAD_M 5): untouched", gof(gs)["A1.7"]["name"] == "Line 1 right"
      and not logs, (gof(gs)["A1.7"]["name"], logs))

print("--- 2. battle 2 (t=355 to 608): a unit in front of the block goes to its side, flush")
logs = []
st = battle(10, a7=(30.0, 40.0))
t = tactician(logs, ROLES, st)
pair = {"name": "Pair A1.7", "units": ["A1.7"], "task": "attack", "target": "E1.2", "run": False}
gs = lf(t, st, groups(g7=pair))
p = (gof(gs)["A1.7"].get("positions") or [{}])[0]
check("2a: A1.7 40 m ahead in front of A1.6 (no move slot): back to the right edge of the block (x 84 = 62 + 2 + 20), "
      "z 0", gof(gs)["A1.7"]["name"] == "Line 1 LF1 back A1.7" and abs(p.get("x", 0) - 84.0) < 0.5
      and abs(p.get("z", 99)) < 0.5, p)
logs = []
t = tactician(logs, ROLES, st)
t._pr1 = {"tick": 10, "upd": 10, "frozen": True, "order": ["A1.7", "A1.3", "A1.2", "A1.6"], "contact": False,
          "pairs": {}, "place": {}, "said": {}, "inside": False}
gs = lf(t, st, groups(g7=dict(pair)))
p = (gof(gs)["A1.7"].get("positions") or [{}])[0]
check("2b: with PR1's fixed order A1.7 left of the block: it goes to the left edge (x -84), never across it",
      abs(p.get("x", 0) + 84.0) < 0.5, p)

print("--- 3. contact or the block attack: LF1 stands aside")
logs = []
st = battle(10, enemy=((0.0, 12.0),))
t = tactician(logs, ROLES, st)
gs = lf(t, st, groups())
check("3a: the pike A1.2 in melee (enemy 12 m in front): A1.7 keeps its group", gof(gs)["A1.7"]["name"] == "Line 1 right",
      gof(gs)["A1.7"]["name"])
logs = []
st = battle(10)
t = tactician(logs, ROLES, st)
t._pr1 = {"tick": 10, "upd": 10, "frozen": True, "order": ["A1.3", "A1.2", "A1.6", "A1.7"], "contact": True,
          "pairs": {"A1.7": "E1.2"}, "place": {}, "said": {}, "inside": False}
gs = lf(t, st, groups())
check("3b: PR1's contact latch (the fight started): no pull back", gof(gs)["A1.7"]["name"] == "Line 1 right",
      gof(gs)["A1.7"]["name"])
logs = []
t = tactician(logs, ROLES, st)
gs = lf(t, st, groups(), {"members": set(), "phal": set()})
check("3c: no phalanx block: nothing changes", gof(gs)["A1.7"]["name"] == "Line 1 right", gof(gs)["A1.7"]["name"])

print("--- 4. who is left alone")
logs = []
st = battle(10)
t = tactician(logs, ROLES, st)
cl = {"name": "Claude: A1.7 attack E1.2", "units": ["A1.7"], "task": "attack", "target": "E1.2", "run": True}
gs = lf(t, st, groups(g7=cl))
check("4a: a Claude directive on A1.7 is not touched", gof(gs)["A1.7"]["name"] == cl["name"], gof(gs)["A1.7"]["name"])
for k, (typ, what) in enumerate(((BOW, "missile foot"), (CAV, "cavalry"))):
    logs = []
    st = battle(10, typ7=typ)
    t = tactician(logs, ROLES, st)
    gs = lf(t, st, groups())
    check("4%s: %s in line 1 20 m ahead: not touched" % ("bc"[k], what), gof(gs)["A1.7"]["name"] == "Line 1 right",
          gof(gs)["A1.7"]["name"])

print("--- 5. through the pike wall late pass (PKW1 march)")
logs = []
st = battle(10)
t = tactician(logs, ROLES, st, phase="advance")
L = [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.6", "A1.7"], "task": "move", "to": [0, 40], "shape": "line",
      "face": [0, 340], "run": False}]
PRF.PR1_ON = False
try:
    PKW.apply(t, st, L, t.foes(st))
finally:
    PRF.PR1_ON = True
o = gof(L)
check("5a: the hook at the end of twai_pikewall._apply: the block in its wall group, A1.7 sent back flush",
      o.get("A1.2", {}).get("name") == PKW.WALL and o.get("A1.7", {}).get("name") == "Line 1 LF1 back A1.7",
      {u: o.get(u, {}).get("name") for u in o})
LF.LF1_ON = False
logs = []
st = battle(10)
t = tactician(logs, ROLES, st)
g0 = groups()
g1 = lf(t, st, copy.deepcopy(g0))
check("5b: switch off: the groups are exactly as before, no log", g1 == g0 and not logs, (g1, logs))
LF.LF1_ON = True
try:
    bad = scene(10, [{"id": "A1.7", "side": "A", "type": AXE, "kind": "inf", "x": None, "z": None, "men": 10}])
    LF.apply(tactician([], ROLES, st), bad, [{"name": "Line 1", "units": ["A1.7"]}], [], {"members": {"A1.7"}})
    ok = True
except Exception as e:  # noqa
    ok = e
check("5c: broken input never raises; LF1_AHEAD_M 5 (owner value)", ok is True and LF.LF1_AHEAD_M == 5.0, ok)

print("--- 6. SP3b wing guard: 15 m post, end change only after 15 s and 60 m, the way behind the block")
T.H1_ON = False
SW = (R5.SP3_ON, R5.SP3_WING_ON, WG.SP3B_ON, PKW.PKW1_ON)
R5.SP3_ON = R5.SP3_WING_ON = WG.SP3B_ON = True
PKW.PKW1_ON = False
TY = {"A1.1": (GEN, 0), "A1.2": (AXE, 0), "A1.7": (AXE, 0), "A1.3": (SPEAR, 0), "A1.8": (SPEAR, 0), "E1.6": (LCAV, 0),
      "E1.4": ("Syr_Greek_Levies", 0)}
RW = {"A1.2": "line1", "A1.7": "line1", "A1.8": "line2", "A1.1": "general"}   # one guard only (A1.8, as in G-FX23)
BASE = {"A1.1": (20, -250), "A1.2": (-60, -40), "A1.7": (60, -40), "A1.8": (60, -55),
        "E1.4": (20, 300)}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def wscene(tick, pos):
    return scene(tick, [unit(k, TY[k][0], *v) for k, v in pos.items()])


def wtac(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan, t.roles, t.phase, t.phase_since = {"intent": "x", "posture": "attack"}, dict(RW), "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def wg(t, tick, extra):
    st = wscene(tick, dict(BASE, **extra))
    t.observe(st)
    gl = []
    R5.wing_guards(t, st, gl, t.foes(st), set())
    return next((g for g in gl if "A1.8" in (g.get("units") or [])), None)


try:
    lo = []
    t = wtac(lo)
    g = wg(t, 0, {"E1.6": (150, 50)})
    check("6a: the post is 15 m behind the end unit A1.7 (60, -55), outer edge flush with the line end",
          g is not None and math.hypot(g["to"][0] - 60.0, g["to"][1] + 55.0) < 1.0 and WG.SP3B_BACK_M == 15.0, g)
    g = wg(t, 5, {"E1.6": (-150, 50)})
    check("6b: 5 s later the rider is on the left (114 m from the left end): A1.8 keeps the right end (15 s rule), "
          "logged 'SP3b: A1.8 keeps the right end ...'", g is not None and g["to"][0] > 0
          and any(x.startswith("SP3b: A1.8 keeps the right end") for x in lo), (g, [x for x in lo if "SP3b" in x]))
    g = wg(t, 20, {"E1.6": (-10, 100)})
    check("6c: 20 s: the rider hovers in front of the centre (156 m from the left end, 166 m from the right): not 60 m "
          "nearer, A1.8 stays right", g is not None and g["to"][0] > 0, g)
    g = wg(t, 21, {"E1.6": (-150, 50)})
    check("6d: 21 s, the rider 114 m from the left end and 247 m from the right: A1.8 changes to the left end",
          g is not None and g["to"][0] < 0 and any(x.startswith("SP3b: A1.8 guards the left end") for x in lo),
          (g, [x for x in lo if "SP3b" in x]))
    wp = (g or {}).get("waypoints") or [[0, 0]]
    check("6e: its way goes over a waypoint 30 m behind the line centre (0, -70), behind the line (z -40), never in "
          "front", len(wp) == 1 and abs(wp[0][0]) < 1.0 and abs(wp[0][1] + 70.0) < 1.0, wp)
    g = wg(t, 22, {"E1.6": (-150, 50), "A1.8": (-5, -72)})
    check("6f: at the waypoint (within 25 m): straight on to the left post, no waypoint any more",
          g is not None and not g.get("waypoints") and g["to"][0] < 0, g)
    LF.LF1_ON = False
    lo = []
    t = wtac(lo)
    BASE["A1.8"] = (60, -50)
    g0 = wg(t, 0, {"E1.6": (150, 50)})
    g = wg(t, 5, {"E1.6": (-150, 50)})
    check("6g: LF1 off: the old guard (10 m post, changes ends at once, no waypoint)",
          g0 is not None and abs(g0["to"][1] + 50.0) < 1.0 and g is not None and g["to"][0] < 0
          and not g.get("waypoints"), (g0, g))
finally:
    LF.LF1_ON = True
    R5.SP3_ON, R5.SP3_WING_ON, WG.SP3B_ON, PKW.PKW1_ON = SW

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
