"""test_twai_vilatt.py - SN fix 09.12. / HV1 fix / SCV1 fix (owner decision 09.12.): when TWAI ATTACKS a village (kind siege,
settlement_unfortified, VIL1 attack) the units use the walled-city attack functions: the foot inside the ring spreads over
the street net and walks the ways round knot by knot (twai_streets.Spread through twai_streets.VilAttack, switch
SN_VIL_ON), heavy slow foot takes no long way round (twai_heavyfoot, HV1_VIL_ON), the riders stay with the foot and ride
the street net only when a gap is held and an enemy is pinned (twai_siegecav.vil_riders, SCV1_VIL_ON). A village has no
wall: the entries are all its gaps (twai_streets.gap_entry), no gate, ram or ladder. VIL1's decisions (mass or quality,
the gaps of the plan, the go) stay. The mass attack ranks a gap his foot holds later (stats share, SN_VIL_HOLD_M).
Real map roman_minor_port_b (minor_b), types from twai_units.json. Start: python twai_dev\\tests\\test_twai_vilatt.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old forecast bar FC_GO_R 1.2; the live KU1 bars are tested in test_twai_ku1_live_1512
import os

import twai_heavyfoot as HV
import twai_paths as P
import twai_route as RT
import twai_siegecav as SC
import twai_streets as S
import twai_tactics as T
import twai_village as V
import twai_vilarrive as VAR

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
VM = V.load(KARTEN, "settlement_roman_ports/roman_minor_port_b", "minor_b")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HAST, PRIN, RID = ("Gre_Bronze_Shield_Pike", "Rom_Hastati", "Rom_Principes_Early_Allied",
                         "3c_Ala_Armoured_Steppe_Lancers")


def unit(uid, x, z, typ, kind, men):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, own, his):
    us = [unit(k, x, z, t, kd, n) for k, (x, z, t, kd, n) in own.items()]
    us += [unit(k, x, z, PRIN, "inf", 140) for k, (x, z) in his.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, want=None, go=True):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (237.0, -61.0), (-124.0, -178.0)
    t.plan = {"intent": "Local plan (village, VIL1): attack by mass", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s.update({"amode": "mass", "go": go, "t0": 0 if go else None, "men": (1592, 1349), "cpm": 4.45})
    if want is not None:
        s.update({"stage_m": {n: 40.0 for n in want}, "aplan": {"gaps": list(want), "near": [g["name"] for g in VM.gaps],
                                                                 "want": {k: list(v) for k, v in want.items()}}})
    return t


def groups(t, tick, own, his):
    st = scene(tick, own, his)
    out = V.groups(t, st, [u for u in st["units"] if u["id"][0] == "E"], set())
    return {g["units"][0]: g for g in out}, st


def switches(sn=True, hv=True, scv=True):
    S.SN_VIL_ON, HV.HV1_VIL_ON, SC.SCV1_VIL_ON = sn, hv, scv


FOOT5 = {"A1.2": (-90, -140, HAST, "inf", 150), "A1.3": (-100, -150, HAST, "inf", 150),
         "A1.4": (-85, -130, HAST, "inf", 150), "A1.5": (-105, -135, HAST, "inf", 150),
         "A1.6": (-95, -160, HAST, "inf", 150)}
WEST = ["A1.2", "A1.3", "A1.4", "A1.5", "A1.6"]
HIS2 = {"E1.1": (48, -172), "E1.2": (60, -165)}      # on the square (plaza area, node 0)
PIKES5 = {k: (v[0], v[1], PIKE, "inf", 154) for k, v in FOOT5.items()}


def rounds(out):
    return sorted(u for u, g in out.items() if g["name"].startswith("VIL1 Round"))


try:
    switches()
    # ---------------------------------------------------------------- A. switches, adapter, gaps as entries
    check("A1 defaults: SN_VIL_ON, HV1_VIL_ON, SCV1_VIL_ON on, stats holder weight chosen",
          S.SN_VIL_ON and HV.HV1_VIL_ON and SC.SCV1_VIL_ON and S.SN_VIL_HOLD_M > 0)
    t0 = tactician([])
    sa = S.vil_adapter(t0, VM)
    check("A2 VilAttack on the village map: village flag, usable street net, no gate (gates empty), one per battle",
          sa.village and sa.ok and not VM.gates and S.vil_adapter(t0, VM) is sa and sa.tac.city is VM
          and S.vil_adapter(t0, V.load(KARTEN, *[x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0])) is not sa)
    sa.tac.__dict__["_vilatt_mark"] = 1
    sa.tac.mark_b = 2
    check("A2b the Tactician view: city is the village, tac.__dict__ / setattr / vars go to the real Tactician (SPD1 and forecast "
          "memories live there)", sa.tac.city is VM and t0.city is not VM and t0.__dict__.get("_vilatt_mark") == 1
          and t0.mark_b == 2 and vars(sa.tac) is t0.__dict__)
    ents = [S.gap_entry(VM, g) for g in VM.gaps]
    check("A3 every gap is an entry (no gate): all %d gaps, inner point inside the ring (Southeast gap's own inner point "
          "lies outside: moved in), outside point %.0f m out" % (len(VM.gaps), S.SN_VIL_OUT_M),
          len(ents) == len(VM.gaps) == 11 and all(VM.is_inside(*e["inner"]) is True for e in ents)
          and all(abs(S.dist(e["outside"], e["pos"]) - S.SN_VIL_OUT_M) < 1e-6 for e in ents),
          [e["name"] for e in ents if VM.is_inside(*e["inner"]) is not True])
    bad = V.VillageModel.__new__(V.VillageModel)
    bad.__dict__.update(VM.__dict__)
    bad.streets, bad.links, bad.gates = [{"a": 0, "b": 1, "width": 20.0, "len": 30.0}], [], []
    lg = []
    tb = tactician(lg)
    sab = S.vil_adapter(tb, bad)
    check("A4 a map whose street net is unusable (an edge without id): ok False, vil_foot gives nothing and no error line",
          not sab.ok and S.vil_foot(tb, bad, scene(500, FOOT5, HIS2), [], [], set(), lambda g, w: None) == set() and not lg)

    # ---------------------------------------------------------------- B. the foot spreads and walks knot by knot
    lg = []
    t = tactician(lg, {"West gap": WEST})
    out, st = groups(t, 500, FOOT5, HIS2)
    R = rounds(out)
    front = [u for u, g in out.items() if g.get("task") == "attack"]
    check("B1 foot inside, five units against two enemies on the square: three attack in front (old orders), the two "
          "surplus units walk round by another street (Round orders: free-form moves, no attack target)",
          len(R) == 2 and len(front) == 3 and all(out[u].get("free_form") and out[u]["task"] == "move" for u in R), (R, front))
    check("B2 the surplus is units - capacity of the front (50 m area: 3 per side), log in VIL1 words (no 'Siege attack')",
          any("VIL1 attack: street net:" in x and "goes round by another street" in x and "3 units per side" in x for x in lg)
          and not any("Siege attack" in x for x in lg), [x for x in lg if "street net" in x][:2])
    sa = S.vil_adapter(t, VM)
    rec = sa.spread.walker.rec.get(R[0]) if R else None
    K = rec["knots"] if rec else []
    check("B3 the way is a list of street knots: stretches of at most 1.5 x RT_KNOT_MAX_M (street to area centre), every knot on the street net",
          len(K) >= 4 and all(S.dist(a, b) <= 1.5 * RT.RT_KNOT_MAX_M for a, b in zip(K, K[1:]))
          and all(S.locate(VM, q) is not None for q in K), [round(S.dist(a, b)) for a, b in zip(K, K[1:])])
    L2 = sum(S.dist(a, b) for a, b in zip([(FOOT5[R[0]][0], FOOT5[R[0]][1])] + K[:-1], K)) if R else 0
    d1 = S.dist((FOOT5[R[0]][0], FOOT5[R[0]][1]), HIS2["E1.1"]) if R else 0
    check("B4 a way round is longer than the direct way but at most SN_MAX_EXTRA_M longer (%.0f m against %.0f m)" % (L2, d1),
          d1 < L2 <= d1 + S.SN_MAX_EXTRA_M + 60.0)
    first = out[R[0]]["to"]
    check("B5 the first order goes to the first knot of the way (one short stretch per order)",
          S.dist(first, K[0]) < 1.0, (first, K[0]))
    own2 = dict(FOOT5)
    own2[R[0]] = (K[0][0], K[0][1], HAST, "inf", 150)       # the unit has reached knot 0
    out2, _ = groups(t, 502, own2, HIS2)
    check("B6 knot by knot: at the first knot the next order is the next knot", R[0] in out2
          and S.dist(out2[R[0]]["to"], K[1]) < 1.0, out2.get(R[0], {}).get("to"))
    t = tactician([], {"West gap": WEST}, go=False)
    outg, _ = groups(t, 500, FOOT5, HIS2)
    check("B7 before the go nothing changes: no Round order, the staging orders of VIL1 only", not rounds(outg)
          and all("stage" in g["name"] or "general" in g["name"] for g in outg.values()), sorted(g["name"] for g in outg.values()))
    res = {}
    for on in (True, False):
        switches(sn=on)
        tt = tactician([])
        out_a = {u: 1 for u in FOOT5}
        stt = scene(500, {k: (-170 + 10 * i, -150, HAST, "inf", 150) for i, k in enumerate(FOOT5)}, {"E1.1": (200, -100)})
        V._attack_plan(tt, stt, V.state(tt), VM, [u for u in stt["units"] if u["id"][0] == "E"],
                       [u for u in stt["units"] if u["id"][0] == "A"])
        res[on] = (V.state(tt)["aplan"]["gaps"], V.attack_mode(tt, stt, V.state(tt)))
    switches()
    check("B8 VIL1's decisions stay: the same attack mode (mass or quality) with the street net on and off, a plan with gaps",
          res[True][1] == res[False][1] and res[True][0] and res[False][0], res)

    # ---------------------------------------------------------------- C. gaps by way and by his holders (stats)
    pw = lambda e: float(e["men"])     # noqa: E731
    holder = [unit("E1.%d" % k, VM.gaps[0]["pt"][0] + 5 * k, VM.gaps[0]["pt"][1], PRIN, "inf", 140) for k in range(1, 3)]
    far = [unit("E1.9", 0.0, 0.0, PRIN, "inf", 140)]
    g0 = VM.gaps[0]
    check("C1 holder weight = SN_VIL_HOLD_M x his foot's share (by power) within VIL1_QUIET_M of the gap; 0 without holders",
          abs(S.vil_hold_m(holder, g0, pw, 80.0) - S.SN_VIL_HOLD_M) < 1e-6 and S.vil_hold_m(far, g0, pw, 80.0) == 0.0
          and abs(S.vil_hold_m(holder + far, g0, pw, 80.0) - S.SN_VIL_HOLD_M * 2 / 3.0) < 1e-6)
    own8 = {"A1.%d" % i: (-250 + i * 5, -150 + i * 4, HAST, "inf", 150) for i in range(2, 9)}
    stp = scene(500, own8, {})
    ftp = [u for u in stp["units"]]
    gp = [g for g in VM.gaps if g["name"] == "North gap 2"][0]
    his = [unit("E1.%d" % k, gp["pt"][0] + k * 6, gp["pt"][1] + k * 6, PRIN, "inf", 140) for k in range(1, 4)]
    his += [unit("E1.%d" % (k + 10), VM.plaza[0] + k * 8, VM.plaza[1], PRIN, "inf", 140) for k in range(1, 4)]
    ra = {}
    # pin (VIL4d fix 09.12., regression 0.1.7): VIL4D_ARRIVE_ON prunes the late gaps of this spread start (7 units,
    # street net on and off: ['Northwest gap'] only); C2 checks the gap choice by his holders, so the prune is off here
    VAR.VIL4D_ARRIVE_ON = False
    for on in (True, False):
        S.SN_VIL_ON = on
        tp = tactician([])
        sp = V.state(tp)
        sp.pop("aplan", None)
        ra[on] = [g["name"] for g in V._mass_plan(tp, sp, VM, his, ftp, (-230.0, -130.0))[0]]
    S.SN_VIL_ON = True
    VAR.VIL4D_ARRIVE_ON = True
    check("C2 mass attack on several gaps: 3 gaps, and a gap whose neighbour holds his foot (North gap 4 next to the holders at "
          "North gap 2) drops out with the street net on (off: kept)",
          len(ra[True]) == 3 and "North gap 4" in ra[False] and "North gap 4" not in ra[True], ra)

    # ---------------------------------------------------------------- D. heavy slow foot, no long way round (HV1)
    lg = []
    t = tactician(lg, {"West gap": WEST})
    outh, _ = groups(t, 500, PIKES5, HIS2)
    check("D1 five pikes (run speed 2.5, heavy): none walks the long way round, the surplus pikes get HV1 orders (direct "
          "attack or reserve spot)", not rounds(outh) and any("heavy" in x and "does not walk" in x for x in lg),
          [x for x in lg if "HV1" in x or "heavy" in x][:2])
    switches(hv=False)
    lg = []
    t = tactician(lg, {"West gap": WEST})
    outh2, _ = groups(t, 500, PIKES5, HIS2)
    switches()
    check("D2 HV1_VIL_ON off: the same pikes walk round like fast foot (HV1 stays for walled cities)",
          len(rounds(outh2)) == 2, rounds(outh2))

    class _Sa:
        village = False
    HV.HV1_VIL_ON = False
    d3a = HV.on(_Sa()) and not HV.on(sa)
    HV.HEAVYFOOT_ON = False
    d3b = HV.on(_Sa()) or HV.on(sa)
    HV.HEAVYFOOT_ON = True
    HV.HV1_VIL_ON = True
    check("D3 HV1_VIL_ON only touches the village case (a walled city's sa keeps HV1 on); HEAVYFOOT_ON off kills both",
          d3a and not d3b and HV.on(sa) and HV.on(_Sa()))

    # ---------------------------------------------------------------- E. riders stay with the foot (SCV1)
    RIDER = {"A1.9": (-300.0, -150.0, RID, "cav", 120)}
    cx, cz = VM.nodes[1]["c"]                    # an area on the east side: a way round exists for riders
    PIN = {"A1.2": (cx - 25, cz, HAST, "inf", 150), "A1.3": (-95, -142, HAST, "inf", 150)}
    HISP = {"E1.1": (cx, cz), "E1.2": (cx - 18, cz + 8)}
    lg = []
    t = tactician(lg, {"West gap": ["A1.2", "A1.3"]})
    outs = {}
    for tick in range(500, 530, 2):
        outs, st = groups(t, tick, dict(PIN, **RIDER), HISP)
    g9 = outs.get("A1.9", {})
    check("E1 gap open (foot holds the West gap area, both spears pinned for 5 s): the rider outside rides by the street net to "
          "the rear of the pinned enemy (Cavalry order, knot moves), log 'rides by the streets'",
          g9.get("name") == "VIL1 Cavalry A1.9" and g9.get("task") == "move" and g9.get("free_form")
          and any("cavalry A1.9 rides by the streets" in x for x in lg), (g9.get("name"), g9.get("task")))
    lg = []
    t = tactician(lg, {"West gap": ["A1.2", "A1.3"]})
    outs, _ = groups(t, 500, dict({"A1.3": PIN["A1.3"]}, **RIDER), {"E1.1": (300.0, 100.0)})
    check("E2 no gap held (no foot inside near a gap) and nobody pinned: the rider outside keeps VIL1's old order (lurk at the "
          "gap, not touched by the street net)", outs.get("A1.9", {}).get("name") in ("VIL1 riders A1.9 lurk", ) or
          "riders A1.9" in outs.get("A1.9", {}).get("name", ""), outs.get("A1.9", {}).get("name"))
    lg = []
    t = tactician(lg, {"West gap": ["A1.2", "A1.3"]})
    inside = {"A1.9": (-95.0, -130.0, RID, "cav", 120)}
    outs, _ = groups(t, 500, dict(PIN, **inside), {"E1.1": (300.0, 100.0)})
    check("E3 a rider inside the ring without a pinned enemy halts where it stands (no run to the square, no way back out)",
          outs.get("A1.9", {}).get("task") == "halt", outs.get("A1.9"))
    lg = []
    t = tactician(lg, {"West gap": ["A1.2", "A1.3"]})
    inside = {"A1.9": (-95.0, -130.0, RID, "cav", 120)}
    outs, _ = groups(t, 500, dict(PIN, **inside), {"E1.1": (-80.0, -125.0)})
    check("E4 a rider inside in melee (within SCV1_MELEE_M of an enemy) keeps its fight (task keep)",
          outs.get("A1.9", {}).get("task") == "keep", outs.get("A1.9"))
    switches(scv=False)
    lg = []
    t = tactician(lg, {"West gap": ["A1.2", "A1.3"]})
    outo = {}
    for tick in range(500, 530, 2):
        outo, _ = groups(t, tick, dict(PIN, **RIDER), HISP)
    switches()
    check("E5 SCV1_VIL_ON off: the old VIL1 rider orders only (no Cavalry street order, no SCV1 line)",
          "Cavalry" not in outo.get("A1.9", {}).get("name", "") and not any("SCV1" in x for x in lg),
          outo.get("A1.9", {}).get("name"))

    # ---------------------------------------------------------------- E6 to E10. the riders run every city way check
    import twai_cavapproach as CA
    import twai_cavroute as CR
    import twai_forecast as FC

    def drive(extra=None, spear_from=None, bear=None, ticks=range(500, 530, 2)):
        """Rider ride on the east-side target; extra {id: (x, z)} free enemy pikes from tick spear_from on."""
        lgd = []
        td = tactician(lgd, {"West gap": ["A1.2", "A1.3"]})
        res = None
        for tick in ticks:
            us = scene(tick, dict(PIN, **RIDER), HISP)
            if extra and (spear_from is None or tick >= spear_from):
                for k, (x, z) in extra.items():
                    e = unit(k, x, z, PIKE, "inf", 140)
                    e["bearing"] = bear
                    us["units"].append(e)
                    us["by_id"][k] = e
            res = {g["units"][0]: g for g in V.groups(td, us, [u for u in us["units"] if u["id"][0] == "E"], set())}
        spd = S.vil_adapter(td, VM).spread
        return td, spd, lgd, res.get("A1.9", {})

    def near_way(K, p):
        return min(S._seg_d(p, a, b) for a, b in zip(K, K[1:])) if len(K) > 1 else 1e9

    _, spb, _, _ = drive()
    Kb = list(spb.walker.rec["A1.9"]["knots"])
    BLK = (83.0, 1.0)                    # a free pike block on the short street (node 8 to node 0 side)
    _, spk, lgk, _ = drive({"E1.3": BLK})
    Kk = list((spk.walker.rec.get("A1.9") or {}).get("knots") or [])
    check("E6 city way check 1: a free pike block on the short street closes it, the rider takes another street (longer, never "
          "within 15 m of the block)", near_way(Kb, BLK) < 15.0 and Kk and near_way(Kk, BLK) >= 15.0
          and sum(S.dist(a, b) for a, b in zip(Kk, Kk[1:])) > sum(S.dist(a, b) for a, b in zip(Kb, Kb[1:])),
          (near_way(Kb, BLK), near_way(Kk, BLK) if Kk else None))
    _, sp7, lg7, o7 = drive({"E1.3": (-6.0, -139.0)})
    check("E7 city way check 1: a pike block on the only street: no ride (no plan), the rider waits at its spot outside",
          "A1.9" not in sp7.plan and any("A1.9 waits at its spot" in x and "no open way" in x for x in lg7), o7.get("task"))
    ARR = (Kb[-1][0], Kb[-1][1] + 30.0)  # 30 m from the arrival point, no bearing: counts as facing it (CR_SPEAR_NEAR_M 40 m)
    _, sp8, lg8, _ = drive({"E1.3": ARR})
    CR.CR_ON = CA.CA_ON = False
    _, sp8b, _, _ = drive({"E1.3": ARR})
    CR.CR_ON = CA.CA_ON = True
    check("E8 city way check 2 (SN4 score): a free enemy spear facing the arrival forbids it, the rider does not ride; with "
          "SN4 and SN4b off it rides (the checks do it)", "A1.9" not in sp8.plan and "A1.9" in sp8b.plan,
          ("A1.9" in sp8.plan, "A1.9" in sp8b.plan))
    _, sp9, lg9, o9 = drive({"E1.3": ARR}, spear_from=520, ticks=range(500, 546, 2))
    check("E9 city way check 3 (Spread.keep, drop_now): a spear that moves in front of the arrival during the ride ends it: "
          "'drops its way' line, the plan is gone, the rider lurks (halt where it stands)",
          any("cavalry A1.9 drops its way" in x and "free spear E1.3 faces the arrival" in x for x in lg9)
          and "A1.9" not in sp9.plan and o9.get("task") == "halt", (o9.get("task"), [x for x in lg9 if "drops" in x][:1]))
    old = (FC.FC_ALONE_R, FC.FC_GO_R)
    FC.FC_ALONE_R = FC.FC_GO_R = 99.0
    _, spa, lga, oa = drive()
    FC.FC_ALONE_R, FC.FC_GO_R = old
    check("E10 city way check 4 (SCV1 ride_ok): the force check runs before the ride: it fails, no plan, the rider waits",
          "A1.9" not in spa.plan and any("A1.9 does not ride at" in x and "force check" in x for x in lga), oa.get("task"))

    # ---------------------------------------------------------------- F. switches off, full step guard
    switches(False, False, False)
    lg = []
    t = tactician(lg, {"West gap": WEST})
    offo, _ = groups(t, 500, dict(FOOT5, **RIDER), HIS2)
    switches()
    check("F1 all three switches off: today's orders (every foot unit attacks or moves with its VIL1 name, no Round, no street net line)",
          not rounds(offo) and not any("street net" in x for x in lg) and all(
              "Round" not in g["name"] and "Cavalry" not in g["name"] for g in offo.values()), sorted(g["name"] for g in offo.values()))
    errs = []
    for on in (True, False):
        switches(on, on, on)
        lg = []
        t = tactician(lg, {"West gap": WEST})
        for tk in range(500, 540, 4):
            t.step(scene(tk, dict(FOOT5, **RIDER), HIS2))
        errs += [x for x in lg if "error" in x.lower()]
    switches()
    check("F2 full Tactician.step over 10 ticks with the switches on and off: no error line", not errs, errs[:3])
finally:
    switches()
    HV.HEAVYFOOT_ON, HV.HV1_VIL_ON = True, True

if fails:
    print("RESULT vilatt: %d FAILED: %s" % (len(fails), "; ".join(fails)))
else:
    print("RESULT vilatt: OK (0 errors)")
raise SystemExit(len(fails))
