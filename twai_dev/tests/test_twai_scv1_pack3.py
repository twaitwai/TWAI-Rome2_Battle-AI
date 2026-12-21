"""test_twai_scv1_pack3.py - SCV1 fix 21.12. part 3 (owner game test 21.12., eastern_port_b: the riders never rode into the
city). The Northeast gate was open and its area clear, but every front inside held spears, so the street net refused every
single rider ("no open way to a pinned enemy", 32 admitted, 32 gave the gate back) and rh_pack asked no question because
the gate area was empty. Now the pack weighs the fronts in the city (switch SCV1_PACK_IN_ON): it rides in as one or the
army withdraws. Synthetic street net as in the game test (three square areas in a row), stub tactician, the real
Spread._cav_step, is_open and twai_cityatt.step: runs without map data.
Start: python twai_dev\\tests\\test_twai_scv1_pack3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import sys

import twai_cityatt as CAT
import twai_siegecav as SCV
import twai_streets as STR

fails, ALLLOGS = [], []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


SCV.STR1M.ratio_power = lambda tac, u: float(u.get("men") or 0)
SCV.CA.is_spear = lambda tac, e: e.get("role") == "spear_inf"
RATIO = {"def": 0.4}          # enemy id -> ratio of the stubbed forecast
CALLS = []


def fake_decide(tac, st, u, x, foes, own, mates=(), who="", **k):
    CALLS.append(x["id"])
    tac.__dict__["_fc_esc"] = RATIO.get("esc")
    r = RATIO.get(x["id"], RATIO["def"])
    return r >= 1.3, r


SCV.FC.decide = fake_decide
GU = {"ok": True}
__import__("twai_giveup").contact_ok = lambda tac, st: GU["ok"]

# wall at z = 0, city z < 0. Node 1 inside the gate, 2 and 3 on the ways round, the square areas 17 - 15 - 16 in a row
NODES = {1: (0, -40), 2: (100, -150), 3: (-100, -150), 16: (70, -300), 15: (0, -260), 17: (-70, -300)}
EDGES = [(1, 1, 2), (2, 1, 3), (3, 2, 16), (4, 3, 17), (5, 16, 15), (6, 15, 17)]
GATE = {"name": "Northeast gate", "k": 10, "pos": (0.0, 0.0), "outside": (0.0, 30.0)}


class City:
    plaza = (0.0, -260.0)
    gates = [GATE]
    nodes = {n: {"c": c} for n, c in NODES.items()}
    links = []
    streets = [{"id": i, "a": a, "b": b, "kind": "street", "width": 25.0, "line": [NODES[a], NODES[b]],
                "len": math.dist(NODES[a], NODES[b]),
                "pt": ((NODES[a][0] + NODES[b][0]) / 2, (NODES[a][1] + NODES[b][1]) / 2)} for i, a, b in EDGES]

    def is_inside(self, x, z):
        return z < 0

    def node_at(self, x, z, near_m=None):
        n = min(NODES, key=lambda k: math.dist(NODES[k], (x, z)))
        return n if math.dist(NODES[n], (x, z)) <= (near_m or 30.0) else None


class Db:
    @staticmethod
    def get(typ):
        return {"speed_run": 10.0}

    @staticmethod
    def role_of(u):
        return u["role"]


class Tac:
    def __init__(self):
        self.logs, self.city, self.withdrawn, self.db, self.poshist = [], City(), set(), Db(), {}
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
        ALLLOGS.append(s)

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

    def way_in(self, g):
        return [(0.0, 30.0), (0.0, -20.0), (0.0, -260.0)]


def un(uid, x, z, men=100, kind="inf", role="melee_inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": role, "x": float(x), "z": float(z), "men": men, "routing": False,
            "visible": True, "role": role, "general": uid == "A1.1", "bearing": 0.0, "width": 20.0}


GEN = un("A1.1", 0, 90, 40, "cav", "general")
RID = [un("A1.%d" % (9 + i), -80 + 20 * i, 60, 80 - i, "cav", "melee_cav") for i in range(9)]
BOW = [un("A1.6", 0, 120, 128, "inf", "missile_inf")]
SPEAR = un("A1.4", 0, 40, 125, role="spear_inf")
FOES = [un("E1.2", -72, -300, 160, role="spear_inf"), un("E1.1", -80, -305, 80, "cav", "melee_cav"),
        un("E1.4", 0, -262, 155, role="spear_inf"), un("E1.8", 10, -258, 130, role="missile_inf"),
        un("E1.13", 72, -300, 160, role="spear_inf"), un("E1.14", 60, -305, 130, role="missile_inf")]
ARMY = [GEN] + RID + BOW


def tick(sa, units, t, foes=None):
    """One siege tick as twai_siege.step does it: the withdraw / pack hook first, then the street net for the riders."""
    st = {"tick": t, "units": [dict(u) for u in units + (FOES if foes is None else foes)], "vehicles": {}, "buildings": {}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    gs, used = [], set()

    def add(g, why):
        gs.append(dict(g, why=why))
        used.update(g["units"])
    own, en = [u for u in st["units"] if u["side"] == "A"], [u for u in st["units"] if u["side"] == "E"]
    if CAT.step(sa, st, own, en, add):
        return True, gs
    if SCV.is_open(sa, st, en, GATE):
        sa.spread.cav_step(sa, st, en, [u for u in own if u["kind"] == "cav" and not u["general"]], used, add, GATE)
    return False, gs


def pack(gs):
    return [g for g in gs if g["name"].startswith("Rider pack")]


def new(**ratio):
    RATIO.clear()
    RATIO.update({"def": 0.4}, **ratio)
    ta = Tac()
    CALLS.clear()
    return ta, SA(ta)


print("--- A. the game test: gate open and clear, spears on every front inside")
SCV.SCV1_PACK_IN_ON = False
ta, sa = new()
res = [tick(sa, ARMY, t) for t in range(100, 130)]
check("A1 switch off = the game test: 30 s, every rider waits outside (no open way), no decision, no withdraw",
      not any(r for r, _g in res) and not any(pack(g) for _r, g in res) and not CALLS
      and all("no open way to a pinned enemy" in g["why"] for g in res[-1][1]) and len(res[-1][1]) == 9, res[-1])
SCV.SCV1_PACK_IN_ON = True
ta, sa = new(**{"E1.2": 1.1, "E1.13": 1.2})
tick(sa, ARMY, 100)
r, gs = tick(sa, ARMY, 101)
P = pack(gs)
check("A2 the pack decides on the tick after the first refusal (within 10 s)", len(CALLS) == 1 and len(P) == 9, (CALLS, gs))
check("A3 E1.13 and E1.2 are equally near, E1.4 behind them has no street free of other spears and is not weighed",
      set(CALLS) <= {"E1.2", "E1.13"}, CALLS)
check("A4 all 9 riders (not the general, not the archers) ride together", sorted(g["units"][0] for g in P) == sorted(
    u["id"] for u in RID), P)
check("A5 they ride by the gate and the streets, not straight at the enemy", all(
    g["task"] == "move" and tuple(g["waypoints"][0]) in ((0.0, 30.0), (0.0, -20.0)) and len(g["waypoints"]) >= 4 for g in P) and len(P) == 9, P)
check("A6 one log line, it names the front and the reason", sum("SCV1 fix rider pack: " in s and "the street net refuses single riders"
      in s and "rides in" in s for s in ta.logs) == 1, ta.logs)

print("--- B. which front")
ta, sa = new(**{"E1.13": 1.0})
tick(sa, ARMY, 100)
r, gs = tick(sa, ARMY, 101)
check("B1 the front at E1.2 is too strong (0.4), the one at E1.13 is not (1.0, bar 0.9): the pack takes E1.13",
      len(pack(gs)) == 9 and all(tuple(g["to"]) == (72.0, -300.0) for g in pack(gs)), gs)
ok = all(tick(sa, ARMY, t)[1] and tuple(pack(tick(sa, ARMY, t)[1])[0]["to"]) == (72.0, -300.0) for t in range(102, 125))
check("B2 it stays at that front over the next decisions (no flicker)", ok and set(CALLS[2:]) == {"E1.13"}, CALLS)
ta, sa = new(**{"E1.2": 5.0, "E1.13": 5.0, "esc": False})
tick(sa, ARMY, 100)
r, gs = tick(sa, ARMY, 101)
check("B3 FC found no escape: a no at any ratio", not pack(gs), gs)

print("--- C. the ride")
ta, sa = new(**{"E1.13": 1.5})
tick(sa, ARMY, 100)
tick(sa, ARMY, 101)
near = [dict(u, x=85.0 + i, z=-235.0) if i < 3 else dict(u) for i, u in enumerate(RID)]
r, gs = tick(sa, [GEN] + near + BOW, 105)
by = {g["units"][0]: g for g in gs}
check("C1 the first three are 65 m before the front: they hold for the others, the rest rides on", all(
    by[u["id"]]["task"] == "halt" for u in near[:3]) and all(by[u["id"]]["task"] == "move" for u in near[3:]), gs)
r, gs = tick(sa, [GEN] + near + BOW, 121)
by = {g["units"][0]: g for g in gs}
check("C2 after SCV1_HOLD_S the near ones attack", all(by[u["id"]].get("target") == "E1.13" for u in near[:3]), gs)
ta, sa = new(**{"E1.13": 1.5})
tick(sa, ARMY, 100)
tick(sa, ARMY, 101)
allin = [dict(u, x=70.0 + 2 * i, z=-230.0) for i, u in enumerate(RID)]
r, gs = tick(sa, [GEN] + allin + BOW, 106)
check("C3 the whole pack is there: all attack at once", len(pack(gs)) == 9 and all(g.get("target") == "E1.13" for g in pack(gs)), gs)
allin[0].update(x=46.0, z=-305.0)
r, gs = tick(sa, [GEN] + allin + BOW, 107)
by = {g["units"][0]: g for g in gs}
check("C4 a rider in melee with E1.14 only fights E1.14, no pull out of its melee (NR1)", by["A1.9"].get("target") == "E1.14"
      and by["A1.9"]["task"] == "attack", by["A1.9"])
back = [dict(u, x=0.0, z=-15.0) for u in RID]
ta, sa = new(**{"E1.13": 1.5})
tick(sa, ARMY, 100)
tick(sa, ARMY, 101)
r, gs = tick(sa, [GEN] + back + BOW, 104)
check("C5 inside the gate: the gate points are behind them and never ordered again", all(
    (0.0, 30.0) not in [tuple(q) for q in g["waypoints"]] for g in pack(gs)) and len(pack(gs)) == 9, gs)

print("--- D. too weak: the army withdraws")
ta, sa = new()
res = {t: tick(sa, ARMY, t) for t in range(100, 113)}
check("D1 first no at 101 s: the riders wait, no withdraw before 10 s", not any(res[t][0] for t in range(100, 111))
      and not any(pack(res[t][1]) for t in range(100, 111)), CALLS)
check("D2 second no: the army withdraws at 111 s (SG1 path)", res[111][0] is True and all(
    g["task"] == "withdraw" for g in res[111][1]) and len(res[111][1]) == len(ARMY), res[111])
check("D3 logged once: too weak, then withdraws", sum("too weak, decision again" in s for s in ta.logs) == 1 and sum(
    "the army withdraws (SCV1 rider pack)" in s for s in ta.logs) == 1, ta.logs)

print("--- E. when there is no such question")
ta, sa = new(**{"E1.14": 9.0})
soft = [un("E1.14", 60, -305, 130, role="missile_inf")]
for t in range(100, 105):
    r, gs = tick(sa, ARMY, t, soft)
check("E1 a front without spears: the street net sends the riders as before, no pack decision", not pack(gs)
      and not any("SCV1 fix rider pack: " in s for s in ta.logs) and any("rides by the streets" in s for s in ta.logs), (CALLS, ta.logs[-4:]))
ta, sa = new(**{"E1.2": 9.0, "E1.13": 9.0})
for t in range(100, 105):
    r, gs = tick(sa, ARMY + [SPEAR], t)
check("E2 a fit spear unit at the gate (no bypass): no pack decision, the foot goes first", not CALLS and not pack(gs)
      and not ta._scv1_rh["bypass"], CALLS)
ta, sa = new(**{"E1.30": 1.5})
tick(sa, ARMY, 100)
r, gs = tick(sa, ARMY, 101, FOES + [un("E1.30", 5, -25, 100, role="spear_inf")])
check("E3 an enemy in the gate area goes first (the old gate area rule)", CALLS == ["E1.30"] and all(
    g.get("target") == "E1.30" for g in pack(gs)) and pack(gs), (CALLS, gs))
def new_f(**ratio):
    ta, sa = new(**ratio)
    SCV._mem(sa)["taken"] = {"Northeast gate": True}      # the foot held the gate area on its way in
    return ta, sa


print("--- F. own fit foot fights inside (03:43:38: A1.4 and A1.5 at the square, 300 m from the gate)")
INF = [un("A1.4", 60, -330, 50, role="spear_inf"), un("A1.5", 0, -320, 60, role="spear_inf")]   # 335 m and 320 m away;
#      few men: the stub weighs by men only, in the game test the riders had 94 % of the power
ta, sa = new_f()
res = {t: tick(sa, ARMY + INF, t) for t in range(100, 160)}
SCV.SCV1_PACK_IN_ON = False
off = SCV.foot_out(ta, {}, INF[0])
SCV.SCV1_PACK_IN_ON = True
check("F1 foot deep inside is fit, never far: no bypass; the switch off counts it as far (the old rule)",
      "335 m" in off and ta._scv1_rh["fit"] == 2 and not ta._scv1_rh["bypass"]
      and not any("no gate foot" in s for s in ta.logs[:-1]), (off, ta._scv1_rh))
check("F2 too weak with foot inside: asked after 10 s of refusals, the riders wait, a minute of no never withdraws",
      len(CALLS) >= 8 and not any(r for r, _g in res.values()) and not any(pack(g) for _r, g in res.values())
      and sum("own foot fights inside, the riders wait" in s for s in ta.logs) == 1, (len(CALLS), ta.logs[-3:]))
ta, sa = new_f(**{"E1.13": 1.0})
res = {t: tick(sa, ARMY + INF, t) for t in range(100, 125)}
first = min([t for t in res if pack(res[t][1])] or [0])
check("F3 strong enough with foot inside: the pack rides in 10 s after the first refusal, riders only", 110 <= first <= 111
      and sorted(g["units"][0] for g in pack(res[first][1])) == sorted(u["id"] for u in RID), first)
broken = [dict(u, routing=True) for u in INF]
ta, sa = new_f()
for t in range(100, 130):
    tick(sa, ARMY + INF, t)
res = {t: tick(sa, ARMY + broken, t)[0] for t in range(130, 155)}
first = min([t for t in res if res[t]] or [0])
check("F4 the foot inside breaks: two new no decisions without it (10 s at least), then the army withdraws", 140 <= first <= 151, first)
check("E4 no error line in any run", not any("error" in s for s in ALLLOGS), [s for s in ALLLOGS if "error" in s][:3])

print("RESULT scv1_pack3: %s (%d failures)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
