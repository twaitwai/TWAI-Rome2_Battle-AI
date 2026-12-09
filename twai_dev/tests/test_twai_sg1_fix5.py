"""test_twai_sg1_fix5.py: SG1 fix 08.12. (5) (owner 08.12.: "can we see whether a gate takes fire damage? At 100 %
it is open like a rammed gate"). The bridge sends the gate health (b= line, 0..1) every 5 s. A gate whose health falls
by SG1_BURN_DROP within SG1_BURN_S (torches, fire arrows, a ram) is busy and gets its block before it opens, even when
no enemy foot is within 80 m. A steady gate is quiet. Real city model, assumed units.
Start: python twai_dev\tests\test_twai_sg1_fix5.py"""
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
HOP, PRI = "GAR_Gre_Garrisoned_Hoplites", "Rom_Principes_Early_Allied"
NOWALL = tempfile.mkdtemp(prefix="sg1f5_")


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


def mkst(units, tick, hp=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    if hp is not None:
        st["buildings"][SG_["k"]] = {"health": hp, "owner": 1}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


SG_ = next(gg for gg in city.gates if gg["name"] == "South gate")
GP = tuple(SG_["pos"])
NODES = list(city.nodes.values()) if isinstance(city.nodes, dict) else list(city.nodes)
CX, CZ = sum(n["c"][0] for n in NODES) / len(NODES), sum(n["c"][1] for n in NODES) / len(NODES)
OUT = (GP[0] - CX, GP[1] - CZ)
OUT = (OUT[0] / math.hypot(*OUT), OUT[1] / math.hypot(*OUT))
GEN = un("A1.1", HOP, 136, 37)


def outside(m):
    return (GP[0] + OUT[0] * m, GP[1] + OUT[1] * m)


def run(foe, hps, tick0=60, step=5):
    """block_gates every `step` s with the given South gate health per call (None = no b= line)."""
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.game_dir = NOWALL
    td.caps = set(CAPS)
    td.step(mkst([GEN, foe], 50), {})
    td.block_need, td.block_need_t = {}, {}
    seen = []
    for i, hp in enumerate(hps):
        st = mkst([GEN, foe], tick0 + i * step, hp)
        td.carriers = {}
        got = td.block_gates(st, [st["by_id"][foe["id"]]], set())
        seen.append(("South gate" in got, td.block_need.get("South gate", "")))
    return td, seen


ARCH = un("E1.5", PRI, *outside(120))   # 120 m out: outside the 80 m foot rule
# ---------------------------------------------------------------- steady gate: quiet
td1, s1 = run(ARCH, [1.0, 1.0, 1.0, 1.0])
check("B1 steady gate health 100 %, enemy 120 m out: no block", not any(x[0] for x in s1), s1)
check("B2 no 'under attack' reason on a steady gate", not any("under attack" in x[1] for x in s1), s1)
td2, s2 = run(ARCH, [1.0, 0.99, 0.98, 0.98])
check("B3 a drop below SG1_BURN_DROP (2 %) is no attack", not any(x[0] for x in s2), s2)
# ---------------------------------------------------------------- burning gate: busy before it opens
td3, s3 = run(ARCH, [1.0, 0.97, 0.93, 0.88])
check("B4 health 100 -> 93 % within 30 s: the gate is busy (block)", s3[2][0], s3)
check("B5 the reason names the attack on the gate", "gate under attack" in s3[2][1], s3)
check("B6 not busy on the first tick (no drop yet)", not s3[0][0], s3)
check("B7 the reason stamps the keep timer", "South gate" in td3.block_need_t, td3.block_need_t)
# ---------------------------------------------------------------- slow drop outside the window
td4, s4 = run(ARCH, [1.0, 0.98, 0.96, 0.94, 0.92, 0.90, 0.88, 0.86], step=15)
check("B8 a slow fall of 2 % every 15 s (4 % per 30 s) stays quiet (below SG1_BURN_DROP)", not any(x[0] for x in s4), s4)
td4b, s4b = run(ARCH, [1.0] + [0.95] * 15)   # 5 s apart: reason until 30 s after the fall, keep 30 s more
check("B10 after the fall stops, the block holds by the 30 s keep and then ends",
      s4b[1][0] and s4b[6][0] and not s4b[-1][0], s4b)
# ---------------------------------------------------------------- open gate with nobody near: owner rule stays
FAR = un("E1.9", PRI, *outside(400))
td5, s5 = run(FAR, [0.0, 0.0])
check("B9 gate at 0 % with no enemy within 150 m: not busy (owner 08.12.)", not any(x[0] for x in s5), s5)
# ---------------------------------------------------------------- switch
CW.SG1_BURN_ON = False
td6, s6 = run(ARCH, [1.0, 0.97, 0.93, 0.88])
check("S1 switch SG1_BURN_ON off: a falling gate is quiet (old behaviour)", not any(x[0] for x in s6), s6)
CW.SG1_BURN_ON = True
check("S2 switch back on", CW.SG1_BURN_ON is True)
CW.SG1_GATE_ON = False
td7, s7 = run(ARCH, [1.0, 0.97, 0.93, 0.88])
check("S3 SG1_GATE_ON off: the burn reason is not used (strict rules only)",
      not any("under attack" in x[1] for x in s7), s7)
CW.SG1_GATE_ON = True
check("S4 thresholds: drop 5 %, window 30 s", CW.SG1_BURN_DROP == 0.05 and CW.SG1_BURN_S == 30.0)
check("S5 the memory lives in tac._sg1_gate_hp only", isinstance(getattr(td3, "_sg1_gate_hp", None), dict))

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
