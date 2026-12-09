"""test_twai_hill1.py - HILL1 (twai_attackpos.hill_race, owner 07.12.): the attacker races to the crest between the
armies when its foot holds more power there than his at every moment; PLR3 item 1 (player report 0.1.5): a take
ends on the march when he can catch a marching foot unit. Scene of game test 20261207_114542 battle C rebuilt from
twai_heights_log.txt (ridge about 18 m at (60, 15), own line at z 143, his line at z -198), as test_twai_mx5.py.
Start: python twai_dev\\tests\\test_twai_hill1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_alone as ALN
import twai_attackpos as AQ
import twai_mapfiles as M
import twai_tactics as T
import twai_terrainmap as TM
import twai_terrrecheck as TRC

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PRI, HAS, CAV, ARC = "Rom_Principes_Early_Allied", "Rom_Hastati_Early_Allied", "Gre_Royal_Cav", "3c_Aux_Archers"
# battle C, own units at tick 25 and his at tick 1 (twai_heights_log.txt); types guessed (his foot runs 3.2, ours 2.8)
OWN = {"A1.1": ("Ven_Elite_Cavalry", "cav", 56, 364), "A1.2": (HAS, "inf", 47, 144), "A1.3": (PRI, "inf", 116, 144),
       "A1.4": (PRI, "inf", 82, 144), "A1.5": (PRI, "inf", 3, 142), "A1.6": (PRI, "inf", 160, 142),
       "A1.7": (PRI, "inf", 24, 186), "A1.8": (HAS, "inf", 160, 186), "A1.9": (HAS, "inf", -15, 187),
       "A1.10": (CAV, "cav", -64, 218), "A1.11": (ARC, "ranged", 101, 164), "A1.12": (ARC, "ranged", 63, 164)}
HIS = {"E1.1": ("Rom_General", "cav", 61, -241), "E1.2": (HAS, "inf", -66, -196), "E1.3": (HAS, "inf", 49, -219),
       "E1.4": (HAS, "inf", 74, -219), "E1.5": (HAS, "inf", -35, -198), "E1.6": (HAS, "inf", 1, -198),
       "E1.7": (HAS, "inf", 36, -198), "E1.8": (HAS, "inf", 77, -198), "E1.9": (HAS, "inf", 124, -198),
       "E1.10": (CAV, "cav", -86, -241), "E1.11": (ARC, "ranged", 161, -196), "E1.12": (ARC, "ranged", 189, -196)}
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal", "text": "Field battle (test)."}
EFF = {"stat": {}, "move": {}, "enum": {0: ["forest"], 1: ["grass"], 6: ["deep_water"]}, "from": {}, "packs": [],
       "height": {"melee_height_damage_modifier_max_coefficient": 0.1, "melee_height_damage_modifier_max_difference": 1.0,
                  "relative_melee_height_delta_divisor": 0.04, "missile_height_damage_modifier_max_coefficient": 0.1,
                  "missile_height_damage_modifier_max_difference": 20.0}}
N, CELL = 300, 8.0


def fh(x, z):
    """Battle C ridge from the height log: 727 m ground, about 745 m at (60, 15), long along x."""
    return 727.0 + 18.0 * math.exp(-((x - 60.0) / 110.0) ** 2 - ((z - 15.0) / 45.0) ** 2)


def game(f=None):
    f = f or fh
    hv = [f(-1200 + CELL * (ix + 0.5), 1200 - CELL * (iy + 0.5)) for iy in range(N) for ix in range(N)]
    tile = M.TileTerrain(M.Grid(N, N, hv), M.Grid(N, N, [-1000.0] * (N * N)), M.Grid(N, N, [1] * (N * N), 1.0), None,
                         CELL)
    return tile, {"x0": -1200.0, "z0": 1200.0, "rot": 0.0, "cell": CELL, "dh": 0.0}


GAME = game()


def unit(uid, spec, dz=0.0):
    typ, kind, x, z = spec
    z = z + (dz if uid[0] == "E" else 0.0)
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "E" else 180.0, "men": 150, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": fh(x, z),
            "ability": None}


def army(his_dz=0.0, drop=()):
    return ([unit(k, v) for k, v in OWN.items()] + [unit(k, v, his_dz) for k, v in HIS.items() if k not in drop])


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def plan(us, with_map=True, tired=None, gm=None, f=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(FIELD)
    t.gabil.avail = {}
    t.gabil.known = True
    t._tr1_eff = EFF
    for u in us if f else ():
        u["alt"] = f(u["x"], u["z"])   # live heights of the other map
    if tired is not None:
        t.fatigue.level = lambda uid, d=None: tired if uid.startswith("A") else 0.0
    if with_map:
        t.tr1_game = gm or GAME
    st = scene(25, us)
    TM.update(t, st)
    t.set_plan(None, st)
    t.phase, t.phase_since = "form", 25
    return t, logs


def s_of(t):
    return t.__dict__.get("_terr2b") or {}


def hl(logs):
    return [x for x in logs if x.startswith("HILL1")]


check("switches HILL1_ON and HILL1_CATCH_ON default on", AQ.HILL1_ON is True and AQ.HILL1_CATCH_ON is True)

# --- 1. battle C: blind first plan, the map attaches at tick 27 (MX5 recheck), HILL1 decides there
us = army()
t, logs = plan(us, with_map=False)
s0 = dict(s_of(t))
t.tr1_game = GAME
st = scene(27, us)
TM.update(t, st)
t.__dict__["terr2"] = {"state": "checked"}
TRC.update(t, st)
s = s_of(t)
h = s.get("hill1") or {}
print("INFO battle C race: %s" % [x for x in hl(logs)])
check("battle C: blind first choice is no hill (as in the game)", not s0.get("hill"), s0.get("mode"))
check("battle C: MX5 recheck runs HILL1, the race is won (our foot first and stronger)",
      s.get("hill") is True and h.get("won") is True, (s.get("mode"), h.get("why")))
check("battle C: the crest lies on the ridge (60, 15) +- 40 m, about 18 m over our line",
      T.dist(h.get("top") or (9e9, 9e9), (60.0, 15.0)) < 40.0 and 12.0 <= (h.get("rise") or 0) <= 19.0,
      (h.get("top"), h.get("rise")))
check("battle C: the anchor goes to the crest at once (form phase restarted)",
      T.dist(t.anchor, s.get("pos") or (9e9, 9e9)) < 1.0 and t.phase == "form" and t.phase_since == 27,
      (t.anchor, s.get("pos"), t.phase, t.phase_since))
check("battle C: the army runs (not tired), our first foot there before his first foot",
      s.get("gait") == "run" and h.get("t_his") is not None and h["t_own"] < h["t_his"],
      (s.get("gait"), h.get("t_own"), h.get("t_his")))
check("log: 'HILL1: race to the crest ... won' and the power per 10 s line",
      any(" won (" in x for x in hl(logs)) and any(x.startswith("HILL1: power on the crest") for x in logs), hl(logs))
line1 = [u for u, r in t.roles.items() if r == "line1"]
w = sum(30.0 for _ in line1) + 6.0 * max(0, len(line1) - 1)
check("line 1 on top no wider than the crest (the rest in line 2)",
      len(line1) >= AQ.HILL1_MIN_LINE and (w <= s.get("crest_w", 0) or len(line1) == AQ.HILL1_MIN_LINE),
      (line1, w, s.get("crest_w")))
check("ALN1 exempts every unit on the hill race", ALN.ALN1_ON and AQ.hill_units(t) >= set(line1), AQ.hill_units(t))
t.plan = dict(t.plan, intent="Claude: hold the river", anchor=[0.0, 300.0])
t.anchor = (0.0, 300.0)
AQ.hold(t, scene(30, us), False, None)
check("Claude's own anchor: the won race keeps the anchor on the crest (Claude only informed)",
      T.dist(t.anchor, s["pos"]) < 1.0 and any("keeps the anchor on the crest" in x for x in logs), t.anchor)
bl = AQ.brief_lines(t, scene(30, us))
check("briefing: one HILL1 line, no 60 s wait text", len(bl) == 1 and "HILL1" in bl[0] and "60 s" not in bl[0], bl)
s["arr"] = 40
aim = AQ.step_to(t, scene(41, us), (60.0, -200.0))
ahead = (aim[0] - s["pos"][0]) * s["face"][0] + (aim[1] - s["pos"][1]) * s["face"][1]
check("after the arrival the advance aims to stop 30 m beyond the crest (aim crest + 30 + 130 m)",
      abs(ahead - (AQ.HILL1_BEYOND_M + AQ.TERR2B_STOP_M)) < 1.0, ahead)

# --- 2. a lost race, missiles, riders, tired army
us2 = army(his_dz=+170.0)   # his line 170 m closer: his foot on the crest first
t2, logs2 = plan(us2)
h2 = s_of(t2).get("hill1") or {}
check("his line closer: race lost, old behaviour (no hill take, TERR2b decides)",
      h2 and h2.get("won") is False and not s_of(t2).get("hill") and any(" lost (" in x for x in hl(logs2)),
      (h2.get("why"), s_of(t2).get("mode")))
us3 = army(his_dz=+120.0, drop=tuple("E1.%d" % k for k in range(2, 10)))   # only his riders and archers, close
AQ.HILL1_CATCH_ON = False   # the crest race alone (his riders could catch the column: PLR3, checked below)
t3, logs3 = plan(us3, tired=None)
AQ.HILL1_CATCH_ON = True
h3 = s_of(t3).get("hill1") or {}
check("riders alone do not lose the crest race (his riders and archers there first, our foot still wins it)",
      h3.get("won") is True, h3.get("why"))
t4, logs4 = plan(army(), tired=2.9)
s4 = s_of(t4)
check("a tired army walks (arrival above twai_fatigue.WALK_ABOVE_LEVEL): walkers named, the race counts walk time",
      len((s4.get("hill1") or {}).get("walkers") or ()) >= 8 and (s4.get("gait") != "run" or s4.get("walkers")),
      ((s4.get("hill1") or {}).get("walkers"), (s4.get("hill1") or {}).get("why")))

# --- 2b. fix 07.12. (owner): a slope must be worth taking, and not too steep to send anyone up
F9 = lambda x, z: 727.0 + 12.0 / (1.0 + math.exp((z - 100.0) / 12.0))   # noqa: E731 (a rise, then flat toward him)
t9, logs9 = plan(army(), gm=game(F9), f=F9)
h9 = s_of(t9).get("hill1") or {}
check("fix: 12 m up but flat toward him (no clear gradient): no HILL1 take ('falls under 8 %')",
      not s_of(t9).get("hill") and "falls under 8 %" in str(h9.get("why")), (h9.get("why"), s_of(t9).get("mode")))
F10 = lambda x, z: 727.0 + 25.0 * math.exp(-((x - 60.0) / 150.0) ** 2 - ((z - 15.0) / 22.0) ** 2)   # noqa: E731
t10, logs10 = plan(army(), gm=game(F10), f=F10)
h10 = s_of(t10).get("hill1") or {}
check("fix: a ridge too steep to climb (slope over STEEP_SLOPE on the way up): no HILL1 take",
      not s_of(t10).get("hill") and "steep" in str(h10.get("why")), (h10.get("why"), s_of(t10).get("mode")))

# --- 3. PLR3 item 1: interception on the march
us5 = army(drop=("E1.12",))
us5.append(unit("E1.13", (CAV, "cav", 330, 40)))   # his riders beside the column
t5, logs5 = plan(us5)
h5 = s_of(t5).get("hill1") or {}
check("PLR3: his riders can catch a marching foot unit: the race is not won",
      h5.get("won") is False and "can catch" in str(h5.get("why")), h5.get("why"))
t6, logs6 = plan(army())
s6 = s_of(t6)
us6 = army()
us6.append(unit("E1.14", (HAS, "inf", 240, 140)))   # he closes on the column on our side of the crest
AQ.hold(t6, scene(35, us6), False, None)
check("PLR3: an enemy within 150 m of a marching foot unit ends the take: the army forms where it stands",
      s6.get("done") and T.dist(t6.anchor, s6["pos"]) > 60.0 and any("take ends on the march" in x for x in logs6),
      (s6.get("done"), t6.anchor, hl(logs6)[-2:]))
dp = t6.default_plan(scene(36, us6))
check("PLR3: a later default plan does not pull the anchor back to the crest", T.dist(dp["anchor"], s6["pos"]) > 60.0,
      dp["anchor"])

# --- 4. switch off and full step guard
AQ.HILL1_ON = False
t7, logs7 = plan(army())
AQ.HILL1_ON = True
check("HILL1_ON off: no race, no HILL1 line (old TERR2b)", not hl(logs7) and not s_of(t7).get("hill"), hl(logs7))
for on in (True, False):
    AQ.HILL1_ON = AQ.HILL1_CATCH_ON = on
    t8, logs8 = plan(army())
    err = None
    try:
        for k in range(26, 34):
            t8.step(scene(k, army()))
    except Exception as e:  # noqa: BLE001
        err = "%s: %s" % (type(e).__name__, e)
    AQ.HILL1_ON = AQ.HILL1_CATCH_ON = True
    check("Tactician.step, HILL1 %s: no exception, no TERR2b error" % ("on" if on else "off"),
          err is None and not any("TERR2b error" in x or "ALN1 error" in x for x in logs8),
          (err, [x for x in logs8 if "error" in x][:3]))

if fails:
    print("RESULT hill1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT hill1: OK (0 errors)")
