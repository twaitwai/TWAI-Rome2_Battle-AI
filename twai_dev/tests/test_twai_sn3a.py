"""test_twai_sn3a.py - SN3a: street cavalry hit and run in the siege defence (twai_streetcav.py). Real city model of
Brundisium (settlement_greek_ports/greek_port_a, small), scenes of session 20261112_190916 battle 2 (TWAI = Epirus A1
defends, Rome E1 attacks): 19:30 A1.2 at the square to the rear of E1.4 (fights A1.3), 19:32 from (62, 53) to the rear of
E1.6 (held by A1.6 at the passage). Start: python twai_dev\\tests\\test_twai_sn3a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_cavdefence as _CD  # noqa: E402
_CD.CD_ON = False   # SN3a/SN3b/SN4 behaviour without SN5a (SN5a has its own checks in test_twai_sn5a.py)
import math
import os
import sys

import twai_paths as P
import twai_stadt as S
import twai_streetcav as SC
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


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf", alt=2.3):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": alt, "bearing": 0.0, "general": uid == "A1.1"}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def defender(units, ai="defender"):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": ai, "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, 50), {})
    return td, log


def sc(td, units, tick, old=None):
    st = mkst(units, tick)
    gs = SC.groups(td, st, [u for u in st["units"] if u["side"] == "E"], list(old or []), set())
    return next((g for g in gs if "A1.2" in g["units"]), None)


def near(p, q, m=12.0):
    return math.hypot(p[0] - q[0], p[1] - q[1]) <= m


def step_to(u, tg, speed=7.0, stop=0.0):
    d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
    if d > stop + 0.5:
        s = min(speed, d - stop)
        u["x"] += (tg[0] - u["x"]) / d * s
        u["z"] += (tg[1] - u["z"]) / d * s


GEN = un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav")
A12 = un("A1.2", CAV, 85, 37, 47, kind="cav")
A13, A16 = un("A1.3", HOP, -85, 90), un("A1.6", MIL, -38, 80)
E14 = un("E1.4", PRI, -71, 84)
E14["bearing"] = math.degrees(math.atan2(-85 - -71, 90 - 84))   # SN4: a pinned unit faces its pinner A1.3
KNOTS = [(121, 91), (139, 118), (111, 174), (109, 214), (18, 224), (-16, 191), (-38, 150)]

# ---------------------------------------------------------------- 1. the two scenes of the session
print("--- 1. 19:30 square -> rear of E1.4 (fights A1.3), 19:32 (62, 53) -> rear of E1.6 (held by A1.6)")
units = [GEN, dict(A12), A13, A16, E14]
td, LOG = defender(units)
st = mkst(units, 60)
rt, why = SC.plan_route(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.4"], st["by_id"]["A1.3"])
check("19:30 route n35-n23-n40-n20 (%s)" % (rt and rt["names"]), rt is not None and rt["names"] == "n35-n23-n40-n20", why)
check("19:30 knots as in the investigation, last (-38, 150) on S1", rt is not None and all(
    any(near(k, q) for q in rt["knots"]) for k in KNOTS) and near(rt["knots"][-1], (-38, 150)), rt and rt["knots"])
check("19:30 length within limits (%.0f m, %.0f s, straight %.0f m)" % ((rt["L"], rt["ride_s"], rt["direct"]) if rt else (0, 0, 0)),
      rt is not None and 300 <= rt["L"] <= 520 and rt["L"] - rt["direct"] <= SC.SC_MAX_EXTRA_M
      and rt["ride_s"] <= SC.SC_MAX_RIDE_S)
a, t, p = rt["arrive"], (E14["x"], E14["z"]), (A13["x"], A13["z"])
cos = ((a[0] - t[0]) * (p[0] - t[0]) + (a[1] - t[1]) * (p[1] - t[1])) / (math.dist(a, t) * math.dist(p, t))
check("arrival on the side away from A1.3 (cos %.2f)" % cos, cos <= SC.SC_BEHIND_COS)
check("the narrow street S0 held by own A1.6 is not ridden", "S0" not in rt["edges"], rt["edges"])
s2 = [un("A1.2", CAV, 62, 53, 47, kind="cav"), un("A1.6", MIL, -36, 78), un("E1.6", "Rom_Principes", -50, 82)]
s2[2]["bearing"] = math.degrees(math.atan2(-36 - -50, 78 - 82))   # SN4: E1.6 faces its pinner A1.6
st2 = mkst(s2, 61)
rt2, why2 = SC.plan_route(td, st2, st2["by_id"]["A1.2"], st2["by_id"]["E1.6"], st2["by_id"]["A1.6"])
check("19:32 route over n23 and n40 into n20, last knot (-38, 150) (%s)" % (rt2 and rt2["names"]),
      rt2 is not None and rt2["names"].endswith("n23-n40-n20") and near(rt2["knots"][-1], (-38, 150)), why2)
g = sc(td, units, 62)                               # the ride began in the first step (hook in siege_finish)
check("A1.2 gets a street order to its first knot", g is not None and g["name"] == "Street cav A1.2"
      and g["task"] == "move" and near(g["to"], (126, 47)), g)
check("log: rides n35-n23-n40-n20 into the rear of E1.4 (fights A1.3)", any(
    "Street cav: A1.2 rides n35-n23-n40-n20" in s and "rear of E1.4 (fights A1.3)" in s for s in LOG), LOG)

# ---------------------------------------------------------------- 2. ride, 8 s melee, out to the last knot, again
print("--- 2. ride and hit and run")
rider = dict(A12)
td, LOG = defender([GEN, rider, A13, A16, E14])
seen, t_hit, t_out, out_g, again, atk, t_con = [], None, None, None, None, [], None
for tick in range(100, 200):
    g = sc(td, [GEN, rider, A13, A16, E14], tick)
    if g is None:
        break
    seen.append((tick, g["task"]))
    if g["task"] == "attack":
        atk.append(g)
        if t_con is None and math.dist((rider["x"], rider["z"]), (E14["x"], E14["z"])) <= SC.SC_HIT_M:
            t_con = tick
        step_to(rider, (E14["x"], E14["z"]), stop=15.0)
        if t_out is not None and again is None:
            again = tick
    else:
        step_to(rider, g["to"])
        if t_hit is not None and t_out is None:
            t_out, out_g = tick, g
    if g["task"] == "attack" and t_hit is None:
        t_hit = tick
    if again is not None and tick > again + 2:
        break
check("the rider reaches the rear and attacks within %d s (%s s)" % (SC.SC_MAX_RIDE_S, t_hit and t_hit - 100),
      t_hit is not None and t_hit - 100 <= SC.SC_MAX_RIDE_S, seen[-5:])
check("attacks carry cycle False (no executor cycle straight back into the houses)",
      bool(atk) and all(x.get("cycle") is False for x in atk), atk[:1])
check("after %d s of melee it pulls out (%s s after contact)" % (SC.SC_MELEE_S, t_out and t_con and t_out - t_con),
      t_out is not None and t_con is not None and t_out - t_con == SC.SC_MELEE_S, seen[-12:])
check("pull-out point is a route knot at least %d m from E1.4 (%s)" % (SC.SC_BACK_MIN_M, out_g and out_g["to"]),
      out_g is not None and near(out_g["to"], (-38, 150), 2.0) and math.dist(out_g["to"], t) >= SC.SC_BACK_MIN_M)
check("log: pulls out to S1 ... (cycle 2)", any("Street cav: A1.2 pulls out to S1" in s and "(cycle 2)" in s for s in LOG), LOG[-4:])
check("charges E1.4 again from the knot", again is not None and any("charges E1.4 again" in s for s in LOG), LOG[-3:])

# ---------------------------------------------------------------- 3. what stops or forbids a ride
print("--- 3. stops and rules")
spear = un("E1.9", HAS, -16, 191)                # a free Roman spear on S1, nobody fights it
td, LOG = defender([GEN, dict(A12), A13, A16, E14, spear])
st = mkst([GEN, A12, A13, A16, E14, spear], 60)
rt, why = SC.plan_route(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.4"], st["by_id"]["A1.3"])
old = {"name": "cav A1.2", "units": ["A1.2"], "task": "move", "to": [95.0, 35.0], "shape": "free"}
g = sc(td, [GEN, dict(A12), A13, A16, E14, spear], 61, [old])
check("free enemy spear on S1: no route, A1.2 keeps the old order (waits at the square)", rt is None and g == old, (why, g))
check("log: A1.2 no route (free spear on S1 ...)", any("Street cav: A1.2 no route (free spear on S1" in s for s in LOG), LOG[-3:])
rider = dict(A12)
td, LOG = defender([GEN, rider, A13, A16, E14])
for tick in range(100, 110):
    g = sc(td, [GEN, rider, A13, A16, E14], tick)
    step_to(rider, g["to"])
ecav = un("E1.10", CAV, rider["x"] + 45, rider["z"], 90, kind="cav")
g = sc(td, [GEN, rider, A13, A16, E14, ecav], 110)
check("free enemy cavalry within %d m ends the ride (old orders)" % SC.SC_CATCH_M, g is None and any(
    "breaks off: free enemy cavalry E1.10" in s for s in LOG), (g, LOG[-2:]))
rider = dict(A12)
td, LOG = defender([GEN, rider, A13, A16, E14])
for tick in range(100, 105):
    g = sc(td, [GEN, rider, A13, A16, E14], tick)
    step_to(rider, g["to"])
gone = dict(A13, x=60.0, z=40.0)                # A1.3 leaves: E1.4 is a free spear now
g = sc(td, [GEN, rider, gone, A16, E14], 105)
g2 = sc(td, [GEN, rider, gone, A16, E14], 106)
check("a free (unpinned) spear is never charged: ride ends, no attack on E1.4", not any(
    x is not None and x.get("task") == "attack" and x.get("target") == "E1.4" for x in (g, g2))
      and any("no longer pinned" in s for s in LOG), (g, g2, LOG[-2:]))
tl = SC.targets(td, mkst([GEN, A12, gone, A16, E14], 107), td.own(mkst([GEN, A12, gone, A16, E14], 107)))
check("targets: only pinned enemy foot", all(e["id"] != "E1.4" for e, _p in tl), [e["id"] for e, _p in tl])
both = [GEN, dict(A12), A13, A16, E14, un("A1.12", "GAR_Gre_Local_Archers", 40, 30), un("E1.14", SWO, 55, 30)]
tl = SC.targets(td, mkst(both, 108), td.own(mkst(both, 108)))
check("priority: the enemy that fights our phalanx first (%s)" % [e["id"] for e, _p in tl],
      [e["id"] for e, _p in tl][:1] == ["E1.4"])
td, LOG = defender([GEN, A13, A16, E14])
g = SC.groups(td, mkst([GEN, A13, A16, E14], 60), [], [], set())
check("general cavalry is never a street rider", not any("A1.1" in x["units"] for x in g) and not any(
    "Street cav" in s for s in LOG), g)
td, LOG = defender([GEN, dict(A12), A13, A16, E14])
high = dict(A12, alt=20.0)
g = sc(td, [GEN, high, A13, A16, E14], 61)
td.withdrawn.add("A1.2")
g2 = sc(td, [GEN, dict(A12), A13, A16, E14], 62)
check("an elevated or withdrawn rider is not used", g is None and g2 is None, (g, g2))

# ---------------------------------------------------------------- 4. untouched: siege attack, field, switch off
print("--- 4. siege attack, field battle and switch off")
ta, LA = defender([GEN, dict(A12), un("A1.3", HOP, -60, 80), un("E1.4", PRI, -71, 84)], ai="attacker")
ta.step(mkst([GEN, dict(A12), un("A1.3", HOP, -60, 80), un("E1.4", PRI, -71, 84)], 51), {})
tf = T.Tactician(DB, log=[].append)
tf.step(mkst([dict(GEN, x=0.0, z=-300.0), dict(A12, x=20.0, z=-300.0), un("E1.4", PRI, 0, 200)], 1), {})
check("siege attack and field battle: no street cavalry", getattr(ta, "_streetcav", None) is None
      and getattr(tf, "_streetcav", None) is None and not any("Street cav" in s for s in LA))
res = {}
for on in (False, True):
    T.STREETCAV_ON = on
    td = T.Tactician(DB, log=[].append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    plan, _ab = td.step(mkst([GEN, A12, A13, A16, E14], 50), {})
    res[on] = next((x for x in (plan or {}).get("groups") or [] if "A1.2" in x["units"]), None)
T.STREETCAV_ON = True
check("switch off: old order (%s); on: street order" % (res[False] and res[False]["name"]),
      res[False] is not None and not res[False]["name"].startswith("Street cav")
      and res[True] is not None and res[True]["name"] == "Street cav A1.2", res)

print("\n%d failures" % len(fails))
sys.exit(len(fails))
