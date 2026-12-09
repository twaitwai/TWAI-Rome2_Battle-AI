"""test_twai_two1.py - TWO1 (owner 29.11., twai_twofront.py): his army from two sides. Split into two fronts when our
power is at least 1.2 x his (the second front from line 2, reserve and the wing holds at a local ratio of 0.8, never
line 1), else all on one side first when we beat it before the other joins (defeat in detail, one delay rider), else
one front with the old rules. Three sides: the ring rules stay; one side: RF1 and the normal rules. FACE1 and RF1 face
the main side, DD1 and the FC3 ring yield while TWO1 splits or concentrates.
Synthetic states (metres), types from twai_units.json. Start: python twai_dev\\tests\\test_twai_two1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_arbiter as ARB
import twai_convexline as CV
import twai_refront as RF
import twai_tactics as T
import twai_twofront as TW

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, AGR, TAR, LCV, RGEN = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Gre_Agrarian_Assault_Inf",
                                  "Gre_Tarantine_Cav", "Gre_Light_Cav", "Gre_Royal_Cav")
CHOP = "Gre_Chopper_Perg"
TRI, HAS, PRI, GEN, LEV = "Rom_Triarii", "Rom_Hastati", "Rom_Principes", "Rom_General", "Rom_Leves"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# own army (12140): pike line 1 facing north (+z), melee foot line 2, a reserve, a rider on each wing, the general
OWN = {"A1.1": (RGEN, 0, -60, "general"), "A1.2": (PIKE, -35, 0, "line1"), "A1.3": (PIKE, 0, 0, "line1"),
       "A1.4": (PIKE, 35, 0, "line1"), "A1.5": (AGR, -20, -40, "line2"), "A1.6": (AGR, 20, -40, "line2"),
       "A1.7": (CHOP, 0, -80, "reserve"), "A1.8": (TAR, -90, -20, "hammer_left"),
       "A1.9": (LCV, 90, -20, "hammer_right")}
NORTH = {"E1.2": (HAS, -30, 350), "E1.3": (PRI, 30, 350), "E1.4": (TRI, 0, 380)}    # power 3820
EAST = {"E1.5": (HAS, 400, -40), "E1.6": (HAS, 420, -70)}                            # power 1890


def unit(uid, typ, x, z, men=None, rout=False):
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 180.0,
            "men": men or d.get("men") or 100, "routing": rout, "moving": False, "visible": True, "ammo": None,
            "general": typ in (GEN, RGEN), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, own=None, foes=(NORTH, EAST), rout=()):
    us = [unit(k, v[0], v[1], v[2]) for k, v in (own or OWN).items()]
    for f in foes:
        us += [unit(k, v[0], v[1], v[2], rout=k in rout) for k, v in f.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(own=None, face=(0.0, 300.0), phase="hold"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), face
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {k: v[3] for k, v in (own or OWN).items()}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    st = scene(1, own)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, 1
    return t, logs


def step(t, st):
    t.tick = st["tick"]
    t.notes = {}
    return TW.update(t, st, t.with_role(st, "line1"), t.foes(st))


def ids(us):
    return sorted(u["id"] for u in us)


print("--- 1. switch and values")
check("1a: TWO1 on; split 1.2, hold 0.8, concentrate 1.5, turn 30 s, sides 60 deg or 300 m (30 deg), link 250 m",
      TW.TWO1_ON is True and (TW.TWO1_SPLIT_R, TW.TWO1_HOLD_R, TW.TWO1_DETAIL_R, TW.TWO1_TURN_S, TW.TWO1_SIDE_DEG,
                              TW.TWO1_GAP_M, TW.TWO1_GAP_DEG, TW.TWO1_LINK_M) == (1.2, 0.8, 1.5, 30.0, 60.0, 300.0,
                                                                                    30.0, 250.0))
check("1b: TWO1's groups carry DD1's prefix: arbitration owner DD1, class task (no ARB change)",
      ARB.owner_of(TW.NAME) == ("DD1", "task"), ARB.owner_of(TW.NAME))

print("--- 2. two clusters (north 3820, east 1890), own 12140 >= 1.2 x 5710: split by the ratio")
t, logs = tactician()
st = scene(100)
d = step(t, st)
check("2a: mode split, main front on the north group (in front, no turn), second front against the east group",
      d["mode"] == "split" and ids(d["A"]) == ["E1.2", "E1.3", "E1.4"] and ids(d["B"]) == ["E1.5", "E1.6"],
      {k: v for k, v in d.items() if k in ("mode", "why")})
one = TW.ratio(t, [st["by_id"]["A1.6"]], [st["by_id"]["E1.5"], st["by_id"]["E1.6"]])
check("2b: the second front takes line 2 first (his east group is all spears) and is sized by the ratio: one unit "
      "holds %.2f (under 0.8), so A1.5, A1.6 (ratio %.2f), no line 1 unit, no rider" % (one, d["r_hold"]),
      ids(d["f2"]) == ["A1.5", "A1.6"] and d["r_hold"] >= 0.8 and one < 0.8, ids(d["f2"]))
line = [x for x in logs if x.startswith("TWO1: two fronts")]
check("2d: log 'TWO1: two fronts ... split, the main front beats E1.2, E1.3, E1.4 ..., the second front A1.5, A1.6 "
      "holds E1.5, E1.6'", len(line) == 1 and "split" in line[0] and "the second front A1.5, A1.6 holds E1.5, E1.6"
      in line[0], logs)
used = set()
gs = TW.groups(t, st, t.foes(st), used)
g = gs[0] if gs else {}
face_ok = g.get("face") == [400.0, -40.0]
check("2e: group 'DD1 hold TWO1 second front' (A1.5, A1.6) moves towards E1.5 (120 m out), faces it, units in used",
      g.get("name") == TW.NAME and sorted(g.get("units") or []) == ["A1.5", "A1.6"] and face_ok
      and used == {"A1.5", "A1.6"} and abs(math.hypot(g["to"][0], g["to"][1] + 25.0) - 120.0) < 1.0, gs)
foes = t.foes(st)
mf = TW.main_foes(t, foes)
check("2f: DD1 yields (owns) and FACE1/LA1/RF1 see only the main side: %s" % ids(mf),
      TW.owns(t) and ids(mf) == ["E1.2", "E1.3", "E1.4"])
big = dict(EAST, **{"E1.7": (TRI, 410, -10), "E1.8": (PRI, 440, -40)})
t2, logs2 = tactician()
d2 = step(t2, scene(100, foes=(NORTH, big)))
check("2g: a bigger east group (power %d) gets a bigger second front: %s, ratio %.2f, still no line 1 unit"
      % (sum(t2.power(e) for e in d2.get("B") or []), ids(d2.get("f2") or []), d2.get("r_hold") or 0),
      d2["mode"] == "split" and len(d2["f2"]) >= 3 and not ({"A1.2", "A1.3", "A1.4"} & set(ids(d2["f2"])))
      and d2["r_hold"] >= 0.8, {k: v for k, v in d2.items() if k in ("mode", "why", "pX", "pY")})

HOPS = dict(OWN, **{"A1.5": (HOP, -20, -40, "line2"), "A1.6": (HOP, 20, -40, "line2")})
t3, logs3 = tactician(own=HOPS)
d3 = step(t3, scene(100, own=HOPS))
check("2h: hoplites in line 2 stay in the phalanx block (BO1), like LF2: the second front is %s, ratio %.2f"
      % (ids(d3.get("f2") or []), d3.get("r_hold") or 0), d3["mode"] == "split"
      and not ({"A1.5", "A1.6"} & set(ids(d3["f2"]))) and d3["r_hold"] >= 0.8, d3.get("why"))

print("--- 3. three sides: the ring rules stay exactly as before")
WEST = {"E1.7": (PRI, -420, -40), "E1.8": (HAS, -430, -70)}
t, logs = tactician()
st = scene(100, foes=(NORTH, EAST, WEST))
d = step(t, st)
check("3a: three sides: mode ring, TWO1 owns nothing, FACE1/RF1 get all his units, no group",
      d["mode"] == "ring" and not TW.owns(t) and TW.main_foes(t, t.foes(st)) == t.foes(st)
      and TW.groups(t, st, t.foes(st), set()) == [], d.get("why"))
check("3b: log 'TWO1: his army stands on 3 sides ...: no split, the ring rules stay'",
      any(x.startswith("TWO1: his army stands on 3 sides") and "the ring rules stay" in x for x in logs), logs)

print("--- 4. one cluster or one direction: RF1 and the normal rules")
t, logs = tactician()
st = scene(100, foes=(NORTH,))
d = step(t, st)
check("4a: one cluster: mode None, nothing owned, RF1 gets all his units", d["mode"] is None and not TW.owns(t)
      and TW.main_foes(t, t.foes(st)) == t.foes(st), d)
FAR_N = {"E1.5": (HAS, 20, 750), "E1.6": (HAS, -20, 760)}
t, logs = tactician()
d = step(t, scene(100, foes=(NORTH, FAR_N)))
check("4b: a second group straight behind the first (400 m, 2 deg apart): one direction, DD1's case, no TWO1",
      d["mode"] is None and "one direction" in d["why"], d.get("why"))

print("--- 5. weaker isolated group in front, strong group off the side: all on the weak one first (defeat in detail)")
SMALL = {k: OWN[k] for k in ("A1.1", "A1.2", "A1.3", "A1.4", "A1.8")}   # own 7525
WEAK_N = {"E1.5": (HAS, -60, 90), "E1.6": (HAS, -30, 100)}               # power 1890, 100 m ahead
STRONG_E = {"E1.2": (TRI, 262, 0), "E1.3": (TRI, 262, 30), "E1.4": (PRI, 292, 10), "E1.7": (HAS, 292, 40)}   # 5470
t, logs = tactician(own=SMALL)
st = scene(100, own=SMALL, foes=(WEAK_N, STRONG_E))
d = step(t, st)
check("5a: own 7525 under 1.2 x 7360: no split; own >= 1.5 x his weak group and beaten (%d s) + turn 30 s before "
      "the strong group joins (%d s): concentrate on E1.5, E1.6" % (d.get("tw", 0), d.get("tj", 0)),
      d["mode"] == "detail" and ids(d["A"]) == ["E1.5", "E1.6"] and d["tw"] + 30 < d["tj"],
      {k: v for k, v in d.items() if k in ("mode", "why", "O", "pX", "pY")})
used = set()
gs = TW.groups(t, st, t.foes(st), used)
check("5b: one cheap fast rider delays the strong group (it joins within 90 s): 'DD1 delay A1.8', log 'TWO1: delay "
      "rider A1.8'", len(gs) == 1 and gs[0]["name"] == "DD1 delay A1.8" and used == {"A1.8"}
      and any(x.startswith("TWO1: delay rider A1.8 against his") for x in logs), (gs, logs[-2:]))
check("5c: the main side for FACE1/RF1 is the weak group; log 'all on E1.5, E1.6 first ... (defeat in detail)'",
      ids(TW.main_foes(t, t.foes(st))) == ["E1.5", "E1.6"]
      and any("all on E1.5, E1.6 first" in x and "defeat in detail" in x for x in logs), logs)
NEAR_E = {"E1.2": (TRI, 200, -60), "E1.3": (TRI, 200, -30), "E1.4": (PRI, 220, -50), "E1.7": (HAS, 220, -20)}
t, logs = tactician(own=SMALL)
d = step(t, scene(100, own=SMALL, foes=(WEAK_N, NEAR_E)))
check("5d: the strong group joins before the weak one is beaten: one front, the old rules decide (no split, no "
      "concentrate)", d["mode"] == "one" and not TW.owns(t)
      and any("one front" in x and "refused flank" in x for x in logs), (d.get("why"), logs))

print("--- 6. first target: fastest, best ratio, then his general")
t, logs = tactician()
st = scene(100)
X, Y = [st["by_id"][i] for i in ("E1.2", "E1.3")], [st["by_id"][i] for i in ("E1.5", "E1.6")]
G = [unit("E1.1", GEN, 400, -50)] + Y
o1 = {"mode": "split", "A": X, "B": Y, "r": 2.0, "tw": 100.0}
o2 = {"mode": "split", "A": G, "B": X, "r": 2.0, "tw": 105.0}
o3 = {"mode": "split", "A": Y, "B": X, "r": 2.0, "tw": 130.0}
check("6a: equal ratio, both within 10 s: the side with his general E1.1 first",
      TW.choose(t, [o1, o2])["A"] is G)
check("6b: a side beaten 30 s later is no tie: the fastest first", TW.choose(t, [o1, o3])["A"] is X)

print("--- 7. RF1 turns line 1 to the main side, not between both sides")
t, logs = tactician(face=(0.0, -300.0))   # the line faces south, both his groups off the front
N2 = {"E1.2": (HAS, -30, 240), "E1.3": (PRI, 30, 240), "E1.4": (TRI, 0, 260)}
E2 = {"E1.5": (HAS, 270, -40), "E1.6": (HAS, 290, -70)}
st = scene(100, foes=(N2, E2))
d = step(t, st)
A = d.get("A") or []
for k in range(100, 106):
    s2 = scene(k, foes=(N2, E2))
    RF.update(t, s2, t.with_role(s2, "line1"), TW.main_foes(t, t.foes(s2)))
ca = TW._wcentre(t, A) if A else (0.0, 0.0)
c1 = (0.0, 0.0)
want = T.norm(ca[0] - c1[0], ca[1] - c1[1])
off = T.angle_between(t.axes()[0], want)
check("7a: split, RF1 fed with the main side turns line 1 to %s (%.1f deg off its centre, not between both sides)"
      % (ids(A), off), d["mode"] == "split" and off < 1.0 and any(x.startswith("RF1: new front") for x in logs),
      (d.get("mode"), off, logs[-2:]))

print("--- 8. the main side beaten: TWO1 ends, every unit back to the engine")
t, logs = tactician()
step(t, scene(100))
d = step(t, scene(105, rout=("E1.2", "E1.3", "E1.4")))
check("8a: north group routing: one side left, mode None, log 'TWO1: ends (one side): A1.5, A1.6 back to the engine'",
      d["mode"] is None and not TW.owns(t) and TW.groups(t, scene(105), t.foes(scene(105)), set()) == []
      and any(x.startswith("TWO1: ends (one side)") and "A1.5, A1.6" in x for x in logs), logs[-2:])
t, logs = tactician()
step(t, scene(100))
d = step(t, scene(102, rout=("E1.2", "E1.3", "E1.4")))
check("8b: between two decisions (every 5 s) the running split stays (no flicker)", d["mode"] == "split" and TW.owns(t))

print("--- 9. the FC3 ring yields while TWO1 splits or concentrates")
calls = []
saved = (CV.less_mass, CV.encirclement, CV._ring)
CV.less_mass = lambda tac, st, m=None: (True, 0.8)
CV.encirclement = lambda tac, st, foes, his, centre: {"ring": True, "clear": True, "side": 1.0, "reserve": 0.0}
clear_s, CV.FC3_CLEAR_S = CV.FC3_CLEAR_S, 0   # FC3 fix 08.12.: clear encirclement, no hold time here
CV._ring = lambda *a, **k: calls.append(1)
try:
    t, logs = tactician()
    st = scene(100)
    step(t, st)
    CV.apply(t, st, [], t.foes(st))
    n_on = len(calls)
    t3, logs3 = tactician()
    st3 = scene(100, foes=(NORTH,))
    step(t3, st3)
    CV.apply(t3, st3, [], t3.foes(st3))
finally:
    CV.less_mass, CV.encirclement, CV._ring = saved
    CV.FC3_CLEAR_S = clear_s
check("9a: FC3 ring trigger held: no ring while TWO1 splits, the ring as before without TWO1 (%d, %d calls)"
      % (n_on, len(calls) - n_on), n_on == 0 and len(calls) == 1, calls)

print("--- 10. switch off: exactly as before")
TW.TWO1_ON = False
try:
    t, logs = tactician()
    st = scene(100)
    r = step(t, st)
    foes = t.foes(st)
    check("10a: TWO1_ON False: no decision, no group, main_foes is his whole army, DD1 and the ring do not yield",
          r is None and TW.groups(t, st, foes, set()) == [] and TW.main_foes(t, foes) is foes and not TW.owns(t)
          and not logs)
finally:
    TW.TWO1_ON = True

res = []
for b in ({"kind": "ambush", "ai": "defender"},
          {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"},
          {"kind": "field", "ai": "defender", "battle_type": "land_normal", "fort": True},
          {"kind": "field", "ai": "defender", "battle_type": "river_crossing_battle"}, None):
    t, logs = tactician()
    t.battle = b
    st = scene(100)
    res.append((step(t, st), TW.owns(t), TW.groups(t, st, t.foes(st), set())))
check("10b: plain field battles only (twai_localplan.plain_field): ambush, village, fort, river crossing, unknown "
      "battle: no decision, no group (AM1, VIL1, FORT1, RIV1 lead)", all(r == (None, False, []) for r in res), res)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
