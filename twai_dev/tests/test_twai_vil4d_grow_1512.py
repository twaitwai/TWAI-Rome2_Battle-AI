"""test_twai_vil4d_grow_1512.py - VIL4d fix 15.12. (session 20261215_083702, roman_minor_city_c, AI attacker, reinforcements).

Cause: A1 grew from 8 to 41 units by reinforcements and his hidden units were seen one by one. attack_mode counted 19 melee
units against 21 and flipped the village plan from mass to attrition for 12 s (the plan log kept that text), then back; the
mass plan, made with 18 foot (not a big mass), dropped the far Southwest gap and the 20 later units all went North and East.
Fix: twai_vilattr.grow_hold (mass is kept while the count still grows), twai_vilfill.replan / maybe_big (the mass plan is
made again once, latched, when late units make the foot a big mass; the one callable for later event triggers).
A: attack_mode. B: replan. C: _attack_plan. D: the plan text. E: full Tactician.step guard. F: hooks and defaults.
Start: python twai_dev\\tests\\test_twai_vil4d_grow_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib
import inspect
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilattr as VA  # noqa: E402
import twai_vilfill as VF  # noqa: E402
import twai_village as V  # noqa: E402
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False   # no street net in the synthetic scenes
V.VIL4A_WP_ON = False
V.VIL4G_ON = False

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
HAST, PRIN = "Rom_Hastati", "Rom_Principes_Early_Allied"
WG = "Southwest gap"


def tac_state(mode="mass"):
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s.update({"amode": mode, "go": False, "t0": None, "men": (1000, 1200), "cpm": 3.0})
    return t, s, lg


def own_n(n):
    return [PF.un("A1.%d" % (i + 2), HAST, 600 + 12 * (i % 10), 200 + 30 * (i // 10) + 10 * (i % 10), men=160, kind="inf")
            for i in range(n)]


def his_n(n):
    return [PF.un("E1.%d" % (40 + i), PRIN, -24 + 8 * (i % 3), -162 + 8 * (i // 3), men=145, kind="inf") for i in range(n)]


def sc(n, nh, tick):
    return PF.mkst(own_n(n) + his_n(nh), tick)


def fresh():
    t = T.Tactician(PF.DB, log=[].append)
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.phase = "advance"
    return t, V.state(t)


try:
    print("--- A. attack_mode")
    VA.VIL4D_GROW_ON = False
    t, s = fresh()
    m1 = VA.attack_mode(t, sc(14, 12, 41), s)
    m2 = VA.attack_mode(t, sc(19, 21, 50), s)
    check("A1 switch off: 14 vs 12 mass, then 19 vs 21 is attrition (the game test flip)", (m1, m2) == ("mass", "attrition"), (m1, m2))
    VA.VIL4D_GROW_ON = True
    lg = []
    t, s = fresh()
    t.log = lg.append
    VA.attack_mode(t, sc(14, 12, 41), s)
    m = VA.attack_mode(t, sc(19, 21, 50), s)
    check("A2 on: 19 vs 21 right after the counts grew stays mass", m == "mass", m)
    check("A3 one log line says why", sum("mode stays mass" in x for x in lg) == 1 and "grew 0 s ago" in lg[-1], lg[-2:])
    VA.attack_mode(t, sc(19, 21, 70), s)
    check("A4 the line is said once while the hold lasts", sum("mode stays mass" in x for x in lg) == 1, lg)
    m = VA.attack_mode(t, sc(19, 21, 100), s)
    check("A5 50 s after the last growth: still mass", m == "mass", m)
    m = VA.attack_mode(t, sc(19, 21, 111), s)
    check("A6 60 s after the last growth with the same counts: attrition (the count settled)", m == "attrition", m)
    check("A7 the new mode is logged as a change from mass", any("mode attrition" in x and "was mass" in x for x in lg), lg[-2:])
    check("A8 it stays attrition on the next tick (no flip-flop)", VA.attack_mode(t, sc(19, 21, 112), s) == "attrition")
    t, s = fresh()
    check("A9 the first sighting is no growth: 19 vs 21 as the first count is attrition", VA.attack_mode(t, sc(19, 21, 41), s) == "attrition")
    t, s = fresh()
    VA.attack_mode(t, sc(14, 12, 41), s)
    m = VA.attack_mode(t, sc(14, 21, 50), s)
    check("A10 only his count grew (hidden units seen): mass is kept", m == "mass", m)
    t, s = fresh()
    check("A11 grow_hold never raises on rubbish", VA.grow_hold(t, None, 5, "mass", "attrition", 1, 1) is False)
    check("A12 grow_hold: a mass that stays mass is no hold", VA.grow_hold(t, s, 5, "mass", "mass", 3, 3) is False)

    print("--- B. replan")
    t, s, lg = tac_state()
    s["aplan"] = {"gaps": ["North gap"], "want": {"North gap": []}}
    check("B1 replan drops the plan and logs the reason", VF.replan(t, s, "test reason") is True and s["aplan"] is None
          and any("the mass plan is made again: test reason" in x for x in lg), lg)
    s["aplan"] = {"gaps": ["North gap"], "want": {"North gap": []}}
    check("B2 the same reason is latched", VF.replan(t, s, "test reason") is False and s["aplan"] is not None)
    check("B3 another reason works", VF.replan(t, s, "other") is True)
    s["aplan"] = {"gaps": ["North gap"], "want": {"North gap": []}}
    s["go"] = True
    check("B4 not after the go", VF.replan(t, s, "late") is False and s["aplan"] is not None)
    check("B5 after_go=True is allowed (a later event trigger)", VF.replan(t, s, "late", after_go=True) is True)
    s["aplan"] = {"gaps": [], "want": {}}
    s["go"] = False
    VF.VIL4D_REPLAN_ON = False
    check("B6 switch off: no replan", VF.replan(t, s, "off") is False and s["aplan"] is not None)
    VF.VIL4D_REPLAN_ON = True
    s["aplan"] = None
    check("B7 no plan yet: nothing to drop", VF.replan(t, s, "none") is False)

    print("--- C. _attack_plan")

    def plan(t, s, n, tick):
        st = PF.mkst(own_n(n) + his_n(6), tick)
        return V._attack_plan(t, st, s, VM, his_n(6), own_n(n))

    t, s, lg = tac_state()
    plan(t, s, 18, 10)
    ap = s["aplan"]
    check("C1 18 foot: the plan is not big and has no Southwest gap", ap["big"] is False and WG not in ap["gaps"], ap["gaps"])
    plan(t, s, 20, 11)
    check("C2 20 foot (not over 24): the plan stays", s["aplan"] is ap and not any("made again" in x for x in lg))
    plan(t, s, 28, 12)
    check("C3 28 foot: the mass plan is made again once, big, with the Southwest gap",
          s["aplan"] is not ap and s["aplan"]["big"] is True and WG in s["aplan"]["gaps"] and len(s["aplan"]["gaps"]) == 4
          and sum("made again" in x for x in lg) == 1, (s["aplan"]["gaps"], lg[-3:]))
    ap2 = s["aplan"]
    plan(t, s, 30, 13)
    check("C4 latched: 30 foot makes no third plan", s["aplan"] is ap2 and sum("made again" in x for x in lg) == 1)
    check("C5 every foot unit is in the new plan",
          sorted(x for v in ap2["want"].values() for x in v) == sorted(u["id"] for u in own_n(30)))
    VF.VIL4D_REPLAN_ON = False
    t, s, lg = tac_state()
    plan(t, s, 18, 10)
    ap = s["aplan"]
    plan(t, s, 28, 12)
    check("C6 switch off: the old plan stays, late units fill it", s["aplan"] is ap and WG not in ap["gaps"])
    VF.VIL4D_REPLAN_ON = True
    t, s, lg = tac_state()
    plan(t, s, 18, 10)
    ap = s["aplan"]
    s["go"] = True
    plan(t, s, 28, 12)
    check("C7 after the go no new plan", s["aplan"] is ap)
    t, s, lg = tac_state()
    plan(t, s, 18, 10)
    s["aplan"].pop("big")
    ap = s["aplan"]
    plan(t, s, 28, 12)
    check("C8 a plan of an older state (no big key) is not touched", s["aplan"] is ap)

    print("--- D. the plan text")
    t, s, lg = tac_state()
    VA.VIL4D_GROW_ON = True
    VA.attack_mode(t, sc(14, 12, 41), s)
    st = sc(19, 21, 50)
    pl = V.local_plan(t, st)
    check("D1 the level easy plan at the moment of the count flip says mass, not attrition",
          pl is not None and "attrition" not in pl["intent"] and "mass" in pl["intent"], pl and pl["intent"][:120])
    VA.VIL4D_GROW_ON = False
    t, s, lg = tac_state()
    VA.attack_mode(t, sc(14, 12, 41), s)
    pl = V.local_plan(t, st)
    check("D2 switch off: the old text (attrition)", pl is not None and "attrition" in pl["intent"], pl and pl["intent"][:120])
    VA.VIL4D_GROW_ON = True

    print("--- E. full Tactician.step guard")

    def run(on):
        VA.VIL4D_GROW_ON = VF.VIL4D_REPLAN_ON = on
        own = [PF.un("A1.%d" % i, HAST, 560 + 14 * (i % 10), 200 + 20 * (i // 10), men=160, kind="inf") for i in range(2, 22)]
        late = [PF.un("A1.%d" % i, HAST, 950 + 6 * (i - 36), 400, men=160, kind="inf") for i in range(36, 46)]
        his = his_n(8)
        t, s, lg = tac_state("mass")
        t.roles = {u["id"]: "line1" for u in own + late}
        s["amode"] = None
        for k in range(1, 61):
            u = own + (late if k > 20 else [])
            t.step(PF.mkst(u + his, k), {})
        return t, s, lg
    for on in (True, False):
        t, s, lg = run(on)
        errs = [x for x in lg if "error" in x.lower() or "Traceback" in x]
        check("E%d full step 60 ticks, switches %s: no error line, a plan exists" % (1 if on else 2, "on" if on else "off"),
              not errs and s.get("aplan") is not None, errs[:2])
    VA.VIL4D_GROW_ON = VF.VIL4D_REPLAN_ON = True

    print("--- F. hooks and defaults")
    src = inspect.getsource(V)
    check("F1 twai_village has the hooks once each", src.count("VF.maybe_big(") == 1 and src.count("VF.wait_spot(") == 1)
    check("F2 twai_vilattr calls grow_hold once", inspect.getsource(VA).count("if grow_hold(") == 1)
    importlib.reload(VA)
    importlib.reload(VF)
    check("F3 defaults: switches on, 60 s", VA.VIL4D_GROW_ON and VF.VIL4D_REPLAN_ON and VA.VIL4D_GROW_S == 60.0)
finally:
    VA.VIL4D_GROW_ON = VF.VIL4D_REPLAN_ON = True

print("RESULT vil4d_grow_1512: %s (%d fails)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
