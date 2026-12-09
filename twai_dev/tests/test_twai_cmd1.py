"""test_twai_cmd1.py - CMD1 (twai_command.py): sectors and formations on tac.board, measure only (Plan_CMD.md).
Synthetic scenes in metres, line faces +z from the anchor (0, 0), +x is the right. Direct calls of twai_command.update
for the board checks, full Tactician.step runs (switch off and on) for the proof that no group changes.
Start: python twai_dev\tests\test_twai_cmd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import sys
import types

import twai_command as CMD
import twai_enemyview as VI
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON_SAVE, T.H1_ON = T.H1_ON, False   # the stub below stands in for tac.h1
SAVE = CMD.CMD1_ON
CMD.CMD1_ON = True   # the regression may run this file with the switches off: pinned on, restored at the end
DEF_LOG = (CMD.CMD1_LOG_S, CMD.CMD1_FORM_LOG_S)
CMD.CMD1_LOG_S, CMD.CMD1_FORM_LOG_S = 15, 30   # the throttle scenes below are timed for 15 / 30 s
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "A1.4": "Gal_Axewarriors", "A1.5": "AOR_9_Campanian_Cav", "A1.6": "Rom_Equites", "A1.7": "GAR_Gre_Local_Archers",
         "A1.8": "Gal_Axewarriors", "E1.1": "Gre_Royal_Cav", "E1.2": "Gre_Bronze_Shield_Pike", "E1.3": "Syr_Greek_Levies",
         "E1.5": "Gal_Shortswordsmen", "E1.6": "Gre_Light_Cav"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left", "A1.6": "line2",
         "A1.7": "line2", "A1.8": "reserve"}
# line 1 spans x -60..60: centre band -40..40 (minimum half-width); E1.1 a free rider on the left, E1.2 in contact
# with A1.4 on the right, E1.6 in contact with A1.6 on the right, E1.5 routing on the left
POS = {"A1.1": (0, -80, 100), "A1.2": (-60, 0, 200), "A1.3": (0, 0, 200), "A1.4": (60, 0, 300),
       "A1.5": (-150, -20, 100), "A1.6": (150, -20, 100), "A1.7": (0, -40, 160), "A1.8": (0, -120, 300),
       "E1.1": (-150, 100, 100), "E1.2": (60, 20, 256), "E1.3": (0, 150, 300), "E1.5": (-60, 200, 300),
       "E1.6": (155, -10, 120)}


def unit(uid, x, z, men0, **kw):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men0,
         "routing": uid == "E1.5", "moving": False, "visible": True, "ammo": None, "general": uid in ("A1.1",),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None):
    kw = kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in (pos or POS).items()]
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
    t.init_men = {k: v[2] for k, v in POS.items()}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def cmd(logs):
    return [l for l in logs if l.startswith("CMD1")]


GROUPS = [{"name": "Hammer left", "units": ["A1.5"], "task": "attack", "target": "E1.1"},
          {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, 0]},
          {"name": "Line 2", "units": ["A1.5", "A1.6", "A1.7"], "task": "move", "to": [0, -40]}]

print("--- sectors")
logs = []
t = tactician(logs)
t.last_groups = GROUPS
b = CMD.update(t, scene(100, kw={"E1.3": {"visible": False}}))
S = (b or {}).get("sectors", {})
check("1 board on the tactician, sector split by lateral position (centre band from line 1)",
      getattr(t, "board", None) is b and b["tick"] == 100 and S.get("left", {}).get("own") == ["A1.2", "A1.5"] and
      S["centre"]["own"] == ["A1.1", "A1.3", "A1.7", "A1.8"] and S["right"]["own"] == ["A1.4", "A1.6"], S)
HID3 = (["E1.3"], ["E1.3"], 575) if not VI.VIS1_ON else ([], [], 0)   # VIS1: a never-seen hidden enemy is not counted
check("2 enemies in sectors, routing and hidden listed apart (hidden: counted without VIS1, unknown with it)",
      S["left"]["enemy"] == ["E1.1"] and S["left"]["routing"] == ["E1.5"] and S["right"]["enemy"] == ["E1.2", "E1.6"]
      and (S["centre"]["enemy"], S["centre"]["hidden"], S["centre"]["enemy_power"]) == HID3 and
      S["right"]["hidden"] == [], S)
# STR1b 09.12.: stats measure (owner): power is tac.power (stats x men), the old numbers were cost x share
SC0 = scene(100, kw={"E1.3": {"visible": False}})
pw = lambda ids: sum(t.power(SC0["by_id"][i]) for i in ids)  # noqa: E731
check("3 power and ratio (tac.power)", abs(S["right"]["own_power"] - pw(["A1.4", "A1.6"])) <= 1 and
      abs(S["right"]["enemy_power"] - pw(["E1.2", "E1.6"])) <= 1 and
      S["right"]["ratio"] == round(pw(["A1.4", "A1.6"]) / pw(["E1.2", "E1.6"]), 2), S["right"])
check("4 ratio classes and their edges (STR1b 09.12.: left 1.4 on stats, under the 1.5 edge)", S["left"]["cls"] == "even" and S["right"]["cls"] == "even" and
      S["right"]["cls_stable"] == "even" and CMD.ratio_class(0, 0) == "empty" and CMD.ratio_class(100, 0) == "empty"
      and CMD.ratio_class(0, 100) == "weak" and CMD.ratio_class(150, 100) == "strong" and
      CMD.ratio_class(67, 100) == "weak", S)
check("5 contact counted per sector", S["right"]["contact"] == 2 and S["left"]["contact"] == 0, S["right"])
fr = S["left"]["free_riders"]
check("6 free enemy rider with nearest own unit", fr == [{"id": "E1.1", "near": "A1.5", "dist": 120}] and
      S["right"]["free_riders"] == [], (fr, S["right"]["free_riders"]))

print("--- formations")
F = b["formations"]
check("7 cavalry: hammer role and any other own cavalry", F["cavalry"]["members"] == ["A1.5", "A1.6"], F["cavalry"])
check("8 general, line1, line2, missiles, reserve", F["general"]["members"] == ["A1.1"] and F["line1"]["members"] ==
      ["A1.2", "A1.3", "A1.4"] and F["missiles"]["members"] == ["A1.7"] and F["line2"]["members"] == [] and
      F["reserve"]["members"] == ["A1.8"], {k: v["members"] for k, v in F.items()})
m5 = F["cavalry"]["units"]["A1.5"]
check("9 owner and target from the previous groups (first group wins)", m5["owner"] == "hammer" and
      m5["target"] == "E1.1" and F["cavalry"]["units"]["A1.6"]["owner"] == "line", m5)
check("10 formation summary: sectors, contact, power", F["cavalry"]["sectors"] == ["left", "right"] and
      F["cavalry"]["contact"] == 1 and abs(F["cavalry"]["power"] - pw(["A1.5", "A1.6"])) <= 1 and m5["sector"] == "left", F["cavalry"])

print("--- log, hysteresis and losses")
first = cmd(logs)
check("11 first tick: 3 sector lines and one per non-empty formation", len(first) == 3 + 5 and
      first[0].startswith("CMD1: left own 2 (A1.2,A1.5)") and "free enemy riders E1.1 (A1.5 120 m)" in first[0], first)


def at(k, men4=291, men6=100):
    n = len(logs)
    CMD.update(t, scene(k, kw={"A1.4": {"men": men4}, "A1.6": {"men": men6}}))
    return cmd(logs[n:])


new = at(101)
check("12 no line within 15 s while nothing changes", new == [], new)
check("13 losses in the window", t.board["sectors"]["right"]["lost"] == 9, t.board["sectors"]["right"])
WEAK = 80   # STR1b 09.12.: stats measure (owner): A1.4 at 80 men puts right weak (0.63); 200 men stay even (0.77)
new = at(102, WEAK) + at(103, WEAK)
raw103, st103 = t.board["sectors"]["right"]["cls"], t.board["sectors"]["right"]["cls_stable"]
new += at(104)
check("14 hysteresis: a 2 s flip to weak gives no line and keeps cls_stable", new == [] and raw103 == "weak" and
      st103 == "even" and t.board["sectors"]["right"]["cls_stable"] == "even", (new, raw103, st103))
new = []
for k in range(105, 111):
    new += at(k, WEAK)
if VI.VIS1_ON:   # VIS1: E1.3, hidden at tick 100 and never seen before, appears at 101: the centre line is new
    new = [x for x in new if not x.startswith("CMD1: centre") or not x.endswith("(was empty)")]
check("15 hysteresis: weak held 5 s gives one line at once", len(new) == 1 and new[0].startswith("CMD1: right") and
      " weak, " in new[0] and new[0].endswith("(was even)") and t.board["sectors"]["right"]["cls_stable"] == "weak",
      new)
for k in range(111, 115):
    at(k, WEAK)
new115 = at(115, WEAK)
for k in range(116, 130):
    at(k, WEAK, 0 if k >= 116 else 100)
new130 = at(130, WEAK, 0)
check("16 sector lines every 15 s, formation lines every 30 s", len(new115) == 3 and len(new130) == 3 + 5 and
      all(" own " in l for l in new115), (new115, new130))
for k in range(131, 150):
    at(k, WEAK, 0)
lt = len(logs)
new = at(150, WEAK, 100) + at(151, WEAK, 100)
check("17 a membership change logs that formation at once", new == [l for l in cmd(logs[lt:])] and len(new) == 1 and
      new[0].startswith("CMD1: cavalry 2 [A1.5"), new)
for k in range(152, 190):
    at(k, WEAK, 100)
check("18 losses leave the 30 s window", t.board["sectors"]["right"]["lost"] == 0, t.board["sectors"]["right"])

print("--- gates, errors, extension points")
logs2 = []
t2 = tactician(logs2)
t2.battle = {"kind": "siege"}
r1 = CMD.update(t2, scene(100))
t3 = tactician(logs2)
t3.siege_def = lambda: True
r2 = CMD.update(t3, scene(100))
check("19 siege: nothing", r1 is None and r2 is None and not hasattr(t2, "board") and not hasattr(t3, "board") and
      not logs2, logs2)
CMD.CMD1_ON = False
t4 = tactician(logs2)
r3 = CMD.update(t4, scene(100))
CMD.CMD1_ON = True
check("20 switch off: nothing", r3 is None and "board" not in vars(t4) and "_cmd1" not in vars(t4) and not logs2)
logs5 = []
t5 = tactician(logs5)
bad = scene(100)
del bad["units"][0]["x"]
r4, r5 = CMD.update(t5, bad), CMD.update(t5, bad)
check("21 broken state: no raise, one error line", r4 is None and r5 is None and
      [l for l in logs5 if l.startswith("CMD1 error")] == logs5 and len(logs5) == 1, logs5)
seen = []
fake = types.ModuleType("twai_cmdgoal")
fake.update = lambda tac, st, board: seen.append(board["tick"])
sys.modules["twai_cmdgoal"] = fake
CMD._EXT.clear()
logs6 = []
t6 = tactician(logs6)
CMD.update(t6, scene(100))
ok1 = seen == [100] and not any("error" in l for l in logs6)
fake.update = lambda tac, st, board: 1 / 0
CMD.update(t6, scene(101))
check("22 extension point: twai_cmdgoal.update called, missing twai_cmdboard no error, an error in it logged",
      ok1 and any(l.startswith("CMD1 error") for l in logs6), (seen, logs6[-2:]))
del sys.modules["twai_cmdgoal"]
CMD._EXT.clear()

print("--- full Tactician.step: identical groups with the switch off and on")


def run(on, ticks=14):
    CMD.CMD1_ON = on
    lg = []
    tt = tactician(lg)
    out = []
    for k in range(ticks):
        pos = {u: (x, z - (12 * k if u[0] == "E" else 0), m) for u, (x, z, m) in POS.items()}   # the enemy closes in
        plan, abil = tt.step(scene(200 + k, pos))
        out.append((json.dumps(tt.last_groups, sort_keys=True, default=str), json.dumps(abil, default=str),
                    json.dumps(tt.roles, sort_keys=True), json.dumps(tt.assign, sort_keys=True, default=str),
                    json.dumps(tt.__dict__.get("arb"), sort_keys=True, default=str),
                    sorted(k for k in vars(tt) if k != "board" and not k.startswith("_cmd"))))
    CMD.CMD1_ON = True
    return tt, out, lg


t_off, out_off, lg_off = run(False)
t_on, out_on, lg_on = run(True)
check("23 identical groups, abilities, roles, assignments and claims every tick", out_off == out_on and
      bool(t_on.last_groups), [k for k in range(len(out_on)) if out_on[k] != out_off[k]])
check("24 the on-run built a board, the off-run did not", "board" not in vars(t_off) and
      sum(len(s["own"]) for s in t_on.board["sectors"].values()) >= 6 and not cmd(lg_off) and
      any(l.startswith("CMD1: ") for l in lg_on) and not any(l.startswith("CMD1 error") for l in lg_on),
      [l for l in lg_on if l.startswith("CMD1")][:3])

check("25 defaults: sector log every 30 s, formation log every 60 s, class hold 5 s",
      DEF_LOG == (30, 60) and CMD.CMD1_CLS_HOLD_S == 5, DEF_LOG)
CMD.CMD1_LOG_S, CMD.CMD1_FORM_LOG_S = DEF_LOG
CMD.CMD1_ON = SAVE
T.H1_ON = T.H1_ON_SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
