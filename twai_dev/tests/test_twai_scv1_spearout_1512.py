"""test_twai_scv1_spearout_1512.py - SCV1 fix 15.12. (session 20261215_083702, village roman_minor_city_c, AI attacker):
riders are not kept in melee with an unpinned spear front (twai_scvspear, hooks in twai_siegecav.vil_riders and _ready,
twai_vilcmd.rider_go, twai_vilrider.strike_no).

Game test: VIL3 gave A1.7, A1.29 and A1.35 a "go" on the pinned E1.8 (forecast lists "+E1.7 in 25 s"), the unpinned spear E1.7
stood on the way, all three ended in a frontal melee with E1.7 and twai_siegecav.vil_riders kept them there ("fights in the
village: keeps its melee", 35 trace lines, no spear and no pin check); A1.7 routed. SP2 and SR1 never ran (0 lines).
Real map, synthetic scenes. A: the pull out of a refused spear (village, city). B: the keep stays where it was right.
C: vil_riders. D: the ride line (rider_go, strike_no). E: switches off. F: full Tactician.step guard. G: hooks and defaults.
Start: python twai_dev\\tests\\test_twai_scv1_spearout_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import importlib
import inspect
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_cavspear as CSP  # noqa: E402
import twai_forecast as FC  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_scvspear as SS  # noqa: E402
import twai_siegecav as SC  # noqa: E402
import twai_streets as ST  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilcmd as VC  # noqa: E402
import twai_vilrider as VRS  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN, ) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
HAST, GUARD, EQ, SWORD = "Rom_Hastati", "GAR_Ita_Town_Guard", "Rom_Equites", "Rom_Legionaries"
V.VIL4A_WP_ON = False


def spear_unit(uid, x, z, bearing=0.0):
    u = PF.un(uid, GUARD, x, z, men=145, kind="inf")
    u["spear"] = True
    u["bearing"] = bearing
    return u


def tac_for(vil=True):
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    if vil:
        t.__dict__["_vilsa"] = ST.vil_adapter(t, VM)
    return t, lg


def stage(units, tick, vil=True):
    st = PF.mkst(units, tick)
    st["vil1"] = vil
    return st


def rider(uid="A1.7", x=-4.0, z=0.0):
    return PF.un(uid, EQ, x, z, men=100, kind="cav")


def pinner(x, z, uid="A1.11"):
    return PF.un(uid, HAST, x, z, men=160, kind="inf")


def mo(t, st, u, foes, now):
    return SS.melee_out(t, st, u, foes, now)


try:
    print("--- A. the pull out of a refused spear")
    t, lg = tac_for()
    sp = spear_unit("E1.7", -12.0, -9.0, bearing=0.0)
    ru = rider("A1.7", -4.0, 0.0)
    st = stage([ru, sp], 100)
    got = mo(t, st, ru, [sp], 100)
    check("A1 village: an unpinned spear is refused by the pin gate, the rider in melee with it is pulled out at once (SR1 rule), "
          "not after 5 s", SS.refused(t, st, sp) == "no own foot in contact" and got is not None and got[1] == ["E1.7"], got)
    check("A2 the way out leads away from the spear (20 m farther from it than the rider stands now)",
          got is not None and SS._d(got[0], (-12.0, -9.0)) > SS._d((-4.0, 0.0), (-12.0, -9.0)) + 20.0, got)
    check("A3 the spear is marked for SP2_SET_S (30 s, no recharge) and the pull out is logged once with the reason",
          "E1.7" in (CSP._mem(t).get("set", {}).get("A1.7") or (0, set()))[1] and CSP.SP2_SET_S == 30 and CSP.SP2_CONTACT_S == 5
          and any("SCV1: A1.7 is not kept in the melee with the spears E1.7" in x for x in lg), (CSP._mem(t).get("set"), lg[-2:]))

    # a spear that own foot pins but that is still reforming (2 m/s) is refused all the time: the owner's 5 s decide
    t2, lg2 = tac_for()
    sp2 = spear_unit("E1.8", -12.0, -9.0)
    ru2 = rider("A1.7", -4.0, 0.0)
    res = {}
    for k in range(0, 12):
        sp2["x"] = -12.0 + 2.0 * k
        ru2["x"] = sp2["x"] + 8.0
        t2.poshist = {"E1.8": [(200 + j, -12.0 + 2.0 * j, -9.0) for j in range(0, k + 1)]}
        st2 = stage([ru2, copy.deepcopy(sp2), pinner(sp2["x"] - 18.0, -9.0)], 200 + k)
        SC.pin_tick(t2, st2, [st2["by_id"]["E1.8"]])
        res[200 + k] = mo(t2, st2, ru2, [st2["by_id"]["E1.8"]], 200 + k)
        if res[200 + k] is not None:
            break
    first = next((k for k, v in sorted(res.items()) if v is not None), None)
    check("A4 a spear that own foot pins but that still reforms (refused): the rider keeps the melee SP2_CONTACT_S s, then goes",
          first == 205 and all(res[k] is None for k in res if k < first), (first, res))
    nxt = []
    for k in range(206, 209):   # still in reach of the same spears: no new 5 s wait (no move, keep, move flip)
        sp2["x"] += 2.0
        t2.poshist = {"E1.8": [(200 + j, -12.0 + 2.0 * j, -9.0) for j in range(0, k - 199)]}
        st2 = stage([ru2, copy.deepcopy(sp2), pinner(sp2["x"] - 18.0, -9.0)], k)
        SC.pin_tick(t2, st2, [st2["by_id"]["E1.8"]])
        nxt.append(mo(t2, st2, ru2, [st2["by_id"]["E1.8"]], k))
    check("A5 the ticks after the pull out (rider still near the same spears, mark of 30 s): out again at once, never the keep",
          all(x is not None for x in nxt), nxt)

    # the city twin: no village pin gate, own foot pins the spear (twai_spearring.pinned)
    t3, _ = tac_for(vil=False)
    sp3 = spear_unit("E1.7", -12.0, -9.0)
    check("A6 city (no village attack): a spear with no own foot near is refused, the rider is pulled out",
          mo(t3, stage([rider(), sp3], 300, vil=False), rider(), [sp3], 300) is not None)
    t3b, _ = tac_for(vil=False)
    check("A7 city: a spear that own foot binds (twai_spearring.pinned) is not refused: the melee is kept (NR1)",
          mo(t3b, stage([rider(), sp3, pinner(-30.0, -9.0)], 300, vil=False), rider(), [sp3], 300) is None)

    print("--- B. the keep stays where it was right")
    tb, _ = tac_for()
    spb = spear_unit("E1.7", -12.0, -9.0)
    for k in range(0, 12):   # pinned by own foot for 12 s, standing still: the pin gate lets riders go (pin time 5 s)
        stb = stage([rider(), spb, pinner(-30.0, -9.0)], 400 + k)
        SC.pin_tick(tb, stb, [spb])
    behind = spear_unit("E1.7", -12.0, -9.0, bearing=0.0)   # faces +z (north in the state): the rider south of it is behind
    r_behind = rider("A1.7", -12.0, -20.0)
    tr, _l = tac_for()
    check("B1 the keep stays where it was right: a spear the pin gate lets pass (pinned 5 s and standing), or a rider in the rear",
          SS.refused(tb, stb, spb) is None and mo(tb, stb, rider(), [spb], 411) is None
          and mo(tr, stage([r_behind, behind], 500), r_behind, [behind], 500) is None, SS.refused(tb, stb, spb))
    far = spear_unit("E1.7", -12.0, 60.0)
    far = spear_unit("E1.7", -12.0, 60.0)
    rt = spear_unit("E1.7", -12.0, -9.0)
    rt["routing"] = True
    sw = PF.un("E1.9", SWORD, -10.0, -5.0, men=140, kind="inf")
    gen = PF.un("A1.1", "Rom_General", -4.0, 0.0, men=100, kind="cav")
    gen["general"] = True
    check("B2 nothing to pull out of: no contact (60 m), a routing spear, a sword unit (not a spear), the general (gen_out's)",
          mo(t, stage([ru, far], 501), ru, [far], 501) is None and mo(t, stage([ru, rt], 502), ru, [rt], 502) is None
          and mo(t, stage([ru, sw], 503), ru, [sw], 503) is None and mo(t, stage([gen, sp], 504), gen, [sp], 504) is None)

    print("--- C. vil_riders (the writer of the keep)")

    def vr(on_out, units, rid, foes, tick, foot=()):
        SS.SCV1_OUT_ON = on_out
        tc, lgc = tac_for()
        stc = stage(list(units) + list(foot), tick)
        out = []
        got = SC.vil_riders(tc, VM, stc, foes, [stc["by_id"][rid]], set(), lambda g, why: out.append((g, why)))
        return out, got, lgc

    sp_c = spear_unit("E1.7", -12.0, -9.0)
    out, got, _l = vr(True, [rider(), sp_c], "A1.7", [sp_c], 600)
    g1 = out[0][0] if out else {}
    check("C1 vil_riders: the rider in melee with the unpinned spear gets a MOVE out (in the returned set), not the keep group",
          g1.get("task") == "move" and g1.get("units") == ["A1.7"] and "spear" in out[0][1] and got == {"A1.7"},
          [(o[0].get("task"), o[1]) for o in out])
    out_off, _g, _l = vr(False, [rider(), sp_c], "A1.7", [sp_c], 600)
    check("C2 switch off (SCV1_OUT_ON): the old keep group, task keep (today)",
          out_off and out_off[0][0].get("task") == "keep" and "keeps its melee" in out_off[0][1], [(o[0].get("task"), o[1]) for o in out_off])
    SS.SCV1_OUT_ON = True

    print("--- D. the ride line (rider_go, strike_no)")
    tgt = PF.un("E1.8", HAST, -50.0, -9.0, men=140, kind="inf")
    blocker = spear_unit("E1.7", -12.0, -9.0)
    r_far = rider("A1.7", 40.0, -9.0)
    st_d = stage([r_far, tgt, blocker], 700)
    why = SS.rider_no(t, st_d, r_far, tgt, [tgt, blocker])
    check("D1 rider_no: an unpinned spear within SP2_LANE_M of the straight ride to the target is named",
          why and "E1.7" in why and "ride line" in why, why)
    check("D2 no spear on the line (120 m to the side), or only the target itself (the pin gate's): None",
          SS.rider_no(t, st_d, r_far, tgt, [tgt, spear_unit("E1.7", -12.0, 120.0)]) is None
          and SS.rider_no(t, st_d, r_far, tgt, [tgt]) is None)
    check("D3 a field battle (no village attack): None", SS.rider_no(t, stage([r_far, tgt, blocker], 701, vil=False), r_far, tgt, [tgt, blocker]) is None)
    _dec = FC.decide
    FC.decide = lambda *a, **k: (True, 2.0)   # the forecast of the game test said "go, ratio 2.0"
    try:
        vt = VC._mem(t)
        vt["go"].clear()
        vt["tick"].clear()
        VC.VIL3_ON = True
        go_blocked = VC.rider_go(t, st_d, r_far, tgt, [tgt, blocker])
        t_b, _l = tac_for()
        go_free = VC.rider_go(t_b, st_d, r_far, tgt, [tgt])
        SS.SCV1_LANE_ON = False
        t_c, _l = tac_for()
        go_off = VC.rider_go(t_c, st_d, r_far, tgt, [tgt, blocker])
        SS.SCV1_LANE_ON = True
    finally:
        FC.decide = _dec
    check("D4 VIL3 rider_go: forecast go, but an unpinned spear on the ride line: no go (the rider waits)", go_blocked is False, go_blocked)
    check("D5 VIL3 rider_go: forecast go and no spear on the line: go as before; switch off (SCV1_LANE_ON): go as before",
          go_free is True and go_off is True, (go_free, go_off))
    sm = {"said": {}}
    sw_v = VRS.strike_no(t, st_d, sm, "A1.7", tgt, 700)
    check("D6 twai_vilrider.strike_no: the target pinned or not a spear, but a spear on the line: a reason", sw_v is not None, sw_v)

    print("--- E. switches")
    SS.SCV1_OUT_ON = False
    e1 = mo(t, st, ru, [sp], 800)
    SS.SCV1_OUT_ON = True
    SC.SCV1_ON = False
    e2 = (mo(t, st, ru, [sp], 801), SS.rider_no(t, st_d, r_far, tgt, [tgt, blocker]))
    SC.SCV1_ON = True
    check("E1 SCV1_OUT_ON off or SCV1_ON off: melee_out and rider_no are None; an error inside (a unit without keys) never raises",
          e1 is None and e2 == (None, None) and mo(t, st, {"id": "A9"}, [sp], 802) is None
          and SS.rider_no(t, st, {"id": "A9"}, {"id": "E9"}, [sp]) is None, (e1, e2))

    print("--- F. full Tactician.step guard (a rider in melee with an unpinned spear inside the village)")

    def full(on, ticks=8):
        SS.SCV1_OUT_ON = on
        tt, lgt = tac_for(vil=False)
        own = [PF.un("A1.1", "Rom_General", 640, 230, men=100, kind="cav")]
        own += [PF.un("A1.%d" % i, HAST, 600 + 12 * (i % 10), 200 + 10 * (i // 10), men=160, kind="inf") for i in range(2, 8)]
        ride = rider("A1.9", -4.0, 0.0)
        own.append(ride)
        his = [spear_unit("E1.7", -12.0, -9.0)]
        tt.roles = {"A1.1": "general"}
        tt.roles.update({u["id"]: "line1" for u in own if u["id"] not in ("A1.1", "A1.9")})
        tt.roles["A1.9"] = "hammer_left"
        s = V.state(tt)
        s["model"] = VM
        want = {"North gap": ["A1.%d" % i for i in range(2, 5)], "East gap": ["A1.5", "A1.6"], "Southeast gap": ["A1.7"]}
        s["aplan"] = {"gaps": list(want), "near": [g["name"] for g in VM.gaps], "want": want}
        s.update({"amode": "mass", "go": True, "t0": None, "men": (1000, 1200), "cpm": 3.0,
                  "stage_m": {k: 40.0 for k in want}, "wait_s": 180})
        seen = []
        for k in range(1, ticks + 1):
            tt.step(PF.mkst(own + his, 900 + k), {})
            for g in tt.last_groups or []:
                if "A1.9" in (g.get("units") or []):
                    seen.append((g["name"], g.get("task")))
        return seen, lgt

    seen_on, lg_on = full(True)
    seen_off, lg_off = full(False)
    SS.SCV1_OUT_ON = True
    check("F1 on: no error line; the rider in melee with the unpinned spear E1.7 gets a move out in the whole run (8 ticks, one group "
          "each), never the keep group",
          not any("error" in x.lower() and "SCV1" in x for x in lg_on) and len(seen_on) == 8 and all(n[1] == "move" for n in seen_on)
          and any("is not kept in the melee with the spears E1.7" in x for x in lg_on), (seen_on[:3], [x for x in lg_on if "SCV1" in x][:2]))
    check("F2 off (guard, today's behaviour): the same scene keeps the melee (task keep, 8 ticks) and logs no pull out",
          len(seen_off) == 8 and all(n[1] == "keep" for n in seen_off) and not any("is not kept in the melee" in x for x in lg_off), seen_off[:3])

    print("--- G. hooks and defaults")
    src = inspect.getsource(SC)
    S2 = importlib.reload(SS)
    check("G1 hooks: twai_siegecav asks twai_scvspear in the village and the city keep (2 sites), rider_go twice, strike_no once; "
          "the switches default ON (SCV1_OUT_ON, SCV1_LANE_ON)",
          src.count('__import__("twai_scvspear")') == 2 and inspect.getsource(VC).count("rider_no(") == 2
          and "rider_no_id(" in inspect.getsource(VRS) and S2.SCV1_OUT_ON is True and S2.SCV1_LANE_ON is True,
          (src.count('__import__("twai_scvspear")'), S2.SCV1_OUT_ON, S2.SCV1_LANE_ON))
finally:
    SS.SCV1_OUT_ON = True
    SS.SCV1_LANE_ON = True
    SC.SCV1_ON = True

print("RESULT scv1_spearout_1512: %s (%d fails)" % ("OK" if not fails else "FAIL " + ", ".join(fails), len(fails)))
sys.exit(len(fails))
