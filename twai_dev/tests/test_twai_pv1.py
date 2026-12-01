"""test_twai_pv1.py - PV1 (game test 20261130_000308 battle 1, W1b): a turn of the plan face pivots the line on itself.
FACE1 turned the face 180 -> 206 about the anchor (55, 90), about 90 m ahead of the block (34, 180) / (52, 179) /
(71, 179), while BO2 swapped A1.6 behind the wall: the slot laterals (measured from the anchor) swung about 39 m
sideways, A1.6's crossing waypoint flipped from west to east and A1.3 crossed in front of A1.2. Module twai_pivot.py,
hooks in Tactician.step (save before FC1, pivot after RF1). Synthetic scenes in metres, types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_pv1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_blockorder as BO
import twai_blockswap as BS
import twai_linekeep as LK
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_pivot as PV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General"
ANCHOR, FACE = (55.0, 90.0), (55.0, -210.0)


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


def battle1(tick, pos=None, ez=-230.0, near=None):
    """W1b battle 1: pike A1.2 (34, 180), hoplites A1.3 (52, 179) and A1.6 (71, 179) facing south, his foot far."""
    p = {"A1.2": (34, 180), "A1.3": (52, 179), "A1.6": (71, 179)}
    p.update(pos or {})
    us = [unit("A1.1", GEN, 45, 220, 75), unit("A1.2", PIKE, *p["A1.2"], men=192, width=31.2),
          unit("A1.3", HOP, *p["A1.3"], width=21.5), unit("A1.6", HOP, *p["A1.6"], width=21.5),
          unit("E1.2", SWORD, 0, ez), unit("E1.4", SWORD, 60, ez)]
    if near:
        us.append(unit("E1.5", SWORD, *near))
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, st, anchor=ANCHOR, face=FACE, phase="advance"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}
    t.anchor, t.face, t.front_ref = anchor, face, None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick, t.step_since = {}, st["tick"], 0
    return t


def l1(st):
    return [st["by_id"][x] for x in ("A1.2", "A1.3", "A1.6")]


def vec(brg):
    r = math.radians(brg)
    return (math.sin(r), math.cos(r))


def brg(v):
    return math.degrees(math.atan2(v[0], v[1])) % 360.0


def turn(t, b):
    """FACE1's write: the face turns about the anchor to bearing b."""
    v = vec(b)
    t.face = (t.anchor[0] + v[0] * 300.0, t.anchor[1] + v[1] * 300.0)


def run(t, st, b, foes=None):
    saved = PV.save(t)
    turn(t, b)
    return PV.pivot(t, st, l1(st), t.foes(st) if foes is None else foes, saved)


def late(t, st):
    a = t.anchor
    gs = [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6"], "task": "move", "to": [a[0], a[1]],
           "shape": "line", "face": [t.face[0], t.face[1]], "run": False}]
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, gs, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return gs


def slot_off(t, st):
    """{uid: BO1 slot lateral minus the unit's own lateral place}, both from the anchor (the sideways walk asked)."""
    late(t, st)
    a, lat = t.anchor, LK.axes(t)[1]
    out = {}
    for x in ("A1.2", "A1.3", "A1.6"):
        s = BO.slot_lat(t, st, x, t._pkw1)
        u = st["by_id"][x]
        out[x] = None if s is None else s - LK.dot((u["x"] - a[0], u["z"] - a[1]), lat)
    return out


C = ((34 + 52 + 71) / 3.0, (180 + 179 + 179) / 3.0)
print("--- 1. the W1b turn 180 -> 206 about the far anchor")
check("1a: switch PV1_ON on by default, 20 m behind, 150 m at most, 1 deg, phases advance and hold",
      PV.PV1_ON is True and (PV.PV1_BEHIND_M, PV.PV1_MAX_M, PV.PV1_MIN_DEG) == (20.0, 150.0, 1.0)
      and PV.PHASES == ("advance", "hold"))
logs = []
st = battle1(100)
t = tactician(logs, st)
new = run(t, st, 206.0)
f = LK.axes(t)[0]
dep = LK.dot((t.anchor[0] - C[0], t.anchor[1] - C[1]), f)
check("1b: the anchor pivots about the line centre: (55, 90) -> %s, the line still %.1f m behind it (89.3 m)" % (
      new, dep), new is not None and abs(dep - 89.3) < 0.5 and math.hypot(new[0] - 55.0, new[1] - 90.0) > 30.0,
      (new, dep))
lat = LK.axes(t)[1]
lo = LK.dot((t.anchor[0] - C[0], t.anchor[1] - C[1]), lat)
check("1c: the anchor's lateral offset from the line centre is kept (%.1f m, before -2.7 m), the face points at "
      "bearing %.0f (206)" % (lo, brg(f)), abs(lo + 2.67) < 0.5 and abs(brg(f) - 206.0) < 0.5, (lo, brg(f)))
check("1d: log 'PV1: the line pivots on itself: anchor (55, 90) -> ..., face 180 -> 206 (line 89 m behind the "
      "anchor)'", any(x.startswith("PV1: the line pivots on itself: anchor (55, 90) -> ") and
                      x.endswith("face 180 -> 206 (line 89 m behind the anchor)") for x in logs), logs)
run(t, battle1(103), 224.0)
check("1e: a second turn 3 s later pivots again, but writes no second log line (at most one per 10 s)",
      abs(brg(LK.axes(t)[0]) - 224.0) < 0.5 and sum(1 for x in logs if x.startswith("PV1:")) == 1, logs)

print("--- 2. BO1 slot laterals do not jump with the turn")
logs = []
st = battle1(100)
t = tactician(logs, st)
o0 = slot_off(t, st)
run(t, st, 206.0)
o1 = slot_off(t, st)
jump = max(abs(o1[x] - o0[x]) for x in o0)
PV.PV1_ON = False
logs = []
t = tactician(logs, st)
slot_off(t, st)
run(t, st, 206.0)
o2 = slot_off(t, st)
PV.PV1_ON = True
jump0 = max(abs(o2[x] - o0[x]) for x in o0)
check("2a: with PV1 the sideways walk each member is asked for changes by %.1f m at most (under 3 m)" % jump,
      jump < 3.0, (o0, o1))
check("2b: switch off: the slots swing %.0f m sideways (about 39 m, the session's bug)" % jump0, 30.0 < jump0 < 50.0,
      (o0, o2))

print("--- 3. the BO2 crossing waypoint stays west")


def swap_wp(on):
    """(swap started, waypoint lateral before, after, pike lateral after, tactician, BO2 record): laterals from the
    line centre C along the line's lateral axis of that moment (right when facing = the west side here)."""
    PV.PV1_ON = on
    try:
        lg = []
        s0 = battle1(38)
        tt = tactician(lg, s0, phase="form")
        late(tt, s0)
        started = any(x.startswith("BO2: swaps the block to A1.6, A1.2, A1.3") and x.endswith("A1.3 crosses behind it")
                      for x in lg)
        tt.phase = "advance"
        lat0 = LK.axes(tt)[1]
        g0 = next((g for g in late(tt, battle1(39)) if g.get("name") == BS.SWAP % "A1.3"), {})
        p0 = (g0.get("positions") or [{}])[0]
        s2 = battle1(40)
        run(tt, s2, 206.0)
        g1 = next((g for g in late(tt, s2) if g.get("name") == BS.SWAP % "A1.3"), {})
        p1 = (g1.get("positions") or [{}])[0]
        lat1 = LK.axes(tt)[1]
        lo = lambda p, lt: None if p.get("x") is None else LK.dot((p["x"] - C[0], p["z"] - C[1]), lt)   # noqa: E731
        pike = LK.dot((34.0 - C[0], 180.0 - C[1]), lat1)
        rec = (tt.__dict__.get("_bo2") or {}).get("swap") or {}
        return started, lo(p0, lat0), lo(p1, lat1), pike, tt, rec
    finally:
        PV.PV1_ON = True


ok0, x0, x1, pk, tt, rec = swap_wp(True)
check("3a: a W1b swap: 'BO2: swaps the block to A1.6, A1.2, A1.3 ...: A1.3 crosses' to the west end beyond the pike "
      "(the session's A1.6 crossed the same way), waypoint %.1f m right of the line centre" % (x0 or 0),
      ok0 and x0 is not None and x0 > 18.4, (ok0, x0))
check("3b: after the turn A1.3's waypoint stays at the west end: %.1f -> %.1f m right of the centre, beyond the pike "
      "(%.1f m)" % (x0 or 0, x1 or 0, pk), x1 is not None and x1 > pk and abs(x1 - x0) < 5.0, (x0, x1, pk))
check("3c: the BO2 record waits with the pivoted anchor and the new face (BO2 puts them back each tick)",
      rec.get("anchor") is not None and math.hypot(rec["anchor"][0] - tt.anchor[0], rec["anchor"][1] - tt.anchor[1])
      < 0.01 and abs(brg(LK.axes(tt)[0]) - 206.0) < 0.5, (rec.get("anchor"), tt.anchor))
ok0, y0, y1, pk0, tt, rec = swap_wp(False)
check("3d: switch off: the waypoint swings %.0f m to the east side of the line (%.1f -> %.1f m, pike %.1f m), as in "
      "the session" % ((y0 or 0) - (y1 or 0), y0 or 0, y1 or 0, pk0), y0 is not None and y1 is not None
      and y0 - y1 > 25.0 and y1 < pk0, (y0, y1, pk0))

print("--- 4. no pivot")


def anchor_after(st, phase="advance", anchor=ANCHOR, face=FACE, b=206.0, foes=None, prep=None):
    lg = []
    tt = tactician(lg, st, anchor=anchor, face=face, phase=phase)
    if prep:
        prep(tt)
    saved = PV.save(tt)
    turn(tt, b)
    if prep is not None and getattr(tt, "_move", None):
        tt.anchor = tt._move
    PV.pivot(tt, st, l1(st), tt.foes(st) if foes is None else foes, saved)
    return tt.anchor


st_m = battle1(100, near=(52.0, 165.0))   # an enemy 14 m in front of A1.3: melee
check("4a: no pivot in melee (an enemy 14 m from A1.3)", anchor_after(st_m) == ANCHOR, anchor_after(st_m))
st = battle1(100)
near_a = (C[0], C[1] - 15.0)
check("4b: no pivot when the line stands at the anchor (15 m ahead)",
      anchor_after(st, anchor=near_a, face=(near_a[0], near_a[1] - 300.0)) == near_a)
check("4c: no pivot in the form phase (the anchor is the planned place)", anchor_after(st, phase="form") == ANCHOR)
far_a = (C[0], C[1] - 200.0)
check("4d: no pivot with the anchor 200 m ahead (a place to walk to, PV1_MAX_M 150 m)",
      anchor_after(st, anchor=far_a, face=(far_a[0], far_a[1] - 300.0)) == far_a)
check("4e: no pivot for a turn of 0.5 deg", anchor_after(st, b=180.5) == ANCHOR)


def rf1(tt):
    tt._move = (round(C[0], 1), round(C[1], 1))   # RF1: the anchor goes to the line 1 centre itself


check("4f: no pivot when the turn came with its own new anchor (RF1 at the line 1 centre)",
      anchor_after(st, prep=rf1) == (round(C[0], 1), round(C[1], 1)))
PV.PV1_ON = False
a_off = anchor_after(st)
PV.PV1_ON = True
check("4g: switch off: the anchor stays (55, 90), save() gives None", a_off == ANCHOR
      and PV.PV1_ON and PV.pivot(tactician([], st), st, l1(st), [], None) is None)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
