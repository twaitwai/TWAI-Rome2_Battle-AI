# -*- coding: utf-8 -*-
"""Z13a: order width for units on the wall (straight sections, facing, executor order line, probe).
Run: PYTHONPATH=. python3 test_twai_z13a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = load(os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13a")
# Z13u: this test checks the old wall orders (fixed facing and width, infantry waits at the foot); since Z13u they are
# the fallback behind the switches below. The new free form orders are checked in test_twai_z13u.py.
T.SIEGE_WALL_FREE = False
T.SIEGE_WALL_WIDTH_ON = True
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13a")

DB = {
    "archer": {"role": "missile_inf", "missile": {"range": 70}, "armour": 5, "melee_defence": 5, "melee_attack": 5},
    "heavy": {"role": "melee_inf", "armour": 60, "melee_defence": 30, "melee_attack": 20},
    "foe": {"role": "melee_inf", "armour": 20, "melee_defence": 10, "melee_attack": 10},
}


def chain(a, b, step=20.0):
    """wall pieces as the city model builds them: every pair of wall points up to 46 m apart"""
    n = int(round(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
    pts = [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]
    return pts


def pair_segs(pts):
    return [(pts[i], pts[j]) for i in range(len(pts)) for j in range(i + 1, len(pts))
            if 0 < math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]) <= 46]


class City:
    walled, inside, plaza, plaza_r = True, object(), (0.0, 0.0), 30.0
    gates = [{"name": "North gate", "pos": (0.0, -100.0), "dir": "N", "route": {"via": []}}]
    # North wall 200 m straight from (-100,-100) to (100,-100); corner at (100,-100) with a diagonal piece (45 deg) to
    # (130,-70) (a tower stub), then the East wall going south from (100,-100).
    north = chain((-100, -100), (100, -100))
    diag = chain((100, -100), (130, -70), 21.2)
    east = chain((100, -100), (100, 100))
    wall_segs = pair_segs(north) + pair_segs(diag) + pair_segs(east)
    tower_pts = []

    def wall_dist(self, x, z):
        return 5.0

    def is_inside(self, x, z):
        return z > -100 and abs(x) < 100

    def place_of(self, x, z):
        return "x"


def U(uid, typ, x, z, alt=109.0, men=100):
    k = {"archer": "ranged"}.get(typ, "inf")
    d = DB[typ]
    return {"id": uid, "side": uid[0], "kind": k, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "visible": True, "ammo": None, "range": (d.get("missile") or {}).get("range"),
            "alt": alt, "general": False, "spear": False, "moving": False}


def state(units, tick=1000):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def make():
    t = T.Tactician(T.UnitDB(data=DB))
    t.battle, t.city = {"kind": "siege", "ai": "defender", "text": ""}, City()
    t.city_cell_ok = lambda x, z: abs(x) < 95 and abs(z) < 95
    t.place_fn = lambda x, z: "x"
    return t


print("--- 1. straight section length and width")
t = make()
L = t.wall_straight_len((0.0, -100.0))
check("North wall: straight section about 200 m (%.0f)" % (L or -1), L is not None and 195 <= L <= 205, L)
Ld = t.wall_straight_len((115.0, -85.0))
check("diagonal piece: about 42 m, not joined to the North wall (%.0f)" % (Ld or -1), Ld is not None and 38 <= Ld <= 46, Ld)
Le = t.wall_straight_len((100.0, 0.0))
check("East wall: about 200 m (%.0f)" % (Le or -1), Le is not None and 195 <= Le <= 205, Le)
u100 = U("A1.1", "archer", 0, -97)
check("archers 100 men, 1 rank: 100 m wide on the long North wall", abs(t.wall_width(u100, (0.0, -100.0), 1) - 100.0) < 0.5)
check("infantry 100 men, 2 ranks: 50 m", abs(t.wall_width(U("A1.2", "heavy", 0, -97), (0.0, -100.0), 2) - 50.0) < 0.5)
check("on the short diagonal piece the width is capped at the section (%.1f)" % t.wall_width(u100, (115.0, -85.0), 1),
      t.wall_width(u100, (115.0, -85.0), 1) <= 46.0)
check("small unit: not under the minimum", t.wall_width(U("A1.3", "heavy", 0, -97, men=6), (0.0, -100.0), 2) == T.SIEGE_WALL_WIDTH_MIN)
cw = t.wall_width(u100, (100.0, -100.0), 1)
check("at the corner (end of the North wall and East wall) the width stays within one section (%.0f)" % cw, cw <= 100.0)

print("--- 2. wall units get the width in the tactician group, the executor writes it")
own = [U("A1.10", "archer", 0, -97), U("A1.11", "heavy", 40, -97)]
foe = [U("E1.1", "foe", 0, -200, alt=100.0)]
t = make()
t.siege_roles["A1.10"] = ("wall", None)
t.siege_home["A1.10"] = (0.0, -100.0)
t.siege_roles["A1.11"] = ("wall", None)
t.siege_home["A1.11"] = (40.0, -100.0)
st = state(own + foe)
groups = t.siege_step(st, t.foes(st), set())
groups = t.siege_filter(groups, st)
ga = next((g for g in groups if "A1.10" in g["units"]), None)
gi = next((g for g in groups if "A1.11" in g["units"]), None)
check("archer group has width about 100 (%s)" % (ga and ga.get("width")), ga and ga.get("width") and abs(ga["width"] - 100) < 1, ga)
check("infantry group has width about 50 (%s)" % (gi and gi.get("width")), gi and gi.get("width") and abs(gi["width"] - 50) < 1, gi)
check("facing is outward (north, negative z) for the archers: face point z < wall z (%s)" % (ga and ga.get("face")),
      ga and ga.get("face") and ga["face"][1] < -100, ga)

ex = X.Executor()
plan = {"intent": "wall", "groups": [{k: v for k, v in g.items() if k not in ("on_target_lost",)} for g in groups
                                     if g["task"] in ("move", "halt")]}
ex.set_plan(plan, st)
orders = ex.step(st)
lines = ex.order_lines(st, orders)
la = next((l for l in lines if l.startswith("o=A1.10,")), "")
li = next((l for l in lines if l.startswith("o=A1.11,")), "")
print("   ", la, "|", li)
check("order line of the archers: move with facing and width (7 fields)", la.count(",") == 6 and la.split(",")[-1] == "100", la)
check("order line of the infantry carries width 50", li.count(",") == 6 and li.split(",")[-1] == "50", li)
a = float(la.split(",")[5])
check("facing angle points north (bearing of (0,-1)) (%.0f)" % a, X.angle_diff(a, X.bearing_towards((0, 0), (0, -300))) < 5, a)
st2 = state(own + foe, tick=1001)
check("same order again is not resent", not ex.order_lines(st2, ex.step(st2)))
g2 = dict(ga); g2["width"] = 60.0
ex.set_plan({"intent": "wall", "groups": [g2]}, st2)
l3 = ex.order_lines(st2, ex.step(st2))
check("width change by 40 m is resent", any(l.startswith("o=A1.10,") and l.endswith(",60") for l in l3), l3)
check("order without width keeps the old line format", X.fmt("A1.1", ("move", 1.0, 2.0, "walk", 90.0)) == "o=A1.1,move,1.0,2.0,walk,90")
check("halt substitute with width", X.fmt("A1.1", ("halt", 1.0, 2.0, 90.0, 40.0)) == "o=A1.1,move,1.0,2.0,walk,90,40")
check("width without facing is dropped (bridge needs the angle)", X.fmt("A1.1", ("move", 1.0, 2.0, "walk", None, 40.0)) == "o=A1.1,move,1.0,2.0,walk")

print("--- 3. switch and probe")
T.SIEGE_WALL_WIDTH_ON = False
t = make(); t.siege_roles["A1.10"] = ("wall", None); t.siege_home["A1.10"] = (0.0, -100.0)
st = state(own[:1] + foe)
g = t.siege_filter(t.siege_step(st, t.foes(st), set()), st)
check("SIEGE_WALL_WIDTH_ON False: no width", all(not x.get("width") for x in g), g)
T.SIEGE_WALL_WIDTH_ON = True
T.SIEGE_DOCK_PROBE_ON = True   # Z13y: the probe is retired (off by default); this section checks its old mechanics
marker = os.path.join(HERE, "_dockprobe_test.txt")
if os.path.exists(marker):
    os.remove(marker)
t = make(); t.dock_probe_path = marker
t.siege_roles["A1.10"] = ("wall", None); t.siege_home["A1.10"] = (0.0, -100.0)
own3 = [U("A1.10", "archer", 0, -97), U("A1.12", "heavy", -40, -97)]
foe = [U("E1.1", "foe", 400, 400, alt=100.0)]   # far away: no gate is threatened, no block takes A1.12
def w_at(tick):
    st = state(own3 + foe, tick=tick)
    g = t.siege_filter(t.siege_step(st, t.foes(st), set()), st)
    x = next((q for q in g if "A1.10" in q["units"]), None)
    return x and x.get("width")
check("no marker file: long width at once", w_at(1000) is not None)
open(marker, "w").write("x")
w_at(1005)
check("marker: probe on, normal width (none) in the first 20 s", w_at(1010) is None and t.dock_probe)
# Z13y: in this flat test city (wall_dist always 5 m) the far enemy counts as a ladder enemy; since the attack shows, no
# block takes A1.12 any more and the ladder rule sends it onto the wall before the (retired) probe can
check("marker: infantry on the wall joins the wall units (probe or ladder rule)", t.siege_roles.get("A1.12", ("",))[0] == "wall"
      and (t.dock_probe_inf == "A1.12" or "A1.12" in t.wall_def), (t.siege_roles.get("A1.12"), t.dock_probe_inf))
check("after 20 s: long width", w_at(1030) is not None and abs(w_at(1030) - 100) < 1, w_at(1030))
os.remove(marker)
w_at(1035)
check("marker removed: probe off, long width stays", (not t.dock_probe) and w_at(1040) is not None)

print()
print("all checks passed" if not FAILS else "FAILED: %s" % FAILS)
sys.exit(1 if FAILS else 0)
