"""test_twai_rgl1.py - RGL1: RG1 lends a quiet blockade holder when no free spear is there (twai_rearlend.py). Real city
model of greek_port_a (small), the map of session 20261207_011840 battle 1 (Brundisium). Scene 01:29:04 (trace): A1.4
West gate block (-86, 90) in melee, A1.6 passage (-39, 80), A1.5 hoplites on the quiet passage at the square (85, 46),
the reserve on the wall or routing; E1.12 came down from the south wall and stood behind the West blockade, 124 m from
A1.6 and 38 m from A1.5 (assumed: not in contact, else RG1 would not log it). RG1 logged "no free spear or pike unit to block the way of E1.12". Enemy positions and unit
types are assumed (the logs give none). Start: python twai_dev\\tests\\test_twai_rgl1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import twai_paths as P
import twai_rearguard as RG
import twai_rearlend as RGL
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
HOP, MIL, BOW, HAS, CAV = ("GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia", "GAR_Gre_Local_Archers",
                           "Rom_Hastati", "AOR_9_Campanian_Cav")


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


ROLES = {"A1.1": ("general", None), "A1.4": ("block", "West gate"), "A1.6": ("choke", "passage 0"),
         "A1.5": ("choke", "passage 36"), "A1.2": ("cav", None)}
for k in ("A1.12", "A1.13", "A1.14"):
    ROLES[k] = ("inner_missile", None)
OLD = [{"name": "block", "units": ["A1.4"], "task": "attack", "target": "E1.14"},
       {"name": "choke", "units": ["A1.6"], "task": "move", "to": [-41, 78]},
       {"name": "choke2", "units": ["A1.5"], "task": "move", "to": [86, 45]},
       {"name": "general", "units": ["A1.1"], "task": "move", "to": [140, 34]}]


def scene(e12=(50, 30), a15=(85, 46), extra=(), drop=()):
    us = [un("A1.1", HOP, 140, 34, face=(86, 45)), un("A1.4", MIL, -86, 90, face=(-110, 95)),
          un("A1.6", MIL, -39, 80, face=(-86, 90)), un("A1.5", HOP, a15[0], a15[1], face=(43, 11)),
          un("A1.2", CAV, 150, 60, 47, kind="cav", face=(86, 45)),
          un("E1.14", HAS, -100, 95, face=(-86, 90)), un("E1.12", HAS, e12[0], e12[1], face=(-39, 80))]
    for k, p in zip(("A1.12", "A1.13", "A1.14"), ((137, 30), (133, 38), (141, 40))):
        u = un(k, BOW, p[0], p[1], 130)
        u["ammo"] = 500
        us.append(u)
    return [u for u in us if u["id"] not in drop] + list(extra)


def defender(units):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, 50), {})
    td.hook_ran = getattr(td, "_rg", None) is not None
    td._rg, td._rgl = None, None
    return td, log


def rg(td, units, tick, roles=None):
    td.siege_roles = dict(roles or ROLES)
    td.extra_lines = []
    st = mkst(units, tick)
    foes = [u for u in st["units"] if u["side"] == "E"]
    return RG.groups(td, st, foes, [dict(g) for g in OLD], set()), st


def of(gs, uid):
    return next((g for g in gs if uid in g["units"]), None)


def has(log, text):
    return any(text in x for x in log)


def lent(log, uid="A1.5"):
    return has(log, "RGL1: %s (choke, quiet post) is lent to RG1 against E1.12" % uid)


# ---------------------------------------------------------------- A: the 01:29:04 scene, A1.5 intercepts
U = scene()
td, log = defender(U)
del log[:]
gs, st = rg(td, U, 600)
check("A1 RG1 finds E1.12 behind the West blockade (log as in the game)",
      has(log, "Rear guard: E1.12 (foot) is behind the blockade at"), log[:4])
check("A2 RGL1 lends the quiet passage holder A1.5 (one log line)", lent(log), [x for x in log if "RGL1" in x])
g5 = of(gs, "A1.5")
check("A3 A1.5 attacks E1.12 (38 m away), run, halt when it is gone",
      g5 and g5["name"] == "Rear guard A1.5" and g5["task"] == "attack" and g5.get("target") == "E1.12"
      and g5.get("on_target_lost") == "halt", g5)
check("A4 the general A1.1 is not the interceptor (the lender comes before him)",
      (of(gs, "A1.1") or {}).get("name") != "Rear guard A1.1", of(gs, "A1.1"))
check("A5 no 'no free spear or pike unit' line for E1.12", not has(log, "no free spear or pike unit to block the way "
                                                                       "of E1.12"), log)
check("A6 the units in melee keep their orders (A1.4 vs E1.14)", of(gs, "A1.4") == OLD[0], of(gs, "A1.4"))
gs2, _ = rg(td, U, 601)
check("A7 next tick: the loan goes on, no second lend line",
      (of(gs2, "A1.5") or {}).get("target") == "E1.12" and len([x for x in log if "is lent to RG1" in x]) == 1,
      [x for x in log if "RGL1" in x])
# E1.12 farther from A1.5 (out of strike range, inside the 25 s window): RG1 places it as any interceptor
tda, loga = defender(U)
gs, st = rg(tda, scene(e12=(20, 30)), 600)
g5 = of(gs, "A1.5")
check("A8 intruder 67 m from A1.5: lent, RG1 placement (move or brace), no attack yet",
      lent(loga) and g5 and g5["name"] == "Rear guard A1.5" and g5["task"] in ("move", "halt"), (g5, loga[-4:]))

# ---------------------------------------------------------------- B: controls (bait, other holders)
tdb, logb = defender(U)
del logb[:]
gs, st = rg(tdb, scene(drop=("E1.12",)), 600)
check("B1 enemy only in front of the West block (no intruder): nobody lent, A1.5 keeps its passage",
      not has(logb, "RGL1") and of(gs, "A1.5") == OLD[2], (of(gs, "A1.5"), logb))
tdb, logb = defender(U)
del logb[:]
gs, st = rg(tdb, scene(extra=[un("E1.15", HAS, 110, 95, face=(121, 91))]), 600)
check("B2 bait: an enemy at A1.5's post (north mouth): A1.5 is not lent", not lent(logb)
      and (of(gs, "A1.5") or {}).get("name") != "Rear guard A1.5", (of(gs, "A1.5"), logb[-4:]))
tdb, logb = defender(U)
del logb[:]
gs, st = rg(tdb, scene(extra=[un("E1.16", HAS, -5, 10, face=(50, 30))]), 600)
check("B3 bait: fresh enemies 57 m behind the intruder: A1.5 is not lent", not has(logb, "is lent to RG1 against E1.12")
      and (of(gs, "A1.5") or {}).get("name") != "Rear guard A1.5", (of(gs, "A1.5"), logb[-4:]))
tdb, logb = defender(U)
del logb[:]
gs, st = rg(tdb, U, 600, roles=dict(ROLES, **{"A1.5": ("square", None)}))
check("B4 the square holder is never lent", not has(logb, "RGL1") and
      (of(gs, "A1.5") or {}).get("name") != "Rear guard A1.5", (of(gs, "A1.5"), logb[-4:]))
tdb, logb = defender(U)
del logb[:]
tdb.directives = {"A1.5": ({"task": "halt"}, 10 ** 6)}
gs, st = rg(tdb, U, 600)
check("B5 a Claude directive keeps A1.5 at its post", not has(logb, "RGL1"), logb[-4:])
tdb, logb = defender(U)
del logb[:]
gs, st = rg(tdb, scene(extra=[un("A1.7", MIL, 100, 20, face=(50, 30))]), 600,
            roles=dict(ROLES, **{"A1.7": ("reserve", None)}))
check("B6 a free reserve pike exists: RG1 takes it, nobody is lent (old RG1 order)",
      (of(gs, "A1.7") or {}).get("name") == "Rear guard A1.7" and not has(logb, "RGL1"), (of(gs, "A1.7"), logb[-4:]))
tdb, logb = defender(U)
del logb[:]
gs, st = rg(tdb, scene(e12=(-20, 60)), 600)
check("B7 intruder far from A1.5 (out of the 25 s street window): not lent", not has(logb, "RGL1"),
      [x for x in logb if "Rear guard" in x][:4])

# ---------------------------------------------------------------- C: the loan ends, the holder goes back
tdc, logc = defender(U)
del logc[:]
gs, st = rg(tdc, U, 600)
gs, st = rg(tdc, scene(extra=[un("E1.15", HAS, 110, 95, face=(121, 91))]), 601)
check("C1 an enemy comes to A1.5's post: the loan ends (log), A1.5 gets no rear guard order",
      has(logc, "RGL1: A1.5 goes back to its post (another enemy comes") and
      (of(gs, "A1.5") or {}).get("name") != "Rear guard A1.5", (of(gs, "A1.5"), logc[-4:]))
gs, st = rg(tdc, U, 603)
check("C2 A1.5 rests after the loan (no new loan within RGL1_REST_S)",
      len([x for x in logc if "is lent to RG1" in x]) == 1, [x for x in logc if "RGL1" in x])
tdd, logd = defender(U)
gs, st = rg(tdd, U, 600)
for t in range(601, 601 + RG.RG_CLEAR_S + 2):
    gs, st = rg(tdd, scene(drop=("E1.12",)), t)
check("C3 the intruder is gone: the loan ends, A1.5 has its old passage order again",
      has(logd, "RGL1: A1.5 goes back to its post (E1.12 is no longer behind") and of(gs, "A1.5") == OLD[2],
      (of(gs, "A1.5"), [x for x in logd if "RGL1" in x]))
check("C4 the siege role of A1.5 never changed (the siege assignment sends it back to its passage)",
      tdd.siege_roles.get("A1.5") == ("choke", "passage 36"), tdd.siege_roles.get("A1.5"))
tde, loge = defender(U)
gs, st = rg(tde, scene(e12=(30, 30)), 600)
gs, st = rg(tde, scene(e12=(30, 30)), 600 + RGL.RGL1_MAX_S + 1)
check("C5 a loan lasts at most RGL1_MAX_S", has(loge, "RGL1: A1.5 goes back to its post (loan over"),
      [x for x in loge if "RGL1" in x])

# ---------------------------------------------------------------- H: hooks, switch, full Tactician.step
tdh, logh = defender(U)
st2 = mkst(U, 51)
tdh.step(st2, {})
check("H1 full Tactician.step (switch on): RG1 hook runs, no RGL1 or RG1 error",
      tdh.hook_ran and not has(logh, "RGL1: error") and not has(logh, "Rear guard: error"),
      [x for x in logh if "error" in x][:3])
tdp = T.Tactician(DB, log=[].append)
tdp.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
tdp.city, tdp.city_ok, tdp.place_fn = city, True, city.place_of
tdp.siege_roles = dict(ROLES)   # SG1 fix 08.12.: the scene roles (the first pick no longer pulls A1.5 from E1.12 to the gate)
outp = tdp.step(mkst(U, 50), {})
gp = of(((outp[0] if outp else None) or {}).get("groups", []), "A1.5")
check("H2 full Tactician.step plan (after siege_filter and SD1): A1.5 attacks E1.12 as the lent rear guard",
      gp and gp["name"] == "Rear guard A1.5" and gp["task"] == "attack" and gp.get("target") == "E1.12", gp)
RGL.RGL1_ON = False
RG.RG_NO_GENERAL_ON = False   # S1 measures the old RG1 exactly ("the general blocks"); L4 (07.12.) in test_twai_rg1_fix
try:
    tdo, logo = defender(U)
    del logo[:]
    gs, st = rg(tdo, U, 600)
    tdo.step(mkst(U, 601), {})
    check("S1 switch off: old RG1 (no loan, A1.5 keeps its passage, the general blocks), full step without error",
          not has(logo, "RGL1") and of(gs, "A1.5") == OLD[2] and (of(gs, "A1.1") or {}).get("name") == "Rear guard A1.1"
          and not has(logo, "Rear guard: error"), (of(gs, "A1.5"), of(gs, "A1.1"), logo[-4:]))
finally:
    RGL.RGL1_ON = True
    RG.RG_NO_GENERAL_ON = True

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
sys.exit(len(fails))
