"""test_twai_vil4f_lf1.py - VIL4f fix 15.12. (VIL sides step 1): LF1 leaves village plan units alone.

Session 20261215_012707, battle 2 (TWAI attacks a village): LF1 ("back level with the phalanx block", twai_linefront)
held 12 of 28 gap units 400 to 700 m from their gaps for the whole battle: the block was the one hoplite general A1.13
(a PHX1 block of one) and LF1 sent every plan unit ahead of it back level. twai_front2, twai_mcover and twai_pikewall
asked twai_village.plan_owned, twai_linefront did not. Fix: twai_linefront.candidates skips a unit whose group the plan
owns (twai_village.lf1_skips, switch VIL4F_LF1_ON). The scene is battle B of test_twai_vil4f.py (proxy fight, map
roman_minor_city_c) with a hoplite general behind the line as the block.
Start: python twai_dev\\tests\\test_twai_vil4f_lf1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_linefront as LF  # noqa: E402
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False   # the proxy fight has no streets
V.VIL4A_WP_ON = False
V.VIL4G_ON = False   # the same pins as test_twai_vil4f.py (battle B on the old through path)
import twai_vilfill as _VF  # noqa: E402
_VF.VIL4D_PHX_ON = _VF.VIL4D_BO2_ON = False   # VIL4d fix 15.12.: this step 1 scene needs the one-unit PHX1 block of the general (LF1 reference) and BO2 swap groups (C5)

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
PIKE, HOP, HAST, ARCH, PRIN = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Rom_Hastati", "3c_Aux_Archers",
                               "Rom_Principes_Early_Allied")
GATE = ["A1.%d" % i for i in range(2, 14)]



PRE = [None]
_cand = LF.candidates


def _cand_rec(tac, st, groups, foes, phal):
    """Records the group name of every line 1 unit as LF1 sees it (before its own group is written)."""
    gof = __import__("twai_linekeep").group_of(groups)
    for u in tac.with_role(st, "line1"):
        PRE[0].setdefault(u["id"], []).append(str((gof.get(u["id"]) or {}).get("name")))
    return _cand(tac, st, groups, foes, phal)


LF.candidates = _cand_rec


def lf1_taken(names):
    return {u for u, v in names.items() if any(n.startswith("Line 1 LF1 back") for _k, n in v)}


def vil_before(pre):
    return {u for u, v in pre.items() if any(n.startswith(("VIL1 ", "FORT1 ")) for n in v)}


def scene(on, ticks=60, kind="siege", with_map=True):
    """(log lines, {uid: [(tick, group name)]}, sim, {uid: [group name before LF1 per tick]}): battle B plus a hoplite general behind the army as PHX1 block."""
    V.VIL4F_LF1_ON = on
    own = [PF.un("A1.1", "Rom_General", -160, -470, men=100, kind="cav")]
    own += [PF.un("A1.%d" % i, PIKE, -160 + 25 * (i - 1), -470, men=160, kind="inf") for i in (2, 3, 4)]
    own += [PF.un("A1.%d" % i, HOP, -160 + 25 * (i - 1), -470, men=160, kind="inf") for i in (5, 6, 7)]
    own += [PF.un("A1.%d" % i, HAST, -160 + 25 * (i - 1), -470, men=160, kind="inf") for i in range(8, 14)]
    own += [PF.un("A1.14", ARCH, 190, -470, men=160, kind="ranged"), PF.un("A1.15", ARCH, 215, -470, men=160,
                                                                           kind="ranged")]
    own += [PF.un("A1.30", HOP, -20, -560, men=160, kind="inf")]
    for u in own:
        u["general"] = u["id"] in ("A1.1", "A1.30")
    his = [PF.un("E1.%d" % i, PRIN, -170 + 12 * i, -200 + (i % 3) * 15, men=145, kind="inf", vis=i > 10)
           for i in range(1, 12)]
    for e in his:
        e["general"] = False
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (-120.0, -470.0), (-124.0, -178.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.14": "missile", "A1.15": "missile"}
    t.roles.update({"A1.%d" % i: "line1" for i in range(2, 14)})
    t.roles["A1.30"] = "general"
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": "attacker", "battle_type": "settlement_unfortified"} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if with_map and kind:
        V.state(t)["model"] = VM
    sim = PF.CitySim(own + his, {e["id"]: ("hold", None) for e in his}, home=(-120, -500), ehome=VM.plaza)
    names, pre = {}, {}
    PRE[0] = pre
    for k in range(1, ticks + 1):
        st = PF.mkst(list(sim.u.values()), k)
        for u in st["units"]:
            if u["side"] == "E" and not his[int(u["id"].split(".")[1]) - 1]["visible"]:
                u["visible"] = any(math.hypot(u["x"] - a["x"], u["z"] - a["z"]) < 60 for a in st["units"]
                                   if a["side"] == "A")
        t.step(st, {})
        for g in t.last_groups or []:
            for uid in g.get("units") or []:
                names.setdefault(uid, []).append((k, g["name"]))
        sim.apply(t.last_groups)
        sim.step(k)
    return lg, names, sim, pre

try:
    print("--- A. lf1_skips")
    V.VIL4F_ON = V.VIL4F_LF1_ON = True
    check("A1 a VIL1 gap group is skipped by LF1", V.lf1_skips({"name": "VIL1 Southeast gap A1.5 stage"}))
    check("A2 a FORT1 group is skipped by LF1", V.lf1_skips({"name": "FORT1 hold West gap A1.3 fight"}))
    check("A3 field groups, a Claude directive, None and an empty group are not",
          not any(V.lf1_skips(g) for g in ({"name": "Line 1 pike wall"}, {"name": "H2 A1.3"}, {"name": "Claude: A1.2"},
                                           {"name": "Line 1 BO2 swap A1.5"}, None, {})))
    V.VIL4F_LF1_ON = False
    check("A4 own switch off: nothing is skipped", not V.lf1_skips({"name": "VIL1 Southeast gap A1.5 stage"}))
    V.VIL4F_LF1_ON, V.VIL4F_ON = True, False
    check("A5 VIL4F_ON off (the VIL4f family switch): nothing is skipped", not V.lf1_skips({"name": "VIL1 Southeast gap A1.5 stage"}))
    V.VIL4F_ON = True

    print("--- B. battle 2 scene, switch off reproduces the bug")
    lg0, nm0, _s0, pre0 = scene(False)
    plan0, held0 = vil_before(pre0), lf1_taken(nm0)
    check("B1 the hoplite general A1.30 is a block of one (PHX1 block logged)",
          any(x.startswith("PHX1: phalanx block A1.30") for x in lg0))
    check("B2 the plan owns at least 6 units in this scene", len(plan0) >= 6, sorted(plan0))
    check("B3 off: LF1 holds at least 3 plan units back level with the block", len(plan0 & held0) >= 3, sorted(plan0 & held0))
    check("B4 off: those plan units never stand in their gap group while held",
          all(not any(n.startswith("VIL1 ") for _k, n in nm0[u]) for u in plan0 & held0))

    print("--- C. switch on: LF1 leaves the plan alone")
    lg1, nm1, _s1, pre1 = scene(True)
    plan1, held1 = vil_before(pre1), lf1_taken(nm1)
    check("C1 on: the plan owns the same units as off", plan1 == plan0, (sorted(plan1), sorted(plan0)))
    check("C2 on: LF1 holds no plan unit", not (plan1 & held1), sorted(plan1 & held1))
    check("C3 on: every plan unit gets a VIL1 group",
          all(any(n.startswith("VIL1 ") for _k, n in nm1[u]) for u in plan1))
    check("C4 on: no LF1 log line names a plan unit",
          not any(x.startswith("LF1: %s " % u) for x in lg1 for u in plan1))
    check("C5 on: LF1 still holds a field unit (A1.5 and A1.6 sit in BO2 swap groups, not plan groups)",
          bool(held1) and held1 <= {u for u in nm1} - plan1, sorted(held1))
    check("C6 on: the PHX1 block of one is unchanged", any(x.startswith("PHX1: phalanx block A1.30") for x in lg1))
    check("C7 on: the plan still splits over at least 2 gaps",
          len({n.split(" gap ")[0] for v in nm1.values() for _k, n in v if n.startswith("VIL1 ") and " gap " in n}) >= 2)
    check("C8 on: the step logs no error", not any("error" in x.lower() for x in lg1 + lg0),
          [x for x in lg1 + lg0 if "error" in x.lower()][:2])

    print("--- D. other battles keep LF1")
    f_on = scene(True, ticks=30, kind=None)
    f_off = scene(False, ticks=30, kind=None)
    check("D1 field battle: the switch changes nothing (30 ticks)",
          json.dumps(f_on[1], sort_keys=True) == json.dumps(f_off[1], sort_keys=True))
    lgn, nmn, _sn, _pn = scene(True, ticks=30, with_map=False)
    check("D2 a village without a map: no VIL1 group, LF1 holds field units as before",
          not any(n.startswith("VIL1 ") for v in nmn.values() for _k, n in v) and bool(lf1_taken(nmn)))

    print("--- E. hooks and defaults")
    src = open(os.path.join(_twaipath.MOD_CODE, "twai_linefront.py"), encoding="utf-8").read()
    check("E1 one hook line in twai_linefront.candidates", src.count("lf1_skips(") == 1)
    check("E2 default on", __import__("importlib").reload(V).VIL4F_LF1_ON is True)
finally:
    V.VIL4F_LF1_ON = V.VIL4F_ON = True

print("RESULT vil4f_lf1: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
sys.exit(len(fails))
