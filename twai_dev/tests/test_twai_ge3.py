"""test_twai_ge3.py - GE3 (owner 21.11., game test 20261121_101943): sticky guards on the rider at the general and
keep-away of the general from faster riders (twai_genguard.py, hook in Tactician.step after general_groups).
Part A through Tactician.step (box guard dropped on contact, GE1 "caught by") and through GG.apply on built groups;
Part B on built slot groups. Synthetic scenes, types from twai_units.json, H1 is a stub.
Start: python test_twai_ge3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as ACL
import twai_front2 as F2
import twai_genescape as GE
import twai_genfight as GX
import twai_genguard as GG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = (GG.GE3_ON, GE.GE1_ON, GX.GE2_ON, ACL.ARB1_ON)   # the regression may run this file with switches off
GG.GE3_ON = GE.GE1_ON = GX.GE2_ON = ACL.ARB1_ON = True
import twai_guardhold as GH6   # noqa: E402
GH6.GE6_ON = False   # GE6 (30.11.) keeps a guard in melee near the general; checks 5 and 9 pin the GE3 release rules
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Gal_Axewarriors", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.10": ("Rom_Hastati_Early_Allied", "inf"),
         "E1.4": ("Syr_Greek_Levies", "inf"), "E1.5": ("Gre_Light_Cav", "cav"),   # E1.5 7.5 m/s, the general 6.5
         "E1.7": ("Aux_Cataphract_1", "cav")}                                     # E1.7 5.6 m/s: slower than he


def unit(uid, x, z, men=150, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
         uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None):
    kw = kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, levels=None):
        self.levels = levels or {}

    def score(self, uid):
        return None

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs=None, levels=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -150.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.10": "line1", "A1.3": "line2", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None)


def name(g):
    return (g or {}).get("name")


def ap(t, k, pos, groups, kw=None):
    """GG.apply on a copy of groups (used = their units); returns the groups after it."""
    st = scene(k, pos, kw)
    t.tick = k
    t.observe(st)
    gs = copy.deepcopy(groups)
    used = {u for g in gs for u in g.get("units") or []}
    GG.apply(t, st, gs, t.foes(st), used)
    return gs


def box(uid, eid="E1.7"):
    return {"name": "Guard general %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
            "on_target_lost": "nearest"}


LINE2 = {"name": "Line 2", "units": ["A1.3", "A1.4"], "task": "move", "to": [0.0, -260.0], "shape": "line"}


# ---- Part A through Tactician.step: the box drops A1.3 when it touches the slow rider E1.7 at the general
def box_run(ge3=True, arb=True, logs=None):
    GG.GE3_ON, ACL.ARB1_ON = ge3, arb
    t = tactician(logs)
    out = []
    for k, a3 in ((0, (60, -200)), (1, (25, -185))):
        st = scene(k, {"A1.1": (0, -200, 75), "A1.3": a3 + (150,), "A1.4": (300, 100), "A1.10": (0, 100),
                       "E1.7": (0, -185, 80)})
        t.step(st)
        out.append([dict(g) for g in t.last_groups])
    GG.GE3_ON, ACL.ARB1_ON = True, True
    return t, out


logs = []
t, run = box_run(logs=logs)
g0, g1 = holder(run[0], "A1.3"), holder(run[1], "A1.3")
check("3: the box guards A1.3 on E1.7; next tick A1.3 touches E1.7 (box drops it): it stays on E1.7 as GE3 guard",
      name(g0) == "Guard general A1.3" and name(g1) == "Guard general GE3 A1.3" and g1["target"] == "E1.7"
      and any(x == "GE3: A1.3 stays on E1.7 (guard, in melee with it)" for x in logs),
      (name(g0), g1, [x for x in logs if "GE3" in x]))
check("4: A1.3 is in no other group (not in Line 2, not in others)",
      sum(1 for g in run[1] if "A1.3" in g["units"]) == 1 and not any(
          "A1.3" in g["units"] for g in run[1] if g["name"].startswith(("Line", "others"))),
      [(g["name"], g["units"]) for g in run[1]])
t_off, run_off = box_run(ge3=False)
check("1: switch off: A1.3 falls back to Line 2, no GE3 group, no GE3 memory",
      name(holder(run_off[1], "A1.3")) == "Line 2" and not any("GE3" in g["name"] for g in run_off[1])
      and "ge3" not in t_off.__dict__, [(g["name"], g["units"]) for g in run_off[1]])
check("13: H2 (F2.apply, run after the hook in step) leaves the GE3 guard alone: target and task unchanged",
      T.FRONT2_ON and g1.get("task") == "attack" and g1.get("target") == "E1.7"
      and "Guard general GE3 A1.3".startswith(F2.KEEP_PREFIX), g1)
c = ACL.claim_of(t, "A1.3", 1)
t_na, run_na = box_run(arb=False)
check("14: ARB1 claim of the GE3 guard: src GE3, class emergency, priority 90; ARB1 off: the same group, no claim",
      c is not None and c["src"] == "GE3" and c["prio"] == 90 and c["cls"] == "emergency"
      and name(holder(run_na[1], "A1.3")) == "Guard general GE3 A1.3" and not ACL.claim_of(t_na, "A1.3"), (c,))

# ---- 2. siege: nothing
t = tactician()
t.siege_def = lambda: True
P0 = {"A1.1": (0, -200, 75), "A1.3": (25, -185), "A1.4": (300, 100), "E1.7": (0, -185, 80)}
ap(t, 0, dict(P0, **{"A1.3": (60, -200)}), [box("A1.3"), LINE2])
gs = ap(t, 1, P0, [LINE2])
check("2: siege defence: GE3 does nothing (A1.3 stays in Line 2, no memory)",
      name(holder(gs, "A1.3")) == "Line 2" and "ge3" not in t.__dict__, gs)


# ---- Part A on built groups: release rules
def release(pos1, kw1=None, k1=1, levels=None, ticks=()):
    logs = []
    t = tactician(logs, levels)
    ap(t, 0, dict(P0, **{"A1.3": (60, -200)}), [box("A1.3"), LINE2])
    for k in ticks:
        ap(t, k, pos1, [LINE2], kw1)
    gs = ap(t, k1, pos1, [LINE2], kw1)
    return name(holder(gs, "A1.3")), [x for x in logs if x.startswith("GE3")]


r = release(dict(P0, **{"E1.4": (40, -185)}))
check("5: A1.3 in melee with E1.7 and touching E1.4 too: released (back in Line 2)",
      r[0] == "Line 2" and "GE3: A1.3 guard on E1.7 over (fights E1.4)" in r[1], r)
r = release(P0, {"E1.7": {"routing": True}})
check("6: the rider routs: released", r[0] == "Line 2" and "GE3: A1.3 guard on E1.7 over (routs)" in r[1], r)
r = release(dict(P0, **{"A1.3": (70, -200), "E1.7": (70, -260, 80)}))
check("7: A1.3 70 m from the general and 60 m from E1.7 (not in melee): released",
      r[0] == "Line 2" and "GE3: A1.3 guard on E1.7 over (70 m from the general)" in r[1], r)
FREE = dict(P0, **{"A1.3": (40, -200), "E1.7": (0, -160, 80)})   # 40 m from him, 57 m from the rider
r10, r11 = release(FREE, k1=10), release(FREE, k1=11, ticks=(10,))
check("8: not in melee, 40 m from the general: kept at 10 s, released at 11 s",
      r10[0] == "Guard general GE3 A1.3" and r11[0] == "Line 2"
      and "GE3: A1.3 guard on E1.7 over (10 s)" in r11[1], (r10, r11))
r30, r60, r61 = release(P0, k1=30), release(P0, k1=60, ticks=(30,)), release(P0, k1=61, ticks=(30, 60))
check("9: in melee: kept at 30 s and 60 s, released at 61 s",
      r30[0] == r60[0] == "Guard general GE3 A1.3" and r61[0] == "Line 2"
      and "GE3: A1.3 guard on E1.7 over (60 s)" in r61[1], (r30, r60, r61))
BOXFULL = [box("A1.4"), box("A1.5"), {"name": "Line 2", "units": ["A1.3"], "task": "move", "to": [0, -260]}]
P2 = dict(P0, **{"A1.4": (-40, -180), "A1.5": (-40, -220)})
t = tactician()
ap(t, 0, dict(P0, **{"A1.3": (60, -200)}), [box("A1.3"), LINE2])
melee = ap(t, 1, P2, BOXFULL)                         # A1.3 in melee with E1.7
logs = []
t2 = tactician(logs)
ap(t2, 0, dict(P0, **{"A1.3": (60, -200)}), [box("A1.3"), LINE2])
free = ap(t2, 1, dict(P2, **{"A1.3": (40, -200), "E1.7": (0, -160, 80)}), BOXFULL)   # 57 m from E1.7: no melee
check("10: box full with 2 fresh guards on E1.7: the old guard A1.3 in melee is kept (no cap); not in melee: not kept",
      name(holder(melee, "A1.3")) == "Guard general GE3 A1.3" and name(holder(free, "A1.3")) == "Line 2"
      and "GE3: A1.3 not kept on E1.7 (2 guards on it already)" in logs, (melee, free, logs))

# ---- 11. GE1 through Tactician.step (GE2 off, worn general: no GN1): the foot unit that caught the chaser stays
GX.GE2_ON = False
logs = []
t = tactician(logs, {"A1.1": 4})
steps = [((0, -200), (0, -185)), ((0, -290), (0, -270)), ((0, -330), (0, -285)), ((0, -335), (0, -285))]
held = []
for k, (gp, ep) in enumerate(steps):
    st = scene(k, {"A1.1": gp + (75,), "A1.3": (0, -300), "A1.4": (300, 100), "A1.10": (0, 100), "E1.5": ep + (80,)})
    t.step(st)
    held.append(name(holder(t.last_groups, "A1.3")))
GX.GE2_ON = True
check("11: GE1 ride to A1.3, the chaser E1.5 caught by A1.3 (job over): A1.3 stays on E1.5 as GE3 guard",
      any("GE1: general A1.1 escape from E1.5 over (E1.5 caught by A1.3)" in x for x in logs)
      and held[-1] == "Guard general GE3 A1.3" and holder(t.last_groups, "A1.3")["target"] == "E1.5",
      (held, [x for x in logs if "GE1" in x or "GE3" in x]))

# ---- 12. GE2 switch to fight (job state set as GE2 leaves it): the old foot unit stays on the chaser
logs = []
t = tactician(logs)
PF = {"A1.1": (0, -200, 75), "A1.3": (0, -250), "A1.4": (300, 100), "E1.5": (0, -215, 80)}
job = {"gen": "A1.1", "chaser": "E1.5", "t0": 0, "far": None, "foot": "A1.3", "fight": False, "seen": 0, "ge2": True,
       "contact": False, "helpers": [], "solo": None}
t.ge1 = {"job": job, "tick": 0, "said": {}, "broken": False}
ap(t, 0, PF, [LINE2])
job.update(foot=None, fight=True, contact=True, seen=1)
gs = ap(t, 1, PF, [LINE2])
check("12: GE2 switches to the fight (foot None): the old foot A1.3 (35 m from E1.5) is kept as GE3 guard",
      name(holder(gs, "A1.3")) == "Guard general GE3 A1.3" and holder(gs, "A1.3")["target"] == "E1.5", (gs, logs))

# ---- Part B: keep-away on the general's slot group
G = (0, -200, 75)


def slot(x, z, nm="General"):
    return {"name": nm, "units": ["A1.1"], "task": "move", "to": [float(x), float(z)], "shape": "free",
            "positions": [{"unit": "A1.1", "x": float(x), "z": float(z)}], "run": False}


def kb(pos, sl, k=0, t=None, logs=None, kw=None):
    t = t or tactician(logs)
    gs = ap(t, k, pos, [sl], kw)
    return holder(gs, "A1.1"), t


BP = {"A1.1": G, "A1.3": (0, -280), "A1.10": (0, -120), "E1.5": (0, -50, 80)}
s15 = slot(0, -230)
g, _ = kb(BP, s15)
check("15: safe slot (190 m from E1.5, way away from it, A1.3 nearer): unchanged", g == s15, g)
s16 = slot(40, -90)
g, _ = kb(dict(BP, **{"E1.7": (0, -50, 80), "E1.5": (900, 900, 80)}), s16)
check("16: a slower rider (E1.7) 57 m from the slot: unchanged", g == s16, g)
logs = []
g, _ = kb(BP, s16, logs=logs)
check("17: slot 57 m from E1.5 (as fast or faster): replaced by a point behind A1.3, logged",
      name(g) == "General GE3 keeps off" and abs(g["to"][1] + 305) < 1 and g["run"]
      and any(x.startswith("GE3: general A1.1 keeps off E1.5 (free, 150 m): slot (40, -90) unsafe (57 m from it), "
                           "to (0, -305) behind A1.3") for x in logs), (g, logs))
logs = []
g, _ = kb(dict(BP, **{"E1.5": (30, -50, 80)}), slot(0, 60), logs=logs)
check("18: slot 114 m from E1.5, but the way passes 30 m from it: replaced",
      name(g) == "General GE3 keeps off" and any("unsafe (way passes 30 m from it)" in x for x in logs), (g, logs))
logs = []
g, _ = kb({"A1.1": G, "A1.3": (200, -300), "E1.5": (-150, -100, 80)}, slot(-50, -200), logs=logs)
check("19: E1.5 141 m from the slot, the only foot 269 m from it: replaced",
      name(g) == "General GE3 keeps off" and any("unsafe (it is nearer to it than any own foot)" in x for x in logs),
      (g, logs))
TANG = dict(BP, **{"A1.10": (20, -40)})   # E1.5 in melee with A1.10


def tangled(ago):
    t = tactician()
    t.gen_esc_last = ("E1.5", 100 - ago)
    return name(kb(TANG, s16, k=100, t=t)[0])


check("20: E1.5 in melee with A1.10, chaser of an escape: counts 30 s after it, not 31 s",
      tangled(30) == "General GE3 keeps off" and tangled(31) == "General", (tangled(30), tangled(31)))
logs = []
RESC, GG.GE3_RESCUE_ON = GG.GE3_RESCUE_ON, False     # the rescue (test_twai_ge3b.py) replaces the halt when on
g, _ = kb({"A1.1": G, "A1.5": (-40, -220), "E1.5": (0, -50, 80)}, s15, logs=logs)
GG.GE3_RESCUE_ON = RESC
check("21: no own foot (every point nearer to E1.5), rescue off: the general halts, logged",
      g == {"name": "General GE3 holds", "units": ["A1.1"], "task": "halt"}
      and "GE3: general A1.1 holds: every way passes E1.5" in logs, (g, logs))
ge = [{"name": "General escapes GE1", "units": ["A1.1"], "task": "move", "to": [40.0, -90.0], "run": True, "ge1": True},
      {"name": "Guard general GE1 A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.5", "run": True}]
gx = [{"name": "General GE2 counter-charge", "units": ["A1.1"], "task": "attack", "target": "E1.5", "run": True}]
t = tactician()
a1, a2 = ap(t, 0, BP, ge), ap(t, 1, BP, gx)
t = tactician()
t.ge1 = {"job": dict(job, seen=0), "tick": 0, "said": {}, "broken": False}
a3 = ap(t, 0, BP, [s16])
check("22: GE1 and GE2 groups never changed; a slot group while a GE1 / GE2 job runs: unchanged",
      a1 == ge and a2 == gx and a3 == [s16], (a1, a2, a3))
logs = []
t = tactician(logs)
h0 = kb(BP, s16, k=0, t=t)[0]
h1 = kb(dict(BP, **{"E1.5": (0, 20, 80)}), s16, k=5, t=t)[0]     # slot now 120 m from E1.5: safe again
h2 = kb(dict(BP, **{"E1.5": (0, 20, 80)}), s16, k=11, t=t)[0]
check("23: hysteresis: unsafe at 0 s, safe again at 5 s: the point behind A1.3 stays; at 11 s back to the slot",
      name(h0) == name(h1) == "General GE3 keeps off" and h1["to"] == h0["to"] and h2 == s16
      and "GE3: general A1.1 back to his slot (40, -90)" in logs, (h0, h1, h2))
logs = []
t = tactician(logs)
old = GE.catches
GE.catches = lambda *a: 1 / 0
try:
    g, _ = kb(BP, s16, t=t)
    raised = False
except Exception:  # noqa
    raised = True
GE.catches = old
check("24: an internal error does not raise, it is logged as GE3 error",
      not raised and any(x.startswith("GE3 error: ZeroDivisionError") for x in logs), logs)

GG.GE3_ON, GE.GE1_ON, GX.GE2_ON, ACL.ARB1_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
