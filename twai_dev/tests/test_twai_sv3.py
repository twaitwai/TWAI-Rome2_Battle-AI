"""test_twai_sv3.py - SV3: missile riders evade approaching foot early and turn away from the threat first
(twai_evadeturn.py, hooks in twai_skirmevade._apply and twai_escape). Replay of session 20261124_190959 (19:13:45):
the javelin riders A1.5 at (-5, 52) facing the enemy (heading 373.6, about 13.6 deg) throw at the missile foot E1.4
while the pikes E1.2 walk up from the front at 2.5 m/s; his general E1.1 stands about 82 m off on the right.
Synthetic states (positions in metres, types from twai_units.json). Start: python twai_dev/tests/test_twai_sv3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_escape as ESC
import twai_evadeturn as TV
import twai_exec as X
import twai_skirmevade as SV
import twai_tactics as T
__import__("twai_gen4").GEN4_ON = False   # GEN4 F5 (27.11.) evades the standing E1.1 of these scenes: SV3's
#   own rules are checked here, GEN4 in test_twai_gen4.py

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False          # the stub below stands in for tac.h1
__import__("twai_skirmintent").SV2_CAV_RING = False   # E1.1 stands still; SV3's own threat and side choice rule here
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.4": ("3c_Aux_Archers", "inf"), "E1.5": ("Gre_Bronze_Shield_Pike", "inf")}
HEAD = 373.6             # A1.5's heading in the trace (not normalised: 13.6 deg, facing +z, the enemy side)
HERE = (-5.0, 52.0)


def unit(uid, x, z, men=150, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (5.0, -100.0), (0.0, 255.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "advance", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def scene(tick, us, phase="battle"):
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}, "pa1_field": True}


def rider(x=HERE[0], z=HERE[1], head=HEAD, ammo=227.0, moving=False):
    return unit("A1.5", x, z, men=75, ammo=ammo, bearing=head, moving=moving)


def own_rest():
    return [unit("A1.1", 7, -260, 75), unit("A1.2", -7, -195), unit("A1.3", 14, -218, ammo=150.0),
            unit("A1.4", 18, -170, ammo=150.0)]


PLAN = {"name": "Plan task: shoots E1.4 then E1.3", "units": ["A1.5"], "task": "attack", "target": "E1.4",
        "keep_range_m": __import__("twai_plantask").PT1_KEEP_M, "on_target_lost": "halt"}   # as twai_plantask builds it


def walk(now, vel, secs=3):
    """Position history [(dt ago, x, z)] of an enemy at `now` moving with velocity vel (m/s)."""
    return [(s, now[0] - vel[0] * s, now[1] - vel[1] * s) for s in range(secs, -1, -1)]


def step(t, tick, us, groups, hist=None):
    """One SV1 (+SV3) pass on a copy of groups. Returns (st, {uid: group}, groups)."""
    st = scene(tick, us)
    t.tick, t.notes = tick, {}
    for uid, h in (hist or {}).items():
        t.poshist[uid] = [(tick - a, x, z) for a, x, z in h]
    gs = copy.deepcopy(groups)
    SV.apply(t, st, gs, t.foes(st))
    return st, {x: g for g in gs for x in g["units"]}, gs


def bear(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))


def off(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def foes(pikes=(-5.0, 110.0), vel=(0.0, -2.5), e11=(70.0, 20.0), extra=()):
    us = [unit("E1.2", *pikes, bearing=180.0), unit("E1.4", 20, 150), unit("E1.1", *e11, men=75)] + list(extra)
    hist = {"E1.2": walk(pikes, vel), "E1.4": walk((20, 150), (0, 0)), "E1.1": walk(e11, (0, 0))}
    return us, hist


# --- 1. Replay 19:13:45: pikes 58 m ahead close in at 2.5 m/s while A1.5 throws at E1.4 (SK1 fire attack)
check("switch SV3_ON is on by default", TV.SV3_ON is True)
check("unit data: E1.2 is pike or spear foot, A1.5 javelin cavalry",
      T.is_spear(DB.get(TYPES["E1.2"][0]) or {}, DB.role_of(unit("E1.2", 0, 0))) and
      DB.role_of(rider()) == "missile_cav", (DB.role_of(unit("E1.2", 0, 0)), DB.role_of(rider())))
logs = []
tac = tactician(logs)
fs, hist = foes()
us = [rider()] + fs + own_rest()
st, gof, gs = step(tac, 100, us, [PLAN], hist)
g = gof.get("A1.5") or {}
check("190959: the evade fires before contact (58 m) although SK1's fire attack runs",
      str(g.get("name")).startswith("Escape SV1") and g.get("run") is True, g)
sv3 = [l for l in logs if l.startswith("SV3: A1.5 evades E1.2 early")]
check("log 'SV3: A1.5 evades E1.2 early (58 m, closing 2.5 m/s, turn margin 45 m)'",
      sv3 and sv3[0] == "SV3: A1.5 evades E1.2 early (58 m, closing 2.5 m/s, turn margin 45 m)", logs)
mg, pike = TV.margin(tac, rider(), us[1], 2.5)
check("turn margin from turn loss x speed_run, at least the 45 m pike floor", pike and mg >= 45.0, (mg, pike))

wp = (g.get("waypoints") or [[None, None]])[0]
to = tuple(g.get("to") or (0, 0))
check("the run back lies over 100 deg off the facing: a side leg first, the group point stays the run point",
      wp[0] is not None and off(bear(HERE, to), HEAD) > 100 and T.dist(to, (wp[0], wp[1])) > 50, (wp, to))
E12 = (-5.0, 110.0)
check("the first leg does not reduce the distance to the pikes (and has no part toward them)",
      wp[0] is not None and T.dist(wp, E12) > T.dist(HERE, E12) and
      (wp[0] - HERE[0]) * (E12[0] - HERE[0]) + (wp[1] - HERE[1]) * (E12[1] - HERE[1]) < 0, wp)
check("side leg 40 m at 90 to 135 deg off the facing",
      wp[0] is not None and abs(T.dist(HERE, wp) - TV.SV3_LEG_M) < 1.0 and 90 - 1e-6 <= off(bear(HERE, wp), HEAD) <= 136,
      (wp, off(bear(HERE, wp), HEAD) if wp[0] is not None else None))
check("side choice: E1.1 82 m off on the right: left, although the pikes lean slightly left",
      any(l.startswith("SV3: A1.5 turns away left first (wp (") and "), then (" in l for l in logs), logs)

# --- 2. The leg reaches the bridge, ESC1 judges the real path
ex = X.Executor()
s2 = scene(100, us)
s2["pj2_db"] = DB
ex.set_plan({"intent": "t", "groups": copy.deepcopy(gs)}, s2)
mv = [l for l in ex.order_lines(s2, ex.step(s2)) if l.startswith("o=A1.5,move,")]
xz = [float(v) for v in mv[0].split(",")[2:4]] if mv else [9e9, 9e9]
check("executor: the first move order of A1.5 goes to the side point", wp[0] is not None and
      T.dist(xz, wp) < 2.0, (mv, wp))
seen = []
orig = TV.forecast


def spy(u, pts, e, vr, ve, turn_s, safe):
    seen.append([tuple(p) for p in pts])
    return orig(u, pts, e, vr, ve, turn_s, safe)


TV.forecast = spy
gs_e = copy.deepcopy(gs)
ESC.apply(tac, st, gs_e, tac.foes(st))
TV.forecast = orig
check("ESC1 judges the run over the side point then the run point (real path)",
      any(len(p) == 2 and T.dist(p[0], wp) < 1 and T.dist(p[1], to) < 1 for p in seen), seen)
ge = {x: g for g in gs_e for x in g["units"]}.get("A1.5") or {}
check("ESC1 on the longer path: A1.5 still runs (no counter, no facing)",
      str(ge.get("name")).startswith(("Escape SV1", "ESC1 A1.5 to spears")) and ge.get("task") == "move", ge)
r1 = ESC.forecast(rider(), to, us[1], 8.0, 4.0, 2.5, [])
r2 = TV.forecast(rider(), [to], us[1], 8.0, 4.0, 2.5, [])
r3 = TV.forecast(rider(), [tuple(wp), to], us[1], 8.0, 4.0, 1.0, [])
check("path forecast: one leg equals ESC1's forecast, the side leg adds its length and the second turn",
      r1 == r2 and r3[2] > 1.0 + (T.dist(HERE, wp) + T.dist(wp, to)) / 8.0, (r1, r2, r3))

# --- 3. The leg ends near the side point, then the plain run
dv = ((wp[0] - HERE[0]) / 40.0, (wp[1] - HERE[1]) / 40.0)
mid = (HERE[0] + dv[0] * 20, HERE[1] + dv[1] * 20)
fs3, hist3 = foes(pikes=(-5.0, 105.0))
st3, gof3, _ = step(tac, 101, [rider(*mid, head=bear(HERE, wp), moving=True)] + fs3 + own_rest(), [PLAN], hist3)
g3 = gof3.get("A1.5") or {}
check("leg over within 25 m of the side point: no waypoint, still the evade run",
      str(g3.get("name")).startswith("Escape SV1") and not g3.get("waypoints"), g3)

# --- 4. No early evade: standing block, walking past, far, bound
for name, kw, uss in (
        ("a standing pike block 50 m ahead", dict(pikes=(-5.0, 102.0), vel=(0.0, 0.0)), None),
        ("pikes 50 m ahead walking past sideways (2.5 m/s)", dict(pikes=(-5.0, 102.0), vel=(2.5, 0.0)), None),
        ("pikes 100 m ahead closing (the shots go on)", dict(pikes=(-5.0, 152.0)), None),
        ("pikes 50 m ahead bound in melee with own A1.3", dict(pikes=(-5.0, 102.0)), [unit("A1.3", -5, 122)])):
    t4 = tactician([])
    f4, h4 = foes(**kw)
    rest = [x for x in own_rest() if not uss or x["id"] not in [y["id"] for y in uss]] + (uss or [])
    _, g4, _ = step(t4, 100, [rider()] + f4 + rest, [PLAN], h4)
    check("no early evade: %s" % name, g4["A1.5"]["name"] == PLAN["name"], g4["A1.5"])

# --- 5. Any melee foot too (floor 30 m: limit 55 m)
res = []
for z in (102.0, 122.0):
    t5 = tactician([])
    f5, h5 = foes(pikes=(-5.0, 400.0), vel=(0, 0), extra=[unit("E1.3", -5, z)])
    h5["E1.3"] = walk((-5, z), (0.0, -2.5))
    _, g5, _ = step(t5, 100, [rider()] + f5 + own_rest(), [PLAN], h5)
    res.append(g5["A1.5"]["name"])
check("other melee foot closing: evade at 50 m, not at 70 m", res[0].startswith("Escape SV1") and
      res[1] == PLAN["name"], res)

# --- 6. Side choice
t6 = tactician([])
u6 = rider()
e_r = unit("E1.2", 30, 95, bearing=220.0)
e_l = unit("E1.2", -45, 92, bearing=140.0)
far = [unit("E1.4", 20, 300)]
s6 = scene(100, [u6, e_r] + far + own_rest())
back = (-14.0, -151.0)
sr = TV.side_leg(t6, s6, u6, back, e_r, [e_r] + far)
sl = TV.side_leg(t6, s6, u6, back, e_l, [e_l] + far)
check("side away from the threat: pikes front right -> left, front left -> right",
      sr and sr[1] == "left" and sl and sl[1] == "right", (sr, sl))
ahead = unit("E1.2", -5, 110, bearing=180.0)
ol, orr = unit("E1.1", -60, 40, men=75), unit("E1.1", 60, 40, men=75)
a1 = TV.side_leg(t6, s6, u6, back, ahead, [ahead, ol] + far)
a2 = TV.side_leg(t6, s6, u6, back, ahead, [ahead, orr] + far)
check("pikes dead ahead: the side away from another enemy (E1.1 left -> right, right -> left)",
      a1 and a1[1] == "right" and a2 and a2[1] == "left", (a1, a2))
t6.map_bounds = (-55.0, 600.0, -600.0, 600.0)   # every left point (90 to 135 deg) lies within 20 m of x = -55
mbl = TV.side_leg(t6, s6, u6, back, e_r, [e_r] + far)
t6.map_bounds = None
front = unit("E1.5", -95, 52, bearing=90.0)   # another pike block whose front covers the left side point
fr = TV.side_leg(t6, s6, u6, back, e_r, [e_r, front] + far)
check("never off the map bounds nor into a pike front: the other side (or none)",
      (mbl is None or mbl[1] == "right") and (fr is None or fr[1] == "right") and (mbl or fr), (mbl, fr))
check("no side leg when the run lies within 100 deg of the facing",
      TV.side_leg(t6, s6, rider(head=180.0), back, e_r, [e_r] + far) is None)

# --- 7. Melee contact (the 19:13:49 case, 24 m): SV1's evade, now with the side leg
t7 = tactician([])
f7, h7 = foes(pikes=(-5.0, 76.0))
_, g7, _ = step(t7, 100, [rider()] + f7 + own_rest(), [PLAN], h7)
w7 = (g7["A1.5"].get("waypoints") or [[None, None]])[0]
check("in contact (24 m): evade with a side leg that opens the distance", g7["A1.5"]["name"].startswith(
    "Escape SV1") and w7[0] is not None and T.dist(w7, (-5, 76)) > 24.0, g7["A1.5"])

# --- 8. Switch off: today's behaviour
TV.SV3_ON = False
l8 = []
_, g8, _ = step(tactician(l8), 100, [rider()] + fs + own_rest(), [PLAN], hist)
_, g9, _ = step(tactician([]), 100, [rider()] + f7 + own_rest(), [PLAN], h7)
TV.SV3_ON = True
check("switch off: no early evade (fire attack stays), contact evade without a side leg, no SV3 log",
      g8["A1.5"]["name"] == PLAN["name"] and g9["A1.5"]["name"].startswith("Escape SV1") and
      not g9["A1.5"].get("waypoints") and not any(l.startswith("SV3") for l in l8), (g8["A1.5"], g9["A1.5"]))

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
