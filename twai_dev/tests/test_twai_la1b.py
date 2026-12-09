"""test_twai_la1b.py - LA1b (twai_linealign.py, LA1B_ON): no new turn of the line 1 facing once PR1 has fixed the line
order or his foot line is within LA1B_NEAR_M; a turn under a later plan pays the pivot shift out at most LA1B_STEP_MPS
per game second. Hook checks on a Tactician with a synthetic state, plus IV3 scenes 2 and 6 on and off.
Start: python twai_dev\\tests\\test_twai_la1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import sys

import twai_scene as S   # first: sets a temp TWAI_GAME before the runtime imports
import twai_linealign as LA
import twai_tactics as T
import twai_slotwidth as WSG   # noqa: E402
import twai_bracecharge as BRC   # noqa: E402
BRC.BR1_ON = False   # pin (01.12.): BR1 brace timing reacts to the small line shift of LA1b; this test isolates LA1b
# WS1 30.11.: the IV3 scene sim keeps every unit at its bridge width and ignores the DP1 order width, so DP1 width
# slots leave gaps there and scene 6 contact spreads (29 s): pinned off as in test_twai_la1c
WSG.WS1_ON = False
import twai_brace as WS1BG   # noqa: E402
WS1BG.WS1B_ON = False   # pin (02.12.): WS1b brace timing reacts to the small line shift of LA1b; this test isolates LA1b
import twai_blocktarget as BA2CG   # noqa: E402
BA2CG.BA2C_ON = False   # pin (05.12.): BA2c hooks the WS1b brace and PR1 pairs; this test isolates LA1b

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def deg(v):
    return math.degrees(math.atan2(v[0], v[1]))


DB = S.DB
TILT_FACE = (60.0, 125.0)   # 11.5 deg to the right of his line normal (scene 2 centre of mass facing)


def u(uid, typ, kind, x, z, men=200):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 0, "general": False, "width": 60.0,
            "hidden": False, "under_fire": False, "range": 0, "idle": False, "ctl": True, "spear": False}


def state(tick=50, own_z=-200.0, bait=False):
    own = [u("A1.%d" % (i + 2), "Gre_Bronze_Shield_Pike", "inf", x, own_z) for i, x in enumerate((-200, -100, 0, 100, 200))]
    foe = [u("E1.%d" % (i + 2), "Car_Libyan_Spears", "inf", x, 160.0) for i, x in enumerate((-220, -110, 0, 110, 220))]
    foe.append(u("E1.8", "Car_Cav", "cav", 400.0, 140.0))   # a flank rider pulls his centre of mass to the right
    if bait:
        foe.append(u("E1.9", "Car_Libyan_Spears", "inf", 0.0, own_z + 100.0))   # a bait 100 m before the line
    units = own + foe
    return {"tick": tick, "units": units, "by_id": {x["id"]: x for x in units}, "phase": "battle"}


def tac(anchor=(0.0, -170.0)):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.%d" % k: "line1" for k in range(2, 7)}
    t.anchor = anchor
    t.face = (anchor[0] + TILT_FACE[0], anchor[1] + 295.0)
    t.phase = "advance"
    return t, logs


def run(t, tick, **kw):
    st = state(tick=tick, **kw)
    LA.align(t, st, t.with_role(st, "line1"), t.foes(st))


def turns(logs):
    return sum(1 for x in logs if x.startswith("LA1: line 1 faces"))


def new_plan(t, tick):
    """Claude's start plan arrives: a new plan object, his centre of mass facing again, the anchor back."""
    t.plan = {"intent": "claude", "posture": "attack"}
    t.anchor = (0.0, -170.0)
    t.face = (TILT_FACE[0], -170.0 + 295.0)
    run(t, tick)


check("switch: LA1B_ON is on, near 150 m, 10 m per second (guessed values)",
      LA.LA1B_ON is True and LA.LA1B_NEAR_M == 150.0 and LA.LA1B_STEP_MPS == 10.0)

# ---------------------------------------------------------------- first plan: as LA1
t, logs = tac()
run(t, 50)
full = t.anchor[1] + 170.0
check("first plan: the turn shifts the anchor at once as in LA1 (0 < shift <= 60 m)",
      0.0 < full <= LA.LA1_SHIFT_MAX_M and abs(deg(t.axes()[0])) < 0.1 and turns(logs) == 1, (t.anchor, logs))
check("first plan: nothing owed", not t._la1.get("owe"), t._la1)

# ---------------------------------------------------------------- a later plan: shift paid out
new_plan(t, 51)
s1 = t.anchor[1] + 170.0
check("later plan: the turn happens again on its first tick (0 deg)", abs(deg(t.axes()[0])) < 0.1 and turns(logs) == 2,
      (deg(t.axes()[0]), logs))
check("later plan: the anchor moves at most 10 m on that tick (no jump of %.0f m)" % full,
      0.0 < s1 <= LA.LA1B_STEP_MPS + 1e-6, s1)
check("later plan: the rest of the shift is owed", abs(t._la1.get("owe", 0.0) - (full - s1)) < 1e-6, t._la1)
prev, steps_ok = t.anchor, True
for k in range(52, 60):
    run(t, k)
    steps_ok = steps_ok and -1e-6 <= t.anchor[1] - prev[1] <= LA.LA1B_STEP_MPS + 1e-6 and abs(t.anchor[0]) < 1e-6
    prev = t.anchor
check("payout: each later tick moves the anchor 0 to 10 m straight along the kept facing", steps_ok, t.anchor)
check("payout: the full pivot shift is reached in the end", abs(t.anchor[1] + 170.0 - full) < 1e-6, (t.anchor, full))
check("payout: one turn per plan, the facing stays at 0 deg", turns(logs) == 2 and abs(deg(t.axes()[0])) < 0.1, logs)

# fast-forward and the same tick twice
t, logs = tac()
run(t, 50)
new_plan(t, 51)
a0 = t.anchor
run(t, 51)
check("same tick twice: no payout (dt 0)", t.anchor == a0, (t.anchor, a0))
run(t, 54)
check("fast-forward 3 s: at most 30 m", 0.0 < t.anchor[1] - a0[1] <= 3 * LA.LA1B_STEP_MPS + 1e-6, (t.anchor, a0))
t, logs = tac()
run(t, 50)
new_plan(t, 51)
a0 = t.anchor
run(t, 90)
check("long gap: at most LA1B_DT_MAX seconds are counted",
      t.anchor[1] - a0[1] <= LA.LA1B_DT_MAX * LA.LA1B_STEP_MPS + 1e-6, (t.anchor, a0))

# room: never closer than ADVANCE_STOP to his line
t, logs = tac()
run(t, 50)
new_plan(t, 51)
stop = 160.0 - T.ADVANCE_STOP
t.anchor = (0.0, stop - 3.0)
run(t, 52)
check("room: the payout stops ADVANCE_STOP before his line", abs(t.anchor[1] - stop) < 1e-6, t.anchor)
run(t, 53)
check("room: no room left drops the rest of the shift", t._la1.get("owe") == 0.0 and abs(t.anchor[1] - stop) < 1e-6,
      (t._la1.get("owe"), t.anchor))

# gate leaves: nothing owed any more
t, logs = tac()
run(t, 50)
new_plan(t, 51)
t.phase = "engage"
run(t, 52)
check("engage phase: the owed shift is cleared, the anchor stays", "owe" not in t._la1, t._la1)

# ---------------------------------------------------------------- no new turn once the order is fixed or he is near
t, logs = tac()
t._pr1 = {"frozen": True}
face0 = t.face
run(t, 50)
check("PR1 fixed the order: no turn, facing and anchor unchanged", turns(logs) == 0 and t.face == face0
      and t.anchor == (0.0, -170.0), (logs, t.face, t.anchor))
t, logs = tac()
run(t, 50)
t._pr1 = {"frozen": True}
t.face = (t.anchor[0] + 60.0, t.anchor[1] + 295.0)   # update_phase's advance step re-aims at his centre of mass
a1 = t.anchor
run(t, 51)
check("PR1 fixed the order: a kept facing is still put back (no new turn)",
      abs(deg(t.axes()[0])) < 0.1 and t.anchor == a1 and turns(logs) == 1, (deg(t.axes()[0]), t.anchor, logs))
t, logs = tac()
run(t, 50)
t._pr1 = {"frozen": True}
new_plan(t, 51)
check("PR1 fixed the order, then a new plan: the line keeps its facing (0 deg), no new turn, the plan's anchor",
      abs(deg(t.axes()[0])) < 0.1 and turns(logs) == 1 and t.anchor == (0.0, -170.0) and not t._la1.get("owe"),
      (deg(t.axes()[0]), logs, t.anchor))
t, logs = tac(anchor=(0.0, 10.0))
face0 = t.face
run(t, 50, own_z=20.0)
check("his line 140 m from line 1: no turn", turns(logs) == 0 and t.face == face0, logs)
t, logs = tac(anchor=(0.0, -60.0))
run(t, 50, own_z=-100.0, bait=True)
check("his line 260 m away and a bait 100 m before the line: the bait does not block the turn", turns(logs) == 1, logs)

# ---------------------------------------------------------------- switch off: LA1 as before
LA.LA1B_ON = False
try:
    t, logs = tac()
    t._pr1 = {"frozen": True}
    run(t, 50)
    check("switch off: a turn also after the PR1 fixing", turns(logs) == 1, logs)
    t, logs = tac()
    run(t, 50)
    new_plan(t, 51)
    check("switch off: a later plan shifts the anchor at once", abs(t.anchor[1] + 170.0 - full) < 1e-6, t.anchor)
finally:
    LA.LA1B_ON = True

# ---------------------------------------------------------------- scene runner (IV3): the first plan is unchanged
res = {no: S.run_scene(no) for no in (2, 6)}
with S.switches_off(S.resolve(["twai_linealign.LA1B_ON"])):
    off = {no: S.run_scene(no) for no in (2, 6)}
check("scenes 2 and 6: line contact and losses equal with LA1b on and off (one turn under the first plan)",
      all(res[n]["line"] == off[n]["line"] and res[n]["losses"] == off[n]["losses"] for n in (2, 6)),
      [(res[n]["line"].get("contact_spread"), off[n]["line"].get("contact_spread")) for n in (2, 6)])

print("%d checks failed" % len(fails) if fails else "all checks passed")
sys.exit(len(fails))
