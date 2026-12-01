"""test_twai_ge5.py - GE5 (owner 21.11., game test 20261121_142115 battle 2): a rescue (free spears first, else own
cavalry, GE3's pick) before GE2's lonely counter-charge; spears and hoplites as guards, pikes only within 15 m of the
general (twai_genrescue2.py, hooks in twai_genfight, twai_genguard, twai_genpos). Through Tactician.step where
possible. Synthetic scenes, types from twai_units.json, H1 is a stub. Start: python test_twai_ge5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_genescape as GE
import twai_genfight as GX
import twai_genguard as GG
import twai_genpos as GP
import twai_genrescue2 as R5
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = (R5.GE5_ON, GX.GE2_ON, GE.GE1_ON, GG.GE3_ON, GP.GE4_ON)   # the regression may run this file with switches off
R5.GE5_ON = GX.GE2_ON = GE.GE1_ON = GG.GE3_ON = GP.GE4_ON = True
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SPEAR, HOPLITE, PIKE = "Rom_Principes_Early_Allied", "Gre_Hoplites", "CiG_German_Veteran_Pike_Inf"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": (SPEAR, "inf"), "A1.4": (HOPLITE, "inf"), "A1.5": (PIKE, "inf"),
         "A1.6": ("Rom_Equites", "cav"), "A1.2": ("Gal_Axewarriors", "inf"),
         "E1.6": ("Gre_Light_Cav", "cav"), "E1.4": ("Syr_Greek_Levies", "inf")}   # E1.6 7.5 m/s, the general 6.5
GEN = (60, -120)          # the general; the chaser comes from the north (+z)


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, *v) for k, v in pos.items()]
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


def tactician(logs=None, roles=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = roles or {"A1.1": "general", "A1.3": "line2", "A1.4": "line2", "A1.5": "line2", "A1.6": "hammer_right",
                        "A1.2": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None)


def name(g):
    return (g or {}).get("name")


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


V = DB.get(TYPES["E1.6"][0]).get("speed_run")


def run(others, d0=150, ticks=4, logs=None, t=None, tick0=0, noreach=False):
    """Tactician.step with the chaser running straight at the general from d0 m north; (tactician, groups, scene).
    noreach: GE1's foot reach (3a) fails, as when its 5 s margin is missed (spears within 250 m would be a ride)."""
    t = t or tactician(logs)
    gs = st = None
    old = GX.reach
    if noreach:
        GX.reach = lambda *a, **k: (None, None, None, None)
    try:
        for k in range(ticks):
            st = scene(tick0 + k, dict(others, **{"A1.1": GEN, "E1.6": (GEN[0], GEN[1] + d0 - V * k)}))
            t.step(st)
            gs = copy.deepcopy(t.last_groups)
    finally:
        GX.reach = old
    return t, gs, st


FOOT_FAR = {"A1.3": (60, -420)}                  # spears 300 m south: beyond GENERAL_ALONE_M, no rescue
FOOT_NEAR = {"A1.3": (60, -320)}                 # spears 200 m south: within GENERAL_ALONE_M
CAV = {"A1.6": (140, -340)}                      # own cavalry 224 m off (no helper in 25 s), no spears
CAV_FAR = {"A1.6": (140, -420)}                  # 300 m off


def ge(lo):
    return [x for x in lo if "GE" in x]


# ---- 1 to 3: spears free: the lonely counter-charge becomes a spear rescue
lo = []
t, gs, st = run(FOOT_NEAR, logs=lo, noreach=True)
g = holder(gs, "A1.1")
check("1: no foot within 250 m (GE2 would counter-charge alone), free spears A1.3: 'General GE2 rescue to spears A1.3'"
      " moves at a run behind A1.3", name(g) == "General GE2 rescue to spears A1.3" and g["task"] == "move"
      and g["run"] and d(g["to"], GE._point(t, st["by_id"]["A1.3"], st["by_id"]["E1.6"], st["by_id"]["A1.1"])) < 1.0,
      (g, ge(lo)))
r5 = [x for x in lo if x.startswith("GE5: general A1.1 rescue instead of a counter-charge alone: to free spears A1.3")]
check("2: log 'GE5: general A1.1 rescue instead of a counter-charge alone: to free spears A1.3 ...' once",
      len(r5) == 1 and not any("counter-charges E1.6" in x for x in lo), ge(lo))
check("3: the note is the rescue's, not 'GE2: counter-charges'", "GE5: rides to free spears A1.3" in t.notes["A1.1"],
      t.notes["A1.1"])

# ---- 4 to 7: no spears free, own cavalry: a meeting
lo = []
t, gs, st = run(CAV, logs=lo)
g, h = holder(gs, "A1.1"), holder(gs, "A1.6")
check("4: no spears, free cavalry A1.6: 'General GE2 rescue meets A1.6', the general moves to the meeting point",
      name(g) == "General GE2 rescue meets A1.6" and g["task"] == "move", (g, ge(lo)))
check("5: A1.6 rides to the same point ('Guard general GE2 rescue A1.6', at a run)",
      name(h) == "Guard general GE2 rescue A1.6" and h["task"] == "move" and h["run"] and d(h["to"], g["to"]) < 1.0,
      (h, g))
check("6: log 'GE5: ... rescue instead of a counter-charge alone: meets A1.6 at (x, z) (...), both against E1.6'",
      any(x.startswith("GE5: general A1.1 rescue instead of a counter-charge alone: meets A1.6 at (")
          and x.endswith("both against E1.6") for x in lo), ge(lo))
st3 = scene(4, {"A1.1": GEN, "A1.6": (100, -140), "E1.6": (GEN[0], GEN[1] + 50)})
t.step(st3)
gs3 = copy.deepcopy(t.last_groups)
g3, h3 = holder(gs3, "A1.1"), holder(gs3, "A1.6")
check("7: the chaser 50 m off (within 60 m): the general and A1.6 both attack E1.6",
      g3 and h3 and g3["task"] == "attack" and g3["target"] == "E1.6" and h3["task"] == "attack"
      and h3["target"] == "E1.6" and any("GE5: rescue A1.6 attacks E1.6 with the general" in x for x in lo),
      (g3, h3, [x for x in lo if "GE5" in x]))

# ---- 8: neither: the old counter-charge
lo = []
t, gs, st = run({}, logs=lo)
g = holder(gs, "A1.1")
check("8: no spears and no cavalry: the old 'General GE2 counter-charge', an attack on E1.6, no GE5 log",
      name(g) == "General GE2 counter-charge" and g["task"] == "attack" and g["target"] == "E1.6"
      and not any(x.startswith("GE5") for x in lo) and any("counter-charges E1.6" in x for x in lo), (g, ge(lo)))

# ---- 9: spears before cavalry
t, gs, st = run(dict(FOOT_NEAR, **CAV), noreach=True)
check("9: spears and cavalry free: the spears first", name(holder(gs, "A1.1")) == "General GE2 rescue to spears A1.3",
      name(holder(gs, "A1.1")))

# ---- 10: the rescue unit helps: the spears attack once the chaser is near
t, gs, st = run(FOOT_NEAR, noreach=True)
st = scene(4, {"A1.1": (60, -200), "A1.3": (60, -420), "E1.6": (60, -380)})   # chaser 40 m from the spears
t.observe(st)
used = set()
hg = GE.help_groups(t, st, t.foes(st), used)
check("10: the chaser within 60 m of the spears: 'Guard general GE2 rescue A1.3' attacks it, A1.3 in used",
      [x["name"] for x in hg] == ["Guard general GE2 rescue A1.3"] and hg[0]["target"] == "E1.6" and "A1.3" in used, hg)


# ---- 10b: a rescue with a 1 s margin is refused (GE1_SAFE_S), the counter-charge stays
lo = []
t, gs, st = run({"A1.3": (60, -360)}, d0=105, logs=lo)     # the ge2 scene: he reaches A1.3's point 1 s before E1.6
tt = GG._times(t, st["by_id"]["A1.1"], st["by_id"]["E1.6"], GE._point(t, st["by_id"]["A1.3"], st["by_id"]["E1.6"],
                                                                     st["by_id"]["A1.1"]))
check("10b: spears reached only 1 s (or less than GE1_SAFE_S) before the chaser: no rescue, the old counter-charge",
      tt[1] - tt[0] < GX.GE1_SAFE_S and name(holder(gs, "A1.1")) == "General GE2 counter-charge"
      and not any(x.startswith("GE5") for x in lo), (tt, name(holder(gs, "A1.1")), ge(lo)))


# ---- 10c: spears or cavalry only at 300 m (beyond GENERAL_ALONE_M): no rescue, the old counter-charge
lo = []
t, gs, st = run(dict(FOOT_FAR, **CAV_FAR), logs=lo)
check("10c: free spears and cavalry 300 m off (beyond 250 m): no rescue, 'General GE2 counter-charge', no GE5 log",
      name(holder(gs, "A1.1")) == "General GE2 counter-charge" and not any(x.startswith("GE5") for x in lo),
      (name(holder(gs, "A1.1")), ge(lo)))


# ---- 11 to 14: spears before pikes, pikes within 15 m, pikes at 40 m, switch off
def pick(pos):
    s = scene(0, pos)
    tt = tactician()
    tt.observe(s)
    e = s["by_id"]["E1.6"]
    return GG._spear_pick(tt, s, [], tt.foes(s), s["by_id"]["A1.1"], e, [(e, None)])[0]


a = pick({"A1.1": GEN, "A1.3": (60, -420), "A1.5": (60, -135), "E1.6": (60, 30)})
check("11: a pike 15 m off is nearer than the spears A1.3 300 m off: the spears come first",
      a is not None and a["id"] == "A1.3", a and a["id"])
a = pick({"A1.1": GEN, "A1.5": (60, -130), "E1.6": (60, 30)})
check("12: only a pike 10 m from the general (within 15 m): it counts", a is not None and a["id"] == "A1.5",
      a and a["id"])
a = pick({"A1.1": GEN, "A1.5": (60, -160), "E1.6": (60, 30)})
check("13: only a pike 40 m from the general: it does not count", a is None, a and a["id"])
SP3_WAS, R5.SP3_ON = R5.SP3_ON, False   # old GE5 order, SP3 (owner 21.11.) replaces it (checks 14 to 19)
R5.GE5_ON = False
a = pick({"A1.1": GEN, "A1.5": (60, -160), "E1.6": (60, 30)})
R5.GE5_ON = True
check("14: the switch off: the old pick takes the pike at 40 m", a is not None and a["id"] == "A1.5", a and a["id"])

# ---- 15 to 19: GE4 escort
ESC_BASE = {"A1.1": (0, -170), "A1.2": (-30, -100), "A1.5": (150, -200), "A1.4": (90, -200), "E1.4": (0, 300)}
BEHIND = {"E1.6": (200, -260)}                # behind the line, 219 m from the general


def run4(pos, roles, ge5=True, logs=None):
    R5.GE5_ON = ge5
    t = tactician(logs, roles)
    SP.state(t)["escort"] = "A1.5"            # Claude's escort: pikes
    try:
        for k in range(3):
            t.step(scene(k, pos))
        return t, copy.deepcopy(t.last_groups)
    finally:
        R5.GE5_ON = True


R4 = {"A1.1": "general", "A1.2": "line1", "A1.5": "line2", "A1.4": "line2"}
lo = []
import twai_pikewall as PKW  # noqa: E402
PHX1_WAS, PKW.PHX1_ON = PKW.PHX1_ON, False   # 15 to 17: the old hoplite escort; PHX1 (owner rule 1, 21.11.: hoplites
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, logs=lo)   # join the phalanx block) now puts the hoplites A1.4 into the block
PKW.PHX1_ON = PHX1_WAS
check("15: the escort A1.5 is pikes: hoplites A1.4 are the 'Guard general GE4 escort A1.4'",
      name(holder(gs, "A1.4")) == "Guard general GE4 escort A1.4" and name(holder(gs, "A1.5")) !=
      "Guard general GE4 escort A1.5", (holder(gs, "A1.4"), holder(gs, "A1.5"), ge(lo)))
check("16: log 'GE5: escort A1.5 is pikes: A1.4 (hoplites) guards the general instead' once",
      lo.count("GE5: escort A1.5 is pikes: A1.4 (hoplites) guards the general instead") == 1, ge(lo))
check("17: GE4 binds the hoplites (escort_bound A1.4, not A1.5)", GP.escort_bound(t, "A1.4")
      and not GP.escort_bound(t, "A1.5"))
lo = []
TYPES["A1.4"] = ("Gal_Axewarriors", "inf")   # no spear unit left
import twai_pikewall as PKW  # noqa: E402
PKW1_WAS, PKW.PKW1_ON = PKW.PKW1_ON, False   # 18, 19: the old pike escort; PKW1 (owner 21.11.: all pikes in the
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, logs=lo)   # pike wall) now puts the pikes A1.5 into the wall instead
check("18: no spear or hoplite unit: the old escort A1.5 guards him, no GE5 log",
      name(holder(gs, "A1.5")) == "Guard general GE4 escort A1.5" and not any(x.startswith("GE5") for x in lo),
      (holder(gs, "A1.5"), ge(lo)))
TYPES["A1.4"] = (HOPLITE, "inf")
lo = []
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, ge5=False, logs=lo)
check("19: the switch off: the pike escort A1.5 as before", name(holder(gs, "A1.5")) == "Guard general GE4 escort A1.5"
      and not any(x.startswith("GE5") for x in lo), ge(lo))
PKW.PKW1_ON = PKW1_WAS
R5.SP3_ON = SP3_WAS

# ---- 20 to 23: the switch off, siege, no raise
lo = []
R5.GE5_ON = False
t, gs, st = run(FOOT_NEAR, logs=lo, noreach=True)
R5.GE5_ON = True
check("20: switch off: the old 'General GE2 counter-charge', no GE5 log",
      name(holder(gs, "A1.1")) == "General GE2 counter-charge" and not any(x.startswith("GE5") for x in lo),
      (name(holder(gs, "A1.1")), ge(lo)))
lo = []
t = tactician(lo, R4)
SP.state(t)["escort"] = "A1.5"
t.siege_def = lambda: True
st = scene(0, dict(ESC_BASE, **BEHIND))
t.observe(st)
g = st["by_id"]["A1.1"]
check("21: siege: GE2, GE3 and GE4 are off (no job, no escort group), so GE5 never runs",
      not GX.on(t, g) and not GG.on(t) and not GP.owns_escort(t, st) and not GP.escort_bound(t, "A1.4"))
check("22: no GE1, GE3, GE4 or GE5 error in any scene", not any("error" in x for x in lo), [x for x in lo if "error" in x])
check("23: R5.group, helpers and escort never raise on junk", R5.group(t, None, None, None, None, {}, 0) is None
      and R5.helpers(t, None, None, set(), {"ge5": {}}, None) == [] and R5.escort(t, {}, "A1.5") == "A1.5")

R5.GE5_ON, GX.GE2_ON, GE.GE1_ON, GG.GE3_ON, GP.GE4_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
