"""test_twai_pu2_engine.py - PU2 fix 15.12. (b): a rider (cavalry or the general) that runs after ROUTING enemies on its
own (the game engine pursues after a won melee, no TWAI order) gets an order again while the battle is not hopeless for
the player (twai_pursuit2.engine_step, hook in twai_general2.Commander.tick). Also: chase_ok runs once per tick from there.
Signs (state only, the bridge sends no per-unit target): speed, heading at a router, no standing enemy near, the order
neither names a router nor leads where the rider goes. Set TWAI_PU2E_OFF=1: the guards must FAIL then.
Start: python twai_dev/tests/test_twai_pu2_engine.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_exec as X
import twai_pursuit2 as P2
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
OFF = os.environ.get("TWAI_PU2E_OFF") == "1"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


DEFAULT_ON = P2.PU2_ENGINE_REORDER_ON   # the shipped default
SAVE = (P2.PU2_ENGINE_REORDER_ON, P2.PU2_PLAYER_HOPELESS_ON)
P2.PU2_ENGINE_REORDER_ON = not OFF
P2.PU2_PLAYER_HOPELESS_ON = True

P = "Rom_Principes_Early_Allied"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (P, "inf"), "A1.4": ("Rom_Equites", "cav"),
         "A1.5": ("Rom_Equites", "cav"), "E1.2": (P, "inf"), "E1.3": (P, "inf"), "E1.4": (P, "inf")}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0, "men": 100,
         "routing": False, "moving": True, "visible": True, "ammo": None, "general": uid == "A1.1", "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None):
    kw = kw or {}
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


SLOT = ("move", -200.0, 0.0, "walk")   # the order of the rider: its slot far to the left
RT = {"E1.3": {"routing": True, "men": 60}}


def run(n=10, rider="A1.4", order=SLOT, speed=10.0, gap=60.0, gate_open=False, foes=None, kw=None, mod=None, last=True,
        listed=True, first=0, ex=None, t=None, lg=None):
    """The rider runs along +z at `speed` m/s with a router `gap` m ahead; each tick: engine_step then the executor's lines.
    Returns (t, ex, lg, fired ticks, orders of the last tick)."""
    lg = [] if lg is None else lg
    t = t or T.Tactician(DB, log=lg.append)
    ex = ex or X.Executor()
    if gate_open:
        t.__dict__["_pu2"] = {"tick": None, "job": {}, "err": False,
                              "ph": {"tick": None, "open": True, "t6": None, "lost": {}, "said": None}}
    if mod:
        mod(t)
    fired, got = [], None
    for k in range(first, first + n):
        pos = {rider: (0, speed * k), "E1.3": (0, speed * k + gap)}
        pos.update(foes or {})
        st = scene(k, pos, dict(RT, **(kw or {})))
        o = {rider: order} if listed and order is not None else {}
        if order is not None and last and k == first:
            ex.last[rider] = order
        o = P2.engine_step(t, ex, st, o)
        lines = [l for l in ex.order_lines(st, o) if l.startswith("o=" + rider)]
        if lines and k > first:
            fired.append(k)
            got = o.get(rider)   # the order that went out again
    return t, ex, lg, fired, got


def eng(lg):
    return [x for x in lg if "on its own (engine)" in x]


print("--- 1. the rider runs after a router on its own")
t, ex, lg, fired, o = run(10)
check("1 slot order far to the left, the rider rides after the router (10 m/s, 60 m ahead): the order goes out again once "
      "the signs held for 2 s (not before tick 3), as the same order", bool(fired) and fired[0] in (4, 5) and o == SLOT, (fired, o))
check("2 log line 'PU2: A1.4 ran after routing E1.3 on its own (engine): new order move to (-200, 0)'",
      eng(lg) == ["PU2: A1.4 ran after routing E1.3 on its own (engine): new order move to (-200, 0)"], eng(lg))
t, ex, lg, fired, o = run(10, gate_open=True)
check("3 gate open (the player is hopeless): no new order, no log", not fired and not eng(lg), (fired, eng(lg)))
t, ex, lg, fired, o = run(10, foes={"E1.2": (30, 50)})
check("4 a standing enemy within 60 m of the rider (it fights a non-router): untouched", not fired and not eng(lg), (fired, eng(lg)))
t, ex, lg, fired, o = run(10, foes={"E1.2": (300, 150)})
check("5 a standing enemy far away does not matter: the rider is re-ordered", bool(fired), fired)
exp = X.Executor()
exp.mem["A1.4"] = {"group": {"name": "Pursuit E1.3", "task": "attack", "target": "E1.3", "pursue": True}}
t, ex, lg, fired, o = run(10, order=("attack", "E1.3", "run"), ex=exp)
check("6 our own pursue group names the router (F3, hammer pursuit, PU2): untouched", not fired and not eng(lg), (fired, eng(lg)))
t, ex, lg, fired, o = run(10, order=("move", 0.0, 900.0, "run"))
check("7 the rider goes where it was told (slot ahead of it): untouched", not fired, fired)
t, ex, lg, fired, o = run(10, order=("attack", "E1.2", "melee"), foes={"E1.2": (-300, 20)})
check("8 order attack on a far standing enemy, the rider runs to a router instead: the attack goes out again",
      bool(fired) and o == ("attack", "E1.2", "melee"), (fired, o))

print("--- 2. rate limit, rider kinds, thresholds")
t, ex, lg, fired, o = run(30)
check("9 rate limit: in 30 ticks a rider that keeps running gets the order at most every 6 s, the log at most every 10 s",
      len(fired) >= 3 and all(b - a >= P2.PU2E_GAP_S for a, b in zip(fired, fired[1:])) and 2 <= len(eng(lg)) <= 3, (fired, len(eng(lg))))
t, ex, lg, fired, o = run(10, rider="A1.1")
check("10 the general's unit is covered", bool(fired) and eng(lg) and eng(lg)[0].startswith("PU2: A1.1 ran after"), (fired, eng(lg)))
t, ex, lg, fired, o = run(10, rider="A1.2")
check("11 a foot unit that is no general is no rider: untouched", not fired, fired)
t, ex, lg, fired, o = run(10, speed=3.0)
check("12 slow (3 m/s, a melee shuffle): untouched", not fired, fired)
t, ex, lg, fired, o = run(10, gap=140.0)
check("13 the router 140 m ahead (over PU2E_NEAR_M 100 m): untouched", not fired, fired)
t, ex, lg, fired, o = run(10, kw={"E1.3": {"routing": False}})
check("14 the same enemy NOT routing (a normal fight or advance): untouched", not fired and not eng(lg), (fired, eng(lg)))
t, ex, lg, fired, o = run(10, order=("release",))
f15 = fired
t, ex, lg, fired, o = run(10, order=("keep",), last=False)
f18 = fired
t, ex, lg, fired, o = run(10, mod=lambda tt: tt.__dict__.update(hands_off={"A1.4"}))
check("15 untouched: release (the game AI has it on purpose), keep (another module has the unit), a hands_off unit "
      "(withdraw, planner); no error line", not f15 and not f18 and not fired and not any("rror" in x for x in lg), (f15, f18, fired))
t, ex, lg, fired, o = run(10, order=("attack", "E1.3", "melee"))
check("16 stale attack on the router that routed (no pursue group): repeating it would go on with the chase, so a hold at "
      "the place it came from, kept for 6 s against the group's attack that comes again each tick", len(fired) == 1 and o is not None and o[0] == "halt" and "new order hold at" in " ".join(eng(lg)), (fired, o, eng(lg)))
t, ex, lg, fired, o = run(10, order=("attack", "E1.2", "melee"), foes={"E1.2": (-300, 20)}, kw={"E1.2": {"visible": False}})
check("16b attack on a HIDDEN standing enemy (not in the visible list): not 'gone', the attack goes out again, no hold at home",
      bool(fired) and o == ("attack", "E1.2", "melee") and "hold at" not in " ".join(eng(lg)), (fired, o, eng(lg)))

print("--- 3. no group order, keep, memory")
t, ex, lg, fired, o = run(10, order=None, listed=False)
hold = o
check("17 no order at all (not in the orders, none sent): a hold at the place it came from (its position before the chase)",
      hold is not None and hold[0] == "halt" and hold[1] == 0.0 and hold[2] <= 25.0 and "new order hold at (0," in " ".join(eng(lg)), (hold, eng(lg)))
t, ex, lg, fired, o = run(10, order=("keep",), last=False)
check("18 keep (another module has the unit): untouched, no error", not fired and not eng(lg) and not any("rror" in x for x in lg),
      (fired, lg[:2]))
ex2 = X.Executor()
ex2.last["A1.4"] = SLOT
t, ex, lg, fired, o = run(10, order=None, listed=False, last=False, ex=ex2)
check("19 no order this tick but one sent before (the group's job): that order is repeated", bool(fired) and o == SLOT, (fired, o))

print("--- 4. chase_ok runs every tick")
FH6 = {"own": {"fight": 95, "rout": 0.0, "rout_full": 0.0, "dead": 5, "free": 95, "body": 50.0, "coh": 60.0, "general": True,
               "general_had": True, "power": 95.0},
       "foe": {"fight": 20, "rout": 20.0, "rout_full": 0.0, "dead": 60, "free": 20, "body": 50.0, "coh": 60.0,
               "general": True, "general_had": True, "power": 20.0},
       "balance": 80.0, "rate_own": 0.0, "rate_foe": 0.0, "trend": 0.0}
HIST = [(-100, 100.0, 100.0, 50.0)]


def clocks(every):
    tt = T.Tactician(DB, log=[].append)
    exx = X.Executor()
    res = []
    for k in range(0, 21):
        tt.verdict.ind, tt.verdict.hist, tt.verdict.contact_ok = json.loads(json.dumps(FH6)), list(HIST), True
        st = scene(k, {"A1.2": (0, 0), "E1.2": (0, 500)})
        if every or k in (0, 20):
            P2.engine_step(tt, exx, st, {})
        res.append((tt.__dict__.get("_pu2") or {}).get("ph", {}).get("open"))
    return tt, res


tt, res = clocks(True)
check("20 chase_ok from engine_step every tick, 20 s, no router anywhere: the player's H6 clock runs on, the gate opens at 15 s "
      "(VD.HOLD_S), not before", res[14] is False and res[15] is True and tt.__dict__["_pu2"]["ph"]["tick"] == 20, res)
tt, res = clocks(False)
check("21 nobody asks between tick 0 and 20 (the old case): the clock restarts after the gap, the gate stays closed",
      res[20] is False, res[20])

print("--- 5. switch, hook, names")
P2.PU2_ENGINE_REORDER_ON = False
t, ex, lg, fired, o = run(10)
check("22 switch off: no new order, no log (chase_ok still runs: the 'ph' state exists)",
      not fired and not eng(lg) and "ph" in (t.__dict__.get("_pu2") or {}), (fired, eng(lg)))
P2.PU2_ENGINE_REORDER_ON = not OFF
src = open(os.path.join(MOD_CODE, "twai_general2.py"), encoding="utf-8", errors="replace").read()
n_files = sum(1 for fn in os.listdir(MOD_CODE) if fn.endswith(".py")
              and "PU2_ENGINE_REORDER_ON" in open(os.path.join(MOD_CODE, fn), encoding="utf-8", errors="replace").read())
n_say = [fn for fn in os.listdir(MOD_CODE) if fn.endswith(".py") and "on its own (engine)" in open(
    os.path.join(MOD_CODE, fn), encoding="utf-8", errors="replace").read()]
check("23 the commander calls engine_step once per tick before the executor writes lines; default ON; the switch name is in "
      "twai_pursuit2 only and the log text is written there only",
      src.count("PU2E.engine_step(") == 1 and src.index("PU2E.engine_step(") < src.index("self.ex.order_lines(") and DEFAULT_ON is True
      and n_files == 1 and n_say == ["twai_pursuit2.py"], (src.count("PU2E.engine_step("), DEFAULT_ON, n_files, n_say))

print("--- 6. FULL STEP guard (KNOWN_FIXES: the engine rode a rider after routers, order never repeated)")
FS = {"A1.1": (60.0, -120.0), "A1.2": (-150.0, -20.0), "A1.4": (-100.0, 60.0), "E1.4": (60.0, -60.0),
      "E1.3": (-80.0, 150.0), "E1.2": (-150.0, 0.0)}
FKW = {"E1.4": {"routing": True}, "E1.3": {"routing": True}}


def full(n=12):
    lgx = []
    tx = T.Tactician(DB, log=lgx.append)
    tx.anchor, tx.face = (20.0, -60.0), (20.0, 300.0)
    tx.plan = {"intent": "x", "posture": "attack"}
    tx.roles = {"A1.1": "general", "A1.2": "line1", "A1.4": "hammer_left"}
    tx.phase, tx.phase_since, tx.step_since = "engage", 0, 0
    tx.battle = {"kind": "field", "ai": "attacker"}
    tx.init_men = {"A1.1": 100, "A1.2": 100, "A1.4": 100}
    exx = X.Executor()
    lines_all, held = [], []
    for k in range(n):
        pos = dict(FS)
        pos["A1.4"] = (-100.0 + 0.0, 60.0 + 9.0 * k)   # the engine rides A1.4 north toward the router E1.3 (80 m, 90 m ahead)
        pos["E1.3"] = (-100.0, 150.0 + 9.0 * k)
        st = scene(300 + k, pos, FKW)
        plan, _ab = tx.step(st, exx.status)
        if plan:
            exx.set_plan(plan, st)
        orders = exx.step(st)
        orders = P2.engine_step(tx, exx, st, orders)
        lines = [l for l in exx.order_lines(st, orders) if l.startswith("o=A1.4,")]
        lines_all.append(lines)
        held.append(orders.get("A1.4"))
    return tx, lines_all, held, lgx


tx, lines_all, held, lgx = full()
sent = [i for i, l in enumerate(lines_all) if l]
repeats = [i for i in sent if i >= 4]   # the first sends come from the plan itself, later ones are the re-order
check("24 full step (Tactician.step, Executor, engine_step), gate closed: a rider whose group job does not lead to the router "
      "but is carried to it gets its job again (an 'engine' log line and an order line after the plan line)",
      bool(eng(lgx)) and bool(repeats) and not any("rror" in x for x in lgx),
      ([ (i, l) for i, l in enumerate(lines_all) if l], eng(lgx), held[:3], [x for x in lgx if "rror" in x][:2]))
txo, lines_o, held_o, lg_o = full()
txo.__dict__["_pu2"] = None
check("25 same run is deterministic (guard against state leaking between runs)", [bool(x) for x in lines_o] == [bool(x) for x in lines_all],
      (lines_o, lines_all))

P2.PU2_ENGINE_REORDER_ON, P2.PU2_PLAYER_HOPELESS_ON = SAVE


# PU2 fix 15.12. (c) (owner): the drift resend (E503R) no longer counts a ROUTING enemy as melee for a rider or the
# general while chases are closed, so a rider the game sends after routers gets its unchanged order again.
def drift(rider="A1.4", closed=True, rout=True, kind=None, on=True):
    keep = X.EXE_DRIFT_ROUT_ON
    X.EXE_DRIFT_ROUT_ON = on
    try:
        ex = X.Executor()
        ex.pu2_closed = closed
        kw = {"E1.3": {"routing": rout}}
        if kind:
            kw[rider] = {"kind": kind, "general": False}
        ex.order_lines(scene(1, {rider: (-200, 0), "E1.3": (300, 300)}, kw), {rider: SLOT})   # order sent once
        ex.order_lines(scene(2, {rider: (-199, 0), "E1.3": (300, 300)}, kw), {rider: SLOT})   # drift record at the slot
        out = ex.order_lines(scene(9, {rider: (-100, 0), "E1.3": (-92, 0)}, kw), {rider: SLOT})   # 100 m off, router 8 m
        return any(ln.startswith("o=" + rider + ",") for ln in out)
    finally:
        X.EXE_DRIFT_ROUT_ON = keep


check("25c gate closed: a rider 100 m off its slot next to a routing enemy gets its order again (drift resend)",
      drift() is True)
check("26c gate closed: the general (A1.1) next to a routing enemy gets his order again", drift("A1.1") is True)
check("27c gate open (chases allowed): a routing enemy close by still counts as melee, no resend",
      drift(closed=False) is False)
check("28c a NON-routing enemy 8 m away still counts as melee, no resend", drift(rout=False) is False)
check("29c foot units keep the old rule (a routing enemy close by counts as melee)",
      drift("A1.2", kind="inf") is False)
check("30c switch EXE_DRIFT_ROUT_ON off: no resend (state before)", drift(on=False) is False)
print("PU2 engine: %d checks, %d fails" % (N[0], len(fails)))
raise SystemExit(len(fails))
