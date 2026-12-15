"""test_twai_sp2_field_1412.py - SP2 fix 15.12. (CAV_LEADER_1412 step 1): twai_cavspear.spear_ok is the one spear gate for
riders in the field. Scenes from the session 20261214_224408 (positions in metres, types from twai_units.json).
Part 1 the gate itself (free spears, thrown out, rear, FL1b off, settlement, javelin cavalry, general).
Part 2 F3 (twai_gangup._target_ok) S1a, Part 3 SU1 (twai_support) S1b, Part 4 hammer (twai_pikefront) S1c,
Part 5 LR1 (twai_localreview._forecast) S1d, Part 6 the settlement scene of SP2 fix 09.12. is unchanged.
Every guard is run with SP2_FIELD_ON off first: the old behaviour (the bug) must show, then on.
Start: python twai_dev\\tests\\test_twai_sp2_field_1412.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_cavspear as CSP
import twai_flankrule as FL
import twai_forecast as FC
import twai_gangup as GU
import twai_localreview as LR
import twai_pikefront as PF
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
T.H1_ON = False
T.F3_ON = True
PF.PIKE1_ON = True
FL.FL1B_ON = True        # the gate follows R-FL1b; the pinned scenes of other tests switch it off themselves
__import__("twai_reply").REPLY1_ON = False
__import__("twai_strikelane").GS1_ON = False
SAM, ALA, HOP, LEV, LEG, GEN, JAV = ("MERC_Sam_Hired_Riders", "3c_Ala_Alani_Riders", "Gre_Hoplites", "Syr_Greek_Levies",
                                     "Rom_Legionaries", "Rom_General", "AOR_9_Campanian_Cav")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:500]))
    if not ok:
        fails.append(name)


def unit(uid, x, z, typ, men=100, bearing=0.0, **kw):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": float(bearing),
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": typ == GEN,
         "width": 30.0 if kind == "cav" else 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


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


def tactician(logs, roles, phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)       # army faces +z, right = +x
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = phase, 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def said(logs, *words):
    return [x for x in logs if all(w in x for w in words)]


# --- 1. the gate --------------------------------------------------------------------------------------------------------
logs = []
t = tactician(logs, {"A1.6": "hammer_right", "A1.7": "hammer_right"})
foot = unit("A1.3", 0, 0, LEG)
free_sp = unit("E1.24", 0, 300, HOP, bearing=180.0)        # faces -z (the own side), no own unit near
bnd_sp = unit("E1.28", 0, 80, HOP, bearing=180.0)          # 80 m ahead of A1.3 (see below: bound by A1.4 at 20 m)
a14 = unit("A1.4", 0, 100, LEG)
r6, r7 = unit("A1.6", 40, 20, SAM), unit("A1.7", 60, 20, SAM)
sw = unit("E1.9", 0, 90, LEG)
st = scene(100, [foot, a14, free_sp, bnd_sp, r6, r7, sw])
CSP.SP2_FIELD_ON = False
check("1a switch off: free spears ok", CSP.spear_ok(t, st, r6, free_sp)[0])
CSP.SP2_FIELD_ON = True
ok, why = CSP.spear_ok(t, st, r6, free_sp)
check("1b free spear unit E1.24 (no own unit within 35 m): no, why FL1, log SP2: A1.6 no charge on E1.24",
      not ok and "free spears" in why and said(logs, "SP2: A1.6 no charge on E1.24 (free spears (FL1))"), (ok, why, logs))
check("1c a bound spear unit E1.28 (A1.4 at 20 m) and a non-spear enemy (E1.9) are ok",
      CSP.spear_ok(t, st, r6, bnd_sp)[0] and CSP.spear_ok(t, st, r6, sw)[0])
FL.FL1B_ON = False
off_fl1 = CSP.spear_ok(t, st, r6, free_sp)[0]
FL.FL1B_ON = True
jv, gn = unit("A1.8", 40, 20, JAV), unit("A1.1", 40, 20, GEN)
check("1d FL1b off: no free rule; javelin cavalry (missile_cav) and the general are not gated",
      off_fl1 and CSP.spear_ok(t, st, jv, free_sp)[0] and CSP.spear_ok(t, st, gn, free_sp)[0])
# the mark: SP2 pulls A1.6 out of E1.28 after 5 s of contact (bound by A1.4, so no SR1 break-off)
CSP._mem(t).pop("thrown", None)
for k in range(100, 106):
    out = CSP.spear_out(t, scene(k, [foot, a14, bnd_sp, r6]), r6, [bnd_sp], k)
check("1e spear_out pulls the rider out after 5 s, writes thrown[E1.28] = (105, A1.6), no tac.block (rear stays open)",
      out and CSP._mem(t).get("thrown", {}).get("E1.28") == (105, "A1.6") and not getattr(t, "block", None), CSP._mem(t))
st2 = scene(120, [foot, a14, bnd_sp, r6, r7])
ok, why = CSP.spear_ok(t, st2, r7, bnd_sp)
check("1f 15 s later another rider (A1.7, front side) may not charge E1.28: threw out A1.6 15 s ago",
      not ok and "threw out A1.6 15 s ago" in why, (ok, why))
rr = unit("A1.9", 0, 160, SAM)                              # E1.28 at z 80 faces -z: z 160 is behind it
check("1g a rider in the rear cone of E1.28 may charge it", CSP.spear_ok(t, st2, rr, bnd_sp)[0])
check("1h at t+31 (SP2_SET_S 30 s) E1.28 is allowed again", CSP.spear_ok(t, scene(136, [foot, a14, bnd_sp, r6]), r7, bnd_sp)[0])
CSP.SP2_FIELD_ON = False
check("1i switch off: the rider is not stopped (old behaviour)", CSP.spear_ok(t, st2, r7, bnd_sp)[0])
CSP.SP2_FIELD_ON = True
t2 = tactician([], {})
t2.battle = {"kind": "siege"}
CSP._set_mark(t2, "A1.6", [bnd_sp], 100)
check("1j settlement battle: _set_mark keeps its own memory (set), no field memory (thrown), the gate is off",
      "A1.6" in CSP._mem(t2).get("set", {}) and not CSP._mem(t2).get("thrown") and CSP.spear_ok(t2, st2, r7, free_sp)[0])

# --- 2. S1a F3 away gang on free spears E1.10 ---------------------------------------------------------------------------
own_foot = [unit("A1.2", -100, 0, LEG), unit("A1.3", -60, 0, LEG)]
far = unit("E1.3", -300, 400, LEG)


def f3(us, tick=1):
    logs = []
    t = tactician(logs, {"A1.7": "hammer_right", "A1.34": "hammer_right", "A1.2": "line1", "A1.3": "line1"})
    st = scene(tick, us)
    t.tick, t.notes = tick, {}
    gs = [{"name": "Hammer %s" % x, "units": [x], "task": "attack", "target": "E1.3", "run": True,
           "on_target_lost": "nearest"} for x in ("A1.7", "A1.34")]
    GU.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}, logs, t


s1a = own_foot + [unit("A1.7", 150, 100, SAM), unit("A1.34", 180, 110, SAM), unit("E1.10", 200, 250, HOP, men=100), far]
CSP.SP2_FIELD_ON = False
g, lg, _ = f3(s1a)
check("2a S1a switch off (the bug): A1.7 and A1.34 gang up on the free spears E1.10",
      all(g[x]["name"].startswith("F3 gang") and g[x]["target"] == "E1.10" for x in g), (g, lg))
CSP.SP2_FIELD_ON = True
g, lg, _ = f3(s1a)
check("2b S1a switch on: no F3 group on E1.10, the log says why",
      not any(v["name"].startswith("F3 gang") for v in g.values()) and said(lg, "no charge on E1.10", "free spears"), (g, lg))
s1a2 = own_foot + [unit("A1.7", 150, 100, SAM), unit("A1.34", 180, 110, SAM),
                   unit("E1.10", 200, 250, LEG, men=140), far]
g, lg, _ = f3(s1a2)
check("2c the same gang on legionaries (no spear) still forms: nothing else changed",
      all(g[x]["name"].startswith("F3 gang") for x in g), (g, lg))

# --- 3. S1b SU1 relief on E1.9 --------------------------------------------------------------------------------------------
# scene of test_twai_su1 rule 1 (A1.3 is flanked), the flanker E1.9 is a spear unit, the rider A1.35 the only helper
SU_TYPES = {"A1.1": GEN, "A1.2": "Rom_Pedites_Extraordinarii_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
            "A1.35": SAM, "E1.1": "Gre_Royal_Cav", "E1.2": "Gre_Bronze_Shield_Pike", "E1.3": LEV, "E1.9": LEV}
SU_POS = {"A1.1": (66, -134, 75), "A1.2": (0, 0, 150), "A1.3": (30, 0, 143), "A1.35": (58, -78, 150),
          "E1.1": (-300, 300, 75), "E1.2": (15, 12, 192), "E1.3": (-200, 300, 214)}


def su_scene(k, ex=98.0, ez=5.0, men=60):
    us = [unit(uid, x, z, SU_TYPES[uid], men=m) for uid, (x, z, m) in SU_POS.items()]
    us.append(unit("E1.9", ex - 3.0 * k, ez, LEV, men=men))
    for u in us:
        if u["id"] == "A1.35":
            u["bearing"] = 0.0
    return scene(k, us)


def su_tac(logs):
    t = tactician(logs, {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.35": "hammer_left"})
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    return t


def su_run(t, ks):
    got, st = [], None
    for k in ks:
        st = su_scene(k)
        t.tick = k
        t.observe(st)
        got = SU.groups(t, st, t.foes(st), set())
    return got, st


CSP.SP2_FIELD_ON = False
logs = []
t = su_tac(logs)
got, st = su_run(t, range(0, 6))
check("3a S1b switch off (the bug): the rider A1.35 intercepts the free spear flanker E1.9",
      any(g["units"] == ["A1.35"] and g["target"] == "E1.9" for g in got), (got, logs))
CSP.SP2_FIELD_ON = True
job = dict(t.su1.jobs.get("A1.35") or {"spot": "A1.3", "foe": "E1.9", "kind": "flank", "t0": 0, "seen": 6})
why_on = t.su1._end_why(t, st, {"E1.9"}, set(), dict(job, seen=6), "A1.35", 6)
CSP.SP2_FIELD_ON = False
why_off = t.su1._end_why(t, st, {"E1.9"}, set(), dict(job, seen=6), "A1.35", 6)
CSP.SP2_FIELD_ON = True
check("3b S1b the running relief on the free spears E1.9 ends with the switch on, is kept with it off",
      why_on is not None and "spear gate" in why_on and why_off is None, (why_on, why_off))
logs = []
t = su_tac(logs)
got, st = su_run(t, range(0, 6))
check("3c S1b switch on: no rider relief is created on the free spears E1.9 (the general covers)",
      not any(g["units"] == ["A1.35"] for g in got) and said(logs, "no charge on E1.9"), (got, logs))
# E1.9 reaches A1.3 (bound by it, 15 m): the gate lets the job stand
st_b = scene(7, [dict(u, x=(u["x"] if u["id"] != "E1.9" else 44.0), z=(u["z"] if u["id"] != "E1.9" else 8.0))
                 for u in su_scene(7)["units"]])
why = t.su1._end_why(t, st_b, {"E1.9"}, set(), dict(job, seen=7), "A1.35", 7)
check("3d S1b E1.9 bound by A1.3 (within 35 m): the gate does not end the relief", why is None or "spear gate" not in why, why)
front = unit("A1.36", 44, 70, SAM)           # E1.9 at z 8 faces +z (bearing 0): z 70 is its front
check("3e a thrown-out mark also keeps a rider helper from the bound E1.9 (12 s after the throw-out)",
      (CSP._set_mark(t, "A1.7", [st_b["by_id"]["E1.9"]], 1) or True)
      and "threw out A1.7" in CSP.spear_ok(t, scene(13, st_b["units"] + [front]), front, st_b["by_id"]["E1.9"], (), "SU1")[1])

# --- 4. S1c hammer re-entry -----------------------------------------------------------------------------------------------
e24 = unit("E1.24", 0, 80, HOP, bearing=180.0)
e25 = unit("E1.25", 120, 90, LEG)
a_foot = unit("A1.4", 0, 100, LEG)       # binds E1.24 (20 m)
a6 = unit("A1.6", 40, 20, SAM)
logs = []
t = tactician(logs, {"A1.6": "hammer_right"})
for k in range(300, 306):
    CSP.spear_out(t, scene(k, [a_foot, e24, a6]), a6, [e24], k)
st = scene(321, [a_foot, e24, e25, a6])   # t = 305, the re-entry at t+16
pool = [e24, e25]
CSP.SP2_FIELD_ON = False
check("4a S1c switch off: the hammer pool still holds E1.24", [e["id"] for e in PF.hammer_pool(t, st, a6, pool)] == ["E1.24", "E1.25"])
check("4b S1c switch off: the kept target E1.24 is not dropped", not PF.drop_kept(t, st, a6, e24, [e24, e25]))
CSP.SP2_FIELD_ON = True
check("4c S1c switch on: the hammer pool leaves E1.24 out, E1.25 stays",
      [e["id"] for e in PF.hammer_pool(t, st, a6, pool)] == ["E1.25"])
check("4d S1c switch on: the kept target E1.24 is dropped (F5 re-entry rides another way)", PF.drop_kept(t, st, a6, e24, [e24, e25]))
a9 = unit("A1.9", 0, 160, SAM)
check("4e a rider in the rear cone of E1.24 may charge (stays in the pool); in contact the kept target is not dropped; "
      "the hammer keeps FL1's own handling of free targets (who HM has no free rule)",
      [e["id"] for e in PF.hammer_pool(t, st, a9, pool)] == ["E1.24", "E1.25"]
      and not PF.drop_kept(t, scene(321, [a_foot, e24, unit("A1.6", 0, 60, SAM)]), unit("A1.6", 0, 60, SAM), e24, [e24])
      and CSP.spear_ok(t, scene(400, [e24, a6]), a6, e24, (), "HM")[0])
st61 = scene(336, [a_foot, e24, e25, a6])
check("4f at t+31 E1.24 is allowed again", [e["id"] for e in PF.hammer_pool(t, st61, a6, pool)] == ["E1.24", "E1.25"]
      and not PF.drop_kept(t, st61, a6, e24, [e24, e25]))

# --- 5. S1d LR1 ---------------------------------------------------------------------------------------------------------------
class Cmdr:
    def __init__(self, logs):
        self.logs = logs

    def log(self, x):
        self.logs.append(x)


e28 = unit("E1.28", 0, 80, HOP, bearing=180.0, men=100)
a4 = unit("A1.4", 0, 100, LEG)
r35, r6b, r7b = unit("A1.35", 40, 40, SAM), unit("A1.6", 60, 40, SAM), unit("A1.7", 80, 40, SAM)
us5 = [a4, e28, r35, r6b, r7b]


def lr1(tick, dirs, mark=None, forecast=None):
    logs = []
    t = tactician(logs, {"A1.35": "hammer_left", "A1.6": "hammer_right", "A1.7": "hammer_right"})
    if mark:
        for tk, uid in mark:
            CSP._set_mark(t, uid, [e28], tk)
    st = scene(tick, copy.deepcopy(us5))
    t.tick = tick
    old = FC.decide
    if forecast is not None:
        FC.decide = lambda tac, st, u, x, foes, own, mates=(), urgent=False, who="GN1", span=None: forecast
    try:
        ans = LR._forecast(Cmdr(logs), t, st, {"directives": copy.deepcopy(dirs)})
    finally:
        FC.decide = old
    return [d["unit"] for d in ans["directives"]], logs


d35 = {"unit": "A1.35", "action": "attack", "target": "E1.28", "attack_from": "rear", "seconds": 40}
d6 = {"unit": "A1.6", "action": "attack", "target": "E1.28", "seconds": 40}
d7 = {"unit": "A1.7", "action": "attack", "target": "E1.28", "seconds": 40}
marks = [(320, "A1.7"), (338, "A1.35")]
CSP.SP2_FIELD_ON = False
kept, lg = lr1(352, [d35], marks, (True, 2.5))
check("5a S1d switch off: A1.35 alone on E1.28 14 s after the throw-out goes in (the bug)", kept == ["A1.35"], (kept, lg))
CSP.SP2_FIELD_ON = True
kept, lg = lr1(352, [d35], marks, (True, 2.5))
check("5b S1d switch on: LR1 A1.35 alone on E1.28 is dropped, log: threw out A1.35 14 s ago",
      kept == [] and said(lg, "A1.35", "spear gate") and any("threw out A1.35 14 s ago" in x for x in lg), (kept, lg))
CSP.SP2_FIELD_ON = False
kept, lg = lr1(407, [d6], marks, (False, 0.5))
check("5c S1d switch off: A1.6 alone on bound E1.28 with forecast 0.5 goes in (the bug)", kept == ["A1.6"], (kept, lg))
CSP.SP2_FIELD_ON = True
kept, lg = lr1(407, [d6], marks, (False, 0.5))
check("5d S1d switch on: A1.6 alone on bound E1.28 with forecast 0.5 is dropped (must not win), log: forecast no go",
      kept == [] and said(lg, "A1.6", "spear gate") and any("LR1 forecast no go" in x for x in lg), (kept, lg))
kept, lg = lr1(407, [d6, d7], marks, (True, 1.6))
check("5e two riders on bound E1.28 whose forecast says go are kept", sorted(kept) == ["A1.6", "A1.7"], (kept, lg))
kept, lg = lr1(407, [d6, d7], marks, (False, 0.9))
check("5f two riders with a no-go forecast are dropped too (no fixed rider count)", kept == [], (kept, lg))
kept, lg = lr1(407, [d6], marks)     # the real forecast: one rider against 100 hoplites bound by the foot
check("5g the real forecast (A1.4 binds E1.28, A1.35 and A1.7 join) says go: the rider is kept, the forecast ran as LR1",
      kept == ["A1.6"] and said(lg, "LR1: forecast A1.6 vs E1.28"), (kept, lg))
us5_free = [e28, r35, r6b, r7b]
logs = []
t = tactician(logs, {})
ans = LR._forecast(Cmdr(logs), t, scene(400, copy.deepcopy(us5_free)), {"directives": [dict(d6)]})
check("5h a rider on free spears (no own unit within 35 m) is dropped before the forecast",
      ans["directives"] == [] and any("free spears" in x for x in logs), (ans, logs))
e9 = unit("E1.9", 0, 120, LEG, men=100)
logs = []
t = tactician(logs, {})
ans = LR._forecast(Cmdr(logs), t, scene(400, [a4, e9, r35]), {"directives": [{"unit": "A1.35", "action": "attack", "target": "E1.9"}]})
check("5i LR1: a rider on a non-spear target passes this branch (the old forecast branch only sees riders)",
      [d["unit"] for d in ans["directives"]] == ["A1.35"], (ans, logs))

# --- 6. settlement unchanged ---------------------------------------------------------------------------------------------------
logs = []
t = tactician(logs, {"A1.6": "hammer_right"})
t.battle = {"kind": "siege"}
for k in range(300, 306):
    CSP.spear_out(t, scene(k, [a_foot, e24, a6]), a6, [e24], k)
check("6a settlement: the SP2 fix 09.12. memory (set) is written as before, thrown stays empty",
      "A1.6" in CSP._mem(t).get("set", {}) and not CSP._mem(t).get("thrown"), CSP._mem(t))
check("6b settlement: the hammer pool and drop_kept are not touched by the field gate",
      [e["id"] for e in PF.hammer_pool(t, scene(310, [a_foot, e24, e25, a6]), a6, pool)] == ["E1.24", "E1.25"]
      and not PF.drop_kept(t, scene(310, [a_foot, e24, e25, a6]), a6, e24, [e24, e25]))

print("\nRESULT sp2_field_1412: %s (%d checks, %d fails)" % ("OK" if not fails else "FAILED", N[0], len(fails)))
sys.exit(len(fails))
