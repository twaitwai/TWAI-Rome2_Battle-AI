"""test_twai_bo2.py - BO2 (owner 23.11.): the BO1 block order may swap units only while the nearest enemy foot is
beyond 250 m; such a swap goes behind the wall (the crossing member over a waypoint 35 m behind the wall line, the
others hold, the anchor waits until all are within 10 m of their slot laterals or 60 s). Within 250 m the deployed
order is kept (twai_blockswap.py, hooks in twai_blockorder and at the end of twai_pikewall._apply).
Game test G-FX23 battle 1 GL123/124: the re-order at the 100 m fixing became detours ("A1.3 goes round A1.2").
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_bo2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_blockorder as BO
import twai_blockswap as BS
import twai_linekeep as LK
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
BO2_DEFAULT = BS.BO2_ON
BS.BO2_ON = True
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General"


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


def tactician(logs, st):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "form", 0, {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line1"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick, t.step_since = {}, st["tick"], 0
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


POS = {"A1.3": (-42, 0), "A1.6": (0, 0), "A1.2": (42, 0), "A1.7": (84, 0)}


def deployed(tick, ez=600.0, pos=None):
    """Battle 3 deployment: hoplites A1.3, A1.6, the pike A1.2 at the right end, sword A1.7; his foot ez ahead."""
    p = dict(POS, **(pos or {}))
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", HOP, *p["A1.3"]), unit("A1.6", HOP, *p["A1.6"]),
          unit("A1.2", PIKE, *p["A1.2"]), unit("A1.7", SWORD, *p["A1.7"]),
          unit("E1.1", SWORD, -40, ez), unit("E1.2", SWORD, 40, ez)]
    return scene(tick, us)


def late(t, st):
    gs = [{"name": "Line 1", "units": ["A1.3", "A1.6", "A1.2", "A1.7"], "task": "move", "to": [21, 0], "shape": "line",
           "face": [0, 300], "run": False}]
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, gs, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return gs


print("--- 1. the swap beyond 250 m goes behind the wall")
logs = []
st = deployed(10)
t = tactician(logs, st)
gs = late(t, st)
o = gof(gs)
want = "BO2: swaps the block to A1.3, A1.2, A1.6 behind the wall (enemy 600 m): A1.6 crosses behind it"
check("1a: switch on by default; enemy 600 m: BO1 order A1.3, A1.2, A1.6 starts a swap, logged '%s'" % want,
      BO2_DEFAULT is True and want in logs and BO.block_order(t, st) == ["A1.3", "A1.2", "A1.6"], logs)
g6 = o.get("A1.6", {})
p6 = (g6.get("positions") or [{}])[0]
s6 = BO.slot_lat(t, st, "A1.6", t._pkw1)
check("1b: only A1.6 crosses: a move 'Line 1 BO2 swap A1.6' to a waypoint 35 m behind the wall line (z -35) at its new "
      "slot lateral (x %d, right of the pike's)" % round(s6 or 0), g6.get("name") == "Line 1 BO2 swap A1.6"
      and g6.get("task") == "move" and abs(p6.get("z", 0) + 35.0) < 0.5 and abs(p6.get("x", 0) - s6) < 0.5
      and s6 > BO.slot_lat(t, st, "A1.2", t._pkw1), (g6, s6))
h = o.get("A1.3", {})
check("1c: the others hold (pure halt 'Line 1 BO2 holds': A1.2, A1.3, A1.7)", h.get("name") == BS.HOLD
      and h.get("task") == "halt" and h.get("pure") and sorted(h.get("units", [])) == ["A1.2", "A1.3", "A1.7"], h)
near = min(LK.d_((p6.get("x", 0), p6.get("z", 0)), LK.p_(u)) for u in st["units"] if u["side"] == "A"
           and u["id"] != "A1.6")
check("1d: no overlap: the waypoint lies at least 35 m from every other own unit (%d m), the way back from A1.6 runs "
      "behind the line (both ends at z <= 0)" % round(near), near >= 34.0 and p6.get("z", 1) <= 0.0, near)
st = deployed(20)
t.anchor, t.face = (0.0, 30.0), (0.0, 330.0)   # update_phase stepped the anchor
gs = late(t, st)
check("1e: the anchor waits during the swap (a step to (0, 30) is undone: (0, 0))", t.anchor == (0.0, 0.0)
      and t.face == (0.0, 300.0), (t.anchor, t.face))
st = deployed(30, pos={"A1.6": (p6["x"], p6["z"] + 5.0)})
gs = late(t, st)
o = gof(gs)
sh = o.get("A1.2", {})
check("1f: A1.6 at its waypoint ('BO2: A1.6 behind its new slot: the others close up'): it waits there, A1.2 and A1.3 "
      "shift sideways to their slot laterals ('Line 1 BO2 to slots'), A1.7 holds",
      "BO2: A1.6 behind its new slot: the others close up" in logs and o.get("A1.6", {}).get("name") == BS.SWAP % "A1.6"
      and sh.get("name") == BS.SHIFT and sorted(sh.get("units", [])) == ["A1.2", "A1.3"]
      and o.get("A1.7", {}).get("name") == BS.HOLD, {u: o[u].get("name") for u in o})
lp = {x: (BO.slot_lat(t, st, x, t._pkw1), 0.0) for x in ("A1.3", "A1.2")}
st = deployed(40, pos=dict(lp, **{"A1.6": (p6["x"], p6["z"] + 5.0)}))
gs = late(t, st)
o = gof(gs)
check("1g: all members within 10 m of their slot laterals: 'BO2: swap done in 30 s: A1.3, A1.2, A1.6', the anchor is "
      "free, A1.6 walks into the wall group A1.3, A1.2, A1.6", "BO2: swap done in 30 s: A1.3, A1.2, A1.6" in logs
      and not BS.running(t) and o.get("A1.6", {}).get("units") == ["A1.3", "A1.2", "A1.6"], (logs[-3:], o.get("A1.6")))
logs = []
st = deployed(10)
t = tactician(logs, st)
late(t, st)
late(t, deployed(75))
check("1h: never finished: the swap ends after 60 game s", any(x.startswith("BO2: swap ends after 60 s") for x in logs)
      and not BS.running(t), logs)

print("--- 2. within 250 m: the deployed order is kept")
logs = []
st = deployed(10, ez=180.0)
t = tactician(logs, st)
gs = late(t, st)
o = gof(gs)
check("2a: enemy 180 m at the decision: 'BO2: keeps the deployed order (enemy 180 m): A1.3, A1.6, A1.2'",
      "BO2: keeps the deployed order (enemy 180 m): A1.3, A1.6, A1.2" in logs, logs)
check("2b: no swap: block order A1.3, A1.6, A1.2, one wall group in that order, nobody holds",
      BO.block_order(t, st) == ["A1.3", "A1.6", "A1.2"] and o.get("A1.2", {}).get("units") == ["A1.3", "A1.6", "A1.2"]
      and not BS.running(t), (BO.block_order(t, st), o.get("A1.2")))
logs = []
st = deployed(10, ez=90.0, pos={"A1.2": (-42, 0), "A1.3": (0, 0), "A1.7": (42, 0), "A1.6": (84, 0)})
t = tactician(logs, st)
t._bo1 = {"tick": 9, "order": ["A1.3", "A1.2", "A1.6"], "said": {}}
order, sl = BO.freeze(t, st, ["A1.2", "A1.3", "A1.7", "A1.6"], {"A1.2": -42, "A1.3": 0, "A1.7": 42, "A1.6": 84})
check("2c: battle 1 GL123 at the 100 m fixing (was A1.2, A1.3, A1.7, A1.6): the block keeps A1.2, A1.3 (no swap "
      "inside the block), BO1 takes that order", order[:3] == ["A1.2", "A1.3", "A1.6"]
      and BO.block_order(t, st) == ["A1.2", "A1.3", "A1.6"]
      and any(x.startswith("BO2: keeps the deployed order (enemy") for x in logs), (order, logs))
logs = []
st = deployed(10)
t = tactician(logs, st)
late(t, st)
t._pr1 = {"tick": 10, "frozen": True, "order": ["A1.3", "A1.6", "A1.2", "A1.7"], "contact": False}
st = deployed(11)
BS.apply(t, st, [], t.foes(st), t._pkw1)
check("2d: PR1 fixes the line during a swap: 'BO2: swap ends: the line order is fixed (PR1)'",
      "BO2: swap ends: the line order is fixed (PR1)" in logs and not BS.running(t), logs)

print("--- 3. switch off, errors")
BS.BO2_ON = False
logs = []
st = deployed(10)
t = tactician(logs, st)
gs = late(t, st)
o = gof(gs)
check("3a: switch off: BO1 as before (wall group A1.3, A1.2, A1.6 at once, no BO2 group, no BO2 log)",
      o.get("A1.6", {}).get("name") == PKW.WALL and o["A1.6"].get("units") == ["A1.3", "A1.2", "A1.6"]
      and not any("BO2" in x for x in logs), ({u: o[u].get("name") for u in o}, logs))
BS.BO2_ON = True
try:
    r = (BS.decide(t, {"tick": 1}, ["A1.3"], [{"id": "A1.3", "x": None}]),
         BS.freeze_order(t, {"tick": 1}, ["A1.3", "A1.2"], ["A1.2", "A1.3"], {}),
         BS.apply(t, {"tick": 1}, [], [], {}))
    ok = r[0] == ["A1.3"] and r[1] == ["A1.3", "A1.2"]
except Exception as e:  # noqa
    ok, r = False, e
check("3b: broken input never raises (BO1's order kept); BO2_SWAP_M 250, BO2_BEHIND_M 35, BO2_SLOT_M 10, BO2_MAX_S 60",
      ok and (BS.BO2_SWAP_M, BS.BO2_BEHIND_M, BS.BO2_SLOT_M, BS.BO2_MAX_S) == (250.0, 35.0, 10.0, 60), r)
check("3c: movers(): the members outside the longest common subsequence cross",
      BS.movers(["a", "b", "c"], ["a", "c", "b"]) in (["b"], ["c"]) and BS.movers(["a", "b"], ["a", "b"]) == []
      and copy.copy(BS.movers(["c", "b", "a"], ["a", "b", "c"])).__len__() == 2)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
