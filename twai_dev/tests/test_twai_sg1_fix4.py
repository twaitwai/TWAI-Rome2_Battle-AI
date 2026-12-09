"""test_twai_sg1_fix4.py: SG1 fix 08.12. (4) (owner game test 20261208_232317, Taras): no back and forth before the
walls are reached. A tower whose projected wall point touched a gate for a moment kept the gate name in its carrier
guess (the 15-vote majority said tower). block_gates counted it as "tower E1.12 heads for it", A1.3 marched to the
West gate and gave it up 34 s later. With SG1_GATE_ON only a ram makes a gate busy by its equipment; real threats
(ram, foot within 80 m, enemy on the wall near the gate) still re-pick at once. Real city model, assumed units.
Start: python twai_dev\\tests\\test_twai_sg1_fix4.py"""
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
NOWALL = tempfile.mkdtemp(prefix="sg1f4_")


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


def tactician(units, tick=50):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.game_dir = NOWALL
    td.caps = set(CAPS)
    td.step(mkst(units, tick), {})
    return td, log


SG_ = next(gg for gg in city.gates if gg["name"] == "South gate")
GP = tuple(SG_["pos"])
NODES = list(city.nodes.values()) if isinstance(city.nodes, dict) else list(city.nodes)
CX, CZ = sum(n["c"][0] for n in NODES) / len(NODES), sum(n["c"][1] for n in NODES) / len(NODES)
OUT = (GP[0] - CX, GP[1] - CZ)
OUT = (OUT[0] / math.hypot(*OUT), OUT[1] / math.hypot(*OUT))
GEN = un("A1.1", HOP, 136, 37)


def outside(m):
    return (GP[0] + OUT[0] * m, GP[1] + OUT[1] * m)


def carrier(kind, gate):
    return {"kind": kind, "point": GP, "eta": 150.0, "gate": gate, "why": "narrow (engine)"}


def run(foe, cg_seq, tick0=60, wall=None, dock=False):
    """block_gates over several ticks with the given carrier guess per tick (None = no carrier guess)."""
    td, _lg = tactician([GEN, foe])
    td.block_need, td.block_need_t = {}, {}
    seen = []
    for i, cg in enumerate(cg_seq):
        st = mkst([GEN, foe], tick0 + i)
        td.carriers = {foe["id"]: cg} if cg is not None else {}
        if dock:   # an attack shows itself elsewhere (a tower dock far from the gate), so the gate rules apply
            td.dock_threats = [{"dock": (CX, CZ), "kind": "tower", "eta": 10.0}]
        if wall is not None:
            td.wall_foes_now = [st["by_id"][foe["id"]]] if wall[i] else []
        got = td.block_gates(st, [st["by_id"][foe["id"]]], set())
        seen.append(("South gate" in got, td.block_need.get("South gate", ""), "South gate" in td.block_need_t))
    return td, seen


TOW = un("E1.12", PRI, *outside(300))
# ---------------------------------------------------------------- tower with a stale gate name
td1, s1 = run(TOW, [carrier("tower", "South gate")])
check("F1 a tower with the gate name (projection touched it): no block at the South gate", not s1[0][0], s1)
check("F2 no reason stamp, so the 30 s keep never starts", not s1[0][2], td1.block_need_t)
check("F3 no 'tower ... heads for it' reason", "tower" not in s1[0][1], s1)
FL = [carrier("tower", "South gate"), carrier("tower", None), carrier("tower", "South gate"), carrier("tower", None),
      carrier("tower", "South gate")]
td2, s2 = run(TOW, FL)
check("F4 the gate name flickers on the tower for 5 ticks: the gate is never blocked", not any(x[0] for x in s2), s2)
check("F5 flicker: no block reason and no keep stamp on any tick", not any(x[1] or x[2] for x in s2), s2)
td3, s3 = run(TOW, [carrier("ladder", "South gate")])
check("F6 a ladder carrier 300 m out with the gate name: no block (foot rule decides)", not s3[0][0], s3)
# ---------------------------------------------------------------- real threats still re-pick
RAM = un("E1.7", PRI, *outside(300))
td4, s4 = run(RAM, [carrier("ram", "South gate")])
check("R1 a ram heading for the South gate: block at once", s4[0][0] and "ram E1.7 heads for it" in s4[0][1], s4)
check("R2 the ram stamps the reason (keep timer starts)", s4[0][2], td4.block_need_t)
td5, s5 = run(RAM, [carrier("tower", "South gate"), carrier("tower", "South gate"), carrier("ram", "South gate")])
check("R3 tower flicker first, then the votes say ram: block on that tick", (not s5[0][0]) and (not s5[1][0]) and s5[2][0],
      s5)
td6, s6 = run(un("E1.12", PRI, *outside(300)), [carrier("ram", "South gate"), carrier("tower", "South gate")])
check("R4 a real ram reason holds the 30 s keep even if the guess flips to tower", s6[1][0], s6)
FOOT = un("E1.12", PRI, *outside(60))
td7, s7 = run(FOOT, [carrier("tower", "South gate")])
check("R5 tower guess but enemy foot 60 m from the gate: block by the foot rule", s7[0][0] and "enemy foot" in s7[0][1],
      s7)
FAR = un("E1.12", PRI, *outside(120))
td8, s8 = run(FAR, [carrier("ladder", "South gate")])
check("R6 ladder carrier 120 m out (outside 80 m): no block", not s8[0][0], s8)
WALLF = un("E1.13", PRI, GP[0] - OUT[0] * 20.0, GP[1] - OUT[1] * 20.0)
td9, s9 = run(WALLF, [None], wall=[True])
check("R7 enemy at the gate on the wall or inside: block at once", s9[0][0] and s9[0][2], s9)
# ---------------------------------------------------------------- switch and side effects
CW.SG1_GATE_ON = False
try:
    td10, s10 = run(TOW, [carrier("tower", "South gate")], dock=True)
finally:
    CW.SG1_GATE_ON = True
check("S1 switch SG1_GATE_ON off: the old behaviour (tower with gate name blocks)", s10[0][0] and "tower" in s10[0][1],
      s10)
check("S2 switch back on after the test", CW.SG1_GATE_ON is True)
td11, _ = tactician([GEN, TOW])
td11.carriers = {"E1.12": carrier("tower", "South gate")}
sec = td11.fight_sectors(mkst([GEN, TOW], 61))
check("S3 fight_sectors: no ram sector from the tower guess (unchanged)", not any(s["kind"] == "ram" for s in sec), sec)
td11.carriers = {"E1.7": carrier("ram", "South gate")}
sec2 = td11.fight_sectors(mkst([GEN, TOW], 62))
check("S4 fight_sectors: a ram still makes a ram sector at the gate", any(s["kind"] == "ram" for s in sec2), sec2)
check("S5 thresholds unchanged: keep 30 s, gate foot 80 m", T.SIEGE_GATE_KEEP_S == 30 and CW.SG1_GATE_FOOT_M == 80.0,
      (T.SIEGE_GATE_KEEP_S, CW.SG1_GATE_FOOT_M))
check("S6 no new Tactician attributes for this fix", not [a for a in vars(td11) if a.lower().startswith("sg1f")])

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
