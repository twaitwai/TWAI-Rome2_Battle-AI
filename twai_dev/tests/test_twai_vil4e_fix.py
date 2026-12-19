"""test_twai_vil4e_fix.py - VIL4e fixes of critic round 1 (07.12.), owner decisions through the orchestrator:
H2: the trigger counts VIL1's own gap holders (the spare not), is re-checked every VIL4E_RECHECK_S and switches one-way;
M1: a new or replacement entry holder is never taken out of melee (the entry waits), a unit in contact keeps fighting;
M2: a unit Claude posted at a gap or entry (VIL2j move directive) counts as its holder and keeps its post.
Scene: the critic's sv2 (village defence on the real roman_minor_city_c, 12 enemies walk the street net through the
Southeast, Southwest and East gaps to the square) in the proxy fight (testtools/twai_proxyfight.py).
Start: python twai_dev\\tests\\test_twai_vil4e_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): M1a replays the critic sv2 scene measured on cost
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_chokepick as CP  # noqa: E402
import twai_cityshrink as SH  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilsquare as VS  # noqa: E402
import twai_vilthreat as VT  # noqa: E402
VT.VIL6_ON = False   # VIL6 (17.12.): VIL1 counts all gaps and deals one holder per gap here; the VIL6 deal has test_twai_vil6 and test_twai_vil6b
VS.VIL4E_CITY7_ON = False   # VIL7 pin (owner 17.12. Q1): this test measures the old trigger (holders fewer than gaps or hold check no); the city.7 / SHR1 trigger has test_twai_vil7_square
VS.VIL4E_POST_END_ON = False   # round 2 M1 pinned off: M2b measures the round 1 rule (a far Claude gap post keeps
#                                its gap in square mode); round 2 ends such a post (test_twai_vil4e_fix2 M1)
import twai_vil5 as V5  # noqa: E402
V5.VIL5_BRACE_ON = False   # VIL5 point 2 (07.12.): spear holders halt and receive; in this proxy flow the enemy then
#                            reaches the missiles A1.4 (t233+) and VIL1's missile spot move fires inside 35 m (M1a)

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = VM.plaza
GL = {g["name"]: g for g in VM.gaps}
N0 = SH._sq_node(T.Tactician(PF.DB), VM)
CM = V._contact() * VS.VIL4E_CONTACT_K


def path(gname):
    g = GL[gname]
    pts = CP._poly(VM, CP.ways(VM, g["nodes"][0], N0)[0][1])
    return [tuple(g["pt"])] + [tuple(p) for p in pts] + [tuple(PZ)]


def run(extra=0, ticks=200, kill=None, directive=None, on=True, upto=None):
    """The sv2 scene: (tactician, logs, {tick: groups}, {tick: {uid: (x, z)}}, sim). kill = (tick, ids) sets their men
    to 0; directive = (uid, (x, z), seconds, knot) posts a VIL2j move at tick 1."""
    VS.VIL4E_ON = on
    own = [PF.un("A1.1", "Ibe_Scutarii", PZ[0] - 20, PZ[1], kind="inf"),
           PF.un("A1.2", "Rom_Hastati", PZ[0], PZ[1], kind="inf"),
           PF.un("A1.3", "Rom_Hastati", PZ[0] + 20, PZ[1], kind="inf"),
           PF.un("A1.4", "3c_Aux_Archers", PZ[0], PZ[1] - 20, kind="ranged")]
    own += [PF.un("A1.%d" % (5 + i), "Rom_Hastati", PZ[0] + 30 + 10 * i, PZ[1] + 10, kind="inf") for i in range(extra)]
    for u in own:
        u["general"] = False
    his, plan = [], {}
    ga = ["Southeast gap", "Southwest gap", "East gap"]
    for i in range(1, 13):
        g = GL[ga[i % 3]]
        st0 = (g["pt"][0] + (i % 4) * 8, g["pt"][1] - 120)
        e = PF.un("E1.%d" % i, "Rom_Hastati", st0[0], st0[1], kind="inf")
        e["general"] = False
        his.append(e)
        plan[e["id"]] = ("path", [st0] + path(ga[i % 3]))
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (PZ[0], PZ[1]), (-50.0, -470.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend"}
    t.roles = {u["id"]: ("missile" if u["kind"] == "ranged" else "line1") for u in own}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    sim = PF.CitySim(own + his, plan, home=PZ, ehome=(0, -700))
    gs, pos = {}, {}
    for k in range(1, ticks + 1):
        if kill and k == kill[0]:
            for uid in kill[1]:
                sim.u[uid]["men"] = 0
        st = PF.mkst(list(sim.u.values()), k)
        if directive and k == 1:
            uid, p, secs, knot = directive
            d = {"unit": uid, "action": "move", "x": p[0], "z": p[1], "vil2j": True,
                 "via": [{"x": p[0], "z": p[1], "knot": knot}]}
            t.directives[uid] = (d, k + secs, k)
        t.step(st, {})
        gs[k] = [dict(g) for g in t.last_groups or []]
        pos[k] = {u["id"]: (u["x"], u["z"], u["side"], u["men"] > 0 and not u["routing"]) for u in st["units"]}
        sim.apply(t.last_groups)
        sim.step(k)
        if upto and upto(t, lg, k):
            break
    return t, lg, gs, pos, sim


def moves_in_contact(gs, pos):
    """[(tick, uid, name)] of VIL1 move orders to an own unit with a living enemy within 1.4 x CONTACT."""
    out = []
    for k, groups in gs.items():
        p = pos[k]
        for g in groups:
            if not str(g.get("name")).startswith("VIL1 ") or g.get("task") != "move":
                continue
            for uid in g.get("units") or []:
                a = p.get(uid)
                if a and any(b[2] == "E" and b[3] and math.hypot(a[0] - b[0], a[1] - b[1]) < CM for b in p.values()):
                    out.append((k, uid, g["name"]))
    return out


def names(gs, uid, k0=0, k1=10 ** 9):
    return [(k, g["name"]) for k, groups in gs.items() if k0 <= k <= k1 for g in groups if uid in (g.get("units") or [])]


try:
    # ---------------------------------------------------------------- H2: the trigger
    print("--- H2: trigger without the spare, re-check, one-way")
    t, lg, gs, pos, sim = run(extra=3, ticks=320)
    trig = [x for x in lg if x.startswith("VIL4e: too few holders")]
    check("H2a 6 holders for 6 gaps, VIL1's spare taken: 5 live gap holders, the trigger fires (critic sv2 on 3)",
          len(trig) == 1 and "(5 live gap holders, VIL1's spare not counted, 6 gaps" in trig[0], trig)
    check("H2b one-way: one switch line in 320 s, no VIL1 gap holder group after the switch",
          len(trig) == 1 and not any(g["name"].startswith("VIL1 hold ") and " gap " in g["name"]
                                     for k in gs for g in gs[k]))
    t2, lg2, gs2, pos2, _s = run(extra=4, ticks=90, kill=(60, ("A1.5", "A1.6", "A1.7")))
    first_sq = next((k for k in sorted(gs2) if any(g["name"].startswith("VIL1 hold square ") for g in gs2[k])), None)
    gap_before = any(g["name"].startswith("VIL1 hold ") and " gap " in g["name"] for g in gs2.get(59, []))
    check("H2c 7 holders (6 planned, 1 spare) hold the gaps; 3 holders fall at t60: the re-check switches within "
          "VIL4E_RECHECK_S", gap_before and first_sq is not None and 60 <= first_sq <= 60 + VS.VIL4E_RECHECK_S,
          (gap_before, first_sq, [x for x in lg2 if x.startswith("VIL4e")][:2]))
    check("H2d the switch logs one 'VIL4e:' trigger line", len([x for x in lg2 if x.startswith(
        "VIL4e: too few holders")]) == 1)

    # ---------------------------------------------------------------- M1: never out of melee
    print("--- M1: no holder taken out of melee")
    t3, lg3, gs3, pos3, _s = run(extra=0, ticks=215)
    bad = moves_in_contact(gs3, pos3) + moves_in_contact(gs, pos)
    check("M1a no VIL1 move order to a unit in contact (critic sv2 on 0 0 215 and sv2 on 3)", not bad, bad[:5])
    pp = [x for x in lg3 + lg if x.startswith("ARB0: ") and "ping-pong" in x and "VIL1" in x]
    check("M1b no ARB0 ping-pong line with VIL1 (H2 <-> VIL1 before)", not pp, pp[:3])
    # unit level: every free holder in contact -> the entry waits (logged once); the reserve keeps fighting
    s = V.state(t3)
    v = VS._mem(s, VM)
    ents = VS.entries(t3, None, s, VM)
    us = [PF.un("A1.2", "Rom_Hastati", ents[0]["slot"][0] - 150, ents[0]["slot"][1], kind="inf")]
    foe = [dict(PF.un("E1.1", "Rom_Hastati", us[0]["x"] + 10, us[0]["z"], kind="inf"), side="E")]
    lgu = []
    t3.log = lgu.append
    v["hold"], v["open"] = {}, set()
    h1 = VS._plan(t3, None, s, ents, us, foe)
    h2 = VS._plan(t3, None, s, ents, us, foe)
    check("M1c the only free holder is in contact: no entry for it, the entry stays open, logged once",
          not h1 and not h2 and len([x for x in lgu if "stays open" in x]) == len(ents), (h1, lgu))
    h3 = VS._plan(t3, None, s, ents, us, [])
    check("M1d out of contact it takes the most threatened entry", h3 == {"A1.2": ents[0]["e"]}, h3)
    # VIL1's spare refill in _holder_plan: the spare in contact is not taken
    VS.VIL4E_ON = False
    t4, lg4, gs4, pos4, _s = run(extra=3, ticks=1, on=False)
    s4 = V.state(t4)
    hp = s4["hplan"]
    lost = hp["ranked"][0]
    st4 = PF.mkst([PF.un(uid, "Rom_Hastati", PZ[0] + 5 * i, PZ[1], kind="inf") for i, uid in
                   enumerate(["A1.%d" % i for i in (1, 2, 3, 5, 6, 7)])], 2)
    for u in st4["units"]:
        u["general"] = False
        if u["id"] in hp["plan"][lost]:
            u["men"] = 0
    free4 = [u for u in st4["units"] if u["men"] > 0]
    planned = {x for k, xs in hp["plan"].items() for x in xs}
    spare = [u for u in free4 if u["id"] not in planned]
    foe4 = [dict(PF.un("E1.1", "Rom_Hastati", spare[0]["x"] + 8, spare[0]["z"], kind="inf"), side="E")] if spare else []
    import copy
    s4b = copy.deepcopy({"hplan": hp})
    V._holder_plan(t4, st4, s4b, VM, free4, foe4)
    s4c = copy.deepcopy({"hplan": hp})
    V._holder_plan(t4, st4, s4c, VM, free4, [])
    check("M1e VIL1's spare in contact does not take a lost gap; out of contact it does",
          spare and not s4b["hplan"]["plan"][lost] and s4c["hplan"]["plan"][lost] == [spare[0]["id"]],
          (spare and spare[0]["id"], s4b["hplan"]["plan"][lost], s4c["hplan"]["plan"][lost]))
    VS.VIL4E_ON = True

    # ---------------------------------------------------------------- M2: Claude's posts
    print("--- M2: a holder posted by Claude")
    se = GL["Southeast gap"]["pt"]
    t5, lg5, gs5, pos5, _s = run(extra=3, ticks=40, directive=("A1.5", tuple(se), 30, "Southeast gap"))
    trig5 = [x for x in lg5 if x.startswith("VIL4e: too few holders")]
    check("M2a Claude's gap post counts as a gap holder in the trigger (4 planned + 1 post = 5 live gap holders)",
          trig5 and "(5 live gap holders" in trig5[0], trig5)
    a15 = names(gs5, "A1.5", 1, 30)
    check("M2b in square mode the Claude gap holder keeps its post while the directive holds (no VIL1 group)",
          a15 and not any(n.startswith("VIL1 ") for _k, n in a15), a15[:4])
    a15b = names(gs5, "A1.5", 33, 40)
    check("M2c after the directive ends VIL4e takes it (a VIL1 group)", any(n.startswith("VIL1 ") for _k, n in a15b),
          a15b[:3])
    s5 = V.state(t5)
    e0 = VS.entries(t5, None, s5, VM)[0]
    t5.directives["A1.6"] = ({"unit": "A1.6", "action": "move", "x": e0["slot"][0], "z": e0["slot"][1], "vil2j": True},
                             10 ** 6, 40)
    st5 = PF.mkst([PF.un("A1.%d" % i, "Rom_Hastati", PZ[0] + 5 * i, PZ[1], kind="inf") for i in (1, 2, 3, 5, 6, 7)], 41)
    p5 = VS.posts(t5, st5, VM, VS.entries(t5, None, s5, VM))
    check("M2d a Claude move to a square entry slot holds that entry", p5.get("A1.6") == ("entry", e0["e"]), p5)
    lgm = []
    t5.log = lgm.append
    free5 = [u for u in st5["units"] if u["id"] != "A1.6"]
    out5 = VS.groups(t5, st5, s5, VM, [], set(), 41, free5)
    on_e0 = [g["name"] for g in out5 or [] if g["name"].startswith("VIL1 hold square %s " % e0["name"])]
    check("M2e no other unit is sent to the entry Claude holds; the plan line names it '(Claude)'",
          out5 is not None and not on_e0 and any("A1.6 (Claude)" in x for x in lgm), (on_e0, lgm[-2:]))

    # ---------------------------------------------------------------- guard
    print("--- guard")
    errs = []
    for on in (True, False):
        _t, lgx, _g, _p, _s = run(extra=1, ticks=60, on=on)
        errs += [x for x in lgx if "error" in x.lower()]
    check("G1 full Tactician.step 60 ticks, VIL4e on and off: no error line", not errs, errs[:3])
    check("G2 re-check every 5 s (VIL4E_RECHECK_S), switch default on",
          VS.VIL4E_RECHECK_S == 5 and __import__("importlib").reload(VS).VIL4E_ON is True)
finally:
    VS.VIL4E_ON = True

if fails:
    print("RESULT vil4e_fix: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4e_fix: OK (0 errors)")
