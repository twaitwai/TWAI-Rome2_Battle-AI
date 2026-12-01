"""test_twai_wdr1.py - WDR1: siege attack, a blocked wall door (twai_walldoor.py). Free own units on the walkway whose wall
door is held by enemies at its foot, or where one of ours did not get down in time, walk along the walkway to the
nearest free wall door and go down there; units in melee stay; all doors blocked: old behaviour. Pure logic on the real
wall doors of greek_port_a, the module step with a small fake siege, and the full SiegeAttack.pincer_step with the
switch on and off (owner session 20261201_182202, doors 69 and 21 at the West gate).
Start: python twai_dev\\tests\\test_twai_wdr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import types

import twai_paths as P
import twai_siege as SG
import twai_tactics as T
import twai_walldoor as WD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  (no twai_karten in %s or no twai_units.json)" % KARTEN)
    print("RESULT wdr1: OK (0 errors, skipped)")
    sys.exit(0)
import twai_stadt as S  # noqa: E402

city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
DOORS = SG.wall_doors(city)
if not DOORS:
    print("SKIP  (no wall doors: twai_mauer_objekte.zip missing)")
    print("RESULT wdr1: OK (0 errors, skipped)")
    sys.exit(0)
BY = {d["k"]: d for d in DOORS}
LINES = SG._lines(city, 28)
WALL, GROUND = 17.1, 2.4
SPEAR = "Rom_Hastati"


def un(uid, x, z, alt=GROUND, routing=False, typ=SPEAR):
    return {"id": uid, "side": uid[0], "kind": "inf", "type": typ, "x": float(x), "z": float(z), "men": 144,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": alt, "bearing": 0.0, "general": uid == "A1.1",
            "spear": False}


def foot_of(k, m=0.0):
    """A point m metres further inside from the foot of wall door k (along top -> ground)."""
    d = BY[k]
    v = (d["ground"][0] - d["top"][0], d["ground"][1] - d["top"][1])
    L = math.hypot(*v) or 1.0
    return (d["ground"][0] + v[0] / L * m, d["ground"][1] + v[1] / L * m)


def on_wall(x, z):
    return SG.walk_point(city, x, z)


# ---------------------------------------------------------------- A. pure logic on the real doors
print("--- A. blocked doors and the nearest free one (greek_port_a, doors 21, 69, 67 on one walkway line)")
f69 = foot_of(69, 5.0)
G = [un("E1.5", *f69)]
check("an enemy 5 m inside the foot of door 69: blocked ('1 enemy at its foot')",
      WD.blocked(100, BY[69], G, {}) == "1 enemy at its foot", WD.blocked(100, BY[69], G, {}))
check("the same enemy 40 m away: not blocked", WD.blocked(100, BY[69], [un("E1.5", *foot_of(69, 40.0))], {}) is None)
FAIL = {69: (100, "A1.2")}
check("door where A1.2 did not get down: blocked for WD_FAIL_S, free again afterwards",
      "A1.2 did not get down" in (WD.blocked(150, BY[69], [], FAIL) or "") and WD.blocked(100 + WD.WD_FAIL_S, BY[69], [], FAIL) is None)
me = on_wall(-128.0, 80.0)          # on the walkway between door 21 (s 836) and door 69 (s 864)
r = WD.free_door(100, me, DOORS, G, {}, LINES, SG._nearest, skip=69)
check("from the walkway near door 69, 69 blocked: the nearest free door along the wall is 21 (%s)" % (r and r[1]["k"]),
      r and r[1]["k"] == 21 and r[0] < 30.0, r)
G2 = G + [un("E1.6", *foot_of(21, 5.0))]
r = WD.free_door(100, me, DOORS, G2, {}, LINES, SG._nearest, skip=69)
check("21 blocked too: the next free door along the wall, 67 (%s, %.0f m)" % (r and r[1]["k"], r[0] if r else -1),
      r and r[1]["k"] == 67, r)
line0 = SG._nearest(LINES, *me)[3]
G3 = [un("E1.%d" % (10 + i), *foot_of(d["k"], 14.0)) for i, d in enumerate(DOORS)]
check("every door blocked: None (old behaviour)", WD.free_door(100, me, DOORS, G3, {}, LINES, SG._nearest) is None)
r = WD.free_door(100, me, [d for d in DOORS if SG._nearest(LINES, *d["top"])[3] != line0], [], {}, LINES, SG._nearest)
check("doors of another walkway line are never taken (not reachable along the wall)", r is None, r)

# ---------------------------------------------------------------- B. module step with a small fake siege
print("--- B. WD.step on pincer jobs")


class FakeTac:
    def __init__(self):
        self.city, self.logs = city, []

    def elevated(self, u):
        return u.get("alt", 0) > 10.0

    def contacts(self, u, units):
        return [x for x in units if math.hypot(x["x"] - u["x"], x["z"] - u["z"]) < 35.0]

    def log(self, s):
        self.logs.append(s)


def job(k, stage="top", t=100, kind="pincer"):
    d = BY[k]
    return {"door": k, "top": tuple(d["top"]), "ground": tuple(d["ground"]), "stage": stage, "t": t, "side": 1, "kind": kind}


def fake(jobs):
    return types.SimpleNamespace(tac=FakeTac(), pincer=jobs)


wp = on_wall(-128.0, 80.0)
a7 = un("A1.7", wp[0], wp[1], WALL)
sa = fake({"A1.7": job(69)})
WD.step(sa, {"tick": 110}, G, {"A1.7": a7}, DOORS)
p = sa.pincer["A1.7"]
check("free unit on the walkway, its door 69 blocked: new door 21, stage top, timer reset (%s)" % p["door"],
      p["door"] == 21 and p["stage"] == "top" and p["t"] == 110 and p["top"] == tuple(BY[21]["top"]), p)
check("log: 'WDR1: A1.7: the wall door at building 69 is blocked (1 enemy at its foot): walks ... to ... 21'",
      any(s.startswith("WDR1: A1.7: the wall door at building 69 is blocked (1 enemy") and "building 21" in s
          for s in sa.tac.logs), sa.tac.logs)
sa = fake({"A1.7": job(69)})
WD.step(sa, {"tick": 110}, [un("E1.5", wp[0] + 5.0, wp[1] + 5.0)] + G, {"A1.7": a7}, DOORS)
check("in melee (an enemy on the ground within WD_MELEE_M): stays at its door (the main assault)",
      sa.pincer["A1.7"]["door"] == 69 and not sa.tac.logs, sa.tac.logs)
sa = fake({"A1.7": job(69)})
WD.step(sa, {"tick": 110}, G + [un("E1.8", wp[0] + 20.0, wp[1], WALL)], {"A1.7": a7}, DOORS)
check("in contact with an enemy on the wall: stays", sa.pincer["A1.7"]["door"] == 69, sa.pincer)
a2 = un("A1.2", *on_wall(*BY[69]["top"]), alt=WALL)
sa = fake({"A1.2": job(69, "down", 100, "down")})
WD.step(sa, {"tick": 100 + SG.ATT_PINCER_STAGE_S}, [], {"A1.2": a2}, DOORS)
p = sa.pincer["A1.2"]
check("did not get down in %d s (still on the wall, door free of enemies): the door counts as blocked, A1.2 walks on "
      "to another door (%s)" % (SG.ATT_PINCER_STAGE_S, p["door"]),
      p["door"] != 69 and p["stage"] == "top" and sa._wdr1["fail"].get(69, (0, ""))[1] == "A1.2"
      and any("WDR1: A1.2 did not get down at the wall door of building 69" in s for s in sa.tac.logs), (p, sa.tac.logs))
sa = fake({"A1.2": job(69, "down", 100, "down")})
a2g = dict(a2, alt=GROUND)
WD.step(sa, {"tick": 100 + SG.ATT_PINCER_STAGE_S}, G, {"A1.2": a2g}, DOORS)
check("a unit already down (not elevated): untouched", sa.pincer["A1.2"]["door"] == 69 and not sa.tac.logs, sa.tac.logs)
sa = fake({"A1.7": job(69)})
WD.step(sa, {"tick": 110}, G3, {"A1.7": a7}, DOORS)
WD.step(sa, {"tick": 111}, G3, {"A1.7": a7}, DOORS)
check("every door blocked: keeps door 69 (old behaviour), one log line",
      sa.pincer["A1.7"]["door"] == 69 and sum("every other wall door" in s for s in sa.tac.logs) == 1, sa.tac.logs)
sa = fake({"A1.7": job(21)})
WD.step(sa, {"tick": 110}, G, {"A1.7": a7}, DOORS)
check("its door free: nothing changes, no log", sa.pincer["A1.7"]["door"] == 21 and not sa.tac.logs, sa.tac.logs)

# ---------------------------------------------------------------- C. full SiegeAttack.pincer_step, switch on and off
print("--- C. full pincer_step (greek_port_a, West gate broken), switch on and off")
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
ATT = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}


def sto(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(v) for v in units], "buildings": {65: {"health": 0.0, "owner": 1.0}},
          "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {v["id"]: v for v in st["units"]}
    return st


def full(on):
    SG.ATT_WALL_DOOR = on
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle, t.city, t.city_ok, t.place_fn = ATT, city, True, city.place_of
    t.elevated = lambda u: u.get("alt", 0) > 10.0
    arm = [un("A1.1", -423, 338), a7]
    foes = G + [un("E1.2", 60, 60)]
    t.step(sto(arm + foes, 1))
    sa = t.siege_attack
    sa.phase, sa.phase_t = "city", 300
    sa.docked = {21: {"pos": (-144.0, 68.0), "to": on_wall(-142.0, 64.0), "since": 290, "by": "A1.5", "sent": 0}}
    sa.pincer = {"A1.7": job(69, "top", 300)}
    gs = sa.step(sto(arm + foes, 301), foes, set())
    SG.ATT_WALL_DOOR = True
    return sa, gs, logs


s1, g1, L1 = full(True)
p = s1.pincer.get("A1.7") or {}
o = [g for g in g1 if "A1.7" in g["units"]]
check("switch on: A1.7 walks along the walkway to door 21 instead of the blocked door 69 (%s, %s)" % (
      p.get("door"), o[:1] and o[0]["name"]), p.get("door") == 21 and o and o[0]["name"].startswith("Pincer")
      and any(s.startswith("WDR1:") for s in L1), (p, o, [s for s in L1 if "A1.7" in s][:4]))
s0, g0, L0 = full(False)
p0 = s0.pincer.get("A1.7") or {}
check("switch off: the old behaviour, A1.7 keeps door 69, no WDR1 line", p0.get("door") == 69
      and not any(s.startswith("WDR1:") for s in L0), (p0, [s for s in L0 if "A1.7" in s][:4]))

# owner 01.12.2026: never through enemies to a free door; a fight of ours on the way sends it the other direction
def line_near(lines, x, z):     # one straight walkway along x (line 0, arc length = x)
    return (abs(z), (x, 0.0), (1.0, 0.0), 0, x)


DOORS = [{"k": 1, "top": (-100.0, 0.0), "ground": (-100.0, 20.0)}, {"k": 2, "top": (60.0, 0.0), "ground": (60.0, 20.0)}]
me = (0.0, 0.0)
b = WD.free_door(0, me, DOORS, [], {}, [1], line_near)
check("fought 1: without fights the nearest free door (60 m east) is taken", b and b[1]["k"] == 2, b)
foe = {"id": "E1.5", "x": 30.0, "z": 0.0}
mine = {"id": "A1.2", "x": 35.0, "z": 0.0}
sp = WD.fought_spots([1], line_near, [foe], [mine], "A1.7")
b = WD.free_door(0, me, DOORS, [], {}, [1], line_near, fought=sp)
check("fought 2: an enemy one of ours fights on the way east: the other direction (door 1 west)",
      sp == [(0, 30.0)] and b and b[1]["k"] == 1, (sp, b))
sp2 = WD.fought_spots([1], line_near, [foe], [{"id": "A1.7", "x": 33.0, "z": 0.0}], "A1.7")
check("fought 3: an enemy fought only by the walker itself does not count", sp2 == [], sp2)
sp3 = WD.fought_spots([1], line_near, [foe], [{"id": "A1.2", "x": 80.0, "z": 0.0}], "A1.7")
b3 = WD.free_door(0, me, DOORS, [], {}, [1], line_near, fought=sp3)
check("fought 4: an unfought enemy on the way leaves the door (the pincer meets it and fights it first)",
      sp3 == [] and b3 and b3[1]["k"] == 2, (sp3, b3))
sp4 = [(0, 30.0), (0, -50.0)]
check("fought 5: fights on both ways: no free door (keeps its door)",
      WD.free_door(0, me, DOORS, [], {}, [1], line_near, fought=sp4) is None)

if fails:
    print("RESULT wdr1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT wdr1: OK (0 errors)")
