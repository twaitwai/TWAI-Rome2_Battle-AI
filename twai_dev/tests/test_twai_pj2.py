"""test_twai_pj2.py - PJ2: pila and javelins at any enemy in range (twai_pilanow.py, hooks in twai_exec.Executor.step,
twai_general2.Commander.tick and twai_throwfirst.ThrowFirst.stalled). Synthetic field states (kind, ammo, range as the
bridge reports them, no unit keys). Start: python twai_dev/tests/test_twai_pj2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)

import twai_exec as X
import twai_pilanow as PN
import twai_throwfirst as TF

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, ammo=None, rng=85.0, width=26.0):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 120, "routing": False, "moving": False,
            "visible": True, "ammo": ammo, "general": False, "width": width, "hidden": False, "under_fire": False,
            "range": rng if ammo else 0.0, "idle": False, "ctl": True, "spear": False}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True,
            "phase": "battle"}


def lines_of(lines, uid):
    return [l for l in lines if l.startswith("o=%s," % uid)]


logs = []


def march(ticks, plan):
    """ticks: list of (enemy x, enemy z, ammo); one own pila unit A1.2 at (0, -100). Returns (executor, lines)."""
    ex = X.Executor()
    out = []
    for i, (ex_, ez, am) in enumerate(ticks):
        st = scene(1 + i, [unit("A1.2", "inf", 0, -100, am), unit("E1.1", "inf", ex_, ez)])
        if i == 0:
            ex.set_plan(plan, st)
            ex.pj2.log = logs.append
        out.append(ex.order_lines(st, ex.step(st)))
    return ex, out


MOVE = {"intent": "x", "groups": [{"name": "Line 1", "units": ["A1.2"], "task": "move", "to": [0, 0],
                                   "shape": "line"}]}
HOLD = {"intent": "x", "groups": [{"name": "Line 1", "units": ["A1.2"], "task": "halt"}]}

# --- 1. marching line unit: throws when an enemy enters range, back to its march when out of range or spent
PN.PJ2_ON = True
ex, out = march([(70, 150, 120.0), (70, -60, 120.0), (70, -60, 120.0), (70, 150, 110.0), (70, -60, 100.0),
                 (70, -60, 0.0)], MOVE)
check("marching unit out of range keeps marching", [l.split(",")[1] for l in lines_of(out[0], "A1.2")] == ["move"],
      out[0])
check("enemy enters range: fire attack at once", lines_of(out[1], "A1.2") == ["o=A1.2,attack,E1.1,fire"], out[1])
check("start log once per unit and target",
      [l for l in logs if "throws at" in l] == ["PJ2: A1.2 throws at E1.1 (81 m, in range) while marching to its slot"],
      logs)
check("enemy leaves range: the march order goes out again",
      [l.split(",")[1] for l in lines_of(out[3], "A1.2")] == ["move"] and
      any("stops throwing at E1.1 (nothing in range), back to its order" in l for l in logs), (out[3], logs))
check("pila spent: back to its order and logged", [l.split(",")[1] for l in lines_of(out[5], "A1.2")] == ["move"]
      and "PJ2: A1.2 pila spent, back to its order" in logs, (out[5], logs))
ex, out = march([(70, -60, 120.0)], HOLD)
check("holding unit throws at an enemy in range", lines_of(out[0], "A1.2") == ["o=A1.2,attack,E1.1,fire"]
      and "PJ2: throws at E1.1" in ex.status.get("A1.2", ""), (out[0], ex.status))

# --- 2. direct adjust: detour, target choice, exclusions
def adj(us, m, o, tick=5, skip=(), pj=None, exe=None):
    exe = exe or X.Executor()
    pj = pj or PN.PilaNow()
    st = scene(tick, us)
    st["pj2_skip"] = set(skip)
    return pj.adjust(exe, st["by_id"]["A1.2"], m, o, st)


A = lambda am=120.0, kind="inf": unit("A1.2", kind, 0, 0, am)   # noqa: E731
ATT = {"group": {"name": "Line 1", "task": "attack", "target": "E1.3"}, "target": "E1.3", "route": []}
DET = ("move", 20.0, 20.0, "walk", 0.0)   # PA1 detour point on the way to E1.3
LINE = {"group": {"name": "Line 1", "task": "move"}, "route": [(0.0, 30.0)]}
SLOT = ("move", 0.0, 30.0, "walk", 0.0, None)
far3 = unit("E1.3", "inf", 0, 150)
check("PA1 detour unit throws at an enemy in range",
      adj([A(), unit("E1.2", "inf", 40, 40), far3], ATT, DET) == ("attack", "E1.2", "fire"))
check("attack target preferred when in range",
      adj([A(), unit("E1.2", "inf", 30, 30), unit("E1.3", "inf", 0, 70)], ATT, DET) == ("attack", "E1.3", "fire"))
o = ("attack", "E1.3", "fire")
check("attack order on a target in range is left to PJ1",
      adj([A(), unit("E1.2", "inf", 30, 30), unit("E1.3", "inf", 0, 70)], ATT, o) == o)
mel = [A(), unit("E1.2", "inf", 0, 45), unit("A1.5", "inf", 0, 60), unit("E1.4", "inf", 50, 50)]
check("nearest free enemy preferred over one in melee with own units",
      adj(mel, LINE, SLOT) == ("attack", "E1.4", "fire"))
check("no throw into a melee when no free enemy is in range", adj(mel[:3], LINE, SLOT) == SLOT)
check("no throw in its own melee", adj([A(), unit("E1.2", "inf", 0, 20), unit("E1.4", "inf", 50, 50)], LINE, SLOT)
      == SLOT)
near = [A(), unit("E1.2", "inf", 40, 40)]
check("no throw during a DG1 withdraw (st pj2_skip)", adj(near, LINE, SLOT, skip=["A1.2"]) == SLOT)


class Com:
    pass


com = Com()
com._dg1 = {"rec": {"A1.2": {}}}
com.tac = Com()
com.tac.pk1_free, com.tac.withdrawn, com.tac.db = {"A1.6"}, set(), None
com.ex, com.log = X.Executor(), logs.append
stm = scene(1, near)
PN.mark(com, stm)
check("mark: DG1 records and PK1 runs back are skipped, the log is set",
      stm["pj2_skip"] == {"A1.2", "A1.6"} and com.ex.pj2.log == logs.append, stm.get("pj2_skip"))
rout = [A(), unit("E1.2", "inf", 40, 40)]
rout[0]["routing"] = True
check("no throw while routing or withdrawing (Retreat group, move away)",
      adj(rout, LINE, SLOT) == SLOT and
      adj(near, {"group": {"name": "Retreat A1.2", "task": "move"}, "route": []}, SLOT) == SLOT and
      adj(near, LINE, ("move", -40.0, -40.0, "run", 0.0, None)) == ("move", -40.0, -40.0, "run", 0.0, None))
# last 10 m of the charge: E1.3 is in melee with own A1.5 (PJ1 latched melee), E1.2 free in range
latch = ("attack", "E1.3", "melee")
close = [A(), unit("E1.3", "inf", 0, 34), unit("A1.5", "inf", 0, 52), unit("E1.2", "inf", 60, 20)]
check("no throw in the last 10 m of a charge",
      adj(close, ATT, latch) == latch)
wide = [A(), unit("E1.3", "inf", 0, 56), unit("A1.5", "inf", 0, 74), unit("E1.2", "inf", 60, 20)]
check("charge on a target in melee farther off: throws at the free enemy first",
      adj(wide, ATT, latch) == ("attack", "E1.2", "fire"))
PK = {"group": {"name": "PK1 hold A1.2", "task": "move"}, "route": [(0.0, 0.0)]}
exe = X.Executor()
check("PK1 holder throws at the pikes from 30 m",
      adj([A(), unit("E1.2", "inf", 0, 55)], PK, ("move", 0.0, 0.0, "walk", 0.0), exe=exe) == ("attack", "E1.2", "fire")
      and "holds 30 m off the pikes" in exe.status.get("A1.2", ""), exe.status)
KR = {"group": {"name": "Jav cav", "task": "attack", "target": "E1.3", "keep_range_m": 80}, "target": "E1.3"}
ok_kr = adj([A(300.0, "cav"), unit("E1.2", "inf", 40, 40), far3], KR, ("attack", "E1.3", "fire")) == \
    ("attack", "E1.3", "fire")
ok_run = adj([A(300.0, "cav"), unit("E1.2", "inf", 40, 40)], LINE, SLOT) == SLOT
check("javelin cavalry with keep_range_m and cavalry on a move are untouched", ok_kr and ok_run)
check("ranged kind untouched", adj([A(900.0, "ranged"), unit("E1.2", "inf", 40, 40)], LINE, SLOT) == SLOT)

# --- 3. stall rules
def stall_modes(n, others):
    tf = TF.ThrowFirst()
    res = []
    for k in range(n):
        us = [unit("A1.2", "inf", 0, 30, 15.0), unit("E1.1", "inf", 0, 60)] + others
        st = scene(1 + k, us)
        res.append(tf.adjust(st["by_id"]["A1.2"], {}, ("attack", "E1.1", None), st, X.CYCLE_CONTACT)[2])
    return res


m12 = stall_modes(16, [])
check("PJ1 stall with PJ2: fire for 12 s, then melee", m12[:13] == ["fire"] * 13 and m12[13:] == ["melee"] * 3, m12)
m_free = stall_modes(16, [unit("E1.2", "inf", 40, 60)])
check("no stall while another enemy in range is free of melee", m_free == ["fire"] * 16, m_free)
pj, exe = PN.PilaNow(), X.Executor()
res = [adj(near, LINE, SLOT, tick=1 + k, pj=pj, exe=exe) for k in range(15)]
check("PJ2 throw target without a throw for 12 s: back to its order",
      res[:12] == [("attack", "E1.2", "fire")] * 12 and res[12:] == [SLOT] * 3, res)

# --- 4. switch off: PJ1 exactly
PN.PJ2_ON = False
ex, out = march([(70, -60, 120.0)], MOVE)
m8 = stall_modes(12, [unit("E1.2", "inf", 40, 60)])
check("switch off: marching unit keeps its march, PJ1 8 s stall",
      [l.split(",")[1] for l in lines_of(out[0], "A1.2")] == ["move"] and m8[:9] == ["fire"] * 9
      and m8[9:] == ["melee"] * 3, (out[0], m8))
PN.PJ2_ON = True

import importlib  # noqa: E402
importlib.reload(PN)
check("switch PJ2_ON default is True", PN.PJ2_ON is True)

if fails:
    print("RESULT pj2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT pj2: OK (0 errors)")
