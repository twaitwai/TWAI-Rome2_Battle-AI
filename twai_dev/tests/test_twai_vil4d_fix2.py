"""test_twai_vil4d_fix2.py - VIL4d fix (owner 09.12.): the village attack mode by melee units and stats quality.
Game test 20261209_103058 (Beneventum, 1341 vs 1596 men with the townsfolk): one gap by men alone although STR1 gave a
2.7 stats edge. Owner rule: as many or more melee units: mass; fewer and better or equal quality: attrition through one
gap (one unit fights, the others queue behind it, relief by turns past NR1's relievers()); fewer and worse: withdraw
(the hopeless path). Missiles are not counted, his hidden garrison is. Owner addition: the attrition moves go through
twai_vil5.way(). Real map roman_minor_city_c, types from twai_units.json; section 7 is the full-step guard (Commander
loop over the Consentia replay with two riders less, control run with the switch off).
Start: python twai_dev\\tests\\test_twai_vil4d_fix2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_scene  # noqa: F401,E402  (a fresh temp game folder before any runtime import: the Commander guard)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import twai_vilattr as _VIL4D_PIN   # noqa: E402  VIL4d (13.12.2026) pinned off: this file checks the 09.12. attack mode;
_VIL4D_PIN.VIL4D_PR_ON, _VIL4D_PIN.VIL4D_WD_ON = False, True   # VIL4d itself: test_twai_w1_1312.py
import importlib
import json
import os
import shutil
import sys
import tempfile

import twai_alone as AL
import twai_noretreat as NR
import twai_paths as P
import twai_tactics as T
import twai_vil5 as V5
import twai_vilattr as VA
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(KARTEN, *MAP)
PIKE, HOP, PRIN, LIB, RORA, ARCH, LEVES, GEN = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Rom_Principes_Early_Allied",
                                                "Car_Libyan_Spears", "Rom_Rorarii", "3c_Aux_Archers", "Rom_Leves",
                                                "Rom_General")


def unit(uid, x, z, typ, men, vis=True):
    kind = "ranged" if DB.role_of({"type": typ}) in ("missile_inf", "javelin_inf") else (
        "cav" if typ == GEN else "inf")
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": vis, "ammo": 100 if kind == "ranged" else None,
            "general": typ == GEN, "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def army(own, his, hidden=()):
    """own / his: lists of (type, men); own outside the village (south), his at the square. Returns unit dicts."""
    us = [unit("A1.%d" % (k + 1), -160 + 25 * k, -470, ty, mn) for k, (ty, mn) in enumerate(own)]
    us += [unit("E1.%d" % (k + 1), -170 + 12 * (k + 1), -200 + ((k + 1) % 3) * 15, ty, mn,
                "E1.%d" % (k + 1) not in hidden) for k, (ty, mn) in enumerate(his)]
    return us


def scene(tick, us, caps=("withdraw",)):
    us = [dict(u) for u in us]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": list(caps) if caps is not None else None}


def tactician(logs, own_ids):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (-120.0, -470.0), (-124.0, -178.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {u: "line1" for u in own_ids}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    return t


def stages(t):
    out = {}
    for g in t.last_groups:
        mt = AL.GAP_RE.match(g["name"])
        if mt and mt.group(1) == "VIL1" and mt.group(4) == "stage":
            out.setdefault(mt.group(2), []).append(mt.group(3))
    return out


def gaps_of(t):
    return {AL.GAP_RE.match(g["name"]).group(2) for g in t.last_groups if AL.GAP_RE.match(g["name"] or "")}


def run(own, his, hidden=(), tick=10):
    lg = []
    us = army(own, his, hidden)
    t = tactician(lg, [u["id"] for u in us if u["side"] == "A"])
    t.step(scene(tick, us))
    return t, lg, us, V.state(t)


way_calls = []
_real_way = V5.way


def rec_way(stay_for=()):
    def f(tac, st, u, dst, **kw):
        way_calls.append((kw.get("who"), u["id"], kw.get("fight", True), kw.get("target")))
        if kw.get("who") in stay_for:
            return {"how": "stay", "pts": [], "L": 0.0, "t": 0.0, "blk": ["E1.9"], "why": "test blocker"}
        return None
    return f


try:
    V.VIL4D_ON, V.VIL4D_UNITS_ON = True, True
    # ---------------------------------------------------------------- 1. the owner's matrix
    tA, lA, _, sA = run([(PRIN, 160)] * 8, [(LIB, 160)] * 6)
    check("A more melee units (8 vs 6), better quality: mass on 2 to 3 gaps",
          sA["amode"] == "mass" and len(stages(tA)) >= 2 and sA["va_units"] == (8, 6), (sA["amode"], sA.get("va_units")))
    tB, _, _, sB = run([(LIB, 160)] * 8, [(PRIN, 160)] * 6)
    check("B more melee units (8 vs 6), worse quality (%.2f vs %.2f): mass" % sB["va_q"],
          sB["amode"] == "mass" and sB["va_q"][0] < sB["va_q"][1], (sB["amode"], sB.get("va_q")))
    tC, lC, usC, sC = run([(PRIN, 160)] * 5, [(LIB, 160)] * 8)
    check("C fewer melee units (5 vs 8), better quality: attrition through one gap, logged 'VIL4d: mode attrition: "
          "melee units 5 vs 8, quality'", sC["amode"] == "attrition" and len(stages(tC)) == 1 and any(
              x.startswith("VIL4d: mode attrition: melee units 5 vs 8, quality") for x in lC),
          (sC["amode"], stages(tC), [x for x in lC if "VIL4d" in x][:2]))
    tD, lD, usD, sD = run([(LIB, 160)] * 5, [(PRIN, 160)] * 8)
    check("D fewer melee units, worse quality: withdraw (logged with the reason)", sD["amode"] == "withdraw" and any(
        x.startswith("VIL4d: mode withdraw: melee units 5 vs 8") and "worse quality" in x for x in lD),
          (sD["amode"], [x for x in lD if "VIL4d" in x][:2]))
    _, _, _, sE = run([(LIB, 160)] * 6, [(PRIN, 160)] * 6)
    check("tie: equal melee units (6 vs 6), worse quality: mass", sE["amode"] == "mass", sE["amode"])
    _, _, _, sF = run([(LIB, 160)] * 5, [(LIB, 160)] * 8)
    check("tie: fewer melee units, equal quality: attrition", sF["amode"] == "attrition"
          and abs(sF["va_q"][0] - sF["va_q"][1]) < 1e-9, (sF["amode"], sF.get("va_q")))
    _, _, _, sG = run([(PRIN, 160)] * 5 + [(ARCH, 120)] * 6, [(LIB, 160)] * 8 + [(LEVES, 175)] * 4)
    check("missiles not counted: 5 melee + 6 archers vs 8 melee + 4 skirmishers = 5 vs 8 melee units: attrition",
          sG["va_units"] == (5, 8) and sG["amode"] == "attrition", (sG.get("va_units"), sG["amode"]))
    _, _, _, sH = run([(PRIN, 160)] * 7, [(LIB, 160)] * 8, hidden=["E1.%d" % i for i in range(2, 9)])
    check("hidden garrison counted: 7 of his 8 units hidden, count 7 vs 8: attrition (not mass on 7 vs 1)",
          sH["va_units"] == (7, 8) and sH["amode"] == "attrition", (sH.get("va_units"), sH["amode"]))
    bene_own = [(GEN, 80), (PIKE, 190), (PIKE, 190), (HOP, 170), (HOP, 170), (PRIN, 160), (PRIN, 141), (ARCH, 120),
                (ARCH, 120)]
    bene_his = [(LIB, 200)] * 4 + [(RORA, 160)] * 5 + [(LEVES, 98), (LEVES, 98)]
    tI, lI, _, sI = run(bene_own, bene_his)
    check("Beneventum-like (%d vs %d men, 7 vs 9 melee units, quality %.2f vs %.2f): attrition through ONE gap" % (
        sI["men"][0], sI["men"][1], sI["va_q"][0], sI["va_q"][1]),
          sI["amode"] == "attrition" and len(stages(tI)) == 1 and sI["va_units"] == (7, 9), (sI["amode"], stages(tI)))

    # ---------------------------------------------------------------- 2. attrition after the go: the queue
    way_calls[:] = []
    VA._m("twai_vil5").way = rec_way()
    sC["go"] = True
    tC.step(scene(12, usC))
    gn = sC["aplan"]["gaps"][0]
    qs = [g for g in tC.last_groups if g["name"].startswith("VIL1 %s " % gn) and g["name"].endswith(" stage")]
    front = sC["va"]["order"][0]
    pts = [tuple(g["to"]) for g in qs]
    close = [(a, b) for i, a in enumerate(pts) for b in pts[i + 1:] if V._d(a, b) < 10.0]
    check("queue after the go: the front unit goes through, the other %d foot wait in a column, no two within 10 m"
          % (len(sC["va"]["order"]) - 1), len(qs) == len(sC["va"]["order"]) - 1 >= 3 and front not in {g["units"][0] for g in qs} and not close, ([g["name"] for g in qs], close))
    check("way(): every queue walk asked twai_vil5.way (owner addition), fight on", {c[1] for c in way_calls if c[0] ==
          "VIL4d queue"} == {g["units"][0] for g in qs} and all(c[2] for c in way_calls if c[0] == "VIL4d queue"),
          way_calls[:6])
    VA._m("twai_vil5").way = _real_way
    tC.step(scene(13, usC))
    qs2 = [g for g in tC.last_groups if g["name"].endswith(" stage") and g["units"][0] in sC["va"]["order"][1:]]
    check("way() on the real map: a queue slot outside the ring is off the street net: the plain point, no waypoints",
          qs2 and all(not g.get("waypoints") and not VM.is_inside(*g["to"]) for g in qs2), [g.get("waypoints") for g in qs2])

    # ---------------------------------------------------------------- 3. relief by turns past NR1
    class Ex:
        def __init__(self):
            self.last, self.status, self.mem = {}, {}, {}

    def relief_scene(typ):
        lg = []
        own = [(typ, 160)] * 5
        us = army(own, [(LIB, 160)] * 8)
        t = tactician(lg, [u["id"] for u in us if u["side"] == "A"])
        s = V.state(t)
        t.step(scene(10, us))
        s["go"] = True
        g = {x["name"]: x for x in VM.gaps}[s["aplan"]["gaps"][0]]
        f = s["aplan"]["want"][g["name"]][0]
        by = {u["id"]: u for u in us}
        fp = V._add(g["pt"], g["out"], -5.0)
        by[f].update(x=fp[0], z=fp[1])
        by["E1.1"].update(x=fp[0] - g["out"][0] * 6.0, z=fp[1] - g["out"][1] * 6.0)
        lv = {f: 4.0}
        t.fatigue.level = lambda uid, d=None: lv.get(uid, d if d is not None else 0.0)
        return t, lg, us, s, g, f, by

    way_calls[:] = []
    VA._m("twai_vil5").way = rec_way()
    t3, l3, us3, s3, g3, f3, by3 = relief_scene(PRIN)
    t3.step(scene(12, us3))
    job = (s3.get("va") or {}).get("job")
    check("a tired front unit (fatigue 4) gets a fresh queued reliever on its enemy (its move in asked way() with that "
          "target), logged 'VIL4d: relief A1.x -> A1.y at gap ... (tired 4.0'", job and job["from"] == f3 and any(
              c[0] == "VIL4d relief" and c[1] == job["rel"][0] and c[3] == "E1.1" for c in way_calls) and any(
              x.startswith("VIL4d: relief %s -> %s at gap %s (tired 4.0" % (f3, job["rel"][0], g3["name"])) for x in l3),
          (job, [x for x in l3 if "relief" in x]))
    r3 = job["rel"][0] if job else None
    if r3:
        e1 = by3["E1.1"]
        by3[r3].update(x=e1["x"] + 4.0, z=e1["z"])
    own3 = [u for u in us3 if u["side"] == "A"]
    foes3 = [u for u in us3 if u["side"] == "E"]
    NR.track(NR._mem(t3), own3, foes3, 13)
    NR.track(NR._mem(t3), own3, foes3, 17)
    t3.step(scene(17, us3))
    order = s3["va"]["order"]
    back = [g for g in t3.last_groups if g["units"] == [f3]]
    check("hand-over once NR1's relievers() counts the reliever (3 s in contact): logged, the relieved unit goes to the "
          "END of the queue and walks back through way() with fight off", order[-1] == f3 and order[0] == r3 and any(
              "VIL4d: relief %s -> %s at gap %s: handed over" % (f3, r3, g3["name"]) in x for x in l3) and back
          and back[0]["task"] == "move" and any(c[0] == "VIL4d back to the queue" and c[1] == f3 and c[2] is False
                                                for c in way_calls),
          (order, [x for x in l3 if "relief" in x][-2:], back, way_calls[-3:]))
    st3 = scene(17, us3)
    o = {f3: ("move", float(back[0]["to"][0]), float(back[0]["to"][1]))} if back else {}
    out = NR.gate(t3, Ex(), st3, dict(o))
    check("NR1's gate lets the relieved unit (no phalanx) leave the melee (its move order passes unchanged)",
          o and out.get(f3) == o[f3], (o, out.get(f3)))

    # the way back is blocked: no hand-over
    VA._m("twai_vil5").way = rec_way(stay_for=("VIL4d back to the queue",))
    t4, l4, us4, s4, g4, f4, by4 = relief_scene(PRIN)
    t4.step(scene(12, us4))
    r4 = s4["va"]["job"]["rel"][0]
    by4[r4].update(x=by4["E1.1"]["x"] + 4.0, z=by4["E1.1"]["z"])
    NR.track(NR._mem(t4), [u for u in us4 if u["side"] == "A"], [u for u in us4 if u["side"] == "E"], 13)
    t4.step(scene(17, us4))
    check("way() says stay for the walk back: no hand-over, logged 'waits'", s4["va"]["order"][0] == f4
          and s4["va"]["job"] and any("waits: no way back" in x for x in l4), (s4["va"]["order"], l4[-3:]))
    # every reliever's way is blocked: no relief job
    VA._m("twai_vil5").way = rec_way(stay_for=("VIL4d relief",))
    t5, l5, us5, s5, g5, f5, by5 = relief_scene(PRIN)
    t5.step(scene(12, us5))
    check("way() says stay for every reliever: no relief job, logged once 'no fresh queued unit'",
          not s5["va"].get("job") and sum(1 for x in l5 if "needs relief" in x and "no fresh queued unit" in x) == 1,
          (s5["va"].get("job"), [x for x in l5 if "relief" in x]))
    VA._m("twai_vil5").way = _real_way
    # a phalanx front: NR1d holds it (owner question), logged at the hand-over
    t6, l6, us6, s6, g6, f6, by6 = relief_scene(HOP)
    t6.step(scene(12, us6))
    j6 = s6["va"].get("job")
    if j6:
        by6[j6["rel"][0]].update(x=by6["E1.1"]["x"] + 4.0, z=by6["E1.1"]["z"])
    NR.track(NR._mem(t6), [u for u in us6 if u["side"] == "A"], [u for u in us6 if u["side"] == "E"], 13)
    t6.step(scene(17, us6))
    check("a phalanx front (hoplites): the hand-over says the phalanx leaves too (NRP1 fix 09.12. answered the owner "
          "question)", NR.phalanx(t6, by6[f6])
          and any("handed over" in x and ("NRP1 fix: the phalanx leaves too" if __import__("twai_vilpush").NRP1_VIL_ON
                                          else "NR1d holds a phalanx") in x for x in l6), [x for x in l6 if "relief" in x])

    # ---------------------------------------------------------------- 4. withdraw path
    sD["go"] = True
    tD.step(scene(12, usD))
    wd = [g for g in tD.last_groups if g.get("task") == "withdraw"]
    check("withdraw at the go: the hopeless path (tac.hopeless set, every own unit out of melee gets wd_group's "
          "withdraw, tac.withdrawn filled), logged 'VIL4d: withdraw:'", tD.hopeless and len(wd) == 5
          and len(tD.withdrawn) == 5 and sD["amode"] == "withdraw" and any(x.startswith("VIL4d: withdraw: melee units 5 vs 8") for x in lD),
          (getattr(tD, "hopeless", None), len(wd), [x for x in lD if "withdraw" in x][:2]))
    tW, lW, usW, sW = run([(LIB, 160)] * 5, [(PRIN, 160)] * 8)
    sW["go"] = True
    tW.step(scene(12, usW, caps=None))
    check("no withdraw cap on the bridge: attrition through one gap instead, logged, no unit withdraws",
          sW["amode"] == "attrition" and not getattr(tW, "hopeless", False) and any(
              "withdraw not possible (the bridge has no withdraw)" in x for x in lW), (sW["amode"], lW[-2:]))

    # ---------------------------------------------------------------- 5. re-check every 30 s after the go
    tR, lR, usR, sR = run([(PRIN, 160)] * 5, [(LIB, 160)] * 8, tick=100)
    sR["go"] = True
    tR.step(scene(101, usR))
    usR2 = [u for u in usR if u["id"] not in ("E1.6", "E1.7", "E1.8", "E1.5")]
    tR.step(scene(115, usR2))
    m15 = sR["amode"]
    tR.step(scene(131, usR2))
    check("after the go: 4 of his units die; at +15 s the mode stays, at +31 s the re-check gives mass (logged)",
          m15 == "attrition" and sR["amode"] == "mass" and any("VIL4d: mode mass: melee units 5 vs 4" in x and
                                                               "was attrition, after the go" in x for x in lR),
          (m15, sR["amode"], [x for x in lR if "mode" in x][-1:]))

    # ---------------------------------------------------------------- 6. FORT1 and the switch off: the old rule
    sf = {"src": "FORT1", "amode": None, "go": False, "said": set()}
    check("FORT1 keeps the old rule on the attrition numbers (fewer men: quality)",
          V.attack_mode(tC, scene(10, usC), sf) == "quality")
    V.VIL4D_UNITS_ON = False
    _, _, _, sO = run([(PRIN, 160)] * 5, [(LIB, 160)] * 8)
    _, _, _, sO2 = run([(LIB, 160)] * 8, [(PRIN, 160)] * 6)
    check("switch off: the men rule as before (800 vs 1280 men: quality; 1280 vs 960: mass), no 'VIL4d: mode' line",
          sO["amode"] == "quality" and sO2["amode"] == "mass" and "va_units" not in sO, (sO["amode"], sO2["amode"]))
    V.VIL4D_UNITS_ON = True

    # ---------------------------------------------------------------- 7. full-step guard (Commander loop)
    sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
    import twai_proxyfight as PF  # noqa: E402
    import twai_general2 as G2  # noqa: E402
    import twai_genfind as GF  # noqa: E402
    B = json.load(open(os.path.join(_twaipath.TESTS, "testdata", "vil2d_deployments.json"),
                       encoding="utf-8"))["20261206_185149_consentia"]
    REAL = [V.load(PF.KARTEN, tl, sz) for tl, sz in V.minor_maps(PF.KARTEN)]
    PB = ("pb.battle_type=settlement_unfortified\npb.siege_battle=true\nplayer_faction=px_player\n"
          "attacker.faction=ax_ai\ndefender.faction=px_player\n")

    def guard(on, ticks=90):
        V.VIL4D_UNITS_ON = on
        units = []
        for r in B["units"]:
            if r[0] in ("A1.4", "A1.5"):   # two riders less: 7 vs 8 melee units (fewer, better quality)
                continue
            u = PF.un(r[0], r[1], r[4], r[5], men=r[3], kind=r[2])
            u["general"] = r[0] == "A1.1"
            units.append(u)
        d = [(u["x"], u["z"]) for u in units if u["side"] == "E"]
        a = [(u["x"], u["z"]) for u in units if u["side"] == "A"]
        lg = []
        gd = tempfile.mkdtemp(prefix="twai_v4dfix2_")
        with open(os.path.join(gd, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
            f.write(PB)
        GF.new_battle(PF.DB, lg.append, None)
        c = G2.Commander(G2.NoBackend(), PF.DB, gd, lg.append, G2.NullDiag())
        c.level = "easy"
        t = c.tac
        ld = V.choose(REAL, d, a, None, None, V.defender_block(t, d))
        V.state(t)["load"] = ld
        sim = PF.CitySim(units, {u["id"]: ("hold", None) for u in units if u["side"] == "E"}, home=(-340, -60),
                         ehome=ld["model"].plaza if ld.get("model") else (168, -193))
        gaps, queue = set(), []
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
                gaps |= {AL.GAP_RE.match(g["name"]).group(2) for g in t.last_groups or [] if AL.GAP_RE.match(g["name"])}
                va = V.state(t).get("va") or {}
                if V.state(t).get("go") and len(va.get("order") or []) >= 3:   # after the go: one front, the rest queued
                    stg = {g["units"][0] for g in t.last_groups or [] if g["name"].endswith(" stage")}
                    queue.append(stg == set(va["order"][1:]) and va["order"][0] not in stg)
                sim.step(k)
        finally:
            c.close()
            shutil.rmtree(gd, ignore_errors=True)
        return V.state(t).get("amode"), gaps, lg, queue

    m1, g1, lg1, q1 = guard(True)
    m0, g0, lg0, q0 = guard(False)
    errs = [x for x in lg1 + lg0 if x.startswith("VIL") and "error" in x.lower()]
    check("full-step guard (Commander, Consentia with two riders less): switch on: attrition through one gap, after the "
          "go one front unit and every other foot unit queued (stage groups); control run switch off: the old quality "
          "mode without a queue; no VIL error line",
          m1 == "attrition" and len(g1) == 1 and any("VIL4d: mode attrition" in x for x in lg1) and len(q1) >= 10
          and all(q1) and m0 == "quality" and not q0 and not errs, (m1, g1, len(q1), q1.count(False), m0, errs[:2]))
    check("switch default on", importlib.reload(V).VIL4D_UNITS_ON is True)
finally:
    VA._m("twai_vil5").way = _real_way
    V.VIL4D_UNITS_ON = True

if fails:
    print("RESULT vil4d_fix2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4d_fix2: OK (0 errors)")
