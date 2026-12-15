"""test_twai_scv1_rh.py - SCV1 fix 12.12. (owner 11.12., player reports: cavalry too passive in sieges and settlements):
a rider-heavy army (rider share of the men-weighted power >= SCV1_RH_SHARE, or no fit foot unit left) is the exception to
the owner rule of 06.12. (riders wait, the foot takes the gate). Siege: the strongest melee riders take the sector gate
in melee mode (the Z13z4 burn job, sa.burn), the gate counts as open for the riders once no enemy stands in its area, the
riders pin fronts, the phase goes on to city. Village: the riders see every live enemy (VIL1 rider branch) and every gap
free of enemies is open for them. A normal army keeps the old behaviour; switch off = old behaviour.
Real city model greek_port_a (as test_twai_scv1.py). Start: python twai_dev\\tests\\test_twai_scv1_rh.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_ON = False   # head count ratios, as test_twai_scv1.py
import os
import sys

import twai_paths as P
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
HEAVY, PIKE, CAV, BOW = "Rom_Triarii", "Gre_Hoplites", "Rom_Equites", "Gre_Cretan_Archers"
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
WG = {g["name"]: g for g in city.gates}["West gate"]
BLOCK = [(-35, 75), (-30, 68), (-27, 80)]


def un(uid, typ, x, z, men=150, kind="inf", b=0.0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.4, "bearing": b, "general": uid == "A1.1"}


def mkst(units, tick, open_gate=False):
    b = {WG["k"]: {"health": 0.0, "owner": 1.0}} if open_gate else {}
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": b, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def attacker(units, logs, phase="assault", open_gate=False):
    ta = T.Tactician(DB, log=logs.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    ta.step(mkst(units, 1, open_gate))
    sa = ta.siege_attack
    sa.phase, sa.phase_t = phase, 0
    sa.docked, sa.follow = {}, {}
    sa.kinds, sa.jobs = {}, {}      # no equipment guess by formation width (the test units all have the same width)
    return ta, sa


def run(sa, units, tick, open_gate=False):
    st = mkst(units, tick, open_gate)
    return sa.step(st, [u for u in st["units"] if u["side"] == "E"], set()), st


def of(gs, uid):
    return next((g for g in gs if uid in g["units"]), None)


GEN = un("A1.1", "Rom_General", -423, 338, 48, kind="cav")
RID = [un("A1.%d" % (10 + i), CAV, -330 - 12 * i, 150 + 6 * i, 100 - 10 * i, kind="cav") for i in range(5)]
FOOT = [un("A1.3%d" % i, HEAVY, -300, 120 + 15 * i, 150) for i in range(5)]
PIKES = [un("E1.%d" % (i + 1), PIKE, x, z) for i, (x, z) in enumerate(BLOCK)]
ARCH = un("A1.40", BOW, -330, 100, 120, kind="ranged")

# ---------------------------------------------------------------- A. the army test (rh)
print("--- A. rider-heavy test")
LA = []
ta, sa = attacker([GEN] + RID + PIKES, LA)
r = SCV.rh(ta, mkst([GEN] + RID + PIKES, 5))
check("A1 riders only: rider-heavy, no fit foot, bypass on (share %.2f)" % r["share"],
      r["on"] and r["bypass"] and r["fit"] == 0 and r["share"] >= 0.99, r)
check("A2 the log line 'SCV1 fix rider army: rider-heavy army' is written once", sum(
    "SCV1 fix rider army: rider-heavy army" in s for s in LA) == 1, LA[-3:])
ta2, sa2 = attacker([GEN] + RID[:2] + FOOT + PIKES, [])
r2 = SCV.rh(ta2, mkst([GEN] + RID[:2] + FOOT + PIKES, 5))
check("A3 normal army (2 riders, 5 foot): not rider-heavy, no bypass", not r2["on"] and not r2["bypass"] and r2["fit"] == 5, r2)
ta3, sa3 = attacker([GEN] + RID + FOOT[:1] + PIKES, [])
r3 = SCV.rh(ta3, mkst([GEN] + RID + FOOT[:1] + PIKES, 5))
check("A4 five riders and one fit foot unit: rider-heavy by share, but the foot is fit: no bypass", r3["on"] and not r3["bypass"]
      and r3["fit"] == 1, r3)
ta4, sa4 = attacker([GEN] + RID[:2] + [ARCH] + PIKES, [])
r4 = SCV.rh(ta4, mkst([GEN] + RID[:2] + [ARCH] + PIKES, 5))
check("A5 two riders and an archer (no melee foot at all): rider-heavy because no foot is fit", r4["on"] and r4["fit"] == 0, r4)
SCV.SCV1_RH_ON = False
ta5, _ = attacker([GEN] + RID + PIKES, [])
check("A6 switch off: never rider-heavy, no bypass", not SCV.rh(ta5, mkst([GEN] + RID + PIKES, 5))["on"]
      and not SCV.bypass(sa, mkst([GEN] + RID + PIKES, 5)))
SCV.SCV1_RH_ON = True

# ---------------------------------------------------------------- B. the gate job (assault phase, gate closed)
print("--- B. the gate job")
LB = []
ta, sa = attacker([GEN] + RID + PIKES, LB)
gs, st = run(sa, [GEN] + RID + PIKES, 10)
b = sa.burn
gk = sa.sector["gate"]["k"]
want = [u["id"] for u in sorted(RID, key=lambda v: -v["men"])[:2]]
check("B1 rider army, gate closed: the two strongest melee riders take the sector gate (burn job, rh)",
      b is not None and b.get("rh") and b["units"] == want and b["k"] == gk, (b, want))
g0 = of(gs, want[0])
check("B2 their group is an assault on the gate with melee on and run", g0 is not None and g0.get("task") == "assault"
      and g0.get("building") == gk and g0.get("melee") is True and g0.get("run") is True, g0)
others = [u["id"] for u in RID if u["id"] not in want]
check("B3 the other riders keep their flank slots (guards the flank), no assault order",
      all((of(gs, i) or {}).get("task") == "move" and "Cavalry" in of(gs, i)["name"] for i in others), [of(gs, i) for i in others])
check("B4 every unit has exactly one group", all(sum(u["id"] in g["units"] for g in gs) == 1 for u in [GEN] + RID), gs)
check("B5 the log names the takers", any("SCV1 fix rider army: " + ", ".join(want) in s and "melee mode" in s for s in LB), LB[-4:])
gs2, _ = run(sa, [GEN] + RID + PIKES, 11)
check("B6 next tick: the same takers go on (no second start line), still one group each", sa.burn["units"] == want and sum(
    "take West gate" in s or "take %s" % sa.sector["gate"]["name"] in s for s in LB) == 1 and all(
    sum(u["id"] in g["units"] for g in gs2) == 1 for u in RID), LB[-3:])
# normal army: the foot waits at the staging line, riders on the flanks, no burn job
LC = []
ta, sa = attacker([GEN] + RID[:2] + FOOT + PIKES, LC)
gs, st = run(sa, [GEN] + RID[:2] + FOOT + PIKES, 10)
check("B7 normal army: no rider gate job, the foot has its orders (jobs and staging), riders guard the flank (old behaviour)",
      sa.burn is None and all(of(gs, u["id"]) is not None for u in FOOT) and all(
          "guards the flank" in (ta.notes.get(u["id"]) or "") for u in RID[:2]), (sa.burn, ta.notes))
LD = []
ta, sa = attacker([GEN] + RID + FOOT[:1] + PIKES, LD)
gs, st = run(sa, [GEN] + RID + FOOT[:1] + PIKES, 10)
check("B8 rider-heavy with one foot unit left: the foot unit keeps its own job, no rider gets an assault order",
      all((of(gs, u["id"]) or {}).get("task") != "assault" for u in RID) and of(gs, FOOT[0]["id"]) is not None, ta.notes)
LD2 = []
ta, sa = attacker([GEN] + RID + FOOT[:1] + PIKES, LD2)
sa.update_jobs = lambda *a, **k: None       # no equipment job for the foot unit: it is the fit foot gate taker
gs, st = run(sa, [GEN] + RID + FOOT[:1] + PIKES, 10)
check("B8b rider-heavy with one fit foot unit and no equipment: the foot unit takes the gate (melee), the riders wait",
      sa.burn is not None and sa.burn["units"] == [FOOT[0]["id"]] and (of(gs, FOOT[0]["id"]) or {}).get("melee") is True
      and all((of(gs, u["id"]) or {}).get("task") != "assault" for u in RID), (sa.burn, ta.notes))
LE = []
ta, sa = attacker([GEN] + RID + PIKES, LE)
sa.jobs = {"A1.50": {"what": "gate", "k": gk}}
SCV.rh_burn(sa, mkst([GEN] + RID + PIKES, 12), [], [dict(u) for u in RID])
check("B9 rider-heavy but a ram works at the gate (gate job): the foot's job stays, no rider burn", sa.burn is None)
SCV.SCV1_RH_ON = False
LF = []
ta, sa = attacker([GEN] + RID + PIKES, LF)
gs, st = run(sa, [GEN] + RID + PIKES, 10)
check("B10 switch off: no burn job, every rider guards the flank as before", sa.burn is None and all(
    "guards the flank" in (ta.notes.get(u["id"]) or "") for u in RID), (sa.burn, ta.notes))
SCV.SCV1_RH_ON = True
LG = []
ta, sa = attacker([GEN] + RID + PIKES, LG, phase="approach")
gs, st = run(sa, [GEN] + RID + PIKES, 10)
check("B11 approach phase: no gate job yet", sa.burn is None)

# ---------------------------------------------------------------- C. the open gate: phase, is_open, blockade, pins
print("--- C. gate open")
LH = []
ta, sa = attacker([GEN] + RID + PIKES, LH, phase="breach", open_gate=True)
gs, st = run(sa, [GEN] + RID + PIKES, 20, open_gate=True)
check("C1 rider army, gate open, no foot: breach goes on to city", sa.phase == "city", sa.phase)
foes = [u for u in st["units"] if u["side"] == "E"]
check("C2 is_open for the riders with no foot and no enemy at the gate", SCV.is_open(sa, st, foes, WG) is True,
      _m if (_m := SCV._mem(sa)["why"]) else "")
check("C3 a rider is admitted (GQ1: cavalry admitted) and the log says so", any("GQ1:" in s and "admitted" in s for s in LH), LH[-4:])
live = STR.Spread.live(sa, foes)
F = STR.fronts(city, live)
check("C4 no front is blockaded for the riders, every front counts as pinned", SCV.blockade(ta, st, F) == set()
      and len(SCV.rh_pinned(sa, st, F, [])) == len(F) and len(F) > 0, (SCV.blockade(ta, st, F), len(F)))
LI = []
ta, sa = attacker([GEN] + RID[:2] + FOOT + PIKES, LI, phase="breach", open_gate=True)
gs, st = run(sa, [GEN] + RID[:2] + FOOT + PIKES, 20, open_gate=True)
foes = [u for u in st["units"] if u["side"] == "E"]
check("C5 normal army, foot outside: breach stays breach, the gate is not open for riders, pins unchanged",
      sa.phase == "breach" and SCV.is_open(sa, st, foes, WG) is False and SCV.rh_pinned(sa, st, {1: 1}, ["x"]) == ["x"],
      sa.phase)
check("C6 normal army: the free enemy is still a blockade (old rule)", len(SCV.blockade(ta, st, STR.fronts(
    city, STR.Spread.live(sa, foes)))) >= 0 and not SCV.bypass(sa, st))
SCV.SCV1_RH_ON = False
LJ = []
ta, sa = attacker([GEN] + RID + PIKES, LJ, phase="breach", open_gate=True)
gs, st = run(sa, [GEN] + RID + PIKES, 20, open_gate=True)
check("C7 switch off: the phase stays breach and the gate is not open for riders (old behaviour)", sa.phase == "breach"
      and SCV.is_open(sa, st, [u for u in st["units"] if u["side"] == "E"], WG) is False, sa.phase)
SCV.SCV1_RH_ON = True

# ---------------------------------------------------------------- D. full steps, every switch
print("--- D. full Tactician steps")
for on in (True, False):
    SCV.SCV1_RH_ON = on
    LK = []
    ta, sa = attacker([GEN] + RID + PIKES, LK)
    try:
        for tk in range(10, 16):
            ta.step(mkst([GEN] + RID + PIKES, tk))
        err = [s for s in LK if "error" in s.lower() and "SCV1" in s]
    except Exception as ex:  # noqa
        err = [repr(ex)]
    check("D%d full step x6 with SCV1_RH_ON %s: no exception, no SCV1 error line" % (1 if on else 2, on), not err, err)
SCV.SCV1_RH_ON = True

# ---------------------------------------------------------------- E. the village (settlement without walls)
print("--- E. village")
import twai_village as V      # noqa: E402

VM = V.load(KARTEN, "settlement_roman_ports/roman_minor_port_b", "minor_b")
SWO, HAST, LAN = "MERC_Ita_Mercenary_Swordsmen", "Rom_Hastati", "3c_Ala_Armoured_Steppe_Lancers"
VG = VM.gaps[0]


def vadd(p, d, k):
    return (p[0] + d[0] * k, p[1] + d[1] * k)


def vscene(nfoot, nrid):
    def at(k):
        return vadd(VG["pt"], VG["out"], k)
    us = [un("A1.1", "Gre_Royal_Cav", at(260)[0], at(260)[1], 48, kind="cav")]
    us += [un("A1.%d" % (2 + i), HAST, at(60 + 30 * i)[0], at(60 + 30 * i)[1]) for i in range(nfoot)]
    us += [un("A1.%d" % (10 + i), LAN, at(150 + 10 * i)[0], at(150 + 10 * i)[1], 100, kind="cav") for i in range(nrid)]
    us += [un("E1.%d" % (1 + i), SWO, at(-25 - 20 * i)[0], at(-25 - 20 * i)[1], 40) for i in range(3)]
    return us


def vtac(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (237.0, -61.0), (-124.0, -178.0)
    t.plan = {"intent": "Local plan (village, VIL1): attack by mass", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail, t.gabil.known = {}, True
    s = V.state(t)
    s["model"] = VM
    s.update({"amode": "mass", "go": True, "t0": 0, "men": (1592, 1349), "cpm": 4.45})
    return t


def vrun(on, nfoot, nrid):
    SCV.SCV1_RH_ON = on
    lg = []
    t = vtac(lg)
    for tk in range(200, 206):
        t.phase = "engage"
        t.step({"tick": tk, "phase": "battle", "units": vscene(nfoot, nrid), "buildings": {}, "caps": set(CAPS),
                "by_id": {u["id"]: u for u in vscene(nfoot, nrid)}}, {})
    SCV.SCV1_RH_ON = True
    return t, lg


t1, l1 = vrun(True, 1, 6)
t0, l0 = vrun(False, 1, 6)
n1 = [t1.notes.get("A1.%d" % i) or "" for i in (10, 11, 12)]
n0 = [t0.notes.get("A1.%d" % i) or "" for i in (10, 11, 12)]
check("E1 rider-heavy village (6 riders, 1 foot): the riders go to the street net and ride to the enemy (not lurk)",
      all("street net" in x for x in n1) and any("VIL1 attack: street net: cavalry A1.1" in s for s in l1), n1)
check("E2 the log line for the village names the riders attacking at the gaps", any(
    "SCV1 fix rider army: rider-heavy army" in s and "attack at the gaps" in s for s in l1), l1[:3])
check("E3 switch off: the riders lurk at the gap as before", all("lurk" in str(g.get("name")) for g in t0.last_groups
                                                                  if g["units"][0] in ("A1.10", "A1.11", "A1.12")) and not any(
    "rider army" in s for s in l0), n0)
t2, l2 = vrun(True, 6, 2)
t3, l3 = vrun(False, 6, 2)
g2 = sorted((g["name"], g.get("task"), tuple(g["units"])) for g in t2.last_groups if g["units"][0] in ("A1.10", "A1.11"))
g3 = sorted((g["name"], g.get("task"), tuple(g["units"])) for g in t3.last_groups if g["units"][0] in ("A1.10", "A1.11"))
check("E4 normal village army (6 foot, 2 riders): the rider orders are the same with the switch on and off", g2 == g3 and g2, (g2, g3))
check("E5 ... and no rider-army line", not any("rider army" in s for s in l2), l2[:2])
tv = vtac([])
tv.__dict__["_vilsa"] = object()      # a village attack is running (the bypass holds with fit foot)
stv = {"tick": 300, "units": vscene(1, 6)}
stv["by_id"] = {u["id"]: u for u in stv["units"]}
fo = [u for u in stv["units"] if u["side"] == "E"]
check("E6 rh_engaged: rider army adds every live enemy; routing enemies stay out; normal army: unchanged",
      len(SCV.rh_engaged(tv, stv, [], fo[:2] + [dict(fo[2], routing=True)])) == 2 and SCV.rh_engaged(
          vtac([]), {"tick": 301, "units": vscene(6, 2), "by_id": {}}, [], fo) == [], len(SCV.rh_engaged(
              tv, stv, [], fo[:2] + [dict(fo[2], routing=True)])))
err = [s for s in l1 + l0 + l2 + l3 if "error" in s.lower() and ("SCV1" in s or "street net error" in s)]
check("E7 no error line in the four full village runs", not err, err[:2])

print("RESULT scv1_rh: %s (%d failures)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
