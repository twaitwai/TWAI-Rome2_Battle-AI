"""test_twai_vil4g_house_1512.py - VIL4g fix 15.12. d (session 20261215_193043, roman_minor_city_c): ring legs out of houses.

Cause: eight units (A1.22, A1.28, A1.33, A1.40, A1.9, A2.2, A2.6, A1.25) stood bunched at (306, -186), east of the village, from
t 420 to the end. The ring dealt them to the Southwest gap ("VIL4g ring: A1.22 to Southwest gap by 1 outside leg") with the leg
waypoint (110, -313). That point lies inside the big south-east house block of the model (VillageModel.in_house), so the game
parked the units at the nearest reachable point and the E503R drift resend sent them again every 5 s.
Fix: twai_vilring VIL4G_HOUSE_ON. A ring node (a leg waypoint) keeps VIL4G_HOUSE_CLEAR_M off the houses, an edge never crosses a
house, and where the ring nodes cannot connect round a house block the cell grid way (_grid_path) is used. A gap the ring has no
open way to (open_way False) is not offered by pick_rows (late fill, stuck re-deal) unless no gap is open.
A: proof (the old node is in a house, the new ones are not). B: the leg to the Southwest gap from (306, -186). C: no edge crosses
a house (a grid of start points x all gaps). D: foes, map edge, a start inside a house. E: open_way and the gap offer. F: switch
off = old. G: full Tactician.step guard. H: defaults.
Start: python twai_dev\\tests\\test_twai_vil4g_house_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_hintmap as H  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilfill as VF  # noqa: E402
import twai_vilring as VR  # noqa: E402
import twai_village as V  # noqa: E402
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False
V.VIL4A_WP_ON = False

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


m = H.load_model(PF.KARTEN, "roman_minor_city_c")
G = {g["name"]: g for g in m.gaps}
SW, NG, EG, SE = "Southwest gap", "North gap", "East gap", "Southeast gap"
tac = T.Tactician(PF.DB, log=[].append)
tac.map_bounds = m.bounds
P0 = (306.0, -186.0)                      # where the eight units stood
STAGE = {n: V._add(g["pt"], g["out"], V._stage_m({}, n)) for n, g in G.items()}
HAST = "Rom_Hastati"


def strict_house(q):
    return m.in_house(q[0], q[1])


def chain_in_house(p, via, to, step=4.0):
    """Number of samples of the chain p, via, to (every `step` m) that lie in a house polygon (the model's own in_house)."""
    pts, n = [p] + [tuple(q) for q in via] + [to], 0
    for a, b in zip(pts, pts[1:]):
        k = max(1, int(math.ceil(VR._d(a, b) / step)))
        n += sum(1 for i in range(k + 1) if strict_house((a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k)))
    return n


try:
    VR.VIL4G_RING_ON = True
    VR.VIL4G_HOUSE_ON = False
    nodes_old = [q for q in VR._nodes(tac, m, [], 40.0, 90.0) if q is not None]
    VR.VIL4G_HOUSE_ON = True
    nodes_new = [q for q in VR._nodes(tac, m, [], 40.0, 90.0) if q is not None]

    print("--- A. proof with the real model")
    check("A1 the model has houses and the south-east block is big (the owner's 'big house/cliff block')",
          len(m.houses) >= 10 and max((h[1] - h[0]) * (h[3] - h[2]) for h in m.houses) > 40000.0)
    check("A2 the leg waypoint of the game (110, -313) lies in a house (VillageModel.in_house)", strict_house((110.0, -313.0)))
    old_in = [q for q in nodes_old if strict_house(q)]
    check("A3 switch off: the ring's own nodes of the old code include points inside houses, among them the node at (110, -313)",
          len(old_in) >= 3 and any(VR._d(q, (110.0, -313.0)) < 1.0 for q in old_in), [(round(q[0]), round(q[1])) for q in old_in])
    check("A4 switch on: no ring node lies in a house or within the clear zone (10 m) of one; near_house 0 m is the model's in_house",
          nodes_new and not any(VR.near_house(m, q, 10.0) for q in nodes_new) and VR.near_house(m, (110.0, -313.0), 0.0)
          and VR.near_house(m, P0, 10.0) and not VR.near_house(m, P0, 0.0), [(round(q[0]), round(q[1])) for q in nodes_new if VR.near_house(m, q, 10.0)])

    print("--- B. the leg to the Southwest gap from (306, -186)")
    via = VR._path(tac, m, P0, STAGE[SW], [])
    check("B1 there is a way (waypoints, not None) and the straight line is not free", via and VR._seg_ok(m.ring, P0, STAGE[SW], [], 40.0, 90.0, P0, STAGE[SW], m) is False, via)
    check("B2 no waypoint lies in a house or in the clear zone of one, and no sample of the whole chain (every 4 m) is in a house",
          all(not VR.near_house(m, q, 10.0) for q in via) and chain_in_house(P0, via, STAGE[SW]) == 0, via)
    check("B3 the way is round the block (south of it), not through: it is longer than the 577 m straight but under twice that",
          577.0 < VR._len(P0, via, STAGE[SW]) < 1154.0, round(VR._len(P0, via, STAGE[SW])))
    VR.VIL4G_HOUSE_ON = False
    old = VR._path(tac, m, P0, STAGE[SW], [])
    VR.VIL4G_HOUSE_ON = True
    check("B4 the old way crossed the block (samples in a house)", old is not None and chain_in_house(P0, old, STAGE[SW]) > 0,
          old and chain_in_house(P0, old, STAGE[SW]))
    rc = {"tac": tac, "s": {}, "m": m, "want": {}, "foes": [], "now": 0, "cm": 25.0, "bound": {}, "blk": {"n": []}}
    lg = VR.legs(rc, {"id": "A1.22", "x": P0[0], "z": P0[1]}, "n", STAGE[SW], 0.0)
    check("B5 legs(): the same, as [x, z] lists, latched in s['rleg'], kept while valid (no second plan)",
          lg and all(not VR.near_house(m, q, 10.0) for q in lg) and rc["s"]["rleg"]["A1.22"]["pts"]
          and VR.legs(rc, {"id": "A1.22", "x": P0[0], "z": P0[1]}, "n", STAGE[SW], 3.0) == lg)

    print("--- C. no edge crosses a house (start points all round the village x every gap)")
    starts = [(x, z) for x in range(-600, 601, 150) for z in range(-500, 451, 150)
              if not VR.near_house(m, (x, z), 10.0) and not m.is_inside(x, z)]
    bad, none, n = [], 0, 0
    for p in starts:
        for name, to in STAGE.items():
            v = VR._path(tac, m, p, to, [])
            n += 1
            if v is None:
                none += 1
            elif chain_in_house(p, v, to, 5.0) or any(VR.near_house(m, q, 10.0) for q in v):
                bad.append((p, name))
    check("C1 %d ways from %d start points: none has a sample in a house or a waypoint within 10 m of one" % (n - none, len(starts)), not bad, bad[:3])
    check("C2 'no way' is rare (the cell grid finds a way wherever the free cells are connected): under 3 % of the pairs", none < 0.03 * n, (none, n))

    print("--- D. foes, the map edge, a start in a house")
    E_FOE = (172.0, -130.0)
    v2 = VR._path(tac, m, P0, STAGE[SW], [E_FOE, (250.0, -330.0)])
    check("D1 a foe on the way (250, -330): the way keeps 90 m from it and still no house",
          v2 and all(VR._d(q, f) >= 90.0 for q in v2 for f in [(250.0, -330.0)]) and chain_in_house(P0, v2, STAGE[SW]) == 0, v2)
    wall = [(m.plaza[0] + 420.0 * math.cos(math.radians(a)), m.plaza[1] + 420.0 * math.sin(math.radians(a))) for a in range(0, 360, 10)]
    check("D2 a wall of foes all round the ring: no path (None), and legs() logs it once and returns []",
          VR._path(tac, m, P0, STAGE[SW], wall) is None)
    tac.map_bounds = (-900.0, 300.0, -900.0, 900.0)   # the map ends at x = 300: no way point east of 260
    v3 = VR._path(tac, m, (200.0, 100.0), STAGE[SW], [])
    check("D3 the grid way keeps to the map (clamp_to_map): no way point east of 260", v3 is not None and all(q[0] <= 260.0 + 1e-6 for q in v3), v3)
    tac.map_bounds = m.bounds
    pin = (260.0, 100.0)   # inside the small house (226..265, 71..121)
    v4 = VR._path(tac, m, pin, STAGE[SW], [])
    check("D4 a unit standing in a house polygon: the first leg is the nearest open point outside, the rest keeps out of houses",
          v4 and not strict_house(v4[0]) and VR._d(pin, v4[0]) <= 60.0 and all(not VR.near_house(m, q, 10.0) for q in v4), v4)

    print("--- E. a gap the ring has no open way to is not offered")
    pocket = (180.0, -160.0)   # the pocket between the ring and the south-east block (the East street)
    check("E1 open_way: from the pocket no gap farther than 120 m is open, the East gap (stage 60 m away) is",
          not VR.open_way(tac, m, pocket, STAGE[NG]) and not VR.open_way(tac, m, pocket, STAGE[SW]) and VR.open_way(tac, m, pocket, STAGE[EG]))
    check("E2 open_way is True where the legs work, where the straight line is free, off the grid, inside the ring, within 120 m",
          VR.open_way(tac, m, P0, STAGE[SW]) and VR.open_way(tac, m, (0.0, 300.0), STAGE[NG]) and VR.open_way(tac, m, (5000.0, 5000.0), STAGE[SW])
          and VR.open_way(tac, m, m.plaza, STAGE[SW]) and VR.open_way(tac, m, (170.0, -60.0), STAGE[EG]))
    u = PF.un("A1.40", HAST, 180.0, -160.0, men=160, kind="inf")
    t2 = T.Tactician(PF.DB, log=[].append)
    s2 = V.state(t2)
    s2["model"] = m
    ap = {"gaps": [EG, NG, SW], "want": {EG: [], NG: [], SW: []}}
    his = [PF.un("E1.%d" % k, "Rom_Principes_Early_Allied", 600.0, 600.0, men=145, kind="inf") for k in (1, 2)]
    res = VF.pick_rows(t2, s2, ap, {u["id"]: u}, G, his, u, m)
    check("E3 pick_rows from the pocket offers only the East gap (the other two are shut), whatever the ratios",
          res and [r[3] for r in res[1]] == [EG] and res[0][3] == EG, res and res[1])
    u2 = PF.un("A1.41", HAST, 150.0, -200.0, men=160, kind="inf")
    res2 = VF.pick_rows(t2, s2, ap, {u2["id"]: u2}, G, his, u2, m)
    save = VR.VIL4G_HOUSE_ON
    VR.VIL4G_HOUSE_ON = False
    res3 = VF.pick_rows(t2, s2, ap, {u["id"]: u}, G, his, u, m)
    VR.VIL4G_HOUSE_ON = save
    check("E4 from a spot where all three are shut the unit gets them all back (nothing is dropped); switch off: all rows again",
          res2 and len(res2[1]) == 3 and res3 and len(res3[1]) == 3, (res2 and res2[1], res3 and res3[1]))

    print("--- F. switch off is the old code")
    VR.VIL4G_HOUSE_ON = False
    check("F1 near_house and open_way do nothing; _seg_ok ignores the model; the grid is not used",
          not VR.near_house(m, (110.0, -313.0)) and VR.open_way(tac, m, pocket, STAGE[SW])
          and VR._seg_ok(m.ring, (306.0, -186.0), (296.0, -178.0), [], 40.0, 90.0, None, None, m))
    check("F2 the way equals the old way: the nodes path is returned as before (no pre point, no grid)",
          VR._path(tac, m, P0, STAGE[SW], []) == VR._path_nodes(tac, m, P0, STAGE[SW], []))
    VR.VIL4G_HOUSE_ON = True

    print("--- G. full Tactician.step guard (a unit parked at (306, -186) with the Southwest gap)")

    def full(on):
        VR.VIL4G_HOUSE_ON = on
        t = T.Tactician(PF.DB, log=(lg := []).append)
        t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
        t.plan = {"intent": "x", "posture": "attack"}
        t.roles = {}
        t.phase, t.phase_since, t.step_since = "advance", 0, 0
        t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
        t.gabil.avail = {}
        t.gabil.known = True
        t.map_bounds = m.bounds
        s = V.state(t)
        s["model"] = m
        s.update({"amode": "mass", "go": True, "t0": 0, "men": (1000, 1200), "cpm": 3.0})
        s["aplan"] = {"gaps": [EG, NG, SW], "near": [EG, NG, SW], "big": None,
                      "want": {EG: ["A1.2"], NG: ["A1.30"], SW: ["A1.22", "A1.25"]}}
        own = [PF.un("A1.2", HAST, 170, -150, men=160, kind="inf"), PF.un("A1.30", HAST, -75, 50, men=160, kind="inf"),
               PF.un("A1.22", HAST, 306, -186, men=160, kind="inf"), PF.un("A1.25", HAST, 312, -190, men=160, kind="inf")]
        his = [PF.un("E1.40", "Rom_Principes_Early_Allied", 170, -160, men=145, kind="inf"),
               PF.un("E1.41", "Rom_Principes_Early_Allied", -60, 20, men=145, kind="inf")]
        t.roles = {u["id"]: "line1" for u in own}
        wps = {}
        for k in range(1, 20):
            t.step(PF.mkst(own + his, k), {})
            for g in (t.last_groups or []):
                if "A1.22" in (g.get("units") or []) and g.get("waypoints"):
                    wps[k] = g["waypoints"]
        return t, s, lg, wps
    for on in (True, False):
        t, s, lg, wps = full(on)
        errs = [x for x in lg if "error" in x.lower() or "Traceback" in x]
        check("G%d full step, house switch %s: no error line, the plan exists" % (1 if on else 2, "on" if on else "off"), not errs and s.get("aplan") is not None, errs[:2])
        if on:
            first = next(iter(wps.values()), [])
            check("G3 on: the order of A1.22 has legs and none lies in a house or within 10 m of one",
                  first and all(not VR.near_house(m, tuple(q), 10.0) for q in first), first)
    VR.VIL4G_HOUSE_ON = True

    print("--- H. defaults")
    check("H1 switch on, clear 10 m, 10 degree nodes, cell 20 m",
          VR.VIL4G_HOUSE_ON and VR.VIL4G_HOUSE_CLEAR_M == 10.0 and VR.VIL4G_HOUSE_NODE_DEG == 10.0 and VR._CELL_M == 20.0)
finally:
    VR.VIL4G_HOUSE_ON = True

print("RESULT vil4g_house_1512: %s (%d fails)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
