"""Z13z8 (G13w7, session sessions\\20261109_125211): tests for the fixes of this package.
1. Field, hopeless: withdraw is absolute flight (owner rule: "like an ability, the unit flees"): the general always withdraws,
   also out of melee; a withdrawn unit keeps it; a unit in melee only from the front withdraws, a surrounded one makes a
   last stand; the commander sends no line any more for a unit once its withdraw went out.
2. Executor: cavalry and the general go round an enemy unit that stands on the straight line to their target, and do not
   charge a spear unit into its front; the general never strikes spears or pikes (G13w7: "strike on E1.2" = Bronze Shield
   Pikes).
3. Siege defence: a held dock whose unit is far from it is no dock (G13w7 13:06:35: "deck in about 0 s" 200 m out, all
   archers came down); no foot up to a wall where two own units broke already, one fighter stays below; ships try other
   beach points when they do not move.
4. Siege attack: units in the wall assault get no sally order; while no gate is open they go down at the door nearest to
   the gate and fight only what stands on the way to the gate; with a gate open every enemy in the city gets attackers
   before the square; a ram left at its gate gets a new crew; a follower that does not get on tries occupy_zone.
Parts 3-4 need the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13z8.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import shutil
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
SG.ATT_SPREAD = False       # RT 11.11.: the street net is on by default now; this file checks the orders before it (test_twai_sn.py, test_twai_rt.py)
SG.ATT_GATE_QUEUE = False   # GQ1 (01.12.2026) default on: this file checks the old gate flow (test_twai_gq1.py checks GQ1)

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


def field_tac(roles, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    return t


# ---------------------------------------------------------------- 1. hopeless: absolute flight
print("--- 1. hopeless battle: the general flees, withdraw is sticky, only surrounded units make a last stand")
import twai_giveup as _GU  # noqa: E402
_PIN = (T.VERDICT_ON, _GU.GIVEUP_ON)
T.VERDICT_ON, _GU.GIVEUP_ON = False, False   # H6 and GU1 replaced the old hopeless rule; this part checks the old rule
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2"}


def hope_units(extra=()):
    us = [un("A1.1", "Rom_General", 0, -150, 40, kind="cav"), un("A1.5", "Rom_Hastati", -40, -20, 60),
          un("A1.4", "Rom_Hastati", 300, -300, 50), un("A1.6", "Rom_Hastati", 200, 0, 40)]
    us += [un("E1.%d" % i, "Gal_Axemen", -60 + 20 * i, 0, 160, bearing=180.0) for i in range(2, 8)]
    us += [un("E1.9", "Gal_Medium_Cav", 0, -135, 100, kind="cav"),          # on the general
           un("E1.10", "Gal_Axemen", 200, 20, 160, bearing=180.0),          # A1.6: front ...
           un("E1.11", "Gal_Axemen", 200, -20, 160, bearing=0.0)]           # ... and back = surrounded
    return us + list(extra)


LH = []
th = field_tac(ROLES, LH)
th.step(mkst(hope_units(), 1100), {})
gh = {u: (grp_of(th.last_groups, u) or {}).get("task") for u in ("A1.1", "A1.4", "A1.5", "A1.6")}
check("hopeless is detected", getattr(th, "hopeless", False), LH[-3:])
check("the general in melee with E1.9 withdraws (absolute flight) (%s)" % gh["A1.1"], gh["A1.1"] == "withdraw", gh)
check("A1.5 in melee only from the front withdraws too (it can get away) (%s)" % gh["A1.5"], gh["A1.5"] == "withdraw", gh)
check("A1.6 with enemies in front and behind makes a last stand (%s)" % gh["A1.6"], gh["A1.6"] == "attack", gh)
check("A1.4 out of melee withdraws (%s)" % gh["A1.4"], gh["A1.4"] == "withdraw", gh)
check("log names the general fleeing out of melee", any("flees also out of melee" in s for s in LH), LH[-4:])
# sticky: next tick A1.4 gets an enemy on it, it keeps its withdraw
th.step(mkst(hope_units([un("E1.12", "Gal_Axemen", 300, -285, 160)]), 1101), {})
g4 = grp_of(th.last_groups, "A1.4")
check("a withdrawn unit that gets an enemy on it keeps withdraw (no last stand) (%s)" % (g4 and g4["task"]),
      g4 and g4["task"] == "withdraw", g4)
# old rule: the G13w7 fault (the general turned to a last stand)
T.HOPELESS_STICKY = False
to = field_tac(ROLES)
to.step(mkst(hope_units(), 1100), {})
go = grp_of(to.last_groups, "A1.1")
check("old rule (HOPELESS_STICKY off) shows the G13w7 fault: the general in melee makes a last stand (%s)" % (go and go["task"]),
      go and go["task"] == "attack", go)
T.HOPELESS_STICKY = True

# 1b the commander: once the withdraw line went out, no line any more for that unit
import twai_general2 as G2  # noqa: E402
gdir = tempfile.mkdtemp(prefix="twai_z13z8_")
try:
    LC = []
    cm = G2.Commander(G2.NoBackend(), DB, gdir, LC.append, G2.NullDiag())
    cm.started = True
    fake = [["o=A1.2,withdraw", "o=A1.3,move,0.0,0.0,run"], ["o=A1.2,attack,E1.2,melee", "o=A1.3,move,10.0,0.0,run"]]
    real = cm.ex.order_lines
    outs = []
    for k in range(2):
        cm.ex.order_lines = (lambda st, o, k=k: list(fake[k]))
        s = mkst([un("A1.1", "Rom_General", 0, -80, kind="cav"), un("A1.2", "Rom_Hastati", 0, 0),
                  un("A1.3", "Rom_Hastati", 40, 0), un("E1.2", "Gal_Axemen", 0, 300)], 30 + k)
        outs.append(cm.tick(s))
    cm.ex.order_lines = real
    check("commander: the withdraw line goes out (%s)" % outs[0], "o=A1.2,withdraw" in outs[0], outs[0])
    check("... afterwards no line for A1.2 (an attack would end the flight) (%s)" % outs[1],
          not any(l.startswith("o=A1.2,") for l in outs[1]) and any(l.startswith("o=A1.3,") for l in outs[1]), outs[1])
    check("log: no further order for it (absolute flight)", any("absolute flight" in s for s in LC), LC[-3:])
finally:
    shutil.rmtree(gdir, ignore_errors=True)

# ---------------------------------------------------------------- 2. executor: go round, no spear front
T.VERDICT_ON, _GU.GIVEUP_ON = _PIN
print("--- 2. executor: cavalry and the general go round units in the way and never into the front of spears")


def ex_attack(attacker, target, others, tick=10):
    ex = X.Executor()
    s = mkst([attacker, target] + others, tick)
    ex.set_plan({"groups": [{"name": "A", "units": [attacker["id"]], "task": "attack", "target": target["id"],
                             "run": True}]}, s)
    return ex, ex.step(s)[attacker["id"]], ex.status.get(attacker["id"], "")


cav = un("A1.5", "AOR_9_Campanian_Cav", 0, -200, 80, kind="cav")
tgt = un("E1.3", "AOR_10_Greek_Colonist_Levies", 0, 100, 100)
pike = un("E1.2", "Gre_Bronze_Shield_Pike", 0, 0, 120, width=40.0, bearing=180.0)
_ex, o, sts = ex_attack(cav, tgt, [pike])
check("javelin cavalry to E1.3 behind the pike block E1.2: a detour point beside E1.2, not the attack (%s, %s)" % (o, sts),
      o[0] == "move" and abs(o[1]) >= 20.0 + 40.0 and "goes round E1.2" in sts, (o, sts))
_ex, o2, _s = ex_attack(cav, tgt, [dict(pike, x=150.0)])
check("... with the way free: the attack (%s)" % (o2,), o2[0] == "attack" and o2[1] == "E1.3", o2)
gen = un("A1.1", "Rom_General", 0, -200, 60, kind="cav")
_ex, o3, s3 = ex_attack(gen, dict(pike, bearing=180.0), [])
check("the general on a pike unit that faces him: first to its side, not into the points (%s, %s)" % (o3, s3),
      o3[0] == "move" and abs(o3[1]) > 30.0 and "spears face us" in s3, (o3, s3))
_ex, o4, _s = ex_attack(gen, dict(pike, bearing=0.0), [])
check("... a pike unit that turns its back: straight in (%s)" % (o4,), o4[0] == "attack", o4)
X.PATH_CHECK, _sp1 = False, X.SPG.SP1_ON
X.SPG.SP1_ON = False   # SP1 also keeps riders off spear blocks: the old fault shows only with both off
_ex, o5, _s = ex_attack(cav, tgt, [pike])
check("old rule (PATH_CHECK off) shows the G13w7 fault: straight through the pikes (%s)" % (o5,), o5[0] == "attack", o5)
X.PATH_CHECK, X.SPG.SP1_ON = True, _sp1
inf = un("A1.3", "Rom_Hastati", 0, -200)
_ex, o6, _s = ex_attack(inf, tgt, [pike])
check("foot keeps its plain attack (the line fights where it stands) (%s)" % (o6,), o6[0] == "attack", o6)
# the general strikes no routing pikes
tg = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1"})
tg.assign = {"A1.2": ("E1.4", 0)}
for k in range(5):
    us = [un("A1.1", "Rom_General", 0, -60, 100, kind="cav"), un("A1.2", "Rom_Hastati", -200, 0), un("A1.3", "Rom_Hastati", 200, 0),
          un("E1.4", "Gal_Axemen", -200, 18, bearing=180.0),
          un("E1.2", "Gre_Bronze_Shield_Pike", 0, 40, 40, routing=True)]
    tg.step(mkst(us, 1300 + k), {})
check("routing pikes E1.2 near the general: no strike (%s)" % tg.notes.get("A1.1"),
      "strike" not in (tg.notes.get("A1.1") or ""), tg.notes.get("A1.1"))

if not os.path.isdir(KARTEN):
    print("SKIP  parts 3-4 (no twai_karten in %s)" % KARTEN)
    print("\nRESULT z13z8: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
    sys.exit(1 if FAILS else 0)

import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
gate = {g["name"]: g for g in city.gates}
WG = gate["West gate"]

# ---------------------------------------------------------------- 3. siege defence
print("--- 3. siege defence: held docks, no feeding the wall unit by unit, ships try other beach points")
td = T.Tactician(DB, log=None)
td.city = city
dock = SG.walk_point(city, -150.0, 50.0)
td.carriers = {}
td.dock_mem = {"E1.13": {"eid": "E1.13", "kind": "ladder", "dock": dock, "eta": 600.0, "t": 100}}
td.update_docks(mkst([un("E1.13", "Rom_Rorarii", -350, 50)], 130))
check("a dropped ladder carrier 200 m from its dock: no held dock (G13w7: 'deck in about 0 s') (%s)" % td.dock_threats,
      td.dock_threats == [], td.dock_threats)
td.update_docks(mkst([un("E1.13", "Rom_Rorarii", dock[0] - 20, dock[1])], 130))
check("... near its dock: held, ETA runs down from the last guess (%s)" % [round(t["eta"]) for t in td.dock_threats],
      len(td.dock_threats) == 1 and abs(td.dock_threats[0]["eta"] - 570.0) < 1.0, td.dock_threats)
td.update_docks(mkst([], 140))
check("... unseen: held as well (%s)" % [round(t["eta"]) for t in td.dock_threats], len(td.dock_threats) == 1, td.dock_threats)
LW = []
tw = T.Tactician(DB, log=LW.append)
tw.city = city
pool = [un("A1.%d" % i, "Rom_Hastati", 0, 0) for i in (4, 5, 6)]
s3 = mkst(pool, 300)
check("wall feed: free with three fighters below", tw.wall_feed_ok(pool, (-150.0, 50.0), s3))
check("... never the last fighter below (SIEGE_KEEP_BELOW %d)" % T.SIEGE_KEEP_BELOW, not tw.wall_feed_ok(pool[:1], (-150.0, 50.0), s3))
tw.wall_lost = [((-148.0, 52.0), 200), ((-140.0, 60.0), 250)]
check("... not where two own units broke on the wall already", not tw.wall_feed_ok(pool, (-150.0, 50.0), s3), LW[-1:])
check("... elsewhere still free", tw.wall_feed_ok(pool, (60.0, 200.0), s3))
check("log: the reserve holds below", any("reserve holds below" in s for s in LW), LW)
# ships
LS = []
tsh = T.Tactician(DB, log=LS.append)
tsh.city = city
tsh.battle = {"kind": "siege", "ai": "defender"}
ship = un("A1.15", "Gre_Trireme", 135, 654, 60, kind="ship")
lines = []
for k in range(0, 3 * T.SIEGE_LAND_RETRY_S + 5):
    tsh.extra_lines = []
    tsh.notes = {}
    tsh.ship_landing(mkst([ship], 100 + k))
    lines += [(100 + k, l) for l in tsh.extra_lines]
pts = [tuple(round(float(v)) for v in l.split(",")[2:4]) for _k, l in lines]
check("a ship that does not move gets 3 moves to different beach points (%s)" % pts, len(pts) == 3 and len(set(pts)) == 3, pts)
check("log: did not move ... tries", any("did not move towards" in s for s in LS), LS[-2:])

# ---------------------------------------------------------------- 4. siege attack
print("--- 4. siege attack: lock, the gate first, the city cleared before the square, the ram manned again")
SPEAR = "Rom_Hastati"
ATT = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
arm = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav"), un("A1.6", SPEAR, -359, 128, 144, 9.0)]
arm += [un("A1.%d" % i, SPEAR, -410 - 3 * (i - 7), 278 - 30 * (i - 7), 144, 30.0) for i in range(7, 14)]
foe = [un("E1.1", "Rom_General", 136, 37, 60, kind="cav"), un("E1.2", SPEAR, 140, 60, 150, 30.0)]


def att_tac(logs, gate_h=1.0, veh=None):
    t = T.Tactician(DB, log=logs.append)
    t.battle, t.city, t.city_ok, t.place_fn = ATT, city, True, city.place_of
    t.step(mkst(arm + foe, 1, vehicles=veh or {}, buildings={65: {"health": gate_h, "owner": 1.0}}))
    return t, t.siege_attack


def sto(units, tick, gate_h=1.0, veh=None):
    return mkst(units, tick, vehicles=veh or {}, buildings={65: {"health": gate_h, "owner": 1.0}})


inner = SG.SiegeAttack.inner_target(att_tac([])[1], WG)
out_dir = SG.outward(city, WG["pos"]) if hasattr(SG, "outward") else (-1.0, 0.0)
outside_e = un("E1.7", SPEAR, WG["pos"][0] + out_dir[0] * 60, WG["pos"][1] + out_dir[1] * 60, 120, 30.0)
# 4a lock: a unit inside does not answer an enemy that came out of the city
L4 = []
t4, s4 = att_tac(L4)
s4.phase, s4.phase_t = "breach", 200
ins = un("A1.9", SPEAR, inner[0], inner[1], 144, 25.0)
gs = s4.step(sto([arm[0], ins, outside_e] + foe, 201), [outside_e] + foe, set())
g9 = grp_of(gs, "A1.9")
check("4a a unit inside (the wall assault) gets no sally order against E1.7 outside (%s)" % (g9 and g9["name"]),
      not (g9 and g9["name"].startswith("Sally")), g9)
SG.ATT_LOCK_ON = False
t4o, s4o = att_tac([])
s4o.phase, s4o.phase_t = "breach", 200
g9o = grp_of(s4o.step(sto([arm[0], ins, outside_e] + foe, 201), [outside_e] + foe, set()), "A1.9")
check("... old rule (ATT_LOCK_ON off) shows the G13w7 fault: Sally (%s)" % (g9o and g9o["name"]),
      g9o and g9o["name"].startswith("Sally"), g9o)
SG.ATT_LOCK_ON = True
# 4b the gate first: inside, an enemy far from the way is not chased; one at the gate is
far_e = un("E1.4", SPEAR, 136, 60, 150, 30.0)
gs = s4.step(sto([arm[0], ins, far_e] + foe, 210), [far_e] + foe, set())
gb = grp_of(gs, "A1.9")
check("4b no gate open: A1.9 inside does not chase E1.4 near the square, it goes for the gate (%s)" % str(gb and (gb["name"], gb["task"])),
      gb and not gb["name"].startswith("Clear"), gb)
gate_e = un("E1.5", SPEAR, WG["pos"][0] + (inner[0] - WG["pos"][0]) * 1.6, WG["pos"][1] + (inner[1] - WG["pos"][1]) * 1.6, 150, 30.0)
gs = s4.step(sto([arm[0], ins, gate_e] + foe, 211), [gate_e] + foe, set())
gb2 = grp_of(gs, "A1.9")
check("... an enemy at the gate is cleared first (%s)" % str(gb2 and (gb2["name"], gb2.get("target"))),
      gb2 and gb2["name"].startswith("Clear") and gb2.get("target") == "E1.5", gb2)
# a unit on the wall goes down at the door nearest to the gate
L4b = []
t4b, s4b = att_tac(L4b)
s4b.phase, s4b.phase_t = "breach", 200
wdock = SG.walk_point(city, -160.0, 46.0)
s4b.docked = {21: {"pos": (-144.0, 68.0), "to": wdock, "since": 190, "by": "A1.5", "sent": 0}}
up_unit = un("A1.9", SPEAR, wdock[0], wdock[1], 144, 25.0, WALL)
ow = SG.outward(city, wdock)
low = [un("A1.%d" % i, SPEAR, wdock[0] + ow[0] * (45 + 15 * j), wdock[1] + ow[1] * (45 + 15 * j) + 10 * j, 144, 30.0)
       for j, i in enumerate((7, 8))]
for tk in range(200, 206):
    s4b.step(sto([arm[0]] + low + [up_unit, far_e] + foe, tk), [far_e] + foe, set())
p9 = s4b.pincer.get("A1.9")
check("... on the wall: down at a wall door near the gate, no pincer (%s)" % str(p9 and (p9.get("kind"), p9.get("door"))),
      p9 and p9.get("kind") == "down" and math.hypot(p9["ground"][0] - inner[0], p9["ground"][1] - inner[1]) < 120.0, p9)
check("log: the gate first", any("the gate first" in s for s in L4b), [s for s in L4b if "A1.9" in s][-2:])
# 4c the gate is open: every enemy in the city before the square
L4c = []
t4c, s4c = att_tac(L4c, gate_h=0.0)
s4c.phase, s4c.phase_t = "city", 300
route = [tuple(WG["outside"] or WG["pos"])] + [tuple(q) for q in t4c.gate_route(WG)]
rp = route[len(route) // 2]
e_way = un("E1.4", SPEAR, rp[0], rp[1], 150, 30.0)


def off_way(q):
    return min(SG.seg_dist(q, route[k], route[k + 1]) for k in range(len(route) - 1))
grid = [(x, z) for x in range(-150, 300, 15) for z in range(-200, 250, 15)
        if city.is_inside(x, z) is True and off_way((x, z)) > 90.0 and math.hypot(x - city.plaza[0], z - city.plaza[1]) > 80.0]
qo = grid[0]
e_off = un("E1.6", SPEAR, qo[0], qo[1], 150, 30.0)
cands = [e_way, e_off]
gs = s4c.step(sto(arm + cands, 301, gate_h=0.0), cands, set())
att_on = {}
for g in gs:
    if g["name"].startswith("City"):
        att_on.setdefault(s4c.city_tg[g["units"][0]], []).append(g["units"][0])   # GQ1c fix g: the order may be a street walk
check("4c enemies inside on and off the way get attackers before the square (%s)" % att_on,
      "E1.4" in att_on and "E1.6" in att_on and all(len(v) <= SG.ATT_CITY_PER_FOE for v in att_on.values()),
      (att_on, rp, qo))
sq = [g for g in gs if g["name"].startswith("In ")]
check("... only the free units go to the square (%d)" % len(sq),
      all(g["units"][0] not in sum(att_on.values(), []) for g in sq), sq[:2])
check("log: every enemy in the city first", any("every enemy in the city" in s for s in L4c), L4c[-2:])
# 4d the ram left at its gate gets a new crew
L4d = []
rampos = (WG["outside"][0], WG["outside"][1]) if WG.get("outside") else WG["pos"]
VEH = {4: {"x": rampos[0], "z": rampos[1]}}
t4d, s4d = att_tac(L4d, gate_h=0.23, veh=VEH)
s4d.kinds = dict(s4d.kinds, **{"A1.6": "ram"})
s4d.veh_kind, s4d.veh_crew = {4: "ram"}, {}
s4d.phase, s4d.phase_t = "breach", 400
crew_gone = [u for u in arm if u["id"] != "A1.6"] + [un("A1.6", SPEAR, rampos[0] + 120, rampos[1] + 60, 80, 30.0)]
got = None
for tk in range(400, 420):
    gs = s4d.step(sto(crew_gone + foe, tk, gate_h=0.23, veh=VEH), foe, set())
    got = got or next((g for g in gs if g["name"].startswith("Crew") and g.get("vehicle") == 4), None)
check("4d the ram at the West gate without crew (gate 0.23): a new crew occupies it (%s)" % (got and got["units"]),
      got is not None and got["units"][0] != "A1.6", [s for s in L4d if "vehicle 4" in s][-2:])
SG.ATT_RAM_RECREW = False
t4e, s4e = att_tac([], gate_h=0.23, veh=VEH)
s4e.kinds = dict(s4e.kinds, **{"A1.6": "ram"})
s4e.veh_kind, s4e.veh_crew = {4: "ram"}, {}
s4e.phase, s4e.phase_t = "breach", 400
got0 = None
for tk in range(400, 420):
    gs = s4e.step(sto(crew_gone + foe, tk, gate_h=0.23, veh=VEH), foe, set())
    got0 = got0 or next((g for g in gs if g["name"].startswith("Crew") and g.get("vehicle") == 4), None)
check("... old rule (ATT_RAM_RECREW off) shows the G13w7 fault: nobody mans it", got0 is None, got0)
SG.ATT_RAM_RECREW = True
# 4e a follower that does not get on tries occupy_zone; no engage reflex
L4f = []
t4f, s4f = att_tac(L4f)
s4f.phase, s4f.phase_t = "assault", 500
s4f.docked = {21: {"pos": (-144.0, 68.0), "to": wdock, "since": 490, "by": "A1.5", "sent": 1}}
s4f.follow = {"A1.10": {"k": 21, "to": wdock, "since": 500}}
stuckf = un("A1.10", SPEAR, wdock[0] - 80.0, wdock[1] + 20.0, 144, 25.0, ammo=144.0)
first = last = None
for tk in range(500, 500 + SG.ATT_FOLLOW_ZONE_S + 4):
    gs = s4f.step(sto([u for u in arm if u["id"] != "A1.10"] + [stuckf] + foe, tk), foe, set())
    g = grp_of(gs, "A1.10")
    first = first or g
    last = g
check("4e follower: a point move without the engage reflex first (%s)" % str(first and (first["task"], first.get("engage_within_m"))),
      first and first["task"] == "move" and not first.get("engage_within_m"), first)
check("... no progress for %d s: occupy_zone at the walkway point (%s)" % (SG.ATT_FOLLOW_ZONE_S, last and last["task"]),
      last and last["task"] == "zone", last)

print("\nRESULT z13z8: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
