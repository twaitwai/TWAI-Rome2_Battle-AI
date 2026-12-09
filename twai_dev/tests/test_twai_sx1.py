"""test_twai_sx1.py - SX1 (twai_streetexit.py, rebuild package 22, owner answer A9): rider and general exits in the
streets of a siege. A losing street rider leaves along street knots, back the street it came by (RX1 in streets);
F5T1 row A4b decides whether; no exit point inside a house block; SN3a riders take SN3a's own home ride and SN3a is
unchanged otherwise; the general escapes along the streets (GE1). Field unchanged.
Full Tactician.step on the real city model of greek_port_a (as test_twai_sn3a.py).
Start: python twai_dev\\tests\\test_twai_sx1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import math
import os
import sys

import twai_paths as P
import twai_siege as SG
import twai_streetexit as SX
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json"))
              if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  (no twai_karten or no twai_units.json)")
    sys.exit(0)
import twai_stadt as S  # noqa: E402

DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
FOOT, GEN, CAV, HOP = "Rom_Hastati", "Rom_General", "Rom_Equites", "Gre_Hoplites"
CENTRES = {n: tuple(v["c"]) for n, v in city.nodes.items()}
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, width=20.0, alt=2.4, kind=None, general=None):
    if kind is None:
        r = DB.role_of({"type": typ})
        kind = "cav" if T.is_cav(r) or r == "general" else "inf"
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
            "general": (uid == "A1.1") if general is None else general}


def sto(units, tick, gate_h=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(v) for v in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    if gate_h is not None:
        st["buildings"] = {65: {"health": gate_h, "owner": 1.0}}
    st["by_id"] = {v["id"]: v for v in st["units"]}
    return st


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def knot_of(p, m=5.0):
    """The street knot whose centre is p (orders are rounded to 5 m), else None."""
    n = min(CENTRES, key=lambda k: d(CENTRES[k], p))
    return n if d(CENTRES[n], p) <= m else None


def mine(t, uid):
    return [g for g in t.last_groups or [] if uid in (g.get("units") or [])]


def glog(logs, word="SX1"):
    return [x for x in logs if word in str(x)]


def tactician(logs, ai="defender"):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": ai, "text": "BATTLE TYPE SIEGE"}
    t.city, t.city_ok, t.place_fn = city, True, city.place_of
    return t


# ---------------------------------------------------------------- A. a losing rider in the city (siege defence)
print("--- A. losing rider A1.2 came n19 -> n35 -> n23, fights E1.5 at n23 (siege defence)")
BASE = [un("A1.1", GEN, 180, -150, 40), un("A1.3", FOOT, 82, -213), un("A1.4", FOOT, 100, -200)]
FOE0 = [un("E1.1", GEN, -420, 300, 60), un("E1.2", FOOT, -380, 260)]
WAY = [(1, (43, 12)), (2, (43, 12)), (6, (126, 47)), (10, (139, 118)), (12, (139, 118))]


def scene(on=True, lose=True, extra=(), foe_typ=FOOT, ticks=range(14, 24), moves=None, pre=None):
    """Rider A1.2 walks the trail (WAY), then stands at n23 with E1.5 17 m north; it loses 20 men at tick 13 (lose)."""
    logs = []
    t = tactician(logs)
    old = SX.SX1_ON
    SX.SX1_ON = on
    hist = []
    try:
        for tk, p in list(WAY) + [(k, (139, 118)) for k in ticks]:
            if moves and tk in moves:
                p = moves[tk]
            men = 60 if (lose and tk > 12) else 80
            foes = FOE0 + ([un("E1.5", foe_typ, 139, 135, 80)] if tk >= 10 else [])
            if pre and tk >= 13:
                pre(t)
            t.step(sto(BASE + list(extra) + [un("A1.2", CAV, p[0], p[1], men)] + foes, tk))
            hist.append((tk, [(g["name"], g["task"], tuple(g.get("to") or ()), g.get("target")) for g in mine(t, "A1.2")]))
    finally:
        SX.SX1_ON = old
    return t, logs, hist


ta, la, ha = scene()
first = next(((tk, g) for tk, gs in ha for g in gs if g[0] == "SX1 A1.2"), None)
check("A1 the losing rider leaves back the street it came by: first SX1 order to knot n35 (logged)",
      first is not None and knot_of(first[1][2]) == 35
      and any("A1.2 loses against E1.5" in x and "the street it came by via n35" in x for x in glog(la)),
      (first, glog(la)))
way = ((ta.__dict__.get("_sx1") or {}).get("ep") or {}).get("A1.2", {}).get("way") or []
check("A2 every exit point is a street knot centre, walkable (no house block) and inside the city",
      way and all(knot_of(p, 0.5) is not None and SG.walkable(city, p) and city.is_inside(*p) is True for p in way),
      way)
tb, lb, hb = scene(moves={k: CENTRES[35] for k in range(18, 24)})
last_b = hb[-1][1]
check("A3 one knot per order: at n35 the next order goes on to n19 (the trail further back)",
      last_b and last_b[0][0] == "SX1 A1.2" and knot_of(last_b[0][2]) == 19, hb[-3:])
t0, l0, h0 = scene(on=False)
check("A4 switch off: today's orders (no SX1 order, no SX1 line, no SX1 state)",
      not any(g[0].startswith("SX1") for _tk, gs in h0 for g in gs) and not glog(l0) and "_sx1" not in t0.__dict__,
      (h0[-2:], glog(l0)))
tc, lc, hc = scene(ticks=range(14, 50), moves={k: CENTRES[19] for k in range(30, 50)})
hold = [gs for tk, gs in hc if 30 <= tk <= 40]
after = [gs for tk, gs in hc if tk >= 48]
check("A5 it holds at its last knot until %d s after the start, then the exit ends (old orders)" % 30,
      all(gs and gs[0][0] == "SX1 A1.2" for gs in hold) and after and all(not gs or gs[0][0] != "SX1 A1.2" for gs in after)
      and any("street exit over" in x for x in glog(lc)), (hc[-3:], glog(lc)))
tn, ln, hn = scene(lose=False)
tno, lno, hno = scene(lose=False, on=False)
check("A6 a rider that does not lose keeps today's orders (same as switch off, no SX1 line)",
      hn == hno and not glog(ln), (hn[-2:], hno[-2:], glog(ln)))
BLOCK = [un("E1.6", FOOT, 126, 52, 80)]   # an enemy now stands on the way back (knot n35)


def scene_block(on=True):
    logs = []
    t = tactician(logs)
    old = SX.SX1_ON
    SX.SX1_ON = on
    try:
        for tk, p in list(WAY) + [(k, (139, 118)) for k in range(14, 20)]:
            men = 60 if tk > 12 else 80
            foes = FOE0 + ([un("E1.5", FOOT, 139, 135, 80)] + BLOCK if tk >= 10 else [])
            t.step(sto(BASE + [un("A1.2", CAV, p[0], p[1], men)] + foes, tk))
    finally:
        SX.SX1_ON = old
    return t, logs


tbk, lbk = scene_block()
wbk = ((tbk.__dict__.get("_sx1") or {}).get("ep") or {}).get("A1.2", {})
check("A7 an enemy stands on the way back (n35): another street where no enemy is, every knot free",
      wbk.get("way") and knot_of(wbk["way"][0], 0.5) != 35 and wbk.get("src") in ("street", "least")
      and all(SX.knot_free(city, p, BLOCK + [un("E1.5", FOOT, 139, 135)]) for p in wbk["way"]), (wbk, glog(lbk)))
tr, lr, hr = scene(foe_typ=CAV)
check("A8 F5T1 A4b: against an as fast enemy rider with no own spears near it stays (logged, no SX1 order)",
      not any(g[0].startswith("SX1") for _tk, gs in hr for g in gs)
      and any("A1.2 loses against E1.5 but stays" in x and "no own spears" in x for x in glog(lr)), (hr[-2:], glog(lr)))
SPEARS = [un("A1.5", HOP, 100, 60, 120)]   # own free spears 70 m away on our side of E1.5
ts, ls, hs = scene(foe_typ=CAV, extra=SPEARS)
check("A9 F5T1 A4b: own free spears within %.0f m: out toward them along a street (logged)" % 100.0,
      any(g[0] == "SX1 A1.2" for _tk, gs in hs for g in gs)
      and any("own spears A1.5" in x and "a free street" in x for x in glog(ls)), (hs[-2:], glog(ls)))


def directive(t):
    t.directives = dict(getattr(t, "directives", {}) or {})
    t.directives["A1.2"] = ({"unit": "A1.2", "task": "halt"}, 9999, 13)


tdv, ldv, hdv = scene(pre=directive)
check("A10 a rider under a Claude directive keeps it (no SX1 order)",
      not any(g[0].startswith("SX1") for _tk, gs in hdv for g in gs), hdv[-2:])

# ---------------------------------------------------------------- B. SN3a street cavalry
print("--- B. SN3a street cavalry (Brundisium scene of test_twai_sn3a.py): unchanged unless it loses")
SGEN = un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav")
SRID = un("A1.2", "AOR_9_Campanian_Cav", 85, 37, 47, kind="cav")
SA13, SA16 = un("A1.3", "GAR_Gre_Garrisoned_Hoplites", -85, 90), un("A1.6", "GAR_Gre_Citizen_Militia", -38, 80)
SE14 = un("E1.4", "Rom_Principes_Early_Allied", -71, 84)
SE14["bearing"] = math.degrees(math.atan2(-85 - -71, 90 - 84))


def step_to(u, tg, speed=7.0, stop=0.0):
    dd = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
    if dd > stop + 0.5:
        s = min(speed, dd - stop)
        u["x"] += (tg[0] - u["x"]) / dd * s
        u["z"] += (tg[1] - u["z"]) / dd * s


def sn3a_run(lose=False, n=110):
    """Two tacticians (SX1 on and off) get the same states; the rider follows the orders of the SX1-on one."""
    logs_on, logs_off = [], []
    ton, toff = tactician(logs_on), tactician(logs_off)
    rider = dict(SRID)
    same, phases, home = True, [], None
    old = SX.SX1_ON
    try:
        for tick in range(50, 50 + n):
            if lose and math.hypot(rider["x"] - SE14["x"], rider["z"] - SE14["z"]) <= 25.0:
                rider["men"] = max(10, rider["men"] - 3)   # in melee with E1.4: 3 men a second, E1.4 none
            us = [SGEN, dict(rider), SA13, SA16, SE14]
            SX.SX1_ON = True
            ton.step(sto(us, tick))
            SX.SX1_ON = False
            toff.step(sto(us, tick))
            gon, goff = mine(ton, "A1.2"), mine(toff, "A1.2")
            rec = ((ton.__dict__.get("_streetcav") or {}).get("rec") or {}).get("A1.2")
            phases.append(rec.get("ph") if rec else None)
            if not lose and [(g["name"], g["task"], g.get("to"), g.get("target")) for g in gon] != \
                    [(g["name"], g["task"], g.get("to"), g.get("target")) for g in goff]:
                same = False
            if rec and rec.get("ph") == "home" and home is None:
                home = (tick, rec, gon)
            g = gon[0] if gon else None
            if g and g["task"] == "attack":
                step_to(rider, (SE14["x"], SE14["z"]), stop=15.0)
            elif g and g.get("to"):
                step_to(rider, g["to"])
    finally:
        SX.SX1_ON = old
    return same, phases, home, logs_on


same, ph, _h, lg = sn3a_run()
check("B1 SN3a rider that does not lose: every order the same with SX1 on and off (ride, fight, out)",
      same and "fight" in ph and not glog(lg), (sorted(set(p for p in ph if p)), glog(lg)))
same2, ph2, home2, lg2 = sn3a_run(lose=True)
check("B2 a losing SN3a rider in melee takes SN3a's home ride (route knots reversed) on SX1's exit (logged)",
      home2 is not None and home2[2] and home2[2][0]["name"] == "Street cav A1.2"
      and any("SN3a home ride" in x for x in glog(lg2)), (sorted(set(p for p in ph2 if p)), glog(lg2)))

# ---------------------------------------------------------------- C. the general
print("--- C. the general escapes along the streets (GE1)")


def gen_run(on=True, behind=False):
    logs = []
    t = tactician(logs)
    old, ob = SX.SX1_ON, T.SIEGE_BEHIND_BLOCK
    SX.SX1_ON, T.SIEGE_BEHIND_BLOCK = on, behind
    try:
        base = [un("A1.3", FOOT, 43, 12), un("A1.4", FOOT, 82, -213)]
        for tk in (1, 2, 5):
            t.step(sto(base + [un("A1.1", GEN, 180, -150, 40)] + FOE0, tk))
        for tk in (10, 11):
            t.step(sto(base + [un("A1.1", GEN, 139, 118, 40)] + FOE0 + [un("E1.5", FOOT, 139, 135)], tk))
    finally:
        SX.SX1_ON, T.SIEGE_BEHIND_BLOCK = old, ob
    return t, logs, mine(t, "A1.1")


g1t, g1l, g1 = gen_run()
g0t, g0l, g0 = gen_run(on=False)
p1 = tuple(g1[0]["to"]) if g1 else None
check("C1 'General escapes' goes to a street knot (walkable) instead of a straight point (logged)",
      g1 and g1[0]["name"] == "General escapes" and knot_of(p1) is not None and SG.walkable(city, p1)
      and any("SX1: general A1.1 escapes along the streets" in x for x in glog(g1l)), (g1, glog(g1l)))
p0 = tuple(g0[0]["to"]) if g0 else None
check("C2 switch off: today's straight escape point (no knot)",
      g0 and g0[0]["name"] == "General escapes" and knot_of(p0) is None, g0)
check("C3 the knot lies on the street way toward GE1's point behind own foot A1.3 (nearer to it than he is)",
      p1 and d(p1, (43, 12)) < d((139, 118), (43, 12)) and knot_of(p1) == 35, (p1, knot_of(p1) if p1 else None))
gbt, gbl, gb = gen_run(behind=True)
gbo, gblo, gbo_g = gen_run(on=False, behind=True)
check("C4 with Z13z11f on (today's default) the general keeps 'behind the next street blockade' (same as off)",
      [(g["name"], g.get("to")) for g in gb] == [(g["name"], g.get("to")) for g in gbo_g] and gb, (gb, gbo_g))

# ---------------------------------------------------------------- D. field, siege attack, hooks, errors
print("--- D. field unchanged, siege attack, hooks, never raises")


def field_run(on):
    logs = []
    old = SX.SX1_ON
    SX.SX1_ON = on
    plans = []
    try:
        t = T.Tactician(DB, log=logs.append)
        t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
        t.phase, t.phase_since, t.step_since = "hold", 0, 0
        t.plan = {"intent": "x", "posture": "defend", "anchor": [270.0, 0.0], "face": [-30.0, 0.0]}
        t.anchor, t.face, t.front_ref = (270.0, 0.0), (-30.0, 0.0), None
        t.roles = {"A1.1": "general", "A1.2": "hammer_left", "A1.3": "line1"}
        t.notes, t.tick = {}, 10
        for k in range(6):
            us = [un("A1.1", GEN, 340, 0, 40), un("A1.2", CAV, 100, 0, 80 - 6 * k), un("A1.3", FOOT, 270, 30),
                  un("E1.1", GEN, -510, 0, 40), un("E1.2", FOOT, 100, 17)]
            st = {"tick": 10 + k, "units": [dict(v) for v in us], "buildings": {}, "phase": "battle"}
            st["by_id"] = {v["id"]: v for v in st["units"]}
            t.init_men = {v["id"]: 80 for v in us}
            plans.append(t.step(st, {})[0])
    finally:
        SX.SX1_ON = old
    return t, logs, plans


fa, fla, pa = field_run(True)
fb, flb, pb = field_run(False)
check("D1 field: same plans with SX1 on and off, no SX1 state or line (a losing rider in the field)",
      pa == pb and "_sx1" not in fa.__dict__ and not glog(fla), glog(fla))
ARM = [un("A1.1", GEN, -423, 338, 48)] + [un("A1.%d" % i, FOOT, -410 - 3 * i, 278 - 30 * i, 144, 30.0) for i in (2, 3)]
AFOE = [un("E1.1", GEN, 300, 0, 60), un("E1.2", FOOT, 330, 20)]


def att_run(inside=True):
    logs = []
    t = tactician(logs, "attacker")
    old = SX.SX1_ON
    SX.SX1_ON = True
    try:
        t.step(sto(ARM + AFOE, 1, 0.0))
        t.siege_attack.phase, t.siege_attack.phase_t = "city", 1
        track = [(2, (-71, 84)), (4, (-71, 84)), (8, (43, 12))] if inside else [(2, (-250, 40)), (8, (-250, 40))]
        for tk, p in track + [(k, track[-1][1]) for k in range(10, 18)]:
            men = 60 if tk > 11 else 80
            foes = AFOE + ([un("E1.5", FOOT, p[0] + 17, p[1], 80)] if tk >= 8 else [])
            t.step(sto(ARM + [un("A1.8", CAV, p[0], p[1], men)] + foes, tk, 0.0))
    finally:
        SX.SX1_ON = old
    return t, logs, mine(t, "A1.8")


at, al, ag = att_run()
ao, aol, aog = att_run(inside=False)
check("D2 siege attack: a losing rider in the city leaves back the street it came in by (knot n20 at the West gate)",
      ag and ag[0]["name"] == "SX1 A1.8" and knot_of(tuple(ag[0]["to"])) == 20, (ag, glog(al)))
check("D3 ... a losing rider outside the walls gets no street exit (no SX1 order)",
      not any(g["name"].startswith("SX1") for g in aog) and not glog(aol, "SX1: A1.8"), (aog, glog(aol)))
src_fin = inspect.getsource(T.Tactician.siege_finish)
src_att = inspect.getsource(T.Tactician.siege_attack_finish)
i_sc, i_sx, i_rg = src_fin.find("SC.groups("), src_fin.find("SX.groups("), src_fin.find("RG.groups(")
j_st, j_sx, j_ot = src_att.find("self.siege_attack.step("), src_att.find("SX.groups("), src_att.find('"others"')
check("D4 hooks: SX.groups right after the SN3a SC.groups call; in the siege attack after SiegeAttack.step",
      0 < i_sc < i_sx < i_rg and 0 < j_st < j_sx < j_ot, (i_sc, i_sx, i_rg, j_st, j_sx, j_ot))
LB = []
tb = T.Tactician(DB, log=LB.append)
tb.city = city
gs = [{"name": "x", "units": ["A1.2"], "task": "halt"}]
stb = sto([un("A1.2", CAV, 139, 118)], 10)
tb.elevated = None   # broken: not callable
old_on, SX.SX1_ON = SX.SX1_ON, True   # the entry under test runs even in an all-switches-off run
try:
    o1 = SX.groups(tb, stb, [], gs, set())
    SX.groups(tb, stb, [], gs, set())
finally:
    SX.SX1_ON = old_on
check("D5 never raises: a broken state logs one 'SX1 error' line and keeps today's orders",
      o1 == gs and len(glog(LB, "SX1 error")) == 1, LB)

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
