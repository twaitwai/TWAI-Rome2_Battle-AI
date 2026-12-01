"""test_twai_sp3b.py - SP3b (owner 22.11.): the wing guard stands back to back with the end of line 1, faces the
flanking riders and strikes only a rider that attacks it, is bound in melee near the post or is within 20 m
(twai_wingguard.py, hook in twai_genrescue2.wing_guards). Synthetic scenes, types from twai_units.json, H1 is a stub.
Start: python test_twai_sp3b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_arbclaim as ACL
import twai_arbiter as ARB
import twai_genrescue2 as R5
import twai_pikewall as PKW
import twai_tactics as T
import twai_wingguard as WG
import twai_linefront as LF1M; LF1M.LF1_ON = False   # LF1 pinned off (owner 23.11. rule changes the checked line and post)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = (R5.SP3_ON, R5.SP3_WING_ON, WG.SP3B_ON, PKW.PKW1_ON)   # the regression may run with switches off
SP3B_DEFAULT = WG.SP3B_ON
R5.SP3_ON = R5.SP3_WING_ON = WG.SP3B_ON = True
PKW.PKW1_ON = False       # the pike wall would take the hoplites: not under test here
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SPEAR, HOPLITE, AXE, CAV = "Rom_Principes_Early_Allied", "Gre_Hoplites", "Gal_Axewarriors", "Gre_Light_Cav"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (AXE, "inf"), "A1.3": (SPEAR, "inf"), "A1.4": (HOPLITE, "inf"),
         "A1.7": (AXE, "inf"), "A1.8": (SPEAR, "inf"),
         "E1.6": (CAV, "cav"), "E1.7": (CAV, "cav"), "E1.4": ("Syr_Greek_Levies", "inf")}


def unit(uid, x, z, men=150, moving=False, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": routing, "moving": moving,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": 40.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, routing=()):
    us = [unit(k, *v, routing=k in routing) for k, v in pos.items()]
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


RW = {"A1.2": "line1", "A1.7": "line1", "A1.3": "line2", "A1.8": "line2", "A1.4": "line2", "A1.1": "general"}
# line 1 A1.2 (-60, -40) .. A1.7 (60, -40), width 40: right end at x 80. A1.8 (width 40) at its post (60, -50):
# outer edge flush with the line end, 10 m behind the end unit's centre (SP3B_BACK_M).
POST = (60.0, -50.0)
BASE = {"A1.1": (20, -250), "A1.2": (-60, -40), "A1.7": (60, -40), "A1.3": (0, -120), "A1.8": POST,
        "A1.4": (120, -100), "E1.4": (20, 300)}


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)         # fwd (0, 1), lat (1, 0): right is +x
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles or RW)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def wg(t, tick, extra, base=None, routing=()):
    """One wing guard pass through the SP3 hook (twai_genrescue2.wing_guards) on a fresh group list."""
    st = scene(tick, dict(base or BASE, **extra), routing)
    t.observe(st)
    gl = []
    R5.wing_guards(t, st, gl, t.foes(st), set())
    return gl


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None)


def name(g):
    return (g or {}).get("name")


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def sp(lo, pre="SP3b"):
    return [x for x in lo if x.startswith(pre)]


def guarded(extra_by_tick, base=None, roles=None, routing=(), gap=0):
    """Tick 0: rider E1.6 far on the right (guard picked), then the scenes of extra_by_tick from tick 1 + gap. gap 4:
    the first scene has no position history (no jump counted as a charge). (tac, logs, groups)."""
    lo = []
    t = tactician(lo, roles)
    gs = wg(t, 0, {"E1.6": (200, 0)}, base)
    out = [gs]
    for k, ex in enumerate(extra_by_tick):
        out.append(wg(t, k + 1 + gap, ex, base, routing))
    return t, lo, out


# ---------------------------------------------------------------- 1 to 5: post and facing
t, lo, out = guarded([])
g = holder(out[0], "A1.8")
check("1: SP3B_ON on by default; cavalry on the right: the plain spears A1.8 (not the hoplites A1.4) are "
      "'Spear guard SP3b A1.8', a move", SP3B_DEFAULT is True and name(g) == "Spear guard SP3b A1.8" and g["task"] == "move" and holder(out[0], "A1.4") is None, (g, sp(lo)))
check("2: the post is back to back: 10 m behind the end unit A1.7, outer edge flush with the line end (60, -50)",
      g is not None and d(g["to"], POST) < 1.0 and g["shape"] == "free", g)
fv = (g["face"][0] - g["to"][0], g["face"][1] - g["to"][1]) if g else (0, 1)
ang = math.degrees(math.acos(fv[1] / max(1e-6, math.hypot(*fv))))
check("3: it faces the rider E1.6 frontally (face = the rider, %.0f deg off the line's front, not along the line)" % ang,
      g is not None and d(g["face"], (200, 0)) < 1.0 and ang > 45.0, g)
c = ACL.claim_of(t, "A1.8")
check("4: log 'SP3b: A1.8 guards the right end facing E1.6' once, claim src SP3 class safety, arbiter owner SP3",
      len([x for x in lo if x.startswith("SP3b: A1.8 guards the right end facing E1.6")]) == 1 and c is not None
      and c["src"] == "SP3" and c["cls"] == "safety" and ARB.owner_of(name(g)) == ("SP3", "safety"), (sp(lo), c))
t, lo, out = guarded([{"E1.6": (200, 0), "E1.7": (-200, 0)}])
check("5: riders on both sides: one guard per side (A1.3 left, A1.8 right)",
      name(holder(out[1], "A1.8")) == "Spear guard SP3b A1.8" and name(holder(out[1], "A1.3")) == "Spear guard SP3b A1.3"
      and holder(out[1], "A1.3")["to"][0] < 0 < holder(out[1], "A1.8")["to"][0], [name(x) for x in out[1]])

# ---------------------------------------------------------------- 6 to 13: the three conditions, else hold
t, lo, out = guarded([{"E1.6": (100, -50)}, {"E1.6": (100, -50)}], gap=4)
check("6: a rider 40 m from the guard, standing, not bound: the guard holds its post (move, no strike, no log)",
      holder(out[2], "A1.8")["task"] == "move" and not [x for x in lo if "strikes" in x], (holder(out[2], "A1.8"), sp(lo)))
t, lo, out = guarded([{"E1.6": (78, -50)}])
g = holder(out[1], "A1.8")
check("7: (c) a rider 18 m from the guard: attack E1.6, on_target_lost halt, log 'SP3b: A1.8 strikes E1.6 (18 m)'",
      g["task"] == "attack" and g["target"] == "E1.6" and g["on_target_lost"] == "halt"
      and "SP3b: A1.8 strikes E1.6 (18 m)" in lo, (g, sp(lo)))
t, lo, out = guarded([{"E1.6": (83, -50)}])
check("8: (a) a rider 23 m off in melee with the guard: strike 'attacks it'",
      holder(out[1], "A1.8")["task"] == "attack" and "SP3b: A1.8 strikes E1.6 (attacks it)" in lo, sp(lo))
t, lo, out = guarded([{"E1.6": (150, -50)}, {"E1.6": (130, -50)}], gap=4)
check("9: (a) a rider 70 m off riding at the guard (closing 20 m/s): first tick holds, then strikes 'attacks it'",
      holder(out[1], "A1.8")["task"] == "move" and holder(out[2], "A1.8")["task"] == "attack"
      and "SP3b: A1.8 strikes E1.6 (attacks it)" in lo, sp(lo))
t, lo, out = guarded([{"E1.6": (130, -70)}, {"E1.6": (130, -30)}], gap=4)
check("10: a rider 73 m off riding past (not closing): the guard holds",
      holder(out[2], "A1.8")["task"] == "move" and not [x for x in lo if "strikes" in x], sp(lo))
t, lo, out = guarded([{"E1.6": (80, -28)}], gap=4)
g = holder(out[1], "A1.8")
check("11: (b) a rider bound in melee with A1.7, 30 m from the post: strike 'bound with A1.7'",
      g["task"] == "attack" and g["target"] == "E1.6" and "SP3b: A1.8 strikes E1.6 (bound with A1.7)" in lo, (g, sp(lo)))
t, lo, out = guarded([{"E1.6": (200, 0), "E1.7": (130, -85)}], gap=4)
check("12: a rider bound with A1.4 but 78 m from the post: the guard holds",
      holder(out[1], "A1.8")["task"] == "move" and not [x for x in lo if "strikes" in x], sp(lo))
t, lo, out = guarded([{"E1.6": (75, -50)}], routing=("E1.6",))
check("13: a routing rider 15 m off: no strike (riders are never chased)",
      holder(out[1], "A1.8") is None or holder(out[1], "A1.8")["task"] != "attack", (holder(out[1], "A1.8"), sp(lo)))

# ---------------------------------------------------------------- 14 to 16: hysteresis and back to the post
t, lo, out = guarded([{"E1.6": (78, -50)}, {"E1.6": (85, -50)}, {"E1.6": (105, -50)}, {"E1.6": (105, -50)},
                      {"E1.6": (105, -50)}, {"E1.6": (105, -50)}])
tasks = [holder(x, "A1.8")["task"] for x in out[1:]]
check("14: the strike goes on at 25 m (reach + SP3B_HYST_M), then 3 s more at 45 m (SP3B_HOLD_S): %s" % tasks,
      tasks[:5] == ["attack"] * 5, tasks)
check("15: then back to its post (move to (60, -50)), log 'SP3b: A1.8 back to its post' once, one strike line "
      "for the whole strike (no toggling)", tasks[5] == "move" and d(holder(out[6], "A1.8")["to"], POST) < 1.0
      and lo.count("SP3b: A1.8 back to its post") == 1 and len([x for x in lo if "strikes" in x]) == 1,
      (tasks, sp(lo)))
t, lo, out = guarded([{"E1.6": (78, -50)}, {"E1.6": (130, -50)}])
check("16: the target rides beyond SP3B_CHASE_M (70 m from the post): back at once, no chase",
      holder(out[2], "A1.8")["task"] == "move" and "SP3b: A1.8 back to its post" in lo, sp(lo))

# ---------------------------------------------------------------- 17 to 18: suicide check
lo = []
t = tactician(lo)
t.power = lambda u: 1000.0 if u["side"] == "E" else 100.0
wg(t, 0, {"E1.6": (200, 0)})
wg(t, 5, {"E1.6": (150, -50), "E1.7": (150, -35)})
gs = wg(t, 6, {"E1.6": (130, -50), "E1.7": (140, -35)})
check("17: H2 suicide check (enemy power 3x the own) on a charging rider: the guard holds, log 'SP3b: A1.8 holds: "
      "E1.6 too strong'",
      holder(gs, "A1.8")["task"] == "move" and any(x.startswith("SP3b: A1.8 holds: E1.6 too strong") for x in lo), sp(lo))
gs = wg(t, 7, {"E1.6": (83, -50)})
check("18: a rider already in melee with the guard is never refused: strike",
      holder(gs, "A1.8")["task"] == "attack", (holder(gs, "A1.8"), sp(lo)))

# ---------------------------------------------------------------- 19 to 20: line 1 never leaves the line
T2 = dict(TYPES)
TYPES["A1.3"] = (AXE, "inf")
TYPES["A1.4"] = (AXE, "inf")
B1 = dict(BASE, **{"A1.8": (60, -40), "A1.7": (0, -40)})          # A1.8 is the outermost line 1 unit on the right
R1 = dict(RW, **{"A1.8": "line1"})
t, lo, out = guarded([{"E1.6": (200, 0)}, {"E1.6": (75, -40)}], base=B1, roles=R1)
check("19: the only plain spears are the outermost line 1 unit: guards in place, no group, log once",
      all(holder(x, "A1.8") is None for x in out) and lo.count("SP3b: A1.8 guards the right end in the line against E1.6")
      == 1, sp(lo))
check("20: line 1 never leaves the line: a rider 15 m off gives no strike for A1.8",
      not [x for x in lo if "strikes" in x], sp(lo))
TYPES.update(T2)

# ---------------------------------------------------------------- 21 to 25: release, switches, through step, errors
t, lo, out = guarded([{"E1.6": (500, 0)}], gap=WG.SP3C_HOLD_S)   # SP3c: after the 8 s hold of a fresh guard
check("21: the cavalry beyond 300 m: no guard, log 'SP3b: A1.8 released from the right end'",
      holder(out[1], "A1.8") is None and any(x.startswith("SP3b: A1.8 released from the right end") for x in lo), sp(lo))
WG.SP3B_ON = False
t, lo, out = guarded([])
g = holder(out[0], "A1.8")
check("22: SP3B_ON off: the old SP3 wing guard ('Spear guard SP3 A1.8' 20 m behind the line end), no SP3b log",
      name(g) == "Spear guard SP3 A1.8" and d(g["to"], (80, -60)) < 1.0 and not sp(lo), (g, sp(lo)))
WG.SP3B_ON = True
R5.SP3_WING_ON = False
t, lo, out = guarded([{"E1.6": (78, -50)}])
check("23: SP3_WING_ON off: no wing guard at all (SP3's gate)", out == [[], []] and not sp(lo, "SP3"), sp(lo, "SP3"))
R5.SP3_WING_ON = True
lo = []
t = tactician(lo)
for k in range(3):
    t.step(scene(k, dict(BASE, **{"E1.6": (200, 0), "A1.8": (90, -120)})))
gs = copy.deepcopy(t.last_groups)
check("24: through Tactician.step: 'Spear guard SP3b A1.8' survives the later passes, no SP3b error",
      name(holder(gs, "A1.8")) == "Spear guard SP3b A1.8" and not any("error" in x for x in sp(lo)),
      (holder(gs, "A1.8"), sp(lo)))
check("25: never raises on junk", WG.apply(t, None, None, None, None) is None
      and R5.wing_guards(t, None, None, None, None) is None and not any("SP3b error" in x for x in lo), sp(lo))

R5.SP3_ON, R5.SP3_WING_ON, WG.SP3B_ON, PKW.PKW1_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
