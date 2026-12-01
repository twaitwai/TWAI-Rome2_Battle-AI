"""test_twai_sg1.py: SG1, the owner rules city.3 to city.7 and city.11 of the walled city (twai_citywall2.py,
twai_cityfire.py, twai_cityatt.py). Real city model of greek_port_a (small): West gate (-104, 108), wall door 67 with
its ground end at (-75, 119) and its top at (-82, 126), the square at (136, 37). Units and enemy places are assumed.
K: the block holder kinds from the unit data. O: city.4 holder order. D: city.3 wall door blocks (full siege step).
W: city.5/6 wall missile targets (SG1b: attack orders only within range). B: city.3/6 missiles below the wall. C: city.7 first choke point. A: city.11 attacker
without equipment. S: switch off, field battle and village unchanged.
Start: python twai_dev\\tests\\test_twai_sg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os
import sys
import tempfile

import twai_cityatt as CA
import twai_cityfire as CF
import twai_citywall2 as CW
import twai_paths as P
import twai_siege as SG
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
PIKE, HOP, SPEAR, SWORD = "Gre_Bronze_Shield_Pike", "GAR_Gre_Garrisoned_Hoplites", "Car_Libyan_Spears", "Gal_Shortswordsmen"
BOW, JAV, PRI = "GAR_Gre_Local_Archers", "Gre_Peltasts", "Rom_Principes_Early_Allied"
NOWALL = tempfile.mkdtemp(prefix="sg1_")          # game folder without markers
RAIN = tempfile.mkdtemp(prefix="sg1r_")
open(os.path.join(RAIN, "twai_rain.txt"), "w").close()


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf", alt=2.3):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": alt, "bearing": 0.0,
            "general": uid.endswith(".1")}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(units, kind="siege", ai="defender", c=city, init=True):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": kind, "ai": ai, "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = c, True, c.place_of
    td.game_dir = NOWALL
    td.caps = set(CAPS)
    if init:
        td.step(mkst(units, 50), {})
    return td, log


def sg1(log):
    return [x for x in log if x.startswith("SG1: ")]


WEST = next(g for g in city.gates if g["name"] == "West gate")
D67 = next(d for d in SG.wall_doors(city) if d["k"] == 67)

# ---------------------------------------------------------------- K, O: city.4 block holder order
base = [un("A1.1", HOP, 180, 0), un("A1.2", PIKE, 0, 60), un("A1.3", HOP, 10, 60), un("A1.4", SPEAR, 20, 60),
        un("A1.5", SWORD, 30, 60), un("A1.9", HOP, -90, 100), un("A1.8", PIKE, -90, 95)]
td, log = tactician(base)
st = mkst(base, 60)
by = st["by_id"]
kinds = [CW.kind(td, by[x]) for x in ("A1.2", "A1.3", "A1.4", "A1.5")]
check("K1 kinds from the unit data: pike, hoplite, spear, sword", kinds == ["pike", "hoplite", "spear", "sword"], kinds)
pool = [by[x] for x in ("A1.5", "A1.4", "A1.3", "A1.2")]
g1 = CW.gate_holder(td, pool, WEST["pos"], lambda u: 1.0)
g2 = CW.gate_holder(td, pool[:3], WEST["pos"], lambda u: 1.0)
check("O1 gate block: pikes first, without pikes hoplites (city.4)", g1 and g1["id"] == "A1.2" and g2 and g2["id"] == "A1.3",
      (g1 and g1["id"], g2 and g2["id"]))
sr = {"A1.9": ("block", "West gate")}
p3 = CW.street_pool(td, st, sr, [by["A1.2"], by["A1.4"], by["A1.5"]], lambda u: True)
p4 = CW.street_pool(td, st, sr, [by["A1.2"], by["A1.5"]], lambda u: True)
p5 = CW.street_pool(td, st, {"A1.8": ("block", "West gate")}, [by["A1.2"]], lambda u: True)
check("O2 street passage: spears before swords, pikes only when every gate block is held by pikes",
      [u["id"] for u in p3] == ["A1.4"] and [u["id"] for u in p4] == ["A1.5"] and [u["id"] for u in p5] == ["A1.2"],
      ([u["id"] for u in p3], [u["id"] for u in p4], [u["id"] for u in p5]))
tdf, _l = tactician(base, kind="field", init=False)
village = copy.copy(city)
village.walled = False
tdv, _l = tactician(base, c=village, init=False)
check("O3 field battle and village: gate_holder and street_pool give the old pick (None)",
      CW.gate_holder(tdf, pool, WEST["pos"], lambda u: 1.0) is None and CW.street_pool(tdv, st, sr, pool, lambda u: True)
      is None and CW.gate_holder(tdv, pool, WEST["pos"], lambda u: 1.0) is None)

# ---------------------------------------------------------------- D: city.3 wall door blocks (full step)
wall_e = un("E1.3", PRI, D67["top"][0] - 2, D67["top"][1] + 2, alt=14.0)
door_u = [un("A1.1", HOP, 180, 0), un("A1.3", HOP, 20, 60), un("A1.4", SWORD, 30, 70), un("A1.5", SWORD, 40, 60),
          un("A1.6", SWORD, 50, 70), un("A1.7", SWORD, 60, 60),
          un("A1.8", SWORD, 70, 70), un("A1.9", SWORD, 80, 60), wall_e,
          un("E1.6", PRI, D67["top"][0] - 20, D67["top"][1] + 25)]   # on the ground outside: the ground height
tdd, logd = tactician(door_u)
for t in (51, 52, 53):   # the ground under the wall is known after a few ticks
    tdd.step(mkst(door_u, t), {})
dg = [g for g in (tdd.last_groups or []) if g["name"].startswith("SG1 door ")]
check("D1 enemy on the wall at wall door 67: a melee unit blocks it from below (SG1 door group, log)",
      dg and any("blocks wall door 67" in x for x in sg1(logd)), (dg, sg1(logd)))
CW.SG1_DOORS_ON = False
try:
    tdo, logo = tactician(door_u)
    for t in (51, 52, 53):
        tdo.step(mkst(door_u, t), {})
    check("D2 switch SG1_DOORS_ON off: no door holder", not any(g["name"].startswith("SG1 door ")
                                                                 for g in (tdo.last_groups or [])), tdo.last_groups)
finally:
    CW.SG1_DOORS_ON = True
L = math.hypot(D67["ground"][0] - D67["top"][0], D67["ground"][1] - D67["top"][1])
gx = D67["ground"][0] + (D67["ground"][0] - D67["top"][0]) / L * 15.0
gz = D67["ground"][1] + (D67["ground"][1] - D67["top"][1]) / L * 15.0
down = door_u + [un("E1.4", PRI, gx, gz)]
holder = dg[0]["units"][0] if dg else None
tdd.step(mkst(down, 54), {})
hg = next((g for g in (tdd.last_groups or []) if holder in g["units"]), None)
check("D3 an enemy comes down the door: the holder fights it", hg is not None and hg["name"].startswith("SG1 door")
      and hg["task"] == "attack" and hg.get("target") == "E1.4", (hg, sg1(logd)[-3:]))

# ---------------------------------------------------------------- W: city.5/6 wall missile targets (SG1b, owner 25.11.)
tw, logw = tactician([un("A1.1", HOP, 180, 0), un("A1.10", BOW, -90, 140, kind="ranged")])
a10 = un("A1.10", BOW, -90, 140, kind="ranged")
decoy, ladder = un("E1.7", PRI, -150, 140), un("E1.8", PRI, -190, 140)
ram, tower = un("E1.9", PRI, -180, 140), un("E1.11", PRI, -195, 140)
tw.carriers = {"E1.8": {"kind": "ladder", "eta": 30.0}, "E1.9": {"kind": "ram", "eta": 25.0},
               "E1.11": {"kind": "tower", "eta": 20.0}}
R = 140.0
allf = [decoy, ladder, ram, tower]
pk = lambda fs, fire, cur=None, r=R: (CF.pick(tw, a10, fs, fire, r, cur)[0] or {}).get("id")   # noqa: E731
check("W1 with fire: the tower that reaches the wall first, the ladder not the decoy in front, the ram before the decoy; "
      "a target is kept within its class, a better class takes over (city.5)",
      pk(allf, True) == "E1.11" and pk([decoy, ladder], True) == "E1.8" and pk([decoy, ram], True) == "E1.9"
      and pk(allf, True, "E1.8") == "E1.8" and pk([decoy, ladder], True, "E1.7") == "E1.8",
      (pk(allf, True), pk([decoy, ladder], True), pk([decoy, ram], True)))
tw.game_dir = RAIN
rain_fire = CF.has_fire(tw, a10)
tw.game_dir = NOWALL
check("W2 without fire (rain marker): never towers or ladders, the ram first, else the unit that carries nothing, only a "
      "tower: no target (city.6)", CF.has_fire(tw, a10) and not rain_fire and pk(allf, False) == "E1.9"
      and pk([decoy, ladder, tower], False) == "E1.7" and pk([tower], False) is None,
      (rain_fire, pk(allf, False), pk([decoy, ladder, tower], False)))
# full siege step: an archer on the walkway at wall door 67, a decoy 55 m and a ladder 95 m out in front of the wall
ox, oz = (D67["top"][0] - D67["ground"][0]) / L, (D67["top"][1] - D67["ground"][1]) / L
out_pt = lambda k: (D67["top"][0] + ox * k, D67["top"][1] + oz * k)   # noqa: E731
wf_u = [un("A1.1", HOP, 180, 0), un("A1.10", BOW, D67["top"][0], D67["top"][1], kind="ranged", alt=14.0),
        un("A1.3", HOP, D67["ground"][0] + 5, D67["ground"][1] - 12),
        un("E1.7", PRI, *out_pt(55)), un("E1.8", PRI, *out_pt(95))]
LADDER_PT = (D67["top"][0] + oz * 150, D67["top"][1] - ox * 150)   # its dock 150 m along the wall: the archer stays up
CARS = {"E1.8": {"kind": "ladder", "eta": 90.0, "point": LADDER_PT, "gate": None, "why": "test"},
        "E1.9": {"kind": "ram", "eta": 60.0, "point": LADDER_PT, "gate": None, "why": "test"}}


def wall_run(seq, game_dir=NOWALL):
    """seq: one unit list per tick from 51 on. Returns the tactician, its log, A1.10's group per tick, its bridge lines."""
    td, lg = tactician(seq[0])
    td.game_dir = game_dir
    gs, lines = [], []
    for i, units in enumerate(seq):
        td.carriers = {k: dict(v) for k, v in CARS.items() if k in {u["id"] for u in units}}
        _plan, ab = td.step(mkst(units, 51 + i), {})
        lines += [x for x in ab or [] if x.startswith("o=A1.10,")]
        gs.append(next((g for g in (td.last_groups or []) if "A1.10" in g["units"]), None))
    return td, lg, gs, lines


def att_of(gs):
    return [g.get("target") if g and g.get("task") == "attack" else None for g in gs]


twf, logf, gsf, _lf = wall_run([wf_u] * 6)
check("W3 full siege step, the ladder 95 m out (within 0.9 of the range): the archer on its wall place gets an attack "
      "order on the ladder, not the decoy (arbiter group, log); it stays on the wall (owner 25.11.)",
      gsf[-1] is not None and gsf[-1]["name"] == "SG1 wall fire A1.10" and gsf[-1].get("target") == "E1.8"
      and any("A1.10 on the wall aims at E1.8" in x for x in logf) and "E1.7" not in att_of(gsf),
      (gsf[-1], sg1(logf)[-3:], [x for x in logf if "A1.10" in x][-3:]))
# the ladder walks out of range: the ram in range at once; the ram routs: the order ends with a zone at the own place
ram_u = un("E1.9", PRI, *out_pt(80))
away = [dict(u, **dict(zip(("x", "z"), out_pt(200)))) if u["id"] == "E1.8" else u for u in wf_u]
routs = [dict(u, routing=True) if u["id"] == "E1.9" else u for u in away]
tws, logs, gss, _ls = wall_run([wf_u + [ram_u]] * 4 + [away + [ram_u], routs + [dict(ram_u, routing=True)]])
end = gss[-1]
check("W4 the ladder leaves the range: at once the ram in range; the ram routs, only the decoy left: the order ends with "
      "occupy_zone at its own wall point (back to fire at will in the zone)",
      att_of(gss)[3] == "E1.8" and att_of(gss)[4] == "E1.9" and end is not None and end["name"] == "Wall A1.10"
      and end["task"] == "zone" and math.hypot(end["to"][0] - D67["top"][0], end["to"][1] - D67["top"][1]) < 15.0
      and any("A1.10 stops aiming at E1.9" in x for x in logs), (att_of(gss), end, sg1(logs)[-3:]))
# 3 m beyond 0.9 x the data range (3D a bit more), still within the game's 0.95 x range: no order
AIM = CF.aim_range(tw, a10)
far = [dict(u, **dict(zip(("x", "z"), out_pt(AIM + 3.0)))) if u["id"] == "E1.8" else u for u in wf_u if u["id"] != "E1.7"]
twn, logn, gsn, _ln = wall_run([far] * 6)
deep = dict(ladder, x=-90.0 - 112.0, z=140.0, alt=62.3)   # 112 m on the ground, 60 m below: 127 m in 3D
check("W5 no order on a target out of range: no equipment in range, a ladder 160 m out, one 112 m out but 60 m lower "
      "(3D), and in the full step a ladder 3 m beyond 0.9 x its range (%.0f m)" % AIM,
      pk([decoy], True) is None and pk([un("E1.8", PRI, -250, 140)], True) is None
      and pk([dict(deep, alt=2.3)], True, r=126.0) == "E1.8" and pk([deep], True, r=126.0) is None
      and not [t for t in att_of(gsn) if t] and AIM + 3.0 < T.SIEGE_IN_RANGE_K * AIM / CF.SG1_AIM_K,
      (att_of(gsn), sg1(logn)[-3:]))
# off its place: Tactician.wall_held counts a tick off, or its Wall group walks (zone): no order
sto = mkst(wf_u, 60)
fo = twf.foes(sto)
CW.mem(twf)["fire"].clear()
home = twf.wall_held["A1.10"][0]
offs = []
for held, task in (((home, 1), "keep"), ((home, 0), "zone")):
    twf.wall_held["A1.10"] = held
    grp = [{"name": "Wall A1.10", "units": ["A1.10"], "task": task, "to": list(home)}]
    CF.wall_groups(twf, sto, fo, grp, set())
    offs.append([g["name"] for g in grp])
check("W6 no order while the archer is not on its wall place (a tick off it, or walking there by zone)",
      offs == [["Wall A1.10"], ["Wall A1.10"]], offs)
# city.6 without fire (rain): only the ladder in range: fire at will off; the decoy comes in range: on again, its target
wr_u = [u for u in wf_u if u["id"] != "E1.7"]
twr, logr, gsr, lr = wall_run([wr_u] * 6 + [wf_u], RAIN)
fl = [x for x in lr if ",fire," in x]
check("W7 without fire, only a ladder in range: fire at will off and no order; a unit that carries nothing comes in "
      "range: on again, and it is the target, never the ladder (city.6)",
      fl[-2:] == ["o=A1.10,fire,0", "o=A1.10,fire,1"] and not [t for t in att_of(gsr)[:-1] if t]
      and att_of(gsr)[-1] == "E1.7", (lr, att_of(gsr), sg1(logr)[-3:]))

# ---------------------------------------------------------------- B: missiles below the wall
inside_e, out_e = un("E1.5", PRI, 120, 60), un("E1.6", PRI, -160, 120)
jv = un("A1.12", JAV, -60, 100, kind="ranged")
bj = CF.below(tw, jv, [out_e, inside_e])
ba = CF.below(tw, a10, [out_e, inside_e])
check("B1 javelins below shoot nothing over the wall, archers do (city.3, settlement.8)",
      [e["id"] for e in bj] == ["E1.5"] and [e["id"] for e in ba] == ["E1.6", "E1.5"],
      ([e["id"] for e in bj], [e["id"] for e in ba], CF.mtype(tw, jv)))
tw.game_dir = RAIN
bt = CF.below(tw, a10, [tower, ram, inside_e])
tw.game_dir = NOWALL
check("B2 below without fire (rain): no tower, the ram stays (city.6)", [e["id"] for e in bt] == ["E1.9", "E1.5"],
      [e["id"] for e in bt])

# ---------------------------------------------------------------- C: city.7 first choke point
chu = [un("A1.1", HOP, 180, 0), un("A1.3", HOP, -85, 100), un("A1.5", SPEAR, -40, 80), un("E1.2", PRI, -80, 95)]


def choke_td(extra=(), routing=()):
    us = [dict(u, routing=u["id"] in routing) for u in chu] + list(extra)
    t, lg = tactician(chu)
    t.siege_roles.update({"A1.3": ("block", "West gate"), "A1.5": ("choke", "passage 3")})
    s = mkst(us, 300)
    return t, lg, s, t.foes(s)


tc, lc, sc, fc = choke_td()
tc.wall_broke, tc.wall_peak = 5, 2
lost = tc.walls_lost(sc, fc)
check("C1 walls lost by the old rule, the first choke point holds: no fall back (city.7)",
      lost is False and tc.fb is None and any("first choke point" in x for x in sg1(lc)), (lost, sg1(lc)))
tc2, lc2, sc2, fc2 = choke_td([un("E1.9", PRI, 120, 100)])
why2 = CW.choke_falls(tc2, sc2, fc2, "old")
check("C2 the enemy walks round by another street: fall back to the square, the holders make a last stand",
      why2 and "walks round" in why2 and CW.to_square(tc2) and tc2.fallback_line([sc2["by_id"]["E1.9"]]) is None,
      (why2, sg1(lc2)))
tc3, lc3, sc3, fc3 = choke_td([un("E1.9", PRI, 0, 60)])
why3 = CW.choke_falls(tc3, sc3, fc3, "old")
check("C3 the enemy broke through near a holder: street by street as before", why3 and "broke through" in why3
      and not CW.to_square(tc3), (why3, sg1(lc3)))
tc4, lc4, sc4, fc4 = choke_td(routing=("A1.3", "A1.5"))
tc4.siege_roles.update({"A1.3": ("block", "West gate"), "A1.5": ("choke", "passage 3")})
CW.mem(tc4)["first"] = ["A1.3", "A1.5"]
why4 = CW.choke_falls(tc4, sc4, fc4, "old")
check("C4 all holders of the first choke point broke: it fell", why4 and "fell" in why4, (why4, sg1(lc4)))

# ---------------------------------------------------------------- A: city.11 attacker without equipment


def att(n_own, n_foe, job=False):
    us = [un("A1.%d" % (i + 2), SWORD, -260 - 5 * i, 150) for i in range(n_own)]
    us += [un("E1.%d" % (i + 2), SWORD, 100 + 5 * i, 30) for i in range(n_foe)]
    t, lg = tactician(us, ai="attacker", init=False)
    sa = SG.SiegeAttack(t)
    sa.phase, sa.sector = "assault", {"gate": WEST, "stage": (-250, 150)}
    sa.kinds, sa.no_equip = {"A1.2": "tower"}, {"A1.2"}
    if job:
        sa.jobs["A1.3"] = {"what": "gate", "k": WEST["k"], "pos": tuple(WEST["pos"]), "since": 0, "start_d": 100.0}
    out = []

    def add(g, why):
        out.append(g)
    res = []
    for tick in (100, 125):
        s = mkst(us, tick)
        free = t.own(s)
        res.append(CA.step(sa, s, free, t.foes(s), add))
    return t, lg, sa, res, out


ta, la, sa1, r1, o1 = att(4, 4)
check("A1 equipment lost, no gate open, no 2.0 power: after 20 s the army withdraws (city.11)",
      r1 == [False, True] and len(o1) == 4 and all(g["units"][0] in ta.withdrawn for g in o1)
      and any("withdraws" in x for x in sg1(la)), (r1, o1, sg1(la)))
tb, lb, sa2, r2, o2 = att(10, 2)
check("A2 equipment lost with 2.0 times the power: two units burn the nearest gate", r2 == [False, False]
      and sa2.burn is not None and len(sa2.burn["units"]) == SG.ATT_BURN_UNITS and any("burn" in x for x in sg1(lb)),
      (r2, sa2.burn, sg1(lb)))
tj, lj, sa3, r3, o3 = att(4, 4, job=True)
check("A3 an assault job is left: no decision", r3 == [False, False] and not o3 and not sa3.burn, (r3, sg1(lj)))

# ---------------------------------------------------------------- S: switch off, field battle
CW.SG1_ON = False
try:
    to, lo = tactician(door_u)
    for t in (51, 52, 53):
        to.step(mkst(door_u, t), {})
    tz, lz, saz, rz, oz = att(4, 4)
    tcz, lcz, scz, fcz = choke_td()
    tcz.wall_broke, tcz.wall_peak = 5, 2
    check("S1 switch SG1_ON off: no SG1 group or log, walls lost as before, no withdraw (today's code)",
          not any(g["name"].startswith("SG1 ") for g in (to.last_groups or [])) and not sg1(lo) and rz == [False, False]
          and tcz.walls_lost(scz, fcz) is True and CF.below(tw, jv, [out_e, inside_e]) == [out_e, inside_e],
          (sg1(lo), rz))
finally:
    CW.SG1_ON = True
field_u = [un("A1.1", HOP, 0, 0), un("A1.2", SWORD, 20, 0), un("E1.2", SWORD, 0, 300)]
tf, lf = tactician(field_u, kind="field", c=city)
tf.city = None
for t in (51, 52):
    tf.step(mkst(field_u, t), {})
check("S2 field battle: no SG1 log, no SG1 group", not sg1(lf) and not any(
    g["name"].startswith("SG1 ") for g in (tf.last_groups or [])), sg1(lf))

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
sys.exit(len(fails))
