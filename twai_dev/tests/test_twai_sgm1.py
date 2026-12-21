"""test_twai_sgm1.py - SGM1 (owner game test 21.12.): siege attack, own missiles keep out of tower range unless an assault
works at the wall (twai_siegemiss.py, hook in twai_siege.SiegeAttack._other_groups). Synthetic city, no map data needed.
Start: python twai_dev\\tests\\test_twai_sgm1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math

import twai_siege as SG
import twai_siegemiss as SGM

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class City:
    """South wall z = 0 from x -300 to 300 (outside = south), the city lies north (z > 0), two towers on the wall."""
    def __init__(self, towers):
        self.wall_segs = [((-300.0, 0.0), (300.0, 0.0))]
        self.tower_pts = list(towers)
        self.gates = [{"name": "South gate", "pos": (0.0, 0.0), "k": 2}]
        self.plaza = (0.0, 200.0)

    def is_inside(self, x, z):
        return z > 0


class DB:
    def get(self, typ):
        return {} if typ == "spears" else {"missile": {"range": 150}}


class Tac:
    def __init__(self, towers):
        self.city, self.db, self.logs, self.units = City(towers), DB(), [], []

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def elevated(self, e):
        return bool(e.get("up"))

    def ask(self, *a):
        pass


def U(uid, x, z, kind="ranged", side="A", up=False):
    return {"id": uid, "side": side, "type": "x", "kind": kind, "x": float(x), "z": float(z), "men": 100, "up": up}


STAGE, FWD, LAT = (0.0, -300.0), (0.0, 1.0), (1.0, 0.0)
TOW_NEAR = [(-60.0, 0.0), (60.0, 0.0)]       # the owner test: towers beside the gate
TOW_FAR = [(-600.0, 0.0), (600.0, 0.0)]      # towers far from the place
GATE = {"name": "South gate", "pos": (0.0, 0.0), "k": 2}


def setup(towers, miss_pos, others=(), foes=(), tick=100, phase="assault"):
    tac = Tac(towers)
    sa = SG.SiegeAttack(tac)
    sa.phase = phase
    miss = [U("A1.%d" % (6 + i), x, z) for i, (x, z) in enumerate(miss_pos)]
    st = {"tick": tick, "units": miss + list(others) + list(foes), "vehicles": {}}
    sa.on_wall = lambda st_: [u for u in tac.own(st_) if u.get("up")]
    return tac, sa, st, miss


def orders(sa, st, miss, foes=(), opened=()):
    out = []
    for i, u in enumerate(miss):
        out.append(SGM.missile_order(sa, st, u, i, miss, STAGE, FWD, LAT, GATE, list(foes), list(opened)))
    return out


def pts(os_):
    return [tuple(o[0]["to"]) for o in os_ if o and o[0]["task"] == "move"]


def free_of_towers(sa, ps):
    return all(SGM.tower_ok(sa, p) for p in ps)


print("--- 1. no ram, ladder or tower at the wall: no move-up into tower range (the owner bug)")
tac, sa, st, miss = setup(TOW_NEAR, [(0, -300), (40, -300), (-40, -300)])
o = orders(sa, st, miss)
check("three missiles at the staging line get an order, every point out of tower range (the old cover point is not)",
      all(x is not None for x in o) and free_of_towers(sa, pts(o)) and not SGM.tower_ok(sa, (0.0, -SG.ATT_MISSILE_COVER_M)), o)
check("log line names the rule", any(l.startswith("SGM1: ") for l in tac.logs), tac.logs)

tac, sa, st, miss = setup(TOW_NEAR, [(0, -120)])
o = orders(sa, st, miss)
check("a missile unit inside tower range with nothing to cover walks back out", pts(o) and free_of_towers(sa, pts(o)), o)

print("--- 2. full step guard: _other_groups in assault, breach and city phase never sends a missile into tower range")
res = []
for ph in ("assault", "breach", "city"):
    tac, sa, st, miss = setup(TOW_NEAR, [(0, -300), (40, -300), (-40, -300)], phase=ph)
    groups = []

    def add(g, why):
        groups.append(g)
    sa.cover_point = lambda sec: (0.0, -SG.ATT_MISSILE_COVER_M)
    sec = {"docks": [], "gate": GATE, "stage": STAGE}
    try:
        sa._other_groups(sec, [], tac, miss, set(), STAGE, FWD, LAT, add, GATE, tac.city, [], st, [], None, [], [], groups)
        mv = [tuple(g["to"]) for g in groups if g.get("task") == "move" and g["name"].startswith("Missiles")]
        res.append((ph, len(mv) == 3 and free_of_towers(sa, mv), mv))
    except Exception as ex:  # noqa
        res.append((ph, False, repr(ex)))
check("phases assault, breach, city: 3 missile moves each, all out of tower range", all(r[1] for r in res), res)

print("--- 3. a ram at the gate: they cover THAT place")
ram = U("A1.2", 0, -12, kind="inf")
tac, sa, st, miss = setup(TOW_FAR, [(0, -300), (60, -300)], others=[ram])
sa.jobs["A1.2"] = {"what": "gate", "k": 2, "pos": (0.0, 0.0), "since": 90, "start_d": 100}
o = orders(sa, st, miss)
sp = pts(o)
check("both get a spot that covers the gate (within 0.9 of range 150), out of tower range", len(sp) == 2
      and all(math.hypot(p[0], p[1]) <= 135.0 for p in sp) and free_of_towers(sa, sp), sp)
check("two spots at least SGM1_SPOT_GAP_M apart", len(sp) == 2 and math.hypot(sp[0][0] - sp[1][0], sp[0][1] - sp[1][1]) >= SGM.SGM1_SPOT_GAP_M, sp)

tac, sa, st, miss = setup(TOW_NEAR, [(0, -300)], others=[ram])
sa.jobs["A1.2"] = {"what": "gate", "k": 2, "pos": (0.0, 0.0), "since": 90, "start_d": 100}
o = orders(sa, st, miss)
check("towers beside the gate: no safe covering spot, it enters only now and the log says why",
      pts(o) and not free_of_towers(sa, pts(o)) and any("only while it works" in l for l in tac.logs), tac.logs)

print("--- 4. the assault ends or never reaches the wall")
far_ram = U("A1.2", 0, -200, kind="inf")
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[far_ram])
sa.jobs["A1.2"] = {"what": "gate", "k": 2, "pos": (0.0, 0.0), "since": 90, "start_d": 200}
no_work = SGM.places(sa, st, [], {"A1.6"}) == []
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[ram])
sa.jobs["A1.2"] = {"what": "gate", "k": 2, "pos": (0.0, 0.0), "since": 90, "start_d": 100}
check("a ram 200 m from the gate is no working place, 12 m from it is", no_work and len(SGM.places(sa, st, [], {"A1.6"})) == 1)
sa.jobs.clear()
st2 = dict(st, tick=110)
held = len(SGM.places(sa, st2, [], {"A1.6"})) == 1
st3 = dict(st, tick=100 + SGM.SGM1_HOLD_S + 5)
check("10 s after the job ended the place is still held, after the hold time it is gone", held and SGM.places(sa, st3, [], {"A1.6"}) == [])
o = orders(sa, st3, miss)
check("then the missile walks back to its staging slot", pts(o) and abs(pts(o)[0][1] + 285.0) < 1.0, o)

print("--- 5. docked piece, vehicle, men on the wall, open gate")
tower_crew = U("A1.3", 5, -8, kind="inf")
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[tower_crew])
sa.docked[7] = {"pos": (10.0, 0.0), "to": (10.0, 5.0), "since": 80, "by": "A1.3", "sent": 0}
dk_on = len(SGM.places(sa, st, [], {"A1.6"})) == 1
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[U("A1.3", 5, -150, kind="inf")])
sa.docked[7] = {"pos": (10.0, 0.0), "to": (10.0, 5.0), "since": 80, "by": "A1.3", "sent": 0}
check("a docked tower works with its crew at it, not when the crew is 150 m away", dk_on and SGM.places(sa, st, [], {"A1.6"}) == [])
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[U("A1.3", 100, -20, kind="inf")])
st["vehicles"] = {1: {"x": 100.0, "z": -10.0}}
veh_on = len(SGM.places(sa, st, [], {"A1.6"})) == 1
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[U("A1.3", 100, -250, kind="inf")])
st["vehicles"] = {1: {"x": 100.0, "z": -10.0}}
check("a vehicle at the wall works with a crew, not without", veh_on and SGM.places(sa, st, [], {"A1.6"}) == [])
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[U("A1.4", 50, 1, kind="inf", up=True)])
check("own men on the wall work", len(SGM.places(sa, st, [], {"A1.6"})) == 1)
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[U("A1.4", 20, -30, kind="inf")])
gate_on = len(SGM.places(sa, st, [GATE], {"A1.6"})) == 1
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[U("A1.4", 20, -250, kind="inf")])
check("open gate: own foot at it works, own foot 250 m away does not", gate_on and SGM.places(sa, st, [GATE], {"A1.6"}) == [])
tac, sa, st, miss = setup(TOW_FAR, [(0, -300)], others=[U("A1.4", 150, 150, kind="inf")])
check("open gate, own foot inside the city: works", len(SGM.places(sa, st, [GATE], {"A1.6"})) == 1)

print("--- 6. shooting, switch, errors")
foe = dict(U("E1.1", 0, 20, kind="inf", side="E", up=True), type="spears")
tac, sa, st, miss = setup(TOW_FAR, [(0, -130)], foes=[dict(foe, type="x")])
check("an enemy missile unit on the wall reaches the waiting unit: it goes back out of its range (STS1)",
      all(math.hypot(p[0], p[1] - 20) > 150 for p in pts(orders(sa, st, miss, foes=[dict(foe, type="x")])) or [(0, 0)]))
tac, sa, st, miss = setup(TOW_FAR, [(0, -130)], foes=[foe])
o = orders(sa, st, miss, foes=[foe])
check("out of tower range, a wall defender in range, no assault: it shoots (attack order)",
      o[0] and o[0][0]["task"] == "attack" and o[0][0]["target"] == "E1.1", o)
tac, sa, st, miss = setup(TOW_NEAR, [(0, -130)], foes=[foe])
o = orders(sa, st, miss, foes=[foe])
check("inside tower range with no assault: it walks out instead of shooting", o[0] and o[0][0]["task"] == "move", o)
SGM.SGM1_ON = False
check("switch off: missile_order gives the old behaviour (None)", orders(sa, st, miss) == [None])
SGM.SGM1_ON = True
bad = {"tick": 999}
check("error path: a broken state returns None and logs", SGM.missile_order(sa, bad, miss[0], 0, miss, STAGE, FWD, LAT, GATE, [], []) is None
      and any("SGM1: error" in l for l in tac.logs))
check("switch default ON in the module and the hook is wired", SGM.SGM1_ON is True and hasattr(SG, "SGM"))

print("RESULT: %d checks failed" % len(fails))
raise SystemExit(len(fails))
