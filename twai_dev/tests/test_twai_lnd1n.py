"""test_twai_lnd1n.py - LND1 fix 09.12. (15) (owner 09.12.: "the ships unloaded very late"; "the planner ships always sail
back a good distance, turn and only then land: send them to that distance + 10 m").
1. The water point lies LND1_TURN_M (116 = the farthest measured planner turn 106 m + 10) off the beach point; no open water
   there: the old T.SHIP_OFF_M point.
2. LND1_PROBE_SKIP_ON: on arrival the ship goes to the game AI planner at once (way C), no land line (probe ways B/B2 never
   landed a ship in five tests, Python then waited LND1_PROBE_S for nothing). The planner cannot take it: the old probe.
3. Fix (12)/(13) routing and harbour rules unchanged (toy walled city as test_twai_lnd1m).
Start: python twai_dev\\tests\\test_twai_lnd1n.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_EARLY_ON = False   # LND1 fix 13.12.: these checks pin the hand-over at the turn point and the bundle wait (early hand-over: test_twai_lnd1ea.py)
LND.LND1_LAST_ON = False   # LND1 fix 13.12.: these checks pin the way C hand-over at the turn point (the last metre: test_twai_lnd1lm.py)
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---- village scene as test_twai_lnd1j (roman_minor_port_b) ------------------------------------------------------------
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)
SHIP0 = (486.0, 251.0)


def vun(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


def vrun(ticks, hook, skip_on=True, probe_on=True, pre=None):
    p0, s0 = LND.LND1_PROBE_PLANNER_ON, LND.LND1_PROBE_SKIP_ON
    LND.LND1_PROBE_PLANNER_ON, LND.LND1_PROBE_SKIP_ON = probe_on, skip_on
    own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + 20, "inf") for i in range(5)]
    sh = {"A1.20": vun("A1.20", "3c_Aux_Archers", SHIP0[0], SHIP0[1], "ship")}
    his = [vun("E1.%d" % (i + 2), "Rom_Hastati", 20.0 + 25 * i, 120.0 + 15 * (i % 2), "inf") for i in range(6)]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = PZ, (PZ[0], PZ[1] + 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    t.roles = {u["id"]: "line1" for u in own}
    if pre:
        pre(t)
    out = {}
    try:
        for k in range(1, ticks + 1):
            hook(t, k, sh)
            _plan, abil = t.step(PF.mkst(own + list(sh.values()) + his, k), {})
            out[k] = list(abil or [])
    finally:
        LND.LND1_PROBE_PLANNER_ON, LND.LND1_PROBE_SKIP_ON = p0, s0
    return t, lg, out


def at_off(k0):
    def h(t, k, sh):
        j = t.ship_hand.get("A1.20")
        if j and k == k0:
            sh["A1.20"]["x"], sh["A1.20"]["z"] = j["off"]
    return h


def every(out, word, who="o=A1.20,"):
    return [(k, x) for k in sorted(out) for x in out[k] if word in x and x.startswith(who)]


PS = LND.LND1_PROBE_S
NO_REL = lambda out: not [x for k in out for x in out[k] if ",release" in x]  # noqa: E731

# ---- toy walled city as test_twai_lnd1m ---------------------------------------------------------------------------------
def water(x, z):
    if z > 400:
        return True
    if 200 <= x <= 600 and 100 <= z <= 400:
        return True
    return 190 <= x < 200 and 100 <= z <= 160


N = 512
FINE = np.zeros((N, N), dtype=bool)
for r in range(N):
    zc = 1024.0 - (r + 0.5) * 4.0
    for c in range(N):
        FINE[r, c] = water((c + 0.5) * 4.0 - 1024.0, zc)


class Walled:
    city = None
    nodes = {}
    plaza = (300.0, -100.0)
    walled = True

    def __init__(self, lines, x1=420.0):
        self.hint_lines = {19: lines, 36: []}
        self.x1 = x1

    def is_inside(self, x, z):
        return bool(z < 100.0 and 150.0 <= x <= self.x1)


HARB, NORTH = [(180.0, 100.0), (560.0, 100.0)], [(-400.0, 400.0), (-250.0, 400.0)]
S = (60.0, 480.0)


def ship(p, uid="A1.17"):
    return PF.un(uid, "3c_Aux_Archers", p[0], p[1], kind="ship")


def mkst(p, k, gp=(300.0, -100.0)):
    g = PF.un("A1.1", "Rom_Hastati", gp[0], gp[1], kind="inf")
    g["general"] = True
    return PF.mkst([ship(p), g, PF.un("E1.2", "Rom_Hastati", -900.0, -900.0, kind="inf")], k)


def new_tac(m):
    t = T.Tactician(PF.DB, log=lambda s: None)
    t.city = m
    LND.state(t)["sea"] = {"mid": id(m), "fine": FINE, "coarse": FINE.reshape(128, 4, 128, 4).all(axis=(1, 3)), "k": 4}
    return t


def pk(t, m, p, **kw):
    st = mkst(p, 15)
    return LND.pick(t, st, m, p, LND._his(t, st), LND.state(t), ship(p), city=True, **kw)


try:
    print("--- switches and the turn distance")
    check("N1 defaults: LND1_TURN_ON, LND1_TURN_M 116 (measured 106 + 10), LND1_PROBE_SKIP_ON",
          LND.LND1_TURN_ON is True and LND.LND1_TURN_M == 116.0 and LND.LND1_PROBE_SKIP_ON is True)
    check("N2 off_m() is LND1_TURN_M", LND.off_m() == LND.LND1_TURN_M, LND.off_m())
    LND.LND1_TURN_ON = False
    om_old = LND.off_m()
    LND.LND1_TURN_ON = True
    check("N3 switch off: off_m() is the old T.SHIP_OFF_M (80)", om_old == T.SHIP_OFF_M == 80.0, om_old)
    q0, off0, land0 = LND.target((0.0, 300.0), (0.0, 0.0), ((-50.0, 0.0), (50.0, 0.0)), [])
    check("N4 target: the water point lies 116 m off the beach point on the ship's side, the land point inland",
          abs(d(q0, off0) - 116.0) < 0.01 and off0[1] > 0 and land0[1] < 0, (off0, land0))

    print("--- village: way C at once at the turn point")
    t, lg, out = vrun(20, at_off(3))
    j = t.ship_hand.get("A1.20") or {}
    check("N5 the village water point lies LND1_TURN_M off the beach point (or the 80 m fallback)",
          j.get("off") is not None and (abs(d(j["off"], j["q"]) - 116.0) < 1.0 or abs(d(j["off"], j["q"]) - 80.0) < 1.0),
          j.get("off") and d(j["off"], j["q"]))
    df, ln = every(out, ",defend,"), every(out, ",land,")
    check("N6 no land line (no probe ways B/B2)", not ln, ln)
    check("N7 one defend line at the land point within 3 ticks of arrival (no 115 s wait)",
          len(df) == 1 and df[0][0] <= 6 and d(tuple(map(float, df[0][1].split(",")[2:4])), j["land"]) < 0.1, df)
    check("N8 the ship is with the planner: stage self, own step planner, no release",
          j.get("stage") == "self" and (j.get("own") or {}).get("step") == "planner" and NO_REL(out), j.get("own"))
    check("N9 log: way C, probe ways B/B2 skipped",
          any("LND1p: ship A1.20 way C: " in x and "skipped" in x for x in lg), [x for x in lg if "LND1" in x][-3:])

    print("--- the old probe where way C cannot take the ship")
    t, lg, out = vrun(PS + 10, at_off(3), skip_on=False)
    ln, df = every(out, ",land,"), every(out, ",defend,")
    check("N10 skip off: the old land line, way C only LND1_PROBE_S later",
          len(ln) == 1 and len(df) == 1 and df[0][0] - ln[0][0] == PS, (ln, df))
    t, lg, out = vrun(20, at_off(3), probe_on=False)
    check("N11 way C off (LND1_PROBE_PLANNER_ON False): the probe still runs (a land line, no defend line)",
          len(every(out, ",land,")) == 1 and not every(out, ",defend,"))
    t, lg, out = vrun(20, at_off(3), pre=lambda tc: LND.state(tc).update(pulled=True))
    check("N12 an army pull was seen (planner barred): the probe runs, no defend line",
          len(every(out, ",land,")) == 1 and not every(out, ",defend,"))

    print("--- the planner busy with another land point")
    t13 = T.Tactician(PF.DB, log=lambda s: None)
    lg13 = []
    t13.log = lg13.append
    t13.cap = lambda c: True
    t13.ship_hand = {"A1.9": {"land": (900.0, 900.0), "stage": "self", "own": {"step": "planner"}}}
    u13 = vun("A1.20", "3c_Aux_Archers", 100.0, 116.0, "ship")
    j13 = {"stage": "sail", "q": (100.0, 0.0), "land": (100.0, -30.0), "off": (100.0, 116.0)}
    t13.ship_hand["A1.20"] = j13
    LND.own_start(t13, {"tick": 50, "units": [u13]}, u13, j13, "is at its water point")
    check("N13 another ship holds the planner: no land line, step sea with wait, log 'waits'",
          not [x for x in t13.extra_lines if ",land," in x] and j13["own"]["step"] == "sea" and j13["own"]["wait"]
          and any("waits there until the game AI planner is free" in x for x in lg13), (t13.extra_lines, j13["own"]))

    print("--- fix (12)/(13) harbour and routing unchanged")
    M1 = Walled([HARB, NORTH])
    r1 = pk(new_tac(M1), M1, S, sea=True)
    check("N14 walled toy: pick still takes the harbour beach inside the walls",
          r1 is not None and r1["hin"] and r1["q"][1] == 100.0 and 180.0 <= r1["q"][0] <= 420.0, r1 and r1["q"])
    check("N15 its water point lies 116 m off the harbour beach point, in the bay",
          r1 is not None and abs(d(r1["off"], r1["q"]) - 116.0) < 1.0 and water(*r1["off"]), r1 and r1["off"])
    M2 = Walled([[(186.0, 100.0), (198.0, 100.0)], NORTH], x1=199.0)
    t2 = new_tac(M2)
    r2 = pk(t2, M2, S, sea=True)
    F2 = LND.state(t2).get("sea_f")
    check("N16 walled toy pocket: the inside beach, its water point snapped to a reached sea point",
          r2 is not None and r2["hin"] and r2["snap"] and F2 is not None and LND.sea_dist(F2, r2["off"]) is not None,
          r2 and (r2["q"], r2["off"]))
    sc0 = LND.sea_clear
    LND.sea_clear = lambda g, p, r_m=None: bool(p[1] <= 200.0 or p[1] > 400.0) and sc0(g, p, r_m)
    try:
        r3 = pk(new_tac(M1), M1, S, sea=True)
    finally:
        LND.sea_clear = sc0
    check("N17 no open water at the 116 m point: the old 80 m water point, still the inside harbour",
          r3 is not None and r3["hin"] and abs(d(r3["off"], r3["q"]) - 80.0) < 6.0, r3 and (r3["q"], r3["off"]))
    LND.LND1_TURN_ON = False
    r4 = pk(new_tac(M1), M1, S, sea=True)
    LND.LND1_TURN_ON = True
    check("N18 LND1_TURN_ON off: the old 80 m water point",
          r4 is not None and abs(d(r4["off"], r4["q"]) - 80.0) < 6.0, r4 and r4["off"])
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception: %s" % e)

print("RESULT: %d FAIL" % len(fails) if fails else "RESULT: all PASS")
sys.exit(len(fails))
