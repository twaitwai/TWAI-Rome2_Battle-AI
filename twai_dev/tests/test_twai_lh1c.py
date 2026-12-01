"""test_twai_lh1c.py - LH1c (twai_lineintact.LH1C_ON, scene runner IV3 23.11.): a closed line member never runs more
than LH_LEASH_M ahead of the line on an enemy that does not touch it; after a bait drop it really walks back to its
slot; a baited phalanx leaves NR1d's hold (twai_noretreat.gate) so the walk back goes out.
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_lh1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_exec as X
import twai_lineintact as LH
import twai_noretreat as NR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SWORD, GEN, HOP = "Gal_Shortswordsmen", "Rom_General", "Gre_Hoplites"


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


def tactician(logs, st):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def pos_of(g, uid):
    return next(((q["x"], q["z"]) for q in g.get("positions") or [] if q.get("unit") == uid), None)


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}


def line_scene(tick, a13=(-40, 0), e12=(-40, 23), far=True):
    """Line A1.2..A1.5 at x -120, -40, 40, 120 (depth 0). E1.2 near A1.3 (the bait); the enemy line E1.3..E1.5 stands
    70 m out (free, the line is closed); E1.6 stands 170 m out in A1.3's lane (a far lane target)."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -120, 0), unit("A1.3", SWORD, a13[0], a13[1]),
          unit("A1.4", SWORD, 40, 0), unit("A1.5", SWORD, 120, 0), unit("E1.2", SWORD, e12[0], e12[1]),
          unit("E1.3", SWORD, -120, 70), unit("E1.4", SWORD, 40, 70), unit("E1.5", SWORD, 120, 70)]
    if far:
        us.append(unit("E1.6", SWORD, -40, 170))
    return scene(tick, us)


def run_bait(on):
    """Defect 1 (scene 2, t=211): the bait is dropped, then A1.3 must not take the far lane enemy E1.6."""
    LH.LH1C_ON = on
    logs, out, n12 = [], [], 0
    st = line_scene(10)
    t = tactician(logs, st)
    for tick, a13, e12 in ((10, (-40, 0), (-40, 23)), (11, (-40, 30), (-40, 55)), (12, (-40, 26), (-40, 80)),
                           (13, (-40, 4), (-40, 80))):
        t.step(line_scene(tick, a13, e12))
        out.append(dict(gof(t.last_groups).get("A1.3") or {}))
        n12 = len(logs) if tick == 12 else n12
    LH.LH1C_ON = True
    return logs[:n12], out


print("--- 1. bait drop: back to the slot, no far lane target on the way (scene 2 defect)")
logs, g = run_bait(True)
check("1a: contact with E1.2 at 23 m: A1.3 attacks it", g[0].get("task") == "attack" and g[0].get("target") == "E1.2",
      g[0])
check("1b: E1.2 backed off 32 m, A1.3 30 m ahead: dropped, A1.3 walks to its slot ('Line 1 LH1 A1.3')",
      g[1].get("task") == "move" and g[1].get("name") == "Line 1 LH1 A1.3", g[1])
p = pos_of(g[1], "A1.3") or (999, 999)
check("1c: the slot is at the line depth (z 0), x -40, walking", abs(p[0] + 40) <= 5 and abs(p[1]) <= 5
      and g[1].get("run") is False, g[1])
check("1d: next tick 26 m ahead: E1.6 (its lane, 144 m away) is NOT taken, A1.3 walks on to its slot",
      g[2].get("task") == "move" and g[2].get("name") == "Line 1 LH1 A1.3", g[2])
check("1e: no 'fights E1.6' log line while A1.3 walks back (up to 26 m ahead)",
      not any("fights E1.6" in l for l in logs if "A1.3" in l), [l for l in logs if "A1.3" in l])
check("1f: back within LH_RETURN_M (4 m ahead): the latch is gone, the in-lane E1.6 may be attacked again",
      g[3].get("task") == "attack" and g[3].get("target") == "E1.6", g[3])
logs_off, goff = run_bait(False)
check("1g: switch LH1C_ON off: the old defect, the walking-back A1.3 takes E1.6 ('fights E1.6' at once)",
      any("fights E1.6" in l for l in logs_off if "A1.3" in l), [l for l in logs_off if "A1.3" in l])
check("1h: switch off: the slot of the drop tick is the same as with the switch on (no change before the drop)",
      goff[1] == g[1], (goff[1], g[1]))


def run_leash(steps, on=True):
    """A1.3 has a PR1 pair attack on the far lane enemy E1.6 (no bait); the rest of the line stays at depth 0.
    One Tactician step (PR1 owns the pairing), then LH1's late pass on hand-made groups per tick."""
    LH.LH1C_ON = on
    logs, out = [], []
    st = line_scene(10, e12=(400, 400), far=True)
    t = tactician(logs, st)
    t.step(st)
    for i, z in enumerate(steps):
        st = line_scene(11 + i, a13=(-40, z), e12=(400, 400))
        foes = [e for e in st["units"] if e["side"] == "E"]
        groups = [{"name": "Pair A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.6", "run": True},
                  {"name": "Line 1", "units": ["A1.2", "A1.4", "A1.5"], "task": "halt"}]
        LH.apply(t, st, groups, foes)
        out.append(dict(gof(groups).get("A1.3") or {}))
    LH.LH1C_ON = True
    return logs, out, t


print("--- 2. leash on any lane target")
logs, g, t = run_leash([12, 20, 10, 4])
check("2a: 12 m ahead (within the 15 m leash): A1.3 keeps its attack on the lane enemy E1.6",
      g[0].get("task") == "attack" and g[0].get("target") == "E1.6", g[0])
check("2b: 20 m ahead: the lane attack is refused, A1.3 walks back to its slot at the line (z 0)",
      g[1].get("task") == "move" and g[1].get("name") == "Line 1 LH1 A1.3"
      and abs((pos_of(g[1], "A1.3") or (0, 99))[1]) <= 5, g[1])
check("2c: logged 'LH1: A1.3 stays in the line (E1.6: back to its line slot first, ...)'",
      any(l.startswith("LH1: A1.3 stays in the line (E1.6: back to its line slot first") for l in logs),
      [l for l in logs if "LH1" in l])
check("2d: 10 m ahead on the way back (latched, more than LH_RETURN_M): still no lane attack (no flip at 15 m)",
      g[2].get("task") == "move" and g[2].get("name") == "Line 1 LH1 A1.3", g[2])
check("2e: 4 m ahead: latch released, the lane attack on E1.6 is allowed again",
      g[3].get("task") == "attack" and g[3].get("target") == "E1.6", g[3])
logs, g, t = run_leash([12, 20], on=False)
check("2f: switch off: 20 m ahead A1.3 still runs at E1.6 (old behaviour)",
      g[1].get("task") == "attack" and g[1].get("target") == "E1.6", g[1])

print("--- 3. allowed (also used by LH1b for Claude and PT1 directives)")
u = unit("A1.3", SWORD, -40, 20)
ctx = {"a": (0.0, 0.0), "lat": (1.0, 0.0), "fwd": (0.0, 1.0), "place": {}, "drop": {}, "back": {"A1.3"}}
check("3a: latched unit, in-lane enemy 150 m away: refused with the back-to-slot reason",
      (LH.allowed(None, ctx, u, unit("E1.6", SWORD, -40, 170), False) or "").endswith(LH.BACK_TAG))
check("3b: latched unit, a touching enemy (10 m): allowed (a real fight is never refused)",
      LH.allowed(None, ctx, u, unit("E1.2", SWORD, -40, 30), False) is None)
ctx["back"] = set()
check("3c: not latched: the in-lane far enemy is allowed (LH1 rule 1 as before)",
      LH.allowed(None, ctx, u, unit("E1.6", SWORD, -40, 170), False) is None)

print("--- 4. nr_free: a baited phalanx leaves NR1d's hold")
now = 50


def nr_case(slot=True, drop=True, lost=False, touch=True, typ=HOP, tick=now, closed=True):
    logs = []
    st = scene(now, [unit("A1.3", typ, -40, 20), unit("E1.2", SWORD, -40, 26 if touch else 60)])
    t = T.Tactician(DB, log=logs.append)
    t.hist = {"A1.3": [(now - 5, 160 if lost else 150), (now - 1, 150), (now, 150)]}
    t._lh1 = {"tick": tick, "closed": closed, "slot": {"A1.3"} if slot else set(),
              "drop": {"A1.3": ("E1.2", now - 2)} if drop else {}, "back": set(), "members": {"A1.3"}}
    return t, st


t, st = nr_case()
check("4a: latched phalanx sent to its slot, still touching the bait, no losses for 3 s: released",
      LH.nr_free(t, st, now) == {"A1.3"}, LH.nr_free(t, st, now))
t, st = nr_case(lost=True)
check("4b: the phalanx lost men in the last LH1C_CALM_S: kept in NR1d (real melee)", LH.nr_free(t, st, now) == set())
t, st = nr_case(slot=False)
check("4c: LH1 keeps its attack (no slot this tick): not released", LH.nr_free(t, st, now) == set())
t, st = nr_case(typ=SWORD)
check("4d: not a phalanx: not released (NR1 main rules stay)", LH.nr_free(t, st, now) == set())
t, st = nr_case(tick=now - 1)
check("4e: stale LH1 memory (another tick) or no LH1 memory: not released",
      LH.nr_free(t, st, now) == set() and LH.nr_free(T.Tactician(DB, log=lambda s: None), st, now) == set())

T.NORETREAT_ON, old_nr = True, getattr(T, "NORETREAT_ON", False)
BACK = ("move", -40.0, 0.0, "walk", 0.0, None)
t, st = nr_case()
o_on = NR.gate(t, X.Executor(), st, {"A1.3": BACK})
LH.LH1C_ON = False
t, st = nr_case()
o_off = NR.gate(t, X.Executor(), st, {"A1.3": BACK})
LH.LH1C_ON = True
T.NORETREAT_ON = old_nr
check("4f: NR1 gate: with LH1c the walk back to the slot goes out unchanged", o_on.get("A1.3") == BACK, o_on)
check("4g: NR1 gate, LH1C_ON off: NR1d replaces it (keep or attack, the old hold)",
      o_off.get("A1.3") != BACK and o_off.get("A1.3", ("",))[0] in ("keep", "attack"), o_off)

print("\n%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
