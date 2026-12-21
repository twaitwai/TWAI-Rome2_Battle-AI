"""test_twai_mapgate_1415.py - VIL1 fix 15.12.: one gate to the village map (twai_mapgate), owner test 20261214_005304 battle 1.
Port village, the AI defends: VIL1 found no map (the main building is barbarian), VIL2f's movement pick then took a map of another
family, LND1 / LND1a used its type 19 landing lines and sent the ships to water points that are houses on the real battlefield.
A. battle 1 situation (pick "movement", map family roman, main building barbarian): the gate says None with the log line, LND1
   (defender) and LND1a (attacker) start no ship job, no beach line is read, SEA port and the last metre get no map, PORTDEF
   finds no beach gaps (its stand-back from ship range still works without a map).
B. battle 2 situation (the same real map roman_minor_port_b, sure "region", main building roman): the gate returns the model,
   the ships get their jobs and lines, spots, beach gaps, last metre model.
C. other rejected states: pick not sure, no map found, still loading; a model set directly (tests) counts as confirmed.
D. live proof (switch VIL1_MAP_SHIPS_ON, default OFF, pinned ON here): a ship standing in a house of the map for
   MAPGATE_SHIP_HITS ticks withdraws it for good, the landing jobs go back to the game AI once.
E. the source scan: no module reads the village model, the VIL1 state, its hint lines or the region memory past the gate.
Checks marked "off" must FAIL with VIL1_MAP_GATE_ON off (python twai_dev\\tests\\test_twai_mapgate_1415.py off).
Start: python twai_dev\\tests\\test_twai_mapgate_1415.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import glob
import os
import re
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landatt as LA  # noqa: E402
import twai_landing as LND  # noqa: E402
import twai_lastm as LM  # noqa: E402
import twai_mapgate as MG  # noqa: E402
import twai_portdef as PD  # noqa: E402
import twai_seaport as SPT  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
_SHIPS_DEFAULT = MG.VIL1_MAP_SHIPS_ON
MODE = sys.argv[1] if len(sys.argv) > 1 else "on"
if MODE == "off":
    MG.VIL1_MAP_GATE_ON = False
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)
SHIP0 = {"A1.20": (486.0, 251.0), "A1.21": (476.0, 277.0)}   # battle 2 start spots (twai_dev/sessions/20261214_005304)
BARB = {"type": "settlement_unfortified", "main": "level1_rom_Barbarian"}
ROMAN = {"type": "settlement_unfortified", "main": "level1_rom_Roman"}

SPY = {"n": 0}
_real_beach_lines = LND.beach_lines


def _spy(m, s=None):
    SPY["n"] += 1
    return _real_beach_lines(m, s)


LND.beach_lines = _spy


def vun(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


def scene(ai, load, vil2d=None, model=VM, ticks=8, ships=None, few=False):
    """A full Tactician with the village state of one battle. load = the VIL1 loader result (None: a model set directly)."""
    SPY["n"] = 0
    n_own = 1 if (ai == "attacker" and few) else 5
    own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + (-250 if ai == "attacker" else 20), "inf")
           for i in range(n_own)]
    sh = [vun(k, "3c_Aux_Archers", p[0], p[1], "ship") for k, p in (ships or SHIP0).items()]
    if ai == "attacker":
        his = [vun("E1.%d" % (i + 2), "Rom_Hastati", PZ[0] - 60 + 25 * i, PZ[1] + 10.0, "inf") for i in range(6)]
    else:
        his = [vun("E1.%d" % (i + 2), "Rom_Hastati", 20.0 + 25 * i, 120.0 + 15 * (i % 2), "inf") for i in range(6)]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = ((PZ[0], PZ[1] - 250), PZ) if ai == "attacker" else (PZ, (PZ[0], PZ[1] + 300.0))
    t.plan = {"intent": "Default plan.", "posture": "attack" if ai == "attacker" else "defend"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": ai, "battle_type": "settlement_unfortified"}
    t.gabil.avail, t.gabil.known = {}, True
    s = V.state(t)
    s["model"] = model
    if load is not None:
        s["load"] = dict(load, model=model, n=28, text="test")
    if vil2d is not None:
        s["vil2d"] = vil2d
    t.roles = {u["id"]: "line1" for u in own}
    units = own + sh + his
    for k in range(1, ticks + 1):
        t.step(PF.mkst(units, k), {})
    return t, lg, units


def gate_lines(lg):
    return [x for x in lg if x.startswith("VIL1 map gate:")]


def ship_lines(lg):
    return [x for x in lg if x.startswith("LND1: ship") or x.startswith("LND1a: few") or x.startswith("LND1a: harbour")]


# ------------------------------------------------------------------ A. battle 1: movement pick of another family
tA, lgA, _u = scene("defender", {"sure": "movement"}, BARB)
check("A1 defender, pick 'movement' of a roman map, main building barbarian: the gate returns None",
      MG.confirmed_model(tA, "test") is None, gate_lines(lgA))
check("A2 off: LND1 starts no ship job and logs no beach choice (the game AI keeps the ships)",
      not tA.ship_hand and not ship_lines(lgA), (tA.ship_hand, ship_lines(lgA)[:2]))
check("A3 off: no type 19 line was read by any consumer", SPY["n"] == 0, SPY["n"])
check("A4 off: one log line names the reason and the consumer, once per battle and consumer",
      len([x for x in gate_lines(lgA) if "LND1 runs without map data" in x]) == 1
      and any("is a roman map, the main building of the battle setup is barbarian" in x for x in gate_lines(lgA)), gate_lines(lgA))
check("A5 the log line has the agreed shape",
      all(re.match(r"VIL1 map gate: no confirmed village map \(.+\): .+ runs without map data$", x) for x in gate_lines(lgA))
      and bool(gate_lines(lgA)), gate_lines(lgA))
tA2, lgA2, _u = scene("attacker", {"sure": "movement"}, BARB, few=True)
check("A6 off: attacker (LND1a few): no landing job, no LND1a place or few line", not tA2.ship_hand and not ship_lines(lgA2),
      (tA2.ship_hand, ship_lines(lgA2)[:2]))
check("A7 off: attacker reads no beach line", SPY["n"] == 0, SPY["n"])
check("A8 off: SEA port gets no harbour spots, LND1a keeps no slots, the last metre has no map",
      SPT.spots(tA2, SPT.state(tA2), 100) == [] and LA.state(tA2).get("slots") is None and LM.model(tA2) is None,
      (SPT.spots(tA2, SPT.state(tA2), 100), LA.state(tA2).get("slots")))

# PORTDEF: beach gaps need the map, the stand-back from ship range does not
tP, lgP, _u = scene("defender", {"sure": "movement"}, BARB, ticks=1)
ev = vun("E1.30", "3c_Aux_Archers", PZ[0], PZ[1] - 100, "ship")   # 140 m from the slot, his reach 182 m
stP = PF.mkst([ev, vun("A1.2", "Rom_Hastati", PZ[0], PZ[1] + 40, "inf")], 2)
PD.prepare(tP, stP, VM)
check("A9 off: PORTDEF finds no beach gaps without a confirmed map", not PD._mem(tP)["beach_gaps"], PD._mem(tP)["beach_gaps"])
grp = [{"name": "g", "units": ["A1.2"], "task": "move", "to": [PZ[0], PZ[1] + 40], "positions": [{"unit": "A1.2", "x": PZ[0],
                                                                                              "z": PZ[1] + 40}]}]
PD.apply(tP, stP, VM, grp)
check("A10 PORTDEF stand-back from the ship's reach still works without a map (away from the ship)",
      grp[0]["to"][1] > PZ[1] + 40 + 20.0, grp[0]["to"])

# the very map of battle 1 (VIL2f movement pick greek_minor_port_c, main building barbarian)
WRONG = V.load(PF.KARTEN, *[x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("greek_minor_port_c")][0])
tW, lgW, _u = scene("defender", {"sure": "movement"}, BARB, model=WRONG, ticks=4)
check("A11 battle 1 itself: greek_minor_port_c picked 'movement' with a barbarian main building: no job, no line, gate line",
      MG.confirmed_model(tW, "test") is None and not tW.ship_hand and SPY["n"] == 0
      and any("is a greek map, the main building of the battle setup is barbarian" in x for x in gate_lines(lgW)), gate_lines(lgW))
# battle 1 logged "LND1a: harbour: 13 landing places" for a DEFENDER: that line comes from twai_seaport.spots (SEA port, "the
# defender is weaker: the ships land") through twai_landatt._slots, not from LND1a's attacker rules
check("A12 battle 1 itself: SEA port gets no harbour spots from the wrong map and no 'LND1a: harbour' line is logged",
      SPT.spots(tW, SPT.state(tW), 100) == [] and LA.state(tW).get("slots") is None
      and not [x for x in lgW if x.startswith("LND1a: harbour")], [x for x in lgW if "LND1a" in x][:2])

# ------------------------------------------------------------------ B. battle 2: the confirmed map
tB, lgB, _u = scene("defender", {"sure": "region"}, ROMAN)
check("B1 sure 'region', roman map, main building roman: the gate returns the model", MG.confirmed_model(tB, "test") is VM)
check("B2 LND1 gives the ships their landing jobs", bool(tB.ship_hand) and any(x.startswith("LND1: ship") for x in lgB),
      (tB.ship_hand, lgB[-3:]))
check("B3 the type 19 lines are read and no gate line is logged", SPY["n"] > 0 and not gate_lines(lgB), (SPY["n"], gate_lines(lgB)))
tB2, lgB2, _u = scene("attacker", {"sure": "region"}, ROMAN, few=True)
check("B4 attacker: LND1a few lands at once on the confirmed map", any(x.startswith("LND1a: few") for x in lgB2)
      and bool(tB2.ship_hand), [x for x in lgB2 if "LND1a" in x][:2])
check("B5 SEA port spots and the last metre model come from the confirmed map",
      bool(SPT.spots(tB2, SPT.state(tB2), 100)) and LM.model(tB2) is VM, SPT.spots(tB2, SPT.state(tB2), 100))
PD.prepare(tB, stP, VM)
check("B6 PORTDEF beach gaps on the confirmed map", bool(PD._mem(tB)["beach_gaps"]), PD._mem(tB)["beach_gaps"])
tB3, _l, _u = scene("defender", None, ticks=1)
check("B7 a model set directly (no loader result, as the older tests do) counts as confirmed",
      MG.confirmed_model(tB3, "test") is VM)
tB4, _l, _u = scene("defender", {"sure": "deployment"}, {"type": "settlement_unfortified", "main": "level1_rom_Hellenistic"},
                    ticks=1)
check("B8 a sure pick of a roman map with a hellenistic main building (greek|egyptian maps) is refused",
      MG.confirmed_model(tB4, "test") is None)
tB5, _l, _u = scene("defender", {"sure": "deployment"}, {"type": "settlement_unfortified", "main": "level1_unknown_x"}, ticks=1)
check("B9 a main building without a map family leaves the sure pick alone", MG.confirmed_model(tB5, "test") is VM)

# ------------------------------------------------------------------ C. other rejected states
tC, lgC, _u = scene("defender", {"sure": None}, ROMAN, ticks=1)
check("C1 a pick that is not sure (best candidate) is not returned", MG.confirmed_model(tC, "LND1") is None)
check("C2 ... and the log line says so", any("VIL1 is not sure of it" in x for x in lgC), gate_lines(lgC))
tC2, lgC2, _u = scene("defender", {"sure": None}, ROMAN, model=None, ticks=1)
tC2.__dict__["_vil1"]["load"]["model"] = None
MG.confirmed_model(tC2, "LND1")
check("C3 VIL1 found no map: None and the log line", MG.confirmed_model(tC2, "test") is None
      and any("VIL1 found no village map" in x for x in lgC2), gate_lines(lgC2))
tC3, lgC3, _u = scene("defender", None, ROMAN, model=None, ticks=1)
check("C4 map still loading (no loader result): None and no log line", MG.confirmed_model(tC3, "LND1") is None
      and not gate_lines(lgC3), gate_lines(lgC3))
# the rejected region memory: choose() with a remembered map of another family returns no model, so nothing to confirm
import tempfile  # noqa: E402
mem = os.path.join(tempfile.mkdtemp(), "_villages.json")
V.remember(mem, "emp_test", VM)
r = V.choose([VM], [(PZ[0], PZ[1] + 20)] * 3, [(PZ[0] + 400, PZ[1] + 400)] * 3, "emp_test", mem, None, "barbarian")
check("C5 the region memory of another family is not taken by choose (VIL2e)", r.get("sure") != "region", r.get("sure"))

# ------------------------------------------------------------------ D. ships inside houses
MG.VIL1_MAP_SHIPS_ON = True   # pinned ON for the D block (the switch is OFF by default)
hp = None
for h in VM.houses:
    pts = h[4]
    c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    if VM.in_house(*c):
        hp = c
        break
tD, lgD, _u = scene("defender", {"sure": "region"}, ROMAN, ticks=1, ships={"A1.20": (486.0, 251.0)})
tD.ship_hand["A1.20"] = {"stage": "sail", "t": 0, "q": (0.0, 0.0), "off": (1.0, 1.0), "land": (2.0, 2.0), "p0": (3.0, 3.0),
                         "chk": 0, "pc": (3.0, 3.0), "n": 0, "far": 0.0, "up": 0}
check("D0 fixture: a house point of the map", hp is not None)


def stp(tick, p):
    return PF.mkst([vun("A1.20", "3c_Aux_Archers", p[0], p[1], "ship")], tick)


for k in range(20, 20 + MG.MAPGATE_SHIP_HITS - 1):
    MG.confirmed_model(tD, "LND1", stp(k, hp))
check("D1 off: a ship in a house for fewer ticks than MAPGATE_SHIP_HITS does not withdraw the map",
      MG.confirmed_model(tD, "LND1", stp(19, (486.0, 251.0))) is VM)
for k in range(30, 30 + MG.MAPGATE_SHIP_HITS):
    r = MG.confirmed_model(tD, "LND1", stp(k, hp))
check("D2 off: a ship in a house for MAPGATE_SHIP_HITS ticks withdraws the map", r is None, r)
check("D3 off: the log line names the ship, the map and the point",
      any("ship A1.20 stands inside a house of the map roman_minor_port_b" in x for x in gate_lines(lgD)), gate_lines(lgD))
check("D4 off: the landing job went back to the game AI once (release line, stage game, log)",
      "o=A1.20,release" in tD.extra_lines and tD.ship_hand["A1.20"]["stage"] == "game" and "A1.20" in tD.hands_off
      and len([x for x in lgD if "handed back to the game AI" in x]) == 1, (tD.extra_lines, tD.ship_hand))
check("D5 off: sticky, the map stays withdrawn when the ship leaves the houses",
      MG.confirmed_model(tD, "LND1", stp(60, (486.0, 251.0))) is None)
MG.VIL1_MAP_SHIPS_ON = False
tD2, lgD2, _u = scene("defender", {"sure": "region"}, ROMAN, ticks=1, ships={"A1.20": (486.0, 251.0)})
for k in range(20, 30):
    r2 = MG.confirmed_model(tD2, "LND1", stp(k, hp))
check("D6 VIL1_MAP_SHIPS_ON off: ships in houses withdraw nothing", r2 is VM)
check("D6b the shipped default of VIL1_MAP_SHIPS_ON is ON (owner 15.12.)", _SHIPS_DEFAULT is True, _SHIPS_DEFAULT)
MG.VIL1_MAP_SHIPS_ON = True
# the real ship tracks of 20261214_005304: battle 2 (confirmed map) never inside a house, battle 1 tracks cross houses on every
# other map
import csv  # noqa: E402
rows2 = rows1 = None
for cand in (os.path.join(_twaipath.DEV, "sessions", "20261214_005304"),):
    if os.path.exists(os.path.join(cand, "ships_b2.csv")):
        rows2 = list(csv.DictReader(open(os.path.join(cand, "ships_b2.csv"))))
        rows1 = list(csv.DictReader(open(os.path.join(cand, "ships_b1.csv"))))
if rows2:
    check("D7 real tracks: battle 2 ships never stand in a house of its confirmed map (%d samples)" % len(rows2),
          not any(VM.in_house(float(r["x"]), float(r["z"])) for r in rows2))
    wrong = WRONG
    check("D8 real tracks: battle 1 ships stand in houses of the map the movement pick took (greek_minor_port_c)",
          sum(1 for r in rows1 if wrong.in_house(float(r["x"]), float(r["z"]))) >= 10)
else:
    print("SKIP  D7 D8 (session data of 20261214_005304 not present)")

# ------------------------------------------------------------------ E. the source scan
CODE = _twaipath.MOD_CODE
SRC = {os.path.basename(f)[:-3]: open(f, encoding="utf-8", errors="replace").read() for f in glob.glob(os.path.join(CODE, "twai_*.py"))}
STATE_RE = re.compile(r"(?:\bV|_V\(\)|\bVIL|twai_village)\.state\(")
VMODEL_RE = re.compile(r"(?:\bV|_V\(\)|\bVIL|twai_village)\.(?:model|load|choose|recall|remember|minor_maps)\(|\bV\._MODELS|_villages\.json|VIL1B_FILE")
VIL1_RE = re.compile(r"[\"']_vil1[\"']")
HINT_RE = re.compile(r"\bhint_lines\b")
VREPLAN_RE = re.compile(r"\bvil_model\(|twai_vilreplan\.vil_model|\bVRP\.")
VCITY_RE = re.compile(r"\bimport twai_vilcity\b|twai_vilcity\.(?:model|view|scope)\(|\bVC\.(?:model|view|scope|holds)\(")
BEACH_RE = re.compile(r"(?<![\w.])beach_lines\(|\bL\.beach_lines\(|\bLND\.beach_lines\(")
# who may read what, and why (a new module is not on a list: add it here only after it asks twai_mapgate)
ALLOW_STATE = {"twai_mapgate": "the gate", "twai_firesortie": "UF3f: the sortie puts VIL1 in its field mode and back", "twai_village": "VIL1 itself (its state and model)",
               "twai_vilcity": "VIL1 family: lends the model to the city modules of the ground fight",
               "twai_vildef": "VIL1 family: ground defence (gap holders, reserve)",
               "twai_vilreplan": "VIL1 family: ground plan",
               "twai_localevent": "LR1 fix 15.12.: reads the VIL4d mode and drops the attack plan (twai_vilfill.replan), no model",
               "twai_lrkinds": "LR1 fix 15.12. b: deals the holder plan of the village defence anew (state s[hplan] and its gaps), after the gate: only events of a battle that runs"}
ALLOW_VMODEL = {"twai_mapgate": "the gate", "twai_village": "VIL1 itself", "twai_vilheight": "VIL2g, a VIL1 step",
                "twai_vilmove": "VIL2f, a VIL1 step", "twai_vilrecheck": "VIL2i, a VIL1 step",
                "twai_vilreplan": "VIL1 family: ground plan", "twai_fort": "encampment model (FortModel), no settlement map pick",
                "twai_vilbrief": "VIL1 family: Claude's village text", "twai_phaloff": "VIL1 family: phalanx off in the streets",
                "twai_vil5": "VIL1 family: street route", "twai_route": "street knots of the ground fight"}
ALLOW_VIL1 = {"twai_village": "VIL1 itself", "twai_vilseal": "VIL8: VIL1 gap widths", "twai_route": "street net of the ground fight", "twai_vilattr": "VIL1 family",
              "twai_vilpush": "VIL1 family",
              "twai_vilthreat": "VIL6 family: the holder plan of the VIL1 state", "twai_vilway": "VIL6b family: the VIL1 state for the street blocks"}
ALLOW_HINT = {"twai_village": "builds the village hint lines", "twai_stadt": "builds the city hint lines",
              "twai_landing": "beach_lines of the model its callers got from the gate",
              "twai_tactics": "walled city (tac.city) beach and wall lines, no village", "twai_siege": "walled city lines, no village",
              "twai_vilhigh": "VILH1: a private shim of the village wall_lines for free_wall_spot, the model hint_lines stay empty"}
ALLOW_BEACH = {"twai_landing": "the pick", "twai_landatt": "LND1a places", "twai_lastm": "last metre", "twai_portdef": "beach gaps"}
ALLOW_VREPLAN = {"twai_vilreplan": "VIL1 family: the late map pick helper", "twai_phaloff": "VIL1 family: phalanx off in the streets",
                 "twai_vilbrief": "VIL1 family: Claude's village text",
                 "twai_general2": "VIL2h: the start plan again for a map found late (VRP.step)"}
# VIL1 family: the city modules that run the village defence through twai_vilcity.scope (they lend the model as tac.city for one
# call). None of them reaches a landing module: checked 15.12. by grep (no import of twai_landing, twai_landatt, twai_lastm)
ALLOW_VCITY = {"twai_vilcity": "the lender", "twai_blockhold": "SB1 village", "twai_citycmd": "CTY1 village",
               "twai_vilthreat": "VIL7 middle line: Z13z9 fallback_line on the village, no landing module",
               "twai_citycounter": "CTY1b village", "twai_cmdroute": "VIL3 route", "twai_cavdefence": "village cavalry defence",
               "twai_tactics": "hook VCY.finish after LND.groups: the scopes run SN3a, RG1, SN5a and CTY1, no landing module"}
CONSUMERS = ("twai_landing", "twai_landatt", "twai_lastm", "twai_seaport", "twai_portdef")


def offenders(rx, allow):
    return sorted(n for n, s in SRC.items() if rx.search(s) and n not in allow)


check("E1 no module reads the village state (V.state) except the gate and the VIL1 family", not offenders(STATE_RE, ALLOW_STATE),
      offenders(STATE_RE, ALLOW_STATE))
check("E2 no module loads, picks or recalls a village model (V.model / load / choose / recall, the region memory file) except "
      "the gate and VIL1", not offenders(VMODEL_RE, ALLOW_VMODEL), offenders(VMODEL_RE, ALLOW_VMODEL))
check("E3 no module opens tac._vil1 except VIL1 and its family", not offenders(VIL1_RE, ALLOW_VIL1), offenders(VIL1_RE, ALLOW_VIL1))
check("E4 no module reads hint_lines (hint types 19 and 36) except the builders, the beach_lines of twai_landing and the walled "
      "city code", not offenders(HINT_RE, ALLOW_HINT), offenders(HINT_RE, ALLOW_HINT))
check("E5 beach_lines is called only by the landing modules", not offenders(BEACH_RE, ALLOW_BEACH), offenders(BEACH_RE, ALLOW_BEACH))
check("E6 every landing consumer imports the gate and the village state is never read by them",
      all("twai_mapgate" in SRC[n] for n in CONSUMERS) and not [n for n in CONSUMERS if STATE_RE.search(SRC[n])],
      [n for n in CONSUMERS if "twai_mapgate" not in SRC[n] or STATE_RE.search(SRC[n])])
check("E6b no module takes the village model through twai_vilreplan.vil_model except the VIL1 family",
      not offenders(VREPLAN_RE, ALLOW_VREPLAN), offenders(VREPLAN_RE, ALLOW_VREPLAN))
check("E6c no module lends the village as tac.city through twai_vilcity except the city modules of the village defence, and "
      "none of those imports a landing module", not offenders(VCITY_RE, ALLOW_VCITY)
      and not [n for n in ALLOW_VCITY if n != "twai_tactics" and re.search(r"import twai_(?:landing|landatt|lastm|seaport|portdef)\b", SRC.get(n, ""))],
      (offenders(VCITY_RE, ALLOW_VCITY), [n for n in ALLOW_VCITY if n != "twai_tactics" and re.search(r"import twai_(?:landing|landatt|lastm|seaport|portdef)\b", SRC.get(n, ""))]))
check("E7 the scan sees the old bypass (control: the pre-fix forms match the regexes)",
      bool(STATE_RE.search('m = V.state(tac).get("model")')) and bool(VMODEL_RE.search("ld = V.choose(models")))

# ------------------------------------------------------------------ the end
LND.beach_lines = _real_beach_lines
print("RESULT mapgate_1415: %s" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
sys.exit(len(fails))
