"""test_twai_sn3c.py - SN3c: street cavalry repeats (twai_streetcav2.py): no cap of 4 charges, stop rules (crowd, two
sides, exits held, no further target), new target after a break, endgame general hammer from the square; plus the
stand & fight fix (twai_genabil: only the general or units whose json active_abilities have the key, off after one
refusal). Real city model of Brundisium (settlement_greek_ports/greek_port_a, small): scenes of session 20261112_190916
battle 2 (19:30 A1.2 to the rear of E1.4, held by A1.3), the square fall back of 20261113_012904 01:48:21 (E1.9 at the
square, held by the bows) and a made-up general scene south-east of the square (route n35-n19-n22).
Start: python twai_dev\\tests\\test_twai_sn3c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import twai_cavdefence as CD
import twai_genabil as GA
import twai_paths as P
import twai_stadt as S
import twai_streetcav as SC
import twai_streetcav2 as SC2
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
fails = []
CAV, HOP, MIL, PRI, HAS, SWO = ("AOR_9_Campanian_Cav", "GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia",
                                "Rom_Principes_Early_Allied", "Rom_Hastati", "MERC_Ita_Mercenary_Swordsmen")
SQUARE_FB = {"line": None, "since": 0, "rear": None, "rear_t": None, "n": 3}


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": 0.0, "general": uid == "A1.1"}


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


def sc(td, units, tick, who="A1.2"):
    st = mkst(units, tick)
    gs = SC.groups(td, st, [u for u in st["units"] if u["side"] == "E"], [], set())
    return next((g for g in gs if who in g["units"]), None)


def step_to(u, tg, speed=7.0, stop=0.0):
    d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
    if d > stop + 0.5:
        s = min(speed, d - stop)
        u["x"] += (tg[0] - u["x"]) / d * s
        u["z"] += (tg[1] - u["z"]) / d * s


def ride(td, units, rider, target, t0, t1, until=None):
    """Moves the rider by its orders (attack: up to 15 m of the target) until until(tick, g) or no order."""
    g = None
    for tick in range(t0, t1):
        g = sc(td, units, tick, rider["id"])
        if until and until(tick, g):
            return tick, g
        if g is None:
            continue
        tgt = units_by(units).get(g.get("target")) or target
        step_to(rider, (tgt["x"], tgt["z"]), stop=15.0) if g["task"] == "attack" else step_to(rider, g["to"]) \
            if g.get("to") else None
    return t1, g


def bear(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))


def units_by(units):
    return {u["id"]: u for u in units}


def pos2(u):
    return (u["x"], u["z"])


def rec(td, uid):
    return (getattr(td, "_streetcav", None) or {}).get("rec", {}).get(uid)


GEN = un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav")
A13, A16 = un("A1.3", HOP, -85, 90), un("A1.6", MIL, -38, 80)

check("switch SN3C_ON is on (owner 16.11.: on for the game test)", SC2.SN3C_ON is True)

# ---------------------------------------------------------------- A: no cap
print("--- A. cycles without cap (190916 19:30)")
rider, E14 = un("A1.2", CAV, 85, 37, 47, kind="cav"), un("E1.4", PRI, -71, 84)
E14["bearing"] = bear((-71, 84), (-85, 90))   # faces its pinner A1.3 (SN4)
U = [GEN, rider, A13, A16, E14]
td, LOG = defender(U)
end, g = ride(td, U, rider, E14, 100, 420, until=lambda t, g: (rec(td, "A1.2") or {}).get("cyc", 0) >= 7)
check("cycle 5 and 6 logged with (no cap)", any("Street cav: A1.2 cycle 5 on E1.4 (no cap)" in s for s in LOG) and
      any("Street cav: A1.2 cycle 6 on E1.4 (no cap)" in s for s in LOG), [s for s in LOG if "Street cav" in s][-6:])
check("the ride goes on past 4 charges (no 'charges on E1.4 done')", (rec(td, "A1.2") or {}).get("cyc", 0) >= 7 and
      not any("charges on E1.4 done" in s for s in LOG), (end, rec(td, "A1.2")))
SC2.SN3C_ON = False
rider, U = un("A1.2", CAV, 85, 37, 47, kind="cav"), [GEN, un("A1.2", CAV, 85, 37, 47, kind="cav"), A13, A16, E14]
rider = U[1]
td, LOG = defender(U)
ride(td, U, rider, E14, 100, 420, until=lambda t, g: any("charges on E1.4 done" in s for s in LOG))
check("switch off: the old cap ends the ride after 4 charges", any("4 charges on E1.4 done" in s for s in LOG) and
      not any("(no cap)" in s for s in LOG), [s for s in LOG if "Street cav" in s][-3:])
SC2.SN3C_ON = True

# ---------------------------------------------------------------- B: stop rules
print("--- B. stop rules")
rider = un("A1.2", CAV, 85, 37, 47, kind="cav")
U = [GEN, rider, A13, A16, E14]
td, LOG = defender(U)
end, g = ride(td, U, rider, E14, 100, 300, until=lambda t, g: (rec(td, "A1.2") or {}).get("hit") is not None)
r0 = rec(td, "A1.2")
X = [un("E1.7", SWO, rider["x"] + 22, rider["z"] + 10), un("E1.8", SWO, rider["x"] + 25, rider["z"] - 8),
     un("E1.9", SWO, rider["x"] + 30, rider["z"] + 22)]
rd = dict(rider)
v = ((E14["x"] - rd["x"]) / math.dist(pos2(E14), pos2(rd)), (E14["z"] - rd["z"]) / math.dist(pos2(E14), pos2(rd)))
NB = un("E1.10", SWO, E14["x"] - 30 * v[1], E14["z"] + 30 * v[0])          # the target's neighbour in its line ...
PN = un("A1.7", SWO, NB["x"] + 15 * v[0], NB["z"] + 15 * v[1])             # ... pinned by our foot
w = SC2.why_stop(td, mkst(U + [NB, PN], end), rd, r0, [E14, NB])
check("rear charge on the target with a pinned neighbour in its line: no stop", w is None, w)
n0 = len(LOG)
g = sc(td, U + X, end + 1)
L = LOG[n0:]
check("3 more enemies within 40 m: 'Street cav: A1.2 stops: 3 enemies within 40 m, back to knot N'",
      any(s.startswith("Street cav: A1.2 stops: 3 enemies within 40 m, back to knot ") for s in L), L)
check("... the ride ended, it holds at the safe knot and waits SC_RETRY_S", rec(td, "A1.2") is None and g is not None
      and g["task"] in ("move", "halt") and td._streetcav["bad"]["A1.2"] == end + 1 + SC.SC_RETRY_S, (g, L))
g2 = sc(td, U + X, end + 2)
check("... next second it still holds there (SN5a lurk), no new ride", g2 is not None and g2["name"] == "Street cav A1.2"
      and g2["task"] in ("move", "halt") and rec(td, "A1.2") is None, g2)
a, b = un("E1.7", SWO, rd["x"] + 30, rd["z"]), un("E1.8", SWO, rd["x"] - 30, rd["z"] + 5)
w = SC2.why_stop(td, mkst([rd, a, b], end), rd, dict(r0, tid="E1.99"), [a, b])
check("enemies on two sides within 50 m: stop", w is not None and w.startswith("enemies on two sides within 50 m"), w)
n35 = city.nodes[35]["c"]
mouths = []
for e in STR.edges(city):
    if 35 in (e["a"], e["b"]):
        q = city.nodes[e["b"] if e["a"] == 35 else e["a"]]["c"]
        L0 = math.dist(n35, q)
        f = min(SC2.SC2_EXIT_M, 0.5 * L0) / L0
        mouths.append((n35[0] + (q[0] - n35[0]) * f, n35[1] + (q[1] - n35[1]) * f))
hold = [un("E1.%d" % (20 + i), SWO, p[0], p[1]) for i, p in enumerate(mouths)]
ru = un("A1.2", CAV, n35[0], n35[1], 47, kind="cav")
check("every street exit of knot 35 held by free enemy foot: shut in (the own target does not count)",
      SC2._exits(td, ru, hold) == (35, True) and SC2._exits(td, ru, hold, hold[0]["id"])[1] is False,
      (mouths, SC2._exits(td, ru, hold)))

# ---------------------------------------------------------------- C: new target, all targets broke
print("--- C. new target after a break")
rider = un("A1.2", CAV, 85, 37, 47, kind="cav")
E16 = un("E1.6", "Rom_Principes", -50, 82)
E16["bearing"] = bear((-50, 82), (-36, 78))
E14 = dict(E14, routing=False)
U = [GEN, rider, A13, dict(A16, x=-36.0, z=78.0), E14, E16]
td, LOG = defender(U)
end, g = ride(td, U, rider, E14, 100, 300, until=lambda t, g: (rec(td, "A1.2") or {}).get("hit") is not None)
r0 = dict(rec(td, "A1.2") or {})
t1 = units_by(U)[r0.get("tid", "E1.4")]
other = "E1.6" if t1["id"] == "E1.4" else "E1.4"
t1["routing"] = True
n0 = len(LOG)
g = sc(td, U, end + 1)
r1 = rec(td, "A1.2") or {}
check("target breaks: 'Street cav: A1.2 new target %s after %s broke'" % (other, t1["id"]),
      any(("Street cav: A1.2 new target %s after %s broke" % (other, t1["id"])) in s for s in LOG[n0:]), LOG[n0:])
check("... new ride with cycle 1, losses still counted from the first ride start", r1.get("tid") == other and
      r1.get("cyc") == 1 and r1.get("men0") == r0.get("men0") and r1.get("ph") in ("ride", "fight"), r1)
units_by(U)[other]["routing"] = True
n0 = len(LOG)
g = sc(td, U, end + 2)
check("all targets broke: 'Street cav: A1.2 stops: %s broke and no other target has a way, back to knot N'" % other,
      any(s.startswith("Street cav: A1.2 stops: %s broke and no other target has a way, back to knot" % other)
          for s in LOG[n0:]) and rec(td, "A1.2") is None, LOG[n0:])

# ---------------------------------------------------------------- D: endgame general (square fall back as in 012904)
print("--- D. endgame general")
G0 = un("A1.1", "Gre_Royal_Cav", 150, 60, 39, kind="cav")
EA, PA = un("E1.4", HAS, 180, -30), un("A1.3", SWO, 192, -14)
EA["bearing"] = bear((180, -30), (192, -14))   # faces its pinner: the general comes from n22 into its rear
G = dict(G0)
U = [G, PA, EA]
td, LOG = defender(U)
td.fb = dict(SQUARE_FB)
n0 = len(LOG)
for tick in range(100, 115):      # a spear target first needs CA_PIN_S s pinned (SN4b)
    g = sc(td, U, tick, "A1.1")
    if rec(td, "A1.1"):
        break
check("'Street cav: endgame: general A1.1 leaves the square via n35-n19-n22, hammer E1.4 from its rear'",
      any("Street cav: endgame: general A1.1 leaves the square via n35-n19-n22, hammer E1.4 from its rear" in s
          for s in LOG[n0:]) and g is not None and g["task"] == "move", (g, LOG[n0:]))
atk = []
end, g = ride(td, U, G, EA, tick + 1, 300, until=lambda t, g: atk.append(g) if g and g["task"] == "attack" else
              (rec(td, "A1.1") or {}).get("ph") == "out")
check("... he charges from the rear with cycle False and pulls out after the melee (hammer cycle)",
      bool(atk) and all(x.get("cycle") is False for x in atk) and (rec(td, "A1.1") or {}).get("ph") == "out",
      (end, g, rec(td, "A1.1")))
XX = [un("E1.%d" % (7 + i), SWO, G["x"] + dx, G["z"] + dz) for i, (dx, dz) in enumerate([(20, 5), (-20, 5), (5, 25)])]
check("... he may be risked: no crowd or two-sides stop for the general",
      SC2.stop(td, mkst(U + XX, end), td._streetcav, G, rec(td, "A1.1"), [], XX) is False)
U = [dict(G0), PA, EA]
td2, L2 = defender(U)
td2.fb = None
check("no fall back to the square: no endgame ride", sc(td2, U, 100, "A1.1") is None and
      not any("endgame" in s for s in L2))
td2, L2 = defender(U)
td2.fb, td2.nogen = dict(SQUARE_FB), True
check("NG1: no general (garrison only): nothing", sc(td2, U, 100, "A1.1") is None and
      not any("endgame" in s for s in L2))
td2, L2 = defender(U)
td2.fb, td2.battle = dict(SQUARE_FB), {"kind": "field", "ai": "defender", "text": ""}
check("GU1: no hold profile (field battle): the general is not taken", SC2.gen_ok(td2, mkst(U, 100), G) is False)
td2, L2 = defender(U)
td2.fb, td2.sally = dict(SQUARE_FB), {"A1.1"}
check("SN5b: the general on a sally is not taken", sc(td2, U, 100, "A1.1") is None)
BOW = "GAR_Gre_Local_Archers"                 # 012904 01:48:21: E1.9 at the square, pinned by the bows A1.13, A1.14
U = [dict(G0), un("A1.13", BOW, 123, 40, 103), un("A1.14", BOW, 124, 40, 121), un("E1.9", HAS, 103, 35, 104)]
U[3]["bearing"] = bear((103, 35), (123, 40))
td2, L2 = defender(U)
td2.fb = dict(SQUARE_FB)
for tick in range(100, 110):
    g = sc(td2, U, tick, "A1.1")
check("012904 square scene, no street behind E1.9: he holds the square (halt), logged", g is not None and
      g["task"] == "halt" and rec(td2, "A1.1") is None and
      any("Street cav: endgame: general A1.1 holds the square (no rear or flank way" in s for s in L2), (g, L2[-2:]))
PF = un("A1.3", SWO, 169, -13)               # pinner on the side the general comes from: E1.4 faces him
EF = dict(EA, bearing=bear((180, -30), (169, -13)))
U = [dict(G0), PF, EF]
td2, L2 = defender(U)
td2.fb = dict(SQUARE_FB)
ride(td2, U, U[0], EF, 100, 360, until=lambda t, g: (rec(td2, "A1.1") or {}).get("ph") == "home")
check("never frontal: E1.4 faces his way in, SN4b holds (no attack), after %d s he rides back to the square"
      % SC2.SC2_GEN_RIDE_S, any("Street cav: A1.1 final approach to E1.4: front" in s for s in L2) and
      not any("charges E1.4" in s for s in L2) and (rec(td2, "A1.1") or {}).get("ph") == "home" and
      any("endgame: no rear or flank charge on E1.4" in s for s in L2), [s for s in L2 if "A1.1" in s][-3:])

# ---------------------------------------------------------------- E: stand & fight fix
print("--- E. stand & fight only for units that have it")
A3 = un("A1.3", HOP, -85, 90)
E4 = un("E1.4", PRI, -71, 84)
td, LOG = defender([GEN, A3, E4])
st = mkst([GEN, dict(A3, men=50), E4], 100)
foes = [u for u in st["units"] if u["side"] == "E"]
check("A1.3 (no com_we_stand_and_fight in its json active_abilities) below 40 % in melee: no order",
      td.gabil.stand_lines(st, td, foes) == [])
real_get = td.db.get
td.db.get = lambda k: dict(real_get(k), active_abilities=[GA.STAND_KEY]) if k == HOP else real_get(k)
check("... a unit whose active_abilities contain the key gets one try",
      td.gabil.stand_lines(st, td, foes) == ["o=A1.3,ability,com_we_stand_and_fight"])
td.gabil.stand_sent.clear()
td.gabil.report("A1.3", GA.STAND_KEY, False, "ability failed: unit '3' does not support this special ability")
check("... one refusal switches it off for everybody", td.gabil.stand_lines(st, td, foes) == [])
td.db.get = real_get

print("%d failures" % len(fails))
sys.exit(len(fails))
