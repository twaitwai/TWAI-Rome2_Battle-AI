"""test_twai_lnd1q.py - LND1 fix 11.12. (owner 11.12.), four parts, each behind its own switch (all default ON):
A. LND1_BUSY_ON: while a ship is with the game AI planner (way C) every own land unit executes a run move or an attack (a hold,
   halt, keep or no order becomes a run move to its hold point, or beside it and back); none outside the window; attack orders
   kept; the pull rule (LND1_PROBE_PULL_N = 1) is unchanged.
B. LND1_HARB_NOWAIT_ON: a walled city with a harbour inside the walls: the ships land on the free harbour places at once, the
   others wait ready out of tower range and take the next place as soon as a ship there flipped.
C. LND1_NOW_ON: water attack: land at once when most land power is still aboard or fewer than 3 own land units.
D. LND1_GATHER_ON: the landed troops gather where the ships flipped (inland, walled: inside the walls away from the towers),
   then attack together; LND1_SILENT_LOG_ON: one log line per silent branch.
Start: python twai_dev\\tests\\test_twai_lnd1q.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import types

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landatt as LA  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_RULEB_ON = False   # LND1 fix 13.12.: these checks pin the old pull guard (rule B has its own test, test_twai_lnd1rb.py)
import twai_siege as SG  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---- A. busy window ---------------------------------------------------------------------------------------------------
class Ex:
    def __init__(self):
        self.last = {}


def mk():
    lg = []
    t = types.SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append,
                              ship_join={}, elevated=lambda u: False)
    return t, lg


def un(uid, x, z, kind="inf", side="A", bearing=90.0):
    return {"id": uid, "x": float(x), "z": float(z), "kind": kind, "side": side, "men": 100, "routing": False,
            "bearing": bearing}


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def open_window():
    t, lg = mk()
    ship = un("A1.17", 500, 500, "ship")
    j = {"stage": "self", "land": (0.0, 0.0), "off": (500.0, 470.0), "q": (500.0, 400.0), "own": {"step": "probe", "t": 1, "t0": 1, "p": (500.0, 500.0)}}
    t.ship_hand["A1.17"] = j
    units = [ship, un("A1.2", 100, 100), un("A1.3", 200, 200), un("A1.4", 300, 300), un("A1.5", 400, 400),
             un("A1.6", 50, 50), un("A1.7", 600, 600), un("A1.8", 700, 700), un("E1.2", 620, 600, side="E")]
    LND.state(t)
    LND._plan_start(t, stt(units, 10), ship, j, j["own"], "test")
    return t, lg, units, Ex(), j


check("A0 switches default on, pull rule constant unchanged",
      LND.LND1_BUSY_ON and LND.LND1_PROBE_PULL_N == 1 and LND.LND1_BUSY_TAIL_S == 3 and LND.LND1_BUSY_STEP_M == 6.0)
t, lg, units, ex, j = open_window()
ex.last["A1.5"] = ("halt", 410.0, 400.0, 90.0)
ex.last["A1.7"] = ("move", 0.0, 0.0, "run")
orders = {"A1.2": ("halt", 140.0, 100.0, 90.0),       # 40 m from its hold point: a run move to it
          "A1.3": ("halt", 202.0, 200.0, 90.0),       # 2 m from its hold point: runs 6 m toward its facing (east)
          "A1.4": ("attack", "E1.9", "melee"),        # an attack stays
          "A1.6": ("move", 52.0, 50.0, "walk", 90.0),  # arrived at its move target: a hold point
          "A1.8": ("move", 900.0, 700.0, "walk"),     # on its way (200 m to go): active, stays
          "A1.7": ("halt", 600.0, 600.0)}             # a unit next to an enemy fights: untouched
orders["A1.5"] = ("keep",)                            # keep: its last hold point
o1 = LND.hold_all(t, ex, stt(units, 11), dict(orders))
check("A1 a halt 40 m off its point becomes a run move to the point",
      o1["A1.2"][:4] == ("move", 140.0, 100.0, "run"), o1["A1.2"])
check("A2 a halt at its point becomes a run move 6 m beside it toward its facing",
      o1["A1.3"][0] == "move" and o1["A1.3"][3] == "run" and abs(o1["A1.3"][1] - 208.0) < 0.01 and abs(o1["A1.3"][2] - 200.0) < 0.01,
      o1["A1.3"])
check("A3 an attack order stays", o1["A1.4"] == ("attack", "E1.9", "melee"), o1["A1.4"])
check("A4 a keep becomes a run move to its last hold point (it stands 10 m away)",
      o1["A1.5"][:4] == ("move", 410.0, 400.0, "run"), o1["A1.5"])
check("A5 a unit that arrived at its move target is a hold point: run move beside it",
      o1["A1.6"][0] == "move" and o1["A1.6"][3] == "run" and abs(o1["A1.6"][1] - 58.0) < 0.01, o1["A1.6"])
check("A6 a move on its way keeps its order; a unit next to an enemy is not touched",
      o1["A1.8"] == orders["A1.8"] and o1["A1.7"] == orders["A1.7"], (o1["A1.8"], o1["A1.7"]))
check("A7 the ship gets no busy order", "A1.17" not in o1)
check("A8 log: busy window on, once, with the unit and ship counts",
      sum("busy window on" in x for x in lg) == 1 and any("busy window on (4 land units run while 1 ships" in x for x in lg),
      [x for x in lg if "busy" in x])
# the unit at its point arrived at the step point: the next leg goes back
ex.last["A1.3"] = o1["A1.3"]
units2 = [dict(u) for u in units]
for u in units2:
    if u["id"] == "A1.3":
        u["x"] = 208.0
o2 = LND.hold_all(t, ex, stt(units2, 12), dict(orders))
check("A9 arrived at the step point: the next run move goes back to the hold point",
      o2["A1.3"][0] == "move" and abs(o2["A1.3"][1] - 202.0) < 0.01, o2["A1.3"])
o3 = LND.hold_all(t, ex, stt(units2, 13), {k: v for k, v in orders.items() if k != "A1.2"})
check("A10 a unit without any order gets a run move (no hold point: where the window found it)",
      "A1.2" in o3 and o3["A1.2"][0] == "move" and o3["A1.2"][3] == "run", o3.get("A1.2"))
# pull rule: a busy run move is no TWAI order change; a drift still pulls the ship back
s = LND.state(t)
ex.last["A1.2"] = o1["A1.2"]
LND.hold_all(t, ex, stt(units2, 14), {"A1.2": ("halt", 140.0, 100.0, 90.0)})
check("A11 the busy run move is not counted as an own order change", "A1.2" not in s.get("own_chg", set()), s.get("own_chg"))
s["drift"] = {"A1.2": 12}
LND.pull_check(t, stt([un("A1.17", 500, 500, "ship"), un("A1.2", 100, 100)], 15))
check("A12 the pull rule is unchanged: the first drifting land unit takes the ship back (way C retry)",
      s.get("plan_t0") is None and t.ship_hand["A1.17"]["own"].get("step") == "sea"
      and any("army pulled" in x for x in lg), [x for x in lg if "pulled" in x])
# window end: the ship is back (step sea), tail 3 s, then the old orders
o4 = LND.hold_all(t, ex, stt(units2, 16), dict(orders))
check("A13 tail: still busy 1 s after the ship left the planner", o4["A1.2"][0] == "move", o4["A1.2"])
o5 = LND.hold_all(t, ex, stt(units2, 18), dict(orders))
check("A14 after the tail the orders are the tactician's again, off line logged once",
      o5["A1.2"] == orders["A1.2"] and sum("busy window off" in x for x in lg) == 1, (o5["A1.2"], [x for x in lg if "busy" in x]))
t6, lg6, units6, ex6, _j6 = open_window()
LND.LND1_BUSY_ON = False
try:
    o6 = LND.hold_all(t6, ex6, stt(units6, 11), dict(orders))
finally:
    LND.LND1_BUSY_ON = True
check("A15 switch off: the orders are not touched, no busy line", o6["A1.2"] == orders["A1.2"] and not any("busy" in x for x in lg6))
t7, lg7 = mk()
o7 = LND.hold_all(t7, Ex(), stt([un("A1.2", 1, 1)], 5), {"A1.2": ("halt", 1.0, 1.0)})
check("A16 no ship with the planner: nothing changes", o7 == {"A1.2": ("halt", 1.0, 1.0)} and not lg7)


# ---- B. walled harbour ------------------------------------------------------------------------------------------------
class City:
    walled = True
    inside = object()
    pieces = [1]
    plaza = (0.0, 0.0)
    hint_lines = {19: [[(-20.0, 200.0), (20.0, 200.0)]], 36: []}   # harbour quay inside the walls: 2 places (40 m)
    tower_pts = [(0.0, 260.0), (180.0, 180.0), (-180.0, 180.0), (0.0, -260.0)]
    gates = [{"name": "gate S", "pos": (0.0, -260.0)}]

    def is_inside(self, x, z):
        return math.hypot(x, z) <= 260.0

    def wall_dist(self, x, z):
        return abs(math.hypot(x, z) - 260.0)


def vun(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


SHIPS4 = {"A1.20": (-30.0, 700.0), "A1.21": (30.0, 700.0), "A1.22": (-30.0, 780.0), "A1.23": (30.0, 780.0)}


class Walled:
    def __init__(self, n_own, n_his, ships=SHIPS4):
        self.lg = []
        t = self.t = T.Tactician(PF.DB, log=self.lg.append)
        t.battle = {"kind": "siege", "ai": "attacker"}
        t.city = City()
        t.city_ok = None
        t.siege_attack = types.SimpleNamespace(tac=t, phase="assault", open_gates=set())
        self.own = [vun("A1.%d" % (2 + i), "Rom_Hastati", -60.0 + 20 * i, -420.0, "inf") for i in range(n_own)]
        self.sh = {uid: vun(uid, "3c_Aux_Archers", p[0], p[1], "ship") for uid, p in ships.items()}
        self.his = [vun("E1.%d" % (i + 2), "Rom_Hastati", -20.0 + 20 * i, -150.0, "inf") for i in range(n_his)]
        self.out, self.k = {}, 0
        self.groups = []

    def tick(self):
        self.k += 1
        st = PF.mkst(self.own + list(self.sh.values()) + self.his, self.k)
        self.t.last_state = st
        self.groups = LND.attack(self.t, st, [], set())
        self.out[self.k] = list(LND.attack_lines(self.t))
        return self.groups

    def stage(self, uid):
        return (self.t.ship_hand.get(uid) or {}).get("stage")

    def flip(self, uid, x, z):
        u = self.sh[uid]
        u["kind"], u["x"], u["z"] = "inf", float(x), float(z)


w = Walled(6, 2)
for _ in range(3):
    w.tick()
js = w.t.ship_hand
check("B1 walled harbour, enough land troops: mode ships, no waiting for the wall fall",
      any(x.startswith("LND1a: mode ships") for x in w.lg) and not any("mode wait" in x for x in w.lg), [x for x in w.lg if "mode" in x][:2])
check("B2 as many ships land at once as there are free harbour places (2): two sail, two wait",
      sorted(w.stage(u) for u in SHIPS4) == ["queue", "queue", "sail", "sail"], {u: w.stage(u) for u in SHIPS4})
places = {js[u].get("slot") for u in SHIPS4 if w.stage(u) == "sail"}
check("B3 the landing ships take only the two harbour places inside the walls",
      places == {0, 1} and all(City().is_inside(*js[u]["q"]) for u in SHIPS4 if w.stage(u) == "sail"),
      {u: (js[u].get("slot"), js[u].get("q")) for u in SHIPS4 if w.stage(u) == "sail"})
sp = w.t._lnd1a["spot"]
check("B4 the waiting ships stand out of tower range (190 m) in the ready queue",
      len(sp) == 2 and all(d(p, tw) >= SG.ATT_TOWER_RANGE_M for p in sp.values() for tw in City.tower_pts), sp)
check("B5 the waiting ships get no landing line yet", not any(",land," in x for k in w.out for x in w.out[k]
                                                              if x.startswith("o=A1.22") or x.startswith("o=A1.23")))
# A1.20 flips on its place: its unit stands within 25 m of the place, it does not block it
first = [u for u in SHIPS4 if w.stage(u) == "sail"][0]
q0 = js[first]["q"]
w.flip(first, q0[0], q0[1] - 5.0)
for _ in range(2):
    w.tick()
nxt = [u for u in ("A1.22", "A1.23") if w.stage(u) == "sail"]
check("B6 a ship flipped: the next queued ship takes its place at once (the landed unit does not block it)",
      len(nxt) == 1 and js[nxt[0]].get("slot") == js[first].get("slot"), (nxt, js[nxt[0]].get("slot") if nxt else None))
check("B7 log: the place was assigned", any("lands in the harbour at place" in x and nxt[0] in x for x in w.lg if nxt), w.lg[-3:])
LND.LND1_HARB_NOWAIT_ON = False
LND.LND1_NOW_ON = False
LND.LND1_GATHER_ON = False
try:
    w2 = Walled(6, 2)
    for _ in range(3):
        w2.tick()
    check("B8 switch off: the old wait mode, all four ships queue until the walls fall",
          any("mode wait" in x for x in w2.lg) and sorted(w2.stage(u) for u in SHIPS4) == ["queue"] * 4,
          [w2.stage(u) for u in SHIPS4])
finally:
    LND.LND1_HARB_NOWAIT_ON = True
    LND.LND1_NOW_ON = True
    LND.LND1_GATHER_ON = True

# ---- C. land at once ------------------------------------------------------------------------------------------------
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)


def vtac(n_own, n_ships, n_his, ship_pos=(486.0, 251.0)):
    own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] - 250, "inf") for i in range(n_own)]
    sh = [vun("A1.%d" % (20 + i), "Rom_Hastati", ship_pos[0] + 40 * i, ship_pos[1], "ship") for i in range(n_ships)]
    his = [vun("E1.%d" % (i + 2), "Rom_Hastati", PZ[0] - 60 + 25 * i, PZ[1] + 10.0, "inf") for i in range(n_his)]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (PZ[0], PZ[1] - 250), PZ
    t.plan = {"intent": "Default plan: attack.", "posture": "attack"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    t.roles = {u["id"]: "line1" for u in own}
    return t, lg, own, sh, his


def mode_of(n_own, n_ships, n_his, now=True):
    t, lg, own, sh, his = vtac(n_own, n_ships, n_his)
    st = PF.mkst(own + sh + his, 1)
    LND.LND1_NOW_ON = now
    try:
        return LA._mode(t, st, False), lg
    finally:
        LND.LND1_NOW_ON = True


m1, l1 = mode_of(6, 1, 0)
check("C1 village, many land troops, one ship: mode none (the game AI keeps it)", m1 == "none", (m1, l1[-1:]))
m2, l2 = mode_of(2, 1, 0)
check("C2 two own land units, nothing to fight: land now (fewer than 3)", m2 == "few" and "land now" in l2[-1], (m2, l2[-1:]))
m3, l3 = mode_of(3, 8, 0)
check("C3 most of the land power still aboard: land now", m3 == "few", (m3, l3[-1:]))
m4, _l4 = mode_of(2, 1, 0, now=False)
check("C4 switch off: the old rule (nothing to fight: none)", m4 == "none", m4)
m5, _l5 = mode_of(6, 1, 0, now=True)
tw, lgw = Walled(1, 0), None
tw.tick()
check("C5 walled harbour with 1 land unit: the harbour places at once, not rule 1 and not wait",
      any("mode ships" in x and "land now" in x for x in tw.lg), [x for x in tw.lg if "mode" in x][:1])

# ---- D. gather, silent logs ---------------------------------------------------------------------------------------------
def gather_scene(n_ships=3, flip_ids=("A1.20",), gather=True):
    t, lg, own, sh, his = vtac(3, n_ships, 0)
    for u in sh:
        t.ship_hand[u["id"]] = {"stage": "game", "t": 0, "how": "x", "pg": (u["x"], u["z"]), "lnd1a": "few",
                                "q": (u["x"], u["z"] + 20.0), "land": (u["x"], u["z"] + 80.0), "off": (u["x"], u["z"]),
                                "p0": (u["x"], u["z"]), "up": 0, "n": 0, "chk": 0, "pc": (u["x"], u["z"]), "far": 0.0}
    t.ship_known = {u["id"] for u in own + sh}
    return t, lg, own, sh


def run(t, own, sh, ticks, flips):
    """flips: {tick: [ship ids]}: the ship becomes a land unit at its place this tick."""
    res = []
    for k in range(1, ticks + 1):
        for uid in flips.get(k, ()):
            for u in sh:
                if u["id"] == uid:
                    u["kind"] = "inf"
        t._qk = getattr(t, "_qk", 0) + 1
        st = PF.mkst(own + sh, t._qk)
        used = set()
        res.append(t.ship_handover(st, used))
    return res


t, lg, own, sh = gather_scene(3)
run(t, own, sh, 2, {1: ["A1.20"]})
jn = t.ship_join.get("A1.20") or {}
fx = [u for u in sh if u["id"] == "A1.20"][0]
check("D1 a landed unit of an attack ship joins the gather, not the army point", jn.get("gather") is True, jn)
check("D2 the gather point is 60 m inland of where the ship flipped", abs(d(jn["to"], (fx["x"], fx["z"])) - LND.LND1_GATHER_INLAND_M) < 1.0
      and jn["to"][1] > fx["z"], (jn.get("to"), (fx["x"], fx["z"])))
check("D3 log: gather at (x, z) ... attack together", any(x.startswith("LND1a: gather at") and "attack together" in x for x in lg),
      [x for x in lg if "gather" in x])
res = run(t, own, sh, 6, {})
check("D4 two ships still out: the landed unit holds at the gather (a Join group to the point every tick)",
      "A1.20" in t.ship_join and any(g["name"] == "Join A1.20" and g["to"] == list(jn["to"]) for g in res[-1]), res[-1][:1])
# a second ship flips later: 2 of 3 ships flipped, both units at the point: 67 % of the power is there
t2, lg2, own2, sh2 = gather_scene(3)
run(t2, own2, sh2, 2, {1: ["A1.20"]})
run(t2, own2, sh2, 1, {1: ["A1.21"]})
pt2 = t2.ship_join["A1.20"]["to"]   # the point moved with the second flip: both units walk to the new point
for u in sh2:
    if u["id"] in ("A1.20", "A1.21"):
        u["x"], u["z"] = pt2[0] + (3.0 if u["id"] == "A1.21" else 0.0), pt2[1]
run(t2, own2, sh2, 3, {})
check("D5 60 % of the power at the point (2 of 3 ships): the gather opens, attack together, the join list is empty",
      not t2.ship_join and any("opens" in x and "attack together" in x for x in lg2), ([x for x in lg2 if "gather" in x][-1:], t2.ship_join))
t3, lg3, own3, sh3 = gather_scene(2)
run(t3, own3, sh3, 2, {1: ["A1.20"]})
before = dict(t3.ship_join)
run(t3, own3, sh3, 3, {})
check("D6 the other ship is far out and 50 % only: still holding", "A1.20" in t3.ship_join and before, t3.ship_join)
t3k = [x for x in lg3 if "gather" in x]
run(t3, own3, sh3, 0, {})
st = PF.mkst(own3 + sh3, 1 + LND.LND1_GATHER_LATE_S + 1)
t3.ship_handover(st, set())
check("D7 the last ship is 90 s late: the gather opens (logged with the reason)",
      not t3.ship_join and any("behind the first flip" in x for x in lg3), [x for x in lg3 if "gather" in x][-1:])
LND.LND1_GATHER_ON = False
try:
    t4, lg4, own4, sh4 = gather_scene(3)
    run(t4, own4, sh4, 2, {1: ["A1.20"]})
finally:
    LND.LND1_GATHER_ON = True
j4 = t4.ship_join.get("A1.20") or {}
check("D8 switch off: no gather, the unit runs to the army point as before",
      j4 and not j4.get("gather") and not any("gather" in x for x in lg4), (j4, [x for x in lg4 if "gather" in x]))

# walled gather: inside the walls, away from the towers
w3 = Walled(6, 2)
w3.tick()
w3.tick()
f0 = [u for u in SHIPS4 if w3.stage(u) == "sail"][0]
q0 = w3.t.ship_hand[f0]["q"]
w3.flip(f0, q0[0], q0[1] - 4.0)
w3.tick()
w3.tick()
g3 = (w3.t.ship_join.get(f0) or {})
pt = g3.get("to")
base_c = (q0[0], q0[1] - 4.0)
td = lambda p: min(d(p, tw) for tw in City.tower_pts)  # noqa: E731
check("D9 walled: the gather point lies inside the walls and no nearer to a tower than the plain inland point",
      pt is not None and City().is_inside(*pt) and td(pt) >= td((base_c[0], base_c[1] - 60.0)) - 0.5, (pt, g3))

# silent branches: one log line each, once
t5, lg5, own5, sh5, his5 = vtac(3, 1, 1)
t5.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
V.state(t5)["model"] = None
st5 = PF.mkst(own5 + sh5 + his5, 1, phase="deploy")
LA.groups(t5, st5, [], set())
LA.groups(t5, st5, [], set())
st5b = PF.mkst(own5 + sh5 + his5, 2)
LA.groups(t5, st5b, [], set())
LA.groups(t5, st5b, [], set())
sil = [x for x in lg5 if "silent branch" in x]
check("D10 silent returns log once per branch (deploy phase, no village or city model)",
      len(sil) == 2 and "deploy" in sil[0] and "no_model" in sil[1], sil)
t6b, lg6b, own6, sh6, his6 = vtac(3, 1, 1)
t6b.battle = {"kind": "field", "ai": "defender"}
LA.groups(t6b, PF.mkst(own6 + sh6 + his6, 2), [], set())
check("D11 not the attacker: logged once", sum("not_attacker" in x for x in lg6b) == 1, lg6b)
LND.LND1_SILENT_LOG_ON = False
try:
    t7b, lg7b, o7b, s7b, h7b = vtac(3, 1, 1)
    t7b.battle = {"kind": "field", "ai": "defender"}
    LA.groups(t7b, PF.mkst(o7b + s7b + h7b, 2), [], set())
finally:
    LND.LND1_SILENT_LOG_ON = True
check("D12 switch off: no silent-branch line", not any("silent" in x for x in lg7b), lg7b)
t8, lg8, own8, sh8, his8 = vtac(6, 1, 2)
mode_t = LA._mode(t8, PF.mkst(own8 + sh8 + his8, 1), False)
LA.state(t8)["mode"] = "none"
LA.groups(t8, PF.mkst(own8 + sh8 + his8, 3), [], set())
check("D13 mode none: logged as a silent branch", any("silent branch mode_none" in x for x in lg8), [x for x in lg8 if "silent" in x])
errs = [x for x in lg + lg2 + lg3 + lg5 + w.lg + w3.lg if "error" in x.lower() and ("LND1" in x)]
check("D14 no LND1 error line in any scene", not errs, errs[:3])

# LND1 fix 12.12. (3): the busy run leg (6 m) must leave the executor although it moved less than RESEND_MOVE (25 m)
import twai_exec as XQ  # noqa: E402
exq = XQ.Executor()
prevq = ("move", 50.0, -170.0, "run", 0.0)
legq = ("move", 50.0, -164.0, "run", 0.0)
exq.last["A1.1"] = prevq
uq = {"id": "A1.1", "x": 50.0, "z": -170.0, "moving": False, "men": 100}
check("busy fix 12.12. (3): a plain 6 m move stays below RESEND_MOVE (not sent)", not exq.changed("A1.1", legq, uq, 10))
LND.BUSY_SENT["A1.1"] = legq
check("busy fix 12.12. (3): the busy run leg of this tick goes out", exq.changed("A1.1", legq, uq, 10) is True)
exq.last["A1.1"] = legq
check("busy fix 12.12. (3): the same leg is not sent again every tick", not exq.changed("A1.1", legq, uq, 11))
LND.BUSY_SENT.clear()

# owner 12.12. (test only): without the pull test file the guard works as before
_tq = types.SimpleNamespace()
check("pull test file 12.12.: no file, guard as before", LND._pull_free(_tq, {"tick": 5}) is False)

print("RESULT lnd1q: %d failures" % len(fails))
sys.exit(len(fails))
