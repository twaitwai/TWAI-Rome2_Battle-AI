"""test_twai_lh1d.py - LH1d (twai_lineintact.LH1D_ON, scene runner IV3 scenes 2/6, owner 23.11. "a baiting enemy that
backs off is not followed"): a dropped bait stays dropped after LH_DROP_S while it still runs off from the line or
stands more than LH_LEASH_M ahead of it. It is a target again when the line reaches it, or when it touches the unit and
does not run off.
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_lh1d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_lineintact as LH
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SWORD, GEN = "Gal_Shortswordsmen", "Rom_General"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0, routing=False):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": routing, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}


def tactician(logs, st):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def line_scene(tick, e12, routing=False):
    """Line A1.2..A1.5 at x -120, -40, 40, 120 (depth 0); the bait E1.2 at e12 (in A1.3's lane); the enemy line
    E1.3..E1.5 stands 70 m out beside A1.3's lane (free, the line is closed)."""
    return scene(tick, [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -120, 0), unit("A1.3", SWORD, -40, 0),
                        unit("A1.4", SWORD, 40, 0), unit("A1.5", SWORD, 120, 0),
                        unit("E1.2", SWORD, e12[0], e12[1], routing=routing),
                        unit("E1.3", SWORD, -120, 70), unit("E1.4", SWORD, 40, 70), unit("E1.5", SWORD, 120, 70)])


def run(path, on=True, routing=False):
    """A1.3 dropped E1.2 as bait at t=0 (more than LH_DROP_S ago) and stands in its slot. Each tick (11, 12, ...)
    the bait stands at the next point of `path` and A1.3 has a pair attack on it; LH1's late pass decides.
    -> [(group of A1.3, drop still set)] per tick."""
    LH.LH1D_ON = on
    logs, out = [], []
    st = line_scene(10, path[0], routing)
    t = tactician(logs, st)
    t.step(st)
    LH._mem(t, 10)["drop"]["A1.3"] = ("E1.2", 0)
    for i, p in enumerate(path):
        st = line_scene(11 + i, p, routing)
        foes = [e for e in st["units"] if e["side"] == "E"]
        groups = [{"name": "Pair A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2", "run": True},
                  {"name": "Line 1", "units": ["A1.2", "A1.4", "A1.5"], "task": "halt"}]
        LH.apply(t, st, groups, foes)
        g = next((x for x in groups if "A1.3" in x["units"]), {})
        out.append((dict(g), "A1.3" in t._lh1["drop"]))
    LH.LH1D_ON = True
    return out


def attacks(g):
    return g.get("task") == "attack" and g.get("target") == "E1.2"


print("--- 1. the bait still runs off after LH_DROP_S (scene 2/6: second chase at t=219)")
r = run([(-40, 40), (-40, 45), (-40, 50), (-40, 55), (-40, 60)])
check("1a: bait runs off 40 -> 60 m: the drop stays set every tick", all(d for g, d in r), [d for g, d in r])
check("1b: ... and A1.3 never attacks it (no second chase)", not any(attacks(g) for g, d in r), [g for g, d in r])
r_off = run([(-40, 40), (-40, 45)], on=False)
check("1c: switch off: the old 10 s rule releases the drop and A1.3 attacks the bait again (old defect)",
      not r_off[0][1] and attacks(r_off[0][0]), r_off[0])

print("--- 2. the bait stands beyond the leash, then the line reaches it")
r = run([(-10, 40)] * 5)
check("2a: bait stands 40 m ahead for 5 s (not running): still dropped (more than LH_LEASH_M ahead)",
      all(d for g, d in r) and not any(attacks(g) for g, d in r), r[-1])
r = run([(-10, 40), (-10, 33), (-10, 26), (-10, 19), (-10, 12)])
check("2b: bait closes in to 12 m before the line (in the lane, 32 m from A1.3, not touching): released",
      not r[-1][1] and attacks(r[-1][0]), r[-1])
check("2c: ... but not while it was still 19 m ahead (beyond the leash)", r[-2][1], r[-2])

print("--- 3. touch and gone bait")
ctx = {"a": (0.0, 0.0), "lat": (1.0, 0.0), "fwd": (0.0, 1.0), "place": {}, "back": set(),
       "drop": {"A1.3": ("E1.2", 0)}}
u, e = unit("A1.3", SWORD, -40, 0), unit("E1.2", SWORD, -40, 15)
ctx["away"] = {"A1.3": (False, True)}
check("3a: dropped bait touches A1.3 and does not run off: allowed", LH.allowed(None, ctx, u, e, False) is None)
ctx["away"] = {"A1.3": (True, True)}
check("3b: dropped bait within CONTACT but running off: still refused as bait",
      "dropped as bait" in (LH.allowed(None, ctx, u, e, False) or ""))
LH.LH1D_ON = False
ctx["away"] = {}
check("3c: switch off: a touching dropped bait is refused (old behaviour)",
      "dropped as bait" in (LH.allowed(None, ctx, u, e, False) or ""))
LH.LH1D_ON = True
r = run([(-40, 40), (-40, 45)], routing=True)
check("3d: routing bait: LH1d does not hold the drop (old 10 s rule releases it)", not r[0][1], r[0])

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
