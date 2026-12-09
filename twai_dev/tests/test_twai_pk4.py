"""test_twai_pk4.py - PK4 (owner 01.12., session 20261201_000321 battle 2, GL847-1027): no foot grind into a pike front
(twai_pikeback.py, hook in Tactician.step right after PK.apply, FL1 hook in twai_flankrule.gate). Synthetic states
(positions in metres, bearing 0 = facing +z), unit types from the real twai_units.json. The pike E1.2 stands at
(0, 100). Full-step guard: the game chain (PK1 holder A1.2 in SIDE, A1.3 turned into a PK1 flank attacker in the pike
front) through Tactician.step, the executor, NR1 and MK1, with the switch on and off. BF1 is off in that scene (in the
game E1.2 was a wall pike that BF1 did not take). Start: python twai_dev/tests/test_twai_pk4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_bindfirst as BF
import twai_exec as X
import twai_flankrule as FL
import twai_meleekeep as MK
import twai_noretreat as NR
import twai_pikeback as PKB
import twai_pikes as PK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
BF_OLD = BF.BF1_ON
PKB.PK4_ON = True   # the test pins the switch on (the control in 1h and check 4d turn it off)
__import__("twai_pikewait").PK5_ON = False   # PK4's own rules; PK5 (bound pikes, 1d 2b 3a) is in test_twai_pk5.py
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.3 Principes (the Principes Samnitici of the game: spear_inf, 2.8 m/s), A1.4 Hastati, A1.5 Equites, A1.6 Pedites
# Extraordinarii (phalanx ability, as A1.2 of the game), A1.7 own bronze shield pikes (even with E1.2),
# E1.2 bronze shield pikes (2.5 m/s), E1.5 Royal cavalry, E1.7 Gallic axes.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Rom_Hastati", "inf"), "A1.5": ("Rom_Equites", "cav"),
         "A1.6": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"), "A1.7": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.5": ("Gre_Royal_Cav", "cav"),
         "E1.7": ("Gal_Axewarriors", "inf")}
P0 = (0.0, 100.0)


def unit(uid, x, z, b, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": 150, "routing": routing, "moving": False, "visible": True, "ammo": None,
            "general": uid.endswith(".1"), "width": 40.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(k, pos, routing=()):
    us = [unit(u, *p, routing=u in routing) for u, p in pos.items()]
    return {"tick": k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.6": "line1"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def by_unit(groups):
    return {u: g for g in groups for u in g["units"]}


# ---------------------------------------------------------------- 1. the game chain through Tactician.step
def game(on):
    """Ticks 1-3 A1.2 holds E1.2, tick 4 the pikes turn (A1.2 SIDE), from tick 6 A1.3 stands in their new front."""
    PKB.PK4_ON, BF.BF1_ON = on, False
    logs = []
    t = tactician(logs)
    pos = {"A1.1": (0, -200, 0), "A1.2": (0, 53, 0), "A1.3": (-60, 20, 0), "E1.1": (0, 600, 180),
           "E1.2": (0, 100, 180)}
    rows = {}
    for k in range(1, 19):
        if k >= 4:
            pos["E1.2"] = (0, 100, 250)   # A1.2 70 deg off their facing: SIDE
        if k >= 6:
            pos["A1.3"] = (-23.5, 91.4, 70)   # 25 m in the new pike front, facing the pikes
        if k >= 16:
            pos["A1.4"] = (8.5, 76.5, 340)   # from tick 16 A1.4 stands in the pikes' side (90 deg off), in contact
        st = scene(k, pos)
        t.step(st)
        gs = copy.deepcopy(t.last_groups)
        rows[k] = (by_unit(gs), set(getattr(t, "pk1_free", ()) or ()), st, gs)
    BF.BF1_ON, PKB.PK4_ON = BF_OLD, True
    return t, logs, rows


print("--- 1. game chain (GL847-941): PK1 flank attacker in the pike front, full Tactician.step")
check("1a: switch on, values (grace 2 s, due 10 s, due max 10 s, riders 60 m, retry after 8 s)",
      PKB.PK4_ON is True and (PKB.PK4_GRACE_S, PKB.PK4_DUE_S, PKB.PK4_DUE_MAX_S, PKB.PK4_CAV_M, PKB.PK4_STUCK_S)
      == (2, 10.0, 10, 60.0, 8))
t, logs, rows = game(True)
g6, g8 = rows[6][0].get("A1.3") or {}, rows[8][0].get("A1.3") or {}
check("1b: tick 6 PK1 turns A1.3 into a flank attacker (as GL898), A1.2 stays the SIDE holder",
      str(g6.get("name")).startswith("PK1 flank") and str((rows[6][0].get("A1.2") or {}).get("name")).startswith(
          "PK1 side"), (g6, rows[6][0].get("A1.2")))
to = g8.get("to") or [0, 0]
check("1c: tick 8 (2 s in the front): A1.3 runs back to the PK1 hold spot (47 m off), facing the pikes",
      str(g8.get("name")).startswith("PK1 back (PK4)") and g8.get("task") == "move" and g8.get("run")
      and abs(math.hypot(to[0] - P0[0], to[1] - P0[1]) - 47) <= 5 and g8.get("face") == [0.0, 100.0], g8)
g16 = rows[16][0].get("A1.3") or {}
check("1d: A1.3 in tac.pk1_free from tick 8 to 15, A1.2 (PK1's holder) untouched; tick 16 A1.4 hits the pikes' side: "
      "A1.3 released in the same full step (no later writer keeps the pull)",
      all("A1.3" in rows[k][1] for k in range(8, 16)) and "A1.2" not in rows[15][1]
      and str((rows[15][0].get("A1.2") or {}).get("name")).startswith("PK1 side")
      and "A1.3" not in rows[16][1] and "(PK4)" not in str(g16.get("name"))
      and any(x.startswith("PK4: A1.3 attacks the pikes E1.2 again: A1.4") for x in logs), g16)
pull = [x for x in logs if x.startswith("PK4: A1.3 pulls back from the front of the pikes E1.2")]
check("1e: one PK4 pull line, no PK4 error", len(pull) == 1 and not any("PK4 error" in x for x in logs),
      [x for x in logs if "PK4" in x])
st8, gs8 = rows[8][2], rows[8][3]
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": gs8}, st8)
o = ex.step(st8).get("A1.3")
check("1f: executor: A1.3 gets a move (no attack on the pike front)", (o or ("?",))[0] == "move", o)
t.hist["A1.3"] = [(2, 150), (8, 150)]
t.hist["E1.2"] = [(2, 150), (8, 150)]
nr = NR.gate(t, X.Executor(), st8, {"A1.3": o})
mk = MK.gate(t, X.Executor(), st8, {"A1.3": o})
check("1g: NR1 and MK1 (GL929/GL941) let the pull go out", nr.get("A1.3") == o and mk.get("A1.3") == o, (nr, mk))
t0, logs0, rows0 = game(False)
ex0 = X.Executor()
ex0.set_plan({"intent": "t", "groups": rows0[8][3]}, rows0[8][2])
o0 = ex0.step(rows0[8][2]).get("A1.3")
check("1h: switch off (control): A1.3 stays a PK1 flank attacker in the front to tick 15, not in pk1_free, the "
      "executor gives it no move out of the melee (the old grind)",
      all(str((rows0[k][0].get("A1.3") or {}).get("name")).startswith("PK1 flank") and "A1.3" not in rows0[k][1]
          for k in range(6, 16)) and not any(x.startswith("PK4") for x in logs0)
      and (o0 or ("move",))[0] in ("attack", "halt"), o0)


# ---------------------------------------------------------------- 2. direct cases (PK.apply, then PKB.apply)
SIDE = {"name": "H2 side A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2", "attack_from": "flank",
        "run": True}   # PK1 counts it as a side attacker, FL1 makes it frontal: the grind of GL903


def run(ticks, pos, groups=(SIDE,), t=None, logs=None, routing=()):
    logs = [] if logs is None else logs
    t = t or tactician(logs)
    gs = []
    for k in ticks:
        st = scene(k, pos(k) if callable(pos) else pos, routing)
        t.tick = st["tick"]
        t.observe(st)
        gs = copy.deepcopy(list(groups))
        foes = t.foes(st)
        PK.apply(t, st, gs, foes)
        PKB.apply(t, st, gs, foes)
    return t, logs, by_unit(gs)


GRIND = {"A1.1": (0, -200, 0), "A1.3": (0, 75, 0), "E1.2": (0, 100, 180)}


def pulled(gs, uid="A1.3"):
    return str((gs.get(uid) or {}).get("name") or "").startswith(("PK1 back (PK4)", "PK1 hold (PK4)"))


print("--- 2. who is pulled and who keeps fighting")
_, _, g1 = run(range(1, 3), GRIND)
_, lg, g2 = run(range(1, 4), GRIND)
check("2a: 1 s in the front: no pull yet (grace); 2 s: pulled", not pulled(g1) and pulled(g2), (g1, g2))
pos = dict(GRIND, **{"A1.4": (25, 100, 270)})   # A1.4 in the pikes' side (90 deg off), in contact
_, lg, g = run(range(1, 6), pos, [SIDE, {"name": "Line A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.2"}])
check("2b: an own unit hits the pikes' side: A1.3 keeps fighting, one log line",
      not pulled(g) and any(x.startswith("PK4: A1.3 keeps fighting the pikes E1.2 frontally (A1.4 comes") for x in lg),
      (g.get("A1.3"), lg))
CAVG = {"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True}
pos = dict(GRIND, **{"A1.5": (-45, 130, 90)})   # 54 m off the pikes' side (124 deg off their front), 7.0 m/s: 8 s
t5, lg, g = run(range(1, 6), pos, [SIDE, CAVG])
check("2c: a flanker due within 10 s: A1.3 keeps fighting", not pulled(g), g.get("A1.3"))
_, lg, g = run(range(6, 16), pos, [SIDE, CAVG], t=t5, logs=lg)
check("2d: the flanker never lands (due more than 10 s, as GEN3's rear strike GL882-1066): A1.3 pulled", pulled(g),
      g.get("A1.3"))
_, lg, g = run(range(1, 6), dict(GRIND, **{"E1.7": (0, 55, 0)}))
check("2e: A1.3 itself flanked (axes 20 m in its rear): keeps fighting", not pulled(g), g.get("A1.3"))
_, lg, g = run(range(1, 6), dict(GRIND, **{"E1.5": (60, 60, 270)}))
check("2f: an enemy rider 62 m away: pulled; 40 m away: keeps fighting (would be caught)",
      pulled(g) and not pulled(run(range(1, 6), dict(GRIND, **{"E1.5": (40, 75, 270)}))[2]), g.get("A1.3"))
H6 = {"name": "H2 side A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.2", "attack_from": "flank"}
_, lg, g = run(range(1, 6), {"A1.1": (0, -200, 0), "A1.6": (0, 75, 0), "E1.2": (0, 100, 180)}, [H6])
H7 = {"name": "H2 side A1.7", "units": ["A1.7"], "task": "attack", "target": "E1.2", "attack_from": "flank"}
g7 = run(range(1, 6), {"A1.1": (0, -200, 0), "A1.7": (0, 75, 0), "E1.2": (0, 100, 180)}, [H7])[2]
check("2g: a phalanx unit (pedites, GL859-875) in the pike front is pulled like the others; an own pike even with "
      "them (pk1_ok) and PK1's holder are left alone", pulled(g, "A1.6") and not pulled(g7, "A1.7")
      and not pulled(run(range(1, 6), GRIND, [dict(SIDE, attack_from=None, name="Line 1 A1.3")])[2]), (g, g7))
t9, lg, g = run(range(1, 6), GRIND)
t9.__dict__["_bf1"] = {"units": {"A1.3"}}
_, lg, g = run(range(6, 8), GRIND, t=t9, logs=lg)
check("2h: a BF1 unit (binder, flanker, waiting) is left to BF1", not pulled(g) and BF.BF1_ON, g.get("A1.3"))

print("--- 3. the pull ends")
t3, lg, _ = run(range(1, 6), GRIND)
L4 = {"name": "L", "units": ["A1.4"], "task": "attack", "target": "E1.2"}
_, lg, g = run([6], dict(GRIND, **{"A1.4": (25, 100, 270)}), [SIDE, L4], t=t3, logs=lg)
check("3a: a flank hit lands: A1.3 released to attack again",
      not pulled(g) and any("PK4: A1.3 attacks the pikes E1.2 again: A1.4 comes" in x for x in lg), lg[-3:])
t3, lg, g = run(range(1, 21), GRIND)
rt = [x for x in lg if x.startswith("PK4: A1.3 still in the pike front of E1.2, pulls again (")]
check("3b: still in front contact 8 s after the pull began: pulls again at once, again and again (owner 01.12.), "
      "one line per retry", pulled(g) and "A1.3" in t3.pk1_free and [x[-3:] for x in rt] == ["(1)", "(2)"], rt)
t3, lg, g = run(range(1, 6), lambda k: dict(GRIND, **{"A1.3": (0, 75 - 6 * max(0, k - 3), 0)}))
check("3c: walking back out of contact: the pull holds (hold spot, pk1_free)", pulled(g) and "A1.3" in t3.pk1_free, g)
_, lg, g = run([6], GRIND, t=t3, logs=lg, routing=("E1.2",))
check("3d: the pikes rout: released", not pulled(g) and any("PK4: A1.3 is free: the pikes E1.2 rout" in x for x in lg),
      lg[-2:])


# ---------------------------------------------------------------- 4. FL1 gate: wait facing free pikes
class Ex(object):
    def __init__(self):
        self.status = {}


def gate(a, e, g, extra=None, phal=()):
    us = [a, e] + list(extra or ())
    st = {"tick": 5, "pa1_field": True, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us},
          "fl1_phal": set(phal), "fl1_pike": {"E1.2"}, "pk1_fronts": {"E1.2"}}
    return FL.gate(Ex(), a, {}, e, [e], st, g)


print("--- 4. FL1: a foot flank attacker waits facing free pikes")
a, e = unit("A1.3", 0, 40, 0), unit("E1.2", 0, 100, 180)
g = {"name": "PK1 flank A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2", "attack_from": "flank"}
r = gate(a, e, g)
check("4a: free pikes 60 m away: halt facing them (no frontal attack, GL903)",
      isinstance(r, tuple) and r[0] == "halt" and abs(r[3] - 0.0) < 1e-6, r)
check("4b: bound pikes (an own unit in melee with them): FL1 as before (None)",
      gate(a, e, g, [unit("A1.4", 20, 100, 270)]) is None)
check("4c: no attack_from, 20 m away, beside the pikes (90 deg off): FL1 as before",
      gate(a, e, dict(g, attack_from=None)) == "frontal" and gate(unit("A1.3", 0, 80, 0), e, g) == "frontal"
      and gate(unit("A1.3", 40, 100, 270), e, g) == "frontal")
r = gate(a, e, g, phal={"A1.3"})
check("4f: a phalanx flank attacker waits facing free pikes too; on bound pikes FL1 as before (frontal)",
      isinstance(r, tuple) and r[0] == "halt" and gate(a, e, g, [unit("A1.4", 20, 100, 270)], {"A1.3"}) == "frontal", r)
PKB.PK4_ON = False
off = gate(a, e, g) == "frontal" and not pulled(run(range(1, 6), GRIND)[2])
PKB.PK4_ON = True
check("4d: switch off: frontal (the old FL1), apply does nothing; on: never raises on garbage",
      off and PKB.fl1_wait(None, None, None, None, None, False) is None and PKB.apply(None, {}, [], []) is None)

print("PK4: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
