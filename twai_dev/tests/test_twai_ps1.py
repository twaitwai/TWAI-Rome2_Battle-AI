"""test_twai_ps1.py - PS1: without Claude the field posture follows the power ratio (twai_engineposture.py, hook in
Tactician.default_plan). Synthetic situations (types from twai_units.json). Start: python test_twai_ps1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_engineposture as PS
import twai_posture as PO
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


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
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(men=None, only_side=None):
    men = men or {}
    us = [unit(k, x, z, men.get(k, 150)) for k, (x, z) in POS.items() if only_side is None or k[0] in only_side]
    return {"tick": 1, "phase": "deploy", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(power=None, logs=None, kind=None):
    """power = (own sum, enemy sum): fixed so that the ratio is exact, e.g. (1, 1) for 1.0."""
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    if power is not None:
        own_n = 3   # A1.1 .. A1.3 of the scene
        t.power = lambda u: power[0] / own_n if u["side"] == "A" else power[1] / 3.0
    if kind:
        t.battle = {"kind": kind, "ai": "attacker"}
    return t


def default_posture(power, men=None, logs=None, kind=None):
    t = tactician(power, logs, kind)
    st = scene(men)
    return t.default_plan(st), t, st


print("--- 1. power ratio decides")
dp, t, st = default_posture((120.0, 100.0), men={"E1.1": 400, "E1.2": 400, "E1.3": 400})
check("ratio 1.2 attack while the men rule says defend", dp["posture"] == "attack")
dp, t, st = default_posture((95.0, 100.0), men={"A1.1": 400, "A1.2": 400, "A1.3": 400})
check("ratio 0.95 defend while the men rule says attack", dp["posture"] == "defend")
dp, t, st = default_posture((100.0, 100.0))
check("exactly 1.0 defend", dp["posture"] == "defend")
dp, t, st = default_posture((100.1, 100.0))
check("1.001 attack", dp["posture"] == "attack")
dp, t, st = default_posture((300.0, 100.0))
check("ratio 3.0 attack", dp["posture"] == "attack")
dp, t, st = default_posture((10.0, 100.0))
check("ratio 0.1 defend", dp["posture"] == "defend")
check("intent text follows the posture", "advance and attack" not in dp["intent"] and "halten" in dp["intent"])

print("--- 2. no enemy power keeps the old posture")
t = tactician((100.0, 100.0))
st = scene(only_side="A")
dp = t.default_plan(st)
check("no enemy at all: men rule posture (attack, men over 0.9 times 1)", dp["posture"] == "attack")
t = tactician((100.0, 0.0))
st = scene()
check("enemy power 0: old posture kept", PS.posture(t, st, "defend") == "defend" and PS.posture(t, st, "attack") == "attack")

print("--- 3. the men line is intact, switch off = old behaviour")
PS.PS1_ON = False
dp, t, st = default_posture((120.0, 100.0), men={"E1.1": 400, "E1.2": 400, "E1.3": 400})
check("switch off: men rule says defend", dp["posture"] == "defend")
dp, t, st = default_posture((95.0, 100.0), men={"A1.1": 400, "A1.2": 400, "A1.3": 400})
check("switch off: men rule says attack", dp["posture"] == "attack")
PS.PS1_ON = True

print("--- 4. log once per battle")
logs = []
t = tactician((120.0, 100.0), logs)
st = scene(men={"E1.1": 400, "E1.2": 400, "E1.3": 400})
for _ in range(5):
    t.default_plan(st)
ls = [l for l in logs if str(l).startswith("PS1:")]
check("one PS1 line for five default plans", len(ls) == 1, ls)
check("log text", ls and "power ratio 1.20" in ls[0] and "default posture attack" in ls[0] and "men rule said defend" in ls[0], ls)

print("--- 5. engine-only path: running plan is the default plan")
t = tactician((120.0, 100.0))
st = scene(men={"E1.1": 400, "E1.2": 400, "E1.3": 400})
t.set_plan(None, st)
check("set_plan(None) runs attack", t.posture() == "attack")
t = tactician((95.0, 100.0))
st = scene(men={"A1.1": 400, "A1.2": 400, "A1.3": 400})
t.set_plan(None, st)
check("set_plan(None) runs defend", t.posture() == "defend")

print("--- 6. F1 on top of PS1")
t = tactician((120.0, 100.0))
st = scene(men={"E1.1": 400, "E1.2": 400, "E1.3": 400})
t.set_plan(None, st)
dp = t.default_plan(st)
logs = []
t.log = logs.append
check("F1 band 0.8 to 1.3 keeps the PS1 posture", PO.apply(t, st, dp) is None and dp["posture"] == "attack"
      and t.posture() == "attack")
check("F1 band log line", any("posture left to Claude (default attack)" in str(l) for l in logs), logs)
t = tactician((200.0, 100.0))
st = scene()
t.set_plan(None, st)
dp = t.default_plan(st)
check("F1 at 2.0 still attack", PO.apply(t, st, dp) == "attack")
t = tactician((50.0, 100.0))
st = scene()
t.set_plan(None, st)
dp = t.default_plan(st)
check("F1 at 0.5 still defend", PO.apply(t, st, dp) == "defend" and t.posture() == "defend")

print("--- 7. Claude's plan untouched")
t = tactician((50.0, 100.0))
st = scene()
t.set_plan({"intent": "Claude: crush the left", "posture": "attack"}, st)
check("Claude's attack stays at ratio 0.5", t.posture() == "attack" and t.plan["intent"].startswith("Claude"))
t = tactician((300.0, 100.0))
st = scene()
t.set_plan({"intent": "Claude: hold", "posture": "defend"}, st)
check("Claude's defend stays at ratio 3.0", t.posture() == "defend")

print("--- 8. sieges and sea battles unchanged")
for kind in ("siege", "naval"):
    dp, t, st = default_posture((120.0, 100.0), men={"E1.1": 400, "E1.2": 400, "E1.3": 400}, kind=kind)
    check("%s: men rule kept (defend)" % kind, dp["posture"] == "defend")
    dp, t, st = default_posture((95.0, 100.0), men={"A1.1": 400, "A1.2": 400, "A1.3": 400}, kind=kind)
    check("%s: men rule kept (attack)" % kind, dp["posture"] == "attack")
dp, t, st = default_posture((120.0, 100.0), men={"E1.1": 400, "E1.2": 400, "E1.3": 400}, kind="field")
check("field kind: PS1 applies", dp["posture"] == "attack")
dp, t, st = default_posture((120.0, 100.0), men={"E1.1": 400, "E1.2": 400, "E1.3": 400}, kind="ambush")
check("ambush kind: PS1 applies", dp["posture"] == "attack")

print("--- 9. real power numbers")
t = T.Tactician(DB, log=lambda s: None)
st = scene()
r = PO.ratio(t, st)
dp = t.default_plan(st)
check("posture follows the real ratio %.2f" % r, dp["posture"] == ("attack" if r > 1.0 else "defend"))

print("\n%d failed" % len(fails))
raise SystemExit(len(fails))
