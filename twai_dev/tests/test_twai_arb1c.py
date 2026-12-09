"""test_twai_arb1c.py - ARB1c: GE1 and GE2 write emergency claims (twai_arbclaim) for every unit their job gives a group
(the general, the foot unit he rides to, the helpers), released at "escape over" (twai_genescape.arb, switches
twai_genescape.GE1_ARB_ON and twai_genfight.GE2_ARB_ON). Game test 20261121_101943: A1.6 "3 owners in 10 s: Escort,
GE1, H2". Full Tactician.step where possible, synthetic scenes (positions in metres, types from twai_units.json), H1 is
a stub. Siege, switches off and ARB1 off: no claims. Start: python test_twai_arb1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_arbclaim as ARB
import twai_genescape as GE
import twai_genfight as GX
import twai_genplus as GNP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
# the regression may run this file with the switches off: the package checks pin them on, restored at the end
SAVE = (GE.GE1_ON, GX.GE2_ON, GE.GE1_ARB_ON, GX.GE2_ARB_ON, ARB.ARB1_ON, GNP.GN1_ON, T.GENERAL_BOX)
GE.GE1_ON = GX.GE2_ON = GE.GE1_ARB_ON = GX.GE2_ARB_ON = ARB.ARB1_ON = GNP.GN1_ON = True
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Gal_Axewarriors", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("Rom_Equites", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("Syr_Greek_Levies", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}
# GE1 scene (as test_twai_ge1): the general at (60, -120), the spears A1.3 130 m south, the pikes A1.2 232 m away
BASE = {"A1.1": (60, -120, 75), "A1.2": (-150, -20, 150), "A1.3": (60, -250, 150), "A1.5": (-100, -120, 75),
        "E1.1": (-300, 300, 75), "E1.2": (-150, 300, 192), "E1.3": (-220, 300, 214)}
RIDE = [{"E1.6": (60, -105, 120)}, {"A1.1": (60, -230, 75), "E1.6": (60, -200, 120)},
        {"A1.1": (60, -275, 75), "E1.6": (60, -228, 120)}]     # on him, near the spears, caught by the spears
# GE2 scene (as test_twai_ge2): E1.6 in melee with him, free cavalry A1.6 and spears A1.3 called as helpers
HELP = {"A1.1": (60, -120, 75), "A1.6": (-60, -120, 75), "A1.3": (60, -160, 150), "A1.4": (160, -140, 120),
        "E1.3": (175, -140, 214), "E1.6": (60, -105, 120)}


def unit(uid, x, z, men, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
         uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": uid in ("A1.1", "E1.1"), "width": None, "hidden": False, "under_fire": False, "range": None,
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
    """A worn general (level 4): GN1 starts no fight of his own, so GE1 and GE2 decide for him."""
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left",
               "A1.6": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1({"A1.1": 4} if levels is None else levels)
    return t


def step(t, st):
    t.step(st)
    return {g["name"]: list(g["units"]) for g in t.last_groups}


def claim(t, uid, now=None):
    return ARB.claim_of(t, uid, now) or {}


def srcs(t):
    return {u: c.get("src") for u, c in (t.__dict__.get("arb") or {}).items()}


def ride(logs=None, ticks=3, ge2=False):
    """GE1 ride through Tactician.step (GE2 off unless ge2): names and claims per tick."""
    GX.GE2_ON = ge2
    t = tactician(logs)
    out = []
    for k in range(ticks):
        out.append((step(t, scene(k, dict(BASE, **RIDE[k]))), {u: dict(c) for u, c in (t.__dict__.get("arb")
                                                                                         or {}).items()}))
    GX.GE2_ON = True
    return t, out


def fight(logs=None, ticks=3):
    """GE2 fight with helpers through Tactician.step (the old guard box off, so the helpers get GE2's groups)."""
    T.GENERAL_BOX = False
    t = tactician(logs)
    out = []
    for k in range(ticks):
        out.append((step(t, scene(k, HELP)), {u: dict(c) for u, c in (t.__dict__.get("arb") or {}).items()}))
    T.GENERAL_BOX = SAVE[6]
    return t, out


def esc(t, st):
    t.tick = st["tick"]
    t.observe(st)
    return t.general_escape(st, st["by_id"]["A1.1"], t.foes(st))


# ---- the class: GE1 and GE2 are emergency writers through twai_arbiter.OWNERS
check("cls_of: GE1 and GE2 map to emergency (prio 90, hold 10 s) through twai_arbiter.OWNERS, src kept",
      ARB.cls_of("GE1") == ("emergency", 90, 10) and ARB.cls_of("GE2") == ("emergency", 90, 10)
      and ARB.src_of("GE1") == "GE1" and ARB.src_of("GE2") == "GE2", (ARB.cls_of("GE1"), ARB.cls_of("GE2")))

# ---- GE1 ride (full step): the general and the foot unit he rides to
logs = []
t1, r1 = ride(logs)
(n0, c0), (n1, c1), (n2, c2) = r1
check("GE1 ride, tick 0: 'General escapes GE1' and the general's claim src GE1, emergency 90, until 10 s",
      n0.get("General escapes GE1") == ["A1.1"] and c0.get("A1.1", {}).get("src") == "GE1"
      and c0["A1.1"].get("cls") == "emergency" and c0["A1.1"].get("prio") == 90 and c0["A1.1"].get("until") == 10,
      (n0, c0))
check("GE1 ride, tick 0: the foot unit A1.3 he rides to has the GE1 emergency claim (before its help group)",
      c0.get("A1.3", {}).get("src") == "GE1" and c0["A1.3"].get("cls") == "emergency"
      and "Guard general GE1 A1.3" not in n0, c0)
check("GE1 ride, tick 1: help group 'Guard general GE1 A1.3', its claim rewritten (since 0, seen 1, until 11)",
      n1.get("Guard general GE1 A1.3") == ["A1.3"] and c1.get("A1.3", {}).get("since") == 0
      and c1["A1.3"].get("seen") == 1 and c1["A1.3"].get("until") == 11 and c1.get("A1.1", {}).get("until") == 11,
      (n1, c1))
logs2 = []
t1b, _ = ride(logs2, ticks=2)
mt = [ARB.may_take(t1b, "A1.3", "H2", 1, log=True), ARB.may_take(t1b, "A1.3", "PK1", 1),
      ARB.may_take(t1b, "A1.1", "H2b", 1), ARB.may_take(t1b, "A1.3", "GE3", 1)]
check("during the ride: may_take(A1.3, H2), (A1.3, PK1), (A1.1, H2b) False, logged; GE3 (emergency) True",
      mt == [False, False, False, True]
      and any(x.startswith("ARB1: A1.3 GE1 -> H2 refused (GE1 prio 90, 10 s left)") for x in logs2), (mt, logs2[-5:]))
check("tick 2: E1.6 caught by A1.3: 'escape over' logged, the GE1 claims of A1.1 and A1.3 released at once",
      any("GE1: general A1.1 escape from E1.6 over (E1.6 caught by A1.3)" in x for x in logs)
      and "A1.1" not in c2 and "A1.3" not in c2 and "GE1" not in srcs(t1), (c2, srcs(t1)))
check("after 'escape over': may_take(A1.3, H2) and (A1.1, H2b) True at once (not 10 s later)",
      ARB.may_take(t1, "A1.3", "H2", 2) and ARB.may_take(t1, "A1.1", "H2b", 2))
check("a job not rewritten (no 'over'): the claim still holds 9 s on, runs out by the 10 s hold (may_take True at 11)",
      claim(t1b, "A1.3", 10).get("src") == "GE1" and claim(t1b, "A1.3", 11) == {}
      and ARB.may_take(t1b, "A1.3", "H2", 11), (claim(t1b, "A1.3"),))

# ---- GE2 fight (full step): the general and the helpers
logs = []
t2, r2 = fight(logs, ticks=3)
(f0, d0), (f1, d1), _ = r2
check("GE2 fight, tick 0: 'General GE2 stays in melee', the general's claim src GE2 (emergency 90), helpers called",
      f0.get("General GE2 stays in melee") == ["A1.1"] and d0.get("A1.1", {}).get("src") == "GE2"
      and d0["A1.1"].get("prio") == 90 and GE.job(t2)["helpers"] == ["A1.6", "A1.3"], (f0, d0))
check("GE2 fight, tick 1: helpers 'Guard general GE2 A1.6' and 'A1.3' have GE2 emergency claims",
      f1.get("Guard general GE2 A1.6") == ["A1.6"] and f1.get("Guard general GE2 A1.3") == ["A1.3"]
      and d1.get("A1.6", {}).get("src") == "GE2" and d1.get("A1.3", {}).get("cls") == "emergency", (f1, d1))
mt2 = [ARB.may_take(t2, "A1.6", "H2", 2), ARB.may_take(t2, "A1.3", "PK1", 2)]
T.GENERAL_BOX = False
step(t2, scene(3, HELP, {"E1.6": {"routing": True}}))
T.GENERAL_BOX = SAVE[6]
check("GE2: may_take(A1.6, H2) and (A1.3, PK1) False during the fight; E1.6 routs: 'over', every GE2 claim released, "
      "may_take True", mt2 == [False, False] and any("escape from E1.6 over (E1.6 routs or is gone)" in x for x in logs)
      and "GE2" not in srcs(t2).values() and ARB.may_take(t2, "A1.6", "H2", 3), (mt2, srcs(t2)))

# ---- GE2 ride to the foot (3a): src GE2 for the general and the foot unit
t3 = tactician()
v = DB.get(TYPES["E1.6"][0]).get("speed_run")
for k in range(3):
    g3 = esc(t3, scene(k, {"A1.1": (60, -120, 75), "A1.3": (60, -360, 150), "E1.6": (60, -120 + 160 - v * k, 120)}))
check("GE2 3a ride to the spears A1.3: 'General escapes GE1' group, the general and A1.3 claimed with src GE2",
      (g3 or {}).get("name") == "General escapes GE1" and claim(t3, "A1.1").get("src") == "GE2"
      and claim(t3, "A1.3").get("src") == "GE2", (g3, srcs(t3)))

# ---- GE2 last resort: the general's claim, released when it ends
LR = {"A1.1": (60, -120, 75), "A1.3": (60, -200, 150), "E1.3": (85, -200, 214), "E1.1": (-300, 400, 75)}
logs = []
t4 = tactician(logs)
t4.verdict.level, t4.verdict.ind = "critical", {"balance": 45.0}
lr1 = step(t4, scene(0, LR))
c41 = claim(t4, "A1.1")
step(t4, scene(1, LR, {"E1.3": {"routing": True}}))
check("GE2 last resort: the general's claim src GE2 while he strikes; target routs: 'over', claim released",
      lr1.get("General GE2 last resort") == ["A1.1"] and c41.get("src") == "GE2" and "on E1.3" in c41.get("why", "")
      and any("GE1: last resort of A1.1 on E1.3 over" in x for x in logs) and claim(t4, "A1.1").get("src") != "GE2",
      (lr1, c41, claim(t4, "A1.1")))

# ---- a live exit claim stays; GE1 and GE2 never ask may_take
t5 = tactician()
ARB.write(t5, "A1.3", "WF1", "withdraw", 0)
GX.GE2_ON = False
step(t5, scene(0, dict(BASE, **RIDE[0])))
GX.GE2_ON = True
check("a live exit claim (WF1) on the foot unit is not overwritten by GE1 (Plan_ARB.md section 6); the general claimed",
      claim(t5, "A1.3").get("src") == "WF1" and claim(t5, "A1.1").get("src") == "GE1", srcs(t5))
callers = []
_mt = ARB.may_take


def spy(tac, uid, src, now, log=False):
    # GRP1 07.12.: the forecast helper genescape.joiner (via huntchain.held) is no GE1 decision: left out
    callers.extend(os.path.basename(f.filename) for f in inspect.stack()[1:4] if f.function != "joiner")
    return _mt(tac, uid, src, now, log)


ARB.may_take = spy
ride()
fight()
ARB.may_take = _mt
check("GE1 and GE2 never ask may_take (an emergency always takes)",
      not any(c in ("twai_genescape.py", "twai_genfight.py") for c in callers), sorted(set(callers)))

# ---- siege, switches off, ARB1 off: no claims, the same groups
t6 = tactician()
t6.siege_def = lambda: True
s6 = scene(0, dict(BASE, **RIDE[0]))
GX.GE2_ON = False
g6 = esc(t6, s6)
GE.help_groups(t6, s6, t6.foes(s6), set())
GX.GE2_ON = True
check("siege defence: no GE1 job, no claim written", not t6.__dict__.get("arb") and GE.job(t6) is None, (g6, srcs(t6)))
names_on = [n for n, _ in ride()[1]]
GE.GE1_ARB_ON = False
t7, r7 = ride()
GE.GE1_ARB_ON = True
check("GE1_ARB_ON off: the same groups every tick, no GE1 claim",
      [n for n, _ in r7] == names_on and not any(c.get("src") == "GE1" for _, cs in r7 for c in cs.values()),
      [cs for _, cs in r7])
fnames_on = [n for n, _ in fight()[1]]
GX.GE2_ARB_ON = False
t8, r8 = fight()
GX.GE2_ARB_ON = True
check("GE2_ARB_ON off: the same groups every tick, no GE2 claim",
      [n for n, _ in r8] == fnames_on and not any(c.get("src") == "GE2" for _, cs in r8 for c in cs.values()),
      [cs for _, cs in r8])
GE.GE1_ARB_ON = False
t9, r9 = fight(ticks=2)
GE.GE1_ARB_ON = True
check("the switches are independent: GE1_ARB_ON off, a GE2 job still writes its GE2 claims",
      r9[1][1].get("A1.6", {}).get("src") == "GE2" and r9[1][1].get("A1.1", {}).get("src") == "GE2", r9[1][1])
ARB.ARB1_ON = False
t10, r10 = ride()
t11, r11 = fight()
ARB.ARB1_ON = True
check("ARB1_ON off: no claim at all (GE1 ride and GE2 fight), the same groups",
      not any(cs for _, cs in r10 + r11) and [n for n, _ in r10] == names_on and [n for n, _ in r11] == fnames_on,
      [cs for _, cs in r10 + r11])

# ---- errors: never raise, the orders stay as before
logs = []
_w = ARB.write


def boom(*a, **k):
    raise RuntimeError("boom")


ARB.write = boom
try:
    t12, r12 = ride(logs)
    err = None
except Exception as ex:  # noqa
    err, r12 = ex, []
ARB.write = _w
check("twai_arbclaim.write raises: no raise, the same groups, 'GE1: claim error' logged once",
      err is None and [n for n, _ in r12] == names_on
      and sum(1 for x in logs if x.startswith("GE1: claim error (RuntimeError: boom)")) == 1, (err, logs[-4:]))
logs = []
_r = ARB.release
ARB.release = boom
try:
    t13, r13 = ride(logs)
    err = None
except Exception as ex:  # noqa
    err = ex
ARB.release = _r
bad = [GE.arb(None, None, ("A1.1",), "x", 0), GE.arb(tactician(), None, ("A1.1",), "x", 0)]
check("release raises at 'escape over', or arb() gets no job: no raise, 'over' still logged",
      err is None and bad == [None, None] and any("escape from E1.6 over" in x for x in logs), (err, logs[-4:]))

GE.GE1_ON, GX.GE2_ON, GE.GE1_ARB_ON, GX.GE2_ARB_ON, ARB.ARB1_ON, GNP.GN1_ON, T.GENERAL_BOX = SAVE
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
