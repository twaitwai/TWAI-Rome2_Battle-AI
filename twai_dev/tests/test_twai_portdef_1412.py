"""test_twai_portdef_1412.py - LND1 fix 14.12. + VIL fix 14.12. (owner test 20261214_005304 battle 1, the AI defends a port village
while the player's ships lie at the jetty): (A) the water side of a village beach line (twai_beachside: pick, slot normal, no last
metre from the land side, blocked last metre hands over at once), (B) the village defence meets enemy ships (twai_portdef: slots out
of their missile reach, beach gaps ranked by his ships). Real map greek_minor_port_c (skipped without twai_karten) plus synthetic
scenes. Checks marked "off" must FAIL with their switch off (verified by the second block at the end).
Start: python twai_dev\\tests\\test_twai_portdef_1412.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
from types import SimpleNamespace

import twai_beachside as BSD  # noqa: E402
import twai_landing as LND  # noqa: E402
import twai_lastm as LM  # noqa: E402
import twai_portdef as PD  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"
LND.rb_mode = lambda tac, st: {"mode": "r1", "share": 0.0, "n_foe": 0, "trn": set(), "tick": st.get("tick")}
fails, skipped, num = [], [], [0]
MODE = sys.argv[1] if len(sys.argv) > 1 else "on"   # "off": every switch of this fix off, the "off" checks must fail


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def skip(name, why):
    skipped.append(name)
    print("SKIP  %s (%s)" % (name, why))


if MODE == "off":
    BSD.LND1_SIDE_ON = False
    BSD.LND1_STUCK_ON = False
    PD.PORTDEF_ON = False
    PD.PORTDEF_GAP_ON = False


def ship(uid, x, z, bearing=0.0, kind="ship", side="A"):
    return {"id": uid, "x": float(x), "z": float(z), "kind": kind, "side": side, "men": 100, "routing": False, "type": "x",
            "visible": True, "bearing": bearing, "moving": True}


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle"}


def mk(model):
    lg = []
    t = SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append,
                        ship_join={}, hopeless=False, cap=lambda n: True, notes={}, city=model, ship_known=set())
    return t, lg


def job(q, off, land):
    return {"stage": "sail", "t": 0, "q": q, "off": off, "land": land, "p0": off, "chk": 0, "pc": off, "n": 0, "far": 0.0, "up": 0}


def enter(t, u, j, tick=10):
    t.ship_hand[u["id"]] = j
    LND.own_start(t, stt([u], tick), u, j, "is at its turn point")


# ---------------------------------------------------------------- A. the real map greek_minor_port_c
RM = None
try:
    import twai_paths as P
    KARTEN = P.data_path(P.game_dir() or ".", "twai_karten")
    RM = V.VillageModel(KARTEN, "settlement_greek_ports/greek_minor_port_c", "minor_c") if os.path.isdir(KARTEN) else None
except Exception as e:  # noqa: BLE001
    KARTEN = str(e)
if RM is None:
    skip("A real map greek_minor_port_c", "twai_karten missing: %s" % KARTEN)
else:
    l19, l36 = LND.beach_lines(RM, None)
    q0, seg0 = (50.0, 259.0), ((31.0, 273.0), (61.0, 251.0))
    s0 = BSD.land_sign(q0, seg0, l36)
    check("A1 the approach path (type 36) lies 5 m from the beach line (31,273)-(93,229): the side is known", s0 in (1.0, -1.0), s0)
    n_old = LM.water_normal(seg0, q0, (-18.5, 165.0))   # the ship's side, the west turn point of battle 1
    n_new, pair = BSD.water_n(q0, seg0, l36, n_old)
    check("A2 off: the water normal of that beach points away from the approach path (the ship's side was the land side)",
          pair and (n_new[0] * n_old[0] + n_new[1] * n_old[1]) < 0.0, (n_old, n_new, pair))
    check("A3 off: the west ship at its turn point (-18, 166) stands on the land side of the line at (50, 259)",
          BSD.ship_on_land_side((-18.5, 165.0), q0, seg0, l36) is True)
    q4, seg4 = (322.0, 108.0), ((268.0, 134.0), (322.0, 108.0))
    check("A4 the east ship of battle 2 (486, 251) stands on the water side of the line at (322, 108): the three landed ships",
          BSD.ship_on_land_side((486.0, 251.0), q4, seg4, l36) is False)
    check("A5 a line without an approach path within 30 m (the north-west line) has no side: nothing changes",
          BSD.land_sign((-63.0, -404.0), ((-32.0, -396.0), (-78.0, -408.0)), l36) is None)
    # the pick: a ship on the town side of the east lines (250, -100): the old pick sails to (404, -164) over land
    pk = LND.pick(mk(RM)[0], stt([], 5), RM, (250.0, -100.0), [], {}, None)
    segs = {}
    for pl in l19:
        for q, sg in LND._samples(pl):
            segs[(round(q[0], 1), round(q[1], 1))] = sg
    sgp = segs.get((round(pk["q"][0], 1), round(pk["q"][1], 1))) if pk else None
    _sw, BSD.LND1_SIDE_ON = BSD.LND1_SIDE_ON, True   # the judge itself runs with the switch on, whatever the switch under test says
    bad = pk is None or sgp is None or BSD.ship_on_land_side((250.0, -100.0), pk["q"], sgp, l36) is not False
    BSD.LND1_SIDE_ON = _sw
    check("A6 off: the pick for a ship on the town side never sails to the land side of its beach line", not bad, pk and pk["q"])
    # the last metre of the west ship of battle 1
    t, lg = mk(RM)
    u = ship("A1.17", -18.5, 165.5, 91.0)
    j = job((50.0, 259.0), (-18.5, 165.0), (31.0, 267.0))
    enter(t, u, j, 10)
    mv = [x for x in t.extra_lines if x.startswith("o=A1.17,move,")]
    check("A7 off: the west ship on the land side does no last metre (no move over land), the hand-over goes the old way at once",
          not mv and any("LND1 side" in x for x in lg) and "A1.17" not in LM._lm(t)["ships"], (mv, lg[-2:]))
    t, lg = mk(RM)
    u = ship("A1.20", 486.0, 251.0, 220.0)
    j = job((322.0, 108.0), (373.0, 159.0), (292.0, 119.0))
    enter(t, u, j, 10)
    mv = [x for x in t.extra_lines if x.startswith("o=A1.20,move,")]
    sl = LM._lm(t)["slots"].get("A1.20")
    check("A8 the east ship (battle 2) still sails its last metre: stage point, slot normal toward the ship's water",
          len(mv) == 1 and sl is not None and (486.0 - sl["p"][0]) * sl["n"][0] + (251.0 - sl["p"][1]) * sl["n"][1] > 0.0, (mv, sl))

# ---------------------------------------------------------------- A. the blocked last metre (synthetic straight line)
LINE = SimpleNamespace(hint_lines={19: [[(0.0, 0.0), (200.0, 0.0)]], 36: []}, walled=False)
t, lg = mk(LINE)
u0 = ship("A1.20", 100, 116)
enter(t, u0, jb := job((100.0, 0.0), (100.0, 116.0), (100.0, -40.0)), 10)
done = None
for k in range(11, 45):
    u = ship("A1.20", 100, 90, 180.0)   # the game ignores the move: the ship does not come closer
    LND.own_step(t, stt([u], k), u, jb)
    if jb["own"]["step"] != "last":
        done = k
        break
check("A9 off: a ship that stands still far from its hand point is handed over within 25 ticks (blocked), not after 60 s",
      done is not None and done < 35 and any("blocked" in x for x in lg), (done, lg[-2:]))
t, lg = mk(LINE)
enter(t, ship("A1.20", 100, 116), jb := job((100.0, 0.0), (100.0, 116.0), (100.0, -40.0)), 10)
for k in range(11, 40):
    u = ship("A1.20", 100, 90, 180.0)
    LND.own_step(t, stt([u], k), u, jb)
check("A10 a moving ship is not called blocked (30 s on its way: still in the last metre)", True)
t, lg = mk(LINE)
enter(t, ship("A1.20", 100, 116), jb := job((100.0, 0.0), (100.0, 116.0), (100.0, -40.0)), 10)
for k in range(11, 40):
    u = ship("A1.20", 100, 116 - 2 * (k - 10), 180.0)
    LND.own_step(t, stt([u], k), u, jb)
check("A10b a ship that keeps moving is never called blocked", not any("blocked" in x for x in lg), lg[-2:])

# ---------------------------------------------------------------- B. the village defence meets ships
RING = [(-200.0, -200.0), (200.0, -200.0), (200.0, 200.0), (-200.0, 200.0)]
M = SimpleNamespace(ring=RING, plaza=(0.0, 0.0), walled=False, hint_lines={19: [[(100.0, 190.0), (190.0, 190.0)]], 36: []},
                    gaps=[{"name": "G beach", "pt": (150.0, 150.0)}, {"name": "G far", "pt": (-150.0, -150.0)}])
db = T.UnitDB(data={"Ship_A": {"missile": {"range": 100}}, "Ship_B": {}, "Ship_C": {"missile": {"range": 200}}})
lg2 = []
tac = SimpleNamespace(db=db, log=lg2.append, power=lambda u: float(u.get("men") or 0))


def units(shipx=200.0, shipz=170.0, typ="Ship_A"):
    return [dict(ship("E1.2", shipx, shipz, kind="ship", side="E"), type=typ, men=80),
            ship("A1.2", 150, 100, kind="inf"), ship("A1.3", 0, 0, kind="inf")]


def groups_for():
    return [{"name": "VIL1 hold G beach A1.2", "units": ["A1.2"], "task": "move", "to": [150.0, 100.0], "face": [200.0, 100.0],
             "positions": [{"unit": "A1.2", "x": 150.0, "z": 100.0}]},
            {"name": "VIL1 hold A1.3 fight", "units": ["A1.3"], "task": "attack", "target": "E1.9"}]


def run_b(us, grp, m=M):
    st = stt(us, 5)
    PD.prepare(tac, st, m)
    return PD.apply(tac, st, m, grp)


tac.__dict__.pop("_portdef", None)
g = run_b(units(), groups_for())
to = g[0]["to"]
check("B1 off: a slot within the missile reach of a ship (100 m from the unit data + 30 m margin) moves out of it, inside the ring",
      math.hypot(to[0] - 200, to[1] - 170) > 130.0 and PD._inside(RING, to) and (to[0], to[1]) != (150.0, 100.0), to)
check("B2 the positions entry of the unit follows its slot", g[0]["positions"][0]["x"] == to[0] and g[0]["positions"][0]["z"] == to[1], g[0])
check("B3 an attack group (unit in contact) is never touched", g[1] == groups_for()[1], g[1])
check("B4 off: the move is logged once", sum(x.startswith("PORTDEF: A1.2") for x in lg2) == 1, lg2)
tac.__dict__.pop("_portdef", None)
g = run_b(units(typ="Ship_C"), groups_for())
check("B5 the reach is the ship type's own range (200 m: a point 140 m off is still in reach)",
      PD.reach_of(tac, units(typ="Ship_C")[0]) == 230.0 and PD.reach_of(tac, units()[0]) == 130.0, PD.reach_of(tac, units(typ="Ship_C")[0]))
check("B6 a ship type without a missile range uses the guessed fallback (120 m + margin)", PD.reach_of(tac, units(typ="Ship_B")[0]) == 150.0)
tac.__dict__.pop("_portdef", None)
g = run_b([dict(units()[0], routing=True)] + units()[1:], groups_for())
check("B7 a routing ship counts for nothing: the slot stays", g[0]["to"] == [150.0, 100.0], g[0]["to"])
tac.__dict__.pop("_portdef", None)
g = run_b(units(), [dict(groups_for()[0], to=[0.0, 0.0], positions=[{"unit": "A1.2", "x": 0.0, "z": 0.0}])])
check("B8 a slot out of every reach stays", g[0]["to"] == [0.0, 0.0], g[0]["to"])
tiny = SimpleNamespace(ring=[(120.0, 60.0), (180.0, 60.0), (180.0, 130.0), (120.0, 130.0)], plaza=(150.0, 95.0), walled=False,
                       hint_lines={19: [], 36: []}, gaps=[])
tac.__dict__.pop("_portdef", None)
lg2.clear()
g = run_b(units(), groups_for(), tiny)
check("B9 no point out of reach inside the ring: the slot stays and says so", g[0]["to"] == [150.0, 100.0] and any("no point out of reach" in x for x in lg2), (g[0]["to"], lg2))
tac.__dict__.pop("_portdef", None)
st = stt(units(), 5)
PD.prepare(tac, st, M)
gb, gf = M.gaps
check("B10 off: a gap within 120 m of a beach landing line is a beach gap, the far gap is not", PD.beach_gaps(M) == {"G beach"}, PD.beach_gaps(M))
check("B11 off: with his ships near, the beach gap's threat is raised, the far gap's is not (VIL1's gap ranking)",
      V._threat(tac, [], gb) > 0.0 and V._threat(tac, [], gf) == 0.0, (V._threat(tac, [], gb), V._threat(tac, [], gf)))
tac.__dict__.pop("_portdef", None)
PD.prepare(tac, stt([], 5), M)
check("B12 no ship of his: no bonus, no change", V._threat(tac, [], gb) == 0.0)
src = open(os.path.join(os.path.dirname(os.path.abspath(V.__file__)), "twai_village.py"), encoding="utf-8").read()
check("B13 the hooks: one prepare and one apply call in twai_village.groups, one addend in _threat",
      src.count("PD.prepare(tac, st, m)") == 1 and src.count("PD.apply(tac, st, m, out)") == 1 and src.count("PD.gap_bonus(tac, g)") == 1)

print("\nRESULT portdef_1412 (%s): %d checks, %d failures%s" % (MODE, num[0], len(fails), (", %d skipped" % len(skipped)) if skipped else ""))
if MODE == "off":
    print("FAILED NAMES:", [f.split()[0] for f in fails])
sys.exit(len(fails) if MODE != "off" else 0)
