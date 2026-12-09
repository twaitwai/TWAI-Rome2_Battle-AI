"""test_twai_cyc1.py - CYC1: the general's GEN3 strike cycles (10 s in, out, 10 s pause, in again), a pull out goes
exactly back the way the rider came (GEN3 and F5), the pull out move goes out every 2 s (twai_strikecycle.py).
Synthetic situations (positions in metres, types from twai_units.json). Start: python twai_dev\\tests\\test_twai_cyc1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_tactics as T
import twai_exitpoint as EP  # noqa: E402
import twai_genplus as GNP
import twai_genrear as GR3
import twai_cavcycle as CC
import twai_strikecycle as CY

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
T.F5_ON = True
GNP.GN1_ON = False
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("MERC_Sam_Hired_Riders", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.6": ("GAR_Gre_Armed_Citizens", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None):
        self.scores = scores or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(scores=None, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores)
    return t


def base(gen):
    """General A1.1, A1.2 binds the pikes E1.2 at the front, A1.3 on the right, A1.4 behind."""
    return [unit("A1.1", gen[0], gen[1]), unit("A1.2", 0, 0), unit("A1.3", 70, 0), unit("A1.4", 0, -60),
            unit("E1.2", 0, 22)]


def call(t, tick, gen):
    st = scene(tick, base(gen))
    t.observe(st)
    t.kick.clear()                      # the commander clears tac.kick every tick
    g = st["by_id"]["A1.1"]
    return GR3.target(t, st, g, t.foes(st), t.own(st)), st


def slot(st):
    g = st["by_id"]["A1.1"]
    return [{"name": "General", "units": ["A1.1"], "task": "move", "to": [35.0, -70.0], "shape": "free",
             "positions": [{"unit": "A1.1", "x": 35.0, "z": -70.0}], "run": False, "face": [g["x"], g["z"] + 10]}]


def online(p, a, b, tol=1.0):
    """p on the straight line through a and b (distance to it under tol m)."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    return abs((p[0] - a[0]) * dz - (p[1] - a[1]) * dx) / math.hypot(dx, dz) < tol


def tid(r):
    return r["id"] if isinstance(r, dict) else ("PASS" if r is GR3.PASS else r)


_EP0, EP.ARB7C_MODE = EP.ARB7C_MODE, "off"   # ARB7c pin (GEN3 section only): the way in point is under test (live rides round A1.3)
# ---- GEN3: the ride in round the right side, impact at the right flank of the pikes -----------------------------
PATH = [(0, -70), (60, -20), (70, 20), (60, 28), (40, 26), (22, 25)]   # ticks 10 .. 15, contact at tick 15


def strike(t):
    r = None
    for k, p in enumerate(PATH):
        r, st = call(t, 10 + k, p)
    return r, st


logs = []
t = tactician(logs=logs)
r, st = strike(t)
j = GR3.job(t)
check("GEN3: the general rides in round the side and hits E1.2 (job, impact at tick 15)",
      tid(r) == "E1.2" and j is not None and j["hit"] == 15, (tid(r), j, logs[-3:]))
for k in range(16, 25):
    r, st = call(t, k, (22, 25))
check("GEN3: %d s after the impact he still fights" % (GR3.GEN3_STRIKE_S - 1), tid(r) == "E1.2", (tid(r), logs[-2:]))
r, st = call(t, 25, (22, 25))
m = t.gen3
o = m.get("out") or {}
to = o.get("to")
check("GEN3: %d s after the impact the strike ends, he rides out the way he came (log)" % GR3.GEN3_STRIKE_S,
      r is None and GR3.job(t) is None and to is not None
      and any("out the way he came" in x for x in logs if x.startswith("GEN3: A1.1 ends")), (tid(r), o, logs[-2:]))
came = (70.0, 20.0)                    # 3 s before the contact
check("GEN3: the out point lies on the approach line behind him (reverse of the charge), %.0f m out" % CY.CYC1_OUT_M,
      to is not None and online(to, came, (22, 25)) and abs(T.dist(to, (22, 25)) - CY.CYC1_OUT_M) < 1
      and T.dist(to, (0, 22)) > T.dist((22, 25), (0, 22)) + 60 and to[0] > 22, to)
gs = slot(st)
GR3.out_move(t, st, gs)
check("GEN3: his plain 'General' move goes to the out point ('General GEN3 out')",
      gs[0]["name"] == "General GEN3 out" and tuple(gs[0]["to"]) == to and gs[0]["run"], gs[0])
kicks = []
for k, p in zip(range(26, 30), [(30, 24), (40, 23), (50, 22), (60, 21)]):
    r, st = call(t, k, p)
    GR3.out_move(t, st, slot(st))
    kicks.append("A1.1" in t.kick)
check("GEN3: the out move goes out again every 2 s (ticks 27 and 29), not in between", kicks == [False, True, False,
      True] and r is None, (kicks, tid(r)))
r, st = call(t, 30, to)
gs = slot(st)
GR3.out_move(t, st, gs)
check("GEN3: at the out point the 10 s pause starts there (PASS, he holds at the out point, no resend)",
      r is GR3.PASS and m["rest"] == 30 and gs[0]["name"] == "General GEN3 out" and "A1.1" not in t.kick,
      (tid(r), m["rest"], gs[0]["name"]))
for k in range(31, 40):
    r, st = call(t, k, to)
check("GEN3: no new strike during the %d s pause" % GR3.GEN3_REST_S, r is GR3.PASS and GR3.job(t) is None, tid(r))
r, st = call(t, 40, to)
check("GEN3: after the pause he strikes E1.2 again (GEN3's checks passed again)",
      tid(r) == "E1.2" and GR3.job(t) is not None and GR3.job(t)["t0"] == 40, (tid(r), logs[-2:]))

EP.ARB7C_MODE = _EP0   # end of the ARB7c pin
# ---- F5: the rider pulls out the way it came; an enemy rider chasing still sends it to the own spears ------------
def run(t, tick, us, groups):
    st = scene(tick, us)
    t.notes = {}
    t.kick.clear()
    gs = copy.deepcopy(groups)
    CC.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}


def foot():
    return [unit("A1.2", 0, 0), unit("A1.3", 60, -30)]


ATT = [{"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.6", "run": True,
        "on_target_lost": "nearest"}]


def f5(on):
    CY.CYC1_ON = on
    t = tactician()
    t.poshist["A1.5"] = [(0, 170.0, 60.0), (1, 150.0, 50.0), (2, 130.0, 40.0), (3, 112.0, 30.0)]
    us = foot() + [unit("A1.5", 112, 30), unit("E1.6", 100, 35)]
    for k in range(3, 19):
        g = run(t, k, us, ATT)
    o = g["A1.5"]
    kick = []
    for k in range(19, 23):
        run(t, k, foot() + [unit("A1.5", 130, 40), unit("E1.6", 100, 35)], ATT)
        kick.append("A1.5" in t.kick)
    away = CC.away_point(t, scene(18, us), us[2], [us[3]])[0]
    CY.CYC1_ON = True
    return o, kick, away


o, kick, away = f5(True)
to = tuple(o["to"]) if o.get("to") else None
check("F5: after 15 s in contact the rider rides out ('F5 out A1.5')", o["name"] == "F5 out A1.5", o)
check("F5: the out point is on the approach line, 80 m back the way it came (not the old away point)",
      to is not None and online(to, (170, 60), (112, 30)) and abs(T.dist(to, (112, 30)) - CC.F5_OUT_M) < 1
      and to[0] > 112 and T.dist(to, away) > 10, (to, away))
check("F5: the out move goes out again every 2 s (ticks 20 and 22)", kick == [False, True, False, True], kick)

t = tactician()
t.poshist["A1.5"] = [(0, 170.0, 60.0), (1, 150.0, 50.0), (2, 130.0, 40.0), (3, 112.0, 30.0)]
t.poshist["E1.3"] = [(4, 100.0, 166.0), (5, 100.0, 160.0), (8, 100.0, 148.0), (9, 100.0, 144.0), (10, 100.0, 140.0)]
us = foot() + [unit("A1.5", 112, 30), unit("E1.6", 100, 35), unit("E1.3", 100, 140)]
for k in range(3, 11):
    g = run(t, k, us, ATT)
sp = T.add((60, -30), T.norm(60 - 100, -30 - 140), 40.0)
o = g["A1.5"]
check("F5: an enemy rider closing in still sends the rider behind the own spears A1.3 (ESC1/F5 exception)",
      o["name"] == "F5 out A1.5" and T.dist(tuple(o["to"]), sp) < 1 and t._f5["out"]["A1.5"]["why"] == "cav", o)

# ---- switch off gives today ---------------------------------------------------------------------------------
o, kick, away = f5(False)
check("switch off, F5: the old away point (bent toward the own foot) and no 2 s resend",
      o["name"] == "F5 out A1.5" and T.dist(tuple(o["to"]), away) < 1 and kick == [False] * 4, (o, away, kick))
CY.CYC1_ON = False
logs = []
t = tactician(logs=logs)
strike(t)
for k in range(16, 26):
    r, st = call(t, k, (22, 25))
gs = slot(st)
GR3.out_move(t, st, gs)
check("switch off, GEN3: back to his place (log), rest counted from the end of the strike, the slot move unchanged",
      r is None and t.gen3.get("out") is None and t.gen3["rest"] == 25 and gs[0]["name"] == "General"
      and any("back to his place" in x for x in logs if x.startswith("GEN3: A1.1 ends")), (tid(r), logs[-2:]))
CY.CYC1_ON = True

if fails:
    print("RESULT cyc1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT cyc1: OK (0 errors)")
