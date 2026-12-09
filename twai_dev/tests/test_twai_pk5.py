"""test_twai_pk5.py - PK5 (rebuild package 10, owner answers A2b and E of 04.12.2026): the owner's pike rule
(twai_pikewait.py, asked by twai_pikeback.apply (PK4); LAD2's NR1 vs PK4 row logs it). Synthetic states (positions in
metres, bearing 0 = facing +z), unit types from the real twai_units.json, the frame of test_twai_pk4.py. The pike E1.2
stands at (0, 100). Free pikes: PK4 pull as today; pikes bound in their side or rear: wait at PK4's stand-off plus 3 m;
the pikes turn: attack the open flank; frontal and winning: stay; frontal and losing or even: today's pull.
Full-step guard: the KNOWN_FIXES PK4 game chain (test_twai_pk4 section 1) through Tactician.step, extended: a side hit
lands, A1.3 waits at the stand-off plus 3 m, the pikes turn to the side hitter, A1.3 attacks their open flank. BF1 is
off in that scene, as in test_twai_pk4. Start: python twai_dev/tests/test_twai_pk5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_bindfirst as BF
import twai_ladrules as LR
import twai_pikeback as PKB
import twai_pikepin as PP
import twai_pikes as PK
import twai_pikewait as PW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
BF_OLD = BF.BF1_ON
PKB.PK4_ON = PW.PK5_ON = True   # the test pins both switches on (the controls turn PK5 off)
HOLD = T.CONTACT + PP.off()     # PK4's stand-off as the code measures it (centre distance from the pikes)
WAIT = HOLD + PW.PK5_EXTRA_M    # owner E: the stand-off plus 3 m
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.3 Principes, A1.4 Hastati, E1.2 bronze shield pikes (as test_twai_pk4)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Rom_Hastati", "inf"), "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf")}
P0 = (0.0, 100.0)


def unit(uid, x, z, b, men=150, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": men, "routing": routing, "moving": False, "visible": True, "ammo": None,
            "general": uid.endswith(".1"), "width": 40.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(k, pos, routing=(), men=None):
    men = men or {}
    us = [unit(u, *p, men=men.get(u, 150), routing=u in routing) for u, p in pos.items()]
    return {"tick": k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def by_unit(groups):
    return {u: g for g in groups for u in g["units"]}


def dist_p(g):
    to = (g or {}).get("to") or [0.0, 0.0]
    return math.hypot(to[0] - P0[0], to[1] - P0[1])


# ---------------------------------------------------------------- direct cases (PK.apply, then PKB.apply)
SIDE = {"name": "H2 side A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2", "attack_from": "flank",
        "run": True}   # the grind of GL903 (test_twai_pk4)
L4 = {"name": "Line A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.2"}
GRIND = {"A1.1": (0, -200, 0), "A1.3": (0, 75, 0), "E1.2": (0, 100, 180)}
BOUND = dict(GRIND, **{"A1.4": (25, 100, 270)})   # A1.4 in the pikes' side (90 deg off their front), in contact


def run(ticks, pos, groups=(SIDE,), t=None, logs=None, routing=(), men=None):
    logs = [] if logs is None else logs
    t = t or tactician(logs)
    gs = []
    for k in ticks:
        st = scene(k, pos(k) if callable(pos) else pos, routing, men(k) if callable(men) else men)
        t.tick = st["tick"]
        t.observe(st)
        gs = copy.deepcopy(list(groups))
        foes = t.foes(st)
        PK.apply(t, st, gs, foes)
        PKB.apply(t, st, gs, foes)
    return t, logs, by_unit(gs)


def pulled(gs, uid="A1.3"):
    return str((gs.get(uid) or {}).get("name") or "").startswith(("PK1 back (PK4)", "PK1 hold (PK4)"))


def flank(gs, uid="A1.3"):
    g = gs.get(uid) or {}
    return str(g.get("name")).startswith("PK1 flank (PK5)") and g.get("task") == "attack" \
        and g.get("target") == "E1.2" and g.get("attack_from") == "flank"


print("--- 1. switch and values")
check("1a: switch on, owner E: plus 3 m; LAD2 has the NR1 vs PK4 row naming PK5",
      PW.PK5_ON is True and PW.PK5_EXTRA_M == 3.0
      and any(p[0] == "NR1 hold vs PK4 pull" and "twai_pikewait" in p[2] for p in LR.PAIRS), LR.PAIRS)

print("--- 2. free and bound pikes")
_, lg, g = run(range(1, 4), GRIND)
check("2a: free pikes: today's PK4 pull to the stand-off (keep away), no PK5 line",
      pulled(g) and abs(dist_p(g["A1.3"]) - HOLD) < 0.5 and not any(x.startswith("PK5") for x in lg),
      (g.get("A1.3"), lg))
t2, lg, g = run(range(1, 4), BOUND, [SIDE, L4])
check("2b: pikes bound in their side: A1.3 no longer keeps fighting frontally, it waits at the stand-off plus 3 m "
      "(measured as PK4: centre distance from the pikes), in tac.pk1_free, one PK5 line",
      pulled(g) and abs(dist_p(g["A1.3"]) - WAIT) < 0.5 and "A1.3" in t2.pk1_free
      and len([x for x in lg if x.startswith("PK5: A1.3 waits 25 m off the front of the pikes E1.2 (A1.4")]) == 1
      and not any("keeps fighting" in x for x in lg), (g.get("A1.3"), lg))
check("2c: the wait spot lies outside the contact range (Tactician.contacts: CONTACT x 1.4)",
      dist_p(g["A1.3"]) > T.CONTACT * 1.4 and WAIT == HOLD + 3.0, dist_p(g["A1.3"]))
t3, lg, _ = run(range(1, 6), GRIND)
_, lg, g = run([6, 7], BOUND, [SIDE, L4], t=t3, logs=lg)
check("2d: a running PK4 pull when the side hit lands: no longer released into the front, it waits at plus 3 m",
      pulled(g) and abs(dist_p(g["A1.3"]) - WAIT) < 0.5 and not any("attacks the pikes E1.2 again" in x for x in lg),
      (g.get("A1.3"), lg[-3:]))
_, lg, g = run([8], dict(BOUND, **{"A1.3": (0, 100 - WAIT, 0)}), [SIDE, L4], t=t3, logs=lg)
check("2e: at the wait spot: holds there facing the pikes (PK1 hold, walk), no attack",
      str(g["A1.3"].get("name")).startswith("PK1 hold (PK4)") and not g["A1.3"].get("run")
      and g["A1.3"].get("face") == [0.0, 100.0] and "A1.3" in t3.pk1_free, g.get("A1.3"))
TURN = dict(BOUND, **{"A1.3": (0, 100 - WAIT, 0), "E1.2": (0, 100, 90)})   # the pikes face A1.4 (east)
_, lg, g = run([9], TURN, [SIDE, L4], t=t3, logs=lg)
check("2f: the pikes turn to A1.4: A1.3 attacks their open flank (PK1's flank order, attack_from flank), leaves "
      "tac.pk1_free, one PK5 line", flank(g) and "A1.3" not in t3.pk1_free
      and any(x.startswith("PK5: A1.3 attacks the open flank of the pikes E1.2 (they turned to A1.4)") for x in lg),
      (g.get("A1.3"), lg[-3:]))
_, lg, g = run([10, 11], TURN, [SIDE, L4], t=t3, logs=lg)
check("2g: the flank attack is renewed each tick while the pikes stay turned", flank(g), g.get("A1.3"))
_, lg, g = run([12], dict(TURN, **{"E1.2": (0, 100, 180)}), [SIDE, L4], t=t3, logs=lg)
check("2h: the pikes face A1.3 again while A1.4 still binds them: back to the wait at plus 3 m",
      pulled(g) and abs(dist_p(g["A1.3"]) - WAIT) < 0.5
      and any(x.startswith("PK5: A1.3 ends its flank attack: stands in the front") for x in lg),
      (g.get("A1.3"), lg[-3:]))
EDGE = lambda deg: dict(TURN, **{"E1.2": (0, 100, 180 + deg)})   # noqa: E731  A1.3 deg off the pikes' facing
t8, lg8, _ = run(range(1, 6), GRIND)
run([6, 7, 8], BOUND, [SIDE, L4], t=t8, logs=lg8)
_, lg8, g61 = run([9], EDGE(61), [SIDE, L4], t=t8, logs=lg8)
_, lg8, g55 = run([10], EDGE(55), [SIDE, L4], t=t8, logs=lg8)
_, lg8, g62 = run([11], EDGE(62), [SIDE, L4], t=t8, logs=lg8)
_, lg8, g40 = run([12], EDGE(40), [SIDE, L4], t=t8, logs=lg8)
check("2j: turn hysteresis: 61 deg off starts the flank attack, 55 and 62 deg keep it (no flip at the 60 deg edge), "
      "only 40 deg (inside PK5_BACK_DEG 45) ends it: back to the wait",
      flank(g61) and flank(g55) and flank(g62) and pulled(g40) and PW.PK5_BACK_DEG == 45.0
      and len([x for x in lg8 if x.startswith("PK5: A1.3 attacks the open flank")]) == 1,
      (g55.get("A1.3"), g40.get("A1.3"), [x for x in lg8 if x.startswith("PK5")]))
t4, lg, _ = run(range(1, 6), GRIND)
run([6, 7, 8], BOUND, [SIDE, L4], t=t4, logs=lg)
_, lg, g = run([9], TURN, [SIDE, L4], t=t4, logs=lg)
_, lg, g = run([10], TURN, [SIDE, L4], t=t4, logs=lg, routing=("E1.2",))
check("2i: the pikes rout during the flank attack: PK5 lets go (no PK5 or PK4 group)",
      not flank(g) and not pulled(g) and any("ends its flank attack: the pikes E1.2 rout" in x for x in lg), g)

print("--- 3. frontal melee: winning stays, losing or even is pulled")
WIN = lambda k: {"E1.2": 150 - 4 * k, "A1.3": 150 if k < 8 else 149}   # noqa: E731  he loses 4 men a second
LOSE = lambda k: {"A1.3": 150 - 4 * k}   # noqa: E731
t5, lg, g = run(range(1, 11), GRIND, men=WIN)
check("3a: frontal and winning (he lost more, MK1 ratio at least 1.0): stays in, not in tac.pk1_free (NR1 keeps it)",
      not pulled(g) and g["A1.3"].get("task") == "attack" and "A1.3" not in t5.pk1_free
      and any(x.startswith("PK5: A1.3 stays in the frontal melee with the pikes E1.2 (winning") for x in lg),
      (g.get("A1.3"), [x for x in lg if "PK" in x]))
_, lg, g = run(range(1, 11), GRIND, men=LOSE)
check("3b: frontal and losing: today's PK4 pull", pulled(g) and abs(dist_p(g["A1.3"]) - HOLD) < 0.5, g.get("A1.3"))
_, lg, g = run(range(1, 11), GRIND)
_, lg2, g2 = run(range(1, 11), GRIND, men=lambda k: {"E1.2": 150 - 2 * (k >= 6), "A1.3": 150 - (k >= 6)})
check("3c: frontal and even (no losses either side, the KNOWN_FIXES grind; MK1 ratio 1.6 here) or his 2 men to our 1 "
      "(within MK1_LOSS_MEN): not winning, today's pull", pulled(g) and pulled(g2)
      and not any("stays in the frontal" in x for x in lg + lg2), (g.get("A1.3"), g2.get("A1.3")))
t6, lg, g = run(range(1, 11), BOUND, [SIDE, L4], men=WIN)
check("3d: frontal and winning while the pikes are bound: stays in (no wait)",
      not pulled(g) and "A1.3" not in t6.pk1_free, g.get("A1.3"))
st = {"tick": 10, "pa1_field": True, "by_id": {}}
n0 = len(lg)
LR.post(t6, None, dict(st, pa1_field=False), {"A1.3": ("attack", "E1.2", "melee")})
n1 = len(lg)
LR.post(t6, None, st, {"A1.3": ("attack", "E1.2", "melee")})
check("3e: LAD2 post (NR1 vs PK4 row): pa1_field false (siege, LAD1 off) says nothing; field: names the winning stay",
      n1 == n0 and len([x for x in lg[n1:] if x.startswith("LAD2: A1.3 frontal and winning against the pikes E1.2")])
      == 1, lg[n0:])

print("--- 4. switch off: PK4 as today")
PW.PK5_ON = False
_, lg, g = run(range(1, 6), BOUND, [SIDE, L4])
check("4a: PK5 off, pikes bound: A1.3 keeps fighting frontally (PK4 today), no PK5 line",
      not pulled(g) and any("PK4: A1.3 keeps fighting the pikes E1.2 frontally (A1.4" in x for x in lg)
      and not any(x.startswith("PK5") for x in lg), (g.get("A1.3"), lg))
t7, lg, _ = run(range(1, 6), GRIND)
_, lg, g = run([6], BOUND, [SIDE, L4], t=t7, logs=lg)
_, lg2, gw = run(range(1, 11), GRIND, men=WIN)
check("4b: PK5 off: a side hit releases a running pull into the front; a winning unit is pulled (today)",
      not pulled(g) and any("PK4: A1.3 attacks the pikes E1.2 again: A1.4" in x for x in lg) and pulled(gw),
      (g.get("A1.3"), gw.get("A1.3")))
PW.PK5_ON = True


# ---------------------------------------------------------------- 5. full-step guard: the KNOWN_FIXES PK4 chain
def game(on):
    """test_twai_pk4 game(): ticks 1-3 A1.2 holds E1.2, tick 4 the pikes turn (A1.2 SIDE), from tick 6 A1.3 stands in
    their new front; tick 16 A1.4 hits their side; tick 18 A1.3 stands at its wait spot; tick 21 the pikes turn to
    A1.4 (160 deg)."""
    PW.PK5_ON, BF.BF1_ON = on, False
    logs = []
    t = tactician(logs)
    pos = {"A1.1": (0, -200, 0), "A1.2": (0, 53, 0), "A1.3": (-60, 20, 0), "E1.1": (0, 600, 180),
           "E1.2": (0, 100, 180)}
    rows, pk4 = {}, {}
    old = T.PKB.apply

    def spy(tac, st, groups, foes):   # A1.3's group right after PK4 (before Tactician.step's 5 m grid)
        old(tac, st, groups, foes)
        pk4[st["tick"]] = copy.deepcopy(by_unit(groups).get("A1.3"))
    T.PKB.apply = spy
    a = math.atan2(-23.5, -8.6)   # A1.3's side of the pikes (from E1.2, about 250 deg)
    for k in range(1, 25):
        if k >= 4:
            pos["E1.2"] = (0, 100, 250)
        if k >= 6:
            pos["A1.3"] = (-23.5, 91.4, 70)
        if k >= 16:
            pos["A1.4"] = (8.5, 76.5, 340)   # in the pikes' side (90 deg off), in contact
        if k >= 18:
            pos["A1.3"] = (WAIT * math.sin(a), 100 + WAIT * math.cos(a), 70)
        if k >= 21:
            pos["E1.2"] = (0, 100, 160)   # the pikes turn to A1.4
        st = scene(k, pos)
        t.step(st)
        gs = copy.deepcopy(t.last_groups)
        rows[k] = (by_unit(gs), set(getattr(t, "pk1_free", ()) or ()), st, gs)
    BF.BF1_ON, PW.PK5_ON, T.PKB.apply = BF_OLD, True, old
    return t, logs, rows, pk4


print("--- 5. full step (Tactician.step, KNOWN_FIXES PK4 scene)")
t, logs, rows, pk4 = game(True)
g8 = rows[8][0].get("A1.3") or {}
check("5a: tick 8 (2 s in the pike front, pikes free): A1.3 pulled back as today (the KNOWN_FIXES grind does not "
      "return)", str(g8.get("name")).startswith("PK1 back (PK4)") and "A1.3" in rows[8][1], g8)
g17 = rows[17][0].get("A1.3") or {}
check("5b: tick 16-17 A1.4 hits the pikes' side: A1.3 stays out (pk1_free); the rounded order (Tactician.step's 5 m "
      "grid) lies at least the stand-off plus 3 m from the pikes (before PK5: 47 m and 50 m both became 47.4 m)",
      all("A1.3" in rows[k][1] for k in (16, 17)) and "(PK4)" in str(g17.get("name"))
      and all(WAIT <= dist_p(pk4[k]) < WAIT + 7.5 for k in (16, 17)) and abs(dist_p(pk4[15]) - HOLD) < 0.5
      and WAIT <= dist_p(g17) < WAIT + 7.5 and g17.get("to") == list(pk4[17]["to"])
      and any(x.startswith("PK5: A1.3 waits 25 m off the front of the pikes E1.2 (A1.4") for x in logs), g17)
g20 = rows[20][0].get("A1.3") or {}
check("5c: tick 18-20 at the wait spot: holds there (no attack into the front, no walking away)",
      all("A1.3" in rows[k][1] and (rows[k][0].get("A1.3") or {}).get("task") == "move" for k in (18, 19, 20))
      and WAIT <= dist_p(g20) < WAIT + 7.5, g20)
g22 = rows[22][0].get("A1.3") or {}
check("5d: tick 21 the pikes turn to A1.4: A1.3's final group attacks E1.2 (open flank), out of tac.pk1_free",
      g22.get("task") == "attack" and g22.get("target") == "E1.2" and "A1.3" not in rows[22][1]
      and any(x.startswith("PK5: A1.3 attacks the open flank of the pikes E1.2") for x in logs)
      and not any("PK5 error" in x or "PK4 error" in x for x in logs), g22)
t0, logs0, rows0, pk40 = game(False)
g0 = rows0[17][0].get("A1.3") or {}
check("5e: control PK5 off: tick 16 the side hit releases A1.3 into the front (today), no PK5 line",
      "(PK4)" not in str(g0.get("name")) and "A1.3" not in rows0[17][1] and not any(x.startswith("PK5") for x in logs0),
      g0)

print("PK5: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
