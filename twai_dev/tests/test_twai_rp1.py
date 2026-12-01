"""test_twai_rp1.py - RP1: attack orders in melee go out again every 5 game seconds; a unit whose attack target left
the contact attacks the enemy still in contact (twai_meleerepeat.py, hook in twai_general2.Commander.tick after the
NR1 gate). Synthetic states (positions in metres, bearing 0 = facing +z, types from twai_units.json).
Chain as in the commander: NR.gate -> MR.apply -> Executor.order_lines. Start: python twai_dev/tests/test_twai_rp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_meleerepeat as MR
import twai_noretreat as NR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
MR.RP1_ON = True   # the test pins the switch (S checks off)
MR.RP1_ATTACK_S = 5   # pin: the old 5 s interval (owner 23.11.); owner 01.12. made it 10 s, tested in test_twai_rp1p.py
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"sword": ("3c_Ala_Alani_Swordsmen", "inf"), "hoplite": ("GAR_Gre_Garrisoned_Hoplites", "inf"),
         "lancer": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}


def unit(uid, what, x, z, bearing=0.0, men=120, routing=False):
    typ, kind = TYPES[what]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": False,
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}


def losing(t, uid, now, men=120):
    t.hist[uid] = [(now - 12, men + 5), (now, men)]


def chain(t, ex, st, orders, gate=True):
    """NR gate (switch as set), RP1, order lines for the own units in the orders."""
    o = NR.gate(t, ex, st, orders) if gate else orders
    o = MR.apply(t, ex, st, o)
    return o, [l for l in ex.order_lines(st, o) if l[2:].split(",")[0] in orders]


ATT = ("attack", "E1.2", "melee")


# A: the 5 s repeat of an attack in melee (swordsmen A1.2 with E1.2 6 m in front)
def melee_scene(tick, ez=6.0):
    return scene(tick, [unit("A1.2", "sword", 0, 0), unit("E1.2", "sword", 0, ez, 180.0)])


logs = []
t, ex = T.Tactician(DB, log=logs.append), X.Executor()
_, l0 = chain(t, ex, melee_scene(100), {"A1.2": ATT})
_, l4 = chain(t, ex, melee_scene(104), {"A1.2": ATT})
_, l5 = chain(t, ex, melee_scene(105), {"A1.2": ATT})
check("A1 first attack goes out; 4 s later the same attack makes no line (executor de-dup, Executor.changed)",
      l0 == ["o=A1.2,attack,E1.2,melee"] and l4 == [], (l0, l4))
check("A2 5 s after the last send the same attack in melee goes out again", l5 == ["o=A1.2,attack,E1.2,melee"], l5)
check("A3 log 'RP1: A1.2 attack E1.2 repeated (in melee)'",
      logs.count("RP1: A1.2 attack E1.2 repeated (in melee)") == 1, logs)
_, l10 = chain(t, ex, melee_scene(110), {"A1.2": ATT})
_, l15 = chain(t, ex, melee_scene(115), {"A1.2": ATT})
_, l20 = chain(t, ex, melee_scene(120), {"A1.2": ATT})
check("A4 repeats at 110, 115, 120 (every 5 s), log at most once per 15 s (105, 120)",
      l10 == l15 == l20 == ["o=A1.2,attack,E1.2,melee"]
      and logs.count("RP1: A1.2 attack E1.2 repeated (in melee)") == 2, (l10, l15, l20, logs))
# fast speed: 4 ticks per step
t, ex = T.Tactician(DB), X.Executor()
seq = [chain(t, ex, melee_scene(k), {"A1.2": ATT})[1] for k in (200, 204, 208, 212, 216)]
check("A5 fast speed (4 ticks per step): repeats on the first step 5 game s or more after the send (208, 216)",
      [bool(s) for s in seq] == [True, False, True, False, True], seq)

# B: no repeat outside the melee or for another order
t, ex = T.Tactician(DB), X.Executor()
chain(t, ex, melee_scene(100, 20.0), {"A1.2": ATT})
_, lb = chain(t, ex, melee_scene(106, 20.0), {"A1.2": ATT})
check("B1 enemy 20 m away, no losses (no melee): no repeat", lb == [], lb)
t, ex = T.Tactician(DB), X.Executor()
far = scene(100, [unit("A1.2", "sword", 0, 0), unit("E1.2", "sword", 0, 6, 180.0), unit("E1.5", "sword", 0, 90)])
chain(t, ex, far, {"A1.2": ("attack", "E1.5", "melee")}, gate=False)
far["tick"] = 106
_, lb2 = chain(t, ex, far, {"A1.2": ("attack", "E1.5", "melee")}, gate=False)
check("B2 attack on a target out of contact (90 m) is no melee attack: no repeat", lb2 == [], lb2)
t, ex = T.Tactician(DB), X.Executor()
chain(t, ex, melee_scene(100), {"A1.2": ATT})
wd = ("withdraw",)
o, lb3 = chain(t, ex, melee_scene(106), {"A1.2": wd})
check("B3 a withdraw replaces the attack: untouched, sent once", o["A1.2"] == wd and len(lb3) == 1, (o, lb3))
t, ex = T.Tactician(DB), X.Executor()
t.hands_off = {"A1.2"}
chain(t, ex, melee_scene(100), {"A1.2": ATT})
_, lb4 = chain(t, ex, melee_scene(106), {"A1.2": ATT})
check("B4 hands-off unit: no repeat", lb4 == [], lb4)
t, ex = T.Tactician(DB), X.Executor()
t.hopeless = True
chain(t, ex, melee_scene(100), {"A1.2": ATT})
_, lb5 = chain(t, ex, melee_scene(106), {"A1.2": ATT})
check("B5 hopeless battle: no repeat", lb5 == [], lb5)


# C: point C, pikes hit front and rear, the front attacker is pulled away (hoplites A1.3 phalanx, NR1d keep)
def pikes(tick, front_z, rear=True, rear_routing=False):
    us = [unit("A1.3", "hoplite", 0, 0), unit("E1.2", "sword", 0, front_z, 180.0)]
    if rear:
        us.append(unit("E1.3", "sword", 0, -7, 0.0, routing=rear_routing))
    return scene(tick, us)


logs = []
t, ex = T.Tactician(DB, log=logs.append), X.Executor()
_, c0 = chain(t, ex, pikes(100, 6.0, rear=False), {"A1.3": ATT}, gate=False)   # the attack sent on the approach
losing(t, "A1.3", 101)
o1, c1 = chain(t, ex, pikes(101, 6.0), {"A1.3": ATT})
check("C1 phalanx in melee, front attacker in contact: NR1d keep, no line (no 5 s repeat under NR1d)",
      c0 == ["o=A1.3,attack,E1.2,melee"] and o1["A1.3"] == ("keep",) and c1 == [], (c0, o1, c1))
losing(t, "A1.3", 106)
o2, c2 = chain(t, ex, pikes(106, 60.0), {"A1.3": ATT})
check("C2 front attacker pulled away (60 m), rear attacker hits: attack on E1.3",
      o2["A1.3"] == ("attack", "E1.3", "melee") and c2 == ["o=A1.3,attack,E1.3,melee"], (o2, c2))
check("C3 log 'RP1: A1.3 target E1.2 out of contact, attacks E1.3 in contact (rear)'",
      "RP1: A1.3 target E1.2 out of contact, attacks E1.3 in contact (rear)" in logs, logs)
losing(t, "A1.3", 107)
o3, c3 = chain(t, ex, pikes(107, 60.0), {"A1.3": ATT})
check("C4 next tick: NR1d keep again, the game runs the attack on E1.3 (no flicker back)",
      o3["A1.3"] == ("keep",) and c3 == [], (o3, c3))
# no losses: no retarget
t, ex = T.Tactician(DB), X.Executor()
chain(t, ex, pikes(100, 6.0, rear=False), {"A1.3": ATT}, gate=False)
t.hist["A1.3"] = [(90, 120), (106, 120)]
oc, cc = chain(t, ex, pikes(106, 60.0), {"A1.3": ATT}, gate=False)
check("C5 no men lost: no retarget (the attack on E1.2 stays)", oc["A1.3"] == ATT and cc == [], (oc, cc))

# D: free role (lancers, NR1 leaves them alone): retarget, hold, repeat, back to the old target
logs = []
t, ex = T.Tactician(DB, log=logs.append), X.Executor()
cav = lambda k, fz: scene(k, [unit("A1.4", "lancer", 0, 0), unit("E1.2", "sword", 0, fz, 180.0),  # noqa: E731
                              unit("E1.3", "sword", 10, -5, 0.0)])
CATT = ("attack", "E1.2", "melee")
losing(t, "A1.4", 100)
chain(t, ex, cav(100, 6.0), {"A1.4": CATT})
losing(t, "A1.4", 103)
od, d1 = chain(t, ex, cav(103, 50.0), {"A1.4": CATT})
check("D1 lancers (free role): target left the contact, E1.3 hits the side/rear: attack on E1.3",
      od["A1.4"] == ("attack", "E1.3", "melee") and d1 == ["o=A1.4,attack,E1.3,melee"]
      and any(l.startswith("RP1: A1.4 target E1.2 out of contact, attacks E1.3") for l in logs), (od, d1, logs))
t.hist["A1.4"] = [(90, 120), (104, 120)]
od2, d2 = chain(t, ex, cav(104, 50.0), {"A1.4": CATT})
check("D2 next tick (no new losses): the retarget holds, no line", od2["A1.4"] == ("attack", "E1.3", "melee")
      and d2 == [], (od2, d2))
losing(t, "A1.4", 108)
_, d3 = chain(t, ex, cav(108, 50.0), {"A1.4": CATT})
check("D3 5 s after the retarget the attack on E1.3 is repeated", d3 == ["o=A1.4,attack,E1.3,melee"], d3)
od4, d4 = chain(t, ex, cav(109, 15.0), {"A1.4": CATT})
check("D4 E1.2 back in contact (15 m): the retarget ends, attack on E1.2 again", od4["A1.4"] == CATT
      and d4 == ["o=A1.4,attack,E1.2,melee"], (od4, d4))
t, ex = T.Tactician(DB), X.Executor()
losing(t, "A1.4", 100)
chain(t, ex, cav(100, 80.0), {"A1.4": CATT})
losing(t, "A1.4", 103)
od5, _ = chain(t, ex, cav(103, 50.0), {"A1.4": CATT})
check("D5 target never in contact (an approach): no retarget", od5["A1.4"] == CATT, od5)

# F (fix 01.12., iv3 scene 4 t=144: the RP1 repeat went out as E1.4's spear front turned to the rider A1.3 in its
# flank, a new charge into a spear front, I4): a rider's repeat into a spear front that faces it is not sent
def rider_spear(tick, bearing):
    return scene(tick, [unit("A1.4", "lancer", 0, 0), unit("E1.2", "hoplite", 0, 6, bearing)])


logs = []
t, ex = T.Tactician(DB, log=logs.append), X.Executor()
chain(t, ex, rider_spear(100, 0.0), {"A1.4": ATT})        # first attack into his rear goes out
_, f1 = chain(t, ex, rider_spear(105, 180.0), {"A1.4": ATT})   # 5 s later his spear front faces the rider
t2, ex2 = T.Tactician(DB), X.Executor()
chain(t2, ex2, rider_spear(100, 0.0), {"A1.4": ATT})
_, f2 = chain(t2, ex2, rider_spear(105, 0.0), {"A1.4": ATT})   # still his rear
check("F1 rider in melee, the spear front turned to it: no repeated charge (one log line); rear: repeated",
      f1 == [] and f2 == ["o=A1.4,attack,E1.2,melee"] and
      logs.count("RP1: A1.4 attack E1.2 not repeated (spear front turned to the rider)") == 1, (f1, f2, logs))

# S: switch off, byte-identical; errors
t, ex = T.Tactician(DB), X.Executor()
MR.RP1_ON = False
try:
    losing(t, "A1.4", 100)
    chain(t, ex, cav(100, 6.0), {"A1.4": CATT})
    losing(t, "A1.4", 106)
    orders = {"A1.4": CATT}
    st6 = cav(106, 50.0)
    before = dict(ex.last)
    back = MR.apply(t, ex, st6, orders)
    s_off = (back is orders and ex.last == before and not hasattr(t, "_rp1"))
    _, off_lines = chain(t, ex, cav(111, 6.0), {"A1.4": CATT})
finally:
    MR.RP1_ON = True
t2, ex2 = T.Tactician(DB), X.Executor()
losing(t2, "A1.4", 100)
l_a = ex2.order_lines(cav(100, 6.0), NR.gate(t2, ex2, cav(100, 6.0), {"A1.4": CATT}))
l_b = ex2.order_lines(cav(111, 6.0), NR.gate(t2, ex2, cav(111, 6.0), {"A1.4": CATT}))
check("S1 switch off: the same orders object back, ex.last untouched, no RP1 state", s_off)
check("S2 switch off: the lines are those of the chain without RP1 (no repeat at 11 s)",
      off_lines == [] and l_b == [] and l_a == ["o=A1.4,attack,E1.2,melee"], (off_lines, l_a, l_b))
logs = []
t = T.Tactician(DB, log=logs.append)
orders = {"A1.2": ATT}
res = MR.apply(t, X.Executor(), {"tick": 5, "units": [{"id": "A1.2"}]}, orders)
MR.apply(t, X.Executor(), {"tick": 6, "units": [{"id": "A1.2"}]}, orders)
check("S3 a broken state: orders unchanged, one error line", res is orders
      and sum(1 for l in logs if l.startswith("RP1: error")) == 1, logs)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
