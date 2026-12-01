"""test_twai_face1.py - FACE1 (owner 26.11., game test 20261126_011437 battle 3): the line faces the enemy.
B1 start face without a visible enemy (enemies seen earlier, else the own deployment bearing), B2 safety net before
contact (tolerance 12 deg far to 40 deg near in time), BO2 keeps a new plan face during its swap (twai_faceguard.py,
hooks in Tactician.default_plan and Tactician.step, fix in twai_blockswap._apply). Synthetic scenes in metres, types
from twai_units.json. Start: python twai_dev\\tests\\test_twai_face1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_blockswap as BS
import twai_enemyview as VI
import twai_faceguard as FG
import twai_linealign as LA
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
FACE1_DEFAULT = T.FACE1_ON
HOP, SWORD, GEN, PIKE = "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General", "Gre_Bronze_Shield_Pike"
WEST = (-1.0, 0.0)


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, bearing=0.0, vis=True, men=150):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": False, "moving": False, "visible": vis, "ammo": None, "general": uid == "A1.1",
            "width": 40.0, "hidden": not vis, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}}


def ang(a, b):
    return T.angle_between(a, b)


def fwd_of_face(face, anchor):
    return T.norm(face[0] - anchor[0], face[1] - anchor[1])


def own_line(bearings):
    return [unit("A1.%d" % (k + 2), SWORD, -120 + 40 * k, 0, b) for k, b in enumerate(bearings)]


def tac(logs, posture="attack", phase="advance"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": posture}
    t.roles = {"A1.%d" % k: "line1" for k in range(2, 9)}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.notes, t.tick, t.step_since = {}, 0, 0
    return t


def foes_at(deg, d, vis=True, n=3):
    """n enemy foot units round the point d m from the anchor at bearing deg (spread across)."""
    c = (d * math.sin(math.radians(deg)), d * math.cos(math.radians(deg)))
    lat = (math.cos(math.radians(deg)), -math.sin(math.radians(deg)))
    return [unit("E1.%d" % (k + 1), SWORD, c[0] + lat[0] * 40 * (k - (n - 1) / 2.0),
                 c[1] + lat[1] * 40 * (k - (n - 1) / 2.0), 180.0, vis) for k in range(n)]


def run(t, st, ticks=1 + FG.FACE1_HOLD_S):
    """FG.update over a few game seconds in the same scene (a re-aim needs FACE1_HOLD_S off in a row)."""
    line1 = [u for u in st["units"] if t.roles.get(u["id"]) == "line1"]
    t0, r = st["tick"], None
    for k in range(ticks):
        st["tick"] = t0 + k
        r = FG.update(t, st, line1, t.foes(st)) or r
    return r


print("--- B1: start face without a visible enemy")
check("0: switch FACE1_ON on by default", FACE1_DEFAULT is True, FACE1_DEFAULT)
logs = []
west = own_line([270.0] * 7)
st = scene(32, west + foes_at(90.0, 400, vis=False))   # hidden enemies to the EAST
t = T.Tactician(DB, log=logs.append)
p = t.default_plan(st)
f = fwd_of_face(p["face"], p["anchor"])
check("1a: no enemy visible, own line deployed at bearing 270: the start face points west (%.1f deg off), "
      "the hidden enemies in the east are ignored" % ang(f, WEST), ang(f, WEST) < 3.0, f)
t.default_plan(st)
t.default_plan(st)
src = [x for x in logs if x.startswith("FACE1: start face from the deployment")]
check("1b: logged once although default_plan ran 3 times: '%s'" % (src[0] if src else ""), len(src) == 1, logs)
odd = own_line([270.0] * 5 + [90.0, 80.0])
p = T.Tactician(DB, log=None).default_plan(scene(32, odd))
check("1c: robust: 5 units at 270 and 2 odd units at 90/80: still west (%.1f deg off)"
      % ang(fwd_of_face(p["face"], p["anchor"]), WEST), ang(fwd_of_face(p["face"], p["anchor"]), WEST) < 3.0, p)
spread = own_line([0.0, 90.0, 180.0, 270.0, 45.0, 225.0, 135.0])
p = T.Tactician(DB, log=None).default_plan(scene(32, spread))
check("1d: bearings spread round the compass: no deployment facing, +z as before",
      ang(fwd_of_face(p["face"], p["anchor"]), (0.0, 1.0)) < 1.0, p)
VIS_SAVE, VI.VIS1_ON = VI.VIS1_ON, False   # 1e checks FACE1's own record (VIS1 path: test_twai_vis1.py 22)
t = T.Tactician(DB, log=None)
t._face1 = {"tick": 30, "seen": {"E1.1": (0.0, -500.0, 20), "E1.2": (60.0, -500.0, 20)}, "said": set()}
p = t.default_plan(scene(32, west + foes_at(90.0, 400, vis=False)))
mc = T.centroid(T.pos(u) for u in west)
want = T.norm(30.0 - mc[0], -500.0 - mc[1])
t2 = T.Tactician(DB, log=None)
t2.last_seen = {"E1.3": (-500.0, 300.0, 10)}
p2 = t2.default_plan(scene(32, west))
want2 = T.norm(-500.0 - mc[0], 300.0 - mc[1])
check("1e: enemies seen earlier (FACE1 record, south; tac.last_seen, the siege record) win over the deployment bearing "
      "and the hidden enemies: the face points at their centre (%.1f, %.1f deg off)" % (
          ang(fwd_of_face(p["face"], p["anchor"]), want), ang(fwd_of_face(p2["face"], p2["anchor"]), want2)),
      ang(fwd_of_face(p["face"], p["anchor"]), want) < 3.0 and ang(fwd_of_face(p2["face"], p2["anchor"]), want2) < 3.0,
      (p, p2))
VI.VIS1_ON = VIS_SAVE
T.FACE1_ON = False
p = T.Tactician(DB, log=None).default_plan(st)
T.FACE1_ON = True
check("1f: switch off: the old +z start face", ang(fwd_of_face(p["face"], p["anchor"]), (0.0, 1.0)) < 1.0, p)

print("--- B2: tolerance from the time to contact")
tl = [FG.tolerance(s) for s in range(0, 400, 5)]
check("2a: tolerance %.0f deg far (None, 200 s), %.0f deg near (30 s, 5 s), never above 40, falls with time, 26 deg "
      "halfway (75 s)"
      % (FG.tolerance(None), FG.tolerance(30)), FG.tolerance(None) == 12.0 and FG.tolerance(200) == 12.0
      and FG.tolerance(30) == 40.0 and FG.tolerance(5) == 40.0 and max(tl) <= 40.0
      and all(a <= b for a, b in zip(tl[::-1], tl[::-1][1:])) and abs(FG.tolerance(75.0) - 26.0) < 0.01, tl)
logs = []
t = tac(logs)
st = scene(100, own_line([0.0] * 7) + foes_at(20.0, 600))
r = run(t, st)
f = t.axes()[0]
cm = T.norm(*T.centroid(T.pos(e) for e in t.foes(st)))
check("3a: his centre 20 deg off, contact far (%s s): re-aimed straight at his centre (%.1f deg off), logged 'FACE1: "
      "re-aims the line from bearing 0 to 20'" % (r and round(r["ttc"]), ang(f, cm)), r is not None and r["tol"] == 12.0
      and ang(f, cm) < 0.5 and any(x.startswith("FACE1: re-aims the line from bearing 0 to 20") for x in logs), logs)
t = tac([])
r = run(t, scene(100, own_line([0.0] * 7) + foes_at(10.0, 600)))
check("3b: 10 deg off when far (below 12): no re-aim", r is None and t.face == (0.0, 300.0), t.face)
t = tac([])
st = scene(100, own_line([0.0] * 7) + foes_at(35.0, 95))
r = run(t, st)
ev = t._face1.get("eval") or {}
check("3c: near (contact in %s s): 35 deg off stays (tolerance %s deg)" % (ev.get("ttc") and round(ev["ttc"]),
      ev.get("tol")), r is None and ev.get("tol") == 40.0 and t.face == (0.0, 300.0), ev)
t = tac([])
r = run(t, scene(100, own_line([0.0] * 7) + foes_at(48.0, 95)))
check("3d: near, 48 deg off (above 40): re-aimed", r is not None and ang(t.axes()[0], (math.sin(math.radians(48)),
      math.cos(math.radians(48)))) < 8.0, (r, t.face))
t = tac([])
us = own_line([0.0] * 7)
st = scene(100, us + [unit("E1.1", SWORD, us[3]["x"] + 15.0, 10.0, 180.0)] + foes_at(90.0, 300, n=2)[1:])
r = run(t, st)
check("3e: a line 1 unit in melee: no re-aim although his centre is far off", r is None and t.face == (0.0, 300.0),
      t.face)
logs = []
t = tac(logs)
for k in range(100, 160):
    run(t, scene(k, own_line([0.0] * 7) + foes_at(20.0 if k % 2 == 0 else -20.0, 600)), ticks=1)
n = t._face1.get("n", 0)
check("3f: no flicker: his centre jumps between +20 and -20 deg every second for 60 s (a unit blinking in and out "
      "of sight): one re-aim after 3 s off, then the line stays (%d re-aims)" % n, n == 1, n)
t = tac([], posture="defend", phase="hold")
r = run(t, scene(100, own_line([0.0] * 7) + foes_at(30.0, 600)))
check("3g: defend, phase hold: FC1 owns the facing (FACE1 leaves it)", r is None and
      (t._face1.get("eval") or {}).get("by") == "FC1", t._face1.get("eval"))
t = tac([])
t.battle = {"kind": "naval"}
r = run(t, scene(100, own_line([0.0] * 7) + foes_at(60.0, 600)))
check("3h: naval battle: no re-aim", r is None and t.face == (0.0, 300.0), t.face)

print("--- B2 with LA1: one front, no fight")
logs = []
t = tac(logs, phase="form")
reaims = 0
ef = [unit("E1.%d" % (k + 1), SWORD, -150 + 75 * k + 0.0, 260 + 75 * k * math.tan(math.radians(25)), 180.0)
      for k in range(5)]
for k in range(200, 260):
    st = scene(k, own_line([0.0] * 7) + ef)
    line1 = [u for u in st["units"] if t.roles.get(u["id"]) == "line1"]
    LA.align(t, st, line1, t.foes(st))
    before = t.face
    FG.update(t, st, line1, t.foes(st))
    reaims += t.face != before
la1 = [x for x in logs if x.startswith("LA1:")]
cm = T.norm(*T.centroid(T.pos(e) for e in ef))
check("4a: his foot line tilted 25 deg (LA1 turns to it, FACE1 leaves its kept facing): over 60 ticks LA1 then "
      "FACE1 in step order give at most one re-aim (%d), the final face within 40 deg of his centre (%.1f)" % (
          reaims, ang(t.axes()[0], cm)),
      la1 and (t._face1.get("eval") or {}).get("by") == "LA1" and reaims <= 1 and ang(t.axes()[0], cm) <= 40.0,
      (reaims, la1, [x for x in logs if "FACE1" in x]))

print("--- A: BO2 keeps a new plan face")


def bo2_scene(tick, ez=600.0):
    pos = {"A1.3": (-42, 0), "A1.6": (0, 0), "A1.2": (42, 0), "A1.7": (84, 0)}
    us = [unit("A1.1", GEN, 0, -80), unit("A1.3", HOP, *pos["A1.3"]), unit("A1.6", HOP, *pos["A1.6"]),
          unit("A1.2", PIKE, *pos["A1.2"]), unit("A1.7", SWORD, *pos["A1.7"]),
          unit("E1.1", SWORD, -40, ez, 180.0), unit("E1.2", SWORD, 40, ez, 180.0)]
    return scene(tick, us)


def bo2_tac(logs):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "form", 0, {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line1"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.notes, t.tick, t.step_since = {}, 10, 0
    return t


def late(t, st):
    gs = [{"name": "Line 1", "units": ["A1.3", "A1.6", "A1.2", "A1.7"], "task": "move", "to": [21, 0], "shape": "line",
           "face": [0, 300], "run": False}]
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, gs, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return gs


logs = []
t = bo2_tac(logs)
late(t, bo2_scene(10))
started = BS.running(t)
t.anchor, t.face = (0.0, 30.0), (0.0, 330.0)   # an advance step: a pure shift
late(t, bo2_scene(20))
check("5a: a swap runs; a pure shift of anchor and face (advance step) is still undone (BO2 1e)",
      started and t.anchor == (0.0, 0.0) and tuple(t.face) == (0.0, 300.0), (started, t.anchor, t.face))
t.face = (-300.0, 0.0)   # turned from outside (FACE1, LA1, FC1), same plan
late(t, bo2_scene(25))
check("5b: a face turned from outside under the same plan: BO2 keeps the turned direction, the anchor waits",
      t.anchor == (0.0, 0.0) and ang(fwd_of_face(t.face, t.anchor), WEST) < 0.5
      and "BO2: keeps the turned facing, the anchor waits" in logs, (t.anchor, t.face))
t.plan = {"intent": "start plan", "posture": "attack"}   # Claude's / the local start plan
t.anchor, t.face = (-50.0, 10.0), (-350.0, 10.0)
late(t, bo2_scene(30))
check("5c: a new plan during the swap: BO2 takes its anchor and face ('BO2: takes the new plan's anchor and face')",
      t.anchor == (-50.0, 10.0) and tuple(t.face) == (-350.0, 10.0)
      and "BO2: takes the new plan's anchor and face" in logs, (t.anchor, t.face))
late(t, bo2_scene(75))
check("5d: the swap ends (60 s): the newest face stays", not BS.running(t) and tuple(t.face) == (-350.0, 10.0)
      and any(x.startswith("BO2: swap ends") for x in logs), (t.face, logs[-2:]))
T.FACE1_ON = False
logs = []
t = bo2_tac(logs)
late(t, bo2_scene(10))
t.plan = {"intent": "start plan", "posture": "attack"}
t.anchor, t.face = (-50.0, 10.0), (-350.0, 10.0)
late(t, bo2_scene(20))
T.FACE1_ON = True
check("5e: switch off: BO2 writes its stored anchor and face back (old behaviour)",
      t.anchor == (0.0, 0.0) and tuple(t.face) == (0.0, 300.0), (t.anchor, t.face))

print("--- Replay of 20261126_011437 battle 3 through Tactician.step")


def session(tick, vis):
    us = [unit("A1.1", GEN, 361, 10, 268.0)]
    for k, (x, z) in enumerate([(262, -50), (270, -20), (275, 10), (280, 40), (290, 70), (330, -30), (340, 20),
                                (350, 60)]):
        us.append(unit("A1.%d" % (k + 2), HOP if k % 2 else SWORD, x, z, 265.0 + 3 * k))
    for k, (x, z) in enumerate([(-132, -39), (-150, -70), (-170, -100), (-200, -120), (-232, -134), (-180, -60)]):
        us.append(unit("E1.%d" % (k + 1), SWORD, x, z, 90.0, vis))
    return scene(tick, us)


def replay(on):
    T.FACE1_ON = on
    try:
        t = T.Tactician(DB, log=None)
        t.step(session(32, False))
        start = t.axes()[0]
        t.face = (t.anchor[0], t.anchor[1] + 300.0)   # the session's +z face, stored by a BO2 swap
        t.plan["posture"] = "attack"
        t._bo2 = {"tick": 40, "said": {}, "swap": {"t0": 40, "order": ["A1.2", "A1.3"], "cross": [], "done": set(),
                                                   "anchor": t.anchor, "face": t.face, "plan": id(t.plan)}}
        for k in range(45, 120):
            t.step(session(k, True))
        return start, t.axes()[0]
    finally:
        T.FACE1_ON = True


start, end = replay(True)
ecm = T.norm(*T.sub(T.centroid(T.pos(u) for u in session(0, True)["units"] if u["side"] == "E"), (300.0, 10.0))) \
    if hasattr(T, "sub") else T.norm(-185.0 - 300.0, -91.0 - 10.0)
check("6a: tick 32 no enemy seen: the start face from the deployment points west (%.0f deg off)" % ang(start, WEST),
      ang(start, WEST) < 15.0, start)
check("6b: +z face held by a BO2 swap, the player west in sight: after 75 s the line faces him (%.0f deg off his "
      "centre, at most 40)" % ang(end, ecm), ang(end, ecm) <= 40.0, end)
s0, e0 = replay(False)
check("6c: switch off: the old chain (start +z, the line still faces north, %.0f deg off him)" % ang(e0, ecm),
      ang(s0, (0.0, 1.0)) < 1.0 and ang(e0, ecm) > 60.0, (s0, e0))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
