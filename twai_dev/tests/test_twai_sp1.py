"""test_twai_sp1.py - SP1: cavalry charges in melee (no throwing on a rear or flank charge, F5 recharge, counter) and never
charges a spear or pike front (twai_spearguard.py, hooks in twai_tactics, twai_exec, twai_throwfirst). Synthetic states
(positions in metres, bearing 0 = facing +z). Start: python twai_dev/tests/test_twai_sp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_cavspear as CSP
import twai_exec as X
import twai_spearguard as SPG
import twai_tactics as T
import twai_throwfirst as TF

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, ammo=None, spear=False, bearing=0.0, routing=False, men=120):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": routing, "moving": False, "visible": True, "ammo": ammo,
            "general": False, "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": spear}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(extra or {})
    return st


def orders(on, groups, mk, ticks=(1,), extra=None):
    """Runs the executor over the ticks with SP1 on or off; mk(tick) -> units. Returns (last orders, executor)."""
    SPG.SP1_ON = on
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": groups}, scene(ticks[0], mk(ticks[0]), extra))
    o = None
    for t in ticks:
        o = ex.step(scene(t, mk(t), extra))
    SPG.SP1_ON = True
    return o, ex


def att(uid, tgt, **kw):
    g = {"name": "G " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "cycle": False}
    g.update(kw)
    return g


TF.PJ1_ON = True

# --- A. PJ1 conflict: a rear charge of javelin cavalry goes in melee; foot pila and kiting stay as they were
def mk_rear(t):
    return [unit("A1.4", "cav", 0, 30, ammo=300.0), unit("A1.2", "inf", 60, 30, ammo=120.0),
            unit("A1.5", "cav", -60, 120, ammo=300.0), unit("A1.6", "cav", 60, 120, ammo=300.0),
            unit("E1.1", "inf", 0, 60), unit("E1.2", "inf", 60, 60)]


GA = [att("A1.4", "E1.1", attack_from="rear"), att("A1.2", "E1.2", attack_from="flank"),
      att("A1.5", "E1.1", keep_range_m=80), att("A1.6", "E1.2")]
on, _ = orders(True, GA, mk_rear)
off, _ = orders(False, GA, mk_rear)
check("rear charge of javelin cavalry goes in melee (SP1 on)", on["A1.4"][:3] == ("attack", "E1.1", "melee"), on["A1.4"])
check("... and throws with SP1 off (the PJ1 conflict)", off["A1.4"][:3] == ("attack", "E1.1", "fire"), off["A1.4"])
check("pila foot with attack_from still throws first", on["A1.2"][:3] == ("attack", "E1.2", "fire"), on["A1.2"])
k = on["A1.5"]
check("kiting javelin cavalry (keep_range) is not made melee", not (k[0] == "attack" and k[2] == "melee"), k)
check("plain javelin cavalry attack still throws first", on["A1.6"][:3] == ("attack", "E1.2", "fire"), on["A1.6"])


# --- B. executor guard: spear front
def mk_front(dz, spear=True, routing=False, bearing=180.0, dx=0.0):
    return lambda t: [unit("A1.4", "cav", dx, 200 - dz), unit("A1.3", "inf", 0, -200),
                      unit("E1.1", "inf", 0, 200, spear=spear, bearing=bearing, routing=routing)]


GB = [att("A1.4", "E1.1")]
late = tuple(range(1, 48))   # past PATH_DETOUR_MAX_S
o_on, ex_on = orders(True, GB, mk_front(100), late)
o_off, _ = orders(False, GB, mk_front(100), late)
check("after the detour time: no charge into the spear front (move to the side)", o_on["A1.4"][0] == "move", o_on["A1.4"])
check("... SP1 off: straight attack after the detour time", o_off["A1.4"][0] == "attack", o_off["A1.4"])
p = o_on["A1.4"][1:3]
ang = math.degrees(math.acos(max(-1.0, min(1.0, (0 * (p[0] - 0) + -1 * (p[1] - 200)) / math.hypot(p[0], p[1] - 200)))))
check("the side point lies outside the front cone, the trace says why", ang >= SPG.SP1_FRONT_DEG and
      ex_on.status.get("A1.4", "").startswith("SP1: rides to the side"), (p, ang, ex_on.status.get("A1.4")))
o_on, _ = orders(True, GB, mk_front(35))
o_off, _ = orders(False, GB, mk_front(35))
check("inside the 45 m gap (35 m): no charge into the spear front", o_on["A1.4"][0] == "move", o_on["A1.4"])
check("... SP1 off: it charged", o_off["A1.4"][0] == "attack", o_off["A1.4"])
_sp2, CSP.SP2_ON = CSP.SP2_ON, False   # SP2 sends a side charge on free spears round to the rear (test_twai_sp2); SP1 lets the side through
o_side, _ = orders(True, GB, mk_front(0, dx=100.0))
CSP.SP2_ON = _sp2
o_on, _ = orders(True, GB, mk_front(20))
check("rider at the side (90 deg) charges (SP2 off), rider in contact (20 m) is not pulled out",
      o_side["A1.4"][0] == "attack" and o_on["A1.4"][0] == "attack", (o_side["A1.4"], o_on["A1.4"]))
o_on, _ = orders(True, [att("A1.4", "E1.1", pursue=True)], mk_front(100, routing=True))
check("routing spears may be charged", o_on["A1.4"][0] == "attack", o_on["A1.4"])
o_on, _ = orders(True, [att("A1.4", "E1.1", keep_range_m=80)], mk_front(100), late)
check("kiting rider at a spear front keeps its fire attack", o_on["A1.4"][:3] != ("move",) and
      not (o_on["A1.4"][0] == "attack" and o_on["A1.4"][2] == "melee"), o_on["A1.4"])
o_on, _ = orders(True, GB, mk_front(100, spear=False), late, extra={"sp1_spears": {"E1.1"}})
check("pikes known only from the json (st sp1_spears) are guarded too", o_on["A1.4"][0] == "move", o_on["A1.4"])
o_on, _ = orders(True, [{"name": "F", "units": ["A1.3"], "task": "attack", "target": "E1.1"}],
                 lambda t: [unit("A1.3", "inf", 0, 100), unit("E1.1", "inf", 0, 200, spear=True, bearing=180.0)])
check("foot is not guarded", o_on["A1.3"][0] == "attack", o_on["A1.3"])


# --- B. nearest retarget leaves out spear fronts; spear block on the way after the detour time
def mk_lost(t):
    return [unit("A1.4", "cav", 0, 0), unit("A1.3", "inf", 0, -200),
            unit("E1.9", "inf", 0, 10, men=0), unit("E1.1", "inf", 0, 60, spear=True, bearing=180.0),
            unit("E1.2", "inf", 90, 0)]


GL = [att("A1.4", "E1.9", on_target_lost="nearest")]
o_on, ex_on = orders(True, GL, mk_lost, (1, 2))
o_off, ex_off = orders(False, GL, mk_lost, (1, 2))
check("nearest retarget skips the spear front", ex_on.mem["A1.4"]["target"] == "E1.2", ex_on.mem["A1.4"]["target"])
check("... SP1 off: it took the spear front", ex_off.mem["A1.4"]["target"] == "E1.1", ex_off.mem["A1.4"]["target"])


def mk_block(t):
    return [unit("A1.4", "cav", 0, 0), unit("A1.3", "inf", 0, -200),
            unit("E1.1", "inf", 0, 100, spear=True, bearing=90.0), unit("E1.2", "inf", 0, 200)]


o_on, _ = orders(True, [att("A1.4", "E1.2")], mk_block, late)
o_off, _ = orders(False, [att("A1.4", "E1.2")], mk_block, late)
check("after the detour time: still round a spear block on the way", o_on["A1.4"][0] == "move" and
      abs(o_on["A1.4"][1]) > 50, o_on["A1.4"])
check("... SP1 off: straight through it", o_off["A1.4"][0] == "attack", o_off["A1.4"])


# --- tactician side: melee marks and spear ids
class DB:
    ROLES = {"t_E1.5": "pike_inf", "t_E1.6": "melee_inf"}

    def get(self, typ):
        return {}

    def role_of(self, u):
        return self.ROLES.get(u["type"], "shock_cav")


class Tac:
    def __init__(self):
        self.db, self.roles, self.logs = DB(), {"A1.4": "hammer_left"}, []

    def log(self, s):
        self.logs.append(s)


tac = Tac()
us = [unit("A1.4", "cav", 0, 0, ammo=300.0), unit("A1.5", "cav", 10, 0, ammo=300.0), unit("A1.6", "cav", 20, 0),
      unit("A1.7", "cav", 30, 0), unit("A1.2", "inf", 40, 0, ammo=120.0), unit("A1.8", "cav", 50, 0, ammo=300.0),
      unit("E1.5", "inf", 0, 100), unit("E1.6", "inf", 50, 100)]
foes = [u for u in us if u["side"] == "E"]


def groups1():
    return [att("A1.4", "E1.6"), att("A1.5", "E1.6", attack_from="rear"),
            {"name": "F5 counter A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.6", "cycle": False},
            {"name": "mixed", "units": ["A1.7", "A1.2"], "task": "attack", "target": "E1.6", "attack_from": "flank"},
            att("A1.8", "E1.6")]


def fresh():
    return [dict(u) for u in us]   # a new state every tick, as from the bridge


tac._f5 = {"out": {"A1.8": {}}}
SPG.apply(tac, scene(10, fresh()), groups1(), foes)
tac._f5 = {"out": {}}
st = scene(11, fresh())
gs = groups1()
SPG.apply(tac, st, gs, foes)
mel = {g["units"][0]: bool(g.get("melee")) for g in gs}
check("hammer, attack_from, F5 counter and F5 recharge groups get melee; a mixed group with pila foot does not",
      mel["A1.4"] and mel["A1.5"] and mel["A1.6"] and mel["A1.8"] and not mel["A1.7"], mel)
g2 = {"name": "Cav pair", "units": ["A1.8", "A1.5"], "task": "attack", "target": "E1.6"}
st = scene(12, fresh())
SPG.apply(tac, st, [g2], foes)
tf = TF.ThrowFirst()
m8, m5 = tf.mode(st["by_id"]["A1.8"], g2, "melee"), tf.mode(st["by_id"]["A1.5"], g2, "melee")
check("F5 recharge in a group of two riders: only the recharger charges", m8 == "melee" and m5 == "fire" and
      not g2.get("melee"), (m8, m5, g2))
gs = [att("A1.8", "E1.5")]
st = scene(13, fresh())
SPG.apply(tac, st, gs, foes)
check("the recharge mark ends with a new target", not gs[0].get("melee") and not st["by_id"]["A1.8"].get("sp1_charge"),
      gs)
rt = Tac()
rt.db = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
pk, sw = unit("E1.5", "inf", 0, 100), unit("E1.6", "inf", 50, 100)
pk["type"], sw["type"] = "3c_Arm_Armenian_Pikemen", "3c_Ala_Alani_Swordsmen"
st = scene(1, [pk, sw])
SPG.apply(rt, st, [], [pk, sw])
check("real unit json: pikes go to st sp1_spears, any_side blocks their front, no apply error",
      st.get("sp1_spears") == {"E1.5"} and not SPG.any_side(rt, pk, 30.0) and SPG.any_side(rt, sw, 30.0)
      and not any("failed" in x for x in rt.logs), (st.get("sp1_spears"), rt.logs))
check("any_side: no hammer charge into a pike front after ANY_SIDE_S",
      not SPG.any_side(tac, foes[0], 30.0) and SPG.any_side(tac, foes[0], 80.0) and SPG.any_side(tac, foes[1], 30.0))
SPG.SP1_ON = False
gs = groups1()
st = scene(13, us)
SPG.apply(tac, st, gs, foes)
ok_off = not any(g.get("melee") for g in gs) and "sp1_spears" not in st and SPG.any_side(tac, foes[0], 30.0)
SPG.SP1_ON = True
check("switch off: no marks, no spear ids, any side as before", ok_off)

print("\n%d checks failed" % len(fails) if fails else "\nAll checks passed")
raise SystemExit(len(fails))
