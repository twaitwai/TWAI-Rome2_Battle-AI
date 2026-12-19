"""test_twai_shr1.py - SHR1: a weaker walled-city defence shrinks to the street mouths of the square once the walls fall
and a block wavers (twai_cityshrink.py, hooks in twai_citywall2). Real city model of greek_port_a (small), the map of
session 20261207_011840 battle 1 (Brundisium): West gate (-104, 108), the square (136, 37), its street knot n35 with
two streets (edge 36 to n19 with the narrow point (86, 45), edge 2 to n23 with (121, 91)). Scene about 01:32:44: the
West gate is broken, Roman foot inside, the gate block A1.4 routs, A1.3/A1.6/A1.5 hold. Enemy places, unit types and
unit numbers are assumed. Start: python twai_dev\\tests\\test_twai_shr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): R1 to R9 use battle 1 power ratios measured on cost (0.54 to 0.9); on stats see the STR1b flip list
__import__("twai_spearblock").SPR1_ON = False   # SPR1 pin 19.12.: measures SHR1 alone (G8b checks the SPR1 hold of the mouth holder); spear blockers hold since SPR1 (test_twai_spr1)
import os
import sys
import tempfile

import twai_cityshrink as SHR
import twai_citywall2 as CW
import twai_paths as P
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
HOP, BOW, PRI, HAS, GEN = ("GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Local_Archers", "Rom_Principes_Early_Allied",
                           "Rom_Hastati", "Rom_General")
NOWALL = tempfile.mkdtemp(prefix="shr1_")
WEST = next(g["k"] for g in city.gates if g["name"] == "West gate")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf", routing=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": 0.0,
            "general": uid.endswith(".1")}


def mkst(units, tick, broken=True):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    if broken:
        st["buildings"] = {WEST: {"health": 0.0}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def scene(foe_men=85, n_foe=8, a4_routs=True, extra_own=()):
    us = [un("A1.1", GEN, 150, 30, 40, kind="cav"), un("A1.3", HOP, -86, 90), un("A1.6", HOP, -39, 80),
          un("A1.5", HOP, 86, 45), un("A1.4", HOP, -60, 85, 60, routing=a4_routs),
          un("A1.12", BOW, 137, 30, 130), un("A1.13", BOW, 133, 38, 130)]
    us += list(extra_own)
    spots = [(-95, 100), (-80, 100), (-90, 112), (-70, 105), (-130, 120), (-140, 110), (-150, 125), (-120, 140)]
    for i in range(n_foe):
        x, z = spots[i]
        us.append(un("E1.%d" % (i + 2), PRI if i % 2 else HAS, x, z, foe_men))
    return us


ROLES = {"A1.3": ("block", "West gate"), "A1.6": ("choke", "passage 0"), "A1.5": ("choke", "passage 36")}


def defender(units):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.game_dir = NOWALL
    td.caps = set(CAPS)
    td.step(mkst(units, 50, broken=False), {})
    td._shr1, td._sg1 = None, None
    td.siege_roles.update(ROLES)
    return td, log


def has(log, text):
    return any(text in x for x in log)


def fall(td, st):
    """walls_lost, the Z13z9 fall back override, then SG1's groups (as siege_finish does)."""
    foes = td.foes(st)
    td.fb = None
    gs = td.fallback_override(st, foes, [], set())
    return CW.groups(td, st, foes, gs, set())


def of(gs, uid):
    return next((g for g in gs if uid in g["units"]), None)


class H1Stub:
    def __init__(self, lv):
        self.lv = lv

    def level(self, uid):
        return self.lv.get(uid)


# ---------------------------------------------------------------- R: the trigger
U = scene()
td, log = defender(U)
st = mkst(U, 300)
own, foe, r = SHR.numbers(td, st)
check("R1 battle 1 like scene: fewer melee units (4 vs 8), power ratio 0.7", own < foe and 0.65 < r < 0.75, (own, foe, r))
del log[:]
why = CW.choke_falls(td, st, td.foes(st), "West gate broken and 3 enemy foot units inside")
check("R2 the walls fell, A1.4 routs: SHR1 shrinks (walls lost at once, logged with the numbers)",
      why and "SHR1 shrink" in why and has(log, "SHR1: the walls fell (West gate broken") and has(log, "A1.4 wavers")
      and has(log, "4 against 8 melee units"), (why, [x for x in log if "SHR1" in x or "SG1" in x]))
check("R3 the fall back goes to the square (to_square, fallback_line None)", CW.to_square(td) and
      td.fallback_line(td.foes(st)) is None, CW.to_square(td))
U9 = scene(foe_men=66)
td9, log9 = defender(U9)
st9 = mkst(U9, 300)
o9, f9, r9 = SHR.numbers(td9, st9)
why9 = CW.choke_falls(td9, st9, td9.foes(st9), "old")
check("R4 ratio 0.9 (fewer units): no shrink, old city.7 (the first choke point holds)",
      0.85 < r9 < 0.95 and o9 < f9 and why9 is None and not has(log9, "SHR1") and not CW.to_square(td9), (r9, why9))
U7 = scene(foe_men=250, n_foe=3)
td7, log7 = defender(U7)
st7 = mkst(U7, 300)
o7, f7, r7 = SHR.numbers(td7, st7)
why7 = CW.choke_falls(td7, st7, td7.foes(st7), "old")
check("R5 more own melee units than enemy melee units (ratio under 0.8): no shrink", o7 >= f7 and r7 < 0.8 and why7 is None
      and not has(log7, "SHR1"), (o7, f7, r7, why7))
UN = scene(a4_routs=False)
tdn, logn = defender(UN)
stn = mkst(UN, 300)
whyn = CW.choke_falls(tdn, stn, tdn.foes(stn), "old")
check("R6 nobody wavers: no shrink (the walls alone are not enough)", whyn is None and not has(logn, "SHR1"), whyn)
tdn.h1 = H1Stub({"A1.6": 4})
whyw = CW.choke_falls(tdn, stn, tdn.foes(stn), "old")
check("R7 the passage holder A1.6 wavers (H1 level 4): shrink", whyw and "SHR1" in whyw and has(logn, "A1.6 wavers"),
      whyw)



def b1(n_melee, foe_men=160):
    """Battle 1 numbers at the breach: n_melee own melee units (the general included, A1.4 routs), 7 missile units,
    12 enemy melee units."""
    us = [un("A1.1", GEN, 150, 30, 40, kind="cav"), un("A1.4", HOP, -60, 85, 60, routing=True)]
    spots = [(-86, 90), (-39, 80), (86, 45), (60, 40), (100, 60), (20, 40), (0, 60), (120, 80), (40, 20), (-20, 70),
             (70, 60), (110, 20)]
    for i in range(n_melee - 1):
        us.append(un("A1.%d" % (i + 20), HOP, *spots[i]))
    for i in range(7):
        us.append(un("A1.%d" % (i + 12), BOW, 125 + 3 * i, 30 + 2 * i, 130))
    for i in range(12):
        us.append(un("E1.%d" % (i + 2), PRI if i % 2 else HAS, -150 + 10 * (i % 6), 100 + 12 * (i // 6), foe_men))
    return us


UB = b1(8)
tdb, logb = defender(UB)
stb = mkst(UB, 300)
ob, fb_, rb = SHR.numbers(tdb, stb)
whyb = CW.choke_falls(tdb, stb, tdb.foes(stb), "West gate broken and 3 enemy foot units inside")
check("R8 battle 1 numbers: 8 own melee + 7 missile units (15 in all, more than the enemy's 12) against 12 enemy "
      "melee units, ratio about 0.54: the melee count is fewer, SHR1 fires",
      (ob, fb_) == (8, 12) and 0.5 < rb < 0.6 and whyb and "SHR1" in whyb and has(logb, "8 against 12 melee units"),
      (ob, fb_, rb, whyb))
UC = b1(13)
tdc, logc = defender(UC)
stc = mkst(UC, 300)
oc, fc_, rc = SHR.numbers(tdc, stc)
whyc = CW.choke_falls(tdc, stc, tdc.foes(stc), "West gate broken and 3 enemy foot units inside")
check("R9 control: 13 own melee units against 12 (ratio 0.75): no shrink", (oc, fc_) == (13, 12) and rc < 0.8
      and whyc is None and not has(logc, "SHR1"), (oc, fc_, rc, whyc))

# ---------------------------------------------------------------- M: the mouths of the square
ms = SHR.mouths(td, st, td.foes(st))
check("M1 greek_port_a: the square knot has 2 street mouths, at the narrow points (86, 45) and (121, 91)",
      sorted((round(x["pt"][0]), round(x["pt"][1])) for x in ms) == [(86, 45), (121, 91)], ms)
check("M2 the enemy from the West gate comes through the west mouth (edge 36 has the enemy power)",
      ms and ms[0]["e"] == 36 and ms[0]["pow"] > 0 and ms[1]["pow"] == 0, ms)

# ---------------------------------------------------------------- G: the mouth holders after the fall back
UG = scene(foe_men=120, extra_own=[un("A1.7", HOP, 128, 50)])
td, log = defender(UG)
st = mkst(UG, 300)
gs = fall(td, st)
mh = {uid: g for g in gs for uid in g["units"] if g["name"].startswith("SG1 mouth")}
check("G1 the walls are lost (Z13z9 fall back to the square), SG1 places mouth holders",
      td.fb is not None and len(mh) >= 2 and has(log, "SHR1: mouths of the square:"),
      ([g["name"] for g in gs], [x for x in log if "SHR1" in x]))
hold = SHR.mem(td)["hold"]
check("G2 every mouth has a holder (A1.3 is the Z13z9 rearguard); the west mouth (enemy power) gets the extra one",
      sorted(set(hold.values())) == [2, 36] and sum(1 for e in hold.values() if e == 36) == 2, hold)
check("G3 the general, the missiles and the routing A1.4 are no mouth holders",
      not any(k in mh for k in ("A1.1", "A1.12", "A1.13", "A1.4")), sorted(mh))
rear = td.fb.get("rear")
check("G4 the Z13z9 rearguard is not moved by SHR1 while it holds", rear is None or rear not in mh, (rear, sorted(mh)))
g = next((mh[k] for k in sorted(mh) if hold.get(k) == 2), None)
check("G5 the north mouth holder runs to (121, 91) facing out to n23",
      g and g["task"] == "move" and abs(g["to"][0] - 121) < 15 and abs(g["to"][1] - 91) < 15
      and g["face"] == list(city.nodes[23]["c"]), g)
gs2 = fall(td, mkst(UG, 301))
check("G6 sticky: the next tick keeps the holder per mouth, the plan is logged once",
      SHR.mem(td)["hold"] == hold and len([x for x in log if "SHR1: mouths of the square:" in x]) == 1, SHR.mem(td)["hold"])
uid2 = next(k for k in sorted(hold) if hold[k] == 2)
U2 = [dict(u, x=g["to"][0], z=g["to"][1]) if u["id"] == uid2 else u for u in UG]
gs3 = fall(td, mkst(U2, 302))
g3 = of(gs3, uid2)
check("G7 at its slot the holder halts facing out", g3 and g3["name"] == "SG1 mouth " + uid2 and g3["task"] == "halt"
      and g3["face"] == list(city.nodes[23]["c"]), g3)
U3 = U2 + [un("E1.20", HAS, g["to"][0] + 10, g["to"][1] + 20)]
gs4 = fall(td, mkst(U3, 303))
g4 = of(gs4, uid2)
check("G8 an enemy within 40 m of the slot: the holder attacks it", g4 and g4["task"] == "attack"
      and g4["target"] == "E1.20", g4)
import twai_spearblock as SPR   # SPR1 19.12.: with SPR1 on a spear mouth holder holds its slot instead
SPR.SPR1_ON = True
try:
    g4b = of(fall(td, mkst(U3, 304)), uid2)
    sp4 = SPR.spear(td, next(u for u in U3 if u["id"] == uid2))
    check("G8b SPR1 on: the mouth holder (%s) %s" % (sp4 or "no spear", "holds its slot facing E1.20" if sp4 else
                                                      "attacks as before"),
          g4b and g4b["name"] == "SG1 mouth " + uid2 and (g4b["task"] == "halt" if sp4 else g4b["task"] == "attack"),
          g4b)
finally:
    SPR.SPR1_ON = False
tdd, logd = defender(U)
tdd.directives = {"A1.5": ({"task": "halt"}, 10 ** 6)}
gsd = fall(tdd, mkst(U, 300))
check("G9 a unit under Claude's directive is not moved to a mouth", "A1.5" not in SHR.mem(tdd)["hold"] and
      not (of(gsd, "A1.5") or {}).get("name", "").startswith("SG1 mouth"), SHR.mem(tdd)["hold"])

import twai_rearguard as RG  # noqa: E402
td.siege_roles["A1.7"] = ("choke", "mouth")      # a mouth holder keeps a holder role (RG1 never takes it as free)
U5 = [dict(u, x=121.0, z=91.0) if u["id"] == "A1.7" else u for u in UG] + [un("E1.21", HAS, 100, 5)]
st5 = mkst(U5, 304)
gs5 = RG.groups(td, st5, td.foes(st5), fall(td, st5), set())
check("G10 SHR1 + RGL1: an intruder behind the west mouth; the north mouth holder A1.7 is 29 s away by street "
      "(RGL1 window 25 s): it keeps its mouth, no loan",
      has(log, "Rear guard: E1.21") and not has(log, "RGL1: A1.7") and (of(gs5, "A1.7") or {}).get("name") ==
      "SG1 mouth A1.7", (of(gs5, "A1.7"), [x for x in log if "RGL1" in x or "E1.21" in x][:4]))

# ---------------------------------------------------------------- H: full Tactician.step, switch
tdh, logh = defender(U)
out = tdh.step(mkst(U, 301), {})
plan = out[0] if out else None
names = [g["name"] for g in (plan or {}).get("groups", [])]
check("H1 full Tactician.step (switch on): no SHR1 or SG1 error; walls lost, mouth holders in the plan",
      not has(logh, "SHR1: error") and not has(logh, "SG1: error") and tdh.fb is not None
      and any(n.startswith("SG1 mouth") for n in names), (names, [x for x in logh if "SHR1" in x or "error" in x][:4]))
SHR.SHR1_ON = False
try:
    tdo, logo = defender(U)
    sto = mkst(U, 300)
    del logo[:]
    whyo = CW.choke_falls(tdo, sto, tdo.foes(sto), "West gate broken and 3 enemy foot units inside")
    out = tdo.step(mkst(U, 301), {})
    namesO = [g["name"] for g in ((out[0] if out else None) or {}).get("groups", [])]
    check("S1 switch off: old city.7 (the first choke point holds, no fall back), no SHR1 line, full step clean",
          whyo is None and not CW.to_square(tdo) and not has(logo, "SHR1") and not any(
              n.startswith("SG1 mouth") for n in namesO) and not has(logo, "SG1: error"), (whyo, namesO))
finally:
    SHR.SHR1_ON = True

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
sys.exit(len(fails))
