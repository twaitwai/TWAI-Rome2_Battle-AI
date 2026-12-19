"""test_twai_vil4a_fix3.py - VIL4a / VIL4g / VIL1 / NRP1 fix 09.12. (owner, game test 20261209_103058, roman_minor_city_c,
the AI attacks a village): (A) every through / centre unit its own column point, ALN1c clamp spots never on one point
(twai_vilpush.spots, clamp_spot, switch twai_village.VIL4A_COL_ON); (B) ALN1c's team of a VIL1 attack unit is the whole
village attack that joins its fight in time (twai_vilpush.team, VIL4G_TEAM_ON); (C) a sure village map starts the gap approach at the battle start,
the go clock waits for the staging, the withdraw may come at the plan (twai_vilpush.early / hold_go / plan_withdraw,
VIL1_EARLY_ON); (D) the VIL4d hand-over lets a phalanx leave the NR1d hold in a village (twai_vilpush.handed,
NRP1_VIL_ON); (E) the VIL4d plan texts; (H) VIL4d fix: in attrition riders and elephants wait at a street knot
(twai_vilattr.knot, VIL4D_KNOT_ON), a strike stays possible; (F) FORT1 unchanged; (G) full-step guard: the real Commander over the Consentia
replay, VIL1 through / centre targets never within 10 m of each other after the go (switch off: the shared point).
Real map roman_minor_city_c, types from twai_units.json. Start: python twai_dev\\tests\\test_twai_vil4a_fix3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_patharound").PA1_TOWN_ON = False   # PA1T 19.12. pin: walking through own units in the village moves this chaotic proxy (map pick near-tie, the old PA1 control scene); test_twai_pa1t covers PA1T
import twai_scene  # noqa: F401,E402  (a fresh temp game folder before any runtime import: the Commander guard)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import twai_vilattr as _VIL4D_PIN   # noqa: E402  VIL4d (13.12.2026) pinned off: this file checks the 09.12. attack mode;
_VIL4D_PIN.VIL4D_PR_ON, _VIL4D_PIN.VIL4D_WD_ON = False, True   # VIL4d itself: test_twai_w1_1312.py
import importlib
import json
import math
import os
import shutil
import sys
import tempfile

import twai_alone as AL
import twai_exec as X
import twai_noretreat as NR
import twai_paths as P
import twai_tactics as T
import twai_vilattr as VA
import twai_village as V
import twai_vilpush as VP

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


# switch values at import (a pinned switch stays as pinned; checks that need a switch on are skipped when it is off)
ON = {k: bool(getattr(V, k)) for k in ("VIL4A_COL_ON", "VIL4G_TEAM_ON", "VIL1_EARLY_ON", "VIL4D_KNOT_ON")}
ON["NRP1_VIL_ON"] = bool(VP.NRP1_VIL_ON)


def need(section, sws, ids):
    off = [k for k in sws if not ON[k]]
    for c in ids if off else ():
        print("SKIP  %s: %s off" % (c, ", ".join(off)))
    return not off


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(KARTEN, *MAP)
PRIN, LIB, HOP, GEN, ARCH, ELE, SWORD = ("Rom_Principes_Early_Allied", "Car_Libyan_Spears", "AOR_9_lucanian_hoplites",
                                         "Rom_General", "3c_Aux_Archers", "3c_Sas_Armoured_Indian_War_Elephants",
                                         "Gal_Shortswordsmen")


def unit(uid, x, z, typ, men=160, vis=True):
    kind = "ranged" if DB.role_of({"type": typ}) in ("missile_inf", "javelin_inf") else (
        "cav" if typ == GEN else "inf")
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": vis, "ammo": 100 if kind == "ranged" else None,
            "general": typ == GEN, "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def army(own, his, vis=True):
    us = [unit("A1.%d" % (k + 1), -160 + 25 * k, -470, ty, mn) for k, (ty, mn) in enumerate(own)]
    us += [unit("E1.%d" % (k + 1), -170 + 12 * (k + 1), -200 + ((k + 1) % 3) * 15, ty, mn, vis)
           for k, (ty, mn) in enumerate(his)]
    return us


def scene(tick, us, caps=("withdraw",)):
    us = [dict(u) for u in us]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": list(caps) if caps is not None else None}


def tactician(logs, own_ids, sure="deployment"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (-120.0, -470.0), (-124.0, -178.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {u: "line1" for u in own_ids}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s["load"] = {"model": VM, "sure": sure, "n": 1, "lead": 1.8, "text": "test"}
    return t


def stages(t):
    return sorted(g["units"][0] for g in t.last_groups or [] if g["name"].startswith("VIL1 ") and g["name"].endswith(" stage"))


def far(a, b, m=10.0):
    return math.hypot(a[0] - b[0], a[1] - b[1]) >= m


def pairwise(pts, m=10.0):
    pts = list(pts)
    return all(far(pts[i], pts[j], m) for i in range(len(pts)) for j in range(i + 1, len(pts)))


G0 = sorted(VM.gaps, key=lambda g: g["name"])
GA, GB = G0[0], G0[1]
try:
    # ---------------------------------------------------------------- A. own column points
    if need('A', ('VIL4A_COL_ON',), ('A1', 'A2', 'A3', 'A5', 'A6', 'A7')):
        try:
            print("--- A. own column points (VIL4a fix)")
            lg = []
            t = tactician(lg, [])
            s = V.state(t)
            s["go"] = True
            ins = [unit("A1.%d" % k, VM.plaza[0] + 4 * k, VM.plaza[1] + 3 * k, PRIN) for k in (1, 2)]
            outs = [unit("A1.%d" % k, *V._add(GA["pt"], GA["out"], 60 + 20 * k), typ=PRIN) for k in (3, 4, 5)]
            want = {GA["name"]: ins + outs}
            sp = VP.spots(t, scene(20, ins + outs), s, VM, [GA], want, set())
            check("A1 one gap, 2 units through and 3 outside: five own points, never two within 10 m; the first through unit "
                  "at the plaza, the first outside unit at the gap's inner point", len(sp) == 5 and pairwise(sp.values())
                  and not far(sp["A1.1"], VM.plaza, 1.0) and not far(sp["A1.3"], GA["inner"], 1.0), sp)
            insb = [unit("A1.%d" % k, VM.plaza[0] - 4 * k, VM.plaza[1] - 3 * k, PRIN) for k in (6, 7)]
            sp2 = VP.spots(t, scene(20, ins + insb), s, VM, [GA, GB], {GA["name"]: ins, GB["name"]: insb}, set())
            check("A2 mass on two gaps: the leads of both centre columns are not stacked on the plaza (one at it, the other "
                  "on along its own street), all four 10 m apart", len(sp2) == 4 and pairwise(sp2.values())
                  and not far(sp2["A1.1"], VM.plaza, 1.0) and far(sp2["A1.6"], VM.plaza), sp2)
            sp3 = VP.spots(t, scene(20, ins + outs), s, VM, [GA], want, {"A1.1", "A1.3"})
            s["go"] = False
            pre = VP.spots(t, scene(20, ins + outs), s, VM, [GA], want, set())
            s["go"] = True
            V.VIL4A_COL_ON = False
            off = VP.spots(t, scene(20, ins + outs), s, VM, [GA], want, set())
            V.VIL4A_COL_ON = ON['VIL4A_COL_ON']
            check("A3 units the attrition queue or the street walk took (walk) get no point, the next ones lead the columns; "
                  "before the go and with VIL4A_COL_ON off: no own points (the old shared inner point and plaza)",
                  set(sp3) == {"A1.2", "A1.4", "A1.5"} and not far(sp3["A1.2"], VM.plaza, 1.0)
                  and not far(sp3["A1.4"], GA["inner"], 1.0) and pre == {} and off == {}, (sp3, pre, off))
            gl = [tuple(GA["inner"]), tuple(GA["pt"]), tuple(V._add(GA["pt"], GA["out"], 600.0))]
            sl = VP._slots(gl, 6, [], V.VIL1_STAGE_STEP_M, VA.VIL4D_Q_MIN_M)
            u4 = [unit("A1.%d" % (10 + k), *V._add(GA["pt"], GA["out"], 300 + 20 * k), typ=PRIN) for k in range(6)]
            u4[5].update(x=sl[5][0], z=sl[5][1])
            s["through"].clear()
            s.pop("nowp", None)
            VP.spots(t, scene(21, u4), s, VM, [GA], {GA["name"]: u4}, set())
            old_latch = (math.hypot(sl[5][0] - GA["pt"][0], sl[5][1] - GA["pt"][1]) <= V.VIL1_THROUGH_M
                         or math.hypot(sl[5][0] - GA["inner"][0], sl[5][1] - GA["inner"][1]) <= V.VIL1_READY_M)
            check("A5 a unit standing at its own through point (75 m behind the inner point) counts as through (latched), "
                  "no old latch would take it", s["through"].get("A1.15") is True and not old_latch
                  and not VM.is_inside(*sl[5]) and len(s["through"]) == 1, (s["through"], old_latch))
            gap_at = math.hypot(gl[0][0] - gl[1][0], gl[0][1] - gl[1][1])
            outside = [u["id"] for u, p in zip(u4[:5], sl) if VP._along(gl, p) > gap_at + 1.0]
            check("A6 a through point outside the gap point: the unit gets no gap waypoint behind it (nowp latch); one inside "
                  "the gap keeps it", set(outside) <= s.get("nowp", set()) and "A1.10" not in s.get("nowp", set()),
                  (outside, s.get("nowp")))
            s["mine"] = {"A1.1", "A1.2", "A1.3"}
            fwd = (0.0, 1.0)
            st_c = scene(30, ins + outs)
            p1 = VP.clamp_spot(t, st_c, None, ins[0], (100.0, -150.0), fwd, {})
            p2 = VP.clamp_spot(t, st_c, None, ins[1], (100.0, -150.0), fwd, {})
            p3 = VP.clamp_spot(t, st_c, None, outs[0], (103.0, -152.0), fwd, {"A1.1": (90.0, -170.0)})
            V.VIL4A_COL_ON = False
            p4 = VP.clamp_spot(t, scene(31, ins), None, ins[1], (100.0, -150.0), fwd, {})
            V.VIL4A_COL_ON = ON['VIL4A_COL_ON']
            check("A7 ALN1c clamp spots of VIL1 attack units in one tick: the second moves 15 m back along the axis, a third "
                  "again (also off another unit's target); switch off: unchanged",
                  p1 == (100.0, -150.0) and p2 == (100.0, -165.0) and pairwise([p1, p2, p3]) and p4 == (100.0, -150.0),
                  (p1, p2, p3, p4))
        except Exception as ex:  # noqa: BLE001  (a crash is one FAIL, the next section runs)
            check("A section ran without an error", False, repr(ex))

    # ---------------------------------------------------------------- B. whole-attack team
    if need('B', ('VIL4G_TEAM_ON',), ('B1', 'B2', 'B3')):
        try:
            print("--- B. whole-attack team (VIL4g fix)")
            lgb = []
            tb = tactician(lgb, [])
            sb = V.state(tb)
            us = [unit("A1.1", 0, -40, GEN, 100), unit("A1.2", 0, 0, PRIN), unit("A1.3", 20, 0, PRIN),
                  unit("A1.4", -30, -60, ARCH, 120), unit("A1.5", 40, -80, ELE, 24), unit("A1.6", 40, 0, PRIN),
                  unit("A1.7", 80, -90, PRIN), unit("A1.8", -60, -90, PRIN), unit("A1.9", -250, -300, PRIN),
                  unit("A1.10", 60, -90, PRIN), unit("E1.1", 0, 210, LIB, 300),
                  unit("E1.2", 25, 210, LIB, 300), unit("E1.3", -25, 210, LIB, 300)]
            stb = scene(40, us)
            stb["units"][7]["routing"] = True
            own = [u for u in stb["units"] if u["side"] == "A"]
            ens = [u for u in stb["units"] if u["side"] == "E"]
            sb["mine"] = {"A1.1", "A1.2", "A1.3", "A1.4", "A1.6", "A1.7", "A1.8", "A1.9", "A1.10"}
            tb.withdrawn.add("A1.7")
            team0 = [own[1], own[2]]
            tm = VP.team(tb, stb, own[1], own, team0, ens)
            ids = {u["id"] for u in tm}
            check("B1 team of a VIL1 attack unit: the units VIL1 claimed plus own elephants that join its fight in time "
                  "(street walk less GRP1 reach no later than its gap group + GRP1_PATH_TOL_S): the general, the "
                  "archers in range, the elephant, foot beside it (A1.6); foot 100 m behind (A1.10) and across the village "
                  "(A1.9) left out; "
                  "routing (A1.8) and withdrawn (A1.7) left out",
                  ids == {"A1.1", "A1.2", "A1.3", "A1.4", "A1.5", "A1.6"}, ids)
            sb["mine"].discard("A1.2")
            t_not = VP.team(tb, stb, own[1], own, team0, ens)
            sb["mine"].add("A1.2")
            V.VIL4G_TEAM_ON = False
            t_off = VP.team(tb, stb, own[1], own, team0, ens)
            V.VIL4G_TEAM_ON = ON['VIL4G_TEAM_ON']
            tb.battle["ai"] = "defender"
            t_def = VP.team(tb, stb, own[1], own, team0, ens)
            tb.battle["ai"] = "attacker"
            check("B2 the old gap group team: a unit VIL1 did not claim, switch off, village defence",
                  t_not is team0 and t_off is team0 and t_def is team0)
            m_al = AL._mem(tb, 40)
            o = ("move", 0.0, 210.0, "run", None)
            tgt = {"A1.2": (0.0, 210.0)}
            ref = (0.0, (0.0, 1.0), [own[2]])
            V.VIL4G_TEAM_ON = False
            c_off = AL._clamp(tb, stb, m_al, own[1], o, tgt, [], own, ens, (0.0, 1.0), ref)
            V.VIL4G_TEAM_ON = ON['VIL4G_TEAM_ON']
            c_on = AL._clamp(tb, stb, m_al, own[1], o, tgt, [], own, ens, (0.0, 1.0), ref)
            v0, v1 = AL.value(tb, team0, ens), AL.value(tb, tm, ens)
            check("B3 full ALN1c clamp (twai_alone._clamp): 2 foot vs 3 spears at its target is clamped with the gap group "
                  "team (value %.2f under %.1f), the whole attack (%.2f) lets it go, logged 'VIL4g: ALN1c team'"
                  % (v0, AL.ALN1_VALUE, v1), c_off is not None and c_on is None and v0 < AL.ALN1_VALUE <= v1
                  and any(x.startswith("VIL4g: ALN1c team of A1.2") for x in lgb), (c_off, c_on, v0, v1))
        except Exception as ex:  # noqa: BLE001  (a crash is one FAIL, the next section runs)
            check("B section ran without an error", False, repr(ex))

    # ---------------------------------------------------------------- C. early approach
    if need('C', ('VIL1_EARLY_ON',), ('C1', 'C2', 'C3', 'C4', 'C5')):
        try:
            print("--- C. early approach (VIL1 fix)")
            own8, his6 = [(PRIN, 160)] * 8, [(LIB, 160)] * 6
            lc = []
            usc = army(own8, his6, vis=False)
            tc = tactician(lc, [u["id"] for u in usc if u["side"] == "A"])
            tc.step(scene(1, usc))
            sc = V.state(tc)
            st1 = stages(tc)
            check("C1 sure map, no enemy known: the gap groups stage at the battle start (tick 1; every foot unit, A1.1 is "
                  "the general), logged 'VIL1: early approach', no 'he came out' field step", len(st1) == 7 and sc.get("early") is True
                  and any(x.startswith("VIL1: early approach") for x in lc) and not any("he came out" in x for x in lc),
                  (st1, sc.get("early"), lc[-3:]))
            tc.step(scene(200, usc))
            _hold = VP.hold_go
            VP.hold_go = lambda *a: False
            lc2 = []
            usx = army(own8, his6, vis=False)
            tx = tactician(lc2, [u["id"] for u in usx if u["side"] == "A"])
            tx.step(scene(1, usx))
            tx.step(scene(200, usx))
            VP.hold_go = _hold
            check("C2 the army still far from its stage points at t=200: no go (the go clock waits for the staging); control "
                  "without the clock hold: the go fires on the timeout while the army is far out",
                  sc["go"] is False and sc["t0"] == 200 and V.state(tx)["go"] is True, (sc["go"], sc["t0"], V.state(tx)["go"]))
            usv = [dict(u, visible=True) for u in usc]
            tc.step(scene(205, usv))
            check("C3 the first sighting before the go: early ends, the gap plan is made anew with his positions (logged)",
                  sc.get("early") == "done" and any("first enemy seen during the early approach: the gap plan is made anew" in x
                                                     for x in lc), (sc.get("early"), lc[-3:]))
            V.VIL1_EARLY_ON = False
            lo = []
            uso = army(own8, his6, vis=False)
            to = tactician(lo, [u["id"] for u in uso if u["side"] == "A"])
            to.step(scene(1, uso))
            V.VIL1_EARLY_ON = ON['VIL1_EARLY_ON']
            ln = []
            usn = army(own8, his6, vis=False)
            tn = tactician(ln, [u["id"] for u in usn if u["side"] == "A"], sure=None)
            tn.step(scene(1, usn))
            check("C4 switch off, or a map pick that is not sure: no VIL1 group before the first sighting (as before)",
                  stages(to) == [] and stages(tn) == [] and not any("early approach" in x for x in lo + ln), (stages(to), stages(tn)))
            lw = []
            usw = army([(LIB, 160)] * 5, [(PRIN, 160)] * 8, vis=False)
            tw = tactician(lw, [u["id"] for u in usw if u["side"] == "A"])
            tw.step(scene(1, usw))
            lw2 = []
            usw2 = army([(LIB, 160)] * 5, [(PRIN, 160)] * 8, vis=True)
            tw2 = tactician(lw2, [u["id"] for u in usw2 if u["side"] == "A"])
            tw2.step(scene(1, usw2))
            check("C5 fewer and worse melee units with the early approach: the VIL4d withdraw at the plan, before any staging "
                  "or go; enemy seen at once (no early approach): the withdraw still waits for the go",
                  getattr(tw, "hopeless", False) and not V.state(tw)["go"] and any(x.startswith("VIL4d: withdraw:") for x in lw)
                  and not getattr(tw2, "hopeless", False) and V.state(tw2).get("early") == "seen",
                  (getattr(tw, "hopeless", None), getattr(tw2, "hopeless", None), V.state(tw2).get("early")))
        except Exception as ex:  # noqa: BLE001  (a crash is one FAIL, the next section runs)
            check("C section ran without an error", False, repr(ex))

    # ---------------------------------------------------------------- D. village phalanx hand-over
    if need('D', ('NRP1_VIL_ON',), ('D1', 'D2')):
        try:
            print("--- D. a relieved phalanx leaves in a village (NRP1 fix)")
            BACK = ("move", 0.0, -120.0, "run", None, None)
            REL = {"A1.3": BACK, "A1.7": ("attack", "E1.2", "melee"), "A1.2": ("attack", "E1.3", "melee")}

            def nr_scene(tick):
                us = [unit("A1.3", 0, 0, HOP, 150), unit("A1.7", -10, 8, SWORD, 150), unit("A1.2", 12, 8, SWORD, 150),
                      unit("E1.2", -3, 6, SWORD, 150), unit("E1.3", 5, 6, SWORD, 150)]
                for u in us:
                    u["kind"], u["bearing"] = "inf", (0.0 if u["side"] == "A" else 180.0)
                st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle",
                      "pa1_field": False}
                return st

            def nr_run(back):
                logs = []
                tt = T.Tactician(DB, log=logs.append)
                tt.__dict__["_vil1"] = {"va": {"back": {"A1.3": 100} if back else {}}}
                ex, out = X.Executor(), None
                for k in (100, 104, 105):
                    out = NR.gate(tt, ex, nr_scene(k), dict(REL))
                return out, logs

            o_on, l_on = nr_run(True)
            o_other, _ = nr_run(False)
            VP.NRP1_VIL_ON = False
            o_off, _ = nr_run(True)
            VP.NRP1_VIL_ON = ON['NRP1_VIL_ON']
            check("D1 village, the VIL4d hand-over (A1.3 walking back, relievers() passed): the phalanx leaves with its order, "
                  "logged 'NRP1:'", o_on["A1.3"] == BACK and any(x.startswith("NRP1: A1.3") for x in l_on), (o_on["A1.3"], l_on[-2:]))
            check("D2 scope: the same phalanx without a VIL4d hand-over, and with NRP1_VIL_ON off, is held by NR1d as before",
                  o_other["A1.3"] != BACK and o_off["A1.3"] != BACK, (o_other["A1.3"], o_off["A1.3"]))
        except Exception as ex:  # noqa: BLE001  (a crash is one FAIL, the next section runs)
            check("D section ran without an error", False, repr(ex))

    # ---------------------------------------------------------------- E. plan texts
    if need('E', (), ('E1', 'E2')):
        try:
            print("--- E. VIL4d plan texts")
            lt = []
            ust = army([(PRIN, 160)] * 5, [(LIB, 160)] * 8)
            tt = tactician(lt, [u["id"] for u in ust if u["side"] == "A"])
            pl = V.local_plan(tt, scene(1, ust))
            check("E1 level easy plan, fewer and better units: says attrition through one gap and relief by turns, no "
                  "'quality through one gap'", V.state(tt)["amode"] == "attrition" and "attrition" in pl["intent"]
                  and "relief by turns" in pl["intent"] and "quality through" not in pl["intent"], pl and pl["intent"])
            check("E2 texts: withdraw plan says the army withdraws (no attack), the attack line names attrition / withdraw; "
                  "the quality line stays 'quality through the <gap>' (test_twai_vil1)",
                  "withdraws" in VA.plan_text("withdraw") and "fight through" not in VA.plan_text("withdraw")
                  and VA.mode_text("attrition", "East gap").startswith("attrition through the East gap")
                  and VA.mode_text("withdraw", "East gap").startswith("withdraw")
                  and VA.mode_text("quality", "East gap") == "quality through the East gap"
                  and VA.plan_text("mass") is None and VA.plan_text("quality") is None)
        except Exception as ex:  # noqa: BLE001  (a crash is one FAIL, the next section runs)
            check("E section ran without an error", False, repr(ex))

    # ---------------------------------------------------------------- H. riders and elephants in attrition
    if need('H', ('VIL4D_KNOT_ON',), ('H1', 'H2', 'H3')):
        try:
            print("--- H. riders and elephants wait at a street knot in attrition (VIL4d fix, owner 09.12.)")
            # H1 to H3 test the queue exclusion, the lurk and the strike on any node; the node choice of the later
            # owner rule (3 ways, out of missile range) is pinned off here and tested in H4 to H6
            ways_on, fire_on = VA.VIL4D_KNOT_WAYS_ON, VA.VIL4D_KNOT_FIRE_ON
            VA.VIL4D_KNOT_WAYS_ON = VA.VIL4D_KNOT_FIRE_ON = False
            CAV = "Rom_Equites"
            lh = []
            ush = [unit("A1.%d" % (k + 1), -160 + 25 * k, -470, ty, mn) for k, (ty, mn) in enumerate(
                [(GEN, 100), (PRIN, 160), (PRIN, 160), (PRIN, 160), (PRIN, 160), (CAV, 80), (ELE, 24)])]
            for u in ush:
                u["kind"] = "cav" if u["type"] in (GEN, CAV) else "inf"
            ush += [unit("E1.%d" % (k + 1), -170 + 12 * (k + 1), -200 + ((k + 1) % 3) * 15, LIB) for k in range(8)]
            th = tactician(lh, [u["id"] for u in ush if u["side"] == "A"])
            sh = V.state(th)
            th.step(scene(10, ush))
            sh["go"] = True
            th.step(scene(12, ush))
            gh = {g["units"][0]: g for g in th.last_groups}
            order = (sh.get("va") or {}).get("order") or []
            kn = (sh.get("va") or {}).get("knot") or {}
            check("H1 attrition (melee units 7 vs 8, riders and the elephant counted): the queue holds foot only, the rider "
                  "and the elephant get no queue or relief group but their knot ('riders A1.6 lurk', 'elephants A1.7 wait')",
                  sh["amode"] == "attrition" and sh.get("va_units") == (7, 8) and order and "A1.6" not in order
                  and "A1.7" not in order and gh["A1.6"]["name"] == "VIL1 riders A1.6 lurk"
                  and gh["A1.7"]["name"] == "VIL1 elephants A1.7 wait" and set(kn) == {"A1.6", "A1.7"},
                  (sh["amode"], sh.get("va_units"), order, gh.get("A1.6", {}).get("name"), gh.get("A1.7", {}).get("name")))
            gh_gap = [x for x in VM.gaps if x["name"] == sh["va"]["gap"]][0]
            hisk = [u for u in ush if u["side"] == "E"]
            way = VP._line(th, sh, VM, gh_gap)[0]
            seg = __import__("twai_streets")._seg_d
            V.VIL4D_KNOT_ON = False
            koff = VA.knot(th, scene(12, ush), sh, VM, [], "attrition", ush[5])
            V.VIL4D_KNOT_ON = ON['VIL4D_KNOT_ON']
            okk = all((VM.is_inside(*p) or math.hypot(p[0] - VM.plaza[0], p[1] - VM.plaza[1]) <= VM.ring_r + VA.VIL4D_KNOT_EDGE_M)
                      and math.hypot(p[0] - gh_gap["pt"][0], p[1] - gh_gap["pt"][1]) <= VA.VIL4D_KNOT_MAX_M
                      and all(math.hypot(p[0] - e["x"], p[1] - e["z"]) >= VA.VIL4D_KNOT_FREE_M for e in hisk)
                      and all(seg(p, a_, b_) >= VA.VIL4D_Q_FIRST_M for a_, b_ in zip(way, way[1:])) for p in kn.values())
            check("H2 each holds its own place by a street knot of the village near the attrition gap: out of the fight "
                  "(80 m from every known enemy), off the foot's street in, 10 m apart, logged 'VIL4d: ... waits'; switch off: "
                  "the old lurk point", okk and pairwise(kn.values()) and not far(gh["A1.6"]["to"], kn["A1.6"], 6.0)
                  and any(x.startswith("VIL4d: A1.6 (shock_cav) waits") for x in lh) and koff is None, (kn, gh["A1.6"]["to"], koff))
            byh = {u["id"]: u for u in ush}
            byh["A1.6"].update(x=kn["A1.6"][0], z=kn["A1.6"][1])
            byh["E1.8"].update(x=150.0, z=-260.0, men=40)
            byh["A1.5"].update(x=150.0, z=-270.0)
            # pinned 15.12. (VIL sides step 3): the rider strike on a spear unit now waits for the pin time (CA_PIN_S, live clock,
            # twai_vilrider); this one-tick scene tests the knot, not the pin gate (test_twai_vilrider_sides.py covers that)
            import twai_vilrider as _VRS
            _VRS.VIL4D_RIDER_SIDES_ON = False
            try:
                th.step(scene(14, ush))
            finally:
                _VRS.VIL4D_RIDER_SIDES_ON = True
            gh2 = {g["units"][0]: g for g in th.last_groups}
            byh["E1.8"].update(x=-74.0, z=-170.0, men=160)   # back to the attrition scene of H1
            byh["A1.5"].update(x=-60.0, z=-470.0)
            ok14 = sh["va"].get("kgroup", {}).get("A1.7", -1) >= sh["va"].get("kyield", {}).get("A1.7", -1) >= 12
            # the elephant is yielded at tick 30, VIL1 gives it no order (he came out): back to EL2 at the next step
            ele = dict(ush[6])
            sc30 = scene(30, ush)
            y30 = VA.knot_wait(th, sc30, ele)
            y31 = VA.knot_wait(th, scene(31, ush), ele)
            y40 = VA.knot_wait(th, scene(40, ush), ele)
            check("H3 a strike is still possible from the knot: an enemy our foot binds outside the ring, the rider strikes "
                  "it (VIL1 rider strike with VIL3's force check); an elephant EL2 yielded but VIL1 did not order goes back "
                  "to EL2 for VIL4D_KNOT_RETRY_S", gh2.get("A1.6", {}).get("name") == "VIL1 riders A1.6 on E1.8"
                  and ok14 and (y30, y31, y40) == (True, False, False)
                  and any(x.startswith("VIL4d: A1.7 got no knot order from VIL1") for x in lh), (gh2.get("A1.6"), ok14, y30, y31, y40))
            # H4 to H6: owner 09.12. "not preferably the orange crossings: every street crossing and every yard alike,
            # when it has at least 3 ways to ride out; not where enemies are near or where he is shot at"
            VA.VIL4D_KNOT_WAYS_ON, VA.VIL4D_KNOT_FIRE_ON = ways_on, fire_on
            wy = VA._ways(VM)
            three = {i for i in VM.nodes if wy.get(i, 0) >= VA.VIL4D_KNOT_MIN_WAYS}
            kinds = {VM.nodes[i]["kind"] for i in three}
            check("H4 lurk nodes: every node with at least 3 streets or links, crossings and yards alike (roman_minor_city_c: "
                  "6 nodes, kinds area and crossing)", len(three) == 6 and {"area", "crossing"} <= kinds, (sorted(three), kinds))
            near3 = lambda p: any(math.hypot(p[0] - VM.nodes[i]["c"][0], p[1] - VM.nodes[i]["c"][1])   # noqa: E731
                                  <= V.VIL1_STAGE_STEP_M + 0.5 for i in three)
            sh["va"]["knot"] = {}
            p5 = VA.knot(th, scene(12, ush), sh, VM, [], "attrition", ush[5])
            cx = VM.nodes[6]["c"]   # the crossing beside the plaza (the Brundisium case): enemies within 80 m
            check("H5 with the rule on the rider's knot is a 3-way node (or none: the old lurk point), never the crossing "
                  "beside the plaza where his units stand", p5 is None or (near3(p5) and math.hypot(p5[0] - cx[0], p5[1] - cx[1])
                                                                        > V.VIL1_STAGE_STEP_M + 0.5), p5)
            sl = unit("E1.9", 0.0, 0.0, "3c_Ara_Arabian_Slingers", 120)
            lib = unit("E1.10", 0.0, 0.0, LIB, 120)
            shot = VA._shooters(th, [sl, lib])
            ok6 = [e["id"] for e, _ in shot] == ["E1.9"] and abs(shot[0][1] - (165 + VA.VIL4D_KNOT_FIRE_PAD_M)) < 1e-6
            if p5 is not None:
                ush.append(dict(sl, x=p5[0] + 100.0, z=p5[1]))   # a slinger 100 m away: out of the fight, in range
                sh["va"]["knot"] = {}
                p6 = VA.knot(th, scene(13, ush), sh, VM, [], "attrition", ush[5])
                ush.pop()
                ok6 = ok6 and p6 != p5 and (p6 is None or all(math.hypot(p6[0] - p5[0] - 100.0, p6[1] - p5[1]) > r
                                                              for _, r in shot))
            check("H6 his missile units (not his foot) bar a knot within their range plus the pad: a slinger 100 m from "
                  "the knot moves the rider to another 3-way node out of range or to the old lurk point", ok6, (shot, p5))
        except Exception as ex:  # noqa: BLE001  (a crash is one FAIL, the next section runs)
            check("H section ran without an error", False, repr(ex))
        finally:
            VA.VIL4D_KNOT_WAYS_ON, VA.VIL4D_KNOT_FIRE_ON = ways_on, fire_on

    # ---------------------------------------------------------------- F. FORT1 unchanged
    if need('F', (), ('F1',)):
        try:
            print("--- F. FORT1 unchanged")
            sf = {"src": "FORT1", "go": True, "through": {}, "model": VM, "mine": {"A1.2"}, "said": set(),
                  "load": {"model": VM, "sure": "deployment"}}
            tf = tactician([], [])
            tf.__dict__["_vil1"] = dict(sf)
            ins = [unit("A1.%d" % k, VM.plaza[0] + 4 * k, VM.plaza[1] + 3 * k, PRIN) for k in (1, 2)]   # own fixtures
            stb = scene(40, [unit("A1.2", 0, 0, PRIN), unit("A1.3", 20, 0, PRIN), unit("A1.6", 60, -90, PRIN),
                             unit("E1.1", 0, 210, LIB, 300)])
            own = [u for u in stb["units"] if u["side"] == "A"]
            ens = [u for u in stb["units"] if u["side"] == "E"]
            own = [own[2]] + own[:2]   # own[1], own[2]: the gap pair, as in B
            team0, st_c, fwd = [own[1], own[2]], scene(30, ins), (0.0, 1.0)
            check("F1 a FORT1 state: no own points, no whole-attack team, no early approach, no clamp spot shift",
                  VP.spots(tf, scene(1, ins), sf, VM, [GA], {GA["name"]: ins}, set()) == {}
                  and VP.team(tf, stb, own[1], own, team0, ens) is team0 and VP.early(tf, scene(1, []), sf, VM, []) is False
                  and VP.clamp_spot(tf, st_c, None, own[1], (5.0, 5.0), fwd, {"A1.3": (5.0, 5.0)}) == (5.0, 5.0))
        except Exception as ex:  # noqa: BLE001  (a crash is one FAIL, the next section runs)
            check("F section ran without an error", False, repr(ex))

    # ---------------------------------------------------------------- G. full-step guard (Commander loop)
    print("--- G. full-step guard (Commander, Consentia replay, mass)")
    sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
    import twai_proxyfight as PF  # noqa: E402
    import twai_general2 as G2  # noqa: E402
    import twai_genfind as GF  # noqa: E402
    B = json.load(open(os.path.join(_twaipath.TESTS, "testdata", "vil2d_deployments.json"),
                       encoding="utf-8"))["20261206_185149_consentia"]
    REAL = [V.load(PF.KARTEN, tl, sz) for tl, sz in V.minor_maps(PF.KARTEN)]
    PB = ("pb.battle_type=settlement_unfortified\npb.siege_battle=true\nplayer_faction=px_player\n"
          "attacker.faction=ax_ai\ndefender.faction=px_player\n")

    if need('G', ('VIL4A_COL_ON',), ('G1', 'G2')):
        try:
            def guard(on, ticks=300):
                V.VIL4A_COL_ON = on
                units = []
                for r in B["units"]:
                    u = PF.un(r[0], r[1], r[4], r[5], men=r[3], kind=r[2])
                    u["general"] = r[0] == "A1.1"
                    units.append(u)
                d = [(u["x"], u["z"]) for u in units if u["side"] == "E"]
                a = [(u["x"], u["z"]) for u in units if u["side"] == "A"]
                lgg = []
                gd = tempfile.mkdtemp(prefix="twai_v4afix3_")
                with open(os.path.join(gd, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
                    f.write(PB)
                GF.new_battle(PF.DB, lgg.append, None)
                c = G2.Commander(G2.NoBackend(), PF.DB, gd, lgg.append, G2.NullDiag())
                c.level = "easy"
                t2 = c.tac
                ld = V.choose(REAL, d, a, None, None, V.defender_block(t2, d))
                V.state(t2)["load"] = ld
                sim = PF.CitySim(units, {u["id"]: ("hold", None) for u in units if u["side"] == "E"}, home=(-340, -60),
                                 ehome=ld["model"].plaza if ld.get("model") else (168, -193))
                bad, ticks_seen, cl = [], 0, {}
                real_cs = VP.clamp_spot

                def rec(tac, st, m, u, p, fwd, tgt=None):
                    q = real_cs(tac, st, m, u, p, fwd, tgt)
                    if q is not p:
                        cl.setdefault(st.get("tick"), []).append(q)
                    return q
                VP.clamp_spot = rec
                try:
                    for k in range(1, ticks + 1):
                        st = PF.mkst(list(sim.u.values()), k)
                        for line in c.tick(st) or []:
                            if line.startswith("o="):
                                f = [x.strip() for x in line[2:].split(",")]
                                if f[0] in sim.u and len(f) >= 4 and f[1] in ("move", "defend"):
                                    sim.order[f[0]] = ("move", (float(f[2]), float(f[3])), None)
                                elif f[0] in sim.u and len(f) >= 3 and f[1] == "attack" and f[2] in sim.u:
                                    sim.order[f[0]] = ("attack", f[2], None, None)
                        if V.state(t2).get("go"):
                            pts = [tuple(g["to"]) for g in t2.last_groups or [] if g["name"].startswith("VIL1 ")
                                   and g.get("task") == "move" and (g["name"].endswith(" through")
                                                                    or g["name"].endswith(" to the centre"))]
                            if len(pts) >= 2:
                                ticks_seen += 1
                                if not pairwise(pts):
                                    bad.append((k, pts))
                        sim.step(k)
                finally:
                    VP.clamp_spot = real_cs
                    c.close()
                    shutil.rmtree(gd, ignore_errors=True)
                lost = sum(sim.start[x] - u["men"] for x, u in sim.u.items() if u["side"] == "A")
                return bad, ticks_seen, lgg, cl, lost

            b1, n1, lg1, cl1, lost1 = guard(True)
            b0, n0, lg0, cl0, lost0 = guard(False)
            errs = [x for x in lg1 + lg0 if (x.startswith("VIL") or x.startswith("ALN1")) and "error" in x.lower()]
            check("G1 full step, switch on: after the go every tick's VIL1 through / centre targets lie at least 10 m apart "
                  "(%d ticks with two or more); control run switch off: the shared point comes back (%d of %d ticks)"
                  % (n1, len(b0), n0), n1 >= 10 and not b1 and b0, (b1[:2], n1, len(b0)))
            check("G2 full step: ALN1c clamp spots of one tick never within 10 m of each other (switch on); no VIL / ALN1 "
                  "error line", all(pairwise(v) for v in cl1.values()) and not errs, (errs[:2], [v for v in cl1.values()
                                                                                               if not pairwise(v)][:2]))
        except Exception as ex:  # noqa: BLE001  (a crash is one FAIL, the next section runs)
            check("G section ran without an error", False, repr(ex))
    check("G3 switches default on (VIL4A_COL_ON, VIL4G_TEAM_ON, VIL1_EARLY_ON, VIL4D_KNOT_ON in twai_village, NRP1_VIL_ON in "
          "twai_vilpush)", importlib.reload(V).VIL4A_COL_ON is True and V.VIL4G_TEAM_ON is True
          and V.VIL1_EARLY_ON is True and V.VIL4D_KNOT_ON is True and importlib.reload(VP).NRP1_VIL_ON is True)
finally:
    for k in ("VIL4A_COL_ON", "VIL4G_TEAM_ON", "VIL1_EARLY_ON", "VIL4D_KNOT_ON"):
        setattr(V, k, ON[k])
    VP.NRP1_VIL_ON = ON['NRP1_VIL_ON']

if fails:
    print("RESULT vil4a_fix3: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4a_fix3: OK (0 errors)")
