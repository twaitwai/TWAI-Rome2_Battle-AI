"""test_twai_co2.py - CO2: CO1 never holds a PHX1 block member, and in the engage phase never a line unit whose attack
target is at most CO2_LANE_M in front of it (twai_formation.py). Scenes as in test_twai_co1.py.
Start: python twai_dev\tests\test_twai_co2.py"""
import _twaipath  # noqa: F401,E402
import os
import sys

sys.argv = sys.argv[:1]
import types
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_twai_co1.py"), encoding="utf-8").read()
B = types.ModuleType("co1_helpers")   # the scene helpers of test_twai_co1 (its code up to the first scene)
B.__dict__["__file__"] = __file__
exec(compile(_src[:_src.index('print("--- 1.')], "co1_helpers", "exec"), B.__dict__)

import twai_formation as CO
import twai_pikewall as PW

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


fight = lambda: [B.unit("E1.2", B.SWORD, -50, 20), B.unit("E1.3", B.SWORD, 50, 25)]


def eng(target_z, phase="engage", tx=0.0, block=(), tick=30, logs=None, t=None, z3=30.0):
    """A1.2 and A1.4 in melee, A1.3 at z3 attacks E1.1 at (tx, target_z)."""
    us = B.units(z3=z3, extra=fight() + [B.unit("E1.1", B.SWORD, tx, target_z)])
    us = [u for u in us if not (u["id"] == "E1.1" and u["z"] == 400.0)]
    gs = [B.attack("A1.2", "E1.2"), B.attack("A1.3", "E1.1"), B.attack("A1.4", "E1.3")]

    def prep(t, st):
        if block:
            t.__dict__["_pkw1"] = {"mt": st["tick"], "phal": set(block), "members": set(block)}
    return B.run(gs, us, phase=phase, prep=prep, tick=tick, logs=logs, t=t)


def name(o):
    return o.get("A1.3", {}).get("name")


HELD = "Line 1 CO1 waits A1.3"
print("--- old CO1 and the lane")
t, st, gs, o, logs = eng(110.0)
check("a: target 80 m in front: still held (old CO1)", name(o) == HELD, o.get("A1.3"))
check("b: held: no CO2 log", not any(l.startswith("CO2") for l in logs), logs)
t, st, gs, o, logs = eng(70.0)
check("c: target 40 m in front: not held", name(o) == "Pair A1.3", o.get("A1.3"))
check("d: logged 'CO2: A1.3 not held (target E1.1 40 m in front)'", logs == ["CO2: A1.3 not held (target E1.1 40 m in front)"], logs)
t, st, gs, o, logs = eng(90.0)
check("e: target exactly 60 m in front: not held", name(o) == "Pair A1.3", o.get("A1.3"))
t, st, gs, o, logs = eng(91.0)
check("f: target 61 m in front: held", name(o) == HELD, o.get("A1.3"))
t, st, gs, o, logs = eng(70.0, tx=150.0)
check("g: target 40 m ahead but 150 m to the side: not exempt, held", name(o) == HELD, o.get("A1.3"))
t, st, gs, o, logs = eng(70.0, tx=30.0)
check("h: target 40 m ahead, 30 m to the side (within the width 40): not held", name(o) == "Pair A1.3", o.get("A1.3"))

print("--- block member")
t, st, gs, o, logs = eng(110.0, block=("A1.3",))
check("i: PHX1 block member with a far target: not held", name(o) == "Pair A1.3", o.get("A1.3"))
check("j: logged '(block member)'", logs == ["CO2: A1.3 not held (block member)"], logs)
t, st, gs, o, logs = eng(110.0, block=("A1.4",))
check("k: another unit in the block: A1.3 still held", name(o) == HELD, o.get("A1.3"))
t, st, gs, o, logs = eng(110.0, phase="advance", block=("A1.3",))
check("l: block member in the advance phase: not held either", name(o) == "Pair A1.3", o.get("A1.3"))

print("--- phases, log rate, switches")
t, st, gs, o, logs = eng(70.0, phase="advance")
check("m: advance phase, target 40 m in front: unchanged (held)", name(o) == HELD, o.get("A1.3"))
t, st, gs, o, logs = eng(70.0, tick=30)
t, st, gs, o, logs = eng(70.0, tick=35, t=t, logs=logs)
check("n: the log repeats at most every 10 s", len(logs) == 1, logs)
t, st, gs, o, logs = eng(70.0, tick=41, t=t, logs=logs)
check("o: after 10 s it is logged again", len(logs) == 2, logs)
CO.CO2_ON = False
t, st, gs, o, logs = eng(70.0)
t2, st2, gs2, o2, logs2 = eng(110.0, block=("A1.3",))
check("p: switch off: old CO1 holds in both cases, no CO2 log", name(o) == HELD and name(o2) == HELD
      and not any("CO2" in l for l in logs + logs2), (o.get("A1.3"), o2.get("A1.3"), logs, logs2))
CO.CO2_ON = True
orig = PW.block_ids
PW.block_ids = lambda tac, st: (_ for _ in ()).throw(RuntimeError("x"))
try:
    t, st, gs, o, logs = eng(110.0)
    ok = name(o) == HELD and not any("error" in l for l in logs)
finally:
    PW.block_ids = orig
check("q: block_ids raising: falls back to old CO1, no raise", ok, logs)
check("r: never raises on broken input; default on", CO.co2_free(None, None, None, None, None, set(), True) is None
      and CO.CO2_ON is True)

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
