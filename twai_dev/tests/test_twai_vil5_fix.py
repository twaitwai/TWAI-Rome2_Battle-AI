"""test_twai_vil5_fix.py - VIL5 fix 09.12. (owner: every move through a settlement, attack and defence, village and walled
city, checks the enemies on its way while it walks; field battles stay as they are): twai_vil5.roll / walk_check /
lead_check, hooks in twai_route.Walker.order and twai_route.lead, switch twai_vil5.VIL5_WAY_ALL_ON. Real maps: the
village roman_minor_port_b (test_twai_vil5) and the walled city greek_port_a (test_twai_rt); types from twai_units.json.
Section 6 is the full-step guard (Commander loop over the Consentia replay, control run with the switch off).
Start: python twai_dev\\tests\\test_twai_vil5_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_scene  # noqa: F401,E402  (a fresh temp game folder before any runtime import: the Commander guard)
import importlib
import json
import math
import os
import shutil
import sys
import tempfile
import time

import twai_exec as X
import twai_paths as P
import twai_route as RT
import twai_stadt as S
import twai_streets as STR
import twai_tactics as T
import twai_vil5 as V5
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


HEAVY, LIGHT = "Rom_Triarii", "Rom_Plebs"
VM = V.load(KARTEN, *[x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_port_b")][0])
CITY = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")


def un(uid, typ, p, men=150, routing=False):
    return {"id": uid, "side": uid[0], "kind": "inf", "type": typ, "x": float(p[0]), "z": float(p[1]), "men": men,
            "routing": routing, "moving": True, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.4, "bearing": 0.0, "general": False,
            "gen_set": True, "spear": False}


def mkst(units, tick, buildings=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {}, "vehicles": {},
          "caps": {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(c, village, ai="attacker"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": ai, "battle_type": "settlement_unfortified" if village else "settlement"}
    if village:
        V.state(t)["model"] = c
        return t, STR._TacView(t, c), logs
    t.city, t.city_ok = c, True
    return t, t, logs


def node(c, n):
    return tuple(c.nodes[n]["c"])


def route(c, a, b):
    """The street knots from node a to node b (walker knots, without the start) and the middle edge of the way."""
    r = STR.path(c, {a: 0.0}, b)
    return [tuple(q) for q in RT.knots(c, r[1], first=node(c, a))[1:]], r[1][len(r[1]) // 2]


class Walk:
    """One walker scene: own unit A2.3 walks from node a to node b of map c, target E2.9 at the end."""

    def __init__(self, c, village, a, b, typ=HEAVY, men=150, mode=True):
        self.t, self.view, self.L = tactician(c, village)
        K, self.mid = route(c, a, b)
        P = [node(c, a)] + K          # start at the last knot at least 60 m before the blocked street (within VIL5_AHEAD_M)
        cum = [0.0]
        for p, q in zip(P, P[1:]):
            cum.append(cum[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
        j = min(range(len(P)), key=lambda i: STR.edge_dist(self.mid, P[i]))
        i = max([0] + [i for i in range(j) if cum[j] - cum[i] >= 60.0])
        self.K = K[i:]
        self.u = un("A2.3", typ, P[i], men)
        self.tgt = un("E2.9", HEAVY, self.K[-1], 120)
        self.W = RT.Walker()
        self.W.start("A2.3", "E2.9", self.K, 100)
        self.mode, self.c = mode, c

    def blocker(self, typ=HEAVY, men=160, uid="E2.5", p=None):
        return un(uid, typ, p or tuple(self.mid["pt"]), men)

    def tick(self, tick, foes=(), u=None):
        u = u or self.u
        st = mkst([u, self.tgt] + list(foes), tick)
        out = []
        res = self.W.order(self.view, st, st["by_id"]["A2.3"], [f for f in st["units"] if f["side"] == "E"],
                           lambda g, why: out.append((g, why)), "Round A2.3", 3.0, roll=self.mode)
        return res, (out[-1] if out else (None, "")), self.W.rec.get("A2.3")

    def due(self, t0, foes=()):
        """Ticks from t0 until the first rolling check ran (its tick)."""
        for k in range(t0, t0 + 6):
            res, o, r = self.tick(k, foes)
            if r is not None and r.get("v5t") == k:
                return k, res, o, r
        return None, None, None, self.W.rec.get("A2.3")


def roll_lines(L):
    return [x for x in L if x.startswith("VIL5: A2.3 way to") or x.startswith("VIL5: A4.4 way to")]


# ---------------------------------------------------------------- 1. village attack walk
print("--- 1. village attack walk (roman_minor_port_b)")
w = Walk(VM, True, 0, 4)
k1, res, o, r = w.due(100, [w.blocker(LIGHT, 25)])
check("V1 a blocker it beats (25 light men vs 150 heavy): on, the knots stay, log 'beaten <r> -> on'",
      k1 is not None and r["knots"] == w.K and not r.get("v5hold")
      and any("beaten" in x and "not beaten" not in x and "-> on" in x for x in w.L), (k1, roll_lines(w.L), o))
w = Walk(VM, True, 0, 4, typ=LIGHT, men=60)
K0 = list(w.K)
k2, res, o, r = w.due(100, [w.blocker()])
det = r is not None and r["knots"] != K0 and r.get("v5det")
check("V2 a blocker it does not beat (160 heavy vs 60 light): detour by the street net to the same end, log "
      "'not beaten <r> -> detour via <node> (+<m> m)'",
      det and tuple(r["knots"][-1]) == tuple(K0[-1]) and all(STR.edge_dist(w.mid, q) > 16.0 for q in r["knots"])
      and any("not beaten" in x and "-> detour via" in x for x in w.L), (roll_lines(w.L), r and r["knots"]))
w = Walk(VM, True, 1, 31, typ=LIGHT, men=60)
k3, res, o, r = w.due(100, [w.blocker()])
check("V3 no detour (a dead end): it holds at the last safe knot (a move order, no attack), log '-> holds at'",
      k3 is not None and res == "walk" and o[0] and o[0]["task"] == "move" and r.get("v5hold")
      and any("-> holds at" in x for x in w.L), (res, o, roll_lines(w.L)))
hp = r["v5hold"][0] if r and r.get("v5hold") else None
res4, o4, r4 = w.tick(k3 + 2, [w.blocker()])
check("V4 the hold is kept between the checks (no attack on the blocker, same point)",
      hp is not None and o4[0] and o4[0]["task"] == "move" and tuple(o4[0]["to"]) == tuple(hp), (o4, hp))
res5, o5, r5 = w.tick(k3 + 3, [dict(w.blocker(), routing=True)])
check("V5 its blockers rout: on at once (no wait for the next check), the walk goes on",
      r5 is not None and not r5.get("v5hold") and o5[0] and o5[0]["task"] == "move"
      and tuple(o5[0]["to"]) == tuple(r5["knots"][r5["k"]]), (o5, r5 and r5.get("v5hold")))

# a blocker appears mid-walk: seen at the next check, not before
w = Walk(VM, True, 0, 4, typ=LIGHT, men=60)
k6, _r, _o, r = w.due(100)
seen = []
for k in range(k6 + 1, k6 + 6):
    _res, _o, r = w.tick(k, [w.blocker()])
    seen.append((k, r is not None and bool(r.get("v5det"))))
check("V6 a blocker appears mid-walk: no change for 4 s, the re-check %d s later detours" % V5.VIL5_RECHECK_S,
      [s for _k, s in seen] == [False] * 4 + [True], seen)

# hysteresis: a detoured walk takes a shorter way back only when clearly faster; at most one change in VIL5_KEEP_S
r = w.W.rec["A2.3"]
st = mkst([w.u, w.tgt], 120)
back_free = V5.way(w.view, st, st["by_id"]["A2.3"], K0[-1], target="E2.9", route=list(r["knots"]), c=VM, back=True,
                   quiet=True)
same = V5.way(w.view, st, st["by_id"]["A2.3"], K0[-1], target="E2.9", route=list(K0), c=VM, back=True, quiet=True)
check("V7 hysteresis: the detour (+%.0f m) goes back to the free shorter way; the shortest way itself never flips"
      % ((back_free or {}).get("L0", 0) - (back_free or {}).get("L", 0)),
      back_free and back_free["how"] == "detour" and same and same["how"] == "direct", (back_free, same))
kk = k6 + 5
res8, o8, r8 = w.tick(kk + V5.VIL5_RECHECK_S, [])
check("V8 no flip-flop: the blocker left %d s after the detour, the walk keeps its detour (one change in %d s)"
      % (V5.VIL5_RECHECK_S, V5.VIL5_KEEP_S), r8 is not None and r8["knots"] == r["knots"] and r8.get("v5chg") == kk,
      (r8 and r8.get("v5chg"), kk))

# ---------------------------------------------------------------- 2. walled city: attack and defence
print("--- 2. walled city (greek_port_a): attack walk and defence walk")
w = Walk(CITY, False, 16, 23, typ=LIGHT, men=60)
K0 = list(w.K)
k9, res, o, r = w.due(100, [w.blocker()])
check("C1 walled city attack walk: a blocker it does not beat -> detour to the same end over the city street net",
      r is not None and r.get("v5det") and tuple(r["knots"][-1]) == tuple(K0[-1]) and r["knots"] != K0,
      (roll_lines(w.L), r and r["knots"]))
w = Walk(CITY, False, 16, 29, typ=LIGHT, men=60)
k10, res, o, r = w.due(100, [w.blocker()])
check("C2 walled city attack walk without a detour: it holds", r is not None and r.get("v5hold") and o[0]["task"] == "move",
      (roll_lines(w.L), o))


def def_run(c, village, a, b, foes, ticks, typ=LIGHT, men=60):
    """A defender with a group move to node b walks (6 m per tick) through twai_route.lead; returns (sent points, tac,
    record, logs)."""
    t, _v, L = tactician(c, village, ai="defender")
    if not village:
        t.siege_def = lambda: True
    else:
        t.__dict__["_vil1"] = V.state(t)
    ex = X.Executor()
    u = un("A4.4", typ, node(c, a), men)
    dst = node(c, b)
    g = {"name": "hold square A4.4", "units": ["A4.4"], "task": "move", "run": True, "to": list(dst)}
    ex.set_plan({"intent": "t", "groups": [g]}, mkst([u] + foes, 0))
    sent, recs = [], []
    for k in range(1, ticks):
        s = mkst([u] + foes, k)
        o = RT.lead(t, ex, s, ex.step(s))
        p = o.get("A4.4")
        if p and p[0] == "move":
            sent.append((k, (p[1], p[2])))
            dd = math.hypot(p[1] - u["x"], p[2] - u["z"])
            if dd > 0:
                u["x"] += (p[1] - u["x"]) / dd * min(6.0, dd)
                u["z"] += (p[2] - u["z"]) / dd * min(6.0, dd)
        recs.append(dict((t.__dict__.get("_rtdef") or {}).get("A4.4") or {}))
    return sent, t, recs, L


blk = un("E2.5", HEAVY, tuple(route(CITY, 16, 29)[1]["pt"]), 160)
sent_on, tc, recs_on, Lc = def_run(CITY, False, 16, 29, [blk], 30)
V5.VIL5_WAY_ALL_ON = False
sent_off, _t, recs_off, _L = def_run(CITY, False, 16, 29, [blk], 30)
V5.VIL5_WAY_ALL_ON = True
hold_on = any(r.get("v5hold") for r in recs_on)
near_on = min(math.hypot(p[0] - blk["x"], p[1] - blk["z"]) for _k, p in sent_on[-5:]) if sent_on else 0
near_off = min(math.hypot(p[0] - blk["x"], p[1] - blk["z"]) for _k, p in sent_off[-5:]) if sent_off else 0
check("C3 walled city defence walk (lead): a blocker it does not beat -> it holds short of it (switch off: it walks "
      "through, nearest order %.0f m vs %.0f m)" % (near_on, near_off),
      recs_on and recs_on[0].get("pts") and hold_on and near_on > near_off and any("-> holds at" in x for x in Lc),
      (roll_lines(Lc), near_on, near_off))
def along(P, m):
    run = 0.0
    for p, q in zip(P, P[1:]):
        d = math.hypot(q[0] - p[0], q[1] - p[1])
        if run + d >= m:
            return (p[0] + (q[0] - p[0]) * (m - run) / d, p[1] + (q[1] - p[1]) * (m - run) / d)
        run += d
    return P[-1]


_s, _t, recs0, _L = def_run(VM, True, 0, 1, [], 3)
bp = along([node(VM, 0)] + [tuple(q) for q in recs0[-1]["pts"]], 110.0)     # on its street way, 110 m ahead
sent_v, tv, recs_v, Lv = def_run(VM, True, 0, 1, [un("E2.5", HEAVY, bp, 160)], 25)
last_v = next((r for r in reversed(recs_v) if r.get("v5det")), {})
check("C4 village defence walk (lead): a blocker it does not beat -> detour (new knots, same end, none near it)",
      last_v.get("pts") and tuple(last_v["pts"][-1]) == node(VM, 1) and any("-> detour via" in x for x in Lv)
      and min(STR._seg_d(bp, p, q) for p, q in zip(last_v["pts"], last_v["pts"][1:])) > RT.RT_BLOCK_SIDE_M,
      (roll_lines(Lv), last_v.get("pts")))

# ---------------------------------------------------------------- 3. never touched
print("--- 3. melee, strike, DG1, field, Claude's via")
w = Walk(VM, True, 1, 31, typ=LIGHT, men=60)
close = w.blocker(p=(w.u["x"] + 15.0, w.u["z"]))
k11, res, o, r = w.due(100, [close])
check("N1 a unit in melee (an enemy within contact) is not re-routed or held (NR1 owns it)",
      r is not None and not r.get("v5hold") and not r.get("v5det") and not roll_lines(w.L), (roll_lines(w.L), o))
w = Walk(VM, True, 1, 31, typ=LIGHT, men=60)
w.tgt = un("E2.9", HEAVY, (w.u["x"] + 30.0, w.u["z"] + 10.0), 120)
k12, res, o, r = w.due(100, [w.blocker()])
check("N2 the move that IS the attack (target within %.0f m) is not touched" % RT.RT_STRIKE_M,
      not roll_lines(w.L), roll_lines(w.L))
w = Walk(VM, True, 1, 31, typ=LIGHT, men=60)
for k in range(100, 106):
    w.t.__dict__["_dg1_pub"] = (k, {"A2.3"})
    _res, o, r = w.tick(k, [w.blocker()])
check("N3 a DG1 withdraw keeps its own logic (no hold, no detour)", r is not None and not r.get("v5hold")
      and not r.get("v5det"), roll_lines(w.L))
ft = T.Tactician(DB, log=lambda *a: None)
st = mkst([un("A2.3", LIGHT, (0, 0), 60), un("E2.5", HEAVY, (0, 60), 160), un("E2.9", HEAVY, (0, 200), 120)], 100)
rec = {"eid": "E2.9", "alt": [], "knots": [(0.0, 100.0), (0.0, 200.0)], "k": 0, "strike": False}
fo = {"A2.3": ("move", 0.0, 200.0, "run", 0.0, None)}
check("N4 field battle untouched: no street map -> no check (walker hook None, lead leaves the orders as they are)",
      V5.walk_check(ft, st, st["by_id"]["A2.3"], rec, st["by_id"]["E2.9"]) is None and "v5t" not in rec
      and RT.lead(ft, X.Executor(), st, dict(fo)) == fo)
w = Walk(VM, True, 0, 4, typ=LIGHT, men=60, mode="hold")
K0 = list(w.K)
k13, res, o, r = w.due(100, [w.blocker()])
check("N5 Claude's 'via' knots (roll='hold'): no detour, it holds", r is not None and r["knots"] == K0
      and r.get("v5hold"), (roll_lines(w.L), r and r["knots"] == K0))
w = Walk(VM, True, 1, 31, typ=LIGHT, men=60)
k14, res, o, r = w.due(100, [w.blocker()])
cap = None
for k in range(k14 + 1, k14 + V5.VIL5_HOLD_MAX_S + 3):
    res, o, r = w.tick(k, [w.blocker()])
    if r is not None and r.get("v5off"):
        cap = k
        break
check("N6 a hold ends after VIL5_HOLD_MAX_S (%d s): the walk goes on as before" % V5.VIL5_HOLD_MAX_S,
      cap is not None and cap - k14 > V5.VIL5_HOLD_MAX_S and not r.get("v5hold"), (cap, k14))

# ---------------------------------------------------------------- 4. switch off = old walker
print("--- 4. switch off")
V5.VIL5_WAY_ALL_ON = False
w = Walk(VM, True, 1, 31, typ=LIGHT, men=60)
offs = [w.tick(k, [w.blocker()]) for k in range(100, 106)]
V5.VIL5_WAY_ALL_ON = True
check("S1 switch off: the old walker (no v5 keys, no hold, no VIL5 line)",
      all(not any(str(x).startswith("v5") for x in (r or {})) for _res, _o, r in offs) and not roll_lines(w.L))
src5 = open(V5.__file__, encoding="utf-8").read()
check("S2 switch default on, recheck every 5 s like CR_REPLAN_S",
      "\nVIL5_WAY_ALL_ON = True" in src5 and importlib.import_module("twai_cavroute").CR_REPLAN_S == V5.VIL5_RECHECK_S)

# ---------------------------------------------------------------- 5. cost
print("--- 5. cost")
w = Walk(VM, True, 0, 4, typ=LIGHT, men=60)
foes = [w.blocker(LIGHT, 40, uid="E3.%d" % i, p=(tuple(w.mid["pt"])[0] + i * 3.0, tuple(w.mid["pt"])[1]))
        for i in range(2, 22)]
st = mkst([w.u, w.tgt] + foes, 100)
t0 = time.perf_counter()
for i in range(20):
    rr = {"eid": "E2.9", "alt": [], "knots": list(w.K), "k": 0, "strike": False, "v5t": 90}   # due now
    V5.walk_check(w.view, st, st["by_id"]["A2.3"], rr, st["by_id"]["E2.9"])
ms = (time.perf_counter() - t0) * 1000.0
print("      20 walkers, 20 enemies (several on the way): %.0f ms for one check of each (every %d s)" % (
    ms, V5.VIL5_RECHECK_S))
check("P1 20 walking units checked in one tick stay under 400 ms (checks are staggered over 5 s)", ms < 400.0, ms)

# ---------------------------------------------------------------- 6. full-step guard (Commander loop)
print("--- 6. full-step guard (Commander, Consentia replay)")
sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
B = json.load(open(os.path.join(_twaipath.TESTS, "testdata", "vil2d_deployments.json"),
                   encoding="utf-8"))["20261206_185149_consentia"]
REAL = [V.load(PF.KARTEN, tl, sz) for tl, sz in V.minor_maps(PF.KARTEN)]
PB = ("pb.battle_type=settlement_unfortified\npb.siege_battle=true\nplayer_faction=px_player\n"
      "attacker.faction=ax_ai\ndefender.faction=px_player\n")
_roll = V5.roll


def lines_to_sim(sim, lines):
    """As test_twai_vil4a_fix (move, attack, halt, withdraw)."""
    for line in lines or []:
        f = [x.strip() for x in line[2:].split(",")] if line.startswith("o=") else []
        if len(f) < 2 or f[0] not in sim.u:
            continue
        try:
            if f[1] in ("move", "defend"):
                sim.order[f[0]] = ("move", (float(f[2]), float(f[3])), None)
            elif f[1] == "attack":
                sim.order[f[0]] = ("attack", f[2], None, None) if f[2] in sim.u else ("halt", None, None)
            elif f[1] == "halt":
                sim.order[f[0]] = ("halt", None, None)
            elif f[1] in ("withdraw", "rout"):
                sim.order[f[0]] = ("move", (-340, -60), None)
        except (ValueError, IndexError):
            pass


_order, _wc = RT.Walker.order, V5.walk_check


def guard(on, ticks=300):
    V5.VIL5_WAY_ALL_ON = on
    calls, walks = [], []

    def wspy(self, tac, st, u, *a, **kw):
        walks.append((st.get("tick"), u["id"], kw.get("roll", True)))
        return _order(self, tac, st, u, *a, **kw)
    RT.Walker.order = wspy
    hooked = []

    def wcspy(tac, st, u, r, e, mode=True):
        hooked.append((st.get("tick"), u["id"], mode))
        return _wc(tac, st, u, r, e, mode)
    V5.walk_check = wcspy

    def spy(tac, st, u, pts, rec, c, **kw):
        out = _roll(tac, st, u, pts, rec, c, **kw)
        if rec.get("v5t") == st.get("tick"):
            calls.append((st.get("tick"), u["id"]))
        return out
    V5.roll = spy
    units = []
    for r in B["units"]:
        u = PF.un(r[0], r[1], r[4], r[5], men=r[3], kind=r[2])
        u["general"] = r[0] == "A1.1"
        units.append(u)
    d = [(u["x"], u["z"]) for u in units if u["side"] == "E"]
    a = [(u["x"], u["z"]) for u in units if u["side"] == "A"]
    lg = []
    gd = tempfile.mkdtemp(prefix="twai_v5fix_")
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
    men0 = {u["id"]: u["men"] for u in units}
    try:
        for k in range(1, ticks + 1):
            st = PF.mkst(list(sim.u.values()), k)
            lines_to_sim(sim, c.tick(st) or [])
            sim.step(k)
    finally:
        c.close()
        shutil.rmtree(gd, ignore_errors=True)
        V5.roll = _roll
        RT.Walker.order = _order
        V5.walk_check = _wc
        V5.VIL5_WAY_ALL_ON = True
    lost = {s: sum(men0[i] - sim.u[i]["men"] for i in men0 if i[0] == s) for s in "AE"}
    return calls, lg, lost, walks, hooked


c1, lg1, lost1, w1, h1 = guard(True)
c0, lg0, lost0, w0, h0 = guard(False)
errs = [x for x in lg1 + lg0 if x.startswith("VIL5") and "error" in x.lower()]
print("      proxy (houses ignored): on own lost %d, his lost %d; off own lost %d, his lost %d; checks on %d, off %d; walker "
      "orders on %d, off %d" % (lost1["A"], lost1["E"], lost0["A"], lost0["E"], len(c1), len(c0), len(w1), len(w0)))
check("G1 full-step guard (Commander.tick, Consentia village attack, 300 ticks): the street walkers of the VIL1 attack "
      "reach the hook (walk_check from Walker.order, roll on) in both runs; this replay walks no knots (the targets stand "
      "in the gap areas), so the check itself is G2's; no VIL5 error line",
      len(h1) > 0 and len(h0) > 0 and all(m is True for _t, _u, m in h1) and not errs, (len(h1), len(h0), errs[:2]))


# the whole tactician (Tactician.step -> SiegeAttack -> Spread -> Walker) in the walled city, a blocker on a way round
import twai_siege as SG  # noqa: E402
WG = {g["name"]: g for g in CITY.gates}["West gate"]
BROKEN = {WG["k"]: {"health": 0.0, "owner": 1.0}}


def city_guard(on, t0=100, t1=125):
    V5.VIL5_WAY_ALL_ON, SG.ATT_SPREAD = on, True
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = CITY, True, CITY.place_of
    units = [dict(un("A1.1", "Rom_General", (-423, 338), 48), kind="cav", general=True)]
    units += [un("A1.%d" % i, HEAVY, p) for i, p in ((2, (-50, 78)), (3, (-58, 84)), (4, (-70, 88)), (5, (-76, 82)),
                                                    (6, (-80, 92)))]
    units += [un("A1.%d" % i, LIGHT, p) for i, p in ((7, (-84, 96)), (8, (-90, 90)), (9, (-82, 86)))]
    units += [dict(un("E1.%d" % (i + 1), "Gre_Hoplites", p), spear=True) for i, p in
              enumerate([(-35, 75), (-30, 68), (-27, 80)])]
    ta.step(mkst(units, 1, BROKEN), {})
    sa = ta.siege_attack
    sa.phase, sa.phase_t = "city", 0
    ex, put = X.Executor(), None
    try:
        for tick in range(t0, t1):
            st = mkst(units, tick, BROKEN)
            plan, _ab = ta.step(st, {})
            if plan:
                ex.set_plan(plan, st)
            orders = ex.step(st)
            for u in units:
                o = orders.get(u["id"])
                if u["side"] != "A" or not o or o[0] != "move":
                    continue
                d = math.hypot(o[1] - u["x"], o[2] - u["z"])
                if d > 0.5:
                    u["x"] += (o[1] - u["x"]) / d * min(4.0, d)
                    u["z"] += (o[2] - u["z"]) / d * min(4.0, d)
            rec = sa.spread.walker.rec if getattr(sa, "spread", None) else {}
            if put is None and tick >= t0 + 2:
                uid = next((k for k, r in sorted(rec.items()) if len(r["knots"]) - r["k"] >= 3), None)
                if uid is not None:
                    r = rec[uid]
                    put = (uid, r["knots"][r["k"] + 1])
                    units.append(un("E1.8", HEAVY, put[1], 160))
    finally:
        V5.VIL5_WAY_ALL_ON = True
    return put, [x for x in log if x.startswith("VIL5: A1.")]


p1, v1 = city_guard(True)
p0, v0 = city_guard(False)
check("G2 full tactician step (walled city attack, Spread way round): a strong blocker put on a walker's next knots gets "
      "a VIL5 line on (%s), none with the switch off" % (v1[:1],),
      p1 is not None and any(x.startswith("VIL5: %s way to" % p1[0]) for x in v1) and p0 is not None and not v0,
      (p1, v1[:2], p0, v0[:2]))

if fails:
    print("RESULT vil5_fix: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil5_fix: OK (0 errors)")
