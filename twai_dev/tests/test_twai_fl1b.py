"""test_twai_fl1b.py - FL1b: the producers follow the owner rule R-FL1 (twai_flankrule): H2 side walks and the brace veto
(twai_front2), F3 angles and gangs (twai_gangup), the hammer arc (Tactician.flank_order), EL2 and SU1 helper pools;
PHX1 block members count each other in the H2 suicide check. Synthetic states (metres), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_fl1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_flankrule as FL
import twai_front2 as F2
import twai_gangup as GU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
__import__("twai_linekeep").LC3_ON = False   # LC3: LC1's rule before the take is tested in test_twai_lc3
HOPL, PIKE, HAST = "Rom_Pedites_Extraordinarii_Early_Allied", "Gre_Bronze_Shield_Pike", "Rom_Hastati_Early_Allied"
CAV, PRIN, AZAT, ARCH = "MERC_Sam_Hired_Riders", "Rom_Principes", "3c_Arm_Azat_Guard", "3c_Aux_Archers"
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, bearing=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": False, "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": None, "ability": None}


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, roles, st, melee=()):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"min_reserve": 0, "intent": "x"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), (0.0, 0.0)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.gabil.avail, t.gabil.known = {}, True
    for uid in melee:   # NR1 evidence of real fighting: 4 men lost in the last 10 s
        m = st["by_id"][uid]["men"]
        t.hist[uid] = [(st["tick"] - 10, m + 4), (st["tick"], m)]
    return t


def attack(uid, eid, name=None, **kw):
    g = {"name": name or "Pair %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def switched(on, fn):
    FL.FL1B_ON = on
    try:
        return fn()
    finally:
        FL.FL1B_ON = True


def h2(st, roles, groups, melee=(), logs=None):
    logs = [] if logs is None else logs
    t = tactician(logs, roles, st, melee)
    gs = copy.deepcopy(groups)
    F2.apply(t, st, gs, t.foes(st))
    return {u: g for g in gs for u in g["units"]}, logs, t


check("switch FL1B_ON is True by default", FL.FL1B_ON is True)

# ---- A: helpers
t0 = tactician([], {}, scene(1, []))
check("phalanx: pikes and hoplites yes, Hastati and riders no",
      FL.phalanx(t0, unit("A1.1", PIKE, 0, 0)) and FL.phalanx(t0, unit("A1.2", HOPL, 0, 0))
      and not FL.phalanx(t0, unit("A1.3", HAST, 0, 0)) and not FL.phalanx(t0, unit("A1.4", CAV, 0, 0)))
e = unit("E1.4", PRIN, 0, 0)
free = scene(1, [unit("A1.3", HAST, 0, 100), e])
bnd = scene(1, [unit("A1.3", HAST, 0, 100), unit("A1.2", HAST, 0, 20), e])
check("may_round: free target no, bound target yes", not FL.may_round(t0, free, e, free["by_id"]["A1.3"])
      and FL.may_round(t0, bnd, e, bnd["by_id"]["A1.3"]))
check("may_round: a phalanx mover never, even on a bound target", not FL.may_round(t0, bnd, e, unit("A1.3", HOPL, 0, 100)))
check("may_round and no_round with the switch off: old behaviour",
      switched(False, lambda: FL.may_round(t0, free, e, free["by_id"]["A1.3"]) and not FL.no_round(t0, unit("A1.2", HOPL, 0, 0))))

# ---- B: H2 side walks (scene of test_twai_h2 A3: A1.3 queued behind A1.2 vs E1.2)
ROLES_A = {"A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.6": "reserve"}


def scene_a(tick, a2=(24, 22), a3type=PRIN):
    return scene(tick, [unit("A1.2", HOPL, a2[0], a2[1], 150), unit("A1.3", a3type, 22, 0, 132),
                        unit("E1.2", PIKE, 30, 33, 189), unit("E1.4", "AOR_10_Sicily_Lucanian_Light_Infantry", 22, 52, 117)])


F2.H2_SIDE_WALK = True
GA = [attack("A1.2", "E1.2"), attack("A1.3", "E1.2")]
out, logs, _t = h2(scene_a(100), ROLES_A, GA, melee=("A1.2",))
check("H2: bound target (A1.2 in melee), A1.3 walks to a free side as before",
      out["A1.3"]["task"] == "move" and any("A1.3 takes E1.2 left side" in x for x in logs), (out["A1.3"], logs))
out, logs, _t = h2(scene_a(100, a3type=HOPL), ROLES_A, GA, melee=("A1.2",))
check("H2: a hoplite queued behind never walks round (no side job)",
      out["A1.3"]["task"] != "move" and not any("E1.2 left side" in x for x in logs), (out["A1.3"], logs))
out, logs, _t = h2(scene_a(100, a2=(24, -40)), ROLES_A, GA)
check("H2: free target (nobody in melee): no side walk for the queued unit",
      all(out[k]["task"] != "move" for k in ("A1.2", "A1.3")) and not any("E1.2 left side" in x or "E1.2 right side" in x
                                                                        for x in logs), (out, logs))
out0, logs0, _t = switched(False, lambda: h2(scene_a(100, a2=(24, -40)), ROLES_A, GA))
check("H2: same free scene, switch off: the old side walk", any(out0[k]["task"] == "move" for k in ("A1.2", "A1.3")),
      (out0, logs0))

# ---- C: H2 brace veto (test_twai_h2 D1): a free braced pike block
ROLES_D = {"A1.9": "hammer_left", "A1.2": "line1"}
SD = lambda: scene(400, [unit("A1.9", "Rom_Equites", 0, -100, 90), unit("E1.2", PIKE, 0, 0, 189)])   # noqa: E731
GD = [attack("A1.9", "E1.2", name="Hammer A1.9")]
out, logs, _t = h2(SD(), ROLES_D, GD)
check("brace veto: free braced pikes: the rider waits facing them (halt), no side ride",
      out["A1.9"]["task"] == "halt" and any("waits facing them (FL1)" in x for x in logs), (out["A1.9"], logs))
out0, _l, _t = switched(False, lambda: h2(SD(), ROLES_D, GD))
check("brace veto, switch off: the old side point ride", out0["A1.9"]["task"] == "move", out0["A1.9"])
sp = SD()
sp["units"].append(unit("A1.2", HAST, 0, -60))
sp["by_id"]["A1.2"] = sp["units"][-1]
sp["pk1_pinned"] = {"E1.2": "A1.2"}
out, logs, _t = h2(sp, ROLES_D, GD)
check("brace veto: pikes pinned by A1.2 (PK2) are bound: the side ride stays", out["A1.9"]["task"] == "move", out["A1.9"])

# ---- D: H2 suicide check, PHX1 block members count each other (GL685/686 "alone 1688 vs 6088")
ROLES_E = {"A1.1": "line1", "A1.3": "line1", "A1.4": "line1"}


def scene_e():
    us = [unit("A1.1", "GAR_Ita_Garrisoned_Swordsmen", -20, 354, 143), unit("A1.3", "GAR_Ita_Town_Guard", 33, 349, 132),
          unit("A1.4", "GAR_Ita_Town_Guard", 4, 347, 143)]
    us += [unit(k, PRIN, x, z, m, 20.0) for k, x, z, m in (("E1.5", -6, 272, 128), ("E1.3", -37, 290, 97),
                                                           ("E1.4", -52, 270, 63), ("E1.6", 21, 244, 129))]
    return scene(500, us)


GE = [attack("A1.3", "E1.5"), {"name": "Line 1", "units": ["A1.1", "A1.4"], "task": "move", "to": [0, 350],
                               "shape": "line", "face": [0, 300]}]
out, logs, _t = h2(scene_e(), ROLES_E, GE)
check("suicide check: a lone unit (not in a block) is still vetoed", out["A1.3"]["task"] == "halt", out["A1.3"])


def with_block(on):
    def go():
        logs = []
        st = scene_e()
        t = tactician(logs, ROLES_E, st)
        t._pkw1 = {"mt": st["tick"], "phal": ["A1.1", "A1.3", "A1.4"]}
        gs = copy.deepcopy(GE)
        F2.apply(t, st, gs, t.foes(st))
        return {u: g for g in gs for u in g["units"]}, logs
    return switched(on, go)


out, logs = with_block(True)
check("suicide check: block members count each other: no veto on A1.3", out["A1.3"]["task"] == "attack"
      and not any("veto A1.3" in x for x in logs), logs)
out, logs = with_block(False)
check("... switch off: the member counted alone, vetoed as before", out["A1.3"]["task"] == "halt", out["A1.3"])

# ---- E: F3 angle rule and gang (test_twai_f3 two hammers from one side)
def f3(us, groups, on=True):
    def go():
        logs = []
        st = scene(1, us)
        t = tactician(logs, {"A1.2": "line1", "A1.5": "hammer_right", "A1.6": "hammer_right"}, st)
        t.anchor = (0.0, -40.0)
        t.notes = {}
        gs = copy.deepcopy(groups)
        GU.apply(t, st, gs, t.foes(st))
        return {x: g for g in gs for x in g["units"]}
    return switched(on, go)


US = [unit("A1.5", CAV, -10, 100), unit("A1.6", CAV, 20, 110), unit("E1.4", AZAT, 0, 200, bearing=180.0),
      unit("E1.3", "GAR_Gre_Armed_Citizens", 300, 300)]
GF = [attack("A1.5", "E1.4", name="Hammer A1.5"), attack("A1.6", "E1.4", name="Hammer A1.6")]
g = f3(US, GF)
g0 = f3(US, GF, on=False)
check("F3: free target: no attack_from and no side walk for the stacked hammer",
      not g["A1.5"].get("attack_from") and not g["A1.6"].get("attack_from")
      and g["A1.5"]["task"] == "attack" and g["A1.6"]["task"] == "attack", g)
check("F3: same scene, switch off: the old angle (attack_from or a walk)",
      g0["A1.5"].get("attack_from") or g0["A1.6"].get("attack_from") or "F3 side" in g0["A1.5"]["name"] + g0["A1.6"]["name"], g0)
USB = US + [unit("A1.2", HAST, 0, 180)]
gb = f3(USB, GF + [attack("A1.2", "E1.4")])
gb0 = f3(USB, GF + [attack("A1.2", "E1.4")], on=False)
check("F3: bound target (own foot in melee): angles as switch off", gb["A1.5"] == gb0["A1.5"] and gb["A1.6"] == gb0["A1.6"],
      (gb, gb0))

# ---- F: hammer arc (Tactician.flank_order)
def hammer(us, on=True):
    def go():
        logs = []
        st = scene(1, us)
        t = tactician(logs, {"A1.2": "line1", "A1.5": "hammer_right"}, st)
        fwd, lat = t.axes()
        g = t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), 1, fwd, lat)
        return g, t.notes.get("A1.5", "")
    return switched(on, go)


UH = [unit("A1.2", HAST, 0, 60), unit("A1.5", CAV, 300, 60), unit("E1.4", AZAT, 0, 200)]
g, note = hammer(UH)
g0, note0 = hammer(UH, on=False)
check("hammer: only a free target: no body fallback, waits with the own spears",
      g["task"] == "move" and "waits at A1.2" in note and abs(g["to"][0]) < 1e-6, (g, note))
check("hammer, switch off: the old arc round the free body target", "waits" not in note0 and g0 != g, (g0, note0))
UHS = [unit("A1.2", HAST, 0, 60), unit("A1.5", CAV, 300, 0), unit("E1.7", ARCH, 0, 300, men=40)]
g, note = hammer(UHS)
g0, _n = hammer(UHS, on=False)
check("hammer: a free soft target 300 m away is attacked straight (no arc)",
      g["task"] == "attack" and g["target"] == "E1.7" and g0["task"] == "move", (g, g0))
UHB = [unit("A1.2", HAST, 0, 180), unit("A1.5", CAV, 300, 60), unit("E1.4", AZAT, 0, 200)]
check("hammer: bound target: as switch off", hammer(UHB) == hammer(UHB, on=False), (hammer(UHB), hammer(UHB, on=False)))

# ---- G: EL2 helpers and SU1 pool: no pikes or hoplites
import twai_elshock as ELS  # noqa: E402


def el2(on):
    def go():
        st = scene(1, [unit("A1.9", "3c_Sas_Armoured_Indian_War_Elephants", 0, 20), unit("A1.2", HOPL, 30, 30),
                       unit("A1.3", HAST, -30, 30), unit("E1.2", PRIN, 0, 0)])
        t = tactician([], {"A1.2": "line2", "A1.3": "line2", "A1.9": "elephant"}, st)
        own, foes = t.own(st), t.foes(st)
        out = ELS.helpers(t, st, st["by_id"]["A1.9"], st["by_id"]["E1.2"], own, foes, T.CONTACT, set(), {"help": {}})
        return sorted(x["units"][0] for x in out)
    return switched(on, go)


h_on, h_off = el2(True), el2(False)
check("EL2 helpers: the hoplite is left out, the Hastati helps", "A1.2" not in h_on and "A1.3" in h_on, (h_on, h_off))
check("EL2 helpers, switch off: the hoplite helps as before", "A1.2" in h_off, h_off)
SU = __import__("twai_support")


def su1(on):
    def go():
        st = scene(1, [unit("A1.2", HOPL, 100, -50), unit("A1.3", HAST, -100, -50), unit("E1.2", PRIN, 0, 300)])
        t = tactician([], {"A1.2": "line2", "A1.3": "line2"}, st)
        t.tick = 1
        t.observe(st)
        own, foes = t.own(st), t.foes(st)
        return {v["id"] for v in SU.Support()._pool(t, st, foes, own, set(), {}, 1)}
    return switched(on, go)


p_on, p_off = su1(True), su1(False)
check("SU1 pool: the hoplite is no helper, the Hastati is", "A1.2" not in p_on and "A1.3" in p_on, (p_on, p_off))
check("SU1 pool, switch off: the hoplite is a helper as before", "A1.2" in p_off, p_off)

print("RESULT: %d checks failed" % len(fails) if fails else "RESULT: OK (all checks passed)")
raise SystemExit(len(fails))
