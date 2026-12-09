"""test_twai_sg1_fix2.py: SG1 fix 08.12. (2) (owner decisions after game test 20261208_204318, Taras, greek_port_a small,
TWAI defends). K: the class order pikes, hoplites, spears, swords beats distance; the only exception is a unit at a
critical spot (holding, or the others there not strong without it), then the next melee class goes (never cavalry or
missiles). N: a gate gets a block only on a threat at that gate (no "nearest enemy" precaution). R: a passage holder
keeps its passage for, and attacks, ground enemies behind it within SG1_REAR_M. Real city model, assumed units.
Start: python twai_dev\\tests\\test_twai_sg1_fix2.py"""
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
HOP, SPEAR, SWORD, PRI = "GAR_Gre_Garrisoned_Hoplites", "Car_Libyan_Spears", "Gal_Shortswordsmen", "Rom_Principes_Early_Allied"
CAV, MIS = "Rom_Equites", "Rom_Leves"
NOWALL = tempfile.mkdtemp(prefix="sg1f2_")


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


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(units, tick=50, roles=None):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.game_dir = NOWALL
    td.caps = set(CAPS)
    for k, v in (roles or {}).items():
        td.siege_roles[k] = v
    td.step(mkst(units, tick), {})
    return td, log


def blocks(t):
    return {u: g for u, (r, g) in t.siege_roles.items() if r == "block"}


S0 = next(c for c in city.chokes(tuple(city.nodes[20]["c"])) if c["kind"] == "street" and c["id"] == 0)
S0E = next(e for e in city.streets if e["id"] == 0)
PT = tuple(S0["pt"])
AXIS = (S0E["line"][0][0] - S0E["line"][-1][0], S0E["line"][0][1] - S0E["line"][-1][1])   # towards the enemy side
AX = (AXIS[0] / math.hypot(*AXIS), AXIS[1] / math.hypot(*AXIS))
GEN = un("A1.1", HOP, 136, 37)
SG = next(gg for gg in city.gates if gg["name"] == "South gate")
GP = tuple(SG["pos"])
CX = sum(n["c"][0] for n in city.nodes.values()) / len(city.nodes) if isinstance(city.nodes, dict) else \
    sum(n["c"][0] for n in city.nodes) / len(city.nodes)
CZ = sum(n["c"][1] for n in city.nodes.values()) / len(city.nodes) if isinstance(city.nodes, dict) else \
    sum(n["c"][1] for n in city.nodes) / len(city.nodes)
OUT = (GP[0] - CX, GP[1] - CZ)
OUT = (OUT[0] / math.hypot(*OUT), OUT[1] / math.hypot(*OUT))


def outside(m):
    return (GP[0] + OUT[0] * m, GP[1] + OUT[1] * m)


SOUTH_FOES = [un("E1.5", PRI, *outside(70)), un("E1.14", PRI, *outside(75))]   # enemy foot at the South gate (fix (3): 80 m)

# ---------------------------------------------------------------- K: class order, critical spot
tk, lk = tactician([GEN, un("A1.6", HOP, PT[0], PT[1]), un("A1.4", SPEAR, 70, -150)] + SOUTH_FOES)
sk = mkst([GEN, un("A1.6", HOP, PT[0], PT[1]), un("A1.4", SPEAR, 70, -150), un("A1.7", SWORD, 75, -155)], 60)
w6, w4 = CW.walk_m(tk, PT, GP), CW.walk_m(tk, (70, -150), GP)
pick = CW.gate_holder(tk, [sk["by_id"]["A1.4"], sk["by_id"]["A1.6"]], GP, lambda u: 1.0)
check("K1 class order beats distance: the hoplite %.0f m away beats the spear %.0f m away (old 150 m band gone)"
      % (w6, w4), pick and pick["id"] == "A1.6" and w6 - w4 > 150.0, (pick and pick["id"], w6, w4))
pick2 = CW.gate_holder(tk, [sk["by_id"]["A1.7"], sk["by_id"]["A1.4"]], GP, lambda u: 9.0 if u["id"] == "A1.7" else 1.0)
check("K2 a spear beats a stronger sword at the same place", pick2 and pick2["id"] == "A1.4", pick2 and pick2["id"])
blk = blocks(tk)
check("K3 full step, A1.6 free: the hoplite takes the South gate block across the city (%s)" % blk,
      blk.get("A1.6") == "South gate" and "A1.4" not in blk, blk)
E9 = un("E1.9", PRI, PT[0] + AX[0] * 15.0, PT[1] + AX[1] * 15.0)   # in contact with A1.6
sc = mkst([GEN, un("A1.6", HOP, PT[0], PT[1]), un("A1.4", SPEAR, 70, -150), E9], 60)
check("K4 critical: A1.6 holds against E1.9 (15 m)", CW.critical(tk, sc, sc["by_id"]["A1.6"]))
check("K5 not critical: A1.4 without an enemy at hand", not CW.critical(tk, sc, sc["by_id"]["A1.4"]))
E8 = un("E1.8", PRI, PT[0] + AX[0] * 60.0, PT[1] + AX[1] * 60.0)   # at hand, no contact
alone = mkst([GEN, un("A1.6", HOP, PT[0], PT[1]), E8], 61)
helped = mkst([GEN, un("A1.6", HOP, PT[0], PT[1]), un("A1.2", HOP, PT[0] - 5, PT[1] + 5),
               un("A1.3", HOP, PT[0] + 5, PT[1] - 5), un("A1.8", HOP, PT[0] - 8, PT[1] - 8), E8], 61)
check("K6 E1.8 60 m away, A1.6 alone: leaving would tip the ratio there, critical",
      CW.critical(tk, alone, alone["by_id"]["A1.6"]))
tk2, _l2 = tactician([GEN] + SOUTH_FOES)
check("K7 E1.8 60 m away, three hoplites stay strong without A1.6: not critical (power from stats)",
      not CW.critical(tk2, helped, helped["by_id"]["A1.6"]))
roles = {"A1.6": ("reserve", None), "A1.4": ("reserve", None)}
tc, lc = tactician([GEN, un("A1.6", HOP, PT[0], PT[1]), un("A1.4", SPEAR, 70, -150), E9,
                    un("A1.20", CAV, GP[0] - OUT[0] * 20, GP[1] - OUT[1] * 20, kind="cav"),
                    un("A1.21", MIS, GP[0] - OUT[0] * 25, GP[1] - OUT[1] * 25)] + SOUTH_FOES, roles=roles)
bc = blocks(tc)
check("K8 full step, A1.6 critical: the next melee class (spear A1.4) takes the gate, not the nearer cav or "
      "missiles (%s)" % bc, bc.get("A1.4") == "South gate" and bc.get("A1.6") != "South gate"
      and not ({"A1.20", "A1.21"} & set(bc)), bc)
sr = {"A1.4": ("reserve", None), "A1.6": ("reserve", None)}
pool = CW.street_pool(tc, sc, sr, [sc["by_id"]["A1.6"], sc["by_id"]["A1.4"]], lambda u: True)
check("K9 street pool: A1.6 critical, the spear class comes next", [u["id"] for u in pool or []] == ["A1.4"],
      pool and [u["id"] for u in pool])
check("K10 log line: the critical unit stays", any("A1.6 stays at its critical spot" in x for x in lc), lc[-5:])

# ---------------------------------------------------------------- N: a gate block only on a threat at that gate
FAR = [un("E1.5", PRI, *outside(197)), un("E1.14", PRI, *outside(205))]


def need(foes, strict=True, shown=True):
    """Block need after the attack has shown itself (SG1 memory 'shown'), with A1.4 in the reserve."""
    CW.SG1_GATE_ON = strict
    try:
        t, lg = tactician([GEN, un("A1.4", SPEAR, 70, -150)] + foes)
        for uid in [k for k, (r, _g) in t.siege_roles.items() if r == "block"]:
            t.siege_roles[uid] = ("reserve", None)
        t.block_need, t.block_need_t = {}, {}
        CW.mem(t)["shown"] = 1 if shown else 0
        s = mkst([GEN, un("A1.4", SPEAR, 70, -150)] + foes, 51)
        t.step(s, {})
        return set(t.block_need), t, lg
    finally:
        CW.SG1_GATE_ON = True


n1, t1, _ = need(FAR)
check("N1 enemy foot 197 m out (the Taras South gate), no fight sector yet: no gate block (%s)" % sorted(n1),
      "South gate" not in n1 and not blocks(t1), (n1, blocks(t1)))
n2, t2, _ = need(SOUTH_FOES)
check("N2 enemy foot 70 m out at the South gate: the gate needs a block (%s)" % t2.block_need.get("South gate"),
      "South gate" in n2 and "enemy foot" in t2.block_need.get("South gate", ""), t2.block_need)
check("N3 ... and a melee unit takes it", blocks(t2).get("A1.4") == "South gate", blocks(t2))
n3, t3, _ = need(FAR, strict=False)   # owner 08.12.: SG1_GATE_ON pinned off for the old precaution scene
check("N4 switch SG1_GATE_ON off: the old precaution block at the nearest gate",
      "South gate" in n3 and t3.block_need.get("South gate") == "nearest enemy", t3.block_need)
n5, t5, _ = need(FAR, shown=False)
check("N5 fix (3): before the attack shows itself no precaution block either (owner 08.12.)",
      "nearest enemy" not in t5.block_need.values() and not blocks(t5), t5.block_need)

# ---------------------------------------------------------------- R: rear enemy attacked
units_r = [GEN, un("A1.6", HOP, PT[0], PT[1])]


def choke_run(extra):
    t, lg = tactician(units_r + extra)
    t.siege_roles["A1.6"] = ("choke", "passage 0")
    t.choke = {"A1.6": dict(S0, t=0)}
    s = mkst(units_r + extra, 100)
    t.choke_assign(s, t.siege_roles, lambda u: True, lambda u: True, set())
    return t, lg, s


B120 = (PT[0] - AX[0] * 120.0, PT[1] - AX[1] * 120.0)
B170 = (PT[0] - AX[0] * 170.0, PT[1] - AX[1] * 170.0)
F120 = (PT[0] + AX[0] * 120.0, PT[1] + AX[1] * 120.0)
tr, lr, sr1 = choke_run([un("E1.4", PRI, *B120)])
inside = [e for e in tr.foes(sr1) if tr.foe_in(e)]
check("R1 E1.4 120 m behind (measured 128 m in the log): A1.6 keeps the passage", "A1.6" in tr.choke,
      tr.siege_roles.get("A1.6"))
g = tr.choke_group(sr1["by_id"]["A1.6"], inside, lambda uid, e: None) if "A1.6" in tr.choke else {}
check("R2 ... and attacks E1.4 in its rear", g.get("task") == "attack" and g.get("target") == "E1.4", g)
tf, lf, sf = choke_run([un("E1.4", PRI, *F120)])
check("R3 E1.4 120 m in front: no keep, A1.6 leaves as before", "A1.6" not in tf.choke, tf.siege_roles.get("A1.6"))
tb, lb, sb = choke_run([un("E1.4", PRI, *B170)] if city.is_inside(*B170) is True else [])
check("R4 E1.4 170 m behind (beyond SG1_REAR_M %.0f m): not kept" % CW.SG1_REAR_M, "A1.6" not in tb.choke,
      tb.siege_roles.get("A1.6"))
check("R5 no new Tactician attributes", not any(k.startswith("sg1") for k in vars(tr)))

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
