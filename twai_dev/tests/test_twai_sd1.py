"""test_twai_sd1.py - SD1: the siege defence stays inside the walls (twai_stayin.py, owner rules W1 and W2, 19.11.).
Real city model of Brundisium (settlement_greek_ports/greek_port_a, small; gates North (106, 248), South (56, -232),
West (-104, 108), square (136, 37)). Direct scenes call SD.fence on built groups (siege_filter drops keep_range_m, so the
skirmish harassment of W1b can only be built by hand); the Claude sally and the SN5b sorties run through Tactician.step.
Start: python twai_dev\\tests\\test_twai_sd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old SL bar 1.8 / 1.5 (abort 1.2); the live KU1 bars are tested in test_twai_ku1_live_1512
import os
import sys

import twai_paths as P
import twai_sally as SL
import twai_stadt as S
import twai_stayin as SD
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
CAV, HOP, HAS, SWO, BOW, EQU, ROY = (
    "AOR_9_Campanian_Cav", "GAR_Gre_Garrisoned_Hoplites", "Rom_Hastati", "MERC_Ita_Mercenary_Swordsmen",
    "GAR_Gre_Local_Archers", "Rom_Equites", "Gre_Royal_Cav")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf", **kw):
    u = {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
         "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
         "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": 0.0,
         "general": uid in ("A1.1", "E1.1")}
    u.update(kw)
    return u


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(units, ai="defender", kind="siege", t0=50, sd=True, sl=True):
    SD.SD1_ON, SL.SL_ON = sd, sl
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": kind, "ai": ai, "text": "BATTLE TYPE SIEGE" if kind == "siege" else "BATTLE TYPE LAND"}
    if kind == "siege":
        td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, t0), {})
    return td, log


def fence(td, units, groups, tick=60):
    return SD.fence(td, mkst(units, tick), [dict(g) for g in groups])


def of(groups, uid):
    return next((g for g in groups if uid in g["units"]), None)


def sd1(log):
    return [s for s in log if s.startswith("SD1:")]


def inside(g, uid):
    p = SD._end(g, uid)
    return p is not None and city.is_inside(*p) is True


def ride(td, units, uid, tick, until="fight", n=30):
    u = next(x for x in units if x["id"] == uid)
    for _ in range(n):
        r = td._sally["rec"].get(uid)
        if r is None or r["ph"] == until:
            break
        p = r["knots"][min(r["k"], len(r["knots"]) - 1)]
        u["x"], u["z"] = float(p[0]), float(p[1])
        tick += 1
        td.step(mkst(units, tick), {})
    return tick


GEN = un("A1.1", ROY, 139, 36, 39, kind="cav")
HO = un("A1.4", HOP, 100, 40)
R2, R3 = un("A1.2", CAV, 139, 60, 100, kind="cav", ammo=8), un("A1.3", CAV, 120, 60, 100, kind="cav")
EG = un("E1.1", ROY, 101, 360, 39, kind="cav")
EFAR = un("E1.5", HAS, -300, -300, 200)
EIN = un("E1.4", SWO, 100, 15, 120)
ARCH = un("E1.7", BOW, 101, 400, 175)
check("switch SD1_ON is on (owner 17.11.: new switches default on)", SD.SD1_ON is True)

# ---------------------------------------------------------------- W2: Claude's infantry sally (no enemy cavalry)
U = [GEN, R2, R3, dict(HO), un("A1.5", SWO, 130, 20), un("A1.7", SWO, 140, 20), un("A1.8", SWO, 150, 20), dict(ARCH),
     dict(EIN)]                                          # A1.4, A1.5, A1.7 block the gates, A1.8 is the reserve
for sd in (False, True):
    td, log = tactician(U, sd=sd, sl=False)
    st = mkst(U, 51)
    td.set_directives([{"unit": "A1.8", "action": "move", "x": 101, "z": 330}], st)
    td.step(st, {})
    g = of(td.last_groups, "A1.8")
    if not sd:
        check("switch off: Claude's infantry sally to (101, 330) passes as before (sally_check allows 2 infantry)",
              g is not None and g["task"] == "move" and not inside(g, "A1.8"), g)
    else:
        L = sd1(log)
        check("W2: the infantry sally is blocked, A1.8 holds inside",
              g is not None and g["task"] == "halt" and g["name"] == "SD1 stays A1.8", g)
        check("W2: Claude's directive ended, A1.8 out of tac.sally, logs 'SD1: directive from Claude ended: A1.8 move' "
              "and 'SD1: A1.8 order to (101, 330) in front of the city: W2, infantry never steps outside'",
              "A1.8" not in td.directives and "A1.8" not in td.sally
              and any(s.startswith("SD1: directive from Claude ended: A1.8 move") for s in L)
              and any("A1.8 order to (101, 330) in front of the city: W2, infantry never steps outside" in s for s in L), L)

# ---------------------------------------------------------------- direct scenes on the final orders
U = [GEN, dict(R2), dict(R3), dict(HO), dict(EG), dict(EIN), dict(EFAR)]
td, log = tactician(U, sl=False)
RUN = un("E1.6", SWO, 101, 300, 60, routing=True)
G = [{"name": "chase", "units": ["A1.3"], "task": "attack", "target": "E1.6", "run": True}]
out = fence(td, U + [RUN], G)
g = of(out, "A1.3")
check("chase of a router out of the gate blocked: A1.3 holds inside (W1)",
      g is not None and g["task"] == "halt" and any("A1.3 attack on E1.6 in front of the city: W1" in s for s in sd1(log)),
      (g, sd1(log)[-1:]))
Uo = [GEN, dict(R2, x=101.0, z=330.0), dict(R3), dict(HO, x=60.0, z=330.0), dict(EG), dict(EIN), dict(EFAR)]
out = fence(td, Uo, [{"name": "others", "units": ["A1.2", "A1.3", "A1.4"], "task": "halt"}])
g2, g4 = of(out, "A1.2"), of(out, "A1.4")
check("rider standing outside comes back: move to a point inside via the North gate, run",
      g2 is not None and g2["task"] == "move" and inside(g2, "A1.2") and [106, 248] in g2["waypoints"] and g2["run"], g2)
check("infantry standing outside comes back in (W2), A1.3 inside keeps its halt in 'others'",
      g4 is not None and g4["task"] == "move" and inside(g4, "A1.4") and of(out, "A1.3")["name"] == "others", out)
BACK = {"name": "Back in A1.4", "units": ["A1.4"], "task": "move", "to": [104.0, 222.0], "shape": "free",
        "positions": [{"unit": "A1.4", "x": 104.0, "z": 222.0}], "waypoints": [[101, 280], [106, 248]], "run": True}
out = fence(td, Uo, [BACK, {"name": "w", "units": ["A1.2"], "task": "withdraw"},
                     {"name": "others", "units": ["A1.3"], "task": "halt"}])
check("way back in (outside waypoint, goal inside) and a withdraw outside stay untouched",
      of(out, "A1.4") == BACK and of(out, "A1.2")["task"] == "withdraw", out)

# ---------------------------------------------------------------- W1a: hunt on the enemy general
HUNT = [{"name": "hunt", "units": ["A1.3"], "task": "attack", "target": "E1.1", "run": True}]
HUNT2 = [dict(HUNT[0], units=["A1.2", "A1.3"])]
HELP = un("E1.6", HAS, 130, 380, 200)                    # free spears 36 m from the general E1.1 (101, 360)
FEW = un("E1.9", BOW, 120, 380, 30)                      # 30 free archers 28 m from him
Ub = [GEN, dict(R2), dict(R3), dict(HO), dict(EG), dict(EIN), dict(EFAR)]
out = fence(td, Ub, HUNT, 70)
check("W1a: no free enemy within 80 m (E1.5 far, E1.4 fights inside): hunt allowed, '(no free helper within 80 m)'",
      of(out, "A1.3") == HUNT[0] and any("A1.3 may leave the walls: W1a, hunt on the enemy general E1.1 (no free helper "
                                          "within 80 m)" in s for s in sd1(log)), of(out, "A1.3"))
out = fence(td, Ub + [dict(HELP)], HUNT, 71)
check("W1a: free spears E1.6 within 80 m, sortie far below 1.5 x: the hunt from inside is blocked ('waits: free helper "
      "E1.6 within 80 m')", of(out, "A1.3")["task"] == "halt"
      and any("waits: free helper E1.6 within 80 m" in s for s in sd1(log)), sd1(log)[-1:])
o1, o2 = fence(td, Ub + [dict(FEW)], HUNT, 72), fence(td, Ub + [dict(FEW)], HUNT2, 73)
check("W1a: free archers E1.9 near him: A1.3 alone (0.83 x) blocked, A1.2 + A1.3 together (1.66 x > 1.5) allowed",
      of(o1, "A1.3")["task"] == "halt" and of(o2, "A1.3") == HUNT2[0] and of(o2, "A1.2") == HUNT2[0], (o1, o2))
GP = __import__("twai_gangpower")
keep, GP.strength = GP.strength, (lambda tac, u, e, helpers=(): 0.75)
out = fence(td, Ub + [dict(FEW)], HUNT2, 74)
GP.strength = keep
check("W1a: sortie strength exactly 1.5 x (2 riders at 0.75) blocks", of(out, "A1.3")["task"] == "halt", out)
out = fence(td, Ub + [dict(HELP), un("A1.7", EQU, 130, 395, 120, kind="cav")], HUNT, 75)
check("W1a: an enemy in melee near the general does not count (E1.6 in contact with A1.7): A1.3's hunt allowed",
      of(out, "A1.3") == HUNT[0], of(out, "A1.3"))
Uh = [GEN, dict(R2), dict(R3, x=101.0, z=330.0), dict(HO), dict(EG), dict(EIN), dict(HELP)]
td._sd1["free"].clear()
o1 = fence(td, Uh, HUNT, 80)
o2 = fence(td, Uh, HUNT, 80 + SD.SD1_HUNT_GRACE_S)
check("hunter outside: a free helper is tolerated SD1_HUNT_GRACE_S, then the rider comes back in",
      of(o1, "A1.3") == HUNT[0] and of(o2, "A1.3")["task"] == "move" and inside(of(o2, "A1.3"), "A1.3"), (o1, o2))

# ---------------------------------------------------------------- W1b: missile cavalry skirmish harassment
Ur = [GEN, dict(R2, x=101.0, z=330.0), dict(R3), dict(HO), dict(ARCH), dict(EIN)]
HAR = {"name": "harass", "units": ["A1.2"], "task": "attack", "target": "E1.7", "keep_range_m": 70, "run": True}
out = fence(td, Ur, [HAR], 90)
check("skirmish harassment of the single edge unit E1.7 allowed (fire mode, no enemy cavalry), 'W1b' logged",
      of(out, "A1.2") == HAR and any("A1.2 may leave the walls: W1b" in s for s in sd1(log)), of(out, "A1.2"))
out = fence(td, Ur + [un("E1.8", EQU, -300, -300, 100, kind="cav", visible=False)], [HAR], 91)
g = of(out, "A1.2")
check("enemy cavalry E1.8 on the map (hidden too): the harasser is recalled behind the walls",
      g["task"] == "move" and inside(g, "A1.2") and any("W1b, enemy cavalry E1.8 is on the map" in s for s in sd1(log)),
      (g, sd1(log)[-1:]))
out = fence(td, Ur, [dict(HAR, keep_range_m=None)], 92)
check("a melee attack on the edge unit is no skirmish harassment: recalled (W1)",
      of(out, "A1.2")["task"] == "move" and inside(of(out, "A1.2"), "A1.2"), of(out, "A1.2"))
out = fence(td, Ur + [un("E1.9", SWO, 101, 450, 120)], [HAR], 93)
check("E1.7 not alone (E1.9 within SD1_EDGE_M): no harassment, recalled",
      of(out, "A1.2")["task"] == "move" and inside(of(out, "A1.2"), "A1.2"), of(out, "A1.2"))
Ui = [GEN, dict(R2, ammo=0), dict(R3), dict(HO), dict(ARCH), dict(EIN)]
out = fence(td, Ui, [dict(HAR, units=["A1.2"])], 94)
check("a rider without ammunition is melee cavalry: its sortie order is blocked from inside (holds)",
      of(out, "A1.2")["task"] == "halt", of(out, "A1.2"))

# ---------------------------------------------------------------- the wall: melee infantry and archers
Uw = [GEN, dict(R2), dict(R3), dict(HO, x=21.0, z=248.0, alt=None),
      un("A1.6", BOW, 21, 248, 120, kind="ranged", alt=None, ammo=20), un("E1.7", BOW, 21, 330, 175), dict(EIN)]
td.siege_roles["A1.4"], td.siege_roles["A1.6"] = ("wall", None), ("wall", None)
W = [{"name": "Wall A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.7"},
     {"name": "Wall A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.7", "on_target_lost": "halt"}]
out = fence(td, Uw, W, 95)
check("W2: wall infantry A1.4 attacking E1.7 outside keeps its wall place (task keep); archers A1.6 on the wall shoot "
      "at E1.7 in range (82 m), order unchanged",
      of(out, "A1.4")["task"] == "keep" and of(out, "A1.6") == W[1], (of(out, "A1.4"), of(out, "A1.6")))

# ---------------------------------------------------------------- log rate
n0 = len([s for s in sd1(log) if "A1.3 attack on E1.6" in s])
for k in range(1, SD.SD1_LOG_S):
    fence(td, U + [RUN], G, 200 + k)
n1 = len([s for s in sd1(log) if "A1.3 attack on E1.6" in s])
fence(td, U + [RUN], G, 200 + SD.SD1_LOG_S + 1)
n2 = len([s for s in sd1(log) if "A1.3 attack on E1.6" in s])
check("the same unit and reason is logged once, again after SD1_LOG_S", n1 == n0 + 1 and n2 == n1 + 1, (n0, n1, n2))

# ---------------------------------------------------------------- SN5b sorties (Tactician.step)
U = [GEN, dict(R2), dict(R3), dict(HO), dict(ARCH), dict(EFAR)]
td, log = tactician(U, sd=False)
check("switch off: SN5b rides out to the skirmishers E1.7 (as before)",
      any("ride out by North gate to skirmishers E1.7" in s for s in log), [s for s in log if "Sally" in s][-2:])
td, log = tactician(U)
check("SN5b sortie to skirmishers vetoed: no ride out, 'SD1: no sortie to E1.7: W1, SN5b rides out in melee'",
      not any("ride out" in s for s in log) and not td.sally
      and any(s.startswith("SD1: no sortie to E1.7: W1, SN5b rides out in melee") for s in log), sd1(log))
U = [GEN, dict(R2), dict(R3), dict(HO), dict(EG), dict(HELP), dict(EFAR)]
td, log = tactician(U)
check("SN5b with free spears E1.6 near the general: no sortie (SN5b's own ratio 1.2 stops first, its 'not alone' gate is "
      "off under W1a)", not any("ride out" in s for s in log) and not td.sally
      and any("no sortie to E1.1 (the enemy general): ratio 1.2 (1.5 needed)" in s for s in log)   # STR1 strength, B-T06-2 fix 12.12.
      and not any("not alone" in s for s in log), [s for s in log if "Sally" in s or "SD1" in s])
U = [GEN, dict(R2), dict(R3), dict(HO), dict(EG), dict(EFAR)]
td, log = tactician(U)
check("SN5b general sortie allowed: no free enemy within 80 m of him (E1.5 stands far away)",
      any("ride out by North gate to the enemy general E1.1" in s for s in log), [s for s in log if "Sally" in s][-2:])
tk = ride(td, U, "A1.3", 51)
U.append(dict(FEW, x=101.0, z=435.0))                    # free archers 75 m behind the general
for k in range(SD.SD1_HUNT_GRACE_S + 1):
    tk += 1
    td.step(mkst(U, tk), {})
r = td._sally["rec"].get("A1.3")
check("free archers appear near him (A1.3 alone 0.83 x): the sortie is called back on SN5b's way ('Sally: A1.3 called "
      "back by SD1'), the rider rides back",
      any(s.startswith("Sally: A1.3 called back by SD1") for s in log) and r is not None and r["ph"] == "back"
      and of(td.last_groups, "A1.3")["name"] == "Sally A1.3", ([s for s in log if "called back" in s], r))

SM = un("E1.9", SWO, 120, 380, 20)                       # a free small melee unit 28 m from the general
U = [GEN, dict(R2), dict(R3), dict(HO), dict(EG), dict(SM), dict(EFAR)]
td, log = tactician(U)
td.step(mkst(U, 51), {})
check("SN5b follows W1a: free helper E1.9 near the general, A1.3 + A1.2 (1.62 x) ride out and stay on the sortie",
      any("Sally: A1.3, A1.2 ride out by North gate to the enemy general E1.1" in s for s in log)
      and of(td.last_groups, "A1.2")["name"] == "Sally A1.2" and of(td.last_groups, "A1.3")["name"] == "Sally A1.3",
      [s for s in log if "Sally" in s or "SD1" in s][-2:])
U = [GEN, dict(R3), dict(HO), dict(EG), dict(SM), dict(EFAR)]
td, log = tactician(U)
check("SN5b follows W1a: only A1.3 (0.81 x) with E1.9 near: no sortie, 'SD1: no sortie to E1.1: W1a, free helper E1.9'",
      not any("ride out" in s for s in log) and not td.sally
      and any(s.startswith("SD1: no sortie to E1.1: W1a, free helper E1.9 within 80 m") for s in log), sd1(log))

# ---------------------------------------------------------------- siege attack and field battle untouched
Ua = [un("A1.2", EQU, 101, 330, 100, kind="cav"), un("A1.4", HOP, 60, 330), un("E1.4", SWO, 100, 15, 120)]
ta, _l = tactician(Ua, ai="attacker")
G = [{"name": "x", "units": ["A1.2"], "task": "attack", "target": "E1.4"}, {"name": "y", "units": ["A1.4"], "task": "halt"}]
check("siege attack untouched: fence returns the orders as they are", SD.fence(ta, mkst(Ua, 60), G) is G)
Uf = [un("A1.2", EQU, 0, 0, 100, kind="cav"), un("A1.4", HOP, 20, 0), un("E1.4", SWO, 0, 400, 120)]
res = []
for sd in (False, True):
    tf, lf = tactician(Uf, kind="field", sd=sd)
    tf.step(mkst(Uf, 51), {})
    res.append((tf.last_groups, sd1(lf)))
check("field battle untouched: the same orders with SD1 on and off, no SD1 log", res[0][0] == res[1][0] and not res[1][1],
      res[1][1])

SD.SD1_ON, SL.SL_ON = True, True
print("%d of %d checks failed (SD1)" % (len(fails), N[0]) if fails else "ALL PASS (SD1, %d checks)" % N[0])
sys.exit(len(fails))
