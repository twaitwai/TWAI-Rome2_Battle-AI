"""test_twai_sg1_fix3.py: SG1 fix 08.12. (3) (owner decisions 08.12., walled city defence). C: a unit holds (critical
spot) with a ground enemy within SG1_CRIT_M 40 m. G: a gate is busy only on a ram or engine heading for it, enemy foot
within SG1_GATE_FOOT_M 80 m, a broken gate with enemies within 150 m, or enemies inside or on the wall near it; never a
precaution block, also not before the attack shows itself. R: enemies behind a street block: with a free front the
block attacks them, with an engaged front it keeps facing its street and RG1 sends another free melee foot unit (any
melee class by the city.4 order, never cavalry, missiles or the general). Real city model, assumed units.
Start: python twai_dev\\tests\\test_twai_sg1_fix3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import tempfile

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
HOP, SPEAR, SWORD, PRI = "GAR_Gre_Garrisoned_Hoplites", "Car_Libyan_Spears", "Gal_Shortswordsmen", "Rom_Principes_Early_Allied"
CAV, MIS = "Rom_Equites", "Rom_Leves"
NOWALL = tempfile.mkdtemp(prefix="sg1f3_")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": 0.0,
            "general": uid.endswith(".1")}


def mkst(units, tick, buildings=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": dict(buildings or {}),
          "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(units, tick=50, roles=None, buildings=None):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.game_dir = NOWALL
    td.caps = set(CAPS)
    for k, v in (roles or {}).items():
        td.siege_roles[k] = v
    td.step(mkst(units, tick, buildings), {})
    return td, log


def blocks(t):
    return {u: g for u, (r, g) in t.siege_roles.items() if r == "block"}


S0 = next(c for c in city.chokes(tuple(city.nodes[20]["c"])) if c["kind"] == "street" and c["id"] == 0)
S0E = next(e for e in city.streets if e["id"] == 0)
PT = tuple(S0["pt"])
AXIS = (S0E["line"][0][0] - S0E["line"][-1][0], S0E["line"][0][1] - S0E["line"][-1][1])   # towards the enemy side
AX = (AXIS[0] / math.hypot(*AXIS), AXIS[1] / math.hypot(*AXIS))
GEN = un("A1.1", HOP, 136, 37)
SG_ = next(gg for gg in city.gates if gg["name"] == "South gate")
GP = tuple(SG_["pos"])
NODES = list(city.nodes.values()) if isinstance(city.nodes, dict) else list(city.nodes)
CX, CZ = sum(n["c"][0] for n in NODES) / len(NODES), sum(n["c"][1] for n in NODES) / len(NODES)
OUT = (GP[0] - CX, GP[1] - CZ)
OUT = (OUT[0] / math.hypot(*OUT), OUT[1] / math.hypot(*OUT))


def outside(m):
    return (GP[0] + OUT[0] * m, GP[1] + OUT[1] * m)


def along(m):
    return (PT[0] + AX[0] * m, PT[1] + AX[1] * m)


# ---------------------------------------------------------------- C: critical spot at 40 m
tk, _lk = tactician([GEN])
helpers = [un("A1.2", HOP, PT[0] - 5, PT[1] + 5), un("A1.3", HOP, PT[0] + 5, PT[1] - 5), un("A1.8", HOP, PT[0] - 8, PT[1] - 8)]
s35 = mkst([GEN, un("A1.6", HOP, *PT), un("E1.8", PRI, *along(35.0))] + helpers, 61)
check("C1 enemy 35 m away, three strong helpers: A1.6 holds, critical (SG1_CRIT_M %.0f)" % CW.SG1_CRIT_M,
      CW.critical(tk, s35, s35["by_id"]["A1.6"]))
tk2, _l2 = tactician([GEN])
s45 = mkst([GEN, un("A1.6", HOP, *PT), un("E1.8", PRI, *along(45.0))] + helpers, 61)
check("C2 enemy 45 m away, three strong helpers: not critical", not CW.critical(tk2, s45, s45["by_id"]["A1.6"]))
check("C3 the door fight constant is unchanged (25 m)", CW.SG1_DOOR_FIGHT_M == 25.0 and CW.SG1_CRIT_M == 40.0)


# ---------------------------------------------------------------- G: gate busy only on a threat at that gate
def need(foes, buildings=None):
    t, lg = tactician([GEN, un("A1.4", SPEAR, 70, -150)] + foes, buildings=buildings)
    for uid in [k for k, (r, _g) in t.siege_roles.items() if r == "block"]:
        t.siege_roles[uid] = ("reserve", None)
    t.block_need, t.block_need_t = {}, {}
    t.step(mkst([GEN, un("A1.4", SPEAR, 70, -150)] + foes, 51, buildings), {})
    return t


t100 = need([un("E1.5", PRI, *outside(100)), un("E1.14", PRI, *outside(105))])
check("G1 enemy foot 100 m out: no South gate guard (%s)" % t100.block_need,
      "South gate" not in t100.block_need and not blocks(t100), (t100.block_need, blocks(t100)))
t70 = need([un("E1.5", PRI, *outside(70)), un("E1.14", PRI, *outside(75))])
check("G2 enemy foot 70 m out: the South gate gets a guard", "enemy foot" in t70.block_need.get("South gate", "")
      and blocks(t70).get("A1.4") == "South gate", (t70.block_need, blocks(t70)))
BROKEN = {SG_["k"]: {"health": 0.0}}
tb = need([un("E1.5", PRI, *outside(197))], BROKEN)
check("G3 broken South gate, no enemy within 150 m: no guard (%s)" % tb.block_need,
      "South gate" not in tb.block_need and not blocks(tb), (tb.block_need, blocks(tb)))
tb2 = need([un("E1.5", PRI, *outside(120))], BROKEN)
check("G4 broken South gate, enemy 120 m out: guard (gate broken)", tb2.block_need.get("South gate") == "gate broken",
      tb2.block_need)
tp = need([un("E1.5", PRI, *outside(197)), un("E1.14", PRI, *outside(205))])
check("G5 before the attack shows itself: no precaution guard anywhere (%s)" % tp.block_need,
      "nearest enemy" not in tp.block_need.values() and not blocks(tp), (tp.block_need, blocks(tp)))
ram = un("E1.7", PRI, *outside(300))
tr_, _lr = tactician([GEN, ram])
tr_.block_need, tr_.block_need_t = {}, {}
tr_.carriers = {"E1.7": {"kind": "ram", "point": GP, "eta": 300.0, "gate": "South gate", "why": "narrow (engine)"}}
sr_ = mkst([GEN, ram], 52)
got = tr_.block_gates(sr_, [sr_["by_id"]["E1.7"]], set())
check("G6 a ram 300 m out heading for the South gate: the gate gets a block (%s)" % tr_.block_need.get("South gate"),
      "South gate" in got and "heads for it" in tr_.block_need.get("South gate", ""), tr_.block_need)
CW.SG1_GATE_ON = False   # owner 08.12.: pinned off, the old precaution scene
try:
    to = need([un("E1.5", PRI, *outside(197)), un("E1.14", PRI, *outside(205))])
finally:
    CW.SG1_GATE_ON = True
check("G7 switch SG1_GATE_ON off: the old precaution block comes back", "nearest enemy" in to.block_need.values(),
      to.block_need)

# ---------------------------------------------------------------- R: enemies behind a street block
units_r = [GEN, un("A1.6", HOP, *PT)]


def choke_run(extra, roles=None):
    t, lg = tactician(units_r + extra, roles=roles)
    t.siege_roles["A1.6"] = ("choke", "passage 0")
    t.choke = {"A1.6": dict(S0, t=0)}
    s = mkst(units_r + extra, 100)
    t.choke_assign(s, t.siege_roles, lambda u: True, lambda u: True, set())
    return t, lg, s


tr, lr, sr1 = choke_run([un("E1.4", PRI, *along(-120.0))])
ins = [e for e in tr.foes(sr1) if tr.foe_in(e)]
g = tr.choke_group(sr1["by_id"]["A1.6"], ins, lambda uid, e: None) if "A1.6" in tr.choke else {}
check("R1 front free, E1.4 120 m behind: the block attacks it", g.get("task") == "attack" and g.get("target") == "E1.4", g)
te, le, se = choke_run([un("E1.4", PRI, *along(-120.0)), un("E1.9", PRI, *along(45.0))])
ins2 = [e for e in te.foes(se) if te.foe_in(e)]
g2 = te.choke_group(se["by_id"]["A1.6"], ins2, lambda uid, e: None) if "A1.6" in te.choke else {}
check("R2 front engaged (E1.9 45 m in front): the block keeps facing its street, no turn to E1.4 (%s)" % g2.get("task"),
      "A1.6" in te.choke and g2.get("target") != "E1.4" and g2.get("task") == "move" and g2.get("face"), g2)
check("R3 ... with the log line", any("rear guard (RG1" in x for x in le), le[-4:])
cands = [un("A1.7", SWORD, PT[0] - AX[0] * 20, PT[1] - AX[1] * 20), un("A1.9", HOP, PT[0] - AX[0] * 90, PT[1] - AX[1] * 90),
         un("A1.20", CAV, PT[0] - AX[0] * 10, PT[1] - AX[1] * 10, kind="cav"), un("A1.21", MIS, *along(-12.0))]
pk = CW.rear_pick(te, se, cands, along(-30.0))
check("R4 rear cover by class order: the farther hoplite before the nearer sword, never cav or missiles",
      pk is not None and pk["id"] == "A1.9", pk and pk["id"])
check("R5 rear cover: no cavalry, missiles or general alone", CW.rear_pick(te, se, cands[2:] + [GEN], PT) is None)
# full step: a sword (no spear, no pike) in the reserve covers the rear of the engaged block (RG1 widened)
rear_e, front_e = un("E1.4", PRI, *along(-50.0)), un("E1.9", PRI, *along(45.0))
sword = un("A1.7", SWORD, *along(-110.0))
tf, lf = tactician(units_r + [sword, rear_e, front_e], roles={"A1.6": ("choke", "passage 0"), "A1.7": ("reserve", None)})
tf.siege_roles["A1.6"], tf.siege_roles["A1.7"] = ("choke", "passage 0"), ("reserve", None)
tf.choke = {"A1.6": dict(S0, t=0)}
for k in (101, 102, 103):
    tf.step(mkst(units_r + [sword, rear_e, front_e], k), {})
lines = [x for x in lf if "A1.7" in x and "Rear guard" in x]
check("R6 full step, front engaged: the free sword A1.7 covers the rear of A1.6 (RG1)",
      bool(lines) or "Rear guard" in str(tf.notes.get("A1.7", "")), (tf.notes.get("A1.7"), lf[-6:]))
check("R7 no new Tactician attributes", not any(k.startswith("sg1") for k in vars(tf)))
check("R8 the passage holder is not the rear guard", "Rear guard" not in str(tf.notes.get("A1.6", "")),
      tf.notes.get("A1.6"))

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
