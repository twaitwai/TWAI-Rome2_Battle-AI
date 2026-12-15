"""test_twai_lnd1e.py - LND1 fix 09.12. (owner game test 20261208_140208, roman_minor_port_b): beach choice by total
time (sea + unload + walk to the general) with a sea safety check (his ships), 80 m water point (SHIP_OFF_M) for villages
and cities, the ship faces the beach, no own beach run after a release re-sail, city hand-over uses pick().
Start: python twai_dev\\tests\\test_twai_lnd1e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
import twai_beachside as _BSD  # noqa: E402
_BSD.LND1_SIDE_ON = False   # pinned off (LND1 fix 14.12.): the scenes expect the old beach pick, which sails over the land side of a village beach line; test_twai_portdef_1412.py covers the new rule
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_TURN_ON = False   # fix 09.12. (15): these checks pin the old 70/80 m water point; the turn point: test_twai_lnd1n.py
import twai_tactics as T  # noqa: E402
LND.LND1_OWN_ON = False   # pin LND1 fix 08.12. (3): this test measures the game AI hand-over (release / planner); the own landing is test_twai_lnd1f.py
LND.LND1_ROUTE_ON = False   # pin LND1 fix 08.12. (12): the beach scenes are straight-line ones; the sea routes are test_twai_lnd1l.py
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)
SHIP0 = (486.0, 251.0)   # A1.20 at t=23 of the game test 20261208_140208
GEN0 = (41.0, -172.0)    # the general A1.1 of that test


def un(uid, typ, x, z, kind, gen=False):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = gen
    return u


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def his_units():
    return [un("E1.%d" % (i + 2), "Rom_Hastati", 20.0 + 25 * i, 120.0 + 15 * (i % 2), "inf") for i in range(6)]


def tact():
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = PZ, (PZ[0], PZ[1] + 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    return t, lg


def far_his():
    """His foot far in the west: most beaches are safe, so the choice among them is by total time."""
    return [un("E1.%d" % (i + 2), "Rom_Hastati", -500.0 + 25 * i, 100.0, "inf") for i in range(4)]


def scene(gen=GEN0, his=None, eships=(), army=None):
    ax, az = army or gen
    own = [un("A1.1", "Rom_General", gen[0], gen[1], "cav", gen=True)] +         [un("A1.%d" % (2 + i), "Rom_Hastati", ax - 40 + 20 * i, az + 20, "inf") for i in range(3)]
    ship = un("A1.20", "3c_Aux_Archers", SHIP0[0], SHIP0[1], "ship")
    es = [un("E1.%d" % (60 + i), "3c_Aux_Archers", x, z, "ship") for i, (x, z) in enumerate(eships)]
    hs = his if his is not None else his_units()
    return own + [ship] + es + hs, ship, hs


def pick(gen=GEN0, his=None, eships=(), army=None, **kw):
    units, ship, hs = scene(gen, his, eships, army)
    t, _lg = tact()
    st = PF.mkst(units, 12)
    return LND.pick(t, st, VM, SHIP0, hs, {}, st["by_id"]["A1.20"], **kw), t, st, hs


try:
    print("--- beach choice by total time to the general")
    r, t, st, hs = pick()
    check("E1 general in the south-east: the south-east beach S2 (404, -164) wins, not the north-east (268, 134) nor the "
          "north beach (z > 200)", r is not None and r["safe"] and r["q"][0] > 380 and r["q"][1] < -100, r and r["q"])
    check("E2 total time = sea (ship speed) + unload + walk at the troops' run speed (unit data)",
          abs(r["t_total"] - (d(SHIP0, r["off"]) / LND.LND1_SHIP_V + LND.LND1_UNLOAD_S
                              + r["walk"] / float(PF.DB.get("3c_Aux_Archers")["speed_run"]))) < 0.5, r["t_total"])
    check("E3 the numbers are marked: sea speed and unload time guessed", LND.LND1_SHIP_V == 5.0 and LND.LND1_UNLOAD_S == 20.0)
    r2, _t, _s, _h = pick(gen=(260.0, 100.0), army=PZ, his=far_his())
    check("E4 general next to the north-east beach: the pick follows the general (q within 150 m of (268, 134))",
          r2 is not None and d(r2["q"], (268.0, 134.0)) < 150.0, r2 and r2["q"])
    LND.LND1_TIME_ON = False
    r3, _t, _s, _h = pick(gen=(260.0, 100.0), army=PZ, his=far_his())
    LND.LND1_TIME_ON = True
    check("E5 LND1_TIME_ON off: the old choice (walk to the square / army centre, not the general)",
          r3 is not None and d(r3["q"], r2["q"]) > 100.0, (r3 and r3["q"], r2["q"]))

    print("--- sea safety: his ships")
    rf, t, st, hs = pick(his=far_his())
    off1 = rf["off"]
    near_sea = [(off1[0] + 40.0, off1[1] + 40.0)]
    check("E6 an enemy ship near the water point is faster there: negative sea margin",
          LND.sea_slack_s(t, SHIP0, off1, [un("E1.60", "3c_Aux_Archers", near_sea[0][0], near_sea[0][1], "ship")]) < 0.0)
    r4, _t, _s, _h = pick(eships=near_sea, his=far_his())
    check("E7 that beach is unsafe on the water now (his ship is there first): the pick leaves it; a safe pick always has "
          "the sea margin of LND1_MARGIN_S, else it is flagged unsafe (his ship runs at the same speed from the east)",
          r4 is not None and d(r4["q"], rf["q"]) > 30.0 and (not r4["safe"] or r4["sea_s"] >= LND.LND1_MARGIN_S),
          r4 and (r4["q"], r4["safe"], r4["sea_s"]))
    r4b, _t, _s, _h = pick(eships=[(250.0, 150.0)], his=far_his())
    check("E7b his ship 100 m west of the north-east water point: that beach is not picked as safe",
          r4b is not None and (d(r4b["q"], rf["q"]) > 30.0 or not r4b["safe"]), r4b and r4b["q"])
    check("E8 no enemy ships: the water is safe (sea margin none), pick as without ships",
          r["sea_s"] >= 1e8 and LND.sea_slack_s(t, SHIP0, off1, []) >= 1e8)
    r5, _t, _s, _h = pick(eships=[(-900.0, -900.0)], his=far_his())
    check("E9 an enemy ship far away (1300 m beyond the beach): still the same safe beach",
          r5 is not None and d(r5["q"], rf["q"]) < 1.0 and r5["safe"] and r5["sea_s"] < 1e8, r5 and (r5["q"], r5["sea_s"]))
    LND.LND1_SEA_SAFE_ON = False
    r6, _t, _s, _h = pick(eships=near_sea, his=far_his())
    LND.LND1_SEA_SAFE_ON = True
    check("E10 LND1_SEA_SAFE_ON off: enemy ships are ignored (the same pick as without)", r6 is not None
          and d(r6["q"], rf["q"]) < 1.0, r6 and r6["q"])
    r7, _t, _s, hs7 = pick(his=far_his() + [un("E1.30", "Rom_Hastati", rf["q"][0] - 20, rf["q"][1], "inf")])
    check("E11 safety beats shortness: his foot next to the shortest beach: a longer but safe beach",
          r7 is not None and r7["safe"] and d(r7["q"], rf["q"]) > 30.0 and r7["t_total"] > rf["t_total"],
          r7 and (r7["q"], r7["t_total"], rf["t_total"]))
    allh = his_units() + [un("E1.%d" % (40 + i), "Rom_Hastati", x, z, "inf")
                          for i, (x, z) in enumerate([(400, -180), (420, -60), (300, 110), (-60, -400), (60, -360)])]
    r8, _t, _s, _h = pick(his=allh)
    check("E12 none safe: the largest margin is taken, not safe", r8 is not None and not r8["safe"], r8 and r8["safe"])

    print("--- 80 m water point and facing")
    q, off, land = LND.target((486.0, 251.0), (404.0, -164.0), ((390.0, -208.0), (404.0, -164.0)), [])
    check("E13 owner 09.12.: the water point is 80 m off the beach (T.SHIP_OFF_M, villages and cities)",
          T.SHIP_OFF_M == 80.0 and abs(d(off, q) - 80.0) < 0.1 and LND.LND1_OFF_CITY_ON, (d(off, q), T.SHIP_OFF_M))
    LND.LND1_OFF_CITY_ON = False
    _q, off2, _l = LND.target((486.0, 251.0), (404.0, -164.0), ((390.0, -208.0), (404.0, -164.0)), [])
    LND.LND1_OFF_CITY_ON = True
    check("E14 switch off: the old 70 m", abs(d(off2, q) - LND.LND1_OFF_M) < 0.1 and LND.LND1_OFF_M == 70.0)

    def run(ticks, hook, planner=False):
        units, ship, hs = scene()
        t, lg = tact()
        t.roles = {u["id"]: "line1" for u in units if u["kind"] == "inf"}
        ab = {}
        for k in range(1, ticks + 1):
            sh = next(u for u in units if u["id"] == "A1.20")
            hook(t, k, sh, t.ship_hand.get("A1.20"))
            _p, abil = t.step(PF.mkst(units, k), {})
            ab[k] = [x for x in (abil or []) if x.startswith("o=A1.20,")]
        return t, lg, ab

    t1, lg1, ab1 = run(3, lambda t, k, u, j: None)
    mv = [x for k in ab1 for x in ab1[k] if ",move," in x]
    j1 = t1.ship_hand["A1.20"]
    import twai_exec as X  # noqa: E402
    want = X.bearing_towards(j1["off"], j1["q"])
    fa = mv[0].split(",") if mv else []
    check("E15 the sail order faces the beach (angle = bearing from the water point to the beach point), run",
          len(fa) == 7 and abs(((float(fa[5]) - want + 180) % 360) - 180) < 1.5 and fa[4] == "run", (mv[:1], want))
    check("E16 the pick log carries the total time (owner 09.12.)",
          any("LND1: ship A1.20 lands at the beach" in x and "in all" in x for x in lg1), lg1[:3])

    print("--- take-back toward another beach, no own beach run")

    def to_s1(t, k, u, j):
        """After the hand-over the game AI sails the ship toward S1 (the first beach line, (61, 251))."""
        if j and k == 6:
            u["x"], u["z"] = j["off"][0] + 20.0, j["off"][1] + 20.0
        elif j and k > 6 and j.get("stage") == "game":
            n = d((u["x"], u["z"]), (61.0, 251.0)) or 1.0
            u["x"] += (61.0 - u["x"]) / n * 12.0
            u["z"] += (251.0 - u["z"]) / n * 12.0
        elif j and k > 6 and j.get("stage") == "sail":
            u["x"], u["z"] = j["off"]
    t2, lg2, ab2 = run(60, to_s1)
    backs = [x for x in lg2 if "TWAI takes it back" in x]
    check("E17 the released ship heads for S1 instead of the chosen beach: TWAI takes it back (the take-back compares to the "
          "chosen beach point)", len(backs) >= 1, [x for x in lg2 if "A1.20" in x][-3:])

    def stands(t, k, u, j):
        if j and k == 6:
            u["x"], u["z"] = j["off"][0] + 3.0, j["off"][1]
    t3, lg3, ab3 = run(60, stands)
    check("E18 a released ship that stands is sailed back once and released again, without TWAI's own beach run "
          "(Z13z11e)", len([x for x in lg3 if "after the release" in x]) == 1
          and not [x for x in lg3 if "TWAI sails it itself" in x], [x for x in lg3 if "A1.20" in x][-3:])

    print("--- city (Taras, greek_port_a): the ship hand-over takes its beach from pick()")
    UNITS = next((p for p in (T.P.data_path(PF.GAME, "twai_units.json"),) if os.path.exists(p)), None) \
        if hasattr(T, "P") else None
    import twai_stadt as S  # noqa: E402
    city = S.CityModel(PF.KARTEN, "settlement_greek_ports/greek_port_a", "small")
    CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}

    def cityrun(his=(), on=True):
        LND.LND1_CITY_ON = on
        lg = []
        t = T.Tactician(PF.DB, log=lg.append)
        t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
        t.city, t.city_ok, t.place_fn = city, True, city.place_of
        t.caps = set(CAPS)
        ship = un("A1.15", "Gre_Trireme", 134, 655, "ship")
        ship["men"], ship["width"], ship["alt"] = 60, 6.0, 0.0
        g = [un("A1.1", "Rom_General", 118, 39, "cav", gen=True), un("A1.4", "Rom_Hastati", 44, 33, "inf")]
        far = [un("E1.5", "Rom_Hastati", -420, 160, "inf"), un("E1.6", "Rom_Hastati", -440, 140, "inf")] + list(his)
        t.step(PF.mkst(g + [ship] + far, 80), {})
        LND.LND1_CITY_ON = True
        return t, lg
    tc, lgc = cityrun()
    jc = tc.ship_hand.get("A1.15") or {}
    check("C1 city: LND1 picks the beach for the ship (log line), the job holds its beach and water point",
          [x for x in lgc if x.startswith("LND1: city ship A1.15 picks the beach")] and "q" in jc, lgc[-3:])
    check("C2 city: the water point lies T.SHIP_OFF_M (80 m) off the picked beach",
          jc and abs(d(jc["off"], jc["q"]) - T.SHIP_OFF_M) < 1.0, jc and d(jc["off"], jc["q"]))
    tn, lgn = cityrun(on=False)
    jn = tn.ship_hand.get("A1.15") or {}
    check("C3 city, LND1_CITY_ON off: Tactician.beach_target as before (no LND1 line)",
          not [x for x in lgn if x.startswith("LND1: city")] and "q" in jn, lgn[-2:])
    th, lgh = cityrun(his=[un("E1.9", "Rom_Hastati", jc["q"][0] + 10, jc["q"][1] + 10, "inf")]) if jc else (None, [])
    jh = (th.ship_hand.get("A1.15") if th else None) or {}
    check("C4 city: his foot next to the beach: another beach, safe (safety over shortness)",
          jh and d(jh["q"], jc["q"]) > 30.0, (jh.get("q"), jc.get("q")))
    src = open(LND.__file__, encoding="utf-8").read()
    check("S1 switches default on", all(("\n%s = True" % n) in src for n in
                                       ("LND1_TIME_ON", "LND1_SEA_SAFE_ON", "LND1_OFF_CITY_ON", "LND1_CITY_ON")))
except Exception as ex:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT %d checks failed: %s" % (len(fails), ", ".join(fails) if fails else "OK"))
sys.exit(len(fails))
