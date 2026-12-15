"""test_twai_arb0b_rider.py - ARB0b fix 11.12.: rider charge meter (twai_arbiter._rider, "ARB0b rider:" lines).
A rider charging a target gives one line per tick under 60 m (distance, speed, order, writer), one "ended" line when the
attack is replaced above contact range. Log only. Start: python twai_dev\\tests\\test_twai_arb0b_rider.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import re

import twai_arbiter as ARB  # noqa: E402

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


class Tac(object):
    def __init__(self):
        self.logs = []
        self.last_groups = [{"name": "cs1_ride", "units": ["A1.3"], "by": "CS1"},
                            {"name": "line", "units": ["A1.5"]}]

    def log(self, s):
        self.logs.append(s)


def unit(uid, kind, x, z, men=100):
    return {"id": uid, "kind": kind, "x": float(x), "z": float(z), "men": men}


def scene(tick, rx, ex=0.0, emen=100, kind="cav"):
    us = [unit("A1.3", kind, rx, 0), unit("E1.4", "inf", ex, 0, emen), unit("A1.5", "inf", 30, 0)]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


def rl(t):
    return [x for x in t.logs if x.startswith("ARB0b rider:")]


print("--- A. charge from 80 m to contact")
t = Tac()
for i, rx in enumerate([80, 71, 62, 53, 44, 35, 26, 17, 10, 4]):
    ARB.sent(t, scene(100 + i, rx), {"A1.3": ("attack", "E1.4", None)} if i == 0 else {"A1.3": ("keep",)})
L = rl(t)
check("no line at 80, 71, 62 m", all(("d=%d" % d) not in " ".join(L) for d in (80, 71, 62)), L)
check("lines only for 53 m and closer (7 lines)", len(L) == 7, len(L))
check("first line distance 53.0 m", "d=53.0 m" in L[0], L[0])
check("speed 9.0 m/s from the position change", "v=9.0 m/s" in L[0], L[0])
check("uid and target named", L[0].startswith("ARB0b rider: A1.3 -> E1.4"), L[0])
check("keep order shows none", "order=none" in L[0], L[0])
check("writer is the group package tag", "writer=CS1" in L[0], L[0])
check("no ended line while the attack stands", not [x for x in L if "ended" in x], L)
check("no state attribute clash: own attribute", "_arb0b_rider" in t.__dict__ and "_arb0b" in t.__dict__)

print("--- B. attack replaced by a move at 20 m")
t = Tac()
ARB.sent(t, scene(1, 40), {"A1.3": ("attack", "E1.4", None)})
ARB.sent(t, scene(2, 30), {"A1.3": ("keep",)})
ARB.mark(t, "exec", {"A1.3": ("keep",)})
mv = {"A1.3": ("move", 190.0, -53.0)}
ARB.mark(t, "NR1", mv)
ARB.sent(t, scene(3, 20), mv)
L = rl(t)
ended = [x for x in L if "ended" in x]
check("one ended line", len(ended) == 1, L)
check("ended line text", ended and re.match(r"ARB0b rider: A1\.3 charge on E1\.4 ended at 20\.0 m by NR1 \(gate, group CS1\) \(move \(190, -53\)\)$", ended[0]), ended)
check("move order line names the order", any("order=move (190, -53)" in x and "writer=NR1" in x for x in L), L)
ARB.sent(t, scene(4, 25), {"A1.3": ("keep",)})
check("no further ended line after the move", len([x for x in rl(t) if "ended" in x]) == 1, rl(t))

print("--- C. ended without a gate names the group owner; contact range")
t = Tac()
ARB.sent(t, scene(1, 40), {"A1.3": ("attack", "E1.4", None)})
ARB.sent(t, scene(2, 30), {"A1.3": ("halt",)})
e = [x for x in rl(t) if "ended" in x]
check("ended by the group owner without a gate", e and "by CS1 (halt)" in e[0], e)
t = Tac()
ARB.sent(t, scene(1, 12), {"A1.3": ("attack", "E1.4", None)})
ARB.sent(t, scene(2, 5), {"A1.3": ("move", 1.0, 1.0)})
check("no ended line in contact range", not [x for x in rl(t) if "ended" in x], rl(t))

t = Tac()
ARB.sent(t, scene(1, 30), {"A1.3": ("attack", "E1.4", None)})
s2 = scene(2, 20)
far = unit("E1.9", "inf", 300, 0)
s2["units"].append(far); s2["by_id"]["E1.9"] = far
ARB.sent(t, s2, {"A1.3": ("attack", "E1.9", None)})
e = [x for x in rl(t) if "ended" in x]
check("retarget to a far unit: ended line with the distance to the OLD target", e and "charge on E1.4 ended at 20.0 m" in e[0], e)

print("--- D. foot, dead target, switch off, bad data")
t = Tac()
ARB.sent(t, scene(1, 20, kind="inf"), {"A1.3": ("attack", "E1.4", None)})
check("nothing for a foot unit", not rl(t), rl(t))
t = Tac()
ARB.sent(t, scene(1, 20, emen=0), {"A1.3": ("attack", "E1.4", None)})
check("nothing for a dead target", not rl(t), rl(t))
t = Tac()
ARB.ARB0B_RIDER_ON = False
try:
    ARB.sent(t, scene(1, 20), {"A1.3": ("attack", "E1.4", None)})
finally:
    ARB.ARB0B_RIDER_ON = True
check("nothing with the switch off", not rl(t), rl(t))
t = Tac()
bad = {"tick": 5, "units": [{"id": "A1.3", "kind": "cav"}, {"kind": "cav"}, {"id": "A1.9", "kind": "cav", "x": 1.0, "z": 2.0}]}
try:
    ARB.sent(t, bad, {"A1.3": ("attack", "E9.9", None), "A1.9": ("attack",)})
    ARB.sent(t, {}, None)
    ok = True
except Exception as ex:  # noqa: BLE001
    ok = False
check("no exception on missing keys", ok and not [x for x in t.logs if "error" in x], t.logs)
t = Tac()
ARB.sent(t, scene(1, 30), {"A1.3": ("attack", "E1.4", None)})
check("rider switch default ON", ARB.ARB0B_RIDER_ON is True)
print("example:", (rl(t) or [""])[0])
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
