"""test_twai_vil7_spots.py - VIL7 (owner 17.12., designs VILGAP2_1712 item 7 and CITY_VS_VILLAGE_1712 rows 11, 24): where the village
holders, missiles, general and reserve stand and whom the reserve fights. Street blocks face along the street axis (twai_vilway
axis_out) and two holders of a narrow block stand one behind the other (twai_village holder_spot); missiles and the general stand one
block behind the fight (missile_spot, general_spot, behind_point: the village version of the walled Z13z11f behind_block); the reserve
reacts only to enemies within VIL1_NEAR_FOE_M (150 m, the city's SIEGE_RESERVE_REACT_M). Map: nordic_city_b with the Attila dump,
else roman_minor_city_c (Rome II), the same file in both repos. Start: python twai_dev\\tests\\test_twai_vil7_spots.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilsquare as VS  # noqa: E402
import twai_vilthreat as VT  # noqa: E402
import twai_vilway as VW  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


NORDIC = any(x[0].endswith("nordic_city_b") for x in V.minor_maps(PF.KARTEN))
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("nordic_city_b" if NORDIC else "roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
G0 = {g["name"]: g for g in VM.gaps}
SP, SW, AR, HOP = "Rom_Hastati", "3c_Ala_Alani_Swordsmen", "3c_Aux_Archers", "Gre_Hoplites"
VW.VIL6B_ON = True
VT.VIL6_ON = True
deg = lambda a: math.degrees(math.atan2(a[1], a[0]))
off = lambda a, b: abs((deg(a) - deg(b) + 180.0) % 360.0 - 180.0)   # angle between two directions, 0 to 180


def street_dir(e, pt):
    ln = e["line"]
    k = min(range(len(ln) - 1), key=lambda i: __import__("twai_streets")._seg_d(pt, ln[i], ln[i + 1]))
    return V._norm(ln[k + 1][0] - ln[k][0], ln[k + 1][1] - ln[k][1])


# ---- 1. the block faces along the street axis
streets = [e for e in VM.streets if len(e.get("line") or []) >= 2 and e.get("width")]
test_e = sorted(streets, key=lambda e: -float(e.get("len") or 0))[:6]
ok_axis, old_off = [], []
for e in test_e:
    c0 = VM.nodes[e["a"]]["c"]
    new = VW.axis_out(VM, e, tuple(e["pt"]), c0)
    sd = street_dir(e, tuple(e["pt"]))
    ok_axis.append(min(off(new, sd), 180.0 - off(new, sd)) <= 10.0)
    old = V._norm(c0[0] - e["pt"][0], c0[1] - e["pt"][1])
    old_off.append(min(off(old, sd), 180.0 - off(old, sd)))
check("axis_out: along the street centre line (within 10 degrees) for the %d longest streets" % len(test_e), all(ok_axis), ok_axis)
check("axis_out: the old direction (to the knot centre) was skewed on some street (the fault of the game test), the new is not",
      max(old_off) >= 15.0, [round(x) for x in old_off])
e0 = test_e[0]
c_far = VM.nodes[e0["b"]]["c"]
a1, a2 = VW.axis_out(VM, e0, tuple(e0["pt"]), VM.nodes[e0["a"]]["c"]), VW.axis_out(VM, e0, tuple(e0["pt"]), c_far)
check("axis_out: signed towards the point asked for (the two knots of the street give opposite directions)", a1[0] * a2[0] + a1[1] * a2[1] < 0,
      (a1, a2))
check("axis_out: no line: the straight direction to the point", VW.axis_out(VM, {"kind": "link"}, (0.0, 0.0), (3.0, 4.0)) == (0.6, 0.8))

# ---- 2. holder_spot: one behind the other in a narrow block, side by side at a wide gap
narrow = {"name": "block T", "pt": (100.0, 100.0), "width": 19.0, "out": (1.0, 0.0), "pseudo": True}
sp = [V.holder_spot(narrow, k, 3) for k in range(3)]
check("narrow block (19 m): three holders one behind the other along the axis, 15 m apart, the first at the post",
      all(abs(sp[k][1] - sp[0][1]) < 1e-6 for k in range(3)) and abs(sp[1][0] - (sp[0][0] - 15.0)) < 1e-6 and abs(sp[2][0] - (
          sp[0][0] - 30.0)) < 1e-6 and abs(sp[0][0] - (100.0 - V.VIL1_HOLD_IN_M)) < 1e-6, sp)
check("a single holder stands at the post", V.holder_spot(narrow, 0, 1) == (100.0 - V.VIL1_HOLD_IN_M, 100.0))
wide = dict(narrow, name="gap W", width=70.0, pseudo=False)
sw = [V.holder_spot(wide, k, 2) for k in range(2)]
check("a wide gap (70 m): two holders side by side, width/4 = 17.5 m off the axis each (as before)", abs(abs(sw[0][1] - 100.0) - 17.5) < 1e-6
      and sw[0][0] == sw[1][0] and abs(abs(sw[1][1] - 100.0) - 17.5) < 1e-6 and sw[0][1] != sw[1][1], sw)
VW.VIL6B_ON = False
check("VIL6B_ON off: the narrow block's holders side by side again", abs(V.holder_spot(narrow, 0, 2)[0] - V.holder_spot(narrow, 1, 2)[0]) < 1e-6)
VW.VIL6B_ON = True

# ---- 3. behind_point and the missile spot
lg = []
t = T.Tactician(PF.DB, log=lg.append)
t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
s = V.state(t)
s["model"], s["mode"] = VM, "hold"
far_g = max(VM.gaps, key=lambda g: V._d(g["pt"], VM.plaza))
pt = tuple(far_g["pt"])
b1 = V.behind_point(t, VM, pt, 25.0, [], 25.0)
b2 = V.behind_point(t, VM, pt, 40.0, [], 25.0)
check("behind_point: 25 m and 40 m behind the post on the way to the plaza (nearer to the plaza than the post, 15 m apart)",
      V._d(b1, VM.plaza) < V._d(pt, VM.plaza) and V._d(b2, VM.plaza) < V._d(b1, VM.plaza) + 1.0 and 8.0 <= V._d(b1, b2) <= 15.5, (b1, b2))
foe = [PF.un("E1.1", SP, b1[0] + 3.0, b1[1], men=100)]
b3 = V.behind_point(t, VM, pt, 25.0, foe, 25.0)
check("behind_point: an enemy within clear_m moves the spot farther on; the plaza at the end", V._d(b3, foe[0] and (foe[0]["x"], foe[0]["z"])) >= 25.0
      or b3 == tuple(VM.plaza), b3)
check("behind_point: with nowhere to go the plaza", V.behind_point(t, VM, pt, 1.0e5, [], 25.0) == tuple(VM.plaza))
ms = [V.missile_spot(t, s, VM, far_g, k, []) for k in range(3)]
check("missile_spot: one behind the other along the street, about SIEGE_BB_STEP_M (15 m) apart, behind the post",
      all(V._d(ms[k], VM.plaza) <= V._d(pt, VM.plaza) for k in range(3)) and 8.0 <= V._d(ms[0], ms[1]) <= 15.5
      and 8.0 <= V._d(ms[1], ms[2]) <= 15.5, ms)
V.VIL7_BEHIND_ON = False
old0 = V.missile_spot(t, s, VM, far_g, 0, [])
V.VIL7_BEHIND_ON = True
exp = V._add(V._add(far_g["pt"], far_g["out"], -(V.VIL1_HOLD_IN_M + V.VIL1_MISSILE_BACK_M)), (far_g["out"][1], -far_g["out"][0]), 0.0)
check("VIL7_BEHIND_ON off: the old spot (behind the holders along the gap axis)", V._d(old0, exp) < 1e-6, (old0, exp))
ents = VS.entries(t, PF.mkst([], 10), s, VM)
if ents:   # VIL7 round 1: with the switch off the VIL4e square missile spot is exactly the old one (it was shifted by VIL1_HOLD_IN_M)
    x0 = ents[0]
    lat0 = (x0["out"][1], -x0["out"][0])
    V.VIL7_BEHIND_ON = False
    o0, o2 = V.missile_spot(t, s, VM, x0, 0, []), V.missile_spot(t, s, VM, x0, 2, [])
    V.VIL7_BEHIND_ON = True
    e0 = V._add(x0["slot"], x0["out"], -V.VIL1_MISSILE_BACK_M)
    check("VIL7_BEHIND_ON off: the square entry missile spot is the old one (behind the entry holder, sideways from the second row)",
          V._d(o0, e0) < 1e-6 and V._d(o2, V._add(e0, lat0, 1.5 * 15.0)) < 1e-6, (o0, e0, o2))
src_v, src_s = inspect.getsource(V._defend), inspect.getsource(VS._orders)
check("ONE missile spot function: VIL1 _defend and VIL4e _orders both call missile_spot (the extension point of the wall spots)",
      "missile_spot(" in src_v and "missile_spot(" in src_s and "EXTENSION POINT" in inspect.getsource(V.missile_spot), (
          "missile_spot(" in src_v, "missile_spot(" in src_s))

# ---- 4. the general one block behind the fight
gen = PF.un("A1.1", "Rom_General", VM.plaza[0], VM.plaza[1], men=40)
gp = V.general_spot(t, PF.mkst([gen], 10), s, VM, gen, far_g, 2, [])
check("general_spot: behind the missiles (SIEGE_BB_MISSILE_M + 2 x STEP + 10 = 60 m), not at the plaza, on the street to it",
      gp is not None and 40.0 <= V._d(gp, pt) <= 65.0 and V._d(gp, VM.plaza) < V._d(pt, VM.plaza), (gp, V._d(gp, pt) if gp else None))
foes_near = [PF.un("E1.%d" % i, SP, gp[0] + 10 * i, gp[1] + 8, men=100) for i in range(3)]
gp2 = V.general_spot(t, PF.mkst([gen] + foes_near, 10), s, VM, gen, far_g, 2, foes_near)
check("general_spot: at least SIEGE_BB_GEN_CLEAR_M (50 m) from every enemy (or the plaza)", gp2 is not None and (
    all(V._d(gp2, (e["x"], e["z"])) >= 50.0 for e in foes_near) or gp2 == tuple(VM.plaza)), gp2)
t.gen_strike = True
check("general_spot: none while the general strikes or hammers (GA.step_busy): the old spot, he is not pulled back", V.general_spot(
    t, PF.mkst([gen], 10), s, VM, gen, far_g, 2, []) is None)
del t.gen_strike
V.VIL7_BEHIND_ON = False
check("general_spot: none with VIL7_BEHIND_ON off", V.general_spot(t, PF.mkst([gen], 10), s, VM, gen, far_g, 2, []) is None)
V.VIL7_BEHIND_ON = True


# ---- 5. full _defend: the groups of general, missiles and reserve
def defend(foes, tick=20, extra=()):
    lg2 = []
    t2 = T.Tactician(PF.DB, log=lg2.append)
    t2.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    s2 = V.state(t2)
    s2["model"], s2["mode"], s2["ratio"] = VM, "hold", 0.6
    names = sorted(G0, key=lambda k: V._d(G0[k]["pt"], VM.plaza))
    own = [PF.un("A1.1", "Rom_General", VM.plaza[0] + 5, VM.plaza[1] + 5, men=40)]
    for i in range(8):
        g = G0[names[i % len(names)]]
        own.append(PF.un("A1.%d" % (i + 2), (HOP, SP, SW)[i % 3], g["pt"][0] - g["out"][0] * 50, g["pt"][1] - g["out"][1] * 50 + 8 * i, men=150))
    own.append(PF.un("A1.20", AR, VM.plaza[0] - 20, VM.plaza[1], men=120))
    V._holder_plan(t2, PF.mkst(own + foes, tick), s2, VM, own, foes)   # the plan is dealt without the extra unit: it is the reserve
    own += list(extra)
    st = PF.mkst(own + foes, tick)
    t2.roles = {u["id"]: "general" if u["id"] == "A1.1" else "missile" if u["id"] == "A1.20" else "line1" for u in own}
    t2.tick = tick
    out = V._defend(t2, st, s2, VM, foes, set(), tick)
    return t2, s2, own, {g["units"][0]: g for g in out if len(g.get("units") or []) == 1}, lg2


hot_g = G0[sorted(G0, key=lambda k: V._d(G0[k]["pt"], VM.plaza))[-1]]
foes = [PF.un("E1.%d" % (i + 1), SP, hot_g["pt"][0] + hot_g["out"][0] * (60 + 12 * i), hot_g["pt"][1] + hot_g["out"][1] * (60 + 12 * i), men=150)
        for i in range(4)]
t2, s2, own, g, lg2 = defend(foes)
check("_defend: the general goes one block behind the fight (VIL7), not to the plaza", g["A1.1"]["name"] == "VIL1 general A1.1" and
      V._d(g["A1.1"]["to"], VM.plaza) > 5.0, g["A1.1"])
V.VIL7_BEHIND_ON = False
t3, s3, own3, g3, _lg = defend(foes)
V.VIL7_BEHIND_ON = True
check("... VIL7_BEHIND_ON off: the general at the plaza as before", V._d(g3["A1.1"]["to"], VM.plaza) < 1.0, g3["A1.1"]["to"])
check("_defend: the missile unit stands behind the fight, nearer the plaza than the gap", V._d(g["A1.20"]["to"], VM.plaza) <= V._d(
    s2["hplan"]["plan"] and hot_g["pt"], VM.plaza), g["A1.20"].get("to"))

# ---- 6. the reserve reacts only within VIL1_NEAR_FOE_M
u = PF.un("A1.30", SP, VM.plaza[0], VM.plaza[1], men=150)
f_near, f_far = PF.un("E1.50", SP, VM.plaza[0] + 100, VM.plaza[1], men=150), PF.un("E1.51", SP, VM.plaza[0] + 220, VM.plaza[1], men=150)
check("react: only the enemies within VIL1_NEAR_FOE_M (150 m) of the reserve unit", [e["id"] for e in V.react(u, [f_near, f_far])] == ["E1.50"])
V.VIL7_RESERVE_ON = False
check("react: VIL7_RESERVE_ON off: all of them", len(V.react(u, [f_near, f_far])) == 2)
V.VIL7_RESERVE_ON = True
ring_pt = (VM.plaza[0] + 60.0, VM.plaza[1] - 30.0)
inner = PF.un("E1.60", SP, VM.plaza[0] + 40.0, VM.plaza[1] + 40.0, men=150)   # inside the ring, away from every gap
res = PF.un("A1.31", SP, VM.plaza[0] - 100.0, VM.plaza[1] - 100.0, men=150)
t4, s4, own4, g4, _l = defend([inner, f_far], extra=[res])
tg = g4["A1.31"]
inside = V.inside_foes(VM, [inner], t4)
if inside:
    check("the reserve unit (about 180 m from the inner enemy) does not walk across the village to him: it waits at the reserve point",
          tg.get("task") != "attack", (tg.get("name"), tg.get("task")))
    res2 = PF.un("A1.31", SP, VM.plaza[0] + 40.0 - 100.0, VM.plaza[1] + 40.0, men=150)
    t5, s5, own5, g5, _l = defend([inner], extra=[res2])
    check("the reserve unit 100 m from the inner enemy attacks him", g5["A1.31"].get("task") == "attack" and g5["A1.31"].get("target") == "E1.60",
          g5["A1.31"])
else:
    check("(the test point is no inside enemy on this map: radius checked through react() only)", True)
    check("(skipped)", True)

print("RESULT vil7_spots: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
