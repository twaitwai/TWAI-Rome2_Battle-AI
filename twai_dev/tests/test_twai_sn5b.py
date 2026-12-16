"""test_twai_sn5b.py - SN5b: cavalry sortie out of the city in the siege defence (twai_sally.py). Real city model of
Brundisium (settlement_greek_ports/greek_port_a, small; gates North (106, 248), South (56, -232), West (-104, 108)).
Every scene runs through Tactician.step (siege_finish with SN3a, SN5a gate and siege_filter), the checks read
td.last_groups. Start: python twai_dev\\tests\\test_twai_sn5b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old SL bar 1.8 / 1.5 (abort 1.2); the live KU1 bars are tested in test_twai_ku1_live_1512
import os
import sys

import twai_cavdefence as CD
import twai_paths as P
import twai_sally as SL
import twai_stadt as S
import twai_tactics as T

T.SD.SD1_ON = False  # SD1 (owner 19.11. W1) vetoes most sorties; this test checks the SN5b mechanics (SD1: test_twai_sd1)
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
CAV, HOP, HAS, SWO, BOW, EQU, ROY = (
    "AOR_9_Campanian_Cav", "GAR_Gre_Garrisoned_Hoplites", "Rom_Hastati", "MERC_Ita_Mercenary_Swordsmen",
    "GAR_Gre_Local_Archers", "Rom_Equites", "Gre_Royal_Cav")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf", b=0.0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": b,
            "general": uid in ("A1.1", "E1.1")}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def defender(units, sl=True, t0=50):
    SL.SL_ON = sl
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, t0), {})
    return td, log


def of(td, uid):
    return next((g for g in td.last_groups if uid in g["units"]), None)


def sal(log):
    return [s for s in log if s.startswith("Sally:")]


def ride(td, units, uid, tick, until="fight", n=30):
    """Put the rider on its next knot each tick until its phase is `until` (or the ride is over)."""
    u = next(x for x in units if x["id"] == uid)
    for _ in range(n):
        r = td._sally["rec"].get(uid)
        if r is None or r["ph"] == until:
            break
        p = r["knots"][min(r["k"], len(r["knots"]) - 1)]
        u["x"], u["z"] = float(p[0]), float(p[1])
        tick += 1
        td.step(mkst(units, tick), {})
    return tick


GEN = un("A1.1", ROY, 139, 36, 39, kind="cav")
HO = un("A1.4", HOP, 100, 40)
R2, R3 = un("A1.2", CAV, 139, 60, 100, kind="cav"), un("A1.3", CAV, 120, 60, 100, kind="cav")
EG = un("E1.1", ROY, 101, 360, 39, kind="cav")
EFAR = un("E1.5", HAS, -300, -300, 200)

check("switch SL_ON is on (owner 16.11.: on for the game test G-SN5b)", SL.SL_ON is True)
SL.SL_ON = False                                         # the switch-off checks below

# ---------------------------------------------------------------- switch off: unchanged
U = [GEN, R2, R3, HO, dict(EG), EFAR]
td, log = defender(U, sl=False)
td.step(mkst(U, 51), {})
check("switch off: no Sally log, tac.sally empty, no sortie group (as before)",
      not sal(log) and not td.sally and not any(g["name"].startswith("Sally") for g in td.last_groups), sal(log))

# ---------------------------------------------------------------- the enemy general alone outside: sortie
U = [GEN, dict(R2), dict(R3), HO, dict(EG), EFAR]
td, log = defender(U)
L = sal(log)
check("general alone 324 m outside: 'Sally: A1.3 ride out by North gate to the enemy general E1.1 (alone, 324 m, "
      "ratio 2.0)' (STR1 strength, B-T06-2 fix 12.12.)", "Sally: A1.3 ride out by North gate to the enemy general E1.1 (alone, 324 m, ratio 2.0)" in L, L)
g = of(td, "A1.3")
check("after the filter A1.3 has its sortie move (not a halt, not 'others')",
      g is not None and g["name"] == "Sally A1.3" and g["task"] == "move", g)
td.step(mkst(U, 51), {})
check("tac.sally still holds A1.3 after the next tick (siege_step prunes it to directive sallies)",
      "A1.3" in td.sally and "A1.2" not in td.sally, td.sally)
check("the SN5a gate and SN3a skip the rider on the sortie", not CD.is_rider(td, U[2]) and CD.is_rider(td, U[1]))
tk = ride(td, U, "A1.3", 51)
g = of(td, "A1.3")
check("outside through the gate: an attack on E1.1 that passes siege_filter",
      g is not None and g["task"] == "attack" and g.get("target") == "E1.1", g)
check("no 'attack ... rejected (target in front of the city)' for the sortie",
      not any("rejected" in s and "A1.3" in s for s in log), [s for s in log if "rejected" in s])
U[4]["routing"] = True
tk += 1
td.step(mkst(U, tk), {})
L = sal(log)
check("target routs: 'Sally: E1.1 killed/routed, A1.3 back to knot N'",
      any(s.startswith("Sally: E1.1 killed/routed, A1.3 back to knot ") for s in L), L[-2:])
tk = ride(td, U, "A1.3", tk, until="none", n=40)
L = sal(log)
check("back at the safe knot: 'Sally: A1.3 is back inside at knot N', tac.sally and the record cleaned up",
      any(s.startswith("Sally: A1.3 is back inside at knot ") for s in L) and "A1.3" not in td.sally
      and not td._sally["rec"] and not td._sally["grp"], (L[-1:], td.sally, td._sally["rec"]))
check("a rider back home waits SL_RETRY_S before the next sortie", td._sally["bad"].get("A1.3", 0) > tk)

# ---------------------------------------------------------------- general with escort / strong cavalry: no sortie
U = [GEN, R2, R3, HO, dict(EG), un("E1.6", HAS, 120, 400, 200), EFAR]
td, log = defender(U)
L = sal(log)
check("general with an escort (E1.6 within 120 m): 'no sortie to E1.1 (the enemy general): not alone (E1.6 within "
      "44 m)'", any("no sortie to E1.1 (the enemy general): not alone (E1.6 within" in s for s in L) and not td.sally, L)
U = [GEN, R2, R3, HO, dict(EG), un("E1.8", EQU, 101, 560, 100, kind="cav"), EFAR]
td, log = defender(U)
L = sal(log)
check("free enemy cavalry E1.8 200 m from the general: ratio too low, no sortie, E1.8 named as joiner",
      any("no sortie to E1.1 (the enemy general): ratio" in s and "E1.8 joins" in s for s in L) and not td.sally, L)
U = [GEN, un("A1.2", CAV, 139, 60, 55, kind="cav"), HO, dict(EG), EFAR]
td, log = defender(U)
L = sal(log)
check("one weak rider (55 men) against the general: 'ratio 1.1 (1.5 needed) with A1.2', no sortie (STR1 strength)",
      any("no sortie to E1.1 (the enemy general): ratio 1.1 (1.5 needed) with A1.2" in s for s in L) and not td.sally, L)

# ---------------------------------------------------------------- skirmishers outside against street work inside
ARCH = un("E1.7", BOW, 101, 360, 175)
U = [GEN, R2, R3, HO, ARCH, un("E1.4", SWO, 100, 15, 120), EFAR]
td, log = defender(U)
L = sal(log)
check("skirmishers outside, pinned E1.4 inside: 'Sally: no sortie to E1.7 (skirmishers): inside A1.3 has a rear "
      "target E1.4'", any("no sortie to E1.7 (skirmishers): inside A1.3 has a rear target E1.4" in s for s in L)
      and not td.sally, L)
U = [GEN, R2, R3, HO, dict(ARCH), EFAR]
td, log = defender(U)
L = sal(log)
check("skirmishers outside, nothing inside: sortie to the skirmishers E1.7",
      any("ride out by North gate to skirmishers E1.7" in s for s in L) and td.sally, L)

# ---------------------------------------------------------------- aborts
U = [GEN, dict(R2), dict(R3), HO, dict(EG), EFAR]
td, log = defender(U)
tk = ride(td, U, "A1.3", 50)
U.append(un("E1.8", EQU, U[2]["x"] + 90, U[2]["z"], 100, kind="cav"))
td.step(mkst(U, tk + 1), {})
L = sal(log)
check("enemy cavalry closes: 'Sally: A1.3 aborts: enemy cavalry E1.8 closes (90 m), back to knot N'",
      any(s.startswith("Sally: A1.3 aborts: enemy cavalry E1.8 closes (90 m), back to ") for s in L), L[-2:])
g = of(td, "A1.3")
check("after the abort A1.3 rides back (a move, still in tac.sally until home)",
      g is not None and g["task"] == "move" and "A1.3" in td.sally and td._sally["rec"]["A1.3"]["ph"] == "back", g)
U.pop()
td.step(mkst(U, tk + 2 + SL.SL_BACK_S), {})
L = sal(log)
check("stuck on the way back (no knot reached in SL_BACK_S): 'Sally: A1.3 ends its way back after 90 s (stuck), old "
      "orders', tac.sally, record and sortie cleaned up", "Sally: A1.3 ends its way back after 90 s (stuck), old orders"
      in L and "A1.3" not in td.sally and not td._sally["rec"] and not td._sally["grp"], (L[-2:], td.sally))
U = [GEN, dict(R2), dict(R3), HO, dict(EG), EFAR]
td, log = defender(U)
tk = ride(td, U, "A1.3", 50)
U[2]["men"] = 60
td.step(mkst(U, tk + 1), {})
L = sal(log)
check("losses over 30 %: 'Sally: A1.3 aborts: losses 40 %, back to ...'",
      any(s.startswith("Sally: A1.3 aborts: losses 40 %, back to ") for s in L), L[-2:])

# ---------------------------------------------------------------- gates
EGN = un("E1.1", ROY, 101, 450, 39, kind="cav")
GUARD = un("A1.5", HOP, 106, 232)
U = [GEN, R2, R3, HO, GUARD, dict(EGN), un("E1.9", HAS, 106, 252, 200), EFAR]
td, log = defender(U)
L = sal(log)
check("North gate blocked (E1.9 pinned at the gate): the way round by another gate is 'too far (232 s, 180 s "
      "allowed)'", any("no sortie to E1.1 (the enemy general): too far (232 s, 180 s allowed)" in s for s in L)
      and not td.sally, L)
SL.SL_TIME_S = 400.0
td, log = defender(U)
L = sal(log)
SL.SL_TIME_S = 180.0
check("... with a longer time budget the riders take the West gate, not the blocked North gate",
      any("ride out by West gate to the enemy general E1.1" in s for s in L) and "A1.3" in td.sally, L)
BLK = [un("E1.9", HAS, 106, 252, 200), un("E1.10", HAS, 56, -236, 200), un("E1.11", HAS, -108, 110, 200)]
U = [GEN, R2, R3, HO, GUARD, un("A1.6", HOP, 56, -218), un("A1.7", HOP, -95, 100), dict(EGN)] + BLK
td, log = defender(U)
L = sal(log)
check("every gate blocked: 'no sortie to E1.1 (the enemy general): every gate is blocked by enemy foot'",
      any("no sortie to E1.1 (the enemy general): every gate is blocked by enemy foot" in s for s in L)
      and not td.sally, L)

# ---------------------------------------------------------------- collapse
U = [GEN, R2, R3, HO, dict(EG), EFAR]
td, log = defender(U, sl=False)
SL.SL_ON, td.hopeless = True, True
td.step(mkst(U, 51), {})
L = sal(log)
check("hopeless: 'no sortie to E1.1 (the enemy general): the battle is hopeless, all stay inside'",
      any("no sortie to E1.1 (the enemy general): the battle is hopeless, all stay inside" in s for s in L), L)
td.fb = {"line": None, "since": 0, "rear": None, "rear_t": None, "n": 3}
check("collapse at the square: own foot near the square routs",
      SL.collapse(type("X", (), {"city": city, "fb": td.fb, "is_general": td.is_general, "db": td.db,
                                 "foe_role": td.foe_role})(),
                  mkst([dict(HO, x=130.0, z=40.0, routing=True), R2], 60)) == "own foot at the square routs")

SL.SL_ON = False
print("%d of %d checks failed (SN5b)" % (len(fails), N[0]) if fails else "ALL PASS (SN5b, %d checks)" % N[0])
sys.exit(len(fails))
