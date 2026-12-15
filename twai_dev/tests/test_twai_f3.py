"""test_twai_f3.py: F3, several own units on one enemy (twai_gangup.py, hooks in Tactician.routing_prey and
Tactician.step before F5). Synthetic situations (positions in metres, types from twai_units.json). H1 is a stub here
(break scores set by the test). Start: python test_twai_f3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import copy
import os

import twai_tactics as T
import twai_gangup as GU
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # FL1 22.11.: old walk-round scenes pinned (R-FL1 in test_twai_fl1a/b)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False          # the stub below stands in for tac.h1
T.F3_ON = True           # the package under test (also when the regression runs with the switch off in the file)


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SAM, ALANI, GEN = ("MERC_Sam_Hired_Riders", "cav"), ("3c_Ala_Alani_Riders", "cav"), ("Rom_General", "cav")
LEG = ("Rom_Legionaries", "inf")
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": SAM, "A1.6": SAM, "A1.7": SAM, "A1.8": SAM,
         "E1.1": GEN, "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("GAR_Gre_Armed_Citizens", "inf"),
         "E1.4": ("3c_Arm_Azat_Guard", "inf"), "E1.5": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.6": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"), "E1.7": ("Gre_Hoplites", "inf")}


def unit(uid, x, z, men=100, typ=None, **kw):
    t, kind = typ or TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None):
        self.scores = scores or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(scores=None, logs=None, phase="engage"):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)       # army faces +z, right = +x
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.6": "hammer_right",
               "A1.7": "hammer_right", "A1.8": "hammer_left"}
    t.phase, t.phase_since = phase, 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores)
    return t


def atk(uid, target, name="Hammer", **kw):
    g = {"name": "%s %s" % (name, uid), "units": [uid], "task": "attack", "target": target, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def pur(uid, target, name="Pursuit"):
    return {"name": "%s %s" % (name, uid), "units": [uid], "task": "attack", "target": target, "run": True,
            "pursue": True, "on_target_lost": "halt"}


def run(t, tick, us, groups):
    """One F3 pass on a copy of groups; returns {unit id: group}."""
    st = scene(tick, us)
    t.tick, t.notes = tick, {}
    gs = copy.deepcopy(groups)
    GU.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}


def ang(a, b):
    return T.angle_between(a, b)


# --- 1. one pursuer per routing enemy -------------------------------------------------------------------------------
rout = dict(routing=True, men=40)
t = tactician()
us = [unit("A1.5", 100, 100), unit("A1.6", 130, 100), unit("E1.2", 110, 200, **rout), unit("E1.3", 200, 230, **rout)]
st = scene(1, us)
T.F3_ON = False
old = (t.routing_prey(st, us[0], [], 250)["id"], t.routing_prey(st, us[1], [], 250)["id"])
T.F3_ON = True
check("old code: routing_prey gives both hammers the same router", old == ("E1.2", "E1.2"), old)
g = run(t, 1, us, [pur("A1.5", "E1.2"), pur("A1.6", "E1.2")])
check("two pursuers on one router: the nearest keeps it, the other takes the second router",
      g["A1.5"]["target"] == "E1.2" and g["A1.6"]["target"] == "E1.3" and g["A1.6"].get("pursue"), g)
check("claims: the router of A1.5 is no prey for A1.6 in routing_prey any more",
      t.routing_prey(st, us[1], [], 250)["id"] == "E1.3" and t.routing_prey(st, us[0], [], 250)["id"] == "E1.2")
us2 = [unit("A1.5", 100, 100), unit("A1.6", 110, 190), unit("E1.2", 110, 200, **rout), unit("E1.3", 200, 230, **rout)]
g = run(t, 2, us2, [pur("A1.5", "E1.2"), pur("A1.6", "E1.2")])
check("sticky: the old pursuer keeps the router although the other one is nearer now",
      g["A1.5"]["target"] == "E1.2" and g["A1.6"]["target"] == "E1.3", g)
t = tactician()
us = [unit("A1.1", 100, 190), unit("A1.5", 100, 100), unit("E1.2", 110, 200, **rout)]
g = run(t, 1, us, [pur("A1.1", "E1.2", "General pursues"), pur("A1.5", "E1.2")])
check("rider before the general: the general holds, the rider pursues",
      g["A1.5"]["target"] == "E1.2" and g["A1.1"]["task"] == "halt", g)
t = tactician()
us = [unit("A1.5", 100, 100), unit("A1.6", 130, 100), unit("E1.2", 110, 200, **rout), unit("E1.4", -50, 150)]
g = run(t, 1, us, [pur("A1.5", "E1.2"), pur("A1.6", "E1.2")])
check("no second router: the extra hammer goes back to its arc (flank_order), it does not halt",
      g["A1.6"]["name"] == "Hammer A1.6" and g["A1.6"]["task"] in ("attack", "move") and not g["A1.6"].get("pursue"), g)

# --- 2. two angles ----------------------------------------------------------------------------------------------------
logs = []
t = tactician(logs=logs)
e4 = unit("E1.4", 0, 200, bearing=180.0)                     # faces the own army (-z)
us = [unit("A1.5", -10, 100), unit("A1.6", 20, 110), e4, unit("E1.3", 300, 300)]
g = run(t, 1, us, [atk("A1.5", "E1.4"), atk("A1.6", "E1.4")])
c = GU.F2._Ctx(t, scene(1, us), [], t.foes(scene(1, us)))
d5 = GU._dir(c, e4, us[0], g["A1.5"].get("attack_from"))
d6 = GU._dir(c, e4, us[1], g["A1.6"].get("attack_from"))
check("two hammers from one side: the nearer (A1.6) keeps its attack, the other comes from a flank or the rear",
      g["A1.6"].get("attack_from") is None and g["A1.5"].get("attack_from") in ("flank", "rear"), g)
check("their approach directions are at least 60 degrees apart (log line)",
      ang(d5, d6) >= 60.0 and any("never from one side" in x for x in logs), (ang(d5, d6), logs))
us = [unit("A1.5", -10, 100), unit("A1.6", 10, 300), e4, unit("E1.3", 300, 300)]
g = run(t, 2, us, [atk("A1.5", "E1.4"), atk("A1.6", "E1.4")])
check("front and rear attackers are not touched",
      g["A1.5"].get("attack_from") is None and g["A1.6"].get("attack_from") is None, g)
t = tactician()
e7 = unit("E1.7", 0, 200, bearing=180.0, spear=True)        # pikes facing the own army
us = [unit("A1.2", 0, 176), unit("A1.5", 15, 100), e7, unit("E1.3", 300, 300)]
g = run(t, 1, us, [atk("A1.2", "E1.7", "Relief"), atk("A1.5", "E1.7")])
c = GU.F2._Ctx(t, scene(1, us), [], t.foes(scene(1, us)))
d = GU._dir(c, e7, us[1], g["A1.5"].get("attack_from"))
check("own foot in melee at the pike front: the rider goes to a flank or the rear, never the pike front",
      g["A1.5"].get("attack_from") in ("flank", "rear") and ang(c.front(e7), d) >= 70.0, (g["A1.5"], d))
check("the fighting foot keeps its group", g["A1.2"]["name"] == "Relief A1.2" and g["A1.2"].get("attack_from") is None)
t = tactician()
us = [unit("A1.5", -10, 100), unit("A1.6", 20, 110), e4, unit("E1.3", 300, 300)]
g = run(t, 1, us, [atk("A1.5", "E1.4", "General"), atk("A1.6", "E1.4", "Claude:")])
check("Claude's stacked attack keeps its target and only gets an attack_from",
      g["A1.6"]["name"] == "Claude: A1.6" and g["A1.6"]["target"] == "E1.4" and g["A1.6"].get("attack_from"), g)

# --- 3. gang up -------------------------------------------------------------------------------------------------------
own_foot = [unit("A1.2", -100, 0), unit("A1.3", -60, 0)]
far = unit("E1.3", -300, 400)                               # a far enemy as the riders' old target


def gang(t, tick, us, ids):
    return run(t, tick, us, [atk(x, "E1.3") for x in ids])


logs = []
t = tactician(logs=logs)
us = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.1", 200, 250, men=50), far]
g = gang(t, 1, us, ["A1.5", "A1.6"])
check("uncovered enemy general: two riders of the right flank gang up on him (log)",
      all(g[x]["name"] == "F3 gang %s" % x and g[x]["target"] == "E1.1" for x in ("A1.5", "A1.6"))
      and any("gang on E1.1 (enemy general, uncovered)" in x for x in logs), (g, logs))
c = GU.F2._Ctx(t, scene(1, us), [], t.foes(scene(1, us)))
dd = [GU._dir(c, us[4], us[k], g[x].get("attack_from")) for k, x in ((2, "A1.5"), (3, "A1.6"))]
check("the gang comes from two angles (60+ degrees apart)", ang(dd[0], dd[1]) >= 60.0, dd)
t = tactician()
us = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.1", 200, 250, men=50), unit("E1.2", 200, 280), far]
g = gang(t, 1, us, ["A1.5", "A1.6"])
check("covered general (own foot 30 m beside him): no gang", g["A1.5"]["target"] == "E1.3", g)
t = tactician()
us = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.4", 200, 250, men=140, typ=LEG), far]
g = gang(t, 1, us, ["A1.5", "A1.6"])
check("legionaries away from the fight: one rider alone would not win on stats (0.8 each, cost said 1650 vs 1033): gang of two",
      g["A1.5"]["target"] == "E1.4" and g["A1.6"]["target"] == "E1.4", g)
t = tactician()
riders = [unit(x, 150 + 20 * k, 100, typ=ALANI) for k, x in enumerate(("A1.5", "A1.6", "A1.7"))]
us = own_foot + riders + [unit("A1.8", 140, 60, typ=ALANI),   # GP2: 1.40 each on 60 men (alone), 0.52 each on 160
                          unit("E1.4", 200, 250, men=160 if GU.GP.GP2_ON else 60, typ=LEG), far]
t.roles["A1.8"] = "hammer_right"
g = gang(t, 1, us, ["A1.5", "A1.6", "A1.7", "A1.8"])
n = sum(1 for x in ("A1.5", "A1.6", "A1.7", "A1.8") if g[x]["name"].startswith("F3 gang"))
check("weak riders (0.55 each on stats, cost said 900 vs 443): three gang up, never a fourth", n == 3 and g["A1.8"]["name"] == "Hammer A1.8", g)
t = tactician()
us = own_foot + riders + [unit("E1.6", 200, 250), far]
g = gang(t, 1, us, ["A1.5", "A1.6", "A1.7"])
check("three riders still short (3 x 0.34 vs 1.5 on stats): no gang", all(g[x].get("target") != "E1.4"
                                                                   for x in ("A1.5", "A1.6", "A1.7")), g)
t = tactician()
us = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.2", 200, 250), far]
g = gang(t, 1, us, ["A1.5", "A1.6"])
check("one rider alone beats the target (60 to 1 on stats): no gang", g["A1.5"]["target"] == "E1.3", g)
t = tactician()
us = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.4", 200, 250, men=140, typ=LEG), unit("E1.5", 240, 290), far]
g = gang(t, 1, us, ["A1.5", "A1.6"])
check("free enemy cavalry near the target (F5 chaser rule): no gang", g["A1.5"]["target"] != "E1.4", g)
t2 = tactician(scores={"E1.4": 92})
us2 = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.4", 200, 250, men=140, typ=LEG), far]
g2 = gang(t2, 1, us2, ["A1.5", "A1.6"])
check("target at break 90+: no gang (B2b)", g2["A1.5"]["target"] == "E1.3", g2)
t = tactician()
us = own_foot + [unit("A1.5", 150, 100), unit("A1.8", -150, 110), unit("E1.1", 0, 250, men=50), far]
g = gang(t, 1, us, ["A1.5", "A1.8"])
check("riders on two flanks do not gang up together", g["A1.5"]["target"] == "E1.3" and g["A1.8"]["target"] == "E1.3", g)
logs = []
t = tactician(logs=logs)
us = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.1", 200, 250, men=50), far]
gang(t, 1, us, ["A1.5", "A1.6"])
g = gang(t, 2, us, ["A1.5", "A1.6"])
us_r = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.1", 200, 250, men=50, routing=True), far]
g3 = gang(t, 3, us_r, ["A1.5", "A1.6"])
t2 = tactician()
gang(t2, 1, us, ["A1.5", "A1.6"])
g4 = run(t2, 2, us, [atk("A1.5", "E1.3"), atk("A1.6", "E1.1", "Guard general")])
check("the gang holds the next tick, ends when the target routs (log) or a member gets a new job (guard general)",
      g["A1.5"]["target"] == "E1.1" and g3["A1.5"]["target"] == "E1.3" and any("gang on E1.1 ends" in x for x in logs)
      and g4["A1.6"]["name"] == "Guard general A1.6" and g4["A1.5"]["name"] == "Hammer A1.5"
      and "E1.1" not in t2._f3["gang"], (g, g3, g4))

# --- 3b. strength from combat stats (fix 17.11., twai_gangpower) --------------------------------------------------------
GP = GU.GP
t = tactician()
CATA = ("3c_Ala_Noble_Steppe_Cataphracts", "cav")
cat, al1, al2 = unit("A1.5", 0, 0, typ=CATA), unit("E1.5", 0, 0, typ=ALANI), unit("E1.6", 0, 0, typ=ALANI)
s1 = GP.strength(t, cat, al1, [al2])
# STR1b 09.12.: tac.power is stats now; the "cost said" clauses read the old cost x share directly
cost_now = lambda u: (DB.get(u["type"]).get("cost") or 0) * min(1.0, u["men"] / float(DB.get(u["type"]).get("men") or u["men"]))  # noqa: E731
check("one elite cataphract beats two cheap Alani riders alone on stats (1.2+), cost said 2075 vs 1.2 x 1800",
      (0.7 <= s1 < GU.F3_ALONE_RATIO if GP.GP2_ON else s1 >= GU.F3_ALONE_RATIO)   # GP2: stats a third, 0.87 (owner:
      and cost_now(cat) < GU.F3_ALONE_RATIO * (cost_now(al1) + cost_now(al2)), s1)   # STR1b 09.12.: the cost clause reads cost (power is stats now)   # two riders beat one elite rider)
many = unit("A1.5", 0, 0, typ=ALANI, men=200)
check("cheap but many (200 Alani riders) are weaker than 100 cataphracts",   # GP2: about even (1.15), stats a third
      GP.ratio(t, many, cat) < (1.3 if GP.GP2_ON else 1.0), GP.ratio(t, many, cat))
DB.data["F3T_charge"] = dict(DB.get(ALANI[0]), charge=(DB.get(ALANI[0]).get("charge") or 0) + 30)
DB.data["F3T_morale"] = dict(DB.get(LEG[0]), morale=(DB.get(LEG[0]).get("morale") or 0) + 20)
DB.data["F3T_inf_charge"] = dict(DB.get(LEG[0]), charge=(DB.get(LEG[0]).get("charge") or 0) + 30)
lan, leg = unit("E1.5", 0, 0), unit("E1.4", 0, 0, typ=LEG)
r0, r1 = GP.ratio(t, unit("A1.5", 0, 0, typ=ALANI), lan), GP.ratio(t, unit("A1.5", 0, 0, typ=("F3T_charge", "cav")), lan)
rl, rm = GP.ratio(t, unit("A1.5", 0, 0), leg), GP.ratio(t, unit("A1.5", 0, 0), unit("E1.4", 0, 0, typ=("F3T_morale", "inf")))
ri = GP.ratio(t, unit("A1.5", 0, 0), unit("E1.4", 0, 0, typ=("F3T_inf_charge", "inf")))
check("a charge-heavy rider is stronger (+30 charge), better morale makes the target stronger, foot charge does not count",
      r1 > (1.1 if GP.GP2_ON else 1.3) * r0 and rm < rl and abs(ri - rl) < 1e-9,   # GP2: charge a quarter (x1.16)
      (r0, r1, rl, rm, ri))
t2 = tactician(scores={"E1.4": 80, "A1.6": 80})
rb, rw = GP.ratio(t2, unit("A1.5", 0, 0), leg), GP.ratio(t2, unit("A1.6", 0, 0), unit("E1.3", 0, 0, typ=LEG))
check("H1 break score: a shaken target counts less, a shaken rider counts less", rb > 1.5 * rl and rw < 0.75 * rl, (rl, rb, rw))
az = unit("E1.4", 0, 0, men=100)
check("spears and pikes: a rider is worth little against braced spears although cost said 1650 vs 750",   # GP2: 0.52,
      # spear bonus only via v_cav (owner: Royal 75 beat 150 Epirus light hoplites)
      GP.ratio(t, unit("A1.5", 0, 0), az) < (0.6 if GP.GP2_ON else 0.1) and cost_now(unit("A1.5", 0, 0)) > 2 * cost_now(az), GP.ratio(t, unit("A1.5", 0, 0), az))

# --- 4. switch, step and robustness -----------------------------------------------------------------------------------


def stepped(on):
    T.F3_ON = on
    t = tactician(phase="pursuit")
    t.hammer_go = {"hammer_right": True}
    out = None
    for k in range(1, 4):
        us = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.2", 160, 250, **rout), far]
        t.phase = "pursuit"
        t.step(scene(k, us))
        out = {x: g for g in t.last_groups for x in g["units"]}
    T.F3_ON = True
    return out


gon, goff = stepped(True), stepped(False)
on_n = sum(1 for x in ("A1.5", "A1.6") if gon[x].get("pursue") and gon[x].get("target") == "E1.2")
off_n = sum(1 for x in ("A1.5", "A1.6") if goff[x].get("pursue") and goff[x].get("target") == "E1.2")
check("Tactician.step: two hammers pursue one router with the switch off, one with F3 on", (off_n, on_n) == (2, 1),
      (gon, goff))
logs = []
t = tactician(logs=logs)
bad = [{"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.4"}, {"units": ["A1.6"]}]
gs = copy.deepcopy(bad)
st = scene(1, [unit("A1.5", 0, 100), unit("A1.6", 0, 120), unit("E1.4", 0, 200)])
try:
    GU.apply(t, st, gs, t.foes(st))
    ok = gs == bad
except Exception as ex:  # noqa
    ok = ex
check("broken input never raises; the groups stay as they were", ok is True, (ok, logs))

if fails:
    print("RESULT f3: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT f3: OK (0 errors)")
