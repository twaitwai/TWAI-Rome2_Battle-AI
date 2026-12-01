"""Z13z9 (owner 09.11. 15:04): street fight part 2 and ships.
1. Siege defence: the fall-back runs only once the walls are lost (most wall units broke with enemies inside, or a gate
   broken with enemy foot inside); then the units fall back to a passage of the game's street layout between the enemy and
   the square, one rearguard holds the enemy, missiles behind the line; the next passage when the enemy is past the line.
2. Siege attack: with a gate open the units walk to the square along the streets, every second one on a second way.
3. Ships land only on the game's beach landing lines (type 19), the town's beach first (linked by an approach line 36).
Needs the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13z9.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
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
import twai_tactics as T  # noqa: E402
import twai_citywall2 as CW  # noqa: E402
CW.SG1_CHOKE_ON = False   # SG1 city.7 off here (old Z13z9 fall back scenes; test_twai_sg1.py checks the choke point)

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
GROUND = 2.4


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0, bearing=0.0, routing=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": bearing,
            "general": uid == "A1.1"}


def mkst(units, tick, buildings=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {},
          "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
WG = {g["name"]: g for g in city.gates}["West gate"]
PL = city.plaza
inner = (WG["pos"][0] + (PL[0] - WG["pos"][0]) * 0.18, WG["pos"][1] + (PL[1] - WG["pos"][1]) * 0.18)

# ---------------------------------------------------------------- 1. defence falls back
print("--- 1. siege defence: fall back street by street once the walls are lost, with a rearguard")
LD = []
td = T.Tactician(DB, log=LD.append)
td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
td.city, td.city_ok, td.place_fn = city, True, city.place_of
own = [un("A1.1", "Rom_General", 100, 40, 100, kind="cav"), un("A1.3", "Gre_Hoplites", inner[0] + 6, inner[1] + 4),
       un("A1.4", "Gre_Hoplites", 60, 60), un("A1.5", "Gre_Hoplites", 80, 30),
       un("A1.10", "Gre_Cretan_Archers", 90, 50, 120, kind="ranged", ammo=500.0, rng=150)]
foe = [un("E1.%d" % i, "Rom_Hastati", inner[0] - 8 + 6 * i, inner[1] - 4 * i) for i in range(2, 6)]
s1 = mkst(own + foe, 100)
td.step(s1, {})
g0 = td.fallback_override(s1, foe, [], set())
check("walls not lost yet (nobody broke on the wall): no fall-back (%s)" % td.fb, td.fb is None and not any(
    g["name"].startswith("Fall back") for g in g0), td.fb)
td.wall_peak, td.wall_broke = 4, 2
used = set()
g1 = td.fallback_override(mkst(own + foe, 101), foe, [], used)
check("2 of 4 wall units broke, enemy foot inside: walls lost", td.fb is not None, LD[-3:])
check("log: the walls are lost ... falls back street by street", any("walls are lost" in s for s in LD), LD[-2:])
ln = td.fb and td.fb["line"]
lp = tuple(ln["pt"]) if ln else tuple(PL)
check("the line is a passage between the enemy and the square (%s)" % str(ln and (tuple(round(v) for v in ln["pt"]), ln["width"])),
      ln is not None and all(math.hypot(lp[0] - e["x"], lp[1] - e["z"]) >= T.SIEGE_FB_AHEAD_M for e in foe)
      and math.hypot(lp[0] - PL[0], lp[1] - PL[1]) < min(math.hypot(e["x"] - PL[0], e["z"] - PL[1]) for e in foe), ln)
gr = grp(g1, "A1.3")
check("the unit in contact is the rearguard and holds the enemy (%s)" % str(gr and (gr["name"], gr.get("target"))),
      gr and gr["name"].startswith("Rearguard") and gr["task"] == "attack", gr)
g4 = grp(g1, "A1.4")
check("the other foot falls back to the line (%s)" % str(g4 and (g4["name"], g4.get("to"))),
      g4 and g4["name"].startswith("Fall back") and math.hypot(g4["to"][0] - lp[0], g4["to"][1] - lp[1]) < 30, g4)
ga = grp(g1, "A1.10")
dl = (ga and ga.get("to")) and math.hypot(ga["to"][0] - lp[0], ga["to"][1] - lp[1])
check("missiles go behind the line (%s)" % str(ga and (ga["task"], ga.get("to"))), ga and ga["name"].startswith("Fall back")
      and (ga["task"] == "attack" or (dl and dl <= T.SIEGE_FB_MISSILE_BACK_M + 35)), ga)
gg = grp(g1, "A1.1")
check("the general stays behind the line (%s)" % str(gg and gg.get("to")), gg and gg["name"].startswith("Fall back"), gg)
g2 = td.fallback_override(mkst(own + foe, 101 + T.SIEGE_FB_REAR_S + 2), foe, [], set())
gr2 = grp(g2, "A1.3")
check("after %d s the rearguard falls back too (%s)" % (T.SIEGE_FB_REAR_S, gr2 and gr2["name"]),
      gr2 and gr2["name"].startswith("Fall back") and any("falls back too" in s for s in LD), gr2)
# the enemy gets past the line: the next passage nearer to the square
n0 = td.fb["n"]
past = [dict(e, x=lp[0] + (PL[0] - lp[0]) * 0.5 + 5 * k, z=lp[1] + (PL[1] - lp[1]) * 0.5) for k, e in enumerate(foe)]
td.fallback_override(mkst(own + past, 200), past, [], set())
lp2 = tuple(td.fb["line"]["pt"]) if td.fb["line"] else tuple(PL)
check("the enemy is past the line: the next line nearer to the square (%s -> %s)" % (
    tuple(round(v) for v in lp), tuple(round(v) for v in lp2)),
      td.fb["n"] == n0 + 1 and math.hypot(lp2[0] - PL[0], lp2[1] - PL[1]) < math.hypot(lp[0] - PL[0], lp[1] - PL[1]), td.fb)
T.SIEGE_FALLBACK_ON = False
to = T.Tactician(DB, log=None)
to.battle, to.city, to.city_ok, to.place_fn = td.battle, city, True, city.place_of
to.wall_peak, to.wall_broke = 4, 2
to.step(mkst(own + foe, 100), {})
check("switch SIEGE_FALLBACK_ON off: no fall-back in the step", to.fb is None and not any(
    g["name"].startswith(("Fall back", "Rearguard")) for g in (to.last_groups or [])), to.fb)
T.SIEGE_FALLBACK_ON = True

# ---------------------------------------------------------------- 2. attack: two ways to the square
print("--- 2. siege attack: to the square along the streets, two ways")
LA = []
ta = T.Tactician(DB, log=LA.append)
ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
arm = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav")]
arm += [un("A1.%d" % i, "Rom_Hastati", inner[0] + 4 * i, inner[1] + 3 * i, 144, 30.0) for i in range(2, 8)]
efoe = [un("E1.1", "Rom_General", 500, -400, 60, kind="cav")]
st2 = mkst(arm + efoe, 1, buildings={65: {"health": 0.0, "owner": 1.0}})
ta.step(st2, {})
sa = ta.siege_attack
sa.phase, sa.phase_t = "city", 300
ways = sa.square_ways(WG)
check("two ways from the West gate to the square along the streets (%s)" % [len(w) for w in ways], len(ways) == 2, ways)
gs = sa.step(mkst(arm + efoe, 301, buildings={65: {"health": 0.0, "owner": 1.0}}), efoe, set())
ins = [g for g in gs if g["name"].startswith("In ")]
w1 = [g for g in ins if "way 1 of 2" in ta.notes.get(g["units"][0], "")]
w2 = [g for g in ins if "way 2 of 2" in ta.notes.get(g["units"][0], "")]
check("the units split onto both ways (%d / %d)" % (len(w1), len(w2)), w1 and w2 and abs(len(w1) - len(w2)) <= 1,
      [ta.notes.get(g["units"][0]) for g in ins])
check("... with street waypoints (%s)" % (ins[:1] and ins[0].get("waypoints")), all(g.get("waypoints") for g in w1 + w2), ins[:2])
SG.ATT_TWO_WAYS = False
ta2 = T.Tactician(DB, log=None)
ta2.battle, ta2.city, ta2.city_ok, ta2.place_fn = ta.battle, city, True, city.place_of
ta2.step(st2, {})
ta2.siege_attack.phase, ta2.siege_attack.phase_t = "city", 300
gs2 = ta2.siege_attack.step(mkst(arm + efoe, 301, buildings={65: {"health": 0.0, "owner": 1.0}}), efoe, set())
check("switch ATT_TWO_WAYS off: straight to the square", all(not g.get("waypoints") for g in gs2 if g["name"].startswith("In ")))
SG.ATT_TWO_WAYS = True

# ---------------------------------------------------------------- 3. ships
print("--- 3. ships land only on the beach landing lines, the town's beach first")
tsh = T.Tactician(DB, log=None)
tsh.city = city
ship = un("A1.15", "Gre_Trireme", 135, 654, 60, kind="ship")
pts = tsh.landing_points(ship)
lines19 = city.hint_lines.get(19, [])


def on19(q):
    return min(SG.seg_dist(q, pl[k], pl[k + 1]) for pl in lines19 for k in range(len(pl) - 1)) < 1.0
check("up to 3 points, all on beach landing lines (%s)" % [tuple(round(v) for v in q) for q in pts],
      1 <= len(pts) <= 3 and all(on19(q) for q in pts), pts)
check("the first point is the town's beach: linked by an approach line 36 to the wall, not the beach next to the ship "
      "(%s)" % (pts and tuple(round(v) for v in pts[0]),),
      pts and tsh.land_town[:1] == [True] and city.wall_dist(*pts[0]) < 150
      and math.hypot(pts[0][0] - 135, pts[0][1] - 654) > 100, (pts, tsh.land_town))

print("\nRESULT z13z9: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
