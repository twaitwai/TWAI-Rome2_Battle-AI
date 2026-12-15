"""test_twai_cx1_esc_1412.py - CX1 fix 14.12. (owner, test 20261214_005304, A1.10 7.5 vs 6.5 m/s): a losing rider
rides out of a rider melee only when ESC1's much faster rule holds (twai_noretreat.much_faster, NR_FASTER 1.4 x the
fastest enemy rider in contact); below it it cannot outrun the enemy and stays in the fight. Switch
CX1_ESC_RATIO_ON off = the plain faster test as before. Speeds are set by the test (twai_noretreat.speed patched).
Start: python twai_dev\\tests\\test_twai_cx1_esc_1412.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_cavexit as CX
import twai_noretreat as NR
import twai_tactics as T
import test_twai_cx1 as B   # scene helpers of the CX1 test (it runs its own checks on import, output ignored)

CX.CX1_ESC_RATIO_ON = True   # test_twai_cx1 pins it off on import
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


FAR = [B.unit("A1.2", -300, -300), B.unit("A1.3", -340, -300)]   # own foot far away: no own spears near (A4b row stays out)
K = float(NR.NR_FASTER)
SPEEDS = {}
_orig = NR.speed
NR.speed = lambda tac, u: SPEEDS.get(u["id"], _orig(tac, u))


def case(mine, theirs, on=True, enemy="E1.1"):
    """f5_out for a losing A1.5 against one enemy rider: (record or None, log lines)."""
    SPEEDS.clear()
    SPEEDS.update({"A1.5": mine, enemy: theirs})
    lg = []
    t = B.tactician(lg, lost={"A1.5": 8, enemy: 1})
    us = FAR + [B.unit("A1.5", 100, 20), B.unit(enemy, 100, 35)]
    st = B.scene(1, us)
    old = CX.CX1_ESC_RATIO_ON
    CX.CX1_ESC_RATIO_ON = on
    try:
        r = CX.f5_out(t, st, st["by_id"]["A1.5"], [st["by_id"][enemy]], t.foes(st), t.own(st), 1)
    finally:
        CX.CX1_ESC_RATIO_ON = old
    return r, lg


def out(r):
    return bool(r) and r.get("why") == "losing"


check("ESC1 ratio read from the module, not copied: NR_FASTER is 1.4 today", abs(K - 1.4) < 1e-9, K)
check("switch default ON", CX.CX1_ESC_RATIO_ON is True)
check("slow_exit exists", callable(getattr(CX, "slow_exit", None)))

# the game test: 7.5 vs 6.5 (1.15x)
r, lg = case(7.5, 6.5)
check("test case 7.5 vs 6.5 (1.15x faster, below 1.4): no ride out", not out(r), r)
check("test case 7.5 vs 6.5: log says it stays", any("CX1: A1.5 loses against E1.1 but stays" in x for x in lg), lg[-3:])
r, lg = case(7.5, 7.0)
check("7.5 vs 7.0: no ride out", not out(r), r)
r, lg = case(7.0, 7.0)
check("as fast (7.0 vs 7.0): no ride out (ridertable path, no spears: stays)", not out(r), r)
r, lg = case(6.5, 7.5)
check("enemy faster (6.5 vs 7.5): no ride out", not out(r), r)

# at and above 1.4x
r, lg = case(K * 5.0, 5.0)
check("exactly 1.4x faster: rides out (why losing)", out(r), (r, lg[-3:]))
r, lg = case(K * 5.0 + 0.5, 5.0)
check("above 1.4x: rides out", out(r), (r, lg[-3:]))
r, lg = case(K * 5.0 - 0.1, 5.0)
check("just below 1.4x: stays", not out(r), r)
r, lg = case(12.0, 5.0)
check("much faster (12.0 vs 5.0): rides out", out(r), r)
check("the ride out is logged as before", any(x.startswith("CX1: A1.5 loses against E1.1") and ": out to" in x
                                              for x in lg), lg[-3:])

# slow_exit directly
SPEEDS.clear()
SPEEDS.update({"A1.5": 7.5, "E1.1": 6.5, "E1.5": 4.0})
us = FAR + [B.unit("A1.5", 100, 20), B.unit("E1.1", 100, 35), B.unit("E1.5", 110, 35)]
t = B.tactician([])
st = B.scene(1, us)
u = st["by_id"]["A1.5"]
check("slow_exit: against E1.1 (6.5) a block", len(CX.slow_exit(t, u, [st["by_id"]["E1.1"]], 7.5)) == 1)
check("slow_exit: the fastest rider in contact counts (4.0 and 6.5: 7.5 is not 1.4x of 6.5)",
      len(CX.slow_exit(t, u, [st["by_id"]["E1.1"], st["by_id"]["E1.5"]], 7.5)) == 2)
check("slow_exit: only the slow one (4.0): free to go", CX.slow_exit(t, u, [st["by_id"]["E1.5"]], 7.5) == [])
check("slow_exit: unknown own speed 0: [] (old rule)", CX.slow_exit(t, u, [st["by_id"]["E1.1"]], 0.0) == [])
SPEEDS["E1.1"] = None
NR.speed = lambda tac, x: SPEEDS[x["id"]] if x["id"] in SPEEDS else _orig(tac, x)
check("slow_exit: unknown enemy speed: [] (old rule)", CX.slow_exit(t, u, [st["by_id"]["E1.1"]], 7.5) == [])
SPEEDS["E1.1"] = 6.5

# switch off = old
r, lg = case(7.5, 6.5, on=False)
check("switch off: 7.5 vs 6.5 rides out as before (why losing)", out(r), (r, lg[-3:]))
r, lg = case(6.5, 7.5, on=False)
check("switch off: enemy faster still stays (plain faster test)", not out(r), r)
CX.CX1_ESC_RATIO_ON = False
check("switch off: slow_exit []", CX.slow_exit(t, u, [st["by_id"]["E1.1"]], 7.5) == [])
CX.CX1_ESC_RATIO_ON = True

print("RESULT cx1_esc_1412: %s (%d fails)" % ("OK" if not fails else "FAILED: " + "; ".join(fails), len(fails)))
sys.exit(len(fails))
