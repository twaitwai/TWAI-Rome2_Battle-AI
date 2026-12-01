"""Z13z11f (owner 09.11. 20:38 after G13w10, Brundisium defence: "the general must fall back faster, he was caught and
destroyed; he must always stand behind the next street blockade, and so must all missiles, right behind it, as soon as they
come down from the walls and touch the ground; one archer unit was ordered back and forth on the ground"; trace: the general
stood "55 m behind the fight" at (-84, 58), 30 m from the enemy at the broken West gate, and routed at 20:26:09; A1.13 got 25
task changes in 6 min and did not shoot from 20:20 to 20:25). Tests of SIEGE_BEHIND_BLOCK in greek_port_a (Brundisium):
1. the next street blockade is the West gate block; missiles on the ground right behind it, one behind the other; the general
   behind them, at least SIEGE_BB_GEN_CLEAR_M from every enemy inside;
2. no back and forth: 30 ticks with the enemy moving about give each missile one spot and no attack order;
3. the enemy gets past the block: the next blockade is the passage, everyone moves back behind it;
4. the walls are lost: the fall back line is the blockade;
5. the old rule shows the G13w10 fault (the general near the enemy, the missiles get attack orders and new spots).
Needs the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_z13z11f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


import twai_paths as P    # noqa: E402
import twai_exec as X     # noqa: E402
import twai_tactics as T  # noqa: E402

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS or not os.path.isdir(KARTEN):
    print("SKIP  (no maps or no twai_units.json)")
    sys.exit(0)
import twai_stadt as S  # noqa: E402
DB = T.UnitDB(UNITS)
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
SQ = tuple(city.plaza)


def un(uid, typ, x, z, men=150, alt=2.3):
    t = typ.lower()
    return {"id": uid, "side": uid[0], "kind": "inf", "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": alt, "bearing": 90.0, "general": uid == "A1.1",
            "spear": any(w in t for w in X.SPEAR_WORDS)}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {65: {"health": 0.0, "owner": -1}},
          "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tac(logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    t.city, t.city_ok, t.place_fn = city, True, city.place_of
    t.caps = set(CAPS)
    return t


def d2(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def grp(t, uid):
    return next((g for g in (t.last_groups or []) if uid in g.get("units", [])), None)


OWN = [un("A1.1", "GAR_Gre_Garrisoned_Hoplites", -84, 58), un("A1.2", "GAR_Gre_Citizen_Militia", 60, 60),
       un("A1.3", "GAR_Gre_Citizen_Militia", 70, 30), un("A1.4", "GAR_Gre_Citizen_Militia", -80, 95),
       un("A1.13", "GAR_Gre_Local_Archers", -64, 114, 132), un("A1.14", "GAR_Gre_Local_Archers", -50, 120, 132)]
FOES = [un("E1.1", "Rom_Hastati", -140, 110), un("E1.2", "Rom_Hastati", -150, 100), un("E1.3", "Rom_Principes", -200, 60)]


def run(t, own, foes, k0, n, wiggle=False):
    log = {"A1.13": [], "A1.14": [], "A1.1": []}
    for k in range(k0, k0 + n):
        fs = [dict(f, x=f["x"] + (4 * ((k + i) % 3) - 4 if wiggle else 0), z=f["z"] + (3 * ((k + 2 * i) % 3) - 3 if wiggle else 0))
              for i, f in enumerate(foes)]
        t.step(mkst(own + fs, k), {})
        for uid in log:
            g = grp(t, uid)
            log[uid].append((g["task"], tuple(round(v) for v in g["to"]) if g and g.get("to") else None) if g else None)
    return log


print("--- 1. the next street blockade: missiles right behind it, the general behind them")
L = []
t = tac(L)
lg = run(t, OWN, FOES, 30, 30)
bb = t.bb
check("the next blockade is the block A1.4 at the West gate (%s)" % (bb and bb[0],), bb is not None and bb[0] == "block West gate", bb)
check("log: the next street blockade is", any("the next street blockade is the block A1.4" in s for s in L), L[-3:])
s13, s14, sg = t.bb_spot.get("A1.13"), t.bb_spot.get("A1.14"), t.bb_spot.get("A1.1")
ok = s13 and s14 and sg
check("spots for both archer units and the general (%s)" % ({k: v[1] for k, v in t.bb_spot.items()} if ok else t.bb_spot), bool(ok))
if ok:
    b = bb[1]
    check("... the missiles stand between the block and the square, %d m and %d m behind it (%.0f, %.0f m)" % (
        T.SIEGE_BB_MISSILE_M, T.SIEGE_BB_MISSILE_M + T.SIEGE_BB_STEP_M, d2(s13[1], b), d2(s14[1], b)),
        d2(s13[1], SQ) < d2(b, SQ) and d2(s14[1], SQ) < d2(s13[1], SQ) and 12 <= d2(s13[1], b) <= 45, (s13, s14, b))
    check("... the general behind the missiles (%.0f m behind the block, the missiles %.0f m)" % (d2(sg[1], b), d2(s14[1], b)),
          d2(sg[1], SQ) < d2(s14[1], SQ), sg)
    fmin = min(d2(sg[1], (f["x"], f["z"])) for f in FOES[:2])
    check("... at least %d m from every enemy inside (%.0f m)" % (T.SIEGE_BB_GEN_CLEAR_M, fmin), fmin >= T.SIEGE_BB_GEN_CLEAR_M)
    check("... every spot on a walkable cell inside", all(t.city_cell_ok(*v[1]) for v in (s13, s14, sg)))
g1 = grp(t, "A1.1")
check("the general runs there (%s)" % (g1 and (g1["task"], g1.get("run")),), g1 is not None and g1["task"] == "move" and g1.get("run"))
check("note: General behind the block, never in the fight", "General behind the block A1.4" in (t.notes.get("A1.1") or ""),
      t.notes.get("A1.1"))
print("--- 2. no back and forth on the ground")
L2 = []
t2 = tac(L2)
lg2 = run(t2, OWN, FOES, 30, 40, wiggle=True)
for uid in ("A1.13", "A1.14", "A1.1"):
    tasks = {x[0] for x in lg2[uid][5:] if x}
    spots = {x[1] for x in lg2[uid][5:] if x}
    check("%s: in 35 ticks with the enemy moving about only move orders to one spot (%s, %s)" % (uid, sorted(tasks), sorted(spots)),
          tasks == {"move"} and len(spots) == 1, lg2[uid][5:12])
print("--- 3. the enemy gets past the block: back behind the passage")
past = [dict(FOES[0], x=-60, z=88), dict(FOES[1], x=-70, z=95), FOES[2]]
run(t, OWN, past, 60, 6)
check("the next blockade is now the passage A1.2 holds (%s)" % (t.bb and t.bb[0],), t.bb is not None and t.bb[0].startswith("choke"), t.bb)
if t.bb and t.bb[0].startswith("choke"):
    b2 = t.bb[1]
    s13b, sgb = t.bb_spot.get("A1.13"), t.bb_spot.get("A1.1")
    check("... missiles and general behind the passage (%.0f, %.0f m from the square, the passage %.0f m)" % (
        d2(s13b[1], SQ), d2(sgb[1], SQ), d2(b2, SQ)), d2(s13b[1], SQ) < d2(b2, SQ) and d2(sgb[1], SQ) < d2(b2, SQ), (s13b, sgb))
    fmin2 = min(d2(sgb[1], (f["x"], f["z"])) for f in past[:2])
    check("... the general %d m or more from the enemy (%.0f m)" % (T.SIEGE_BB_GEN_CLEAR_M, fmin2), fmin2 >= T.SIEGE_BB_GEN_CLEAR_M)
print("--- 4. the walls are lost: behind the fall back line")
L4 = []
t4 = tac(L4)
run(t4, OWN, FOES, 30, 5)
t4.fb = {"line": {"pt": (-41.5, 78.0), "face": (-71.4, 83.9), "width": 33.7}, "since": 35, "rear": None, "rear_t": None,
         "n": 1, "why": "test"}
run(t4, OWN, FOES, 36, 4)
check("blockade = the fall back line (%s)" % (t4.bb and t4.bb[0],), t4.bb is not None and t4.bb[0].startswith("fb"), t4.bb)
gf = grp(t4, "A1.1")
if gf and gf.get("to"):
    check("... the general behind it towards the square, no engage (%s, %.0f m from the square, line %.0f m)" % (
        gf["to"], d2(gf["to"], SQ), d2((-41.5, 78.0), SQ)), d2(gf["to"], SQ) < d2((-41.5, 78.0), SQ) and not gf.get("engage_within_m"), gf)
else:
    check("... the general has a fall back move", False, gf)
print("--- 5. the old rule shows the G13w10 fault")
T.SIEGE_BEHIND_BLOCK = False
L5 = []
t5 = tac(L5)
lg5 = run(t5, OWN, FOES, 30, 40, wiggle=True)
T.SIEGE_BEHIND_BLOCK = True
# G13w10 before the gate broke: the ladder fight at (-140, 66) was the main sector, no enemy inside yet
sec = [{"pt": (-140.0, 66.0), "kind": "ladder", "eta": 0.0, "gate": None, "key": "k1", "since": 0, "n": 1, "threat": 1}]
st5 = mkst(OWN + FOES, 80)
old_spot, old_why = t5.siege_general_spot(st5, st5["by_id"]["A1.1"], [], sec, city.gates[:2])
wg = next(g["pos"] for g in city.gates if g["name"] == "West gate")
new_spot = sg[1] if sg else None   # part 1: behind the West gate block
check("old rule: the general's spot (%.0f, %.0f) is %.0f m from the West gate the ram broke (G13w10: (-84, 58))" % (
    old_spot[0], old_spot[1], d2(old_spot, wg)), d2(old_spot, wg) < 60.0, old_why)
check("new rule: behind the gate block %.0f m from the West gate, %.0f m farther" % (
    d2(new_spot, wg) if new_spot else -1, (d2(new_spot, wg) - d2(old_spot, wg)) if new_spot else -1),
    new_spot is not None and d2(new_spot, wg) >= d2(old_spot, wg) + 25.0, new_spot)
ch = sum(1 for a, b in zip(lg5["A1.13"][5:], lg5["A1.13"][6:]) if a != b)
check("old rule: A1.13 gets attack orders or several spots (%d changes, %s)" % (
    ch, sorted({x[0] for x in lg5["A1.13"] if x})), ch >= 1 or "attack" in {x[0] for x in lg5["A1.13"] if x}, lg5["A1.13"][:8])

print("\nRESULT z13z11f: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
