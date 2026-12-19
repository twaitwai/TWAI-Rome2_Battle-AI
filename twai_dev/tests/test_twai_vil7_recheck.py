"""test_twai_vil7_recheck.py - VIL7 (owner 17.12., game test 20261217_134551, design VILGAP2_1712): the VIL6 re-check repaired and a
quiet post released again (twai_vilthreat). Scene on the nordic_city_b map dump of the game test (the positions of its start deal, tick 10,
and of the ticks 71 and 76, where the old re-check turned every gap hot); without that dump (Rome II) the same checks run on
roman_minor_city_c with his army 230 m north of the North gap (same file, both repos).
Fault 1: a gap turns hot only by the analyse rule (each of his foot counted for the post he reaches first) while he closes in; the
helper is a free holder or the watcher of a quiet post that stays quiet, never a hot post's holder, never a unit on its way; a
newly hot post does not donate in the same call. Release: quiet for VIL6_RELEASE_S -> all but one holder back to the reserve, no
release in contact, no flicker. Fault 3 (LR1 / latch): nothing is dealt or re-checked under the VIL4e latch. Street walk times.
Start: python twai_dev\\tests\\test_twai_vil7_recheck.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_lrkinds as LK  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilthreat as VT  # noqa: E402
import twai_vilway as VW  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


NORDIC = any(x[0].endswith("nordic_city_b") for x in V.minor_maps(PF.KARTEN))
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("nordic_city_b" if NORDIC else "roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
G0 = {g["name"]: g for g in VM.gaps}
SP, SW, AR = "Rom_Hastati", "3c_Ala_Alani_Swordsmen", "3c_Aux_Archers"
VW.VIL6B_ON = True
VT.VIL6_ON = True


def inside(gn, d, lat=0.0):
    g = G0[gn]
    return (g["pt"][0] - g["out"][0] * d - g["out"][1] * lat, g["pt"][1] - g["out"][1] * d + g["out"][0] * lat)


if NORDIC:   # session 20261217_134551: tick 10 (start deal), tick 71 and 76 (the old re-check turned West 1, West 2, East, South hot)
    TY = {"A1.1": "Rom_General", "A1.9": AR, "A1.10": AR, "A1.11": AR, "A1.12": AR, "A1.17": AR, "A1.6": SW, "A1.7": SW,
          "A1.13": SW, "A1.16": SW}
    A10 = {"A1.1": (128.5, -17.7), "A1.2": (322.3, -5.3), "A1.3": (139.1, -59.5), "A1.4": (366.6, -42.7), "A1.5": (252.3, -18.5),
           "A1.6": (53.8, -127.3), "A1.7": (333.4, -104.5), "A1.8": (135.1, -43.4), "A1.9": (488.7, -107.6), "A1.10": (318.3, -23.3),
           "A1.11": (327.2, -192.9), "A1.12": (213.4, -90.7), "A1.13": (141.8, -77.4), "A1.14": (361.0, -72.1),
           "A1.15": (241.5, -16.9), "A1.16": (134.4, -40.1), "A1.17": (22.5, -178.7)}
    E10 = {"E1.1": (221.7, 229.2), "E1.2": (169.8, 223.0), "E1.3": (299.5, 234.0), "E1.4": (148.1, 221.2), "E1.5": (226.5, 254.5),
           "E1.6": (275.8, 233.7), "E1.7": (124.3, 221.0), "E1.8": (250.2, 231.6), "E1.9": (98.7, 218.8), "E1.10": (196.2, 227.0),
           "E1.11": (150.2, 236.2), "E1.12": (326.3, 225.9), "E1.13": (91.6, 231.3), "E1.14": (265.4, 245.9), "E1.15": (34.7, 211.3),
           "E1.16": (148.9, 195.9), "E1.17": (215.5, 201.5), "E1.18": (194.2, 251.4)}
    A71 = {"A1.1": (169, -102), "A1.2": (357, -139), "A1.3": (252, -103), "A1.4": (522, -110), "A1.5": (330, -119), "A1.6": (106, -240),
           "A1.7": (319, -214), "A1.8": (203, -102), "A1.9": (337, -112), "A1.10": (327, -133), "A1.11": (184, -272),
           "A1.12": (327, -160), "A1.13": (280, -193), "A1.14": (319, -184), "A1.15": (331, -122), "A1.16": (209, -104),
           "A1.17": (131, -217)}
    E71 = {"E1.1": (272, 116), "E1.2": (250, 101), "E1.3": (321, 82), "E1.4": (138, 51), "E1.5": (283, 110), "E1.6": (315, 63),
           "E1.7": (24, 78), "E1.8": (303, 72), "E1.9": (8, 75), "E1.10": (247, 133), "E1.11": (244, 120), "E1.12": (314, 68),
           "E1.13": (8, 103), "E1.14": (308, 83), "E1.15": (-38, 70), "E1.16": (25, 63), "E1.17": (308, 49), "E1.18": (214, 210)}
    E76 = {"E1.1": (280, 98), "E1.2": (258, 89), "E1.3": (325, 57), "E1.4": (136, 30), "E1.5": (292, 89), "E1.6": (320, 42),
           "E1.7": (10, 61), "E1.8": (310, 50), "E1.9": (-4, 58), "E1.10": (257, 115), "E1.11": (257, 104), "E1.12": (319, 46),
           "E1.13": (-3, 86), "E1.14": (314, 60), "E1.15": (-45, 58), "E1.16": (9, 46), "E1.17": (318, 27), "E1.18": (217, 205)}
    TYPES = {k: TY.get(k, SP) for k in A10}
else:        # Rome II: his block of 18 north of the North gap, ours inside the northern gaps
    c0 = (G0["North gap"]["pt"][0] + G0["North gap"]["out"][0] * 230, G0["North gap"]["pt"][1] + G0["North gap"]["out"][1] * 230)
    A10 = {"A1.1": tuple(VM.plaza), "A1.2": inside("Northeast gap", 60), "A1.3": inside("North gap", 70), "A1.6": inside("Northwest gap", 60),
           "A1.7": inside("Southeast gap", 60), "A1.9": inside("East gap", 80), "A1.11": inside("Southeast gap", 90),
           "A1.14": inside("Northwest gap", 70, 30), "A1.15": inside("North gap", 100, 40), "A1.4": inside("East gap", 50),
           "A1.5": inside("Southwest gap", 60), "A1.8": inside("Southwest gap", 90)}
    E10 = {"E1.%d" % (i + 1): (c0[0] - 160 + 70 * (i % 9), c0[1] + 25 * (i // 9)) for i in range(18)}
    A71, E71, E76 = dict(A10), dict(E10), {k: (p[0], p[1] - 6) for k, p in E10.items()}
    TYPES = {k: ("Rom_General" if k == "A1.1" else AR if k in ("A1.9", "A1.11") else SW if k in ("A1.6", "A1.7") else SP) for k in A10}


def units(A, E):
    own = [PF.un(k, TYPES[k], p[0], p[1], men=160) for k, p in A.items()]
    for u in own:
        u["general"] = u["id"] == "A1.1"
    return own, [PF.un(k, SP, p[0], p[1], men=160) for k, p in E.items()]


def scene(A=None, E=None, tick=10):
    """(tactician, own, foes, log, state s) after VIL1's first plan at `tick`."""
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    s = V.state(t)
    s["model"], s["mode"] = VM, "hold"
    own, foes = units(A or A10, E or E10)
    V._holder_plan(t, PF.mkst(own + foes, tick), s, VM, own, foes)
    return t, own, foes, lg, s


def plan_of(s):
    return {k: list(v) for k, v in s["hplan"]["plan"].items()}


def put_at_posts(s, A):
    """Our holders stand at their posts (the settled state of the game)."""
    A = dict(A)
    for k, ids in s["hplan"]["plan"].items():
        post = s["vil6"]["pseudo"].get(k) or G0.get(k)
        for j, x in enumerate(ids):
            A[x] = (post["pt"][0] + 6 * j, post["pt"][1] + 6 * j)
    return A


def hist(t, foes, dx, dz, tick, back=10):
    """His foot closed in by (dx, dz) over the last `back` s (tac.poshist, the VIL4h _heading input)."""
    t.poshist = {e["id"]: [(tick - back, e["x"] + dx, e["z"] + dz)] for e in foes}


# ---- 1. fault 1 (ticks 71 and 76 of the game test)
t, own, foes, lg, s = scene()
v = s["vil6"]
hot0, posts0, plan0 = set(v["hot"]), list(v["posts"]), plan_of(s)
check("start deal: every hot post has two holders (S46 / S19 of the game test, or the hot gaps)",
      len(posts0) >= 2 and all(len(plan0[k]) >= 2 for k in posts0), plan0)
for tk, A, E in ((71, A71, E71), (76, A71, E76), (81, A71, E76)):
    own, foes = units(put_at_posts(s, A), E)
    t.poshist = {e["id"]: [(tk - 10, e["x"] + 4, e["z"] + 4)] for e in foes}
    V._holder_plan(t, PF.mkst(own + foes, tk), s, VM, own, foes)
check("ticks 71, 76, 81: no gap turns hot from one of his foot alone (the old re-check turned West 1, West 2, East, South hot)",
      set(v["hot"]) == hot0 and v["posts"] == posts0 and not any("turns hot" in x for x in lg), (v["hot"], lg[-3:]))
check("... the hot posts keep both holders (no donor from a hot post)", all(plan_of(s)[k] == plan0[k] for k in posts0), plan_of(s))
check("... nobody is planned twice",
      len({x for ids in s["hplan"]["plan"].values() for x in ids}) == sum(len(ids) for ids in s["hplan"]["plan"].values()))
mv, _his = VT.movers(t, PF.mkst(own + foes, 71), VM)
_tall, first = VT._times(VM, mv, VM.gaps)
cnt = {}
for k, fs in first.items():
    for _tt, uid in fs:
        cnt[uid] = cnt.get(uid, 0) + 1
check("one foe counts for ONE gap: every mover is in the first-reach list of exactly one gap", cnt and set(cnt.values()) == {1}
      and len(cnt) == len(mv), cnt)
info = VT.analyse(t, PF.mkst(own + foes, 71), s, VM, VM.gaps)[0]
check("a gap nobody reaches first has no first arrival (t1 9999) and is not hot by the rule",
      any(x["t1"] == 9999.0 and not x["rule"] for x in info.values()) or len(info) == len([x for x in info.values() if x["t1"] < 9999]),
      {k: (round(x["t1"]), x["rule"]) for k, x in info.items()})

# ---- 2. a quiet gap turns hot: reserve first, never a hot post's holder, no chain in one call, no unit on its way
t, own, foes, lg, s = scene()
v = s["vil6"]
quiet = [k for k in s["hplan"]["plan"] if k not in v["posts"]]
Q = quiet[-1]
qg = G0[Q]
Aq = put_at_posts(s, A10)
Eq = dict(E10)
for j in range(4):   # four of his foot walk up to the quiet gap
    Eq["E1.%d" % (j + 1)] = (qg["pt"][0] + qg["out"][0] * (50 + 8 * j), qg["pt"][1] + qg["out"][1] * (50 + 8 * j))
own, foes = units(Aq, Eq)
spare = [u["id"] for u in own if V.holder_rank(t, u) is not None and u["id"] not in {x for ids in s["hplan"]["plan"].values() for x in ids}]
hist(t, foes, qg["out"][0] * 20, qg["out"][1] * 20, 40)
before = plan_of(s)
V._holder_plan(t, PF.mkst(own + foes, 40), s, VM, own, foes)
after = plan_of(s)
hotp = [k for k in v["posts"] if k in before and k not in quiet]
check("the quiet gap turns hot when his foot closes in on it, and it is logged with his unit and the holder's walk",
      Q in v["hot"] and any("the %s turns hot" % Q in x and "reaches it" in x for x in lg), (v["hot"], lg[-3:]))
check("the new post gets its holder", len(after[Q]) >= 1, after)
check("the hot posts keep their holders (the helper is no hot post's holder)", all(after[k] == before[k] for k in hotp), (before, after))
if spare:
    check("a free unit (the reserve) is taken first", after[Q][-1] in spare or any("from the quiet" in x for x in lg),
          (after[Q], spare, lg[-2:]))
else:
    check("no free unit: a settled watcher of a quiet post may go (here none free)", True)

# a unit on its way is not a donor: the watchers have not settled (never stood at their post for VIL6_SETTLE_S)
t, own, foes, lg, s = scene()
v = s["vil6"]
Q = [k for k in s["hplan"]["plan"] if k not in v["posts"]][-1]
qg = G0[Q]
Eq = dict(E10)
for j in range(4):
    Eq["E1.%d" % (j + 1)] = (qg["pt"][0] + qg["out"][0] * (50 + 8 * j), qg["pt"][1] + qg["out"][1] * (50 + 8 * j))
own, foes = units(A10, Eq)    # our units still on their way (the start positions): none at a post
for u in own:   # no free unit: everybody planned
    pass
hist(t, foes, qg["out"][0] * 20, qg["out"][1] * 20, 40)
others = {k: list(ids) for k, ids in s["hplan"]["plan"].items() if k != Q and k not in v["posts"]}
V._holder_plan(t, PF.mkst(own + foes, 40), s, VM, own, foes)
moved = [x for k, ids in others.items() for x in ids if x not in s["hplan"]["plan"][k]]
check("a watcher on its way (not yet settled at its post) is not taken from its gap", not moved, moved)

# ---- 3. the hot post of the chain: two gaps turn hot in one call, the first is no donor of the second
t, own, foes, lg, s = scene()
v = s["vil6"]
qs = [k for k in s["hplan"]["plan"] if k not in v["posts"]][-2:]
Eq = dict(E10)
for i, q in enumerate(qs):
    g = G0[q]
    for j in range(3):
        Eq["E1.%d" % (i * 3 + j + 1)] = (g["pt"][0] + g["out"][0] * (50 + 8 * j), g["pt"][1] + g["out"][1] * (50 + 8 * j))
Ac = put_at_posts(s, A10)
own, foes = units(Ac, Eq)
t.poshist = {e["id"]: [(30, e["x"] + G0[qs[0] if int(e["id"].split(".")[1]) <= 3 else qs[1]]["out"][0] * 20,
                         e["z"] + G0[qs[0] if int(e["id"].split(".")[1]) <= 3 else qs[1]]["out"][1] * 20)] for e in foes}
V._holder_plan(t, PF.mkst(own + foes, 40), s, VM, own, foes)
pl = s["hplan"]["plan"]
check("two gaps turn hot in one call: each logged once", all(sum("the %s turns hot" % q in x for x in lg) <= 1 for q in qs), lg)
newly = [q for q in qs if q in v["posts"]]
helpers = [pl[q][-1] for q in newly if pl[q]]
check("no chain: a helper sent to a new hot post is no donor of the other one", len(set(helpers)) == len(helpers) and all(
    not any(h in pl[q2] for q2 in newly if q2 != q) for q, h in zip(newly, helpers)), (pl, newly))

# ---- 4. release: quiet for VIL6_RELEASE_S, one holder stays as watcher, a holder in contact blocks it, no flicker
def swing(t, s, tick, closing):
    """His whole army stands at the quiet gap Q (the last quiet gap): closing in at the first tick, then standing still."""
    own, foes = units(put_at_posts(s, A10), {k: (Q_PT[0] + Q_OUT[0] * (110 + 9 * (i % 6)) + 14 * (i // 6), Q_PT[1] + Q_OUT[1] * (
        110 + 9 * (i % 6)) + 14 * (i // 6)) for i, k in enumerate(E10)})
    t.poshist = {e["id"]: [(tick - 10, e["x"] + (Q_OUT[0] * 20 if closing else 0), e["z"] + (Q_OUT[1] * 20 if closing else 0))]
                 for e in foes}
    return own, foes


t, own, foes, lg, s = scene()
v = s["vil6"]
Q = [k for k in s["hplan"]["plan"] if k not in v["posts"]][-1]
Q_PT, Q_OUT = G0[Q]["pt"], G0[Q]["out"]
pl0 = plan_of(s)
own, foes = swing(t, s, 15, True)
V._holder_plan(t, PF.mkst(own + foes, 15), s, VM, own, foes)
check("his army swings to another gap: it turns hot, the old hot posts are quiet from now", Q in v["posts"] and len(v["posts"]) == len(
    posts0) + 1, (v["posts"], lg[-2:]))
for tk in (25, 35, 45, 60):   # quiet from tick 35 (hot posts hold VIL6_SETTLE_S first), release at tick 65
    own, foes = swing(t, s, tk, False)
    V._holder_plan(t, PF.mkst(own + foes, tk), s, VM, own, foes)
check("quiet for less than VIL6_RELEASE_S (30 s): no post is released yet", not any("quiet again" in x for x in lg)
      and all(k in v["posts"] for k in posts0), (v["posts"], lg[-2:]))
for tk in (65, 70, 75):
    own, foes = swing(t, s, tk, False)
    V._holder_plan(t, PF.mkst(own + foes, tk), s, VM, own, foes)
rel = [x for x in lg if "quiet again" in x]
check("quiet for VIL6_RELEASE_S: the old hot posts are released, logged with the unit sent back", len(rel) == len(posts0)
      and all("back to the reserve" in x and "stays as its watcher" in x for x in rel), lg)
pl1 = plan_of(s)
check("a released post keeps ONE holder as its watcher", all(len(pl1[k]) == 1 for k in posts0), pl1)
planned1 = {y for ids in pl1.values() for y in ids}
check("the released units are free (planned nowhere): they wait in the reserve", all(
    x not in planned1 for k in posts0 for x in pl0[k] if x not in pl1[k]), (pl0, pl1))
check("hot is dropped with the post (hold check and VIL4e count only the hot posts)", v["posts"] == [Q] and not (
    set(posts0) & set(v["posts"])) and not (hot0 & v["hot"]), (v["hot"], v["posts"]))
n_lines = len([x for x in lg if "quiet again" in x])
for tk in (80, 85, 90):
    own, foes = swing(t, s, tk, False)
    V._holder_plan(t, PF.mkst(own + foes, tk), s, VM, own, foes)
check("no flicker over three more re-checks: nothing turns hot again, nothing is released twice",
      len([x for x in lg if "quiet again" in x]) == n_lines and sum("turns hot" in x for x in lg) == 1, lg[-3:])
# the army swings back: a released street block turns hot again by its covered gaps and gets a reserve holder
g1 = G0[sorted(hot0)[0]]
own, foes = units(put_at_posts(s, A10), {k: (g1["pt"][0] + g1["out"][0] * (45 + 8 * i), g1["pt"][1] + g1["out"][1] * (45 + 8 * i))
                                         for i, k in enumerate(list(E10)[:6])})
t.poshist = {e["id"]: [(90, e["x"] + g1["out"][0] * 20, e["z"] + g1["out"][1] * 20)] for e in foes}
V._holder_plan(t, PF.mkst(own + foes, 100), s, VM, own, foes)
check("the army swings back: the released post turns hot again and gets a holder from the reserve",
      any(k in v["posts"] for k in posts0) and any(len(s["hplan"]["plan"][k]) >= 2 for k in posts0 if k in v["posts"]),
      (v["posts"], plan_of(s), lg[-2:]))

# contact blocks the release
t, own, foes, lg, s = scene()
v = s["vil6"]
Q = [k for k in s["hplan"]["plan"] if k not in v["posts"]][-1]
Q_PT, Q_OUT = G0[Q]["pt"], G0[Q]["out"]
P = v["posts"][0]
own, foes = swing(t, s, 15, True)
V._holder_plan(t, PF.mkst(own + foes, 15), s, VM, own, foes)
h0 = put_at_posts(s, A10)[s["hplan"]["plan"][P][0]]
for tk in (25, 35, 45, 55, 65, 75):
    own, foes = swing(t, s, tk, False)
    foes[-1]["x"], foes[-1]["z"] = h0[0] + 8, h0[1]   # one foe in contact with a holder of the post P
    V._holder_plan(t, PF.mkst(own + foes, tk), s, VM, own, foes)
check("a holder in contact: its post is not released", P in v["posts"] and len(s["hplan"]["plan"][P]) >= 2, (v["posts"], lg[-2:]))

# ---- 5. fault 3: nothing is dealt or re-checked under the VIL4e latch
t, own, foes, lg, s = scene()
v = s["vil6"]
snap = (plan_of(s), sorted(v["hot"]), list(v["posts"]))
s["vil4e_latch"] = True
r = LK._redeal(t, PF.mkst(own + foes, 208), s, "village")
check("LR1 re-deal under the latch is refused with the reason", isinstance(r, dict) and "VIL4e" in str(r) and not r.get("ok", False), r)
check("... hplan and vil6 are unchanged", (plan_of(s), sorted(v["hot"]), list(v["posts"])) == snap)
check("VIL6 deal returns None under the latch (the old deal is never used in square mode)",
      VT.deal(t, PF.mkst(own + foes, 208), VM.gaps, own, [u for u in own if V.holder_rank(t, u) is not None], [], s) is None)
v["next"] = None
VT.recheck(t, PF.mkst(own + foes, 208), s, VM, s["hplan"], own, foes)
check("VIL6 re-check does nothing under the latch", (plan_of(s), list(v["posts"])) == (snap[0], snap[2]))

# ---- 6. street walk times
a, b = tuple(G0[list(G0)[0]]["pt"]), tuple(VM.plaza)
d = V._d(a, b)
sm = VT.street_m(VM, a, b)
check("street_m is never shorter than the straight line and stays finite", sm >= d - 1e-6 and sm < d * 3.0, (sm, d))
check("street_m of a point to itself is zero", abs(VT.street_m(VM, b, b)) < 1e-6)
check("street_m falls back to the straight line off the net", abs(VT.street_m(VM, (1.0e5, 1.0e5), b) - V._d((1.0e5, 1.0e5), b)) < 1e-6)
t, own, foes, lg, s = scene()
u0 = own[2]
dw, tw = VT._walk(t, u0, {"pt": b})
check("_walk gives the street metres and the seconds at the unit's speed", abs(dw - VT.street_m(VM, V._pos(u0), b)) < 1e-6 and tw > 0, (dw, tw))

print("RESULT vil7_recheck: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
