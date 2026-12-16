"""test_twai_cmd5c_reach_1512.py - CMD5c fix 15.12. (game test 20261215_083702, follow-up of the CMD1 reach fix): the
need of a sector counts its own power by reach.
Case: "left own 18 ... 15488 vs 4 ... 1777 strong" while A1.2 stood in melee and the "strong" units were columns 300 to
450 m away. CMD1 now takes ratio and class from board reach_power (twai_cmdreach); CMD5c still subtracted the plain
own_power in "need = enemy power x CMD5C_SAVE_R - own power" and so found no need for the reserve. Fix (switch
CMD5C_REACH_ON in twai_cmdbig._choose): own = reach_power, the standing offers of the sector leave it with the weight
they were counted with (board "far"); own_power stays the plain army share for twai_cmdassign.
Scene (real unit types, numbers chosen): line 1 A1.2 (-100, 0) in melee with three enemies; line 2 A1.5, A1.6 far behind it
(450 m, 160 s ride: weight 0); the reserve A1.7, A1.8 at 40 to 60 m (centre sector, free, can come).
Run the file with the argument "off": every guard fails with the switch off.
Start: python twai_dev\\tests\\test_twai_cmd5c_reach_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import re
import sys
import twai_giveup as _GU_PIN   # noqa: E402,F401  (GU2 pinned off as in test_twai_cmd5c.py)
_GU_PIN.GU2_CONTACT_ON = _GU_PIN.GU2_LOSS_ON = False

import twai_cmdassign as CA
import twai_cmdbig as CB
import twai_cmdhelp as H
import twai_cmdline as CL
import twai_cmdreach as RC
import twai_command as CMD
import twai_support as SU
import twai_tactics as T

SWITCH = "off" not in sys.argv[1:]
OLD = (CB.CMD5C_REACH_ON, RC.CMD1R_ON, H.CMD5A_ON, CA.CMD5B_ON, CB.CMD5C_ON, CL.CMD6A_ON)
CB.CMD5C_REACH_ON = SWITCH
RC.CMD1R_ON = True
H.CMD5A_ON = CA.CMD5B_ON = CB.CMD5C_ON = CL.CMD6A_ON = True
T.H1_ON = False
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:300]))
    if not ok:
        fails.append(name)


P = "Rom_Principes_Early_Allied"
TYPES = {"A1.1": "Rom_General", "A1.2": P, "A1.3": P, "A1.4": P, "A1.5": P, "A1.6": P, "A1.7": P, "A1.8": P,
         "E1.1": P, "E1.2": P, "E1.3": P}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2",
         "A1.7": "reserve", "A1.8": "reserve"}
BASE = {"A1.1": (0, -200), "A1.2": (-100, 0), "A1.3": (0, 0), "A1.4": (100, 0), "A1.5": (-100, -450),
        "A1.6": (-110, -460), "A1.7": (-35, -40), "A1.8": (-30, -60),
        "E1.1": (-100, 20), "E1.2": (-110, 22), "E1.3": (-95, 18)}
GOAL = {"army": "attack", "main": "right", "why": "x", "sectors": {"left": "hold", "centre": "pin", "right": "break"},
        "formations": {"line2": "support", "cavalry": "wait", "reserve": "wait", "line1": "attack"}}


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if typ == "Rom_General" else "inf", "x": float(x),
         "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False,
         "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, drop=()):
    pos = dict(BASE, **(pos or {}))
    us = [unit(k, *v) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 1}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {k: 150 for k in TYPES}
    t.su1 = SU.Support()
    return t


def tick(t, st, goal=None):
    t.tick = st["tick"]
    b = CMD.build(t, st)
    b["goal"] = dict(goal or GOAL)
    b["msgs"] = {"requests": [], "offers": []}
    t.board = b
    H.update(t, st, b)
    return b


def need_of(why):
    m = re.search(r"need (-?\d+)", why or "")
    return int(m.group(1)) if m else None


logs = []
t = tactician(logs)
st = scene(10)
b = tick(t, st)
L = b["sectors"]["left"]
check("1 default on: CMD5C_REACH_ON and CMD1R_ON", (CB.CMD5C_REACH_ON and RC.CMD1R_ON) if SWITCH else True)
check("2 the left sector has A1.2 and the two far line 2 units", {"A1.2", "A1.5", "A1.6"} <= set(L["own"]), L["own"])
check("3 a fight is on: A1.2 is in contact", L["contact"] == 1, L["contact"])
far = {f[0]: f for f in L["far"]}
check("4 A1.5 and A1.6 are far with weight 0 (450 m, 160 s at 2.8 m/s)",
      far.get("A1.5", [0, 0, 9])[2] == 0.0 and far.get("A1.6", [0, 0, 9])[2] == 0.0, L["far"])
check("5 reach_power is under own_power by the two far units", L["reach_power"] < L["own_power"] and
      abs((L["own_power"] - L["reach_power"]) - sum(t.power(st["by_id"][u]) for u in ("A1.5", "A1.6"))) <= 2,
      (L["own_power"], L["reach_power"]))
check("6 board ratio follows reach_power, own_power stays the plain sum (twai_cmdassign)",
      L["ratio"] == round(L["reach_power"] / L["enemy_power"], 2) and L["own_power"] > L["reach_power"], L)
ch = CB._choose(t, st, b, "left")
need_now = need_of(ch[1])
plain = round((L["enemy_power"] * CB.CMD5C_SAVE_R) - (L["own_power"] - 0))
reach = round((L["enemy_power"] * CB.CMD5C_SAVE_R) - (L["reach_power"] - 0))
check("7 need counts the reach power: the far units are no help (need as the reach formula, more than the plain one)",
      need_now is not None and abs(need_now - reach) <= abs(need_now - plain) and reach > plain, (ch, plain, reach))
check("8 the answer is the reserve (A1.7, A1.8 can come, the far line 2 cannot)", ch[0].startswith("commit reserve") and
      "A1.7" in ch[2], ch)
CB.CMD5C_REACH_ON = False
ch_off = CB._choose(t, st, b, "left")
CB.CMD5C_REACH_ON = SWITCH
n_off = need_of(ch_off[1])
check("9 with the switch off the old formula: need = enemy x 0.9 - plain own power", n_off is not None and abs(n_off - plain) <= 2,
      (ch_off, plain))
check("10 the plain need is smaller than the reach need by the weighted-out power", n_off is not None and need_now is not None
      and need_now - n_off >= 0.9 * sum(t.power(st["by_id"][u]) for u in ("A1.5", "A1.6")) - 3, (n_off, need_now))

# a unit counted in the offers keeps its weight: a far reserve unit at the same sector
b2 = tick(tactician([]), scene(10, {"A1.8": (-100, -300)}))
L2 = b2["sectors"]["left"]
f2 = {f[0]: f for f in L2["far"]}
check("11 a reserve unit 300 m behind the left unit has a weight between 0 and 1 (107 s ride)",
      "A1.8" in f2 and 0.0 < f2["A1.8"][2] < 1.0, L2["far"])
tt = tactician([])
ch2 = CB._choose(tt, scene(10, {"A1.8": (-100, -300)}), b2, "left")
check("12 _choose runs with a partly weighted offer, no error", isinstance(ch2, tuple) and len(ch2) == 3, ch2)

# the ratio readers: the class uses reach power
check("13 cls_stable of the left sector reads the reach power (weak: 3 enemies against A1.2 and the near units)",
      L["cls"] in ("weak", "even"), L["cls"])
b3 = tick(tactician([]), scene(10, {"A1.5": (-100, -40), "A1.6": (-110, -45)}))
L3 = b3["sectors"]["left"]
check("14 units behind the line at 60 to 70 m count fully: no far list, reach = plain", L3["far"] == [] and
      L3["reach_power"] == L3["own_power"], L3)
tt3 = tactician([])
n3 = need_of(CB._choose(tt3, scene(10, {"A1.5": (-100, -40), "A1.6": (-110, -45)}), b3, "left")[1])
CB.CMD5C_REACH_ON = False
n3_off = need_of(CB._choose(tt3, scene(10, {"A1.5": (-100, -40), "A1.6": (-110, -45)}), b3, "left")[1])
CB.CMD5C_REACH_ON = SWITCH
check("15 near line 2 units (offers of the sector): both formulas agree on the need", n3 is not None and n3 == n3_off, (n3, n3_off))

# no reach_power on the board (old board): the plain formula
b4 = copy.deepcopy(b)
for S in b4["sectors"].values():
    S.pop("reach_power", None)
    S.pop("far", None)
ch4 = CB._choose(t, st, b4, "left")
check("16 a board without reach_power (an older CMD1): the plain formula, no error", need_of(ch4[1]) is not None and
      abs(need_of(ch4[1]) - plain) <= 2, ch4)

# the full step
lg1, lg2 = [], []
res = {}
for flag in (True, False):
    CB.CMD5C_REACH_ON = flag
    lg = lg1 if flag else lg2
    tq = tactician(lg)
    for k in range(25):
        tq.step(scene(k))
    res[flag] = (copy.deepcopy(tq.last_groups), [x for x in lg if x.startswith("CMD5c")])
CB.CMD5C_REACH_ON = SWITCH
check("17 full Tactician.step on and off: no CMD5c error line", not any("rror" in x for x in res[True][1] + res[False][1]),
      (res[True][1][:2], res[False][1][:2]))
check("18 full step: the on run decides for left (a CMD5c line), the log names the need", any(x.startswith("CMD5c: left") for x in res[True][1]),
      res[True][1][:3])
res2 = {}
for flag in (True, False):
    CB.CMD5C_REACH_ON = flag
    tq = tactician([])
    for k in range(25):
        tq.step(scene(k, {"A1.5": (-100, -40), "A1.6": (-110, -45)}))
    res2[flag] = copy.deepcopy(tq.last_groups)
CB.CMD5C_REACH_ON = SWITCH
check("19 near line 2: the groups of the last tick are the same with the switch on and off", res2[True] == res2[False],
      (len(res2[True]), len(res2[False])))
check("20 full step: the on run's left line names the reserve (the far line 2 is no help)",
      any(x.startswith("CMD5c: left") and "reserve" in x for x in res[True][1]), res[True][1][:3])
CB.CMD5C_REACH_ON, RC.CMD1R_ON, H.CMD5A_ON, CA.CMD5B_ON, CB.CMD5C_ON, CL.CMD6A_ON = OLD
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
