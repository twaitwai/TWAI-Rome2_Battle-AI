"""test_twai_mx5.py - MX5 (twai_terrrecheck._mx5): TERR2b, the attacker's hill choice, is asked again once when the
TERR2 battle map attaches. Game test 07.12. battle C: "TERR2b: straight (no position with known heights)" at 12:26:55
with one live cell, "TERR2: map attached" at 12:26:57, and no new choice (MX4 rechecks TERR1 only). Frame of
test_twai_terr2b.py: synthetic height field on a game grid of 300 x 300 samples of 8 m, a hill to the side that TWAI
reaches first. The first plan is made without the map, then the map attaches.
Start: python twai_dev\\tests\\test_twai_mx5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_attackpos as AQ
AQ.HILL1_ON = False   # HILL1 pinned off: this test measures the exact TERR2b take (only-better rule)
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


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("Rom_Principes_Early_Allied", "inf"), "A1.6": ("Gre_Royal_Cav", "cav"),
         "A1.7": ("3c_Aux_Archers", "ranged"), "A1.8": ("3c_Aux_Archers", "ranged")}
for k in range(1, 9):
    TYPES["E1.%d" % k] = ("Gre_Bronze_Shield_Pike", "inf")
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal", "text": "Field battle (test)."}
EFF = {"stat": {}, "move": {}, "enum": {0: ["forest"], 1: ["grass"], 6: ["deep_water"]}, "from": {}, "packs": [],
       "height": {"melee_height_damage_modifier_max_coefficient": 0.1, "melee_height_damage_modifier_max_difference": 1.0,
                  "relative_melee_height_delta_divisor": 0.04, "missile_height_damage_modifier_max_coefficient": 0.1,
                  "missile_height_damage_modifier_max_difference": 20.0}}
N, CELL = 300, 8.0   # x = -1200 + 8 ix, z = 1200 - 8 iy
HILL = (250.0, -200.0)


def fh(x, z):
    return 20.0 * math.exp(-(((x - HILL[0]) ** 2 + (z - HILL[1]) ** 2) / 90.0 ** 2))


def game():
    hv, wv, gv = [], [], []
    for iy in range(N):
        for ix in range(N):
            hv.append(fh(-1200 + CELL * (ix + 0.5), 1200 - CELL * (iy + 0.5)))
            wv.append(-1000.0)
            gv.append(1)
    tile = M.TileTerrain(M.Grid(N, N, hv), M.Grid(N, N, wv), M.Grid(N, N, gv, 1.0), None, CELL)
    return tile, {"x0": -1200.0, "z0": 1200.0, "rot": 0.0, "cell": CELL, "dh": 0.0}


GAME = game()


def unit(uid, x, z):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": 150, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": fh(x, z),
            "ability": None}


def army(oz=-400.0, ez=500.0):
    own = [unit("A1.1", 0, oz - 80), unit("A1.6", 150, oz - 30), unit("A1.7", -20, oz - 50), unit("A1.8", 20, oz - 50)]
    own += [unit("A1.%d" % (k + 2), -75 + 50 * k, oz) for k in range(4)]
    return own + [unit("E1.%d" % (k + 1), -140 + 40 * k, ez) for k in range(8)]


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def first_plan(with_map=False):
    """The start plan as in battle C: made before the map (or with it), the form phase running."""
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(FIELD)
    t.gabil.avail = {}
    t.gabil.known = True
    t._tr1_eff = EFF
    if with_map:
        t.tr1_game = GAME
    us = army()
    st = scene(25, us)
    TM.update(t, st)
    t.set_plan(None, st)
    t.phase, t.phase_since = "form", 25
    return t, us, logs


def attach(t, us, tick=27, state="checked"):
    t.tr1_game = GAME
    st = scene(tick, us)
    TM.update(t, st)
    t.__dict__["terr2"] = {"state": state}
    return st


def mx5(logs):
    return [x for x in logs if x.startswith("MX5")]


TRC.MX4_BLIND_ON = False   # pin (MX4 fix 08.12.): these checks measure MX5 alone; the blind TERR1 recheck would move the anchor too
check("switch MX5_ON default on, MX4 untouched", TRC.MX5_ON is True and TRC.MX4_ON is True)

# --- 1. battle C: the choice before the map, then the map attaches
t, us, logs = first_plan()
s0 = dict(t.__dict__.get("_terr2b") or {})
a0 = tuple(t.anchor)
check("before the map: TERR2b chose straight or flat without a map source (battle C's blind choice)",
      s0.get("mode") in ("straight", "flat") and not str(s0.get("src") or "").startswith(TRC.MAP_SRC),
      (s0.get("mode"), s0.get("src"), s0.get("why")))
st = attach(t, us)
TRC.update(t, st)
s1 = t.__dict__.get("_terr2b") or {}
check("map attached: TERR2b asked again, now takes the hill (250, -200) TWAI reaches first",
      s1.get("mode") == "take" and T.dist(t.anchor, HILL) < 45.0, (s1.get("mode"), t.anchor, logs[-4:]))
check("log 'MX5: TERR2b rechecked with the battle map (was straight, now take)' and TERR2b's own 'takes hill at'",
      any(x.startswith("MX5: TERR2b rechecked with the battle map (was %s, now take)" % s0.get("mode")) for x in logs)
      and any(x.startswith("TERR2b: takes hill at (") for x in logs), mx5(logs))
check("the choice now names the game map source", str(s1.get("src") or "").startswith("game map files"), s1.get("src"))
check("the form phase restarts at the attach tick (the form phase walks to the hill)",
      t.phase == "form" and t.phase_since == 27, (t.phase, t.phase_since))
f = (t.face[0] - t.anchor[0], t.face[1] - t.anchor[1])
check("faces away from the own side (towards him: +z)", f[1] > 0, f)
n = len(mx5(logs))
TRC.update(t, scene(28, us))
check("once per attached map: a second tick adds no MX5 line", len(mx5(logs)) == n, mx5(logs))
check("the plan is still TERR2b's (_ours): the first anchor and the hill are in its anchors",
      AQ._ours(t, s1) and a0 in [tuple(a) for a in s1["anchors"]], s1.get("anchors"))
dp = t.default_plan(scene(37, us))
check("a later default or local plan (battle C: the level 1 plan at tick 37) keeps the hill anchor",
      T.dist(dp["anchor"], HILL) < 45.0, dp["anchor"])
line1 = [u for u in t.own(st) if t.roles.get(u["id"]) == "line1"]
check("hold(): the form phase stays while the line walks to the hill",
      AQ.hold(t, scene(40, us), False, None) is True, t.__dict__.get("_terr2b", {}).get("t_reach"))

import twai_position as TP   # noqa: E402
t, us, logs = first_plan()
st = attach(t, us)
_src = TP.source
TP.source = lambda tac: (None, "live unit heights (5 cells); game map files not used (only 5 live cells to check it)")
try:
    TRC.update(t, st)
finally:
    TP.source = _src
n0, d0 = len(mx5(logs)), dict(t.__dict__.get("terr2") or {})
TRC.update(t, scene(28, us))
check("the map attached but TERR1's fit not met yet (5 live cells): no MX5 line, the one try not spent; the next tick "
      "with the fit passing takes the hill", n0 == 0 and not d0.get("mx5") and T.dist(t.anchor, HILL) < 45.0
      and any("now take" in x for x in mx5(logs)), (n0, d0, mx5(logs)))

# --- 2. cases without a recheck
t, us, logs = first_plan(with_map=True)
sm = dict(t.__dict__.get("_terr2b") or {})
am = tuple(t.anchor)
TRC.update(t, attach(t, us))
check("choice already made with the map: no MX5 recheck, nothing changes",
      not mx5(logs) and tuple(t.anchor) == am and (t.__dict__.get("_terr2b") or {}).get("mode") == sm.get("mode"),
      (mx5(logs), sm.get("mode")))
t, us, logs = first_plan()
t.phase = "advance"
TRC.update(t, attach(t, us))
check("past forming (advance): no new choice, logged 'MX5: no TERR2b recheck ... past forming'",
      tuple(t.anchor) == a0 and any("MX5: no TERR2b recheck with the battle map (phase advance" in x for x in logs)
      and (t.__dict__.get("_terr2b") or {}).get("mode") == s0.get("mode"), mx5(logs))
t, us, logs = first_plan()
TRC.update(t, attach(t, us, state="attached"))
check("map not yet checked against the live heights: no recheck", not mx5(logs) and tuple(t.anchor) == a0, mx5(logs))
t, us, logs = first_plan()
t.plan = dict(t.plan, intent="Claude: hold the river", anchor=[0.0, 0.0])
TRC.update(t, attach(t, us))
check("Claude's own anchor: TERR2b is not his plan, no recheck", not mx5(logs) and tuple(t.anchor) == a0, mx5(logs))
TRC.MX5_ON = False
t, us, logs = first_plan()
TRC.update(t, attach(t, us))
TRC.MX5_ON = True
check("MX5_ON off: no recheck (old behaviour), the blind choice stays",
      not mx5(logs) and tuple(t.anchor) == a0 and (t.__dict__.get("_terr2b") or {}).get("mode") == s0.get("mode"),
      mx5(logs))

# --- 3. full step guard (Tactician.step, switch on and off)
for on in (True, False):
    TRC.MX5_ON = on
    t, us, logs = first_plan()
    st = attach(t, us)
    err = None
    try:
        t.step(st)
        t.step(scene(28, us))
    except Exception as e:  # noqa: BLE001
        err = "%s: %s" % (type(e).__name__, e)
    TRC.MX5_ON = True
    check("Tactician.step with the map attached, MX5 %s: no exception, no MX5 or MX4 error" % ("on" if on else "off"),
          err is None and not any(" error" in x and x.startswith(("MX5", "MX4", "TERR2b")) for x in logs)
          and (bool(mx5(logs)) if on else not mx5(logs)), (err, mx5(logs), [x for x in logs if "error" in x][:4]))

if fails:
    print("RESULT mx5: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT mx5: OK (0 errors)")
