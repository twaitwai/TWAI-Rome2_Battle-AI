"""test_twai_ge3b.py - GE3 Part B follow-up (owner 21.11.): the general's time loss (turn and start) in the danger and
"caught on the way" tests, and the rescue instead of the halt: to free spears, else meet own cavalry and fight the
chaser together (twai_genguard.py, switch GE3_RESCUE_ON). Synthetic scenes on built slot groups (GG.apply), types
from twai_units.json, H1 is a stub. Start: python test_twai_ge3b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as ACL
import twai_genescape as GE
import twai_genfight as GX
import twai_genguard as GG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = (GG.GE3_ON, GG.GE3_RESCUE_ON, GE.GE1_ON, GX.GE2_ON, ACL.ARB1_ON)   # the regression may run it with them off
GG.GE3_ON = GG.GE3_RESCUE_ON = GE.GE1_ON = GX.GE2_ON = ACL.ARB1_ON = True
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),   # A1.3 spears (json)
         "A1.4": ("Gal_Axewarriors", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "E1.4": ("Syr_Greek_Levies", "inf"), "E1.5": ("Gre_Light_Cav", "cav"),   # E1.5 7.5 m/s, the general 6.5
         "E1.8": ("Rom_General", "cav")}                                          # E1.8 6.5 m/s: as fast as he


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
    t.anchor, t.face = (0.0, -150.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.3": "line2", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None)


def name(g):
    return (g or {}).get("name")


SLOT = {"name": "General", "units": ["A1.1"], "task": "move", "to": [0.0, -230.0], "shape": "free",
        "positions": [{"unit": "A1.1", "x": 0.0, "z": -230.0}], "run": False}
CAVG = {"name": "Hammer left", "units": ["A1.5"], "task": "move", "to": [-100.0, -200.0], "shape": "free"}


def ap(t, k, pos, kw=None, groups=None):
    """GG.apply on a copy of groups (the slot and A1.5's group); returns (groups, used, scene)."""
    st = scene(k, pos, kw)
    t.tick = k
    t.observe(st)
    gs = copy.deepcopy(groups if groups is not None else [SLOT, CAVG])
    used = {u for g in gs for u in g.get("units") or []} - {"A1.5"}
    GG.apply(t, st, gs, t.foes(st), used)
    return gs, used, st


# E1.5 (faster) 150 m north of him; the slot (0, -230) is nearer to E1.5 than to the only foot A1.3 (400 m south,
# beyond GENERAL_ALONE_M: no GE1 point); A1.5 own cavalry 100 m west.
BASE = {"A1.1": (0, -200, 75), "A1.3": (0, -600), "A1.5": (-100, -200), "E1.5": (0, -50, 80)}
MELEE = dict(BASE, **{"E1.4": (0, -615)})         # A1.3 in melee with E1.4

# ---- 1. time loss in the danger test: an equally fast rider (E1.8) 100 m north
t = tactician()
g0, e8 = unit("A1.1", 0, -200), unit("E1.8", 0, -100)
g1 = unit("A1.1", 0, -200, bearing=180.0, moving=True)
check("1: an equally fast rider: a danger when he stands facing it (180 deg turn and start), not when he rides away",
      GE.catches(t, g0, e8) and GG._danger(t, g0, e8) and not GG._danger(t, g1, e8),
      (GG._loss(g0, GG._away(g0, e8)), GG._loss(g1, GG._away(g1, e8))))
p = (0.0, -300.0)
e5 = unit("E1.5", 0, -50)
a, b = GG._times(t, g0, e5, p), GX.times(t, g0, e5, p)
g90 = unit("A1.1", 0, -200, bearing=90.0, moving=True)
check("2: caught test with the loss: 180 deg from standing adds 1.5 + 1.0 s to GE2's time; 90 deg riding: turn 0.75 s",
      abs(a[0] - b[0] - 2.5) < 1e-6 and abs(a[3] - 1.5) < 1e-6 and GG._loss(g90, p) == (0.75, 0.0), (a, b))

# ---- 3. free spears before cavalry
logs = []
t = tactician(logs)
gs, used, _ = ap(t, 0, BASE)
g = holder(gs, "A1.1")
check("3: no safe GE1 point: to the free spears A1.3 (before the cavalry A1.5), point behind it, logged with the times",
      name(g) == "General GE3 to spears A1.3" and g["task"] == "move" and g["run"] and abs(g["to"][1] + 625) < 1
      and name(holder(gs, "A1.5")) == "Hammer left"
      and "GE3: general A1.1 rescue: to free spears A1.3 (0, -625), E1.5 needs 73 s, he 68 s with turn 1.5 s" in logs,
      (g, logs))

# ---- 4. spears in melee skipped: the cavalry meets him in the middle
logs = []
t = tactician(logs)
gs, used, _ = ap(t, 0, MELEE)
g, cg = holder(gs, "A1.1"), holder(gs, "A1.5")
check("4: A1.3 in melee is skipped: he and A1.5 ride to the middle (-50, -200); A1.5 taken (one group, in used), logged",
      name(g) == "General GE3 meets A1.5" and g["to"] == [-50.0, -200.0] and g["run"]
      and name(cg) == "Guard general GE3 rescue A1.5" and cg["task"] == "move" and cg["to"] == [-50.0, -200.0]
      and cg["run"] and sum(1 for x in gs if "A1.5" in x["units"]) == 1 and "A1.5" in used
      and "GE3: general A1.1 rescue: meets A1.5 at (-50, -200) (no fight within 80 m), both against E1.5" in logs,
      (gs, logs))
c = ACL.claim_of(t, "A1.5", 0)
check("5: the claim of the rescue rider: src GE3, class emergency, priority 90",
      c is not None and c["src"] == "GE3" and c["cls"] == "emergency" and c["prio"] == 90, c)

# ---- 6. the meeting point moves off a melee on the line between them
t = tactician()
st = scene(0, {"A1.1": (0, -200, 75), "A1.5": (-160, -200), "A1.4": (-80, -260), "E1.4": (-80, -275),
               "E1.5": (0, -50, 80)})
t.observe(st)
p1, how1 = GG._meet(t, st, t.foes(st), st["by_id"]["A1.1"], st["by_id"]["A1.5"])
st2 = scene(0, {"A1.1": (0, -200, 75), "A1.5": (-100, -200), "A1.4": (-50, -260), "E1.4": (-50, -275),
                "E1.5": (0, -50, 80)})
t.observe(st2)
p2, how2 = GG._meet(t, st2, t.foes(st2), st2["by_id"]["A1.1"], st2["by_id"]["A1.5"])
check("6: melee 60 m from the middle: the nearest calm point on their line (-25, -200); no calm point: the rider's spot",
      abs(p1[0] + 25) < 1e-6 and p1[1] == -200 and how1.startswith("shifted")
      and p2 == (-100.0, -200.0) and how2 == "at A1.5, fights all along the way", (p1, how1, p2, how2))

# ---- 7. within 60 m both attack the chaser; 8. the end on rout
logs = []
t = tactician(logs)
ap(t, 0, MELEE)
gs, _, _ = ap(t, 1, dict(MELEE, **{"E1.5": (0, -150, 80)}))      # 50 m from him
g, cg = holder(gs, "A1.1"), holder(gs, "A1.5")
check("7: E1.5 50 m from him: the general and A1.5 attack E1.5, logged once",
      name(g) == "General GE3 meets A1.5" and g["task"] == "attack" and g["target"] == "E1.5"
      and name(cg) == "Guard general GE3 rescue A1.5" and cg["task"] == "attack" and cg["target"] == "E1.5"
      and logs.count("GE3: rescue A1.5 attacks E1.5 with the general") == 1, (gs, logs))
gs, _, _ = ap(t, 2, dict(MELEE, **{"E1.5": (0, -150, 80)}), {"E1.5": {"routing": True}})
check("8: E1.5 routs: rescue over, the general back to his slot, A1.5 back in its group, its GE3 claim released",
      "GE3: rescue over (E1.5 routs)" in logs and holder(gs, "A1.1") == SLOT and name(holder(gs, "A1.5")) == "Hammer left"
      and ACL.claim_of(t, "A1.5") is None, (gs, logs))

# ---- 9. the end after 60 s
logs = []
t = tactician(logs)
ap(t, 0, MELEE)
k60 = name(holder(ap(t, 60, MELEE)[0], "A1.5"))
ap(t, 61, MELEE)
check("9: a cavalry rescue without contact: kept at 60 s, over at 61 s",
      k60 == "Guard general GE3 rescue A1.5" and "GE3: rescue over (60 s)" in logs, (k60, logs))

# ---- 10. switch off: the old halt
logs = []
GG.GE3_RESCUE_ON = False
t = tactician(logs)
gs, _, _ = ap(t, 0, MELEE)
GG.GE3_RESCUE_ON = True
check("10: GE3_RESCUE_ON False: the old halt, A1.5 untouched, no rescue log",
      holder(gs, "A1.1") == {"name": "General GE3 holds", "units": ["A1.1"], "task": "halt"}
      and name(holder(gs, "A1.5")) == "Hammer left" and not any("rescue" in x for x in logs)
      and "GE3: general A1.1 holds: every way passes E1.5" in logs, (gs, logs))

GG.GE3_ON, GG.GE3_RESCUE_ON, GE.GE1_ON, GX.GE2_ON, ACL.ARB1_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
