"""test_twai_dg1b.py - DG1b: every leave from a melee is repeated every 2 s until the unit is out (twai_disengage2.py,
hooks in twai_disengage._run). Owner rule 23.11., game test 20261123_014110 (inv_foot point 5): DG1 skipped moves of
20 m or less, the last 20 m, halts, zones and defends, and ended a record on every re-aim. Synthetic replays, offline.
Start: python test_twai_dg1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import types

import twai_disengage as DG
import twai_disengage2 as D2
import twai_exec as X
import twai_general2 as G2
import twai_tactics as T
import twai_vil5 as V5
V5.VIL5_ON = False   # VIL5 (07.12.): the 30 s cap became a re-check; E3 pins DG1b's cap of a unit losing men in contact

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TAC = T.Tactician(DB, log=lambda s: None)   # field battle
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, men=100, routing=False):
    return {"id": uid, "side": uid[0], "type": "x", "kind": "inf", "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": routing, "moving": True, "visible": True, "ammo": None, "general": False,
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True}


def commander():
    logs = []
    com = types.SimpleNamespace(ex=X.Executor(), tac=TAC, log=logs.append, _dis_t={}, _dis_n={}, _dis_prev={})
    return com, logs


def tick(com, t, units, order=None, uid="A1.2"):
    lines = []
    if order is not None:
        com.ex.last[uid] = order
        if hasattr(com.ex, "sent"):
            com.ex.sent[uid] = t
        lines = [X.fmt(uid, order)]
    st = {"tick": t, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}
    return [l for l in G2.Commander.disengage(com, st, lines) if l.startswith("o=%s," % uid)]


def replay(com, t0, t1, order, path=lambda t: (0.0, 0.0), men=lambda t: 200 - 2 * t + 200, foe=(0.0, -6.0),
           routing=lambda t: False, orders=None):
    """Ticks t0..t1 for A1.2 against E1.1; order goes out at t0, orders {t: order} later. Returns {t: lines}."""
    got = {}
    for t in range(t0, t1 + 1):
        x, z = path(t)
        us = [unit("A1.2", x, z, men(t), routing(t)), unit("E1.1", foe[0], foe[1], 120)]
        o = order if t == t0 else (orders or {}).get(t)
        got[t] = tick(com, t, us, o)
    return got


def reps(got, t0):
    return [t for t, ls in sorted(got.items()) if ls and t > t0]


def mv(x, z):
    return ("move", float(x), float(z), "run", 300.0, None)


def dglog(logs):
    return [l for l in logs if l.startswith("DG1b:")]


# --- 1. a 15 m leave in melee (PK1 style) is repeated every 2 s
com, logs = commander()
got = replay(com, 100, 115, mv(0, 15))
rec = com._dg1["rec"].get("A1.2")
check("L1 15 m leave in melee: a DG1b record (short move)", rec is not None and rec.get("dg1b") == "short move", rec)
check("L2 15 m leave repeated every 2 s", reps(got, 100) == list(range(102, 116, 2)), reps(got, 100))
check("L3 the repeat is the same move line", got[102] == [X.fmt("A1.2", mv(0, 15))], got[102])
check("L4 DG1b log at most once per 10 s", dglog(logs) == ["DG1b: A1.2 leave repeated (short move, 15 m)"] * 2,
      dglog(logs))
D2.DG1B_ON = False
com, logs = commander()
got = replay(com, 100, 115, mv(0, 15))
D2.DG1B_ON = True
check("L5 switch off: the 15 m leave is not repeated (DG1 FAR_M rule)", not reps(got, 100) and not com._dg1["rec"],
      (reps(got, 100), com._dg1["rec"]))

# --- 2. halt, zone, defend started in contact
com, logs = commander()
H = ("halt", 0.0, 10.0, 0.0, None)
got = replay(com, 100, 108, H)
check("H1 halt with a place started in melee: repeated every 2 s", reps(got, 100) == [102, 104, 106, 108]
      and got[102] == [X.fmt("A1.2", H)], (reps(got, 100), got[102]))
check("H2 halt record kind and log", com._dg1["rec"]["A1.2"]["dg1b"] == "halt"
      and dglog(logs)[:1] == ["DG1b: A1.2 leave repeated (halt, 10 m)"], dglog(logs))
com, logs = commander()
got = replay(com, 100, 104, ("defend", 0.0, 30.0, 40.0))
check("H3 defend started in melee: repeated", reps(got, 100) == [102, 104], reps(got, 100))
com, logs = commander()
got = replay(com, 100, 104, ("zone", 0.0, 30.0, "run"))
check("H4 zone started in melee: repeated", reps(got, 100) == [102, 104], reps(got, 100))
com, logs = commander()
got = replay(com, 100, 106, ("halt",))
check("H5 pure halt: no record, no DG1 error", not reps(got, 100) and not com._dg1["rec"]
      and not [l for l in logs if "error" in l], logs)
com, logs = commander()
got = replay(com, 100, 106, ("halt", 0.0, 1.0, 0.0, None))
check("H6 halt at the own spot (1 m): no leave, no record", not reps(got, 100) and not com._dg1["rec"], com._dg1)

# --- 3. start guards
com, logs = commander()
com.ex.last["A1.2"] = ("halt", 0.0, 10.0, 0.0, None)   # an old order, not sent now: the enemy attacked a holding unit
got = replay(com, 100, 106, None)
check("S1 old halt (not fresh) while attacked: no record", not reps(got, 100) and not com._dg1["rec"], com._dg1)
com, logs = commander()
got = replay(com, 100, 106, mv(0, -3), foe=(0.0, -7.0))
check("S2 short move toward the enemy (approach): no record", not reps(got, 100) and not com._dg1["rec"], com._dg1)
com, logs = commander()
got = replay(com, 100, 106, mv(0, 15), men=lambda t: 150, foe=(0.0, -20.0))
check("S3 enemy 20 m away and no losses (NR1: not fighting): no record", not reps(got, 100) and not com._dg1["rec"],
      com._dg1)

# --- 4. a re-aimed leave continues the record, a turn back ends it
com, logs = commander()
got = replay(com, 100, 110, mv(0, 200), orders={105: mv(40, 190)})
rec = com._dg1["rec"].get("A1.2")
check("C1 re-aim 40 m aside (12 deg): same record (start, foes kept)", rec is not None and rec["start"] == 100
      and rec["foes"] == ["E1.1"] and rec["dg1b"] == "re-aimed move", rec)
check("C2 re-aimed leave repeated every 2 s", reps(got, 100) == [102, 104, 107, 109]
      and got[107] == [X.fmt("A1.2", mv(40, 190))] and rec["n"] == 4, (reps(got, 100), rec))
com, logs = commander()
got = replay(com, 100, 106, mv(0, 200), orders={103: mv(200, 0)})
check("C3 a turn of 90 deg ends the record (new order)", "DG1: A1.2 withdraw ended: new order" in logs, logs)

# --- 5. RP1/TP1 attack ends it (no arbiter claim)
com, logs = commander()
got = replay(com, 100, 104, mv(0, 15))
com.ex.last["A1.2"] = ("attack", "E1.1", "melee")   # RP1 / TP1 / BK1 give the unit an attack
r = tick(com, 105, [unit("A1.2", 0, 0, 190), unit("E1.1", 0, -6, 120)])
check("A1 an RP1/TP1 attack ends the record: no repeat, \"new order\"", not r and not com._dg1["rec"]
      and "DG1: A1.2 withdraw ended: new order" in logs, (r, logs))

# --- 6. end conditions
com, logs = commander()
got = replay(com, 100, 120, mv(0, 200), path=lambda t: (0.0, 6.0 * (t - 100)), men=lambda t: 150)
check("E1 free: no losses, 35 m clear, 3 repeats", any(l.startswith("DG1: A1.2 free after") for l in logs)
      and not com._dg1["rec"], logs)
com, logs = commander()
got = replay(com, 100, 112, mv(0, 30), path=lambda t: (0.0, min(25.0, 3.0 * (t - 100))), foe=(0.0, -2.0))
check("E2 last 20 m of a long leave repeated while losing men", reps(got, 100) == list(range(102, 113, 2))
      and not [l for l in logs if "at its target" in l], (reps(got, 100), logs))
com, logs = commander()
got = replay(com, 100, 136, mv(0, 15), orders={133: mv(5, 15)})
check("E3 30 s cap, a re-aim within 45 deg stays capped", "DG1: A1.2 withdraw ended: 30 s cap" in logs
      and not reps({t: v for t, v in got.items() if t > 130}, 130), (reps(got, 100), logs))
com, logs = commander()
got = replay(com, 100, 106, mv(0, 15), routing=lambda t: t >= 104)
check("E4 routing ends the record", "DG1: A1.2 withdraw ended: routed" in logs and reps(got, 100) == [102], logs)

# --- 7. switch off identical, defaults
D2.DG1B_ON = False
com, logs = commander()
got = replay(com, 100, 110, mv(0, 200), orders={105: mv(40, 190)})
check("O1 switch off: the re-aim ends the old record (DG1 SAME_M rule)", "DG1: A1.2 withdraw ended: new order" in logs
      and com._dg1["rec"]["A1.2"]["start"] == 105, logs)
com, logs = commander()
got = replay(com, 100, 104, ("halt", 0.0, 10.0, 0.0, None))
check("O2 switch off: halt not repeated, kind() False", not reps(got, 100) and not D2.kind(("halt", 0.0, 10.0)), got)
D2.DG1B_ON = True
check("O3 defaults: switch on, guessed values", D2.DG1B_ON is True and D2.CONT_DEG == 45.0 and D2.MIN_LEAVE_M == 2.0
      and D2.LOG_S == 10 and DG.REPEAT_S == 2)

if fails:
    print("RESULT dg1b: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT dg1b: OK (0 errors)")
