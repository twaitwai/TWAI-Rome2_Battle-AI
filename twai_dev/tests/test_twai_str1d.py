"""test_twai_str1d.py - STR1 fix 09.12.: the rider weight of the q reference is the rider share of the real opposing
army (steps of 0.1, cache key per weight); db-only callers keep the 0.5 fallback. Start: python twai_dev\tests\test_twai_str1d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_strength as S
import twai_tactics as T
S.STR1_REAL_REF_ON = True   # the module default is off since 09.12.; this test checks the feature itself

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def pick(role, kind=None):
    ts = sorted((S.q(DB, k, 0, 1.0) / max(S.q(DB, k, 0, 0.0), 1e-9), k) for k, d in DB.data.items()
                if d.get("role") == role and "melee_attack" in d and d.get("cost") and d.get("men"))
    return ts[-1][1]


def unit(uid, typ, men, kind="inf"):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": 0.0, "z": 0.0, "bearing": 0.0, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": False, "hidden": False}


def tac():
    return T.Tactician(DB, log=lambda *a: None)


K0 = S.k_role(DB, "spear_inf")
SP = pick("spear_inf")
INF = pick("melee_inf")
CAV = pick("shock_cav")
d = DB.get(SP)
men = d["men"]


def vc(tc, typ=SP):
    u = unit("A1", typ, DB.get(typ)["men"])
    return S.unit_value(tc, u) / DB.get(typ)["cost"]


def army(foe_units):
    st = {"tick": 1, "units": [unit("A1", SP, men)] + foe_units}
    t = tac()
    S.update(t, st)
    return t


# no riders on the enemy side: weight 0
t0 = army([unit("E1", INF, 100)])
check("no enemy riders: shares E=0", t0.__dict__["_str1_riders"]["E"] == 0.0, t0.__dict__["_str1_riders"])
check("weight 0 for an own unit", S.ref_weight(t0, unit("A1", SP, men)) == 0.0)
t1 = army([unit("E1", CAV, 100, "cav")])
check("all riders: weight 1", S.ref_weight(t1, unit("A1", SP, men)) == 1.0)
t5 = army([unit("E1", CAV, 100, "cav"), unit("E2", INF, 100)])
check("half riders: weight 0.5", S.ref_weight(t5, unit("A1", SP, men)) == 0.5)
# STR1 fix 09.12.: fitted combat model (owner): every foot type loses per man against the stronger rider reference, so
# the spear is measured against a sword type: its value relative to the sword rises with the rider share.
SW = "Ven_Swords" if DB.get("Ven_Swords") else INF
rel = [vc(t, SP) / vc(t, SW) for t in (t0, t5, t1)]
check("spear value / sword value: no riders < half < all riders", rel[0] < rel[1] < rel[2], rel)
tfb = tac()
check("db-only (no army): fallback weight 0.5", S.ref_weight(tfb, unit("A1", SP, men)) == S.REF_CAV_W == 0.5)
check("q default = q at 0.5", S.q(DB, SP, 0) == S.q(DB, SP, 0, 0.5))
check("q differs per weight", S.q(DB, SP, 0, 0.0) != S.q(DB, SP, 0, 1.0))
c = S._state(DB)
check("cache keyed by (type, level, weight)", (SP, 0, 0.0) in c["q"] and (SP, 0, 1.0) in c["q"])
check("weight rounds to 0.1", S.q(DB, SP, 0, 0.33) == S.q(DB, SP, 0, 0.3))
# enemy unit uses our share
st = {"tick": 1, "units": [unit("A1", CAV, 100, "cav"), unit("E1", SP, men)]}
te = tac()
S.update(te, st)
check("enemy unit rated against our riders", S.ref_weight(te, unit("E1", SP, men)) == 1.0)
# routing and ships do not count
r = unit("E2", CAV, 500, "cav")
r["routing"] = True
sh = unit("E3", CAV, 500, "ship")
t6 = army([unit("E1", INF, 100), r, sh])
check("routing and ship units ignored", t6.__dict__["_str1_riders"]["E"] == 0.0)
# switch off
S.STR1_REAL_REF_ON = False
check("switch off: fallback weight", S.ref_weight(t1, unit("A1", SP, men)) == 0.5)
S.STR1_REAL_REF_ON = True


class Stub(object):
    db = DB


check("ratio_power: stub without power", S.ratio_power(Stub(), unit("A1", SP, 77)) == 77)
g0 = S.STR1_GLOBAL_ON
S.STR1_GLOBAL_ON = True
check("ratio_power global on, stub without power", S.ratio_power(Stub(), unit("A1", SP, 77)) == 77)
S.STR1_GLOBAL_ON = g0
check("K_role scale unchanged by weights", S.k_role(DB, "spear_inf") == K0)
check("global switch on (STR1b, owner 09.12.)", S.STR1_GLOBAL_ON is True)
print("RESULT %d fails" % len(fails))
raise SystemExit(len(fails))
