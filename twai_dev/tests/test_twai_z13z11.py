"""Z13z11 (G13w9, session sessions\\20261109_174056): tests for the fixes of this package.
1. Field, hopeless: a withdrawn unit runs legs of WD_EDGE_LEG_M towards the map edge (the own exit direction), not back
   towards the own troops (G13w9: the general went from (86, 618) back to (37, 569)); a stuck leg turns the next one.
2. Field: the general strikes a lone skirmisher (not one next to other enemies); after running clear he keeps
   GENERAL_ESC_KEEP_M from that enemy; a lure of the javelin cavalry ends after HAMMER_LURE_MAX_S (G13w9: 3.5 min);
   the executor goes round a spear unit beside the direct line with a wider berth.
3. Siege defence: ships sail 50 m in front of the town's beach, then the game AI lands them, TWAI takes the landed troops; the down spot keeps SIEGE_DOWN_WALL_M from the wall; a unit
   that came down stays below after skirmish; a fall back spot outside the walls is moved inside.
4. Siege attack: a taken gate without an enemy near is not guarded; a unit outside walks round from the gate's street node;
   clear_step does not take a running bypass.
Parts 3-4 need the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13z11.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
import twai_landing as _LND15  # noqa: E402
_LND15.LND1_TURN_ON = False   # fix 09.12. (15): this check pins the old 80 m water point; the turn point: test_twai_lnd1n.py
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


import twai_paths as P    # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_exec as X     # noqa: E402
import twai_tactics as T  # noqa: E402
T.LND.LND1_PLANNER_ON = True   # pin 09.12.: this test is about the game AI planner defend line (default off since 09.12.)
T.LND.LND1_OWN_ON = False   # pin LND1 fix 08.12. (3): this test measures the game AI hand-over (release / planner); the own landing is test_twai_lnd1f.py
T.LND.LND1_ROUTE_ON = False   # pin LND1 fix 08.12. (12): the ship scenes are straight-line ones; the sea routes are test_twai_lnd1l.py
__import__("twai_genplus").GN1_ON = False       # GN1 off here: the general would attack the enemy general E1.1
__import__("twai_skirmevade").SV1_ON = False    # SV1 off here (owner 19.11.: missile cavalry evades); old lure scene
__import__("twai_genescape").GE1_ON = False    # GE1 off here: old general escape scenes (test_twai_ge1)
__import__("twai_genfight").GE2_ON = False     # GE2 off here: old general escape scenes (test_twai_ge2)

T.WD_ONCE = False   # WD1 default off here (this file checks the edge legs; test_twai_wd1.py checks withdraw once)
T.WD_FORCE_ON = False   # WF1 default off here (test_twai_1111b.py checks the enforced withdraw)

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
    t.anchor, t.face = (4.0, 391.0), (4.0, 100.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    return t


# ---------------------------------------------------------------- 1. withdraw to the map edge
print("--- 1. hopeless: withdraw legs run towards the map edge, not back to the own troops")
ROLES1 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "missile"}
FOES1 = [un("E1.%d" % i, "Rom_Hastati", -60 + 30 * i, 380, 160, bearing=0.0) for i in range(2, 7)]
FOES1 += [un("E1.10", "Rom_Equites", 40, 390, 100, kind="cav")]   # the enemy stays at its fight, 240 m back


def wd_scene(edge=True, walk=None):
    T.WD_EDGE = edge
    L = []
    t = field_tac(ROLES1, L)
    t.start_center, t.foe_start_center = (4.0, 391.0), (0.0, 100.0)
    t.withdrawn |= {"A1.1"}
    t.hopeless = True
    res = []
    gp = [86.0, 618.0]
    for k in range(0, 40):
        if walk and res and res[-1][0] == "move":
            to = res[-1][1]
            dd = d2(gp, to)
            if dd > 1.0:
                step = min(walk(k), dd)
                gp = [gp[0] + (to[0] - gp[0]) * step / dd, gp[1] + (to[1] - gp[1]) * step / dd]
        us = [un("A1.1", "Rom_General", gp[0], gp[1], 35, kind="cav"), un("A1.4", "Rom_Velites", 0, 537, 61)]
        grp = t.wd_group(mkst(us + FOES1, 600 + k), us[0], FOES1, "battle hopeless")
        res.append((grp["task"], tuple(grp.get("to") or ()), tuple(gp)))
    T.WD_EDGE = True
    return t, L, res


t1, L1, r1 = wd_scene(walk=lambda k: 6.0)
legs = [r for r in r1 if r[0] == "move"]
check("the withdrawn general standing at (86, 618) gets a leg (%s)" % [r[0] for r in r1[:10]], bool(legs), r1[:10])
if legs:
    p = legs[0][1]
    check("... about %d m long (%.0f m)" % (T.WD_EDGE_LEG_M, d2(p, (86, 618))), abs(d2(p, (86, 618)) - T.WD_EDGE_LEG_M) < 5, p)
    check("... outwards: farther from the enemies' start than the own start (z %.0f > 618)" % p[1], p[1] > 618, p)
    check("... not towards the own troops (%.0f m from A1.4, it stood %.0f m away)" % (d2(p, (0, 537)), d2((86, 618), (0, 537))),
          d2(p, (0, 537)) > d2((86, 618), (0, 537)), p)
first_leg = next((i for i, r in enumerate(r1) if r[0] == "move"), 0)
check("... withdraw again after the leg (%s)" % [r[0] for r in r1[first_leg:first_leg + 40]],
      "withdraw" in [r[0] for r in r1[first_leg + 1:]], r1)
check("log: towards the map edge, then withdraw again", any("towards the map edge" in s for s in L1), L1[-3:])
# a leg on which the unit does not move: withdraw, the next leg turns
t1s, L1s, r1s = wd_scene(walk=lambda k: 0.0)
legs_s = []
for r in r1s:
    if r[0] == "move" and (not legs_s or legs_s[-1] != r[1]):
        legs_s.append(r[1])
check("stuck on a leg (the map edge): a new leg with another heading (%d legs)" % len(legs_s), len(legs_s) >= 2, legs_s)
if len(legs_s) >= 2:
    a0 = math.degrees(math.atan2(legs_s[0][0] - 86, legs_s[0][1] - 618))
    a1 = math.degrees(math.atan2(legs_s[1][0] - 86, legs_s[1][1] - 618))
    da = abs((a1 - a0 + 180) % 360 - 180)
    check("... turned by about %d deg (%.0f deg)" % (T.WD_EDGE_TURN_DEG, da), da >= 30.0, (a0, a1))
check("log: no longer moves on its leg, the next leg turns", any("the next leg turns" in s for s in L1s), L1s[-3:])
t1o, L1o, r1o = wd_scene(edge=False, walk=lambda k: 6.0)
lo = [r for r in r1o if r[0] == "move"]
check("old rule (WD_EDGE off) shows the G13w9 fault: the leg leads back towards the own troops (%s)" % (lo[:1],),
      lo and d2(lo[0][1], (0, 537)) < d2((86, 618), (0, 537)), lo[:2])
check("exit direction from the enemies' start through the own start (%s)" % (t1.exit_dir({"x": 86, "z": 618}, FOES1),),
      t1.exit_dir({"x": 86, "z": 618}, FOES1)[1] > 0.95)

# ---------------------------------------------------------------- 2. field: general, cavalry, path
print("--- 2. field: the general strikes a lone skirmisher, keeps off after running clear; the lure ends; spears round")
ROLES2 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
own2 = [un("A1.1", "Rom_General", 20, 120, 75, kind="cav"), un("A1.2", "Rom_Hastati", -20, 200),
        un("A1.3", "Rom_Hastati", 20, 200), un("A1.4", "Rom_Triarii", 0, 140)]
fight2 = [un("E1.2", "Gre_Hoplites", -20, 214, bearing=180.0), un("E1.3", "Gre_Hoplites", 20, 214, bearing=180.0)]
lone = un("E1.7", "Gre_Peltasts", 170, 160, 120, ammo=0, rng=80)


def strike_scene(skirm=True, sk=lone):
    T.GENERAL_SKIRM_STRIKE = skirm
    L = []
    t = field_tac(ROLES2, L)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    res = []
    for k in range(4):
        t.step(mkst(own2 + fight2 + [sk], 400 + k), {})
        g = grp_of(t.last_groups, "A1.1")
        res.append((g and g["name"], g and g.get("target")))
    T.GENERAL_SKIRM_STRIKE = True
    return t, L, res


t2, L2, r2 = strike_scene()
check("a lone skirmisher 150 m away: the general strikes it (%s)" % r2, any(r[1] == "E1.7" for r in r2), r2)
t2b, L2b, r2b = strike_scene(sk=dict(lone, x=60, z=205))
check("a skirmisher next to the enemy line (40 m): no strike (%s)" % r2b, not any(r[1] == "E1.7" for r in r2b), r2b)
t2o, L2o, r2o = strike_scene(skirm=False)
check("old rule (GENERAL_SKIRM_STRIKE off): only fleeing units, no strike on the skirmisher (%s)" % r2o,
      not any(r[1] == "E1.7" for r in r2o), r2o)
# keep off after running clear
cav_e = un("E1.1", "Gre_Royal_Cav", 8, 150, 60, kind="cav")   # it hit the general, now in melee with the triarii A1.4


def keep_scene(keep=True):
    T.GENERAL_ESC_KEEP = keep
    L = []
    t = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"}, L)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.gen_esc_last = ("E1.1", 500)
    t.gen_esc = None
    us = [dict(own2[0], x=-30, z=110), own2[1], own2[2], own2[3]]
    t.step(mkst(us + fight2 + [cav_e], 510), {})
    g = grp_of(t.last_groups, "A1.1")
    T.GENERAL_ESC_KEEP = True
    return t, L, g


t2k, L2k, g2k = keep_scene()
to = (g2k or {}).get("to")
check("10 s after running clear from E1.1: his spot keeps %d m from it (%s, %.0f m)" % (
    T.GENERAL_ESC_KEEP_M, to, d2(to, (8, 150)) if to else -1), bool(to) and d2(to, (8, 150)) >= T.GENERAL_ESC_KEEP_M - 1, g2k)
t2ko, L2ko, g2ko = keep_scene(keep=False)
to_o = (g2ko or {}).get("to")
check("old rule (GENERAL_ESC_KEEP off) shows the G13w9 fault: back to a spot near E1.1 (%.0f m)" % (d2(to_o, (8, 150)) if to_o else -1),
      bool(to_o) and d2(to_o, (8, 150)) < T.GENERAL_ESC_KEEP_M, g2ko)
# the lure of the javelin cavalry ends
hammer = un("A1.5", "AOR_9_Campanian_Cav", -120, 150, 75, kind="cav", ammo=200, rng=80)
chaser = un("E1.1", "Gre_Royal_Cav", -150, 120, 60, kind="cav")


def lure_scene(mx=20):
    T.HAMMER_LURE_MAX_S = mx
    L = []
    t = field_tac(ROLES2, L)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.hammer_go = {"hammer_left": True}
    res = []
    for k in range(60):
        t.step(mkst(own2 + [hammer] + fight2 + [chaser], 800 + k), {})
        res.append(t.notes.get("A1.5", ""))
    T.HAMMER_LURE_MAX_S = 20
    return t, L, res


t2l, L2l, r2l = lure_scene()
lure_n = sum(1 for n in r2l if "pulls chaser" in n)
check("the javelin cavalry chased by E1.1 lures it at first (%s)" % r2l[:2], "pulls chaser" in r2l[0], r2l[:3])
check("... at most %d s, then back to its attack cycle (%d of 60 s luring; last: %s)" % (T.HAMMER_LURE_MAX_S, lure_n, r2l[-1]),
      lure_n <= T.HAMMER_LURE_MAX_S + 2 and "pulls chaser" not in r2l[-1], r2l[::10])
check("log: back to the attack cycle", any("back to the attack cycle" in s for s in L2l), L2l[-3:])
t2lo, L2lo, r2lo = lure_scene(mx=0)
check("old rule (HAMMER_LURE_MAX_S 0) shows the G13w9 fault: lures the whole minute (%d of 60)" % sum(
    1 for n in r2lo if "pulls chaser" in n), sum(1 for n in r2lo if "pulls chaser" in n) >= 55, r2lo[::10])
# the executor goes round a spear unit beside the direct line
ex = X.Executor() if hasattr(X, "Executor") else None
if ex is not None:
    g1 = un("A1.1", "Rom_General", 0, 0, 60, kind="cav")
    tgt = un("E1.7", "Gre_Peltasts", 0, 200, 120)
    spr = un("E1.2", "Gre_Hoplites", 45, 100, 200, width=30.0, bearing=180.0)
    st2 = mkst([g1, tgt, spr], 50)
    m = {}
    p = ex.path_detour(st2["by_id"]["A1.1"], st2["by_id"]["E1.7"], [st2["by_id"]["E1.7"], st2["by_id"]["E1.2"]], m, st2)
    check("spears 45 m beside the direct line: a detour point (%s)" % (p,), p is not None and p[0] < 0, p)
    sv = X.PATH_SPEAR_CLEAR_M
    X.PATH_SPEAR_CLEAR_M = X.PATH_CLEAR_M
    po = ex.path_detour(st2["by_id"]["A1.1"], st2["by_id"]["E1.7"], [st2["by_id"]["E1.7"], st2["by_id"]["E1.2"]], {}, st2)
    X.PATH_SPEAR_CLEAR_M = sv
    check("old rule (spears like any unit): straight past them (%s)" % (po,), po is None, po)
else:
    print("SKIP  executor path check (no Executor class)")

if not os.path.isdir(KARTEN):
    print("SKIP  parts 3-4 (no twai_karten in %s)" % KARTEN)
    print("\nRESULT z13z11: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
    sys.exit(1 if FAILS else 0)

import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
gate = {g["name"]: g for g in city.gates}
WG = gate["West gate"]

# ---------------------------------------------------------------- 3. siege defence
print("--- 3. siege defence: ships handed to the game AI in front of the beach, down spot away from the wall, stay below, fall back inside")


def dtac(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    t.city, t.city_ok, t.place_fn = city, True, city.place_of
    return t


T.SHIP_SELF_LAND = False   # Z13z11e: these checks are the game AI hand-over; the self landing is in test_twai_z13z11e.py
LS = []
ts = dtac(LS)
ts.caps = set(CAPS)
ship15 = un("A1.15", "Gre_Trireme", 134, 655, 60, width=6.0, kind="ship", alt=0.0)
ship16 = un("A1.16", "Gre_Trireme", 158, 680, 60, width=6.0, kind="ship", alt=0.0)
ground = [un("A1.1", "GAR_Gre_Garrisoned_Hoplites", 118, 39), un("A1.4", "GAR_Gre_Armed_Citizens", 44, 33)]
far = [un("E1.5", "Rom_Hastati", -420, 160), un("E1.6", "Rom_Hastati", -440, 140)]


def ship_lines(t, uid):
    return [ln for ln in (t.extra_lines or []) if ln.startswith("o=%s," % uid)]


ts.step(mkst(ground + [ship15, ship16] + far, 80), {})
l0 = ship_lines(ts, "A1.15")
f0 = l0[0].split(",") if l0 else []
check("hand-over 1: the ship sails with angle and width (%s)" % l0, len(f0) == 7 and f0[1] == "move", l0)
j = ts.ship_hand.get("A1.15") or {}
off, q, land = j.get("off"), j.get("q"), j.get("land")
if off and q:
    check("... to a point %d m in front of the town's beach (%.0f m from (%.0f, %.0f))" % (T.SHIP_OFF_M, d2(off, q), q[0], q[1]),
          abs(d2(off, q) - T.SHIP_OFF_M) < 1.0, (off, q))
    check("... on the ship's side of the beach (nearer to the ship than the beach: %.0f < %.0f m)" % (
        d2(off, (134, 655)), d2(q, (134, 655))), d2(off, (134, 655)) < d2(q, (134, 655)), (off, q))
    check("... the land point lies inland of the beach (%.0f m from the wall, beach %.0f m)" % (
        city.wall_dist(*land), city.wall_dist(*q)), city.wall_dist(*land) < city.wall_dist(*q) + 1.0, land)
check("log: sails in front of the town's beach, then the game AI lands it", any("then the game AI lands it" in s for s in LS), LS[-3:])
ts.step(mkst(ground + [ship15, ship16] + far, 81), {})
check("... no second sail line while it moves (%s)" % ship_lines(ts, "A1.15"), not ship_lines(ts, "A1.15"))
at = dict(ship15, x=off[0] + 10, z=off[1] + 5) if off else ship15
ts.step(mkst(ground + [at, ship16] + far, 120), {})
l1 = ship_lines(ts, "A1.15")
check("hand-over 2: in front of the beach one defend line (game AI planner) at the land point (%s)" % l1,
      len(l1) == 1 and l1[0].split(",")[1] == "defend", l1)
check("... the commander lets exactly this line through (line_pass), the ship is hands_off now",
      l1 and l1[0] in ts.line_pass and "A1.15" in ts.hands_off, (ts.line_pass, ts.hands_off))
check("log: handed to the game AI planner", any("handed to the game AI planner" in s for s in LS), LS[-2:])
for k in range(121, 185):
    ts.step(mkst(ground + [at, ship16] + far, k), {})
    rl = [ln for ln in ship_lines(ts, "A1.15") if ln.endswith(",release")]
    if rl:
        break
check("hand-over 3: the planner does not move it in %d s: release to the plain game AI (%s)" % (T.SHIP_GAME_CHECK_S, rl),
      bool(rl) and rl[0] in ts.line_pass, LS[-2:])
# the commander: the hand-over line goes out although the ship is hands_off, every other line for it stays dropped
import shutil, tempfile  # noqa: E401,E402
import twai_general2 as G2  # noqa: E402
gdir = tempfile.mkdtemp(prefix="twai_z13z11_")
try:
    cm = G2.Commander(G2.NoBackend(), DB, gdir, (lambda s: None), G2.NullDiag())
    cm.started = True
    cm.ex.order_lines = (lambda st, o: ["o=A1.15,defend,263.8,175.6,40", "o=A1.15,halt", "o=A1.4,halt"])

    def fake_step(st, status):
        cm.tac.hands_off.add("A1.15")
        cm.tac.line_pass = {"o=A1.15,defend,263.8,175.6,40"}
        return None, []
    cm.tac.step = fake_step
    outc = cm.tick(mkst([un("A1.4", "Rom_Hastati", 0, 0), dict(ship15), un("E1.2", "Gal_Axemen", 0, 300)], 40))
    check("commander: the defend line of the hands_off ship goes out, its halt not (%s)" % outc,
          "o=A1.15,defend,263.8,175.6,40" in outc and "o=A1.15,halt" not in outc and "o=A1.4,halt" in outc, outc)
finally:
    shutil.rmtree(gdir, ignore_errors=True)
landed = dict(at, x=off[0] - 40, z=off[1] - 45, alt=1.6, kind="inf")   # the bridge writes the live kind: no ship any more
ts.step(mkst(ground + [landed, ship16] + far, 190), {})
g15 = grp_of(ts.last_groups, "A1.15")
check("hand-over 4: the unit is no ship any more (troops unloaded): TWAI takes it at once, no hands_off (%s)" % (
    ts.ship_hand["A1.15"]["stage"],), ts.ship_hand["A1.15"]["stage"] == "done" and "A1.15" not in ts.hands_off, ts.ship_hand["A1.15"])
check("log: the troops are unloaded", any("troops of A1.15 are unloaded" in s for s in LS), LS[-3:])
army = ts.army_point(mkst(ground + [landed, ship16] + far, 190), skip={"A1.15"})
check("... and runs to the rest of the army at (%.0f, %.0f) (%s)" % (army[0], army[1], g15 and (g15["name"], g15.get("run"))),
      g15 is not None and g15["name"] == "Join A1.15" and g15.get("run") and d2(g15["to"], army) < 5.0, g15)
check("... the army point lies inside the town (%s)" % (city.is_inside(*army),), city.is_inside(*army) is True and not ts.outside_point(*army))
check("log: takes the landed troops over at once, at a run to the army", any("at a run to the army" in s for s in LS), LS[-3:])
arr = dict(landed, x=army[0] + 20, z=army[1])
ts.step(mkst(ground + [arr, ship16] + far, 200), {})
g15b = grp_of(ts.last_groups, "A1.15")
check("... at the army (20 m): the join ends, a role like any land unit (%s, role %s)" % (
    g15b and g15b["name"], ts.siege_roles.get("A1.15")), "A1.15" not in ts.ship_join and "A1.15" in ts.siege_roles, g15b)
check("... a ship still afloat stays in the hand-over (%s)" % (ts.ship_hand.get("A1.16") or {}).get("stage"),
      (ts.ship_hand.get("A1.16") or {}).get("stage") in ("sail", "game"), ts.ship_hand.get("A1.16"))
# a new own land unit (like a reinforcement: the game makes the troops a unit of their own) after the hand-over
newu = un("A1.17", "Gre_Hoplites", 330, 120, 120)
ts.step(mkst(ground + [arr, ship16, newu] + far, 210), {})
g17 = grp_of(ts.last_groups, "A1.17")
check("a new own land unit after the hand-over runs to the army at once (%s)" % (g17 and (g17["name"], g17.get("run")),),
      g17 is not None and g17["name"] == "Join A1.17" and g17.get("run") and "A1.17" not in ts.hands_off, g17)
check("log: new land unit after the ships were handed over", any("new land unit A1.17" in s for s in LS), LS[-3:])
stxt = "\n".join(["tick=5", "ai=1", "phase=battle",
                  "u=A1.15,inf,Gre_Trireme,200.0,250.0,10,60,false,false,0,nil,nil,nil,nil,nil,6,nil,nil,1.6,nil",
                  "u=A1.16,ship,Gre_Trireme,150.0,650.0,10,60,false,true,0,nil,nil,nil,nil,nil,6,nil,nil,1.6,nil", "end"])
ps = X.parse_state(stxt)
by = {u["id"]: u for u in ps["units"]}
check("parse_state takes the bridge's kind as it is (inf %s, ship %s; no height rule)" % (
    by.get("A1.15", {}).get("kind"), by.get("A1.16", {}).get("kind")),
      by.get("A1.15", {}).get("kind") == "inf" and by.get("A1.16", {}).get("kind") == "ship", by)
# the bridge: the kind of a ship is read again every tick (Lua mock, texlua and Lua 5.1)
import subprocess  # noqa: E402
import shutil as _sh  # noqa: E402
import tempfile as _tf  # noqa: E402
ldir = _tf.mkdtemp(prefix="twai_lua_z13z11_")
try:
    os.makedirs(os.path.join(ldir, "testtools"))
    _sh.copy(os.path.join(MOD_CODE, "twai_battle4f.lua"), ldir)
    for f in ("lua_mock_4f.lua", "lua_test_z13z11.lua"):
        _sh.copy(os.path.join(HERE, "testtools", f), os.path.join(ldir, "testtools"))
    runs = []
    if _sh.which("texlua"):
        r = subprocess.run(["texlua", "testtools/lua_test_z13z11.lua"], cwd=ldir, capture_output=True, text=True)
        runs.append(("texlua", r.stdout))
    try:
        import lupa  # noqa: F401
        from lupa import lua51
        L = lua51.LuaRuntime()
        cwd = os.getcwd()
        os.chdir(ldir)
        out = []
        L.globals().print = (lambda *a: out.append(" ".join(str(x) for x in a)))
        L.execute('arg = {}; dofile("testtools/lua_test_z13z11.lua")')
        os.chdir(cwd)
        runs.append(("lua51", "\n".join(out)))
    except ImportError:
        print("SKIP  Lua 5.1 run (lupa missing)")
    for name, o in runs:
        check("bridge (%s): the ship line is 'ship', after has_ships turns false 'inf', one log line (%s)" % (
            name, " | ".join(l for l in o.splitlines() if l.startswith(("KIND", "NLOG")))),
              "KIND1 ship" in o and "KIND2 inf" in o and "NLOG 1" in o and "Z13z11b" in o, o[-400:])
    if not runs:
        print("SKIP  bridge mock (no texlua, no lupa)")
finally:
    _sh.rmtree(ldir, ignore_errors=True)
T.SIEGE_SHIP_HANDOVER = False
LSo = []
tso = dtac(LSo)
tso.step(mkst(ground + [ship15, ship16] + far, 80), {})
check("old rule (SIEGE_SHIP_HANDOVER off, SIEGE_SHIPS_LAND off): no ship line (%s)" % ship_lines(tso, "A1.15"),
      not ship_lines(tso, "A1.15"))
T.SIEGE_SHIP_HANDOVER = True
# the down spot away from the wall
wp = SG.walk_point(city, -119.0, 90.0)
arch = un("A1.12", "GAR_Gre_Local_Archers", wp[0], wp[1], 132, 11.0, WALL, "ranged", 2000, 155)
s0 = SG.walk_point(city, -146.0, 60.0)
spot = ts.near_fight_spot(arch, s0, 155.0, T.SIEGE_DOWN_WALL_M)
spot_o = ts.near_fight_spot(arch, s0, 155.0)
check("down spot keeps %d m from the wall (%s, %.0f m)" % (T.SIEGE_DOWN_WALL_M, spot, city.wall_dist(*spot) if spot else -1),
      spot is not None and city.wall_dist(*spot) >= T.SIEGE_DOWN_WALL_M - 0.5, spot)
check("old rule (12 m): the spot G13w9 used lies nearer the wall (%.0f m)" % (city.wall_dist(*spot_o) if spot_o else -1),
      spot_o is not None and city.wall_dist(*spot_o) < T.SIEGE_DOWN_WALL_M, spot_o)
# a unit that came down stays below
LR = []
tr = dtac(LR)
tr.caps = set(CAPS)
tr.siege_roles["A1.13"] = ("inner_missile", None)
tr.came_down.add("A1.13")
below = un("A1.13", "GAR_Gre_Local_Archers", -72, 118, 132, 11.0, GROUND, "ranged", 2000, 155)
tr.regrid(mkst([below] + far, 300), below, far, [])
check("came down once: after skirmish no way back onto the wall grid (%s)" % (tr.siege_roles.get("A1.13"),),
      tr.siege_roles.get("A1.13", ("",))[0] == "inner_missile" and any("stay below" in s for s in LR), LR[-2:])
T.SIEGE_DOWN_STAY = False
LRo = []
tro = dtac(LRo)
tro.caps = set(CAPS)
tro.siege_roles["A1.13"] = ("inner_missile", None)
tro.came_down.add("A1.13")
tro.regrid(mkst([below] + far, 300), below, far, [])
check("old rule (SIEGE_DOWN_STAY off) shows the G13w9 fault: back onto the wall grid (%s)" % (tro.siege_roles.get("A1.13"),),
      tro.siege_roles.get("A1.13", ("",))[0] == "wall", LRo[-2:])
T.SIEGE_DOWN_STAY = True
# fall back spot outside the walls
outp = (-200.0, 60.0)
check("the test point lies outside (%s)" % ts.outside_point(*outp), ts.outside_point(*outp))
q = ts.fb_inside(outp)
check("a fall back spot outside is moved inside towards the square (%s)" % (q,), not ts.outside_point(*q) and city.is_inside(*q) is True, q)

# ---------------------------------------------------------------- 4. siege attack
print("--- 4. siege attack: no guard on a free gate, bypass from outside, no clear_step on a running bypass")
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
L4 = []
t4, s4 = att_tac(L4)
s4.phase, s4.phase_t = "breach", 200
ins = [un("A1.8", SPEAR, inner[0] + 5, inner[1] + 5, 144, 25.0), un("A1.9", SPEAR, inner[0] + 20, inner[1] + 30, 144, 25.0)]
got = []
s4.update_holder(mkst(ins + foe, 210, buildings={65: {"health": 1.0, "owner": 0.0}}), WG, ins,
                 lambda g, why: got.append(g))
check("a taken gate with no enemy within %d m: nobody holds it (%s)" % (SG.ATT_HOLD_THREAT_M, [g["name"] for g in got]),
      not got and s4.holder is None, got)
check("log: nobody guards it", any("nobody guards it" in s for s in L4), L4[-2:])
back_e = un("E1.4", SPEAR, WG["pos"][0] + 20, WG["pos"][1] + 15, 150, 30.0)
got2 = []
s4.update_holder(mkst(ins + foe + [back_e], 211, buildings={65: {"health": 1.0, "owner": 0.0}}), WG, ins,
                 lambda g, why: got2.append(g))
check("an enemy comes back to the gate: a holder again (%s)" % [g["name"] for g in got2], any(g["name"].startswith("Hold") for g in got2), got2)
SG.ATT_HOLD_FREE = False
L4o = []
t4o, s4o = att_tac(L4o)
s4o.phase, s4o.phase_t = "breach", 200
got3 = []
s4o.update_holder(mkst(ins + foe, 210, buildings={65: {"health": 1.0, "owner": 0.0}}), WG, ins, lambda g, why: got3.append(g))
check("old rule (ATT_HOLD_FREE off): a unit guards the free gate (%s)" % [g["name"] for g in got3],
      any(g["name"].startswith("Hold") for g in got3), got3)
SG.ATT_HOLD_FREE = True
# bypass for a unit still outside the walls
L4d = []
t4d, s4d = att_tac(L4d)
s4d.phase, s4d.phase_t = "city", 300
s4d.open_gates = {"West gate"}
blk = un("E1.4", SPEAR, 40, 20, 150, 30.0)
a1 = un("A1.8", SPEAR, inner[0] + 10, inner[1], 144, 25.0)
a2 = un("A1.9", SPEAR, -330, 120, 144, 25.0)          # still outside, 200 m from the gate (G13w9: the burners)
check("the second attacker stands outside, no street node near it (%s)" % city.node_at(a2["x"], a2["z"], near_m=80.0),
      city.node_at(a2["x"], a2["z"], near_m=80.0) is None)
grps = []


def add(g, why):
    grps.append(g)


_SPR, SG.ATT_SPREAD = SG.ATT_SPREAD, False   # SN: the ways round are its job now; this checks the old bypass
s4d.city_tg = {"A1.8": "E1.4", "A1.9": "E1.4"}
s4d.city_clear(mkst([a1, a2, blk] + foe, 301), [blk], [a1, a2], WG, add)
rnd = [g for g in grps if g["name"] == "Round A1.9"]
check("the second attacker (outside) goes round by another street from the gate (%s)" % [g["name"] for g in grps],
      bool(rnd), grps)
if rnd:
    w = rnd[0].get("waypoints") or []
    check("... its way starts at the gate (first point %.0f m from it)" % (d2(w[0], WG["pos"]) if w else -1),
          bool(w) and d2(w[0], WG["pos"]) < 80.0, w[:2])
check("... and clear_step does not take it while it walks round", s4d.bypass_running("A1.9", 305))
SG.ATT_SPREAD = _SPR
grps2 = []
s4d.clear = {}
s4d.clear_step(mkst([a1, a2, blk] + foe, 305), [blk], [dict(a2, x=inner[0] + 30, z=inner[1] + 10)], set(),
               lambda g, why: grps2.append(g))
check("... clear_step gives the walking unit no attack (%s)" % [g["name"] for g in grps2], not grps2, grps2)
SG.ATT_BYPASS_OUT = False
L4e = []
t4e, s4e = att_tac(L4e)
s4e.phase, s4e.phase_t = "city", 300
s4e.open_gates = {"West gate"}
grps3 = []
s4e.city_tg = {"A1.8": "E1.4", "A1.9": "E1.4"}
s4e.city_clear(mkst([a1, a2, blk] + foe, 301), [blk], [a1, a2], WG, lambda g, why: grps3.append(g))
check("old rule (ATT_BYPASS_OUT off) shows the G13w9 fault: the unit outside attacks straight (%s)" % [g["name"] for g in grps3],
      not any(g["name"] == "Round A1.9" for g in grps3), grps3)
SG.ATT_BYPASS_OUT = True

print("\nRESULT z13z11: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
