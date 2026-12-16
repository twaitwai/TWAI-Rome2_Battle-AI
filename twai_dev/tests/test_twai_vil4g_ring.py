"""test_twai_vil4g_ring.py - VIL4g fix 15.12. (VIL sides step 2): outside legs to the own gap and passing fights that another own
group holds (twai_vilring, switch VIL4G_RING_ON).

Session 20261215_012707, battle 2 (TWAI attacks Patavium, roman_minor_city_c): the Southeast group (A1.28 at (611, 208) and five
more) had one straight order to its stage; on the way the fight branch (a foe within CONTACT x 1.4) and PA1 detours round E1.8
pulled it into the East gap fight that the East group (A1.10) already held. Nobody reached the south ("only 2 gaps").
Real map, synthetic scene. A: legs geometry. B: which foes a walking unit passes. C: latch. D: full Tactician.step guard
(fails with the switch off). E: hooks and defaults.
Start: python twai_dev\\tests\\test_twai_vil4g_ring.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilring as VR  # noqa: E402
VR.VIL4G_HOUSE_ON = False   # VIL4g fix 15.12. d: this test is the ring geometry without the houses (its scenes put units in house blocks); test_twai_vil4g_house_1512.py has the houses
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False   # no street net in the synthetic scene

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
GL = {g["name"]: g for g in VM.gaps}
HAST, PRIN = "Rom_Hastati", "Rom_Principes_Early_Allied"
SE_STAGE = V._add(GL["Southeast gap"]["pt"], GL["Southeast gap"]["out"], 40.0)
E_FOE = (172.0, -130.0)   # E1.8 in the East gap mouth


class _Tac:
    map_bounds = (-900.0, 1200.0, -900.0, 900.0)

    def __init__(self):
        self.logs = []

    def log(self, x):
        self.logs.append(x)

    def clamp_to_map(self, p, margin=40.0):
        x0, x1, z0, z1 = self.map_bounds
        return (min(max(p[0], x0 + margin), x1 - margin), min(max(p[1], z0 + margin), z1 - margin))

    def power(self, u):
        return float(u.get("men") or 0)


def pds(pt):
    return VR._pd(VM.ring, pt)


def chain_ok(p, via, to, blk):
    ch = [p] + [tuple(q) for q in via] + [to]
    return all(VR._seg_ok(VM.ring, ch[k], ch[k + 1], blk, VR.VIL4G_RING_MARGIN_M, VR.VIL4G_RING_AVOID_M, p, to)
               for k in range(len(ch) - 1))


def min_dist_to_chain(blk_pt, p, via, to, skip=60.0):
    ch = [p] + [tuple(q) for q in via] + [to]
    best = 1e9
    for k in range(len(ch) - 1):
        a, b = ch[k], ch[k + 1]
        n = max(1, int(VR._d(a, b) / 5.0))
        for i in range(n + 1):
            q = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            if VR._d(q, p) > skip and VR._d(q, to) > skip:
                best = min(best, VR._d(q, blk_pt))
    return best


def group_tac(a28, foe_list, a10, want_extra=None):
    """A Tactician with the village state: plan North (A1.2-A1.5), East (A1.10, A1.6, A1.7), Southeast (A1.28, A1.8, A1.9)."""
    own = [PF.un("A1.1", "Rom_General", 640, 230, men=100, kind="cav")]
    own += [PF.un("A1.28", HAST, a28[0], a28[1], men=160, kind="inf"), PF.un("A1.10", HAST, a10[0], a10[1], men=160, kind="inf")]
    for k, i in enumerate(i for i in range(2, 34) if i not in (28, 10)):
        if k >= 10:
            break
        own.append(PF.un("A1.%d" % i, HAST, 600 + 12 * k, 200 + 10 * k, men=160, kind="inf"))
    his = [PF.un("E1.%d" % (8 + k), PRIN, f[0], f[1], men=145, kind="inf") for k, f in enumerate(foe_list)]
    his += [PF.un("E1.%d" % (40 + i), PRIN, -120 + 10 * i, -175, men=145, kind="inf") for i in range(5)]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general"}
    t.roles.update({u["id"]: "line1" for u in own if u["id"] != "A1.1"})
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    want = {"North gap": ["A1.%d" % i for i in range(2, 6)], "East gap": ["A1.10", "A1.6", "A1.7"],
            "Southeast gap": ["A1.28", "A1.8", "A1.9"]}
    s["aplan"] = {"gaps": list(want), "near": list(GL), "want": want}
    s.update({"amode": "mass", "go": False, "t0": None, "men": (1000, 1200), "cpm": 3.0,
              "stage_m": {k: 40.0 for k in want}, "wait_s": 180})
    return t, s, own, his, lg


def scene(on, a28, foe_list, a10, ticks=1):
    VR.VIL4G_RING_ON = on
    t, s, own, his, lg = group_tac(a28, foe_list, a10)
    for k in range(1, ticks + 1):
        t.step(PF.mkst(own + his, k), {})
    return t, s, lg


def grp(t, uid):
    return [g for g in (t.last_groups or []) if uid in (g.get("units") or []) and g["name"].startswith("VIL1 ")]


def rc_of(t, s, own, his, now=100.0):
    byid = {u["id"]: u for u in own}
    want = {k: [byid[x] for x in v if x in byid] for k, v in s["aplan"]["want"].items()}
    return VR.ctx(t, s, VM, want, his, now), want, byid


try:
    VR.VIL4G_RING_ON = True
    tc = _Tac()
    print("--- A. legs geometry on the real map")
    check("A1 the village ring has at least 3 gap points", len(VM.ring) >= 3 and "Southeast gap" in GL)
    p0 = (44.0, -700.0)
    check("A2 a clear straight line gets no legs", VR._path(tc, VM, p0, SE_STAGE, []) == [])
    p28 = (611.0, 208.0)
    check("A3 a unit within 120 m of its target gets no legs even with a blocker",
          not VR.legs({"tac": tc, "s": {}, "m": VM, "want": {}, "foes": [], "now": 0, "cm": 25.0, "bound": {}, "blk": {"n": [E_FOE]}},
                      {"id": "A1.28", "x": 100.0, "z": -330.0}, "n", SE_STAGE, 0.0))
    via = VR._path(tc, VM, p28, SE_STAGE, [E_FOE])
    check("A4 battle 2: A1.28 (611, 208) to the Southeast stage with E1.8 in the East mouth gets outside legs",
          via is not None and len(via) >= 1, via)
    check("A5 every leg stays at least 40 m outside the ring", all(pds(q) >= VR.VIL4G_RING_MARGIN_M for q in via), [round(pds(q)) for q in via])
    check("A6 every segment stays outside the ring (the village's own _clear test)",
          all(V._clear(VM, a, b) for a, b in zip([p28] + [tuple(q) for q in via], [tuple(q) for q in via] + [SE_STAGE])))
    check("A7 no leg and no segment within 60 m of E1.8 (design test; we keep 90 m)",
          min_dist_to_chain(E_FOE, p28, via, SE_STAGE) >= 90.0, round(min_dist_to_chain(E_FOE, p28, via, SE_STAGE)))
    check("A8 the legs are not much longer than the straight way (at most 15 %)",
          VR._len(p28, via, SE_STAGE) <= 1.15 * VR._d(p28, SE_STAGE), (round(VR._len(p28, via, SE_STAGE)), round(VR._d(p28, SE_STAGE))))
    via2 = VR._path(tc, VM, p28, SE_STAGE, [(150.0, -100.0), (200.0, -130.0)])
    check("A9 two blockers in the East mouth: still a path round them",
          via2 is not None and chain_ok(p28, via2, SE_STAGE, [(150.0, -100.0), (200.0, -130.0)]), via2)
    wall = [(VM.plaza[0] + 420.0 * math.cos(math.radians(a)), VM.plaza[1] + 420.0 * math.sin(math.radians(a))) for a in range(0, 360, 10)]
    check("A10 a wall of foes all round the ring: no path (None)", VR._path(tc, VM, p28, SE_STAGE, wall) is None)
    rcw = {"tac": tc, "s": {}, "m": VM, "want": {}, "foes": [], "now": 0, "cm": 25.0, "bound": {}, "blk": {"n": wall}}
    check("A10b legs() then returns [] (the straight order stays) and logs it once",
          VR.legs(rcw, {"id": "A1.28", "x": p28[0], "z": p28[1]}, "n", SE_STAGE, 0.0) == [] and any("no outside path" in x for x in tc.logs))
    tc.map_bounds = (-900.0, 300.0, -900.0, 900.0)   # the map ends at x = 300: legs may not go east of 260
    via3 = VR._path(tc, VM, (260.0, 100.0), SE_STAGE, [E_FOE])
    check("A11 the legs stay on the map (clamp_to_map)", via3 is not None and all(q[0] <= 260.0 + 1e-6 for q in via3), via3)
    tc.map_bounds = (-900.0, 1200.0, -900.0, 900.0)

    print("--- B. which foes a walking unit passes")
    t, s, own, his, _lg = group_tac((611.0, 208.0), [E_FOE], (176.0, -108.0))
    s["go"] = False
    rc, want, byid = rc_of(t, s, own, his)
    e18 = [e for e in his if e["id"] == "E1.8"][0]
    u28 = byid["A1.28"]
    gpt = GL["Southeast gap"]["pt"]
    check("B1 E1.8 held by A1.10 (East group) is left out for A1.28 on its way",
          e18 not in VR.walk_foes(rc, u28, "Southeast gap", gpt, his))
    u28["under_fire"] = True
    check("B2 A1.28 under fire: it keeps E1.8 (its own unit is attacked)", e18 in VR.walk_foes(rc, u28, "Southeast gap", gpt, his))
    u28["under_fire"] = False
    more = [PF.un("E1.%d" % (60 + k), PRIN, E_FOE[0] + 8 * k, E_FOE[1] + 6, men=145, kind="inf") for k in range(1, 5)]
    rc2, _w, _b = rc_of(t, s, own, his + more)
    check("B3 local ratio there under 0.8 (his block of 5 at the East mouth against A1.10): A1.28 joins",
          e18 in VR.walk_foes(rc2, u28, "Southeast gap", gpt, his + more))
    rc3 = VR.ctx(t, s, VM, want, [e for e in his if e["id"] != "E1.8"] + [dict(e18, x=400.0, z=400.0)], 100.0)
    free = [e for e in rc3["foes"] if e["id"] == "E1.8"][0]
    check("B4 a free foe (no other group's unit near) is kept", free in VR.walk_foes(rc3, u28, "Southeast gap", gpt, rc3["foes"]))
    near_own = dict(u28, x=gpt[0] + 40.0, z=gpt[1] - 30.0)
    check("B5 within 100 m of its own gap point a unit keeps every foe",
          e18 in VR.walk_foes(rc, near_own, "Southeast gap", gpt, his))
    s["through"] = {"A1.28": True}
    check("B6 a unit already through keeps every foe", e18 in VR.walk_foes(rc, u28, "Southeast gap", gpt, his))
    s["through"] = {}
    t7, s7, own7, his7, _l7 = group_tac((611.0, 208.0), [E_FOE], (600.0, 60.0))
    a8 = [u for u in own7 if u["id"] == "A1.8"][0]
    a8["x"], a8["z"] = 176.0, -108.0   # only a unit of the Southeast group itself stands at E1.8
    rc7, _w7, by7 = rc_of(t7, s7, own7, his7)
    e7 = [e for e in his7 if e["id"] == "E1.8"][0]
    check("B7 a unit of the SAME gap group next to the foe does not bind it for the others of that group",
          e7 in VR.walk_foes(rc7, by7["A1.28"], "Southeast gap", gpt, his7))
    VR.VIL4G_RING_ON = False
    check("B8 switch off: no context, the foes as they are", VR.ctx(t, s, VM, want, his, 0.0) is None
          and VR.walk_foes(None, u28, "Southeast gap", gpt, his) is his)
    VR.VIL4G_RING_ON = True

    print("--- C. latched legs")
    t, s, own, his, _lg = group_tac((611.0, 208.0), [E_FOE], (176.0, -108.0))
    rc, want, byid = rc_of(t, s, own, his, 100.0)
    u = dict(byid["A1.28"])
    l1 = VR.legs(rc, u, "Southeast gap", SE_STAGE, 100.0)
    u["x"], u["z"] = u["x"] - 60.0, u["z"] - 40.0   # walked a little
    l2 = VR.legs(rc, u, "Southeast gap", SE_STAGE, 101.0)
    check("C1 the legs are latched (the same list on the next tick)", l1 and l1 == l2, (l1, l2))
    u["x"], u["z"] = l1[0][0] + 5.0, l1[0][1] + 5.0
    l3 = VR.legs(rc, u, "Southeast gap", SE_STAGE, 102.0)
    check("C2 a reached leg is dropped for good", l3 == l1[1:], (l1, l3))
    u["x"], u["z"] = u["x"] - 50.0, u["z"] + 40.0   # swung back: the dropped leg does not come back
    check("C3 the dropped leg does not come back when the unit swings back", VR.legs(rc, u, "Southeast gap", SE_STAGE, 103.0) == l1[1:])
    u2 = dict(byid["A1.9"])
    m1 = VR.legs(rc, u2, "Southeast gap", SE_STAGE, 100.0)
    store = s["rleg"]
    store["A1.9"]["t"] = 100.0
    rc["blk"] = {}
    rc["bound"] = {}
    rc["foes"] = his + [PF.un("E1.99", PRIN, m1[0][0] if m1 else 300.0, m1[0][1] if m1 else -178.0, men=145, kind="inf")] * 4
    m2 = VR.legs(rc, u2, "Southeast gap", SE_STAGE, 105.0)
    check("C4 a path made invalid by a new block is kept for 20 s (no flip)", m2 == m1, (m1, m2))
    rc["blk"] = {}
    m3 = VR.legs(rc, u2, "Southeast gap", SE_STAGE, 125.0)
    check("C5 after 20 s it is replaced by a path that keeps away from the new block",
          m3 != m1 and all(VR._d(q, (rc["foes"][-1]["x"], rc["foes"][-1]["z"])) >= 85.0 for q in m3), (m1, m3))
    m4 = VR.legs(rc, u2, "North gap", V._add(GL["North gap"]["pt"], GL["North gap"]["out"], 40.0), 126.0)
    check("C6 another target (key change) plans again at once", store["A1.9"]["key"][0] == "North gap")

    print("--- D. full Tactician.step guard (battle 2 scene)")
    # D-a: in the East fight: A1.10 holds E1.8 (35 m), A1.28 walks by 25 m from E1.8 on its way to the Southeast gap
    toff, soff, lgoff = scene(False, (180.0, -160.0), [E_FOE], (176.0, -108.0))
    ton, son, lgon = scene(True, (180.0, -160.0), [E_FOE], (176.0, -108.0))
    goff, gon = grp(toff, "A1.28"), grp(ton, "A1.28")
    check("D1 off: A1.28 is pulled into the East gap fight (attack E1.8)",
          goff and goff[0]["task"] == "attack" and goff[0].get("target") == "E1.8", goff)
    check("D2 on: A1.28 passes the fight (no attack on E1.8) and walks to its Southeast gap",
          gon and gon[0]["task"] == "move" and gon[0].get("target") in (None, "") and "Southeast gap" in gon[0]["name"], gon)
    wp = gon[0].get("waypoints") or []
    check("D3 on: its order has outside legs, every one 90 m or more from E1.8",
          wp and all(VR._d(q, E_FOE) >= 90.0 for q in wp[:-2]), wp)
    check("D4 on: A1.10 (the East group, at its gap) gets the same order as with the switch off",
          [(g["name"], g["task"], g.get("to")) for g in grp(ton, "A1.10")] == [(g["name"], g["task"], g.get("to")) for g in grp(toff, "A1.10")]
          and bool(grp(ton, "A1.10")))
    check("D5 on: the log names the legs", any("VIL4g ring: A1.28 to Southeast gap by" in x for x in lgon))
    # D-b: the order from the far north-east (battle 2: (611, 208)) with the Southeast stage as target
    toff2, _s, _l = scene(False, (611.0, 208.0), [E_FOE], (176.0, -108.0))
    ton2, _s2, _l2 = scene(True, (611.0, 208.0), [E_FOE], (176.0, -108.0))
    g2off, g2on = grp(toff2, "A1.28"), grp(ton2, "A1.28")
    wp2 = (g2on[0].get("waypoints") or []) if g2on else []
    check("D6 off: the order from (611, 208) is the straight one (only the gap point as waypoint)",
          g2off and len(g2off[0].get("waypoints") or []) <= 1, g2off)
    check("D7 on: the order from (611, 208) has outside legs before the stage and the gap point",
          len(wp2) >= 3 and all(pds(q) >= VR.VIL4G_RING_MARGIN_M or VR._d(q, GL["Southeast gap"]["pt"]) < 70 for q in wp2), wp2)
    # D-c: before the go the stage move gets legs when a strong free block holds the East mouth
    blockers = [E_FOE, (180.0, -120.0), (165.0, -140.0), (190.0, -135.0), (176.0, -150.0), (160.0, -125.0)]
    ton3, s3, lg3 = scene(True, (611.0, 208.0), blockers, (600.0, 60.0))
    toff3, _s3, _l3 = scene(False, (611.0, 208.0), blockers, (600.0, 60.0))
    h3, h3off = grp(ton3, "A1.28"), grp(toff3, "A1.28")
    check("D8 before the go, a strong free block in the East mouth: the stage move has outside legs, none within 90 m of it",
          h3 and "stage" in h3[0]["name"] and (h3[0].get("waypoints") or []) and all(
              VR._d(q, f) >= 90.0 for q in h3[0]["waypoints"] for f in blockers), h3)
    check("D9 off: the same scene is one straight stage move", h3off and "stage" in h3off[0]["name"] and not h3off[0].get("waypoints"), h3off)
    # D-d: a weak free foe in the way is still attacked
    ton4, _s4, _l4 = scene(True, (180.0, -160.0), [E_FOE], (600.0, 60.0))
    h4 = grp(ton4, "A1.28")
    check("D10 a free E1.8 (nobody holds it, the group is stronger) is still attacked",
          h4 and h4[0]["task"] == "attack" and h4[0].get("target") == "E1.8", h4)
    check("D11 the steps log no error", not any("error" in x.lower() for x in lgon + lgoff + lg3 + _l2 + _l4),
          [x for x in lgon + lgoff + lg3 + _l2 + _l4 if "error" in x.lower()][:2])

    print("--- E. hooks and defaults")
    src = open(os.path.join(_twaipath.MOD_CODE, "twai_village.py"), encoding="utf-8").read()
    check("E1 at most 5 hook lines in twai_village (ctx, walk_foes, wp, through_wp)",
          sum(src.count(x) for x in ("VR.ctx(", "VR.walk_foes(", "VR.wp(", "VR.through_wp(")) == 4)
    check("E2 default on", __import__("importlib").reload(VR).VIL4G_RING_ON is True)
finally:
    VR.VIL4G_RING_ON = True

print("RESULT vil4g_ring: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
sys.exit(len(fails))
