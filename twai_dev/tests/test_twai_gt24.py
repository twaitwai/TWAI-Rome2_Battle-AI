"""test_twai_gt24.py - game test 20261123_151227: SV1c (a missile rider that runs from a chaser keeps running when its
ammunition runs out, battle 1: A1.5 was counter-charged by E1.1 and routed) and PH4b (an "off" speed reading of a
phalanx unit needs the long window to agree, battle 2: A1.6 walked 0.67 m/s for 54 s, a 6 s burst corrected the
belief to off and the next toggle switched the real phalanx off). Start: python twai_dev/tests/test_twai_gt24.py"""
import _twaipath  # noqa: F401,E402
import sys

import os
import types

import twai_phaltruth as PHT
import twai_skirmevade as SV

# the scene helpers of test_twai_sv1.py (everything before its first check), without running its checks
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_twai_sv1.py"), encoding="utf-8").read()
S = types.SimpleNamespace()
_ns = {"__file__": os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_twai_sv1.py"), "__name__": "sv1_helpers"}
exec(compile(_src.split("# --- 1. Replay")[0], "test_twai_sv1_helpers", "exec"), _ns)
S.__dict__.update(_ns)

fails = []
n = [0]


def check(name, ok, info=""):
    n[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


print("--- SV1c")
E11 = (57.0, 129.0)
for on in (True, False):
    SV.SV1C_ON = on
    logs = []
    t = S.tactician(logs)
    us = [S.rider(), S.unit("E1.1", *E11, men=75)] + S.own_rest()
    st, gof, _ = S.step(t, 100, us, [S.WAIT], {"E1.1": S.towards(E11, (6, 103), 8.0, 3)})
    started = str((gof.get("A1.5") or {}).get("name")).startswith("Escape SV1")
    us2 = [S.rider(ammo=0.0), S.unit("E1.1", 30.0, 125.0, men=75)] + S.own_rest()
    st2, gof2, _ = S.step(t, 102, us2, [S.WAIT], {"E1.1": S.towards((30.0, 125.0), (6, 103), 8.0, 3)})
    g2 = gof2.get("A1.5") or {}
    if on:
        check("1a evade started with ammunition", started, gof.get("A1.5"))
        check("1b ammunition 0 while evading: the evade goes on (Escape move, no 'ammunition spent' end)",
              str(g2.get("name")).startswith("Escape SV1") and not any("ammunition spent" in l for l in logs), (g2, logs))
        check("1c not_rider is None for the evading rider without ammunition",
              SV.not_rider(t, st2, us2[0], g2) is None, SV.not_rider(t, st2, us2[0], g2))
        check("1d F5 leaves it alone (f5_skip)", SV.f5_skip(t, st2, us2[0], g2) is True)
        t_new = S.tactician([])
        us3 = [S.rider(ammo=0.0), S.unit("E1.1", 30.0, 125.0, men=75)] + S.own_rest()
        st3, gof3, _ = S.step(t_new, 100, us3, [S.WAIT], {"E1.1": S.towards((30.0, 125.0), (6, 103), 8.0, 3)})
        check("1e a rider that never had ammunition in this battle is still no SV1 rider",
              SV.not_rider(t_new, st3, us3[0], S.WAIT) == "ammunition spent")
    else:
        check("1f switch off: the old end 'ammunition spent'", SV.not_rider(t, st2, us2[0], g2) == "ammunition spent"
              or not str(g2.get("name")).startswith("Escape SV1"), g2)
SV.SV1C_ON = True
check("1g switch default on", SV.SV1C_ON is True)

print("--- PH4b")
GV = 1.25


def hist(speeds, t0=100):
    """samples (tick, x, z, moving, marching, sig, run) one per second with the given speed per second."""
    h, x = [], 0.0
    for i, v in enumerate(speeds):
        h.append((t0 + i, x, 0.0, True, True, "w", False))
        x += v
    return h


slow = [0.67] * 40
burst = [0.67] * 34 + [1.54] * 6
fast = [1.25] * 40
h1 = hist(burst)
check("2a the session case: 6 s burst of 1.5 m/s after 34 s of 0.67 m/s: long window says not off",
      not PHT.long_off_ok(h1, h1[-1][0], GV), h1[-1])
h2 = hist(fast)
check("2b a unit really walking 1.25 m/s for 40 s: off is allowed", PHT.long_off_ok(h2, h2[-1][0], GV))
h3 = hist(slow)
check("2c a unit at 0.67 m/s: not off", not PHT.long_off_ok(h3, h3[-1][0], GV))
h4 = hist(fast[:10])
check("2d a history shorter than 20 s: no correction to off", not PHT.long_off_ok(h4, h4[-1][0], GV))
check("2e broken input never raises", PHT.long_off_ok([], 5, GV) is False and PHT.long_off_ok(None, 5, GV) is False)
check("2f switch and numbers: on by default, 20 s, 0.8", PHT.PH4B_ON is True and PHT.PH4B_LONG_S == 20
      and PHT.PH4B_LONG_K == 0.80)

print("%d checks, %d failed" % (n[0], len(fails)))
sys.exit(len(fails))
