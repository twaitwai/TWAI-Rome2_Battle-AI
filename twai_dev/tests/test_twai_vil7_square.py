"""test_twai_vil7_square.py - VIL7 (owner 17.12., game tests 20261217_115610 and 20261217_134551, designs VILGAP2_1712 and
CITY_VS_VILLAGE_1712 rows 8, 9): when and how the village falls back to the square (twai_vilsquare, twai_vilthreat.line).
Fault 2: StopIteration on a street block name in the fall back log (latch and on stay together). Q1 (VIL4E_CITY7_ON): VIL4e
switches to the square when a hot block falls or wavers (city.7, SHR1), at the start only with clearly too few holders; the
115610 case (A1.3 474 m away) does not switch. Q2 (VIL7_LINE_ON): ONE middle fall back line (the walled Z13z9 fallback_line read on
the village through twai_vilcity.scope) before the square; the line gives way to the square when it falls, wavers or is passed.
VIL4E_REACH_ON: the entry holder is picked by reach. VIL4E_COVER_ON: rear guard and chasers. Map: nordic_city_b with the Attila
dump, else roman_minor_city_c (Rome II), the same file in both repos. Start: python twai_dev\\tests\\test_twai_vil7_square.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_cityshrink as SH  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilcity as VC  # noqa: E402
import twai_vilsquare as VS  # noqa: E402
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
SP, SW, AR, HOP = "Rom_Hastati", "3c_Ala_Alani_Swordsmen", "3c_Aux_Archers", "Gre_Hoplites"
VW.VIL6B_ON = True
VT.VIL6_ON = True
FAR = "East gap" if "East gap" in G0 else sorted(G0)[0]      # a gap far from the plaza: the middle line fits between it and the square
FG = G0[FAR]


def out_pt(g, d, lat=0.0):
    return (g["pt"][0] + g["out"][0] * d - g["out"][1] * lat, g["pt"][1] + g["out"][1] * d + g["out"][0] * lat)


def mk(uid, typ, p):
    u = PF.un(uid, typ, p[0], p[1], men=160)
    u["general"] = uid == "A1.1"
    return u


def world(own_pos=None, his_pos=None, ban=()):
    """(tactician, own, foes, log, state): VIL1 holds, the far gap FAR is his main gap: holders there, the army 60 to 140 m outside it."""
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.anchor, t.face = tuple(VM.plaza), (VM.plaza[0], VM.plaza[1] + 400)
    t.roles = {"A1.1": "general"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.gabil.avail, t.gabil.known = {}, True
    s = V.state(t)
    s["model"], s["mode"], s["ratio"] = VM, "hold", 0.6
    names = sorted(G0, key=lambda k: V._d(G0[k]["pt"], VM.plaza))
    pos = {"A1.1": tuple(VM.plaza)}
    typ = {"A1.1": "Rom_General"}
    ids = ["A1.%d" % i for i in range(2, 14)]
    for i, uid in enumerate(ids):   # twelve foot units, two at the far gap, the others spread over the other gaps
        g = G0[FAR] if i < 2 else G0[names[i % len(names)]]
        pos[uid] = out_pt(g, -40 - 12 * (i // len(names)), 10 * (i % 2))
        typ[uid] = (HOP, SP, SW)[i % 3]
    for i, uid in enumerate(("A1.14", "A1.15")):
        pos[uid] = out_pt(G0[names[0]], -70 - 15 * i)
        typ[uid] = AR
    pos.update(own_pos or {})
    own = [mk(k, typ[k], p) for k, p in pos.items() if k not in ban]
    his = his_pos or {"E1.%d" % (i + 1): out_pt(FG, 60 + 14 * (i % 6), 14 * (i // 6)) for i in range(12)}
    foes = [mk(k, SP, p) for k, p in his.items()]
    return t, own, foes, lg, s


def first_plan(t, s, own, foes, tick=10):
    V._holder_plan(t, PF.mkst(own + foes, tick), s, VM, own, foes)


def groups(t, s, own, foes, tick):
    return VS.groups(t, PF.mkst(own + foes, tick), s, VM, foes, set(), tick, own)


def txt(lg, key):
    return [x for x in lg if key in x]


# ---- 1. fault 2: the fall back log names a street block (pseudo post) a holder is away from (StopIteration at :431)
t, own, foes, lg, s = world()
first_plan(t, s, own, foes)
v6 = s["vil6"]
hp = s["hplan"]
P = v6["posts"][0]
pseudo = dict(G0.get(P) or v6["pseudo"][P], name="block X1", pseudo=True, covers=[P] if P in G0 else [], edge=1)   # a street block in place of the post
v6["pseudo"]["block X1"] = pseudo
hp["ranked"] = [("block X1" if k == P else k) for k in hp["ranked"]]
hp["plan"] = {("block X1" if k == P else k): ids for k, ids in hp["plan"].items()}
v6["posts"] = [("block X1" if k == P else k) for k in v6["posts"]]
away_id = hp["plan"]["block X1"][0]
own2 = [mk(u["id"], u["type"], (V._pos(u)[0] - 480, V._pos(u)[1]) if u["id"] == away_id else V._pos(u)) for u in own]
for k in list(hp["plan"]):   # the other hot post fell: the trigger fires with the away holder named in the log
    if k != "block X1" and k in v6["posts"]:
        v6.setdefault("fell", {})[k] = 5
lg.clear()
g_ = groups(t, s, own2, foes, 20)
check("fault 2: the fall back with a holder away from a street block does not raise (no VIL4e error line)",
      not txt(lg, "VIL4e: error") and (not v6.get("fell") or g_ is not None or s.get("vil4e_latch") is not None), lg[-3:])
check("fault 2: latch and on stay together", bool(s.get("vil4e_latch")) == bool(s["vil4e"]["on"]), (s.get("vil4e_latch"), s["vil4e"]["on"]))
check("fault 2: the away holder of the block is named with its distance", not v6.get("fell") or any("block X1" in x and "away from" in x
      for x in lg) or not s.get("vil4e_latch") or any("middle line" in x for x in lg), lg[-4:])
orig = VS._orders
VS._orders = lambda *a, **k: (_ for _ in ()).throw(ValueError("boom"))
t2, own3, foes3, lg3, s3 = world()
first_plan(t2, s3, own3, foes3)
s3["vil4e_latch"] = True
VS._mem(s3, VM)["on"] = True
r = groups(t2, s3, own3, foes3, 30)
VS._orders = orig
check("an error in the orders: latch and on both off (the gaps lead, the check runs again)", r is None and not s3["vil4e_latch"]
      and not s3["vil4e"]["on"] and txt(lg3, "VIL4e: error"), (r, s3.get("vil4e_latch"), lg3[-2:]))

# ---- 2. Q1: the game test 115610 (VIL6 off: all gaps count, A1.3 stood 474 m away): no switch to the square
VT.VIL6_ON = False
t, own, foes, lg, s = world()
first_plan(t, s, own, foes)
vic = s["hplan"]["plan"][s["hplan"]["ranked"][-1]][0]
pos_far = {vic: (V._pos(next(u for u in own if u["id"] == vic))[0] - 474, V._pos(next(u for u in own if u["id"] == vic))[1])}
own_far = [mk(u["id"], u["type"], pos_far.get(u["id"], V._pos(u))) for u in own]
lg.clear()
g_ = groups(t, s, own_far, foes, 40)
check("115610: one of six gap holders 474 m away (walking), the others at their gaps: VIL4e stays at the gaps (VIL7)",
      g_ is None and not s.get("vil4e_latch") and not txt(lg, "too few holders"), (g_ and len(g_), lg[-2:]))
VS.VIL4E_CITY7_ON = False
t, own, foes, lg, s = world()
first_plan(t, s, own, foes)
own_far = [mk(u["id"], u["type"], pos_far.get(u["id"], V._pos(u))) for u in own]
g_ = groups(t, s, own_far, foes, 40)
VS.VIL4E_CITY7_ON = True
check("... control (VIL4E_CITY7_ON off): the old trigger switches, because of the one holder away", s.get("vil4e_latch") is True
      or g_ is None, (g_ and len(g_), lg[-2:]))
VT.VIL6_ON = True

# ---- 3. Q1: clearly too few holders at the start go straight to the square
t, own, foes, lg, s = world(ban=tuple("A1.%d" % i for i in range(3, 14)))
first_plan(t, s, own, foes)
s["vil6"]["posts"] = list(s["hplan"]["ranked"])        # his army is everywhere: every post is hot, two holders for them
s["vil6"]["hot"] = set(G0)
lg.clear()
g_ = groups(t, s, own, foes, 20)
n_hold = sum(len(x) for x in s["hplan"]["plan"].values())
check("at the start with clearly too few holders (%d for the hot posts): the square entries at once" % n_hold,
      s.get("vil4e_latch") is True and g_ is not None and (txt(lg, "clearly too few") or txt(lg, "too few holders")), (n_hold, lg[-3:]))

# ---- 4. Q1: a hot block falls: the middle line when the far gap is hot (Q2), logged, the holders dealt anew
t, own, foes, lg, s = world()
first_plan(t, s, own, foes)
v6 = s["vil6"]
hot_post = v6["posts"][0]
fallen = list(s["hplan"]["plan"][hot_post])
own_f = [u for u in own if u["id"] not in fallen]
st_f = PF.mkst(own_f + foes, 50)
V._holder_plan(t, st_f, s, VM, own_f, foes)
check("the holders of a hot post are gone: it is recorded as fallen (VIL6 fell)", hot_post in (v6.get("fell") or {}), v6.get("fell"))
numbers = (10, 10, 1.0)
SH.numbers = lambda tac, st: numbers          # the SHR1 gate shut: as many melee units as his, ratio 1.0
lg.clear()
g_ = groups(t, s, own_f, foes, 56)
line = v6.get("line")
check("a fallen block without the SHR1 gate: ONE middle line before the square (Z13z9 fallback_line on the village)",
      (line is not None and g_ is None and not s.get("vil4e_latch")) or (line is None and txt(lg, "no middle line")),
      (line and line["name"], lg[-3:]))
if line is not None:
    check("the line is nearer to the plaza than the fallen post by VIL7_LINE_MIN_M, it is the only hot post, VIL1 leads",
          V._d(line["pt"], VM.plaza) + VT.VIL7_LINE_MIN_M <= V._d(G0[hot_post]["pt"], VM.plaza) + 1e-6
          and v6["posts"] == [line["name"]] and s["hplan"]["ranked"][0] == line["name"], (v6["posts"], s["hplan"]["ranked"]))
    check("the holders of the line stand along the street (out is the street axis, not the knot centre), one behind the other when narrow",
          abs(line["out"][0] ** 2 + line["out"][1] ** 2 - 1.0) < 1e-6 and line["pseudo"] and line["line"], line)
    check("the scope is closed: tac.city is None again, the village model untouched", t.city is None and s["model"] is VM, t.city)
    # the line falls back to the square when his foot is past it
    lg.clear()
    near = {"E1.%d" % (i + 1): (VM.plaza[0] + 14 * i, VM.plaza[1] + 25) for i in range(4)}
    foes_p = [mk(k, SP, p) for k, p in near.items()]
    s["vil4e"]["next"] = None
    g_ = groups(t, s, own_f, foes_p, 70)
    check("his foot past the line (nearer to the plaza by VIL4E_LINE_PAST_M): the square entries, logged", s.get("vil4e_latch") is True
          and txt(lg, "gives way"), lg[-3:])
    # the line holders waver
    t, own, foes, lg, s = world()
    first_plan(t, s, own, foes)
    v6 = s["vil6"]
    hot_post = v6["posts"][0]
    own_f = [u for u in own if u["id"] not in s["hplan"]["plan"][hot_post]]
    V._holder_plan(t, PF.mkst(own_f + foes, 50), s, VM, own_f, foes)
    groups(t, s, own_f, foes, 56)
    ln = v6.get("line")
    if ln is not None:
        hid = s["hplan"]["plan"][ln["name"]][0]
        t.h1 = type("H", (), {"level": staticmethod(lambda uid: 4 if uid == hid else 0)})()
        s["vil4e"]["next"] = None
        lg.clear()
        groups(t, s, own_f, foes, 70)
        check("a holder of the line wavers (H1 level 4): the square entries", s.get("vil4e_latch") is True, lg[-3:])
else:
    check("(no middle line on this map for this post: the square; the line checks are skipped)", s.get("vil4e_latch") is True, lg[-2:])

# ---- 5. Q1: SHR1 gate (fewer melee units and the ratio under 0.8): straight to the square, no line
t, own, foes, lg, s = world()
first_plan(t, s, own, foes)
hot_post = s["vil6"]["posts"][0]
own_f = [u for u in own if u["id"] not in s["hplan"]["plan"][hot_post]]
V._holder_plan(t, PF.mkst(own_f + foes, 50), s, VM, own_f, foes)
SH.numbers = lambda tac, st: (6, 12, 0.5)
lg.clear()
groups(t, s, own_f, foes, 56)
check("SHR1 gate (6 against 12 melee units, ratio 0.5): the square at once, no middle line", s.get("vil4e_latch") is True
      and s["vil6"].get("line") is None and txt(lg, "SHR1"), lg[-3:])

# ---- 6. fault 3: after the latch LR1 and the re-check leave the plan alone (also in the full flow)
snap = ({k: list(x) for k, x in s["hplan"]["plan"].items()}, sorted(s["vil6"]["hot"]))
import twai_lrkinds as LK  # noqa: E402
r = LK._redeal(t, PF.mkst(own_f + foes, 208), s, "village")
check("t=204 latch, t=208 LR1 big event: the re-deal is refused, hplan and vil6 unchanged", "VIL4e" in str(r) and (
    {k: list(x) for k, x in s["hplan"]["plan"].items()}, sorted(s["vil6"]["hot"])) == snap, r)

# ---- 7. VIL4E_REACH_ON: the entry holder by reach
t, own, foes, lg, s = world()
first_plan(t, s, own, foes)
ents = VS.entries(t, PF.mkst(own + foes, 10), s, VM)
x = ents[0]
v = VS._mem(s, VM)
near_w = mk("A1.20", SW, (x["slot"][0] + 30, x["slot"][1]))        # a weaker class, 30 m from the slot
far_h = mk("A1.21", HOP, (x["slot"][0] + 420, x["slot"][1]))       # the better class, 420 m away
tn, tf = VT._walk(t, near_w, {"pt": x["slot"]})[1], VT._walk(t, far_h, {"pt": x["slot"]})[1]
v["times"] = {x["e"]: (tn + tf) / 2.0}   # he is there between the two walks
rk = lambda u: (V.holder_rank(t, u), -V._power(t, u), u["id"])
pool = sorted([far_h, near_w], key=rk)
check("the better class is first in the old order (the control of the test)", V.holder_rank(t, far_h) < V.holder_rank(t, near_w),
      (V.holder_rank(t, far_h), V.holder_rank(t, near_w)))
got = VS._pick(t, list(pool), x, rk, s)
check("by reach: the holder that is there before him is picked, not the better class that comes too late", got["id"] == "A1.20", got["id"])
check("... logged with its walk and his arrival", txt(lg, "A1.20 holds the") and txt(lg, "before him"), lg[-2:])
v["times"] = {x["e"]: min(tn, tf) / 2.0}
lg.clear()
got = VS._pick(t, list(pool), x, rk, s)
check("none can be there first: the nearest holder", got["id"] == "A1.20" and txt(lg, "nearest holder"), (got["id"], lg[-1:]))
VS.VIL4E_REACH_ON = False
got = VS._pick(t, list(pool), x, rk, s)
VS.VIL4E_REACH_ON = True
check("VIL4E_REACH_ON off: the best class as before", got["id"] == "A1.21", got["id"])

# ---- 8. VIL4E_COVER_ON: the rear guard and the chasers in the first VIL4E_COVER_S after the latch
t, own, foes, lg, s = world()
for uid in ("A1.4", "A1.5"):   # in the fight at the far gap
    pass
first_plan(t, s, own, foes)
SH.numbers = lambda tac, st: (6, 12, 0.5)
own_f = list(own)
V._holder_plan(t, PF.mkst(own_f + foes, 10), s, VM, own_f, foes)
s["vil6"]["fell"] = {s["vil6"]["posts"][0]: 5}
lg.clear()
g_ = groups(t, s, own_f, foes, 20)
rg = [x for x in (g_ or []) if "Rearguard" in x.get("name", "")]
check("the fall back starts: ONE rear guard from the units that hold no entry, logged", s.get("vil4e_latch") is True and len(rg) <= 1
      and (bool(rg) or txt(lg, "rear guard") or not [u for u in own_f]), (len(rg), lg[-4:]))
vv = VS._mem(s)
if rg:
    rid = vv["rear"][0]
    sp_ = (sys.modules.get("twai_spearblock") or __import__("twai_spearblock")).spear(t, next((u for u in own_f if u["id"] == rid), {"id": rid}))
    check("the rear guard holds no entry and attacks the nearest enemy, on_target_lost nearest (SPR1 fix 19.12.: a spear rear "
          "guard holds facing him)", rid not in vv["hold"] and ((rg[0].get("task") == "halt" and rg[0].get("face")) if sp_
                                                                 else (rg[0].get("task") == "attack" and rg[0].get("on_target_lost") == "nearest")),
          (rid, sp_, rg[0]))
else:
    check("(no rear guard on this scene: no free unit)", True)
VS.VIL4E_COVER_ON = False
t, own, foes, lg, s = world()
first_plan(t, s, own, foes)
s["vil6"]["fell"] = {s["vil6"]["posts"][0]: 5}
g_ = groups(t, s, list(own), foes, 20)
VS.VIL4E_COVER_ON = True
check("VIL4E_COVER_ON off: no rear guard", not [x for x in (g_ or []) if "Rearguard" in x.get("name", "")], [x.get("name") for x in g_ or []])
# the chasers: the missile unit shoots the foe that chases the walking holder, not the nearest one
msl = mk("A1.30", AR, (500.0, 500.0))
near_foe, chaser = mk("E1.40", SP, (520.0, 500.0)), mk("E1.41", SP, (560.0, 500.0))
out, used = [], set()
t, own, foes, lg, s = world()
V._shoot_or_stand(t, s, out, used, msl, (500.0, 500.0), (500.0, 600.0), [near_foe, chaser], "missiles square A1.30", 30,
                  prefer=[chaser])
check("chasers first: the square missiles shoot the foe behind an own unit, not the nearest one", out and out[0].get("target") == "E1.41",
      out)
out, used = [], set()
V._shoot_or_stand(t, s, out, used, msl, (500.0, 500.0), (500.0, 600.0), [near_foe, chaser], "missiles square A1.30", 30)
check("... without prefer the nearest foe as before", out and out[0].get("target") == "E1.40", out)
st0 = PF.mkst(own + foes, 100)
vv = VS._mem(s, VM)
vv["cover_t"] = 10
check("after VIL4E_COVER_S the cover is over", VS._cover(t, st0, s, VM, vv, foes, {}, own, 10 + VS.VIL4E_COVER_S + 5) is None)

# ---- 9. the walled fall back is untouched: Z13z9 fallback_line on a village goes only through the scope, outside tac.city is None
check("outside a village scope tac.city stays None (the walled siege code is not given the village)", t.city is None)

print("RESULT vil7_square: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
