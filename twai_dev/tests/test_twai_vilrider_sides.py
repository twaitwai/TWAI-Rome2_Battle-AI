"""test_twai_vilrider_sides.py - SCV1 fix 15.12. (live pin clock) and VIL4d fix 15.12. (riders on two sides, mouth strike behind the
pin gate, one job, offers to the rider owner): VIL sides step 3 (twai_vilrider, twai_siegecav.vil_spear_no).

Session 20261215_012707, battle 2 (TWAI attacks Patavium, roman_minor_city_c): all 8 riders (A1.4, A1.6, A1.7, A2.4, A2.5, A1.29, A1.34,
A1.35) lurked at the East gap (rider_gap fell back to others[0]), IR1 logged "pinned only 0 s" 57 times (vil_spear_no probed a stale
copy of the pin clock), E1.8 stood in the East mouth (dropped as a target inside the ring) and VIL1 / SCV1 wrote different points.
Real map, synthetic scenes. A: the live pin clock. B: the two sides. C: full Tactician.step guards (fail with the switches off).
D: one job and the rider owner. E: hooks and defaults.
Start: python twai_dev\\tests\\test_twai_vilrider_sides.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import inspect
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_arb5rider as A5R  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_siegecav as SC  # noqa: E402
import twai_streets as ST  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilrider as VRS  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
GL = {g["name"]: g for g in VM.gaps}
HAST, PRIN, GUARD, EQ = "Rom_Hastati", "Rom_Principes_Early_Allied", "GAR_Ita_Town_Guard", "Rom_Equites"
NG, EG, SG = "North gap", "East gap", "Southeast gap"
RID = ["A1.4", "A1.6", "A1.7", "A2.4", "A2.5", "A1.29", "A1.34", "A1.35"]
E_FOE = (172.0, -130.0)   # E1.8 in the East mouth
V.VIL4A_WP_ON = False


def spear_unit(uid, x, z):
    u = PF.un(uid, GUARD, x, z, men=145, kind="inf")
    u["spear"] = True
    return u


def vil_tac():
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    return t, lg


def pin_scene(tick, own_x=176.0):
    sp = spear_unit("E1.8", *E_FOE)
    own = [PF.un("A1.10", HAST, own_x, -108.0, men=160, kind="inf"), PF.un("A2.4", EQ, 380, -38, men=100, kind="cav")]
    st = {"tick": tick, "phase": "battle", "units": own + [sp], "vil1": True}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st, sp


def pin_tac():
    t, lg = vil_tac()
    t.__dict__["_vilsa"] = ST.vil_adapter(t, VM)
    return t, lg


try:
    print("--- A. the live pin clock (SCV1_PIN_LIVE_ON)")
    SC.SCV1_PIN_LIVE_ON = False
    t, _ = pin_tac()
    old = [SC.vil_spear_no(t, *pin_scene(100 + k)[:1], pin_scene(100 + k)[1]) for k in range(7)]
    check("A1 off (the old copy, battle 2): the clock restarts at 'now' on every ask, 'pinned only 0 s' for 7 s in a row",
          all(x == "pinned only 0 s" for x in old), old)
    SC.SCV1_PIN_LIVE_ON = True
    t, _ = pin_tac()
    on = [SC.vil_spear_no(t, *pin_scene(100 + k)[:1], pin_scene(100 + k)[1]) for k in range(7)]
    check("A2 on: the clock counts up (0 s, 1 s ... 4 s) and the gate opens after CA_PIN_S s (5 s) without a Spread step",
          on[:5] == ["pinned only %d s" % k for k in range(5)] and on[5] is None and on[6] is None, on)
    t, _ = pin_tac()
    asks = {}
    for k in range(7):
        st, sp = pin_scene(100 + k)
        if k in (0, 6):
            asks[k] = SC.vil_spear_no(t, st, sp)
    check("A3 asks 6 s apart without a tick refresh: the clock restarts (the old trap, SPD.window)", asks[6] == "pinned only 0 s", asks)
    t, _ = pin_tac()
    for k in range(7):
        st, sp = pin_scene(100 + k)
        SC.pin_tick(t, st, [sp])
    st, sp = pin_scene(106)
    check("A4 pin_tick every village tick keeps the clock: the same asks (ticks 100 and 106) open the gate at 106",
          SC.vil_spear_no(t, st, sp) is None)
    t, _ = pin_tac()
    st, sp = pin_scene(100)
    SC.CA._mem(t._vilsa.spread)["pin"]["E1.8"] = (92, 99)   # the Spread's clock: fresh, started 8 s ago
    m0 = copy.deepcopy(SC.CA._mem(t._vilsa.spread)["pin"])
    why = SC.vil_spear_no(t, st, sp)
    check("A5 a fresher Spread entry is used (its start counts: 8 s pinned, the gate is open) and the Spread's memory is never written",
          why is None and SC.CA._mem(t._vilsa.spread)["pin"] == m0, (why, SC.CA._mem(t._vilsa.spread)["pin"]))
    t, _ = pin_tac()
    for k in range(7):
        SC.vil_spear_no(t, *pin_scene(300 + k)[:1], pin_scene(300 + k)[1])
    st, sp = pin_scene(50)   # a new battle: the tick runs backwards
    w1 = SC.vil_spear_no(t, st, sp)
    st2, sp2 = pin_scene(51, own_x=900.0)   # own foot far away: no contact, the clock is dropped
    w2 = SC.vil_spear_no(t, st2, sp2)
    check("A6 a new battle (tick backwards) restarts the clock; no own foot in contact drops it",
          w1 == "pinned only 0 s" and w2 == "no own foot in contact" and "E1.8" not in t.__dict__["_scv1pin"]["pin"], (w1, w2))

    print("--- B. the two sides (twai_vilrider.sides)")
    VRS.VIL4D_RIDER_SIDES_ON = True
    t, lg = vil_tac()
    s = V.state(t)
    gs = [GL[NG], GL[EG], GL[SG]]
    riders = [PF.un(r, EQ, 380 + 10 * (k % 4), -38 + 20 * (k // 4), men=100, kind="cav") for k, r in enumerate(RID)]
    e18 = spear_unit("E1.8", *E_FOE)
    stx = {"tick": 100, "phase": "battle", "units": [
        PF.un("E1.%d" % (40 + i), PRIN, -24 + 8 * (i % 3), -162 + 8 * (i // 3), men=145, kind="inf") for i in range(6)]}   # his foot at the square
    stx["by_id"] = {u["id"]: u for u in stx["units"]}
    r1 = VRS.sides(t, stx, s, VM, gs, [e18], riders, 100)
    per = {n: sorted(k for (g, k) in r1.values() if g["name"] == n) for n in (EG, SG, NG)}
    check("B1 battle 2: 8 riders, East 4 and Southeast 4 (the main North gap gets none)",
          len(r1) == 8 and per[EG] == [0, 1, 2, 3] and per[SG] == [0, 1, 2, 3] and per[NG] == [], per)
    be = V._d  # noqa: F841
    hc = V._mean(V._pos(e) for e in stx["units"])   # (-16, -158): the square, battle 2 (East 77, Southeast 146 degrees)
    ang = VRS._apart(VRS._bear(hc, GL[EG]), VRS._bear(hc, GL[SG]))
    check("B2 the two gaps lie on different sides (bearings at least VIL4D_SIDE_DEG apart)", ang >= V.VIL4D_SIDE_DEG, ang)
    check("B3 his foot bound near a gap ranks it first (E1.8 at East): the pair log names East first",
          any("2 sides: East gap and Southeast gap (his foot bound near: East gap 1" in x for x in lg), lg[-2:])
    first = dict(r1)
    ok_latch = True
    for tick in range(101, 111):
        part = [r for r in riders if not (tick % 3 == 0 and r["id"] in ("A1.4", "A2.5", "A1.35"))]   # some are used by another writer
        rr = VRS.sides(t, stx, s, VM, gs, [], part, tick)
        ok_latch = ok_latch and all(rr[u][0]["name"] == first[u][0]["name"] for u in rr)
    check("B4 the sides are latched: over 10 ticks, with riders missing in some, nobody changes its gap", ok_latch)
    one = VRS.sides(t, {}, V.state(vil_tac()[0]), VM, gs, [e18], riders[:1], 200)
    check("B5 one rider: one gap; a plan of fewer than 2 gaps, no rider or the switch off: {} (the old rider_gap pick)",
          len(one) == 1 and VRS.sides(t, {}, V.state(vil_tac()[0]), VM, gs[:1], [], riders, 201) == {}
          and VRS.sides(t, {}, V.state(vil_tac()[0]), VM, gs, [], [], 202) == {}, one)
    VRS.VIL4D_RIDER_SIDES_ON = False
    check("B6 switch off: {}", VRS.sides(t, {}, V.state(vil_tac()[0]), VM, gs, [], riders, 203) == {})
    VRS.VIL4D_RIDER_SIDES_ON = True
    t2, lg2 = vil_tac()
    s2 = V.state(t2)
    VRS.sides(t2, {}, s2, VM, gs, [], riders, 100)
    pair0 = s2["rside"]["pair"]
    VRS.sides(t2, {}, s2, VM, [GL[NG], GL[SG], GL[V.__dict__.get("X", "Northwest gap")]], [], riders, 101)
    check("B7 a gap of the pair leaves the plan: the pair is chosen again (and the sides with it)",
          s2["rside"]["pair"] != pair0 and EG not in s2["rside"]["pair"], (pair0, s2["rside"]["pair"]))
    t3, lg3 = vil_tac()
    s3 = V.state(t3)
    e_se = spear_unit("E1.9", *GL[SG]["pt"])
    VRS.sides(t3, {}, s3, VM, gs, [e_se, spear_unit("E1.10", GL[SG]["pt"][0] + 10, GL[SG]["pt"][1])], riders, 100)
    check("B8 the ranking follows the bound defenders: two at Southeast, none at East: Southeast first",
          s3["rside"]["pair"][0] == SG, s3["rside"]["pair"])

    print("--- C. full Tactician.step guards (the battle-2 scene)")

    def scene(on, ticks=15, go=False, mouth=True, foot_in=False):
        VRS.VIL4D_RIDER_SIDES_ON = on
        SC.SCV1_PIN_LIVE_ON = on
        own = [PF.un("A1.1", "Rom_General", 640, 230, men=100, kind="cav")]
        own += [PF.un("A1.%d" % i, HAST, 600 + 12 * (i % 10), 200 + 10 * (i // 10), men=160, kind="inf")
                for i in range(2, 14) if "A1.%d" % i not in RID and i not in (10, 11)]
        own += [PF.un("A1.10", HAST, 176, -108, men=160, kind="inf")]
        own += [PF.un("A1.11", HAST, *((-124.0, -178.0) if foot_in else (612.0, 210.0)), men=160, kind="inf")]   # foot inside the ring
        for k, r in enumerate(RID):
            own.append(PF.un(r, EQ, 380 + 10 * (k % 4), -38 + 20 * (k // 4), men=100, kind="cav"))
        his = [spear_unit("E1.8", *(E_FOE if mouth else (-160.0, -200.0)))]
        his += [PF.un("E1.%d" % (40 + i), PRIN, -120 + 10 * i, -175, men=145, kind="inf") for i in range(5)]
        t, lg = vil_tac()
        t.roles = {"A1.1": "general"}
        t.roles.update({u["id"]: "line1" for u in own if u["id"] != "A1.1" and u["id"] not in RID})
        t.roles.update({r: "hammer_left" for r in RID})
        s = V.state(t)
        s["model"] = VM
        want = {NG: ["A1.%d" % i for i in range(2, 6)], EG: ["A1.10", "A1.11"], SG: ["A1.12", "A1.13"]}
        s["aplan"] = {"gaps": list(want), "near": list(GL), "want": want}
        s.update({"amode": "mass", "go": go, "t0": None, "men": (1000, 1200), "cpm": 3.0,
                  "stage_m": {k: 40.0 for k in want}, "wait_s": 180})
        hist = {r: [] for r in RID}
        for k in range(1, ticks + 1):
            t.step(PF.mkst(own + his, 100 + k), {})
            for g in t.last_groups or []:
                for uid in g.get("units") or []:
                    if uid in hist:
                        hist[uid].append((g["name"], g.get("task"), tuple(round(x) for x in g["to"]) if g.get("to") else g.get("target"),
                                          len(g.get("waypoints") or ()), g.get("attack_from")))
        return t, s, lg, hist

    def near_gap(h, n):
        return sum(1 for r in RID if h[r] and h[r][0][1] == "move" and V._d(h[r][0][2], GL[n]["pt"]) < 130.0)

    ton, son, lgon, hon = scene(True, ticks=3, mouth=False)
    toff, soff, lgoff, hoff = scene(False, ticks=3, mouth=False)
    check("C1 on, no foe at a mouth: 4 riders lurk at the East gap, 4 at the Southeast gap, none at the main gap",
          near_gap(hon, EG) == 4 and near_gap(hon, SG) == 4 and near_gap(hon, NG) == 0,
          (near_gap(hon, EG), near_gap(hon, SG), near_gap(hon, NG)))
    check("C2 off (guard, the old pick others[0] for everybody): all 8 riders lurk at one gap",
          max(near_gap(hoff, n) for n in (EG, SG, NG, "Northeast gap")) == 8, [(n, near_gap(hoff, n)) for n in GL])
    sew = [hon[r][0][3] for r in RID if hon[r][0][1] == "move" and V._d(hon[r][0][2], GL[SG]["pt"]) < 130.0]
    check("C3 the Southeast riders walk there on the outside legs of twai_vilring (waypoints round the ring)",
          sew and any(x >= 1 for x in sew), sew)
    tm, sm, lgm, hm = scene(True, ticks=15)
    first_strike = {r: next((i for i, x in enumerate(hm[r]) if x[1] == "attack"), None) for r in RID}
    check("C4 E1.8 (spear, in the East mouth, bound by A1.10): the riders wait first, the strike comes after the pin time (5 s)",
          all(v is not None and v >= 4 for v in first_strike.values()) and hm[RID[0]][0][1] == "move", first_strike)
    check("C5 the strike is the rear way from outside (attack_from rear): E1.8 in the mouth stays a target although it is inside the ring",
          all(hm[r][-1][4] == "rear" and hm[r][-1][2] == "E1.8" for r in RID), [hm[r][-1] for r in RID[:2]])
    tg, sg_, lgg, hg = scene(False, ticks=15)
    check("C6 off (guard): the riders hit E1.8 at once, no wait for the pin time (the old behaviour)",
          all(hg[r][0][1] == "attack" for r in RID), [hg[r][0] for r in RID[:2]])
    flips = {r: sum(1 for a, b in zip(hm[r], hm[r][1:]) if (a[0], a[2]) != (b[0], b[2])) for r in RID}
    check("C7 no order flip over 15 ticks: every rider changes its order once (wait, then the strike)", max(flips.values()) <= 1, flips)
    check("C8 no error line in the scenes", not any("error" in x.lower() for x in lgon + lgm), [x for x in lgon + lgm if "error" in x.lower()][:2])

    # the street net: a foot unit inside the ring, the East gap open for the riders for 6 s, shut for 6 s (a flickering gap)
    orig_open, orig_hold = SC.is_open, SC.SCV1_HOLD_M
    SC.is_open = lambda sa, st, foes, entry: (st["tick"] // 6) % 2 == 0 and entry["name"] == EG
    SC.SCV1_HOLD_M = 1e6
    try:
        _, sf1, lgf1, hf1 = scene(True, ticks=30, go=True, mouth=False, foot_in=True)
        _, _, lgf0, hf0 = scene(False, ticks=30, go=True, mouth=False, foot_in=True)
    finally:
        SC.is_open, SC.SCV1_HOLD_M = orig_open, orig_hold
    fl = lambda h, r: sum(1 for a, b in zip(h[r], h[r][1:]) if (a[0], a[2]) != (b[0], b[2]))   # noqa: E731
    east = [r for r in RID if sf1["rside"]["u"].get(r) == EG]
    check("C9 a gap that opens and shuts every 6 s (SCV1 street net vs VIL1 lurk): off the riders change their order at every turn "
          "(%s); on the East riders keep one order (%s)" % (max(fl(hf0, r) for r in RID), max([fl(hf1, r) for r in east] or [-1])),
          len(east) == 4 and max(fl(hf1, r) for r in east) <= 1 and min(fl(hf0, r) for r in RID) >= 4, [(r, fl(hf1, r), fl(hf0, r)) for r in RID])
    check("C10 no rider flips more on than off, no error line",
          all(fl(hf1, r) <= fl(hf0, r) for r in RID) and not any("error" in x.lower() for x in lgf1), [(r, fl(hf1, r), fl(hf0, r)) for r in RID])

    print("--- D. one job and the rider owner")
    VRS.VIL4D_RIDER_SIDES_ON = SC.SCV1_PIN_LIVE_ON = True
    t, lg = pin_tac()
    s = V.state(t)
    s["rside"] = {"pair": (EG, SG), "u": {"A2.4": SG}, "t": None, "out": {}}
    st, sp = pin_scene(200)
    out = []
    got = SC.vil_riders(t, VM, st, [sp], [st["by_id"]["A2.4"]], set(), lambda g, why: out.append(g), (), VRS.side_names(s))
    kept = SC.vil_riders(t, VM, st, [sp], [st["by_id"]["A2.4"]], set(), lambda g, why: out.append(g), {"A2.4"}, VRS.side_names(s))
    sp_se = V._d(out[0]["to"], GL[SG]["pt"]) if out else None
    check("D1 no gap open: no street net order (old); a kept rider waits at the spot outside its side's gap (Southeast), not in the result",
          not got and not kept and len(out) == 1 and sp_se is not None and sp_se < V._d(out[0]["to"], GL[EG]["pt"]), (got, kept, out))
    s2 = {}
    VRS.scv_keep(s2, {"A2.4"}, 100)
    check("D2 a rider SCV1 gave an order keeps that job for the hold time (10 s) after the last order",
          VRS.kept(s2, 105) == {"A2.4"} and VRS.kept(s2, 110) == set(), (VRS.kept(s2, 105), VRS.kept(s2, 110)))
    VRS.strike_start(s2, "A1.4", "E1.8", 100)
    VRS.strike_start(s2, "A1.4", "E1.8", 104)
    check("D3 a rear strike keeps its rider from the street net for the hold time (counted from the start of the strike)",
          VRS.striking(s2, "A1.4", 109) and not VRS.striking(s2, "A1.4", 110) and not VRS.striking(s2, "A1.6", 101))
    check("D4 job_src: a VIL1 rider move or attack in a village attack counts as a job, a keep or a field group does not",
          VRS.job_src("VIL1", {"vil1": True}, {"task": "move"}) and VRS.job_src("VIL1", {"vil1": True}, {"task": "attack"})
          and not VRS.job_src("VIL1", {"vil1": True}, {"task": "keep"}) and not VRS.job_src("VIL1", {}, {"task": "move"})
          and not VRS.job_src("F3", {"vil1": True}, {"task": "move"}))

    def owner_scene(on, ticks, pinned):
        """VIL1's rider wait is final for A2.4; F3 offers an attack on the spear E1.8."""
        VRS.VIL4D_RIDER_SIDES_ON = on
        SC.SCV1_PIN_LIVE_ON = True
        t, lg = pin_tac()
        t.battle = {"kind": "siege", "ai": "attacker"}
        res = []
        for k in range(ticks):
            st, sp = pin_scene(300 + k, own_x=176.0 if pinned else 900.0)
            st["pa1_field"] = True
            sp["x"], sp["z"] = E_FOE
            st["units"][1]["x"], st["units"][1]["z"] = 330.0, -90.0
            t.tick, t.notes = 300 + k, {}
            lurk = {"name": "VIL1 riders A2.4 lurk", "units": ["A2.4"], "task": "move", "to": [165.0, -60.0], "shape": "free",
                    "positions": [{"unit": "A2.4", "x": 165.0, "z": -60.0}]}
            gang = {"name": "F3 gang A2.4", "units": ["A2.4"], "task": "attack", "target": "E1.8", "run": True,
                    "on_target_lost": "nearest"}
            A5R.offer(t, "A2.4", "F3", gang, "gang", "E1.8", 300 + k)
            gs = [copy.deepcopy(lurk)]
            SC.pin_tick(t, st, [sp])
            PRO.resolve(t, st, gs, t.foes(st))
            res.append(gs[0])
        return res, lg
    res_u, lg_u = owner_scene(True, 3, False)
    check("D5 village, the spear is not pinned yet: F3's attack offer fails the pin gate, the VIL1 rider wait stays final",
          all(g["name"] == "VIL1 riders A2.4 lurk" for g in res_u), [g["name"] for g in res_u])
    res_p, lg_p = owner_scene(True, 8, True)
    check("D6 the rider owner weighs VIL1's final against F3's offer (log 'ARB5 rider: A2.4 ... wins over'), once the spear is pinned 5 s the attack may win",
          any("ARB5 rider: A2.4" in x and "wins over" in x for x in lg_p), [x for x in lg_p if "ARB5" in x][:3])
    check("D7 switch off: a VIL1 final is no rider job, the owner leaves the group alone (today's order)",
          all(g["name"] == "VIL1 riders A2.4 lurk" for g in owner_scene(False, 8, True)[0]))
    VRS.VIL4D_RIDER_SIDES_ON = True
    t, lg = pin_tac()
    n0 = (A5R.summary(t) or {}).get("offer", 0)
    st, sp = pin_scene(400)
    out = [{"name": "VIL1 riders A2.4 lurk", "units": ["A2.4"], "task": "move", "to": [165.0, -60.0]}]
    VRS.offer_last(t, st, out, "A2.4", 400)
    out2 = [{"name": "VIL1 gap fight", "units": ["A1.10"], "task": "attack", "target": "E1.8"}]
    VRS.offer_last(t, st, out2, "A1.10", 400)
    check("D8 offer_last: a rider group is offered to the owner, a foot group is not",
          (A5R.summary(t) or {}).get("offer", 0) - n0 == 1, (n0, A5R.summary(t)))

    print("--- E. hooks and defaults")
    src_v = inspect.getsource(V)
    check("E1 twai_village hooks: one call each (sides, mouth, strike_no, strike_start, legs, scv_keep, striking), offers at 3 sites",
          all(src_v.count(x) == 1 for x in ("VRS.sides(", "VRS.mouth(", "VRS.strike_no(", "VRS.strike_start(", "VRS.legs(",
                                           "VRS.scv_keep(", "VRS.striking(")) and src_v.count("VRS.offer_last(") == 3)
    import importlib
    R2, S2 = importlib.reload(VRS), importlib.reload(SC)
    check("E2 the switches default ON (VIL4D_RIDER_SIDES_ON, SCV1_PIN_LIVE_ON)", R2.VIL4D_RIDER_SIDES_ON is True and S2.SCV1_PIN_LIVE_ON is True)
finally:
    VRS.VIL4D_RIDER_SIDES_ON = True
    SC.SCV1_PIN_LIVE_ON = True

print("RESULT vilrider_sides: %s (%d fails)" % ("OK" if not fails else "FAIL " + ", ".join(fails), len(fails)))
sys.exit(len(fails))
