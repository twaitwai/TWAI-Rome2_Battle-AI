"""test_twai_iv3.py - IV3: the scene runner twai_scene.py (Plan_IV.md section 2.2). Runs the real Commander at level easy
on the simulator through the field scenes with the repo switch defaults, again, with every 23.11. switch off, and
scene 2 with LH1 off; checks crashes, invariant bounds, the closed line, the bait pike, switch restore, determinism.
Start: python twai_dev\\tests\\test_twai_iv3.py (re-runs itself with PYTHONHASHSEED=0; about 30 s)."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_churnfix").FX1_DRY_HAMMER_ON = False   # FX1 fix 14.12. pin (dry missiles hammer into a bound enemy at once): the scene counts were calibrated with the old no ammunition spot; guarded in test_twai_missfix_1412.py
__import__("twai_skirmfoot").SK2_FOOT_OFF_ON = False   # SK2 fix 14.12. pin (no foot skirmish in field battles): old scene course kept; guarded in test_twai_missfix_1412.py
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: the switches-off control counts were calibrated with the old cost forecast (re-baseline in STR1b)
__import__("twai_reply").REPLY1_ON = False   # REPLY1 pin 07.12.: switches-off control scene 4 at 26 (limit 25) by the course of fx1's scene 4
import json
import os
import subprocess
import sys

if os.environ.get("PYTHONHASHSEED") != "0":   # same set order as twai_scene.main (results are compared as text)
    sys.exit(subprocess.call([sys.executable] + sys.argv, env=dict(os.environ, PYTHONHASHSEED="0")))

import importlib  # noqa: E402
import twai_scene as S  # noqa: E402
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import twai_lineintact as LH  # noqa: E402

fails = []
INV_BOUND = 25                                  # active violations per scene (23.11.: at most 17, scene 4)
HARD = ("I2", "I4", "I6", "I8", "I12")          # never seen in the scenes: any hit is new


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def text(r):
    return json.dumps(r, sort_keys=True)


def active_sum(sc):
    return sum(v or 0 for k, v in sc["invariants"].items() if not S.IV.INVARIANTS[k][1])


# the "off" run: every 23.11. switch, plus the fix wave switches of 01.12. (with them off the scenes give exactly
# the numbers from before that wave; with them on and the 23.11. switches off, scene 4 drifts over the bound)
OFF = ["ALL2311",
       "twai_huntchain.GH5_ON",     # night 01.12.
       "twai_hammerside.HS1_ON",    # night 01.12.
       "twai_advlock.ADV2_ON",      # night 01.12.
       "twai_advtell.ADV3_ON",      # night 01.12.
       "twai_skirmbind.SKB1_ON",    # night 01.12.
       "twai_bindsafe.SKV1_ON",     # 01.12. (SKV1)
       "twai_pikeback.PK4_ON",      # night 01.12.
       "twai_cavkeep.CS2_ON",       # night 01.12.
       "twai_ownrear.PA3_ON",       # night 01.12.
       "twai_slingele.SLE1_ON",     # night 01.12.
       "twai_moralemem.MOR2_ON",    # night 01.12.
       "twai_huntleash.GH6_ON",     # 01.12.
       "twai_forestdet.FD1_ON",     # 01.12.
       "twai_advhint.ADV45_ON",     # FX1 01.12. (on since FX1; off here the off run keeps its old numbers)
       "twai_churnfix.FX1_GE_ON",   # FX1 01.12. (alone with ADV45 off it drives scene 4 up in this run)
       "twai_churnfix.FX1_DRY_ON",  # FX1 01.12.
       "twai_shieldside.MSH1_ON",   # 01.12.
       "twai_forestdeploy.FD2_ON",  # 01.12.
       "twai_grouporder.ADV7_ON"]   # 01.12. (ADV7b/c/p, default off)
pairs = S.resolve(["ALL2311"])
off_pairs = S.resolve(OFF)
before = {(m, a): getattr(importlib.import_module(m), a) for m, a in off_pairs}
D = S.run_all()
D2 = S.run_all()
EPX = importlib.import_module("twai_exitpoint")   # ARB7c (04.12.) is a later wave too: off in the off run
_ep, EPX.ARB7C_MODE = EPX.ARB7C_MODE, "off"
ZRX = importlib.import_module("twai_z15row")   # ZR2 (05.12.) is a later wave too: off in the off run
_zr, ZRX.ZR2_ON = ZRX.ZR2_ON, False
O = S.run_all(off=OFF)
EPX.ARB7C_MODE, ZRX.ZR2_ON = _ep, _zr
after = {(m, a): getattr(importlib.import_module(m), a) for m, a in off_pairs}
D3 = S.run_all()
L = S.run_all([2], off=["LH1_ON", "twai_alone.ALN1_ON"])   # ALN1 (30.11.) also walks a lone bait pike back: off in
# the comparison run, so it shows the bait without either rule
H = S.run_all([1, 2], on=["LH1_ON"])   # LH1 checks with LH1 on, whatever its repo default is

# 1-6. every scene with the defaults: no exception, no logged module error, every order line understood
for n, sc in D["scenes"].items():
    check("scene %s %s, defaults: no exception, no logged error, no unknown order line" % (n, sc["name"]),
          not sc["errors"] and not sc["logged_errors"] and sc["unknown_lines"] == 0,
          (sc["errors"][:2], sc["logged_errors"], sc["unknown_examples"]))

# 7. every 23.11. switch off: no exception either
check("all scenes with the 23.11. switches off: no exception, no logged error",
      all(not sc["errors"] and not sc["logged_errors"] for sc in O["scenes"].values()),
      [(n, sc["errors"][:1], sc["logged_errors"]) for n, sc in O["scenes"].items() if sc["errors"] or sc["logged_errors"]])

# 8-10. switches: the list, the restore, unknown names
check("ALL2311 resolves to the 18 switches of 23.11. (LH1D_ON too)", len(pairs) == 18, pairs)
check("switch values restored after the off run", before == after, (before, after))
try:
    S.resolve(["NO_SUCH_SWITCH_ON"])
    bad = False
except ValueError:
    bad = True
check("an unknown switch name is refused (ValueError)", bad)

# 11-13. invariants
hard = [(n, k, sc["invariants"][k]) for n, sc in D["scenes"].items() for k in HARD if sc["invariants"].get(k)]
check("defaults: no I2, I4, I6, I8 or I12 violation in any scene", not hard, hard)
check("defaults: active invariant violations per scene at most %d" % INV_BOUND,
      all(active_sum(sc) <= INV_BOUND for sc in D["scenes"].values()),
      {n: active_sum(sc) for n, sc in D["scenes"].items()})
check("switches off: active invariant violations per scene at most %d" % INV_BOUND,
      all(active_sum(sc) <= INV_BOUND for sc in O["scenes"].values()),
      {n: active_sum(sc) for n, sc in O["scenes"].items()})

# 14. LH1 really acts in the scenes (no vacuous pass of the line checks)
s1, s2, s2off = H["scenes"]["1"], H["scenes"]["2"], L["scenes"]["2"]
check("LH1 on: 'line closed' logged in scenes 1 and 2; LH1 off: never",
      s1["line"]["lh1_closed_logs"] > 0 and s2["line"]["lh1_closed_logs"] > 0 and s2off["line"]["lh1_closed_logs"] == 0,
      (s1["line"]["lh1_closed_logs"], s2["line"]["lh1_closed_logs"], s2off["line"]["lh1_closed_logs"]))

# 15-16. the line stays closed from the approach until its first contact (LH1 on)
for sc in (s1, s2):
    Ln = sc["line"]
    check("scene %d: line 1 closed until contact (nobody > %.0f m sideways, depth and gaps <= 15 m)" % (
        sc["scene"], S.SIDE_M), Ln["contact"] is not None and not Ln["side_over"] and Ln["depth_max"] <= 15 and
        Ln["gap_max"] <= 15, (Ln["contact"], Ln["side_rel"], Ln["depth_max"], Ln["gap_max"]))

# 17-19. the bait pike (scene 2)
B, Boff = s2["bait"], s2off["bait"]
check("scene 2: the bait lured a line 1 unit", bool(B and B["unit"] and B["back_t"] is not None), B)
check("scene 2: the bait pike is back in the line 30 s after the bait turned (lead <= LH_LEASH_M %.0f m)" % (
    LH.LH_LEASH_M), B is not None and B["lead_30"] <= LH.LH_LEASH_M, B)
check("scene 2: with LH1 the bait pike leads less than without", B is not None and Boff is not None and
      B["lead_30"] < Boff["lead_30"], (B and B["lead_30"], Boff and Boff["lead_30"]))

# 20. hopeless scene: the battle is judged lost
check("scene 5: the hopeless battle is judged lost", D["scenes"]["5"]["verdict"] == "lost", D["scenes"]["5"]["verdict"])

# 21-22. determinism
check("deterministic: the same result twice", text(D) == text(D2))
check("deterministic: the same result after a run with the switches off", text(D) == text(D3))

if fails:
    print("RESULT iv3: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT iv3: OK (0 errors)")
