"""test_twai_ch1b.py - CH1b (frame of test_twai_ch1.py). CH1: cavalry stays with the army while outnumbered (twai_cavhold.py, hook in Tactician.step
after SW1, twai_plancheck.refuse / failed / brief_lines, twai_mcavcover._order). Game test 20261122_133832 scenes
(battle 1 MC1 cover, battle 2 hammer chaser), synthetic states: line at z 0, fwd +z, the general's place (0, -70).
Equites against Equites is an even fight (gang ratio 1.0 per unit, the men ratio at equal quality).
Start: python twai_dev/tests/test_twai_ch1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_wingpic").REPLY1_PIC_ON = False
# REPLY1 fix 15.12.: pinned off: this file compares CH1's army ratio and the briefing number, the wing picture has its own ratio (test_twai_wingpic_1412.py)
import copy
import os
import types

import twai_arbiter as ARB
import twai_cavhold as CH
import twai_disengage as DG
import twai_exec as X
import twai_front2 as F2
import twai_general2 as G2
import twai_gangpower as GPM
import twai_pikes as PK
import twai_plancheck as PTC
import twai_plantask as PT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.2 principes (spear_inf), A1.3 hoplites (spear type), A1.8 axes (no spear); A1.4, A1.6 Equites (shock_cav);
# A1.5 Campanian riders (missile_cav); A1.7 elephants; E1.5, E1.6 Equites, E1.1 the enemy general; E1.7 axes;
# E1.9 peltasts (javelin foot).
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Rom_Equites", "cav"), "A1.7": ("3c_Sas_Indian_War_Elephants", "other"),
         "A1.8": ("Gal_Axewarriors", "inf"),
         "E1.1": ("Rom_General", "cav"), "E1.5": ("Rom_Equites", "cav"), "E1.6": ("Rom_Equites", "cav"),
         "E1.7": ("Gal_Axewarriors", "inf"), "E1.9": ("Gre_Peltasts", "inf")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150, "A1.8": 150, "E1.7": 150, "E1.9": 150, "A1.7": 24}


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES.get(uid, ("no_such_unit", "cav"))
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or MEN.get(uid, 100), "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, phase="battle", **kw):
    us = []
    for k, v in pos.items():
        us.append(unit(k, v[0], v[1], **dict(kw.get(k, {}))))
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, kind="field"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.8": "line1", "A1.4": "hammer_left",
               "A1.5": "hammer_right", "A1.6": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": kind, "ai": "attacker"}
    return t


def run(t, st, groups):
    gs = copy.deepcopy(groups)
    CH.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def att(uid, tgt, nm, **kw):
    g = {"name": nm % uid if "%s" in nm else nm, "units": [uid], "task": "attack", "target": tgt, "run": True}
    g.update(kw)
    return g


def ch(logs):
    return [x for x in logs if x.startswith("CH1")]


LINE = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
OLD_ON = CH.CH1_ON
CH.CH1B_ON = False   # CH1b: the army ratio ignores the clash point now; CH1 scenes pin the old numbers
CH.CH1_ON = True   # pinned on for the checks (the switch off check pins False), restored at the end


CH.CH1_ON = True
CH.CH1B_ON = True
B1 = dict(LINE, **{"A1.5": (60, 185), "A1.4": (40, 150), "E1.5": (80, 240), "E1.6": (120, 260), "E1.1": (100, 300)})
AM = {"A1.5": {"ammo": 200.0}}

print("--- 1. one army ratio per tick")
logs = []
t = tactician(logs)
st = scene(100, B1, **AM)
c = CH.Ctx(t, st)
r1, r2, r3 = c.army((0.0, 20.0)), c.army((0.0, 250.0)), c.army((900.0, 900.0))
check("army ratio the same for three clash points", r1 == r2 == r3, (r1, r2, r3))
g0 = att("A1.4", "E1.5", "Cover MC1 A1.4")
j1 = CH.judge(c, st["by_id"]["A1.4"], g0, (80.0, 240.0), st["by_id"]["E1.5"], ("t", "E1.5"))
j2 = CH.judge(c, st["by_id"]["A1.5"], g0, (300.0, 20.0), st["by_id"]["E1.6"], ("t", "E1.6"))
check("two riders at two clash points get the same army ratio", j1[2] == j2[2] == r1, (j1, j2))
check("army_ratio public equals the Ctx value", abs(CH.army_ratio(t, st) - r1) < 1e-9, CH.army_ratio(t, st))
bl = CH.brief_lines(t, st)
check("briefing number equals the hold text number",
      bool(bl) and ("own riders %s of his" % CH._r(j1[2])) in bl[0], (bl, j1[2]))
check("same tick caches: repeated calls give one value and one state log",
      CH.army_ratio(t, st) == r1 and len([x for x in logs if x.startswith("CH1b: army")]) == 1, logs)

print("--- 2. javelin cap only with ammunition")


def jav(ammo):
    s = scene(340, {"A1.5": (0, 0), "E1.5": (0, 400)}, **{"A1.5": {"ammo": ammo}})
    return CH.Ctx(t, s).value([s["by_id"]["A1.5"]], [s["by_id"]["E1.5"]])


check("with ammunition the cap 0.25 holds", jav(50.0) <= 0.25 + 1e-9, jav(50.0))
check("spent ammunition counts fully", jav(0.0) > 0.5, jav(0.0))
check("unknown ammunition keeps the cap", jav(None) <= 0.25 + 1e-9, jav(None))
CH.CH1B_ON = False
check("switch off: unknown ammunition capped as before", jav(None) <= 0.25 + 1e-9, jav(0.0))
CH.CH1B_ON = True

print("--- 3. hysteresis")


def state(t, tick, pos, **kw):
    return CH.Ctx(t, scene(tick, pos, **kw)).army_tick()


FREE = dict(LINE, **{"A1.4": (40, 0), "A1.6": (60, 0), "E1.5": (80, 240)})   # 2 riders (+ general) against 1
EVEN = dict(LINE, **{"A1.4": (40, 0), "E1.5": (80, 240), "E1.6": (90, 250), "E1.1": (100, 300)})  # fewer riders than foes
logs = []
t = tactician(logs)
s0 = state(t, 100, FREE)
check("start free, logged once", s0[1] is True and sum(x.startswith("CH1b: army cavalry state free") for x in logs) == 1,
      (s0, logs))
s1 = state(t, 103, EVEN)
check("low ratio after 3 s: state stays free (minimum 20 s)", s1[1] is True and s1[0] < 1.1, s1)
s2 = state(t, 125, EVEN)
check("low ratio after 25 s: goes to hold, logged",
      s2[1] is False and any(x.startswith("CH1b: army cavalry state hold (ratio ") for x in logs), (s2, logs))
logs = []
t = tactician(logs)
state(t, 100, FREE)
fl, prev = [], True
for k in range(0, 90, 3):
    s = state(t, 101 + k, FREE if (k // 3) % 2 == 0 else EVEN)
    if s[1] != prev:
        fl.append(101 + k)
        prev = s[1]
check("oscillation every 3 s: flips at least 20 s apart", all(b - a >= 20 for a, b in zip(fl, fl[1:])), fl)
check("oscillation: at most 5 flips in 90 s (not 30)", len(fl) <= 5, fl)
# a ratio between 1.1 and 1.3 neither enters nor leaves
MIDP = dict(LINE, **{"A1.4": (40, 0), "A1.6": (60, 0), "A1.5": (50, 0), "E1.5": (80, 240), "E1.6": (90, 250),
                     "E1.1": (100, 300)})
tm = tactician([])
rm = state(tm, 500, MIDP, **AM)
CH.CH1_ARMY_R, CH.CH1_ARMY_OFF_R, keep = rm[0] + 0.1, rm[0] - 0.1, (CH.CH1_ARMY_R, CH.CH1_ARMY_OFF_R)
ta = tactician([])
ta.__dict__["_ch1b"] = {"key": None, "free": True, "t0": 0, "raw": 1.0}
check("free state stays free between off and enter limit", state(ta, 600, MIDP, **AM)[1] is True)
tb = tactician([])
tb.__dict__["_ch1b"] = {"key": None, "free": False, "t0": 0, "raw": 1.0}
check("hold state stays hold between off and enter limit", state(tb, 600, MIDP, **AM)[1] is False)
CH.CH1_ARMY_R, CH.CH1_ARMY_OFF_R = keep

print("--- 4. local 1.5 still allows go, outnumbered holds")
t = tactician([])
st = scene(200, B1, **AM)
ctx = CH.Ctx(t, st)
go, why, a, l_ = CH.judge(ctx, st["by_id"]["A1.4"], att("A1.4", "E1.5", "x"), (80.0, 240.0), st["by_id"]["E1.5"],
                          ("t", "E1.5"))
check("outnumbered army, no local help: hold", go is False and a < 1.3 and l_ < 1.5, (go, why, a, l_))
st = scene(300, dict(LINE, **{"A1.4": (40, 150), "A1.6": (60, 150), "A1.5": (50, 150), "E1.5": (80, 240),
                              "E1.6": (500, 500), "E1.1": (-500, 500)}), **AM)
t = tactician([])
go, why, a, l_ = CH.judge(CH.Ctx(t, st), st["by_id"]["A1.4"], att("A1.4", "E1.5", "x"), (80.0, 240.0),
                          st["by_id"]["E1.5"], ("t", "E1.5"))
check("local superiority at the clash allows go", go is True, (go, why, a, l_))

print("--- 5. army ratio without the general")
st = scene(100, B1, **AM)
t = tactician([])
w, wo = CH.army_ratio(t, st), CH.army_ratio_without_general(t, st)
cx = CH.Ctx(t, st)
check("without the general lower than with him", wo < w, (w, wo))
_fl, GPM.flank = GPM.flank, lambda n, m: 1.0   # GP2: the sum is additive only without the flank factor
t1 = tactician([])   # fresh: army_ratio is cached per tick
w1, wo1, d1 = CH.army_ratio(t1, st), CH.army_ratio_without_general(t1, st), cx.value([st["by_id"]["A1.1"]], cx.free)
GPM.flank = _fl
check("difference = the general's value against the free riders (flank factor 1.0)",
      abs((w1 - wo1) - d1) < 1e-6, (w1, wo1, d1))
st5 = scene(100, {"A1.2": (0, 0), "E1.7": (0, 300)})
check("no free enemy riders: inf", CH.army_ratio(tactician([]), st5) == float("inf"))
check("never raises on garbage", CH.army_ratio(None, None) == 1.0 and CH.army_ratio_without_general(None, {}) == 1.0)

print("--- 6. switch off gives the old numbers")
CH.CH1B_ON = False
t = tactician([])
st = scene(100, B1, **AM)
c = CH.Ctx(t, st)
n, f = c.army((0.0, 20.0)), c.army((0.0, 900.0))
check("off: army depends on the clash point again (general dropped far away)", n > f, (n, f))
CH.CH1B_ON = True
lg = []
tt = tactician(lg)
for k in (700, 701, 702):
    tt.step(scene(k, B1, **AM))
check("full Tactician.step with CH1b on: no CH1 error", not any("CH1 error" in x or "CH1b error" in x for x in lg),
      [x for x in lg if "CH1" in x][-3:])

CH.CH1_ON = OLD_ON
print("CH1b: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
