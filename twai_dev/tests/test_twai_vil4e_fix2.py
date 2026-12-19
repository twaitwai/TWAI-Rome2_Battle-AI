"""test_twai_vil4e_fix2.py - VIL4e fixes of critic round 2 (07.12.), owner decisions through the orchestrator:
H1: the square's reserve, riders, general and missiles go out as free single points (reserve and riders on a sticky
    20 m ring), so the executor's resolve_overlaps no longer shifts them 70-175 m out (VIL4E_FREE_ON);
H2: (a) ALN1 leaves the VIL1 / FORT1 hold posts alone (twai_alone.ALN1_VIL_HOLD_ON); (b) the re-check counts a
    planned gap holder only while it is at its gap (40 m, or fighting there) or on its way (walk time + 20 s);
H3: the re-check also switches on a breach (his foot inside past the gaps, more power than the free reserve), and
    VIL1's spare does not refill a gap his foot already passed (VIL4E_PRESENT_ON for H2(b) and H3);
M1: at the switch a Claude gap post more than 100 m from every other holder's place ends and Claude is asked again
    ("Plan task broken") (VIL4E_POST_END_ON);
L0: a square missile unit keeps last tick's target within 1.0 x range (VIL4E_KEEP_ON).
Scene: the critic's sv2 village defence (real roman_minor_city_c, enemies walk the street net to the square) in the
proxy fight, with the full Commander.tick (level easy, gate chain ALN1, NR1, ... ARB0b, executor) where the finding
needs it. Start: python twai_dev\\tests\\test_twai_vil4e_fix2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_vilseal").VIL8_ON = False   # VIL8 pin 19.12.: measures VIL4e's triggers (presence, breach, passed gap) against the gap points; VIL8 may move a post inside since 19.12., then they count from the inner spot (test_twai_vil8)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): H2d/H3b breach timing scenes measured on cost
import twai_scene  # noqa: F401,E402  (a fresh temp game folder before any runtime import)
__import__("twai_vilsquare").VIL4E_ORDER_ON = False   # VIL4e fix 08.12. pin: the L0/H1 scenes were measured on the old entry assignment (L0a is a keep-off control check); test_twai_vil4e_order measures the arrival order
import math
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_alone as AL  # noqa: E402
import twai_chokepick as CP  # noqa: E402
import twai_cityshrink as SH  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilsquare as VS  # noqa: E402
import twai_vilthreat as VT  # noqa: E402
VT.VIL6_ON = False   # VIL6 (17.12.): VIL1 counts all gaps and deals one holder per gap here; the VIL6 deal has test_twai_vil6 and test_twai_vil6b
VS.VIL4E_CITY7_ON = False   # VIL7 pin (owner 17.12. Q1): this test measures the old trigger (holders fewer than gaps or hold check no); the city.7 / SHR1 trigger has test_twai_vil7_square
V.VIL7_BEHIND_ON = False   # VIL7 pin (owner 17.12. Q3): general and missiles stand one block behind the fight; this test measures breach timing and free spots with the old general / missile spots
__import__("twai_battlefield").RECHECK_S = 1.0e9   # VIL7 round 1 pin: the SO1 sally re-check runs every 2 s of WALL time; this houseless sim takes about 2 s for 260 ticks, so a second check landed at a random tick and turned the scene into a field battle (also at 5b771ee6 with a faster re-check). One check, at tick 1, as in the passing runs
__import__("twai_rearguard").RG1_VIL_ON = False   # RG1 fix 09.12.: these proxy flows measure VIL4e (free points, the
#   switch off bug); RG1 in the village takes reserves and holders as rear guards and changes the flow (test_twai_vilcity)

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
SE, SW, E, NW = "Southeast gap", "Southwest gap", "East gap", "Northwest gap"
PB = ("pb.battle_type=settlement_unfortified\npb.siege_battle=true\nplayer_faction=px_player\n"
      "attacker.faction=px_player\ndefender.faction=ax_ai\n")
SW_ALL = ("VIL4E_FREE_ON", "VIL4E_PRESENT_ON", "VIL4E_KEEP_ON", "VIL4E_POST_END_ON")


def path(gname):
    g = GL[gname]
    pts = CP._poly(VM, CP.ways(VM, g["nodes"][0], N0)[0][1])
    return [tuple(g["pt"])] + [tuple(p) for p in pts] + [tuple(PZ)]


def lines_to_sim(sim, lines):
    """The bridge: o= order lines into CitySim orders (move, attack, halt; withdraw and rout walk home)."""
    for line in lines or []:
        if not line.startswith("o="):
            continue
        f = [x.strip() for x in line[2:].split(",")]
        if f[0] not in sim.u or len(f) < 2:
            continue
        try:
            if f[1] in ("move", "defend"):
                sim.order[f[0]] = ("move", (float(f[2]), float(f[3])), None)
            elif f[1] == "attack":
                sim.order[f[0]] = ("attack", f[2], None, None) if f[2] in sim.u else ("halt", None, None)
            elif f[1] == "halt":
                sim.order[f[0]] = ("halt", None, None)
            elif f[1] in ("withdraw", "rout"):
                sim.order[f[0]] = ("move", PZ, None)
        except (ValueError, IndexError):
            pass


def run(extra=3, nen=12, egaps=(SE, SW, E), ticks=200, cmd=False, general=None, sw=None, aln=True, directive=None,
        hook=None, idle=0):
    """(tactician, logs, {tick: {uid: group name}}, {tick: {uid: (x, z, side, alive)}}, sim, {tick: [log lines]})
    of the sv2 scene; cmd: the full Commander.tick (with a general); sw: {VIL4e switch: value}; aln: ALN1_VIL_HOLD_ON;
    directive = (uid, (x, z), seconds, knot) posts a VIL2j move at tick 1; hook(t, sim, k) runs before each tick;
    idle: more enemy units that stand still 450 m south (they keep VIL1 in hold mode)."""
    for k in SW_ALL:
        setattr(VS, k, (sw or {}).get(k, True))
    AL.ALN1_VIL_HOLD_ON = aln
    general = cmd if general is None else general
    own = [PF.un("A1.1", "Ibe_Scutarii", PZ[0] - 20, PZ[1], kind="inf"),
           PF.un("A1.2", "Rom_Hastati", PZ[0], PZ[1], kind="inf"),
           PF.un("A1.3", "Rom_Hastati", PZ[0] + 20, PZ[1], kind="inf"),
           PF.un("A1.4", "3c_Aux_Archers", PZ[0], PZ[1] - 20, kind="ranged")]
    own += [PF.un("A1.%d" % (5 + i), "Rom_Hastati", PZ[0] + 30 + 10 * i, PZ[1] + 10, kind="inf") for i in range(extra)]
    if general:
        own.append(PF.un("A1.%d" % (5 + extra), "Rom_General", PZ[0], PZ[1] + 20, men=60, kind="cav"))
    for u in own:
        u["general"] = u["type"] == "Rom_General"
    his, plan = [], {}
    for i in range(1, nen + 1):
        g = GL[egaps[i % len(egaps)]]
        st0 = (g["pt"][0] + (i % 4) * 8, g["pt"][1] - 120)
        e = PF.un("E1.%d" % i, "Rom_Hastati", st0[0], st0[1], kind="inf")
        e["general"] = False
        his.append(e)
        plan[e["id"]] = ("path", [st0] + path(egaps[i % len(egaps)]))
    for i in range(idle):
        e = PF.un("E2.%d" % (i + 1), "Rom_Hastati", PZ[0] - 150 + 40 * i, PZ[1] - 450, kind="inf")
        e["general"] = False
        his.append(e)
        plan[e["id"]] = ("still", None)
    lg, d, c = [], None, None
    if cmd:
        d = tempfile.mkdtemp(prefix="twai_v4ef2_")
        with open(os.path.join(d, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
            f.write(PB)
        GF.new_battle(PF.DB, lg.append, None)
        c = G2.Commander(G2.NoBackend(), PF.DB, d, lg.append, G2.NullDiag())
        c.level = "easy"
        t = c.tac
    else:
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
    names, pos, at = {}, {}, {}
    try:
        for k in range(1, ticks + 1):
            if hook:
                hook(t, sim, k)
            st = PF.mkst(list(sim.u.values()), k)
            if directive and k == 1:
                uid, p, secs, knot = directive
                t.directives[uid] = ({"unit": uid, "action": "move", "x": p[0], "z": p[1], "vil2j": True,
                                      "via": [{"x": p[0], "z": p[1], "knot": knot}]}, k + secs, k)
            n0 = len(lg)
            if cmd:
                lines_to_sim(sim, c.tick(st) or [])
            else:
                t.step(st, {})
                sim.apply(t.last_groups)
            at[k] = lg[n0:]
            names[k] = {x: g["name"] for g in t.last_groups or [] for x in g.get("units") or []}
            pos[k] = {u["id"]: (u["x"], u["z"], u["side"], u["men"] > 0 and not u["routing"]) for u in st["units"]}
            sim.step(k)
    finally:
        if c is not None:
            c.close()
            shutil.rmtree(d, ignore_errors=True)
    return t, lg, names, pos, sim, at


def switched(at, word=("too few", "breach")):
    return next((k for k in sorted(at) for x in at[k] if x.startswith("VIL4e: ") and any(w in x for w in word)), None)


def first_inside(pos):
    """First tick with a living enemy unit inside the ring past the gaps, nearer the square than its nearest gap."""
    for k in sorted(pos):
        for b in pos[k].values():
            p = (b[0], b[1])
            if b[2] == "E" and b[3] and VM.is_inside(*p) and min(V._d(p, g["pt"]) for g in VM.gaps) > V.VIL1_FIGHT_M:
                g = min(VM.gaps, key=lambda x: V._d(p, x["pt"]))
                if V._d(p, PZ) < V._d(g["pt"], PZ):
                    return k
    return None


def first_contact(pos, uid):
    return next((k for k in sorted(pos) for b in pos[k].values() if b[2] == "E" and b[3] and uid in pos[k]
                 and math.hypot(pos[k][uid][0] - b[0], pos[k][uid][1] - b[1]) < CM), None)


try:
    # ---------------------------------------------------------------- H1 and L0 (Commander loop)
    print("--- H1 / L0: sv2 with the Commander, 3 extra hastati, a general, 12 enemies through SE, SW and E")
    t0, lg0, nm0, pos0, _s, at0 = run(cmd=True, ticks=260, sw={"VIL4E_FREE_ON": False, "VIL4E_KEEP_ON": False})
    t1, lg1, nm1, pos1, _s, at1 = run(cmd=True, ticks=260)
    mx0 = [x for x in lg0 if x.startswith("MX3") and "VIL1 " in x and "shifted back by" in x]
    mx1 = [x for x in lg1 if x.startswith("MX3") and "VIL1 " in x]
    check("H1a switch off: the executor shifts VIL1 square groups 70 m or more (the critic's bug)",
          any(int(x.split("shifted back by ")[1].split()[0]) >= 70 for x in mx0), mx0[:2])
    check("H1b VIL4E_FREE_ON: no MX3 line on a VIL1 group", not mx1, mx1[:2])
    fc = min([k for k in (first_contact(pos1, u) for u in ("A1.5", "A1.6", "A1.7", "A1.8")) if k] or [260])
    far = [(k, u, round(math.hypot(pos1[k][u][0] - PZ[0], pos1[k][u][1] - PZ[1]))) for k in range(30, fc)
           for u in ("A1.5", "A1.6", "A1.7", "A1.8") if str(nm1[k].get(u, "")).startswith(("VIL1 reserve", "VIL1 general"))
           and math.hypot(pos1[k][u][0] - PZ[0], pos1[k][u][1] - PZ[1]) > VS.VIL4E_RING_M + 10.0]
    check("H1c reserves and general within 30 m of the capture point from t30 to first contact (t%d)" % fc, not far,
          far[:4])
    check("H1d no ARB0b line for the general A1.8", not any(x.startswith("ARB0b: A1.8 ") for x in lg1),
          [x for x in lg1 if x.startswith("ARB0b: A1.8")][:2])
    gr = [g for g in t1.last_groups or [] if g["name"].startswith(("VIL1 reserve A1.", "VIL1 general"))
          and g.get("task") == "move"]
    pts = [tuple(round(c) for c in g["to"]) for g in gr]
    check("H1e reserve and general moves are free single points on distinct spots",
          gr and all(g.get("shape") == "free" and len(g.get("positions") or []) == 1 for g in gr)
          and len(set(pts)) == len(pts), [(g["name"], g.get("shape"), g.get("to")) for g in gr])
    c4 = first_contact(pos1, "A1.4") or 260
    a0 = [k for k in at0 for x in at0[k] if x.startswith("ARB0b: A1.4 ") and k < (first_contact(pos0, "A1.4") or 260)]
    a1 = [k for k in at1 for x in at1[k] if x.startswith("ARB0b: A1.4 ") and k < c4]
    check("L0a keep off: the square archers A1.4 get an ARB0b line before contact (the critic's trA14)", bool(a0), a0)
    check("L0b VIL4E_KEEP_ON: no ARB0b line for A1.4 before its first contact (t%d)" % c4, not a1, a1)

    # ---------------------------------------------------------------- H2 (Commander loop, 4 extra, 8 enemies via SE)
    print("--- H2: 4 extra hastati, 8 enemies through the Southeast gap, Commander loop (ALN1 in the chain)")

    def aln_hold(names, at):
        return [(k, x[:80]) for k in at for x in at[k] if x.startswith("ALN1:")
                and str(names[k].get(x.split()[1], "")).startswith("VIL1 hold")]
    h2 = {}
    # VIL5 fix pin 09.12. (regression 0.1.7): the rolling way check of every settlement walk (VIL5_WAY_ALL_ON) moves the
    # holders' walks of this houseless sim the same way: run (a) then never switches VIL4e (H2b ([], None)); with it off
    # H2a-H2c are as measured. H2 measures ALN1 and the re-check, not the way check: pinned off for these three runs
    __import__("twai_vil5").VIL5_WAY_ALL_ON = False
    for key, a, p in (("off", False, False), ("a", True, False), ("b", False, True)):
        # RT fix 09.12.: H2a reproduces the old ALN1 bug with both switches off; in this sim without houses the street
        # walk of the holders (longer ways, ALN1 holds them until the walk's time runs out) moves VIL4e's switch, which is
        # not what H2a measures: the street walk is pinned off for that run only
        __import__("twai_route").RT_DEF_ON = key != "off"
        h2[key] = run(extra=4, nen=8, egaps=(SE,), ticks=200, cmd=True, aln=a, sw={"VIL4E_PRESENT_ON": p})
    __import__("twai_route").RT_DEF_ON = True
    __import__("twai_vil5").VIL5_WAY_ALL_ON = True
    o = h2["off"]
    check("H2a both off: ALN1 stops a VIL1 hold move and VIL4e never switches (the critic's bug)",
          aln_hold(o[2], o[5]) and switched(o[5]) is None, (aln_hold(o[2], o[5])[:1], switched(o[5])))
    a = h2["a"]
    check("H2b (a) ALN1_VIL_HOLD_ON: no ALN1 line on a 'VIL1 hold' group, and VIL4e switches",
          not aln_hold(a[2], a[5]) and switched(a[5]) is not None, (aln_hold(a[2], a[5])[:1], switched(a[5])))
    b = h2["b"]
    sb = [x for x in b[1] if x.startswith("VIL4e: too few") and "away from their gap too long" in x]
    check("H2c (b) alone (ALN1 still stops the holder): the holder kept away counts as missing, VIL4e switches",
          bool(sb), [x[:160] for x in b[1] if x.startswith("VIL4e:")][:2])
    t5, lg5, _n, _p, _s, at5 = run(extra=5, nen=8, egaps=(SE, SW, E), ticks=200, cmd=True)
    check("H2d both on, 5 extra, 8 enemies through SE, SW and E: VIL4e switches (did not before)",
          switched(at5) is not None, [x[:120] for x in lg5 if x.startswith("VIL4e:")][:2])

    # ---------------------------------------------------------------- H3 (tactician)
    print("--- H3: enemy inside the ring while every gap still has a holder (tactician)")
    r_off = run(extra=4, nen=6, egaps=(SE,), ticks=140, sw={"VIL4E_PRESENT_ON": False})
    check("H3a switch off: his foot gets inside and VIL4e never switches (the critic's bug)",
          first_inside(r_off[3]) is not None and switched(r_off[5]) is None, (first_inside(r_off[3]), switched(r_off[5])))
    res = []
    for ex, ne, gs in ((4, 6, (SE,)), (6, 8, (NW,))):
        r = run(extra=ex, nen=ne, egaps=gs, ticks=140)
        res.append((ex, ne, first_inside(r[3]), switched(r[5], ("breach",))))
    check("H3b breach: VIL4e switches within 5 s of the first enemy inside (4/6 SE, 6/8 NW)",
          all(fi is not None and sw is not None and 0 <= sw - fi <= VS.VIL4E_RECHECK_S for _e, _n, fi, sw in res), res)
    INP = path(SE)[2]   # a street point past the Southeast gap toward the square

    def slip(kill):
        """Hook: at t112 E1.1 stands inside past the Southeast gap (it slipped through); kill: its holders fall."""
        def h(t, sim, k):
            if k == 112:
                sim.u["E1.1"]["x"], sim.u["E1.1"]["z"] = INP
                sim.plan["E1.1"] = ("still", None)
                hp = V.state(t).get("hplan")
                for uid in (hp["plan"].get(SE) if kill and hp else None) or []:
                    sim.u[uid]["men"] = 0
        return h
    r1 = run(extra=6, nen=1, idle=8, egaps=(SE,), ticks=125, hook=slip(False))
    check("H3c hold mode, one lone enemy unit inside (the free reserve is stronger): no switch",
          any("stay and block the gaps" in x for x in r1[1]) and first_inside(r1[3]) is not None
          and switched(r1[5]) is None, (first_inside(r1[3]), switched(r1[5])))
    rk0 = run(extra=6, nen=1, idle=8, egaps=(SE,), ticks=125, hook=slip(True), sw={"VIL4E_PRESENT_ON": False})
    rk1 = run(extra=6, nen=1, idle=8, egaps=(SE,), ticks=125, hook=slip(True))
    tk = lambda r: [x for x in r[1] if x.startswith("VIL1: the holders of the Southeast gap are gone")]
    check("H3d switch off: after E1.1 got inside, the spare refills the Southeast gap it passed", bool(tk(rk0)),
          tk(rk0))
    check("H3e fix: the spare does not refill the passed gap ('is passed' logged, no 'takes the gap')",
          not tk(rk1) and any("the Southeast gap is passed" in x for x in rk1[1]), (tk(rk1), [
              x for x in rk1[1] if "passed" in x]))

    # ---------------------------------------------------------------- M1 (tactician)
    print("--- M1: a Claude gap post (VIL2j, A1.5 at the Southeast gap) when VIL4e switches on")

    def lone(pos, uid):
        n = 0
        for k in sorted(pos):
            a = pos[k].get(uid)
            if not a or not a[3]:
                break
            mate = min((math.hypot(a[0] - b[0], a[1] - b[1]) for x, b in pos[k].items()
                        if x != uid and b[2] == "A" and b[3]), default=1e9)
            n += mate > 50 and any(b[2] == "E" and b[3] and math.hypot(a[0] - b[0], a[1] - b[1]) < CM
                                   for b in pos[k].values())
        return n
    dv = ("A1.5", tuple(GL[SE]["pt"]), 300, SE)
    m0 = run(extra=3, ticks=120, directive=dv, sw={"VIL4E_POST_END_ON": False})
    m1 = run(extra=3, ticks=120, directive=dv)
    check("M1a switch off: the post stays and A1.5 fights alone and outnumbered 10+ ticks (the critic's m2)",
          lone(m0[3], "A1.5") >= 10, lone(m0[3], "A1.5"))
    end = [x for x in m1[1] if x.startswith("VIL4e: Claude's gap post A1.5 at the Southeast gap ends")]
    check("M1b fix: one 'gap post ... ends' line, the directive is gone", len(end) == 1 and "A1.5" not in m1[0].directives,
          (end, list(m1[0].directives)))
    t_m = m1[0]
    t_m.last_ask = 0
    yes, why = t_m.want_claude(10 ** 4, None)
    check("M1c fix: Claude is asked at once ('Plan task broken: A1.5', an objectives reason)",
          yes and any(r.startswith("Plan task broken: A1.5") for r in why), why)
    check("M1d fix: A1.5 no longer fights alone and outnumbered (at most 2 ticks)", lone(m1[3], "A1.5") <= 2,
          lone(m1[3], "A1.5"))

    # ---------------------------------------------------------------- guard
    print("--- guard")
    errs = [x for r in (lg1, lg5, m1[1], rk1[1]) for x in r if "error" in x.lower() and x.startswith(("VIL", "ALN1"))]
    g0 = run(extra=1, ticks=60, sw={k: False for k in SW_ALL}, aln=False)
    errs += [x for x in g0[1] if "error" in x.lower() and x.startswith(("VIL", "ALN1"))]
    check("G1 full Tactician.step and Commander.tick, switches on and off: no VIL / ALN1 error line", not errs, errs[:3])
    import importlib
    vs, al = importlib.reload(VS), importlib.reload(AL)
    check("G2 switches default on, ring at most 25 m", all(getattr(vs, k) is True for k in SW_ALL)
          and al.ALN1_VIL_HOLD_ON is True and vs.VIL4E_RING_M <= 25.0)
finally:
    for k in SW_ALL:
        setattr(VS, k, True)
    AL.ALN1_VIL_HOLD_ON = True

if fails:
    print("RESULT vil4e_fix2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4e_fix2: OK (0 errors)")
