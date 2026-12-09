"""test_twai_vil4f.py - VIL4f (critic round 1, H1, 07.12.): in a village or fort battle the field rules leave the units
of the village / fort plan alone. Before, a village counted as "field" for twai_pikepin.field and twai_linekeep.gate
(kind siege, but no siege_def / siege_att), so PKW1/PHX1 (with BO1's target drop and BA2) took VIL1 gap-attack pikes
and hoplites into "Line 1 pike wall" and H2 vetoed their gap attacks: VIL4d's split over several gaps was undone
(battle B, game test 20261207_011840: "BO1: A1.2 / A1.3 / A1.4 keeps its front ... drops the PT1 task", 75 "PKW1: in
the pike wall" trace samples). Scene: battle B numbers (2340 vs 1595, 10 of 11 defenders hidden) on the real map
roman_minor_city_c, proxy fight (testtools/twai_proxyfight.py), 200 ticks, switch on and off.
Start: python twai_dev\\tests\\test_twai_vil4f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False   # SN fix 09.12.: this test measures its own fix on the old straight attack (the proxy fight has no streets)
V.VIL4A_WP_ON = False   # round 2 H4 pinned off: C8 compares VIL4F on/off on the old through path (with H4 both
#                         runs end near his full losses, 982 vs 985, and the comparison says nothing)

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
PIKE, HOP, HAST, ARCH, PRIN = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Rom_Hastati", "3c_Aux_Archers",
                               "Rom_Principes_Early_Allied")
BLOCK = ["A1.%d" % i for i in range(2, 8)]   # pikes A1.2-A1.4, hoplites A1.5-A1.7


def battle_b(on, ticks=200, kind="siege", with_map=True):
    """(log lines, {uid: [group names per tick]}, sim) of the battle B scene with VIL4F_ON = on."""
    V.VIL4F_ON = on
    own = [PF.un("A1.1", "Rom_General", -160, -470, men=100, kind="cav")]
    own += [PF.un("A1.%d" % i, PIKE, -160 + 25 * (i - 1), -470, men=160, kind="inf") for i in (2, 3, 4)]
    own += [PF.un("A1.%d" % i, HOP, -160 + 25 * (i - 1), -470, men=160, kind="inf") for i in (5, 6, 7)]
    own += [PF.un("A1.%d" % i, HAST, -160 + 25 * (i - 1), -470, men=160, kind="inf") for i in range(8, 14)]
    own += [PF.un("A1.14", ARCH, 190, -470, men=160, kind="ranged"), PF.un("A1.15", ARCH, 215, -470, men=160,
                                                                           kind="ranged")]
    for u in own:
        u["general"] = u["id"] == "A1.1"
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
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": "attacker", "battle_type": "settlement_unfortified"} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if with_map and kind:
        V.state(t)["model"] = VM
    sim = PF.CitySim(own + his, {e["id"]: ("hold", None) for e in his}, home=(-120, -500), ehome=VM.plaza)
    names = {}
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
    return lg, names, sim


def taken(names):
    """{uid: first (tick, name)} of a block unit that had a VIL1 gap group and later a field group (pike wall, H2)."""
    out = {}
    for uid in BLOCK:
        gap = False
        for k, n in names.get(uid, []):
            if n.startswith("VIL1 ") and " gap " in n:
                gap = True
            elif gap and (n.startswith("Line 1 pike wall") or n.startswith("H2 ")):
                out.setdefault(uid, (k, n))
    return out


V.VIL4G_ON = False   # VIL4g's inner-point latch moves both C8 arms (his lost off 774, on 764, 1 %); C8 pins VIL4f's old scene
try:
    # ---------------------------------------------------------------- A. the owner test
    print("--- A. plan_owned")
    check("A1 a VIL1 gap attack group is plan owned", V.plan_owned({"name": "VIL1 Southeast gap A1.5 through"}))
    check("A2 VIL4e square holders and FORT1 gap holders are plan owned",
          V.plan_owned({"name": "VIL1 hold square North street A1.2"})
          and V.plan_owned({"name": "FORT1 hold West gap A1.3 fight"}))
    check("A3 field groups are not: Line 1 pike wall, H2, a Claude directive, None",
          not any(V.plan_owned(g) for g in ({"name": "Line 1 pike wall"}, {"name": "H2 A1.3"},
                                            {"name": "Claude: A1.2"}, None, {})))
    V.VIL4F_ON = False
    check("A4 switch off: nothing is plan owned", not V.plan_owned({"name": "VIL1 Southeast gap A1.5 through"}))
    V.VIL4F_ON = True

    # ---------------------------------------------------------------- B. battle B, switch off: the critic's bug
    print("--- B. battle B scene, switch off (old behaviour)")
    lg0, nm0, sim0 = battle_b(False)
    tk0 = taken(nm0)
    check("B1 switch off reproduces H1: gap pikes / hoplites taken into the pike wall or an H2 group", len(tk0) >= 2,
          tk0)
    check("B2 switch off: BO1 drops a VIL1 gap target ('BO1: ... keeps its front')",
          any(x.startswith("BO1: ") and "keeps its front" in x for x in lg0))

    # ---------------------------------------------------------------- C. battle B, switch on
    print("--- C. battle B scene, switch on")
    lg1, nm1, sim1 = battle_b(True)
    tk1 = taken(nm1)
    check("C1 no gap pike or hoplite is taken into 'Line 1 pike wall' or an H2 group", not tk1, tk1)
    check("C2 no BO1 target drop on a village plan unit", not any(x.startswith("BO1: ") and "keeps its front" in x
                                                                  for x in lg1),
          [x for x in lg1 if x.startswith("BO1: ")][:3])
    check("C3 no H2 veto on a village plan unit", not any(x.startswith("H2: veto") and any(
        (" %s " % u) in x for u in BLOCK) for x in lg1), [x for x in lg1 if x.startswith("H2: veto")][:3])
    check("C4 no 'PKW1/PHX1: ... back into the' line for a VIL1 group",
          not any(x.startswith(("PKW1:", "PHX1:")) and "back into the" in x and "(VIL1" in x for x in lg1))
    far = [x for x in lg1 if x.startswith("Phalanx: ") and " on (phalanx block, " in x
           and int(x.split(" m away")[0].split()[-1]) > 60]
    check("C5 no PHX1 block phalanx on far from the enemy (PH5b's 50 m rule holds)", not far, far[:3])
    gaps = {n.split(" gap ")[0] for uid in BLOCK for _k, n in nm1.get(uid, []) if n.startswith("VIL1 ") and " gap " in n}
    check("C6 the VIL4d split stays: the block units attack through 2 or more gaps", len(gaps) >= 2, gaps)
    check("C7 VIL4d decided mass (log)", any(x.startswith("VIL4d: mass on") for x in lg1))
    lost = lambda s, side: sum(s.start[k] - u["men"] for k, u in s.u.items() if u["side"] == side)
    routed = lambda s: sum(1 for u in s.u.values() if u["side"] == "A" and u["routing"])
    print("      proxy outcome (no evidence, houses ignored): off own lost %d, his lost %d, own routed %d; on own lost "
          "%d, his lost %d, own routed %d" % (lost(sim0, "A"), lost(sim0, "E"), routed(sim0), lost(sim1, "A"),
                                             lost(sim1, "E"), routed(sim1)))
    check("C8 the proxy fight is not worse with the switch on (his losses at least as high)",
          lost(sim1, "E") >= lost(sim0, "E"), (lost(sim1, "E"), lost(sim0, "E")))

    # ---------------------------------------------------------------- D. other battles keep the field rules
    print("--- D. field battle and village without a map")

    def field(on):
        lgx, nmx, _s = battle_b(on, ticks=40, kind=None)
        return json.dumps(nmx, sort_keys=True)
    check("D1 field battle: the switch changes nothing (40 ticks)", field(True) == field(False))
    lgn, nmn, _s = battle_b(True, ticks=40, with_map=False)
    check("D2 a village without a map: no VIL1 group, the field block rules lead (PHX1 block logged)",
          not any(n.startswith("VIL1 ") for v in nmn.values() for _k, n in v)
          and any(x.startswith("PHX1: phalanx block ") for x in lgn))

    # ---------------------------------------------------------------- E. hooks, guard, default
    print("--- E. hooks and guard")
    src = lambda f: open(os.path.join(_twaipath.MOD_CODE, f), encoding="utf-8").read()
    check("E1 hooks: PKW1 _sort and H2 _Ctx ask twai_village.plan_owned (one line each)",
          src("twai_pikewall.py").count("plan_owned(") == 1 and src("twai_front2.py").count("plan_owned(") == 1)
    errs = [x for x in lg0 + lg1 + lgn if "error" in x.lower()]
    check("E2 full Tactician.step over 200 ticks, switch on and off: no error line", not errs, errs[:3])
    check("E3 switch default on", __import__("importlib").reload(V).VIL4F_ON is True)
finally:
    V.VIL4F_ON = True

if fails:
    print("RESULT vil4f: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4f: OK (0 errors)")
