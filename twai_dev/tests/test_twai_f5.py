"""test_twai_f5.py: F5 + H3 merged, cavalry cycle and disengage, foot back to its line spot (twai_cavcycle.py, hooks in
Tactician.chaser_threat and Tactician.step before H2). Synthetic situations (positions in metres, types from
twai_units.json). H1 is a stub here (break scores and levels set by the test). Start: python test_twai_f5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_genplus as GNP
import twai_tactics as T
import twai_cavcycle as CC

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DB.data["F5_Test_Fast_Foot"] = {"role": "melee_inf", "speed_run": 9.0}    # synthetic: foot faster than any rider
fails = []
T.H1_ON = False          # the stub below stands in for tac.h1
T.F5_ON = True           # the package under test (also when the regression runs with the switch off in the file)


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("MERC_Sam_Hired_Riders", "cav"),
         "A1.6": ("AOR_44_Tarantine_Cav", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.4": ("GAR_Gre_Armed_Citizens", "inf"), "E1.5": ("Gre_Marine_Archers", "ranged"),
         "E1.6": ("F5_Test_Fast_Foot", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None, levels=None):
        self.scores, self.levels = scores or {}, levels or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(scores=None, levels=None, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.6": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores, levels)
    return t


def attack(uid, target):
    return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": target, "run": True,
            "on_target_lost": "nearest"}


def run(t, tick, us, groups):
    """One F5 pass on a copy of groups; returns {unit id: group}."""
    st = scene(tick, us)
    t.notes = {}
    gs = copy.deepcopy(groups)
    CC.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}


def foot():
    return [unit("A1.2", 0, 0), unit("A1.3", 60, -30)]


# --- 1. chasers: the 27 % finding (session 20261111_143422) ------------------------------------------------------
t = tactician()
rider, cit = unit("A1.5", 100, 20), unit("E1.2", 100, 70, bearing=180.0)    # foot 50 m away, facing the rider
T.F5_ON = False
check("27 % finding: the old rule makes slow foot that faces the rider a chaser", t.chaser_threat(cit, rider) is True)
T.F5_ON = True
check("F5: slow foot (4.0 vs 7.0 m/s) facing the rider and archers are no chasers",
      t.chaser_threat(cit, rider) is False and t.chaser_threat(unit("E1.5", 100, 70, bearing=180.0), rider) is False)
check("F5: enemy cavalry is always a chaser", t.chaser_threat(unit("E1.3", 100, 70), rider) is True)
check("F5: foot faster than the rider is a chaser", t.chaser_threat(unit("E1.6", 100, 70), rider) is True)

# --- 2. cycle: 15 s in contact, 80 m out, recharge ----------------------------------------------------------------
import twai_cavexit as CX   # pin (CX1, owner 01.12.): this out point crosses the own foot A1.3 (8 m off its centre),
CX.CX1_ON = False           # the "through units" exit CX1 replaces; the old bent point is checked with CX1 off
logs = []
t = tactician(logs=logs)
us = foot() + [unit("A1.5", 100, 20), unit("E1.2", 100, 35)]
grp = [attack("A1.5", "E1.2")]
for k in range(15):
    g = run(t, k, us, grp)
check("rider 14 s in contact still attacks", g["A1.5"]["task"] == "attack" and g["A1.5"]["target"] == "E1.2", g["A1.5"])
check("the executor cycle is off for the led rider (one clock)", g["A1.5"].get("cycle") is False, g["A1.5"])
g = run(t, 15, us, grp)
o = g["A1.5"]
check("after 15 s in contact: F5 out, a run", o["name"] == "F5 out A1.5" and o["task"] == "move" and o["run"], o)
to = tuple(o["to"])
check("out point 80 m from the rider, away from the enemy",
      abs(T.dist(to, (100, 20)) - 80) < 1 and T.dist(to, (100, 35)) > T.dist((100, 20), (100, 35)) + 50, to)
fc = T.centroid([(0, 0), (60, -30)])
check("out point bent toward the own foot", T.dist(to, fc) < T.dist((100, 20), fc) - 25 and to[0] < 70, to)
us2 = foot() + [unit("A1.5", 100, -10), unit("E1.2", 100, 35)]
g = run(t, 16, us2, grp)
check("the out phase keeps the same point", g["A1.5"]["name"] == "F5 out A1.5" and tuple(g["A1.5"]["to"]) == to, g["A1.5"])
us3 = foot() + [unit("A1.5", to[0], to[1]), unit("E1.2", 100, 35)]
g = run(t, 17, us3, grp)
check("out point reached: rides in again (normal attack, log)",
      g["A1.5"]["task"] == "attack" and any("rides in again" in x for x in logs), g["A1.5"])
t = tactician(scores={})
r = tactician(scores={"A1.5": 50})
s0 = foot() + [unit("A1.5", 100, -60), unit("E1.2", 100, 35)]        # rider 95 m back, enemy far: not in contact
s1 = foot() + [unit("A1.5", 100, 20), unit("E1.2", 100, 35)]
for k in range(3):
    gs = run(r, k, s1, grp)
    gt = run(t, k, s1, grp)
check("break score not given: no pull out after 2 s", gt["A1.5"]["task"] == "attack", gt["A1.5"])
r.h1.scores["A1.5"] = 60
gs = run(r, 3, s1, grp)
check("break score 60 after 3 s: pulls out at once", gs["A1.5"]["name"] == "F5 out A1.5" and
      r._f5["out"]["A1.5"]["why"] == "break", gs["A1.5"])
r.h1.scores["A1.5"] = 65
p = r._f5["out"]["A1.5"]["to"]
s2 = foot() + [unit("A1.5", p[0], p[1]), unit("E1.2", 100, 35)]
a = run(r, 5, s2, grp)
r.h1.scores["A1.5"] = 50
b = run(r, 6, s2, grp)
check("break pull out: rests out at score 65, rides in at 50", a["A1.5"]["name"] == "F5 out A1.5"
      and b["A1.5"]["task"] == "attack", (a["A1.5"], b["A1.5"]))

CX.CX1_ON = True
# --- 3. enemy cavalry: 40 m no back, 150 m closing pulls out early -------------------------------------------------
t = tactician()
us = foot() + [unit("A1.5", 100, 20), unit("E1.2", 100, 35), unit("E1.3", 130, 20)]   # lancers free, 30 m
for k in range(21):
    g = run(t, k, us, grp)
check("enemy cavalry within 40 m: stays in the melee after 20 s", g["A1.5"]["task"] == "attack", g["A1.5"])
t = tactician()
us = foot() + [unit("A1.5", 100, 20), unit("E1.2", 100, 35)]
for k in range(16):
    run(t, k, us, grp)
us = foot() + [unit("A1.5", 100, 0), unit("E1.2", 100, 35), unit("E1.3", 125, -10)]
GN1, GNP.GN1_ON = GNP.GN1_ON, False   # GN1 (owner 18.11.): the turn needs a forecast go there (test_twai_gn1.py)
g = run(t, 16, us, grp)
GNP.GN1_ON = GN1
check("enemy cavalry within 40 m while riding out: counter-charge", g["A1.5"]["task"] == "attack"
      and g["A1.5"]["target"] == "E1.3" and "A1.5" not in t._f5["out"], g["A1.5"])
lure = {"name": "Hammer A1.5", "units": ["A1.5"], "task": "move", "to": [100.0, -80.0], "shape": "free",
        "positions": [{"unit": "A1.5", "x": 100.0, "z": -80.0}], "run": True}
t = tactician()
us = foot() + [unit("A1.5", 100, 20), unit("E1.3", 100, 50)]
g1 = run(t, 1, us, [lure])
toward = dict(lure, to=[100.0, 60.0], positions=[{"unit": "A1.5", "x": 100.0, "z": 60.0}])
g2 = run(t, 2, us, [toward])
check("a lure away from a rider at 30 m becomes a counter-charge, a move toward it stays",
      g1["A1.5"]["task"] == "attack" and g1["A1.5"]["target"] == "E1.3" and g2["A1.5"]["task"] == "move", (g1, g2))
t = tactician()
us = foot() + [unit("A1.5", 100, 20), unit("E1.2", 100, 35), unit("E1.3", 100, 140)]
t.poshist["E1.3"] = [(4, 100.0, 166.0), (5, 100.0, 160.0), (8, 100.0, 148.0), (9, 100.0, 144.0), (10, 100.0, 140.0)]
for k in range(8, 11):
    g = run(t, k, us, grp)
sp = T.add((60, -30), T.norm(60 - 100, -30 - 140), 40.0)
o = g["A1.5"]
check("enemy rider closing at 120 m: early pull out behind the own spears A1.3",
      o["name"] == "F5 out A1.5" and T.dist(tuple(o["to"]), sp) < 1 and t._f5["out"]["A1.5"]["why"] == "cav", o)
t = tactician()
t.poshist["E1.3"] = [(4, 100.0, 140.0), (10, 100.0, 140.0)]
for k in range(8, 11):
    g = run(t, k, us, grp)
check("enemy rider at 120 m not closing: no early pull out", g["A1.5"]["task"] == "attack", g["A1.5"])

# --- 4. javelin cavalry and the general ----------------------------------------------------------------------------
t = tactician()
us = foot() + [unit("A1.6", 100, 20), unit("E1.2", 100, 35), unit("A1.1", -100, 20), unit("E1.4", -100, 35)]
gg = [attack("A1.6", "E1.2"), {"name": "General strike", "units": ["A1.1"], "task": "attack", "target": "E1.4",
                               "run": True, "on_target_lost": "nearest"}]
for k in range(16):
    g = run(t, k, us, gg)
check("javelin cavalry pulls out after 15 s too; the general is not led (H5)",
      g["A1.6"]["name"] == "F5 out A1.6" and g["A1.1"]["task"] == "attack" and "cycle" not in g["A1.1"], g)

# --- 5. foot: back to its line spot after its enemy broke -----------------------------------------------------------
logs = []
t = tactician(logs=logs)
far = {"name": "Pair A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.5", "run": True,
       "on_target_lost": "nearest"}
for k in range(5):
    run(t, k, [unit("A1.2", 0, 0), unit("E1.4", 0, 15), unit("E1.5", 0, 120)], [far])
run(t, 5, [unit("A1.2", 0, 8), unit("E1.4", 0, 23), unit("E1.5", 0, 120)], [far])
g = run(t, 6, [unit("A1.2", 0, 8), unit("E1.4", 0, 40, routing=True), unit("E1.5", 0, 120)], [far])
o = g["A1.2"]
check("foot whose enemy routs: the far attack becomes a walk back to its line spot",
      o["name"] == "F5 back A1.2" and tuple(o["to"]) == (0.0, 0.0) and o["run"] is False
      and o.get("engage_within_m") == 40 and any("goes back to its line spot" in x for x in logs), o)
t = tactician()
near_t = dict(far, target="E1.2")
for k in range(5):
    run(t, k, [unit("A1.2", 0, 0), unit("E1.4", 0, 15), unit("E1.2", 30, 10)], [near_t])
gn = run(t, 5, [unit("A1.2", 0, 0), unit("E1.4", 0, 40, routing=True), unit("E1.2", 30, 10)], [near_t])
t2 = tactician()
for k in range(5):
    run(t2, k, [unit("A1.2", 0, 0), unit("E1.4", 0, 15), unit("E1.5", 0, 120)], [far])
gs = run(t2, 5, [unit("A1.2", 0, 0), unit("E1.4", 0, 45), unit("E1.5", 0, 120)], [far])
check("foot: a new target within 40 m keeps its attack; an enemy that only stepped back: no walk back",
      gn["A1.2"]["task"] == "attack" and gs["A1.2"]["task"] == "attack", (gn["A1.2"], gs["A1.2"]))
t = tactician(levels={"E1.4": 5})
for k in range(5):
    run(t, k, [unit("A1.2", 0, 0), unit("E1.4", 0, 15), unit("E1.5", 0, 120)], [far])
a = run(t, 5, [unit("A1.2", 0, 0), unit("E1.4", 0, 45), unit("E1.5", 0, 120)], [far])
for k in range(6, 37):
    b = run(t, k, [unit("A1.2", 0, 0), unit("E1.4", 0, 45), unit("E1.5", 0, 120)], [far])
check("foot: an H1 level 5 enemy counts as broken; after 30 s the normal order is back",
      a["A1.2"]["name"] == "F5 back A1.2" and b["A1.2"]["task"] == "attack", (a["A1.2"], b["A1.2"]))

# --- 6. the hook in Tactician.step, switch on and off ---------------------------------------------------------------
def stepped(on):
    T.F5_ON = on
    t = tactician()
    t.roles = {"A1.2": "line1", "A1.3": "line1", "A1.5": "reserve"}
    for k in range(1, 18):
        t.step(scene(k, [unit("A1.2", 0, 0), unit("A1.3", 60, -30), unit("A1.5", 200, 20), unit("E1.2", 200, 35)]))
    T.F5_ON = True
    return {x: g for g in t.last_groups for x in g["units"]}


gon, goff = stepped(True), stepped(False)
check("Tactician.step: a rider 16 s in contact rides out with F5 on, not with the switch off",
      gon["A1.5"]["name"] == "F5 out A1.5" and not goff["A1.5"]["name"].startswith("F5"), (gon["A1.5"], goff["A1.5"]))

if fails:
    print("RESULT f5: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT f5: OK (0 errors)")
