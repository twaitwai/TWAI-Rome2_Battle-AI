"""test_twai_scv1.py - SCV1: siege attack, the cavalry never rides ahead alone (twai_siegecav.py). Real city model of
greek_port_a (as test_twai_sn.py / test_twai_gq1.py): West gate broken, own heavy foot inside pins a pike block on the
street West gate -> area 19, two riders wait outside. Player report 0.1.5: "kamikaze attacks with its cavalry during
sieges". Start: python twai_dev\\tests\\test_twai_scv1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: measures the old cost forecast ratios (re-baseline in STR1b)
import math
import os
import sys

import twai_cavapproach as CA
import twai_gatequeue as GQ
import twai_paths as P
import twai_route as RT
import twai_siege as SG
import twai_siegecav as SCV
import twai_stadt as S
import twai_streets as STR
import twai_tactics as T

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
HEAVY, PIKE, CAV, BOW, WEAK = "Rom_Triarii", "Gre_Hoplites", "Rom_Equites", "Gre_Cretan_Archers", "Rom_Plebs"
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
WG = {g["name"]: g for g in city.gates}["West gate"]
BROKEN = {WG["k"]: {"health": 0.0, "owner": 1.0}}
BLOCK = [(-35, 75), (-30, 68), (-27, 80)]            # the pike block on the street West gate -> area 19 (as test_twai_sn)


def un(uid, typ, x, z, men=150, kind="inf", b=0.0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.4, "bearing": b, "general": uid == "A1.1"}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": dict(BROKEN), "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def attacker(units, logs):
    ta = T.Tactician(DB, log=logs.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    ta.step(mkst(units, 1))
    sa = ta.siege_attack
    sa.phase, sa.phase_t = "city", 0
    sa.docked, sa.follow = {}, {}
    return ta, sa


def run(sa, units, tick):
    st = mkst(units, tick)
    return sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())


def of(gs, uid):
    return next((g for g in gs if uid in g["units"]), None)


def inside(p):
    return city.is_inside(p[0], p[1]) is True


GEN = un("A1.1", "Rom_General", -423, 338, 48, kind="cav")
PIN = [un("A1.2", HEAVY, -50, 78), un("A1.3", HEAVY, -58, 84)]      # own foot inside, in contact with the pikes
PIKES = [un("E1.%d" % (i + 1), PIKE, x, z) for i, (x, z) in enumerate(BLOCK)]
FAR = [un("E1.%d" % (i + 1), PIKE, x + 150, z - 40) for i, (x, z) in enumerate(BLOCK)]   # nobody pins them
BOWS = [un("E1.7", BOW, 411, 83, 120, kind="ranged")]                                   # archers far east (node 25), free
R20, R21 = un("A1.20", CAV, -300, 150, 80, kind="cav"), un("A1.21", CAV, -320, 170, 80, kind="cav")


def at(u, p):
    v = dict(u)
    v["x"], v["z"] = float(p[0]), float(p[1])
    return v


# ---------------------------------------------------------------- A. blockade and the open gate (module functions)
print("--- A. blockade, shun, open gate")
LA = []
ta, sa = attacker([GEN] + PIN + [R20, R21] + PIKES + BOWS, LA)
st = mkst([GEN] + PIN + [R20, R21] + PIKES + BOWS, 50)
live = STR.Spread.live(sa, PIKES + BOWS)
F = STR.fronts(city, live)
bl = SCV.blockade(ta, st, F)
fb = next(fr for fr in F.values() if any(f["id"] == "E1.7" for f in fr["foes"]))
fp = next(fr for fr in F.values() if any(f["id"] == "E1.1" for f in fr["foes"]))
check("a street held by free enemy foot (archers E1.7, no spears) is closed for riders; the pinned pike front is not",
      STR.front_edges(city, fb) <= bl and not (STR.front_edges(city, fp) & bl), (bl, STR.front_edges(city, fp)))
no = SCV.shun(ta, st, at(R20, (100, 110)), lambda f: False, ["E1.1"])
check("on the way: a free enemy in its way ends the ride (shun), a pinned one or its own target does not",
      no(BOWS[0]) and not no(PIKES[1]) and not no(PIKES[0]), "")
check("... and an enemy that touches the rider already is fought (no shun)",
      not SCV.shun(ta, st, at(R20, (405, 85)), None, ())(BOWS[0]))
st2 = mkst([GEN] + PIN + [R20, R21] + FAR, 51)
o1 = SCV.is_open(sa, st2, FAR, WG)
near = [at(PIKES[0], sa.inner_target(WG))]
o2 = SCV.is_open(sa, mkst([GEN] + PIN + [R20, R21] + PIKES[1:] + near, 52), PIKES[1:] + near, WG)
check("gate not open for riders: no enemy inside pinned (%s), or an enemy at the inner gate side (%s)" % (o1, o2),
      o1 is False and o2 is False and any("SCV1: riders wait outside West gate" in s for s in LA), LA[-3:])

LA2 = []
ta2, sa2 = attacker([GEN] + PIN + [R20] + PIKES, LA2)
bs = SCV.spot(sa2, WG, "A1.20")
fp = (bs[0], bs[1] + 25.0)                                     # a free enemy 25 m from the riders' spot outside
free_at = [at(BOWS[0], fp)]
o4 = SCV.is_open(sa2, mkst([GEN] + PIN + [R20] + PIKES, 60), PIKES, WG)
o3 = SCV.is_open(sa2, mkst([GEN] + PIN + [R20] + PIKES + free_at, 61), PIKES + free_at, WG)
check("a free enemy %.0f m from the riders' spot outside (%.0f m from the inner gate side) closes the gate (%s); "
      "without it the gate is open (%s)" % (math.dist(bs, fp), math.dist(sa2.inner_target(WG), fp), o3, o4),
      o4 is True and o3 is False and not inside(fp) and math.dist(sa2.inner_target(WG), fp) > SCV.SCV1_CLEAR_M, LA2[-2:])

# ---------------------------------------------------------------- B. wait outside, admit one, ride alone
print("--- B. riders wait outside until a front is pinned; an admitted rider rides alone on its free way")
LB = []
SCV.LO.LOOSE_ON = False      # SCV1 fix 22.12.: free archers open the gate too now; this scene is about the pin rule alone
tb, sb = attacker([GEN] + PIN + [R20, R21] + FAR + BOWS, LB)
gs = run(sb, [GEN] + PIN + [R20, R21] + FAR + BOWS, 100)
q = sb._gq1
check("nobody pinned: no rider admitted, both keep their outside flank slots (%s)" % [
      (of(gs, x) or {}).get("to") for x in ("A1.20", "A1.21")],
      q.gates.get("West gate", {}).get("head") not in ("A1.20", "A1.21")
      and all(of(gs, x) and not inside(of(gs, x)["to"]) and "flank" in tb.notes.get(x, "") for x in ("A1.20", "A1.21")),
      [of(gs, x) for x in ("A1.20", "A1.21")])
tb.directives = {"A1.20": ({"unit": "A1.20", "action": "attack", "target": "E1.7"}, 400, 100)}
w5 = sb.crew_busy("A1.20")
tb.directives = {}
SCV.LO.LOOSE_ON = True
check("Claude's directive into the city for a rider waiting outside is refused while the gate is closed for riders (%s)" % w5,
      w5 and "waits outside" in w5 and "SCV1" in w5, w5)
LC = []
tc, sc = attacker([GEN] + PIN + [R20, R21] + PIKES + BOWS, LC)
HEAD = [un("A1.9", HEAVY, -110, 110)]
sc._gq1 = GQ.Queue()
sc._gq1.gates["West gate"] = {"head": "A1.9", "since": 95, "p0": (-110.0, 110.0), "t0": 95, "jam": 99}
gs = run(sc, [GEN] + PIN + HEAD + [R20, R21] + PIKES + BOWS, 100)
check("front pinned but the gate jammed: GQ1b keeps every rider out, they wait at their spots outside (%s)" % [
      of(gs, x)["name"] for x in ("A1.20", "A1.21")],
      all(of(gs, x) and not inside(of(gs, x)["to"]) and math.dist(of(gs, x)["to"], SCV.spot(sc, WG, x)) < 1.0
          for x in ("A1.20", "A1.21")) and sc._gq1.gates["West gate"].get("head") == "A1.9", [of(gs, x) for x in ("A1.20", "A1.21")])
s20, s21 = SCV.spot(sc, WG, "A1.20"), SCV.spot(sc, WG, "A1.21")
HP = GQ.hold_point(WG, WG["outside"])   # GQ1's hold point of the waiting foot (fix 06.12.: the riders wait beside it)
check("the spots lie %.0f m beside the foot's hold point (%.0f m outside the gate), side by side %.0f m apart, farther out, outside the walls (%s, %s)" % (
      math.dist(s20, HP), math.dist(HP, WG["pos"]), math.dist(s20, s21), [round(v) for v in s20], [round(v) for v in s21]),
      abs(math.dist(s20, HP) - SCV.SCV1_BESIDE_M) < 1.0 and abs(math.dist(HP, WG["pos"]) - SCV.SCV1_SPOT_M) < 1.0
      and abs(math.dist(s20, s21) - SCV.STS.gate_step(sc, [], SCV.SCV1_SPOT_SIDE_M)) < 1.0 and math.dist(s21, HP) > math.dist(s20, HP) + 15
      and not inside(s20) and not inside(s21), (s20, s21, HP))
LD = []
td, sd = attacker([GEN] + PIN + [R20, R21] + PIKES + BOWS, LD)
r20, r21 = at(R20, SCV.spot(sd, WG, "A1.20")), at(R21, SCV.spot(sd, WG, "A1.21"))
units = [GEN] + PIN + [r20, r21] + PIKES + BOWS
gs = run(sd, units, 100)
qd = sd._gq1
check("gate open, the pikes pinned only 0 s (no free way to a pinned enemy yet): the admitted rider gives the gate back "
      "and waits at its spot outside (%s)" % (of(gs, "A1.20") or {}).get("to"),
      any("(cavalry) admitted to West gate" in x for x in LD) and qd.gates.get("West gate", {}).get("head") is None
      and any("SCV1: A1.20 gives West gate back" in x for x in LD) and "A1.20" not in sd.spread.plan
      and math.dist(of(gs, "A1.20")["to"], SCV.spot(sd, WG, "A1.20")) < 1.0, [x for x in LD if "SCV1" in x or "GQ1" in x][-4:])
for t0 in range(101, 100 + SCV.SCV1_RETRY_S + 1):      # the pikes become a cavalry target after CA_PIN_S s
    gs = run(sd, units, t0)
pl = {x: sd.spread.plan.get(x) for x in ("A1.20", "A1.21")}
rider = next((x for x, v in pl.items() if v), None)
o = of(gs, rider) if rider else None
other = "A1.21" if rider == "A1.20" else "A1.20"
check("after %d s: one admitted rider rides alone, at once, from its spot through the gate on its free way at the pinned "
      "pikes (%s at %s), log 'rides by the streets at'" % (SCV.SCV1_RETRY_S, rider, (pl.get(rider) or {}).get("eids")),
      rider and set(pl[rider]["eids"]) <= {"E1.1", "E1.2", "E1.3"} and o and o["task"] == "move"
      and any("cavalry %s rides by the streets at" % rider in x for x in LD)
      and any(math.dist(k, WG["pos"]) < 40.0 or math.dist(k, WG["outside"]) < 40.0 for k in pl[rider]["knots"][:3]),
      ([x for x in LD if "SCV1" in x or "rides by" in x][-5:], o))
check("... the other rider does not ride with it: it waits at its spot outside (%s)" % (of(gs, other) or {}).get("to"),
      other not in sd.spread.plan and of(gs, other) and math.dist(of(gs, other)["to"], SCV.spot(sd, WG, other)) < 1.0
      and not any("ride together" in x for x in LD), of(gs, other))
check("no class 1 ride to the free archers E1.7 elsewhere in town",
      all("E1.7" not in (v or {}).get("eids", []) for v in pl.values()), pl)
LK = []
tk, sk = attacker([GEN] + PIN + PIKES, LK)
run(sk, [GEN] + PIN + PIKES, 100)                       # the foot holds the gate area once (no rider yet)
DEEP_F = [un("A1.2", HEAVY, 40, 30), un("A1.3", HEAVY, 50, 25)]
DEEP_E = [un("E1.%d" % (i + 1), PIKE, x, z) for i, (x, z) in enumerate([(60, 12), (65, 5), (68, 17)])]
gs = run(sk, [GEN] + DEEP_F + [R20] + DEEP_E, 101)
check("the foot marched on: it pins a front %.0f m inside, no own foot near the gate; the gate stays open, the rider "
      "outside is admitted" % math.dist(sk.inner_target(WG), (60, 12)),
      any("A1.20 (cavalry) admitted to West gate" in x for x in LK) and math.dist(sk.inner_target(WG), (60, 12)) > 150.0
      and not any("riders wait outside" in x for x in LK), [x for x in LK if "SCV1" in x or "GQ1" in x][-4:])

# ---------------------------------------------------------------- C. the force check refuses a lone ride
print("--- C. force check")
LE = []
WEAKPIN = [un("A1.2", WEAK, -50, 78, 60)]          # one weak foot unit pins three pike units
te, se = attacker([GEN] + WEAKPIN + [R20] + PIKES, LE)
r20e = at(R20, SCV.spot(se, WG, "A1.20"))
units_e = [GEN] + WEAKPIN + [r20e] + PIKES
for t0 in range(100, 100 + SCV.SCV1_RETRY_S + 1):
    gs = run(se, units_e, t0)
check("a lone rider (one weak pinner) against three pike units: the force check refuses, no ride, it gives the gate "
      "back and waits at its spot outside (%s)" % (of(gs, "A1.20") or {}).get("name"),
      "A1.20" not in se.spread.plan and of(gs, "A1.20")["task"] == "move"
      and math.dist(of(gs, "A1.20")["to"], SCV.spot(se, WG, "A1.20")) < 1.0
      and any("SCV1: A1.20 does not ride at" in x for x in LE), [x for x in LE if "SCV1" in x][-4:])

# ---------------------------------------------------------------- D. the strike at the end of the way
print("--- D. strike only near and in force")
LW = []
tw, sw = attacker([GEN] + PIN + [R20] + PIKES, LW)
sp = sw.spread = STR.Spread()


def walk(units, tick, knots, eid="E1.1"):
    st = mkst(units, tick)
    u = st["by_id"]["A1.20"]
    if "A1.20" not in sp.walker.rec:
        sp.walker.start("A1.20", eid, knots, tick)
        sp.plan["A1.20"] = {"key": ("cav", "A1.20"), "end": None, "eids": [eid], "t": tick, "cav": True,
                            "limit": 200, "knots": knots}
    out = []
    res = sp.go(sw, st, u, sp.plan["A1.20"], STR.Spread.live(sw, [v for v in st["units"] if v["side"] == "E"]),
                lambda g, why: out.append(g))
    return res, out


far_e = [un("E1.1", BOW, 60, 0, 120, kind="ranged")]              # the target walked away: 150 m from the last knot
k_end = (-60.0, 120.0)
res, out = walk([GEN] + PIN + [at(R20, k_end)] + far_e, 200, [(-90.0, 105.0), k_end])
check("end of its way, the target %.0f m away (more than %.0f m): no straight strike, it holds at its last knot (%s)" % (
      math.dist(k_end, (60, 0)), SCV.SCV1_STRIKE_M, res), res == "hold" and not any(g["task"] == "attack" for g in out)
      and any("SCV1: A1.20 holds at its last knot" in s for s in LW), (res, out, LW[-3:]))
res2, out2 = walk([GEN] + PIN + [at(R20, k_end)] + far_e, 200 + SCV.SCV1_HOLD_S, [])
check("... after %d s of holding the ride ends (re-plan or wait), still no strike (%s)" % (SCV.SCV1_HOLD_S, res2),
      res2 == "gone" and "A1.20" not in sp.walker.rec and not any(g["task"] == "attack" for g in out2), (res2, out2))
sp.plan.pop("A1.20", None)
k2 = (-62.0, 92.0)
res3, out3 = walk([GEN] + PIN + [at(R20, k2)] + PIKES, 300, [(-90.0, 105.0), k2])
check("end of its way, the pinned pike block within %.0f m, pinners count: the strike goes on (%s, %s)" % (
      SCV.SCV1_STRIKE_M, res3, [g["task"] for g in out3]), res3 in ("strike", "walk") and out3
      and sp.walker.rec.get("A1.20", {}).get("scv_ok") == "E1.1", (res3, out3, LW[-3:]))

# ---------------------------------------------------------------- E. fallbacks wait instead of the run to the square
print("--- E. fallbacks")
units = [GEN] + PIN + [r20, r21] + PIKES + BOWS
rid = next(x for x in ("A1.20", "A1.21") if x in sd.spread.plan)
sd.spread.plan[rid]["limit"] = 0
sd.spread.walker.rec.get(rid, {})["strike"] = False
LD[:] = []
gs = run(sd, units, 120)
o = of(gs, rid)
check("'did not get round' (time limit), the rider still outside: it waits at its spot outside, no run to the square "
      "(%s)" % (o and [round(v) for v in o["to"]]), o and o["task"] == "move" and math.dist(o["to"], SCV.spot(sd, WG, rid)) < 1.0
      and "SCV1" in sd.tac.notes.get(rid, "") and any("%s did not get round" % rid in x for x in LD), (o, LD[-4:]))
keep_cs = STR.Spread._cav_step
STR.Spread._cav_step = lambda *a: 1 / 0
LD[:] = []
r_in = at(R20, (-80.0, 100.0))                       # A1.20 inside the city, A1.21 outside
gs = run(sd, [GEN] + PIN + [r_in, r21] + PIKES + BOWS, 130)
STR.Spread._cav_step = keep_cs
check("street net error path: the rider inside halts where it stands, the one outside waits at its spot, no plaza run "
      "(%s, %s)" % ((of(gs, "A1.20") or {}).get("task"), (of(gs, "A1.21") or {}).get("to")),
      any("street net: error" in x for x in LD) and inside((-80.0, 100.0)) and of(gs, "A1.20")["task"] == "halt"
      and math.dist(of(gs, "A1.21")["to"], SCV.spot(sd, WG, "A1.21")) < 1.0
      and all("SCV1" in sd.tac.notes.get(x, "") and "to the square" not in sd.tac.notes.get(x, "") for x in ("A1.20", "A1.21")),
      [of(gs, x) for x in ("A1.20", "A1.21")])

# ---------------------------------------------------------------- F. outside: flank guard and sally
print("--- F. outside: flank guard and sally pairs")
STRONG = [un("E1.9", HEAVY, -360, 90, 200), un("E1.10", HEAVY, -370, 100, 200), un("E1.11", HEAVY, -350, 80, 200)]
LF = []
tf, sf = attacker([GEN] + PIN + [R20] + FAR, LF)
sf.phase = "assault"
stf = mkst([GEN] + PIN + [R20] + FAR + STRONG, 100)
m_on = SCV.guard_m(sf, stf, stf["by_id"]["A1.20"], (-330.0, 120.0), STRONG + FAR)
SCV.SCV1_ON = False
m_off = SCV.guard_m(sf, stf, stf["by_id"]["A1.20"], (-330.0, 120.0), STRONG + FAR)
SCV.SCV1_ON = True
check("flank guard: three heavy units outside near the slot, the force check refuses: engage %.0f m (switch off %.0f m)" % (
      m_on, m_off), m_on == SCV.SCV1_GUARD_M and m_off == 120.0, LF[-3:])
FOOTX = [un("A1.4", HEAVY, -280, 140)]
nearu = [stf["by_id"]["A1.20"]] + FOOTX
e9 = STRONG[0]
s_on = SCV.sally(sf, stf, nearu, e9, STRONG, [R20])
SCV.SCV1_ON = False
s_off = SCV.sally(sf, stf, nearu, e9, STRONG, [R20])
SCV.SCV1_ON = True
check("sally pair: the rider is left out when the force check refuses (%s), switch off keeps it (%s)" % (
      [u["id"] for u in s_on], [u["id"] for u in s_off]),
      [u["id"] for u in s_on] == ["A1.4"] and {u["id"] for u in s_off} == {"A1.20", "A1.4"}, LF[-3:])

# ---------------------------------------------------------------- G. switch off and the full step
print("--- G. switch off: today's orders; full Tactician step on and off")
SCV.SCV1_ON = False
LG = []
tg, sg = attacker([GEN] + PIN + [R20, R21] + FAR + BOWS, LG)
gs = run(sg, [GEN] + PIN + [R20, R21] + FAR + BOWS, 100)
hg = sg._gq1.gates.get("West gate", {}).get("head")
og = of(gs, hg) if hg else None
pg = sg.spread.plan.get(hg) or {}
check("switch off: nobody pinned, still one rider admitted and riding alone at the free archers (today: %s at %s)" % (
      hg, pg.get("eids")), hg in ("A1.20", "A1.21") and pg.get("eids") == ["E1.7"] and "SCV1" not in tg.notes.get(hg, ""),
      (hg, og, pg))
SCV.SCV1_ON = True
res = {}
for on in (True, False):
    SCV.SCV1_ON = on
    LS = []
    t = T.Tactician(DB, log=LS.append)
    t.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    t.city, t.city_ok, t.place_fn = city, True, city.place_of
    err = None
    try:
        t.step(mkst([GEN] + PIN + [R20, R21] + PIKES + BOWS, 1))
        t.siege_attack.phase, t.siege_attack.phase_t = "city", 0
        for k in range(2, 6):
            t.step(mkst([GEN] + PIN + [R20, R21] + PIKES + BOWS, k))
    except Exception as ex:  # noqa
        err = repr(ex)
    g = {x: grp for grp in (t.last_groups or []) for x in grp["units"]}
    res[on] = (err, g, [s for s in LS if "error" in s.lower()], t.notes.get("A1.20", ""), SCV.spot(t.siege_attack, WG, "A1.20"))
SCV.SCV1_ON = True
g_on, g_off = res[True][1].get("A1.20") or {}, res[False][1].get("A1.20") or {}
check("full Tactician step, on and off: no exception or error line, every unit ordered; the later modules keep A1.20's "
      "SCV1 order at its spot outside (5 m grid) (on: %s, off: %s)" % (res[True][3], res[False][3]),
      all(r[0] is None and not r[2] and all(x in r[1] for x in ("A1.2", "A1.20", "A1.21")) for r in res.values())
      and "SCV1" in res[True][3] and g_on.get("to") and math.dist(g_on["to"], res[True][4]) < 5.0
      and not g_on.get("engage_within_m") and "SCV1" not in res[False][3] and "E1.7" in res[False][3],
      {k: (v[0], v[2][:2], v[3]) for k, v in res.items()})

if fails:
    print("RESULT scv1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT scv1: OK (0 errors)")
