"""test_twai_vil4d_sides.py - VIL4d fix 15.12. (VIL sides step 4): late units fill the weakest gap, a 4th side for big masses,
BO2 leaves village plan units alone, no one-unit PHX1 block of a general while VIL1 leads (twai_vilfill).

Session 20261215_012707, battle 2 (TWAI attacks Patavium, roman_minor_city_c): the kept plan had North 9, East 10, Southeast 9
foot units, Southwest (way 219 m) was dropped by the 3-gap limit; the late units A1.36 to A1.40 arrived one second after the plan
and _attack_plan sent every unplanned foot unit to the main gap (North). Real map, synthetic scenes.
A: the functions. B: _mass_plan with 28 foot (4 sides) and 6 foot (3). C: _attack_plan late units. D: BO2 leaves plan units.
E: full Tactician.step guards (fail with the switches off). F: hooks and defaults.
Start: python twai_dev\\tests\\test_twai_vil4d_sides.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib
import inspect
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_blockswap as BS  # noqa: E402
import twai_linekeep as LK  # noqa: E402
import twai_pairfront as PRF  # noqa: E402
import twai_pikewall as PKW  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilarrive as VAR  # noqa: E402
import twai_vilfill as VF  # noqa: E402
import twai_village as V  # noqa: E402
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False   # no street net in the synthetic scenes
V.VIL4A_WP_ON = False
V.VIL4G_ON = False   # the same pins as test_twai_vil4f_lf1.py (battle B on the old through path)

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
GL = {g["name"]: g for g in VM.gaps}
HAST, PRIN, PIKE, HOP, ARCH = "Rom_Hastati", "Rom_Principes_Early_Allied", "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "3c_Aux_Archers"
NG, EG, SG, WG = "North gap", "East gap", "Southeast gap", "Southwest gap"


def tac_state(men=(1000, 1200)):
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
    s.update({"amode": "mass", "go": False, "t0": None, "men": men, "cpm": 3.0})
    return t, s, lg


def his_sq(n=6, at=(-24.0, -162.0)):
    """His foot at the square (battle 2: all gaps held 0.00, his foot stood at (-24, -162))."""
    return [PF.un("E1.%d" % (40 + i), PRIN, at[0] + 8 * (i % 3), at[1] + 8 * (i // 3), men=145, kind="inf") for i in range(n)]


def army(n, x0=600.0, z0=200.0):
    return [PF.un("A1.%d" % (i + 2), HAST, x0 + 12 * (i % 10), z0 + 30 * (i // 10) + 10 * (i % 10), men=160, kind="inf")
            for i in range(n)]


def mass(n, his=None):
    t, s, _lg = tac_state()
    own = army(n)
    gs, want = V._mass_plan(t, s, VM, his or his_sq(), own, (700.0, 450.0))
    return [g["name"] for g in gs], {k: len(v) for k, v in want.items()}


# ---------------------------------------------------------------- the late unit scene
def late_scene(with_late=5, he_extra=None, per=None, late_pos=(950.0, 400.0)):
    """_attack_plan with the battle-2 plan North 9, East 10, Southeast 9 (per: live counts, default 9, 10, 3 live of the
    Southeast group as LF1 held 6 of them) and late units A1.36 to A1.40 not in the plan."""
    t, s, lg = tac_state()
    ids = {NG: ["A1.%d" % i for i in range(2, 11)], EG: ["A1.%d" % i for i in range(11, 21)],
           SG: ["A1.%d" % i for i in range(21, 30)]}
    s["aplan"] = {"gaps": [NG, EG, SG], "near": [NG, EG, SG, "Northeast gap", WG, "Northwest gap"], "want": ids}
    live = per or {NG: 9, EG: 10, SG: 3}
    foot = []
    for k, v in ids.items():
        for j, x in enumerate(v[:live[k]]):
            foot.append(PF.un(x, HAST, 600 + 8 * j, 300 + 10 * j, men=160, kind="inf"))
    late = [PF.un("A1.%d" % i, HAST, late_pos[0] + 6 * (i - 36), late_pos[1], men=160, kind="inf") for i in range(36, 36 + with_late)]
    his = his_sq() + (he_extra or [])
    allu = foot + late + his
    st = PF.mkst(allu, 10)
    gs, want, near = V._attack_plan(t, st, s, VM, his, foot + late)
    where = {x["id"]: k for k, v in want.items() for x in v}
    return t, s, lg, where, [u["id"] for u in late]


try:
    print("--- A. the functions")
    VF.VIL4D_SIDES_ON = True
    check("A1 big mass: 25 foot units are big (more than 3 x 8), 24 are not", VF.big(25) and not VF.big(24))
    check("A2 a big mass gets one gap more once the plan's limit 3 is reached, up to the map's gaps; a smaller plan is not widened",
          VF.gaps_max(3, 3, 28, 6) == 4 and VF.gaps_max(3, 3, 28, 3) == 3 and VF.gaps_max(3, 3, 24, 6) == 3
          and VF.gaps_max(2, 3, 28, 6) == 2)
    VF.VIL4D_SIDES_ON = False
    check("A4 switch off: never big, no 4th gap", not VF.big(60) and VF.gaps_max(3, 3, 60, 6) == 3)
    VF.VIL4D_SIDES_ON = True

    print("--- B. the mass plan (the arrival prune is another rule: switched off for the ranking)")
    VAR.VIL4D_ARRIVE_ON = False
    VF.VIL4D_SIDES_ON = False
    g28off, _w = mass(28)
    VF.VIL4D_SIDES_ON = True
    g28, w28 = mass(28)
    check("B1 off, 28 foot: the plan of battle 2, North, East, Southeast (3 gaps, no Southwest)",
          g28off == [NG, EG, SG], g28off)
    check("B2 on, 28 foot: a 4th gap on the free south-west side (Southwest gap), the first three unchanged",
          g28 == [NG, EG, SG, WG], g28)
    check("B3 the Southwest group is a real group (at least VIL4D_PER_GAP units), all 28 units are dealt",
          w28.get(WG, 0) >= V.VIL4D_PER_GAP and sum(w28.values()) == 28, w28)
    g6, _w = mass(6)
    check("B4 6 foot units keep 3 gaps (on and off alike)", g6 == [NG, EG, SG], g6)
    g24, _w = mass(24)
    check("B5 24 foot units (3 x 8) keep 3 gaps", len(g24) == 3, g24)
    # VIL4d fix 15.12. (orchestrator): the arrival prune keeps the only gap of a side of a big mass
    VAR.VIL4D_ARRIVE_ON = True
    _eta = lambda x, g: 300.0 if g["name"] == WG else 60.0   # the Southwest group arrives 240 s after the others
    _gs = [{"name": NG}, {"name": EG}, {"name": SG}, {"name": WG}]
    _redo = lambda gl: {g["name"]: ["u%d_%s" % (i, g["name"]) for i in range(7)] for g in gl}
    class _T:
        def log(self, *_a):
            pass
    kept, _w = VAR.prune(_T(), _gs, _redo, _eta, keep=lambda g, gl: g["name"] == WG)
    dropped, _w = VAR.prune(_T(), _gs, _redo, _eta)
    check("B6p arrival prune: a late lone-side gap with keep stays, without keep it is dropped",
          [g["name"] for g in kept] == [NG, EG, SG, WG] and WG not in [g["name"] for g in dropped], (kept, dropped))
    _redo2 = lambda gl: {g["name"]: (["x"] if g["name"] == WG else ["a", "b"]) for g in gl}
    small, _w = VAR.prune(_T(), _gs, _redo2, _eta, keep=lambda g, gl: True)
    check("B7p keep does not save a gap with fewer than VIL4D_PER_GAP units", WG not in [g["name"] for g in small], small)
    g28p, _w = mass(28)
    check("B8p 28 foot with the arrival prune on: all four sides stay (owner: several sides; off: only North and East)", g28p == [NG, EG, SG, WG], g28p)
    VAR.VIL4D_ARRIVE_ON = False
    save = V._way_m
    V._way_m = lambda m, hc: {g["name"]: (900.0 if g["name"] == WG else save(m, hc)[g["name"]]) for g in m.gaps}
    g28w, _w = mass(28)
    V._way_m = save
    check("B6 a side whose way is not open (way limit) gets no 4th gap even for a big mass", WG not in g28w and len(g28w) == 3, g28w)
    g28n, _w = mass(28, his=[])
    check("B7 nothing known of his foot: the plan still works with 28 (no error)", len(g28n) >= 3, g28n)

    print("--- C. late units go to the gap with the lowest own power against his holders")
    VF.VIL4D_LATE_FILL_ON = True
    t, s, lg, where, late = late_scene()
    check("C1 on: A1.36 to A1.40 all go to the Southeast gap (3 live there against 9 and 10), not North",
          all(where.get(x) == SG for x in late) and sum(1 for v in where.values() if v == NG) == 9
          and sum(1 for v in where.values() if v == EG) == 10, {x: where.get(x) for x in late})
    check("C3 the late units are kept in the plan (the next call sees them: no second assignment)",
          all(x in s["aplan"]["want"][SG] for x in late) and any("joins Southeast gap" in x for x in lg), lg[-2:])
    VF.VIL4D_LATE_FILL_ON = False
    t0, s0, lg0, where0, late0 = late_scene()
    VF.VIL4D_LATE_FILL_ON = True
    check("C4 off: all late units go to the main gap (North), the bug of battle 2", all(where0.get(x) == NG for x in late0),
          {x: where0.get(x) for x in late0})
    t2, s2, lg2, where2, late2 = late_scene(with_late=1, per={NG: 9, EG: 9, SG: 9})
    gl = {g["name"]: g for g in VM.gaps}
    u = [x for x in [PF.un("A1.36", HAST, 950.0, 400.0, men=160, kind="inf")]][0]
    walk = {k: V._walk_way(VM, V._pos(u), gl[k], V._stage_m(s2, k)) for k in (NG, EG, SG)}
    check("C5 equal groups and no holders: the nearest by the walk round the outside (%s)" % min(walk, key=walk.get),
          where2.get("A1.36") == min(walk, key=walk.get), (where2.get("A1.36"), walk))
    hold = [PF.un("E1.%d" % (60 + i), PRIN, GL[EG]["pt"][0] + 6 * i, GL[EG]["pt"][1] - 6 * i, men=145, kind="inf") for i in range(5)]
    t3, s3, lg3, where3, late3 = late_scene(with_late=1, per={NG: 9, EG: 9, SG: 9}, he_extra=hold)
    check("C6 his holders count: five units at the East gap, equal own groups: the late unit joins the East gap (our weakest there)",
          where3.get("A1.36") == EG, where3.get("A1.36"))
    check("C7 late_gap never raises and gives None on bad input (the caller: main gap)",
          VF.late_gap(t, s, {"gaps": ["x"], "want": {}}, {}, {}, [], {"id": "z"}, VM) is None
          and VF.late_gap(None, None, None, None, None, None, None, None) is None)
    ap1 = {"gaps": [NG], "want": {NG: ["A1.2"]}}
    check("C8 a single planned gap (attrition or quality plan) takes the late unit there",
          VF.late_gap(t, s, ap1, {"A1.2": PF.un("A1.2", HAST, 600, 300, men=160, kind="inf")}, {NG: GL[NG]}, his_sq(),
                      PF.un("A1.36", HAST, 950, 400, men=160, kind="inf"), VM) == NG)

    print("--- D. BO2 leaves the village plan units alone")
    GEN, SWORD = "Rom_General", "Gal_Shortswordsmen"

    def ounit(uid, typ, x, z, men=150):
        return PF.un(uid, typ, x, z, men=men, kind="cav" if uid == "A1.1" else "inf")

    def deployed(tick, ez=600.0):
        us = [ounit("A1.1", GEN, 0, -80, 100), ounit("A1.3", HOP, -42, 0), ounit("A1.6", HOP, 0, 0), ounit("A1.2", PIKE, 42, 0),
              ounit("A1.7", SWORD, 84, 0), ounit("E1.1", SWORD, -40, ez), ounit("E1.2", SWORD, 40, ez)]
        for u in us:
            u["general"] = u["id"] == "A1.1"
            u["width"] = 40.0
        return PF.mkst(us, tick)

    def bo2_run(on):
        VF.VIL4D_BO2_ON = on
        st = deployed(10)
        t = T.Tactician(PF.DB, log=[].append)
        t.phase, t.phase_since, t.plan = "form", 0, {"intent": "x", "posture": "attack"}
        t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line1"}
        t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
        t.init_men = {u["id"]: u["men"] for u in st["units"]}
        t.notes, t.tick, t.step_since = {}, st["tick"], 0
        PRF.PR1_ON = False
        try:
            gs = [{"name": "Line 1", "units": ["A1.3", "A1.6", "A1.2", "A1.7"], "task": "move", "to": [21, 0], "shape": "line",
                   "face": [0, 300], "run": False}]
            PKW.apply(t, st, gs, t.foes(st))   # tick 10: the swap starts (A1.6 crosses)
            st2 = deployed(20)
            gs2 = [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.7"], "task": "move", "to": [21, 0], "shape": "line",
                    "face": [0, 300], "run": False},
                   {"name": "VIL1 North gap A1.6 stage", "units": ["A1.6"], "task": "move", "to": [100, 100], "shape": "free"}]
            PKW.apply(t, st2, gs2, t.foes(st2))   # tick 20: A1.6 now belongs to the village plan
        finally:
            PRF.PR1_ON = True
        return t, gs2

    t_on, g_on = bo2_run(True)
    t_off, g_off = bo2_run(False)
    VF.VIL4D_BO2_ON = True
    gof = lambda gs, x: [g["name"] for g in gs if x in g["units"]]   # noqa: E731
    check("D1 switch off (old): the running swap takes the plan unit A1.6 into a 'Line 1 BO2 swap' group",
          any(n.startswith("Line 1 BO2 swap") for n in gof(g_off, "A1.6")), gof(g_off, "A1.6"))
    check("D2 on: A1.6 stays in its VIL1 group, no BO2 group takes it", gof(g_on, "A1.6") == ["VIL1 North gap A1.6 stage"], gof(g_on, "A1.6"))
    check("D3 plan_unit: a VIL1 or FORT1 group is the plan's, a Line 1 group is not",
          VF.plan_unit([{"name": "VIL1 East gap A1.2 fight", "units": ["A1.2"]}], "A1.2")
          and not VF.plan_unit([{"name": "Line 1", "units": ["A1.2"]}], "A1.2") and not VF.plan_unit(None, "A1.2"))

    print("--- E. full Tactician.step guards")
    sys.path.insert(0, os.path.join(_twaipath.TESTS))
    PIKE_H = HOP

    def village_scene(on_fill, on_phx, ticks=40, late=True):
        VF.VIL4D_LATE_FILL_ON, VF.VIL4D_PHX_ON = on_fill, on_phx
        own = [PF.un("A1.1", "Rom_General", 640, 230, men=100, kind="cav")]
        own += [PF.un("A1.%d" % i, HAST, 560 + 14 * (i % 10), 200 + 20 * (i // 10), men=160, kind="inf") for i in range(2, 30)]
        own += [PF.un("A1.30", PIKE_H, 700, 330, men=160, kind="inf")]
        if late:
            own += [PF.un("A1.%d" % i, HAST, 950 + 6 * (i - 36), 400, men=160, kind="inf") for i in range(36, 41)]
        for u in own:
            u["general"] = u["id"] in ("A1.1", "A1.30")
        his = his_sq(8)
        lg = []
        t = T.Tactician(PF.DB, log=lg.append)
        t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
        t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
        t.roles = {u["id"]: "line1" for u in own}
        t.roles["A1.1"] = "general"
        t.roles["A1.30"] = "general"
        t.phase, t.phase_since, t.step_since = "advance", 0, 0
        t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
        t.gabil.avail = {}
        t.gabil.known = True
        s = V.state(t)
        s["model"] = VM
        # the plan of battle 2 (28 foot) is fixed already; the Southeast group is mostly missing (held by LF1): A1.21 to A1.29
        want = {NG: ["A1.%d" % i for i in range(2, 11)], EG: ["A1.%d" % i for i in range(11, 21)],
                SG: ["A1.%d" % i for i in range(21, 24)]}
        s["aplan"] = {"gaps": list(want), "near": list(GL), "want": want}
        s.update({"amode": "mass", "go": False, "t0": None, "men": (1000, 1200), "cpm": 3.0,
                  "stage_m": {k: 40.0 for k in want}, "wait_s": 180})
        names = {}
        for k in range(1, ticks + 1):
            st = PF.mkst(own + his, k)
            t.step(st, {})
            for g in t.last_groups or []:
                for uid in g.get("units") or []:
                    names[uid] = g["name"]
        return t, lg, names

    LATE = ["A1.%d" % i for i in range(36, 41)]
    # A1.24 to A1.29 are no plan units of this scene (their gap group is short): they are late units too, like in battle 2
    ta, lga, na = village_scene(True, True, ticks=2)
    tb, lgb, nb = village_scene(False, False, ticks=2)
    VF.VIL4D_LATE_FILL_ON = VF.VIL4D_PHX_ON = True
    wa = [x for x in LATE + ["A1.%d" % i for i in range(24, 30)] if SG in str(na.get(x))]
    wb = [x for x in LATE + ["A1.%d" % i for i in range(24, 30)] if SG in str(nb.get(x))]
    nn = lambda nm, g: sum(1 for x in LATE + ["A1.%d" % i for i in range(24, 30)] if g in str(nm.get(x)))   # noqa: E731
    check("E1 on: the late units (A1.36 to A1.40 and the unplanned rest) fill the Southeast gap (%d of 11 in its groups)" % len(wa),
          len(wa) >= 6 and nn(na, NG) < nn(nb, NG), (len(wa), len(wb), nn(na, NG), nn(nb, NG)))
    check("E2 off (guard): the same scene sends them to the main gap (North): more of them in the North groups than on",
          nn(nb, NG) > nn(na, NG) and len(wb) < len(wa), (nn(nb, NG), nn(na, NG)))
    ph_on = any(x.startswith("PHX1: phalanx block A1.30") for x in lga)
    ph_off = any(x.startswith("PHX1: phalanx block A1.30") for x in lgb)
    check("E3 off (old): the hoplite general A1.30 forms a one-unit PHX1 block (the block LF1 levels the foot with)", ph_off, lgb[-3:])
    check("E4 on: VIL1 leads, the general forms no PHX1 block", not ph_on, [x for x in lga if "PHX1" in x][:2])
    check("E5 no error lines with the switches on", not any("error" in x.lower() for x in lga), [x for x in lga if "error" in x.lower()][:2])
    VF.VIL4D_LATE_FILL_ON = VF.VIL4D_PHX_ON = True
    check("E6 leads() is True in the village attack scene (gap groups published) and False in a plain field tactician",
          VF.leads(ta, {"tick": 2}) and not VF.leads(T.Tactician(PF.DB, log=[].append), {"tick": 5}))

    print("--- F. hooks and defaults")
    src_v = inspect.getsource(V)
    check("F1 twai_village: one hook per rule (late_gap, gaps_max, VF import), each at most 2 lines",
          src_v.count("VF.late_gap(") == 1 and src_v.count("VF.gaps_max(") == 1 and src_v.count("import twai_vilfill as VF") == 1)
    check("F2 BO2 and PKW1 hooks: one plan_unit call in twai_blockswap, one general_free call in twai_pikewall",
          inspect.getsource(BS).count(".plan_unit(") == 1 and inspect.getsource(PKW).count(".general_free(") == 1)
    VF2 = importlib.reload(VF)
    check("F3 all four switches default ON; the chosen values: 8 units per gap, 4 gaps at most, ties within 10 %",
          VF2.VIL4D_LATE_FILL_ON and VF2.VIL4D_SIDES_ON and VF2.VIL4D_BO2_ON and VF2.VIL4D_PHX_ON
          and VF2.VIL4D_BIG_PER_GAP == 8 and VF2.VIL4D_BIG_GAPS_MAX == 4 and abs(VF2.VIL4D_FILL_TIE - 1.10) < 1e-9)
finally:
    VF.VIL4D_LATE_FILL_ON = VF.VIL4D_SIDES_ON = VF.VIL4D_BO2_ON = VF.VIL4D_PHX_ON = True
    VAR.VIL4D_ARRIVE_ON = True
    PRF.PR1_ON = True

print("RESULT vil4d_sides: %s (%d fails)" % ("OK" if not fails else "FAIL " + ", ".join(fails), len(fails)))
sys.exit(len(fails))
