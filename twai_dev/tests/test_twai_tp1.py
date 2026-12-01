"""test_twai_tp1.py - TP1: a slower foot unit caught from behind turns on the pursuer within 20 m (twai_turnchaser.py,
hook in twai_general2.Commander.tick after the NR1 gate, before RP1). Synthetic states (positions in metres, bearing
0 = facing +z, types and speed_run from twai_units.json: swordsmen 2.0, hastati 3.2, lancers and horsemen 7.0,
archers 4.0). Chain as in the commander: NR.gate -> TC.apply -> MR.apply -> Executor.order_lines.
Start: python twai_dev/tests/test_twai_tp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_meleerepeat as MR
import twai_noretreat as NR
import twai_tactics as T
import twai_turnchaser as TC

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TC.TP1_ON = True   # the test pins the switch (S checks off)
TC.TP1B_ON = True  # TP1b: missile foot too (T checks)
MR.RP1_ON = True
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"sword": ("3c_Ala_Alani_Swordsmen", "inf"), "spear": ("Rom_Hastati_Early_Allied", "inf"),
         "lancer": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "horse": ("3c_Ala_Alani_Horsemen", "cav"),
         "archer": ("3c_Aux_Archers", "ranged"), "javfoot": ("3c_Gal_Gallic_Heavy_Skirmishers", "inf"),
         "horsearch": ("3c_Ala_Alani_Noblewomen_Archers", "cav"), "fasthorse": ("inv_ven_veneti_horsemen", "cav")}


def unit(uid, what, x, z, bearing=0.0, men=120, routing=False):
    typ, kind = TYPES[what]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": routing, "moving": True, "visible": True, "ammo": None, "general": False,
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}


def walk(t, uid, now, pts):
    """Position history: pts[i] = (seconds ago, x, z)."""
    t.poshist[uid] = [(now - a, x, z) for a, x, z in pts]


def chase(t, uid, now, z, speed=7.0, x=0.0):
    """uid rides straight up the z axis at `speed`, now at (x, z)."""
    walk(t, uid, now, [(5, x, z - 5 * speed), (2, x, z - 2 * speed), (1, x, z - speed), (0, x, z)])


AWAY = ("move", 0.0, 100.0, "run", 0.0, None)     # A1.2 marches north (+z), away from a pursuer in the south
CAUGHT = "TP1: A1.2 caught by E1.2 (18 m, E1.2 faster): attacks it"


def run(us, orders, t=None, ex=None, tick=300, nr=True):
    t = t or T.Tactician(DB, log=[].append)
    ex = ex or X.Executor()
    st = scene(tick, us)
    o = NR.gate(t, ex, st, orders) if nr else orders
    o = TC.apply(t, ex, st, o)
    o = MR.apply(t, ex, st, o)
    return o, [l for l in ex.order_lines(st, o) if l[2:].split(",")[0] in orders], t, ex


def tac(logs=None):
    return T.Tactician(DB, log=(logs if logs is not None else []).append)


# A: the owner case, swordsmen (2.0) march away, lancers (7.0) close in from behind
logs = []
t = tac(logs)
chase(t, "E1.2", 300, -18.0)
o, lines, t, ex = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": AWAY}, t)
check("A1 pursuer 18 m behind, faster, closing: attack on it", o["A1.2"] == ("attack", "E1.2", "melee")
      and lines == ["o=A1.2,attack,E1.2,melee"], (o, lines))
check("A2 log '%s'" % CAUGHT, CAUGHT in logs, logs)
t = tac()
chase(t, "E1.2", 300, -24.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -24, 0.0)], {"A1.2": AWAY}, t)
check("A3 24 m behind (over 20 m): no change (NR1b/NR1c may hold it, no attack)", o["A1.2"][0] != "attack", o)
t = tac()
chase(t, "E1.2", 300, -5.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -5, 0.0)], {"A1.2": AWAY}, t)
check("A4 pursuer already 5 m behind (fast speed jumped the 20 m): attack on it", o["A1.2"] == ("attack", "E1.2",
                                                                                                "melee"), o)

# B: no turn
t = tac()
chase(t, "E1.2", 300, -18.0, speed=2.0)
o, _, _, _ = run([unit("A1.2", "spear", 0, 0), unit("E1.2", "sword", 0, -18, 0.0)], {"A1.2": AWAY}, t)
check("B1 own unit faster (hastati 3.2 vs swordsmen 2.0): keeps running", o["A1.2"] == AWAY, o)
t = tac()
chase(t, "E1.2", 300, 18.0, speed=-7.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, 18, 180.0)], {"A1.2": AWAY}, t)
check("B2 the rider comes from the front of the march: no TP1 attack", o["A1.2"] == AWAY
      and "TP1" not in str(t.notes.get("A1.2")), o)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": AWAY})
check("B3 no position history (not closing): no TP1 attack", o["A1.2"][0] != "attack", o)
t = tac()
chase(t, "E1.2", 300, -18.0, speed=4.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "archer", 0, -18, 0.0)], {"A1.2": AWAY}, t)
check("B4 a missile unit behind (NR.CHASE_SKIP): no attack", o["A1.2"][0] != "attack", o)
t = tac()
chase(t, "E1.2", 300, -18.0)
o, _, _, _ = run([unit("A1.2", "horse", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": AWAY}, t)
check("B5 own horse (NR1 free role): left to its own rules", o["A1.2"] == AWAY, o)
# T: TP1b, missile foot (archers 4.0, javelin foot 2.0) turns on a faster pursuer; missile cavalry stays out
logs = []
t = tac(logs)
chase(t, "E1.2", 300, -18.0)
o, lines, _, _ = run([unit("A1.2", "archer", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": AWAY}, t)
check("T1 own archers caught from behind (TP1b): attack in melee mode", o["A1.2"] == ("attack", "E1.2", "melee")
      and lines and lines[0].endswith(",melee") and CAUGHT in logs, (o, lines, logs))
t = tac()
chase(t, "E1.2", 300, -18.0)
SHOOT = ("attack", "E1.5", "fire")   # shoots north at E1.5, the rider comes from behind
o, _, _, _ = run([unit("A1.2", "archer", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0),
                  unit("E1.5", "sword", 0, 90, 180.0)], {"A1.2": SHOOT}, t)
o2, _, _, _ = run([unit("A1.2", "archer", 0, 0), unit("E1.2", "lancer", 0, -12, 0.0),
                   unit("E1.5", "sword", 0, 90, 180.0)], {"A1.2": SHOOT}, t, tick=301)
check("T2 shooting archers (fire order) turn and stay latched on the pursuer",
      o["A1.2"] == ("attack", "E1.2", "melee") and o2["A1.2"] == ("attack", "E1.2", "melee"), (o, o2))
t = tac()
chase(t, "E1.2", 300, -18.0)
o, _, _, _ = run([unit("A1.2", "javfoot", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": AWAY}, t)
o3, _, _, _ = run([unit("A1.2", "horsearch", 0, 0), unit("E1.2", "fasthorse", 0, -18, 0.0)], {"A1.2": AWAY}, tac())
check("T3 javelin foot turns (TP1b), missile cavalry keeps its order", o["A1.2"] == ("attack", "E1.2", "melee")
      and o3["A1.2"] == AWAY, (o, o3))
TC.TP1B_ON = False
try:
    t = tac()
    chase(t, "E1.2", 300, -18.0)
    o, _, _, _ = run([unit("A1.2", "archer", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": AWAY}, t)
    o4, _, _, _ = run([unit("A1.2", "archer", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0),
                       unit("E1.5", "sword", 0, 90, 180.0)], {"A1.2": SHOOT}, tac(), nr=False)
finally:
    TC.TP1B_ON = True
check("T4 TP1B_ON False: archers left to their own rules (old TP1)", o["A1.2"] == AWAY and o4["A1.2"] == SHOOT,
      (o, o4))
t = tac()
chase(t, "E1.2", 300, -18.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0),
                  unit("E1.4", "sword", 0, 6, 180.0)], {"A1.2": AWAY}, t)
check("B6 in melee with another enemy (E1.4 6 m in front): TP1 leaves it to NR1 (attack E1.4 or E1.2 by NR1)",
      "TP1" not in str(t.notes.get("A1.2")), (o, t.notes.get("A1.2")))
t = tac()
chase(t, "E1.2", 300, -18.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": ("withdraw",)}, t)
check("B7 withdraw order: untouched", o["A1.2"] == ("withdraw",), o)
t = tac()
t.hands_off = {"A1.2"}
chase(t, "E1.2", 300, -18.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": AWAY}, t)
check("B8 hands-off unit: untouched", o["A1.2"] == AWAY, o)

# C: standing units
HALT = ("halt", 0.0, 0.0, 0.0, None)
t = tac()
chase(t, "E1.2", 300, -15.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0, 0.0), unit("E1.2", "lancer", 0, -15, 0.0)], {"A1.2": HALT}, t)
check("C1 standing (halt, facing north), rider closes from the rear within 20 m: attack on it",
      o["A1.2"] == ("attack", "E1.2", "melee"), o)
t = tac()
chase(t, "E1.2", 300, -15.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0, 180.0), unit("E1.2", "lancer", 0, -15, 0.0)], {"A1.2": HALT}, t)
check("C2 standing and facing the rider (in front): no TP1 attack", o["A1.2"] == HALT, o)

# D: latch and the NR1b/NR1c chase guard
logs = []
t, ex = tac(logs), X.Executor()
chase(t, "E1.2", 300, -18.0)
run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)], {"A1.2": AWAY}, t, ex)
walk(t, "E1.2", 301, [(5, 0, -40), (1, 0, -10), (0, 0, -10)])   # stopped 10 m off: no closing reading
o, l1, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -10, 0.0)], {"A1.2": AWAY}, t, ex, 301)
check("D1 latch: the pursuer stopped closing 10 m off, the attack stays (no line, no second log)",
      o["A1.2"] == ("attack", "E1.2", "melee") and l1 == [] and logs.count(CAUGHT) == 1, (o, l1, logs))
o, l2, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -10, 0.0, routing=True)],
                  {"A1.2": AWAY}, t, ex, 302)
check("D2 the pursuer routs: latch ends, the march goes on", o["A1.2"] == AWAY and len(l2) == 1, (o, l2))
logs = []
t = tac(logs)
chase(t, "E1.2", 300, -19.0)
o, _, _, _ = run([unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -19, 0.0)], {"A1.2": AWAY}, t)
check("D3 NR1c chase guard holds it first (halt, 30 m), TP1 attack wins inside 20 m",
      any(l.startswith("NR1c: A1.2 does not march away") for l in logs) and o["A1.2"] == ("attack", "E1.2", "melee")
      and any(l.startswith("TP1: A1.2 caught by E1.2 (19 m") for l in logs), (o, logs))

# S: switch off, byte-identical; errors
t1, ex1 = tac(), X.Executor()
chase(t1, "E1.2", 300, -18.0)
us = [unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, -18, 0.0)]
TC.TP1_ON = False
try:
    st = scene(300, us)
    g = NR.gate(t1, ex1, st, {"A1.2": AWAY})
    back = TC.apply(t1, ex1, st, g)
    off = ex1.order_lines(st, back)
    s1 = back is g and not hasattr(t1, "_tp1")
finally:
    TC.TP1_ON = True
t2, ex2 = tac(), X.Executor()
chase(t2, "E1.2", 300, -18.0)
st2 = scene(300, [dict(u) for u in us])
ref = ex2.order_lines(st2, NR.gate(t2, ex2, st2, {"A1.2": AWAY}))
check("S1 switch off: the same orders object back, no TP1 state", s1)
check("S2 switch off: the lines equal the chain without TP1 (NR1c halt)", off == ref and off and "attack" not in off[0],
      (off, ref))
logs = []
t = tac(logs)
orders = {"A1.2": AWAY}
res = TC.apply(t, X.Executor(), {"tick": 5, "units": [{"id": "A1.2"}]}, orders)
TC.apply(t, X.Executor(), {"tick": 6, "units": [{"id": "A1.2"}]}, orders)
check("S3 a broken state: orders unchanged, one error line", res is orders
      and sum(1 for l in logs if l.startswith("TP1: error")) == 1, logs)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
