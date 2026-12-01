"""test_twai_uf1.py - UF1: under missile fire the defence ends when several units without testudo are hit
(twai_underfire.py, hook at the top of Tactician.update_phase). Synthetic situations (types from twai_units.json).
Start: python test_twai_uf1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_underfire as UF
import twai_defwait as DW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PLAIN = "Aux_Ita_Socii_Extraordinarii"
TESTU = "3c_Gal_Cohors"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PLAIN, "inf"), "A1.3": (PLAIN, "inf"), "A1.4": (PLAIN, "inf"),
         "A1.5": (TESTU, "inf"), "E1.1": (PLAIN, "inf"), "E1.2": ("3c_Aux_Armenian_Archers", "ranged")}


def unit(uid, x, z):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


POS = {"A1.1": (0, -40), "A1.2": (-30, 0), "A1.3": (0, 0), "A1.4": (30, 0), "A1.5": (60, 0),
       "E1.1": (-30, 400), "E1.2": (0, 420)}


def scene(tick, fire=(), pos=None, routing=(), near=None):
    us = [unit(k, x, z) for k, (x, z) in (pos or POS).items()]
    for u in us:
        u["under_fire"] = u["id"] in fire
        u["routing"] = u["id"] in routing
    if near:   # an enemy foot unit right on top of this own unit
        e = [x for x in us if x["id"] == "E1.1"][0]
        o = [x for x in us if x["id"] == near][0]
        e["x"], e["z"] = o["x"] + 5, o["z"] + 5
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(ai="attacker", kind="field", posture="defend", intent="Default plan: form a line, hold.", logs=None,
              phase="hold"):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 30.0), (0.0, 330.0)
    t.plan = {"intent": intent, "posture": posture}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": kind, "ai": ai} if ai or kind else None
    t.power = lambda u: (0.05 if u["side"] == "A" else 1.0)   # ratio far under 1: the DW1 re-check stays quiet
    return t


def tick(t, st):
    line1 = [u for u in t.own(st) if u["id"] in ("A1.2", "A1.3", "A1.4", "A1.5")]
    foes = t.foes(st)
    front = t.front_dist(line1, foes, t.axes()[0])
    t.update_phase(st, line1, foes, front, {})


def run(t, fire, secs, start=10, **kw):
    for k in range(secs):
        tick(t, scene(start + k, fire=fire, **kw))
    return start + secs


def went(t):
    return t.posture() == "attack" and t.phase == "advance"


print("--- 0. data: the json knows the shield abilities again")
check("plain unit has no shield ability, Cohors has one", not UF.has_shield(t0 := tactician(), unit("A1.2", 0, 0))
      and UF.has_shield(t0, unit("A1.5", 0, 0)))

print("--- 1. counting")
L = []
t = tactician(logs=L)
run(t, ("A1.2", "A1.3"), 15)
check("2 units without testudo, 15 s under fire: attack, advance", went(t), (t.posture(), t.phase))
check("log line names the units", any("UF1: 2 units without testudo under fire for 15 s (A1.2, A1.3)" in s for s in L), L)
t = tactician()
run(t, ("A1.2",), 30)
check("1 unit only: no attack", not went(t))
t = tactician()
run(t, ("A1.2", "A1.3"), 14)
check("14 s: no attack", not went(t))
t = tactician()
k = run(t, ("A1.2", "A1.3"), 7)
k = run(t, (), 3, start=k)
k = run(t, ("A1.2", "A1.3"), 8, start=k)
check("short gap tolerated (7 + gap 3 + 8 = 15 s hit in 18 s)", went(t))
t = tactician()
k = run(t, ("A1.2", "A1.3"), 7)
k = run(t, (), 25, start=k)
run(t, ("A1.2", "A1.3"), 7, start=k)
check("old hits leave the window: no attack", not went(t))
t = tactician()
run(t, ("A1.2", "A1.5"), 30)
check("one plain plus one testudo unit: no attack", not went(t))
t = tactician()
run(t, ("A1.5",), 30)
check("testudo unit alone: no attack", not went(t))
t = tactician(logs=(L2 := []))
run(t, ("A1.5",), 20)
check("testudo unit: information line once", sum("A1.5 under fire, has testudo" in s for s in L2) == 1, L2)
t = tactician()
run(t, ("A1.1", "A1.2"), 30)
check("general does not count", not went(t))
t = tactician()
run(t, ("A1.2", "A1.3"), 30, near="A1.3")
check("unit in melee does not count", not went(t))
t = tactician()
k = run(t, ("A1.2", "A1.3"), 14)
tick(t, scene(k, fire=("A1.2", "A1.3"), routing=("A1.3",)))
check("routing unit does not count", not went(t))

print("--- 2. posture, side, plan, phase")
t = tactician(posture="attack", phase="advance")
run(t, ("A1.2", "A1.3"), 20)
check("posture attack untouched", t.posture() == "attack" and not t.__dict__.get("_uf1"))
t = tactician(ai="defender")
tick(t, scene(200))
check("battle defender: DW1 waits without UF1 (no attack)", t.posture() == "defend")
t = tactician(ai="defender")
run(t, ("A1.2", "A1.3"), 15, start=200)
check("battle defender: UF1 overrides the DW1 wait", went(t))
t = tactician(ai="attacker", intent="Claude: hold the hill and shoot")
run(t, ("A1.2", "A1.3"), 15)
check("Claude defend plan also switched", went(t))
t = tactician(phase="form")
run(t, ("A1.2", "A1.3"), 15)
check("phase form: switched too", went(t))
t = tactician(phase="engage")
run(t, ("A1.2", "A1.3"), 20)
check("phase engage: nothing changes", t.phase == "engage" and t.posture() == "defend")

print("--- 3. once, siege, switch")
L = []
t = tactician(logs=L)
k = run(t, ("A1.2", "A1.3"), 15)
t.plan["posture"] = "defend"
t.phase = "hold"
run(t, ("A1.2", "A1.3"), 20, start=k)
check("once per battle", sum("UF1:" in s and "becomes attack" in s for s in L) == 1 and t.posture() == "defend", L)
t = tactician(kind="siege")
run(t, ("A1.2", "A1.3"), 20)
check("siege kind: unchanged", not went(t))
UF.UF1_ON = False
t = tactician()
run(t, ("A1.2", "A1.3"), 20)
UF.UF1_ON = True
check("switch off: old behaviour (no attack)", not went(t) and not t.__dict__.get("_uf1"))

print("%d checks failed" % len(fails) if fails else "all checks passed")
raise SystemExit(len(fails))
