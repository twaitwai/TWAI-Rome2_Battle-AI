"""test_twai_hs1_rear_1415.py - HS1 fix 15.12.: Claude's rear job (attack_from) never turns into a cavalry charge at a spear
or pike front. iv3 scene 1 tick 249: a rider waited 22 m in front of E1.3; flank_point (35 m) and SP1's guard (25 m)
give up that close, so HS1's rear job charged the front (I4). New: twai_hammerside.rear_way, hook in
Executor.attack_order, switch HS1_REAR_WAY_ON. Synthetic states (metres, bearing 0 = facing +z).
Start: python twai_dev/tests/test_twai_hs1_rear_1415.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math

import twai_cavspear as CSP
import twai_exec as X
import twai_hammerside as HS
import twai_spearguard as SPG
import twai_tactics as T

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, spear=False, bearing=0.0, routing=False, men=120):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": routing, "moving": False, "visible": True, "ammo": None,
            "general": False, "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": spear}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(extra or {})
    return st


DEFAULT = HS.HS1_REAR_WAY_ON   # "on" runs use the repo default, so a default of False fails the checks


def run(on, group, mk, ticks=(1,), extra=None):
    HS.HS1_REAR_WAY_ON = DEFAULT if on else False
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": [group]}, scene(ticks[0], mk(ticks[0]), extra))
    o = None
    for t in ticks:
        o = ex.step(scene(t, mk(t), extra))
    HS.HS1_REAR_WAY_ON = DEFAULT
    return o, ex


def rear(uid="A1.4", name="Flank A1.4", **kw):
    g = {"name": name, "units": [uid], "task": "attack", "target": "E1.1", "attack_from": "rear", "run": True,
         "on_target_lost": "nearest", "cycle": False}
    g.update(kw)
    return g


def front(dz, dx=0.0, spear=True, routing=False, bearing=180.0, kind="cav"):
    """rider dz metres in front of E1.1 (E1.1 at z=200 faces -z), dx beside it"""
    return lambda t: [unit("A1.4", kind, dx, 200 - dz), unit("A1.3", "inf", 0, -200),
                      unit("E1.1", "inf", 0, 200, spear=spear, bearing=bearing, routing=routing)]


def away(o, tgt=(0.0, 200.0)):
    """angle (deg) between his facing (-z) and the order point seen from him"""
    p = o[1:3]
    return math.degrees(math.acos(max(-1.0, min(1.0, -(p[1] - tgt[1]) / max(1e-6, math.hypot(p[0] - tgt[0], p[1] - tgt[1]))))))


_sp2, CSP.SP2_ON = CSP.SP2_ON, False   # SP2 sends a side charge on free spears to the rear itself (test_twai_sp2)
ON = HS.HS1_REAR_WAY_ON

check("switch HS1_REAR_WAY_ON exists, default ON, next to HS1_ON", ON is True and HS.HS1_ON is True)

# --- A. the bug: a rider close in front of a spear unit
for dz in (22, 15, 12):
    o_on, ex_on = run(True, rear(), front(dz))
    o_off, _ = run(False, rear(), front(dz))
    check("%d m in front of the spears: no charge, a move round them" % dz, o_on["A1.4"][0] == "move", o_on["A1.4"])
    check("... switch off: the old plain attack into the front (%d m)" % dz, o_off["A1.4"][0] == "attack", o_off["A1.4"])
o_on, ex_on = run(True, rear(), front(22))
check("the move point lies outside the front cone (side or rear)", away(o_on["A1.4"]) >= SPG.SP1_FRONT_DEG, away(o_on["A1.4"]))
check("the trace says HS1 and why", ex_on.status.get("A1.4", "").startswith("HS1: rides round the spears"), ex_on.status.get("A1.4"))
check("the order runs (gait run)", o_on["A1.4"][3] == "run", o_on["A1.4"])
o_cl, _ = run(True, rear(name="Claude: A1.4"), front(22))
check("a directive group name 'Claude: <uid>' (the must meaning) is covered too", o_cl["A1.4"][0] == "move", o_cl["A1.4"])
o_pk, _ = run(True, rear(), front(22, spear=False), extra={"sp1_spears": {"E1.1"}})
check("pikes known only from the json (sp1_spears) are covered", o_pk["A1.4"][0] == "move", o_pk["A1.4"])

# --- B. the rider walks to the side and then hits it from there
o_side, _ = run(True, rear(), front(0, dx=70.0))
check("a rider already at his side (90 deg) is not sent round again", o_side["A1.4"][0] != "move" or away(o_side["A1.4"]) >= 60,
      o_side["A1.4"])
o_sd, _ = run(True, rear(), front(0, dx=30.0))
o_sdo, _ = run(False, rear(), front(0, dx=30.0))
check("side rider 30 m beside him: same order with the switch on and off", o_sd["A1.4"] == o_sdo["A1.4"], (o_sd["A1.4"], o_sdo["A1.4"]))

# --- C. what stays as it was
o_m, _ = run(True, rear(), front(8))
check("a rider in the melee (8 m) is not pulled out", o_m["A1.4"][0] == "attack", o_m["A1.4"])
o_r, _ = run(True, rear(), front(22, routing=True))
o_ro, _ = run(False, rear(), front(22, routing=True))
check("routing spears: the old chain, same order on and off", o_r["A1.4"] == o_ro["A1.4"], (o_r["A1.4"], o_ro["A1.4"]))
o_n, _ = run(True, rear(), front(22, spear=False))
o_no, _ = run(False, rear(), front(22, spear=False))
check("a target that is no spear unit: the old chain, same order on and off", o_n["A1.4"] == o_no["A1.4"], (o_n["A1.4"], o_no["A1.4"]))
o_f, _ = run(True, rear(), front(22, kind="inf"))
check("foot is not sent round", o_f["A1.4"][0] == "attack", o_f["A1.4"])
g_np = rear()
g_np.pop("attack_from")
o_p, _ = run(True, g_np, front(22))
check("no attack_from (a plain attack): not this rule, SP1's own contact range holds", o_p["A1.4"][0] == "attack", o_p["A1.4"])
o_k, _ = run(True, rear(keep_range_m=80), front(22))
check("a kiting rider (keep_range_m) is left alone", not (o_k["A1.4"][0] == "move" and ("HS1" in str(_.status.get("A1.4", "")))), o_k["A1.4"])
o_g, _ = run(True, rear(name="Guard general A1.4"), front(22))
check("'Guard general' helpers attack straight as before", o_g["A1.4"][0] == "attack", o_g["A1.4"])

# --- D. module, never raises
check("rear_way with junk input returns None and does not raise", HS.rear_way(None, None, None, None, None, None, None) is None)
HS.HS1_ON = False
o_h, _ = run(True, rear(), front(22))
HS.HS1_ON = True
check("HS1_ON off: the whole module is off, old plain attack", o_h["A1.4"][0] == "attack", o_h["A1.4"])
CSP.SP2_ON = _sp2

# --- E. the full step: Claude's rear directive on a spear unit reaches the executor with attack_from rear
check("HS.job gives the executor attack_from rear (the group the hook looks at)",
      HS.job.__doc__ is not None and 'free_group(uid, tid, "hammer")' in __import__("inspect").getsource(HS.job)
      and T.Tactician.free_group("A1.4", "E1.1", "hammer")["attack_from"] == "rear")

print("\n%d checks failed" % len(fails) if fails else "\nAll checks passed")
raise SystemExit(len(fails))
