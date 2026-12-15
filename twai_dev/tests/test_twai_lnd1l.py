"""test_twai_lnd1l.py - LND1 fix 08.12. (12) (owner game test 20261208_232317, walled port city Taras, TWAI defends: "the
ships sail toward the harbour but not into it; they stopped half way").
Cause: the water point (277, 287) lies 80 m off the west end of the harbour beach, in the inner bay corner (25 m of radar
water round it; 204318: the ship stood 99 m short at (368, 326), where the game AI planner had put it). The straight sail
order from the north ran over the headland: the ships stood still 340 to 400 m off at its north coast, the re-sails
repeated the same dead goto, the landing probe started 418 m off.
1. city_target's pick (sea=True) takes only water points with LND1_ROUTE_CLEAR_M of radar water round them and a sea way
   from the ship, ranked by that sea way; twai_landatt's pick (sea=False) stays as before.
2. sail_watch sails the sea route over turn points instead of the straight goto over land.
3. A ship that stands still far off after a re-sail takes the next beach (switch_beach), not the same goto again.
4. own_start: no landing probe farther than LND1_PROBE_NEAR_M from the water point while a switch is left.
5. The real greek_port_a map (skipped without twai_karten).
Start: python twai_dev\\tests\\test_twai_lnd1l.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
import twai_tactics as T  # noqa: E402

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


# ---- a small Taras: sea north of z 400, a headland west of x 200, a bay east of it (x 200..600, z 100..400), a narrow
# corner pocket (x 190..200, z 100..160), the harbour beach along z 100, a beach far west on the headland's north coast --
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


class Model:
    city = None
    nodes = {}
    plaza = (150.0, -100.0)
    hint_lines = {19: [[(180.0, 100.0), (560.0, 100.0)], [(-400.0, 400.0), (-250.0, 400.0)]], 36: []}


M = Model()
HARB, NORTH = M.hint_lines[19]
S = (60.0, 480.0)                 # the ship north of the headland
GEN = (150.0, -100.0)


def on_land(p):
    return not water(*p)


def leg_dry(a, b):
    n = int(d(a, b) / 4.0) + 1
    return any(on_land((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)) for i in range(n + 1))


def ship(p):
    return PF.un("A1.17", "3c_Aux_Archers", p[0], p[1], kind="ship")


def gen():
    g = PF.un("A1.1", "Rom_Hastati", GEN[0], GEN[1], kind="inf")
    g["general"] = True
    return g


def foe():
    return PF.un("E1.2", "Rom_Hastati", -900.0, -900.0, kind="inf")


def new_tac(grid=True):
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.city = M
    s = LND.state(t)
    if grid:
        k = 4
        s["sea"] = {"mid": id(M), "fine": FINE, "coarse": FINE.reshape(N // k, k, N // k, k).all(axis=(1, 3)), "k": k}
    else:
        s["sea"] = {"mid": id(M), "fine": None}
    return t, lg


def mkst(p, k):
    return PF.mkst([ship(p), gen(), foe()], k)


def moves(lines):
    for x in lines:
        f = x[2:].split(",")
        if f[0] == "A1.17" and f[1] == "move":
            return float(f[2]), float(f[3])
    return None


def run(ticks, t, stuck=None, v=8.0):
    """Tactician.ship_handover alone; the ship sails v m per tick toward its last move order (stuck: it never moves)."""
    pos, goal, out = S, None, {}
    for k in range(1, ticks + 1):
        t.extra_lines = []
        t.ship_handover(mkst(pos, k))
        out[k] = list(t.extra_lines)
        mv = moves(out[k])
        if mv:
            goal = mv
        if goal and not stuck and d(pos, goal) > 0:
            st_ = min(v, d(pos, goal))
            pos = (pos[0] + (goal[0] - pos[0]) / d(pos, goal) * st_, pos[1] + (goal[1] - pos[1]) / d(pos, goal) * st_)
        out[k] = (list(out[k]), pos)
    return out


# ---- 1. the beach choice --------------------------------------------------------------------------------------------
t0, lg0 = new_tac()
st0 = mkst(S, 15)
old = LND.pick(t0, st0, M, S, LND._his(t0, st0), LND.state(t0), ship(S), city=True)
check("as before (twai_landatt, sea=False): the harbour corner nearest the ship, its water point on land or < 40 m water",
      old is not None and old["q"][0] < 200 and not LND.sea_clear(LND.state(t0)["sea"], old["off"]), old and old["off"])
new = LND.pick(t0, st0, M, S, LND._his(t0, st0), LND.state(t0), ship(S), city=True, sea=True)
F0 = LND.state(t0).get("sea_f")
check("sea=True: a water point with %.0f m of water round it" % LND.LND1_ROUTE_CLEAR_M,
      new is not None and LND.sea_clear(F0["g"], new["off"]), new and new["off"])
check("... reached by sea from the ship (sea way longer than the straight line over the headland)",
      new is not None and new.get("routed") and new["sea_m"] > d(S, new["off"]) + 20, new and (new["sea_m"],
                                                                                         d(S, new["off"])))
check("... on the harbour beach, east of the corner", new is not None and new["q"][1] == 100.0 and new["q"][0] > 200,
      new and new["q"])
rt0 = LND.sea_route(F0, new["off"])
check("sea route: at least one turn point, every leg over water",
      bool(rt0) and not any(leg_dry(a, b) for a, b in zip([S] + rt0, rt0 + [new["off"]])), rt0)
t1, lg1 = new_tac()
bt = LND.city_target(t1, mkst(S, 15), ship(S))
r1 = LND.state(t1).get("route", {}).get("A1.17")
check("city_target keeps the route for sail_watch and logs the sea way",
      bt is not None and r1 is not None and r1["vias"] and any("sea way" in x and "round land" in x for x in lg1),
      [x for x in lg1 if "LND1" in x])

# ---- 2. the sail stage follows the route ---------------------------------------------------------------------------
t2, lg2 = new_tac()
o2 = run(200, t2)
j2 = t2.ship_hand["A1.17"]
first = moves(o2[1][0])
check("first order goes to the first turn point, not straight over the headland",
      first is not None and d(first, j2["off"]) > 30 and not leg_dry(S, first), (first, j2["off"]))
km = [k for k in sorted(o2) if moves(o2[k][0])]
check("the turn points come one by one, then the water point", len(km) >= 2 and moves(o2[km[-1]][0]) == tuple(j2["off"]),
      [(k, moves(o2[k][0])) for k in km])
kl = next((k for k in sorted(o2) if any(",land," in x for x in o2[k][0])), None)
check("the ship reaches its water point and the landing probe starts there",
      kl is not None and d(o2[kl][1], j2["off"]) <= T.SHIP_ARRIVE_M + 8.0, kl and (o2[kl][1], j2["off"]))
check("no move order over land on its way", not any(leg_dry(o2[k][1], moves(o2[k][0])) for k in km if k > 1),
      [(k, o2[k][1], moves(o2[k][0])) for k in km])

# ---- 3. it stands still far off: one re-sail, then the next beach (no repeat of the dead goto) ----------------------
t3, lg3 = new_tac()
o3 = run(150, t3, stuck=True)
j3 = t3.ship_hand["A1.17"]
sw = [x for x in lg3 if "takes the next beach" in x]
check("stands still short of its turn point: sails to it again once (re-sail 1)",
      any("short of its turn point" in x and "again (re-sail 1" in x for x in lg3), [x for x in lg3 if "LND1s" in x][:3])
check("then it gives the harbour line up and takes the next beach (the headland's north coast)",
      bool(sw) and j3["q"][1] == 400.0 and j3.get("swn") == 1, (sw, j3["q"]))
straight = [k for k in sorted(o3) if moves(o3[k][0]) and leg_dry(S, moves(o3[k][0]))]
check("no move order straight over land (no dead goto repeated)", not straight, straight)
ksw = next((k for k in sorted(o3) if moves(o3[k][0]) == tuple(j3["off"])), None)
kl3 = next((k for k in sorted(o3) if any(",land," in x for x in o3[k][0])), None)
check("after the switch the move goes to the new water point; no landing probe before the switch",
      ksw is not None and (kl3 is None or kl3 > ksw), (ksw, kl3, j3["off"]))

# ---- 4. own_start: no probe far off while a switch is left -----------------------------------------------------------
t4, lg4 = new_tac()
HQ, HOFF, HLAND = (182.0, 100.0), (182.0, 180.0), (182.0, 60.0)   # the corner (no sea way)
j4 = t4.ship_hand["A1.17"] = {"stage": "sail", "t": 1, "q": HQ, "off": HOFF, "land": HLAND, "p0": S, "chk": 1, "pc": S,
                              "n": 2, "far": 0.0, "up": 0}
t4.extra_lines = []
t4.hand_to_game(mkst(S, 160), ship(S), j4, "does not move any more (300 m left)")
check("hand-over 300+ m off: no landing probe, it takes the nearest beach it reaches by sea",
      not any(",land," in x for x in t4.extra_lines) and j4["stage"] == "sail" and j4.get("swn") == 1
      and any("takes the nearest beach" in x for x in lg4), (t4.extra_lines, j4["stage"], [x for x in lg4 if "LND1" in x]))
check("... its new water point is the nearest (the headland's north coast), a move goes out",
      j4["q"][1] == 400.0 and moves(t4.extra_lines) is not None, (j4["q"], t4.extra_lines))
j4b = t4.ship_hand["A1.17"] = dict(j4, stage="sail", q=HQ, off=HOFF, land=HLAND, swn=LND.LND1_ROUTE_SWITCH_N)
t4.extra_lines = []
t4.hand_to_game(mkst(S, 170), ship(S), j4b, "does not move any more (300 m left)")
check("after %d switches the probe runs as before" % LND.LND1_ROUTE_SWITCH_N,
      any(",land," in x for x in t4.extra_lines) and j4b["stage"] == "self", t4.extra_lines)

# ---- 5. no radar water / no city: as before --------------------------------------------------------------------------
t5, lg5 = new_tac(grid=False)
r5 = LND.pick(t5, mkst(S, 15), M, S, LND._his(t5, mkst(S, 15)), LND.state(t5), ship(S), city=True, sea=True)
check("no radar water: pick(sea=True) is the old pick", r5 is not None and old is not None and r5["q"] == old["q"]
      and not r5["routed"], r5 and r5["q"])
check("no radar water: no turn points, no switch", LND._vias(t5, mkst(S, 15), ship(S), {"off": HOFF}) is None
      and not LND.switch_beach(t5, mkst(S, 15), ship(S), dict(j4, swn=0), "test"))
POND = np.zeros((N, N), dtype=bool)
POND[100:120, 260:280] = True   # a pond round the ship only
t6, lg6 = new_tac()
LND.state(t6)["sea"] = {"mid": id(M), "fine": POND, "coarse": POND.reshape(128, 4, 128, 4).all(axis=(1, 3)), "k": 4}
P6 = ((270 + 0.5) * 4.0 - 1024.0, 1024.0 - (110 + 0.5) * 4.0)
r6 = LND.pick(t6, mkst(P6, 15), M, P6, LND._his(t6, mkst(P6, 15)), LND.state(t6), ship(P6), city=True, sea=True)
check("no water point reached by sea: the old straight pick, not None", r6 is not None and not r6["routed"], r6)

# ---- 6. the real map greek_port_a (Taras, 20261208_232317) ----------------------------------------------------------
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
    t7, lg7 = new_tac(grid=False)
    t7.city = RM
    LND.state(t7)["sea"] = None
    g7 = LND.sea_grid(t7, RM)
    check("real map: (277, 287) has under %.0f m of radar water round it, (368, 326) has it" % LND.LND1_ROUTE_CLEAR_M,
          g7 is not None and not LND.sea_clear(g7, (277.0, 287.0)) and LND.sea_clear(g7, (368.0, 326.0)))
    S7 = (134.0, 655.0)
    b7 = LND.city_target(t7, mkst(S7, 15), ship(S7))
    check("real map: the ship at (134, 655) picks a water point with %.0f m of water and a sea way" %
          LND.LND1_ROUTE_CLEAR_M, b7 is not None and d(b7[1], (277.0, 287.0)) > 40 and LND.sea_clear(g7, b7[1]),
          [x for x in lg7 if "LND1" in x])
    v7 = LND._vias(t7, mkst((280.0, 629.0), 20), ship((280.0, 629.0)), {"off": (277.0, 287.0)})
    check("real map: from (280, 629) the old water point (277, 287) has no sea way (switch, no repeat goto)",
          v7 is False, v7)

print("\nRESULT lnd1l: %d failures%s" % (len(fails), (", %d skipped" % len(skipped)) if skipped else ""))
sys.exit(len(fails))
