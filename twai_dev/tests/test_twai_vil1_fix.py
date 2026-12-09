"""test_twai_vil1_fix.py - VIL1 low fixes of critic round 1 (07.12.):
L1: the missile leash of twai_village._shoot_or_stand (VIL1 gap missiles, VIL4e square missiles, FORT1/FORT2 archers)
    has hysteresis: a shooting unit walks back only beyond VIL1_LEASH_OUT_M, a walking one shoots only within
    VIL1_LEASH_IN_M. Before: the executor's keep_range retreat carried it past the 25 m leash and the next tick walked it
    back (critic sv2: A1.4 10 changes in 10 s, 31 to 36 in all).
L2: stale texts: the level easy defender intent (holders on the gaps, or the square entries when there are too few) and
    BO1's drop line names the real owner instead of "the PT1 task".
L3: an error inside hold_check is logged once and the holder counts as even (before: silently 0 good holders, which
    switched VIL4e on).
Scene: the critic's sv2 (village defence on roman_minor_city_c) in the proxy fight.
Start: python twai_dev\\tests\\test_twai_vil1_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_startplan as SP  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilsquare as VS  # noqa: E402
VS.VIL4E_KEEP_ON = False   # round 2 L0 pinned off: L1 measures the leash alone (its switch-off baseline too)

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


_src = open(os.path.join(_twaipath.TESTS, "test_twai_vil4e_fix.py"), encoding="utf-8").read()
exec(compile(_src.split("try:\n    # ----")[0], "vil4e_fix_scene", "exec"))   # run(), VM, PZ (same check and fails)


def churn_of(uid, leash, extra):
    V.VIL1_LEASH_ON = leash
    t, lg, gs, pos, sim = run(extra=extra, ticks=320 if extra else 215)
    rec = {}
    for k in sorted(gs):
        for g in gs[k]:
            for x in g.get("units") or []:
                if x == uid:
                    rec.setdefault(uid, []).append((k, PF.sig(g, uid)))
                    break
    return PF.churn(rec).get(uid, {"max_changes": 0, "changes": []}), lg


try:
    print("--- L1: missile leash hysteresis (critic sv2, A1.4 archers)")
    old3, _l = churn_of("A1.4", False, 3)
    new3, lg3 = churn_of("A1.4", True, 3)
    old0, _l = churn_of("A1.4", False, 0)
    new0, lg0 = churn_of("A1.4", True, 0)
    check("L1a old leash (switch off) reproduces the flip: A1.4 7+ order changes in 10 s (sv2 on 3)",
          old3["max_changes"] >= 7, old3["max_changes"])
    check("L1b hysteresis: A1.4 at most 4 changes in 10 s in both scenes",
          new3["max_changes"] <= 4 and new0["max_changes"] <= 4, (new3["max_changes"], new0["max_changes"]))
    check("L1c hysteresis: fewer changes in all than the old leash (both scenes)",
          len(new3["changes"]) < len(old3["changes"]) and len(new0["changes"]) < len(old0["changes"]),
          (len(new3["changes"]), len(old3["changes"]), len(new0["changes"]), len(old0["changes"])))
    check("L1d the archers still shoot (a 'missiles square A1.4 shoot' attack in both scenes)",
          any("shoot" in c[2][0] for c in new3["changes"]) and any("shoot" in c[2][0] for c in new0["changes"]))
    # unit level: 30 m from the spot: a shooting unit keeps shooting, a walking one walks on
    s = {"mine_now": set(), "src": "VIL1"}
    u = PF.un("A1.4", "3c_Aux_Archers", 30.0, 0.0, kind="ranged")
    e = dict(PF.un("E1.1", "Rom_Hastati", 80.0, 0.0, kind="inf"), side="E")
    tl = PF.T.Tactician(PF.DB)
    out = []
    V._shoot_or_stand(tl, s, out, set(), u, (0.0, 0.0), (100.0, 0.0), [e], "missiles A1.4", 5)
    s["leash"] = {"A1.4"}
    out2 = []
    V._shoot_or_stand(tl, s, out2, set(), u, (0.0, 0.0), (100.0, 0.0), [e], "missiles A1.4", 6)
    check("L1e 30 m from its spot: a walking unit walks on, a shooting unit keeps shooting",
          out[0]["task"] == "move" and out2[0]["task"] == "attack", (out[0]["task"], out2[0]["task"]))

    print("--- L2: texts")
    t2, _lg, _g, _p, _s = run(extra=0, ticks=2)
    pl = V.local_plan(t2, PF.mkst([PF.un("A1.2", "Rom_Hastati", PZ[0], PZ[1], kind="inf"),
                                   PF.un("E1.1", "Rom_Hastati", PZ[0], PZ[1] - 300, kind="inf")], 3))
    check("L2a level easy defender intent: holders on the gaps, or the square entries when too few (no '1 to 2 pikes')",
          pl and "street entries of the square" in pl["intent"] and "1 to 2 pikes" not in pl["intent"],
          pl and pl["intent"])
    bo = open(os.path.join(_twaipath.MOD_CODE, "twai_blockorder.py"), encoding="utf-8").read()
    check("L2b BO1's drop line names the real owner (no fixed 'the PT1 task')", '"the PT1 task"' not in bo)

    print("--- L3: hold_check errors are visible")
    orig = SP.verdict
    lg4 = []
    t4 = PF.T.Tactician(PF.DB, log=lg4.append)
    st4 = PF.mkst([PF.un("A1.2", "Rom_Hastati", 0, 0, kind="inf"), PF.un("A1.3", "Rom_Hastati", 10, 0, kind="inf"),
                   dict(PF.un("E1.1", "Rom_Hastati", 0, -100, kind="inf"), side="E")], 5)
    hs = [u for u in st4["units"] if u["side"] == "A"]

    def boom(*a, **k):
        raise ValueError("test")
    SP.verdict = boom
    try:
        r1 = V.hold_check(t4, st4, VM.gaps[:2], hs)
        r2 = V.hold_check(t4, st4, VM.gaps[:2], hs)
    finally:
        SP.verdict = orig
    errs = [x for x in lg4 if x.startswith("VIL1: hold check error")]
    check("L3a an error inside the verdict is logged once (not silent)", len(errs) == 1, lg4)
    check("L3b the failing holders count as even: 2 holders for 2 gaps still pass (no VIL4e by an error)",
          r1[0] and r2[0], (r1, r2))
    r3 = V.hold_check(t4, st4, VM.gaps[:2], hs)
    check("L3c without the error the check runs as before (a real verdict per holder)", isinstance(r3[0], bool)
          and "of 2 gaps" in r3[1], r3)

    print("--- guard")
    errs = [x for x in lg3 + lg0 if "error" in x.lower()]
    check("G1 full Tactician.step in both sv2 scenes, leash on: no error line", not errs, errs[:3])
    check("G2 switch default on, 20 m in and 35 m out", __import__("importlib").reload(V).VIL1_LEASH_ON is True
          and V.VIL1_LEASH_IN_M == 20.0 and V.VIL1_LEASH_OUT_M == 35.0)
finally:
    V.VIL1_LEASH_ON = True

if fails:
    print("RESULT vil1_fix: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil1_fix: OK (0 errors)")
