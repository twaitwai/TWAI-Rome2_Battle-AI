"""test_twai_sp3.py - SP3 (owner 21.11. night, game test 20261121_202222: Claude said "the spears A1.6 shield my general",
but A1.6 was hoplites): plain spears (not hoplites, not pikes) guard the general and the wing against cavalry
(twai_genrescue2.py, hooks in twai_genpos and twai_genguard). Through Tactician.step where possible. Synthetic scenes,
types from twai_units.json, H1 is a stub. Start: python test_twai_sp3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_arbclaim as ACL
import twai_genescape as GE
import twai_genguard as GG
import twai_genpos as GP
import twai_genrescue2 as R5
import twai_pikewall as PKW
import twai_startplan as SP
import twai_tactics as T
import twai_wingguard as WG

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = (R5.GE5_ON, R5.SP3_ON, R5.SP3_WING_ON, GE.GE1_ON, GG.GE3_ON, GP.GE4_ON, PKW.PKW1_ON)   # the regression may run with switches off
WING_DEFAULT = R5.SP3_WING_ON
R5.GE5_ON = R5.SP3_ON = GE.GE1_ON = GG.GE3_ON = GP.GE4_ON = True
PKW.PKW1_ON = False       # the pike wall would take the pikes: not under test here
SP3B = WG.SP3B_ON
WG.SP3B_ON = False        # SP3b (twai_wingguard) replaces the wing guard body: this file tests the old SP3 body
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SPEAR, HOPLITE, PIKE, AXE = "Rom_Principes_Early_Allied", "Gre_Hoplites", "CiG_German_Veteran_Pike_Inf", "Gal_Axewarriors"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (AXE, "inf"), "A1.3": (SPEAR, "inf"), "A1.4": (HOPLITE, "inf"),
         "A1.5": (PIKE, "inf"), "A1.7": (AXE, "inf"), "A1.8": (SPEAR, "inf"),
         "E1.6": ("Gre_Light_Cav", "cav"), "E1.7": ("Gre_Light_Cav", "cav"), "E1.4": ("Syr_Greek_Levies", "inf")}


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
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)       # fwd (0, 1), lat (1, 0): right is +x
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = roles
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


def sp3(lo):
    return [x for x in lo if x.startswith("SP3")]


# ---------------------------------------------------------------- 1 to 5: the escort (GE4)
ESC_BASE = {"A1.1": (0, -170), "A1.2": (-30, -100), "A1.5": (150, -200), "A1.4": (90, -200), "A1.3": (60, -190),
            "E1.4": (0, 300)}
BEHIND = {"E1.6": (200, -260)}                 # behind the line: a threat, the escort is needed
R4 = {"A1.1": "general", "A1.2": "line1", "A1.5": "line2", "A1.4": "line2", "A1.3": "line2"}


def run4(pos, roles, esc, logs=None, on=True):
    R5.SP3_ON = on
    t = tactician(logs, roles)
    SP.state(t)["escort"] = esc
    try:
        for k in range(3):
            t.step(scene(k, pos))
        return t, copy.deepcopy(t.last_groups)
    finally:
        R5.SP3_ON = True


lo = []
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, "A1.4", lo)
check("1: the hoplite escort A1.4 is replaced by the plain spears A1.3 ('Guard general GE4 escort A1.3')",
      name(holder(gs, "A1.3")) == "Guard general GE4 escort A1.3" and name(holder(gs, "A1.4")) !=
      "Guard general GE4 escort A1.4", (holder(gs, "A1.3"), holder(gs, "A1.4"), sp3(lo)))
check("2: log 'SP3: escort A1.4 is hoplites: A1.3 (spears) guards the general instead' once",
      lo.count("SP3: escort A1.4 is hoplites: A1.3 (spears) guards the general instead") == 1, sp3(lo))
lo = []
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, "A1.5", lo)
check("3: the pike escort A1.5 is replaced by the plain spears A1.3, not by the hoplites A1.4",
      name(holder(gs, "A1.3")) == "Guard general GE4 escort A1.3" and name(holder(gs, "A1.4")) !=
      "Guard general GE4 escort A1.4"
      and "SP3: escort A1.5 is pikes: A1.3 (spears) guards the general instead" in lo, (holder(gs, "A1.3"), sp3(lo)))
check("4: GE4 binds the spears (escort_bound A1.3, not A1.4 or A1.5)", GP.escort_bound(t, "A1.3")
      and not GP.escort_bound(t, "A1.4") and not GP.escort_bound(t, "A1.5"))
lo = []
TYPES["A1.3"] = (AXE, "inf")                    # no plain spears: other foot (A1.2 axes, A1.3 axes)
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, "A1.4", lo)
nm = [x for x in lo if x.startswith("SP3: escort A1.4 is hoplites")]
check("5: no plain spears: other foot guards (not the hoplites, not pikes), log says (foot)",
      len(nm) == 1 and nm[0].endswith("(foot) guards the general instead") and any(
          (name(holder(gs, u)) or "").startswith("Guard general GE4 escort") for u in ("A1.2", "A1.3")), (nm, sp3(lo)))
TYPES["A1.3"] = (SPEAR, "inf")
lo = []
ONLY = {"A1.1": (0, -170), "A1.4": (90, -200), "E1.4": (0, 300)}
t = tactician(lo, {"A1.1": "general", "A1.4": "line2"})
st = scene(0, ONLY)
t.observe(st)
check("6: no other foot at all: the old hoplite escort A1.4 stays, no SP3 log",
      R5.escort(t, st, "A1.4") == "A1.4" and not sp3(lo), sp3(lo))
lo = []
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, "A1.3", lo)
check("7: a plain spear escort A1.3 is kept as it is, no SP3 log",
      name(holder(gs, "A1.3")) == "Guard general GE4 escort A1.3" and not sp3(lo), (holder(gs, "A1.3"), sp3(lo)))
lo = []
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, "A1.4", lo, on=False)
check("8: switch off: the hoplite escort A1.4 as before (GE5 only changes pikes), no SP3 log",
      name(holder(gs, "A1.4")) == "Guard general GE4 escort A1.4" and not sp3(lo), (holder(gs, "A1.4"), sp3(lo)))
lo = []
t, gs = run4(dict(ESC_BASE, **BEHIND), R4, "A1.5", lo, on=False)
check("9: switch off: the pike escort A1.5 is replaced as GE5 did (spears or hoplites, 'GE5: escort' log)",
      any(x.startswith("GE5: escort A1.5 is pikes") for x in lo) and not sp3(lo), lo)

# ---------------------------------------------------------------- 10 to 14: the guard order (GE3 _spear_pick)
GEN = (60, -120)


def pick(pos, on=True):
    R5.SP3_ON = on
    try:
        t = tactician(None, {u: "line2" for u in pos})
        s = scene(0, pos)
        t.observe(s)
        e = s["by_id"]["E1.6"]
        return GG._spear_pick(t, s, [], t.foes(s), s["by_id"]["A1.1"], e, [(e, None)])[0]
    finally:
        R5.SP3_ON = True


a = pick({"A1.1": GEN, "A1.4": (60, -135), "A1.3": (60, -260), "E1.6": (60, 30)})
check("10: hoplites A1.4 15 m off, plain spears A1.3 140 m off: the spears come first",
      a is not None and a["id"] == "A1.3", a and a["id"])
a = pick({"A1.1": GEN, "A1.4": (60, -135), "E1.6": (60, 30)})
check("11: no plain spear unit free: the hoplites A1.4 count", a is not None and a["id"] == "A1.4", a and a["id"])
a = pick({"A1.1": GEN, "A1.4": (60, -170), "A1.5": (60, -130), "E1.6": (60, 30)})
check("12: hoplites and a pike within 15 m, no plain spears: hoplites first, then the pike (hoplites are taken)",
      a is not None and a["id"] == "A1.4", a and a["id"])
a = pick({"A1.1": GEN, "A1.5": (60, -130), "E1.6": (60, 30)})
check("13: only a pike 10 m off counts; a pike 40 m off does not",
      a is not None and a["id"] == "A1.5" and pick({"A1.1": GEN, "A1.5": (60, -160), "E1.6": (60, 30)}) is None,
      a and a["id"])
a = pick({"A1.1": GEN, "A1.4": (60, -135), "A1.3": (60, -260), "E1.6": (60, 30)}, on=False)
check("14: switch off: the nearest spear or hoplite unit (hoplites A1.4) as GE5 had it",
      a is not None and a["id"] == "A1.4", a and a["id"])

# ---------------------------------------------------------------- 15 to 24: the wing guard
WING_CHK = [None]
RW = {"A1.2": "line1", "A1.7": "line1", "A1.3": "line2", "A1.8": "line2", "A1.4": "line2", "A1.1": "general"}
LINE = {"A1.1": (20, -250), "A1.2": (-60, -40), "A1.7": (60, -40), "A1.3": (0, -120), "A1.8": (90, -120),
        "A1.4": (120, -100), "E1.4": (20, 300)}


def runw(extra, ticks=3, on=True, logs=None, roles=None, t=None, tick0=0):
    R5.SP3_ON = on
    t = t or tactician(logs, roles or RW)
    try:
        for k in range(ticks):
            t.step(scene(tick0 + k, dict(LINE, **extra)))
        return t, copy.deepcopy(t.last_groups)
    finally:
        R5.SP3_ON = True


lo = []
R5.SP3_WING_ON = False                        # SP3b 22.11.: the default is on now (twai_wingguard)
t, gs = runw({"E1.6": (200, 0)}, logs=lo)
check("14a: SP3_WING_ON off: no wing guard group appears (cavalry 144 m off)",
      not any(str(name(x)).startswith("Spear guard SP3") for x in gs) and not sp3(lo), sp3(lo))
R5.SP3_WING_ON = True                         # the wing guard checks 15 to 25 run with the sub-switch on
lo = []
t, gs = runw({"E1.6": (200, 0)}, logs=lo)
g = holder(gs, "A1.8")
check("15: enemy cavalry on the right: the plain spears nearest to it (A1.8, not the hoplites A1.4) are 'Spear guard SP3 A1.8'",
      name(g) == "Spear guard SP3 A1.8" and name(holder(gs, "A1.4")) != "Spear guard SP3 A1.4", (g, sp3(lo)))
check("16: it stands 20 m behind the right end of line 1 (60, -60) and faces the cavalry",
      g is not None and d(g["to"], (60, -60)) < 1.0 and d(g["face"], (200, 0)) < 40.0, g)
check("17: log 'SP3: A1.8 guards the right end of the line against cavalry E1.6 (...)' once",
      len([x for x in lo if x.startswith("SP3: A1.8 guards the right end of the line against cavalry E1.6")]) == 1,
      sp3(lo))
c = ACL.claim_of(t, "A1.8")
check("18: the claim is src SP3, class safety, priority 60", c is not None and c["src"] == "SP3" and c["cls"] == "safety"
      and c["prio"] == 60, c)
check("19: the left side stays empty (no cavalry there): no guard for A1.3",
      name(holder(gs, "A1.3")) != "Spear guard SP3 A1.3", name(holder(gs, "A1.3")))
lo = []
t, gs = runw({"E1.6": (200, 0), "E1.7": (-200, 0)}, logs=lo)
check("20: cavalry on both sides: one guard per side (A1.3 left, A1.8 right)",
      name(holder(gs, "A1.8")) == "Spear guard SP3 A1.8" and name(holder(gs, "A1.3")) == "Spear guard SP3 A1.3"
      and holder(gs, "A1.3")["to"][0] < 0 < holder(gs, "A1.8")["to"][0], (holder(gs, "A1.3"), holder(gs, "A1.8")))
lo = []
t, gs = runw({"E1.6": (200, 0), "E1.7": (260, 0)}, logs=lo)
check("21: two enemy riders on the right: still one unit (at most one per side)",
      len([x for x in gs if str(name(x)).startswith("Spear guard SP3")]) == 1,
      [name(x) for x in gs if str(name(x)).startswith("Spear guard SP3")])
lo = []
t, gs = runw({"E1.6": (500, 0)}, logs=lo)
check("22: the cavalry is 441 m from the line end (beyond 300 m): no guard",
      not any(str(name(x)).startswith("Spear guard SP3") for x in gs) and not sp3(lo), sp3(lo))
t, gs = runw({"E1.6": (200, 0)}, ticks=2, logs=lo)
t, gs = runw({"E1.6": (500, 0)}, ticks=2, t=t, tick0=2, logs=lo)
check("23: the guard ends when the cavalry goes beyond 300 m, log 'released'",
      not any(str(name(x)).startswith("Spear guard SP3") for x in gs)
      and any(x.startswith("SP3: A1.8 released from the right end") for x in lo), sp3(lo))
lo = []
t, gs = runw({"E1.6": (200, 0), "E1.4": (90, -105)}, logs=lo)
check("24: the nearest spears A1.8 is in melee with E1.4: not free, the guard is A1.3",
      name(holder(gs, "A1.3")) == "Spear guard SP3 A1.3" and name(holder(gs, "A1.8")) != "Spear guard SP3 A1.8",
      (name(holder(gs, "A1.3")), name(holder(gs, "A1.8")), sp3(lo)))
# line 1 stays in the line (owner 21.11.): line 2 or the reserve guards; else the line end guards in place; else nobody
T2 = dict(TYPES)
TYPES["A1.3"] = (AXE, "inf")
TYPES["A1.4"] = (AXE, "inf")
lo = []
RW1 = dict(RW, **{"A1.8": "line1", "A1.3": "line2", "A1.4": "line2"})
LINE1 = dict(LINE, **{"A1.8": (60, -40), "A1.7": (0, -40)})          # A1.8 is the outermost line 1 unit on the right
LINE_WAS, LINE = LINE, LINE1
t, gs = runw({"E1.6": (200, 0)}, logs=lo, roles=RW1)
LINE = LINE_WAS
check("24a: the only plain spears A1.8 are the outermost line 1 unit on the cavalry's side: guard in place, no new "
      "group, log 'SP3: A1.8 guards the right end in the line against E1.6' once",
      not any(str(name(x)).startswith("Spear guard SP3") for x in gs)
      and lo.count("SP3: A1.8 guards the right end in the line against E1.6") == 1, sp3(lo))
lo = []
LINE = dict(LINE, **{"A1.8": (0, -40), "A1.7": (60, -40)})           # A1.8 in line 1 but not at the end
t, gs = runw({"E1.6": (200, 0)}, logs=lo, roles=RW1)
check("24b: the only plain spears stand in line 1 inside the line: no wing guard, no group",
      not any(str(name(x)).startswith("Spear guard SP3") for x in gs) and not sp3(lo), sp3(lo))
lo = []
LINE = dict(LINE, **{"A1.8": (90, -120)})
t, gs = runw({"E1.6": (200, 0)}, logs=lo, roles=dict(RW1, **{"A1.8": "reserve"}))
check("24c: a plain spear unit of the reserve guards the end ('Spear guard SP3 A1.8')",
      name(holder(gs, "A1.8")) == "Spear guard SP3 A1.8", (holder(gs, "A1.8"), sp3(lo)))
TYPES.update(T2)
LINE = dict(LINE, **{"A1.7": (60, -40), "A1.8": (90, -120)})

lo = []
t, gs = runw({"E1.6": (200, 0)}, on=False, logs=lo)
check("25: switch off: no wing guard, no SP3 log", not any(str(name(x)).startswith("Spear guard SP3") for x in gs)
      and not sp3(lo), sp3(lo))
lo = []
R5.SP3_WING_ON = True
t = tactician(lo, RW)
t.siege_def = lambda: True
st = scene(0, dict(LINE, **{"E1.6": (200, 0)}))
t.observe(st)
gl = []
R5.wing_guards(t, st, gl, t.foes(st), set())
check("26: siege: the wing guard does nothing (no group, no log)", not GE.field(t) and gl == [] and not sp3(lo), sp3(lo))
check("27: no error in any scene and wing_guards, escort never raise on junk",
      not any("error" in x for x in lo) and R5.wing_guards(t, None, None, None, None) is None
      and R5.escort(t, {}, "A1.4") == "A1.4" and R5.order(t, {"x": 0, "z": 0}, []) == [])

R5.GE5_ON, R5.SP3_ON, R5.SP3_WING_ON, GE.GE1_ON, GG.GE3_ON, GP.GE4_ON, PKW.PKW1_ON = SWITCH
WG.SP3B_ON = SP3B
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
