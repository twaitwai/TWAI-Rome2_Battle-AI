"""test_twai_fe1.py: FE1, enemies too far away to take part are ignored for target choice, the enemy general is hunted
when uncovered (twai_farfoes.py, hooks in Tactician.step, flank_order, missile_groups, hammer_groups and
twai_gangup._target_ok). Synthetic situations (positions in metres, types from twai_units.json). H1 is a stub here.
Start: python test_twai_fe1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_tactics as T
import twai_farfoes as FE
import twai_gangup as GU

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False          # the stub below stands in for tac.h1
T.FE1_ON = True          # the package under test (also when the regression runs with the switch off in the file)


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SAM, GEN = ("MERC_Sam_Hired_Riders", "cav"), ("Rom_General", "cav")
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": SAM, "A1.6": SAM, "A1.7": SAM, "A1.8": SAM,
         "E1.1": GEN, "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("GAR_Gre_Armed_Citizens", "inf"),
         "E1.4": ("Rom_Legionaries", "inf"), "E1.5": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.6": ("3c_Afr_Ballista", "ranged"), "E1.7": ("Gre_Hoplites", "inf")}


def unit(uid, x, z, men=100, **kw):
    t, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, levels=None):
        self.levels = levels or {}

    def score(self, uid):
        return None

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs=None, levels=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)       # army faces +z, right = +x
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.6": "hammer_right",
               "A1.7": "hammer_right", "A1.8": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


def tick(t, n, us):
    """Observe and filter one tick; returns the filter."""
    st = scene(n, us)
    t.tick = n
    t.observe(st)
    t.fe1 = FE.update(t, st)
    return t.fe1


fight = [unit("A1.2", -100, 0), unit("A1.3", -60, 0), unit("E1.2", -100, 20), unit("E1.3", -60, 20)]

# --- 1. the takes part filter ----------------------------------------------------------------------------------------
print("--- 1. takes part filter")
t = tactician()
base = fight + [unit("E1.7", -80, 400), unit("E1.4", -80, 110), unit("E1.5", 300, 200), unit("E1.1", 600, 600),
                unit("E1.6", -80, 420, range=435.0)]
first = tick(t, 1, base).takes_part("E1.7")
for n in range(2, 8):
    f = tick(t, n, base)
check("far idle hoplites (380 m, 60 s at 2.5 m/s = 150 m): in on the first tick, out after 5 s (hysteresis)",
      first and f.active and not f.takes_part("E1.7"), f.out)
check("the fighting enemies and an enemy within 150 m of an own unit take part",
      f.takes_part("E1.4") and f.takes_part("E1.2") and f.takes_part("E1.3"))
check("fast cavalry 330 m away reaches the fight within 60 s: takes part", f.takes_part("E1.5"))
check("the enemy general is never out (far and idle)", f.takes_part("E1.1"))
check("a missile unit with an own unit in its range takes part (shooting)", f.takes_part("E1.6"))
f = tick(t, 8, base[:-1] + [unit("E1.6", -80, 420, range=435.0, ammo=0)])
f = tick(t, 14, base[:-1] + [unit("E1.6", -80, 420, range=435.0, ammo=0)])
check("the same missile unit without ammunition is out", not f.takes_part("E1.6"), f.out)

t = tactician()
for n in range(1, 9):
    f = tick(t, n, fight + [unit("E1.7", -80, 420 - 3 * n)])
check("hoplites marching toward the fight take part", f.takes_part("E1.7"), f.out)
t = tactician()
for n in range(1, 9):
    f = tick(t, n, fight + [unit("E1.7", -80, 300 + 3 * n)])
walked = not f.takes_part("E1.7")
f = tick(t, 9, fight + [unit("E1.7", -80, 160)])
check("hoplites walking off are out, back in at once when they come near", walked and f.takes_part("E1.7"), f.out)

t = tactician()
no_fight = [unit("A1.2", -100, 0), unit("A1.3", -60, 0), unit("E1.2", -100, 500), unit("E1.7", 400, 900)]
for n in range(1, 9):
    f = tick(t, n, no_fight)
check("no melee anywhere: nobody is out (the battle has not started)", not f.out and not f.active, f.out)

t = tactician()
for n in range(1, 9):
    f = tick(t, n, fight + [unit("E1.7", -80, 400)])
st = scene(9, fight + [unit("E1.7", -80, 400)])
foes = t.foes(st)
far_only = [e for e in foes if e["id"] == "E1.7"]
check("keep drops out enemies, and gives the full list when nothing would be left",
      "E1.7" not in {e["id"] for e in FE.keep(t, foes)} and FE.keep(t, far_only) == far_only)
t2 = tactician()
check("no filter (switch off): every enemy takes part", FE.takes_part(t2, "E1.7") and FE.keep(t2, foes) == foes)

# --- 2. hooks in the tactician ---------------------------------------------------------------------------------------
print("--- 2. hooks")
res = {}
for on in (True, False):
    T.FE1_ON = on
    t = tactician()
    hs = fight + [unit("A1.5", 200, -60), unit("E1.6", 400, 250, range=435.0, ammo=0)]   # empty ballista: soft prey
    for n in range(1, 9):
        tick(t, n, hs)
    st = scene(9, hs)
    t.hammer_go = {"hammer_right": True}
    t.hammer_groups(st, FE.keep(t, t.foes(st)) if on else t.foes(st), t.with_role(st, "line1"), *t.axes(), set())
    res[on] = (t.assign.get("A1.5") or ("?",))[0]
T.FE1_ON = True
check("hammer: a far idle empty ballista is no target (switch off: the old pick takes it)",
      res[True] == "E1.3" and res[False] == "E1.6", res)
t = tactician()
t.roles["A1.7"] = "missile"
mis = fight + [unit("A1.7", 300, -50), unit("E1.7", 330, 200)]
for n in range(1, 9):
    tick(t, n, mis)
st = scene(9, mis)
t.phase = "advance"
gm = [x for x in t.missile_groups(st, t.foes(st), t.with_role(st, "line1"), (-80.0, 0.0), *t.axes(), set())
      if "A1.7" in x["units"]]
check("missile_groups: the out unit is no missile target", gm and gm[0].get("target") != "E1.7", gm)

# --- 3. general hunt -------------------------------------------------------------------------------------------------
print("--- 3. general hunt")


def hunt(t, n, us, ids, f3=True):
    st = scene(n, us)
    t.tick, t.notes = n, {}
    gs = [{"name": "Hammer %s" % x, "units": [x], "task": "attack", "target": "E1.3", "run": True,
           "on_target_lost": "nearest"} for x in ids]
    gs = copy.deepcopy(gs)
    foes = t.foes(st)
    FE.hunt(t, st, gs, foes)
    if f3:
        GU.apply(t, st, gs, foes)
    return {x: g for g in gs for x in g["units"]}


logs = []
t = tactician(logs=logs)
riders = [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("A1.7", 210, 100)]
us = fight + riders + [unit("E1.1", 200, 260, men=50)]
g = hunt(t, 1, us, ["A1.5", "A1.6", "A1.7"])
hunters = [x for x in ("A1.5", "A1.6", "A1.7") if g[x]["name"].startswith("FE1 hunt")]
check("uncovered general: 1 to 3 riders hunt him (log)", 1 <= len(hunters) <= 3
      and all(g[x]["target"] == "E1.1" for x in hunters) and any("FE1: hunt on the enemy general E1.1" in x for x in logs),
      (g, logs))
check("F3 forms no second gang on him while FE1 hunts", "E1.1" not in (t._f3.get("gang") or {}), t._f3)
g = hunt(t, 2, us, ["A1.5", "A1.6", "A1.7"])
check("the hunt holds the next tick with the same riders", [x for x in ("A1.5", "A1.6", "A1.7")
                                                            if g[x]["name"].startswith("FE1 hunt")] == hunters, g)
t = tactician()
g = hunt(t, 1, fight + riders + [unit("E1.1", 200, 260, men=3)], ["A1.5", "A1.6", "A1.7"])
check("a worn general (3 men): one rider is enough", sum(1 for x in ("A1.5", "A1.6", "A1.7")
                                                          if g[x]["name"].startswith("FE1 hunt")) == 1, g)
t = tactician()
g = hunt(t, 1, us + [unit("E1.7", 200, 320)], ["A1.5", "A1.6", "A1.7"])
check("pike escort 60 m from him (target_safe still holds): no hunt", not any(
    g[x]["name"].startswith("FE1 hunt") for x in ("A1.5", "A1.6", "A1.7")) and not t._fe1h["hunt"], g)
t = tactician()
g = hunt(t, 1, us + [unit("E1.4", 190, 180)], ["A1.5", "A1.6", "A1.7"], f3=False)
check("an enemy block in the lane: no hunt", not t._fe1h["hunt"], g)
t = tactician()
far_riders = [unit("A1.5", 150, -600), unit("A1.6", 180, -600)]
hunt(t, 1, fight + far_riders + [unit("E1.1", 200, 260, men=50)], ["A1.5", "A1.6"], f3=False)
check("riders that cannot reach him within 90 s do not hunt", not t._fe1h["hunt"])

logs = []
t = tactician(logs=logs)
hunt(t, 1, us, ["A1.5", "A1.6", "A1.7"])
hunt(t, 2, us + [unit("E1.5", 200, 320)], ["A1.5", "A1.6", "A1.7"])
check("the hunt ends when he reaches cover (cavalry escort) (log)", not t._fe1h["hunt"]
      and any("ends (he reached cover)" in x for x in logs), logs)
logs = []
t = tactician(logs=logs)
hunt(t, 1, us, ["A1.5", "A1.6", "A1.7"])
t.h1.levels = {x: 4 for x in ("A1.5", "A1.6", "A1.7")}
g = hunt(t, 2, us, ["A1.5", "A1.6", "A1.7"])
check("the hunt ends when the riders reach H1 level 4 (log)", not t._fe1h["hunt"]
      and any("riders worn" in x for x in logs) and not any(v["name"].startswith("FE1") for v in g.values()), logs)
t = tactician()
hunt(t, 1, us, ["A1.5", "A1.6", "A1.7"])
hunt(t, 1 + FE.FE1_HUNT_S, us, ["A1.5", "A1.6", "A1.7"], f3=False)
check("the hunt ends after 60 s", not t._fe1h["hunt"] or t._fe1h["hunt"]["t0"] == 1 + FE.FE1_HUNT_S, t._fe1h)
t = tactician()
t._f3 = {"claim": {}, "gang": {"E1.1": {"units": ["A1.8"], "t0": 0, "side": 1, "kind": "general", "how": {}}},
         "walk": {}, "said": {}, "tick": 0}
g = hunt(t, 1, us, ["A1.5", "A1.6", "A1.7"], f3=False)
check("F3 already gangs on him: FE1 does not hunt", not t._fe1h["hunt"], g)

# --- 4. switch in the tactician --------------------------------------------------------------------------------------
print("--- 4. switch")
full = fight + riders + [unit("A1.1", 0, -80), unit("E1.1", 200, 260, men=50)]
t = tactician()
T.FE1_ON = False
for n in range(1, 4):
    t.step(scene(n, copy.deepcopy(full)))
off_ok = t.__dict__.get("fe1") is None and not t.__dict__.get("_fe1h")
T.FE1_ON = True
t = tactician()
for n in range(1, 4):
    t.step(scene(n, copy.deepcopy(full)))
check("switch off: no filter and no hunt; on: tac.fe1 is set every tick", off_ok and t.fe1 is not None
      and not t.__dict__.get("fe1_broken") and not t.__dict__.get("fe1h_broken"))

print("RESULT fe1: %s (%d errors)" % ("OK" if not fails else "FAIL: " + ", ".join(fails), len(fails)))
raise SystemExit(len(fails))
