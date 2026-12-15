"""test_twai_lnd1m.py - LND1 fix 09.12. (13) (owner 09.12.: "in walled cities the city harbour inside the walls must always be
chosen, also when attacking a city"). After fix (12) both defender ships on greek_port_a (Taras) took a beach outside the
walls by the total-time rule.
1. pick in a walled city model ranks only harbour beaches inside the walls (no SIEGE_LAND_MAX_M limit); an inside beach
   without a water point the ship reaches by sea snaps to the nearest reached sea point.
2. switch_beach switches only between inside harbour beaches.
3. twai_landatt: landing places inside the walls only; rule 1 (few) does not apply to a walled city with a harbour.
4. A walled city without an inside harbour beach: the old choice with one log line.
5. The real greek_port_a map (skipped without twai_karten).
Start: python twai_dev\\tests\\test_twai_lnd1m.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
import twai_landatt as LA  # noqa: E402
import twai_tactics as T  # noqa: E402
LND.LND1_HARB_NOWAIT_ON = False   # fix 11.12.: this check pins the 09.12. (13) mode wait; the new mode: test_twai_lnd1q.py
LND.LND1_NOW_ON = False   # fix 11.12.

fails, skipped = [], []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def skip(name, why):
    print("SKIP  " + name + "  (" + why + ")")
    skipped.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---- toy sea (as test_twai_lnd1l): sea north of z 400, a bay x 200..600 / z 100..400, a narrow corner pocket ------------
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
    """The city south of the harbour beach (z < 100, x 150..420): the harbour beach x 180..420 is inside."""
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


def new_tac(m, grid=True):
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.city = m
    s = LND.state(t)
    if grid:
        s["sea"] = {"mid": id(m), "fine": FINE, "coarse": FINE.reshape(128, 4, 128, 4).all(axis=(1, 3)), "k": 4}
    else:
        s["sea"] = {"mid": id(m), "fine": None}
    return t, lg


def pk(t, m, p, **kw):
    st = mkst(p, 15)
    return LND.pick(t, st, m, p, LND._his(t, st), LND.state(t), ship(p), city=True, **kw)


# ---- 1. toy: the inside harbour beach, also far beyond SIEGE_LAND_MAX_M --------------------------------------------------
M1 = Walled([HARB, NORTH])
t1, lg1 = new_tac(M1)
r1 = pk(t1, M1, S, sea=True)
check("toy: the walled city has a harbour beach inside", LND.walled_model(M1) and LND.has_harbour(M1, LND.state(t1)))
check("toy: pick takes a harbour beach inside the walls", r1 is not None and r1["hin"] and r1["q"][1] == 100.0
      and 180.0 <= r1["q"][0] <= 420.0, r1 and r1["q"])
FAR = (-750.0, 480.0)
t1b, _lg = new_tac(M1)
r1b = pk(t1b, M1, FAR, sea=True)
check("toy: a ship %.0f m off (over SIEGE_LAND_MAX_M) still takes the inside harbour, not the near north beach" %
      d(FAR, (200.0, 100.0)), r1b is not None and r1b["hin"] and r1b["q"][1] == 100.0, r1b and r1b["q"])
LND.LND1_HARBOUR_ON = False
t1c, _lg = new_tac(M1)
r1c = pk(t1c, M1, FAR, sea=True)
LND.LND1_HARBOUR_ON = True
check("toy, LND1_HARBOUR_ON off: the old pick (the north beach)", r1c is not None and r1c["q"][1] == 400.0
      and not r1c["hin"], r1c and r1c["q"])

# ---- 1b. toy: only the corner pocket is an inside beach: its water point is snapped to a reached sea point --------------
M2 = Walled([[(186.0, 100.0), (198.0, 100.0)], NORTH], x1=199.0)
t2, lg2 = new_tac(M2)
r2 = pk(t2, M2, S, sea=True)
check("toy pocket: the inside beach is taken, not the north beach", r2 is not None and r2["hin"] and r2["q"][1] == 100.0,
      r2 and r2["q"])
F2 = LND.state(t2).get("sea_f")
check("toy pocket: its water point is snapped to a sea point the ship reaches",
      r2 is not None and r2["snap"] and F2 is not None and LND.sea_dist(F2, r2["off"]) is not None
      and LND.sea_route(F2, r2["off"]) is not None, r2 and (r2["off"], r2["snap"]))

# ---- 2. switch_beach: only between inside harbour beaches ---------------------------------------------------------------
t3, lg3 = new_tac(M1)
j3 = {"stage": "sail", "t": 1, "q": (300.0, 100.0), "off": (300.0, 150.0), "land": (300.0, 70.0), "chk": 1, "pc": S, "n": 1}
t3.ship_hand["A1.17"] = j3
ok3 = LND.switch_beach(t3, mkst(S, 20), ship(S), j3, "test")
check("switch: the only inside harbour line given up: no switch to the outside beach", not ok3 and j3["q"] == (300.0, 100.0),
      (ok3, j3["q"]))
M3 = Walled([HARB, [(440.0, 100.0), (560.0, 100.0)], NORTH], x1=560.0)
M3.hint_lines[19][0] = [(180.0, 100.0), (420.0, 100.0)]
t4, lg4 = new_tac(M3)
j4 = {"stage": "sail", "t": 1, "q": (300.0, 100.0), "off": (300.0, 150.0), "land": (300.0, 70.0), "chk": 1, "pc": S, "n": 1}
t4.ship_hand["A1.17"] = j4
ok4 = LND.switch_beach(t4, mkst(S, 20), ship(S), j4, "test")
check("switch: two inside harbour lines: it switches to the other inside one",
      ok4 and j4["q"][1] == 100.0 and j4["q"][0] >= 440.0, (ok4, j4["q"]))
check("switch: the walled-city log line", any("walled city: harbour beach inside the walls" in x and "(switch)" in x
                                              for x in lg4), [x for x in lg4 if "LND1" in x])

# ---- 3. a walled city without an inside harbour beach: the old choice, one log line ------------------------------------
M5 = Walled([HARB, NORTH], x1=-2000.0)
t5, lg5 = new_tac(M5)
r5 = pk(t5, M5, FAR, sea=True)
r5b = pk(t5, M5, FAR, sea=True)
check("no inside harbour: the old pick (the north beach)", r5 is not None and r5["q"][1] == 400.0 and not r5["hin"],
      r5 and r5["q"])
check("no inside harbour: one log line only", sum("no harbour beach inside the walls" in x for x in lg5) == 1, lg5)

# ---- 4. twai_landatt: rule 1 off in a walled city with a harbour; landing places inside ---------------------------------
import twai_cityatt as CA  # noqa: E402
_pr = CA.power_ratio
CA.power_ratio = lambda tac, st: (100.0, 1000.0)
t6, lg6 = new_tac(M1)
mode6 = LA._mode(t6, mkst(S, 15), True)
t6b, _lg = new_tac(M5)
mode6b = LA._mode(t6b, mkst(S, 15), True)
CA.power_ratio = _pr
check("landatt: few own troops, walled city with a harbour: wait (no rule 1)", mode6 == "wait", (mode6, lg6))
check("landatt: few own troops, walled city without a harbour inside: rule 1 as before", mode6b == "few", mode6b)
sl6, _ap = LA._slots(t6, M1, True)
check("landatt: all landing places are inside harbour beaches",
      sl6 and all(LND.harbour_in(M1, x["q"], x["seg"]) for x in sl6) and all(x["q"][0] <= 420.0 for x in sl6),
      [x["q"] for x in sl6])
check("landatt: the walled-city log line", any("walled city: harbour beach inside the walls" in x and "attack" in x
                                               for x in lg6), [x for x in lg6 if "LND1" in x])

# ---- 5. the real map greek_port_a (Taras) ------------------------------------------------------------------------------
try:
    import twai_paths as P
    import twai_stadt as SD
    KARTEN = P.data_path(P.game_dir() or ".", "twai_karten")
    RM = SD.CityModel.get(KARTEN, "settlement_greek_ports/greek_port_a", "small") if os.path.isdir(KARTEN) else None
except Exception as e:  # noqa: BLE001
    RM, KARTEN = None, str(e)
if RM is None:
    skip("real map greek_port_a", "twai_karten missing: %s" % KARTEN)
else:
    t7, lg7 = new_tac(RM, grid=False)
    LND.state(t7)["sea"] = None
    S7 = (134.0, 655.0)
    st7 = mkst(S7, 15, gp=(136.0, 37.0))
    b7 = LND.city_target(t7, st7, ship(S7))
    check("real map: walled, with a harbour beach inside", LND.walled_model(RM) and LND.has_harbour(RM, LND.state(t7)))
    check("real map: the defender ship picks an inside harbour beach, not the headland beach (317, 538)",
          b7 is not None and d(b7[0], (317.0, 538.0)) > 100 and b7[0][1] < 260
          and any(LND.harbour_in(RM, b7[0], seg) for pl in LND.beach_lines(RM)[0] for seg in zip(pl, pl[1:])
                  if LND._on_line(b7[0], [seg[0], seg[1]], 1.0)), b7)
    check("real map: its water point has a sea way; the log line",
          b7 is not None and LND.sea_dist(LND.state(t7)["sea_f"], b7[1]) is not None
          and any("walled city: harbour beach inside the walls" in x for x in lg7), [x for x in lg7 if "LND1" in x])
    st7b = mkst(S7, 16, gp=(136.0, 37.0))
    r7b = LND.pick(t7, st7b, RM, S7, LND._his(t7, st7b), LND.state(t7), ship(S7), city=True, sea=True,
                   avoid=[b7[0]] if b7 else ())
    check("real map: a second ship (first beach point kept clear) also lands in the inside harbour",
          r7b is not None and r7b["hin"] and d(r7b["q"], (317.0, 538.0)) > 100, r7b and r7b["q"])
    sl7, _ap = LA._slots(t7, RM, True)
    check("real map: the attacker's landing places are all inside harbour beaches",
          sl7 and all(LND.harbour_in(RM, x["q"], x["seg"]) for x in sl7), [x["q"] for x in sl7][:5])
    hl7 = [i for i, pl in enumerate(LND.beach_lines(RM)[0]) if any(LND.harbour_in(RM, q, sg) for q, sg in LND._samples(pl))]
    check("real map: only the harbour line (z 160..235) has inside beach points", len(hl7) == 1
          and all(160 < p[1] < 240 for p in LND.beach_lines(RM)[0][hl7[0]]), hl7)
    # the lnd1l scene (general at (150, -100)): switch off the old pick is outside, on the inside harbour; no switch out
    res = {}
    for on in (False, True):
        LND.LND1_HARBOUR_ON = on
        t8, lg8 = new_tac(RM, grid=False)
        LND.state(t8)["sea"] = None
        st8 = mkst(S7, 15, gp=(150.0, -100.0))
        b8 = LND.city_target(t8, st8, ship(S7))
        j8 = {"stage": "sail", "t": 1, "q": b8[0], "off": b8[1], "land": b8[2], "chk": 1, "pc": S7, "n": 1}
        t8.ship_hand["A1.17"] = j8
        res[on] = (b8[0], LND.switch_beach(t8, mkst(S7, 20, gp=(150.0, -100.0)), ship(S7), j8, "test"), j8["q"])
    LND.LND1_HARBOUR_ON = True
    check("real map, general at (150, -100): off an outside beach, on the inside harbour beach",
          res[False][0][1] > 260 and res[True][0][1] < 240, res)
    check("real map: switch_beach from the inside harbour does not leave it (no other inside line)",
          not res[True][1] and res[True][2] == res[True][0], res[True])

print("\nRESULT lnd1m: %d failures%s" % (len(fails), (", %d skipped" % len(skipped)) if skipped else ""))
sys.exit(len(fails))
