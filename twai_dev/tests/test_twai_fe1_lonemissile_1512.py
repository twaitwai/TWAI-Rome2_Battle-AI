"""test_twai_fe1_lonemissile_1512.py - FE1 fix 15.12. (owner 15.12., session 20261215_083702, village roman_minor_city_c): one rider
hunts an enemy missile or artillery unit that stands alone (twai_farmissile, called from twai_farfoes.hunt; the offer goes to the
ARB5 rider owner, twai_arb5rider.offer src FE1 kind hunt).

Game test: E1.26 and E1.27 (Rom_Ballista, 40 men, state kind ranged) stood alone west of the village the whole battle while all AI
riders sat in VIL1 jobs. FE1 hunted only the enemy general, and only with riders of the free groups, never a VIL1 rider.
Unit checks stub twai_jobvalue.value (the STR1 value of a ballista unit is 3949 against 1410 for 100 Equites: with the real values the
ARB5 owner refuses the hunt of the game test, see the report); the full step runs once with a stub and once with the real values.
A: target and cover. B: the lane. C: the pick (value, KU1 bar, reach, pool). D: the hunt (offer, one rider, ends). E: the village step.
F: switches and hooks. Start: python twai_dev\\tests\\test_twai_fe1_lonemissile_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib
import inspect
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_arb5rider as A5R  # noqa: E402
import twai_farfoes as FE  # noqa: E402
import twai_farmissile as FM  # noqa: E402
import twai_front2 as F2  # noqa: E402
import twai_gangup as GNG  # noqa: E402
import twai_jobvalue as JV  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
GL = {g["name"]: g for g in VM.gaps}
HAST, PRIN, GUARD, EQ, SWORD, ARCH, BAL = "Rom_Hastati", "Rom_Principes_Early_Allied", "GAR_Ita_Town_Guard", "Rom_Equites", \
    "Rom_Legionaries", "3c_Aux_Archers", "Rom_Ballista"
V.VIL4A_WP_ON = False
RID = ["A1.4", "A1.6", "A1.7", "A2.4", "A2.5", "A1.29", "A1.34", "A1.35"]
_orig_value = JV.value
STUB = {"on": False, "v": 800.0, "ratio_p": 0.8}


def stub_value(tac, st, uid, offer):
    if STUB["on"] and offer.get("tid") in ("E1.26", "E1.27", "E1.28"):
        return STUB["v"], 1500.0, STUB["ratio_p"], 100.0
    return _orig_value(tac, st, uid, offer)


JV.value = stub_value


def tac_for(phase="engage"):
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    return t, lg


def ctx(t, units, tick=500):
    st = PF.mkst(units, tick)
    foes = t.foes(st)
    groups = []
    for u in units:
        if u["side"] == "A":
            groups.append({"name": "VIL1 riders %s lurk" % u["id"], "units": [u["id"]], "task": "move", "to": [0.0, 0.0]})
    c = F2._Ctx(t, st, groups, foes)
    c.foes_list = list(foes)
    return st, groups, foes, c


def rider(uid, x, z, typ=EQ):
    return PF.un(uid, typ, x, z, men=100, kind="cav")


def bal(uid, x, z):
    return PF.un(uid, BAL, x, z, men=40, kind="ranged")


try:
    print("--- A. target and cover")
    t, lg = tac_for()
    sword = PF.un("E1.40", SWORD, 0.0, 0.0, men=150, kind="inf")
    spear = PF.un("E1.41", GUARD, 0.0, 0.0, men=150, kind="inf")
    amz = PF.un("E1.42", "3c_Ala_Alani_Horse_Skirmishers", 0.0, 0.0, men=100, kind="cav")
    rt = bal("E1.43", 0.0, 0.0)
    rt["routing"] = True
    check("A1 target kind: artillery (state kind ranged), bow foot and javelin foot are targets; missile cavalry, sword foot, a "
          "routing unit are not",
          all(FM.is_target_kind(t, e) for e in (bal("E1.26", 0, 0), PF.un("E1.27", ARCH, 0, 0, men=120, kind="ranged"),
                                                 PF.un("E1.28", "Rom_Velites", 0, 0, men=175, kind="ranged")))
          and not any(FM.is_target_kind(t, e) for e in (amz, sword, rt)))
    own = [rider("A1.4", 0.0, 300.0)]
    e1 = bal("E1.26", 0.0, 0.0)
    near_s = PF.un("E1.40", SWORD, 60.0, 0.0, men=150, kind="inf")
    far_s = PF.un("E1.40", SWORD, 120.0, 0.0, men=150, kind="inf")
    twin = bal("E1.27", 30.0, 20.0)
    near_sp = PF.un("E1.41", GUARD, 0.0, 70.0, men=150, kind="inf")
    near_c = PF.un("E1.42", EQ, 0.0, -70.0, men=100, kind="cav")

    def lone_with(*others):
        st, g, foes, c = ctx(t, own + [e1] + list(others))
        return FM.lone(t, c, c.foes["E1.26"])
    check("A2 cover: melee foot at 60 m, a spear unit at 70 m and a rider at 70 m cover it (FE1_ESCORT_M 80 m); foot at 120 m and a "
          "second ballista beside it do not", not lone_with(near_s) and not lone_with(near_sp) and not lone_with(near_c)
          and lone_with(far_s) and lone_with(twin) and lone_with())
    touch = rider("A1.5", 20.0, 0.0)
    st_, g_, f_, c_ = ctx(t, [touch, e1])
    check("A3 a lone unit in melee with an own unit is not a hunt target", not FM.lone(t, c_, c_.foes["E1.26"]))

    print("--- B. the lane")
    r1 = rider("A1.4", 0.0, 400.0)
    st, g, foes, c = ctx(t, [r1, e1, bal("E1.27", 25.0, 30.0)])
    ok_second = FM.lane_clear(t, c, r1, c.foes["E1.26"]) and not FE.lane_clear(c, r1, c.foes["E1.26"])
    st, g, foes, c = ctx(t, [r1, e1, PF.un("E1.41", GUARD, 10.0, 200.0, men=150, kind="inf")])
    blocked_sp = not FM.lane_clear(t, c, r1, c.foes["E1.26"])
    st, g, foes, c = ctx(t, [r1, e1, PF.un("E1.40", SWORD, -10.0, 150.0, men=150, kind="inf")])
    blocked_sw = not FM.lane_clear(t, c, r1, c.foes["E1.26"])
    st, g, foes, c = ctx(t, [r1, e1, PF.un("E1.41", GUARD, 200.0, 200.0, men=150, kind="inf")])
    check("B1 the lane: a second ballista near the line is no block (twai_farfoes.lane_clear says blocked), a spear unit or a sword "
          "unit within FE1_LANE_M of the ride is, a spear unit 200 m aside is not",
          ok_second and blocked_sp and blocked_sw and FM.lane_clear(t, c, r1, c.foes["E1.26"]))

    print("--- C. the pick (value stubbed by rider)")
    byrid = {"A1.4": (300.0, 1.5), "A1.6": (900.0, 1.4), "A1.7": (700.0, 2.0)}

    def val(tac, st, u, e):
        return byrid.get(u["id"], (-50.0, 0.2))
    FM._value, _fv = val, FM._value
    r4, r6, r7 = rider("A1.4", 0.0, 300.0), rider("A1.6", 10.0, 310.0), rider("A1.7", 20.0, 320.0)
    st, groups, foes, c = ctx(t, [r4, r6, r7, e1])
    gof = GNG.CC._group_of(c.groups)
    pool = FM._pool(t, c, gof, set())
    pk = FM._pick(t, st, c, c.foes["E1.26"], pool, st["tick"])
    check("C1 the pool takes VIL1 rider groups; the pick is the best value (A1.6), not the nearest", len(pool) == 3 and pk and pk[0]["id"] == "A1.6",
          (len(pool), pk))
    byrid2 = {"A1.4": (-10.0, 3.0), "A1.6": (400.0, 0.5), "A1.7": (0.0, 3.0)}
    FM._value = lambda tac, st, u, e: byrid2[u["id"]]
    pk2 = FM._pick(t, st, c, c.foes["E1.26"], pool, st["tick"])
    check("C2 no pick when no rider has a value above 0 and a ratio at the KU1 bar of kind missile_hunt (%.1f)" % FM._mod("twai_judge").threshold(
        t, "missile_hunt"), pk2 is None, pk2)
    FM._value = val
    far = rider("A1.8", 0.0, 1500.0)
    byrid["A1.8"] = (5000.0, 5.0)
    st, groups, foes, c = ctx(t, [r4, r6, r7, far, e1])
    pool = FM._pool(t, c, GNG.CC._group_of(c.groups), set())
    pk3 = FM._pick(t, st, c, c.foes["E1.26"], pool, st["tick"])
    check("C3 a rider that cannot reach the target within FE1_HUNT_REACH_S at its run speed is not picked", pk3 and pk3[0]["id"] != "A1.8", pk3)
    gen = rider("A1.1", 0.0, 330.0)
    gen["general"] = True
    busy = rider("A1.9", 5.0, 15.0)
    waits, claimed = rider("A1.10", 30.0, 330.0), rider("A1.11", 40.0, 330.0)
    st, groups, foes, c = ctx(t, [r4, gen, busy, waits, claimed, e1])
    for g in groups:
        if g["units"] == ["A1.10"]:
            g["name"] = "Hammer left waits"
    __import__("twai_arbclaim").write(t, "A1.11", "ESC1", "escape", st["tick"])
    pool = FM._pool(t, c, GNG.CC._group_of(c.groups), set())
    check("C4 not in the pool: the general, a rider in melee (touching the target), a rider in a waits group, a rider a safety writer holds "
          "(ESC1 claim); the free VIL1 rider stays", [u["id"] for u in pool] == ["A1.4"], [u["id"] for u in pool])
    FM._value = _fv

    print("--- D. the hunt (stubbed value)")
    STUB.update({"on": True, "v": 800.0, "ratio_p": 0.8})
    FM.FE1M_ON = True

    def run_hunt(tac, units, tick, groups=None):
        st = PF.mkst(units, tick)
        foes = tac.foes(st)
        gs = groups if groups is not None else [{"name": "VIL1 riders %s lurk" % u["id"], "units": [u["id"]], "task": "move", "to": [0.0, 0.0]}
                                                for u in units if u["side"] == "A"]
        tac.tick = tick
        tac.notes = {}
        FM.hunt(tac, st, gs, foes)
        return gs, st

    t2, lg2 = tac_for()
    us = [rider("A1.4", 0.0, 300.0), rider("A1.6", 10.0, 310.0), bal("E1.26", 0.0, 0.0)]
    n0 = (A5R.summary(t2) or {}).get("offer", 0)
    gs, st2 = run_hunt(t2, us, 600)
    hunts = [g for g in gs if g["name"].startswith("FE1 hunt")]
    check("D1 one rider hunts the lone ballista: an attack group FE1 hunt on E1.26, the other rider keeps its VIL1 group, the offer is recorded "
          "for the ARB5 owner (src FE1)", len(hunts) == 1 and hunts[0]["target"] == "E1.26" and hunts[0]["task"] == "attack"
          and sum(1 for g in gs if g["name"].startswith("VIL1")) == 1 and (A5R.summary(t2) or {}).get("offer", 0) - n0 == 1
          and any("FE1: " in x and "hunts the lone artillery unit E1.26" in x for x in lg2), ([g["name"] for g in gs], lg2[-1:]))
    check("D2 twai_farfoes.hunting says true for the target (F3 forms no gang on it), false for another unit", FE.hunting(t2, "E1.26")
          and not FE.hunting(t2, "E1.99") and FM.hunting(t2, "E1.26"))
    gs2, st2 = run_hunt(t2, us, 601)
    check("D3 the hunt is held the next tick with the same rider (no second pick)", len([g for g in gs2 if g["name"].startswith("FE1 hunt")]) == 1
          and [g for g in gs2 if g["name"].startswith("FE1 hunt")][0]["units"] == hunts[0]["units"])
    us_c = us + [PF.un("E1.40", SWORD, 50.0, 0.0, men=150, kind="inf")]
    gs3, st3 = run_hunt(t2, us_c, 602)
    check("D4 the hunt ends when the target gets cover (melee foot within 80 m): the rider gets no FE1 group, one log line",
          not any(g["name"].startswith("FE1 hunt") for g in gs3) and not FM.hunting(t2, "E1.26")
          and any("hunt on the lone missile unit E1.26 ends (it got cover)" in x for x in lg2), lg2[-2:])
    t3, lg3 = tac_for()
    run_hunt(t3, us, 700)
    rr = bal("E1.26", 0.0, 0.0)
    rr["routing"] = True
    gs4, _s = run_hunt(t3, [us[0], us[1], rr], 701)
    check("D5 the hunt ends when the target routs (pursuit decides)",
          not any(g["name"].startswith("FE1 hunt") for g in gs4) and not FM.hunting(t3, "E1.26"), [g["name"] for g in gs4])
    t4, lg4 = tac_for()
    run_hunt(t4, us, 800)
    gs5, _s = run_hunt(t4, us, 800 + FM.FE1M_HUNT_S)
    check("D6 after FE1M_HUNT_S s the hunt is over (a new pick may follow, never one hunt for ever)",
          any("ends (%d s)" % FM.FE1M_HUNT_S in x for x in lg4), lg4[-3:])
    t5, lg5 = tac_for()
    many = [rider("A1.%d" % (4 + i), 10.0 * i, 300.0) for i in range(5)] + [bal("E1.26", 0.0, 0.0), bal("E1.27", 300.0, -100.0), bal("E1.28", -300.0, -100.0)]
    gs6, _s = run_hunt(t5, many, 900)
    ids = [g["target"] for g in gs6 if g["name"].startswith("FE1 hunt")]
    check("D7 one rider per target, at most FE1M_MAX_HUNTS (%d) targets at a time, each with its own rider" % FM.FE1M_MAX_HUNTS,
          len(ids) == FM.FE1M_MAX_HUNTS and len(set(ids)) == len(ids), ids)
    t6, lg6 = tac_for(phase="advance")
    gs7, _s = run_hunt(t6, us, 950)
    t6b, _l = tac_for()
    t6b.hopeless = True
    gs8, _s = run_hunt(t6b, us, 951)
    check("D8 no hunt before the engage phase and none when the battle is hopeless",
          not any(g["name"].startswith("FE1 hunt") for g in gs7 + gs8))
    STUB["on"] = False
    t7, lg7 = tac_for()
    FM.FE1M_ON = False
    gs9, _s = run_hunt(t7, us, 960)
    FM.FE1M_ON = True
    check("D9 switch off (FE1M_ON): nothing happens", not any(g["name"].startswith("FE1 hunt") for g in gs9) and not FM.hunting(t7, "E1.26"))
    t8, lg8 = tac_for()
    gs10, _s = run_hunt(t8, us, 970)
    check("D10 with the real STR1 values a lone ballista gets one rider (STR1 fix 15.12.: the melee forecast measures the crew by the "
          "melee role level, not the artillery level 148 that made a ballista unit 3949 against 100 Equites 1410)",
          sum(1 for g in gs10 if g["name"].startswith("FE1 hunt")) == 1, [g["name"] for g in gs10])

    print("--- E. the village step (battle 20261215_083702 scene, riders in VIL1 jobs)")
    V.VIL4A_WP_ON = False

    def village(stub, ticks, typ=BAL, switch=True):
        STUB["on"] = stub
        FM.FE1M_ON = switch
        t, lg = tac_for()
        own = [PF.un("A1.1", "Rom_General", 640, 230, men=100, kind="cav")]
        own += [PF.un("A1.%d" % i, HAST, 600 + 12 * (i % 10), 200 + 10 * (i // 10), men=160, kind="inf")
                for i in range(2, 14) if "A1.%d" % i not in RID and i not in (10, 11)]
        own += [PF.un("A1.10", HAST, 176, -108, men=160, kind="inf"), PF.un("A1.11", HAST, 612, 210, men=160, kind="inf")]
        for k, r in enumerate(RID):
            own.append(PF.un(r, EQ, -140 + 10 * (k % 4), 130 + 20 * (k // 4), men=100, kind="cav"))
        sp = PF.un("E1.8", GUARD, 172, -130, men=145, kind="inf")
        sp["spear"] = True
        his = [sp] + [PF.un("E1.%d" % (40 + i), PRIN, -50 + 20 * i, 10, men=145, kind="inf") for i in range(5)]
        his += [PF.un("E1.26", typ, -480, -130, men=40 if typ == BAL else 120, kind="ranged"),
                PF.un("E1.27", typ, -500, -150, men=40 if typ == BAL else 120, kind="ranged")]
        t.roles = {"A1.1": "general"}
        t.roles.update({u["id"]: "line1" for u in own if u["id"] != "A1.1" and u["id"] not in RID})
        t.roles.update({r: "hammer_left" for r in RID})
        s = V.state(t)
        s["model"] = VM
        want = {"North gap": ["A1.%d" % i for i in range(2, 6)], "East gap": ["A1.10", "A1.11"], "Southeast gap": ["A1.12", "A1.13"]}
        s["aplan"] = {"gaps": list(want), "near": list(GL), "want": want}
        s.update({"amode": "mass", "go": True, "t0": None, "men": (1000, 1200), "cpm": 3.0,
                  "stage_m": {k: 40.0 for k in want}, "wait_s": 180})
        seen = []
        for k in range(1, ticks + 1):
            t.step(PF.mkst(own + his, 100 + k), {})
            seen.append({uid: g["name"] for g in t.last_groups or [] for uid in g.get("units") or [] if uid in RID})
        return t, lg, seen

    t_on, lg_on, seen_on = village(True, 14)
    fe_on = [uid for uid, n in seen_on[-1].items() if n.startswith("FE1 hunt")]
    check("E1 stubbed values: two riders hunt the two ballistas through the ARB5 owner (final group FE1 hunt, log 'ARB5 rider ... FE1'), the six "
          "others keep their VIL1 jobs, one group per rider every tick",
          len(fe_on) == 2 and sum(1 for n in seen_on[-1].values() if n.startswith("VIL1 riders")) == 6
          and all(len(s) == len(RID) for s in seen_on) and any("ARB5 rider:" in x and " FE1 " in x for x in lg_on),
          (seen_on[-1], [x for x in lg_on if "ARB5 rider" in x][:2]))
    t_off, lg_off, seen_off = village(True, 14, switch=False)
    check("E2 switch off (FE1M_ON): the same scene leaves every rider in its VIL1 job", all(n.startswith("VIL1 riders") for n in seen_off[-1].values()),
          seen_off[-1])
    t_re, lg_re, seen_re = village(False, 14)
    outcome = sorted(n for n in seen_re[-1].values() if n.startswith("FE1"))
    print("INFO  real STR1 values, two ballistas alone at 430 m: hunt started: %s" % ("yes" if outcome else "no (the artillery value blocks it)"))
    check("E3 real values (the full step guard): no error, every rider has exactly one group every tick",
          not any("FE1" in x and "error" in x.lower() for x in lg_re) and all(len(s) == len(RID) for s in seen_re))
    t_ar, lg_ar, seen_ar = village(False, 14, typ=ARCH)
    print("INFO  real STR1 values, two archer units alone at 430 m: hunt started: %s" % (
        "yes" if any(n.startswith("FE1") for n in seen_ar[-1].values()) else "no"))

    print("--- F. hooks and defaults")
    src_f = inspect.getsource(FE)
    FM2 = importlib.reload(FM)
    check("F1 hooks: twai_farfoes.hunt calls twai_farmissile.hunt once and hunting() asks it; FE1 is a rider job source of the ARB5 owner; "
          "FE1M_ON defaults ON", src_f.count('_mod("twai_farmissile").hunt(') == 1 and '_mod("twai_farmissile").hunting(' in src_f
          and "FE1" in A5R.JOB_SRCS and FM2.FE1M_ON is True)
finally:
    JV.value = _orig_value
    STUB["on"] = False
    FM.FE1M_ON = True

print("RESULT fe1_lonemissile_1512: %s (%d fails)" % ("OK" if not fails else "FAIL " + ", ".join(fails), len(fails)))
sys.exit(len(fails))
