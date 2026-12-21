"""test_twai_thr1.py - THR1 (player report, Attila siege: the riders force their way through the spears at a gate and end up
inside the settlement): twai_throat.py. Synthetic city (no map data, runs in both games): the wall lies on z = 0, the inside
is z > 0, the gate stands at (0, 0) with its outside point at (0, -30) and its inner point at (0, 15).
A. the gate throat is closed for riders while an enemy spear unit stands near it (also one no one sees as inside or
   elevated), is_open and the street net wait; B. melee_out of a rider that came from outside aims back out through its entry;
C. a rider in melee takes no move through the enemy; D. an idle rider inside takes a soft ground target or rides back to its
gate; E. the spear test (unit data flag, role) and the hooks. Start: python twai_dev\\tests\\test_twai_thr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import sys

import twai_siegecav as SCV
import twai_streets as STR
import twai_throat as THR

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:400]))
    if not ok:
        fails.append(name)


class City:
    nodes = {}
    plaza = (0.0, 120.0)

    @staticmethod
    def is_inside(x, z):
        return z > 0


class Db:
    def __init__(self, data=None):
        self.data = data or {}

    def get(self, typ):
        return self.data.get(typ) or {}


class Tac:
    def __init__(self, db=None):
        self.city, self.db, self.lines = City(), db or Db(), []
        self.wall = set()    # ids the wall distance rule calls "on the wall"

    def log(self, s):
        self.lines.append(s)

    def elevated(self, e):
        return e.get("elev")

    def foe_on_wall(self, e):
        h = self.elevated(e)
        return h if h is not None else e["id"] in self.wall

    def foe_role(self, e):
        return e.get("role", "melee_inf")

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]


class Sa:
    def __init__(self, tac):
        self.tac = tac

    @staticmethod
    def inner_target(g):
        return (0.0, 15.0)


GATE = {"name": "Main gate", "pos": (0.0, 0.0), "outside": (0.0, -30.0)}
LONG = {"name": "Long gate", "pos": (0.0, 0.0), "outside": (0.0, -120.0)}    # a long throat: its far end is 100 m from the spot


def un(uid, x, z, kind="inf", role="melee_inf", **kw):
    u = {"id": uid, "side": uid[0], "kind": kind, "type": "T_" + uid, "x": float(x), "z": float(z), "men": 100,
         "routing": False, "visible": True, "role": role, "bearing": 0.0}
    u.update(kw)
    return u


def mkst(units, tick):
    st = {"tick": tick, "units": units}
    st["by_id"] = {u["id"]: u for u in units}
    return st


def new(foes=()):
    tac = Tac()
    return tac, Sa(tac)


def orders():
    out = []
    return out, (lambda g, why: out.append((g, why)))


SPEAR = lambda uid, x, z, **kw: un(uid, x, z, spear=True, role="spear_inf", **kw)  # noqa: E731

# ---------------------------------------------------------------- A. the throat
print("--- A. the throat is closed for riders")
THR.THR1_ON = True


def clo(units, tick=1, entry=GATE):
    tac, sa = new()
    return THR.closed(sa, mkst(units, tick), units, entry)


e1 = SPEAR("E1.1", 8, 5)
check("A1 a spear 8 m beside the gate line closes the throat", clo([e1]))
far, arch3 = SPEAR("E1.2", 60, 40), un("E1.3", 0, 5, role="missile_inf", kind="ranged")
lance = un("E1.8", 3, 3, kind="cav", role="shock_cav", spear=True)
check("A2 a spear 60 m away, an archer and a lance rider in the throat do not close it (the spear rule only)",
      not clo([far]) and not clo([arch3]) and not clo([lance]))
r4, w5 = SPEAR("E1.4", 0, 5, routing=True), SPEAR("E1.5", 0, 5, elev=True)
check("A3 a routing spear and a spear on the wall are left out", not clo([r4]) and not clo([w5]))
e6 = SPEAR("E1.6", 2, 0)       # in the gate opening: on the wall line, no height known (elev None)
e7 = SPEAR("E1.7", 3, -25)     # on the outside point
tac, sa = new()
check("A4 a spear in the gate opening without height (Spread.live misses it) and one on the outside point count",
      clo([e6]) and not STR.Spread.live(sa, [e6]) and clo([e7]))
THR.THR1_ON = False
check("A5 switch off: never closed", not clo([e1]))
THR.THR1_ON = True
e9 = SPEAR("E1.9", 0, -100)    # far from the inner side and from the riders' spot: the old gate area rule does not see it
tac, sa = new()
_bp, SCV.bypass = SCV.bypass, (lambda sa_, st_: True)    # a rider army, as the report (no fit foot, bypass on)
open_ = SCV.is_open(sa, mkst([e9], 5), [e9], LONG)
check("A6 is_open: a gate with spears in the throat is closed for riders, also under the bypass",
      open_ is False and any("THR1" in x for x in tac.lines), (open_, tac.lines))
tac, sa = new()
open2 = SCV.is_open(sa, mkst([], 5), [], LONG)
SCV.bypass = _bp
check("A7 is_open without spears: the bypass opens it (the base case works)", open2 is True, open2)
rid = un("A1.9", 0, -40, kind="cav", role="shock_cav")
tac, sa = new()
out, add = orders()
got = THR.block(sa, mkst([rid, e1], 7), rid, [e1], GATE, add)
g = out[0][0] if out else {}
tac, sa = new()
out2, add2 = orders()
got2 = THR.block(sa, mkst([rid], 7), rid, [], GATE, add2)
check("A8 a rider outside waits at its spot when the throat is closed; without spears block does nothing",
      got and g.get("task") == "move" and g["to"][1] < -20 and got2 is False and not out2, (got, out, got2, out2))

# ---------------------------------------------------------------- B. melee_out from outside
print("--- B. back out through the entry")
tac, sa = new()
rid = un("A1.9", 0, 22, kind="cav", role="shock_cav")     # inside, near the spear that holds the inner side
st = mkst([rid, SPEAR("E1.1", 0, 40)], 9)
THR.note(sa, st, [un("A1.9", 0, -40, kind="cav")], GATE)    # seen outside on an earlier tick
mo = ((0.0, 90.0), ["E1.1"])     # away point deep inside
r = THR.fix_out(sa, st, rid, mo, GATE)
check("B1 a rider that came from outside is aimed out through the gate (the spot outside)",
      r[0][1] < 0 and r[1] == ["E1.1"], r)
tac, sa = new()
check("B2 a rider never seen outside keeps the old point; an away point outside is not touched; note() records only "
      "riders seen outside", THR.fix_out(sa, st, rid, mo, GATE) == mo and
      (THR.note(sa, st, [un("A1.9", 0, -40, kind="cav"), un("A1.8", 0, 30, kind="cav")], GATE) or True) and
      set(sa._thr1["came"]) == {"A1.9"} and THR.fix_out(sa, st, rid, ((0.0, -10.0), ["E1.1"]), GATE) == ((0.0, -10.0), ["E1.1"]))
tac, sa = new()
THR.note(sa, st, [un("A1.9", 0, -40, kind="cav")], GATE)
st2 = mkst([rid, SPEAR("E1.2", 0, 8)], 10)    # stands between the rider (z 22) and the way out
r = THR.fix_out(sa, st2, rid, ((0.0, 90.0), ["E1.2"]), GATE)
check("B3 a spear on the way back out: the old away point stays, logged",
      r[0] == (0.0, 90.0) and any("old away point stays" in x for x in tac.lines), (r, tac.lines))

# ---------------------------------------------------------------- C. no move through the enemy in melee
print("--- C. a rider in melee takes no move through the enemy")
tac, sa = new()
rid = un("A1.1", 0, 50, kind="cav", role="shock_cav")
a = un("E1.1", 0, 58, role="melee_inf")        # touches the rider (8 m)
b = un("E1.2", 40, 80, role="melee_inf")       # another enemy, 5 m off the way
st = mkst([rid, a, b], 20)
out, add0 = orders()
add = THR.guard_add(sa, st, [a, b], add0)
mv = {"name": "Cavalry A1.1", "units": ["A1.1"], "task": "move", "to": [80.0, 80.0], "waypoints": [[40.0, 50.0]]}
add(dict(mv, waypoints=[[40.0, 76.0]]), "ride")
check("C1 a move that passes another enemy within 10 m becomes a keep", out and out[0][0]["task"] == "keep", out)
out.clear()
add(dict(mv, to=[0.0, 90.0], waypoints=[]), "ride")
check("C2 a move through the touched enemy (it comes closer than now) becomes a keep",
      out and out[0][0]["task"] == "keep", out)
out.clear()
add(dict(mv, to=[0.0, 20.0], waypoints=[]), "ride")                                    # away, nothing near
add({"name": "x", "units": ["A1.1"], "task": "attack", "target": "E1.2"}, "ride")      # no move
add({"name": "x", "units": ["A1.2"], "task": "move", "to": [40.0, 80.0]}, "ride")      # not in contact (not own unit here)
st = mkst([un("A1.3", 0, -60, kind="cav"), un("A1.4", 0, 50)], 20)
add = THR.guard_add(sa, st, [a, b], add0)
add({"name": "x", "units": ["A1.3"], "task": "move", "to": [40.0, 80.0]}, "ride")      # a rider not in melee
add({"name": "x", "units": ["A1.4"], "task": "move", "to": [40.0, 80.0]}, "go")        # foot
check("C3 unchanged: a move away, an attack, a rider not in melee, foot", [g["task"] for g, _w in out] ==
      ["move", "attack", "move", "move", "move"], out)

# ---------------------------------------------------------------- D. the idle rider inside
print("--- D. an idle rider inside")
tac, sa = new()
rid = un("A1.1", 0, 60, kind="cav", role="shock_cav")
arch = un("E1.1", 60, 110, kind="ranged", role="missile_inf")
wall_arch = un("E1.2", 20, 70, kind="ranged", role="missile_inf", elev=True)     # on the wall: never a target
out, add = orders()
rs = [THR.idle(sa, mkst([rid], t), rid, GATE, add, [arch, wall_arch], "no street net order") for t in (100, 104, 108, 112, 114)]
check("D1 within 15 s of halting: no job", not any(rs) and not out, (rs, out))
r = THR.idle(sa, mkst([rid], 116), rid, GATE, add, [arch, wall_arch], "no street net order")
g = out[0][0] if out else {}
check("D2 after 15 s: attacks the nearest soft ground target, not the wall archer",
      r and g.get("task") == "attack" and g.get("target") == "E1.1", (r, out))
tac, sa = new()
out, add = orders()
wa2 = un("E1.3", 10, 100, kind="ranged", role="missile_inf")
tac.wall.add("E1.3")      # no height, the wall distance rule says "on the wall"
for t in (100, 104, 108, 112, 116):
    r = THR.idle(sa, mkst([rid], t), rid, GATE, add, [wa2, wall_arch], "")
g = out[0][0] if out else {}
check("D3 only wall archers around (height known or the wall rule): rides back to its gate, never a wall unit",
      r and g.get("task") == "move" and g["to"][1] < 30, (r, out))
tac, sa = new()
out, add = orders()
spr, arch2 = SPEAR("E1.4", 30, 85), un("E1.5", 60, 110, kind="ranged", role="missile_inf")   # the spear stands on the line
for t in (100, 104, 108, 112, 116):
    r = THR.idle(sa, mkst([rid], t), rid, GATE, add, [spr, arch2], "")
g = out[0][0] if out else {}
check("D4 a soft target behind a spear line is not taken (back to the gate)", r and g.get("task") == "move", out)
tac, sa = new()
out, add = orders()
THR.idle(sa, mkst([rid], 100), rid, GATE, add, [], "")
THR.idle(sa, mkst([rid], 102), rid, GATE, add, [], "")
moved = dict(rid, x=20.0, z=90.0)
THR.idle(sa, mkst([moved], 104), moved, GATE, add, [], "")
r1 = THR.idle(sa, mkst([moved], 105), moved, GATE, add, [arch], "")       # the clock started again at 104
fight, gate_r = un("E1.6", 0, 70, role="melee_inf"), un("A1.7", 0, 25, kind="cav")
for t in (200, 204, 208, 212, 216, 220):
    r2 = THR.idle(sa, mkst([rid], t), rid, GATE, add, [fight, arch], "")    # an enemy in melee range
    r3 = THR.idle(sa, mkst([gate_r], t), gate_r, GATE, add, [], "")         # at its gate, nothing to take
check("D5 no job for a rider that moved, one in melee range, one already at its gate", r1 is False and r2 is False
      and r3 is False and not out, (r1, r2, r3, out))
tac, sa = new()
out, add = orders()
for t in (300, 304, 308, 312, 316):
    r = SCV.wait(sa, mkst([rid], t), rid, GATE, add, "no street net order", [arch])
check("D6 SCV.wait (the halt inside) gives the idle job after 15 s instead of the halt",
      r == "go" and out and out[-1][0]["task"] == "attack" and out[0][0]["task"] == "halt", (r, out))

# ---------------------------------------------------------------- E. spear test and hooks
print("--- E. the spear test and the hooks")
db = Db({"Mod_Spears": {"spear": True, "role": "spear_inf"}, "Mod_Halberds": {"spear": False, "role": "melee_inf"}})
tac = Tac(db)
mk = lambda t, **kw: un("E1.9", 0, 5, type=t, **kw)   # noqa: E731
check("E1 spear test: the unit data flag (autobuilt from the weapon type), a spear role without flag; a plain unit is none",
      STR.Spread.spear(tac, mk("Mod_Spears", spear=False)) and STR.Spread.spear(tac, mk("Unknown_T", role="pike_inf"))
      and not STR.Spread.spear(tac, mk("Mod_Halberds")))
src = inspect.getsource(STR.Spread._cav_step)
srcs = inspect.getsource(SCV._ready) + inspect.getsource(SCV.wait) + inspect.getsource(SCV.is_open)
check("E2 the hooks: street net (add wrapped, block before the plan), siegecav (note, fix_out, idle, closed)",
      "THR.guard_add(" in src and "THR.block(" in src and all(k in srcs for k in ("THR.note(", "THR.fix_out(", "THR.idle(",
                                                                                  "THR.closed(")))
check("E3 switch default on, constants as briefed", THR.THR1_ON is True and THR.THR1_M == 15.0 and THR.THR1_IDLE_S == 15
      and THR.THR1_NEAR_M == 10.0)

print("RESULT thr1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAIL", N[0], len(fails)))
sys.exit(len(fails))
