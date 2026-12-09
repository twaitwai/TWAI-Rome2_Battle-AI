"""test_twai_sb1.py: SB1, a street blockade in the siege defence holds against a clear enemy superiority instead of
leaving to rescue another own unit (twai_blockhold.py). Real city model of greek_port_a (small). Scene after session
20261118_164847, third battle, 18:16:33 (Claude: "Save the shaken hoplites at the West gate. Fresh militia A1.5 hits E1.5
in the flank"): A1.5 (militia) holds the passage at (-39, 80), A1.3 (hoplites) blocks the West gate at (-84, 85) in
melee with E1.5. Enemy positions and E1.9/E1.11 are assumed (the logs give none). Square scene: A1.9 holds the square,
A1.7 fights E1.4 north of it (assumed). Start: python twai_dev\\tests\\test_twai_sb1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: measures the old cost forecast ratios (re-baseline in STR1b)
import math
import os
import sys

import twai_blockhold as SB
import twai_paths as P
import twai_rearguard as RG
import twai_stadt as S
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
fails, N = [], [0]
HOP, MIL, BOW, HAS, PRI = ("GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia", "GAR_Gre_Local_Archers",
                           "Rom_Hastati", "Rom_Principes_Early_Allied")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def bear(p, q):
    return math.degrees(math.atan2(q[0] - p[0], q[1] - p[1]))


def un(uid, typ, x, z, men=150, kind="inf", face=None):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3,
            "bearing": bear((x, z), face) if face else 0.0, "general": uid.endswith(".1")}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def gate_scene(e11_men=150, e9=True, e5=(-100, 88), a5=(-39, 80), extra=()):
    us = [un("A1.1", HOP, 137, 33), un("A1.5", MIL, a5[0], a5[1], face=(-90, 90)),
          un("A1.3", HOP, -84, 85, face=e5), un("A1.6", HOP, 20, 60),
          un("E1.5", PRI, e5[0], e5[1], face=(-84, 85)), un("E1.11", HAS, -95, 100, e11_men)]
    if e9:
        us.append(un("E1.9", HAS, -80, 110))
    return us + list(extra)


def defender(units, field=False):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "field" if field else "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, 50), {})
    td.siege_roles.update({"A1.5": ("choke", "passage 0"), "A1.3": ("block", "West gate"), "A1.6": ("reserve", None)})
    return td, log


def dgroups(td, units, tick, uid="A1.5", target="E1.5"):
    td.directives = {uid: ({"unit": uid, "action": "attack", "target": target}, tick + 90, tick)}
    st = mkst(units, tick)
    used = set()
    gs = td.directive_groups(st, td.foes(st), used)
    return gs, used, st


def claude(gs, uid):
    return next((g for g in gs if g["name"] == "Claude: %s" % uid), None)


def sb1(log):
    return [x for x in log if x.startswith("SB1: ")]


# ---------------------------------------------------------------- P: the rule
check("P1 ratio 1.6 is a clear superiority (holds)", SB.over(1.6, 1.0))
check("P2 ratio 1.5 holds (>=)", SB.over(1.5, 1.0))
check("P3 ratio 1.4 does not hold", not SB.over(1.4, 1.0))
check("P4 SB1_RATIO is 1.5, near = RG1's RG_REAR_M, switch on by default",
      SB.SB1_RATIO == 1.5 and SB.SB1_NEAR_M == RG.RG_REAR_M and SB.SB1_ON is True)

# ---------------------------------------------------------------- D: Claude's attack directive (18:16:33)
U = gate_scene()
td, log = defender(U)
del log[:]
gs, used, st = dgroups(td, U, 600)
check("D1 above 1.5: the passage holder A1.5 gets no Claude attack on E1.5, stays free for its role order, directive kept",
      claude(gs, "A1.5") is None and "A1.5" not in used and "A1.5" in td.directives, (gs, used))
L = sb1(log)
check("D2 one log line: holds the blockade instead of helping A1.3, with both powers",
      len(L) == 1 and "SB1: A1.5 holds the blockade at (-39, 80) instead of helping A1.3 (enemy " in L[0]
      and " vs own " in L[0], L)
gs, used, st = dgroups(td, U, 601)
check("D3 the next tick holds again without a second log line (one per episode)",
      claude(gs, "A1.5") is None and len(sb1(log)) == 1, sb1(log))
gs, used, st = dgroups(td, U, 601 + SB.SB1_CLEAR_S + 2)
check("D4 a new episode after SB1_CLEAR_S logs again", len(sb1(log)) == 2, sb1(log))

# ratio just below and just above 1.5 by the men of E1.11 (own: A1.5 + A1.3)
own_p = td.power(st["by_id"]["A1.5"]) + td.power(st["by_id"]["A1.3"])
Ub = gate_scene(e11_men=70, e9=False)
tdb, logb = defender(Ub)
stb = mkst(Ub, 600)
en_b = td.power(stb["by_id"]["E1.5"]) + td.power(stb["by_id"]["E1.11"])
del logb[:]
gs, used, st = dgroups(tdb, Ub, 600)
g = claude(gs, "A1.5")
check("D5 below 1.5 (ratio %.2f): old behaviour, A1.5 attacks E1.5 as Claude said, no SB1 log" % (en_b / own_p),
      en_b < 1.5 * own_p and g is not None and g["task"] == "attack" and g["target"] == "E1.5" and "A1.5" in used
      and not sb1(logb), (gs, sb1(logb)))
Ua = gate_scene(e11_men=86, e9=False)
tda, loga = defender(Ua)
sta = mkst(Ua, 600)
en_a = td.power(sta["by_id"]["E1.5"]) + td.power(sta["by_id"]["E1.11"])
gs, used, st = dgroups(tda, Ua, 600)
check("D6 just above 1.5 (ratio %.2f): A1.5 holds" % (en_a / own_p),
      en_a >= 1.5 * own_p and claude(gs, "A1.5") is None and len(sb1(loga)) >= 1, (gs, sb1(loga)))

# non-blockade unit, no rescue, already in contact
gs, used, st = dgroups(td, U, 700, uid="A1.6")
check("D7 a reserve unit (no blockade) with the same attack: unchanged", claude(gs, "A1.6") is not None, gs)
Ul = gate_scene(e5=(-60, 130))
tdl, logl = defender(Ul)
del logl[:]
gs, used, st = dgroups(tdl, Ul, 600)
check("D8 target in contact with no own unit (no rescue): unchanged", claude(gs, "A1.5") is not None and not sb1(logl),
      (gs, sb1(logl)))
Uc = gate_scene(e5=(-62, 84), a5=(-45, 82))
tdc, logc = defender(Uc)
del logc[:]
gs, used, st = dgroups(tdc, Uc, 600)
check("D9 A1.5 already in contact with the target (fights, does not leave): unchanged",
      claude(gs, "A1.5") is not None and not sb1(logc), (gs, sb1(logc)))

# switch off, field battle, never raises
SB.SB1_ON = False
try:
    tdo, logo = defender(U)
    del logo[:]
    gs, used, st = dgroups(tdo, U, 600)
    check("D10 switch off: Claude's attack as before, no SB1 log", claude(gs, "A1.5") is not None and not sb1(logo),
          (gs, sb1(logo)))
finally:
    SB.SB1_ON = True
tdf = T.Tactician(DB, log=[].append)
stf = mkst(U, 600)
check("D11 field battle (no siege defence): holds() is False", not SB.holds(tdf, stf, stf["by_id"]["A1.5"],
                                                                         stf["by_id"]["E1.5"], tdf.foes(stf)))
check("D12 never raises (broken tactician): False", SB.holds(object(), stf, stf["by_id"]["A1.5"], stf["by_id"]["E1.5"],
                                                           []) is False)

# full step: the role order applies, SN3b keeps nothing over the fall back
tds, logs = defender(U)
del logs[:]
tds.directives = {"A1.5": ({"unit": "A1.5", "action": "attack", "target": "E1.5"}, 690, 600)}
tds.step(mkst(U, 600), {})
fg = [g for g in (tds.last_groups or []) if "A1.5" in g["units"]]
check("D13 full siege step: A1.5 keeps its passage order (Choke A1.5), no Claude group, no SN3b keep",
      len(fg) == 1 and fg[0]["name"] == "Choke A1.5" and not any("kept over the fall back" in x for x in logs)
      and sb1(logs), (fg, sb1(logs)))
SB.SB1_ON = False
try:
    tdso, logso = defender(U)
    tdso.directives = {"A1.5": ({"unit": "A1.5", "action": "attack", "target": "E1.5"}, 690, 600)}
    tdso.step(mkst(U, 600), {})
    fg = [g for g in (tdso.last_groups or []) if "A1.5" in g["units"]]
    check("D14 full siege step, switch off: Claude's attack as before", len(fg) == 1 and fg[0]["name"] == "Claude: A1.5",
          fg)
finally:
    SB.SB1_ON = True

# ---------------------------------------------------------------- Q: the square reaction (siege_step)
SQ = (136.0, 37.0)


def sq_scene(many):
    us = [un("A1.1", HOP, 180, 0), un("A1.9", MIL, SQ[0], SQ[1], face=(136, 95)), un("A1.7", MIL, 136, 80, 60),
          un("A1.6", HOP, 60, 20), un("A1.8", HOP, 70, 10), un("E1.4", HAS, 136, 95, 60, face=(136, 80))]
    if many:
        us += [un("E1.2", PRI, 120, 110), un("E1.3", PRI, 150, 112)]
    return us


def sq_step(many):
    Us = sq_scene(many)
    import twai_citywall2 as CW   # the scene keeps A1.6 and A1.8 at the gates (precaution blocks, SG1_GATE_ON off)
    CW.SG1_GATE_ON = False
    try:
        return _sq_step(Us)
    finally:
        CW.SG1_GATE_ON = True


def _sq_step(Us):
    tq, lq = defender(Us)
    tq.siege_roles.update({"A1.9": ("square", None), "A1.7": ("reserve", None), "A1.6": ("reserve", None),
                           "A1.8": ("reserve", None)})
    for k in ("A1.5", "A1.3"):
        tq.siege_roles.pop(k, None)
    del lq[:]
    tq.step(mkst(Us, 600), {})
    return next((g for g in (tq.last_groups or []) if "A1.9" in g["units"]), None), lq


g, lq = sq_step(True)
check("Q1 square above 1.5: A1.9 holds the square instead of attacking E1.4 (which fights A1.7)",
      g is not None and g["task"] == "move" and any(x.startswith("SB1: A1.9 holds the blockade") and "helping A1.7" in x
                                                   for x in lq), (g, sb1(lq)))
g, lq = sq_step(False)
check("Q2 square below 1.5: A1.9 attacks E1.4 as before", g is not None and g["task"] == "attack"
      and g.get("target") == "E1.4" and not sb1(lq), (g, sb1(lq)))
SB.SB1_ON = False
try:
    g, lq = sq_step(True)
    check("Q3 square, switch off: A1.9 attacks E1.4 as before", g is not None and g["task"] == "attack" and not sb1(lq),
          (g, sb1(lq)))
finally:
    SB.SB1_ON = True

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
sys.exit(len(fails))
