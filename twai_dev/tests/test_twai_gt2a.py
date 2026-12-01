"""test_twai_gt2a.py - GT2 fix 1 (game test 20261129_172557 battle 1): phalanx units stood on top of each other.
Causes: the wall run groups had no order, so the executor gave the slots by the order the units stood in, while
single runs, BA2 and BO2 used the BO1 order (two members sent to one place); a waiting member stopped where it stood
(a neighbour walked into it); BO2 kept its "behind the wall" waypoint relative to the anchor, so Claude's start plan
anchor 64 m ahead put A1.3's waypoint 40 m in front of the wall onto A1.6, and the swap timed out with A1.2 41 m and
A1.6 47 m off their slots. Fixes: PKW1_ORDER_ON, PKW1_SLOTWAIT_ON (twai_pikewall.py), BO2B_ON (twai_blockswap.py).
Synthetic scenes in metres, types from twai_units.json. Start: python twai_dev\\tests\\test_twai_gt2a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_blockorder as BO
import twai_blockswap as BS
import twai_exec as X
import twai_linekeep as LK
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_marchline as MLN
MLN.PKW2_ON = False   # PKW2 replaces PKW1's waits (test_twai_pkw2.py); these checks pin the GT2 wait slot rule
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
DEFAULTS = (PKW.PKW1_ORDER_ON, PKW.PKW1_SLOTWAIT_ON, BS.BO2B_ON)
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=22.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "A" else 0.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
            "ability": None}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def battle1(tick, pos=None, ez=-230.0):
    """Session 20261129_172557 battle 1 deployment (facing south): pike A1.2 (34, 180) 31 m wide, hoplites A1.3
    (52, 179) and A1.6 (71, 179) 21.5 m wide; his foot far south."""
    p = {"A1.2": (34, 180), "A1.3": (52, 179), "A1.6": (71, 179)}
    p.update(pos or {})
    us = [unit("A1.1", GEN, 45, 220, 75), unit("A1.2", PIKE, *p["A1.2"], men=192, width=31.2),
          unit("A1.3", HOP, *p["A1.3"], width=21.5), unit("A1.6", HOP, *p["A1.6"], width=21.5),
          unit("E1.2", SWORD, 0, ez), unit("E1.4", SWORD, 60, ez)]
    return scene(tick, us)


def tactician(logs, st, anchor=(58.0, 144.0), face=(58.0, -156.0)):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "form", 0, {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}
    t.anchor, t.face, t.front_ref = anchor, face, None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick, t.step_since = {}, st["tick"], 0
    return t


def line1(t):
    a = t.anchor
    return [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6"], "task": "move", "to": [a[0], a[1]], "shape": "line",
             "face": [t.face[0], t.face[1]], "run": False}]


def late(t, st, gs=None):
    gs = gs if gs is not None else line1(t)
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, gs, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return gs


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def slots_of(g, st):
    n = X.normalize_plan({"intent": "x", "groups": [g]}, st)
    gg = (n or {}).get("groups") or [g]
    return X.compute_slots(gg[0], st) if gg and gg[0].get("shape") == "line" else {}


print("--- 1. the wall group carries the block order (PKW1_ORDER_ON)")
logs = []
st = battle1(38, ez=-40.0)   # enemy 220 m: BO2 keeps the deployed order, no swap
t = tactician(logs, st)
gs = late(t, st)
w = next((g for g in gs if g.get("name") == PKW.WALL), {})
bo = BO.block_order(t, st)
check("1a: switches on by default (PKW1_ORDER_ON, PKW1_SLOTWAIT_ON, BO2B_ON)", DEFAULTS == (True, True, True), DEFAULTS)
check("1b: the wall group 'Line 1 pike wall' carries order = the BO1 block order %s" % bo,
      w.get("order") == bo and w.get("units") == bo, (w, bo))
s1 = X.compute_slots(dict(w, gap=PKW.PKW1_GAP_M), st)
lat = LK.axes(t)[1]
ls = sorted(s1, key=lambda x: LK.dot((s1[x][0] - t.anchor[0], s1[x][1] - t.anchor[1]), lat))
check("1c: the executor's slots run left to right in the block order %s (got %s)" % (bo, ls), ls == bo, s1)
st2 = battle1(39, pos={"A1.3": (72, 179), "A1.6": (51, 179)}, ez=-40.0)   # the two hoplites swapped places
s2 = X.compute_slots(dict(w, gap=PKW.PKW1_GAP_M), st2)
check("1d: two members standing on each other's places keep their slots (no flip with the standing order)",
      all(LK.d_(s1[x], s2[x]) < 0.01 for x in s1), (s1, s2))
dmin = min(LK.d_(s1[a], s1[b]) for a in s1 for b in s1 if a < b)
check("1e: no two slots closer than the half widths plus the gap (%.1f m >= 21.5 m)" % dmin, dmin >= 21.5, s1)
PKW.PKW1_ORDER_ON = False
gs = late(t, st)
w0 = next((g for g in gs if g.get("name") == PKW.WALL), {})
s3 = X.compute_slots(dict(w0, gap=PKW.PKW1_GAP_M), st2)
PKW.PKW1_ORDER_ON = True
check("1f: switch off: no order key, the slots follow the standing order again (the old flip)",
      "order" not in w0 and any(LK.d_(s1[x], s3[x]) > 5.0 for x in s1), (w0, s3))

print("--- 2. a waiting member moves onto its own slot lateral (PKW1_SLOTWAIT_ON)")
logs = []
st = battle1(50, ez=-40.0)
t = tactician(logs, st)
late(t, st)
fwd = LK.axes(t)[0]
st = battle1(51, pos={"A1.3": (52, 150)}, ez=-40.0)   # A1.3 29 m ahead of the wall line, 18 m off its lateral
gs = late(t, st)
o = gof(gs)
g3 = o.get("A1.3", {})
p3 = (g3.get("positions") or [{}])[0]
sl3 = BO.slot_lat(t, st, "A1.3", t._pkw1)
lo3 = LK.dot((p3.get("x", 0) - t.anchor[0], p3.get("z", 0) - t.anchor[1]), LK.axes(t)[1])
dep = LK.dot((p3.get("x", 0), p3.get("z", 0)), fwd) - LK.dot((52, 150), fwd)
check("2a: 'PKW1: A1.3 waits for the pike wall' and its group is a move 'Line 1 pike wall waits' (free shape)",
      any(x.startswith("PKW1: A1.3 waits for the pike wall") for x in logs) and g3.get("name") == PKW.WALL + " waits"
      and g3.get("task") == "move" and g3.get("shape") == "free", (g3, logs[-4:]))
check("2b: its point lies on its own slot lateral (%.1f m vs %.1f m) at its own depth (%.1f m: no step forward)" % (
      lo3, sl3 or 0, dep), sl3 is not None and abs(lo3 - sl3) < 0.6 and abs(dep) < 0.6, (p3, sl3))
dmn = min(abs(lo3 - BO.slot_lat(t, st, x, t._pkw1)) for x in ("A1.2", "A1.6"))
check("2c: the wait point is not on a neighbour's slot lateral (%.1f m away, half widths plus gap 23.5 m)" % dmn,
      dmn >= 23.0, dmn)
PKW.PKW1_SLOTWAIT_ON = False
logs = []
st = battle1(60, ez=-40.0)
t = tactician(logs, st)
late(t, st)
gs = late(t, battle1(61, pos={"A1.3": (52, 150)}, ez=-40.0))
g3 = gof(gs).get("A1.3", {})
PKW.PKW1_SLOTWAIT_ON = True
check("2d: switch off: the old pure halt where it stands", g3.get("task") == "halt" and g3.get("pure"), g3)

logs = []
st = battle1(70, ez=-40.0)
t = tactician(logs, st)
late(t, st)
t.phase = "engage"
sl = {x: BO.slot_lat(t, st, x, t._pkw1) for x in ("A1.2", "A1.3", "A1.6")}
a, lt, fw = t.anchor, LK.axes(t)[1], LK.axes(t)[0]
pt = lambda x, lo, dz: (a[0] + lt[0] * lo + fw[0] * dz, a[1] + lt[1] * lo + fw[1] * dz)   # noqa: E731
d0 = LK.dot((34, 180), fw) - LK.dot(a, fw)
on = {x: pt(x, v, d0) for x, v in sl.items()}
late(t, battle1(71, pos=on, ez=-40.0))
st = battle1(72, pos=dict(on, **{"A1.3": pt("A1.3", sl["A1.2"] + 4.0, d0 + 12.0)}), ez=-40.0)
gs = late(t, st)
g3 = gof(gs).get("A1.3", {})
check("2e: in contact a waiting member that stands in a neighbour's slot frontage (A1.3 nearer to A1.2's slot than to its own) moves onto "
      "its own slot lateral", g3.get("name") == PKW.WALL + " waits" and g3.get("task") == "move", (g3, logs[-3:]))
st = battle1(73, pos=dict(on, **{"A1.3": pt("A1.3", sl["A1.3"] + 3.0, d0 + 12.0)}), ez=-40.0)
gs = late(t, st)
g3 = gof(gs).get("A1.3", {})
check("2f: in contact a waiting member near its own slot lateral halts where it stands (no sideways walk in the fight)",
      g3.get("task") == "halt" and g3.get("pure"), g3)

print("--- 3. BO2: the crossing waypoint stays behind the wall (BO2B_ON)")
logs = []
st = battle1(38)
t = tactician(logs, st)
late(t, st)
want = "BO2: swaps the block to A1.6, A1.2, A1.3 behind the wall (enemy 412 m): A1.3 crosses behind it"
check("3a: battle 1 at 17:29:36 reproduced: '%s'" % want, any(x.startswith("BO2: swaps the block to A1.6, A1.2, A1.3")
      and x.endswith("A1.3 crosses behind it") for x in logs), logs)
T.FACE1_ON, old_face1 = True, T.FACE1_ON
t.plan = {"intent": "start plan", "posture": "attack"}   # Claude's start plan 17:29:46: anchor (45, 80), face (55, -210)
t.anchor, t.face = (45.0, 80.0), (55.0, -210.0)
st = battle1(49)
gs = late(t, st)
g = gof(gs).get("A1.3", {})
p = (g.get("positions") or [{}])[0]
fwd = LK.axes(t)[0]
wl = min(LK.dot(LK.p_(st["by_id"][x]), fwd) for x in ("A1.2", "A1.6"))
behind = wl - LK.dot((p.get("x", 0), p.get("z", 0)), fwd)
check("3b: after the new plan anchor 64 m ahead A1.3's waypoint lies %.0f m behind the wall line of A1.2 and A1.6 "
      "(needs 35 m; the session put it 40 m in front)" % behind, g.get("name") == BS.SWAP % "A1.3"
      and abs(behind - BS.BO2_BEHIND_M) < 1.0, (g, behind))
BS.BO2B_ON = False
logs = []
st = battle1(38)
t = tactician(logs, st)
late(t, st)
t.plan = {"intent": "start plan", "posture": "attack"}
t.anchor, t.face = (45.0, 80.0), (55.0, -210.0)
gs = late(t, battle1(49))
p0 = (gof(gs).get("A1.3", {}).get("positions") or [{}])[0]
BS.BO2B_ON = True
behind0 = wl - LK.dot((p0.get("x", 0), p0.get("z", 0)), fwd)
check("3c: switch off reproduces the fault: the waypoint is in front of the wall (%.0f m behind)" % behind0,
      behind0 < 0.0, (p0, behind0))
T.FACE1_ON = old_face1

print("--- 4. BO2: a swap that times out keeps the standing order")
logs = []
st = battle1(38)
t = tactician(logs, st)
late(t, st)
late(t, battle1(100, pos={"A1.3": (76, 139)}))   # the session at 17:30:36: A1.3 beside A1.6, A1.2 and A1.6 far off
bo = BO.block_order(t, battle1(101))
check("4a: 'BO2: swap ends after 60 s (...)' and 'BO2: the block keeps the order it stands in: ...'",
      any(x.startswith("BO2: swap ends after 60 s (A1.2") for x in logs)
      and any(x.startswith("BO2: the block keeps the order it stands in") for x in logs) and not BS.running(t), logs)
check("4b: BO1 now holds the standing order (left to right) %s, no member has to cross any more" % bo,
      bo == BS.stand_order(t, [u for u in battle1(101, pos={"A1.3": (76, 139)})["units"]
                               if u["id"] in ("A1.2", "A1.3", "A1.6")]), bo)
logs = []
st = battle1(38)
t = tactician(logs, st)
late(t, st)
sl = {x: BO.slot_lat(t, st, x, t._pkw1) for x in ("A1.2", "A1.3", "A1.6")}
a, lat = t.anchor, LK.axes(t)[1]
fw = LK.axes(t)[0]
pos = {x: (a[0] + lat[0] * v + fw[0] * (LK.dot((34, 180), fw) - LK.dot(a, fw)),
           a[1] + lat[1] * v + fw[1] * (LK.dot((34, 180), fw) - LK.dot(a, fw))) for x, v in sl.items()}
late(t, battle1(60, pos=pos))
check("4c: a swap that ends on the slots keeps the BO1 order A1.6, A1.2, A1.3 (no standing-order take-over)",
      BO.block_order(t, battle1(61)) == ["A1.6", "A1.2", "A1.3"]
      and not any("keeps the order it stands in" for x in logs for _ in [0] if x.startswith("BO2: the block")), logs)
try:
    r = BS.keep_order(T.Tactician(DB), {"tick": 1}, [])
    ok = r is None
except Exception as e:  # noqa
    ok, r = False, e
check("4d: keep_order without a BO1 memory never raises (None)", ok, r)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
