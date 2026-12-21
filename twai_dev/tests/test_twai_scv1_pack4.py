"""test_twai_scv1_pack4.py - SCV1 fix 21.12. part 5 (owner: no flicker): a pack that said yes and rides in keeps its yes
with every pack rider counted (twai_forecast whole=) until the ratio falls below SCV1_PACK_KEEP_R 0.7; then it rides back to
its gather point (no withdraw while own foot fights inside). Harness of test_twai_scv1_pack3.py.

Part 3 header: - SCV1 fix 21.12. part 3 (owner game test 21.12., eastern_port_b: the riders never rode into the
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
    CALLS.append((x["id"], tuple(k.get("whole") or ())))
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


def new_f(**ratio):
    ta, sa = new(**ratio)
    SCV._mem(sa)["taken"] = {"Northeast gate": True}
    return ta, sa


INF = [un("A1.4", 60, -330, 50, role="spear_inf"), un("A1.5", 0, -320, 60, role="spear_inf")]
AT = [dict(u, x=72.0 + 3 * i, z=-230.0) for i, u in enumerate(RID)]     # the pack gathered 70 m before E1.13


def run(sa, army, t0, t1, ratio=None):
    out = {}
    for t in range(t0, t1):
        if ratio is not None:
            RATIO["E1.13"] = ratio
        out[t] = tick(sa, army, t)
    return out


print("--- K. a committed pack keeps its yes")
ta, sa = new_f(**{"E1.13": 1.5})
run(sa, ARMY + INF, 100, 112)
run(sa, [GEN] + AT + BOW + INF, 112, 115)
n0 = len(CALLS)
res = run(sa, [GEN] + AT + BOW + INF, 115, 140, 0.8)
later = CALLS[n0:]
check("K1 committed, ratio 0.8 (under 0.9, over 0.7): still yes, all 9 ride on, the forecast counts the whole pack",
      all(len([g for g in res[t][1] if g["name"].startswith("Rider pack")]) == 9 for t in res) and later
      and all(c[0] == "E1.13" and len(c[1]) == 8 for c in later) and not any(r for r, _g in res.values()), (later, ta.logs[-2:]))
res = run(sa, [GEN] + AT + BOW + INF, 140, 175, 0.5)
back = [g for r, gs in res.values() for g in gs if "gather point" in g["why"]]
check("K2 ratio 0.5: no, the pack rides back to its gather point, and with own foot inside the army never withdraws",
      back and all(tuple(round(v) for v in g["to"]) == (72, -230) for g in back) and not any(r for r, _g in res.values())
      and any("back to the gather point" in s for s in ta.logs), (len(back), ta.logs[-2:]))
ta, sa = new(**{"E1.13": 1.5})
run(sa, ARMY, 100, 103)
check("K3 an uncommitted decision counts only the forecast's own riders (no whole pack)", CALLS and not CALLS[0][1], CALLS[:2])

print("RESULT scv1_pack4: %s (%d failures)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
