"""test_twai_cmd1_reach_1512.py - CMD1 fix 15.12. (game test 20261215_083702, village battle): a sector's own power counts a
unit by its reach (twai_cmdreach, switch CMD1R_ON; one call in twai_command.build).
Case: "left own 18 ... 15488 vs 4 ... 1777 strong" while A1.2 stood held in melee for 150 s ("ARB3: A1.2 held in melee ...
no relief" 14 times, CMD2 "line2 relieve"): the strong units were columns 300 to 450 m away (A1.10 at (398, 12), A1.19 at
(453, 110)), the band sum counted them all. Now: in a sector with a fight every unit that is not in contact counts with
weight 1 up to 30 s ride time (CMD5_HARM_S), falling to 0 at 120 s (CMD3_HARM_CAP); the board keeps own_power (the plain
sum, read by twai_cmdassign and twai_cmdbig), adds reach_power and far, and ratio / cls follow reach_power.
Scene (numbers chosen, real unit types: Principes speed_run 2.8 m/s, Equites 7.0): line 1 A1.2 (left, -300, 0) in contact
with the axemen E1.2 and E1.3; line 2 foot A1.6 at 80 m, A1.7 at 250 m, A1.8 at 450 m from the fight (z 20); the rider A1.5 at 420 m.
Run the file with the argument "off": every guard fails with the switch off.
Start: python twai_dev\\tests\\test_twai_cmd1_reach_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_cmdreach as RC
import twai_command as CMD
import twai_tactics as T

SWITCH = "off" not in sys.argv[1:]
OLD = (RC.CMD1R_ON, CMD.CMD1_ON)
RC.CMD1R_ON = SWITCH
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


TYPES = {"A1.1": "Rom_General", "A1.2": "Gal_Axewarriors", "A1.3": "Gal_Axewarriors", "A1.4": "Gal_Axewarriors",
         "A1.5": "Rom_Equites", "A1.6": "Rom_Principes_Early_Allied", "A1.7": "Rom_Principes_Early_Allied",
         "A1.8": "Rom_Principes_Early_Allied", "E1.2": "Gal_Axewarriors", "E1.3": "Gal_Axewarriors"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left", "A1.6": "line2",
         "A1.7": "line2", "A1.8": "line2"}
POS = {"A1.1": (0, -100), "A1.2": (-300, 0), "A1.3": (0, 0), "A1.4": (300, 0), "A1.5": (-300, -400),
       "A1.6": (-300, -60), "A1.7": (-300, -230), "A1.8": (-300, -430), "E1.2": (-300, 20), "E1.3": (-290, 15)}


def unit(uid, x, z, men=100):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 180 if uid[0] == "E" else men, "routing": False,
            "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos=None):
    us = [unit(k, *v) for k, v in (pos or POS).items()]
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
    t.init_men = {k: 100 for k in POS}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def board_of(pos=None, ticks=1, logs=None):
    logs = [] if logs is None else logs
    t = tactician(logs)
    b = None
    for k in range(ticks):
        st = scene(k, pos)
        t.observe(st)
        b = CMD.build(t, st)
    return t, b, logs


t, b, _ = board_of()
L = b["sectors"]["left"]
check("1 defaults: CMD1R_ON on, 30 s = CMD5_HARM_S, 120 s = CMD3_HARM_CAP", (RC.CMD1R_ON and RC.REACH_FULL_S == 30.0 and
      RC.REACH_ZERO_S == 120) if SWITCH else True, (RC.REACH_FULL_S, RC.REACH_ZERO_S))
check("2 the board sector has own_power, reach_power and far", all(k in L for k in ("own_power", "reach_power", "far")), L.keys())
check("3 the left sector holds line 1 A1.2 and the three line 2 foot units", {"A1.2", "A1.6", "A1.7", "A1.8"} <= set(L["own"]), L["own"])
check("4 own_power stays the plain sum (read by twai_cmdassign and twai_cmdbig)",
      L["own_power"] == round(sum(t.power(u) for u in scene(0)["units"] if u["id"] in L["own"])), L["own_power"])
check("5 a fight is going on: the contact count is 1", L["contact"] == 1, L["contact"])
check("6 reach_power under own_power: the far units are cut", L["reach_power"] < L["own_power"], (L["reach_power"], L["own_power"]))
far = {f[0]: f for f in L["far"]}
check("7 A1.6 at 80 m (29 s) counts fully, A1.7 at 250 m (89 s) and A1.8 at 450 m (161 s) are named far",
      "A1.6" not in far and "A1.7" in far and "A1.8" in far, L["far"])
check("8 A1.7 weighs (120 - 89) / 90 = 0.34, A1.8 weighs 0 (beyond 120 s)",
      abs(far.get("A1.7", [0, 0, 9])[2] - 0.34) < 0.02 and far.get("A1.8", [0, 0, 9])[2] == 0.0, far)
check("9 the unit in contact (A1.2) is never far", "A1.2" not in far, far)
check("10 far is sorted by ride time, nearest first", [f[1] for f in L["far"]] == sorted(f[1] for f in L["far"]), L["far"])
want = sum(t.power(u) * (1.0 if u["id"] in ("A1.2", "A1.6") else far.get(u["id"], [0, 0, 1.0])[2])
           for u in scene(0)["units"] if u["id"] in L["own"])
check("11 reach_power = the weighted sum", abs(L["reach_power"] - want) <= 0.01 * want, (L["reach_power"], want))
check("12 ratio and cls follow reach_power", L["ratio"] == round(L["reach_power"] / L["enemy_power"], 2), (L["ratio"], L["enemy_power"]))
check("13 the class is lower than the plain sum would give (strong by band, local strength less)",
      CMD.ratio_class(L["reach_power"], L["enemy_power"]) == L["cls"] and
      (L["own_power"] / L["enemy_power"]) > (L["reach_power"] / L["enemy_power"]), L)
check("14 the sector log line names the far units", ", reach " in CMD.sector_line("left", L) and "A1.7" in CMD.sector_line("left", L),
      CMD.sector_line("left", L))
cen = b["sectors"]["centre"]
check("15 a sector without a fight counts every unit 1 (reach_power = own_power, no far)",
      cen["reach_power"] == cen["own_power"] and cen["far"] == [] and ", reach" not in CMD.sector_line("centre", cen), cen)

# before the first contact the approach is unchanged
t2, b2, _ = board_of({k: v for k, v in POS.items() if k not in ("E1.2", "E1.3")} | {"E1.2": (-300, 700), "E1.3": (-290, 700)})
L2 = b2["sectors"]["left"]
check("16 no fight in the sector (enemies 700 m away): nobody is far", L2["reach_power"] == L2["own_power"] and L2["far"] == [], L2)

# a rider counts by its own speed
t3, b3, _ = board_of()
check("17 the rider A1.5 at 420 m is 60 s away (7.0 m/s): partly counted, not in the foot cut", "A1.5" in {f[0] for f in
      b3["sectors"]["left"]["far"]} and abs({f[0]: f for f in b3["sectors"]["left"]["far"]}["A1.5"][1] - 60) <= 2,
      b3["sectors"]["left"]["far"])

# weight function and the missing speed
check("18 weight: 1 at 30 s, 0.5 at 75 s, 0 at 120 s, 1 without a speed", RC.weight(30) == 1.0 and abs(RC.weight(75) - 0.5) < 1e-9 and
      RC.weight(120) == 0.0 and RC.weight(None) == 1.0, (RC.weight(30), RC.weight(75), RC.weight(120)))


class Slow:
    db = type("D", (), {"get": staticmethod(lambda t: {})})()


check("19 a unit without a speed counts fully", RC.ride_s(Slow(), {"type": "x", "x": 0, "z": 0}, [(0, 100)]) is None)

# the full step
logs_on, logs_off = [], []
tt = tactician(logs_on)
for k in range(8):
    st = scene(k)
    tt.step(st)
check("20 the full Tactician.step runs, the board carries reach_power, no CMD1 error", "reach_power" in tt.board["sectors"]["left"] and
      not any("CMD1 error" in l or "error" in l.lower() and "CMD" in l for l in logs_on), [l for l in logs_on if "rror" in l][:2])
check("21 the sector line in the battle log names the reach", any(l.startswith("CMD1: left") and ", reach " in l for l in logs_on),
      [l for l in logs_on if l.startswith("CMD1: left")][:1])
# groups: with and without the switch the same (CMD1 only measures; the units far or near, no group changes)
res = {}
for flag in (True, False):
    RC.CMD1R_ON = flag
    lg = []
    tq = tactician(lg)
    for k in range(8):
        tq.step(scene(k))
    res[flag] = copy.deepcopy(tq.last_groups)
RC.CMD1R_ON = SWITCH
check("22 full-step guard: the groups of the tick are the same with the switch on and off", res[True] == res[False],
      (len(res[True]), len(res[False])))
RC.CMD1R_ON = False
t4, b4, _ = board_of()
check("23 switch off: reach_power = own_power, far empty, no suffix", b4["sectors"]["left"]["reach_power"] == b4["sectors"]["left"]["own_power"]
      and b4["sectors"]["left"]["far"] == [] and ", reach" not in CMD.sector_line("left", b4["sectors"]["left"]),
      b4["sectors"]["left"])
RC.CMD1R_ON = SWITCH
CMD.CMD1_ON = OLD[1]
RC.CMD1R_ON = OLD[0]
T.H1_ON = T.H1_ON_SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
