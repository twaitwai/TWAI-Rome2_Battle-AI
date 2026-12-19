"""test_twai_vil8.py - VIL8 (owner 19.12., game test 20261219_101944, Iol): seal the wide village gaps (twai_vilseal.py).
A. synthetic street net (plaza at 0,0): a 50 m South gap with a 20 m street 40 m inside, a 15 m East gap, a 45 m North gap
   without a narrower street, a quiet West gap. The seal width, the frontage, the move inside, the second holder side by
   side from the quiet gap, the narrow gap with one holder, the foes between gap and spot, the switch.
B. full steps on a real village map (Rome II greek_minor_port_b = Iol, Attila nordic_city_b): a gap VIL8 moves inside,
   its holders, their missiles and SPR1 at the moved spot; too few holders still go to VIL4e; switch off = old deal.
   VIL6b is off in part B (its street blocks would take some gaps first; VIL8 then only checks their frontage).
Start: python twai_dev\\tests\\test_twai_vil8.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilseal as V8  # noqa: E402
import twai_vilthreat as VT  # noqa: E402
import twai_vilway as VW  # noqa: E402

fails = []
N = [0]
SP, SW, AR, GEN = "Rom_Hastati", "3c_Ala_Alani_Swordsmen", "3c_Aux_Archers", "Rom_General"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------- A. synthetic street net
def box(c, w, h):
    return [(c[0] - w / 2, c[1] - h / 2), (c[0] + w / 2, c[1] - h / 2), (c[0] + w / 2, c[1] + h / 2), (c[0] - w / 2, c[1] + h / 2)]


class Net:
    """A minimal village model: knots, streets (kerb width or None), plaza, gaps in the shape of find_gaps."""

    def __init__(self):
        self.plaza = (0.0, 0.0)
        c = {0: (0, 0), 10: (0, -200), 11: (0, -160), 12: (0, -120), 20: (200, 0), 21: (160, 0), 30: (0, 200), 40: (-200, 0),
             41: (-160, 0)}
        self.nodes = {k: {"id": k, "c": (float(v[0]), float(v[1])), "poly": box(v, 12, 12)} for k, v in c.items()}
        self.nodes[10]["poly"] = box(c[10], 50, 6)    # South entry strip: 50 m across, 6 m deep
        self.nodes[30]["poly"] = box(c[30], 45, 6)    # North entry strip: 45 m across
        ed = [(1, 10, 11, None), (2, 11, 12, 20.0), (3, 12, 0, 30.0), (4, 20, 21, 15.0), (5, 21, 0, 30.0), (6, 30, 0, None),
              (7, 40, 41, 15.0), (8, 41, 0, 30.0)]
        self.streets = []
        for i, a, b, w in ed:
            pa, pb = self.nodes[a]["c"], self.nodes[b]["c"]
            self.streets.append({"id": i, "kind": "street", "a": a, "b": b, "width": w, "len": d(pa, pb),
                                 "line": [pa, pb], "pt": ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)})
        self.links = []
        self.gaps = [self._gap("South gap", 10, 6.0, (0.0, -1.0)), self._gap("East gap", 20, 15.0, (1.0, 0.0)),
                     self._gap("North gap", 30, 6.0, (0.0, 1.0)), self._gap("West gap", 40, 15.0, (-1.0, 0.0))]

    def _gap(self, name, n, w, out):
        p = self.nodes[n]["c"]
        return {"name": name, "nodes": [n], "pt": p, "width": w, "out": out, "inner": (0.0, 0.0), "dist": d(p, self.plaza),
                "dir": 0}

    def node_at(self, x, z, near_m=None):
        best = min(self.nodes, key=lambda k: d((x, z), self.nodes[k]["c"]))
        lim = 6.0 if near_m is None else near_m
        return best if d((x, z), self.nodes[best]["c"]) <= lim else None

    def is_inside(self, x, z):
        return abs(x) < 195 and abs(z) < 195


NET = Net()
G = {g["name"]: g for g in NET.gaps}


def unit(uid, typ, p, men=200, width=16.0):
    u = PF.un(uid, typ, p[0], p[1], men=men)
    u["width"] = width       # on the march: the column width (Iol t=146: 16 m)
    u["general"] = False
    return u


def deal(on=True, quiet_far=False):
    """seal() on a VIL6-shaped deal: hot South, East, North; quiet West. One holder each, no reserve."""
    V8.VIL8_ON = on
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    s = V.state(t)
    s["model"] = NET
    v6 = VT.mem(s)
    v6["posts"] = ["South gap", "East gap", "North gap"]
    us = {"South gap": unit("A1.2", SP, (0, -190)), "East gap": unit("A1.3", SP, (190, 0)),
          "North gap": unit("A1.4", SP, (0, 190)), "West gap": unit("A1.5", SW, (-190, 0) if not quiet_far else (-190, 0))}
    plan = {k: [u] for k, u in us.items()}
    ranked = [G["South gap"], G["East gap"], G["North gap"], G["West gap"]]
    got = V8.seal(t, {"tick": 5, "units": list(us.values())}, s, NET, ranked, plan, [])
    return t, s, lg, us, got


t, s, lg, us, (rk, plan, rest) = deal()
P8 = V8.posts(s)
check("A1 seal width: a knot without kerbs is measured across the way in (50 m), not min(bbox) (6 m); kerbs stay (15 m)",
      round(V8.seal_w(NET, G["South gap"])) == 50 and round(V8.seal_w(NET, G["East gap"])) == 15
      and round(V8.seal_w(NET, G["North gap"])) == 45, [round(V8.seal_w(NET, g)) for g in NET.gaps])
check("A2 frontage: 200 men in json rank_depth 8 = 25 files x VIL8_FILE_M, not the 16 m march column; a wider bridge "
      "width wins", V8.frontage(t, us["South gap"]) == 25.0 and V8.frontage(t, dict(us["South gap"], width=31.0)) == 31.0
      and V8.frontage(t, dict(us["South gap"], men=100, width=10.0)) == 13.0, V8.frontage(t, us["South gap"]))
check("A3 narrow gap keeps one holder: East gap 15 m, A1.3 covers 25 m, no VIL8 post, log 'cover'",
      [u["id"] for u in plan["East gap"]] == ["A1.3"] and "East gap" not in P8
      and "VIL8: East gap 15 m: A1.3 cover 25 m" in lg, (plan["East gap"], lg))
sg = P8.get("South gap") or {}
check("A4 50 m gap with a 20 m street 40 m inside: its holder holds there (S2, 50 m in along the street, same name)",
      sg.get("vil8_inner") and sg.get("edge") == 2 and d(sg["pt"], (0, -150)) < 1.0 and round(sg["in_m"]) == 50
      and [u["id"] for u in plan["South gap"]] == ["A1.2"], sg)
check("A5 log: 'VIL8: South gap too wide (50 m for 25 m): held at S2 (0, -150) 20 m, 50 m further in'",
      "VIL8: South gap too wide (50 m for 25 m): held at S2 (0, -150) 20 m, 50 m further in" in lg, lg)
ng = P8.get("North gap") or {}
check("A6 45 m gap without a narrower street: two holders, the second from the quiet West gap",
      [u["id"] for u in plan["North gap"]] == ["A1.4", "A1.5"] and plan["West gap"] == [] and ng.get("vil8_side") == 2
      and not ng.get("vil8_inner"), (plan, ng))
a, b = V.holder_spot(ng, 0, 2), V.holder_spot(ng, 1, 2)
check("A7 side by side across the 45 m: same depth, 22.5 m apart (each centre on its half)",
      abs(a[1] - b[1]) < 0.01 and abs(abs(a[0] - b[0]) - 22.5) < 0.01, (a, b))
check("A8 log of the added holder: 'North gap 45 m: A1.4, A1.5 cover 50 m (more holders side by side: + A1.5 (from the "
      "quiet West gap))'", any(x.startswith("VIL8: North gap 45 m: A1.4, A1.5 cover 50 m (more holders side by side: + "
                                            "A1.5 (from the quiet West gap))") for x in lg), lg)
sp = V.holder_spot(sg, 0, 1)
check("A9 the moved holder's spot: at the inner street, facing out along it (VIL1_HOLD_IN_M behind the spot)",
      d(sp, (0, -150 + V.VIL1_HOLD_IN_M)) < 0.5 and sg["out"][1] < -0.99, (sp, sg.get("out")))
gl = {g["name"]: g for g in NET.gaps}
gl.update(P8)
check("A10 _holder_plan's post list takes the VIL8 posts under the gap names (gl.update hook)",
      gl["South gap"] is P8["South gap"] and gl["East gap"] is G["East gap"], list(P8))
t.__dict__["_vil1"] = s
foe = PF.un("E1.2", SW, 0, -175)
check("A11 a foe between the gap and its inner spot is not 'inside' (the reserve leaves him to the holder)",
      V8.before(t, NET, foe) and V.inside_foes(NET, [foe], t) == [], V.inside_foes(NET, [foe], t))
foe2 = PF.un("E1.3", SW, 0, -60)
check("A12 a foe past the inner spot is inside", V.inside_foes(NET, [foe2], t) == [foe2])
t0, s0, lg0, us0, (rk0, plan0, rest0) = deal(on=False)
check("A13 switch off: the deal unchanged (one holder each, no VIL8 post, no VIL8 line)",
      {k: [u["id"] for u in v] for k, v in plan0.items()} == {"South gap": ["A1.2"], "East gap": ["A1.3"],
                                                                "North gap": ["A1.4"], "West gap": ["A1.5"]}
      and V8.posts(s0) == {} and not any(x.startswith("VIL8") for x in lg0), (plan0, lg0))
V8.VIL8_ON = True
check("A14 holder_spot of a plain gap is the old one (no vil8 key)",
      V.holder_spot(G["East gap"], 0, 1) == V._add(G["East gap"]["pt"], G["East gap"]["out"], -V.VIL1_HOLD_IN_M))
# FORT1 keeps its deal
t1 = T.Tactician(PF.DB, log=[].append)
s1 = {"src": "FORT1"}
r1 = V8.seal(t1, {"tick": 1}, s1, NET, [G["North gap"]], {"North gap": [us["North gap"]]}, [unit("A1.9", SP, (0, 150))])
check("A15 FORT1 (another source): unchanged", [u["id"] for u in r1[1]["North gap"]] == ["A1.4"] and "vil8" not in s1, r1)
check("A16 spot: three holders side by side, then a fourth one VIL7_DEPTH_M behind the first column",
      (lambda q: abs(V.holder_spot(q, 0, 4)[1] - V.holder_spot(q, 3, 4)[1] - V.VIL7_DEPTH_M) < 0.01
       and abs(V.holder_spot(q, 3, 4)[0] - V.holder_spot(q, 0, 4)[0]) < 0.01)(dict(G["North gap"], vil8=True, vil8_w=60.0,
                                                                                     vil8_side=3)))

# ---------------------------------------------------------------- B. full steps on a real village map
print("--- B. full steps on a real village map")
ALL = V.minor_maps(PF.KARTEN)   # Iol first (Rome II), else the first map with such a gap (Attila)
MAPS = sorted(ALL, key=lambda x: (not x[0].endswith("greek_minor_port_b"), x[0]))


def find(mp):
    """(model, (gap, inner spot)) of a gap VIL8 moves for ONE holder, or None."""
    try:
        vm = V.load(PF.KARTEN, *mp)
    except Exception:  # noqa: BLE001
        return None
    tq = T.Tactician(PF.DB)
    sq = V.state(tq)
    sq["model"] = vm
    one = V8.frontage(tq, unit("A1.2", SP, vm.plaza))
    for g in vm.gaps:
        w = V8.seal_w(vm, g)
        cs = [c for c in V8.inner(tq, sq, vm, g, w) if c["width"] + V8.VIL8_MARGIN_M <= one] \
            if w + V8.VIL8_MARGIN_M > one else []
        if cs:
            return vm, (g, cs[0])
    return None


VW.VIL6B_ON = False   # part B tests VIL8's own move: no VIL6b street block takes the gap first (VIL6 stays on)
if not MAPS:
    print("SKIP  B: no village map on this PC")
else:
    got, MP = None, None
    for mp in MAPS:
        got = find(mp)
        if got is not None:
            MP = mp
            break
    VM, pick = got if got is not None else (None, None)
    PZ = VM.plaza if VM is not None else None
    print("      map %s" % (MP[0].split("/")[-1] if MP else "none"))
    check("B1 the map has a gap one holder cannot seal with a narrower street inside", pick is not None,
          "%d maps checked" % len(MAPS))
    if pick is not None:
        GP, CP0 = pick

        def world(on=True, n_sp=6, foe_at=None, ring=False):
            V8.VIL8_ON = on
            lg = []
            t = T.Tactician(PF.DB, log=lg.append)
            t.anchor, t.face = (PZ[0], PZ[1]), (GP["pt"][0], GP["pt"][1])
            t.plan = {"intent": "Local plan (village, VIL1): stay.", "posture": "defend", "min_reserve": 0}
            t.roles = {"A1.1": "general"}
            t.phase, t.phase_since, t.step_since = "engage", 0, 0
            t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
            t.gabil.avail = {}
            t.gabil.known = True
            s = V.state(t)
            s["model"] = VM
            s["mode"], s["ratio"] = "hold", 0.6
            t.verdict.level = "even"
            t.verdict.update = lambda *a, **k: t.verdict.level
            t.fatigue.level = lambda uid, default=None: 0.0
            own = [unit("A1.1", GEN, PZ, men=100)] + [unit("A1.%d" % (i + 2), SP, (PZ[0] + 3 * i, PZ[1] + 3)) for i in range(n_sp)]
            own += [unit("A1.%d" % (i + 2 + n_sp), AR, (PZ[0] - 3 * i, PZ[1] - 3), men=120) for i in range(2)]
            own[0]["general"] = True
            c = (GP["pt"][0] + GP["out"][0] * 260, GP["pt"][1] + GP["out"][1] * 260)
            lat = (-GP["out"][1], GP["out"][0])
            his = [PF.un("E1.%d" % (i + 2), SW, c[0] + lat[0] * 25 * (i - 4), c[1] + lat[1] * 25 * (i - 4), men=160)
                   for i in range(9)]
            if ring:   # his army round the whole village: every gap is hot
                his = [PF.un("E1.%d" % (i + 2), SW, g["pt"][0] + g["out"][0] * 200, g["pt"][1] + g["out"][1] * 200, men=160)
                       for i, g in enumerate(VM.gaps)]
            if foe_at is not None:
                his.append(PF.un("E1.20", SW, foe_at[0], foe_at[1], men=160))
            return t, s, own, his, lg

        def step(t, own, his, tick):
            st = PF.mkst(own + his, tick)
            t.step(st)
            return t.last_groups

        t, s, own, his, lg = world()
        gs = step(t, own, his, 10)
        hp = s.get("hplan") or {}
        mv = V8.posts(s).get(GP["name"]) or {}
        ids = (hp.get("plan") or {}).get(GP["name"]) or []
        check("B2 the gap's holder post moved inside: 'VIL8: %s too wide ... further in'" % GP["name"],
              mv.get("vil8_inner") and any(x.startswith("VIL8: %s too wide" % GP["name"]) for x in lg),
              [x for x in lg if x.startswith(("VIL8", "VIL6", "VIL4e"))][:8])
        hg = [g for g in gs if g["name"].startswith("VIL1 hold %s " % GP["name"])]
        check("B3 its holder walks to the inner spot, not the gap", hg and all(
            d(g["to"], mv.get("pt", GP["pt"])) < d(g["to"], GP["pt"]) and d(g["to"], mv["pt"]) < 25 for g in hg if g.get("to")),
            (hg, mv.get("pt"), GP["pt"]))
        mg = [g for g in gs if g["name"].startswith("VIL1 missiles %s " % GP["name"])]
        check("B4 the missiles stand behind the moved spot (nearer it than the gap)", mg and all(
            d(g["to"], mv["pt"]) < d(g["to"], GP["pt"]) for g in mg if g.get("to")), [(g["name"], g.get("to")) for g in gs])
        # SPR1 at the new spot: the holder stands there, an enemy 27 m out of it (towards the gap)
        if ids:
            uid = ids[0]
            k0 = [x["id"] for x in own].index(uid)
            spot = V.holder_spot(mv, 0, len(ids))
            own[k0] = dict(own[k0], x=spot[0], z=spot[1])
            e = (mv["pt"][0] + mv["out"][0] * 27.0, mv["pt"][1] + mv["out"][1] * 27.0)
            his2 = his + [PF.un("E1.20", SW, e[0], e[1], men=160)]
            del lg[:]
            for i in range(3):
                gs = step(t, own, his2, 20 + i)
            g = next((g for g in gs if uid in g["units"]), None)
            check("B5 SPR1 holds the spear at the moved spot ('VIL1 hold <gap> <uid>' halt, log at the spot)",
                  g is not None and g["name"] == "VIL1 hold %s %s" % (GP["name"], uid) and g["task"] == "halt"
                  and any(x.startswith("SPR1: %s" % uid) and "(%d, %d)" % (round(spot[0]), round(spot[1])) in x for x in lg),
                  (g, [x for x in lg if x.startswith("SPR1")], spot))
        t, s, own, his, lg = world(on=False)
        gs = step(t, own, his, 10)
        hg = [g for g in gs if g["name"].startswith("VIL1 hold %s " % GP["name"])]
        check("B6 switch off: the old deal, the holder goes to the gap, no VIL8 line",
              V8.posts(s) == {} and not any(x.startswith("VIL8") for x in lg)
              and all(d(g["to"], GP["pt"]) < 25 for g in hg if g.get("to")), hg)
        res = {}
        for on in (True, False):
            t, s, own, his, lg = world(on=on, n_sp=1, ring=True)
            step(t, own, his, 10)
            res[on] = (bool(s.get("vil4e_latch")), sorted(x.split(":")[0] for x in lg if x.startswith("VIL4e: square entry")))
        check("B7 too few holders overall (1 spear): VIL4e holds the square entries, with VIL8 as without",
              res[True][0] and res[True] == res[False], res)
V8.VIL8_ON = True
VW.VIL6B_ON = True

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
sys.exit(len(fails))
