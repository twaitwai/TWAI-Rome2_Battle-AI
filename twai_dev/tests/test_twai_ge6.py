"""test_twai_ge6.py - GE6 (game test 20261130_151845, battle 2 end, A1.8 at t=907-963): a GE3 guard in melee near the
general holds; DG1 never withdraws it then (twai_guardhold.py, hooks in twai_genguard._why_not and
twai_disengage._run). Scene: our general A1.1 at (31, 29) in melee with the rider E1.6; the guard A1.8 (spears, line 2)
75 m away at (58, -41) touches E1.3 while it is remembered on the rider E1.4. Synthetic scenes, types from
twai_units.json, H1 is a stub. Start: python test_twai_ge6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import types

import twai_arbclaim as ACL
import twai_disengage as DG
import twai_disengage2 as D2
import twai_exec as X
import twai_general2 as G2
import twai_genescape as GE
import twai_genguard as GG
import twai_guardhold as GH6
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
GG.GE3_ON = GE.GE1_ON = ACL.ARB1_ON = GH6.GE6_ON = True
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.8": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati_Early_Allied", "inf"),
         "E1.3": ("Syr_Greek_Levies", "inf"), "E1.4": ("Gre_Light_Cav", "cav"), "E1.6": ("Gre_Light_Cav", "cav")}
BASE = {"A1.1": (31, 29, 72), "A1.8": (58, -41, 221), "A1.3": (0, 120), "E1.3": (58, -27, 200),
        "E1.4": (95, -70, 60), "E1.6": (31, 35, 80)}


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
    t.roles = {"A1.1": "general", "A1.8": "line2", "A1.3": "line1"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


LINE2 = {"name": "Line 2", "units": ["A1.8"], "task": "move", "to": [40.0, -120.0], "shape": "line"}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None)


def name(g):
    return str((g or {}).get("name"))


def run(k, pos=None, kw=None, t=None, logs=None, since=0, eid="E1.4", levels=None, mem=True):
    """GG.apply on a fresh Line 2 group with A1.8 remembered as a GE3 guard on eid. Returns (groups, tac, logs)."""
    logs = [] if logs is None else logs
    if t is None:
        t = tactician(logs, levels)
    if mem:
        t.__dict__.setdefault("ge3", {})
        GG._meta(t, k)
        t.ge3["A1.8"] = {"eid": eid, "since": since, "seen": since}
    st = scene(k, pos or BASE, kw)
    t.tick = k
    t.observe(st)
    gs = [copy.deepcopy(LINE2)]
    used = set()
    GG.apply(t, st, gs, t.foes(st), used)
    return gs, t, logs


def moved(**kv):
    p = dict(BASE)
    p.update(kv)
    return p


# ---- A: the battle 2 scene with GE6 on: A1.8 stays a guard on E1.3 (not "guard over (fights E1.3)")
gs, tac, logs = run(10)
h = holder(gs, "A1.8")
check("A1 A1.8 stays in a GE3 guard group", name(h).startswith("Guard general GE3"), name(h))
check("A2 its target is E1.3 (the enemy it fights)", (h or {}).get("target") == "E1.3", h)
check("A3 no Line 2 take-back", not any(name(g) == "Line 2" and "A1.8" in g["units"] for g in gs), gs)
check("A4 log GE6 holds with the rider at the general",
      any(l.startswith("GE6: A1.8 guard holds on E1.3") and "rider E1.6" in l for l in logs), logs)
check("A5 no GE3 release line", not any("guard on E1.4 over" in l for l in logs), logs)
check("A6 memory points at E1.3 now", tac.ge3.get("A1.8", {}).get("eid") == "E1.3", tac.ge3)
check("A7 held() for DG1", GH6.held(tac, "A1.8", 10) and GH6.held(tac, "A1.8", 11), tac.__dict__.get("_ge6"))

# ---- B: switch off: the old release (game test behaviour)
GH6.GE6_ON = False
gs, tac, logs = run(10)
check("B1 off: GE3 releases (fights E1.3)", any("guard on E1.4 over (fights E1.3)" in l for l in logs), logs)
check("B2 off: A1.8 stays in Line 2", name(holder(gs, "A1.8")) == "Line 2", holder(gs, "A1.8"))
check("B3 off: held() is False", not GH6.held(tac, "A1.8", 10))
GH6.GE6_ON = True

# ---- C: no rider within 60 m of the general and the guard 75 m from him: GE3's own rule
gs, tac, logs = run(10, moved(**{"E1.6": (31, 140, 80)}))
check("C1 rider gone from the general, guard 75 m off: released", any("over (fights E1.3)" in l for l in logs), logs)

# ---- D: guard within 60 m of the general, no rider near him: holds
gs, tac, logs = run(10, moved(**{"A1.1": (40, 5, 72), "E1.6": (31, 140, 80)}))
check("D1 guard 49 m from the general in melee: holds", name(holder(gs, "A1.8")).startswith("Guard general GE3")
      and any("49 m from the general" in l for l in logs if l.startswith("GE6:")), logs)

# ---- E: about to break (H1 level 4): GE3 releases it
gs, tac, logs = run(10, levels={"A1.8": 4})
check("E1 H1 level 4: released", not name(holder(gs, "A1.8")).startswith("Guard general"), holder(gs, "A1.8"))

# ---- F: the GE3_MAX_S cap does not end a held guard
gs, tac, logs = run(200, since=0)
check("F1 past GE3_MAX_S in melee: still a guard", name(holder(gs, "A1.8")).startswith("Guard general GE3"), logs)

# ---- G: its rider routs while it fights E1.3 near the general
gs, tac, logs = run(10, kw={"E1.4": {"routing": True}})
check("G1 own rider routs: kept on E1.3", (holder(gs, "A1.8") or {}).get("target") == "E1.3", logs)

# ---- H: touching its own rider as well: the rider stays the target
gs, tac, logs = run(10, moved(**{"E1.4": (70, -50, 60)}))
check("H1 touches its rider E1.4 too: target E1.4", (holder(gs, "A1.8") or {}).get("target") == "E1.4", holder(gs, "A1.8"))

# ---- I: not in melee at all: GE6 does not hold (GE3: 75 m from the general)
gs, tac, logs = run(10, moved(**{"E1.3": (58, 60, 200)}))
check("I1 no melee: GE3 rules (released 75 m from the general)",
      any("over (" in l and "m from the general" in l for l in logs) and not any(l.startswith("GE6:") for l in logs), logs)

# ---- J: churn: five ticks in a row, one owner, one GE6 line
logs = []
tac = tactician(logs)
names = []
for k in range(20, 25):
    gs, tac, logs = run(k, t=tac, logs=logs, mem=(k == 20))
    names.append(name(holder(gs, "A1.8")))
check("J1 five ticks: always the GE3 guard group", all(n.startswith("Guard general GE3") for n in names), names)
check("J2 one GE6 line only", sum(1 for l in logs if l.startswith("GE6:")) == 1, [l for l in logs if "GE6" in l])

# ---- K: DG1 never repeats a withdraw of a held guard
D2.DG1B_ON = False


def dunit(uid, x, z, men=100, kind="inf"):
    return {"id": uid, "side": uid[0], "type": "x", "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": True, "visible": True, "ammo": None, "general": False,
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True}


def dg_run(dtac):
    com = types.SimpleNamespace(ex=X.Executor(), tac=dtac, log=lambda s: None, _dis_t={}, _dis_n={}, _dis_prev={})
    out = []
    for k in range(10, 18):
        us = [dunit("A1.8", 58, -41 - (k - 10), 221 - 2 * (k - 10)), dunit("E1.3", 58, -27)]
        lines = []
        if k == 10:
            com.ex.last["A1.8"] = ("move", 40.0, -120.0, "run", 300.0, None)
            com.ex.sent["A1.8"] = k
            lines = [X.fmt("A1.8", com.ex.last["A1.8"])]
        out += [l for l in G2.Commander.disengage(com, {"tick": k, "units": us, "by_id": {u["id"]: u for u in us},
                                                        "buildings": {}}, lines) if l.startswith("o=A1.8,")]
    return out


ht = T.Tactician(DB, log=lambda s: None)
hold_on = dg_run(ht)
check("K0 control: without GE6 DG1 repeats the move out", len(hold_on) > 0, hold_on)
ht2 = T.Tactician(DB, log=lambda s: None)
orig_held = GH6.held
GH6.held = lambda tac, uid, now: tac is ht2 and uid == "A1.8"   # GE3/GE6 hold A1.8 at every tick
held_out = dg_run(ht2)
GH6.held = orig_held
check("K1 GE6 holds: DG1 sends no repeat", held_out == [], held_out)
ht2.__dict__["_ge6"] = {"held": {"A1.8": 15}, "said": {}}
check("K2 held() counts the step before, not older ones", GH6.held(ht2, "A1.8", 16) and not GH6.held(ht2, "A1.8", 25))

# ---- L: robustness
check("L1 hold never raises on a broken unit", GH6.hold(tac, {}, [None], {"x": 0, "z": 0}, {"id": "A1.8"}, {}, 5) is None)
check("L2 held never raises on a bare object", GH6.held(object(), "A1.8", 5) is False)

print("%d checks, %d failed" % (CHECKS[0], len(fails)))
print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
