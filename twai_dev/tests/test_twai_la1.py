"""test_twai_la1.py - LA1: before contact line 1 faces the enemy foot line (twai_linealign.py), not his centre of mass.
Line fit on synthetic points, the hook on a Tactician with a synthetic state (gates, turn, pivot, kept facing), and
the IV3 scene runner (scenes 1, 2, 3, 6 with LA1 on and off). Start: python twai_dev\\tests\\test_twai_la1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_bracecharge as _BRP  # noqa: E402
_BRP.BR1_ON = _BRP.BR1B_ON = False   # pin 01.12. (BR1): the contact-spread checks assume no unit halts for a charge; the owner rule BR1 halts the charged spears, hoplites and pikes
import math
import sys

import twai_scene as S   # first: sets a temp TWAI_GAME before the runtime imports
import twai_marchline as _MLN
_MLN.PKW2C_ON = False   # PKW2c fix 06.12. (robust march speed): the block reaches the stand-off sooner, the BA1 block attack
#   ends before contact and the holders take the centre first; scene 2 contact A1.2 383, A1.3 394, A1.4 to A1.6 377
#   (spread 17 s) vs off 404 to 409 (spread 4 s, a second SO1 block attack brings all in together); pinned off
import twai_linealign as LA
import twai_tactics as T
# WS1 30.11.: the IV3 scene sim keeps every unit at its bridge width and ignores the DP1 order width, so DP1 width
# slots leave gaps there and scene 6 contact spreads (29 s): pinned off for scene 6 as in test_twai_la1c.
# RT1 30.11.: only for scene 6; scenes 1, 2 and 3 run with the repo defaults (WS1 on). With WS1 off and the BA1 holder
# fix the scene 2 pike A1.5 got a PA1 detour round his line end at t=286 (8 m left of E1.5, the neighbour E1.4 inside
# the PA1 corridor at the PA1_GOAL_GAP_M edge), contact spread 12 s; an open PA1 question (Nachtrag_RT1), not LA1.
WS1_SCENE6 = S.resolve(["twai_slotwidth.WS1_ON"])

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def deg(v):
    return math.degrees(math.atan2(v[0], v[1]))


def rot(p, a):
    r = math.radians(a)
    return (p[0] * math.cos(r) + p[1] * math.sin(r), -p[0] * math.sin(r) + p[1] * math.cos(r))


# ---------------------------------------------------------------- line fit
LINE = [(-220.0, 160.0), (-110.0, 160.0), (0.0, 160.0), (110.0, 160.0), (220.0, 160.0)]
SOUTH = (0.0, -250.0)

c, d, w, across = LA.fit(LINE)
check("fit: straight line, direction along x, width 440 m", abs(abs(d[0]) - 1.0) < 1e-6 and abs(w - 440.0) < 1e-6,
      (d, w))
ln = LA.enemy_line(LINE, SOUTH)
check("enemy_line: 5 spears, facing straight north", ln is not None and ln[2] == 5 and abs(deg(LA.facing(SOUTH, ln))) < 0.1,
      ln)
tilt = [rot(p, 20.0) for p in LINE]
ln = LA.enemy_line(tilt, rot(SOUTH, 20.0))
check("enemy_line: a line turned 20 deg gives a facing of 20 deg", ln is not None and abs(deg(LA.facing(rot(SOUTH, 20.0), ln)) - 20.0) < 0.1,
      ln and deg(LA.facing(rot(SOUTH, 20.0), ln)))
ln = LA.enemy_line(LINE + [(0.0, 20.0)], SOUTH)
check("enemy_line: a bait 140 m ahead is no part of his line", ln is not None and ln[2] == 5 and abs(ln[0][1] - 160.0) < 0.1, ln)
ln = LA.enemy_line(LINE + [(-100.0, 260.0), (0.0, 260.0), (100.0, 260.0)], SOUTH)
check("enemy_line: a reserve line 100 m behind does not tilt it (front line of 5)", ln is not None and ln[2] == 5
      and abs(ln[0][1] - 160.0) < 0.1, ln)
ln = LA.enemy_line([(-100.0, 160.0), (0.0, 160.0), (100.0, 160.0), (-100.0, 260.0), (0.0, 260.0), (100.0, 260.0)], SOUTH)
check("enemy_line: two equal lines, the one nearer to the anchor", ln is not None and abs(ln[0][1] - 160.0) < 0.1, ln)
check("enemy_line: 2 spears and a bait make no line", LA.enemy_line([(-110.0, 160.0), (0.0, 160.0), (0.0, 20.0)], SOUTH) is None)
check("enemy_line: a block 80 m wide is no line", LA.enemy_line([(-40.0, 160.0), (0.0, 160.0), (40.0, 160.0)], SOUTH) is None)
check("enemy_line: a scattered crowd is no line",
      LA.enemy_line([(0.0, 0.0), (150.0, 140.0), (-160.0, 150.0), (10.0, 300.0)], SOUTH) is None)

# ---------------------------------------------------------------- the hook on a Tactician
DB = S.DB


def u(uid, typ, kind, x, z, men=200):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 0, "general": False, "width": 60.0,
            "hidden": False, "under_fire": False, "range": 0, "idle": False, "ctl": True, "spear": False}


def state(tick=50, tilt_deg=0.0):
    own = [u("A1.%d" % (i + 2), "Gre_Bronze_Shield_Pike", "inf", x, -200.0) for i, x in enumerate((-200, -100, 0, 100, 200))]
    foe = [u("E1.%d" % (i + 2), "Car_Libyan_Spears", "inf", *rot((x, 160.0), tilt_deg)) for i, x in
           enumerate((-220, -110, 0, 110, 220))]
    foe.append(u("E1.8", "Car_Cav", "cav", 400.0, 140.0))   # a flank rider pulls his centre of mass to the right
    units = own + foe
    return {"tick": tick, "units": units, "by_id": {x["id"]: x for x in units}, "phase": "battle"}


def tac(phase="advance", posture="attack"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.plan = {"intent": "x", "posture": posture}
    t.roles = {"A1.%d" % k: "line1" for k in range(2, 7)}
    t.anchor = (0.0, -170.0)
    t.face = (60.0, 125.0)   # 11.5 deg to the right, like the centre of mass facing of scene 2
    t.phase = phase
    return t, logs


def line1(t, st):
    return t.with_role(st, "line1")


st = state()
t, logs = tac()
LA.align(t, st, line1(t, st), t.foes(st))
f = t.axes()[0]
check("hook: a tilted plan facing turns onto his foot line (0 deg)", abs(deg(f)) < 0.1, deg(f))
sh = t.anchor[1] + 170.0
check("hook: the anchor pivots forward on the leading unit (0 < shift <= 60 m, no step back)",
      0.0 < sh <= LA.LA1_SHIFT_MAX_M and abs(t.anchor[0]) < 1e-6, t.anchor)
check("hook: one log line with units and turn", sum(1 for x in logs if x.startswith("LA1: line 1 faces")) == 1, logs)
a1 = t.anchor
t.face = (t.anchor[0] + 60.0, t.anchor[1] + 295.0)   # update_phase's next step re-aims at his centre of mass
st2 = state(tick=51)
LA.align(t, st2, line1(t, st2), t.foes(st2))
check("hook: after an advance step the kept facing comes back without a second pivot",
      abs(deg(t.axes()[0])) < 0.1 and t.anchor == a1 and sum(1 for x in logs if x.startswith("LA1:")) == 1,
      (deg(t.axes()[0]), t.anchor, a1))

for name, kw, mod in (("engage phase", {"phase": "engage"}, None), ("posture defend", {"posture": "defend"}, None),
                      ("switch off", {}, "off"), ("siege", {}, "siege")):
    t, logs = tac(**kw)
    face0 = t.face
    if mod == "off":
        LA.LA1_ON = False
    if mod == "siege":
        t.siege_def = lambda: True
    LA.align(t, st, line1(t, st), t.foes(st))
    LA.LA1_ON = True
    check("gate: %s leaves the facing alone" % name, t.face == face0 and t.anchor == (0.0, -170.0), (t.face, t.anchor))

t, logs = tac()
t.face = (5.0, 130.0)   # 1 deg off: inside the dead band
LA.align(t, st, line1(t, st), t.foes(st))
check("dead band: 1 deg off is left alone", t.face == (5.0, 130.0) and not logs, logs)

# ---------------------------------------------------------------- scene runner (IV3)
res = {}


def run_scene(no):
    if no == 6:
        with S.switches_off(WS1_SCENE6):
            return S.run_scene(no)
    return S.run_scene(no)


for no in (1, 2, 3, 6):
    res[("on", no)] = run_scene(no)
with S.switches_off(S.resolve(["LA1_ON"])):
    for no in (1, 2, 3, 6):
        res[("off", no)] = run_scene(no)


def spread(r, skip_bait=False):
    fc = dict(r["line"]["contact_first"])
    if skip_bait and r["bait"]:
        fc.pop(r["bait"]["unit"], None)
    return max(fc.values()) - min(fc.values()) if fc else None


on2, off2, on6, off6 = res[("on", 2)], res[("off", 2)], res[("on", 6)], res[("off", 6)]
# STR1b 09.12.: stats measure (owner): off the stagger is 35 s on stats (cost 40+), still far over the 5 s of LA1 on
check("scene 2 off (LA1 off): the tilted line arrives staggered (spread >= 30 s)", (spread(off2) or 0) >= 30, spread(off2))
check("scene 2 on: line 1 (without the bait-lured unit) reaches contact within 5 s", spread(on2, True) is not None
      and spread(on2, True) <= 5 and on2["line"]["contact_n"] == "5/5", (spread(on2, True), on2["line"]["contact_n"]))
check("scene 6 on: all 5 line units reach contact within 10 s", spread(on6) is not None and spread(on6) <= 10
      and on6["line"]["contact_n"] == "5/5", (spread(on6), on6["line"]["contact_n"]))
check("scenes 2 and 6 on: main contact reached (no standoff)",
      on2["line"]["main_contact"] and on6["line"]["main_contact"], (on2["line"]["main_contact"], on6["line"]["main_contact"]))
check("scenes 2 and 6 on: fewer order flips, no flip storm", on2["flips"]["total"] < off2["flips"]["total"]
      and on6["flips"]["total"] < off6["flips"]["total"] and not on2["flips"]["storms"] and not on6["flips"]["storms"],
      (on2["flips"]["total"], off2["flips"]["total"], on6["flips"]["total"], off6["flips"]["total"]))
check("scenes 2 and 6 on: no more invariant violations than off",
      sum(v or 0 for v in on2["invariants"].values()) <= sum(v or 0 for v in off2["invariants"].values()) and
      sum(v or 0 for v in on6["invariants"].values()) <= sum(v or 0 for v in off6["invariants"].values()))
same = all(res[("on", n)]["line"]["main_contact"] == res[("off", n)]["line"]["main_contact"] and
           res[("on", n)]["flips"]["total"] == res[("off", n)]["flips"]["total"] and
           res[("on", n)]["losses"] == res[("off", n)]["losses"] for n in (1, 3))
check("scenes 1 and 3: a small tilt (wings < 15 m apart) is left alone, same result", same)

print("%d checks failed" % len(fails) if fails else "all checks passed")
sys.exit(len(fails))
