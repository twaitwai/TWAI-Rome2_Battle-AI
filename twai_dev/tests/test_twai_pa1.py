"""test_twai_pa1.py - PA1: units path round own and enemy units on the way to an attack or move target, never through a
unit block (twai_patharound.py, hooks in twai_exec and twai_tactics). Synthetic states (positions in metres, bearing 0 =
facing +z). Start: python twai_dev/tests/test_twai_pa1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import time

import twai_exec as X
import twai_patharound as PA
import twai_tactics as T
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # FL1 22.11.: old walk-round scenes pinned (R-FL1 in test_twai_fl1a/b)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
CROSS = PA.PA1_CROSS_M
PA.PA1_CROSS_M = 0.0   # A to J: own units always block (as with an enemy near them); the 90 m crossing rule: section K
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, width=40.0, bearing=0.0, spear=False, moving=False, men=120):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": False, "moving": moving, "visible": True, "ammo": None,
            "general": False, "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": spear}


FIELD = {"pa1_field": True, "phase": "battle"}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(extra if extra is not None else FIELD)
    return st


def run(on, groups, mk, ticks=(1,), extra=None, speeds=None):
    """Executor over the ticks with PA1 on or off; mk(tick) -> units. Returns (last orders, executor)."""
    PA.PA1_ON = on
    ex = X.Executor()
    plan = {"intent": "t", "groups": groups}
    if speeds:
        plan["speeds"] = speeds
    ex.set_plan(plan, scene(ticks[0], mk(ticks[0]), extra))
    o = None
    for t in ticks:
        o = ex.step(scene(t, mk(t), extra))
    PA.PA1_ON = True
    return o, ex


def mv(uid, x, z, **kw):
    g = {"name": "M " + uid, "units": [uid], "task": "move", "shape": "free", "run": False,
         "positions": [{"unit": uid, "x": x, "z": z}], "to": [x, z]}
    g.update(kw)
    return g


def att(uid, tgt, run_=True, **kw):
    g = {"name": "G " + str(uid), "units": [uid] if isinstance(uid, str) else list(uid), "task": "attack", "target": tgt,
         "run": run_, "cycle": False}
    g.update(kw)
    return g


def is_slot(o, x=0.0, z=300.0):
    return o[0] == "move" and abs(o[1] - x) < 1 and abs(o[2] - z) < 1


# --- A. foot move round an own standing unit (new: own units, foot, move orders)
def mk_a(t):
    return [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", 0, 150), unit("E1.1", "inf", 0, 600)]


GM = [mv("A1.2", 0, 300)]
on, ex = run(True, GM, mk_a)
check("foot move: side point round the own unit on the way to the slot", on["A1.2"][0] == "move" and
      abs(on["A1.2"][1]) >= 60 and abs(on["A1.2"][2] - 150) < 5 and on["A1.2"][3] == "walk" and
      ex.status["A1.2"].startswith("PA1: goes round A1.3 (own)"), (on["A1.2"], ex.status.get("A1.2")))
off, _ = run(False, GM, mk_a)
nof, _ = run(True, GM, mk_a, extra={})
dep, _ = run(True, GM, mk_a, extra={"pa1_field": True, "phase": "deploy"})
check("PA1 off, executor without the field flag, deployment: straight to the slot (unchanged)",
      is_slot(off["A1.2"]) and is_slot(nof["A1.2"]) and is_slot(dep["A1.2"]), (off["A1.2"], nof["A1.2"], dep["A1.2"]))


# --- B. attacks round own units (foot keeps its gait, riders run)
def mk_b(t):
    return [unit("A1.2", "inf", 0, 0), unit("A1.4", "cav", 30, 0, width=30), unit("A1.3", "inf", 0, 150),
            unit("E1.1", "inf", 0, 300)]


on, _ = run(True, [att("A1.2", "E1.1", run_=False)], mk_b)
off, _ = run(False, [att("A1.2", "E1.1", run_=False)], mk_b)
check("foot attack goes round the own unit and keeps its gait (walk); PA1 off: straight through it (old fault)",
      on["A1.2"][0] == "move" and on["A1.2"][3] == "walk" and abs(on["A1.2"][1]) >= 60 and off["A1.2"][0] == "attack",
      (on["A1.2"], off["A1.2"]))
on, _ = run(True, [att("A1.4", "E1.1", run_=False)], mk_b)
check("cavalry attack goes round an own unit and runs", on["A1.4"][0] == "move" and on["A1.4"][3] == "run", on["A1.4"])
GG = [att("A1.4", "E1.1", run_=False, name="Guard general GE2 A1.4"),
      att("A1.4", "E1.1", run_=False, name="Guard general A1.4", attack_from="rear")]
gd = [run(True, [g], mk_b)[0]["A1.4"] for g in GG]
X.GUARD_DIRECT = False
gx = [run(True, [g], mk_b)[0]["A1.4"] for g in GG]
X.GUARD_DIRECT = True
check("owner 18.11.: a helper of the general attacks straight (no detour, no rear run-up); GUARD_DIRECT off: old round",
      all(o[0] == "attack" and o[1] == "E1.1" for o in gd) and all(o[0] == "move" for o in gx), (gd, gx))


# --- C. side choice: the shorter free side, a neighbour too close to pass joins the block, a line is passed at its end
def mk_c(extra_units):
    return lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", -15, 150)] + extra_units


o, _ = run(True, GM, mk_c([]))
check("blocker left of the line: passes on the shorter right side", o["A1.2"][0] == "move" and o["A1.2"][1] > 30, o["A1.2"])
o, _ = run(True, GM, mk_c([unit("A1.5", "inf", 60, 150)]))
check("a neighbour too close to pass joins the block: the left side is now shorter", o["A1.2"][0] == "move" and
      o["A1.2"][1] < -30, o["A1.2"])
LINE = [unit("A1.%d" % (5 + k), "inf", x, 150) for k, x in enumerate((-46, 46))]
o, _ = run(True, GM, lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", 0, 150)] + LINE)
check("own line of three (6 m gaps): goes round its end, not into a gap", o["A1.2"][0] == "move" and
      abs(o["A1.2"][1]) >= 46 + 20 + 45 - 1, o["A1.2"])
WALL = LINE + [unit("A1.8", "inf", 78, 75), unit("A1.9", "inf", -78, 75)]
early, _ = run(True, GM, lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", 0, 150)] + WALL)
o, ex = run(True, GM, lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", 0, 150)] + WALL, tuple(range(1, 48)))
check("no free side: the shorter side point first, after the time limit hold, never straight through",
      early["A1.2"][0] == "move" and abs(early["A1.2"][1]) > 100 and o["A1.2"][0] == "halt" and
      abs(o["A1.2"][1]) < 1 and abs(o["A1.2"][2]) < 1 and ex.status["A1.2"].startswith("PA1: holds"),
      (early["A1.2"], o["A1.2"], ex.status.get("A1.2")))
# hold limit (review 17.11.): hold from tick 42, a 1.5x wider side point at tick 57, the order back to the tactician at 72
NARROW = [unit("A1.8", "inf", 32, 100, width=10), unit("A1.9", "inf", -32, 100, width=10)]
o, ex = run(True, GM, lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", 0, 150)] + NARROW, tuple(range(1, 58)))
check("after 15 s of holding a wider side point (1.5x the offset) is taken when it is free", o["A1.2"][0] == "move" and
      abs(abs(o["A1.2"][1]) - 1.5 * 65) < 2 and ex.status["A1.2"].endswith("(wider)"), (o["A1.2"], ex.status.get("A1.2")))
LONG = tuple(range(1, 73))
o, ex = run(True, GM, lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", 0, 150)] + WALL, LONG)
o2, ex2 = run(True, GM, lambda t: [unit("A1.2", "inf", 0, 0), unit("E1.5", "inf", 0, 150)] + WALL, LONG)
check("still no free way 15 s later: 'PA1: no free way', the order goes back (through own units, round the enemy)",
      is_slot(o["A1.2"]) and ex.status["A1.2"].startswith("PA1: no free way") and o2["A1.2"][0] == "move" and
      not is_slot(o2["A1.2"]) and abs(o2["A1.2"][1]) > 60 and ex2.status["A1.2"].startswith("PA1: no free way"),
      (o["A1.2"], ex.status.get("A1.2"), o2["A1.2"], ex2.status.get("A1.2")))


# --- D. moving own units: one about to clear is no blocker, one coming into the line is
def mk_d(vx, vz):
    return lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", vx * (t - 1), 150 + vz * (t - 1), moving=True)]


SPD = {"A1.2": [3.2, 4.0]}
o, _ = run(True, GM, mk_d(4.0, 0.0), ticks=(1, 2), speeds=SPD)
o2, _ = run(True, GM, mk_d(0.0, -2.0), ticks=(1, 2), speeds=SPD)
check("own unit moving out of the line (4 m/s sideways): straight to the slot; coming down the line: detour",
      is_slot(o["A1.2"]) and o2["A1.2"][0] == "move" and abs(o2["A1.2"][1]) >= 60, (o["A1.2"], o2["A1.2"]))


# --- E. time limit: never straight through after PA1_MAX_S
def mk_e(bx=0.0, more=(), tz=None):
    """Rider, enemy block E1.2 at x = bx (a number or bx(tick)), target E1.1 at z = 300 or tz(tick); the units in more
    appear from tick 44."""
    return lambda t: [unit("A1.4", "cav", 0, 0, width=30), unit("E1.2", "inf", bx(t) if callable(bx) else bx, 150),
                      unit("E1.1", "inf", 0, tz(t) if tz else 300)] + ([u for u in more] if t >= 44 else [])


LATE = tuple(range(1, 48))
GE = [att("A1.4", "E1.1")]
on, _ = run(True, GE, mk_e(), LATE)
off, _ = run(False, GE, mk_e(), LATE)
check("after the time limit an enemy block (no spears) is still ridden round; PA1 off: straight through it (old fault)",
      on["A1.4"][0] == "move" and off["A1.4"][0] == "attack", (on["A1.4"], off["A1.4"]))
BLOCK_R = [unit("A1.6", "inf", 75, 150), unit("A1.7", "inf", 70, 75)]   # from tick 44 the right side is closed
on, ex = run(True, GE, mk_e(-15.0, BLOCK_R), LATE)
early, _ = run(True, GE, mk_e(-15.0), (1, 2, 3))
check("after the time limit the kept side is not free: the next free side point (left)", early["A1.4"][1] > 30 and
      on["A1.4"][0] == "move" and on["A1.4"][1] < -30, (early["A1.4"], on["A1.4"], ex.status.get("A1.4")))


# --- F. hysteresis: no zig-zag
o, _ = run(True, GE, mk_e(lambda t: -15.0 if t <= 3 else 10.0, tz=lambda t: 280.0 + 20 * t), (1, 2, 3, 4, 5, 6))
check("blocker shifts across the line by 25 m, the target moves on: the side is kept (no flip)", o["A1.4"][0] == "move"
      and o["A1.4"][1] > 30,
      o["A1.4"])
o, _ = run(True, GE, mk_e(lambda t: -15.0 if t <= 3 else -47.0), (1, 2, 3, 4))
fresh, _ = run(True, GE, mk_e(-47.0), (1,))
check("the block being passed stays a block a little longer; seen fresh at the same spot it is clear",
      o["A1.4"][0] == "move" and fresh["A1.4"][0] == "attack", (o["A1.4"], fresh["A1.4"]))


# --- G. untouched: last 30 m, melee, the own group
o, _ = run(True, GE, lambda t: [unit("A1.4", "cav", 0, 0, width=30), unit("A1.3", "inf", 0, 8, width=20),
                                unit("E1.1", "inf", 0, 28)])
check("last 30 m to the own target: no detour", o["A1.4"][0] == "attack", o["A1.4"])
o, _ = run(True, GM, lambda t: mk_a(t) + [unit("E1.3", "inf", 20, 0)])
o2, _ = run(True, [att(("A1.2", "A1.3"), "E1.1", run_=False)], mk_b)
check("a unit in melee (enemy within 25 m) and units of the own group: no detour", is_slot(o["A1.2"]) and
      o2["A1.2"][0] == "attack", (o["A1.2"], o2["A1.2"]))


# --- H. engage_within: no cavalry reflex into a spear front
def mk_h(t):
    return [unit("A1.4", "cav", 0, 0, width=30), unit("E1.1", "inf", 0, 40, spear=True, bearing=180.0),
            unit("E1.2", "inf", 45, 20)]


GH = [{"name": "H", "units": ["A1.4"], "task": "halt", "engage_within_m": 60}]
on, _ = run(True, GH, mk_h)
off, _ = run(False, GH, mk_h)
check("engage_within: cavalry leaves the spear front out and takes the other enemy; PA1 off: it charged the front",
      on["A1.4"][:2] == ("attack", "E1.2") and off["A1.4"][:2] == ("attack", "E1.1"), (on["A1.4"], off["A1.4"]))


# --- I. spear front target, missiles, attack_from run-up
on, ex = run(True, GE, lambda t: [unit("A1.4", "cav", 0, 0, width=30),
                                  unit("E1.1", "inf", 0, 150, spear=True, bearing=180.0)])
check("spear front target without blockers: the side approach is kept", on["A1.4"][0] == "move" and
      abs(on["A1.4"][1]) >= 60 and ex.status["A1.4"].startswith("PA1: goes round to the side"), (on["A1.4"], ex.status))
o, _ = run(True, [att("A1.7", "E1.1")], lambda t: [unit("A1.7", "ranged", 0, 0), unit("A1.3", "inf", 0, 150),
                                                   unit("E1.1", "inf", 0, 300)])
check("missile foot attack is not detoured (it shoots over own units)", o["A1.7"][0] == "attack", o["A1.7"])
o, _ = run(True, [mv("A1.7", 0, 0)], lambda t: [unit("A1.7", "ranged", 0, 300), unit("A1.3", "inf", 0, 150)] + LINE)
o2, _ = run(True, [mv("A1.7", 0, 0)], lambda t: [unit("A1.7", "ranged", 0, 300), unit("E1.3", "inf", 0, 150)])
check("missile foot falling back passes through its own line (straight to the slot); an enemy is still gone round",
      is_slot(o["A1.7"], 0.0, 0.0) and o2["A1.7"][0] == "move" and abs(o2["A1.7"][1]) >= 60, (o["A1.7"], o2["A1.7"]))
o, ex = run(True, [att("A1.4", "E1.1", attack_from="flank")],
            lambda t: [unit("A1.4", "cav", -200, 0, width=30), unit("A1.3", "inf", -100, 150),
                       unit("E1.1", "inf", 0, 300)])
check("attack_from run-up to the flank point goes round a unit on the way", o["A1.4"][0] == "move" and
      ex.status["A1.4"].startswith("PA1: goes round A1.3"), (o["A1.4"], ex.status.get("A1.4")))

# --- J. tactician field flag, cost per tick
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
tac = T.Tactician(DB)
tac.anchor, tac.face, tac.plan = (0.0, -40.0), (0.0, 300.0), {"intent": "x", "posture": "defend"}
tac.roles, tac.phase, tac.phase_since, tac.game_dir = {"A1.2": "line1"}, "battle", 0, None
tac.gabil.avail, tac.gabil.known = {}, True
fst = scene(5, [dict(unit("A1.2", "inf", 0, 0), type="Rom_Hastati_Early_Allied"),
                dict(unit("E1.1", "inf", 0, 300), type="Rom_Hastati_Early_Allied")], extra={})
tac.step(fst)
own = [unit("A1.%d" % (k + 2), "inf", -400 + 20 * k, 0) for k in range(40)]
foe = [unit("E1.%d" % (k + 1), "inf", -400 + 20 * k, 500) for k in range(40)]
big = [att(u["id"], "E1.%d" % (k + 1), run_=False) for k, u in enumerate(own)]
blk = [unit("A1.%d" % (k + 50), "inf", -380 + 80 * k, 250) for k in range(10)]
t0 = time.perf_counter()
o, _ = run(True, big, lambda t: own + foe + blk, ticks=tuple(range(1, 11)))
ms = (time.perf_counter() - t0) * 100.0
check("tactician field branch sets the field flag; 90 units cost under 50 ms a tick", fst.get("pa1_field") is True and
      ms < 50.0, (fst.get("pa1_field"), round(ms, 1)))

# --- K. fix 18.11. (owner): own units are crossed while every enemy is over PA1_CROSS_M (90 m) from mover and unit
PA.PA1_CROSS_M = CROSS
far, exf = run(True, GM, mk_a)   # enemy 450 m from the own unit A1.3
near, exn = run(True, GM, lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", 0, 150),
                                     unit("E1.1", "inf", 60, 200)])   # enemy 78 m from A1.3
onu, exo = run(True, GM, lambda t: mk_a(t) + [unit("A1.4", "inf", 10, 290)])   # own A1.4 10 m from the slot
check("crossing: own unit with every enemy over 90 m: straight to the slot; an enemy within 90 m: round it; the slot "
      "on an own unit (under 30 m): round it as before (pass through, never end on top)",
      is_slot(far["A1.2"]) and near["A1.2"][0] == "move" and exn.status["A1.2"].startswith("PA1: goes round A1.3") and
      not is_slot(onu["A1.2"]) and exo.status["A1.2"].startswith("PA1: goes round A1.3"),
      (far["A1.2"], near["A1.2"], exn.status.get("A1.2"), onu["A1.2"], exo.status.get("A1.2")))
ZK = {1: (400.0, 400.0), 2: (86.0, 150.0), 3: (86.0, 150.0), 4: (66.0, 150.0)}   # enemy beside A1.3 at (0, 150)


def mk_k(t):
    return [unit("A1.2", "inf", 0, 0), unit("A1.3", "inf", 0, 150), unit("E1.1", "inf", ZK[t][0], ZK[t][1])]


kept, _ = run(True, GM, mk_k, ticks=(1, 2))
fresh, _ = run(True, GM, mk_k, ticks=(2,))
lost, _ = run(True, GM, mk_k, ticks=(1, 2, 3, 4))
BK = lambda zx: [{"id": "A1.3", "x": 0.0, "z": 150.0, "own": True}, {"id": "E1.1", "x": zx, "z": 150.0, "own": False}]
MK = {}
lk = [PA._crossable(MK, "A1.2", (0.0, 0.0), BK(zx), key) for zx, key in ((400.0, ("E9", "a")), (86.0, ("E9", "a")),
                                                                         (86.0, ("E9", "b")))]
check("latch: a unit being crossed stays crossed at 86 m, seen fresh at 86 m it blocks; under 70 m it blocks; a new "
      "order ends the latch", is_slot(kept["A1.2"]) and not is_slot(fresh["A1.2"]) and not is_slot(lost["A1.2"]) and
      lk == [{"A1.3"}, {"A1.3"}, set()], (kept["A1.2"], fresh["A1.2"], lost["A1.2"], lk))

print("\n%d checks, %d failed" % (26, len(fails)))
raise SystemExit(len(fails))
