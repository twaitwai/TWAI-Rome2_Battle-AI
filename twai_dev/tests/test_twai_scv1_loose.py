"""test_twai_scv1_loose.py - SCV1 fix 22.12. (twai_cavloose): riders ride at free missile units when no free spear can help
them. Real city model greek_port_a, scene of game test 20261222_004718 (riders waited outside the open West gate).
Start: python twai_dev\\tests\\test_twai_scv1_loose.py"""
import _twaipath  # noqa: F401,E402
import math
import os
import sys

import twai_cavloose as LO
import twai_paths as P
import twai_siege as SG  # noqa: F401
import twai_siegecav as SCV
import twai_stadt as S
import twai_streets as STR
import twai_tactics as T

fails, n = [], [0]


def check(name, ok, info=""):
    n[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:900]))
    if not ok:
        fails.append(name)


GAME = P.game_dir()
KARTEN, UNITS = P.data_path(GAME, "twai_karten"), P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
WG = {g["name"]: g for g in city.gates}["West gate"]
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
FOOT, SPEAR, CAV, BOW, SWORD = "Rom_Triarii", "Gre_Hoplites", "Rom_Equites", "Gre_Cretan_Archers", "Rom_Principes"


def un(uid, typ, x, z, men=150, kind="inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men, "routing": False,
            "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False, "ammo": None, "range": 0,
            "width": 20.0, "idle": False, "alt": 2.4, "bearing": 0.0, "general": uid == "A1.1"}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "vehicles": {}, "caps": set(CAPS),
          "buildings": {WG["k"]: {"health": 0.0, "owner": 1.0}}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


GEN = un("A1.1", "Rom_General", -423, 338, 48, "cav")
HOLD = un("A1.9", FOOT, -125, 85)                 # holds the gate area, pins nobody
R = un("A1.13", CAV, -164, 75, 80, "cav")
BOWS = [un("E1.12", BOW, 28.5, 37.4, 120), un("E1.13", BOW, 10, 38, 50)]


def scene(foes, own=(), on=True, ticks=14, village=False):
    LO.LOOSE_ON = on
    logs, units = [], [GEN, HOLD, R] + list(own) + foes
    ta = T.Tactician(DB, log=logs.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    ta.step(mkst(units, 1))
    sa = ta.siege_attack
    sa.phase, sa.phase_t, sa.docked, sa.follow = "city", 0, {}, {}
    sa.village = village
    for t in range(100, 100 + ticks):
        st = mkst(units, t)
        sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
    LO.LOOSE_ON = True
    return ta, sa, logs, units


def plan(sa):
    return sa.spread.plan.get("A1.13")


def tail(logs):
    return [x for x in logs if "SCV1" in x or "cavalry" in x or "rror" in x][-6:]


ta, sa, L, _ = scene(BOWS)
p = plan(sa)
check("free archers near the square, no spear: the rider outside is admitted and rides at them", p and p["loose"] and
      set(p["eids"]) <= {"E1.12", "E1.13"}, tail(L))
check("the log says why (free missiles)", any("rides by the streets" in x and LO.WHY in x for x in L), tail(L))
check("the gate opens for the riders without a pinned enemy", any("free missiles without a spear" in x for x in L), tail(L))
ta, sa, L, _ = scene(BOWS, on=False)
check("switch off: no ride, as before", plan(sa) is None and not any("rides by the streets" in x for x in L), tail(L))
ta, sa, L, _ = scene(BOWS, village=True)
check("village attack: the rule stays off", LO.targets(sa, mkst([], 1), [], {}) == {} and not LO.on(sa))

NEAR = un("E1.1", SPEAR, 60, 20)                  # 36 m from E1.12, 53 m from E1.13
ta, sa, L, _ = scene(BOWS + [NEAR])
check("a free spear beside them: no ride", plan(sa) is None, tail(L))
check("... and the log names the spear", any("no target: free spear E1.1" in x for x in L), tail(L))
PINNER = un("A1.4", FOOT, 75, 5)
ta, sa, L, _ = scene(BOWS + [NEAR], own=[PINNER])
F = STR.fronts(city, STR.Spread.live(sa, BOWS + [NEAR]))
st = mkst([GEN, HOLD, R, PINNER] + BOWS + [NEAR], 200)
loose = {e["id"] for v in LO.targets(sa, st, BOWS + [NEAR], F).values() for e in v}
check("the same spear pinned by own foot does not protect them", {"E1.12", "E1.13"} & loose, (loose, F.keys()))
FAR = un("E1.1", SPEAR, 28.5 + 65, 37.4 - 60)
st = mkst([GEN, HOLD, R] + BOWS + [FAR], 200)
live = BOWS + [FAR]
loose = {e["id"] for v in LO.targets(sa, st, live, STR.fronts(city, live)).values() for e in v}
check("a free spear 88 m away does not protect them", "E1.12" in loose, loose)
SW = [un("E1.5", SWORD, 28.5, 37.4)]
check("free melee foot is no free target", LO.targets(sa, mkst([GEN, R] + SW, 200), SW, STR.fronts(city, SW)) == {})

print("--- the ride ends when a spear comes")
ta, sa, L, units = scene(BOWS)
sp, r = sa.spread, plan(sa)
eid = sp.walker.rec["A1.13"]["eid"]
t = next(b for b in BOWS if b["id"] == eid)


def drops(dx, at=None):
    v = dict(R)
    if at:
        v["x"], v["z"] = at
    foes = BOWS + [un("E1.1", SPEAR, t["x"] + dx, t["z"])]
    st = mkst([GEN, HOLD, v] + foes, 300)
    return LO.drop(sp, sa, st, v, r, {f["id"]: f for f in foes})


check("spear 55 m from the target: the ride goes on (margin)", drops(55) is False)
check("spear 30 m from the target, rider outside: ends, waits outside (no lurk)", drops(30) is True and
      "A1.13" not in LO.CA._mem(sp)["lurk"], L[-2:])
check("... rider inside: ends and lurks (SN4b)", drops(30, (-60, 90)) is True and LO.CA._mem(sp)["lurk"]["A1.13"]["eid"] == eid)
check("... rider already at the target: fights on", drops(30, (t["x"] - 5, t["z"])) is False)
r["loose"] = False
check("a ride at a pinned enemy is not touched by this rule", drops(30) is False)
check("no error line", not any("rror" in x for x in L), tail(L))

print("--- a spear in the way")
r["loose"] = True


def shunned(b, own, at=(100, 40)):
    e, v = un("E1.1", SPEAR, 75, 40, 90), dict(R)
    e["bearing"], (v["x"], v["z"]) = b, at
    LO.CA._mem(sp)["pin"].clear()
    r.pop("lo_go", None)
    for k in range(8):
        st = mkst([GEN, HOLD, v] + own + [e], 400 + k)
        res = LO.shun(sp, sa, st, v, r, [e], lambda f: True)(e)
    return res


EAST = LO.CR.off_front(dict(un("E1.1", SPEAR, 75, 40), bearing=90.0), (100, 40))
back, front = (270.0, 90.0) if EAST < 90 else (90.0, 270.0)
PIN2 = [un("A1.4", FOOT, 60, 40)]
check("pinned by own foot, the rider behind it: the ride goes on (strikes its rear)", shunned(back, PIN2) is False)
check("pinned, but the rider at its front: the ride ends", shunned(front, PIN2) is True)
check("a free spear in the way: the ride ends, from every side", shunned(back, []) is True and shunned(front, []) is True)
r["loose"] = False
check("other rides keep the old rule", shunned(back, PIN2) is True)

print("--- replay 20261222_004718, 00:57:52 (enemy spots of the end state, own spots of the trace)")
G = {"E1.1": ("GAR_Gre_Garrisoned_Hoplites", 74.7, 37.5, 120), "E1.2": ("GAR_Gre_Citizen_Militia", -25, 62, 90),
     "E1.9": ("GAR_Gre_Local_Archers", 4, -16.2, 132), "E1.10": ("GAR_Gre_Local_Archers", 30.9, -19.1, 132),
     "E1.12": ("GAR_Gre_Local_Archers", 28.5, 37.4, 132), "E1.13": ("Gre_Raiding_Hemolia", 10.1, 38, 60),
     "E1.14": ("Gre_Raiding_Hemolia", -2.1, 30.8, 60)}
foes = [un(k, *v) for k, v in G.items()]
own = [un("A1.4", FOOT, 88, 40, 94), un("A1.3", FOOT, -48, 89, 89), un("A1.5", FOOT, -41, 74, 135)]
R2 = un("A1.16", CAV, -174, 44, 71, "cav")
_, sl, Ll, _ = scene(foes, own)
check("one rider alone against five missile units: the force check still says no", plan(sl) is None and
      any("does not ride at" in x for x in Ll), tail(Ll))
_, s1, L1, _ = scene(foes, own + [R2])
_, s0, L0, _ = scene(foes, own + [R2], on=False)
rides = {x: q["eids"] for x, q in s1.spread.plan.items() if q.get("loose")}
check("both riders of the game test: the first is let in and rides at the archers at the square", rides, tail(L1))
melee = STR.front_edges(city, next(f for f in STR.fronts(city, foes).values() if any(e["id"] == "E1.2" for e in f["foes"])))
rec = next(iter(q for q in s1.spread.plan.values() if q.get("loose")), {"knots": []})
check("... round the street where the foot fights E1.2, not through it", melee and rec["knots"] and
      min(math.dist(k, (-25, 62)) for k in rec["knots"]) > 50.0, (melee, rec["knots"]))
check("switch off: both wait outside as in the game test", not s0.spread.plan, tail(L0))
q = {"eids": ["E1.12"], "loose": True, "cav": True}
s1.spread.plan = {"A1.13": q, "A1.16": dict(q)}
two = LO.hold_s(s1.spread, "A1.13", 15)
s1.spread.plan.pop("A1.16")
check("before the strike the first waits longer only while the second comes", two == LO.LOOSE_HOLD_S and
      LO.hold_s(s1.spread, "A1.13", 15) == 15, two)

print("--- the same scene in motion: the riders follow their orders (7 m/s), the enemy stands")
BR = {"E1.1": 234, "E1.2": 141, "E1.9": 86, "E1.10": 94, "E1.12": 164, "E1.13": 132, "E1.14": 139}


def move(on):
    LO.LOOSE_ON = on
    logs, units, hit = [], [GEN, HOLD] + own + [dict(f, bearing=float(BR[f["id"]])) for f in foes] + [dict(R), dict(R2)], {}
    ta = T.Tactician(DB, log=logs.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    ta.step(mkst(units, 1))
    sa, U = ta.siege_attack, {u["id"]: u for u in units}
    sa.phase, sa.phase_t, sa.docked, sa.follow = "city", 0, {}, {}
    for t in range(100, 230):
        st = mkst(units, t)
        gs = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
        for x in ("A1.13", "A1.16"):
            g, u, left = next((g for g in gs if x in g["units"]), None), U[x], 7.0
            if g is None:
                continue
            e = U.get(g.get("target")) if g["task"] == "attack" else None
            q = [(e["x"], e["z"])] if e else [tuple(p) for p in g.get("waypoints") or []] + ([tuple(g["to"])] if g.get("to") else [])
            while q and left > 0:
                d = math.dist((u["x"], u["z"]), q[0])
                f = 1.0 if d <= left else left / d
                u["x"], u["z"] = u["x"] + (q[0][0] - u["x"]) * f, u["z"] + (q[0][1] - u["z"]) * f
                left -= d
                q = q[1:]
            if e and math.dist((u["x"], u["z"]), (e["x"], e["z"])) < 5.0:
                hit.setdefault(x, (t, e["id"]))
    LO.LOOSE_ON = True
    return hit, logs


h1, l1 = move(True)
h0, l0 = move(False)
print("      on: %s  off: %s" % (h1, h0))
check("both riders reach an enemy at the square", set(h1) == {"A1.13", "A1.16"}, (h1, tail(l1)))
check("switch off: none does", not h0, h0)
print("RESULT scv1_loose: %s (%d checks, %d failures)" % ("OK" if not fails else "FAIL", n[0], len(fails)))
sys.exit(len(fails))
