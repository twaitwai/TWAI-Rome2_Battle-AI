"""test_twai_sg1_fix.py: SG1 fix 08.12. (owner game test 20261208_204318, Taras, greek_port_a small, TWAI defends).
The street holder A1.6 held S0 n20-n19 at (-41, 78), left it "with no attack path" while E1.7 stood in the street next
to it, was pulled 396 m by street to the South gate block, later to the North gate while in melee, and stood at an
angle across the street. Real city model of greek_port_a (small); units and enemy places are assumed.
F: the passage holder faces along the street axis (twai_citywall2.choke_face). B: busy units stay at the threat at
hand (free, hysteresis). G: gate block pick near the gate, full siege step. C: the passage is kept while enemies are
near (choke_keep), enemies behind it are attacked (choke_rear). S: switches off give the old behaviour.
Start: python twai_dev\\tests\\test_twai_sg1_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import tempfile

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
HOP, SPEAR, PRI = "GAR_Gre_Garrisoned_Hoplites", "Car_Libyan_Spears", "Rom_Principes_Early_Allied"
NOWALL = tempfile.mkdtemp(prefix="sg1f_")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, alt=2.3):
    return {"id": uid, "side": uid[0], "kind": "inf", "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": alt, "bearing": 0.0,
            "general": uid.endswith(".1")}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(units, kind="siege", tick=50):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": kind, "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.game_dir = NOWALL
    td.caps = set(CAPS)
    td.step(mkst(units, tick), {})
    return td, log


def ang(a, b):
    return abs((math.degrees(math.atan2(a[1], a[0]) - math.atan2(b[1], b[0])) + 180.0) % 360.0 - 180.0)


def vec(p, q):
    return (q[0] - p[0], q[1] - p[1])


S0 = next(c for c in city.chokes(tuple(city.nodes[20]["c"])) if c["kind"] == "street" and c["id"] == 0)
S0E = next(e for e in city.streets if e["id"] == 0)
PT = tuple(S0["pt"])
AXIS = vec(S0E["line"][-1], S0E["line"][0])          # along S0 towards n20 (West gate inside, the enemy side)
L = math.hypot(*AXIS)
AX = (AXIS[0] / L, AXIS[1] / L)
BEHIND30 = (PT[0] - AX[0] * 30.0, PT[1] - AX[1] * 30.0)
FRONT30 = (PT[0] + AX[0] * 30.0, PT[1] + AX[1] * 30.0)
BEHIND60 = (PT[0] - AX[0] * 60.0, PT[1] - AX[1] * 60.0)
GEN = un("A1.1", HOP, 136, 37)
SOUTH_FOES = [un("E1.5", PRI, 56, -275), un("E1.14", PRI, 76, -275)]

# ---------------------------------------------------------------- F: face along the street axis
td, log = tactician([GEN, un("A1.6", HOP, PT[0], PT[1])] + SOUTH_FOES)
old_dir = vec(PT, S0["face"])
new_face = CW.choke_face(td, S0)
check("F1 cause: the old face of S0 (centre of knot n20) is %.0f deg off the street axis" % ang(old_dir, AXIS),
      ang(old_dir, AXIS) > 20.0, ang(old_dir, AXIS))
check("F2 the new face of S0 lies on the street axis (%.1f deg) towards the West gate side"
      % ang(vec(PT, new_face), AXIS), ang(vec(PT, new_face), AXIS) < 3.0, (new_face, AXIS))
others = city.chokes(tuple(city.nodes[40]["c"])) + city.chokes(tuple(city.nodes[21]["c"]))
bad = [(c["kind"], c["id"]) for c in others if ang(vec(c["pt"], CW.choke_face(td, c)), vec(c["pt"], c["face"])) >= 60.0]
check("F3 every passage of the North and South ways keeps its enemy side (new face within 60 deg of the old)",
      not bad and others, bad)
CW.SG1_AXIS_ON = False
try:
    check("F4 switch SG1_AXIS_ON off: the old face", CW.choke_face(td, S0) == tuple(S0["face"]))
finally:
    CW.SG1_AXIS_ON = True
tdf = T.Tactician(DB, log=lambda s: None)
tdf.battle = {"kind": "field", "ai": "defender", "text": "BATTLE TYPE FIELD"}
check("F5 field battle: the old face", CW.choke_face(tdf, S0) == tuple(S0["face"]))
td.siege_roles["A1.6"] = ("choke", "passage 0")
td.choke["A1.6"] = dict(S0, t=60)
st = mkst([GEN, un("A1.6", HOP, PT[0], PT[1])] + SOUTH_FOES, 61)
g = td.choke_group(st["by_id"]["A1.6"], [], lambda uid, e: None)
check("F6 the choke group of the holder faces along the street (%.1f deg)" % ang(vec(PT, g.get("face") or PT), AXIS),
      g.get("task") == "move" and ang(vec(PT, g["face"]), AXIS) < 3.0, g)

# ---------------------------------------------------------------- B: busy, hysteresis, free
E7 = un("E1.7", PRI, FRONT30[0], FRONT30[1])
units_b = [GEN, un("A1.6", HOP, PT[0], PT[1]), un("A1.4", SPEAR, 70, -150), E7] + SOUTH_FOES
tb, lb = tactician(units_b)
sb = mkst(units_b, 100)
check("B0 the street enemy E1.7 counts as inside on the ground", tb.foe_in(sb["by_id"]["E1.7"])
      and not tb.foe_on_wall(sb["by_id"]["E1.7"]))
check("B1 busy: A1.6 with E1.7 30 m away, A1.4 at the South gate not", CW.busy(tb, sb, sb["by_id"]["A1.6"])
      and not CW.busy(tb, sb, sb["by_id"]["A1.4"]))
far = [GEN, un("A1.6", HOP, PT[0], PT[1]), un("A1.4", SPEAR, 70, -150), un("E1.7", PRI, 136, 37)] + SOUTH_FOES
check("B2 hysteresis: E1.7 gone, A1.6 still busy 8 s later, free 9 s later",
      CW.busy(tb, mkst(far, 108), mkst(far, 108)["by_id"]["A1.6"])
      and not CW.busy(tb, mkst(far, 117), mkst(far, 117)["by_id"]["A1.6"]))
sb2 = mkst(units_b, 120)
fr = CW.free(tb, sb2, [sb2["by_id"]["A1.6"], sb2["by_id"]["A1.4"]])
check("B3 free: the gate and wall pools drop A1.6 (threat at hand), keep A1.4; SG1 log line",
      [u["id"] for u in fr] == ["A1.4"] and any("A1.6 stays at its critical spot" in x for x in lb),
      ([u["id"] for u in fr], [x for x in lb if x.startswith("SG1")][-3:]))
fr5 = CW.free(tb, sb2, [sb2["by_id"]["A1.6"], sb2["by_id"]["A1.4"]], FRONT30)
check("B5 a job spot within 80 m of the busy A1.6 (at its threat): A1.6 stays in the pool",
      [u["id"] for u in fr5] == ["A1.6", "A1.4"], [u["id"] for u in fr5])
CW.SG1_NEAR_ON = False
try:
    fr2 = CW.free(tb, sb2, [sb2["by_id"]["A1.6"], sb2["by_id"]["A1.4"]])
    check("B4 switch SG1_NEAR_ON off: the pool unchanged", [u["id"] for u in fr2] == ["A1.6", "A1.4"])
finally:
    CW.SG1_NEAR_ON = True

# ---------------------------------------------------------------- G: gate block pick, full siege step
SG = next(gg for gg in city.gates if gg["name"] == "South gate")
WG = next(gg for gg in city.gates if gg["name"] == "West gate")


def gate_run(with_e7, near_on=True):
    """Full siege step: A1.5 holds the West gate block already, the South gate needs one; A1.6 (hoplite) on S0,
    A1.4 (spear) near the South gate inside."""
    CW.SG1_NEAR_ON = near_on
    try:
        us = [GEN, un("A1.6", HOP, PT[0], PT[1]), un("A1.4", SPEAR, 70, -150), un("A1.5", "Gal_Shortswordsmen", -80, 95)]
        us += SOUTH_FOES + ([E7] if with_e7 else [])
        lg = []
        t = T.Tactician(DB, log=lg.append)
        t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
        t.city, t.city_ok, t.place_fn = city, True, city.place_of
        t.game_dir = NOWALL
        t.caps = set(CAPS)
        t.siege_roles["A1.5"] = ("block", "West gate")
        t.step(mkst(us, 50), {})
        return t, lg
    finally:
        CW.SG1_NEAR_ON = True


tg, lgg = gate_run(True)
blk = {u: g for u, (r, g) in tg.siege_roles.items() if r == "block"}
check("G1 full step, E1.7 next to A1.6: the South gate block goes to the spear A1.4 at the gate, A1.6 stays (%s)" % blk,
      blk.get("A1.4") == "South gate" and "A1.6" not in blk, (blk, [x for x in lgg if "gate" in x][:6]))
tg3, lg3 = gate_run(True, near_on=False)
blk3 = {u: g for u, (r, g) in tg3.siege_roles.items() if r == "block"}
check("G2 switch off (the game test 20:53:36): the hoplite A1.6 is pulled from E1.7 to the South gate (%s)" % blk3,
      blk3.get("A1.6") == "South gate", blk3)
tg2, lg2 = gate_run(False)
blk2 = {u: g for u, (r, g) in tg2.siege_roles.items() if r == "block"}
check("G3 full step, no enemy near A1.6 (fix 08.12. (2): class order beats distance): the hoplite takes the South "
      "gate block (%s)" % blk2, blk2.get("A1.6") == "South gate" and "A1.4" not in blk2, blk2)
st4 = mkst([GEN, un("A1.6", HOP, 60, -160), un("A1.4", SPEAR, 70, -150)] + SOUTH_FOES, 60)
pick = CW.gate_holder(tg, [st4["by_id"]["A1.4"], st4["by_id"]["A1.6"]], tuple(SG["pos"]), lambda u: 1.0)
check("G4 both near the gate: city.4 order kept, the hoplite takes the block", pick and pick["id"] == "A1.6",
      pick and pick["id"])
w_far, w_near = CW.walk_m(tg, PT, tuple(SG["pos"])), CW.walk_m(tg, (70, -150), tuple(SG["pos"]))
check("G5 street metres to the South gate: from S0 %.0f, from A1.4 %.0f (the spear is far nearer, fix2 G1)"
      % (w_far, w_near), w_far - w_near > 150.0, (w_far, w_near))

# ---------------------------------------------------------------- C: choke kept, rear attacked
units_c = [GEN, un("A1.6", HOP, PT[0], PT[1])] + SOUTH_FOES


def choke_run(extra, t_job=0, near_on=True):
    CW.SG1_NEAR_ON = near_on
    try:
        t, lg = tactician(units_c + extra)
        t.siege_roles["A1.6"] = ("choke", "passage 0")
        t.choke = {"A1.6": dict(S0, t=t_job)}
        s = mkst(units_c + extra, 100)
        sr = t.siege_roles
        t.choke_assign(s, sr, lambda u: True, lambda u: True, set())
        return t, lg, s
    finally:
        CW.SG1_NEAR_ON = True


tk, lk, sk = choke_run([un("E1.4", PRI, BEHIND60[0], BEHIND60[1])])
check("C1 no attack path for 100 s, but E1.4 60 m behind on the ground: A1.6 keeps the passage",
      "A1.6" in tk.choke and tk.siege_roles["A1.6"][0] == "choke" and tk.choke["A1.6"]["t"] == 100,
      (tk.choke.get("A1.6", {}).get("t"), tk.siege_roles.get("A1.6")))
tl, ll, sl = choke_run([])
check("C2 no attack path and no enemy near: A1.6 leaves the passage as before",
      "A1.6" not in tl.choke and any("A1.6 leaves the passage" in x for x in ll), tl.siege_roles.get("A1.6"))
to, lo, so = choke_run([un("E1.4", PRI, BEHIND60[0], BEHIND60[1])], near_on=False)
check("C3 switch off (the game test): A1.6 leaves the passage although E1.4 is near", "A1.6" not in to.choke)
ins = lambda s: [e for e in tk.foes(s) if tk.foe_in(e)]   # noqa: E731
sr30 = mkst(units_c + [un("E1.4", PRI, BEHIND30[0], BEHIND30[1])], 101)
sf30 = mkst(units_c + [un("E1.4", PRI, FRONT30[0], FRONT30[1])], 101)
r_b = CW.choke_rear(tk, sr30["by_id"]["A1.6"], tk.choke["A1.6"], ins(sr30))
r_f = CW.choke_rear(tk, sf30["by_id"]["A1.6"], tk.choke["A1.6"], ins(sf30))
r_60 = CW.choke_rear(tk, sk["by_id"]["A1.6"], tk.choke["A1.6"], ins(sk))
check("C4 choke_rear: E1.4 30 m and 60 m behind are attacked (fix 08.12. (2): SG1_REAR_M), 30 m in front not",
      [e["id"] for e in r_b] == ["E1.4"] and r_f == [] and [e["id"] for e in r_60] == ["E1.4"], (r_b, r_f, r_60))
gb = tk.choke_group(sr30["by_id"]["A1.6"], ins(sr30), lambda uid, e: None)
gf = tk.choke_group(sf30["by_id"]["A1.6"], ins(sf30), lambda uid, e: None)
check("C5 the holder turns and attacks E1.4 behind him; with E1.4 30 m in front he holds across the street",
      gb.get("task") == "attack" and gb.get("target") == "E1.4" and gf.get("task") == "move", (gb, gf))
CW.SG1_NEAR_ON = False
try:
    check("C6 switch SG1_NEAR_ON off: no rear attack, no keep",
          CW.choke_rear(tk, sr30["by_id"]["A1.6"], tk.choke["A1.6"], ins(sr30)) == []
          and CW.choke_keep(tk, sk, "A1.6", tk.choke["A1.6"]) is False)
finally:
    CW.SG1_NEAR_ON = True
check("C7 no new Tactician attributes: the busy memory lives in tac._sg1",
      "busy" in CW.mem(tb) and not any(k.startswith("sg1_") for k in vars(tb)))

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
