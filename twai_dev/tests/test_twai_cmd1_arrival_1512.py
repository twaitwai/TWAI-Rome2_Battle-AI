"""test_twai_cmd1_arrival_1512.py - CMD1 fix 15.12. (game test 20261215_083702, village battle): an "arrival" group on the board
(twai_cmdarrive, switch CMD1A_ON; one call in twai_command.build).
Case: the player's relief army E1.21 to E1.40 appeared at about (-950, -400) between 08:41:02 and 08:41:47, 600 m from the
enemy units already there. The first CMD line about it came at 08:43:09, LF2 said "no flank or rear threat taken" five
times, CMD1 knew only left, centre and right. A1.8 was hit by E1.32 of that group at 08:44:44 and routed. A replay of the
height log with this module names the arrival at 08:40:54 and ends it "engaged (E1.32 in contact)" at 08:44:45.
Rules: a group of at least 3 known enemy units (single link 150 m) that is not the army and is 250 m or more from every
army unit (or behind / beside the own line 1 and within 400 m of an own unit) is an arrival "arr<n>"; it keeps its id 60 s
after it stopped being apart; it ends when one of its units is in contact with an own unit. board["arrival"] carries its
units, position, distance, sector of the nearest own unit, power, own reach power and class; its units count in that sector.
Scene (numbers chosen): line 1 A1.2 (-100, 0), A1.3 (0, 0), A1.4 (100, 0), reserve A1.5 (0, -120), general A1.1 (0, -80);
the army E1.2, E1.3, E1.4 at z 300; the arrival E1.21 to E1.23 behind the own left rear (-300, -600).
Run the file with the argument "off": every guard fails with the switch off.
Start: python twai_dev\\tests\\test_twai_cmd1_arrival_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_cmdarrive as RA
import twai_cmdreach as RC
import twai_command as CMD
import twai_tactics as T

SWITCH = "off" not in sys.argv[1:]
OLD = (RA.CMD1A_ON, CMD.CMD1_ON)
RA.CMD1A_ON = SWITCH
CMD.CMD1_ON = True
T.H1_ON_SAVE, T.H1_ON = T.H1_ON, False
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:300]))
    if not ok:
        fails.append(name)


EN = ["E1.%d" % i for i in (2, 3, 4, 21, 22, 23, 24, 25)]
TYPES = dict({"A1.1": "Rom_General", "A1.2": "Gal_Axewarriors", "A1.3": "Gal_Axewarriors", "A1.4": "Gal_Axewarriors",
              "A1.5": "Rom_Principes_Early_Allied"}, **{e: "Gal_Axewarriors" for e in EN})
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "reserve"}
OWN = {"A1.1": (0, -80), "A1.2": (-100, 0), "A1.3": (0, 0), "A1.4": (100, 0), "A1.5": (0, -120)}
ARMY = {"E1.2": (-60, 300), "E1.3": (0, 300), "E1.4": (60, 300)}
ARR = {"E1.21": (-300, -600), "E1.22": (-260, -620), "E1.23": (-340, -590)}


def unit(uid, x, z, men=100, **kw):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "inf", "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 180 if uid[0] == "E" else men, "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, *groups, kw=None):
    pos = {}
    for g in groups:
        pos.update(g)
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


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.init_men = {k: 100 for k in TYPES}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def build(t, st):
    t.observe(st)
    b = CMD.build(t, st)
    CMD._log(t, b, CMD._mem(t))   # the arrival lines are written by twai_command._log (prefix "CMD1:")
    return b


def arrs(logs):
    return [l for l in logs if l.startswith("CMD1: arrival")]


logs = []
t = tactician(logs)
b0 = build(t, scene(0, OWN, ARMY))
check("1 defaults: CMD1A_ON on, 3 units, 150 m link, 250 m apart, 60 s keep", (RA.CMD1A_ON and RA.ARRIVE_MIN == 3 and
      RA.ARRIVE_LINK_M == 150.0 and RA.ARRIVE_APART_M == 250.0 and RA.ARRIVE_KEEP_S == 60) if SWITCH else True,
      (RA.ARRIVE_MIN, RA.ARRIVE_LINK_M, RA.ARRIVE_APART_M))
check("2 the board has an arrival list, empty with the army only", b0.get("arrival") == [] and not arrs(logs), b0.get("arrival"))
b1 = build(t, scene(1, OWN, ARMY, ARR))
a = (b1.get("arrival") or [{}])[0]
check("3 three units 600 m away from the army: one arrival arr1 with the units", a.get("id") == "arr1" and
      a.get("units") == ["E1.21", "E1.22", "E1.23"] and a.get("why") == "apart", b1.get("arrival"))
check("4 position, distance to the nearest own unit and its sector", a.get("pos") == [-300, -603] and a.get("dist", 0) > 400
      and a.get("sector") == "centre", a)
check("5 power is the tac.power sum of its units", abs(a.get("power", 0) - round(sum(t.power(u) for u in scene(1, ARR)["units"]))) <= 1, a)
check("6 one log line with the numbers", len(arrs(logs)) == 1 and "arrival arr1 3 units at (-300, -603)" in arrs(logs)[0] and
      "from own centre (apart), power" in arrs(logs)[0], arrs(logs))
b2 = build(t, scene(2, OWN, ARMY, ARR))
check("7 no second line the next tick (log only on a new arrival, a class change, every 30 s)", len(arrs(logs)) == 1, arrs(logs))
sec_c = b1["sectors"]["centre"]
check("8 its units count as enemies of the sector of the nearest own unit (centre), not of their lateral band (left)",
      set(a.get("units", [])) <= set(sec_c["enemy"]) and not set(a.get("units", [])) & set(b1["sectors"]["left"]["enemy"]),
      (sec_c["enemy"], b1["sectors"]["left"]["enemy"]))
# reach power: own units that can come
exp = 0.0
for u in scene(1, OWN)["units"]:
    if u["general"]:
        continue
    eta = RC.ride_s(t, u, [(x["x"], x["z"]) for x in scene(1, ARR)["units"]])
    exp += RC.weight(eta) * t.power(u)
check("9 reach_power = own units weighted by their ride time to the group, the general out", abs(a.get("reach_power", -9) - exp) <= 1.0,
      (a.get("reach_power"), exp))
check("10 the group is far from every own unit (200 s and more): reach 0, class weak", a.get("reach_power") == 0 and a.get("cls") == "weak", a)
# nearer: a class change, a new line
ARR2 = {"E1.21": (-150, -300), "E1.22": (-110, -320), "E1.23": (-190, -290)}
b3 = build(t, scene(3, OWN, ARMY, ARR2))
a3 = (b3.get("arrival") or [{}])[0]
check("11 coming nearer: same id, a reach above 0, a new log line when the class changes", a3.get("id") == "arr1" and
      a3.get("reach_power", 0) > 0 and (a3.get("cls") == "weak") == (len(arrs(logs)) == 1), (a3, arrs(logs)))
# groups of two, army only, routing
b4 = build(tactician([]), scene(0, OWN, ARMY, {"E1.21": (-300, -600), "E1.22": (-260, -620)}))
check("12 two units are no arrival ('several')", b4.get("arrival") == [], b4.get("arrival"))
b5 = build(tactician([]), scene(0, OWN, ARMY, ARR, kw={"E1.21": {"routing": True}}))
check("13 a routing unit does not count: two left, no arrival", b5.get("arrival") == [], b5.get("arrival"))
# behind / beside
LR = {"E1.21": (0, -250), "E1.22": (40, -260), "E1.23": (-40, -255)}
t6 = tactician([])
b6 = build(t6, scene(0, OWN, ARMY, LR))
a6 = (b6.get("arrival") or [{}])[0]
check("14 a group of three behind the line 1 front within 400 m, 250 m or more from the army: arrival (apart and behind)",
      a6.get("id") == "arr1", b6.get("arrival"))
ARMY2 = {"E1.2": (-60, 100), "E1.3": (0, 100), "E1.4": (60, 100)}
SIDE = {"E1.21": (270, 0), "E1.22": (280, 20), "E1.23": (290, -20)}
b7 = build(tactician([]), scene(0, OWN, ARMY2, SIDE))
a7 = (b7.get("arrival") or [{}])[0]
check("15 a group of three beyond the right end of line 1 (270 m, army 230 m from it: not apart): arrival 'beside'", a7.get("why") == "beside",
      b7.get("arrival"))
# the army is stable: the arrival grows, the army stays the army
t8 = tactician([])
for k in range(3):
    b8 = build(t8, scene(k, OWN, ARMY, ARR))
check("16 three ticks: still one arrival, the army is not labelled", len(b8.get("arrival") or []) == 1 and
      not set(ARMY) & set(b8["arrival"][0]["units"]), b8.get("arrival"))
# merge: the arrival comes within 100 m of the army: kept 60 s, then ended
log9 = []
t9 = tactician(log9)
build(t9, scene(0, OWN, ARMY, ARR))
NEAR = {"E1.21": (-100, 380), "E1.22": (-60, 400), "E1.23": (-140, 395)}
b9 = build(t9, scene(10, OWN, ARMY, NEAR))
check("17 not apart any more: the label stays (ARRIVE_KEEP_S)", len(b9.get("arrival") or []) == 1, b9.get("arrival"))
b9b = build(t9, scene(10 + RA.ARRIVE_KEEP_S + 5, OWN, ARMY, NEAR))
check("18 after ARRIVE_KEEP_S: ended, one 'merged or gone' line", not b9b.get("arrival") and
      sum("merged or gone" in l for l in log9) == 1, (b9b.get("arrival"), log9[-2:]))
# engaged: a unit in contact with an own unit
log10 = []
t10 = tactician(log10)
build(t10, scene(0, OWN, ARMY, ARR))
HIT = dict(ARR, **{"E1.21": (-100, 15)})
b10 = build(t10, scene(5, OWN, ARMY, HIT))
check("19 one of them in contact with A1.2: the arrival ends, one 'engaged' line (the fight is a CMD3 request)",
      not b10.get("arrival") and sum("engaged (E1.21 in contact)" in l for l in log10) == 1, (b10.get("arrival"), log10[-2:]))
b10b = build(t10, scene(6, OWN, ARMY, HIT))
check("20 an engaged unit never forms an arrival again", not b10b.get("arrival"), b10b.get("arrival"))
# new battle
t11 = tactician([])
build(t11, scene(50, OWN, ARMY, ARR))
b11 = build(t11, scene(0, OWN, ARMY, ARR))
check("21 a new battle (tick back to 0) starts a fresh memory: arr1 again", (b11.get("arrival") or [{}])[0].get("id") == "arr1", b11.get("arrival"))
# two arrivals
TWO = dict(ARR, **{"E1.24": (800, -500), "E1.25": (840, -520)})
TY2 = dict(TYPES)
TYPES["E1.26"] = "Gal_Axewarriors"
TWO["E1.26"] = (820, -540)
t12 = tactician([])
b12 = build(t12, scene(0, OWN, ARMY, TWO))
check("22 two groups far from each other: arr1 and arr2", sorted(x["id"] for x in b12.get("arrival") or []) == ["arr1", "arr2"], b12.get("arrival"))
# full step
lg_on, lg_off = [], []
res = {}
for flag in (True, False):
    RA.CMD1A_ON = flag
    lg = lg_on if flag else lg_off
    tq = tactician(lg)
    for k in range(6):
        tq.step(scene(k, OWN, ARMY, ARR))
    res[flag] = (copy.deepcopy(tq.last_groups), tq.board.get("arrival"))
RA.CMD1A_ON = SWITCH
check("23 full step: the arrival is on the board and the log has the line, no error", bool(res[True][1]) and bool(arrs(lg_on)) and
      not any("rror" in l and "CMD" in l for l in lg_on), (res[True][1], [l for l in lg_on if "rror" in l][:2]))
check("24 full-step guard: the groups of the tick are the same with the switch on and off (the board only measures)",
      res[True][0] == res[False][0], (len(res[True][0]), len(res[False][0])))
RA.CMD1A_ON = False
b13 = build(tactician([]), scene(0, OWN, ARMY, ARR))
check("25 switch off: no arrival, the units stay in their lateral band", b13.get("arrival") == [] and set(ARR) <= set(b13["sectors"]["left"]["enemy"]),
      (b13.get("arrival"), b13["sectors"]["left"]["enemy"]))
RA.CMD1A_ON = SWITCH
RA.CMD1A_ON, CMD.CMD1_ON = OLD
T.H1_ON = T.H1_ON_SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
