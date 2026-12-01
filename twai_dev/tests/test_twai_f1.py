"""test_twai_f1.py - F1: start posture by power ratio (twai_posture.py, hook in twai_startplan.start_text).
Synthetic situations (positions in metres, types from twai_units.json). Start: python test_twai_f1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_engineposture as PS
import twai_enemyview as VI
import twai_posture as PO
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
PS.PS1_ON = False   # pinned (PS1): F1 is tested against the old men based default plan, PS1 has its own test_twai_ps1.py


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.2": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}
POS = {"A1.1": (0, -80), "A1.2": (-30, 0), "A1.3": (30, 0), "E1.1": (-30, 300), "E1.2": (30, 300), "E1.3": (80, 320)}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(men=None, hide=()):
    men = men or {}
    us = [unit(k, x, z, men.get(k, 150)) for k, (x, z) in POS.items()]
    for u in us:
        if u["id"] in hide:
            u["visible"] = False
    return {"tick": 1, "phase": "deploy", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(power=None, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    if power is not None:   # fixed power per side: own unit power[0], enemy unit power[1]
        t.power = lambda u: power[0] if u["side"] == "A" else power[1]
    return t


print("--- 1. thresholds")
check("ratio 1.3 = attack", PO.pick(1.3) == "attack")
check("ratio 2.0 = attack", PO.pick(2.0) == "attack")
check("ratio 0.8 = defend", PO.pick(0.8) == "defend")
check("ratio 0.5 = defend", PO.pick(0.5) == "defend")
check("ratio 1.0 = left to Claude", PO.pick(1.0) is None)
check("ratio 1.29 and 0.81 = left to Claude", PO.pick(1.29) is None and PO.pick(0.81) is None)
check("no enemy power = no posture", PO.pick(None) is None)

print("--- 2. ratio = the FORCES numbers (tac.power, enemy also out of sight)")
t = tactician()
st = scene(hide=("E1.3",))
mine = sum(t.power(u) for u in t.own(st))
his = sum(t.power(e) for e in st["units"] if e["side"] == "E" and (not VI.VIS1_ON or __import__("twai_fullarmy").ARMY1_ON or e.get("visible") is not False))
check("ratio = own power sum / enemy power sum", abs(PO.ratio(t, st) - mine / his) < 1e-9, (PO.ratio(t, st), mine, his))
check("hidden enemy counts (VIS1: not when never seen)", len(PO.enemies(t, st)) == (2 if VI.VIS1_ON else 3))

print("--- 3. DEFAULT PLAN and the running default plan")
logs = []
t = tactician(power=(200.0, 100.0), logs=logs)   # 3 x 200 / 3 x 100 = 2.0
st = scene()
t.set_plan(None, st)
dp = t.default_plan(st)
check("strong army: posture attack", PO.apply(t, st, dp) == "attack" and dp["posture"] == "attack")
check("running default plan gets attack", t.posture() == "attack", t.plan.get("posture"))
check("F1 log line", any(str(l).startswith("F1: power ratio 2.00") for l in logs), logs[-2:])

t = tactician(power=(100.0, 200.0))   # 0.5: defend, even though the men are equal (men default would say attack)
st = scene()
t.set_plan(None, st)
check("men default says attack", t.posture() == "attack")
dp = t.default_plan(st)
PO.apply(t, st, dp)
check("weak army: defend in DEFAULT PLAN and running plan", dp["posture"] == "defend" and t.posture() == "defend")

t = tactician(power=(100.0, 100.0))   # 1.0: left to Claude
st = scene()
t.set_plan(None, st)
dp = t.default_plan(st)
before = (dp["posture"], t.plan["posture"])
check("even ratio: nothing changed", PO.apply(t, st, dp) is None and (dp["posture"], t.plan["posture"]) == before)

t = tactician(power=(100.0, 200.0))   # plan not set yet: F1 sets the default plan itself
st = scene()
PO.apply(t, st, t.default_plan(st))
check("no plan yet: default plan set with defend, roles there", t.posture() == "defend" and bool(t.roles))

print("--- 4. Claude's plan is never changed")
t = tactician(power=(100.0, 200.0))
st = scene()
t.set_plan({"intent": "Claude: crush the left", "posture": "attack"}, st)
dp = t.default_plan(st)
PO.apply(t, st, dp)
check("Claude's attack stays", t.posture() == "attack" and t.plan["intent"].startswith("Claude"))
check("DEFAULT PLAN line still shows the F1 posture", dp["posture"] == "defend")

print("--- 5. hook in start_text and the switch")
t = tactician(power=(100.0, 200.0))
st = scene()
t.set_plan(None, st)
out = SP.start_text(t, st)
dl = [l for l in out if l.startswith("DEFAULT PLAN")]
check("start_text DEFAULT PLAN says posture defend", bool(dl) and dl[0].endswith("posture defend."), dl)
PO.F1_ON = False
t = tactician(power=(100.0, 200.0))
st = scene()
t.set_plan(None, st)
out = SP.start_text(t, st)
dl = [l for l in out if l.startswith("DEFAULT PLAN")]
check("switch off: men default (attack) stays", bool(dl) and dl[0].endswith("posture attack.") and t.posture() == "attack", dl)
PO.F1_ON = True

print("%d checks failed" % len(fails))
raise SystemExit(len(fails))
