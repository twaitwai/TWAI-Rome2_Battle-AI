"""test_twai_missfix_1412.py - owner game test 20261214_005304 (field battle): (1) missile foot has no skirmish mode
(twai_skirmfoot.SK2_FOOT_OFF_ON, decided at the SK2 gate; missile cavalry SK1/SV1 untouched); (2) a missile unit
without ammunition hammers into the side or back of a bound enemy (twai_churnfix.FX1_DRY_HAMMER_ON, hook in
Tactician.missile_groups before the no ammunition spot), frontal only on an enemy it beats (twai_gangpower.strength).
Final writer per unit and tick = the name of the group in t.last_groups (after every later pass of Tactician.step).
Start: python twai_dev\\tests\\test_twai_missfix_1412.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_churnfix as FXC
import twai_skirmfoot as SKF
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.7": ("3c_Aux_Armenian_Archers", "ranged"),
         "A1.10": ("3c_Aux_Archers", "ranged"), "A1.11": ("3c_Aux_Armenian_Archers", "ranged"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.2": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}


def unit(uid, x, z, men=150, ammo=None):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": ammo, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos, men=None, ammo=None):
    men, ammo = men or {}, ammo or {}
    us = [unit(k, x, z, men.get(k, 150), ammo.get(k)) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "caps": ["skirmish"]}


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.7": "missile", "A1.10": "missile",
               "A1.11": "missile"}
    t.phase = "engage"
    t.phase_since = 0
    t.game_dir = None
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def final(t, uid):
    return next((g for g in t.last_groups if uid in g["units"]), None)


def run(P, ammo, ticks=(0,), logs=None, men=None, t=None):
    t = t or tactician(logs)
    for k in ticks:
        t.step(scene(k, P, ammo=ammo, men=men))
    return t


print("--- 1. skirmish mode of missile foot")
P = {"A1.1": (0, -120), "A1.2": (-20, -40), "A1.3": (20, -40), "A1.7": (0, -70), "E1.1": (0, 250)}
logs = []
t = run(P, {"A1.7": 30}, ticks=range(0, 4), logs=logs)
check("SK2 on: no skirmish set in a field battle (st sk2_skirm empty)", not t.__dict__.get("_sk2", {}).get("on"))
check("SK2 gate names the owner decision", "owner 14.12." in str(SKF.gate(t, scene(5, P)) or ""))
check("no 'SK2: ... skirmishes' log line", not any("SK2:" in l and "skirmishes" in l for l in logs), logs[-3:])
check("holds() false for the archer", not SKF.holds(t, "A1.7"))
SKF.SK2_FOOT_OFF_ON = False
logs = []
t = run(P, {"A1.7": 30}, ticks=range(0, 4), logs=logs)
check("switch off = old SK2: the archer skirmishes again", SKF.holds(t, "A1.7")
      and any("SK2:" in l and "skirmishes" in l for l in logs), logs[-3:])
SKF.SK2_FOOT_OFF_ON = True
import twai_skirmcav as SK
check("missile cavalry SK1 code untouched by the switch (SK1_ON stays)", SK.SK1_ON is True)
check("SK1 foot_job never takes a rider (missile cavalry path is separate)",
      SK.foot_job({"id": "X", "kind": "cav"}, {}, {"sk2_skirm": {"X": "x"}}) is False)

print("--- 2. dry missile unit: back or side attack on a bound enemy")
# E1.1 is in melee with A1.2 (within 35 m); the dry archer A1.7 stands behind the line
P = {"A1.1": (0, -120), "A1.2": (0, 0), "A1.3": (60, -40), "A1.7": (-40, -60), "E1.1": (0, 20), "E1.2": (400, 400)}
logs = []
t = run(P, {"A1.7": 0}, logs=logs)
g = final(t, "A1.7")
check("dry archer gets a flank job on the bound E1.1", g and g["task"] == "attack" and g.get("target") == "E1.1", g)
check("... attack_from flank (side or back, never frontal)", g and g.get("attack_from") == "flank", g)
check("final writer is the Flank group (not the no ammunition spot)", g and g["name"].startswith("Flank "), g)
check("log line FX1 names the job", any("FX1: A1.7 has no ammunition and falls into the side" in l for l in logs), logs[-4:])
for k in range(1, 6):
    t.step(scene(k, P, ammo={"A1.7": 0}))
    g = final(t, "A1.7")
    check("tick %d: the job holds, same target and writer (no churn)" % k,
          g and g["name"].startswith("Flank ") and g.get("target") == "E1.1", g)
FXC.FX1_DRY_HAMMER_ON = False
t = run(P, {"A1.7": 0})
g = final(t, "A1.7")
check("switch off: the dry archer goes to the no ammunition spot as before",
      g and g["name"].startswith("no ammunition") and g["task"] == "move", g)
FXC.FX1_DRY_HAMMER_ON = True
P2 = {"A1.1": (0, -120), "A1.2": (0, 0), "A1.3": (60, -40), "A1.7": (-40, -60), "E1.2": (400, 400)}
t = run(P2, {"A1.7": 0})
g = final(t, "A1.7")
check("no bound enemy and no free enemy near: old no ammunition spot", g and g["name"].startswith("no ammunition"), g)
g = final(run(P, {"A1.7": 30}), "A1.7")
check("ammunition left: no dry job, the unit shoots (no Flank group, no no-ammunition spot)",
      not (g and (g["name"].startswith("Flank ") or g["name"].startswith("no ammunition"))), g)

print("--- 3. frontal only on a weaker free enemy")
P3 = {"A1.1": (0, -120), "A1.2": (-200, -40), "A1.3": (200, -40), "A1.7": (0, -60), "E1.1": (0, 30)}
t = run(P3, {"A1.7": 0})
g = final(t, "A1.7")
check("free stronger enemy 90 m away: no attack, old spot", g and g["name"].startswith("no ammunition"), g)
import twai_gangpower as GP
orig = GP.strength
GP.strength = lambda tac, u, e, helpers=(): 2.0
t = run(P3, {"A1.7": 0})
g = final(t, "A1.7")
check("the unit beats the free enemy (strength 2.0): frontal attack, no attack_from",
      g and g["task"] == "attack" and g.get("target") == "E1.1" and "attack_from" not in g, g)
GP.strength = lambda tac, u, e, helpers=(): 1.0
t = run(P3, {"A1.7": 0})
g = final(t, "A1.7")
check("even (strength 1.0): no frontal attack", g and g["name"].startswith("no ammunition"), g)
GP.strength = lambda tac, u, e, helpers=(): 0.5
P4 = dict(P, **{"E1.2": (-40, 10)})   # a free enemy 70 m from the archer, the bound E1.1 as before
t = run(P4, {"A1.7": 0})
g = final(t, "A1.7")
GP.strength = orig
check("bound enemy but a stronger free enemy near: keeps its spot, no job",
      g and g["name"].startswith("no ammunition"), g)
GP.strength = lambda tac, u, e, helpers=(): 2.0
t = run(P4, {"A1.7": 0})
g = final(t, "A1.7")
GP.strength = orig
check("bound enemy and a weaker free enemy near: the side job on the bound one comes first",
      g and g["name"].startswith("Flank ") and g.get("target") == "E1.1" and g.get("attack_from") == "flank", g)
FXC.FX1_DRY_FRONT_R = 1.0

if fails:
    print("RESULT missfix_1412: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT missfix_1412: OK (0 errors)")
