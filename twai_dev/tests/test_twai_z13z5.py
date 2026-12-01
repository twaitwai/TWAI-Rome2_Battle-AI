# -*- coding: utf-8 -*-
"""Z13z5 (game test G13w4 08.11. 23:05-23:30, Brundisium both ways, mod set dei).
Owner: the archers still do not spawn on the wall as the game AI does; one unit was caught in melee although it could
have got away (A1.11: occupy_zone walked it out of the West gate); the others below did little; in the attack all units
first turned 360 degrees on the spot; the galleries stood still; the ram rammed nothing (it switches to melee by itself
when occupied); hand units to the game where TWAI does not get on. Plan 4h: after taking the wall come down by several
stairs and attack from several sides (pincer).
1. Wall doors (twai_cs2 wall_door pipes) of greek_port_a: ground ends inside, tops on the walkway.
2. Deployment (Brundisium, G13r first tick with the sides swapped): no walkway teleport, stair foot at a wall door,
   occupy_zone in the deployment (sc_siege_of_carthage), a missile unit the game put on the wall near the threat stays.
3. Defence: a wall unit outside the walls goes back in through the nearest gate (skirmish on), its place is not used again;
   Claude may move an outside missile unit to the gate.
4. Abilities: the bridge's refusal line is read (also without "o="), the key is not sent to that unit again; no formation
   again within SIEGE_FORM_UP_HOLD_S after it went off for going up.
5. Attack: galleries off, the ram crew goes to the game AI once it holds the ram, back to TWAI when the gate is open; the
   staging rows are filled from the front.
6. Pincer: units on the wall walk to wall doors on both sides of the breach and come down there.
Needs the maps (TWAI_GAME with twai\\data\\twai_karten, twai_mauer_objekte.zip next to it) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13z5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import tempfile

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
SG.RAMKEEP_ON = False     # RM1 (on since 16.11.) has its own test (test_twai_rm1.py): this test pins the old ram rules
SG.ATT_RAM_HANDS_OFF, SG.ATT_OCCUPY_HELD, SG.ATT_STAY_UP = False, True, False   # Z13z7 defaults off (old ram/occupy/pincer rules)
SG.ATT_CITY_CLEAR, SG.ATT_GATE_FIRST = False, False   # Z13z8 defaults off (old rules checked here)
import twai_deploy as DP  # noqa: E402
if hasattr(DP, "DEPLOY_SIEGE_GAME"):
    DP.DEPLOY_SIEGE_GAME = False   # Z13z6 default off here (the deployer itself is checked)
import twai_genabil as GA  # noqa: E402
for _k in ("ATT_CARRIER_KEEP", "ATT_DIRECT_DOCK", "ATT_RAM_DIRECT"):   # Z13z6 defaults off here (checked in test_twai_z13z6.py)
    if hasattr(SG, _k):
        setattr(SG, _k, False)
if hasattr(T, "SIEGE_WALL_DOWN_ON"):
    T.SIEGE_WALL_DOWN_ON = False

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
ZIP = os.path.join(os.path.dirname(os.path.abspath(KARTEN)), SG.DOOR_ZIP)

print("--- 4. abilities refused by the game (no map needed)")
LINE = ('23:23:25 [battle4f] order A1.2,ability,dylans_test_2: ability failed: [string "twai/twai_battle4f.lua"]:769: '
        'calling \'perform_special_ability\' on bad self (error: unit \'2\' does not support this special ability)')
r = GA.parse_log_line(LINE)
check("the G13w4 refusal line is read (%s)" % (r[:3],) if r else "read", r is not None and r[0] == "A1.2" and
      r[1] == "dylans_test_2" and r[2] is False, r)
r2 = GA.parse_log_line('23:22:46 [battle4f] order A1.1,ability,com_inspire_unit: ability failed: x')
check("com_ refusal without o= is read too (Z23 never saw one)", r2 is not None and r2[1] == "com_inspire_unit", r2)
r3 = GA.parse_log_line('x [battle4f] order o=A1.1,ability,com_rally: ability failed: y')
check("old form with o= still read", r3 is not None and r3[1] == "com_rally", r3)

if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  parts 1-3, 5-6 (no twai_karten in %s or no twai_units.json)" % KARTEN)
    sys.exit(1 if FAILS else 0)
import twai_stadt as S  # noqa: E402
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "teleport"}
WALL_ALT, GROUND = 17.1, 2.4


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
            "general": uid == "A1.1"}


def mkst(units, tick=3, phase="battle", caps=CAPS, vehicles=None, buildings=None):
    st = {"tick": tick, "phase": phase, "units": units, "buildings": buildings or {}, "vehicles": vehicles or {},
          "caps": set(caps)}
    st["by_id"] = {u["id"]: u for u in units}
    return st


bru = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")

print("--- 1. wall doors of greek_port_a")
doors = SG.wall_doors(bru)
if not os.path.exists(ZIP):
    print("SKIP  no %s" % ZIP)
check("15 wall doors (towers and straight_with_doors pieces), %s" % getattr(bru, "_doors_err", ""), len(doors) == 15,
      [d["k"] for d in doors])
check("every ground end inside the city", all(bru.is_inside(*d["ground"]) is True for d in doors))
check("tops near the walkway line 28 (within 12 m)", all((SG.walk_point(bru, *d["top"]) is not None and
                                                          T.dist(SG.walk_point(bru, *d["top"]), d["top"]) < 12.0)
                                                         for d in doors),
      [(d["k"], d["top"]) for d in doors if SG.walk_point(bru, *d["top"]) is None or
       T.dist(SG.walk_point(bru, *d["top"]), d["top"]) >= 12.0])
d21 = SG.nearest_door(bru, (-144.0, 68.0), 30.0)
check("wall piece 21 (G13w4 tower dock) has its own door (k 21)", d21 is not None and d21["k"] == 21, d21)
check("A1.11's G13w4 place (-137, -33) has no door within 45 m", SG.nearest_door(bru, (-137.0, -33.0), 45.0) is None)

print("--- 2. deployment: occupy_zone in the deployment, no walkway teleport, game wall units stay")
txt = open(os.path.join(HERE, "testdata", "g13r_record.txt"), encoding="utf-8").read().split("\n# ")[0]
txt = txt.split("\n", 1)[1].replace("u=A", "u=X").replace("u=E", "u=A").replace("u=X", "u=E")
txt = txt.replace("ai=1", "phase=deploy\ncap=%s\nai=2" % ",".join(sorted(CAPS)), 1)
stb = X.parse_state(txt)
LB = []
tb = T.Tactician(DB, log=LB.append)
tb.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
tb.city, tb.place_fn = bru, bru.place_of
role = tb.eff_role
miss = [u for u in stb["units"] if u["side"] == "A" and T.is_missile(role(u)) and not T.is_cav(role(u))
        and role(u) != "artillery"]
check("scene: missile units (%s)" % [u["id"] for u in miss], len(miss) >= 2)
# the game put one archer on the west wall near the attack (height of the walkway)
keep = miss[0]
wp = SG.walk_point(bru, -140.0, 72.0)
keep.update(x=wp[0], z=wp[1], alt=WALL_ALT)
tmp = tempfile.mkdtemp(prefix="twai_z13z5_")
dep = DP.Deployer(tb, tmp, LB.append)
l1 = dep.step(stb)
tp = {l.split(",")[0][2:]: l for l in l1 if ",teleport," in l}
check("the archer the game put on the west wall stays (no teleport for %s)" % keep["id"], keep["id"] not in tp,
      tp.get(keep["id"]))
check("its place is its deployment home", keep["id"] in tb.deploy_homes and T.dist(tb.deploy_homes[keep["id"]], wp) < 3.0,
      tb.deploy_homes.get(keep["id"]))
check("log: stays on the wall where the game put it", any("stays on the wall where the game put it" in s for s in LB),
      [s for s in LB if "Deployment" in s][:4])
walk = [l for uid, l in tp.items() if len(l.split(",")) >= 8]
check("no walkway teleport with height (G13w4: landed on the ground)", not walk, walk)
stair = [uid for uid in tp if uid in tb.deploy_homes]
check("the other missile units go to a stair foot below their wall place (%s)" % stair, len(stair) >= 1, tp)
at_door = [uid for uid in stair if any(T.dist((float(tp[uid].split(",")[2]), float(tp[uid].split(",")[3])), d["ground"])
                                       < 3.0 for d in doors)]
check("a stair foot is the ground end of a wall door (%s)" % at_door, len(at_door) >= 1,
      [(u, tp[u]) for u in stair])
# the units land at their points; two ticks later occupy_zone in the deployment
for uid, l in tp.items():
    f = l.split(",")
    u = stb["by_id"][uid]
    u["x"], u["z"] = float(f[2]), float(f[3])
l2, l3 = [], []
for t in (4, 5, 6):
    s2 = dict(stb)
    s2["tick"] = t
    l2 += dep.step(s2)
zl = [l for l in l2 if ",zone," in l]
check("occupy_zone at the wall place during the deployment for every stair unit (%s)" % zl,
      sorted(l.split(",")[0][2:] for l in zl) == sorted(stair), (zl, stair))
check("zone at the home (not at the foot)", all(T.dist((float(l.split(",")[2]), float(l.split(",")[3])),
                                                       tb.deploy_homes[l.split(",")[0][2:]]) < 1.0 for l in zl))
check("log: occupy_zone ... during the deployment", any("during the deployment" in s for s in LB))
# the game puts them up: check by height
for l in zl:
    u = stb["by_id"][l.split(",")[0][2:]]
    h = tb.deploy_homes[u["id"]]
    u["x"], u["z"], u["alt"] = h[0], h[1], WALL_ALT
for t in (8, 9):
    s3 = dict(stb)
    s3["tick"] = t
    l3 += dep.step(s3)
check("no second zone order", not [l for l in l3 if ",zone," in l], l3)
check("deployment check: on the wall after occupy_zone", any("is on the wall after occupy_zone in the deployment" in s
                                                              for s in LB), [s for s in LB if "check" in s][-3:])

print("--- 3. defence: a wall unit outside the walls goes back in")
LD = []
td = T.Tactician(DB, log=LD.append)
td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
td.city, td.city_ok, td.place_fn = bru, True, bru.place_of
own = [un("A1.1", "Rom_General", 0, 30, 60, kind="cav"), un("A1.4", "Gre_Hoplites", -87, 90),
       un("A1.11", "Gre_Archers", -147, -10, 132, 30.0, ammo=2376, rng=155),
       un("A1.12", "Gre_Archers", -58, 148, 132, 30.0, ammo=2376, rng=155, alt=WALL_ALT)]
foes = [un("E1.1", "Rom_General", -493, 163, 48, kind="cav"), un("E1.5", "Rom_Hastati", -420, 60),
        un("E1.6", "Rom_Hastati", -430, 20)]
td.step(mkst(own + foes, 1))
td.siege_roles["A1.11"] = ("wall", None)
td.siege_home["A1.11"] = (-137.0, -33.0)
by = {u["id"]: u for u in own}
by["A1.11"].update(x=-141.0, z=95.0)   # G13w4 tick 305: outside the West gate
check("scene: A1.11 at (-141, 95) is outside", bru.is_inside(-141.0, 95.0) is False)
grp = []
for t in range(2, 9):
    plan, _ab = td.step(mkst(own + foes, t))
    if plan:
        grp = plan.get("groups") or []
g11 = next((g for g in grp if "A1.11" in g["units"]), None)
check("A1.11 gets 'Back in' through the West gate (%s)" % (g11 and g11.get("name")), g11 is not None and
      g11["name"].startswith("Back in") and g11["task"] == "move" and g11.get("run") and bru.is_inside(*g11["to"]) is True,
      g11)
check("via the gate (waypoints end at the West gate)", g11 is not None and g11.get("waypoints") and
      T.dist(tuple(g11["waypoints"][-1]), (-104.0, 108.0)) < 20.0, g11 and g11.get("waypoints"))
check("its wall place is not used again (out_bad)", (-137.0, -33.0) in td.out_bad, td.out_bad)
check("skirmish on for the missile unit outside", any(l == "o=A1.11,skirmish,1" for l in td.extra_lines) or
      "A1.11" in td.skirm, td.extra_lines)
check("log: stands outside the walls", any("stands outside the walls" in s for s in LD), [s for s in LD if "A1.11" in s][-3:])
check("the archer on the wall is not touched by the guard", not any("A1.12 stands outside" in s for s in LD))
why = td.siege_directive_check({"unit": "A1.11", "action": "move", "x": -95.0, "z": 98.0}, mkst(own + foes, 9))
check("Claude may pull the outside archers back to the gate (G13w4 refused it): %s" % why, why is None, why)
by["A1.11"].update(x=-18.0, z=38.0)   # on the path West gate -> square
for t in (10, 11, 12):
    td.step(mkst(own + foes, t))
check("log: back inside", any("A1.11 is back inside" in s for s in LD), [s for s in LD if "A1.11" in s][-2:])

print("--- 4b. tactician: refused key never again, formation hold after going up")
ta4 = T.Tactician(DB, log=lambda s: None)
ta4.ability_on["A1.2"] = "dylans_test_2"
ta4.ability_refused("A1.2", "dylans_test_2", "unit '2' does not support this special ability")
check("refused: in abil_bad and no longer counted as on", ("A1.2", "dylans_test_2") in ta4.abil_bad and
      "A1.2" not in ta4.ability_on)
check("SIEGE_FORM_UP_HOLD_S is 60 s", T.SIEGE_FORM_UP_HOLD_S == 60)

print("--- 5. attack: galleries off, the ram to the game AI, rows from the front")
check("galleries off by default (G13w4)", SG.ATT_GAL_ON is False)
LA = []
ta = T.Tactician(DB, log=LA.append)
ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
ta.city, ta.city_ok, ta.place_fn = bru, True, bru.place_of
SPEAR = "Rom_Hastati"
arm = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav"), un("A1.6", SPEAR, -359, 128, 144, 9.0)]
# G13w4 deployment: a column from z 309 down to z -4 at x -410..-446, front at x -350
arm += [un("A1.%d" % i, SPEAR, -410 - 3 * (i - 7), 278 - 30 * (i - 7), 144, 30.0) for i in range(7, 18)]
foe = [un("E1.1", "Rom_General", 136, 37, 60, kind="cav"), un("E1.2", SPEAR, 140, 60, 150, 30.0)]
VEH = {4: {"x": -362.0, "z": 145.0}}


def sto(units, tick, gate_h=1.0):
    return mkst([dict(u) for u in units], tick, vehicles=VEH, buildings={65: {"health": gate_h, "owner": 1.0}})


grp = ta.step(sto(arm + foe, 1))
sa = ta.siege_attack
stage = sa.sector["stage"]
gate = sa.sector["gate"]
grp1 = sa.step(sto(arm + foe, 2), foe, set())
rows = [g for g in grp1 if g["name"].startswith("Stage foot")]
fwd = SG.norm(gate["pos"][0] - stage[0], gate["pos"][1] - stage[1])
byA = {u["id"]: u for u in arm}


def proj(uid):
    u = byA[uid]
    return (u["x"] - stage[0]) * fwd[0] + (u["z"] - stage[1]) * fwd[1]


if len(rows) == 2:
    front = min(proj(x) for x in rows[0]["units"])
    back = max(proj(x) for x in rows[1]["units"])
    check("staging rows from the front: every unit of row 1 stands nearer the gate than every unit of row 2 "
          "(%.0f >= %.0f)" % (front, back), front >= back, [(g["name"], g["units"]) for g in rows])
else:
    check("two staging rows (%d)" % len(rows), False, [g["name"] for g in grp1])
# the ram: A1.6 is the crew of vehicle 4 and holds it after the claim
sa.veh_crew, sa.veh_kind, sa.kinds = {4: "A1.6"}, {4: "ram"}, dict(sa.kinds, **{"A1.6": "ram"})
sa.phase, sa.phase_t = "assault", 10
sa.jobs = {"A1.6": {"what": "gate", "k": 65, "pos": tuple(gate["pos"]), "since": 10, "start_d": 280.0,
                    "claim": (4, 10), "claimed": True}}
byA["A1.6"].update(x=-360.0, z=140.0, width=9.0)
g2 = sa.step(sto(arm + foe, 18), foe, set())
gr = next((g for g in g2 if "A1.6" in g["units"]), None)
check("A1.6 holds its ram after the claim: handed to the game AI (release) (%s)" % (gr and gr["task"]),
      gr is not None and gr["task"] == "release" and sa.jobs["A1.6"].get("game"), gr)
check("log: handed to the game AI", any("handed to the game AI" in s for s in LA), [s for s in LA if "A1.6" in s][-2:])
byA["A1.6"].update(x=-150.0, z=114.0, width=40.0)   # wide: TWAI would have dropped it as "lost its ram"
for t in range(19, 80, 10):
    g3 = sa.step(sto(arm + foe, t), foe, set())
gr = next((g for g in g3 if "A1.6" in g["units"]), None)
check("it stays with the game AI (no TWAI job checks, no orders) until the gate opens", gr is not None and
      gr["task"] == "release" and "A1.6" in sa.jobs, gr)
check("log: ram crew with the game AI ... gate health", any("with the game AI at" in s and "gate health 1.00" in s
                                                            for s in LA))
ex = X.Executor()
s4 = sto(arm + foe, 81)
ex.set_plan({"groups": [{"name": "Ram A1.6", "units": ["A1.6"], "task": "assault", "building": 65,
                         "building_pos": list(gate["pos"]), "run": False}]}, s4)
ex.order_lines(s4, ex.step(s4))
ex.set_plan({"groups": [gr]}, s4)
ln = [l for l in ex.order_lines(s4, ex.step(s4)) if l.startswith("o=A1.6,")]
ln2 = [l for l in ex.order_lines(s4, ex.step(s4)) if l.startswith("o=A1.6,")]
check("bridge line: release once (%s, then %s)" % (ln, ln2), ln == ["o=A1.6,release"] and ln2 == [], (ln, ln2))
g5 = sa.step(sto(arm + foe, 90, gate_h=0.0), foe, set())
check("gate broken: the crew is back with TWAI (job done)", "A1.6" not in sa.jobs and any(
    "takes it back from the game AI" in s for s in LA), [s for s in LA if "A1.6" in s][-2:])

print("--- 6. pincer over several wall doors")
# WDR1 pin (owner 01.12.2026): E1.2 stands 20 m from the foot of door 69, which WDR1 counts as blocked stairs; this
# section asserts the old pincer descent at door 69, so it runs with ATT_WALL_DOOR off (WDR1 is tested in test_twai_wdr1)
WD_KEEP, SG.ATT_WALL_DOOR = SG.ATT_WALL_DOOR, False
LP = []
tp6 = T.Tactician(DB, log=LP.append)
tp6.battle = ta.battle
tp6.city, tp6.city_ok, tp6.place_fn = bru, True, bru.place_of
w21 = SG.walk_point(bru, -142.0, 64.0)
up = [un("A1.%d" % i, SPEAR, w21[0] + 2 * i, w21[1] - 2 * i, 140, 30.0, alt=WALL_ALT) for i in (3, 9, 11, 5)]
gen = [un("A1.1", "Rom_General", -400, 150, 48, kind="cav")]
inside = [un("E1.2", SPEAR, -110, 60, 150, 30.0), un("E1.12", SPEAR, -100, 45, 150, 30.0),
          un("E1.7", SPEAR, -95, 70, 150, 30.0)]
tp6.step(mkst(up + gen + inside, 1))
sp = tp6.siege_attack
sp.phase, sp.phase_t = "breach", 5
sp.docked = {21: {"pos": (-144.0, 68.0), "to": tuple(w21), "since": 4, "by": "A1.3", "sent": 0}}
gp = sp.step(mkst(up + gen + inside, 6), inside, set())
pin = {g["units"][0]: g for g in gp if g["name"].startswith("Pincer")}
check("2 units on the wall go to other wall doors (towers 69 and 67 beside the West gate), the one nearest the enemy "
      "stays (%s)" % sorted(pin), len(pin) == 2 and "A1.9" not in pin, [(g["name"], g["task"]) for g in gp])
used_doors = {sp.pincer[u]["door"] for u in pin}
check("one unit per door (%s)" % sorted(used_doors), len(used_doors) == len(pin) and used_doors == {67, 69})
fc = (sum(e["x"] for e in inside) / 3.0, sum(e["z"] for e in inside) / 3.0)
check("every door 25-200 m from the breach, its ground end within 110 m of the defenders", all(
    25.0 <= T.dist(sp.pincer[u]["top"], w21) <= 200.0 and T.dist(sp.pincer[u]["ground"], fc) <= 110.0 for u in pin))
check("door 20 (south, 170 m from the defenders) is not used", 20 not in used_doors)
check("stage 1: along the walkway to the door top (free point move, run)", all(
    T.dist(tuple(g["to"]), sp.pincer[u]["top"]) < 0.1 and g.get("run") and g.get("free_form") for u, g in pin.items()))
u0 = sorted(pin)[0]
bu = {u["id"]: u for u in up}
bu[u0].update(x=sp.pincer[u0]["top"][0], z=sp.pincer[u0]["top"][1])
gp = sp.step(mkst(up + gen + inside, 7), inside, set())
g0 = next((g for g in gp if u0 in g["units"]), None)
check("at the top: down to the ground end of the door (%s)" % (g0 and g0["to"]), g0 is not None and
      T.dist(tuple(g0["to"]), sp.pincer[u0]["ground"]) < 0.1, g0)
gr0 = sp.pincer[u0]["ground"]
bu[u0].update(x=gr0[0], z=gr0[1], alt=GROUND)
gp = sp.step(mkst(up + gen + inside, 8), inside, set())
g0 = next((g for g in gp if u0 in g["units"]), None)
check("down: done, clear_step leads it against the nearest enemy (%s)" % (g0 and g0["name"]), g0 is not None and
      g0["name"].startswith("Clear") and u0 in sp.pincer_done, g0)
u1 = sorted(pin)[1]
gp = sp.step(mkst(up + gen + inside, 6 + SG.ATT_PINCER_STAGE_S + 1), inside, set())
check("safe end by time: stage top ends after %d s (%s)" % (SG.ATT_PINCER_STAGE_S, sp.pincer.get(u1, {}).get("stage")),
      sp.pincer.get(u1, {}).get("stage") == "down" or u1 in sp.pincer_done)
check("log: pincer lines", sum(1 for s in LP if "pincer:" in s) >= 4, [s for s in LP if "pincer" in s][:3])
# no enemy inside: no pincer
sq = T.Tactician(DB, log=lambda s: None)
sq.battle = ta.battle
sq.city, sq.city_ok, sq.place_fn = bru, True, bru.place_of
sq.step(mkst(up + gen, 1))
sq.siege_attack.phase = "breach"
sq.siege_attack.docked = dict(sp.docked)
gq = sq.siege_attack.step(mkst(up + gen, 6), [], set())
check("no enemy inside or on the wall: no pincer", not any(g["name"].startswith("Pincer") for g in gq))
SG.ATT_WALL_DOOR = WD_KEEP

print()
print("RESULT z13z5: %s (%d errors)" % ("OK" if not FAILS else "ERRORS", len(FAILS)))
sys.exit(1 if FAILS else 0)
