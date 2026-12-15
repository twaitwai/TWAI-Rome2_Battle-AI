"""test_twai_gn2.py - GN2 (owner 21.11., game test 20261121_202222): the general's GN1 and SU1 jobs only about 100 m
from his place behind the centre of line 1 and only while no faster rider cuts off his way back (twai_genradius.py,
hooks in twai_genplus._start and _keep, twai_support.general, wrapper twai_genguard.cuts_off). Through
Tactician.general_groups and step where possible, the SU1 cases with a patched pick. Synthetic scenes, types from
twai_units.json, H1 is a stub. Start: python test_twai_gn2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import math
import os

import twai_genescape as GE
import twai_genguard as GG
import twai_genplus as GNP
import twai_genpos as GP
import twai_genradius as GR
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = (GR.GN2_ON, GP.GE4_ON, GNP.GN1_ON, GE.GE1_ON)   # the regression may run this file with switches off
GR.GN2_ON = GP.GE4_ON = GNP.GN1_ON = GE.GE1_ON = True
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged"),
         "E1.6": ("Gre_Light_Cav", "cav"), "E1.7": ("Gre_Light_Cav", "cav"), "E1.8": ("Syr_Greek_Levies", "inf")}
# line 1 A1.2 / A1.3 at z = -20 around x = 60: his home is (60, -90) (GENERAL_BACK 70 behind the centre)
BASE = {"A1.1": (60, -90, 75), "A1.2": (30, -20, 150), "A1.3": (90, -20, 150), "A1.5": (60, -40, 75),
        "E1.6": (60, -25, 75), "E1.8": (-400, 300, 214)}
FAR = {"A1.5": (60, 50, 75), "E1.6": (60, 65, 75)}            # 155 m from his home (in the general's reach)
NEAR = {"A1.5": (60, -40, 75), "E1.6": (60, -25, 75)}         # about 60 m from his home
HOME = (60.0, -90.0)


def unit(uid, x, z, men, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": None, "hidden": False, "under_fire": False,
         "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items() if k not in drop]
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


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def gen(t, st):
    t.tick = st["tick"]
    t.observe(st)
    return GNP.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))


def name(g):
    return (g or {}).get("name")


def n(logs, text):
    return sum(text in x for x in logs)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---- home
t = tactician()
st = scene(0, NEAR)
t.observe(st)
h = GR.home(t, st)
check("home with GE4: centre of line 1 minus GENERAL_BACK along the axis (60, -90)", d(h, HOME) < 1.0, h)
GP.GE4_ON = False
h_old = GR.home(t, st)
t.front_ref = (60.0, -20.0)
h_ff = GR.home(t, st)
GP.GE4_ON = True
check("home without GE4: the old slot (centre minus GENERAL_BACK, with FRONT_FOLLOW the front reference minus "
      "GENERAL_ENGAGE_BACK)", d(h_old, HOME) < 1.0 and (d(h_ff, (60.0, -20.0 - T.GENERAL_ENGAGE_BACK)) < 1.0
                                                       or not T.FRONT_FOLLOW), (h_old, h_ff))
st0 = scene(0, NEAR, drop=("A1.2", "A1.3"))
t = tactician()
t.observe(st0)
check("home without line 1: the anchor based old slot, no raise", GR.home(t, st0) is not None, GR.home(t, st0))

# ---- GN1 start: 190 m refused, 60 m allowed
logs = []
t = tactician(logs)
near = gen(t, scene(0, NEAR))
check("GN1 2 against 1 about 60 m from his place: allowed", name(near) == "General GN1 2 against 1"
      and near["target"] == "E1.6" and n(logs, "GN2:") == 0, (near, logs))
logs = []
t = tactician(logs)
far = [gen(t, scene(k, FAR)) for k in range(3)]
check("GN1 2 against 1 about 155 m from his place: refused, no group", all(g is None for g in far), far)
check("the refusal is logged once per change with the distance and the limit",
      n(logs, "GN2: GN1 2 against 1 on E1.6 refused: 155 m from his place behind the centre (limit 100 m)") == 1, logs)
t = tactician()
gg_far = None
t.tick = 0
st = scene(0, FAR)
t.observe(st)
gg_far = next((x for x in t.general_groups(st, t.foes(st), t.with_role(st, "line1"), t.anchor, *t.axes(), set())
               if "A1.1" in x["units"]), None)
check("whole general_groups: no GN1 group on the far fight (the old slot group instead)",
      gg_far is not None and "GN1" not in gg_far["name"], gg_far)

logs = []
duel_far = gen(tactician(logs), scene(0, {"E1.1": (60, 60, 30)}, drop=("A1.5", "E1.6")))
duel_near = gen(tactician(), scene(0, {"E1.1": (60, -40, 30)}, drop=("A1.5", "E1.6")))
check("GN1 duel on the enemy general: refused at 150 m, allowed at 50 m", duel_far is None
      and name(duel_near) == "General GN1 enemy general" and n(logs, "GN1 duel on E1.1 refused") == 1,
      (duel_far, duel_near, logs))
logs = []
H = {"E1.4": (60, 120, 60)}
hunt_far = gen(tactician(logs), scene(0, H, {"E1.4": {"routing": True}}, drop=("A1.5", "E1.6")))
hunt_near = gen(tactician(), scene(0, {"E1.4": (60, 0, 60)}, {"E1.4": {"routing": True}}, drop=("A1.5", "E1.6")))
check("GN1 hunt of a router: refused 210 m from his place, allowed 90 m", hunt_far is None
      and name(hunt_near) == "General GN1 hunt" and n(logs, "GN1 hunt on E1.4 refused") == 1, (hunt_far, hunt_near, logs))

# ---- the rider on the way back
logs = []
t = tactician(logs)
st = scene(0, dict(NEAR, **{"E1.7": (140, -70, 75)}))
t.observe(st)
g = st["by_id"]["A1.1"]
cut = GR.start_ok(t, st, g, (60.0, -40.0), t.foes(st), "GN1 2 against 1 on E1.6", "E1.6")
check("a free faster rider (E1.7) beside the way back refuses the start, logged", cut is False
      and n(logs, "GN2: GN1 2 against 1 on E1.6 refused: E1.7 cuts off the way back") == 1, (cut, logs))
st2 = scene(0, dict(NEAR, **{"E1.7": (900, 900, 75)}))
t.observe(st2)
check("a rider far away cuts off nothing: allowed", GR.start_ok(t, st2, st2["by_id"]["A1.1"], (60.0, -40.0),
                                                                t.foes(st2), "GN1 2 against 1 on E1.6", "E1.6"))
st3 = scene(0, dict(NEAR, **{"E1.8": (140, -70, 214)}))
t.observe(st3)
check("a slower foot unit beside the way is no cutter: allowed", GR.start_ok(
    t, st3, st3["by_id"]["A1.1"], (60.0, -40.0), t.foes(st3), "GN1 2 against 1 on E1.6", "E1.6"))
gu, fastr, slowr = st["by_id"]["A1.1"], st["by_id"]["E1.7"], st["by_id"]["E1.8"]
check("genguard.cuts_off: faster rider yes, foot no, far rider no",
      GG.cuts_off(t, gu, fastr, (60.0, -40.0), HOME) and not GG.cuts_off(t, gu, slowr, (60.0, -40.0), HOME)
      and not GG.cuts_off(t, gu, st2["by_id"]["E1.7"], (60.0, -40.0), HOME))

# ---- SU1 cover
logs = []
t = tactician(logs)
st = scene(0, FAR)
t.observe(st)
t.tick = 0
s = t.su1 = SU.Support()
s._gen_pick = lambda *a: (st["by_id"]["E1.6"], st["by_id"]["A1.5"], "covers A1.5, no helper in time")
far_su = SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
check("SU1 cover beyond 100 m: refused, logged", far_su is None and s.gen is None
      and n(logs, "GN2: SU1 cover for A1.5 refused: 155 m from his place behind the centre (limit 100 m)") == 1,
      (far_su, logs))
logs = []
t = tactician(logs)
st = scene(0, NEAR)
t.observe(st)
t.tick = 0
s = t.su1 = SU.Support()
s._gen_pick = lambda *a: (st["by_id"]["E1.6"], st["by_id"]["A1.5"], "covers A1.5, no helper in time")
near_su = SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
check("SU1 cover within 100 m: the old rear strike", name(near_su) == "General SU1 rear strike" and not n(logs, "GN2:"),
      (near_su, logs))
logs = []
t = tactician(logs)
st = scene(0, dict(NEAR, **{"E1.7": (140, -70, 75)}))
t.observe(st)
got = (st["by_id"]["E1.6"], st["by_id"]["A1.5"], "covers A1.5, no helper in time")
cut_su = SU._gn2_ok(t, st, st["by_id"]["A1.1"], got, t.foes(st))
check("SU1 cover with E1.7 on the way back: refused, logged (hook called directly, the forecast says no earlier)",
      cut_su is False and n(logs, "GN2: SU1 cover for A1.5 refused: E1.7 cuts off the way back") == 1, (cut_su, logs))

# ---- running jobs
logs = []
t = tactician(logs)
r0 = gen(t, scene(0, NEAR))
mid = gen(t, scene(1, dict(NEAR, **{"A1.1": (60, 30, 75)})))      # 120 m from home: inside radius + slack
out = gen(t, scene(2, dict(NEAR, **{"A1.1": (60, 50, 75)})))      # 140 m from home
check("a running GN1 job: kept at 120 m, ended beyond 130 m with the GN2 line", name(r0) and name(mid)
      and out is None and n(logs, "GN2: GN1 job ends: 140 m from his place") == 1, (r0, mid, out, logs))
logs = []
t = tactician(logs)
gen(t, scene(0, NEAR))
in_melee = gen(t, scene(1, dict(NEAR, **{"A1.1": (60, 55, 75), "E1.6": (60, 62, 75)})))
check("the general in melee with the job's target 145 m out: the job stays (never shows the back)",
      name(in_melee) is not None and n(logs, "GN2: GN1 job ends") == 0, (in_melee, logs))
logs = []
t = tactician(logs)
gen(t, scene(0, NEAR))
cut_run = gen(t, scene(1, dict(NEAR, **{"A1.1": (60, -55, 75), "E1.7": (95, -75, 75)})))
check("a running GN1 job ends when a faster rider cuts off the way back", cut_run is None
      and n(logs, "GN2: GN1 job ends: E1.7 cuts off the way back") == 1, (cut_run, logs))
logs = []
t = tactician(logs)
st = scene(0, NEAR)
t.observe(st)
t.tick = 0
s = t.su1 = SU.Support()
s._gen_pick = lambda *a: (st["by_id"]["E1.6"], st["by_id"]["A1.5"], "covers A1.5, no helper in time")
a = SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
st = scene(3, dict(NEAR, **{"A1.1": (60, 50, 75)}))
t.tick = 3
t.observe(st)
b = SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
check("a running SU1 strike ends beyond 130 m from his place", name(a) and b is None
      and n(logs, "GN2: SU1 job ends: 140 m from his place") == 1, (a, b, logs))

# ---- without GE4, the switch off, the siege
GP.GE4_ON = False
logs = []
t = tactician(logs)
old = [gen(t, scene(0, NEAR)), gen(tactician(logs), scene(0, FAR))]
GP.GE4_ON = True
check("without GE4 the old slot is the home: near allowed, far refused", name(old[0]) and old[1] is None
      and n(logs, "GN2: GN1 2 against 1 on E1.6 refused") == 1, (old, logs))
GR.GN2_ON = False
logs = []
t = tactician(logs)
stf = scene(1, dict(FAR, **{"A1.1": (60, 400, 75)}))
off = [gen(t, scene(0, FAR)), GR.end_why(t, stf, stf["by_id"]["A1.1"], [], "GN1"), GR.start_ok(t, stf, stf["by_id"]["A1.1"], (60.0, 65.0), [], "x")]
GR.GN2_ON = True
check("switch off: GN1 starts at 155 m, nothing ends a job at 490 m, the gate lets all through, no GN2 line, no tac.gn2",
      name(off[0]) and off[1] is None and off[2] is True and not n(logs, "GN2:") and "gn2" not in t.__dict__, (off, logs))
keep_field, GE.field = GE.field, (lambda tac: False)
logs = []
t = tactician(logs)
siege = [gen(t, scene(0, FAR)), GR.end_why(t, stf, stf["by_id"]["A1.1"], [], "GN1")]
GE.field = keep_field
check("siege (not a field battle): unchanged, the job starts far out and nothing ends it", name(siege[0])
      and siege[1] is None and not n(logs, "GN2:"), (siege, logs))

# ---- no raise
logs = []
t = tactician(logs)
bad = [GR.start_ok(t, scene(0, NEAR), None, None, [], "x"), GR.end_why(t, None, None, None, "x")]
logs = []
t2 = tactician(logs)
t2.h1 = None
for k in range(0, 4):
    t2.step(scene(k, FAR, {"A1.1": {"bearing": None}}))
check("garbage in: start_ok allows, end_why none, full step without tac.h1: no error line", bad == [True, None]
      and not n(logs, "GN2: error") and not n(logs, "GN1: error"), (bad, [x for x in logs if "error" in x]))

GR.GN2_ON, GP.GE4_ON, GNP.GN1_ON, GE.GE1_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
