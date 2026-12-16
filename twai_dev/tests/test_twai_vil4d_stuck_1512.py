"""test_twai_vil4d_stuck_1512.py - VIL4d fix 15.12. c and d (session 20261215_193043, roman_minor_city_c, mass mode).

Fix c: the 19:36:05 plan put 11 units on the East gap, a single-file street. The tail A1.23, A1.16, A1.24 stood in a PA1 hold
behind its own units for 5 minutes ("PA1: holds, no free way round A1.2 (own)") and twai_vilfill.stuck dealt them again.
Fix d (owner): that queue is RIGHT, the snake that waits to come forward and relieve the tired unit stays. What is stuck is a
unit that cannot reach its way: eight units stood bunched at (306, -186) east of the village from t 420 to the end, 673 m from
the Southwest gap they were dealt to, the executor resending (E503R drifting units). Rule 7 now: a plan unit outside the ring,
more than VIL4D_STUCK_FAR_M from the point it walks to, with no progress of VIL4D_STUCK_MOVE_M to it for VIL4D_STUCK_S and no
enemy in contact goes to another gap (not the one it could not reach, not a gap without an open way, ring legs anew); one
look per VIL4D_STUCK_HOLD_S, no way back. Never: a PA1 hold behind own units or an attrition queue member within 150 m of its own gap point, a unit near its way.
A: constants. B: the queue stays (in its gap street). C: guards. G: the parked and the drifting unit are dealt again.
D: switch off. E: full Tactician.step guard. F: hooks, defaults.
Start: python twai_dev\\tests\\test_twai_vil4d_stuck_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib
import inspect
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilfill as VF  # noqa: E402
import twai_village as V  # noqa: E402
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False   # no street net in the synthetic scenes (the ring legs stay on: the way of the re-dealt unit)
V.VIL4A_WP_ON = False                       # the waypoint latch of an older fix is not the subject here

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
HAST, PRIN = "Rom_Hastati", "Rom_Principes_Early_Allied"
EG, NG, WG = "East gap", "North gap", "Southwest gap"
HOLD = "PA1: holds, no free way round A1.2 (own) to E1.3"
FRONT, MID, T1, T2 = "A1.2", "A1.23", "A1.16", "A1.24"   # the column: front (melee), inside the gap, two outside
POS = {FRONT: (170, -150), MID: (172, -127), T1: (168, -108), T2: (179, -88)}


def tac_state(go=True):
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s.update({"amode": "mass", "go": go, "t0": 0, "men": (1000, 1200), "cpm": 3.0})
    return t, s, lg


def own_units():
    u = [PF.un(k, HAST, x, z, men=160, kind="inf") for k, (x, z) in POS.items()]
    u += [PF.un("A1.30", HAST, -75, 50, men=160, kind="inf"), PF.un("A1.31", HAST, -240, -240, men=160, kind="inf"),
          PF.un("A1.32", HAST, -235, -235, men=160, kind="inf")]
    return u


def his_units():
    # one enemy in contact with the front unit, one more at the East gap, three at the North gap, one at the Southwest gap
    pts = [(170, -160), (150, -150), (-60, 20), (-55, 15), (-70, 25), (-230, -250)]
    return [PF.un("E1.%d" % (40 + i), PRIN, x, z, men=145, kind="inf") for i, (x, z) in enumerate(pts)]


def plan():
    return {"gaps": [EG, NG, WG], "near": [EG, NG, WG, "Northeast gap", "Southeast gap", "Northwest gap"], "big": None,
            "want": {EG: [FRONT, MID, T1, T2], NG: ["A1.30"], WG: ["A1.31", "A1.32"]}}


def scene(go=True, status=True):
    t, s, lg = tac_state(go)
    s["aplan"] = plan()
    s["through"] = {MID: True, T1: True, FRONT: True}   # as the _attack loop latches them: within 15 m of the gate point or past it
    t.ex_status = {T1: HOLD, T2: HOLD, MID: HOLD} if status else {}
    return t, s, lg


def step(t, s, tick, own=None, his=None):
    """One _attack_plan call as _attack does it (foot sorted by power then id); returns (gaps, want, near)."""
    own = own if own is not None else own_units()
    st = PF.mkst(own + (his if his is not None else his_units()), tick)
    foot = sorted(own, key=lambda u: (-V._power(t, u), u["id"]))
    return V._attack_plan(t, st, s, VM, his if his is not None else his_units(), foot)


def where(s, uid):
    return next((n for n, us in s["aplan"]["want"].items() if uid in us), None)


def run(t, s, t0, t1, own=None, his=None):
    for k in range(t0, t1 + 1):
        step(t, s, k, own, his)


def stuck_lines(lg):
    return [x for x in lg if "cannot reach" in x]


try:
    print("--- A. constants and the scene")
    t, s, lg = scene()
    rows = VF.pick_rows(t, s, {"gaps": plan()["gaps"], "want": {EG: [FRONT, MID], NG: ["A1.30"], WG: ["A1.31", "A1.32"]}},
                        {u["id"]: u for u in own_units()}, {g["name"]: g for g in VM.gaps}, his_units(),
                        [u for u in own_units() if u["id"] == T1][0], VM)
    check("A1 defaults: switch on, 30 s, 60 s, 5 m, 50 m, 150 m; in the scene North is the lowest ratio",
          VF.VIL4D_STUCK_ON and VF.VIL4D_STUCK_S == 30.0 and VF.VIL4D_STUCK_HOLD_S == 60.0 and VF.VIL4D_STUCK_MOVE_M == 5.0
          and VF.VIL4D_STUCK_FAR_M == 50.0 and VF.VIL4D_STUCK_DEEP_M == 150.0 and rows and rows[0][3] == NG, rows and rows[1])

    print("--- B. the queue stays (owner 15.12.: the snake that waits in its gap street to relieve is right)")
    t, s, lg = scene()
    run(t, s, 1, 150)
    check("B1 A1.23, A1.16, A1.24 in the PA1 hold behind own units for 150 s: nobody is dealt again, the plan and the through latches stay",
          not stuck_lines(lg) and all(where(s, x) == EG for x in (MID, T1, T2, FRONT)) and s["aplan"]["gaps"] == [EG, NG, WG]
          and sum(T2 in us for us in s["aplan"]["want"].values()) == 1 and s["through"].get(T1) and s["through"].get(MID), stuck_lines(lg))
    t, s, lg = scene()
    s["aplan"]["want"][WG].append("A1.50")
    t.ex_status["A1.50"] = HOLD   # a bunch parked far from its gap also reports "held behind an own unit": that is no queue
    run(t, s, 1, 100, own_units() + [PF.un("A1.50", HAST, 306, -186, men=160, kind="inf")])
    check("B2 a PA1 hold behind own units 546 m from the gap (a parked bunch) is no queue: dealt again after 30 s",
          len(stuck_lines(lg)) >= 1 and "A1.50" in stuck_lines(lg)[0] and "30 s" in stuck_lines(lg)[0], stuck_lines(lg))
    swg = next(g for g in VM.gaps if g["name"] == WG)
    qpos = V._add(swg["pt"], swg["out"], 90.0)   # 90 m out in the street of its own gap
    t, s, lg = scene(status=False)
    s["va"] = {"gap": WG, "order": ["A1.50"], "job": None, "back": {}, "anchor": None}
    s["aplan"]["want"][WG].append("A1.50")
    run(t, s, 1, 100, own_units() + [PF.un("A1.50", HAST, qpos[0], qpos[1], men=160, kind="inf")])
    t2, s2, lg2 = scene(status=False)
    s2["va"] = {"gap": WG, "order": ["A1.50"], "job": None, "back": {}, "anchor": None}   # a stale queue record, the unit far away
    s2["aplan"]["want"][WG].append("A1.50")
    run(t2, s2, 1, 100, own_units() + [PF.un("A1.50", HAST, 306, -186, men=160, kind="inf")])
    check("B3 a member of the attrition queue (s['va']) stays in its gap street (90 m out); far away (a stale record) it is dealt again",
          not stuck_lines(lg) and where(s, "A1.50") == WG and len(stuck_lines(lg2)) >= 1, (stuck_lines(lg), stuck_lines(lg2)))

    print("--- C. guards: these units are not moved")
    t, s, lg = scene(status=False)
    run(t, s, 1, 80)
    t2, s2, lg2 = scene()
    t2.ex_status = {T1: "PA1: holds, no free way round E1.40 (enemy) to E1.3", T2: "marching to the slot", MID: "holds"}
    run(t2, s2, 1, 80)
    check("C1 the column units stand within 50 m of their way point: nobody moves with or without a status, or with a hold behind an enemy",
          not stuck_lines(lg) and not stuck_lines(lg2) and where(s, T1) == EG and where(s, T2) == EG and where(s2, T2) == EG)
    t, s, lg = scene()
    t.ex_status = {}
    own = own_units() + [PF.un("A1.40", HAST, 170, -175, men=160, kind="inf"), PF.un("A1.41", HAST, -124, -178, men=160, kind="inf")]
    s["aplan"]["want"][EG] += ["A1.40", "A1.41"]
    run(t, s, 1, 80, own)
    check("C2 a unit deep in the street (57 m past the gate), the front, and a unit inside the ring are not moved (no status)",
          VM.is_inside(-124, -178) and all(where(s, x) == EG for x in ("A1.40", "A1.41", FRONT)) and not any("A1.40" in x or "A1.41" in x for x in stuck_lines(lg)))
    t, s, lg = scene()
    s["go"] = False
    t.ex_status = {}
    s["aplan"]["want"][WG].append("A1.50")
    run(t, s, 1, 80, own_units() + [PF.un("A1.50", HAST, 306, -186, men=160, kind="inf")])
    t2, s2, lg2 = scene()
    t2.ex_status = {}
    s2["aplan"] = {"gaps": [EG], "near": [EG], "big": None, "want": {EG: [FRONT, MID, T1, T2, "A1.30", "A1.31", "A1.32", "A1.50"]}}
    run(t2, s2, 1, 80, own_units() + [PF.un("A1.50", HAST, 306, -186, men=160, kind="inf")])
    check("C3 before the go, or in a plan with one gap (nowhere to go), nobody is dealt again, a parked far unit too",
          not stuck_lines(lg) and not stuck_lines(lg2))

    print("--- G. a unit that cannot reach its way is dealt again")

    def parked(uids=("A1.50",), pos=(306.0, -186.0), moving=None, his=None, ticks=(1, 100), status=None, gap=WG):
        t, s, lg = scene(status=False)
        t.ex_status = dict(status or {})
        s["aplan"]["want"][gap] += list(uids)
        for k in range(ticks[0], ticks[1] + 1):
            own = own_units()
            for i, uid in enumerate(uids):
                x, z = pos[0] + 6 * i, pos[1]
                if moving:
                    x, z = moving(k, i, x, z)
                own.append(PF.un(uid, HAST, x, z, men=160, kind="inf"))
            step(t, s, k, own, his)
        return t, s, lg
    t, s, lg = parked(ticks=(1, 29))
    ok29 = not stuck_lines(lg) and where(s, "A1.50") == WG
    t, s, lg = parked(ticks=(1, 31))
    sl = stuck_lines(lg)
    check("G1 parked: not yet at 29 s; at 30 s (bunched at (306, -186), 546 m from the Southwest gap) dealt again with one line of uid, gap, seconds, ratios; "
          "the plan keeps its gaps, the unit is in it once, its latches are cleared",
          ok29 and len(sl) == 1 and sl[0].startswith("VIL4d: A1.50 cannot reach Southwest gap (no progress for 30 s, ") and "re-dealt to" in sl[0]
          and where(s, "A1.50") not in (WG, None) and s["aplan"]["gaps"] == [EG, NG, WG]
          and sum("A1.50" in us for us in s["aplan"]["want"].values()) == 1 and "A1.50" not in s["through"] and "A1.50" not in (s.get("rleg") or {}), sl)
    t, s, lg = parked(uids=("A1.50", "A1.51", "A1.52"), ticks=(1, 70))
    sl = stuck_lines(lg)
    new = {u: where(s, u) for u in ("A1.50", "A1.51", "A1.52")}
    check("G2 three bunched units: each dealt again once in 70 s (one per step, the farthest from its gap first), none back at the gap it left, "
          "the left gap is in the memory with the look time",
          len(sl) == 3 and all(sum(u in x for x in sl) == 1 for u in new) and all(v != WG for v in new.values())
          and sl[0].startswith("VIL4d: A1.52 ") and s["vf_stuck"]["A1.50"]["out"] == [WG] and s["vf_stuck"]["A1.50"]["re"] is not None, (sl, new))
    for k in range(71, 300):   # the harness never moves them: a unit stuck at the new gap is looked at once per 60 s, never sent back
        step(t, s, k, own_units() + [PF.un(u, HAST, 306.0 + 6 * i, -186.0, men=160, kind="inf") for i, u in enumerate(new)])
    check("G3 still parked for 300 s: at most one look per 60 s and per unit (4 at most), no unit ever back in a gap it left",
          all(sum(u in x for x in stuck_lines(lg)) <= 4 for u in new)
          and all(where(s, u) not in s["vf_stuck"][u]["out"] for u in new), (stuck_lines(lg)[-3:], {u: where(s, u) for u in new}))

    def drifting(k, i, x, z):   # the executor resends, the game walks the unit back: 11 m closer, 11 m away, every 5 s
        return (x, z + (66.0 if (k // 5) % 2 else 0.0))
    t, s, lg = parked(moving=drifting, ticks=(1, 55))
    check("G4 a drifting unit (E503R resends, it goes back and forth between two points, no new closest point) is dealt again",
          len(stuck_lines(lg)) == 1 and where(s, "A1.50") != WG, stuck_lines(lg))

    def walking(k, i, x, z):   # 8 m closer to the Southwest gap every 10 s
        return (x - 8.0 * (k // 10), z - 4.0 * (k // 10))
    t, s, lg = parked(moving=walking, ticks=(1, 100))
    ok_walk = not stuck_lines(lg) and where(s, "A1.50") == WG
    t, s, lg = parked(pos=(-210.0, -300.0))
    ok_near = not stuck_lines(lg) and where(s, "A1.50") == WG
    t, s, lg = parked(his=his_units() + [PF.un("E1.62", PRIN, 312, -180, men=145, kind="inf")])
    ok_cont = not stuck_lines(lg) and where(s, "A1.50") == WG
    t, s, lg = scene(status=False)
    s["aplan"]["want"][WG].append("A1.50")
    for k in range(1, 29):
        step(t, s, k, own_units() + [PF.un("A1.50", HAST, 306, -186, men=160, kind="inf")])
    for k in range(29, 70):   # H4 relief or CMD3 help takes it: it is not in the free foot of these steps
        step(t, s, k)
    ok_other = where(s, "A1.50") == WG and not stuck_lines(lg)
    check("G5 guards: a unit that comes closer by 5 m in 30 s, one within 50 m of its way point, one in contact, one another writer holds: not dealt again",
          ok_walk and ok_near and ok_cont and ok_other, (ok_walk, ok_near, ok_cont, ok_other))
    t, s, lg = parked(pos=(300.0, 500.0), ticks=(1, 55))
    check("G6 a unit far to the north-east of the village is counted like any other", len(stuck_lines(lg)) == 1)
    save_ow = V.VR.open_way
    ng_stage = V._add(next(g for g in VM.gaps if g["name"] == NG)["pt"], next(g for g in VM.gaps if g["name"] == NG)["out"], V._stage_m({}, NG))
    V.VR.open_way = lambda tac, m, p, to: V._d(to, ng_stage) > 1.0   # the ring has no open way to the North gap
    try:
        t, s, lg = parked(ticks=(1, 31))
        shut = where(s, "A1.50")
    finally:
        V.VR.open_way = save_ow
    t, s, lg = parked(ticks=(1, 31))
    check("G7 a gap the ring has no open way to (North, the lowest ratio) is not offered: the unit goes elsewhere; with the way open North is the pick",
          shut not in (WG, NG, None) and where(s, "A1.50") == NG, (shut, where(s, "A1.50")))

    print("--- D. switch off")
    VF.VIL4D_STUCK_ON = False
    t, s, lg = parked(ticks=(1, 100))
    check("D1 switch off: the parked unit stays, no line, no memory", not stuck_lines(lg) and where(s, "A1.50") == WG and not s.get("vf_stuck"))
    VF.VIL4D_STUCK_ON = True

    print("--- E. full Tactician.step guard (the _attack loop latches through itself)")

    def full(on):
        VF.VIL4D_STUCK_ON = on
        t, s, lg = scene()
        s["through"] = {}
        s["aplan"]["want"][WG].append("A1.50")
        own, his = own_units() + [PF.un("A1.50", HAST, 306, -186, men=160, kind="inf")], his_units()
        t.roles = {u["id"]: "line1" for u in own}
        for k in range(1, 61):
            t.step(PF.mkst(own + his, k), {T1: HOLD, T2: HOLD})
        return t, s, lg
    for on in (True, False):
        t, s, lg = full(on)
        errs = [x for x in lg if "error" in x.lower() or "Traceback" in x]
        check("E%d full step 60 ticks, stuck switch %s: no error line, a plan exists" % (1 if on else 2, "on" if on else "off"),
              not errs and s.get("aplan") is not None, errs[:2])
        if on:
            check("E3 the full step keeps the queue (A1.24, A1.16 in the PA1 hold) and deals the parked A1.50 again, once",
                  len(stuck_lines(lg)) == 1 and "A1.50" in stuck_lines(lg)[0] and where(s, T2) == EG and where(s, T1) == EG
                  and where(s, "A1.50") != WG, [x for x in lg if "VIL" in x][-4:])
        else:
            check("E4 full step, switch off: nobody dealt again", not stuck_lines(lg) and where(s, "A1.50") == WG)
    VF.VIL4D_STUCK_ON = True

    print("--- F. hooks and defaults")
    src = inspect.getsource(V)
    ok_src = (src.count("VF.stuck(") == 1 and src.count("VF.maybe_big(") == 1 and src.count("VF.wait_spot(") == 1
              and src.count("VF.late_gap(") == 1)
    importlib.reload(VF)
    check("F1 twai_village has the stuck hook once, the earlier hooks once each; the defaults after a reload: switches on",
          ok_src and VF.VIL4D_STUCK_ON and VF.VIL4D_LATE_FILL_ON)
finally:
    VF.VIL4D_STUCK_ON = True

print("RESULT vil4d_stuck_1512: %s (%d fails)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
