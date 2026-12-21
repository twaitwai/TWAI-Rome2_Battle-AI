"""WD1 (2026-11-10, sessions 20261110_195739 and 20261110_204300): withdraw once. One withdraw line starts the game's
own "withdrawing"; the tactician sends no leg and no second line while the unit moves. A unit that stands gets the line
again (WD_ONCE_RETRIES times), then the old legs. Run: PYTHONPATH=. python3 test_twai_wd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_withdrawaway as _WAFX
_WAFX.WAF1_ON = False   # WAF1 off here (this file checks the first withdraw line, WAF1 puts a run move before it; test_twai_waf1.py checks WAF1)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


import twai_paths as P    # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_exec as X     # noqa: E402
import twai_tactics as T  # noqa: E402
T.WD_FORCE_ON = False       # WF1 default off here (this file checks withdraw once; test_twai_1111b.py checks the enforced withdraw)

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS:
    print("SKIP  (no twai_units.json)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
WALL, GROUND = 17.1, 2.4


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0, bearing=0.0, routing=False):
    t = typ.lower()
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": bearing,
            "general": uid == "A1.1", "spear": any(w in t for w in X.SPEAR_WORDS)}


def mkst(units, tick, vehicles=None, buildings=None, caps=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {},
          "vehicles": vehicles or {}, "caps": set(CAPS if caps is None else caps)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp_of(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def field_tac(roles, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (4.0, 391.0), (4.0, 100.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    return t



FAILS = [0]


def check(name, ok, info=None):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or info is None else "   <- %r" % (info,)))
    if not ok:
        FAILS[0] += 1


ROLES = {"A1.1": "general", "A1.3": "line1"}
FOES = [un("E1.%d" % i, "Rom_Hastati", -60 + 30 * i, 380, 160) for i in range(2, 5)]


def run(speed, ticks, once=True, routing_from=None):
    """speed(k) = metres the unit moves per tick (the game's withdraw), returns tactician, log, per tick (task, in wd_pass, kicked)."""
    T.WD_ONCE = once
    L = []
    t = field_tac(ROLES, L)
    t.start_center, t.foe_start_center = (4.0, 391.0), (0.0, 100.0)
    t.withdrawn |= {"A1.3"}
    t.hopeless = True
    z, res = 600.0, []
    for k in range(ticks):
        z += speed(k)
        u = un("A1.3", "Rom_Principes", 80, z, 120, routing=bool(routing_from is not None and k >= routing_from))
        t.wd_pass, t.kick = set(), set()
        g = t.wd_group(mkst([u] + FOES, 1000 + k), u, FOES, "battle hopeless")
        res.append((g["task"], "A1.3" in t.wd_pass, "A1.3" in t.kick))
    T.WD_ONCE = True
    return t, L, res


print("--- 1. session 20261110_204300: the unit runs after one withdraw line")
t, L, res = run(lambda k: 0.0 if k < 5 else 3.0, 120)     # foot: turns round for 5 s, then runs 3 m/s
check("every group is withdraw, never a move (%s)" % sorted(set(r[0] for r in res)), all(r[0] == "withdraw" for r in res))
check("no line is let through again (wd_pass stays empty)", not any(r[1] for r in res))
check("no resend is asked from the executor (kick)", not any(r[2] for r in res))
check("no leg and no retry in the log", not any("leg" in l or "again" in l for l in L), L)

print("--- 2. slow start (7 m in the first 6 s, the case that got a leg in both sessions)")
t, L, res = run(lambda k: 1.2 if k < 6 else 3.0, 60)
check("still only withdraw (%s)" % sorted(set(r[0] for r in res)), all(r[0] == "withdraw" for r in res))
check("no retry", not any(r[1] or r[2] for r in res))

print("--- 3. the unit stands: withdraw again, no march order, at most WD_ONCE_RETRIES times")
t, L, res = run(lambda k: 0.0, (T.WD_ONCE_RETRIES + 1) * T.WD_ONCE_RETRY_S)
retry = [k for k, r in enumerate(res) if r[1]]
check("first retry after WD_ONCE_RETRY_S = %d s (%s)" % (T.WD_ONCE_RETRY_S, retry[:1]), retry[:1] == [T.WD_ONCE_RETRY_S], retry)
check("%d retries (%d)" % (T.WD_ONCE_RETRIES, len(retry)), len(retry) == T.WD_ONCE_RETRIES, retry)
check("a retry is a withdraw line let through and kicked", all(res[k] == ("withdraw", True, True) for k in retry))
check("between the retries no line passes", all(not res[k][1] for k in range(len(res)) if k not in retry))
check("no move while retries are left", all(r[0] == "withdraw" for r in res))
check("the log names the retry", any("withdraw again (try 1 of" in l for l in L), L)

print("--- 4. after the retries the old legs take over")
t, L, res = run(lambda k: 0.0, (T.WD_ONCE_RETRIES + 1) * T.WD_ONCE_RETRY_S + 30)
tail = res[(T.WD_ONCE_RETRIES + 1) * T.WD_ONCE_RETRY_S:]
check("a move (leg) comes (%s)" % sorted(set(r[0] for r in tail)), any(r[0] == "move" for r in tail))
check("the legs are let through (wd_pass)", all(r[1] for r in tail))
check("the log says so", any("legs towards the map edge" in l for l in L), L)

print("--- 5. a routing unit gets no retry")
t, L, res = run(lambda k: 0.0, 60, routing_from=10)
check("no retry for a routing unit", not any(r[1] for r in res))

print("--- 6. a retry that works ends the retries")
t, L, res = run(lambda k: 0.0 if k < 25 else 4.0, 120)
check("exactly one retry (%d)" % sum(1 for r in res if r[1]), sum(1 for r in res if r[1]) == 1)
check("only withdraw", all(r[0] == "withdraw" for r in res))

print("--- 7. switch off: the old behaviour (leg after WD_STUCK_S)")
t, L, res = run(lambda k: 1.2, 20, once=False)
check("WD_ONCE off: a leg after the slow start (the fault of the sessions)", any(r[0] == "move" for r in res), res[:10])

print("--- 8. commander filter: the first line passes as fresh, later lines for the unit are dropped")
import twai_general2 as G2   # noqa: E402
check("hands_off filter present in the commander", "hands_off" in open(G2.__file__, encoding="utf-8").read())

print()
print("%d fails" % FAILS[0])
sys.exit(FAILS[0])
