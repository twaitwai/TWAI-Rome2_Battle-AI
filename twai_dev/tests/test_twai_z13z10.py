"""Z13z10 (G13w8, session sitzungen\\20261109_154950): tests for the fixes of this package.
1. Field, hopeless: a withdrawn unit that does not move (G13w8: general and elephants stood 2 min after an accepted withdraw)
   runs an escape leg away from the enemies and gets withdraw again; the commander lets exactly these lines through.
2. Field: the general in melee runs 30 m away from the attacker towards his own troops (owner rule); the second line, the
   general and a relieved unit stand behind the real fighting front, not behind the anchor.
3. Siege defence: ship landing moves carry angle and width (goto_location_angle_width, as sc_siege_of_carthage); wall
   missiles going down keep one spot and get no other order until below, then no attack on targets outside; the general
   never attacks in the city and stands behind the real fight, away from the enemies.
4. Siege attack: a gate whose owner changed to the attacker stays taken; a ram crew in front of the gate is no "waiting"
   unit; only one unit takes the gate while it is not attacked; the second attacker of an enemy in the city goes round
   by another street.
Parts 3-4 need the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13z10.py"""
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
T.WD_ONCE = False           # WD1 default off here (this file checks the old watch; test_twai_wd1.py checks withdraw once)
T.WD_FORCE_ON = False       # WF1 default off here (test_twai_1111b.py checks the enforced withdraw)
T.WD_EDGE = False           # Z13z11 default off here (the 70 m legs of Z13z10 are checked; test_twai_z13z11.py checks the edge legs)
T.SIEGE_BEHIND_BLOCK = False  # Z13z11f default off here (test_twai_z13z11f.py checks the blockade spots)
__import__("twai_giveup").GIVEUP_ON = False   # GU1 off here (old hopeless scenes with low losses; test_twai_gu1.py checks the profiles)
T.VERDICT_ON = False                          # H6 off here: old hopeless scenes (the battle state decides in the game)
__import__("twai_genplus").GN1_ON = False     # GN1 off here: the general would attack the enemy general E1.1
__import__("twai_genfight").GE2_ON = False    # GE2 off here (owner 18.11.: he fights a faster rider now; old run-away scene)
__import__("twai_genescape").GE1_ON = False   # GE1 off here: its escape point replaces the old 30 m run (test_twai_ge1)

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


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def field_tac(roles, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    return t


# ---------------------------------------------------------------- 1. withdraw watch
print("--- 1. hopeless: a withdrawn unit that stands still runs clear and gets withdraw again")
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.8": "hammer_left"}


def g13w8_field(gen_pos=(40.0, 239.0), ele_pos=(19.0, 213.0)):
    # G13w8 15:57: own line broken, the general and the elephants stand, the enemy comes from the south
    us = [un("A1.1", "Rom_General", gen_pos[0], gen_pos[1], 35, kind="cav"),
          un("A1.8", "Rom_Hastati", ele_pos[0], ele_pos[1], 13)]
    us += [un("E1.%d" % i, "Gal_Axemen", -80 + 30 * i, 120, 160, bearing=0.0) for i in range(2, 9)]
    us += [un("E1.10", "Gal_Medium_Cav", 120, 160, 100, kind="cav")]
    return us


LW = []
tw = field_tac(ROLES, LW)
tw.start_center = (10.0, 330.0)
tasks = []
for k in range(0, 30):
    tw.step(mkst(g13w8_field(), 1000 + k), {})
    g = grp_of(tw.last_groups, "A1.1")
    tasks.append((g and g["task"], g and g.get("to")))
check("the general withdraws first (%s)" % tasks[0][0], tasks[0][0] == "withdraw", tasks[:2])
esc = [t for t in tasks if t[0] == "move"]
check("... standing still for %d s: an escape leg (move) (%s)" % (T.WD_STUCK_S, [t[0] for t in tasks]), bool(esc), tasks)
if esc:
    p = esc[0][1]
    near_foe = min(d2(p, (-80 + 30 * i, 120)) for i in range(2, 9))
    check("... the leg leads away from the enemies (%.0f m from the nearest, it stood %.0f m away)" % (
        near_foe, min(d2((40, 239), (-80 + 30 * i, 120)) for i in range(2, 9))),
          near_foe > min(d2((40, 239), (-80 + 30 * i, 120)) for i in range(2, 9)), p)
    check("... about WD_LEG_M long (%.0f m)" % d2(p, (40, 239)), abs(d2(p, (40, 239)) - T.WD_LEG_M) < 5.0, p)
i_esc = next(i for i, t in enumerate(tasks) if t[0] == "move") if esc else 0
check("... after the leg (WD_LEG_S) withdraw again (%s)" % [t[0] for t in tasks[i_esc:]],
      "withdraw" in [t[0] for t in tasks[i_esc + 1:]], tasks)
check("log: escape leg, then withdraw again", any("then withdraw again" in s for s in LW), LW[-3:])
g8 = grp_of(tw.last_groups, "A1.8")
check("the elephants are withdrawn and watched as well (%s)" % (g8 and g8["task"]), g8 and g8["task"] in ("withdraw", "move"), g8)
# a unit that moves keeps its withdraw (no leg)
tm = field_tac(ROLES)
tm.start_center = (10.0, 330.0)
tk = []
for k in range(0, 20):
    tm.step(mkst(g13w8_field(gen_pos=(40.0, 239.0 + 4.0 * k)), 1000 + k), {})
    g = grp_of(tm.last_groups, "A1.1")
    tk.append(g and g["task"])
check("a withdrawn unit that walks off gets no leg, only withdraw (%s)" % sorted(set(tk)), set(tk) == {"withdraw"}, tk)
T.WD_WATCH = False
to = field_tac(ROLES)
to.step(mkst(g13w8_field(), 1000), {})
tko = []
for k in range(1, 20):
    to.step(mkst(g13w8_field(), 1000 + k), {})
    g = grp_of(to.last_groups, "A1.1")
    tko.append(g and g["task"])
check("old rule (WD_WATCH off) shows the G13w8 fault: only withdraw, the general stays where he is (%s)" % sorted(set(tko)),
      set(tko) == {"withdraw"}, tko)
T.WD_WATCH = True

# 1b the commander lets the escape leg and the next withdraw through, but no ability
import twai_general2 as G2  # noqa: E402
gdir = tempfile.mkdtemp(prefix="twai_z13z10_")
try:
    LC = []
    cm = G2.Commander(G2.NoBackend(), DB, gdir, LC.append, G2.NullDiag())
    cm.started = True
    fake = [["o=A1.2,withdraw"], ["o=A1.2,move,0.0,80.0,run", "o=A1.2,ability,dylans_test_2"], ["o=A1.2,attack,E1.2"]]
    passes = [set(), {"A1.2"}, set()]
    real = cm.ex.order_lines
    outs = []
    for k in range(3):
        cm.ex.order_lines = (lambda st, o, k=k: list(fake[k]))
        cm.tac.step = (lambda st, status, k=k: (cm.tac.wd_pass.update(passes[k]) or (None, [])))
        s = mkst([un("A1.2", "Rom_Hastati", 0, 0), un("E1.2", "Gal_Axemen", 0, 300)], 30 + k)
        outs.append(cm.tick(s))
    cm.ex.order_lines = real
    check("commander: the withdraw goes out (%s)" % outs[0], "o=A1.2,withdraw" in outs[0], outs[0])
    check("... the escape leg of the watch goes through, the ability stays dropped (%s)" % outs[1],
          "o=A1.2,move,0.0,80.0,run" in outs[1] and not any(",ability," in l for l in outs[1]), outs[1])
    check("... without the watch's pass: nothing for the unit (absolute flight) (%s)" % outs[2],
          not any(l.startswith("o=A1.2,") for l in outs[2]), outs[2])
finally:
    shutil.rmtree(gdir, ignore_errors=True)

# ---------------------------------------------------------------- 2. general escape, front follow
print("--- 2. field: the general runs clear in melee; line 2, general and retreat behind the real front")
LG = []
tg = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"}, LG)
own2 = [un("A1.1", "Rom_General", 0, -60, 60, kind="cav"), un("A1.2", "Rom_Hastati", -20, 0),
        un("A1.3", "Rom_Hastati", 20, 0), un("A1.4", "Rom_Triarii", 0, -80)]
foe2 = [un("E1.1", "Rom_General", 8, -70, 60, kind="cav"), un("E1.2", "Gal_Axemen", -20, 15, bearing=180.0),
        un("E1.3", "Gal_Axemen", 20, 15, bearing=180.0)]
tg.step(mkst(own2 + foe2, 300), {})
gg = grp_of(tg.last_groups, "A1.1")
check("the general with E1.1 on him (13 m): a run away (%s)" % (gg and gg["name"]), gg and gg["name"] == "General escapes", gg)
if gg and gg.get("to"):
    check("... about 30 m (%.0f m) and farther from E1.1 (%.0f m)" % (d2(gg["to"], (0, -60)), d2(gg["to"], (8, -70))),
          25.0 <= d2(gg["to"], (0, -60)) <= 36.0 and d2(gg["to"], (8, -70)) > 25.0, gg["to"])
check("log: runs away towards his own troops", any("towards his own troops" in s for s in LG), LG[-2:])
# front follow: the line fought at z = 200 while the anchor stayed at 0
# PHX1 (owner 21.11.) puts the triarii (DeI role pike_inf, "spear phalanx") into the block in line 1, so this old
# line 2 front follow scene runs with PHX1 off (owner 22.11.: they count as hoplites and join the block; this scene keeps testing the old rule)
import twai_pikewall as _PKW  # noqa: E402
_phx, _PKW.PHX1_ON = _PKW.PHX1_ON, False
tf = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"})
own3 = [un("A1.1", "Rom_General", 0, -110, 60, kind="cav"), un("A1.2", "Rom_Hastati", -20, 200),
        un("A1.3", "Rom_Hastati", 20, 200), un("A1.4", "Rom_Triarii", 0, -80)]
foe3 = [un("E1.2", "Gal_Axemen", -20, 215, bearing=180.0), un("E1.3", "Gal_Axemen", 20, 215, bearing=180.0)]
tf.step(mkst(own3 + foe3, 300), {})
check("front reference = the own units in contact (%s)" % (tf.front_ref,), tf.front_ref and abs(tf.front_ref[1] - 200) < 1, tf.front_ref)
g4 = grp_of(tf.last_groups, "A1.4")
z4 = g4 and (g4.get("to") or [0, 0])[1]
check("line 2 stands %d m behind the real front (z %.0f, not %.0f behind the anchor)" % (T.LINE2_ENGAGE_BACK, z4 or -1, -T.LINE2_BACK),
      g4 and abs(z4 - (200 - T.LINE2_ENGAGE_BACK)) < 12, g4)
g1 = grp_of(tf.last_groups, "A1.1")
z1 = g1 and (g1.get("to") or [0, 0])[1]
check("the general stands about %d m behind the real front (z %.0f)" % (T.GENERAL_ENGAGE_BACK, z1 or -1),
      g1 and 200 - 90 <= z1 <= 200 - 30, g1)
tf.retreating["A1.3"] = 300
rp = tf.retreat_point(own3[2])
check("a relieved unit pulls back %d m behind the front, not behind the anchor (%s)" % (T.RETREAT_FRONT_BACK_M, rp),
      abs(rp[1] - (200 - T.RETREAT_FRONT_BACK_M)) < 1.0, rp)
T.FRONT_FOLLOW = False
tfo = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"})
tfo.step(mkst(own3 + foe3, 300), {})
g4o = grp_of(tfo.last_groups, "A1.4")
check("old rule (FRONT_FOLLOW off) shows the G13w8 fault: line 2 behind the anchor, 250 m from the fight (z %.0f)" % (
    (g4o.get("to") or [0, 0])[1] if g4o else -1), g4o and (g4o.get("to") or [0, 999])[1] < 0, g4o)
T.FRONT_FOLLOW = True
_PKW.PHX1_ON = _phx

if not os.path.isdir(KARTEN):
    print("SKIP  parts 3-4 (no twai_karten in %s)" % KARTEN)
    print("\nRESULT z13z10: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
    sys.exit(1 if FAILS else 0)

import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
gate = {g["name"]: g for g in city.gates}
WG = gate["West gate"]

# ---------------------------------------------------------------- 3. siege defence
print("--- 3. siege defence: ships with angle and width, wall missiles down without new orders, the general safe")
LS = []
tsh = T.Tactician(DB, log=LS.append)
tsh.city = city
tsh.battle = {"kind": "siege", "ai": "defender"}
ship = un("A1.15", "Gre_Trireme", 135, 654, 60, width=6.0, kind="ship")
tsh.extra_lines = []
tsh.notes = {}
tsh.ship_landing(mkst([ship], 100))
ln = tsh.extra_lines[:1]
f = ln[0].split(",") if ln else []
check("ship landing line has angle and width (bridge: goto_location_angle_width) (%s)" % ln,
      len(f) == 7 and f[1] == "move" and f[4] == "run" and float(f[6]) >= T.SIEGE_SHIP_WIDTH_M, ln)
check("log: lands with angle and width (Carthage)", any("goto_location_angle_width" in s for s in LS), LS[-2:])
T.SIEGE_SHIP_ANGLE = False
tsh2 = T.Tactician(DB)
tsh2.city = city
tsh2.battle = {"kind": "siege", "ai": "defender"}
tsh2.extra_lines, tsh2.notes = [], {}
tsh2.ship_landing(mkst([ship], 100))
check("old rule (SIEGE_SHIP_ANGLE off): point only (G13w8: no ship moved) (%s)" % tsh2.extra_lines[:1],
      tsh2.extra_lines and len(tsh2.extra_lines[0].split(",")) == 5, tsh2.extra_lines)
T.SIEGE_SHIP_ANGLE = True


def dtac(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    t.city, t.city_ok, t.place_fn = city, True, city.place_of
    return t


wp = SG.walk_point(city, -119.0, 90.0)
ground = [un("A1.1", "GAR_Gre_Garrisoned_Hoplites", 118, 39), un("A1.4", "GAR_Gre_Armed_Citizens", 44, 33),
          un("A1.8", "GAR_Gre_Armed_Citizens", 26, 11)]
arch = un("A1.12", "GAR_Gre_Local_Archers", wp[0], wp[1], 132, 11.0, WALL, "ranged", 2000, 155)
tower = un("E1.20", "MERC_Etr_Mercenary_Band", -200, 60, 120, 9.0)
far = [un("E1.5", "Rom_Hastati", -420, 160), un("E1.6", "Rom_Hastati", -440, 140)]


def down_lock_scene(lock=True):
    T.SIEGE_DOWN_LOCK = lock
    LD = []
    t = dtac(LD)
    t.siege_roles["A1.12"] = ("inner_missile", None)
    t.siege_down["A1.12"] = ("test", 49)
    inside = SG.walk_point(city, -110.0, 76.0)
    nrm = SG.wall_normal_out(city, inside) or (-1.0, 0.0)
    below = (inside[0] - 30.0 * nrm[0], inside[1] - 30.0 * nrm[1])
    seq = [(wp, WALL), (wp, WALL), ((wp[0] + 3, wp[1] + 3), WALL), (below, GROUND), (below, GROUND), (below, GROUND),
           (below, GROUND), (below, GROUND)]
    res = []
    for k, (p, alt) in enumerate(seq):
        a = dict(arch, x=p[0], z=p[1], alt=alt)
        tw2 = dict(tower, x=-240.0 + 4 * k)      # the tower moves: the down spot of the old code moved with it
        t.step(mkst(ground + [a, tw2] + far, 60 + k), {})
        g = grp_of(t.last_groups, "A1.12")
        res.append((g and g["task"], tuple(g.get("to") or ()) if g else None, g and g.get("target")))
    T.SIEGE_DOWN_LOCK = True
    return t, LD, res


t3, L3, r3 = down_lock_scene()
ups = [r for r in r3[:3]]
check("going down: only move orders while up (%s)" % [r[0] for r in ups], all(r[0] == "move" for r in ups), ups)
check("... to one fixed spot (%s)" % sorted(set(r[1] for r in ups)), len(set(r[1] for r in ups)) == 1, ups)
check("log: no other order until they are there", any("no other order until they are there" in s for s in L3), L3[-3:])
check("once down: no attack on the tower outside (it made them climb again) (%s)" % [r[2] for r in r3[3:]],
      not any(r[0] == "attack" and r[2] == "E1.20" for r in r3[3:]), r3[3:])
check("log: down, shoot only inside or on the wall", any("no climbing back up" in s for s in L3), L3[-3:])
t3o, L3o, r3o = down_lock_scene(lock=False)
check("old rule (SIEGE_DOWN_LOCK off) shows the G13w8 fault: below, an attack on the tower outside (%s)" % [r[2] for r in r3o],
      any(r[0] == "attack" and r[2] == "E1.20" for r in r3o), r3o)
# the general on foot in the city
LGS = []
tgs = dtac(LGS)
gen = un("A1.1", "GAR_Gre_Garrisoned_Hoplites", -90, 78, 150)
mates = [un("A1.4", "GAR_Gre_Armed_Citizens", -100, 95), un("A1.8", "GAR_Gre_Armed_Citizens", -85, 100)]
inv = [un("E1.13", "Rom_Hastati", -100, 110), un("E1.17", "Rom_Hastati", -80, 115), un("E1.19", "Rom_Principes", -60, 90)]
res_g = []
for k in range(6):
    tgs.step(mkst([gen] + mates + inv + far, 700 + k), {})
    g = grp_of(tgs.last_groups, "A1.1")
    res_g.append(g)
check("the general (on foot) gets no attack in the city (%s)" % [g and g["task"] for g in res_g],
      not any(g and g["task"] == "attack" for g in res_g), res_g)
last = res_g[-1]
if last and last.get("to"):
    dmin = min(d2(last["to"], (e["x"], e["z"])) for e in inv)
    check("... he stands at least %d m from every enemy inside (%.0f m) or runs clear (%s)" % (T.SIEGE_GEN_CLEAR_M, dmin, last["name"]),
          dmin >= T.SIEGE_GEN_CLEAR_M - 1 or last["name"] == "General escapes", last)
T.SIEGE_GENERAL_SAFE = False
tgo = dtac()
res_o = []
for k in range(6):
    tgo.step(mkst([gen] + mates + inv + far, 700 + k), {})
    res_o.append(grp_of(tgo.last_groups, "A1.1"))
check("old rule (SIEGE_GENERAL_SAFE off) shows the G13w8 fault: the general attacks in the city (%s)" % [
    g and g["task"] for g in res_o], any(g and g["task"] == "attack" for g in res_o), res_o)
T.SIEGE_GENERAL_SAFE = True

# ---------------------------------------------------------------- 4. siege attack
print("--- 4. siege attack: gate by the owner, ram crew not waiting, one gate taker, round by another street")
SPEAR = "Rom_Hastati"
ATT = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
arm = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav"), un("A1.6", SPEAR, -359, 128, 144, 9.0)]
arm += [un("A1.%d" % i, SPEAR, -410 - 3 * (i - 7), 278 - 30 * (i - 7), 144, 30.0) for i in range(7, 14)]
foe = [un("E1.1", "Rom_General", 136, 37, 60, kind="cav"), un("E1.2", SPEAR, 140, 60, 150, 30.0)]


def att_tac(logs, owner=1.0):
    t = T.Tactician(DB, log=logs.append)
    t.battle, t.city, t.city_ok, t.place_fn = ATT, city, True, city.place_of
    t.step(mkst(arm + foe, 1, buildings={65: {"health": 1.0, "owner": owner}}))
    return t, t.siege_attack


inner = SG.SiegeAttack.inner_target(att_tac([])[1], WG)
# 4a gate taken by its owner, and kept
L4 = []
t4, s4 = att_tac(L4)
s4.gate_update(mkst(arm + foe, 10, buildings={65: {"health": 1.0, "owner": 1.0}}), foe)
check("gate owner at the start remembered (%s)" % s4.gate_state.get("West gate", {}).get("owner0"),
      s4.gate_state.get("West gate", {}).get("owner0") == 1.0, s4.gate_state.get("West gate"))
s4.gate_update(mkst(arm + foe, 11, buildings={65: {"health": 1.0, "owner": 0.0}}), foe)
check("owner 1 -> 0: West gate counts taken (%s)" % s4.gate_state["West gate"]["taken"], s4.gate_state["West gate"]["taken"], L4[-2:])
# a ram crew stands in front of the gate for 40 s: no "not open after all" while the owner is the attacker
outp = WG.get("outside") or WG["pos"]
crew = un("A1.7", SPEAR, WG["pos"][0] + (outp[0] - WG["pos"][0]) * 0.5, WG["pos"][1] + (outp[1] - WG["pos"][1]) * 0.5, 144, 9.0)
for k in range(12, 60):
    s4.gate_update(mkst([crew] + foe, k, vehicles={4: {"x": crew["x"] + 3, "z": crew["z"]}},
                        buildings={65: {"health": 1.0, "owner": 0.0}}), foe)
check("... a ram crew in front of it for 48 s does not make it 'not open' (%s)" % s4.gate_state["West gate"]["taken"],
      s4.gate_state["West gate"]["taken"] and not any("is not open (any more)" in s for s in L4), [s for s in L4 if "not open" in s])
SG.ATT_GATE_OWNER = False
L4o = []
t4o, s4o = att_tac(L4o)
s4o.gate_state["West gate"] = {"hold": None, "taken": True, "away": None, "front": None, "retry": -9999, "since": 10}
for k in range(12, 60):
    s4o.gate_update(mkst([crew] + foe, k, vehicles={4: {"x": crew["x"] + 3, "z": crew["z"]}},
                         buildings={65: {"health": 1.0, "owner": 0.0}}), foe)
check("old rule (ATT_GATE_OWNER off) shows the G13w8 fault: the ram crew makes it 'not open' again",
      any("is not open (any more)" in s for s in L4o), L4o[-2:])
SG.ATT_GATE_OWNER = True
# 4b one gate taker
L4b = []
t4b, s4b = att_tac(L4b)
s4b.phase, s4b.phase_t = "breach", 200
ins = [un("A1.%d" % i, SPEAR, inner[0] + 25 * (i - 8), inner[1] + 20 * (i - 8) + 30, 144, 25.0) for i in (8, 9, 10)]
far_e = un("E1.4", SPEAR, 136, 60, 150, 30.0)
gs = s4b.step(mkst([arm[0]] + ins + [far_e] + foe, 210, buildings={65: {"health": 1.0, "owner": 1.0}}), [far_e] + foe, set())
to_gate = [u["id"] for u in ins if (grp_of(gs, u["id"]) or {}).get("name", "").startswith("Wall ")
           and (grp_of(gs, u["id"]) or {}).get("task") == "move"]
check("no gate open: only one unit goes to take the gate (%s)" % to_gate, len(to_gate) == 1, [(u["id"], grp_of(gs, u["id"])) for u in ins])
check("log: alone takes the gate", any("alone takes West gate" in s for s in L4b), L4b[-3:])
taker = s4b.gate_taker
tku = next(u for u in ins if u["id"] == taker)
gate_e = un("E1.5", SPEAR, tku["x"] + 15, tku["z"] - 10, 150, 30.0)
gs2 = s4b.step(mkst([arm[0]] + ins + [gate_e, far_e] + foe, 211, buildings={65: {"health": 1.0, "owner": 1.0}}),
               [gate_e, far_e] + foe, set())
helpers = sorted(s4b.gate_help)
check("an enemy near the taker %s: helpers come (%s)" % (taker, helpers), 1 <= len(helpers) <= SG.ATT_GATE_HELP_N, L4b[-2:])
SG.ATT_GATE_ONE = False
t4c, s4c = att_tac([])
s4c.phase, s4c.phase_t = "breach", 200
gso = s4c.step(mkst([arm[0]] + ins + [far_e] + foe, 210, buildings={65: {"health": 1.0, "owner": 1.0}}), [far_e] + foe, set())
to_gate_o = [u["id"] for u in ins if (grp_of(gso, u["id"]) or {}).get("name", "").startswith("Wall ")]
check("old rule (ATT_GATE_ONE off) shows the G13w8 fault: several go to the gate (%s)" % to_gate_o, len(to_gate_o) >= 2, to_gate_o)
SG.ATT_GATE_ONE = True
# 4c round by another street
L4d = []
t4d, s4d = att_tac(L4d)
s4d.phase, s4d.phase_t = "city", 300
s4d.open_gates = {"West gate"}
blk = un("E1.4", SPEAR, 40, 20, 150, 30.0)      # in the middle quarter, on the direct way to the square
a1 = un("A1.8", SPEAR, inner[0] + 10, inner[1], 144, 25.0)
a2 = un("A1.9", SPEAR, inner[0] + 5, inner[1] + 15, 144, 25.0)
grps = []
hit = set()


def add(g, why):
    grps.append(g)
    hit.add(g["units"][0])


s4d.city_tg = {}
s4d.city_clear(mkst([a1, a2, blk] + foe, 301), [blk], [a1, a2], WG, add)
names = {g["units"][0]: (g["name"], g["task"], len(g.get("waypoints") or [])) for g in grps}
check("two attackers on the blocker E1.4: one straight, one round by another street (%s)" % names,
      sorted(v[0].split()[0] for v in names.values()) == ["City", "Round"], names)
rnd = [g for g in grps if g["name"].startswith("Round")]
check("... the second one walks street points (%s)" % (rnd and len(rnd[0].get("waypoints") or [])),
      rnd and len(rnd[0].get("waypoints") or []) >= 1, rnd)
check("log: goes round by another street", any("goes round by another street" in s for s in L4d), L4d[-3:])

print("\nRESULT z13z10: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
