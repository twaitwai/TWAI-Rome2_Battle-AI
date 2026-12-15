"""test_twai_rg1.py - RG1: rear cover of the street blockades in the siege defence (twai_rearguard.py). Real city model of
greek_port_a (small), the map of session 20261116_193837, second battle. Scene 20:09:22 (twai_trace_log): A1.1 general
(hoplites) and the missiles A1.10/11/13/14/16 at the square (137, 33), A1.2 (passage) at (-40, 80) in melee with E1.2,
A1.4 (West gate block) at (-32, 70) in melee with E1.3. The logs give no enemy positions: assumed E1.2 (-58, 84), E1.3
(-48, 60), E1.1 (enemy general, cavalry) at (75, 50) facing the blockade (65 m from the missiles, as logged); the unit
types of A1.2/A1.4 are assumed (citizen militia pikes); the rider A1.20 and the reserve A1.6 are assumed too (no own
cavalry fought there, A1.6 had routed). Start: python twai_dev\\tests\\test_twai_rg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import twai_cavdefence as CD
import twai_paths as P
import twai_phalanx as PH
import twai_rearguard as RG
import twai_stadt as S
import twai_tactics as T

RG.RG_NO_GENERAL_ON = False   # A3/A4/A7 measure the old rule "the general last" (only free spear); L4 (critic 07.12.):
#                               the general never blocks, tested in test_twai_rg1_fix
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
HOP, MIL, BOW, HAS, PRI, GEN, CAV = ("GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia", "GAR_Gre_Local_Archers",
                                     "Rom_Hastati", "Rom_Principes_Early_Allied", "Rom_General", "AOR_9_Campanian_Cav")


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


ROLES = {"A1.1": ("general", None), "A1.2": ("choke", "passage 1"), "A1.4": ("block", "West gate"),
         "A1.6": ("reserve", None), "A1.20": ("cav", None)}
for k in ("A1.10", "A1.11", "A1.13", "A1.14", "A1.16"):
    ROLES[k] = ("inner_missile", None)
OLD = [{"name": "block", "units": ["A1.4"], "task": "attack", "target": "E1.3"},
       {"name": "choke", "units": ["A1.2"], "task": "attack", "target": "E1.2"},
       {"name": "general", "units": ["A1.1"], "task": "move", "to": [137, 33]}]


def scene(e11=(75, 50), e11_face=(-32, 70), a14=(-32, 70), e13=(-48, 60), extra=()):
    us = [un("A1.1", HOP, 137, 33, face=(75, 50)), un("A1.2", MIL, -40, 80, face=(-58, 84)),
          un("A1.4", MIL, a14[0], a14[1], face=(-48, 62)),
          un("E1.2", HAS, -58, 84, face=(-40, 80)), un("E1.3", PRI, e13[0], e13[1], face=a14),
          un("E1.1", GEN, e11[0], e11[1], 120, kind="cav", face=e11_face)]
    for i, (k, p) in enumerate(zip(("A1.10", "A1.11", "A1.13", "A1.14", "A1.16"),
                                   ((137, 33), (141, 30), (133, 36), (138, 39), (143, 36)))):
        u = un(k, BOW, p[0], p[1], 130)
        u["ammo"] = 500
        us.append(u)
    return us + list(extra)


def defender(units):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, 50), {})
    td.hook_ran = getattr(td, "_rg", None) is not None    # the siege_finish hook ran RG1 (H1); then a clean state
    td._rg = None
    return td, log


def rg(td, units, tick):
    td.siege_roles = dict(ROLES)
    td.extra_lines = []
    st = mkst(units, tick)
    foes = [u for u in st["units"] if u["side"] == "E"]
    out = RG.groups(td, st, foes, [dict(g) for g in OLD], set())
    return out, st


def of(gs, uid):
    return next((g for g in gs if uid in g["units"]), None)


def has(log, text):
    return any(text in x for x in log)


# ---------------------------------------------------------------- A: the 20:09:22 scene
U = scene()
td, log = defender(U)
del log[:]
gs, st = rg(td, U, 600)
fire = list(td.extra_lines)
check("A1 intruder E1.1 (enemy general) behind the blockade is detected and logged",
      has(log, "Rear guard: E1.1 (enemy general, cavalry) is behind the blockade at"), log[:4])
n0 = len([x for x in log if "is behind the blockade" in x])
gs2, _st = rg(td, U, 601)
check("A2 one log per intruder episode", len([x for x in log if "is behind the blockade" in x]) == n0 == 1, n0)
g1 = of(gs, "A1.1")
check("A3 the general A1.1 (only free spear) blocks the street towards the blockade's rear, facing E1.1",
      g1 and g1["name"] == "Rear guard A1.1" and g1["task"] == "move" and g1.get("face") == [75.0, 50.0]
      and has(log, "Rear guard: A1.1 blocks the street at"), (g1, [x for x in log if "blocks" in x]))
pt = g1["to"] if g1 else [0, 0]
check("A4 the block point lies between E1.1 and the blockade (30 m behind A1.4 on the street way)",
      abs(math.hypot(pt[0] + 32, pt[1] - 70) - RG.RG_GAP_M) < 2.0 and pt[0] > -32, pt)
check("A5 units in melee keep their orders (A1.2, A1.4: NR1d)",
      of(gs, "A1.2") == OLD[1] and of(gs, "A1.4") == OLD[0], (of(gs, "A1.2"), of(gs, "A1.4")))
sh = [k for k in ("A1.10", "A1.11", "A1.13", "A1.14", "A1.16") if (of(gs, k) or {}).get("target") == "E1.1"
      and of(gs, k)["task"] == "attack"]
check("A6 the five missile units in range shoot E1.1 (attack), fire at will on, one log",
      len(sh) == 5 and "o=A1.10,fire,1" in fire and has(log, "Rear guard: A1.10, A1.11, A1.13, A1.14, A1.16 "
                                                                       "shoot E1.1"), (sh, fire))
# owner 12.12.: 0 ammunition is dry (melee unit): A1.10 and A1.11 empty do not shoot, unknown ammunition (None) still does
U6 = scene()
for u in U6:
    if u["id"] in ("A1.10", "A1.11"):
        u["ammo"] = 0
    elif u["id"] == "A1.13":
        u["ammo"] = None
td6, log6 = defender(U6)
gs6, _st6 = rg(td6, U6, 600)
sh6 = [k for k in ("A1.10", "A1.11", "A1.13", "A1.14", "A1.16") if (of(gs6, k) or {}).get("target") == "E1.1"
       and of(gs6, k)["task"] == "attack"]
check("A6b guard (owner 12.12.): ammo 0 never shoots (A1.10, A1.11 stay out), ammo None and 500 still shoot",
      sh6 == ["A1.13", "A1.14", "A1.16"], sh6)
# E1.1 comes within 45 m of the general: he halts facing it, PH1 phalanx on at once
U2 = scene(e11=(105, 40))
gs, st = rg(td, U2, 602)
g1 = of(gs, "A1.1")
w = PH.want(td, st["by_id"]["A1.1"], g1 or {}, PH.phal_keys(DB, HOP), [u for u in st["units"] if u["side"] == "E"], st)
check("A7 E1.1 near: A1.1 halts facing it; PH1 wants on at once (reason starts with HARD)",
      g1 and g1["task"] == "halt" and g1.get("face") == [105.0, 40.0] and w[0] == "on" and w[1].startswith(PH.HARD)
      and "RG1" in w[1], (g1, w))
# E1.1 strikes the rear of A1.4: the general does not attack (owner rule: never in the fight), he braces
U3 = scene(e11=(-10, 60))
gs, st = rg(td, U3, 603)
check("A8 E1.1 at the rear of A1.4: the general A1.1 still only blocks (no attack)",
      (of(gs, "A1.1") or {}).get("task") in ("move", "halt"), of(gs, "A1.1"))

# ---------------------------------------------------------------- B: a reserve pike is free: it intercepts, not the general
A16 = un("A1.6", MIL, 120, 40, face=(75, 50))
tdb, logb = defender(scene(extra=[A16]))
del logb[:]
gs, st = rg(tdb, scene(extra=[A16]), 600)
check("B1 a free reserve pike (A1.6) intercepts before the general", (of(gs, "A1.6") or {}).get("name") ==
      "Rear guard A1.6" and (of(gs, "A1.1") or {}).get("name") != "Rear guard A1.1", (of(gs, "A1.6"), of(gs, "A1.1")))
gs, st = rg(tdb, scene(e11=(-12, 62), extra=[un("A1.6", MIL, 2, 60, face=(-12, 62))]), 601)
check("B2 E1.1 strikes the blockade's rear: the reserve interceptor attacks it",
      (of(gs, "A1.6") or {}).get("task") == "attack" and of(gs, "A1.6").get("target") == "E1.1", of(gs, "A1.6"))

# ---------------------------------------------------------------- C: the second blockade unit turns; the last one stays
UC = scene(a14=(-25, 62), e13=(-90, 40))
tdc, logc = defender(UC)
del logc[:]
gs, st = rg(tdc, UC, 600)
g4 = of(gs, "A1.4")
w = PH.want(tdc, st["by_id"]["A1.4"], g4 or {}, PH.phal_keys(DB, MIL), [u for u in st["units"] if u["side"] == "E"], st)
check("C1 free second unit A1.4 of the blockade turns to E1.1 (halt facing it), phalanx on",
      g4 and g4["task"] == "halt" and g4.get("face") == [75.0, 50.0] and w[0] == "on" and w[1].startswith("faces E1.1"),
      (g4, w))
check("C2 A1.2 in melee is untouched", of(gs, "A1.2") == OLD[1], of(gs, "A1.2"))
UL = [u for u in UC if u["id"] not in ("A1.2", "E1.2", "A1.1")]
tdl, logl = defender(UL)
del logl[:]
gs, st = rg(tdl, UL, 600)
check("C3 the last unit of a blockade (A1.4 alone, free) is neither pulled nor turned",
      of(gs, "A1.4") == OLD[0] and has(logl, "no free spear or pike unit to block the way of E1.1"), (of(gs, "A1.4"), logl))

# ---------------------------------------------------------------- D: cavalry only from the rear
R = un("A1.20", CAV, 139, 118, 80, kind="cav", face=(126, 47))
UD = scene(extra=[R])
tdd, logd = defender(UD)
del logd[:]
gs, st = rg(tdd, UD, 600)
gr = of(gs, "A1.20")
check("D1 rider A1.20 rides at E1.1 by a street way into its rear (move, no frontal attack)",
      has(logd, "Rear guard: cavalry A1.20 rides at E1.1 from its rear via") and gr and gr["task"] == "move", (gr, logd))
UE = scene(e11_face=(112, 45), extra=[un("A1.20", CAV, 112, 45, 80, kind="cav", face=(75, 50)),
                                      un("E1.6", HAS, 43, 12, face=(75, 50))])   # a free spear closes the n19 side
tde, loge = defender(UE)
del loge[:]
gs, st = rg(tde, UE, 600)
check("D2 E1.1 faces the rider and no way reaches its rear: the rider lurks (old orders), logged",
      has(loge, "Rear guard: cavalry A1.20 lurks: no rear way to E1.1") and
      (of(gs, "A1.20") or {}).get("name", "").startswith("Rear guard") is False, (of(gs, "A1.20"), loge))
st = mkst(UD, 601)
en = [u for u in st["units"] if u["side"] == "E"]
back = dict(st["by_id"]["A1.20"], x=100.0, z=45.0)
front = dict(st["by_id"]["A1.20"], x=45.0, z=55.0)
check("D3 SN5a gate: the intruding general may be charged from its rear, not from its front",
      CD.blocked(tdd, st, back, st["by_id"]["E1.1"], tdd.own(st), en) is None and
      CD.blocked(tdd, st, front, st["by_id"]["E1.1"], tdd.own(st), en) == "free general")
US = scene(extra=[R, un("E1.5", HAS, 75, 50, face=(-32, 70))])
US = [u for u in US if u["id"] != "E1.1"]
tds, logs = defender(US)
del logs[:]
gs, st = rg(tds, US, 600)
check("D4 a free spear intruder (E1.5): no ride and no charge (gate: free spear)",
      not has(logs, "cavalry A1.20 rides") and (of(gs, "A1.20") or {}).get("name", "") != "Rear guard cav A1.20" and
      CD.blocked(tds, st, st["by_id"]["A1.20"], st["by_id"]["E1.5"], tds.own(st), [u for u in st["units"]
                                                                                    if u["side"] == "E"]) == "free spear",
      logs)
e2, e7 = {"id": "E1.2"}, {"id": "E1.7"}
check("D5 SN3a targets: the attackers of the threatened blockade first",
      [x[0]["id"] for x in RG.prio(tdd, [(e7, {"id": "A1.9"}), (e2, {"id": "A1.2"})])] == ["E1.2", "E1.7"])

# ---------------------------------------------------------------- F: open rear on a new blockade (20:08:53, E1.1 assumed north)
UF = scene(e11=(139, 118), e11_face=(109, 214), extra=[un("A1.6", MIL, 150, 20, face=(-40, 80))])
tdf, logf = defender(UF)
del logf[:]
gs, st = rg(tdf, UF, 600)
gf = of(gs, "A1.6")
n40 = list(city.nodes[40]["c"])
check("F1 open rear found and logged: E1.1 can ride into the rear of the passage A1.2; A1.6 guards the knot",
      has(logf, "Rear guard: open rear at the passage A1.2: E1.1 can ride in via n23-n40; A1.6 guards n40"), logf)
check("F2 the rear guard A1.6 goes to n40 facing out along the open street (to n23)",
      gf and gf["task"] == "move" and gf["to"] == n40 and gf.get("face") == list(city.nodes[23]["c"]), gf)
bl = tdf.briefing(st, ["test"])
check("F3 Claude's briefing names the open rear", "Open rear: enemy general E1.1 can reach the rear of the passage A1.2 "
      "via n23-n40; rear guard A1.6 at n40." in bl, [x for x in bl.split("\n") if "rear" in x.lower()])
check("F4 the general is no speculative rear guard", (of(gs, "A1.1") or {}).get("name") != "Rear guard A1.1",
      of(gs, "A1.1"))
UO = [u for u in scene(extra=[un("A1.6", MIL, 150, 20)]) if u["id"] != "E1.1"] + [
    un("E1.7", "Rom_Equites", 101, 280, 60, kind="cav", face=(106, 248))]   # outside the intact North gate
tdo, logo = defender(UO)
del logo[:]
gs, st = rg(tdo, UO, 600)
check("F5 an enemy outside an intact gate (nearest knot n40) opens no rear", not has(logo, "open rear") and
      RG.brief(tdo) == [] and (of(gs, "A1.6") or {}).get("name") != "Rear guard A1.6", logo)

# ---------------------------------------------------------------- hook and switch
tdh, logh = defender(U)
check("H1 the siege_finish hook runs RG1 (state, no error)", tdh.hook_ran and
      not has(logh, "Rear guard: error"), [x for x in logh if "Rear guard" in x][:3])
RG.RG_ON = False
try:
    tdo, logo = defender(U)
    del logo[:]
    gs, st = rg(tdo, U, 600)
    w = PH.want(tdo, st["by_id"]["A1.4"], OLD[0], PH.phal_keys(DB, MIL), [u for u in st["units"] if u["side"] == "E"], st)
    check("S1 switch off: old orders unchanged, no log, no PH1 hold, no prio, no briefing line",
          gs == OLD and not has(logo, "Rear guard") and RG.held_by(tdc, "A1.4", 600) is None and
          RG.prio(tdd, [(e7, {"id": "A1.9"}), (e2, {"id": "A1.2"})])[0][0]["id"] == "E1.7" and RG.brief(tdf) == []
          and "RG1" not in (w[1] or ""), (gs, logo))
finally:
    RG.RG_ON = True

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
sys.exit(len(fails))
