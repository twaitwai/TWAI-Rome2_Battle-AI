"""test_twai_terr2c.py - TERR2c (owner answers 29.11., twai_attackpos.py): the TERR2b lead counts march time only and
his run; TWAI walks to the hill when walking keeps the 10 s lead, runs when only running keeps it (log "runs to the
hill"), else the player is first; tired line units never run (twai_fatigue guard); run_groups runs the move groups
until the arrival, then they walk; the part switch off gives the TERR2b choice (his walk).
Same synthetic height fields as test_twai_terr2b.py (game grid 300 x 300 samples of 8 m).
Start: python twai_dev\\tests\\test_twai_terr2c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_attackpos as AQ
AQ.HILL1_ON = False   # HILL1 pinned off: this test measures the exact TERR2b take (only-better rule)
import twai_fatigue as FA
import twai_mapfiles as M
import twai_tactics as T
import twai_terrainmap as TM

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


def game(fh):
    hv, wv, gv = [], [], []
    for iy in range(N):
        for ix in range(N):
            hv.append(fh(-1200 + CELL * (ix + 0.5), 1200 - CELL * (iy + 0.5)))
            wv.append(-1000.0)
            gv.append(1)
    tile = M.TileTerrain(M.Grid(N, N, hv), M.Grid(N, N, wv), M.Grid(N, N, gv, 1.0), None, CELL)
    return tile, {"x0": -1200.0, "z0": 1200.0, "rot": 0.0, "cell": CELL, "dh": 0.0}


def unit(uid, x, z, fh, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": fh(x, z), "ability": None}


def army(fh, oz=-400.0, ez=500.0):
    own = [unit("A1.1", 0, oz - 80, fh), unit("A1.6", 150, oz - 30, fh),
           unit("A1.7", -20, oz - 50, fh), unit("A1.8", 20, oz - 50, fh)]
    own += [unit("A1.%d" % (k + 2), -75 + 50 * k, oz, fh) for k in range(4)]
    return own + [unit("E1.%d" % (k + 1), -140 + 40 * k, ez, fh) for k in range(8)]


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


class Tired:
    """Fatigue stub: every own unit above twai_fatigue.WALK_ABOVE_LEVEL (or only the ids given)."""
    def __init__(self, ids=None):
        self.ids = ids

    def level(self, uid, default=None):
        return FA.WALK_ABOVE_LEVEL + 1.0 if self.ids is None or uid in self.ids else 0.0


def plan(us, tired=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(FIELD)
    t.gabil.avail = {}
    t.gabil.known = True
    t._tr1_eff = EFF
    t.tr1_game = game(side_hill)
    if tired is not None:
        t.fatigue = tired
    st = scene(1, us)
    TM.update(t, st)
    dp = t.default_plan(st)
    return t, st, [x for x in logs if x.startswith("TERR2b")], dp


def side_hill(x, z):
    return 20.0 * math.exp(-(((x - 250.0) ** 2 + (z + 200.0) ** 2) / 90.0 ** 2))   # hill top at (250, -200)


def s2(tac):
    return tac.__dict__.get("_terr2b") or {}


check("part switch TERR2C_RUN default on", AQ.TERR2C_RUN is True)

# --- 1. far enemy: walking keeps the lead against his run
tac, st, lg, dp = plan(army(side_hill, ez=500.0))
s = s2(tac)
check("far: take the hill at a walk, walk lead >= 10 s (march time only, no forming time)",
      s.get("mode") == "take" and s.get("gait") == "walk" and s["lead"] == s["lead_w"] >= AQ.TERR2B_LEAD_S
      and abs(s["lead_w"] - (s["t_his"] - s["t_reach"])) <= 1.0, (s.get("mode"), s.get("gait"), s.get("lead_w")))
check("far: his time is his run (shorter than his walk time of the TERR1 score)",
      s["t_his"] < s["best"]["t_contact"] - 50, (s["t_his"], s["best"]["t_contact"]))
check("far: no 'runs to the hill' line, the briefing has no 'at a run'",
      not any("runs to the hill" in x for x in lg) and "at a run" not in AQ.brief_lines(tac, st)[0], lg)

# --- 2. nearer enemy: walking is late, running keeps the lead
us3 = army(side_hill, ez=300.0)
tac, st, lg, dp = plan(us3)
s = s2(tac)
check("near: walk lead under 10 s, run lead >= 10 s: take the hill at a run",
      s.get("mode") == "take" and s.get("gait") == "run" and s["lead_w"] < AQ.TERR2B_LEAD_S <= s["lead_r"]
      and T.dist(dp["anchor"], (250.0, -200.0)) < 60.0, (s.get("mode"), s.get("gait"), s.get("lead_w"), s.get("lead_r")))
check("near: logged 'TERR2b: runs to the hill (walk lead x s, run lead y s)'",
      any(x == "TERR2b: runs to the hill (walk lead %d s, run lead %d s)" % (s["lead_w"], s["lead_r"]) for x in lg), lg)
check("near: the reach time is the run time (shorter than the walk)", s["t_reach"] < s["best"]["t_reach"] - 50,
      (s["t_reach"], s["best"]["t_reach"]))
check("near: the briefing says 'at a run'", "first at a run" in AQ.brief_lines(tac, st)[0], AQ.brief_lines(tac, st))

# --- 3. run_groups: the move groups run until the arrival, then walk; tired groups walk
tac.set_plan(None, st)
gs = [{"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "move"}, {"name": "Hammer", "units": ["A1.6"], "task": "move"},
      {"name": "Fight", "units": ["A1.4"], "task": "attack"}, {"name": "Missiles", "units": ["A1.7"], "task": "move"}]
tac.fatigue = Tired({"A1.7"})
n = AQ.run_groups(tac, scene(5, us3), gs, [])
check("run_groups: the move groups run, not an attack group, not a group with a tired unit",
      n == 2 and gs[0].get("run") is True and gs[1].get("run") is True and "run" not in gs[2] and "run" not in gs[3],
      gs)
tac.fatigue = None
r_walking = AQ.hold(tac, scene(5 + s["t_reach"] - 1, us3), False, None)
r_arr = AQ.hold(tac, scene(tac.phase_since + s["t_reach"] + 31, us3), False, None)
gs2 = [{"name": "Line 1", "units": ["A1.2"], "task": "move"}]
check("hold: arrival by the run time plus the form time; after the arrival run_groups sets nothing (walk again)",
      r_walking is True and r_arr is True and s.get("arr") is not None and AQ.run_groups(tac, scene(200, us3), gs2, [])
      == 0 and "run" not in gs2[0], (r_walking, r_arr, s.get("arr")))

# --- 4. the real step: riders, the general and missiles run too (RN1 runs only infantry)
tac, st, lg, dp = plan(us3)
for tk in (2, 3):
    tac.step(scene(tk, us3))
on = {x: g.get("run") for g in tac.last_groups for x in g["units"] if g.get("task") == "move"}
tac2 = plan(us3)[0]
AQ.TERR2C_RUN = False
for tk in (2, 3):
    tac2.step(scene(tk, us3))
AQ.TERR2C_RUN = True
off = {x: g.get("run") for g in tac2.last_groups for x in g["units"] if g.get("task") == "move"}
check("step: with the run gait the rider, general and missile move groups run (not without the hook acting)",
      all(on.get(u) is True for u in ("A1.1", "A1.6", "A1.7")) and not all(off.get(u) for u in ("A1.1", "A1.6", "A1.7")),
      (on, off))
src = open(os.path.join(MOD_CODE, "twai_tactics.py"), encoding="utf-8").read()
check("hook: Tactician.step calls AQ.run_groups right after RN1, behind TERR2B_ON",
      "RN.apply(self, st, groups, foes)\n        if AQ.TERR2B_ON:" in src.replace("\r\n", "\n")
      and "AQ.run_groups(self, st, groups, foes)" in src)

# --- 5. player first, fatigue guard, Claude's anchor, part switch off
tac, st, lg, dp = plan(army(side_hill, ez=200.0))
s = s2(tac)
check("close: run lead under 10 s too: player first (no take), both leads in the log",
      s.get("mode") in ("flat", "straight") and any("walk lead" in x and "run lead" in x and "player first" in x
                                                    for x in lg), (s.get("mode"), lg))
tac, st, lg, dp = plan(us3, tired=Tired())
s = s2(tac)
check("tired line: no run to the hill: player first ('run lead none, the line is tired')",
      s.get("mode") != "take" and any("run lead none, the line is tired" in x for x in lg), (s.get("mode"), lg))
tac, st, lg, dp = plan(us3)
tac.set_plan({"intent": "Claude: hold the centre", "posture": "attack", "anchor": [0.0, -350.0], "face": [0.0, 0.0],
              "roles": dp["roles"]}, st)
gs3 = [{"name": "Line 1", "units": ["A1.2"], "task": "move"}]
check("Claude's own anchor: run_groups does not act", AQ.run_groups(tac, scene(5, us3), gs3, []) == 0
      and "run" not in gs3[0])
AQ.TERR2C_RUN = False
tac, st, lg, dp = plan(us3)
AQ.TERR2C_RUN = True
s = s2(tac)
check("part switch off: the TERR2b choice (his walk): take at a walk, lead = his walk minus our walk, no run line",
      s.get("mode") == "take" and s.get("gait") == "walk" and "lead_w" not in s
      and s["lead"] == s["best"]["t_contact"] - s["best"]["t_reach"] and not any("runs to" in x for x in lg),
      (s.get("mode"), s.get("lead"), lg))

print("TERR2c: %d failures" % len(fails))
raise SystemExit(len(fails))
