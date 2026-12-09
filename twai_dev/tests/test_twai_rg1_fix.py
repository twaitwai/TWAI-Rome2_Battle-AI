"""test_twai_rg1_fix.py - RG1 fixes of critic round 1 (07.12.) in the walled city scenes S3, S6 and S8 of
test_twai_cty1b (Brundisium street net, proxy fight, 150 ticks), plus round 2 M2 (section E, S2 and S3):
M4: RG1's B (interceptor) and E (a free second blockade unit turns) never take a unit the walls-lost fall back moves
    ("Fall back <uid>", "SG1 mouth <uid>"): by the claim order the fall back (task, prio 70) wins over RG1 (safety, 60).
    Before: halt and fall back alternated (S3 A1.4: 6 changes in 10 s, the phalanx toggled on, off, on).
L4: the general is never RG1's street blocker (owner rule general.7; before "the general last": S6 hoplite general A1.1
    left the square and halted 19 to 44 m from E1.7 and E1.12).
Start: python twai_dev\\tests\\test_twai_rg1_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_citywall2 as CW  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_rearguard as RG  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# the scenes of test_twai_cty1b (its own checks run silently once; only SCENES and its helpers are used)
_CB = os.path.join(_twaipath.TESTS, "test_twai_cty1b.py")
_src = open(_CB, encoding="utf-8").read().replace("sys.exit(len(fails))", "pass")
G = {"__name__": "cty1b", "__file__": _CB}
_argv = sys.argv
sys.argv = ["x"]
with contextlib.redirect_stdout(io.StringIO()):
    exec(compile(_src, "cty1b", "exec"), G)
sys.argv = _argv


def scene(key, fb_yield=True, no_gen=True, ticks=150):
    """(churn per unit, {uid: [(tick, group name)]}, logs, tactician) of cty1b scene key with the RG1 switches."""
    RG.RG_FB_YIELD_ON, RG.RG_NO_GENERAL_ON = fb_yield, no_gen
    # the scenes were built with the precaution gate blocks and the plain street class order (SG1 fix 08.12. (2) off)
    CW.SG1_GATE_ON, CW.SG1_CRIT_ON = False, False
    name, units, plan, rr, lost, pre = [s for s in G["SCENES"] if s[0].startswith(key + " ")][0]
    sim = G["CitySim"](units, plan)
    td, log = G["tactician"](G["CB"].CTY1B_ON)
    rec, names = {}, {}
    for t in range(1, ticks + 1):
        td.step(G["mkst"](list(sim.u.values()), t), {})
        if t == 1:
            G["roles"](td, rr)
            if lost:
                G["walls_lost"](td, t)
            if pre:
                pre(td)
        PF.record(td, rec, t)
        for g in td.last_groups or []:
            for uid in g.get("units") or []:
                names.setdefault(uid, []).append((t, g["name"]))
        sim.apply(td.last_groups)
        sim.step(t)
    return PF.churn(rec), names, log, td


def flips(an):
    """{uid: changes in the worst 10 s window} of units that alternate between Fall back and Rear guard 3+ times."""
    out = {}
    for uid, a in an.items():
        ch = [(t, p[0], s[0]) for t, p, s in a["changes"]
              if {p[0].split(" ")[0], s[0].split(" ")[0]} == {"Fall", "Rear"}]
        best = max((sum(1 for x in ch if t <= x[0] < t + 10) for t, _p, _s in ch), default=0)
        if best >= 3:
            out[uid] = best
    return out


try:
    print("--- A. yields(): the units of the fall back outrank RG1 in the claim order")
    gs = [{"name": "Fall back A1.4", "units": ["A1.4"]}, {"name": "SG1 mouth A1.5", "units": ["A1.5"]},
          {"name": "Block A1.2", "units": ["A1.2"]}, {"name": "Rear guard A1.3", "units": ["A1.3"]}]
    check("A1 Fall back and SG1 mouth units yield, a blockade or rear guard group does not",
          RG.yields(gs) == {"A1.4", "A1.5"}, RG.yields(gs))
    RG.RG_FB_YIELD_ON = False
    check("A2 switch off: nothing yields", RG.yields(gs) == set())
    RG.RG_FB_YIELD_ON = True
    import twai_arbclaim as ACL
    check("A3 the claim order: a plan task (70) outranks RG1's safety class (60)",
          ACL.CLASSES["task"][0] > ACL.CLASSES[RG.RG_CLS][0])

    print("--- B. M4: no halt / fall back alternation (critic sc2 S3 A1.4, S6, S8)")
    off = {k: scene(k, fb_yield=False, no_gen=False) for k in ("S3", "S6", "S8")}
    on = {k: scene(k) for k in ("S3", "S6", "S8")}
    f_off = {k: flips(v[0]) for k, v in off.items()}
    f_on = {k: flips(v[0]) for k, v in on.items()}
    check("B1 old code (both switches off) reproduces M4: a unit alternates Fall back / Rear guard 3+ times in 10 s",
          sum(len(v) for v in f_off.values()) >= 2, f_off)
    check("B2 switches on: no unit alternates in S3, S6 or S8", not any(f_on.values()), f_on)
    worst = {k: max((a["max_changes"] for a in v[0].values()), default=0) for k, v in on.items()}
    check("B3 switches on: no unit with 6+ order changes in 10 s in S3, S6 or S8", max(worst.values()) < 6, worst)
    ph0 = [x for x in off["S3"][2] if x.startswith("Phalanx: A1.4 ")]
    ph = [x for x in on["S3"][2] if x.startswith("Phalanx: A1.4 ")]
    check("B4 S3: A1.4's phalanx no longer toggles for RG1 during the fall back (no 'RG1 rear guard' phalanx line, "
          "fewer phalanx lines than the old code)", not any("RG1 rear guard" in x for x in ph) and len(ph) < len(ph0),
          (ph, len(ph0)))

    print("--- C. L4: the general is never RG1's street blocker")

    def gen_rg(res):
        """[(scene, tick, name)] of 'Rear guard' groups of the general (A1.1 in every cty1b scene)."""
        return [(k, t, n) for k, (an, nm, lg, td) in res.items() for t, n in nm.get("A1.1", [])
                if n.startswith("Rear guard")]
    check("C1 old code: the general A1.1 is used as a rear guard blocker (S3 or S6)", bool(gen_rg(off)), gen_rg(off)[:3])
    check("C2 fix: the general A1.1 never gets a 'Rear guard' group", not gen_rg(on), gen_rg(on)[:3])
    check("C3 fix: the general is never named as the blocker in a 'Rear guard: ... blocks the street' line",
          not any(x.startswith("Rear guard: A1.1 blocks") for k in on for x in on[k][2]))

    print("--- E. round 2 M2: RG1 leaves the fall back's own rearguard ('Rearguard <uid>', Z13z9) alone")

    def rg_in_window(nm, uid):
        """(Rearguard ticks, ticks with a 'Rear guard' group of uid inside its Rearguard window)."""
        rg = [t for t, n in nm.get(uid, []) if n.startswith("Rearguard ")]
        return rg, [t for t, n in nm.get(uid, []) if n.startswith("Rear guard") and rg and min(rg) <= t <= max(rg)]
    check("E1 yields(): a 'Rearguard A1.2' unit yields", "A1.2" in RG.yields([{"name": "Rearguard A1.2",
                                                                                "units": ["A1.2"]}]))
    new_pre = RG.FB_PREFIX
    RG.FB_PREFIX = tuple(x for x in new_pre if x[0] != "Rearguard ")   # the round 1 prefix list
    try:
        old2 = {k: scene(k) for k in ("S2", "S3")}
    finally:
        RG.FB_PREFIX = new_pre
    s3o = rg_in_window(old2["S3"][1], "A1.2")
    check("E2 old prefix list: S3 A1.2 gets 'Rear guard' groups while its Rearguard holds (critic M2)",
          len(s3o[1]) >= 5, s3o[1][:8])
    s3n = rg_in_window(on["S3"][1], "A1.2")
    s2o, s2n = rg_in_window(old2["S2"][1], "A1.5"), rg_in_window(scene("S2")[1], "A1.5")
    check("E3 fix: S3 A1.2 and S2 A1.5 have no 'Rear guard' group inside their Rearguard window",
          s3n[0] and s2n[0] and not s3n[1] and not s2n[1], (s3n[1][:5], s2n[1][:5]))
    check("E4 fix: S2 A1.5's Rearguard holds longer than with the old list (it was taken after one tick)",
          len(s2n[0]) > len(s2o[0]) + 5, (len(s2o[0]), len(s2n[0])))

    print("--- D. guard")
    errs = [x for k in on for x in on[k][2] if "error" in x.lower()]
    check("D1 full Tactician.step 150 ticks in three city scenes: no error line", not errs, errs[:3])
    check("D2 switches default on", __import__("importlib").reload(RG).RG_FB_YIELD_ON is True
          and RG.RG_NO_GENERAL_ON is True)
finally:
    RG.RG_FB_YIELD_ON, RG.RG_NO_GENERAL_ON = True, True

if fails:
    print("RESULT rg1_fix: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT rg1_fix: OK (0 errors)")
