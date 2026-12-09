"""SN (owner 11.11., session 20261111_005834): siege attack inside the town over the street net (twai_streets).
1. Places on the net: an enemy on a street is on that street (not on the nearest node), fronts, capacity, way round.
2. Foot: only as many units as the street takes attack in front (old orders), the fastest of the rest go round by another
   street, they keep their way, attack at the end, give up after the time limit; switch off = the old groups.
3. Cavalry: never frontally into spears; missiles first, else the rear of a pinned front, else the square another way.
4. capture gate: one unit stands or fights at the gate until it is taken and no enemy is within 40 m, then it is free;
   a second gate on the way round gets its own capturer.
Needs the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_sn.py"""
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


import twai_cavapproach as CA  # noqa: E402
import twai_paths as P    # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_stadt as S    # noqa: E402
import twai_streets as STR  # noqa: E402
import twai_tactics as T  # noqa: E402

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
GROUND = 2.4
HEAVY, FAST, PIKE, CAV, BOW = "Rom_Triarii", "Rom_Plebs", "Gre_Hoplites", "Rom_Equites", "Gre_Cretan_Archers"


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0, routing=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
            "general": uid == "A1.1"}


def mkst(units, tick, buildings=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {},
          "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
WG = {g["name"]: g for g in city.gates}["West gate"]
NG = {g["name"]: g for g in city.gates}["North gate"]
PL = city.plaza
BROKEN = {WG["k"]: {"health": 0.0, "owner": 1.0}}
BLOCK = [(-35, 75), (-30, 68), (-27, 80)]            # the pike block of 01:34 on the street West gate -> area 19


def attacker(units, phase="city", buildings=None, spread=True):
    """A tactician attacking Brundisium with its SiegeAttack in the given phase; returns (tac, sa, log)."""
    SG.ATT_SPREAD = spread
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    ta.step(mkst(units, 1, buildings if buildings is not None else BROKEN), {})
    sa = ta.siege_attack
    sa.phase, sa.phase_t = phase, 0
    return ta, sa, log


def run(ta, sa, units, tick, buildings=None):
    st = mkst(units, tick, buildings if buildings is not None else BROKEN)
    return sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())


GEN = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav")]
pikes = [un("E1.%d" % (i + 1), PIKE, x, z) for i, (x, z) in enumerate(BLOCK)]

# ---------------------------------------------------------------- 1. places on the street net
print("--- 1. places on the street net of Brundisium")
k_blk = STR.locate(city, BLOCK[0])
k_gate = ("n", city.node_at(-87, 90, near_m=120.0))
check("an enemy on the street stands on the street, not on the gate's node (%s, gate %s)" % (k_blk, k_gate),
      k_blk is not None and k_blk[0] == "e" and k_blk != k_gate, k_blk)
F = STR.fronts(city, pikes)
check("three units on one street are one front (%d)" % len(F), len(F) == 1 and len(list(F.values())[0]["foes"]) == 3, F.keys())
fr = list(F.values())[0]
check("the 34 m street takes 2 units per side (1 fighting + 1 behind), width %.0f" % fr["width"],
      30 <= fr["width"] <= 38 and STR.capacity(fr) == 2, fr["width"])
w = STR.round_way(city, fr, (-87, 90), {k_gate[1]: 0.0}, k_gate)
check("the way round from the West gate leads north round the blocks to the other end (%s m instead of %s m)" % (
    w and round(w["L2"]), w and round(w["L1"])), w is not None and 380 <= w["L2"] <= 480 and w["L1"] < 120
      and w["pts"][0][1] > 110 and STR.locate(city, w["pts"][-1]) not in (k_gate, k_blk), w)

# ---------------------------------------------------------------- 2. foot splits
print("--- 2. foot: capacity in front, the fastest go round")
foot = [un("A1.2", HEAVY, -50, 78), un("A1.3", HEAVY, -58, 84), un("A1.4", HEAVY, -70, 88), un("A1.5", HEAVY, -76, 82),
        un("A1.6", HEAVY, -80, 92), un("A1.7", FAST, -84, 96), un("A1.8", FAST, -90, 90), un("A1.9", FAST, -82, 86)]
ta, sa, L = attacker(GEN + foot + pikes)
g1 = run(ta, sa, GEN + foot + pikes, 100)
rnd = sorted(g["units"][0] for g in g1 if g["name"].startswith("Round "))
direct = [u["id"] for u in foot if (grp(g1, u["id"]) or {}).get("task") == "attack"]
check("as many units go round as the far side takes: 2 (%s)" % rnd, len(rnd) == 2, [g["name"] for g in g1])
check("the ones going round are fast units, the heavy ones stay in front (%s)" % rnd,
      rnd and all(ta.db.get(ta_u["type"])["speed_run"] >= 4.0 for ta_u in foot if ta_u["id"] in rnd), rnd)
cg1 = [g for g in g1 if g["name"].startswith("Capture gate")]
check("the units in contact and the rest attack at once with the old orders (%d direct, %d to a gate)" % (len(direct), len(cg1)),
      "A1.2" in direct and "A1.3" in direct and len(direct) == len(foot) - 2 - len(cg1) and len(cg1) <= 1, direct)
gr = grp(g1, rnd[0]) if rnd else None
KN = sa.spread.walker.left(rnd[0]) if rnd else []      # RT: one street knot per order (twai_route.Walker)
check("the way round is a march to the first street knot north of the gate, %d knots remembered (%s)" % (len(KN), gr and gr.get("to")),
      gr and gr["task"] == "move" and gr["to"][1] > 110 and len(KN) >= 8 and not gr.get("engage_within_m"), gr)
check("log and note: goes round by another street (%s)" % ta.notes.get(rnd[0] if rnd else ""),
      any("goes round by another street" in s for s in L) and rnd and "street net" in ta.notes.get(rnd[0], ""), L[-4:])
# the unit walked past the first street point: the way goes on, nobody else is sent
wp0 = KN[0]
moved = [dict(u, x=wp0[0] + 5, z=wp0[1] + 5) if u["id"] == rnd[0] else u for u in foot]
g2 = run(ta, sa, GEN + moved + pikes, 110)
gr2 = grp(g2, rnd[0])
check("next tick: the same two keep going round, the passed street knot is not walked again (%s -> %s knots)" % (
    len(KN), len(sa.spread.walker.left(rnd[0]))),
      sorted(g["units"][0] for g in g2 if g["name"].startswith("Round ")) == rnd and gr2
      and len(sa.spread.walker.left(rnd[0])) == len(KN) - 1 and gr2["to"] == list(KN[1]), gr2)
# arrived on the other side
far = moved
for q in KN[1:]:                       # it walks its knots one after the other
    far = [dict(u, x=q[0], z=q[1]) if u["id"] == rnd[0] else u for u in foot]
    g3 = run(ta, sa, GEN + far + pikes, 200)
gr3 = grp(g3, rnd[0])
check("at the last knot on the other side: attacks the block from behind (%s)" % (gr3 and (gr3["task"], gr3.get("target")),),
      gr3 and gr3["task"] == "attack" and gr3["target"] in ("E1.1", "E1.2", "E1.3"), gr3)
lim = sa.spread.plan[rnd[1]]["limit"]
g4 = run(ta, sa, GEN + far + pikes, 100 + lim + 5)
check("time limit (%d s): the other one gives up, attacks directly and gets no new way round" % lim,
      any("did not get round" in s for s in L) and (grp(g4, rnd[1]) or {}).get("name", "").startswith(("Clear", "City"))
      and (grp(run(ta, sa, GEN + far + pikes, 100 + lim + 6), rnd[1]) or {}).get("name", "").startswith(("Clear", "City")),
      grp(g4, rnd[1]))
tb, sb, LB = attacker(GEN + foot + pikes, spread=False)
g0 = run(tb, sb, GEN + foot + pikes, 100)
check("switch ATT_SPREAD off: no group of the street net, every unit attacks as before",
      not any(g["name"].startswith(("Round", "Capture gate")) for g in g0) and getattr(sb, "spread", None) is None
      and all((grp(g0, u["id"]) or {}).get("task") == "attack" for u in foot), [g["name"] for g in g0])
up = [dict(u, alt=GROUND + 12.0, x=-150, z=40) if u["id"] == "A1.9" else u for u in foot]
tc, sc, LC = attacker(GEN + up + pikes)
g5 = run(tc, sc, GEN + up + pikes, 100)
check("a unit on the wall gets no order from the street net (%s)" % ((grp(g5, "A1.9") or {}).get("name")),
      not (grp(g5, "A1.9") or {}).get("name", "").startswith(("Round", "Capture")), grp(g5, "A1.9"))

# ---------------------------------------------------------------- 3. cavalry
print("--- 3. cavalry: by the streets, never frontally into spears")
import twai_siegecav as SCV
SCV_OLD, SCV.SCV1_ON = SCV.SCV1_ON, False   # SCV1 on: A1.20 gathers at (-69, 80) inside the West gate instead of these old rides (3 of 4 red)
cav = [un("A1.20", CAV, -95, 100, 80, kind="cav")]
pin = [un("A1.2", HEAVY, -50, 78), un("A1.3", HEAVY, -58, 84)]
td, sd, LD = attacker(GEN + pin + cav + pikes)
for t0 in range(100, 100 + CA.CA_PIN_S):   # SN4b: a spear is a cavalry target after CA_PIN_S s pinned
    run(td, sd, GEN + pin + cav + pikes, t0)
g6 = run(td, sd, GEN + pin + cav + pikes, 100 + CA.CA_PIN_S)
gc = grp(g6, "A1.20")
check("the pike block is pinned: the cavalry rides round to its rear, not through the block (%s)" % (gc and gc.get("to")),
      gc and gc["name"].startswith("Cavalry") and gc["task"] == "move" and gc["to"][1] > 110
      and "A1.20" in sd.spread.plan, gc)
bows = [un("E1.7", BOW, 140, 120, 120, kind="ranged", ammo=300.0, rng=150)]
te, se, LE = attacker(GEN + pin + cav + pikes + bows)
g7 = run(te, se, GEN + pin + cav + pikes + bows, 100)
gc = grp(g7, "A1.20")
check("enemy archers elsewhere in town: the cavalry goes for them first, by streets without spears (%s)" % (
    se.spread.plan.get("A1.20", {}).get("eids")), se.spread.plan.get("A1.20", {}).get("eids") == ["E1.7"]
      and gc and gc["task"] == "move" and all(STR.locate(city, q) != k_blk for q in se.spread.walker.left("A1.20")), gc)
tf, sf, LF = attacker(GEN + [un("A1.2", HEAVY, -300, 120)] + cav + pikes)
g8 = run(tf, sf, GEN + [un("A1.2", HEAVY, -300, 120)] + cav + pikes, 100)
gc = grp(g8, "A1.20")
check("nobody pins the pikes yet: the cavalry rides to the square another way, no attack on the pikes (%s)" % (gc and gc["name"]),
      gc and gc["task"] == "move" and math.hypot(gc["to"][0] - PL[0], gc["to"][1] - PL[1]) < 5
      and all(STR.locate(city, q) != k_blk for q in gc["waypoints"]), gc)
check("no cavalry order in all three scenes is an attack on a pike unit from the front",
      all((grp(g, "A1.20") or {}).get("task") != "attack" for g in (g6, g7, g8)))
SCV.SCV1_ON = SCV_OLD

# ---------------------------------------------------------------- 4. capture gate
print("--- 4. capture gate: one unit stands or fights at the gate until it is taken and free")
CLOSED = {WG["k"]: {"health": 1.0, "owner": 1.0}}
TAKEN = {WG["k"]: {"health": 1.0, "owner": 0.0}}
ins = [un("A1.2", HEAVY, -100, 80), un("A1.3", HEAVY, -120, 60), un("A1.4", FAST, -125, 50), un("A1.5", FAST, -128, 44)]
far_foe = [un("E1.1", PIKE, 60, 20)]
tg_, sg_, LG = attacker(GEN + ins + far_foe, phase="breach", buildings=CLOSED)
g9 = run(tg_, sg_, GEN + ins + far_foe, 2, CLOSED)
t = sg_.gate_taker
gt = grp(g9, t)
check("gate closed: the taker %s has the task capture gate and stands at its inner side (%s)" % (t, gt and gt["name"]),
      gt and gt["name"] == "Capture gate West gate" and gt["task"] == "move" and tg_.notes[t].startswith("capture gate")
      and math.hypot(gt["to"][0] - WG["pos"][0], gt["to"][1] - WG["pos"][1]) <= 40, gt)
near_foe = [un("E1.1", PIKE, WG["pos"][0] + 25, WG["pos"][1] - 15)]
g10 = run(tg_, sg_, GEN + ins + near_foe, 3, CLOSED)
gt = grp(g10, t)
check("an enemy within 40 m of the gate: the taker fights it, still capture gate (%s)" % str(gt and (gt["task"], gt.get("target"))),
      gt and gt["name"] == "Capture gate West gate" and gt["task"] == "attack" and gt["target"] == "E1.1"
      and tg_.notes[t].startswith("capture gate") and t not in sg_.spread.plan, gt)
g11 = run(tg_, sg_, GEN + ins + near_foe, 4, TAKEN)
gt = grp(g11, t)
check("gate taken but the enemy is still within 40 m: the task stays capture gate (%s)" % tg_.notes.get(t),
      "West gate" in sg_.open_gates and tg_.notes.get(t, "").startswith("capture gate"), (gt, tg_.notes.get(t)))
g12 = run(tg_, sg_, GEN + ins + far_foe, 5, TAKEN)
gt = grp(g12, t)
check("gate taken and no enemy within 40 m: the unit is free and joins the fight again (%s)" % (gt and gt["name"]),
      any("joins the fight again" in s for s in LG) and "West gate" not in sg_.spread.cap
      and SG.ATT_HOLD_THREAT_M == 40.0 == STR.SN_GATE_FREE_M
      and not (gt or {}).get("name", "").startswith(("Capture", "Hold")), (gt, LG[-3:]))
# a second gate on the way round
many = foot + [un("A1.10", FAST, -92, 84), un("A1.11", FAST, -96, 98)]
th, sh, LH = attacker(GEN + many + pikes)
g13 = run(th, sh, GEN + many + pikes, 100)
cg = [g for g in g13 if g["name"] == "Capture gate North gate"]
check("the way round passes the North gate from inside: one unit goes there to capture it (%s), the others go round (%d)" % (
    cg and cg[0]["units"], len([g for g in g13 if g["name"].startswith("Round ")])),
      len(cg) == 1 and len([g for g in g13 if g["name"].startswith("Round ")]) == 2
      and math.hypot(cg[0]["to"][0] - NG["pos"][0], cg[0]["to"][1] - NG["pos"][1]) <= 40
      and th.notes[cg[0]["units"][0]].startswith("capture gate"), [g["name"] for g in g13])
cu = cg[0]["units"][0] if cg else None
at = [dict(u, x=cg[0]["to"][0], z=cg[0]["to"][1]) if cg and u["id"] == cu else u for u in many]
g14 = run(th, sh, GEN + at + pikes, 130, {**BROKEN, NG["k"]: {"health": 1.0, "owner": 1.0}})
g15 = run(th, sh, GEN + at + pikes, 150, {**BROKEN, NG["k"]: {"health": 1.0, "owner": 0.0}})
check("it stands there until the North gate is taken, then it is free again",
      (grp(g14, cu) or {}).get("name") == "Capture gate North gate" and "North gate" not in sh.spread.cap
      and (grp(g15, cu) or {}).get("name") != "Capture gate North gate", (grp(g14, cu), grp(g15, cu)))
fx, gx = STR.fronts, None
STR.fronts = lambda *a: 1 / 0
try:
    gx = run(th, sh, GEN + many + pikes, 160)
except Exception as ex:  # noqa
    LH.append("CRASH %r" % (ex,))
STR.fronts = fx
check("an error inside the street net does not stop the siege attack (logged, the old orders go on)",
      gx is not None and any("street net: error" in s for s in LH) and all(grp(gx, u["id"]) for u in many), LH[-2:])

SG.ATT_SPREAD = False
print("\nRESULT sn: %s (%d errors)" % ("OK" if not FAILS else "ERRORS", len(FAILS)))
sys.exit(len(FAILS))
