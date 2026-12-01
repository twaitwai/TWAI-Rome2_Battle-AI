"""test_twai_gt2b.py - GT2 fix 2 (game test 20261129_172557 battle 2): the phalanx line did not turn to the player's
reinforcements from the north east and stood useless. FACE1c (twai_faceguard.FACE1C_ON): with his visible units in
separate groups the facing is measured against his strongest group, not the centre of all of them (the session capped
FC1's 125 deg turn at 38 deg off a centre between the two threats). RF1 (twai_refront.py): in any field phase up to
engage, when 60 % of the power of his foot near line 1 stands more than 60 deg off the line facing for 4 s and line 1 is
not in melee, the line gets a new front at that foot (any angle).
Positions from the session (metres), types from twai_units.json. Start: python twai_dev\\tests\\test_twai_gt2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_faceguard as FG
import twai_frontface as FC
import twai_refront as RF
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites"
TRI, HAS, PRI, GEN, CAV = "Rom_Triarii", "Rom_Hastati", "Rom_Principes", "Rom_General", "AOR_9_Campanian_Cav"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, vis=True):
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": vis, "ammo": 0, "general": typ == GEN,
            "width": 25.0, "hidden": not vis, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


BLOCK = {"A1.2": (PIKE, 46, 375, 180), "A1.6": (HOP, 36, 393, 77), "A1.3": (HOP, 35, 412, 149)}
SOUTH = {"E1.4": (TRI, 64, 320, 131), "E1.5": (HAS, 0, 315, 128), "E1.6": (PRI, 90, 312, 144)}   # 17:48, south


def scene(tick, foes=None, extra=(), vis=True):
    us = [unit(k, v[0], v[1], v[2], v[3]) for k, v in BLOCK.items()]
    us += [unit(k, v[0], v[1], v[2], v[3], vis) for k, v in (SOUTH if foes is None else foes).items()]
    us += list(extra)
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def bvec(deg):
    return (math.sin(math.radians(deg)), math.cos(math.radians(deg)))


def tactician(phase="engage", bearing=63.0):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": "defend"}
    t.roles = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}
    v = bvec(bearing)
    t.anchor, t.face, t.front_ref = (20.0, 385.0), (20.0 + 300 * v[0], 385.0 + 300 * v[1]), None
    t.notes, t.tick, t.step_since = {}, 0, 0
    return t, logs


def run(t, ticks, foes=None, extra=(), vis=True):
    out = []
    for k in ticks:
        st = scene(k, foes, extra, vis)
        out.append(RF.update(t, st, t.with_role(st, "line1"), t.foes(st)))
    return out


def brg(t):
    f = t.axes()[0]
    return math.degrees(math.atan2(f[0], f[1])) % 360.0


def ang(a, b):
    return T.angle_between(a, b)


print("--- 1. battle 2 at 17:48: his foot south of the block, the line faces bearing 63")
check("1a: switch on, values: sector 60 deg, share 0.6, near 300 m, hold 4 s, at most every 20 s; FACE1c on, link 250 m",
      RF.RF1_ON is True and (RF.RF1_SECTOR_DEG, RF.RF1_SHARE, RF.RF1_NEAR_M, RF.RF1_HOLD_S, RF.RF1_MIN_S)
      == (60.0, 0.6, 300.0, 4, 20) and FG.FACE1C_ON is True and FG.FACE1C_LINK_M == 250.0)
t, logs = tactician()
r = run(t, range(100, 104))
check("1b: 4 s held in a row needed: no new front at ticks 100 to 103", r == [False] * 4 and brg(t) - 63 < 0.5, r)
r = run(t, [104])
st = scene(104)
ev = RF.evaluate(t, t.with_role(st, "line1"), t.foes(st))
line = [x for x in logs if x.startswith("RF1: new front at his main foot")]
check("1c: tick 104 'RF1: new front at his main foot E1.4, E1.5, E1.6 (bearing 63 -> ...)', logged once",
      r == [True] and len(line) == 1 and "E1.4, E1.5, E1.6" in line[0] and "(bearing 63 -> " in line[0], logs)
c = (sum(v[1] for v in BLOCK.values()) / 3.0, sum(v[2] for v in BLOCK.values()) / 3.0)
tw = sum(t.power(u) for u in scene(1)["units"] if u["side"] == "E")
wc = (sum(u["x"] * t.power(u) for u in scene(1)["units"] if u["side"] == "E") / tw,
      sum(u["z"] * t.power(u) for u in scene(1)["units"] if u["side"] == "E") / tw)
want = T.norm(wc[0] - c[0], wc[1] - c[1])
check("1d: the new face points from the line 1 centre at the power weighted centre of his foot (%.1f deg off it), "
      "bearing %d" % (ang(t.axes()[0], want), round(brg(t))), ang(t.axes()[0], want) < 1.0 and 150 < brg(t) < 200,
      (t.anchor, t.face))
check("1e: the anchor is the line 1 centre (%.1f, %.1f): the block pivots where it stands" % c,
      abs(t.anchor[0] - c[0]) < 0.2 and abs(t.anchor[1] - c[1]) < 0.2, t.anchor)
check("1f: the turn is larger than the 40 deg cap (a new front, not a 40 deg turn): %d deg" % round(ang(bvec(63), want)),
      ang(bvec(63), want) > 90.0)
r = run(t, range(105, 130))
check("1g: no second change while his foot stays in the new front", not any(r)
      and len([x for x in logs if x.startswith("RF1:")]) == 1, logs[-3:])

print("--- 2. the new face is kept by LA1 and FACE1")
t, logs = tactician()
t._la1 = {"n": bvec(63)}
t._face1 = {"cap": {"key": ("engage", "defend", "FC1"), "v": bvec(63)}, "over": 3}
run(t, range(200, 205))
check("2a: LA1's kept facing becomes the new direction", ang(t._la1["n"], t.axes()[0]) < 0.5, t._la1)
check("2b: FACE1's cap latch is dropped (the old cap is void)", "cap" not in t._face1 and t._face1.get("over") is None,
      t._face1)

print("--- 3. no new front")
t, logs = tactician()
hit = unit("E1.7", HAS, 46, 362)   # 13 m from A1.2: in melee with line 1
check("3a: a line 1 unit in melee (E1.7 13 m from A1.2): no new front", not any(run(t, range(100, 110), extra=[hit])))
t, logs = tactician(bearing=170.0)
check("3b: his foot inside the front sector (line faces bearing 170): no new front", not any(run(t, range(100, 110))))
t, logs = tactician()
riders = {"E1.1": (GEN, 40, 300, 29), "E1.2": (CAV, 60, 300, 77)}
check("3c: only riders off the front: no new front (foot only)", not any(run(t, range(100, 110), foes=riders)))
t, logs = tactician()
half = {"E1.4": (TRI, 64, 320, 131), "E1.6": (PRI, 200, 470, 144), "E1.5": (HAS, 220, 440, 128)}
st = scene(1, half)
ev = RF.evaluate(t, t.with_role(st, "line1"), t.foes(st))
check("3d: less than 60 %% of his near foot power off the front (%.0f %%): no new front" % (100 * ev[0]),
      ev[0] < 0.6 and not any(run(t, range(100, 110), foes=half)), ev)
t, logs = tactician(phase="pursuit")
check("3e: pursuit phase: no new front", not any(run(t, range(100, 110))))
t, logs = tactician()
check("3f: his foot not seen (visible False, not shooting): no new front (VIS1)",
      not any(run(t, range(100, 110), vis=False)))
t, logs = tactician()
far = {k: (v[0], v[1], v[2] - 400, v[3]) for k, v in SOUTH.items()}
check("3g: his foot beyond 300 m of every line 1 unit: no new front", not any(run(t, range(100, 110), foes=far)))
RF.RF1_ON = False
t, logs = tactician()
r = run(t, range(100, 110))
RF.RF1_ON = True
check("3h: switch off: no new front, the facing stays bearing 63", not any(r) and abs(brg(t) - 63) < 0.5, brg(t))
try:
    ok = RF.update(t, {"tick": 1, "units": None}, [{"id": "A1.2"}], None) is False
except Exception as e:  # noqa
    ok = e
check("3i: broken input never raises", ok is True, ok)

print("--- 4. FACE1c: the reference is his strongest group (battle 2 at 17:43:51)")
grp = [unit("E1.1", GEN, 8, -130, 29), unit("E1.2", CAV, 0, -120, 77), unit("E1.3", GEN, 224, 482, 25),
       unit("E1.4", TRI, 270, 554, 160), unit("E1.5", HAS, 187, 552, 160), unit("E1.6", PRI, 233, 549, 160)]
t, logs = tactician(phase="hold", bearing=176.0)
p = FG.main_point(t, grp)
ne = (sum(u["x"] for u in grp[2:]) / 4.0, sum(u["z"] for u in grp[2:]) / 4.0)
check("4a: two groups (his general and a rider south, the reinforcements north east): the reference is the north east "
      "group centre (%.0f, %.0f)" % ne, abs(p[0] - ne[0]) < 0.5 and abs(p[1] - ne[1]) < 0.5, p)
FG.FACE1C_ON = False
p0 = FG.main_point(t, grp)
FG.FACE1C_ON = True
allc = (sum(u["x"] for u in grp) / 6.0, sum(u["z"] for u in grp) / 6.0)
check("4b: switch off: the centre of all visible units (%.0f, %.0f) as before" % allc,
      abs(p0[0] - allc[0]) < 0.5 and abs(p0[1] - allc[1]) < 0.5, p0)
check("4c: one group: his visible centre unchanged", FG.main_point(t, grp[2:]) == FG._centre(grp[2:]))


def capped(on):
    FG.FACE1C_ON = on
    t, logs = tactician(phase="hold", bearing=176.0)
    a = t.anchor
    d = T.norm(ne[0] - a[0], ne[1] - a[1])
    t.face = (a[0] + d[0] * 300.0, a[1] + d[1] * 300.0)   # FC1 turned the line to his heavy foot (north east)
    us = [unit(k, v[0], v[1], v[2], v[3]) for k, v in BLOCK.items()] + grp
    for k in range(10, 30):
        st = {"tick": k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        FG.update(t, st, t.with_role(st, "line1"), t.foes(st))
    FG.FACE1C_ON = True
    return [x for x in logs if x.startswith("FACE1: caps")], ang(t.axes()[0], d)


cl, off = capped(True)
check("4d: FC1 faces the north east group in hold (defend): no cap, the line stays on it (%.1f deg off)" % off,
      not cl and off < 1.0 and FC.FC1_ON, (cl, off))
cl, off = capped(False)
check("4e: FACE1c off reproduces the session: 'FACE1: caps the line at 38 deg off his visible centre' (%.0f deg off "
      "the north east group)" % off, len(cl) == 1 and off > 20.0, (cl, off))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
