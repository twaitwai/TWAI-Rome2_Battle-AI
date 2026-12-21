"""test_twai_dpl6.py - DPL6 (owner 21.12.): a rider-heavy army rides THROUGH traps when no way round exists (twai_dplthru.py,
hooks in twai_streets.Spread._cav_step, twai_streetcav.plan_route, twai_siegecav._pack_way, twai_cavroute.pick / replan,
twai_patharound._route, twai_tactics.step). Synthetic street nets (a stub tactician, the real Spread._cav_step, SCV1 rh) and a
synthetic field scene for PA1: runs without map data.
Start: python twai_dev\\tests\\test_twai_dpl6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import tempfile

import twai_cavroute as CR
import twai_dplroute as DPC
import twai_dplthru as DT
import twai_exec as X
import twai_patharound as PA
import twai_siegecav as SCV
import twai_streetcav as SC
import twai_streets as STR

fails, N = [], [0]
TMP = tempfile.mkdtemp(prefix="twai_dpl6_")
FILE = os.path.join(TMP, DPC.FILE_NAME)
NOW = [1000000.0]
DPC.clock = lambda: NOW[0]
DPC.FILE_OVERRIDE = FILE


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


def write(items):
    """The reader file (items: (kind, x, z)); the module looks again."""
    its = [{"id": i + 1, "kind": it[0], "x": it[1], "z": it[2], "cos": 1.0, "sin": 0.0, "hp": 0.0, "flags": 0, "gone": False}
           for i, it in enumerate(items)]
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "t": NOW[0] - 1.0, "status": "ok", "scan_s": 1.0, "items": its}, f)
    DPC.reset()


SCV.STR1M.ratio_power = lambda tac, u: float(u.get("men") or 0)
SCV.CA.is_spear = lambda tac, e: e.get("role") == "spear_inf"
SCV.FC.decide = lambda tac, st, u, x, foes, own, mates=(), who="", **k: (True, 2.0)    # the force check says go
__import__("twai_giveup").contact_ok = lambda tac, st: True

# nodes: 1 inside the gate, 3 the plaza (the enemy), 2 / 4 on the two ways between them
NODES = {1: (0, -40), 2: (0, -150), 3: (0, -260), 4: (-100, -150)}
GATE = {"name": "Northeast gate", "k": 10, "pos": (0.0, 0.0), "outside": (0.0, 30.0)}


def net(edges):
    class City:
        plaza = (0.0, -260.0)
        gates = [GATE]
        nodes = {n: {"c": c} for n, c in NODES.items()}
        links = []
        streets = [{"id": i, "a": a, "b": b, "kind": "street", "width": 25.0, "line": [NODES[a], NODES[b]],
                    "len": math.dist(NODES[a], NODES[b]),
                    "pt": ((NODES[a][0] + NODES[b][0]) / 2, (NODES[a][1] + NODES[b][1]) / 2)} for i, a, b in edges]

        def is_inside(self, x, z):
            return z < 0

        def node_at(self, x, z, near_m=None):
            n = min(NODES, key=lambda k: math.dist(NODES[k], (x, z)))
            return n if math.dist(NODES[n], (x, z)) <= (near_m or 30.0) else None
    return City()


ONE = [(1, 1, 2), (2, 2, 3)]                       # one way: 1-2-3 (220 m)
TWO = ONE + [(3, 1, 4), (4, 4, 3)]                 # and a second one: 1-4-3 (about 298 m)
STAKE, CAL, SPK = "deployable_stakes", "deployable_caltrop", "deployable_spiketrap"   # other kinds do not chain (CHAIN_GAP_M)


def spot(e, f):
    """The point at the share f along street e (from node a to node b)."""
    a, b = [x for x in (dict((i, (p, q)) for i, p, q in ONE + TWO)[e],)][0]
    return (NODES[a][0] + f * (NODES[b][0] - NODES[a][0]), NODES[a][1] + f * (NODES[b][1] - NODES[a][1]))


class Db:
    @staticmethod
    def get(typ):
        return {"speed_run": 10.0}

    @staticmethod
    def role_of(u):
        return u["role"]


class Tac:
    def __init__(self, city):
        self.logs, self.city, self.withdrawn, self.db, self.poshist = [], city, set(), Db(), {}
        self.notes = {}

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def foes(self, st):
        return [u for u in st["units"] if u["side"] == "E"]

    def is_cav_unit(self, u):
        return u["kind"] == "cav"

    def is_general(self, u):
        return bool(u.get("general"))

    def eff_role(self, u):
        return u["role"]

    foe_role = eff_role

    def elevated(self, e):
        return False

    def contacts(self, u, foes):
        return [e for e in foes if math.dist((u["x"], u["z"]), (e["x"], e["z"])) < 20.0]

    def cap(self, c):
        return True

    def log(self, s, *a):
        self.logs.append(s)

    def wd_group(self, st, u, foes, why):
        return {"name": "Withdraw %s" % u["id"], "units": [u["id"]], "task": "withdraw"}


class SA:
    def __init__(self, tac):
        self.tac, self.phase, self.phase_t = tac, "city", 0
        self.sector = {"gate": GATE, "stage": (0.0, 200.0)}
        self.open_gates = {"Northeast gate"}
        self.kinds, self.jobs, self.reocc, self.no_equip, self.veh_crew, self.veh_kind = {}, {}, {}, set(), {}, {}
        self.docked, self.burn, self.follow, self.burn_done = {}, None, {}, set()
        self.spread = STR.Spread()
        tac.siege_attack = self

    def inner_target(self, g):
        return (0.0, -20.0)


def un(uid, x, z, men=100, kind="inf", role="melee_inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": role, "x": float(x), "z": float(z), "men": men, "routing": False,
            "visible": True, "role": role, "general": False, "bearing": 0.0, "width": 20.0}


RIDERS = [un("A1.%d" % (9 + i), -20 + 20 * i, -50, 80, "cav", "melee_cav") for i in range(3)]
FOOT = [un("A1.%d" % (20 + i), 20 * i, -235 + 3 * i, 100) for i in range(4)]    # pins the plaza front (within 30 m)
ENEMY = [un("E1.1", 0, -262, 100, "inf", "missile_inf")]
LAUNCHED = []
_launch = STR.Spread.launch


def launch(self, sa, u, key, foes, w, pre, src, now, cav=False):
    LAUNCHED.append((u["id"], [e["id"] for e in w["es"]]))
    return _launch(self, sa, u, key, foes, w, pre, src, now, cav)


STR.Spread.launch = launch


def street(edges, traps, army, tick=100):
    """One _cav_step tick of the rider army (army: own units); traps: [(street id, kind, share along the street)]."""
    write([(k, spot(e, f)[0], spot(e, f)[1]) for e, k, f in traps])
    tac = Tac(net(edges))
    sa = SA(tac)
    del LAUNCHED[:]
    st = {"tick": tick, "units": [dict(u) for u in army + ENEMY], "vehicles": {}, "buildings": {}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    gs, used = [], set()

    def add(g, why):
        gs.append(dict(g, why=why))
        used.update(g["units"])
    own = [u for u in st["units"] if u["side"] == "A"]
    sa.spread.cav_step(sa, st, [u for u in st["units"] if u["side"] == "E"],
                       [u for u in own if u["kind"] == "cav"], used, add, GATE)
    return tac, st, list(LAUNCHED), gs


def said(tac):
    return [s for s in tac.logs if s.startswith("DPL6:")]


# ---------------------------------------------------------------- A. twai_dplroute helpers
print("--- A. lift, trap items, ride mark")
tac, st, la, gs = street(TWO, [(1, STAKE, 0.3), (1, CAL, 0.7), (3, SPK, 0.5)], RIDERS)
c = tac.city
ti = DPC.trap_items(c)
check("A1 trap_items: the item ids per street (2 on street 1, 1 on street 3)", sorted((e, len(v)) for e, v in ti.items()) == [(1, 2), (3, 1)], ti)
check("A2 trap_on: the distinct ids on the ways, sorted; none for a free street",
      DPC.trap_on(c, c.streets[:1]) == sorted(ti[1]) and DPC.trap_on(c, [c.streets[1]]) == [] and
      len(DPC.trap_on(c, c.streets)) == 3, DPC.trap_on(c, c.streets))
a0 = DPC.trap_ids(c)
with DPC.lift():
    a1, av = DPC.trap_ids(c), DPC.cav_net(c, {9}, None)
    kt = DPC.knots_trap([(0, -40), (0, -150)], 0, (0, -40))
a2 = DPC.trap_ids(c)
try:
    with DPC.lift():
        raise ValueError("x")
except ValueError:
    pass
check("A3 lift: the trap streets open (trap_ids empty, knots_trap None), back to closed outside it and after an error",
      a0 == {1, 3} and a1 == set() and a2 == {1, 3} and DPC.trap_ids(c) == {1, 3} and kt is None and DPC.knots_trap([(0, -40), (0, -150)], 0, (0, -40)) is not None,
      (a0, a1, a2, kt))
check("A4 cav_net: closed without lift, inside lift the avoid set is unchanged and each trap item costs THRU_EXTRA_M metres",
      DPC.cav_net(c, {9}, None)[0] == {9, 1, 3} and av[0] == {9} and av[1] == {1: 2 * DPC.THRU_EXTRA_M, 3: DPC.THRU_EXTRA_M}, av)
DPC.thru_mark("X1.9", 100)
check("A6 thru_ok: the marked unit for THRU_KEEP_S, not another unit, not later",
      DPC.thru_ok("X1.9", 100 + DPC.THRU_KEEP_S) and not DPC.thru_ok("X1.8", 100) and not DPC.thru_ok("X1.9", 101 + DPC.THRU_KEEP_S))

# ---------------------------------------------------------------- B. the rider-heavy test
print("--- B. heavy: the SCV1 rh test, no log line")
tac, st, la, gs = street(ONE, [(1, STAKE, 0.5)], RIDERS)
mixed = RIDERS + [un("A1.%d" % (30 + i), 0, -60, 100) for i in range(6)]
st_m = dict(st, units=[dict(u) for u in mixed + ENEMY], tick=300)
tac_m = Tac(tac.city)
tac_m.siege_attack = SA(tac_m)
tac_r = Tac(tac.city)
tac_r.siege_attack = SA(tac_r)
st_r = dict(st, tick=299)
check("B1 riders only and a trap known: heavy, and the ask writes no log line (say=False)",
      DT.heavy(tac_r, st_r) is True and not tac_r.logs, tac_r.logs)
mixed_off = DT.heavy(tac_m, st_m)
write([])
no_trap = DT.heavy(tac, dict(st, tick=301))
write([(STAKE, 0.0, -95.0)])
DT.DPL6_ON = False
off = DT.heavy(tac, dict(st, tick=302))
DT.DPL6_ON = True
check("B2 not heavy: 3 riders and 6 fit foot (240 vs 600 men); no trap item known; switch DPL6_ON off",
      mixed_off is False and no_trap is False and off is False and not tac_m.logs, (mixed_off, no_trap, off, SCV.rh(tac_m, st_m)))

# ---------------------------------------------------------------- C. the street search (Spread._cav_step)
print("--- C. streets: _cav_step")
tac, st, la, gs = street(ONE, [], RIDERS + FOOT)
check("C0 control, no trap: the riders ride the single way (streets 1, 2), no DPL6 line", la and la[0][1] == [1, 2] and not said(tac), (la, tac.logs[-2:]))
tac, st, la, gs = street(ONE, [(1, STAKE, 0.5)], RIDERS)
check("C1 rider army, the only way has a trap: it rides through (streets 1, 2), one DPL6 line naming the trap",
      la and all(l[1] == [1, 2] for l in la) and len(said(tac)) == len({l[0] for l in la}) and
      all("rides through dpl stakes 1" in s for s in said(tac)), (la, tac.logs[-3:]))
tac, st, la, gs = street(ONE, [(1, STAKE, 0.5)], RIDERS + FOOT)
check("C2 not a rider army (3 riders, 4 fit foot), same trap: closed as before, no ride, no DPL6 line", not la and not said(tac), (la, tac.logs[-3:]))
DT.DPL6_ON = False
tac, st, la, gs = street(ONE, [(1, STAKE, 0.5)], RIDERS)
DT.DPL6_ON = True
check("C3 switch off: the trap street stays closed, no ride, no DPL6 line", not la and not said(tac), (la, tac.logs[-2:]))
tac, st, la, gs = street(TWO, [(1, STAKE, 0.5)], RIDERS)
check("C4 a way round exists: it takes it (streets 3, 4), no DPL6 line", la and all(l[1] == [3, 4] for l in la) and not said(tac), (la, tac.logs[-2:]))
tac, st, la, gs = street(TWO, [(1, STAKE, 0.3), (1, CAL, 0.7), (3, SPK, 0.5)], RIDERS)
check("C5 both ways trapped, 2 traps on the short one, 1 on the long one: the way with the fewest traps (3, 4)",
      la and all(l[1] == [3, 4] for l in la) and said(tac) and "dpl spiketrap 3" in said(tac)[0], (la, tac.logs[-2:]))
tac, st, la, gs = street(TWO, [(1, STAKE, 0.5), (3, SPK, 0.5)], RIDERS)
check("C6 both ways trapped once: equal count, the shorter way (1, 2)", la and all(l[1] == [1, 2] for l in la), la)
tac, st, la, gs = street(ONE, [(1, STAKE, 0.5)], RIDERS, tick=100)
tac.logs.clear()
st2 = dict(st, tick=101)
sa2 = tac.siege_attack
n0 = len(said(tac))
sa2.spread.plan.clear()
sa2.spread.walker.rec.clear()
gs2, used2 = [], set()
sa2.spread.cav_step(sa2, st2, [u for u in st2["units"] if u["side"] == "E"], [u for u in st2["units"] if u["kind"] == "cav"],
                    used2, lambda g, why: (gs2.append(g), used2.update(g["units"])), GATE)
check("C7 the line is logged once per unit and trap set (second tick: no repeat)", n0 == 0 and not said(tac), tac.logs[-3:])

print("--- C2. the rider pack (siegecav._pack_way)")
tac, st, la, gs = street(ONE, [(1, STAKE, 0.5)], RIDERS)
sa_p = tac.siege_attack
way = SCV._pack_way(sa_p, dict(st, tick=150), ENEMY, GATE, st["by_id"]["A1.9"], ENEMY[0], {})
tac_n = Tac(tac.city)
sa_n = SA(tac_n)
mixed2 = dict(st, tick=151, units=[dict(u) for u in RIDERS + [un("A1.%d" % (30 + i), 0, -60, 100) for i in range(6)] + ENEMY])
way_n = SCV._pack_way(sa_n, mixed2, ENEMY, GATE, mixed2["units"][0], ENEMY[0], {})
check("C8 rider pack: the only way has a trap: a rider army gets a way through it (DPL6 line), another army none",
      way and len(way) > 0 and said(tac) and way_n is None and not said(tac_n), (way, tac.logs[-2:], way_n))

# ---------------------------------------------------------------- D. street cavalry plan_route and replan
print("--- D. plan_route wrapper, replan")
calls = []
_plan = SC._plan_route


def fake_plan(tac, st, u, t, pinner=None):
    calls.append(DPC._LIFT["on"])
    if DPC._LIFT["on"]:
        return {"knots": [(0, -100), (0, -200)], "thru": ["dpl stakes 1"], "names": "n1-n2", "L": 100.0, "arrive": (0, -200)}, ""
    return None, "trap on S1"


SC._plan_route = fake_plan
tac, st, la, gs = street(ONE, [(1, STAKE, 0.5)], RIDERS)
rid = dict(RIDERS[0], role="melee_cav")
DPC.reset()
write([(STAKE, 0.0, -95.0)])
r, why = SC.plan_route(tac, dict(st, tick=200), rid, ENEMY[0])
ok1 = r is not None and r["thru"] == ["dpl stakes 1"] and calls == [False, True] and said(tac) and DPC.thru_ok(rid["id"], 200)
del calls[:]
tac_m.city = tac.city
r, why = SC.plan_route(tac_m, dict(st_m, tick=200), dict(rid, id="A1.50"), ENEMY[0])
check("D1 plan_route: no route with the traps closed: a rider army gets the lifted one (2 calls, DPL6 line, ride marked), "
      "another army one call and the closed answer", ok1 and r is None and why == "trap on S1" and calls == [False], (ok1, r, why, calls))
SC._plan_route = _plan

K = [(0, -60), (0, -120), (0, -180), (0, -240)]


class FakeSC:
    SC_HIT_M = 10.0
    live = staticmethod(lambda tac, st: [])
    pinners = staticmethod(lambda tac, own, t: [])
    plan_route = staticmethod(lambda tac, st, u, t, p: (None, "no way"))


class Walker:
    rec = {}

    def drop(self, uid):
        pass


_sc, _score = CR._sc, CR.score
CR._sc, CR.score = (lambda: FakeSC), (lambda *a, **k: (100.0, "rear", None))
write([(STAKE, 0.0, -150.0)])
u = dict(RIDERS[1], x=0.0, z=-50.0)
t = dict(ENEMY[0], z=-400.0)
res = {}
for label, mark in (("plain", False), ("thru", True)):
    DPC.thru_mark("A1.10", 0) if mark else DPC._THRU.clear()
    rec = {"knots": list(K), "k": 0}
    r1 = CR.replan(tac, {"tick": 10, "units": []}, u, t, rec, Walker())
    r2 = CR.replan(tac, {"tick": 10 + CR.CR_REPLAN_S, "units": []}, u, t, rec, Walker())
    res[label] = (r1, r2)
CR._sc, CR.score = _sc, _score
check("D3 replan: a ride past a trap that was NOT planned through it ends (as DPL3c), a lifted ride is not ended",
      res["plain"][1] == "end" and res["thru"][1] is None, res)
cands = [{"score": 50.0, "thru": ["a", "b"], "bad": None, "arrive": (0, 0), "L": 1.0},
         {"score": 90.0, "thru": ["a"], "bad": None, "arrive": (0, 0), "L": 1.0}]
_s = CR.score
CR.score = lambda tac, st, t, a, L, own=None, foes=None: (0.0, "rear", None)
CR._sc = lambda: type("S", (), {"live": staticmethod(lambda tac, st: [])})
best, _w = CR.pick(tac, {"tick": 1, "units": []}, ENEMY[0], [dict(x) for x in cands], "why")
CR.score, CR._sc = _s, _sc
check("D4 cavroute.pick: the way with the fewest trap items first, then the score", best is not None and best["thru"] == ["a"], best)

# ---------------------------------------------------------------- E. field (PA1)
print("--- E. field: PA1")


def fu(uid, kind, x, z, width=40.0):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0, "men": 120,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": False, "width": width, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


WALL = [fu("E1.8", "inf", 78, 75), fu("E1.9", "inf", -78, 75), fu("E1.5", "inf", 46, 150), fu("E1.6", "inf", -46, 150)]
write([(STAKE, 0.0, 150.0)])


def walk(kind, rh, ticks, lg=None):
    """A1.2 attacks E1.1 at (0, 300) with a trap at (0, 150) and enemy blocks on both sides; the PA1 answers at the ticks."""
    ex, out = X.Executor(), {}
    for t in range(1, max(ticks) + 1):
        us = [fu("A1.2", kind, 0, 0, 30.0 if kind == "cav" else 40.0), fu("E1.1", "inf", 0, 300)] + WALL
        s = {"tick": t, "units": us, "by_id": {x["id"]: x for x in us}, "buildings": {}, "pa1_field": True, "phase": "battle"}
        if rh is not None:
            s["dpl6_rh"] = rh
        m = {"group": {"name": "G", "units": ["A1.2"], "task": "attack", "target": "E1.1"}}
        r = PA.route(ex, us[0], m, (0.0, 300.0), "E1.1", s, [us[1]])
        if t in ticks:
            out[t] = (r, ex.status.get("A1.2"))
    return out


o = walk("cav", True, (1, 42, 50, 56, 60, 74))
q = list(DPC._FQ)
check("E1 rider army: held in front of the trap and the enemy blocks (hold from tick 42), then through after the wide try, "
      "the ride-through queued for the log",
      o[42][0] == "hold" and o[50][0] == "hold" and o[60][0] is None and o[74][0] is None and q == [("A1.2", ["dpl stakes 1"])], (o, q))
o = walk("cav", False, (42, 60, 70))
check("E3 a rider that is not in a rider army (dpl6_rh False): holds as before (DPL3c)", o[42][0] == "hold" and o[60][0] == "hold" and
      o[70][0] == "hold", o)
o = walk("cav", None, (42, 60))
check("E4 no dpl6_rh in the state (switch off or no trap): holds as before", o[42][0] == "hold" and o[60][0] == "hold", o)
o = walk("inf", True, (60,))
check("E5 foot in a rider army is no rider: the trap is no blocker for it, it never held for a trap", o[60][0] is None or o[60][0] != "hold", o)
DPC._FQ.clear()
o = walk("cav", True, (60,))
DT.DPL6_ON = False
o_off = walk("cav", True, (60,))
DT.DPL6_ON = True
check("E6 switch DPL6_ON off: holds as before", o[60][0] is None and o_off[60][0] == "hold", (o, o_off))

# publish (tactician hook): st["dpl6_rh"] and the queued line
tac_p, st_p, _l, _g = street(ONE, [(1, STAKE, 0.5)], RIDERS)
write([(STAKE, 0.0, -95.0)])
DPC._FQ[:] = [("A1.2", ["dpl stakes 1"])]
sp = {"tick": 400, "units": [dict(u) for u in RIDERS + ENEMY]}
sp["by_id"] = {x["id"]: x for x in sp["units"]}
DT.publish(tac_p, sp)
DT.publish(tac_p, sp)
check("E7 publish (tactician hook): st[\"dpl6_rh\"] True for a rider army with a trap, the queued field line is written once",
      sp.get("dpl6_rh") is True and len([s for s in tac_p.logs if "A1.2 rides through" in s]) == 1 and not DPC._FQ, (sp.get("dpl6_rh"), tac_p.logs[-2:]))

print("RESULT dpl6: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", N[0], len(fails)))
raise SystemExit(len(fails))
