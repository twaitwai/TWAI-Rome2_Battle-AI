"""test_twai_fr1m.py - FR1m (twai_flankround.FR1M_ON, keep in twai_exec.Executor.set_plan): FR1's and FR2's unit memory
survives a new plan with the same job. Game test 20261123_151227 battle 2: "FR1: A1.8 holds: both ways round the
phalanx E1.5 blocked" 22 times and "FR2: A1.8 ... no reachable enemy ..., holds" 41 times, once per second, because
the tactician's plan changed every tick and set_plan dropped m["fr1"] and m["fr2"]. Helpers of test_twai_fr2.py; here
set_plan runs before every tick with a changing group of another unit (as in the game).
Start: python twai_dev/tests/test_twai_fr1m.py"""
import _twaipath  # noqa: F401,E402
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "test_twai_fr2.py"), encoding="utf-8").read()
_ns = {"__file__": os.path.join(_here, "test_twai_fr2.py"), "__name__": "fr2_helpers"}
exec(compile(_src.split("# --- A. the A1.7 case")[0], "test_twai_fr2_helpers", "exec"), _ns)
H = type("H", (), _ns)
X, FR, FF = H.X, H.FR, H.FF

fails, n = [], [0]


def check(name, ok, info=""):
    n[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def other(tick):
    """A group of another unit that changes every tick: the tactician's plan is new every tick."""
    return {"name": "Line 2", "units": ["A1.9"], "task": "move", "to": [200.0 + tick, -200.0], "run": False}


def replan(units, ticks, uid="A1.5", group=None, moves=None, extra=None):
    """set_plan before every tick (same job for uid, another group changes); returns (orders, executor, FR lines)."""
    FR.flush(None)
    ex = X.Executor()
    us = units + [H.unit("A1.9", "inf", 200, -200)]
    out = []
    for tick in range(1, ticks + 1):
        if moves:
            mu = [x for x in us if x["id"] == uid][0]
            mu["x"], mu["z"] = moves[tick - 1]
        st = H.scene(tick, us, extra)
        ex.set_plan({"intent": "t", "groups": [dict(group or H.att(uid, "E1.2")), other(tick)]}, st)
        out.append(ex.step(st).get(uid))
    return out, ex, FR.flush(None)


FRONT = H.unit("A1.3", "inf", 0, 25, bearing=180.0)   # fights the pike front: E1.2 is bound (FL1 lets FR1 work)


def hold_scene():
    """Both ways round E1.2 blocked, E1.2 bound by A1.3, no other enemy in melee: FR2 has no candidate, FR1 holds."""
    return H.base(binders=False) + [dict(FRONT)]


print("--- 1. Both ways blocked, no FR2 candidate: FR1 holds")
o, ex, lines = replan(hold_scene(), 5)
hold = [l for l in lines if l.startswith("FR1: A1.5 holds: both ways round")]
check("1a FR1 holds every tick (halt)", all(x and x[0] == "halt" for x in o), o)
check("1b one 'FR1: A1.5 holds' line in 5 ticks with a new plan every tick", len(hold) == 1, lines)
check("1c the FR1 memory is still there after the last set_plan", "fr1" in ex.mem["A1.5"], ex.mem["A1.5"].keys())
FR.FR1M_ON = False
o0, ex0, lines0 = replan(hold_scene(), 5)
FR.FR1M_ON = True
check("1d switch off: the session (a line every tick)",
      sum(l.startswith("FR1: A1.5 holds: both ways round") for l in lines0) == 5, lines0)

print("--- 2. FR2: the latched attack on a bound enemy")
o, ex, lines = replan(H.base(), 5)
check("2a FR2 attacks E1.3 every tick", all(x and x[:2] == ("attack", "E1.3") for x in o), o)
check("2b one FR2 line in 5 ticks", sum(l.startswith("FR2: A1.5") for l in lines) == 1, lines)
FR.FR1M_ON = False
o0, ex0, lines0 = replan(H.base(), 5)
FR.FR1M_ON = True
check("2c switch off: an FR2 line every tick", sum(l.startswith("FR2: A1.5") for l in lines0) == 5, lines0)
walk = [(-30.0, 60.0), (-35.0, 45.0), (-40.0, 35.0), (-42.0, 26.0), (-43.0, 20.0)]
res = {}
for mv in (("A1.5", "cav", -30, 60), ("A1.7", "inf", -30, 60)):
    o, _, _ = replan(H.base(mover=mv), 5, uid=mv[0], moves=walk)
    res[mv[0]] = o
check("2d the walk in toward E1.3 with a new plan every tick: the attack on E1.3 goes on to contact (FR2 latch)",
      all(x and x[:2] == ("attack", "E1.3") for v in res.values() for x in v), res)
lines_no = [l for l in replan(hold_scene(), 3)[2] if l.startswith("FR2: A1.5")]
check("2e FR2's 'no reachable enemy' line at most once per FR2_SAY_S (here 3 ticks: once)", len(lines_no) <= 1,
      lines_no)

print("--- 3. FR1 go latch")
pike = H.unit("E1.2", "inf", 0, 0, typ=H.PIKE, width=60.0)
far = [(58.0, -15.5), (59.8, -5.2), (59.8, -5.2)]   # 105 deg off the pike front, then 95 deg (between 90 and 100)
o, ex, lines = replan([pike, dict(FRONT), H.unit("A1.5", "cav", *far[0])], 3, group=H.att("A1.5", "E1.2", how="flank"),
                      moves=far)
check("3a first tick at 105 deg: FR1 attacks (go)", o[0] and o[0][0] == "attack", o)
check("3b at 95 deg after a new plan: the go latch holds, still the attack", all(x and x[0] == "attack" for x in o[1:]),
      o)
FR.FR1M_ON = False
o0, _, _ = replan([pike, dict(FRONT), H.unit("A1.5", "cav", *far[0])], 3, group=H.att("A1.5", "E1.2", how="flank"), moves=far)
FR.FR1M_ON = True
check("3c switch off: the latch was lost (back to the walk round at 95 deg)", o0[0] and o0[0][0] == "attack"
      and any(x and x[0] != "attack" for x in o0[1:]), o0)

print("--- 4. Other job, robustness, hook")
ex = X.Executor()
us = hold_scene() + [H.unit("A1.9", "inf", 200, -200)]
ex.set_plan({"intent": "t", "groups": [H.att("A1.5", "E1.2"), other(1)]}, H.scene(1, us))
ex.step(H.scene(1, us))
ex.set_plan({"intent": "t", "groups": [H.att("A1.5", "E1.4"), other(2)]}, H.scene(2, us))
check("4a a new job (other target): the old FR1 memory is dropped", "fr1" not in ex.mem["A1.5"], ex.mem["A1.5"].keys())
src = open(X.__file__, encoding="utf-8").read()
check("4b hook in Executor.set_plan (same job only)", "FR.FR1M_ON" in src and "FR.MEM_KEYS" in src)
check("4c switch on by default, keys fr1 and fr2", FR.FR1M_ON is True and FR.MEM_KEYS == ("fr1", "fr2"))

print("%d checks, %d failed" % (n[0], len(fails)))
sys.exit(len(fails))
