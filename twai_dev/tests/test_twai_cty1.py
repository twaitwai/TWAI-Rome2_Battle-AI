"""test_twai_cty1.py - CTY1: the commander's city board in walled sieges, measure only (twai_citycmd.py, owner 06.12.).
Real city model of Brundisium (settlement_greek_ports/greek_port_a, small; gates North (106, 248), South (56, -232),
West (-104, 108), square (136, 37), knot n20 inside the West gate). Checks: hooks (SD1 stays the last writer), the
defence board on the SB1 gate scene (sector, blockade, pressure, street metres), the goals of both siege directions, log
volume and hysteresis, errors, field battles untouched, and the full step guard: Tactician.step gives the same orders,
abilities and tactician state with CTY1 on and off over multi tick defence and attack scenes.
Start: python twai_dev\\tests\\test_twai_cty1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import json
import os
import sys

import twai_citycmd as CTY
import twai_paths as P
import twai_stadt as S
import twai_streets as STR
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
HOP, MIL, HAS, PRI = "GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia", "Rom_Hastati", "Rom_Principes_Early_Allied"
FOOT, GEN, CAV = "Rom_Hastati", "Rom_General", "Rom_Equites"
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind=None):
    if kind is None:
        r = DB.role_of({"type": typ})
        kind = "cav" if T.is_cav(r) or r == "general" else "inf"
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": 0.0,
            "general": uid.endswith(".1")}


def mkst(units, tick, gate_h=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    if gate_h is not None:
        st["buildings"] = {65: {"health": gate_h, "owner": 1.0}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(ai="defender", kind="siege"):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": kind, "ai": ai, "text": "BATTLE TYPE SIEGE" if kind == "siege" else "BATTLE TYPE LAND"}
    if kind == "siege":
        td.city, td.city_ok, td.place_fn = city, True, city.place_of
    return td, log


def cty(log):
    return [x for x in log if x.startswith("CTY1")]


def gate_scene(e9=True, e5=(-100, 88)):
    us = [un("A1.1", HOP, 137, 33), un("A1.5", MIL, -39, 80), un("A1.3", HOP, -84, 85), un("A1.6", HOP, 20, 60),
          un("E1.5", PRI, e5[0], e5[1]), un("E1.11", HAS, -95, 100)]
    return us + ([un("E1.9", HAS, -80, 110)] if e9 else [])


def defender(units, ticks):
    td, log = tactician()
    for t in ticks:
        td.step(mkst(units, t), {})
    return td, log


def plain(v, depth=0):
    """Comparable view of tactician state: plain data only (objects by type name)."""
    if depth > 6:
        return "..."
    if isinstance(v, dict):
        return {str(k): plain(x, depth + 1) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    if isinstance(v, (list, tuple)):
        return [plain(x, depth + 1) for x in v]
    if isinstance(v, (set, frozenset)):
        return sorted(str(x) for x in v)
    if isinstance(v, int) and not isinstance(v, bool) and v > 10 ** 9:
        return "id()"   # memory addresses (VIS1 keys its cache by id(st)) differ between runs
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    return type(v).__name__


def state_of(td):
    return json.dumps(plain({k: v for k, v in td.__dict__.items() if k not in ("_cty1", "log")}), sort_keys=True)


def run(scene, on, ai="defender", gate_h=None, pre=None):
    """Full step over a scene [(tick, units)]: per tick the orders, abilities and the tactician state."""
    old = CTY.CTY1_ON
    CTY.CTY1_ON = on
    try:
        td, log = tactician(ai)
        out = []
        for k, (t, units) in enumerate(scene):
            r = td.step(mkst(units, t, gate_h), {})
            if pre and k == 0:
                pre(td)
            out.append((t, json.dumps(td.last_groups, sort_keys=True, default=str),
                        json.dumps(list(r[1]) if r else None, default=str), state_of(td)))
        return out, td, log
    finally:
        CTY.CTY1_ON = old


# ---------------------------------------------------------------- A. module and hooks
print("--- A. module and hooks")
check("A1 switch CTY1_ON is on by default (owner: new switches on)", CTY.CTY1_ON is True)
src = inspect.getsource(CTY)
check("A2 no import of twai_tactics (no cycle), board in its own attribute tac._cty1",
      "import twai_tactics" not in src and "tac._cty1 = m" in src)
fin, att = inspect.getsource(T.Tactician.siege_finish), inspect.getsource(T.Tactician.siege_attack_finish)
i_sl, i_ct, i_sd = fin.find("SL.after("), fin.find("CTY.update("), fin.find("SD.fence(")
j_sx, j_ct, j_ot = att.find("SX.groups("), att.find("CTY.update("), att.find('"others"')
check("A3 hooks: siege_finish after SN5b SL.after and before SD1 SD.fence (SD1 stays the last writer); siege attack after "
      "SX1, before the 'others' hold", 0 < i_sl < i_ct < i_sd and 0 < j_sx < j_ct < j_ot, (i_sl, i_ct, i_sd, j_sx, j_ct, j_ot))
hk = [ln for ln in (fin + att).splitlines() if "CTY." in ln]
check("A4 the hooks only call CTY.update (it returns nothing the tactician uses): 4 lines",
      len(hk) == 4 and all("groups =" not in ln for ln in hk), hk)

# ---------------------------------------------------------------- B. defence board (SB1 gate scene)
print("--- B. defence board, SB1 gate scene (A1.3 West gate block and A1.5 passage at n20 against E1.5, E1.11, E1.9)")
td, log = defender(gate_scene(), range(50, 61))
bd = CTY.board(td)
sec = next((s for s in (bd or {}).get("sectors", []) if s["name"] == "n20"), None)
check("B1 board: side defence, sector n20 with the three enemies, own A1.3+A1.5, contact, class weak",
      bd and bd["side"] == "defence" and sec and sorted(sec["foes"]) == ["E1.11", "E1.5", "E1.9"]
      and sorted(sec["own"]) == ["A1.3", "A1.5"] and sec["contact"] and sec["cls"] == "weak", (bd or {}).get("sectors"))
blk = next((b for b in (bd or {}).get("blocks", []) if "A1.3" in b["units"]), None)
check("B2 blockade n20 A1.3+A1.5: enemy power over 1.5 x own (SB1 rule): pressure yes",
      blk and blk["key"] == "n20" and blk["pressure"] and blk["ep"] >= 1.5 * blk["op"], blk)
p = STR.path(city, {20: 0.0}, city.node_at(136, 37, near_m=80.0))
check("B3 street metres to the square: the street net way from knot n20 (RG1 net_d)",
      sec and p and abs(sec["sq_m"] - p[0]) < 1.0, (sec and sec["sq_m"], p and p[0]))
check("B4 goal hold the blockades, sector n20 under pressure",
      bd and bd["goal"]["goal"] == "hold the blockades" and bd["goal"]["sector"] == "n20", bd and bd["goal"])
L = cty(log)
check("B5 log at the first board: goal, sector and block line, then quiet for the next 10 s (no spam)",
      len(L) == 3 and L[0].startswith("CTY1: goal hold the blockades") and L[1].startswith("CTY1: sector n20: enemy")
      and L[2].startswith("CTY1: block n20 A1.3+A1.5"), L)
for t in range(61, 112):
    td.step(mkst(gate_scene(), t), {})
check("B6 periodic log every 60 s (one more dump at tick 110)", len(cty(log)) == 6, cty(log))

# ---------------------------------------------------------------- C. hysteresis of a change
print("--- C. a change is logged only after it held 5 s")
td, log = defender(gate_scene(), range(50, 52))
n0 = len(cty(log))
far = gate_scene(e9=False) + [un("E1.9", HAS, 300, 0)]   # E1.9 leaves the gate fight for the east of the town
for t in range(52, 56):
    td.step(mkst(far, t), {})
n4 = len(cty(log))
for t in range(56, 59):
    td.step(mkst(far, t), {})
check("C1 a new sector (E1.9 alone in the east) is not logged in its first 4 s, but after it held 5 s",
      n4 == n0 and len(cty(log)) > n4 and any("enemy E1.9" in x for x in cty(log)[n4:]), cty(log))

# ---------------------------------------------------------------- D. goals
print("--- D. goals of the defence and the attack")
out = [un("A1.1", HOP, 137, 33), un("A1.3", HOP, -84, 85), un("E1.5", PRI, -423, 338), un("E1.9", HAS, -400, 300)]
td, log = defender(out, range(50, 53))
check("D1 defence, no enemy inside on the ground: hold the walls", CTY.board(td)["goal"]["goal"] == "hold the walls",
      CTY.board(td)["goal"])


def fb_goal(line, own_men):
    tdx, _lg = tactician()
    us = [un("A1.1", HOP, 137, 33, own_men), un("A1.3", HOP, 60, 30, own_men), un("E1.5", PRI, -60, 80),
          un("E1.11", HAS, -70, 95), un("E1.9", HAS, -50, 100)]
    tdx.step(mkst(us, 50), {})
    tdx.fb = {"line": line, "since": 50, "rear": None, "rear_t": None, "n": 1, "why": "test"}
    return CTY.build(tdx, mkst(us, 51), tdx.foes(mkst(us, 51)))["goal"]["goal"]


check("D2 defence, the fall back reached the square (fb line None): hold the square", fb_goal(None, 150) == "hold the square")
check("D3 defence, walls lost and own power inside under 0.67 x the enemy's: win time",
      fb_goal({"pt": (20, 60), "face": (-60, 80), "width": 30}, 30) == "win time")
ARM = [un("A1.1", GEN, -423, 338, 48), un("A1.2", FOOT, -413, 218, 144), un("A1.3", FOOT, -416, 188, 144)]
AFOE = [un("E1.1", GEN, 300, 0, 60), un("E1.2", FOOT, 136, 37)]


def att_goal(own_extra, foe_extra=()):
    ta, _lg = tactician("attacker")
    ta.step(mkst(ARM + AFOE, 1, 0.0), {})
    ta.siege_attack.phase, ta.siege_attack.phase_t = "city", 1
    ta.step(mkst(ARM + AFOE + list(own_extra) + list(foe_extra), 2, 0.0), {})
    return CTY.board(ta)


check("D4 attack, no own foot inside: take the gate", att_goal([])["goal"]["goal"] == "take the gate", att_goal([])["goal"])
g5 = att_goal([un("A1.4", FOOT, -71, 84), un("A1.8", CAV, 20, 60)], [un("E1.3", FOOT, -60, 80)])
check("D5 attack, own foot pins E1.3 at n20 and the rider A1.8 is free inside: pin and flank (sector n20)",
      g5["goal"]["goal"] == "pin and flank" and g5["goal"]["sector"] == "n20" and g5["side"] == "attack", g5["goal"])
g6 = att_goal([un("A1.4", FOOT, 130, 40)], [])
g6b = att_goal([un("A1.4", FOOT, 136, 120)], [])
check("D6 attack, own foot inside: at the square and no enemy there = hold the square, else take the square",
      g6["goal"]["goal"] == "take the square" and g6b["goal"]["goal"] == "take the square"
      and att_goal([un("A1.4", FOOT, 130, 40)], [])["goal"]["sector"] == "square", (g6["goal"], g6b["goal"]))
AFOE2 = [un("E1.1", GEN, 300, 0, 60), un("E1.2", FOOT, -300, -300)]
ta, _lg = tactician("attacker")
ta.step(mkst(ARM + AFOE2, 1, 0.0), {})
ta.siege_attack.phase, ta.siege_attack.phase_t = "city", 1
ta.step(mkst(ARM + AFOE2 + [un("A1.4", FOOT, 130, 40)], 2, 0.0), {})
check("D7 attack, own foot at the square and no enemy within 60 m: hold the square",
      CTY.board(ta)["goal"]["goal"] == "hold the square", CTY.board(ta)["goal"])

# ---------------------------------------------------------------- E. full step guard: orders identical on and off
print("--- E. full step guard: the same orders, abilities and tactician state with CTY1 on and off")


def def_scene():
    out = []
    for k, t in enumerate(range(50, 90)):
        e5 = (-100 + 1.5 * k, 88 - 0.3 * k)
        us = gate_scene(e9=k < 25, e5=e5)
        for u in us:
            if u["id"] == "A1.3":
                u["men"] = max(40, 150 - 2 * k)
            if u["id"] == "E1.11":
                u["men"] = max(30, 150 - 3 * k)
        out.append((t, us))
    return out


def att_scene():
    out = [(1, ARM + AFOE)]
    track = [(-250, 40), (-150, 70), (-71, 84), (-30, 70), (43, 12), (90, 30)]
    for k in range(2, 30):
        p = track[min(len(track) - 1, k // 5)]
        out.append((k, ARM + AFOE + [un("A1.4", FOOT, p[0], p[1]), un("A1.8", CAV, p[0] + 10, p[1] - 15)]
                    + ([un("E1.3", FOOT, p[0] + 15, p[1])] if 8 <= k <= 20 else [])))
    return out


on, tdo, lgo = run(def_scene(), True)
off, tdf, lgf = run(def_scene(), False)
check("E1 defence scene, 40 ticks: per tick identical orders and abilities with CTY1 on and off",
      [x[:3] for x in on] == [x[:3] for x in off] and len(on) == 40,
      next(((a[0]) for a, b in zip(on, off) if a[:3] != b[:3]), None))
check("E2 ... and identical tactician state apart from tac._cty1", [x[3] for x in on] == [x[3] for x in off],
      next(((a[0]) for a, b in zip(on, off) if a[3] != b[3]), None))
check("E3 ... and the same log apart from the CTY1 lines (CTY1 logged, off: none and no tac._cty1)",
      [x for x in lgo if not x.startswith("CTY1")] == lgf and cty(lgo) and not cty(lgf)
      and getattr(tdf, "_cty1", None) is None, (len(lgo), len(lgf)))


def att_pre(t):
    t.siege_attack.phase, t.siege_attack.phase_t = "city", 1


ao, tao, lao = run(att_scene(), True, "attacker", 0.0, att_pre)
af, taf, laf = run(att_scene(), False, "attacker", 0.0, att_pre)
check("E4 attack scene, 29 ticks (outside, through the West gate to the square): identical orders, abilities, state",
      ao == af and len(ao) == 29, next(((a[0]) for a, b in zip(ao, af) if a != b), None))
check("E5 ... the attack board logged its goals (take the gate first, later the square or pin and flank)",
      any("goal take the gate" in x for x in cty(lao)) and len({x.split("(")[0] for x in cty(lao) if "goal" in x}) >= 2,
      cty(lao))

# ---------------------------------------------------------------- F. errors, field battle
print("--- F. errors and field battles")
old_f = STR.fronts


def boom(*a, **k):
    raise ValueError("test")


STR.fronts = boom
try:
    eo, teo, leo = run(def_scene()[:5], True)
finally:
    STR.fronts = old_f
check("F1 an error inside the board: one 'CTY1: error' line, orders as with the switch off, no exception",
      [x[:3] for x in eo] == [x[:3] for x in off[:5]] and len([x for x in leo if x.startswith("CTY1: error")]) == 1,
      [x for x in leo if x.startswith("CTY1")])
tf, lf = tactician(kind="field")
for t in range(50, 55):
    tf.step(mkst(gate_scene(), t), {})
check("F2 field battle: no city board, no CTY1 line", getattr(tf, "_cty1", None) is None and not cty(lf), cty(lf))

print("RESULT cty1: %d checks, %d FAIL%s" % (N[0], len(fails), (": " + "; ".join(fails)) if fails else ""))
sys.exit(len(fails))
