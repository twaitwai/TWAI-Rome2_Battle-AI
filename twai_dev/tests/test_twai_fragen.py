"""test_twai_fragen.py - when is Claude asked (twai_tactics.want_claude, state 2026-11-05 23:45)."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys
import twai_tactics as T
import os
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
T.CLAUDE_OBJECTIVES = False   # Z13z7: this test checks the old ask pace and directive lengths

db = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = 0
def check(name, ok):
    global fails
    print(("PASS  " if ok else "FAIL  ") + name)
    fails += 0 if ok else 1

def unit(uid, side, typ, x, z, men=120):
    return {"id": uid, "side": side, "type": typ, "x": float(x), "z": float(z), "bearing": 0.0, "men": men,
            "routing": False, "moving": False, "kind": "inf", "ammo": None, "range": None, "width": 40.0,
            "speed": 3.0, "walk": 1.5, "general": False, "start": 120, "under_fire": False, "ctl": True,
            "hidden": False, "visible": True, "idle": False}

def state(tick, foe_z=700, men=120):
    u = [unit("A1.1", "A", "Rom_General", 0, -300), unit("A1.2", "A", "Rom_Hastati", 0, -260, men),
         unit("E1.1", "E", "Gal_Axemen", 0, foe_z), unit("E1.2", "E", "Gal_Axemen", 40, foe_z)]
    return {"tick": tick, "units": u, "by_id": {x["id"]: x for x in u}}

t = T.Tactician(db, log=lambda s: None)
st = state(0)
t.step(st, {})
w, why = t.want_claude(0, st)
check("battle start asks", w and why == ["Battle start"])
t.asked(0, st)
t.ask_reasons = []
check("5 s later nothing", not t.want_claude(5, state(5))[0])
check("no change, 60 s: no question", not t.want_claude(60, state(60))[0])
check("review after 75 s", t.want_claude(76, state(76))[0])
# enemy walks 100 m nearer: moved + band stays far (600 m)
w, why = t.want_claude(25, state(25, foe_z=600))
check("enemy moved 100 m after 25 s asks (%s)" % why, w and why[0].startswith("Enemy moved"))
# distance band change
w, why = t.want_claude(25, state(25, foe_z=100))
check("band change asks (%s)" % why, w and any("Distance" in x for x in why))
# losses: 5 men are not enough, 30 men are
check("5 men lost: no question", not t.want_claude(25, state(25, men=115))[0])
w, why = t.want_claude(25, state(25, men=90))
check("30 men lost asks (%s)" % why, w and why[0].startswith("Losses"))
# calm: three 'plan stays' answers in a row stretch the small-change gap
t.set_plan({"intent": "x", "keep_plan": True, "directives": []}, st)
t.set_plan({"intent": "x", "keep_plan": True, "directives": []}, st)
t.set_plan({"intent": "x", "keep_plan": True, "directives": []}, st)
check("calm 3 counted", t.calm == 3)
check("calm: 25 s after, enemy moved 100 m: still no question", not t.want_claude(25, state(25, foe_z=600))[0])
check("calm: 85 s after: question", t.want_claude(85, state(85, foe_z=600))[0])
t.set_plan({"intent": "x", "keep_plan": True, "directives": [{"unit": "A1.2", "action": "hold"}]}, st)
check("a directive resets calm", t.calm == 0)
# events always at once
t.asked(100, st)
t.ask("two units of the first line routed or destroyed")
check("event after 8 s asks", t.want_claude(108, state(108))[0])
print("\nall checks passed" if not fails else "\n%d FAILED" % fails)
sys.exit(1 if fails else 0)
