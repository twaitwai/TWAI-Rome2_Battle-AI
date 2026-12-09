"""test_twai_tr1.py - TR1: terrain tactics on every level (twai_terrainmap.py, twai_groundfx.py, twai_terraintac.py).
A synthetic battle terrain (game grid of 200 x 200 samples of 5 m: a hill, a forest block, a plateau with a cliff
edge, a river with a ford) and synthetic vision maps (houses, forest). Ground effects injected like the "Terrain
effects" mod (forest: speed 0.33, melee attack 0.5, charge 0.25, bonus vs cavalry 1.5, morale 0.66) and the DeI height
rules. Start: python twai_dev\\tests\\test_twai_tr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import shutil
import tempfile

import twai_forecast as FC
import twai_gangpower as GPW
import twai_groundfx as GX
import twai_localplan as LP
import twai_mapfiles as M
import twai_planside as HSD
import twai_sitprofile as SPF
import twai_tactics as T
import twai_terrain as TER
import twai_terrainmap as TM
import twai_terraintac as TT

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("Gre_Royal_Cav", "cav"),
         "A1.7": ("Gre_Bronze_Shield_Pike", "inf"), "A1.8": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.9": ("3c_Aux_Archers", "ranged"), "A1.10": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"), "E1.4": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.5": ("AOR_10_Greek_Colonist_Levies", "inf"), "E1.6": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.7": ("AOR_10_Greek_Colonist_Levies", "inf")}
FIELD = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
EFF = {"stat": {"forest": {"stat_speed": 0.33, "stat_melee_attack": 0.5, "stat_charge_bonus": 0.25,
                           "stat_bonus_vs_cavalry": 1.5, "stat_morale": 0.66},
                "road": {"stat_speed": 1.1}, "shallow_water": {"stat_speed": 0.65}, "deep_water": {"stat_speed": 0.4}},
       "move": {"cavalry": {"forest": 0.33, "shallow_water": 0.65, "deep_water": 0.4, "grass": 1.0},
                "inf_melee": {"forest": 0.7, "shallow_water": 0.65}},
       "enum": {0: ["forest"], 1: ["grass"], 6: ["deep_water"], 7: ["rock", "shallow_water"], 8: ["road"]},
       "from": {"ground_type_to_stat_effects": ["Terrain effects.pack"]}, "packs": ["Terrain effects.pack"],
       "height": {"melee_height_damage_modifier_max_coefficient": 0.1, "melee_height_damage_modifier_max_difference": 1.0,
                  "relative_melee_height_delta_divisor": 0.04, "missile_height_damage_modifier_max_coefficient": 0.1,
                  "missile_height_damage_modifier_max_difference": 20.0}}


def unit(uid, x, z, men=150, alt=None, width=30.0):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": width, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": alt, "ability": None}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def tactician(logs, game=None, game_dir=None):
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(FIELD)
    t.gabil.avail = {}
    t.gabil.known = True
    t.game_dir = game_dir
    t._tr1_eff = EFF
    if game is not None:
        t.tr1_game = game
    return t


# --- the synthetic game grid (x = -500 + 5 ix, z = 500 - 5 iy)
N, CELL = 200, 5.0


def ground_h(x, z):
    h = 18.0 * math.exp(-(((x + 120.0) ** 2 + (z + 300.0) ** 2) / 70.0 ** 2))   # hill at (-120, -300)
    if x >= 260 and z <= -200:
        h += 15.0                                                                # plateau, cliff edges at x 260, z -200
    if 40 <= z <= 70:
        h = -0.8 if -60 <= x <= -20 else -3.0                                    # river with a ford
    return h


def forest(x, z):
    return x <= -200 and -450 <= z <= -150


hv, wv, gv = [], [], []
for iy in range(N):
    for ix in range(N):
        x, z = -500 + CELL * (ix + 0.5), 500 - CELL * (iy + 0.5)
        hv.append(ground_h(x, z))
        river = 40 <= z <= 70
        wv.append(0.0 if river else -1000.0)
        gv.append(7 if river and -60 <= x <= -20 else 6 if river else 0 if forest(x, z) else 1)
TILE = M.TileTerrain(M.Grid(N, N, hv), M.Grid(N, N, wv), M.Grid(N, N, gv, 1.0), None, CELL)
FRAME = {"x0": -500.0, "z0": 500.0, "rot": 0.0, "cell": CELL, "dh": 0.0}
GAME = (TILE, FRAME)

# --- 1. the interface on the game grid
logs = []
tac = tactician(logs, GAME)
own = [unit("A1.1", 0, -380), unit("A1.2", -60, -300), unit("A1.3", -20, -300), unit("A1.4", 20, -300),
       unit("A1.8", 60, -300)]
his = [unit(k, x, 300) for k, x in (("E1.2", -100), ("E1.3", -60), ("E1.4", -20), ("E1.5", 20), ("E1.6", 60),
                                    ("E1.7", 100))]
st = scene(1, own + his)
TM.update(tac, st)
bt = TM.terrain(tac)
check("game grid matched: source game, logged", bt.name == "game" and any("TR1: terrain source game" in s for s in logs),
      (bt.name, logs[:2]))
check("interface: hill height, forest, cliff edge, deep river, ford",
      abs(bt.height(-120, -300) - 18.0) < 0.5 and bt.forest(-300, -300) and not bt.forest(0, -300)
      and bt.cliff(300, -201) and not bt.cliff(300, -230) and bt.water(100, 55) == "deep"
      and bt.water(-40, 55) == "ford" and not bt.passable(100, 55) and bt.passable(-40, 55),
      (bt.height(-120, -300), bt.cliff(300, -201), bt.water(100, 55), bt.water(-40, 55)))
cr = bt.crossings()
check("RIV1 input: a crossing at the ford", any(-80 <= c["pos"][0] <= 0 and 30 <= c["pos"][1] <= 80 for c in cr), cr)

# --- 2. defending: the default line takes the hill, its left flank on the forest edge, the line not in forest
HSD.HSD1_ON = False   # pin 06.12. (HSD1): this scene's default plan posture is attack, the HSD1 attack cap keeps it 128 m, not 143 m sideways
tac.step(st)
dp = tac.default_plan(st)
tac.__dict__.pop("_tr1_anchor", None)
mc = T.centroid(T.pos(u) for u in own)
fc = T.centroid(T.pos(e) for e in his)
fwd0 = T.norm(fc[0] - mc[0], fc[1] - mc[1])
base = T.add(mc, fwd0, 30.0)
a = tuple(TT.default_anchor(tac, st, base, fwd0, "defend", dp["roles"]))
c = tac.__dict__.get("_tr1_anchor") or {}
check("defend: the default line takes the hill (anchor near the top, 5 m or more above the default line)",
      math.hypot(a[0] + 120, a[1] + 300) < 60 and (c.get("gain") or 0) >= 5 and tuple(dp["anchor"]) == a,
      (dp["posture"], a, dp["anchor"], c.get("gain"), [s for s in logs if "TR1: default" in s]))
hw = c.get("hw") or 0
check("a flank anchors on the forest edge (left line end 4 to 30 m from the forest)",
      c.get("flank") == ("left", "forest") and 4 <= (a[0] - hw) - (-200) <= 30, (c.get("flank"), a, hw))
lat = (1.0, 0.0)
check("the line does not stand in forest", TT._line_clear(bt, a, lat, hw, False)
      and tuple(tac.anchor) == a, (a, tac.anchor))
HSD.HSD1_ON = True

# --- 2b. no terrain choice (no grid, no heights): the cache never hands back an old base anchor
tac2b = tactician([])
st2b = scene(1, [unit("A1.2", 0, 0), unit("A1.3", 40, 0), unit("E1.2", 0, 400)])
tac2b.step(st2b)
fw = (0.0, 1.0)
rl = [{"unit": "A1.2", "role": "line1"}, {"unit": "A1.3", "role": "line1"}]
a0 = tuple(TT.default_anchor(tac2b, st2b, (20.0, 30.0), fw, "attack", rl))
a1 = tuple(TT.default_anchor(tac2b, st2b, (20.0, 70.0), fw, "attack", rl))
check("no terrain choice: the anchor follows the engine's base (no stale cached anchor)",
      a0 == (20.0, 30.0) and a1 == (20.0, 70.0), (a0, a1))

# --- 3. missiles go to the cliff edge (plateau x >= 260, z <= -200, low ground in front)
logs3 = []
tac3 = tactician(logs3, GAME)
st3 = scene(1, [unit("A1.2", 300, -260, alt=15.0), unit("A1.3", 350, -260, alt=15.0), unit("A1.9", 320, -240),
                unit("E1.3", 320, 300)])
tac3.step(st3)
tac3.roles = {"A1.2": "line1", "A1.3": "line1", "A1.9": "missile"}
tac3.anchor, tac3.face, tac3.phase = (325.0, -230.0), (325.0, 300.0), "hold"
g = {"name": "Missiles front A1.9", "units": ["A1.9"], "task": "move", "to": [330.0, -185.0], "shape": "free",
     "positions": [{"unit": "A1.9", "x": 330.0, "z": -185.0}], "face": [330.0, -85.0], "keep_range_m": 70}
TT.apply(tac3, st3, [g], tac3.foes(st3))
p = g["to"]
check("missiles go to the cliff edge (on the plateau, cliff in front, near own foot)",
      p[1] < -200 and TT._protected(TM.terrain(tac3), p, (0.0, 1.0))[0] and math.hypot(p[0] - 300, p[1] + 260) <= 75
      and any("missiles on the edge" in s for s in logs3), (p, [s for s in logs3 if "TR1" in s]))

# --- 4. cavalry: round the forest, over the river at the ford
cav = [unit("A1.5", -330, -480), unit("A1.6", 60, 0)]
st4 = scene(2, own + cav + his)
tac.step(st4)
g1 = {"name": "Hammer A1.5", "units": ["A1.5"], "task": "move", "to": [-330.0, -120.0], "shape": "free",
      "positions": [{"unit": "A1.5", "x": -330.0, "z": -120.0}], "run": True}
g2 = {"name": "Hammer A1.6", "units": ["A1.6"], "task": "move", "to": [60.0, 120.0], "shape": "free",
      "positions": [{"unit": "A1.6", "x": 60.0, "z": 120.0}], "run": True}
g3 = {"name": "Claude: A1.5 charge", "units": ["A1.5"], "task": "move", "to": [-330.0, -120.0]}
TT.apply(tac, st4, [g1, g2, g3], tac.foes(st4))
q1, q2 = tuple(g1["to"]), tuple(g2["to"])
eff = TM.effects(tac)
check("cavalry route avoids the forest (next point clear, not in forest)",
      q1 != (-330.0, -120.0) and not bt.forest(*q1)
      and not TT._seg_bad(tac, bt, eff, False, (-330.0, -480.0), q1), q1)
check("cavalry crosses the river at the ford, not through deep water",
      q2 != (60.0, 120.0) and q2[0] < 20 and not TT._seg_bad(tac, bt, eff, False, (60.0, 0.0), q2), q2)
check("a Claude directive group keeps its point (arbiter class directive)", g3["to"] == [-330.0, -120.0], g3)

# --- 5. ground effects and height in GP strength, forecast and matchup
cg, cf = unit("A1.5", -150, -300), unit("A1.5", -220, -300)    # grass / forest (x <= -200)
eg = unit("E1.3", -180, -300)
s_g, s_f = GPW.strength(tac, cg, eg), GPW.strength(tac, cf, eg)
check("ground effects change a GP strength (cavalry in forest weaker)", s_f < s_g * 0.95, (s_g, s_f))
check("ground effects change the forecast power", FC.power(tac, [cf]) < FC.power(tac, [cg]) * 0.95,
      (FC.power(tac, [cf]), FC.power(tac, [cg])))
x_t = unit("E1.3", -330, -120)
e_on = FC.eta(tac, unit("A1.5", -330, -480), x_t, [])
TM.TR1_ON = False
e_off = FC.eta(tac, unit("A1.5", -330, -480), x_t, [])
TM.TR1_ON = True
check("forecast eta: the way through forest takes longer", e_on is not None and e_off is not None and e_on > 1.5 * e_off,
      (e_on, e_off))
hi, lo = unit("A1.3", 400, 400, alt=20.0), unit("E1.3", 400, 420, alt=0.0)
flat = unit("A1.3", 400, 400, alt=0.0)
r_hi, r_flat = GPW.ratio(tac, hi, lo), GPW.ratio(tac, flat, lo)
check("height advantage (DeI kv rules) raises the GP ratio and the matchup points",
      r_hi > r_flat * 1.1 and GX.delta(tac, hi, lo) > 0.5 and GX.delta(tac, flat, lo) == 0.0,
      (r_hi, r_flat, GX.delta(tac, hi, lo)))
up = [dict(u, alt=0.0) for u in own] + [dict(e, alt=20.0) for e in his]
check("PS1 posture factor under 1 when his foot stands higher, 1.0 when level",
      GX.posture_factor(tac, scene(3, up)) < 0.95
      and abs(GX.posture_factor(tac, scene(3, [dict(u, alt=0.0) for u in own + his])) - 1.0) < 1e-9,
      GX.posture_factor(tac, scene(3, up)))

# --- 6. no attack uphill into a strong line without need
logs5 = []
tac5 = tactician(logs5)
st5 = scene(1, [unit("A1.3", -20, -50, alt=0.0), unit("A1.4", 20, -50, alt=0.0),
                unit("E1.2", -60, 150, alt=16.0), unit("E1.6", -20, 150, alt=16.0), unit("E1.3", 20, 150, alt=16.0),
                unit("E1.4", 60, 150, alt=16.0)])
tac5.step(st5)
tac5.plan["posture"] = "attack"
tac5.roles = {"A1.3": "line1", "A1.4": "line1"}
tac5.anchor, tac5.face = (0.0, -40.0), (0.0, 300.0)
s1 = TT.uphill(tac5, st5, 40.0, (0.0, 150.0))
st5b = dict(st5, tick=1 + TT.UPHILL_WAIT_S + 1)
s2 = TT.uphill(tac5, st5b, 40.0, (0.0, 150.0))
check("no step uphill into a stronger line, then go after the wait",
      s1 == 0.0 and s2 == 40.0 and any("waits" in s and "TR1" in s for s in logs5), (s1, s2, [s for s in logs5 if "TR1" in s]))

# --- 7. briefing and LV1 situation
txt = "\n".join(TT.brief_lines(tac, st))
check("START PLAN DATA: terrain facts (source, engine line, forest, ground effects)",
      "TERRAIN FACTS" in txt and "source game" in txt and "forest" in txt and "Ground effects" in txt
      and "flank on forest" in txt, txt)
sit = LP.situation(tac, st)
pf = SPF.profile(sit)
check("LV1 situation and LV5 profile carry the same terrain facts",
      sit["terrain"]["source"] == "game" and (sit["terrain"]["forest"] or 0) >= 1 and pf["terrain"]["high_ground"] >= 5
      and (pf["terrain"]["river"] or 0) >= 1, (sit.get("terrain"), pf.get("terrain")))

# --- 8. source fallback order: game, then Claude's vision map, then live heights; T1 height log
tmp = tempfile.mkdtemp(prefix="tr1_")
try:
    rows = ["......HHHH.............."] * 24
    ter = {"terrain": rows, "heights": ["0" * 24] * 24, "crossings": []}
    frame = TER.MapFrame(complex(25, 0), complex(-300, 300), False)
    TER.LAST_MAP[tmp] = (ter, frame)
    logs6 = []
    tac6 = tactician(logs6, GAME, tmp)
    tac6.map_bounds = TER.bounds(ter, frame)
    st6 = scene(1, [dict(u, alt=4.0) for u in own + his])
    TM.update(tac6, st6)
    n1 = TM.terrain(tac6).name
    del tac6.__dict__["tr1_game"]
    TM.update(tac6, dict(st6, tick=2))
    n2 = TM.terrain(tac6).name
    house = TM.terrain(tac6).house(-140, 0)
    tac6.map_bounds = None
    TM.update(tac6, dict(st6, tick=3))
    n3 = TM.terrain(tac6).name
    lh = TM.terrain(tac6).height(-60, -300)
    check("source fallback order: game, vision, live (each logged)",
          (n1, n2, n3) == ("game", "vision", "live") and house is True and lh is not None and abs(lh - 4.0) < 1e-6
          and sum(1 for s in logs6 if "TR1: terrain source" in s) == 3, (n1, n2, n3, house, lh, logs6[:4]))
    with open(os.path.join(tmp, TM.HEIGHT_LOG), encoding="utf-8") as f:
        hl = f.read().splitlines()
    check("T1 height log: all units of both sides with their height", hl[0].startswith("# TR1 height log")
          and any(" A1.2 " in s for s in hl) and any(" E1.3 " in s for s in hl) and len(hl) >= len(own) + 1, hl[:3])

    # houses on the left, forest on the right: the pike side first, else the nearer obstacle
    rows = ["." * 24] * 17 + ["HHHHHH.............TTTTT"] * 6 + ["." * 24]
    ter2 = {"terrain": rows, "heights": ["0" * 24] * 24, "crossings": []}
    TER.LAST_MAP[tmp] = (ter2, frame)
    res = []
    for pike_right in (True, False):
        logs7 = []
        tac7 = tactician(logs7, None, tmp)
        tac7.map_bounds = TER.bounds(ter2, frame)
        line = [unit("A1.3", -45, -200), unit("A1.4", -15, -200), unit("A1.10", 15, -200),
                unit("A1.7" if pike_right else "A1.8", 45, -200)]
        st7 = scene(1, line + [unit("E1.3", 0, 250)])
        TM.update(tac7, st7)
        roles = [{"unit": u["id"], "role": "line1"} for u in line]
        TT.default_anchor(tac7, st7, (0.0, -170.0), (0.0, 1.0), "defend", roles)
        res.append((tac7.__dict__.get("_tr1_anchor") or {}).get("flank"))
    check("flank anchor: pikes on the right take the forest flank, without pikes the nearer houses",
          res[0] == ("right", "forest") and res[1] == ("left", "houses"), res)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# --- 9. switch off gives today
TM.TR1_ON = False
logs8 = []
tac8 = tactician(logs8, GAME)
tac8.step(st)
dp8 = tac8.default_plan(st)
g8 = dict(g1, to=[-330.0, -120.0], positions=[{"unit": "A1.5", "x": -330.0, "z": -120.0}])
TT.apply(tac8, st4, [g8], tac8.foes(st4))
r_off = GPW.ratio(tac8, hi, lo)
check("switch off: default anchor, groups, GP ratio, briefing and forecast as before TR1",
      math.hypot(dp8["anchor"][0] - base[0], dp8["anchor"][1] - base[1]) < 1e-6 and g8["to"] == [-330.0, -120.0]
      and abs(r_off - r_flat) < 1e-9 and TT.brief_lines(tac8, st) == [] and "tr1" not in tac8.__dict__
      and not any("TR1" in s for s in logs8), (dp8["anchor"], base, g8["to"], r_off, r_flat))
TM.TR1_ON = True

print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
