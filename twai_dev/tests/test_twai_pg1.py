"""test_twai_pg1.py - PG1 (owner 23.11.): from the 100 m fixing on line 1 is paired nearest first in each unit's
frontal lane, the phalanx unit nearest to an enemy foot unit first, every enemy already fought by an own unit is
reserved, and no pair crosses on the fixed slot laterals (twai_pairgreedy.py, hooks in twai_pairfront._frozen and
_contact, _crosses fixed). Game test G-FX23 battle 2 GL978: "contact A1.7 - E1.2, assigned A1.2 - E1.2 (82 m),
A1.6 - E1.4": A1.7's enemy not reserved, A1.2 and A1.6 crossed 7 m apart, A1.3 got nothing (E1.4 at 99 m > 90).
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_pg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_pairfront as PRF
import twai_pairgreedy as PG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PG1_DEFAULT = PG.PG1_ON
PG.PG1_ON = True
PIKE, HOP, AXE, SPEAR, GEN, CAV = ("Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Axewarriors",
                                   "Rom_Principes_Early_Allied", "Rom_General", "Gal_Medium_Cav")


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


def tactician(logs, roles, st, order, place):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "attack"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    t._pr1 = {"tick": st["tick"] - 1, "upd": None, "frozen": True, "order": list(order), "contact": False,
              "first": None, "logged": False, "pairs": {}, "said": {}, "inside": False,
              "place": {x: (float(v), 0.0) for x, v in place.items()}}
    return t


def assign(t, st, ids):
    return PRF.assign(t, st, [st["by_id"][x] for x in ids], t.foes(st)) or {}


print("--- 1. battle 2 GL978: A1.7 (held by a Claude hold) fights E1.2; A1.3 gets E1.4 at 99 m")
R2 = {"A1.1": "general", "A1.3": "line1", "A1.2": "line1", "A1.6": "line1", "A1.7": "line1"}
O2 = ["A1.3", "A1.2", "A1.6", "A1.7"]
P2 = {"A1.3": -84, "A1.2": -42, "A1.6": 0, "A1.7": 42}


def b2(tick=10):
    return scene(tick, [unit("A1.1", GEN, 0, -150, 100), unit("A1.3", HOP, -84, 0), unit("A1.2", PIKE, -42, 0),
                        unit("A1.6", HOP, 0, 0), unit("A1.7", AXE, 42, 20), unit("E1.2", SPEAR, 42, 42),
                        unit("E1.4", SPEAR, -84, 99), unit("E1.3", SPEAR, -35, 80), unit("E1.5", SPEAR, 10, 140)])


logs = []
st = b2()
t = tactician(logs, R2, st, O2, P2)
got = assign(t, st, ["A1.3", "A1.2", "A1.6"])
check("1a: switch on by default; nobody of the line takes E1.2 (in melee with A1.7, which another job holds)",
      PG1_DEFAULT is True and "E1.2" not in got.values(), got)
check("1b: the hoplites A1.3 get E1.4 straight ahead at 99 m (PR1_BLOCK_M 90 is not the limit, PG1_PAIR_M 150)",
      got.get("A1.3") == "E1.4", got)
check("1c: all pairs: A1.3 - E1.4, A1.2 - E1.3, A1.6 - E1.5 (each in its lane, no crossing)",
      got == {"A1.3": "E1.4", "A1.2": "E1.3", "A1.6": "E1.5"}, got)
want = "PR1: contact A1.7 - E1.2 (22 m), assigned by distance: A1.2 - E1.3 (80 m), A1.3 - E1.4 (99 m), A1.6 - E1.5 " \
       "(140 m)"
check("1d: logged once, the phalanx unit nearest first: '%s'" % want, logs.count(want) == 1,
      [x for x in logs if "PR1" in x])
PG.PG1_ON = False
t0 = tactician([], R2, st, O2, P2)
got0 = assign(t0, st, ["A1.3", "A1.2", "A1.6"])
PG.PG1_ON = True
check("1e: switch off (old PR1): A1.3 gets nothing at 99 m (the G-FX23 gap)", got0.get("A1.3") is None, got0)

print("--- 2. the 400 m2 bug: two units 7 m apart, the pairs cross on the fixed slots")
R3 = {"A1.1": "general", "A1.3": "line1", "A1.2": "line1", "A1.6": "line1"}
O3 = ["A1.3", "A1.2", "A1.6"]
P3 = {"A1.3": -60, "A1.2": 0, "A1.6": 40}


def b3(tick=10):
    return scene(tick, [unit("A1.1", GEN, 0, -150, 100), unit("A1.3", HOP, -60, 0), unit("A1.2", PIKE, 2, 0),
                        unit("A1.6", HOP, 9, -10), unit("E1.1", SPEAR, -60, 15), unit("E1.8", SPEAR, 6, 40),
                        unit("E1.9", SPEAR, -20, 45), unit("E1.5", SPEAR, 30, 60)])


logs = []
st = b3()
t = tactician(logs, R3, st, O3, P3)
got = assign(t, st, O3)
check("2a: A1.3 in melee keeps E1.1; A1.2 the nearest E1.8 (40 m); A1.6 does not take E1.9 across A1.2 but E1.5",
      got == {"A1.3": "E1.1", "A1.2": "E1.8", "A1.6": "E1.5"}, got)
PG.PG1_ON = False
t0 = tactician([], R3, st, O3, P3)
got0 = assign(t0, st, O3)
PG.PG1_ON = True
check("2b: switch off: the old 400 m2 test lets A1.6 - E1.9 cross A1.2 - E1.8 (7 m apart: -182 > -400)",
      got0.get("A1.6") == "E1.9" and got0.get("A1.2") == "E1.8", got0)
by = st["by_id"]
c_on = PRF._crosses(t, by, "A1.6", "E1.9", "A1.2", "E1.8")
PG.PG1_ON = False
c_off = PRF._crosses(t, by, "A1.6", "E1.9", "A1.2", "E1.8")
PG.PG1_ON = True
check("2c: _crosses fixed: on the fixed slot laterals A1.6 - E1.9 crosses A1.2 - E1.8 (switch off: it did not)",
      c_on is True and c_off is False, (c_on, c_off))
check("2d: crosses(): inverted by 4 m is no crossing, by 6 m is (PG1_CROSS_M 5)",
      not PG.crosses({"a": 0, "b": 40}, {"x": 4, "y": 0}, "a", "x", "b", "y")
      and PG.crosses({"a": 0, "b": 40}, {"x": 6, "y": 0}, "a", "x", "b", "y"), PG.PG1_CROSS_M)

print("--- 3. before contact (_frozen): the phalanx unit nearest first, lanes, 150 m")
R4 = {"A1.1": "general", "A1.2": "line1", "A1.7": "line1"}
O4 = ["A1.2", "A1.7"]
P4 = {"A1.2": 0, "A1.7": 45}


def b4(enemy, tick=10, extra=()):
    return scene(tick, [unit("A1.1", GEN, 0, -150, 100), unit("A1.2", PIKE, 0, 0), unit("A1.7", AXE, 45, 5)]
                 + [unit(e, SPEAR, x, z) for e, (x, z) in enemy.items()] + list(extra))


logs = []
st = b4({"E1.1": (25, 30), "E1.3": (60, 60)})
t = tactician(logs, R4, st, O4, P4)
got = assign(t, st, O4)
check("3a: E1.1 39 m from the pike A1.2 and 32 m from the axemen A1.7: the phalanx unit gets it, A1.7 takes E1.3",
      got == {"A1.2": "E1.1", "A1.7": "E1.3"} and not t._pr1["contact"], (got, t._pr1["contact"]))
st = b4({"E1.6": (110, 30)}, 11)
t = tactician([], {"A1.1": "general", "A1.2": "line1"}, st, ["A1.2"], {"A1.2": 0})
got = assign(t, st, ["A1.2"])
check("3b: a free enemy 110 m to the side (outside the lane: half widths + 20 m = 60 m): no pair (FL1)",
      got.get("A1.2") is None, got)
st = b4({"E1.6": (0, 160)}, 12)
t = tactician([], {"A1.1": "general", "A1.2": "line1"}, st, ["A1.2"], {"A1.2": 0})
check("3c: straight ahead but 160 m away (beyond PG1_PAIR_M 150): no pair", assign(t, st, ["A1.2"]).get("A1.2") is None)
st = b4({"E1.6": (0, 140)}, 13)
t = tactician([], {"A1.1": "general", "A1.2": "line1"}, st, ["A1.2"], {"A1.2": 0})
check("3d: straight ahead 140 m away: paired", assign(t, st, ["A1.2"]).get("A1.2") == "E1.6")
st = b4({"E1.1": (0, 70), "E1.3": (10, 58)}, 14)
t = tactician([], {"A1.1": "general", "A1.2": "line1"}, st, ["A1.2"], {"A1.2": 0})
t.assign["A1.2"] = ("E1.1", 0)
check("3e: hysteresis: the current pair E1.1 (70 m) stays against E1.3 only 11 m nearer (PR1_SWITCH_M 15)",
      assign(t, st, ["A1.2"]).get("A1.2") == "E1.1", t.assign)

print("--- 4. reserved enemies: in melee with or attacked by any own unit")
st = b4({"E1.1": (25, 30), "E1.3": (60, 60)}, 20, extra=[unit("A1.9", CAV, 60, 75)])
t = tactician([], dict(R4, **{"A1.9": "flank"}), st, O4, P4)
got = assign(t, st, O4)
check("4a: E1.3 in melee with the rider A1.9 (not in the line): reserved, A1.7 gets nothing (E1.1 is the pike's)",
      got.get("A1.7") is None and got.get("A1.2") == "E1.1", got)
st = b4({"E1.1": (25, 30), "E1.3": (60, 60)}, 21, extra=[unit("A1.9", CAV, 60, 25)])
t = tactician([], dict(R4, **{"A1.9": "flank"}), st, O4, P4)
t.last_groups = [{"name": "Flank A1.9", "units": ["A1.9"], "task": "attack", "target": "E1.3"}]
got = assign(t, st, O4)
check("4b: E1.3 under the attack order of A1.9 35 m away (within PG1_RESERVE_M 40): reserved", got.get("A1.7") is None,
      got)
st = b4({"E1.1": (25, 30), "E1.3": (60, 60)}, 22, extra=[unit("A1.9", CAV, 60, -20)])
t = tactician([], dict(R4, **{"A1.9": "flank"}), st, O4, P4)
t.last_groups = [{"name": "Flank A1.9", "units": ["A1.9"], "task": "attack", "target": "E1.3"}]
got = assign(t, st, O4)
check("4c: the same order from 80 m: not reserved, A1.7 takes E1.3", got.get("A1.7") == "E1.3", got)

print("--- 4d-g. PG1b: an enemy fighting a line unit beside its melee pair is busy too (owner 23.11./29.11.)")
st = b4({"E1.1": (5, 18), "E1.5": (18, 12)}, 23)
t = tactician([], R4, st, O4, P4)
got = assign(t, st, O4)
check("4d: E1.5 fights the pike A1.2 beside its melee pair E1.1: busy, A1.7 does not double on it (owner: both busy)",
      got.get("A1.2") == "E1.1" and got.get("A1.7") is None, got)
st = b4({"E1.1": (5, 18), "E1.5": (18, 12), "E1.3": (60, 60)}, 24)
t = tactician([], R4, st, O4, P4)
got = assign(t, st, O4)
check("4e: another free enemy E1.3 in A1.7's lane: A1.7 takes it (not idle), not the busy E1.5",
      got == {"A1.2": "E1.1", "A1.7": "E1.3"}, got)
st = b4({"E1.1": (5, 18), "E1.5": (40, 30)}, 25)
t = tactician([], R4, st, O4, P4)
got = assign(t, st, O4)
check("4f: E1.5 50 m from A1.2 (no contact): free as before, A1.7 takes it", got == {"A1.2": "E1.1", "A1.7": "E1.5"},
      got)
PG.PG1B_ON = False
st = b4({"E1.1": (5, 18), "E1.5": (18, 12)}, 26)
t = tactician([], R4, st, O4, P4)
got = assign(t, st, O4)
PG.PG1B_ON = True
check("4g: part switch PG1B_ON off: the old result, A1.7 doubles on E1.5", got == {"A1.2": "E1.1", "A1.7": "E1.5"}, got)


def flicker(hold):
    """E1.5 touches the pike A1.2 on every other tick (21.6 m / 27.0 m, the 25 m edge) for 10 ticks; A1.7's pairs
    (hold: PG1B_HOLD_S)."""
    keep, PG.PG1B_HOLD_S = PG.PG1B_HOLD_S, hold
    seq, t = [], None
    for k in range(10):
        s = b4({"E1.1": (5, 18), "E1.5": (18, 12) if k % 2 == 0 else (21, 17), "E1.3": (50, 75)}, 30 + k)
        if t is None:
            t = tactician([], R4, s, O4, P4)
        t.tick = s["tick"]
        seq.append(assign(t, s, O4).get("A1.7"))
    PG.PG1B_HOLD_S = keep
    return seq, sum(1 for x, y in zip(seq, seq[1:]) if x != y)


seq1, n1 = flicker(PG.PG1B_HOLD_S)
seq0, n0 = flicker(0.0)
check("4h: the touch flickers every tick for 10 ticks: A1.7 changes its pair at most once (busy mark held "
      "PG1B_HOLD_S), without the hold it would flip", n1 <= 1 and seq1[0] == "E1.3" and n0 >= 1, (seq1, seq0))

print("--- 5. switch off, errors")
PG.PG1_ON = False
check("5a: switch off: pairs() returns None (PR1's own pairing runs)", PG.pairs(t, st, t._pr1, [], []) is None)
PG.PG1_ON = True
r = PG.pairs(t, {"tick": 1, "units": [], "by_id": {}}, {"place": {"A1.2": None}}, [{"id": "A1.2", "x": None}], [])
check("5b: broken input never raises (None, PR1 decides)", r is None, r)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
