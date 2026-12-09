"""test_twai_str1c.py - STR1 fix 09.12.: the places that bypassed Tactician.power (verdict _vpm, face/flank strength, siege
burn ratio, endgame, hopeless, village/fort/square help, banner, relief score) read ratio_power: men with the global
switch off, tac.power (stats) with it on. Start: python twai_dev\tests\test_twai_str1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_faceflank as FF
import twai_strength as S
import twai_tactics as T
import twai_verdict as VD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
GLOBAL0, ON0 = S.STR1_GLOBAL_ON, S.STR1_ON
T.H1_ON = False


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def pick(role, frac):
    ts = sorted((S.q(DB, k), k) for k, d in DB.data.items() if d.get("role") == role and "melee_attack" in d
                and d.get("cost") and d.get("men"))
    return ts[min(len(ts) - 1, int(frac * len(ts)))][1]


def unit(uid, typ, men):
    return {"id": uid, "side": uid[0], "type": typ, "kind": "inf", "x": 0.0, "z": 0.0, "bearing": 0.0, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": False, "hidden": False}


def tac():
    return T.Tactician(DB, log=lambda *a: None)


LO, HI = pick("melee_inf", 0.05), pick("melee_inf", 0.95)
t = tac()
a, b = unit("A1.2", LO, 100), unit("E1.2", HI, 100)

S.STR1_GLOBAL_ON = False
check("ratio_power off: men", S.ratio_power(t, a) == 100)
check("ratio_power off without men key", S.ratio_power(t, {"type": LO}) == 0)
v_off = VD.Verdict._vpm(t, a)
d = DB.get(LO)
check("verdict vpm off: cost per man", abs(v_off - d["cost"] / float(d["men"])) < 1e-9, v_off)
s_off = FF.strength(t, b, a)
cb, ca = DB.get(HI)["cost"] * min(1.0, 100.0 / DB.get(HI)["men"]), d["cost"] * min(1.0, 100.0 / d["men"])
check("faceflank off: sqrt of the cost ratio", abs(s_off - max(0.6, min(1.6, math.sqrt(cb / float(ca))))) < 1e-9, s_off)

S.STR1_GLOBAL_ON = True
pa = t.power(a)
check("ratio_power on: tac.power", S.ratio_power(t, a) == pa and pa != 100)
check("verdict vpm on: power per man", abs(VD.Verdict._vpm(t, a) - pa / 100.0) < 1e-9)
sa = FF.strength(t, b, a)
check("faceflank on: sqrt of the power ratio", abs(sa - max(0.6, min(1.6, math.sqrt(t.power(b) / pa)))) < 1e-9, sa)
check("faceflank on: clamped", 0.6 <= sa <= 1.6)
check("faceflank on: zero power gives 1.0", FF.strength(t, unit("E1.3", HI, 0), a) == 1.0)
S.STR1_ON = False
check("STR1_ON off: global switch alone does nothing", S.ratio_power(t, a) == 100)
S.STR1_ON = ON0

# the stats ratio differs from the men ratio: strong few against weak many
few, many = [unit("A1.3", HI, 40)], [unit("E1.3", LO, 100)]
S.STR1_GLOBAL_ON = False
check("men ratio: few below many", sum(S.ratio_power(t, u) for u in few) < sum(S.ratio_power(t, u) for u in many))
S.STR1_GLOBAL_ON = True
pf, pm = sum(S.ratio_power(t, u) for u in few), sum(S.ratio_power(t, u) for u in many)
check("stats ratio computed per unit", abs(pf - t.power(few[0])) < 1e-9 and abs(pm - t.power(many[0])) < 1e-9)

# the call sites read ratio_power (one-line hooks)
code = {}
for f in ("twai_siege", "twai_tactics", "twai_village", "twai_fort", "twai_vilsquare", "twai_genabil", "twai_relief2"):
    code[f] = open(os.path.join(MOD_CODE, f + ".py"), encoding="utf-8").read()
check("siege burn_step uses ratio_power", "STR1M.ratio_power(tac, e) for e in fl" in code["twai_siege"])
check("hopeless uses ratio_power", "own_men = sum(STR.ratio_power(self, u) for u in own)" in code["twai_tactics"])
check("endgame uses ratio_power", "foe_men = sum(STR.ratio_power(self, e) for e in foes)   # STR1 fix" in code["twai_tactics"])
check("village, fort, square help use ratio_power", all("ratio_power" in code[f] for f in ("twai_village", "twai_fort", "twai_vilsquare")))
check("banner and relief score use ratio_power", "ratio_power" in code["twai_genabil"] and "ratio_power" in code["twai_relief2"])

# endgame with real Tactician: own 30 weak men vs his 100 strong, general with 100 men
S.STR1_GLOBAL_ON = False
t2 = tac()
t2.endgame = None
t2.own = lambda st: st["own"]
t2.aggression = lambda: 50
t2.ask = lambda *a: None
g = unit("A1.1", LO, 50)
st = {"own": [g, unit("A1.5", LO, 10)]}
t2.update_endgame(st, g, [unit("E1.5", LO, 100)])
check("endgame off: 10 men vs 100 gives an endgame mode", bool(t2.endgame))
S.STR1_GLOBAL_ON = True
t2.endgame = None
t2.update_endgame({"own": [g, unit("A1.5", HI, 90)]}, g, [unit("E1.5", LO, 100)])
check("endgame on: strong own unit blocks the mode", not t2.endgame)

S.STR1_GLOBAL_ON = GLOBAL0
check("global switch default on (STR1b, owner 09.12.)", S.STR1_GLOBAL_ON is True)
print("RESULT %d: %s" % (len(fails), "OK" if not fails else "FAIL"))
raise SystemExit(len(fails))
