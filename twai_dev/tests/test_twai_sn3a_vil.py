"""test_twai_sn3a_vil.py - SN3a/SN5a/CMD5 repair (design VILHIGH_1712 proposal 2, owner answers 17.12., game test 20261217_134551):
riders through the street net of a village defence. (a) own missile units on a street or ramp are no plug for own riders
(SC_VIL_MISSILE_PASS_ON, twai_streetcav.own_plugs), only melee holders; a free enemy spear within SC_MOUTH_M still closes the
street. (b) no lurk knot and no VIL1 rider slot behind the own melee holders (CD_VIL_LURK_ON, twai_cavdefence.plugged_nodes,
rider_slot, safe_knot); the general is not a rider. (c) the "no route" reason names the own plug or the behind rule.
(d) one owner for the rider: SU1 does not lend a rider against a target SN5a gate C blocks (CMD5_GATEC_ON, twai_cmdhelp.gatec).
Map: nordic_city_b (Attila, plateau with the ramps S19, S46, S21) else roman_minor_city_c; the generic street scene picks a
narrow street that is the only short way to the fight on either map. Start: python twai_dev\\tests\\test_twai_sn3a_vil.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_cavdefence as CD  # noqa: E402
import twai_cmdhelp as CMDH  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_streetcav as SC  # noqa: E402
import twai_streets as STR  # noqa: E402
import twai_support as SU  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilcity as VC  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


NORDIC = any(x[0].endswith("nordic_city_b") for x in V.minor_maps(PF.KARTEN))
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("nordic_city_b" if NORDIC else "roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
AR, SK, SP, HO, RI, SW = "3c_Aux_Archers", "3c_Cel_Celtic_Skirmishers", "Rom_Hastati", "Gre_Hoplites", "Rom_Equites", "3c_Ala_Alani_Swordsmen"
d = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])   # noqa: E731
DIG = []


def world():
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.anchor, t.face = tuple(VM.plaza), (VM.plaza[0], VM.plaza[1] + 400)
    t.roles = {"A1.1": "general"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.gabil.avail, t.gabil.known = {}, True
    s = V.state(t)
    s["model"], s["mode"], s["ratio"] = VM, "hold", 0.6
    return t, s, lg


def mk(uid, typ, p, men=150):
    return PF.un(uid, typ, p[0], p[1], men=men)


def mid(e):
    ln = e["line"]
    return ln[len(ln) // 2] if len(ln) > 2 else ((ln[0][0] + ln[-1][0]) / 2.0, (ln[0][1] + ln[-1][1]) / 2.0)


EDGES = {e["id"]: e for e in STR.edges(VM)}
# ---- the generic street: a narrow street E inside the village that is the only short way from a dead end (the rider's side, like
# the plateau of nordic_city_b) to the fight: with a holder on it the rider's knots are plugged, the fight's side is not
def _trial(e, x, y):
    cx, cy = VM.nodes[x]["c"], VM.nodes[y]["c"]
    ln = e["line"]
    mp = ln[len(ln) // 2] if len(ln) > 2 else ((ln[0][0] + ln[-1][0]) / 2.0, (ln[0][1] + ln[-1][1]) / 2.0)
    k = d(cx, cy) or 1.0
    tg = (cy[0] + 12.0 * (cy[0] - cx[0]) / k, cy[1] + 12.0 * (cy[1] - cx[1]) / k)
    ring = [(tg[0] + 28.0 * math.cos(math.radians(a)), tg[1] + 28.0 * math.sin(math.radians(a))) for a in range(0, 360, 20)]
    free = [q for q in ring if all(STR.edge_dist(x_, q) > max(8.0, (x_.get("width") or 0.0) / 2.0) + 2.0 for x_ in STR.edges(VM))]
    pin = free[0] if free else None   # the pinning own unit stands within 30 m of the enemy but on no street (no plug of its own)
    if pin is None or any(VM.is_inside(q[0], q[1]) is not True for q in (cx, cy, mp, tg, pin)):
        return None
    t, s, _l = world()
    st = PF.mkst([mk("A1.13", RI, cx, 110), mk("E1.4", SW, tg), mk("A1.3", HO, pin), mk("A1.12", HO, mp, 120)], 160)
    with VC.scope(t, True, st):
        pl = CD.plugged_nodes(t, st, t.city, CD.enemies(st))
    return (len(pl), mp, tg, pin) if x in pl and y not in pl and 0 < len(pl) <= 0.4 * len(VM.nodes) else None


cand = []
for e in STR.edges(VM):
    if e.get("kind") != "street" or (e.get("width") or 99) >= SC.SC_OWN_BLOCK_W or e["len"] < 40.0:
        continue
    for x, y in ((e["a"], e["b"]), (e["b"], e["a"])):
        r = _trial(e, x, y)
        if r is not None:
            cand.append((e["len"], e["id"], x, y))
LEN, EID, NA, NB = max(cand)
E = EDGES[EID]
EN = SC.ename(E)
pa, pb = tuple(VM.nodes[NA]["c"]), tuple(VM.nodes[NB]["c"])
_n, MID0, TG, PIN = _trial(E, NA, NB)


def base():
    return [mk("A1.13", RI, pa, 110), mk("E1.4", SW, TG), mk("A1.3", HO, PIN)]


def plan(units, vil=True, tid="E1.4", pin=None):
    t, s, lg = world()
    st = PF.mkst(units, 160)
    u, e = st["by_id"]["A1.13"], st["by_id"][tid]
    p = st["by_id"].get(pin) if pin else None
    if vil:
        with VC.scope(t, True, st):
            bad, mine, extra = SC.closed(t, st, e)
            rt, why = SC.plan_route(t, st, u, e, p)
    else:
        t.city = VM
        bad, mine, extra = SC.closed(t, st, e)
        rt, why = SC.plan_route(t, st, u, e, p)
        t.city = None
    return t, st, bad, mine, rt, why, lg


MID = MID0
# ---- (a) own missiles are no plug in a village
_t, _st, bad0, mine0, rt0, why0, _l = plan(base())
check("the scene: a rider at one knot of the narrow street %s, the enemy at the other (%d m street, no short way round)" % (EN, LEN),
      rt0 is not None and EN in rt0["edges"] and not mine0, (rt0 and rt0["edges"], mine0, why0))
_t, _st, bad1, mine1, rt1, why1, _l = plan(base() + [mk("A1.12", AR, MID, 120)])
_t, _st, bad2, mine2, rt2, why2, _l = plan(base() + [mk("A1.12", SK, MID, 120)])
check("(a) own archers or skirmishers on the street: no plug for the rider, the ride goes through it under the %d m cap" % SC.SC_MAX_EXTRA_M,
      EID not in mine1 and rt1 is not None and EN in rt1["edges"] and rt1["L"] - rt1["direct"] <= SC.SC_MAX_EXTRA_M
      and EID not in mine2 and rt2 is not None and EN in rt2["edges"], (mine1, rt1 and rt1["edges"], why1, mine2, why2))
_t, _st, bad3, mine3, rt3, why3, _l = plan(base() + [mk("A1.12", HO, MID, 120)])
check("(a) a melee holder on the street still plugs it (own foot)", mine3.get(EID) == "own foot" and (rt3 is None or EN not in rt3["edges"]), (mine3, rt3 and rt3["edges"]))
SC.SC_VIL_MISSILE_PASS_ON = False
_t, _st, bad4, mine4, rt4, why4, _l = plan(base() + [mk("A1.12", AR, MID, 120)])
SC.SC_VIL_MISSILE_PASS_ON = True
check("(a) SC_VIL_MISSILE_PASS_ON off: archers plug the street as before (old behaviour)", mine4.get(EID) == "own foot" and (rt4 is None or EN not in rt4["edges"]), (mine4, rt4 and rt4["edges"]))
_t, _st, bad5, mine5, rt5, why5, _l = plan(base() + [mk("A1.12", AR, MID, 120)], vil=False)
check("(a) outside a village (walled siege, no village scope) archers plug the street as before", mine5.get(EID) == "own foot", mine5)

# ---- a free enemy spear within 30 m keeps the street closed (gate ii stays)
def along(e, frac, from_a):
    """The point at the share frac of the street's centre line, counted from the knot from_a."""
    ln = list(e["line"]) if e["a"] == from_a else list(reversed(e["line"]))
    tot = sum(d(ln[i], ln[i + 1]) for i in range(len(ln) - 1))
    x = frac * tot
    for i in range(len(ln) - 1):
        L = d(ln[i], ln[i + 1])
        if x <= L:
            f = x / L if L else 0.0
            return (ln[i][0] + f * (ln[i + 1][0] - ln[i][0]), ln[i][1] + f * (ln[i + 1][1] - ln[i][1]))
        x -= L
    return tuple(ln[-1])


ARCH, spear = along(E, 0.05, NA), mk("E1.6", SP, along(E, 0.85, NA))   # archers at the rider's end, a free spear on the street 30 m or more from them
_t, _st, bad6, mine6, rt6, why6, _l = plan(base() + [mk("A1.12", AR, ARCH, 120), spear])
check("(a) a free enemy spear on the street closes it although only archers stand there (SC_MOUTH_M, owner answer); the reason names it",
      bad6.get(EID) == "free spear" and (rt6 is None or EN not in rt6["edges"]) and (rt6 is not None or ("free spear on %s" % EN) in why6),
      (bad6, rt6 and rt6["edges"], why6))

# ---- (c) the reason names the own plug
_t, _st, bad7, mine7, rt7, why7, _l = plan(base() + [mk("A1.12", HO, MID, 120)])
check("(c) own melee holder on the only short way: the reason names it (own foot on %s)" % EN, rt7 is not None or ("own foot on %s" % EN) in why7, (rt7 and rt7["edges"], why7))
t8, s8, lg8 = world()
for k in range(14):   # SN3a's own log: the rider plans every SC_REPLAN_S s; the pinned enemy must be pinned CA_PIN_S s first
    st8 = PF.mkst(base() + [mk("A1.12", HO, MID, 120)], 160 + k)
    with VC.scope(t8, True, st8):
        try:
            SC._step(t8, st8)
        except Exception as ex:  # noqa: BLE001
            lg8.append("EXC %r" % (ex,))
said = [x for x in lg8 if x.startswith("Street cav: A1.13 no route")]
check("(c) the street cav log line 'no route' of the rider carries the plug (own foot on %s)" % EN, bool(said) and ("own foot on %s" % EN) in said[0], (said, lg8[-3:]))

# ---- (b) lurk place and VIL1 rider slot
t9, s9, lg9 = world()
st9 = PF.mkst(base() + [mk("A1.12", HO, MID, 120)], 160)
en9 = CD.enemies(st9)
with VC.scope(t9, True, st9):
    pl9 = CD.plugged_nodes(t9, st9, t9.city, en9)
    sk9 = CD.safe_knot(t9, st9, st9["by_id"]["A1.13"], en9)
    sl9 = CD.rider_slot(t9, st9, VM, st9["by_id"]["A1.13"], pa)
    CD.CD_VIL_LURK_ON = False
    sk9_off = CD.safe_knot(t9, st9, st9["by_id"]["A1.13"], en9)
    sl9_off = CD.rider_slot(t9, st9, VM, st9["by_id"]["A1.13"], pa)
    CD.CD_VIL_LURK_ON = True
check("(b) the knot behind the own holder (the rider's knot) is plugged: every way down to the fight runs through them", NA in pl9 and NB not in pl9, (sorted(pl9), NA, NB))
check("(b) safe_knot: no lurk knot behind the plug; the old choice (switch off) sat at the rider's own knot",
      sk9[1] not in pl9 and sk9[1] is not None and sk9_off[1] == NA, (sk9, sk9_off, sorted(pl9)))
check("(b) the VIL1 rider slot moves off a waiting point behind the plug, onto an unplugged knot; switch off: the point as it was",
      sl9 != pa and sl9 is not None and sl9_off == pa and any(abs(sl9[0] - n["c"][0]) < 1e-6 and abs(sl9[1] - n["c"][1]) < 1e-6 and i not in pl9
                                                              for i, n in VM.nodes.items()), (sl9, sl9_off))
check("(b) the general is no rider: the village hook asks rider_slot for kind c only (the general's last reserve spot is untouched)",
      'rider_slot(tac, st, m, u, rpt) if kind == "c" else rpt' in open(V.__file__, encoding="utf-8").read().replace("\r\n", "\n"))
t10, s10, _l = world()
st10 = PF.mkst(base() + [mk("A1.12", AR, MID, 120)], 160)
with VC.scope(t10, True, st10):
    pl10 = CD.plugged_nodes(t10, st10, t10.city, CD.enemies(st10))
    sl10 = CD.rider_slot(t10, st10, VM, st10["by_id"]["A1.13"], pa)
check("(b) only archers on the street: no plug, so no change of the waiting point or the lurk knot", not pl10 and sl10 == pa, (sorted(pl10), sl10))
t11, s11, _l = world()
st11 = PF.mkst(base() + [mk("A1.12", HO, MID, 120)], 160)
en11 = CD.enemies(st11)
t11.city = VM
sk11 = CD.safe_knot(t11, st11, st11["by_id"]["A1.13"], en11)
CD.CD_VIL_LURK_ON = False
sk11_off = CD.safe_knot(t11, st11, st11["by_id"]["A1.13"], en11)
CD.CD_VIL_LURK_ON = True
check("(b) walled siege (no village scope): safe_knot is the old choice, whatever the plugs", sk11 == sk11_off, (sk11, sk11_off))
t12, s12, _l = world()
st12 = PF.mkst([mk("A1.13", RI, pa, 110), mk("E1.4", SP, (pa[0] + 400.0, pa[1] + 400.0)), mk("A1.12", HO, MID, 120)], 160)
with VC.scope(t12, True, st12):
    pl12 = CD.plugged_nodes(t12, st12, t12.city, CD.enemies(st12))
check("(b) no fight (no enemy pinned by own foot): nothing is plugged", not pl12, sorted(pl12))

# ---- the Attila scene of the game test 20261217_134551 (rider A1.13 on the plateau, holders on S19 and S46)
if NORDIC:
    n = lambda i: tuple(VM.nodes[i]["c"])   # noqa: E731
    S = lambda i: mid(EDGES[i])   # noqa: E731
    tgt = (200.0, -110.0)
    gb = [mk("A1.13", RI, n(8), 110), mk("E1.4", SP, tgt), mk("A1.3", HO, (tgt[0] + 10.0, tgt[1] - 14.0))]
    _t, _st, bad_g, mine_g, rt_g, why_g, _l = plan(gb + [mk("A1.12", AR, S(19), 120)], pin="A1.3")
    check("game scene (B, t=160): rider A1.13 at n8, archers A1.12 on the NE ramp S19: a ride under the 450 m cap through S19",
          rt_g is not None and "S19" in rt_g["edges"] and rt_g["L"] - rt_g["direct"] <= SC.SC_MAX_EXTRA_M, (rt_g and (rt_g["names"], round(rt_g["L"])), why_g))
    SC.SC_VIL_MISSILE_PASS_ON = False
    _t, _st, _b, mine_o, rt_o, why_o, _l = plan(gb + [mk("A1.12", AR, S(19), 120)], pin="A1.3")
    SC.SC_VIL_MISSILE_PASS_ON = True
    check("game scene: with the switch off the archers plug S19 as before (no ride through S19)", mine_o.get(19) == "own foot" and (rt_o is None or "S19" not in rt_o["edges"]), (mine_o, rt_o and rt_o["edges"]))
    hold = gb + [mk("A1.12", HO, S(19), 120), mk("A1.5", HO, S(46), 120), mk("A1.6", AR, S(21), 120)]
    t_g, st_g, bad_h, mine_h, rt_h, why_h, _l = plan(hold, pin="A1.3")
    check("game scene: holders on S19 and S46 (archers on S21 pass): no ride, and the reason names the own plug on S19", rt_h is None and "own foot on S19" in why_h, (why_h, mine_h))
    with VC.scope(t_g, True, st_g):
        en_g = CD.enemies(st_g)
        pl_g = CD.plugged_nodes(t_g, st_g, t_g.city, en_g)
        sk_g = CD.safe_knot(t_g, st_g, st_g["by_id"]["A1.13"], en_g)
        CD.CD_VIL_LURK_ON = False
        sk_g_off = CD.safe_knot(t_g, st_g, st_g["by_id"]["A1.13"], en_g)
        CD.CD_VIL_LURK_ON = True
    check("game scene: the plateau knots n5, n6, n8, n9 are behind the plugs; the lurk knot is no plateau knot behind them (old: n8)",
          {5, 6, 8, 9} <= pl_g and sk_g[1] not in pl_g and sk_g_off[1] == 8, (sorted(pl_g), sk_g, sk_g_off))
    DIG.append(("game", sorted(pl_g), sk_g[1], rt_g and rt_g["names"], why_h))

# ---- (d) one owner: no loan against a target gate C blocks
t13, s13, lg13 = world()
PZ = VM.plaza
a8, e4, r13, h7 = (PZ[0] + 30.0, PZ[1]), (PZ[0] + 30.0, PZ[1] + 33.0), (PZ[0] - 40.0, PZ[1] + 20.0), (PZ[0] - 30.0, PZ[1] - 10.0)
us = [mk("A1.8", HO, a8), mk("A1.13", RI, r13, 110), mk("A1.7", "Gre_Hoplites", h7), mk("E1.4", SP, e4), mk("E1.2", SP, (a8[0], a8[1] + 12.0))]
st13 = PF.mkst(us, 40)
for u in st13["units"]:
    u["bearing"] = 0.0
rider, free_spear = st13["by_id"]["A1.13"], st13["by_id"]["E1.4"]
why_on = CMDH.gatec(t13, st13, rider, free_spear)
CMDH.CMD5_GATEC_ON = False
why_off = CMDH.gatec(t13, st13, rider, free_spear)
CMDH.CMD5_GATEC_ON = True
check("(d) gatec: gate C blocks the rider against the free enemy spear in the village defence (a reason), switch off: None",
      bool(why_on) and why_off is None, (why_on, why_off))
check("(d) gatec: none for a foot unit, none against enemy cavalry in a village (CD gate rule), none outside a village (field battle)",
      CMDH.gatec(t13, st13, st13["by_id"]["A1.7"], free_spear) is None
      and CMDH.gatec(T.Tactician(PF.DB, log=lambda x: None), st13, rider, free_spear) is None)
su = SU.Support()
t13.su1 = su
su.jobs["A1.13"] = {"spot": "A1.8", "foe": "E1.4", "kind": "flank", "t0": 30, "seen": 30, "rear": False}
foes13 = [x for x in st13["units"] if x["side"] == "E"]
touch13 = {u["id"]: [] for u in st13["units"]}
out13 = []
try:
    su._run_jobs(t13, st13, foes13, set(), touch13, 40, out13)
    err13 = None
except Exception as ex:  # noqa: BLE001
    err13 = repr(ex)
check("(d) a running SU1 job of the rider on the gate C target ends (log SU1: ... gate C), no attack group is written",
      err13 is None and "A1.13" not in su.jobs and not out13 and any("SN5a gate C blocks" in x for x in lg13), (err13, su.jobs, out13, lg13[-2:]))
su.jobs["A1.13"] = {"spot": "A1.8", "foe": "E1.4", "kind": "flank", "t0": 30, "seen": 30, "rear": False}
CMDH.CMD5_GATEC_ON = False
out13b = []
su._run_jobs(t13, st13, foes13, set(), touch13, 40, out13b)
CMDH.CMD5_GATEC_ON = True
check("(d) CMD5_GATEC_ON off: the job stays and the attack group goes out each tick (the old flip)", "A1.13" in su.jobs and len(out13b) == 1, (su.jobs, out13b))
# the pool: SU1 picks another helper
su2 = SU.Support()
t13.su1 = su2
spot = {"u": st13["by_id"]["A1.8"], "env": 1, "fl": [(14.0, free_spear)], "wrap": None, "t_left": 14.0, "foe": free_spear, "U": 1.0, "kind": "flank"}
su2._spots = lambda *a, **k: [spot]
su2._pool = lambda tac, st, foes, own, used, touch, now: [st["by_id"]["A1.13"], st["by_id"]["A1.7"]]
su2._h4_keep = lambda *a, **k: set()
t13.phase = "engage"
try:
    used = set()
    g13 = su2.groups(t13, st13, foes13, used)
    errg = None
except Exception as ex:  # noqa: BLE001
    g13, errg = [], repr(ex)
helpers_on = sorted(g["units"][0] for g in g13)
su3 = SU.Support()
su3._spots, su3._pool, su3._h4_keep = su2._spots, su2._pool, su2._h4_keep
CMDH.CMD5_GATEC_ON = False
g13b = su3.groups(t13, st13, foes13, set())
CMDH.CMD5_GATEC_ON = True
helpers_off = sorted(g["units"][0] for g in g13b)
check("(d) SU1 with the gate on never lends the rider A1.13 against the gate C target (another helper or none); off: A1.13 is a candidate",
      errg is None and "A1.13" not in helpers_on and helpers_off == ["A1.13"], (errg, helpers_on, helpers_off))
churn = 0
last = None
for k in range(10):   # ten ticks, SU1 then the village gate: the rider's order may not flip between attack and lurk
    sx = SU.Support()
    sx._spots, sx._pool, sx._h4_keep = su2._spots, su2._pool, su2._h4_keep
    sx.jobs = {}
    gs = sx.groups(t13, PF.mkst(us, 40 + k), foes13, set())
    now_o = "attack" if any(g["units"][0] == "A1.13" for g in gs) else "none"
    churn += int(last is not None and now_o != last)
    last = now_o
check("(d) ten ticks: no attack order of SU1 on A1.13 against the blocked target (the ARB0b flip of the game test: 4 to 5 orders in 10 s)", last == "none" and churn == 0, (last, churn))
DIG.append(("d", helpers_on, helpers_off))

DIG.append(("generic", EID, NA, NB, round(LEN)))
print("DIGEST %s" % repr(DIG))
print("RESULT sn3a_vil: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
sys.exit(len(fails))
