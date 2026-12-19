"""test_twai_rch1.py - RCH1 (owner 18.12.): a rider that pulled out of a melee waits for the charge bonus to recharge
(twai_game.CHARGE_RECHARGE_S, Attila 30 s) before it gets a new charge order (twai_recharge.py; hooks in
twai_exec.Executor.cycle_order, twai_cavcycle F5, twai_streetcav, twai_genrear).
Full-step scenes: the real Executor (and F5 + Executor), a rider that fights, pulls out at t, reaches its out point and
must not charge before t + 30 s. The game constant is set through a stub on twai_recharge._GAME, so this file is the same
in the Attila and the Rome II repo (Rome II: no constant, no wait). Start: python twai_dev\\tests\\test_twai_rch1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_cavcycle as CC
import twai_exec as X
import twai_exitpoint as EP
import twai_genplus as GNP
import twai_genrear as GR3
import twai_recharge as RCH
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
T.F5_ON = True
GNP.GN1_ON = False
fails = []
_GAME0 = RCH._GAME


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:500]))
    if not ok:
        fails.append(name)


class Game:
    """Stub for twai_game: CHARGE_RECHARGE_S set (Attila) or absent (Rome II)."""
    def __init__(self, s=None):
        if s is not None:
            self.CHARGE_RECHARGE_S = s


class setting:
    """with setting(const=30, on=True): the game constant and the RCH1 switch; restored afterwards."""
    def __init__(self, const=30, on=True):
        self.const, self.on = const, on

    def __enter__(self):
        self.old = (RCH._GAME, RCH.RCH1_ON)
        RCH._GAME, RCH.RCH1_ON = Game(self.const), self.on

    def __exit__(self, *exc):
        RCH._GAME, RCH.RCH1_ON = self.old


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("MERC_Sam_Hired_Riders", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.7": ("Gre_Bronze_Shield_Pike", "inf")}


def unit(uid, x, z, men=150, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


SPEED, T0 = 10.0, 300


def step_to(p, q, step, stop=0.0):
    d = math.dist(p, q)
    if d <= stop + 1e-9:
        return list(p)
    k = min(step, d - stop) / d
    return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k]


def scene(ticks, f5, start=(0.0, 8.0), enemy=(0.0, 14.0), extra=None):
    """The rider A1.5 (hammer cavalry) attacks the foot E1.2; own foot A1.2 behind. Each tick: F5 (when f5) on the
    group, the executor step, the rider moves by its last order (10 m/s). Returns (trace, logs, executor, tactician).
    A trace row: (tick, x, z, order, status, group name, group task, group target)."""
    logs = []
    tac = tactician(logs)
    ex = X.Executor()
    rider, last, speeds, trace = list(start), None, None, []
    for k in range(ticks):
        tick = T0 + k
        us = [unit("A1.1", 0, -220), unit("A1.2", 0, -150), unit("A1.5", rider[0], rider[1]),
              unit("E1.2", enemy[0], enemy[1])] + (extra(tick, rider) if extra else [])
        st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
              "pa1_field": True}
        if speeds is None:
            speeds = tac.speed_table(st)
        groups = [{"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True,
                   "on_target_lost": "nearest"}]
        tac.notes = {}
        if f5:
            CC.apply(tac, st, groups, tac.foes(st))
        ex.set_plan({"groups": groups, "speeds": speeds}, st)
        o = ex.step(st).get("A1.5")
        if o is not None:
            last = o
        if last is not None and last[0] == "move":
            rider = step_to(rider, (last[1], last[2]), SPEED)
        elif last is not None and last[0] == "attack" and last[1] == "E1.2":
            rider = step_to(rider, enemy, SPEED, 6.0)
        g = groups[0]
        trace.append((tick, round(rider[0], 1), round(rider[1], 1), None if o is None else tuple(o[:3]),
                      ex.status.get("A1.5"), g["name"], g.get("task"), g.get("target")))
    return trace, logs, ex, tac


def attacks(trace, a, b):
    """The ticks in [a, b] on which the rider's order is an attack on E1.2."""
    return [r[0] for r in trace if a <= r[0] <= b and r[3] is not None and r[3][0] == "attack"]


def first_out(trace):
    return next((r[0] for r in trace if r[3] is not None and r[3][0] == "move"), None)


# ---------------------------------------------------------------- 1. the helper
print("--- 1. twai_recharge")
with setting(30):
    check("1 ready(): no left time (a rider that never was in a melee) or a clock that went back is ready",
          RCH.ready(None, 100) is True and RCH.ready(500, 20) is True)
    check("2 ready(): 29 s after leaving not, 30 s after leaving yes", RCH.ready(100, 129) is False
          and RCH.ready(100, 130) is True)
    check("3 wait_left counts down and is 0 when ready", RCH.wait_left(100, 110) == 20 and RCH.wait_left(100, 130) == 0)
with setting(None):
    absent = (RCH.active(), RCH.ready(100, 101), RCH.seconds())
with setting(30, on=False):
    swoff = (RCH.active(), RCH.ready(100, 101))
check("4 constant absent (Rome II) or switch off: active() False and ready() always True",
      absent == (False, True, None) and swoff == (False, True), (absent, swoff))
if _GAME0 is not None:   # Attila: the real constant
    check("5 Attila: twai_game.CHARGE_RECHARGE_S is 30 and the switch is on", _GAME0.CHARGE_RECHARGE_S == 30
          and RCH.RCH1_ON is True and RCH.seconds() == 30.0, getattr(_GAME0, "CHARGE_RECHARGE_S", None))
else:   # Rome II: no twai_game.py, the default is today's behaviour
    check("5 Rome II: no twai_game constant, no wait", RCH.seconds() is None and RCH.active() is False)
with setting(30):
    class Own:
        pass
    o = Own()
    RCH.queue(o, "A1.5", 100, 110, "at its out point")
    RCH.queue(o, "A1.5", 100, 111, "at its out point")
    RCH.queue(o, "A1.5", 140, 150, "at its out point")
    lines = RCH.drain(o)
    check("6 queue(): one RCH1 line per unit and hold, drain() empties it", len(lines) == 2
          and all(x.startswith("RCH1: A1.5 holds back") for x in lines) and RCH.drain(o) == [], lines)

# ---------------------------------------------------------------- 2. the executor cycle (full step)
print("--- 2. executor cycle: pull out at t, out point at t+10, no charge before t+30")
with setting(30):
    tr, logs, ex, tac = scene(70, False)
t_out = first_out(tr)
reach = next((r[0] for r in tr if r[0] > t_out and r[4] and r[4].startswith("waits")), None)
check("7 the rider pulls out of the melee (executor cycle, CYCLE_MELEE 8 s) at t=%s" % t_out, t_out == T0 + 8, t_out)
check("8 it reaches its out point 7 to 12 s later and waits there (move order kept, status 'waits ...')",
      reach is not None and 7 <= reach - t_out <= 12 and all(
          r[3] is not None and r[3][0] == "move" or r[3] is None for r in tr if reach <= r[0] < t_out + 30), (t_out, reach))
check("9 no attack order from t+1 to t+29", attacks(tr, t_out + 1, t_out + 29) == [],
      attacks(tr, t_out + 1, t_out + 29))
check("10 the charge order comes at t+30 (the charge bonus is back)", attacks(tr, t_out + 30, t_out + 31)[:1] == [t_out + 30],
      attacks(tr, t_out + 25, t_out + 40))
with setting(30):
    _t1, _l1, ex1, _tc = scene(45, False)   # one hold only
rx = RCH.drain(ex1)
check("11 exactly one RCH1 line for the hold (queued for the Commander)", len(rx) == 1 and rx[0].startswith("RCH1: A1.5")
      and "out point" in rx[0], rx)
with setting(None):
    old, _l, _e, _t = scene(70, False)
check("12 constant absent (Rome II): it charges again as soon as the out point is reached (old rule)",
      old[0][0] == T0 and attacks(old, t_out + 1, t_out + 15) != [] and attacks(old, t_out + 1, t_out + 15)[0] - t_out <= 15,
      attacks(old, t_out + 1, t_out + 20))
with setting(30, on=False):
    off, _l, _e, _t = scene(70, False)
check("13 switch off: the same orders as without the constant", off == old, [r for r, s in zip(off, old) if r != s][:2])
with setting(30):
    early, _l, _e, _t = scene(30, False, start=(0.0, -60.0), enemy=(0.0, 14.0))
check("14 the first charge of a rider that never was in a melee is not held (attack at once)",
      early[0][3] is not None and early[0][3][0] == "attack", early[0])


def cav_extra(at):
    def f(tick, rider):
        return [unit("E1.3", rider[0] + 25.0, rider[1] + 10.0)] if tick >= at else [unit("E1.3", 500, -300)]
    return f


with setting(30):
    esc, _l, _e, _t = scene(70, False, extra=cav_extra(t_out + 14))
hold_before = [r for r in esc if t_out + 10 <= r[0] < t_out + 14]
after = esc[14 + 8:14 + 11]   # the rows from t+14 on (rows start at tick T0, the pull out is at T0 + 8)
check("15 escape first: a faster enemy rider close to the waiting rider ends the wait (Z15b clears the cycle, no hold)",
      hold_before and all(r[4].startswith("waits") for r in hold_before)
      and all(not r[4].startswith("waits") and r[3] != ("move", 0.0, -86.0, "run")[:3] for r in after), after)

# ---------------------------------------------------------------- 3. F5 + executor (full step)
print("--- 3. F5 (twai_cavcycle) + executor: the F5 out waits for the recharge")
with setting(30):
    f5, f5logs, _e, _t = scene(80, True)
f_out = next((r[0] for r in f5 if r[5].startswith("F5 out")), None)
check("16 F5 pulls the rider out (15 s in contact) and leads it (group 'F5 out', move)", f_out is not None
      and any("F5: A1.5 pulls out" in x for x in f5logs), f_out)
led = [r[0] for r in f5 if r[0] >= f_out and r[5].startswith("F5 out")]
check("17 F5 leads it out and keeps it at the out point from t to t+29 (no attack group)",
      led[:30] == list(range(f_out, f_out + 30)) and attacks(f5, f_out, f_out + 29) == [], (f_out, led[:3], led[28:32]))
check("18 the Hammer attack group is back at t+30 and the rider charges (F5 'rides in again after 30 s out')",
      f5[f_out + 30 - T0][5].startswith("Hammer") and attacks(f5, f_out + 30, f_out + 31) != []
      and any("F5: A1.5 rides in again after 30 s out" in x for x in f5logs), (f5[f_out + 30 - T0], f5logs[-3:]))
check("19 one RCH1 line per hold (F5 out point), logged by F5",
      len([x for x in f5logs if x.startswith("RCH1: A1.5") and "F5 out point" in x]) >= 1
      and len([x for x in f5logs if x.startswith("RCH1: A1.5") and "F5 out point" in x]) == len(
          [x for x in f5logs if x.startswith("F5: A1.5 pulls out")]), [x for x in f5logs if "RCH1" in x])
with setting(None):
    f5old, f5oldlogs, _e, _t = scene(80, True)
fo = next((r[0] for r in f5old if r[5].startswith("F5 out")), None)
check("20 constant absent (Rome II): F5 rides in again 7 s after the pull out (old rule), no RCH1 line",
      fo == f_out and f5old[fo + 8 - T0][5].startswith("Hammer") and not any("RCH1" in x for x in f5oldlogs),
      (fo, f5old[fo + 8 - T0][5]))
with setting(30, on=False):
    f5off, _l, _e, _t = scene(80, True)
check("21 switch off: F5 and executor give the same orders as without the constant", f5off == f5old)


def cav_close(at):
    def f(tick, rider):
        return [unit("E1.3", rider[0] + 20.0, rider[1] - 10.0)] if tick >= at else [unit("E1.3", 500, -300)]
    return f


with setting(30):
    fe, felogs, _e, _t = scene(60, True, extra=cav_close(f_out + 12))
check("22 escape first: enemy cavalry closing on the waiting rider ends the F5 hold (counter-charge, no wait)",
      fe[f_out + 12 - T0 + 1][5] != "F5 out A1.5" and fe[f_out + 12 - T0 + 1][6] == "attack", fe[f_out + 12 - T0:f_out + 14 - T0])

# ---------------------------------------------------------------- 4. GEN3 (general strike cycle)
print("--- 4. GEN3: the pause at the out point goes on until the recharge is over")
EP0, EP.ARB7C_MODE = EP.ARB7C_MODE, "off"
PATH = [(0, -70), (60, -20), (70, 20), (60, 28), (40, 26), (22, 25)]   # ticks 10 .. 15, contact at tick 15


def gscene(tick, gen):
    us = [unit("A1.1", gen[0], gen[1]), unit("A1.2", 0, 0), unit("A1.3", 70, 0), unit("A1.4", 0, -60),
          unit("E1.7", 0, 22)]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def gcall(t, tick, gen):
    st = gscene(tick, gen)
    t.observe(st)
    t.kick.clear()
    g = st["by_id"]["A1.1"]
    return GR3.target(t, st, g, t.foes(st), t.own(st))


def gen_run(const, on=True):
    glogs = []
    with setting(const, on):
        t = tactician(glogs)
        r = None
        for k, p in enumerate(PATH):
            r = gcall(t, 10 + k, p)
        for k in range(16, 26):
            r = gcall(t, k, (22, 25))   # strike over at tick 25, he rides out
        j = GR3.job(t)
        m = t.__dict__["gen3"]
        to = m["out"]["to"] if m.get("out") else (22, 25)
        res = {}
        for k in range(26, 70):
            res[k] = gcall(t, k, to)
    return res, glogs, m


res30, glogs30, m30 = gen_run(30)
strikes30 = [k for k, r in res30.items() if isinstance(r, dict)]
check("23 GEN3: the strike ended at tick 25; the pause lasts until 30 s after it (no strike before tick 55)",
      m30.get("left") == 25 and all(res30[k] is GR3.PASS for k in range(31, 55)) and strikes30[:1] == [55],
      (m30.get("left"), strikes30[:3]))
resold, glogsold, mold = gen_run(None)
strikesold = [k for k, r in resold.items() if isinstance(r, dict)]
check("24 GEN3, constant absent: the old 10 s pause (strike again 10 s after reaching the out point)",
      strikesold[:1] and strikesold[0] < 55 and not any("RCH1" in x for x in glogsold), (strikesold[:3]))
check("25 GEN3 holds are logged once ('RCH1: A1.1 ... GEN3 pause')",
      len([x for x in glogs30 if x.startswith("RCH1: A1.1")]) == 1, [x for x in glogs30 if "RCH1" in x])
EP.ARB7C_MODE = EP0

with setting(30):
    pass
RCH._GAME = _GAME0

if fails:
    print("RESULT rch1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT rch1: OK (0 errors)")
