"""test_twai_vil6b.py - VIL6b (owner 17.12., design VILGAP_1712): block his ways where the street is narrow, inside the village.
nordic_city_b minor map, scene of the game test 20261217_115610 (his army north). The greedy cover of the hot gaps' ways to the
square knot (twai_chokepick.ways) gives S46 (87, -237) 19 m for the North way and S46 plus S19 (323, -175) or L26 for North
plus Northeast; a block counts only when narrower than VIL6B_NARROW_K x the gap; the street blocks are pseudo gaps in the
holder plan; foes between a gap and its block are not "inside"; VIL4e takes the hot ways' entries only.
Start: python twai_dev\\tests\\test_twai_vil6b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_chokepick as CP  # noqa: E402
import twai_lrkinds as LK  # noqa: E402
import twai_vilcity as VC  # noqa: E402
import twai_vilsquare as VS  # noqa: E402
import twai_vilthreat as VT  # noqa: E402
import twai_vilway as VW  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


NORDIC = any(x[0].endswith("nordic_city_b") for x in V.minor_maps(PF.KARTEN))
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("nordic_city_b" if NORDIC else "roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
SP, SW, AR = "Rom_Hastati", "3c_Ala_Alani_Swordsmen", "3c_Aux_Archers"
G0 = {g["name"]: g for g in VM.gaps}


def inside(gn, d, lat=0.0):
    g = G0[gn]
    return (g["pt"][0] - g["out"][0] * d - g["out"][1] * lat, g["pt"][1] - g["out"][1] * d + g["out"][0] * lat)


if NORDIC:   # game test 20261217_115610, tick 16; his army north: North + Northeast hot, S46 plus S19 or L26
    OWN = {"A1.1": ("Rom_General", 128.5, -17.7), "A1.2": (SP, 322.3, -5.3), "A1.3": (SP, 139.1, -59.5),
           "A1.6": (SW, 53.8, -127.3), "A1.7": (SW, 333.4, -104.5), "A1.9": (AR, 488.7, -107.6),
           "A1.11": (AR, 327.2, -192.9), "A1.14": (SP, 361.0, -72.1), "A1.15": (SP, 241.5, -16.9)}
    HIS = {"E1.1": (221.7, 229.2), "E1.2": (169.8, 223.0), "E1.3": (299.5, 234.0), "E1.4": (148.1, 221.2), "E1.5": (226.5, 254.5),
           "E1.6": (275.8, 233.7), "E1.7": (124.3, 221.0), "E1.8": (250.2, 231.6), "E1.9": (98.7, 218.8), "E1.10": (196.2, 227.0),
           "E1.11": (150.2, 236.2), "E1.12": (326.3, 225.9), "E1.13": (91.6, 231.3), "E1.14": (265.4, 245.9), "E1.15": (34.7, 211.3),
           "E1.16": (148.9, 195.9), "E1.17": (215.5, 201.5), "E1.18": (194.2, 251.4)}
    H1, H2, ONE, TWO, NEAR = "North gap", "Northeast gap", ("block S46",), ("block L26", "block S19"), "block S46"
else:        # Rome II: roman_minor_city_c, his block north of the North gap; Northwest + Northeast hot gaps get S12 + L23
    OWN = {"A1.1": ("Rom_General", VM.plaza[0], VM.plaza[1]), "A1.2": (SP,) + inside("Northeast gap", 60),
           "A1.3": (SP,) + inside("North gap", 70), "A1.6": (SW,) + inside("Northwest gap", 60), "A1.7": (SW,) + inside("Southeast gap", 60),
           "A1.9": (AR,) + inside("East gap", 80), "A1.11": (AR,) + inside("Southeast gap", 90), "A1.14": (SP,) + inside(
               "Northwest gap", 70, 30), "A1.15": (SP,) + inside("North gap", 100, 40)}
    _c = (G0["North gap"]["pt"][0] + G0["North gap"]["out"][0] * 230, G0["North gap"]["pt"][1] + G0["North gap"]["out"][1] * 230)
    # VIL7 pin (owner 17.12., VILGAP2: each foot unit counts only for the post it reaches first): his block is 70 m between units (was 40) so the posts he reaches first stay North, Northwest, Northeast
    HIS = {"E1.%d" % (i + 1): (_c[0] - 160 + 70 * (i % 9), _c[1] + 25 * (i // 9)) for i in range(18)}
    H1, H2, ONE, TWO, NEAR = "Northwest gap", "Northeast gap", ("block S12",), ("block L23",), "block S12"


def world():
    """(tactician, state, own units, his units, log, VIL1 state) of the game test scene at tick 16."""
    own = [PF.un(k, v[0], v[1], v[2], men=160) for k, v in OWN.items()]
    for u in own:
        u["general"] = u["id"] == "A1.1"
    foes = [PF.un(k, SP, p[0], p[1], men=160) for k, p in HIS.items()]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    s = V.state(t)
    s["model"] = VM
    return t, PF.mkst(own + foes, 16), own, foes, lg, s


VW.VIL6B_ON = True
VT.VIL6_ON = True
V.VIL4F_BF1_ON = True


def mk():
    t, st, own, foes, lg, s = world()
    return t, st, own, foes, lg, s


G = G0
ARR = {H1: 60.0, H2: 65.0}
t, st, own, foes, lg, s = mk()
n0 = VS._shr()._sq_node(t, VM)

# 1. the cover
p1 = VW.cover(t, st, s, VM, [G[H1]], ARR)
check("one hot gap alone: one block, narrower than the gap (nordic_city_b North: S46 (87, -237) 19 m, 88 m from the plaza)",
      len(p1) == 1 and p1[0].get("pseudo") and p1[0]["width"] < VW.VIL6B_NARROW_K * G[H1]["width"] and (not NORDIC or (
          abs(p1[0]["pt"][0] - 87) < 3 and abs(p1[0]["pt"][1] + 237) < 3 and 18 < p1[0]["width"] < 20 and 85 < p1[0]["dist"] < 91)), p1)
t, st, own, foes, lg, s = mk()
p2 = VW.cover(t, st, s, VM, [G[H1], G[H2]], ARR)
names = sorted(p["name"] for p in p2)
check("two hot gaps: two blocks (nordic_city_b North + Northeast: S46 plus S19 or L26, a union analyse cannot see)", len(p2) == 2
      and names[-1] in ONE + TWO and (not NORDIC or (names[1] == "block S46" and names[0] in TWO)), names)
a, b = p2[0], p2[1]
check("the blocks are pseudo gaps in the shape of a model gap (name, pt, width, out, nodes) and say which gaps they replace",
      all(k in x for x in p2 for k in ("name", "pt", "width", "out", "nodes", "pseudo", "covers")) and all(
          abs(x["out"][0] ** 2 + x["out"][1] ** 2 - 1) < 1e-6 for x in p2), p2)
cov = {x["name"]: x["covers"] for x in p2}
check("every hot gap is served by a block, every block by a gap (nordic: S46 serves both gaps)", {k for v in cov.values() for k in v} == {
    H1, H2} and (not NORDIC or cov["block S46"] == ["North gap", "Northeast gap"]), cov)
check("each block is narrower than VIL6B_NARROW_K x the gap it replaces (two blocks of 15 to 19 m against 47 + 48 m)", all(
    x["width"] < VW.VIL6B_NARROW_K * min(G[k]["width"] for k in x["covers"]) for x in p2), [(x["name"], x["width"]) for x in p2])
check("a block is not at the square and it faces the enemy side (out points away from the plaza)", all(
    x["dist"] >= CP.SB2_SQUARE_M and (x["out"][0] * (x["pt"][0] - VM.plaza[0]) + x["out"][1] * (x["pt"][1] - VM.plaza[1])) > 0
    for x in p2), [(x["name"], x["dist"], x["out"]) for x in p2])
check("the cover is the SB2 pick: the single-knot analyse gives the same S46 for the North way (nordic_city_b); twai_chokepick is unchanged",
      "VIL6" not in open(CP.__file__).read() and (not NORDIC or CP.ename(CP._pick([(e, 0.0) for _L, w in CP.ways(VM, 56, n0) for e in w
                                                                                    if CP._d(e["pt"], VM.plaza) >= CP.SB2_SQUARE_M
                                                                                    and CP._w(e) < 25], lambda p: True)).startswith("S46")))

# 2. narrow rule, switches
t, st, own, foes, lg, s = mk()
VW.VIL6B_NARROW_K = 0.3
pk = VW.cover(t, st, s, VM, [G[H1], G[H2]], ARR)
VW.VIL6B_NARROW_K = 0.7
check("no street narrower than 0.3 x the gap: both gaps stay at the gap", [x["name"] for x in pk] == [H1, H2], pk)
VW.VIL6B_ON = False
t, st, own, foes, lg, s = mk()
pk = VW.cover(t, st, s, VM, [G[H1], G[H2]], ARR)
check("switch off: the hot gaps stay as they are", [x["name"] for x in pk] == [H1, H2])
VW.VIL6B_ON = True

# 3. the deal and the plan with blocks
t, st, own, foes, lg, s = mk()
ranked, plan, rest = V._holder_plan(t, st, s, VM, own, foes)
rn = [g["name"] for g in ranked]
PS = s["vil6"]["pseudo"]
cvd = {k for x in PS.values() for k in x["covers"]}
posts = VT.only_hot(t, VM.gaps)
check("the plan has the blocks first, in his arrival order, then the quiet gaps as real gaps", set(PS) <= set(rn[:len(posts)]) and
      cvd == {H1, H2} and not set(rn[len(posts):]) & s["vil6"]["hot"], (rn, list(PS)))
check("the blocks have holders (the hot way is held), the replaced gaps are not posts", all(plan[k] for k in PS) and not cvd & set(rn),
      {k: [u["id"] for u in v] for k, v in plan.items()})
check("hold_check and the VIL4e count see the hot posts (blocks and gaps), not all six gaps", [g["name"] for g in posts] == rn[
    :len(posts)] and len(posts) < 6 and ("of %d gaps" % len(posts)) in V.hold_check(t, st, VM.gaps, VT.hot_units(t, s, plan))[1])
used = set()
out = V._defend(t, st, s, VM, foes, used, 16)
mine = {g["units"][0]: g for g in out if g.get("name", "").startswith("VIL1 hold block")}
check("_defend places the holders at the blocks and faces them out (no change of _defend)", mine and all(
    g["task"] == "move" and V._d(tuple(g["to"]), PS[" ".join(g["name"].split(" ")[2:4])]["pt"]) < V.VIL1_HOLD_IN_M + 20.0 and g["face"][0] != g["to"][0]
    for g in mine.values()), [(g["name"], g.get("to")) for g in mine.values()])

# 4. foes between a gap and its block are not inside
sq = VM.plaza
oe = s["vil6"]["outer_e"]
edge = max((e for e in list(VM.streets) + list(VM.links) if e["id"] in oe and VM.is_inside(*e["pt"])),
           key=lambda e: min(V._d(tuple(e["pt"]), g["pt"]) for g in VM.gaps))   # the street between a gap and its block, farthest from the gaps
far_m = min(V._d(tuple(edge["pt"]), g["pt"]) for g in VM.gaps)
e_near = PF.un("E1.20", SP, edge["pt"][0], edge["pt"][1], men=160)
e_deep = PF.un("E1.21", SP, sq[0] + 20, sq[1] + 20, men=160)   # at the square, behind every block
ins = [e["id"] for e in V.inside_foes(VM, [e_near, e_deep], t)]
check("a foe on the street between a gap and its block is before the block (VIL6b), one at the square is not", VW.before_pick(
    t, VM, e_near) and not VW.before_pick(t, VM, e_deep) and e_deep["id"] in ins, (edge["id"], ins))
check("such a foe farther than VIL1_FIGHT_M from every gap is not counted as inside (the reserve waits); without tac as before",
      (far_m <= V.VIL1_FIGHT_M or e_near["id"] not in ins) and (far_m <= V.VIL1_FIGHT_M or e_near["id"] in [
          e["id"] for e in V.inside_foes(VM, [e_near, e_deep])]), (far_m, ins))

# 5. VIL4e: the entries of the hot ways, the holder count of the hot posts
ents = VS.entries(t, st, s, VM)
he = VT.hot_entries(t, s, ents)
check("VIL4e entries: those the hot gaps' ways end through (never more than all)", 0 < len(he) <= len(ents) and all(
    set(x["gaps"]) & s["vil6"]["hot"] for x in he), ([x["name"] for x in ents], [x["name"] for x in he]))
far = PF.un("A1.99", SP, 400.0, -400.0, men=160)
check("VIL4e _present: a block holder far from its block is on its way, then missed (the block is a known post)",
      VS._present(t, s, VM, far, rn[0], foes, 100) and not VS._present(t, s, VM, far, rn[0], foes, 100 + 5000)
      and VS._present(t, s, VM, far, "no such post", foes, 100 + 5000))

# 5b. VIL4e still switches under VIL6: hot holders fall, or his foot is past the blocks
def vil4e(kill=(), foe_at=None):
    t7, st7, own7, foes7, lg7, s7 = world()
    ranked7, plan7, _r = V._holder_plan(t7, st7, s7, VM, own7, foes7)
    dead = {x for k in kill for x in [u["id"] for u in plan7[k]]}
    for u in st7["units"]:
        if u["id"] in dead:
            u["men"] = 0
    fo = foes7 + [PF.un("E1.3%d" % i, SP, foe_at[0] + 12 * i, foe_at[1], men=160) for i in range(8)] if foe_at else foes7
    free7 = [u for u in own7 if u["id"] not in dead]
    VS.groups(t7, st7, s7, VM, fo, set(), 20, free7)
    return s7["vil4e"]["on"], lg7


on1, lg1 = vil4e(kill=tuple(PS))
# VIL7 pin (owner 17.12. Q1, city.7 / SHR1): the fall of a hot block is now logged as "the block at the X fell" (before: "too few holders")
check("VIL4e still switches when the holders of the hot blocks fall (too few holders for the hot posts)", on1 and any(
    "VIL4e: too few holders for the gaps" in x or "VIL4e: the block at the" in x for x in lg1), [x for x in lg1 if "VIL4e" in x])
on2, lg2_ = vil4e(foe_at=(VM.plaza[0] + 25, VM.plaza[1] + 25))
check("VIL4e still switches on a breach (eight of his foot at the square, past every block, more than our reserve)", on2 and any("VIL4e: breach" in x for x in lg2_), [
    x for x in lg2_ if "VIL4e" in x])
on3, _l3 = vil4e()
check("VIL4e stays off while the hot posts are held and nobody broke in", not on3)

# 6. LR1 re-deal and CTY1 cover keep the blocks
res = LK._redeal(t, st, s, "village")
hp = s["hplan"]
check("LR1 re-deal: the block names stay in the plan (same shape)", set(hp) == {"ranked", "lost", "plan"} and all(
    k in hp["plan"] for k in hp["ranked"]) and set(PS) <= set(hp["ranked"]), (hp["ranked"], res))
cv = VC.cover(t)
check("CTY1's cover: the holders of a block cover the gaps it replaces", all(cv.get(k) for k in cvd) and set(
    cv[H1]) <= {x for v in hp["plan"].values() for x in v}, cv)

print("RESULT vil6b: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
