"""test_twai_cmd1_arract_1512.py - CMD1 fix 15.12. part 3 (game test 20261215_083702, follow-up): the board acts on an arrival.
The CMD1 arrival entry (twai_cmdarrive, board["arrival"]) was a measure only. Now, through the existing paths:
  CMD2 (twai_cmdgoal, CMD2A_ON): an arrival whose own reach power is under the KU1 bar of the army goal (T_GOAL + KIND_OFF
    "line", attack 1.2) times its power makes the sector it lies in "hold" ("delay" at win time), main sector too, and the
    reserve task "commit <sector>" names it without contact.
  LF2 (twai_onefront, LF2A_ON): the arrival's units are flank or rear threats up to LF2A_NEAR_M (400 m) from line 1 (a lone
    unit counts from 250 m): line 2 or the reserve takes one by the existing LF2 cover group.
  twai_gencover (CMD1A_MEET_ON): an arrival that the own reach power beats by the bar and that is near (250 m of an own unit)
    is met by the nearest free units until their power is bar x its power, else nobody: foot "Meet arrival CMD1 <uid>",
    riders offered through ARB5.
Scenes (real Tactician and unit json, numbers chosen): line 1 A1.2, A1.3, A1.4 at z 0 (x -100, 0, 100), line 2 A1.5, A1.6,
reserve A1.7, A1.8 behind; the army E1.2 to E1.4 at z 600; arrivals of Gal_Axewarriors (180 men) as named per scene.
Run the file with the argument "off": the checks then expect the old behaviour (they flip) and must pass too.
Start: python twai_dev\\tests\\test_twai_cmd1_arract_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_cmdarrive as RA
import twai_cmdgoal as CG
import twai_command as CMD
import twai_gencover as GC
import twai_onefront as OF
import twai_tactics as T

SWITCH = "off" not in sys.argv[1:]
OLD = (CG.CMD2A_ON, OF.LF2A_ON, GC.CMD1A_MEET_ON, RA.CMD1A_ON, CMD.CMD1_ON)
CG.CMD2A_ON = OF.LF2A_ON = GC.CMD1A_MEET_ON = SWITCH
RA.CMD1A_ON = CMD.CMD1_ON = True
T.H1_ON_SAVE, T.H1_ON = T.H1_ON, False
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:300]))
    if not ok:
        fails.append(name)


AX, PR = "Gal_Axewarriors", "Rom_Principes_Early_Allied"
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2",
         "A1.7": "reserve", "A1.8": "reserve"}
OWN = {"A1.1": (0, -150), "A1.2": (-100, 0), "A1.3": (0, 0), "A1.4": (100, 0), "A1.5": (-60, -70), "A1.6": (60, -70),
       "A1.7": (-30, -110), "A1.8": (30, -110)}
ARMY = {"E1.2": (-60, 600), "E1.3": (0, 600), "E1.4": (60, 600)}


def typ(uid):
    return "Rom_General" if uid == "A1.1" else PR if uid[0] == "A" else AX


def unit(uid, x, z, men=None):
    return {"id": uid, "side": uid[0], "type": typ(uid), "kind": "cav" if uid == "A1.1" else "inf", "x": float(x),
            "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or (180 if uid[0] == "E" else 150),
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, *groups):
    pos = {}
    for g in groups:
        pos.update(g)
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


def tactician(logs, posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": posture, "min_reserve": 1}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.init_men = {k: 150 for k in list(OWN) + list(ARMY)}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def board_goal(t, st):
    t.observe(st)
    b = CMD.build(t, st)
    t.board = b
    return b, CG.compute(t, st, b)


def steps(arr, n=30, posture="attack", t=None, logs=None):
    logs = [] if logs is None else logs
    t = t or tactician(logs, posture)
    gs = []
    for k in range(n):
        t.step(scene(k, OWN, ARMY, arr if k >= 2 else {}))   # the army is labelled first, the arrival comes later
        gs.append(copy.deepcopy(t.last_groups))
    return t, gs, logs


# ------------------------------------------------------------------ the danger case: six axemen far behind the left
BIG = {"E1.21": (-300, -600), "E1.22": (-260, -620), "E1.23": (-340, -590), "E1.24": (-300, -660), "E1.25": (-250, -560),
       "E1.26": (-340, -650)}
logs = []
t = tactician(logs)
board_goal(t, scene(0, OWN, ARMY))
b, g = board_goal(t, scene(1, OWN, ARMY, BIG))
a = (b.get("arrival") or [{}])[0]
KU = __import__("twai_judge")
bar = KU.T_GOAL["attack"] + KU.KIND_OFF["line"]
check("1 defaults: CMD2A_ON, LF2A_ON, CMD1A_MEET_ON on", (CG.CMD2A_ON and OF.LF2A_ON and GC.CMD1A_MEET_ON) if SWITCH else True)
check("2 the board has the arrival (six units, sector centre by the nearest own unit), its ratio is under the KU1 bar of attack (1.2)",
      a.get("id") == "arr1" and a.get("sector") == "centre" and a.get("ratio") is not None and a["ratio"] < bar, (a, bar))
check("3 arrival_danger names the centre sector", CG.arrival_danger(b, "attack") == ({"centre": ["arr1"]} if SWITCH else {}),
      CG.arrival_danger(b, "attack"))
check("4 CMD2: the centre sector task is hold (without the arrival it is not: the army goal attacks)",
      g["sectors"]["centre"] == "hold" if SWITCH else g["sectors"]["centre"] != "hold", g["sectors"])
check("5 CMD2: the reserve task commits to centre", g["formations"].get("reserve") == ("commit centre" if SWITCH else "wait"),
      g["formations"])
check("6 the other sectors are as without the arrival (left, right not hold)", g["sectors"]["left"] != "hold" and
      g["sectors"]["right"] != "hold", g["sectors"])
check("7 at win time the task is delay", CG.sector_tasks(b, "win time", None)["centre"] == ("delay" if SWITCH else "hold"),
      CG.sector_tasks(b, "win time", None))
check("8 save the army and pursue: no arrival_danger (the goals fall back / chase anyway)",
      CG.arrival_danger(b, "save the army") == {} and CG.arrival_danger(b, "pursue") == {})
bm = copy.deepcopy(b)
gm = CG.sector_tasks(bm, "attack", "centre")
check("9 the main sector with such an arrival is hold too, not break", gm["centre"] == ("hold" if SWITCH else "break"), gm)
b0 = {"sectors": b["sectors"], "formations": b["formations"], "arrival": []}
check("10 no arrival: no danger, tasks as before", CG.arrival_danger(b0, "attack") == {}, 0)

# ------------------------------------------------------------------ a strong own reach: the arrival is met
NEAR3 = {"E1.21": (-60, -230), "E1.22": (-20, -240), "E1.23": (-100, -250)}
t2, gs2, lg2 = steps(NEAR3, 12)
b2 = t2.board
a2 = (b2.get("arrival") or [{}])[0]
check("11 three axemen 160 m behind line 2: an arrival, its ratio is at or above the KU1 bar (the own reach beats it)",
      a2.get("id") == "arr1" and a2.get("ratio") is not None and a2["ratio"] >= bar, (a2, bar))
meet = [g for gs in gs2 for g in gs if str(g.get("name", "")).startswith("Meet arrival CMD1")]
check("12 free units meet it: 'Meet arrival CMD1 <uid>' groups on its units", bool(meet) if SWITCH else not meet,
      [g.get("name") for gs in gs2 for g in gs][:6])
check("13 the target of a meeting group is an arrival unit", all(g["target"] in NEAR3 for g in meet), [g.get("target") for g in meet][:3])
check("14 not the general, not a line 1 unit in contact: the helpers are the line 2 or reserve units",
      all(g["units"][0] in ("A1.5", "A1.6", "A1.7", "A1.8") for g in meet), [g["units"] for g in meet][:4])
check("15 one log line 'CMD3 fix: arrival arr1 ... met by'", (any(x.startswith("CMD3 fix: arrival arr1") and " met by " in x for x in lg2))
      if SWITCH else not any(x.startswith("CMD3 fix: arrival") for x in lg2), [x for x in lg2 if "arrival" in x][:2])
check("16 the arrival is no danger (the own reach beats it): arrival_danger is empty and the centre task is not hold",
      CG.arrival_danger(t2.board, "attack") == {} and t2.board["goal"]["sectors"]["centre"] != "hold", t2.board["goal"]["sectors"])
check("17 helpers are not the rest: fewer than all own units meet it", len({g["units"][0] for g in meet}) < len(OWN) - 1, [g["units"] for g in meet][:5])

# a far arrival is not met (away from every own unit by more than 250 m)
t3, gs3, lg3 = steps(BIG, 12)
check("18 a stronger and far arrival is not met by a free-standing rule: no Meet group",
      not [g for gs in gs3 for g in gs if str(g.get("name", "")).startswith("Meet arrival CMD1")], 0)

# ------------------------------------------------------------------ LF2: a flank or rear threat from 250 to 400 m
FAR3 = {"E1.21": (-300, -200), "E1.22": (-290, -215), "E1.23": (-310, -190)}
t4, gs4, lg4 = steps(FAR3, 40)
lf = [x for x in lg4 if x.startswith("LF2: ") and "threat" in x and "takes" in x]
check("19 LF2: an arrival 280 m from line 1 on the flank-rear: a line 2 or reserve unit takes one of its units",
      bool(lf) if SWITCH else not lf, [x for x in lg4 if x.startswith("LF2")][:3])
check("20 LF2: the arrival is named as a rear or flank threat in the log", any(x.startswith("LF2: arrival arr1 is a ") for x in lg4)
      if SWITCH else not any(x.startswith("LF2: arrival") for x in lg4), [x for x in lg4 if x.startswith("LF2")][:3])
cover = [g for gs in gs4 for g in gs if str(g.get("name", "")).startswith("LF2 cover")]
check("21 the LF2 cover group is the existing one ('LF2 cover <uid>')", bool(cover) if SWITCH else not cover,
      [g.get("name") for gs in gs4 for g in gs][:6])
check("22 threat_kind: 300 m away counts for an arrival unit (near 400), not for a lone unit (250)",
      OF.threat_kind({"pts": [(0.0, 0.0)], "c": (0.0, 0.0), "fwd": (0.0, 1.0), "lat": (1.0, 0.0), "half": 100.0,
                      "front": 0.0, "back": 0.0}, (-300.0, -100.0), 400.0) is not None and
      OF.threat_kind({"pts": [(0.0, 0.0)], "c": (0.0, 0.0), "fwd": (0.0, 1.0), "lat": (1.0, 0.0), "half": 100.0,
                      "front": 0.0, "back": 0.0}, (-300.0, -100.0)) is None)

# ------------------------------------------------------------------ the full-step guard and errors
bad = [x for x in lg2 + lg3 + lg4 if "rror" in x and ("CMD" in x or "LF2" in x)]
check("23 full steps: no CMD1, CMD2, CMD3 fix or LF2 error line", not bad, bad[:3])
res = {}
for flag in (True, False):
    CG.CMD2A_ON = OF.LF2A_ON = GC.CMD1A_MEET_ON = flag
    tq, gs, _ = steps({}, 10)   # no arrival: the same groups with the switches on and off
    res[flag] = gs[-1]
CG.CMD2A_ON = OF.LF2A_ON = GC.CMD1A_MEET_ON = SWITCH
check("24 full-step guard: without an arrival the groups are the same with the switches on and off", res[True] == res[False],
      (len(res[True]), len(res[False])))
CG.CMD2A_ON, OF.LF2A_ON, GC.CMD1A_MEET_ON, RA.CMD1A_ON, CMD.CMD1_ON = OLD
T.H1_ON = T.H1_ON_SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
