# -*- coding: utf-8 -*-
"""Siege by height (2026-11-05 evening). Rebuilds the situation of twai_plans_log.txt 18:47 to 18:52 with heights as a
self-contained scene (the log itself is not needed): old version (code/alt/twai_tactics_vor2000.py) against the new one.

Scene: square walled city, wall line at |x| = 100 and |z| = 100, gates North (0,-100) and East (100,0), square at
(0,0). Ground height 100 m, wall walk 109 m. Run: python test_twai_belagerung_hoehe.py
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_citywall2").SG1_GATE_ON = False   # SG1 fix 08.12. pin (owner 08.12.): the scene is built on a precaution gate block
import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
OLD = os.path.join(_twaipath.ALT, "twai_tactics_vor2000.py")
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


NEW_T = load(os.path.join(MOD_CODE, "twai_tactics.py"), "tac_new")
# Z13z7 defaults off: this test checks the older wall rules (fight on the wall within 25 m, Z1b)
NEW_T.SIEGE_WALL_CLOSE_DOWN, NEW_T.SIEGE_DOWN_CONFIRM_S, NEW_T.SIEGE_SHIPS_LAND, NEW_T.SIEGE_CHOKE_ON = False, 0, False, False
NEW_T.SIEGE_SHIP_HANDOVER = False   # Z13z11b default off here (old ship rules)
NEW_T.SIEGE_BEHIND_BLOCK = False  # Z13z11f default off here (test_twai_z13z11f.py checks the blockade spots)
# Z13u: this test checks the old wall orders (fixed facing and width, infantry waits at the foot); since Z13u they are
# the fallback behind the switches below. The new free form orders are checked in test_twai_z13u.py.
NEW_T.SIEGE_WALL_FREE = False
NEW_T.SIEGE_WALL_WIDTH_ON = True
NEW_T.SIEGE_WALL_ATTACK = True   # Z13y: the checks below see the wall-by-height rule through attack orders (old wall mode)
OLD_T = load(OLD, "tac_old")

DBDATA = {
    "archer": {"role": "missile_inf", "missile": {"range": 70}, "armour": 5, "melee_defence": 5, "melee_attack": 5},
    "phalanx": {"role": "pike_inf", "spear": True, "armour": 25, "melee_defence": 5, "melee_attack": 8},
    "heavy": {"role": "melee_inf", "armour": 60, "melee_defence": 30, "melee_attack": 20},
    "light": {"role": "melee_inf", "armour": 5, "melee_defence": 5, "melee_attack": 25},
    "horse": {"role": "shock_cav", "armour": 20, "melee_defence": 10, "melee_attack": 20},
    "chief": {"role": "general", "armour": 40, "melee_defence": 30, "melee_attack": 30},
    "foe": {"role": "melee_inf", "armour": 20, "melee_defence": 10, "melee_attack": 10},
    "galley": {"role": "ship", "missile": {"range": 100}},
}


def seg(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    k = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / (dx * dx + dz * dz)))
    return math.hypot(p[0] - a[0] - k * dx, p[1] - a[1] - k * dz)


class City:
    walled, inside, plaza, plaza_r = True, object(), (0.0, 0.0), 30.0
    gates = [{"name": "North gate", "pos": (0.0, -100.0), "dir": "N", "route": {"via": []}},
             {"name": "East gate", "pos": (100.0, 0.0), "dir": "E", "route": {"via": []}}]
    wall_segs = [((-100, -100), (100, -100)), ((100, -100), (100, 100)), ((100, 100), (-100, 100)),
                 ((-100, 100), (-100, -100))]
    tower_pts = [(-95.0, -95.0), (95.0, -95.0)]

    def wall_dist(self, x, z):
        return min(seg((x, z), a, b) for a, b in self.wall_segs)

    def is_inside(self, x, z):
        return abs(x) < 100 and abs(z) < 100

    def place_of(self, x, z):
        return "x"


def U(uid, typ, x, z, alt=100.0, kind=None, men=100, ammo=None):
    side = uid[0]
    k = kind or {"archer": "ranged", "horse": "cav", "galley": "ship"}.get(typ, "inf")
    d = DBDATA[typ]
    return {"id": uid, "side": side, "kind": k, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "visible": True, "ammo": ammo, "range": (d.get("missile") or {}).get("range"),
            "alt": alt, "general": typ == "chief", "spear": bool(d.get("spear")), "moving": False}


def state(units, tick=1000):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def make(mod):
    t = mod.Tactician(mod.UnitDB(data=DBDATA))
    t.battle, t.city = {"kind": "siege", "ai": "defender", "text": ""}, City()
    t.city_cell_ok = lambda x, z: abs(x) < 95 and abs(z) < 95
    t.place_fn = lambda x, z: "x"
    return t


def run(t, st):
    foes = t.foes(st)
    groups = t.siege_step(st, foes, set())
    return t.siege_filter(groups, st)


def grp(groups, uid):
    return next((g for g in groups if uid in g["units"]), None)


def target(g):
    return g.get("target") if g and g.get("task") == "attack" else None


def spot(g):
    if not g:
        return None
    if g.get("positions"):
        p = g["positions"][0]
        return (p["x"], p["z"])
    return tuple(g["to"]) if g.get("to") else None


def route_dist(p, gate):
    return seg(p, gate["pos"], (0.0, 0.0))


def scene_1852():
    """Our reconstruction of the situation: archers on the wall walk at 3 m and 7 m from the wall line (the wall line of
    the map is only known to a few metres), enemies in front of the wall, one archer inside."""
    own = [U("A1.1", "phalanx", 0, -20), U("A1.2", "heavy", 20, 20), U("A1.3", "light", -30, 30),
           U("A1.9", "chief", -20, -20), U("A1.5", "horse", -10, 10),
           U("A1.10", "archer", 50, -93, alt=109), U("A1.11", "archer", -50, -97, alt=109),
           U("A1.12", "archer", 20, 40)]
    foe = [U("E1.2", "foe", -50, -103.5), U("E1.6", "foe", 50, -107.5), U("E1.5", "foe", 0, -190)]
    return state(own + foe)


print("--- 1. wall by height: A1.10 shoots only with the new version, E1.2 in front of the wall pulls nobody down")
old, new = make(OLD_T), make(NEW_T)
go, gn = run(old, scene_1852()), run(new, scene_1852())
check("old version: A1.10 (7 m from the wall line, 9 m high) does not shoot", target(grp(go, "A1.10")) is None, grp(go, "A1.10"))
# since the game test 22:42 an enemy at the foot of the wall (E1.6, 7.5 m from the wall line, 14.5 m from A1.10) is a ladder: the
# archers come down early instead of waiting until they hang in melee. The old height checks use a scene without ladder enemies.
check("new version: A1.10 comes down for the ladder enemy E1.6 (14.5 m, foot of the wall)", new.siege_roles["A1.10"][0] == "inner_missile",
      new.siege_roles["A1.10"])
sc2 = lambda: state([U("A1.1", "phalanx", 0, -20), U("A1.10", "archer", 50, -93, alt=109), U("E1.6", "foe", 50, -130)])
n2 = make(NEW_T)
g2_ = run(n2, sc2())
check("new version: A1.10 shoots (wall by height) at E1.6 standing 30 m in front of the wall (no ladder yet)",
      target(grp(g2_, "A1.10")) == "E1.6" and n2.siege_roles["A1.10"][0] == "wall", grp(g2_, "A1.10"))
check("old version: E1.2 (3.5 m in front of the wall) pulls A1.11 down", old.siege_roles["A1.11"][0] == "inner_missile",
      old.siege_roles["A1.11"])
check("new version: E1.2 at the foot of the wall (ladder, 3.5 m from the wall line) pulls A1.11 down early",
      new.siege_roles["A1.11"][0] == "inner_missile", new.siege_roles["A1.11"])
check("new version: height known for the scene (ground 100 m)", abs(new.ground_at(50, -93) - 100) < 1e-6, new.ground_at(50, -93))

print("--- 2. missiles below: at the square, off the paths, never at a gate")
sp_old, sp_new = spot(grp(go, "A1.12")), spot(grp(gn, "A1.12"))
check("old version: A1.12 stands on a path from a gate (%s)" % (sp_old,),
      sp_old is not None and min(route_dist(sp_old, g) for g in City.gates) < 3, sp_old)
gd = lambda p: min(math.hypot(p[0] - g["pos"][0], p[1] - g["pos"][1]) for g in City.gates)
check("new version: A1.12 not at a gate (%s, %.0f m from the nearest gate)" % (sp_new, gd(sp_new)), gd(sp_new) >= 30, sp_new)
check("new version: A1.12 at least 12 m from every path gate to square",
      min(route_dist(sp_new, g) for g in City.gates) >= 12 or math.hypot(*sp_new) < 20, sp_new)
check("new version: A1.12 does not shoot at enemies in front of the wall", target(grp(gn, "A1.12")) is None, grp(gn, "A1.12"))

print("--- 3. down only at 25 m, only for an enemy on the wall or in the city, or without ammunition")


def wall_case(foe_x, foe_alt, foe_z=-97.0, ammo=None, foe_in_city=False):
    own = [U("A1.1", "phalanx", 0, -20), U("A1.20", "archer", -60, -97, alt=109, ammo=ammo)]
    foe = [U("E1.8", "foe", foe_x, foe_z, alt=foe_alt), U("E1.9", "foe", 0, -190)]
    t = make(NEW_T)
    g = run(t, state(own + foe))
    return t, g


t30, g30 = wall_case(-30, 109)      # enemy on the wall 30 m away: comes down (Z1b: a ladder enemy on top counts for the 45 m rule)
check("enemy on the wall 30 m away: archers come down (ladder enemy already on top, 45 m rule, Z1b)",
      t30.siege_roles["A1.20"][0] == "inner_missile", t30.siege_roles["A1.20"])
s30 = spot(grp(g30, "A1.20"))
check("... to a place inside, at least 25 m from the enemy, in range, not at a gate (%s)" % (s30,),
      s30 is not None and math.hypot(s30[0] + 30, s30[1] + 97) >= 25 and math.hypot(s30[0] + 30, s30[1] + 97) <= 66.5
      and gd(s30) >= 30 and abs(s30[0]) < 100 and abs(s30[1]) < 100, s30)
t20, g20 = wall_case(-40, 109)      # 20 m: in melee on the wall walk, a march order only gets it hit in the back (Z1b)
check("enemy on the wall 20 m away: archers fight it where they stand (no march order in melee, Z1b)",
      t20.siege_roles["A1.20"][0] == "wall" and target(grp(g20, "A1.20")) == "E1.8", (t20.siege_roles["A1.20"], grp(g20, "A1.20")))
tg, gg = wall_case(-30, 100, foe_z=-103.5)    # enemy at the foot of the wall outside, 31 m away, ground level
check("enemy at ground level in front of the wall (even 20 m away) pulls nobody down",
      wall_case(-40, 100, foe_z=-103.5)[0].siege_roles["A1.20"][0] == "wall")
tn, gn2 = wall_case(-30, 109, ammo=0)
check("without ammunition they come down", tn.siege_roles["A1.20"][0] == "inner_missile", tn.siege_roles["A1.20"])

print("--- 4. blocks: only heavy melee infantry, phalanx first, strongest if no heavy one")


def block_case(types):
    own = [U("A1.%d" % (i + 21), ty, -20 + 10 * i, 10) for i, ty in enumerate(types)]
    own += [U("A1.7", "archer", 30, 30), U("A1.8", "horse", -30, 20), U("A1.9", "chief", 0, 30)]
    foe = [U("E1.1", "foe", 60, -150), U("E1.2", "foe", 130, -10)]
    t = make(NEW_T)
    run(t, state(own + foe))
    return {r[1]: u for u, r in t.siege_roles.items() if r[0] == "block"}, t


b1, t1 = block_case(["phalanx", "heavy", "light"])
check("phalanx and heavy infantry block, light infantry does not (%s)" % b1,
      sorted(b1.values()) == ["A1.21", "A1.22"], b1)
check("archers, cavalry and the general never block", not ({"A1.7", "A1.8", "A1.9"} & set(b1.values())), b1)
b2, _t = block_case(["heavy", "light", "light"])
check("without phalanx: the heaviest melee unit blocks first (%s)" % b2, "A1.21" in b2.values(), b2)
b3, _t = block_case(["light"])
check("without any heavy fighter the strongest melee unit blocks (%s)" % b3, "A1.21" in b3.values(), b3)

print("--- 5. directives: missiles to a gate refused, onto the wall allowed for missiles and infantry")
t = make(NEW_T)
st = scene_1852()
for _i, _x in (("A1.4", 10), ("A1.6", 20), ("A1.8", 30)):
    st["units"].append(U(_i, "light", _x, 20))
    st["by_id"][_i] = st["units"][-1]
run(t, st)
RES = next(u for u, r in t.siege_roles.items() if r[0] == "reserve")
d_gate = {"unit": "A1.12", "action": "move", "x": 5.0, "z": -90.0}
check("missiles to a gate: refused", t.siege_directive_check(d_gate, st) is not None, t.siege_directive_check(d_gate, st))
d_wall = {"unit": RES, "action": "move", "x": 20.0, "z": -98.0}
check("infantry of the reserve onto the wall: accepted, role wall",
      t.siege_directive_check(d_wall, st) is None and t.siege_roles[RES][0] == "wall", t.siege_roles.get(RES))
d_wall2 = {"unit": "A1.12", "action": "move", "x": 98.0, "z": 40.0}
check("missiles onto the wall: accepted, role wall",
      t.siege_directive_check(d_wall2, st) is None and t.siege_roles["A1.12"][0] == "wall", t.siege_roles.get("A1.12"))
check("general onto the wall: refused", t.siege_directive_check({"unit": "A1.9", "action": "move", "x": 20.0, "z": -98.0}, st) is not None)
blk = [u for u, r in t.siege_roles.items() if r[0] == "block"]
check("a unit that blocks a gate: onto the wall refused (blocks keep their gate), blocks present: %s" % blk,
      bool(blk) and t.siege_directive_check({"unit": blk[0], "action": "move", "x": 20.0, "z": -98.0}, st) is not None, blk)
check("unit on the wall off the wall: refused", t.siege_directive_check({"unit": "A1.12", "action": "move", "x": 0.0, "z": 0.0}, st) is not None)

print("--- 6. ships stay in the harbour")
own = [U("A1.1", "phalanx", 0, -20), U("A2.1", "galley", 150, -150, alt=0)]
t = make(NEW_T)
g0 = run(t, state(own + [U("E1.1", "foe", 170, -150, alt=0)]))
check("default (Z1b): no group for the ship, the executor never commands ships", grp(g0, "A2.1") is None, grp(g0, "A2.1"))
NEW_T.SIEGE_SHIPS_COMMAND = True    # the harbour logic below stays for later (Z19), switched on for the test
t = make(NEW_T)
g1 = run(t, state(own + [U("E1.1", "foe", 170, -150, alt=0)]))
check("ship shoots an enemy in range from its place", target(grp(g1, "A2.1")) == "E1.1", grp(g1, "A2.1"))
own2 = [U("A1.1", "phalanx", 0, -20), U("A2.1", "galley", 175, -150, alt=0)]   # drifted 25 m
g2 = run(t, state(own2 + [U("E1.1", "foe", 900, -900, alt=0)], tick=1010))
check("ship that drifted goes back to its starting place (%s)" % (spot(grp(g2, "A2.1")),),
      spot(grp(g2, "A2.1")) == (150.0, -150.0), grp(g2, "A2.1"))
st = state(own + [U("E1.1", "foe", 900, -900, alt=0)])
check("order to sail away: refused", t.siege_directive_check({"unit": "A2.1", "action": "move", "x": 400.0, "z": -150.0}, st) is not None)
check("order to attack a target out of range: refused",
      t.siege_directive_check({"unit": "A2.1", "action": "attack", "target": "E1.1"}, st) is not None)
NEW_T.SIEGE_SHIPS_COMMAND = False
go2 = run(make(OLD_T), state(own + [U("E1.1", "foe", 170, -150, alt=0)]))
check("old version: no command for the ship at all", grp(go2, "A2.1") is None)

print("--- 7. ladders (game test 22:42): early descent, wall defenders, standing still, blocks keep the gate, gate threat by foot")
# a) archer on the wall (A1.20 at (-60,-97), 12 m ... wall walk 3 m from the wall line) and an enemy foot unit at the foot of the wall
def lad_case(foe_type, fx, fz, falt=100.0, extra=None):
    own = [U("A1.1", "phalanx", 0, -20), U("A1.20", "archer", -60, -97, alt=109)] + (extra or [])
    foe = [U("E1.8", foe_type, fx, fz, alt=falt), U("E1.9", "foe", 0, -190)]
    t = make(NEW_T)
    g = run(t, state(own + foe))
    return t, g

tl, gl = lad_case("foe", -85, -104)          # foot at the wall base, 26 m away: ladder (not at a gate: those are rams)
check("enemy foot at the foot of the wall 26 m away: archers come down BEFORE melee (ladder rule, 45 m)",
      tl.siege_roles["A1.20"][0] == "inner_missile" and "ladder" in tl.siege_down["A1.20"][0], tl.siege_down.get("A1.20"))
tl2, _g = lad_case("foe", -104, -30)          # 80 m away: stays and shoots
check("the same enemy 80 m away: archers stay on the wall", tl2.siege_roles["A1.20"][0] == "wall", tl2.siege_roles["A1.20"])
tl3, _g = lad_case("horse", -85, -104)       # cavalry cannot use ladders
check("cavalry at the foot of the wall is no ladder: archers stay", tl3.siege_roles["A1.20"][0] == "wall", tl3.siege_roles["A1.20"])
tl4, _g = lad_case("foe", -85, -104, falt=104.0)   # climbing: 4 m up
check("enemy foot climbing (4 m up, 26 m away): archers come down", tl4.siege_roles["A1.20"][0] == "inner_missile")
tl5, _g = lad_case("foe", -85, -140)         # 40 m from the wall line, not at the wall
check("enemy foot 40 m in front of the wall: no ladder, archers stay", tl5.siege_roles["A1.20"][0] == "wall")

# b) wall defenders
ex = [U("A1.30", "heavy", 40, 30), U("A1.31", "phalanx", 30, 40), U("A1.32", "light", 20, 50), U("A1.33", "heavy", 60, 50)]
td, gd_ = lad_case("foe", -85, -104, extra=ex)
wd = [u for u, r in td.siege_roles.items() if r[0] == "wall" and u in td.wall_def]
check("ladder enemy at the wall: heavy infantry goes up to meet it on its own (%s)" % wd, len(wd) == 1 and wd[0] in ("A1.30", "A1.33", "A1.32"), wd)
if wd:
    g_ = grp(gd_, wd[0])
    sp = spot(g_)
    # Z1b: a move order to a point on the wall line did not move A1.6 from the ground; it waits at the foot inside
    check("... order: wait inside at the foot of the wall, near the enemy (%s)" % (sp,),
          g_["task"] == "move" and sp is not None and 10.0 <= td.city.wall_dist(*sp) <= 30.0
          and td.city.is_inside(*sp) and abs(sp[0] + 85) < 25, g_)
    check("... a phalanx is not chosen while other infantry is there", wd[0] != "A1.31", wd)
# the enemy goes away: after 40 s the defender comes down again
st_far = state([U("A1.1", "phalanx", 0, -20)] + ex + [U("E1.8", "foe", 400, 400, alt=100), U("A1.20", "archer", -60, -97, alt=109)], tick=1100)
run(td, st_far)
check("no ladder enemy near for 40 s: the defender goes back into the reserve", not td.wall_def and td.siege_roles[wd[0]][0] == "reserve" if wd else False,
      (td.wall_def, td.siege_roles.get(wd[0]) if wd else None))
tmax2 = make(NEW_T)
many = [U("E1.%d" % (40 + i), "foe", -104, -80 + 30 * i) for i in range(5)]
run(tmax2, state([U("A1.1", "phalanx", 0, -20)] + ex + many))
check("at most %d infantry units go up (%d did)" % (NEW_T.SIEGE_WALLDEF_MAX, len(tmax2.wall_def)), 0 < len(tmax2.wall_def) <= NEW_T.SIEGE_WALLDEF_MAX)

# c) archers on the wall that wait stand still with a fixed facing, and the executor keeps that facing while the enemy moves
OWN = [U("A1.1", "phalanx", 0, -20), U("A1.20", "archer", -60, -97, alt=109)]
tw = make(NEW_T)
g1 = run(tw, state(OWN + [U("E1.8", "foe", 0, -400)]))
gw = grp(g1, "A1.20")
check("archer on its place with nothing in range: halt with a fixed facing to the outside (%s)" % (gw,),
      gw is not None and gw["task"] == "halt" and gw.get("face") and gw["face"][1] < -100 and abs(gw["face"][0] + 60) < 5, gw)
import twai_exec as X
ex1 = X.Executor()
st1 = state(OWN + [U("E1.8", "foe", 0, -400)])
for u in st1["units"]:
    u.setdefault("under_fire", False)
ex1.set_plan({"groups": g1}, st1)
o1 = ex1.step(st1)["A1.20"]
st2 = state(OWN + [U("E1.8", "foe", -300, -400)])
ex1.set_plan({"groups": g1}, st2)
o2 = ex1.step(st2)["A1.20"]
check("executor: halt order for the archer with the same facing although the enemy moved by 300 m (%s, %s)" % (o1, o2),
      o1[0] == "halt" and o2[0] == "halt" and abs(o1[3] - o2[3]) < 1.0, (o1, o2))
# archer pushed 40 m from its place: goes back with the same fixed facing
g3 = run(tw, state([OWN[0], U("A1.20", "archer", -20, -97, alt=109), U("E1.8", "foe", 0, -400)], tick=1020))
check("archer 40 m from its place: move order back with a fixed facing", grp(g3, "A1.20")["task"] == "move" and grp(g3, "A1.20").get("face"), grp(g3, "A1.20"))

# d) blocks keep their gate
tb = make(NEW_T)
own = [U("A1.1", "phalanx", 0, -20), U("A1.2", "heavy", 20, 20), U("A1.3", "heavy", -30, 30), U("A1.5", "horse", -10, 10)]
# Z13y: an enemy stands on the wall (E1.7), so only a gate with enemy foot near it keeps a block: E1.8 57 m from the North
# gate (was 72 m, beyond SIEGE_GATE_FOOT_M)
stb = state(own + [U("E1.8", "foe", 40, -140), U("E1.7", "foe", 90, -60, alt=109)])
run(tb, stb)
bl = {u: r[1] for u, r in tb.siege_roles.items() if r[0] == "block"}
check("blocks assigned (%s)" % bl, len(bl) >= 1, bl)
bu = next(iter(bl))
far = {"unit": bu, "action": "attack", "target": "E1.8"}
check("directive: block attacks an enemy far from its gate: rejected", tb.siege_directive_check(far, stb) is not None, tb.siege_directive_check(far, stb))
check("directive: block moves away from its gate: rejected",
      tb.siege_directive_check({"unit": bu, "action": "move", "x": -60.0, "z": 60.0}, stb) is not None)
sp_b = tb.inner_spot({x["name"]: x for x in tb.city.gates}[bl[bu]], NEW_T.SIEGE_BLOCK_IN_M)
stb2 = state(own + [U("E1.8", "foe", sp_b[0] + 20, sp_b[1], alt=100)])
check("directive: block attacks an enemy at its gate: allowed", tb.siege_directive_check({"unit": bu, "action": "attack", "target": "E1.8"}, stb2) is None)

# e) gate threat by foot: one cavalry unit and the general at the second gate do not call a block there
tg = make(NEW_T)
own = [U("A1.1", "phalanx", 0, -20), U("A1.2", "heavy", 20, 20), U("A1.3", "heavy", -30, 30), U("A1.4", "heavy", 30, -30)]
foe = [U("E1.1", "chief", 100, 160), U("E1.6", "horse", 110, -150), U("E1.2", "foe", 200, 0), U("E1.3", "foe", 205, 10)]
run(tg, state(own + foe))
check("army (foot) at the East gate, general and cavalry at the other side: only the East gate is threatened (%s)" % sorted(tg.gates_hot),
      tg.gates_hot == {"East gate"}, tg.gates_hot)

print("\n%d failed" % len(FAILS) if FAILS else "\nall checks passed")
sys.exit(1 if FAILS else 0)
