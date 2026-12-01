"""test_twai_rp1p.py - RP1p: a unit in the NR1d phalanx hold gets its attack on the front enemy it fights again (pikes
every 5, others every 10 game seconds) (owner 01.12.2026: each attack order makes the pikes step in and push deeper). Hoplites and other
phalanx units keep the plain NR1d keep. Chain as in the commander: NR.gate -> MR.apply -> Executor.order_lines.
Start: python twai_dev/tests/test_twai_rp1p.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_meleerepeat as MR
import twai_noretreat as NR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
MR.RP1_ON = True
MR.RP1P_ON = True
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"sword": ("3c_Ala_Alani_Swordsmen", "inf"), "hoplite": ("GAR_Gre_Garrisoned_Hoplites", "inf"),
         "pike": ("3c_Arm_Armenian_Pikemen", "inf")}


def unit(uid, what, x, z, bearing=0.0, men=120, routing=False):
    typ, kind = TYPES[what]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": False,
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}


def losing(t, uid, now, men=120):
    t.hist[uid] = [(now - 12, men + 5), (now, men)]


def chain(t, ex, st, orders, gate=True):
    o = NR.gate(t, ex, st, orders) if gate else orders
    o = MR.apply(t, ex, st, o)
    return o, [l for l in ex.order_lines(st, o) if l[2:].split(",")[0] in orders]


ATT = ("attack", "E1.2", "melee")
LINE = "o=A1.3,attack,E1.2,melee"


def front(tick, what="pike", ex_=0.0, ez=6.0, routing=False):
    return scene(tick, [unit("A1.3", what, 0, 0), unit("E1.2", "sword", ex_, ez, 180.0, routing=routing)])


def run(what="pike", ticks=range(101, 117), ex_=0.0, ez=6.0, routing_from=None):
    logs = []
    t, ex = T.Tactician(DB, log=logs.append), X.Executor()
    _, l0 = chain(t, ex, front(100, what, ex_, ez), {"A1.3": ATT}, gate=False)   # the attack sent on the approach
    out = {}
    for k in ticks:
        losing(t, "A1.3", k)
        r = routing_from is not None and k >= routing_from
        o, ls = chain(t, ex, front(k, what, ex_, ez, r), {"A1.3": ATT})
        out[k] = (o.get("A1.3"), ls)
    return l0, out, logs


check("P0 the pike type is a pike, the hoplite type is not",
      MR.is_pike(T.Tactician(DB), unit("A1.3", "pike", 0, 0)) and not MR.is_pike(T.Tactician(DB), unit("A1.3", "hoplite", 0, 0)))
l0, out, logs = run()
check("P1 approach attack goes out", l0 == [LINE], l0)
check("P2 first hold tick: NR1d keep, no line (the clock starts)", out[101] == (("keep",), []), out[101])
check("P3 no line in the first 4 s of the hold", all(out[k][1] == [] for k in (102, 103, 104, 105)),
      [out[k] for k in (102, 103, 104, 105)])
check("P4 5 s after the clock start the attack goes out again", out[106][1] == [LINE], out[106])
check("P5 the order of that tick is the attack on the same target", out[106][0] == ATT, out[106])
check("P6 next tick the keep is back, no line", out[107] == (("keep",), []), out[107])
check("P7 every 5 s again (111, 116)", out[111][1] == [LINE] and out[116][1] == [LINE], (out[111], out[116]))
check("P8 nothing between the pushes", all(out[k][1] == [] for k in (108, 109, 110, 112, 113, 114, 115)),
      [out[k] for k in range(108, 116)])
check("P9 log 'RP1p: A1.3 pikes push' at most once per 15 s",
      sum(1 for l in logs if l.startswith("RP1p: A1.3 pikes push")) == 1, [l for l in logs if "RP1p" in l])

l0, out, logs = run("hoplite", ticks=range(101, 122))
check("H1 hoplites in the NR1d hold: push every 10 s (owner 01.12.: 111, 121), nothing between",
      out[111][1] == [LINE] and out[121][1] == [LINE]
      and all(v[1] == [] for k, v in out.items() if k not in (111, 121)), out)
check("H2 log 'RP1p: A1.3 phalanx push'", any(l.startswith("RP1p: A1.3 phalanx push") for l in logs), logs)

# RP1F (owner 01.12.): no unit is pushed into a pike front; pike against pike is fine
TYPES["epike"] = ("3c_Arm_Armenian_Pikemen", "inf")
def vs_pike(tick, what, eb):
    return scene(tick, [unit("A1.3", what, 0, 0), unit("E1.2", "epike", 0, 6, eb)])
def run2(what, eb, ticks=range(101, 122)):
    lg = []
    tt, ex = T.Tactician(DB, log=lg.append), X.Executor()
    chain(tt, ex, vs_pike(100, what, eb), {"A1.3": ATT}, gate=False)
    res = {}
    for k in ticks:
        losing(tt, "A1.3", k)
        res[k] = chain(tt, ex, vs_pike(k, what, eb), {"A1.3": ATT})[1]
    return res, lg
r, lg = run2("hoplite", 180.0)
check("F2 hoplites against a pike front (it faces them): never pushed", all(v == [] for v in r.values()), r)
r, lg = run2("pike", 180.0)
check("F3 pikes against pikes front to front: pushed every 5 s", r[106] == [LINE] and r[111] == [LINE], r)
r, lg = run2("hoplite", 0.0)
check("F4 hoplites in the rear of a pike unit (no pike front): pushed every 10 s", r[111] == [LINE], r)

# plain RP1 repeat (no phalanx): every 10 s now, never into a pike front
def sword_run(eb, what_e):
    TYPES["e"] = TYPES[what_e]
    lg = []
    tt, ex = T.Tactician(DB, log=lg.append), X.Executor()
    res = {}
    for k in range(100, 122):
        st = scene(k, [unit("A1.2", "sword", 0, 0), unit("E1.2", "e", 0, 6, eb)])
        losing(tt, "A1.2", k)
        o = NR.gate(tt, ex, st, {"A1.2": ATT})
        o = MR.apply(tt, ex, st, o)
        res[k] = [l for l in ex.order_lines(st, o) if l.startswith("o=A1.2")]
    return res, lg
r, lg = sword_run(180.0, "sword")
check("G1 swordsmen in melee: the attack goes out again after 10 s (110, 120), not after 5 s",
      r[100] and r[110] and r[120] and not r[105] and not r[115], r)
r, lg = sword_run(180.0, "epike")
check("G2 swordsmen against a pike front: no repeat, log 'not repeated (pike front)'",
      r[100] and not any(r[k] for k in range(101, 122))
      and any("RP1: A1.2 attack E1.2 not repeated (pike front)" in l for l in lg), (r, lg[-2:]))

l0, out, logs = run(ex_=5.5, ez=-3.0)
check("F1 target beside or behind the pikes (not in the front arc): no push",
      all(v[1] == [] for v in out.values()), out)

l0, out, logs = run(routing_from=103)
MR.RP1P_ON = False
_, out_off, _ = run(routing_from=103)
MR.RP1P_ON = True
check("R1 target routs: no push (the lines are those of NR1 alone, as with RP1p off)",
      out == out_off and not any("RP1p" in l for l in logs), (out, out_off))

# RP1x (owner 01.12.): no push that overextends out of the line (field: line1 mates beside A1.3)
def line_run(ahead, what="pike", city=False):
    lg = []
    tt, ex = T.Tactician(DB, log=lg.append), X.Executor()
    tt.anchor, tt.face = (0.0, -40.0), (0.0, 300.0)
    tt.roles = {"A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1"}
    if city:
        tt.city = object()
    def sc(k):
        return scene(k, [unit("A1.3", what, 0, ahead), unit("E1.2", "sword", 0, ahead + 6.0, 180.0),
                         unit("A1.4", "sword", -50, 0), unit("A1.5", "sword", 50, 0), unit("A1.6", "sword", 100, 0)])
    chain(tt, ex, sc(100), {"A1.3": ATT}, gate=False)
    res = {}
    for k in range(101, 112):
        losing(tt, "A1.3", k)
        res[k] = chain(tt, ex, sc(k), {"A1.3": ATT})[1]
    return res, lg, tt
_t0 = T.Tactician(DB)
_t0.anchor, _t0.face = (0.0, -40.0), (0.0, 300.0)
ax = _t0.axes()[0]
check("X0 the test line faces +z (tactician axes)", abs(ax[1]) > 0.9 and ax[1] > 0, ax)
r, lg, tt = line_run(25.0)
check("X1 pikes 25 m ahead of their line: no push, log 'RP1x: A1.3 no push, 25 m ahead of its line'",
      all(v == [] for v in r.values()) and any(l.startswith("RP1x: A1.3 no push, 25 m ahead") for l in lg), (r, lg[-2:]))
r, lg, tt = line_run(10.0)
check("X2 pikes 10 m ahead (inside 15 m): pushed every 5 s", r[106] == [LINE] and r[111] == [LINE], r)
MR.RP1X_ON = False
r, lg, tt = line_run(25.0)
MR.RP1X_ON = True
check("X3 RP1X_ON off: pushed even 25 m ahead", r[106] == [LINE], r)
r, lg, tt = line_run(25.0, city=True)
check("X4 siege (city map): no line measure, pushed", r[106] == [LINE], r)

MR.RP1P_ON = False
l0, out, logs = run()
check("S1 switch RP1P_ON off: plain NR1d keep, no line ever",
      all(v == (("keep",), []) for v in out.values()), out)
MR.RP1P_ON = True
MR.RP1_ON = False
l0, out, logs = run()
check("S2 RP1_ON off: no push either", all(v[1] == [] for v in out.values()), out)
MR.RP1_ON = True

# the push keeps the same target: a second enemy in contact does not change it
logs = []
t, ex = T.Tactician(DB, log=logs.append), X.Executor()
two = lambda k: scene(k, [unit("A1.3", "pike", 0, 0), unit("E1.2", "sword", 0, 6, 180.0),  # noqa: E731
                          unit("E1.5", "sword", 3, 6, 180.0)])
chain(t, ex, two(100), {"A1.3": ATT}, gate=False)
lines = []
for k in range(101, 108):
    losing(t, "A1.3", k)
    lines += chain(t, ex, two(k), {"A1.3": ATT})[1]
check("T1 two enemies in front: the push stays on E1.2", lines == [LINE], lines)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
