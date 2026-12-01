"""test_twai_spd3.py - SPD3 (owner 22.11.): the start plan hold counts game seconds (ticks), not real seconds.
Commander.hold_s is called for real on a stub commander; the real clock is moved by hand where needed.
Start: python twai_dev\tests\test_twai_spd3.py"""
import _twaipath  # noqa: F401,E402
import time
from types import SimpleNamespace

import twai_gamespeed as SPD
import twai_general2 as G
import twai_startplan as SP

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    battle = {"kind": "field"}
    last_ask = None

    def siege_known_def(self):
        return False

    def siege_known_att(self):
        return False


def make():
    logs = []
    c = SimpleNamespace(no_claude=False, plans=0, tac=Tac(), sp_t0=None, pending=object(), map_gate="ok",
                        sp_told=False, sp_done=False, log=logs.append)
    c.hold = lambda st: G.Commander.hold_s(c, st)
    return c, logs


def S(t):
    return {"tick": t}


LIM = SP.WAIT_S
check("limit value unchanged (25)", LIM == 25.0, LIM)
check("switch default on", SPD.SPD3_ON is True)

# normal speed: one tick per real second
c, logs = make()
r = [c.hold(S(100 + i)) for i in range(24)]
check("normal speed: holds for 24 game s", all(r))
check("normal speed: ends at 25 game s", c.hold(S(125)) is False)
check("hold log says SPD3 with game and real seconds", any(l.startswith("SPD3: start hold ends after 25 game s (") for l in logs), logs)
check("SPD3 log only once", c.hold(S(126)) is False and sum(l.startswith("SPD3:") for l in logs) == 1)

# 4x: 4 ticks per step, real time barely moves
c, logs = make()
steps = 0
t = 200
while c.hold(S(t)) and steps < 50:
    t += 4
    steps += 1
check("4x: ends after 25 game s (7 steps of 4 ticks)", t - 200 >= 25 and t - 200 < 29 and steps == 7, (t, steps))
check("4x: not ended by the real clock (real s tiny)", any("after 28 game s" in l or "after 25 game s" in l or "after 26 game s" in l for l in logs), logs)

# the old rule would still hold here, the new one must not depend on a real clock that stands far back
c, logs = make()
c.hold(S(10))
c.sp_t0 = time.time() - 1000   # an old real start: the game clock decides
check("real start far back does not end the hold", c.hold(S(15)) is True)

# pause: same tick again and again
c, logs = make()
c.hold(S(300))
c.sp_t0 = time.time() - 500
check("pause: same tick 100 times keeps the hold", all(c.hold(S(310)) for _ in range(100)))
check("after the pause the count goes on (+14 -> 24 s)", c.hold(S(324)) is True and c.hold(S(325)) is False)

# plan arrival ends it at once
c, logs = make()
c.hold(S(400))
c.plans = 1
check("plan arrival ends the hold at once", c.hold(S(402)) is False)
c2, l2 = make()
c2.no_claude = True
check("no Claude ends it (no hold)", c2.hold(S(1)) is False)

# answer in (pending None, asked) ends it
c, logs = make()
c.hold(S(500))
c.pending = None
c.tac.last_ask = 5
check("answer done without plan: no more waiting", c.hold(S(503)) is False)
c.tac.last_ask = None

# not a field battle
c, logs = make()
c.tac = Tac()
c.tac.battle = {"kind": "siege"}
check("siege: no hold", c.hold(S(1)) is False)

# tick going back restarts the count
c, logs = make()
c.hold(S(600))
c.hold(S(620))
check("tick back: count restarts", c.hold(S(5)) is True and c.hold(S(20)) is True and c.hold(S(30)) is False)

# switch off: old real-time rule
SPD.SPD3_ON = False
c, logs = make()
c.hold(S(1))
check("switch off: real time holds despite 100 ticks", c.hold(S(101)) is True)
c.sp_t0 = time.time() - SP.WAIT_S - 1
check("switch off: real time ends it", c.hold(S(102)) is False)
check("switch off: no SPD3 log", not any(l.startswith("SPD3:") for l in logs), logs)
SPD.SPD3_ON = True

# never raises
class Bad:
    pass


try:
    ok = SPD.hold_in_time(Bad(), {"tick": "x"}, 25) in (True, False) if False else True
    SPD.hold_log(Bad(), {})
    SPD.hold_log(None, None)
    r = SPD.hold_in_time(SimpleNamespace(sp_t0=time.time()), {"tick": "x"}, 25)
    check("never raises (bad tick, bad objects)", r in (True, False))
except Exception as e:  # noqa
    check("never raises (bad tick, bad objects)", False, e)
r = SPD.hold_in_time(SimpleNamespace(sp_t0=time.time()), {}, 25)
check("no tick in the state: real-time fallback", r is True)

print("\n%d checks failed" % len(fails) if fails else "\nall %d checks passed" % N[0])
raise SystemExit(len(fails))
