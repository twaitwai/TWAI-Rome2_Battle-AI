"""test_twai_gs1.py - GS1: the general's strike never runs through own units (twai_strikelane.py, hooks in
twai_support.Support.general, twai_genstrike and twai_flankround.order). Synthetic situations (positions in metres,
bearing 0 = facing +z, types from twai_units.json). Scene of battle 2 (session 20261122_231325): the enemy E1.2 in
melee with A1.2 at its front, A1.8 on its left flank, A1.10 behind it in the rear lane.
Start: python twai_dev\\tests\\test_twai_gs1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_exec as X
import twai_flankround as FR
import twai_genplus as GNP
import twai_genstrike as GS
import twai_strikelane as SL
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False          # the stub below stands in for tac.h1 (as test_twai_h5)
GNP.GN1_ON = False       # GN1 attacks the enemy general first; the strike alone is tested here
fails = []
N = [0]

TYPES = {"A1.1": ("Rom_General", "cav"), "E1.2": ("3c_Ala_Alani_Axemen", "inf"), "E1.5": ("Gre_Bronze_Shield_Pike", "inf")}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, bearing=None, men=100, width=30.0):
    typ, kind = TYPES.get(uid, ("Rom_Hastati_Early_Allied", "inf"))
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores):
        self.scores = scores

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs, tick=100):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.8": "line1", "A1.10": "line2", "A1.6": "line2",
               "A1.7": "line1", "A1.4": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1({"E1.2": 60})
    t.tick = tick
    return t


E12 = unit("E1.2", 0, 20)                                    # faces -z (towards us); left flank +x, rear +z
A12, A18, A110 = unit("A1.2", 0, 0), unit("A1.8", 24, 22), unit("A1.10", 0, 50)
GEN = unit("A1.1", 60, -20)
GRP = {"name": "General SU1 rear strike", "units": ["A1.1"], "task": "attack", "target": "E1.2",
       "attack_from": "rear", "run": True, "on_target_lost": "halt", "cycle": False}


def shape(t, own, tick=100, g=None):
    t.tick = tick
    return SL.shape(t, scene(tick, own + [E12]), g or own[0], E12, own, dict(GRP))


print("--- 1. sides: the shortest free one, never through own units")
L = []
t = tactician(L)
own = [GEN, A12, A18]
r = shape(t, own)
check("left flank taken by A1.8: rear (log 'GS1: A1.1 strikes E1.2 from the rear (left blocked by A1.8)')",
      "GS1: A1.1 strikes E1.2 from the rear (left blocked by A1.8)" in L, L)
check("approach: a move group under the caller's name to the rear run-up point (0, 70)",
      r is not None and r["task"] == "move" and r["name"] == GRP["name"]
      and math.hypot(r["to"][0], r["to"][1] - 70.0) < 1.0, r)
L = []
t = tactician(L)
own = [GEN, A12, A18, A110]
r = shape(t, own)
check("rear lane over A1.10, left over A1.8: from the right (log names both)",
      "GS1: A1.1 strikes E1.2 from the right (rear blocked by A1.10, left blocked by A1.8)" in L, L)
check("the right side lies across the target: the move goes round the circle (55 m from its centre)",
      r is not None and r["task"] == "move" and abs(math.hypot(r["to"][0], r["to"][1] - 20.0) - 55.0) < 1.0, r)
L = []
t = tactician(L)
own = [GEN, A12, A18, A110, unit("A1.6", -45, 35)]
check("right lane over A1.6 as well: no free side, ok() False", not SL.ok(t, GEN, E12, own), L)
check("shape() None and log 'GS1: A1.1 no strike on E1.2: no free side (...)'",
      shape(t, own) is None and any(l.startswith("GS1: A1.1 no strike on E1.2: no free side (rear blocked by A1.10")
                                    for l in L), L)
L = []
t = tactician(L)
own = [GEN, A12, A18, unit("A1.7", -24, 22)]
check("surrounded (A1.2, A1.7, A1.8 on it): no strike, log 'surrounded'", not SL.ok(t, GEN, E12, own) and any(
    l == "GS1: A1.1 no strike on E1.2: surrounded (A1.2, A1.7, A1.8 on it)" for l in L), L)

print("--- 2. the strike: straight in from the run-up point, abort and hold 30 m off")
L = []
t = tactician(L)
g = unit("A1.1", 0, 72)
own = [g, A12, A18]
r = shape(t, own, 100, g)
check("at the rear run-up point: straight attack on E1.2, no attack_from, cycle False",
      r is not None and r["task"] == "attack" and r["target"] == "E1.2" and "attack_from" not in r
      and r["cycle"] is False, r)
own = [g, A12, A18, unit("A1.4", 3, 52)]
r = shape(t, own, 101, g)
check("A1.4 steps into his lane 20 m ahead: he holds 30 m off it (move to about (-1.5, 81.7))",
      r is not None and r["task"] == "move" and math.hypot(r["to"][0] + 1.5, r["to"][1] - 81.7) < 1.0, r)
check("log 'GS1: A1.1 holds 30 m off A1.4: A1.4 in the lane to E1.2'",
      "GS1: A1.1 holds 30 m off A1.4: A1.4 in the lane to E1.2" in L, L)
r = shape(t, own, 104, g)
check("the hold lasts 5 s (tick +3 still the hold point)", r is not None and r["task"] == "move"
      and math.hypot(r["to"][0] + 1.5, r["to"][1] - 81.7) < 1.0, r)
r = shape(t, own, 106, g)
check("after the hold: sides judged again, rear (A1.4) and left (A1.8) blocked: from the right",
      any(l.startswith("GS1: A1.1 strikes E1.2 from the right (rear blocked by A1.4") for l in L), L)
gin = unit("A1.1", 0, 36)
r = shape(tactician(L), [gin, A12, A18, A110], 100, gin)
check("in contact with the target: the group stays as it is (GS1 never pulls him out)", r == GRP, r)

print("--- 3. hooks: SU1 general strike, H5 rear strike, FR1 last leg")
L = []
t = tactician(L)
own = [GEN, A12, A18]
st = scene(100, own + [E12])
t.observe(st)
s = t.__dict__.setdefault("su1", SU.Support())
s.gen = {"foe": "E1.2", "for": "A1.2", "t0": 100, "d0": 72.0}
r = s.general(t, st, GEN, t.foes(st))
check("SU1: the running strike rides to the rear run-up point (move, 'General SU1 rear strike')",
      r is not None and r["task"] == "move" and r["name"] == "General SU1 rear strike", r)
own = [GEN, A12, A18, unit("A1.7", -24, 22)]
st = scene(101, own + [E12])
t.observe(st)
r = s.general(t, st, GEN, t.foes(st))
check("SU1: the target gets surrounded: no group, the strike ends (job cleared)", r is None and s.gen is None, (r, s.gen))
SL.GS1_ON = False
t2 = tactician([])
st = scene(100, [GEN, A12, A18] + [E12])
t2.observe(st)
s2 = t2.__dict__.setdefault("su1", SU.Support())
s2.gen = {"foe": "E1.2", "for": "A1.2", "t0": 100, "d0": 72.0}
r = s2.general(t2, st, GEN, t2.foes(st))
check("SU1 switch off: the old group (attack, attack_from rear)", r == GRP, r)
SL.GS1_ON = True

L = []
t = tactician(L)
hg = unit("A1.1", 60, -40)
st = scene(100, [hg, A12, A18, E12])
t.observe(st)
tgt = GS.target(t, st, hg, t.foes(st), t.own(st))
grp = {"name": "General strike", "units": ["A1.1"], "task": "attack", "target": "E1.2", "run": True,
       "on_target_lost": "halt"}
GS.group(t, grp)
check("H5: the rear strike starts and its group rides to a free side (move, name 'General rear strike')",
      tgt is not GS.PASS and tgt is not None and grp["task"] == "move" and grp["name"] == "General rear strike", (tgt, grp))
t = tactician([])
st = scene(100, [hg, A12, A18, unit("A1.7", -24, 22), E12])
t.observe(st)
check("H5: a surrounded target is no strike candidate (PASS)",
      GS.target(t, st, hg, t.foes(st), t.own(st)) is GS.PASS, "")

pk = unit("E1.5", 0, 0, bearing=0.0, width=60.0)
gu = unit("A1.1", 20, -50)
blk = unit("A1.8", 12, -30)
fst = {"tick": 50, "units": [pk, gu, blk], "by_id": {u["id"]: u for u in (pk, gu, blk)}, "buildings": {},
       "pa1_field": True, "phase": "battle", "fr1_blocks": {"E1.5": "pike"}}


def fr_order():
    m = {"group": {"name": "General strike", "units": ["A1.1"], "task": "attack", "target": "E1.5",
                   "attack_from": "rear", "run": True}, "target": "E1.5", "phase": None, "since": 50}
    return FR.order(X.Executor(), gu, m, pk, [pk], fst, "run")


o = fr_order()
check("FR1 last leg: A1.8 22 m ahead in the general's lane to the pikes' rear: he holds 30 m off it (move)",
      isinstance(o, tuple) and o[0] == "move" and abs(math.hypot(o[1] - 12, o[2] + 30) - 30.0) < 1.0, o)
check("... FR1 log line 'GS1: A1.1 holds 30 m off A1.8 ... (FR1 last leg)'",
      any(l.startswith("GS1: A1.1 holds 30 m off A1.8") for l in FR.flush(None)), "")
SL.GS1_ON = False
o = fr_order()
SL.GS1_ON = True
check("FR1 switch off: the last leg goes as before ('go')", o == "go", o)

print("\nGS1: %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
