"""test_twai_pa3.py - PA3: a unit passes its own line on the rear side, away from the enemy (twai_ownrear.py, hook in
twai_patharound._route). Owner bug 01.12. (battle 3): the spearmen A1.8 walked through and in front of the phalanx line
to the line end. Synthetic states in metres: own line at z = 0 (A1.3, A1.2, A1.6 with the game widths of battle 3, 22, 31, 22 m, 2 m
gaps), enemy at z = 250, the spear unit A1.8 (29 m) just behind the right end walks to the left end slot (-88, 0). Section C drives Executor.step over many ticks
(the real caller of PA1) and walks the unit along its orders, with PA3 on and off.
Start: python twai_dev\\tests\\test_twai_pa3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import math

import twai_exec as X
import twai_ownrear as OR
import twai_patharound as PA

OR.PA3_ON = True   # the package under test (also when the regression runs with the switch off)
fails, N = [], []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    N.append(name)
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, width=40.0, spear=False, routing=False, visible=True):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": routing, "moving": False,
            "visible": visible, "ammo": None, "general": False, "width": width, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": spear}


def line(mx, mz, flip=1.0, extra=()):
    """Own line at z = 0, A1.8 at (mx, mz), enemy at z = 250 (flip -1: the whole scene mirrored, enemy at z = -250)."""
    us = [unit("A1.3", "inf", -60, 0, 22), unit("A1.2", "inf", -32, 0, 31), unit("A1.6", "inf", -4, 0, 22),
          unit("A1.8", "inf", mx, mz, 29, spear=True), unit("E1.2", "inf", 0, 250, 60), unit("E1.3", "inf", -80, 250, 60)]
    us += list(extra)
    for u in us:
        u["z"] *= flip
    return us


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "pa1_field": True, "units": us, "by_id": {u["id"]: u for u in us},
            "buildings": {}}


def mv(gx, gz):
    return {"name": "Line 2", "units": ["A1.8"], "task": "move", "shape": "free", "run": False,
            "positions": [{"unit": "A1.8", "x": gx, "z": gz}], "to": [gx, gz]}


def order(on, mx, mz, gx, gz, flip=1.0, extra=()):
    OR.PA3_ON = on
    try:
        ex = X.Executor()
        ex.set_plan({"intent": "t", "groups": [mv(gx, gz * flip)]}, scene(1, line(mx, mz, flip, extra)))
        o = ex.step(scene(1, line(mx, mz, flip, extra)))
        return o["A1.8"], ex.status.get("A1.8") or ""
    finally:
        OR.PA3_ON = True


# --- A. the executor side: the owner scene ------------------------------------------------------------------------------
o0, s0 = order(False, 30, -5, -88, 0)
check("setup (owner bug): switch off, A1.8 goes round A1.6 in front of the line (side point ahead of it)",
      o0[0] == "move" and o0[2] > 30 and "A1.6 (own)" in s0, (o0, s0))
o1, s1 = order(True, 30, -5, -88, 0)
check("PA3 on: A1.8 goes round the line behind it (side point behind the line)", o1[0] == "move" and o1[2] < -30, o1)
check("PA3 on: status 'PA3: round A1.6 (own) behind the line to the slot', fits the 60 trace characters",
      s1.startswith("PA3: round A1.6 (own) behind the line") and len(s1) <= 60, s1)
o2, s2 = order(True, 30, -5, -88, 0, flip=-1.0)
check("mirrored scene (enemy at -z): the side point is again behind the line, away from the enemy",
      o2[0] == "move" and o2[2] > 30 and s2.startswith("PA3:"), (o2, s2))
o3, _ = order(False, 30, -25, -88, 0)
o4, s4 = order(True, 30, -25, -88, 0)
check("PA1 already behind the line: same order with PA3 on and off", o3 == o4, (o3, o4))
o5, _ = order(False, 40, -30, -88, 25)
o6, _ = order(True, 40, -30, -88, 25)
check("no own unit on the way (straight to the slot): same order on and off", o5 == o6 and o6[1] == -88.0, (o5, o6))
foe = [unit("E1.9", "inf", -20, 2, 50, spear=True)]
o7, s7 = order(False, 30, -5, -88, 0, extra=foe)
o8, s8 = order(True, 30, -5, -88, 0, extra=foe)
check("an enemy unit in the block: PA1 routing round enemies unchanged (same order on and off, no PA3 status)",
      o7 == o8 and not s8.startswith("PA3"), (o7, o8, s8))

# --- B. the rule (twai_ownrear) ---------------------------------------------------------------------------------------
OWN = [{"id": "A1.2", "x": 0.0, "z": 0.0, "own": True}, {"id": "A1.6", "x": 50.0, "z": 0.0, "own": True},
       {"id": "E1.9", "x": 0.0, "z": 100.0, "own": False}]
B0 = OWN[0]
ST = scene(1, [unit("A1.8", "inf", 40, -5), unit("E1.2", "inf", 0, 250, 60)])


def sides(fr=(0.0, 60.0, True), rr=(0.0, -60.0, True), fl=100.0, rl=110.0, ids=("A1.2",)):
    """+1: the front side point (fr x, z, free), -1: the rear one; lengths fl, rl."""
    return {1.0: ((fr[0], fr[1]), fl, set(ids), fr[2]), -1.0: ((rr[0], rr[1]), rl, set(ids), rr[2])}


check("rear_side: an all own block, enemy at +z -> the -z side", OR.rear_side(ST, sides(), B0, OWN) == -1.0)
check("rear_side: an enemy in a side block -> None (PA1 decides)",
      OR.rear_side(ST, sides(ids=("A1.2", "E1.9")), B0, OWN) is None)
check("rear_side: no seen enemy (hidden or routing only) -> None",
      OR.rear_side(scene(1, [unit("E1.2", "inf", 0, 250, visible=False), unit("E1.3", "inf", 0, 250, routing=True)]),
                   sides(), B0, OWN) is None)
check("rear_side: both side points level toward the enemy (a walk toward it) -> None",
      OR.rear_side(ST, sides(fr=(60.0, 3.0, True), rr=(-60.0, -3.0, True)), B0, OWN) is None)
check("rear: rear side 1.4 times the free front side -> rear taken",
      OR.rear(X.Executor(), ST, "A1.8", sides(fl=100.0, rl=140.0), B0, OWN, 1.0) == -1.0)
check("rear: rear side 1.6 times the free front side -> PA1's pick stays",
      OR.rear(X.Executor(), ST, "A1.8", sides(fl=100.0, rl=160.0), B0, OWN, 1.0) == 1.0)
check("rear: rear side not free -> PA1's pick stays (also a hold, None)",
      OR.rear(X.Executor(), ST, "A1.8", sides(rr=(0.0, -60.0, False)), B0, OWN, 1.0) == 1.0
      and OR.rear(X.Executor(), ST, "A1.8", sides(rr=(0.0, -60.0, False)), B0, OWN, None) is None)
CL = sides(rr=(0.0, -60.0, False), fl=260.0, rl=100.0)
check("rear: rear side closed, front side 2.6 times as long -> PA1's front (kept rear or a new choice alike)",
      OR.rear(X.Executor(), ST, "A1.8", CL, B0, OWN, 1.0, keep=-1.0) == 1.0
      and OR.rear(X.Executor(), ST, "A1.8", CL, B0, OWN, 1.0) == 1.0)
check("rear: PA1 keeps the front side for this block -> never turned round (hysteresis)",
      OR.rear(X.Executor(), ST, "A1.8", sides(), B0, OWN, 1.0, keep=1.0) == 1.0)
check("rear_side: mover or goal out in front of the line (an attack or a move ahead) -> None",
      OR.rear_side(ST, sides(), B0, OWN, here=(40.0, -5.0), goal=(-88.0, 60.0)) is None
      and OR.rear_side(ST, sides(), B0, OWN, here=(40.0, 50.0), goal=(-88.0, 5.0)) is None
      and OR.rear_side(ST, sides(), B0, OWN, here=(40.0, -5.0), goal=(-88.0, 5.0)) == -1.0)
far = scene(1, [unit("E1.2", "inf", 0, 250), unit("E1.5", "inf", 0, -900)])
check("enemy centre: only the group within PA3_NEAR_M of the nearest enemy (a far one behind does not flip it)",
      OR.rear_side(far, sides(), B0, OWN) == -1.0)
ex = X.Executor()
check("never raises: broken sides -> PA1's pick", OR.rear(ex, ST, "A1.8", {1.0: None}, B0, OWN, 1.0) == 1.0)
OR.rear(ex, ST, "A1.8", sides(), B0, OWN, 1.0)
t_on = OR.status(ex, "A1.8", "A1.2 (own)", "the slot")
OR.PA3_ON = False
t_off, p_off = OR.status(ex, "A1.8", "A1.2 (own)", "the slot"), OR.rear(ex, ST, "A1.8", sides(), B0, OWN, 1.0)
OR.PA3_ON = True
check("switch off: rear() returns PA1's pick, status() None; on: status text after a rear choice",
      p_off == 1.0 and t_off is None and t_on == "PA3: round A1.2 (own) behind the line to the slot", (p_off, t_off, t_on))

src = inspect.getsource(PA._route)
hook = [ln for ln in src.splitlines() if "OR." in ln]
check("hook: in PA._route after LA1c's pick and before PIKE1, at most 10 lines",
      0 < len(hook) <= 10 and src.index("OR.rear(") > src.index("LW.pick(") and src.index("OR.rear(") < src.index("PF.pa1("),
      hook)


# --- C. full step guard: Executor.step over the walk ------------------------------------------------------------------
def walk(on, ticks=60, step=4.0):
    """A1.8 from (30, -5) to the slot (-88, 0) along its executor orders; returns (max z, end point, PA3 seen)."""
    OR.PA3_ON = on
    try:
        ex = X.Executor()
        p = [30.0, -5.0]
        ex.set_plan({"intent": "t", "groups": [mv(-88.0, 0.0)]}, scene(1, line(*p)))
        zmax, seen = p[1], False
        for t in range(1, ticks + 1):
            o = ex.step(scene(t, line(*p)))["A1.8"]
            seen = seen or (ex.status.get("A1.8") or "").startswith("PA3:")
            if o[0] != "move":
                continue
            dx, dz = o[1] - p[0], o[2] - p[1]
            d = math.hypot(dx, dz)
            if d > 0.5:
                k = min(1.0, step / d)
                p = [p[0] + dx * k, p[1] + dz * k]
            zmax = max(zmax, p[1])
        return zmax, p, seen
    finally:
        OR.PA3_ON = True


z_off, p_off, _ = walk(False)
z_on, p_on, seen_on = walk(True)
check("full step, switch off (control): A1.8 walks in front of its own line (more than 25 m ahead)", z_off > 25.0, z_off)
check("full step, PA3 on: A1.8 never gets more than 6 m ahead of its line and reaches the slot",
      z_on <= 6.0 and math.hypot(p_on[0] + 88.0, p_on[1]) < 10.0 and seen_on, (z_on, p_on, seen_on))

print("\n%d checks, %d failed" % (len(N), len(fails)))
raise SystemExit(len(fails))
