"""test_twai_iv1.py - IV1: the invariant checker twai_dev\\tools\\twai_invcheck.py on fake timelines. Each invariant
I1 to I12 has one violation case and one clean case; the last check covers "no data" and the pending rule.
Start: python twai_dev\\tests\\test_twai_iv1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)

import twai_invcheck as IC

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def tl_of(ticks, declare=()):
    """ticks = [(t, units, enemies, tickkeys)]"""
    tl = IC.Timeline()
    for t, units, enemies, kw in ticks:
        tl.tick(t, units=units, enemies=enemies, **kw)
    tl.declare(*declare)
    return tl


def owners_tl(seq):
    """one unit A1.2, one tick per second, owner per tick"""
    return tl_of([(i, {"A1.2": {"owner": o}}, {}, {}) for i, o in enumerate(seq)])


def res(tl, inv):
    return IC.run(tl)[inv]


# I1
r = res(owners_tl(["line", "H2", "GE1", "GE1", "GE1"]), "I1")
pp = res(owners_tl(["H2", "H2b"] * 4), "I1")
check("I1 violation: 3 owners in 10 s, and ping-pong of two owners", r.status == "violations" and r.count == 1 and
      pp.count == 1 and "ping-pong" in pp.hits[0][2], (r.count, pp.hits))
r = res(owners_tl(["line", "line", "H2", "H2", "H2"]), "I1")
check("I1 clean: 2 owners", r.status == "ok" and r.count == 0, (r.status, r.count))
# I2
tl = tl_of([(1, {"A1.4": {"withdrawn": True}}, {}, {}), (2, {"A1.4": {"withdrawn": False}}, {}, {})])
check("I2 violation: withdraw cancelled", res(tl, "I2").count == 1)
tl = tl_of([(1, {"A1.4": {"withdrawn": True}}, {}, {}), (2, {"A1.4": {"withdrawn": True}}, {}, {}),
            (3, {}, {}, {})])
check("I2 clean: withdraw runs on, then the unit is gone", res(tl, "I2").status == "ok")
# I3
u = {"kind": "foot", "melee": True, "away": True}
check("I3 violation: foot in melee gets an order away",
      res(tl_of([(1, {"A1.2": dict(u)}, {}, {})]), "I3").count == 1)
check("I3 clean: relieved, or not in melee",
      res(tl_of([(1, {"A1.2": dict(u, relieved=True), "A1.3": dict(u, melee=False)}, {}, {})]), "I3").count == 0)

# I4
pikes = {"E1.1": {"pike": True, "facing": 0.0, "pos": (0, 0)}}
front = {"A1.5": {"kind": "cav", "pos": (0, 100), "charge": "E1.1"}}
rear = {"A1.5": {"kind": "cav", "pos": (0, -100), "charge": "E1.1"}}
check("I4 violation: cavalry charges a pike front", res(tl_of([(1, front, pikes, {})]), "I4").count == 1)
check("I4 clean: cavalry charges the pike rear", res(tl_of([(1, rear, pikes, {})]), "I4").count == 0)
# I5
foot = {"kind": "foot", "pos": (0, 0), "men": 100}
enemy_cav = {"E1.3": {"kind": "cav", "pos": (200, 0), "free": True}}
check("I5 violation: missile foot 150 m from own foot, free cavalry near",
      res(tl_of([(1, {"A1.2": foot, "A1.9": {"kind": "missile", "pos": (150, 0)}}, enemy_cav, {})]), "I5").count == 1)
check("I5 clean: missile foot 30 m from own foot",
      res(tl_of([(1, {"A1.2": foot, "A1.9": {"kind": "missile", "pos": (30, 0)}}, enemy_cav, {})]), "I5").count == 0)

# I6
rout = {"E1.4": {"routing": True}}
two = {"A1.5": {"pursue": "E1.4"}, "A1.6": {"pursue": "E1.4"}}
check("I6 violation: two pursuers of one routing enemy", res(tl_of([(1, two, rout, {})]), "I6").count == 1)
check("I6 clean: one pursuer", res(tl_of([(1, {"A1.5": {"pursue": "E1.4"}, "A1.6": {"pursue": None}}, rout, {})]),
                                    "I6").count == 0)

# I7
sides = {"A1.2": {"target": "E1.1", "target_side": "front"}, "A1.3": {"target": "E1.1", "target_side": "front"}}
check("I7 violation: two own units on one enemy side, none losing", res(tl_of([(1, sides, {}, {})]), "I7").count == 1)
sides2 = {"A1.2": dict(sides["A1.2"], losing=True), "A1.3": dict(sides["A1.3"])}
check("I7 clean: the first unit is losing", res(tl_of([(1, sides2, {}, {})]), "I7").count == 0)

# I8
gen = {"A1.1": {"general": True, "pos": (0, 100), "charge": "E1.1"}}
check("I8 violation: the general charges free pikes", res(tl_of([(1, gen, pikes, {})]), "I8").count == 1)
busy = {"E1.1": {"pike": True, "free": False, "facing": 0.0, "pos": (0, 0)}}
check("I8 clean: the pikes are in melee, not free", res(tl_of([(1, gen, busy, {})]), "I8").count == 0)

# I9 (pending)
far = {"A1.7": {"ahead_m": 200}}
r = res(tl_of([(1, far, {}, {"army_speed": 4.0})]), "I9")
check("I9 violation: 200 m ahead, limit 40 m, pending flag set", r.count == 1 and r.pending)
r = res(tl_of([(1, {"A1.7": {"ahead_m": 200, "skirmisher_cav": True}, "A1.8": {"ahead_m": 20}}, {},
               {"army_speed": 4.0})]), "I9")
check("I9 clean: skirmisher cavalry excepted, 20 m is inside", r.count == 0)

# I10 (pending)
check("I10 violation: attack at ratio 0.7 without Claude",
      res(tl_of([(1, {}, {}, {"power_ratio": 0.7, "posture": "attack", "claude": False})]), "I10").count == 1)
check("I10 clean: attack at ratio 1.4, and nothing is judged with Claude",
      res(tl_of([(1, {}, {}, {"power_ratio": 1.4, "posture": "attack", "claude": False}),
                 (2, {}, {}, {"power_ratio": 0.5, "posture": "attack", "claude": True})]), "I10").count == 0)

# I11 (pending)
att = {"A1.2": {"attacking": True}}
check("I11 violation: defender attacks while posture is defend",
      res(tl_of([(1, att, {}, {"role": "defender", "posture": "defend"})]), "I11").count == 1)
check("I11 clean: attacker role, or posture attack",
      res(tl_of([(1, att, {}, {"role": "attacker", "posture": "defend"}),
                 (2, att, {}, {"role": "defender", "posture": "attack"})]), "I11").count == 0)

# I12
leave = {"A1.1": {"general": True, "leaves": True}}
check("I12 violation: the general leaves while the battle is critical",
      res(tl_of([(1, leave, {}, {"verdict": "critical"})]), "I12").count == 1)
check("I12 clean: the general leaves when the battle is lost",
      res(tl_of([(1, leave, {}, {"verdict": "lost"})]), "I12").count == 0)

# no data, pending rule
empty = tl_of([(1, {"A1.2": {"men": 100}}, {}, {})])
allr = IC.run(empty)
mixed = tl_of([(1, far, {}, {"army_speed": 4.0}), (2, {"A1.2": {"melee": True, "away": True, "kind": "foot"}}, {}, {})])
check("no data is reported as such (never a pass), and a pending violation is not failed",
      all(x.status == "no data" for x in allr.values()) and IC.failed(allr) == [] and
      IC.failed(IC.run(mixed)) == ["I3"] and IC.row(allr["I1"]).startswith("I1   no data") and
      IC.run(mixed)["I9"].count == 1, [IC.row(x) for x in allr.values()][:2])

print("\n%d checks, %d failures" % (25, len(fails)))
raise SystemExit(len(fails))
