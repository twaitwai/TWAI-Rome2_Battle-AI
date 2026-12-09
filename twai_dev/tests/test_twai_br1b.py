"""test_twai_br1b.py - BR1b: while a block member braces (BR1), its direct block neighbours halt and the other members
with an enemy in front go at most 15 m ahead of it; a free member keeps its orders (flank). twai_bracecharge.block
through twai_spearwait._apply. Synthetic situations (types from twai_units.json). Start: python test_twai_br1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_bracecharge as BRC
import twai_linekeep as LK
import twai_pikewall as PKW
import twai_spearwait as SWT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


check("default: BR1_ON True, BR1B_ON False (BR1 fix 09.12.: owner, BR1 on without its reform)", BRC.BR1_ON and not BRC.BR1B_ON)
_KEEP_BR = (BRC.BR1_ON, BRC.BR1B_ON, BRC.BR1_REFORM_ON)
BRC.BR1_ON = BRC.BR1B_ON = BRC.BR1_REFORM_ON = True   # the module checks below run with both switches on


# Block row along x (z = 0, front +z): A1.5 hoplite -90, A1.4 pike -45, A1.3 hoplite 0 (braces), A1.7 hoplite 45,
# A1.8 pike 90, A1.9 hoplite 135. A1.6 axes (not a block unit). E1.1 cavalry charges A1.3; E1.2, E1.3 axes stand.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("CiG_German_Veteran_Pike_Inf", "inf"),
         "A1.5": ("Gre_Hoplites", "inf"), "A1.6": ("Gal_Axewarriors", "inf"), "A1.7": ("Gre_Hoplites", "inf"),
         "A1.8": ("CiG_German_Veteran_Pike_Inf", "inf"), "A1.9": ("Gre_Hoplites", "inf"),
         "E1.1": ("Gre_Light_Cav", "cav"), "E1.2": ("Gal_Axewarriors", "inf"), "E1.3": ("Gal_Axewarriors", "inf")}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": uid[0] == "E",
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(pos, tick):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line, hold.", "posture": "attack"}
    t.roles = {k: ("general" if k == "A1.1" else "line1") for k in TYPES if k[0] == "A"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}   # attacker with power: SW1's foot rule is off
    t.power = lambda u: 1.4 if u["side"] == "A" else 1.0
    return t


def run(t, pos, tick, groups):
    st = scene(pos, tick)
    gs = copy.deepcopy(groups)
    SWT.apply(t, st, gs, t.foes(st))
    return gs, st


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None)


def name(g):
    return (g or {}).get("name")


def near(a, b, tol=1.0):
    return a is not None and abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


ROW = ["A1.4", "A1.3", "A1.7", "A1.8"]
LINE = [{"name": "Line 1", "units": list(ROW), "task": "move", "to": [22.5, 100.0], "shape": "line",
         "face": [22.5, 400.0], "run": False, "engage_within_m": 40},
        {"name": "Flank", "units": ["A1.5"], "task": "attack", "target": "E1.2", "attack_from": "flank", "run": True},
        {"name": "Hit", "units": ["A1.9"], "task": "attack", "target": "E1.3", "run": True}]
BASE = {"A1.1": (0, -300), "A1.5": (-90, 0), "A1.4": (-45, 0), "A1.3": (0, 0), "A1.7": (45, 0), "A1.8": (90, 0),
        "A1.9": (135, 0), "E1.2": (90, 200), "E1.3": (135, 200)}
HALT3 = "SW1 A1.3 takes the charge"


def charge(t, base, groups, ticks=(100, 101, 102), last=80):
    run(t, dict(base, **{"E1.1": (0, 100)}), ticks[0], groups)
    run(t, dict(base, **{"E1.1": (0, 90)}), ticks[1], groups)
    return run(t, dict(base, **{"E1.1": (0, last)}), ticks[2], groups)


print("--- 1. a block member braces: its neighbours halt, the others go at most 15 m ahead, a free member flanks")
logs = []
t = tactician(logs)
slot8 = LK.slots(LINE[0], scene(dict(BASE, **{"E1.1": (0, 80)}), 102)).get("A1.8")
gs, st = charge(t, BASE, LINE)
check("BR1 unchanged: A1.3 braces in its SW1 halt group", name(holder(gs, "A1.3")) == HALT3, name(holder(gs, "A1.3")))
h4, h7 = holder(gs, "A1.4"), holder(gs, "A1.7")
check("left neighbour A1.4 halts facing its current facing (no turn)", name(h4) == BRC.HELD % ("A1.4", "A1.3")
      and h4["task"] == "halt" and near(h4.get("face"), (-45, 200)), h4)
check("right neighbour A1.7 halts facing its current facing", name(h7) == BRC.HELD % ("A1.7", "A1.3")
      and h7["task"] == "halt" and near(h7.get("face"), (45, 200)), h7)
check("halt logs for both neighbours", "BR1b: A1.4 halts beside the braced A1.3" in logs
      and "BR1b: A1.7 halts beside the braced A1.3" in logs, [x for x in logs if x.startswith("BR1b")])
h8 = holder(gs, "A1.8")
check("A1.8 (enemy in front, line slot 100 m ahead): move target clamped to 15 m ahead, same lateral",
      name(h8) == BRC.CLAMP % ("A1.8", "A1.3") and h8["task"] == "move" and slot8 is not None
      and near(h8.get("to"), (slot8[0], 15.0)), (h8, slot8))
check("clamp log once for A1.8", logs.count("BR1b: A1.8 held to 15 m ahead of the braced A1.3") == 1, logs[-6:])
h9 = holder(gs, "A1.9")
check("A1.9 attacking the enemy in front (not in melee): target clamped to 15 m ahead of A1.3",
      name(h9) == BRC.CLAMP % ("A1.9", "A1.3") and h9["task"] == "move" and near(h9.get("to"), (135, 15)), h9)
h5 = holder(gs, "A1.5")
check("owner: free member A1.5 (no enemy in front) keeps its flank attack, no clamp, no log",
      name(h5) == "Flank" and h5["task"] == "attack" and h5.get("attack_from") == "flank"
      and not any("A1.5" in x for x in logs if x.startswith("BR1b")), h5)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 70)}), 103, LINE)
check("next tick: halts and clamp stay, no log repeated", name(holder(gs, "A1.4")) == BRC.HELD % ("A1.4", "A1.3")
      and name(holder(gs, "A1.8")) == BRC.CLAMP % ("A1.8", "A1.3")
      and logs.count("BR1b: A1.4 halts beside the braced A1.3") == 1
      and logs.count("BR1b: A1.8 held to 15 m ahead of the braced A1.3") == 1, logs[-6:])
gs, st = run(t, dict(BASE, **{"E1.1": (0, 18)}), 104, LINE)
check("impact (hit state): neighbours still halt", name(holder(gs, "A1.3")) == HALT3
      and name(holder(gs, "A1.7")) == BRC.HELD % ("A1.7", "A1.3"), name(holder(gs, "A1.7")))
gs, st = run(t, dict(BASE, **{"E1.1": (0, 18)}), 109, LINE)
check("brace ends (5 s after the impact): neighbours and clamp back to their orders",
      all(name(holder(gs, u)) == "Line 1" for u in ROW) and name(holder(gs, "A1.9")) == "Hit",
      [(u, name(holder(gs, u))) for u in ROW + ["A1.9"]])

print("--- 2. member already at the cap, melee, halt groups, gaps")
t = tactician()
gs, st = charge(t, dict(BASE, **{"A1.8": (90, 20)}), LINE)
h8 = holder(gs, "A1.8")
check("A1.8 already 20 m ahead: halt (no move back), facing its current facing",
      name(h8) == BRC.CLAMP % ("A1.8", "A1.3") and h8["task"] == "halt" and near(h8.get("face"), (90, 220)), h8)
t = tactician()
gs, st = charge(t, dict(BASE, **{"E1.2": (-45, 14)}), LINE)
check("neighbour A1.4 in melee: keeps its orders (no halt)", name(holder(gs, "A1.4")) == "Line 1",
      name(holder(gs, "A1.4")))
t = tactician()
wall = [dict(LINE[0], units=["A1.3", "A1.7", "A1.8"]),
        {"name": "Wall", "units": ["A1.4"], "task": "halt", "face": [-45.0, 300.0]}] + LINE[1:]
gs, st = charge(t, BASE, wall)
check("neighbour already in a halt group (pike wall): keeps its group", name(holder(gs, "A1.4")) == "Wall",
      name(holder(gs, "A1.4")))
t = tactician()
gs, st = charge(t, dict(BASE, **{"A1.7": (110, 0), "A1.8": (155, 0), "A1.9": (200, 0)}), LINE)
check("gap over 40 m on the right: A1.7 and A1.8 not part of the row, keep their orders",
      name(holder(gs, "A1.7")) == "Line 1" and name(holder(gs, "A1.8")) == "Line 1",
      (name(holder(gs, "A1.7")), name(holder(gs, "A1.8"))))
t = tactician()
row6 = [dict(LINE[0], units=["A1.6", "A1.3", "A1.7", "A1.8"])] + LINE[1:]
gs, st = charge(t, dict(BASE, **{"A1.6": (-45, 0), "A1.4": (-200, 0)}), row6)
check("non-block axes A1.6 beside the braced unit: unaffected", name(holder(gs, "A1.6")) == "Line 1",
      name(holder(gs, "A1.6")))

print("--- 3. switches")
logs = []
t = tactician(logs)
BRC.BR1B_ON = False
gs, st = charge(t, BASE, LINE)
BRC.BR1B_ON = True
check("BR1B_ON off: A1.3 braces, neighbours and A1.8 keep the line, no BR1b log",
      name(holder(gs, "A1.3")) == HALT3 and name(holder(gs, "A1.4")) == "Line 1"
      and name(holder(gs, "A1.8")) == "Line 1" and name(holder(gs, "A1.9")) == "Hit"
      and not any(x.startswith("BR1b") for x in logs), [x for x in logs if x.startswith("BR1b")])
t = tactician()
PKW.PKW1_ON = False
gs, st = charge(t, BASE, LINE)
PKW.PKW1_ON = True
check("PKW1 off (no block): no BR1b halts", name(holder(gs, "A1.4")) == "Line 1"
      and name(holder(gs, "A1.7")) == "Line 1", name(holder(gs, "A1.4")))
t = tactician()
gs, st = run(t, dict(BASE, **{"E1.1": (0, 300)}), 100, LINE)
check("no brace: every group as given", [name(holder(gs, u)) for u in ROW + ["A1.5", "A1.9"]]
      == ["Line 1"] * 4 + ["Flank", "Hit"])

BRC.BR1_ON, BRC.BR1B_ON, BRC.BR1_REFORM_ON = _KEEP_BR
print("RESULT %d checks, %d FAIL" % (N[0], len(fails)))
raise SystemExit(len(fails))
