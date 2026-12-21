"""test_twai_gq1c_ways.py - GQ1c fix g (owner 21.12.2026: "distinguish free and blocked streets, link the existing rules";
twai_gatequeue.ways, attack, square_way, switch GQN_ON): the teams inside the city count per way on the street net. Only the
first enemy of a free way is a candidate, the units walk there by the street knots (twai_route.Walker). Synthetic net:
main street S-N, a second way S-W-NW-N. Start: python twai_dev\\tests\\test_twai_gq1c_ways.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_gatequeue as GQ
import twai_siege as SG

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- synthetic city: wall z = 0, the city north (z > 0)
class City:
    def __init__(self):
        self.gates = [{"name": "N gate", "pos": (0.0, 0.0), "k": 10, "outside": (0.0, -10.0)},
                      {"name": "W gate", "pos": (-200.0, 0.0), "k": 12, "outside": (-200.0, -10.0)}]
        self.plaza = (0.0, 300.0)
        self.tower_pts = []

    def is_inside(self, x, z):
        return z > 0

    def wall_dist(self, x, z):
        return abs(z)


class DB:
    def get(self, typ):
        return {"speed_walk": 1.5, "speed_run": 3.5}


class Tac:
    def __init__(self):
        self.city, self.db, self.logs, self.hands_off, self.notes = City(), DB(), [], set(), {}

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def contacts(self, u, units):
        return [x for x in units if math.hypot(x["x"] - u["x"], x["z"] - u["z"]) < 35.0]

    def elevated(self, u):
        return False

    def is_general(self, u):
        return bool(u.get("general"))

    def is_cav_unit(self, u):
        return u.get("kind") == "cav"

    def foe_role(self, e):
        return "melee_inf"

    def inner_spot(self, g, d):
        return (g["pos"][0], g["pos"][1] + d)

    def gate_route(self, g):
        return [tuple(g["pos"]), tuple(self.city.plaza)]


def U(uid, x, z, kind="inf", side="A", men=160):
    return {"id": uid, "side": side, "type": "x", "kind": kind, "x": float(x), "z": float(z), "men": men,
            "routing": False, "width": 24.0, "alt": 10.0, "visible": True}


STAGE = (0.0, -400.0)


def setup(units, health=None, phase="breach"):
    tac = Tac()
    sa = SG.SiegeAttack(tac)
    sa.phase = phase
    sa.sector = {"gate": tac.city.gates[0], "stage": STAGE, "docks": []}
    hp = {10: 0.0, 12: 1.0}
    hp.update(health or {})
    st = {"tick": 100, "units": units, "buildings": {k: {"health": h, "owner": 1.0} for k, h in hp.items()}}
    return tac, sa, st


def tick(st, t):
    st["tick"] = t
    return st


def foes_of(st):
    return [u for u in st["units"] if u["side"] == "E"]


import twai_dplroute as DPC  # noqa: E402
import twai_streets as STR  # noqa: E402


class Net(City):
    """Nodes S (0,40), N (0,240), W (-150,40), NW (-150,240), the square (0,360); streets by id."""

    def __init__(self, loop=True):
        City.__init__(self)
        self.plaza = (0.0, 360.0)
        P = {0: (0.0, 40.0), 1: (0.0, 240.0), 2: (-150.0, 40.0), 3: (-150.0, 240.0), 4: (0.0, 360.0)}
        self.nodes = {n: {"c": p} for n, p in P.items()}
        self.links = []
        self.streets = [{"id": i, "a": a, "b": b, "len": math.hypot(P[a][0] - P[b][0], P[a][1] - P[b][1]), "kind": "street",
                         "width": 25.0, "line": [P[a], P[b]], "pt": ((P[a][0] + P[b][0]) / 2, (P[a][1] + P[b][1]) / 2)}
                        for i, a, b in ((0, 0, 1), (1, 0, 2), (2, 2, 3), (3, 3, 1), (4, 1, 4)) if loop or i in (0, 4)]

    def node_at(self, x, z, near_m=None):
        n = min(self.nodes, key=lambda k: math.hypot(self.nodes[k]["c"][0] - x, self.nodes[k]["c"][1] - z))
        d = math.hypot(self.nodes[n]["c"][0] - x, self.nodes[n]["c"][1] - z)
        return n if d <= (near_m or 20.0) else None


def scene(units, loop=True):
    tac, sa, st = setup(units, phase="city")
    tac.city = Net(loop)
    tac.foes = foes_of
    return tac, sa, st


def ours(n=4):
    return [U("A1.%d" % i, -5 + 3 * i, 40) for i in range(1, n + 1)]


def clear(tac, sa, st):
    got = []
    sa.city_clear(st, foes_of(st), tac.own(st), tac.city.gates[0], lambda g, w: got.append(g))
    return got


print("--- A. ways(): free and blocked streets")
line = [U("E1.1", 0, 120, side="E"), U("E1.2", 0, 175, side="E")]
tac, sa, st = scene(ours() + line, loop=False)
W = GQ.ways(sa, st, tac.own(st), foes_of(st))
check("A1 two enemies on one street, no other way: ONE way, only the first one (E1.1) is a target",
      all(set(w) == {"E1.1"} for w in W.values()) and len(W) == 4, W)
got = clear(tac, sa, st)
check("A2 city_clear: nobody is sent at E1.2 behind him, the units not needed do not pass him to the square",
      set(sa.city_tg.values()) == {"E1.1"} and len(sa.city_tg) == 4, sa.city_tg)
behind = [U("E1.1", 0, 140, side="E", men=1000), U("E1.2", 0, 240, side="E")]
tac, sa, st = scene(ours() + behind)
w = GQ.ways(sa, st, tac.own(st), foes_of(st))["A1.1"]
check("A3 E1.1 blocks the main street, E1.2 stands behind him: his way is the free one round (about 500 m), not through E1.1",
      w["E1.2"]["L"] >= 450 and not any(abs(x) < 10 and 60 < z < 230 for x, z in w["E1.2"]["K"]), w)
tac2, sa2, st2 = scene(ours() + [dict(behind[1])])
w2 = GQ.ways(sa2, st2, tac2.own(st2), foes_of(st2))["A1.1"]
check("A4 the main street is free: the short way (200 m) to the same enemy", w2["E1.2"]["L"] <= 210, w2)
got = clear(tac, sa, st)
check("A5 the first enemy of the blocked street (1000 men) cannot be held by 640: the units take the free street to E1.2",
      set(sa.city_tg.values()) == {"E1.2"}, sa.city_tg)
tac3, sa3, st3 = scene(ours() + [dict(behind[0], men=160), dict(behind[1])])
clear(tac3, sa3, st3)
check("A6 the first enemy can be beaten (160 men): the blocked street is taken too, two units per way",
      sorted(sa3.city_tg.values()) == ["E1.1", "E1.1", "E1.2", "E1.2"], sa3.city_tg)
tac4, sa4, st4 = scene([U("A1.1", 0, 90)] + [U("E1.1", 0, 180, side="E"), U("E1.2", 0, 215, side="E")], loop=False)
w4 = GQ.ways(sa4, st4, tac4.own(st4), foes_of(st4))["A1.1"]
check("A7 the unit stands on the same street: the nearer one is his first enemy, no walk planned",
      set(w4) == {"E1.1"} and w4["E1.1"]["direct"], w4)

print("--- B. the orders walk the net")
tac, sa, st = scene(ours() + behind)
got = clear(tac, sa, st)
g = next(g for g in got if g["name"] == "City A1.1")
check("B1 the order is a move to the first street knot, no straight attack through the houses",
      g["task"] == "move" and g["to"][0] < -20 and g["to"][1] < 60, g)
u = st["units"][0]
trail = []
for t in range(101, 400):
    got = clear(tac, sa, tick(st, t))
    for g in got:
        x = next(v for v in st["units"] if v["id"] == g["units"][0])
        to = g["to"] if g["task"] == "move" else [next(v[k] for v in st["units"] if v["id"] == g["target"]) for k in "xz"]
        d = math.hypot(to[0] - x["x"], to[1] - x["z"])
        if d > 5:
            k = min(1.0, 3.5 / d)
            x["x"], x["z"] = x["x"] + (to[0] - x["x"]) * k, x["z"] + (to[1] - x["z"]) * k
    trail.append((u["x"], u["z"]))
off = max(min(STR.edge_dist(e, p) for e in tac.city.streets) for p in trail)
check("B2 the whole walk stays on the streets (at most %.0f m off a street line), reaches E1.2 and strikes" % off,
      off <= 20 and math.hypot(u["x"], u["z"] - 240) < 45 and any(g["task"] == "attack" and g["target"] == "E1.2" for g in got),
      (off, trail[-1], got))
import twai_vil5 as V5  # noqa: E402
asked = []
wc, V5.walk_check = V5.walk_check, lambda tac, st, u, r, e, mode=True: asked.append(u["id"]) or (-60.0, 40.0)
tac, sa, st = scene(ours() + behind)
got = clear(tac, sa, st)
V5.walk_check = wc
check("B3 the existing VIL5 way check decides on the way (detour or hold): its hold point is the order",
      "A1.1" in asked and got[0]["task"] == "move" and got[0]["to"][:2] == [-60.0, 40.0], (asked, got[:1]))
tac, sa, st = scene([U("A1.1", 0, 40), U("A1.2", 5, 40)] + [U("E1.1", 0, 140, side="E", men=100)], loop=False)
used, got = set(), []
sa.clear_step(st, foes_of(st), tac.own(st), used, lambda g, w: got.append(g))
check("B4 clear_step uses the same ways (target E1.1)", got and set(sa.clear.values()) == {"E1.1"}, (got, sa.clear))

print("--- C. barricades, traps, own units, the square")
fx, DPC.foot_extra = DPC.foot_extra, lambda c, ex: {0: 400.0}
tac, sa, st = scene(ours() + [dict(behind[1])])
wb = GQ.ways(sa, st, tac.own(st), foes_of(st))["A1.1"]["E1.2"]
DPC.foot_extra = fx
check("C1 a barricade on the main street costs its break time (twai_dplroute.foot_extra): the way round is shorter now",
      450 <= wb["L"] <= 550 and any(x < -100 for x, _z in wb["K"]), wb)
tr, DPC.trap_ids = DPC.trap_ids, lambda c: {0, 1}
wt = GQ.ways(sa, st, tac.own(st), foes_of(st))["A1.1"]["E1.2"]
DPC.trap_ids = tr
check("C2 traps do not close a street for foot", wt["L"] <= 210, wt)
tac, sa, st = scene(ours() + [U("A1.9", 0, 140), dict(behind[1])])
check("C3 an own unit on the street does not block it",
      GQ.ways(sa, st, tac.own(st), foes_of(st))["A1.1"]["E1.2"]["L"] <= 210)
tac, sa, st = scene(ours() + behind[:1])
sq = GQ.square_way(sa, st, st["units"][0], foes_of(st), tac.city.gates[0])
tac5, sa5, st5 = scene(ours() + behind[:1], loop=False)
check("C4 the way to the square: round by the free streets, False when every way is blocked by a front",
      sq and any(x < -100 for x, _z in sq) and GQ.square_way(sa5, st5, st5["units"][0], foes_of(st5), tac5.city.gates[0]) is False, sq)

import twai_heavyfoot as HV  # noqa: E402
hs, HV.is_heavy_slow = HV.is_heavy_slow, lambda tac, u, sa=None: True
ho, HV.on = HV.on, lambda sa: True
tac, sa, st = scene(ours() + behind)
wh = GQ.ways(sa, st, tac.own(st), foes_of(st))["A1.1"]
HV.is_heavy_slow, HV.on = hs, ho
check("C5 heavy slow foot walks no 500 m way round (existing HV1 rule): only E1.1 in front is its target",
      set(wh) == {"E1.1"}, wh)

print("--- D. no net, switch")
tac6, sa6, st6 = setup(ours() + line, phase="city")
got = clear(tac6, sa6, st6)
check("D1 without a street net the straight lines as before (both enemies, plain attacks)",
      GQ.ways(sa6, st6, tac6.own(st6), foes_of(st6)) is None and sorted(sa6.city_tg.values()) == ["E1.1", "E1.1", "E1.2", "E1.2"]
      and all(g["task"] == "attack" for g in got), sa6.city_tg)
GQ.GQN_ON = False
tac7, sa7, st7 = scene(ours() + line, loop=False)
got = clear(tac7, sa7, st7)
GQ.GQN_ON = True
check("D2 control, switch GQN_ON off: straight attacks, also at the enemy behind the first one",
      set(sa7.city_tg.values()) == {"E1.1", "E1.2"} and all(g["task"] == "attack" for g in got), sa7.city_tg)
check("D3 switch GQN_ON default ON, no error lines", GQ.GQN_ON is True and not any(
    "error" in l for t in (tac, tac2, tac3, tac4, tac5, tac6, tac7) for l in t.logs), [l for l in tac.logs if "error" in l])

print("RESULT gq1c_ways: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
