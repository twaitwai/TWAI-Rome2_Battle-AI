"""test_twai_lnd1rb3.py - LND1 fix 13.12. rule B case 5: the army gives up (tac.hopeless), the own ships withdraw (at sea, sailing,
with the game AI planner after leaving it); a landed unit is not touched; switch off = old behaviour. Synthetic scenes.
Start: python twai_dev\\tests\\test_twai_lnd1rb3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
from types import SimpleNamespace

import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test

fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, x, z, kind="inf", men=100):
    return {"id": uid, "x": float(x), "z": float(z), "kind": kind, "side": uid[0], "men": men, "routing": False,
            "type": "x", "visible": True, "bearing": 0.0}


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle"}


def mk(hopeless=True):
    lg = []
    t = SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append,
                        ship_join={}, hopeless=hopeless, cap=lambda n: True)
    return t, lg


def job(stage, step=None):
    j = {"stage": stage, "land": (0.0, 0.0), "q": (0.0, 0.0), "off": (50.0, 0.0), "t": 0}
    if stage == "self":
        j["own"] = {"step": step, "t": 0, "t0": 0, "p": (0.0, 0.0), "wait": False}
    return j


def units(tick):
    return stt([un("A1.20", 0, 0, "ship"), un("A1.21", 0, 40, "ship"), un("A1.22", 0, 80, "ship"), un("A1.2", 300, 300)], tick)


def withdraws(out):
    return sorted(l for l in out if l.endswith(",withdraw"))


# ---- give-up off: nothing ----
t, lg = mk(hopeless=False)
st = units(10)
LND.rb_giveup(t, st)
out = LND.rb_wd_lines(t, st, ["o=A1.20,move,1.0,2.0,run"])
check("A1 give-up off: no ship withdraw, other lines untouched", out == ["o=A1.20,move,1.0,2.0,run"] and not lg and not t.hands_off, (out, lg))

# ---- give-up on: sea ship, sailing ship, planner ship ----
t, lg = mk()
t.ship_hand["A1.21"] = job("sail")
t.ship_hand["A1.22"] = job("self", "planner")
st = units(10)
LND.rb_giveup(t, st)
out = LND.rb_wd_lines(t, st, ["o=A1.20,move,5.0,5.0,run", "o=A1.21,move,9.0,9.0,run", "o=A1.2,attack,3", "o=A1.22,defend,0.0,0.0,40"])
check("B1 a ship at sea (no job) gets o=ID,withdraw", "o=A1.20,withdraw" in out, out)
check("B2 a sailing ship gets o=ID,withdraw", "o=A1.21,withdraw" in out, out)
check("B3 its other lines are dropped", not any(l.startswith("o=A1.20,move") or l.startswith("o=A1.21,move") for l in out), out)
check("B4 the land unit's line stays", "o=A1.2,attack,3" in out, out)
check("B5 the planner ship has no withdraw yet (leaves the planner first)", "o=A1.22,withdraw" not in out, out)
check("B6 the planner ship left the planner: step sea, one move line, out of hands_off for this tick",
      t.ship_hand["A1.22"]["own"]["step"] == "sea" and any(l.startswith("o=A1.22,move") for l in t.extra_lines), (t.ship_hand["A1.22"], t.extra_lines))
check("B7 the planner ship's own defend line is still not stripped this tick", "o=A1.22,defend,0.0,0.0,40" in out, out)
check("B8 withdrawing ships are in hands_off", {"A1.20", "A1.21"} <= t.hands_off and "A1.22" not in t.hands_off, t.hands_off)
st2 = units(11)
LND.rb_giveup(t, st2)
out = LND.rb_wd_lines(t, st2, ["o=A1.22,move,50.0,0.0,run"])
check("C1 next tick the planner ship gets its withdraw and no move line", withdraws(out) == ["o=A1.22,withdraw"] and "o=A1.22,move,50.0,0.0,run" not in out, out)
check("C2 the first two ships do not get a second withdraw at once", "o=A1.20,withdraw" not in out and "o=A1.21,withdraw" not in out, out)
st3 = units(10 + LND.LND1_RB_WD_RESEND_S)
out = LND.rb_wd_lines(t, st3, [])
check("C3 after LND1_RB_WD_RESEND_S the ships get the withdraw line again", withdraws(out) == ["o=A1.20,withdraw", "o=A1.21,withdraw"], out)

# ---- log once per ship ----
logs = [x for x in lg if "give-up: ship" in x]
check("D1 one log line per ship (3 ships, 3 lines)", len(logs) == 3 and all(x.startswith("LND1 fix rule B: give-up") for x in logs), lg)
check("D2 the logs name the place: at sea, sailing, planner", any("at sea" in x for x in logs) and any("sailing to the beach" in x for x in logs)
      and any("game AI planner" in x for x in logs), logs)
n = len(lg)
LND.rb_giveup(t, units(40))
check("D3 no new log line on later ticks", len(lg) == n, lg[n:])

# ---- a landed unit is not touched ----
t, lg = mk()
st = units(10)
LND.rb_giveup(t, st)
LND.rb_wd_lines(t, st, [])
landed = units(12)
landed["by_id"]["A1.20"]["kind"] = "inf"   # the troops unloaded: the live kind is no ship now
out = LND.rb_wd_lines(t, landed, ["o=A1.20,attack,3"])
check("E1 a landed unit keeps its lines and gets no withdraw from this code", out == ["o=A1.20,attack,3"], out)
check("E2 it left hands_off (the army's give-up treats it as a land unit)", "A1.20" not in t.hands_off, t.hands_off)
check("E3 it is logged as landed, once", sum("A1.20 landed" in x for x in lg) == 1, lg)
t, lg = mk()
st = stt([un("A1.2", 300, 300), un("A1.3", 320, 300)], 10)
LND.rb_giveup(t, st)
check("E4 land units only: no entry, no hands_off, no log", not t.hands_off and not lg and not LND.state(t).get("rb_wd"), (lg, t.hands_off))

# ---- planner ship: the existing _plan_out path ----
t, lg = mk()
t.ship_hand["A1.22"] = job("self", "planner")
t.hands_off.add("A1.22")
st = units(10)
LND.rb_giveup(t, st)
check("F1 planner ship: hands_off released by _plan_out, a move to the water point is the first line",
      "A1.22" not in t.hands_off and t.extra_lines and t.extra_lines[-1].startswith("o=A1.22,move,50.0,0.0"), (t.hands_off, t.extra_lines))

# ---- cap missing, a dead ship, errors ----
t, lg = mk()
t.cap = lambda n: n != "withdraw"
st = units(10)
LND.rb_giveup(t, st)
out = LND.rb_wd_lines(t, st, [])
check("G1 the bridge has no withdraw cap: no line sent", not withdraws(out), out)
t, lg = mk()
st = units(10)
st["by_id"]["A1.21"]["men"] = 0
LND.rb_giveup(t, st)
check("G2 a ship with 0 men gets nothing", "A1.21" not in (LND.state(t).get("rb_wd") or {}), lg)

# ---- switch off = old behaviour ----
LND.LND1_RB_WITHDRAW_ON = False
try:
    t, lg = mk()
    t.ship_hand["A1.22"] = job("self", "planner")
    st = units(10)
    LND.rb_giveup(t, st)
    out = LND.rb_wd_lines(t, st, ["o=A1.20,move,1.0,2.0,run"])
    check("H1 switch off: no withdraw, no planner exit, lines as before, no log",
          out == ["o=A1.20,move,1.0,2.0,run"] and t.ship_hand["A1.22"]["own"]["step"] == "planner" and not lg and not t.hands_off, (out, lg))
finally:
    LND.LND1_RB_WITHDRAW_ON = True

# ---- rule B gate still waits ----
t, lg = mk()
t.ship_hand["A1.21"] = job("wait")
st = units(10)
check("H2 rb_gate still blocks a new hand-over while the army gives up (existing rule)",
      LND.rb_gate(t, st, st["by_id"]["A1.21"], t.ship_hand["A1.21"]) is False)

print("RESULT lnd1rb3: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", num[0], len(fails)))
raise SystemExit(len(fails))
