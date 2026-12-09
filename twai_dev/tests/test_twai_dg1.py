"""test_twai_dg1.py - DG1: withdraw from a melee, repeat the move order until the unit is really free (twai_disengage.py,
hook in twai_general2.Commander.disengage). Game test 17.11. (session 20261117_210518, 21:15:13 to 21:15:48): the
general A1.1 pulled out of the rear of the pikes E1.2, got one repeat, the centroid moved, the repeats stopped and a
few riders stayed trapped (men 75, 74, 73, 71, 69). Synthetic replays, offline. Start: python test_twai_dg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import types

import twai_disengage as DG
import twai_disengage2 as D2
D2.DG1B_ON = False   # DG1b (owner 23.11.): re-aim continues, last 20 m repeated; this file pins the DG1 rules
import twai_vil5 as V5  # noqa: E402
V5.VIL5_ON = False   # VIL5 (07.12.): the 30 s cap became a re-check (losing men in contact goes on); this file pins DG1
import twai_exec as X
import twai_general2 as G2
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TAC = T.Tactician(DB, log=lambda s: None)   # field battle: siege_wall_close is False
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, men=100, kind="inf", width=None, routing=False):
    return {"id": uid, "side": uid[0], "type": "x", "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": routing, "moving": True, "visible": True, "ammo": None, "general": False,
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True}


def state(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def commander(tac=TAC, ex=None):
    logs = []
    com = types.SimpleNamespace(ex=ex or X.Executor(), tac=tac, log=logs.append, _dis_t={}, _dis_n={}, _dis_prev={})
    return com, logs


def tick(com, t, units, order=None, uid=None):
    """One commander tick: order (if given) goes out for uid this tick, then disengage."""
    lines = []
    if order is not None:
        com.ex.last[uid] = order
        if hasattr(com.ex, "sent"):
            com.ex.sent[uid] = t
        lines = [X.fmt(uid, order)]
    return G2.Commander.disengage(com, state(t, units), lines)


def mv(x, z):
    return ("move", float(x), float(z), "run", 300.0, None)


def replay(com, uid, t0, t1, path, foes, order, men=lambda t: 100, kind="inf", width=None, routing=lambda t: False):
    """Ticks t0..t1; the order goes out at t0; path(t) -> (x, z). Returns {tick: lines for uid}."""
    got = {}
    for t in range(t0, t1 + 1):
        x, z = path(t)
        us = [unit(uid, x, z, men(t), kind, width, routing(t))] + [dict(f) for f in foes]
        out = tick(com, t, us, order if t == t0 else None, uid)
        got[t] = [l for l in out if l.startswith("o=%s," % uid)]
    return got


def reps(got):
    return [t for t, ls in sorted(got.items()) if ls]


# --- 1. Replay A1.1 (general, cavalry, width 22) out of the rear of the pikes E1.2 (width 40)
E12 = unit("E1.2", 30, -22, 120, "inf", 40)
ORD = mv(-40, 60)
d = (ORD[1] - 24, ORD[2] + 13)
n = math.hypot(*d)
A11_PATH = lambda t: (24 + d[0] / n * 3 * (t - 427), -13 + d[1] / n * 3 * (t - 427))   # 3 m/s away, centroid moves
A11_MEN = lambda t: 75 if t < 430 else 74 if t < 432 else 73 if t < 434 else 71 if t < 436 else 69
print("--- 1. A1.1 case: the centroid moves out but riders still drop")
com, logs = commander()
got = replay(com, "A1.1", 427, 470, A11_PATH, [E12], ORD, A11_MEN, "cav", 22)
r = reps(got)
check("no repeat in the tick the order itself went out, first repeat 2 s later", r and r[0] == 429, r)
check("repeats go on while men drop although the centroid moves (4+ repeats up to tick 436)",
      len([t for t in r if t <= 436]) >= 4, r)
check("each repeat is the same move order", all(got[t] == [X.fmt("A1.1", ORD)] for t in r), got)
check("first repeat logged in the DG1 wording",
      any(l.startswith("DG1: A1.1 withdraw from E1.2: repeat 1 (lost 0 men in 4 s, ") and l.endswith("m from E1.2)")
          for l in logs), logs)
check("repeat 5 logged, repeats 2 to 4 not", any(": repeat 5 (" in l for l in logs)
      and not any((": repeat %d (" % k) in l for k in (2, 3, 4) for l in logs), logs)
free = [l for l in logs if l.startswith("DG1: A1.1 free after ")]
check("free only after no losses for 4 s and 66 m (35 + half widths) from E1.2, then no more repeats",
      free and r[-1] >= 440 and not [t for t in r if t > r[-1]] and "A1.1" not in com._dg1["rec"], (free, r))
DG.DG1_ON = False
com0, logs0 = commander()
r0 = reps(replay(com0, "A1.1", 427, 470, A11_PATH, [E12], ORD, A11_MEN, "cav", 22))
DG.DG1_ON = True
check("control: the old rule gives at most one repeat in the same replay", len(r0) <= 1, r0)

# --- 2. Clean exit: infantry and cavalry both stop after exactly 3 repeats
print("--- 2. clean exit")
for kind, speed, width in (("inf", 4, None), ("cav", 8, 25)):
    com, logs = commander()
    E = unit("E1.1", 0, -15, 100, "inf", width)
    got = replay(com, "A1.2", 100, 120, lambda t: (0.0, speed * (t - 100)), [E], mv(0, 300), kind=kind, width=width)
    check("%s: 3 repeats then free (\"free after 7 s, 3 repeats\")" % kind,
          reps(got) == [102, 104, 106] and "DG1: A1.2 free after 7 s, 3 repeats" in logs, (reps(got), logs))

# --- 3. a new order ends the withdraw; a small re-aim does not
print("--- 3. new orders")
com, logs = commander()
E = unit("E1.1", 0, -10)
STAY = [unit("A1.2", 0, 0), E]
tick(com, 100, [dict(u) for u in STAY], mv(0, 200), "A1.2")
r1 = tick(com, 102, [dict(u) for u in STAY])
com.ex.last["A1.2"] = ("attack", "E1.1", "melee")
r2 = tick(com, 104, [dict(u) for u in STAY])
check("attack order: no repeat, record forgotten, \"withdraw ended: new order\"",
      r1 and not r2 and "A1.2" not in com._dg1["rec"] and "DG1: A1.2 withdraw ended: new order" in logs, (r1, r2, logs))
com, logs = commander()
tick(com, 100, [dict(u) for u in STAY], mv(0, 200), "A1.2")
tick(com, 102, [dict(u) for u in STAY])
com.ex.last["A1.2"] = mv(5, 200)   # executor re-aim by 5 m
r3 = tick(com, 104, [dict(u) for u in STAY])
check("re-aim by 5 m is the same withdraw (repeat 2 of the new aim)",
      r3 == [X.fmt("A1.2", mv(5, 200))] and com._dg1["rec"]["A1.2"]["n"] == 2, (r3, com._dg1["rec"]))
start0 = com._dg1["rec"]["A1.2"]["start"]
tick(com, 105, [dict(u) for u in STAY], mv(80, 200), "A1.2")
rec = com._dg1["rec"].get("A1.2")
check("new move target 80 m away ends the old record and starts a new one",
      "DG1: A1.2 withdraw ended: new order" in logs and rec and rec["start"] == 105 != start0 and rec["n"] == 0,
      (logs, rec))

# --- 4. 30 s cap: a unit that never gets out (stuck, losing men)
print("--- 4. 30 s cap")
com, logs = commander()
got = replay(com, "A1.4", 200, 240, lambda t: (0.0, 0.0), [unit("E1.1", 0, -10)], mv(0, 200),
             men=lambda t: 150 - (t - 200))
r = reps(got)
check("repeats every 2 s up to 28 s, then \"withdraw ended: 30 s cap\"",
      r == list(range(202, 230, 2)) and "DG1: A1.4 withdraw ended: 30 s cap" in logs, (r, logs))
check("after the cap the same order does not restart through the old stuck rule", not [t for t in r if t > 230], r)
got = replay(com, "A1.4", 241, 243, lambda t: (0.0, 0.0), [unit("E1.1", 0, -10)], mv(0, -200))
check("a different order after the cap starts a new withdraw", reps(got) == [243], reps(got))

# --- 5. routing and dead end it
print("--- 5. routing")
com, logs = commander()
got = replay(com, "A1.3", 100, 110, lambda t: (0.0, 0.0), [unit("E1.1", 0, -10)], mv(0, 200),
             routing=lambda t: t >= 103)
check("routing: one repeat before, none after, \"withdraw ended: routed\"",
      reps(got) == [102] and "DG1: A1.3 withdraw ended: routed" in logs and "A1.3" not in com._dg1["rec"],
      (reps(got), logs))

# --- 6. switch off: exactly the old repeats
print("--- 6. switch off")
DG.DG1_ON = False
com, logs = commander()
com.ex.last["A1.4"] = mv(0, 200)
out = {t: tick(com, t, [unit("A1.4", 0, 0), unit("E1.1", 0, -10)]) for t in range(300, 307)}
DG.DG1_ON = True
check("old rule: repeats at 301, 303, 305 (stuck and pinned), old log, no DG1 state",
      [t for t, ls in sorted(out.items()) if ls] == [301, 303, 305] and out[301] == [X.fmt("A1.4", mv(0, 200))]
      and "Disengage: A1.4 is stuck in melee, march order repeated (time 1)" in logs
      and not any(l.startswith("DG1") for l in logs) and not hasattr(com, "_dg1"), (out, logs))
com, logs = commander()
com.ex.last["A1.4"] = mv(0, 200)
com._dis_prev = {"A1.4": (0.0, 0.0)}
r = tick(com, 301, [unit("A1.4", 0, 0), unit("E1.1", 0, -10)])
check("switch on, old stuck rule at start: first repeat at once (nr1 T9 case)", r == [X.fmt("A1.4", mv(0, 200))], r)

# --- 7. wall, target, no contact
print("--- 7. siege wall, target reached, no contact")
wt = T.Tactician(DB, log=lambda s: None)
wt.siege_wall_close = lambda u, m=None: True
com, logs = commander(wt)
got = replay(com, "A1.7", 100, 110, lambda t: (0.0, 0.0), [unit("E1.1", 0, -10)], mv(0, 200),
             men=lambda t: 150 - t)
check("on or at the siege wall: no repeat, no record (Z13z3 skip kept)", not reps(got) and not com._dg1["rec"],
      (reps(got), com._dg1))
com, logs = commander()
got = replay(com, "A1.2", 100, 110, lambda t: (0.0, 4.0 * (t - 100)), [unit("E1.1", 0, -10)], mv(0, 30),
             men=lambda t: 150 - t)
check("move target reached (within 20 m): repeats stop, \"withdraw ended: at its target\"",
      reps(got) and max(reps(got)) <= 104 and "DG1: A1.2 withdraw ended: at its target" in logs, (reps(got), logs))
com, logs = commander()
got = replay(com, "A1.2", 100, 106, lambda t: (0.0, 0.0), [unit("E1.1", 0, -80)], mv(0, 200))
check("enemy 80 m away: no withdraw, no repeat", not reps(got) and not com._dg1["rec"], reps(got))
com, logs = commander()
got = replay(com, "A1.1", 100, 106, lambda t: (0.0, 30.0 - 3.0 * (t - 100)), [unit("E1.2", 0, -20, 120, "inf", 40)],
             mv(0, -25), men=lambda t: 75 - (t - 100), kind="cav", width=22)
check("approach move near an enemy (hammer run, losing men): no record, no repeat",
      not reps(got) and not com._dg1["rec"], (reps(got), com._dg1["rec"]))

# --- 8. missing fields and errors
print("--- 8. robustness")
com, logs = commander(ex=types.SimpleNamespace(last={}))   # executor without "sent"
E = unit("E1.1", 0, -10)
E.pop("width")
A = unit("A1.2", 0, 0)
A.pop("width")
ok = True
try:
    tick(com, 100, [dict(A), dict(E)], mv(0, 200), "A1.2")
    r1 = tick(com, 102, [dict(A), dict(E)])
    r2 = tick(com, 104, [dict(A)])   # contact enemy vanished from the state
    r3 = tick(com, 106, [dict(A)])
except Exception as e:  # noqa
    ok = False
    r1 = r2 = r3 = repr(e)
check("no width, no ex.sent, contact enemy gone: no exception, no DG1 error, repeats go on",
      ok and r1 and r2 and r3 and not any("DG1: error" in l for l in logs), (r1, r2, r3, logs))
com, logs = commander()
com.ex.last["A1.4"] = mv(0, 200)


def boom(uid, o):
    raise ValueError("bad order")


st = state(301, [unit("A1.4", 0, 0), unit("E1.1", 0, -10)])
com._dis_prev = {"A1.4": (0.0, 0.0)}
a, b = DG.repeat(com, st, [], boom), DG.repeat(com, st, [], boom)
check("an error returns None and is logged once", a is None and b is None
      and len([l for l in logs if l.startswith("DG1: error ValueError")]) == 1, logs)
saved = DG._run
DG._run = lambda *a: 1 / 0
com, logs = commander()
com.ex.last["A1.4"] = mv(0, 200)
com._dis_prev = {"A1.4": (0.0, 0.0)}
r = G2.Commander.disengage(com, st, [])
DG._run = saved
check("hook falls back to the old rule on an error", r == [X.fmt("A1.4", mv(0, 200))]
      and any(l.startswith("Disengage: A1.4") for l in logs), (r, logs))

# --- 9. fix 19.11. (DG1_REAL, field only): game test 20261119_113034, 21 of 25 repeats with 0 men lost at 31-57 m
# (11:44:08-11:44:21 A1.2 four records on PA1 detour legs). A1.2 (width 16) 40 m from the pikes E1.2 (width 40): inside
# 25 m plus half widths (53 m), so the start of 17.11. took every new move there for a withdraw.
print("--- 9. fix 19.11.: a new withdraw needs real melee (field)")
PIKE = unit("E1.2", 0, -40, 192, "inf", 40)
AWAY = lambda t: (0.0, 2.0 * (t - 100))   # walks away at 2 m/s


def pre(com, uid, t0, t1, men, foes, width=16):
    """Ticks t0..t1 without an order (men history only)."""
    for t in range(t0, t1 + 1):
        tick(com, t, [unit(uid, 0, 0, men(t), "inf", width)] + [dict(f) for f in foes])


com, logs = commander()
got = replay(com, "A1.2", 100, 110, AWAY, [PIKE], mv(0, 300), width=16)
check("R1 field: fresh move 40 m from a wide pike, no losses: no record, no repeat (new move, no withdraw)",
      not reps(got) and not com._dg1["rec"] and not any(l.startswith("DG1") for l in logs), (reps(got), logs))
com, logs = commander()
got = replay(com, "A1.2", 100, 110, lambda t: (0.0, 0.0), [PIKE], mv(0, 300), width=16)
check("R2 field: the same move while the unit stands (old stuck path), no losses: no record",
      not reps(got) and not com._dg1["rec"], reps(got))
com, logs = commander()
pre(com, "A1.2", 92, 99, lambda t: 150 if t < 95 else 148, [PIKE])
got = replay(com, "A1.2", 100, 110, AWAY, [PIKE], mv(0, 300), men=lambda t: 148, width=16)
r_in = reps(got)
com, logs = commander()
pre(com, "A1.2", 86, 99, lambda t: 150 if t < 89 else 148, [PIKE])
got = replay(com, "A1.2", 100, 110, AWAY, [PIKE], mv(0, 300), men=lambda t: 148, width=16)
check("R3 field: 2 men lost 5 s before the order (10 s window): withdraw, first repeat at 102; lost 11 s before: none",
      r_in and r_in[0] == 102 and not reps(got), (r_in, reps(got)))
com, logs = commander()
got = replay(com, "A1.2", 100, 110, AWAY, [unit("E1.2", 0, -20, 192, "inf", 40)], mv(0, 300), width=16)
check("R4 field: enemy centroid 20 m away (within 25 m), no losses: withdraw as before, first repeat at 102",
      reps(got) and reps(got)[0] == 102, reps(got))
sg = T.Tactician(DB, log=lambda s: None)
sg.siege_def = lambda: True
sg.siege_wall_close = lambda u, m=None: False
com, logs = commander(sg)
got = replay(com, "A1.2", 100, 110, AWAY, [PIKE], mv(0, 300), width=16)
check("R5 siege: the R1 scene starts a withdraw as before (sieges unchanged), first repeat at 102",
      reps(got) and reps(got)[0] == 102, reps(got))
DG.DG1_REAL = False
com, logs = commander()
got = replay(com, "A1.2", 100, 110, AWAY, [PIKE], mv(0, 300), width=16)
DG.DG1_REAL = True
check("R6 DG1_REAL off: the R1 scene starts a withdraw (start of 17.11.)", reps(got) and reps(got)[0] == 102, reps(got))
check("R7 DG1_REAL is on by default (fix 19.11.)", DG.DG1_REAL is True and DG.START_LOSS_S == 10)

if fails:
    print("RESULT dg1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT dg1: OK (0 errors)")
