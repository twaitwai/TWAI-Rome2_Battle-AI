"""test_twai_pa1t.py - PA1T (owner 19.12.): in villages, towns and forts own units walk through own units that are not in
melee (twai_patharound.town_pass, st["vil1"] / st["fort1"]); in the field and with the switch off own units still block.
Synthetic states (positions in metres). Start: python twai_dev/tests/test_twai_pa1t.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys

import twai_exec as X
import twai_patharound as PA
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # old walk-round scenes (as test_twai_pa1)

PA.PA1_CROSS_M = 0.0   # own units block by the field rules (no 90 m crossing), so only PA1T can let them through
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, width=40.0):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 120, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False,
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, us, extra):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True,
          "phase": "battle"}
    st.update(extra)
    return st


def run(extra, mk, ticks=(1,)):
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": [GM]}, scene(ticks[0], mk(ticks[0]), extra))
    o = None
    for t in ticks:
        o = ex.step(scene(t, mk(t), extra))
    return o, ex


def is_slot(o, x=0.0, z=300.0):
    return o[0] == "move" and abs(o[1] - x) < 1 and abs(o[2] - z) < 1


GM = {"name": "M A1.2", "units": ["A1.2"], "task": "move", "shape": "free", "run": False,
      "positions": [{"unit": "A1.2", "x": 0.0, "z": 300.0}], "to": [0.0, 300.0]}
QUIET = lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.11", "ranged", 0, 150), unit("E1.1", "inf", 0, 600)]   # noqa: E731
MELEE = lambda t: [unit("A1.2", "inf", 0, 0), unit("A1.11", "inf", 0, 150), unit("E1.4", "inf", 12, 160),   # noqa: E731
                   unit("E1.1", "inf", 0, 600)]

fo, fex = run({}, QUIET)
check("01 field: the mover still goes round the own unit (unchanged)", fo["A1.2"][0] == "move" and not is_slot(fo["A1.2"])
      and fex.status["A1.2"].startswith("PA1: goes round A1.11 (own)"), (fo["A1.2"], fex.status.get("A1.2")))
vo, vex = run({"vil1": True}, QUIET)
check("02 village (game test 20261219_101944): straight through the own missile unit to the slot", is_slot(vo["A1.2"]),
      (vo["A1.2"], vex.status.get("A1.2")))
ko, _ = run({"fort1": True}, QUIET)
check("03 fort: straight through the own unit as well", is_slot(ko["A1.2"]), ko["A1.2"])
mo, mex = run({"vil1": True}, MELEE)
check("04 village, the own unit is in melee (enemy within 25 m): it still blocks, the mover goes round",
      not is_slot(mo["A1.2"]), (mo["A1.2"], mex.status.get("A1.2")))
PA.PA1_TOWN_ON = False
so, _ = run({"vil1": True}, QUIET)
PA.PA1_TOWN_ON = True
check("05 switch off: the village is like the field again (goes round)", not is_slot(so["A1.2"]), so["A1.2"])
ENEMY = lambda t: [unit("A1.2", "inf", 0, 0), unit("E1.5", "inf", 0, 150), unit("E1.1", "inf", 0, 600)]   # noqa: E731
eo, eex = run({"vil1": True}, ENEMY)
check("06 village: an enemy block on the way is still gone round", not is_slot(eo["A1.2"]), (eo["A1.2"], eex.status.get("A1.2")))
bl = [{"id": "A1.3", "own": True, "x": 0.0, "z": 0.0}, {"id": "E1.2", "own": False, "x": 30.0, "z": 0.0}]
check("07 town_pass: no flag -> False; vil1 and enemy 30 m away -> True; enemy 20 m away -> False",
      PA.town_pass({}, bl[0], bl) is False and PA.town_pass({"vil1": True}, bl[0], bl) is True
      and PA.town_pass({"vil1": True}, bl[0], [bl[0], dict(bl[1], x=20.0)]) is False)

print("\nRESULT pa1t: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", 7, len(fails)))
sys.exit(len(fails))
