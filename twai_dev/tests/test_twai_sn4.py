"""test_twai_sn4.py - SN4: cavalry street route by score, replan during the ride (twai_cavroute.py). Real city model of
Brundisium (as test_twai_sn3a.py). Target place n20 at (-71, 84) has two approaches from the square: n19-n20 (185 m,
arrival (-21, 59)) and n35-n23-n40-n20 (482 m, arrival (-38, 150)). Session 20261116_000814 (00:22:16): A1.13 rode the
shortest way into the front of its targets and never looked again. Start: python twai_dev\\tests\\test_twai_sn4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_cavdefence as _CD  # noqa: E402
_CD.CD_ON = False   # SN3a/SN3b/SN4 behaviour without SN5a (SN5a has its own checks in test_twai_sn5a.py)
import math
import os
import sys

import twai_cavroute as CR
import twai_paths as P
import twai_route as RT
import twai_stadt as S
import twai_streetcav as SC
import twai_streets as STR
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
fails, N = [], [0]
CAV, HOP, MIL, PRI, SWO = ("AOR_9_Campanian_Cav", "GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia",
                           "Rom_Principes_Early_Allied", "MERC_Ita_Mercenary_Swordsmen")
SHORT, LONG = "n19-n20", "n35-n23-n40-n20"
T20, A_SHORT, A_LONG = (-71.0, 84.0), (-21.0, 59.0), (-38.0, 150.0)


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def bear(p, q):
    """Bearing (clockwise from +z) from p towards q."""
    return math.degrees(math.atan2(q[0] - p[0], q[1] - p[1]))


def un(uid, typ, x, z, men=150, kind="inf", b=0.0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": b, "general": uid == "A1.1"}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def defender(units):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, 50), {})
    return td, log


def plan(units, tid="E1.4", pin=None):
    td, log = defender(units)
    st = mkst(units, 60)
    rt, why = SC.plan_route(td, st, st["by_id"]["A1.2"], st["by_id"][tid], st["by_id"][pin] if pin else None)
    return rt, why, td, log


def step_to(u, tg, speed=7.0):
    d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
    if d > 0.5:
        s = min(speed, d)
        u["x"] += (tg[0] - u["x"]) / d * s
        u["z"] += (tg[1] - u["z"]) / d * s


GEN = un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav")
A12 = un("A1.2", CAV, 85, 37, 47, kind="cav")
A13 = un("A1.3", HOP, -85, 90)                 # pins E1.4 from the west (closes no street of the two)
A16 = un("A1.6", MIL, -38, 80)                 # own foot on the narrow street n19-n20: closes it
B_SHORT, B_LONG = bear(T20, A_SHORT), bear(T20, A_LONG)
CR.CR_ON = True
probe = un("E1.4", PRI, *T20)
_td, _l = defender([GEN, A12, probe])
check("precondition: Principes count as spears, mercenary swordsmen do not",
      STR.Spread.spear(_td, probe) and not STR.Spread.spear(_td, un("E1.4", SWO, *T20)))

# ---------------------------------------------------------------- 1. choice by score
print("--- 1. route choice by score")
rt, why, td, log = plan([GEN, A12, un("E1.4", PRI, *T20, b=B_SHORT)])
check("spear faces the shortest arrival: the longer %s is taken (%s)" % (LONG, rt and (rt["names"], rt["side"])),
      rt is not None and rt["names"] == LONG and rt["side"] != "front", why)
check("... and remembers the shortest (front of spear, forbidden)", rt is not None and rt.get("short") is not None
      and "front of spear E1.4" in rt["short"][0], rt and rt.get("short"))
SC_ = [GEN, A12, un("E1.4", SWO, *T20, b=B_SHORT)]
rt, why, td, log = plan(SC_)
check("swordsmen face the shortest arrival: flank by %s (482 m + %d) before front (185 m + %d)" % (
    LONG, CR.CR_FLANK_M, CR.CR_FRONT_M), rt is not None and rt["names"] == LONG, rt and (rt["names"], rt.get("score")))
rt, why, td, log = plan([GEN, A12, un("E1.4", SWO, *T20, b=B_LONG)])
check("swordsmen face the long arrival: the shortest %s (flank) is kept" % SHORT,
      rt is not None and rt["names"] == SHORT and rt.get("short") is None, rt and (rt["names"], rt.get("side")))
old = SC.SC_MAX_EXTRA_M
SC.SC_MAX_EXTRA_M = 200.0
rt, why, td, log = plan([GEN, A12, un("E1.4", PRI, *T20, b=B_SHORT)])
SC.SC_MAX_EXTRA_M = old
check("length limit (SC_MAX_EXTRA_M 200) still holds: no too long way, the spear front stays forbidden: no route",
      rt is None and "front of spear" in why, (rt and rt["names"], why))
CR.CR_ON = False
rt, why, td, log = plan([GEN, A12, un("E1.4", PRI, *T20, b=B_SHORT)])
CR.CR_ON = True
check("switch CR_ON off: the shortest as before (SN3a)", rt is not None and rt["names"] == SHORT, rt and rt["names"])

# ---------------------------------------------------------------- 2. free spears near the arrival
print("--- 2. free enemy spears near the arrival point")
st = mkst([GEN, A12, un("E1.4", SWO, *T20), un("E1.9", PRI, A_LONG[0], A_LONG[1] + 30, b=180.0)], 60)
td, log = defender(st["units"])
s, sd, bad = CR.score(td, st, st["by_id"]["E1.4"], A_LONG, 100.0)
check("free spear 30 m away facing the arrival: forbidden (%s)" % bad, bad is not None and "free spear E1.9" in bad)
st["by_id"]["E1.9"]["bearing"] = 0.0
s2, sd, bad2 = CR.score(td, st, st["by_id"]["E1.4"], A_LONG, 100.0)
check("... turned away: allowed, no spear penalty", bad2 is None and s2 < s, (bad2, s, s2))
st["by_id"]["E1.9"].update(x=-16.0, z=191.0, bearing=bear((-16, 191), A_LONG))   # on S1, 46 m away
s3, sd, bad3 = CR.score(td, st, st["by_id"]["E1.4"], A_LONG, 100.0)
check("... 46 m away facing it: allowed with +%d" % CR.CR_SPEAR_M, bad3 is None and abs(s3 - s2 - CR.CR_SPEAR_M) < 1.0,
      (bad3, s2, s3))

# ---------------------------------------------------------------- 3. replan during the ride (SN3a rider)
print("--- 3. replan during the ride")


def ride(units, turn_at, turn, ticks=14):
    """A1.2 rides against E1.4; at tick turn_at E1.4 turns to bearing turn. Returns (log, last order, record)."""
    units = [dict(u) for u in units]
    rider, by = units[1], {u["id"]: u for u in units}
    td, log = defender(units)
    g = None
    for tick in range(100, 100 + ticks):
        if tick == turn_at:
            by["E1.4"]["bearing"] = turn
        st = mkst(units, tick)
        gs = SC.groups(td, st, [u for u in st["units"] if u["side"] == "E"], [], set())
        g = next((x for x in gs if "A1.2" in x["units"]), None)
        if g is not None and g.get("to"):
            step_to(rider, g["to"])
    return log, g, td._streetcav["rec"].get("A1.2")


L1, g, r = ride([GEN, A12, A13, un("E1.4", SWO, *T20, b=B_SHORT)], 106, B_LONG)
check("start on the flank way %s" % LONG, any("Street cav: A1.2 rides %s" % LONG in s for s in L1), L1[:6])
check("log: route %s ... instead of the shortest (front, ...)" % LONG, any(
    "Street cav: A1.2 route %s (flank of E1.4" % LONG in s and "instead of the shortest (front" in s for s in L1))
ch = [s for s in L1 if "changes route on the way" in s]
check("E1.4 turns to the long arrival: the rider changes to %s (%s)" % (SHORT, ch[:1]),
      len(ch) == 1 and "E1.4 turned" in ch[0] and r is not None and math.dist(r["knots"][-1], A_SHORT) < 15.0, L1[-4:])
L2, g, r = ride([GEN, A12, A13, un("E1.4", SWO, *T20, b=B_SHORT)], 999, 0.0)
check("nothing changes: the route is kept (no change line)", not any("changes route" in s for s in L2) and r is not None
      and math.dist(r["knots"][-1], A_LONG) < 15.0, L2[-3:])
check("hysteresis: 700 against 800 (12%) no, 500 against 800 yes, 50 against 80 (30 m) no",
      not CR.better(700, 800) and CR.better(500, 800) and not CR.better(50, 80))
L3, g, r = ride([GEN, A12, A13, A16, un("E1.4", PRI, *T20, b=bear(T20, (-85, 90)))], 106, B_LONG)
check("spear turns to the only arrival (n19-n20 closed by A1.6): the ride ends, old orders", r is None and g is None
      and any("Street cav: A1.2 ends the ride: front of spear E1.4" in s for s in L3), L3[-3:])

# ---------------------------------------------------------------- 4. siege attack cavalry (twai_streets.Spread)
print("--- 4. siege attack: front_ways and drop_now")
st = mkst([GEN, A12, un("E1.4", SWO, *T20, b=B_SHORT)], 60)
td, log = defender(st["units"])
_k, src = SC._src(city, (A12["x"], A12["z"]))
fr = {"edge": None, "node": 20, "foes": [st["by_id"]["E1.4"]]}
ws = CR.front_ways(td, st, fr, fr["foes"], src, set())
best = min(ws, key=lambda w: w[0]) if ws else None
check("front_ways: soft target faces the short way: the long way scores best (%s)" % (best and round(best[0])),
      best is not None and len(ws) == 2 and best[1] == max(x[1] for x in ws), ws and [round(w[0]) for w in ws])
w = RT.Walker()
w.start("A1.2", "E1.4", [(121.0, 91.0), A_LONG], 100)
pl = {"knots": [(121.0, 91.0), A_LONG], "cav": True}
st = mkst([GEN, A12, un("E1.4", PRI, *T20, b=B_LONG)], 100)
first = CR.drop_now(td, st, st["by_id"]["A1.2"], pl, w, st["by_id"])
st = mkst([GEN, A12, un("E1.4", PRI, *T20, b=B_LONG)], 105)
check("drop_now: spear target turned to the arrival: the way is dropped after %d s" % CR.CR_REPLAN_S,
      not first and CR.drop_now(td, st, st["by_id"]["A1.2"], pl, w, st["by_id"]) and any(
          "cavalry A1.2 drops its way to E1.4: front of spear E1.4" in s for s in log), log[-2:])

print("%d checks, %d FAIL" % (N[0], len(fails)))
print("RESULT sn4: " + ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
