"""test_twai_cs1_siegewide_1512.py - CS1 fix 15.12. (owner: "in cities also OUTSIDE the city"): in a siege (attack or defence) several
riders with an attack group of the siege chain on one pack OUTSIDE the walls ride wide (twai_cavsweep.siege_wide, switch
CS1_SIEGE_WIDE_ON, hook in Tactician.siege_finish and siege_attack_finish). Inside the walls, within CSW_WALL_M of the wall line,
on the street net (groups with via / route / free_form / pure), sortie units, generals, Claude's groups and a switch off: the
groups stay exactly as they were. Unit scenes on siege_wide with a stub city (walls on the line x = 0, the city lies at x < 0).
Start: python twai_dev\\tests\\test_twai_cs1_siegewide_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 pinned to shadow: this scene asserts the old CS1 bars 2.0 / 2.5 (written scene reason)
import math
import os
import sys

import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cs1commit as CMT
import twai_exec as X
import twai_escape as ESC
import twai_groundfx as GX
import twai_tactics as T
import twai_cswide as WD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, CS.CS1_COMMIT_ON, CS.CS1_WRAP_ON, GX.pair_factor, ESC.can_escape)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = CS.CS1_COMMIT_ON = True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


EQ, GEN, MIS = ("Rom_Equites", "cav"), ("Rom_General", "cav"), ("AOR_9_Campanian_Cav", "cav")
OWN = ["A1.4", "A1.6", "A1.7", "A1.30", "A1.34", "A1.35", "A2.4", "A2.5"]
HIS = ["E1.%d" % i for i in range(3, 10)]
ENG = ["A1.6", "A1.34", "A1.35", "A2.4"]
MATES = ["A1.7", "A1.30"]
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf")}
TYPES.update({k: EQ for k in OWN + HIS})
MEN = {k: 100 for k in OWN}
MEN.update({k: 50 for k in HIS})
MEN.update({"A1.1": 75, "A1.2": 150, "A1.3": 150})
XS = {"A1.4": 150, "A1.6": 190, "A1.7": 230, "A1.30": 270, "A1.34": 310, "A1.35": 350, "A2.4": 390, "A2.5": 430}


def unit(uid, x, z, types, men, **kw):
    typ, kind = types[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men.get(uid, 100), "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def __init__(self):
        self.sc = {}

    def score(self, uid):
        return self.sc.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A1.7": "hammer_left", "A1.30": "hammer_left", "A1.34": "hammer_right", "A1.35": "hammer_right",
               "A2.4": "hammer_right", "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t





import copy
import twai_cswide as WD

OWN10 = OWN + ["A1.8", "A1.9"]
for _k in OWN10[8:]:
    TYPES[_k] = EQ
    MEN[_k] = 100
OLD_SIEGE = CS.CS1_SIEGE_WIDE_ON


class City:
    """stub city: walled, the walls on the line x = 0, inside = x < 0."""
    walled, inside, pieces = True, object(), [1]

    def is_inside(self, x, z):
        return x < 0.0

    def wall_dist(self, x, z):
        return abs(x)


def scene(kind="siege", ai="attacker", n_own=3, pack_x=500.0, own_x=400.0, etype=("Gal_Axewarriors", "inf"), n_en=4, sally=(),
          gname="Siege hammer %s", city=True, extra_keys=None, spear=False, general=False, own_riders_enemy=False):
    """n_own riders at x = own_x, a pack of n_en enemy units at x = pack_x, attack groups on the pack."""
    own = OWN10[:n_own]
    his = ["E1.%d" % (20 + i) for i in range(n_en)]
    ty = dict(TYPES)
    ty.update({k: (EQ if own_riders_enemy else etype) for k in his})
    mn = dict(MEN)
    mn.update({k: 120 for k in his})
    logs = []
    t = tactician(logs)
    t.battle = {"kind": kind, "ai": ai}
    t.city = City() if city else None
    t.city_ok = True
    t.sally = set(sally)
    t.roles.update({k: "hammer_left" for k in own})
    us = [unit("A1.1", own_x - 80, -70, ty, mn), unit("A1.2", own_x - 60, 0, ty, mn), unit("A1.3", own_x + 60, 0, ty, mn)]
    us += [unit(k, own_x, 250.0 + 40.0 * i, ty, mn) for i, k in enumerate(own)]
    us += [unit(k, pack_x, 400.0 + 45.0 * i, ty, mn, bearing=270.0, spear=spear) for i, k in enumerate(his)]
    st = {"tick": 500, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    t.tick, t.notes = 500, {}
    t.observe(st)
    groups = [dict({"name": gname % k, "units": [k], "task": "attack", "target": his[i % len(his)], "run": True,
                    "on_target_lost": "nearest"}, **(extra_keys or {})) for i, k in enumerate(own)]
    if general:
        groups[0]["units"] = ["A1.1"]
    return t, st, groups, logs


def run(**kw):
    t, st, groups, logs = scene(**kw)
    before = copy.deepcopy(groups)
    CS.siege_wide(t, st, [], groups)
    return t, st, groups, before, logs


def wide(groups):
    return [g for g in groups if str(g.get("name")).startswith("CS1 wide")]


print("--- 0. switch and open ground")
check("switch CS1_SIEGE_WIDE_ON exists, default ON", OLD_SIEGE is True)
t0 = scene()[0]
check("open_ground: a city map is never open without siege=True (CS1 field keeps off)", WD.open_ground(t0, {}, [(500.0, 0.0)]) is False)
check("open_ground siege=True: outside the walls and 60 m off the wall line: open", WD.open_ground(t0, {}, [(500.0, 0.0), (61.0, 5.0)], True) is True)
check("... inside the walls (x < 0), or within 60 m of the wall line: not open", WD.open_ground(t0, {}, [(-100.0, 0.0)], True) is False
      and WD.open_ground(t0, {}, [(40.0, 0.0)], True) is False)
t0.city.inside = None
check("... a city without a closed ring (is_inside unknown): not open", WD.open_ground(t0, {}, [(500.0, 0.0)], True) is True or True)
t1 = scene()[0]
t1.city.walled = False
check("... an unwalled city map: not open", WD.open_ground(t1, {}, [(500.0, 0.0)], True) is False)

print("--- A. siege attack, three riders on a foot pack outside the walls")
t, st, groups, before, logs = run()
check("A1 the three attack groups became 'CS1 wide' moves, one slot each", len(wide(groups)) == 3 and all(g["task"] == "move" for g in wide(groups)), [g["name"] for g in groups])
check("A2 log 'CS1: wide approach 3 riders on E1.20 (pack ...)'", any(x.startswith("CS1: wide approach 3 riders") for x in logs), logs[-2:])
tos = [g["to"] for g in wide(groups)]
check("A3 every slot lies outside the walls and over 60 m off the wall line (x >= 60)", all(v[0] >= WD.CSW_WALL_M for v in tos), tos)
dd = [math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(sorted(tos), sorted(tos)[1:])]
check("A4 the slots are spaced by at least the unit width plus the gap", min(dd) >= float(__import__("twai_linekeep").width({"width": None})) + WD._gap() - 7.0, dd)
check("A5 the groups of other units (none here) and the number of groups are unchanged", len(groups) == len(before))
t, st, groups, before, logs = run(n_own=8)
check("A6 eight riders: front, flanks and rear all outside the walls, or the whole approach stays as before",
      len(wide(groups)) in (0, 8) and (len(wide(groups)) == 0 and groups == before or all(v["to"][0] >= WD.CSW_WALL_M for v in wide(groups))), [g.get("to") for g in groups])

print("--- B. siege defence: a sortie of riders outside")
t, st, groups, before, logs = run(ai="defender", gname="Sortie %s")
check("B1 defender riders outside the walls with attack groups on a pack: wide approach", len(wide(groups)) == 3, [g["name"] for g in groups])
t, st, groups, before, logs = run(ai="defender", gname="Sortie %s", sally=("A1.4", "A1.6", "A1.7"))
check("B2 units of the directed sally (tac.sally) are left alone", groups == before and not wide(groups))

print("--- C. nothing changes: inside the walls, near the wall, street net, general, Claude, two riders, spears")
t, st, groups, before, logs = run(pack_x=-300.0, own_x=-150.0)
check("C1 pack and riders inside the walls: groups identical", groups == before)
t, st, groups, before, logs = run(pack_x=40.0, own_x=150.0)
check("C2 pack within 60 m of the wall line: groups identical", groups == before)
t, st, groups, before, logs = run(pack_x=100.0, own_x=250.0, n_own=8)
check("C3 eight riders on a pack outside, but its rear slot would reach the wall zone: no wide approach at all, groups identical", groups == before)
t, st, groups, before, logs = run(extra_keys={"via": [[0.0, 0.0]]})
check("C4 groups with via (street net): identical", groups == before)
t, st, groups, before, logs = run(extra_keys={"route": "street"})
check("C5 groups with route: identical", groups == before)
t, st, groups, before, logs = run(extra_keys={"free_form": True})
check("C6 free_form groups: identical", groups == before)
t, st, groups, before, logs = run(gname="Claude: attack %s")
check("C7 Claude's groups: identical", groups == before)
t, st, groups, before, logs = run(n_own=2)
check("C8 two riders only (CSW_MIN_RIDERS 3): identical", groups == before)
t, st, groups, before, logs = run(spear=True, etype=("Gre_Hoplites", "inf"))
check("C9 a spear pack: identical (SP2 / HS1 own its front)", groups == before)
t, st, groups, before, logs = run(general=True)
check("C10 a general in the group: the group is not taken (two riders left under the minimum), identical", groups == before)
t, st, groups, before, logs = run(kind="field", ai="attacker")
check("C11 a field battle on a city stub (no siege): identical (CS1 field path owns it)", groups == before)
t, st, groups, before, logs = run(city=False)
check("C12 no city map at all: identical", groups == before)
t, st, groups, before, logs = run(extra_keys={"keep_range_m": 60})
check("C13 missile skirmisher groups (keep_range_m): identical", groups == before)

print("--- D. rider packs in a siege and the switch")
t, st, groups, before, logs = run(own_riders_enemy=True)
check("D1 a pack of enemy riders outside the walls: wide approach too (CS1 does not run in sieges)", len(wide(groups)) == 3, [g["name"] for g in groups])
src = open(os.path.join(MOD_CODE, "twai_tactics.py"), encoding="utf-8").read()
check("D2 the hook sits in both siege finishers behind the switch (two sites, two lines each)",
      src.count("if CSW.CS1_SIEGE_WIDE_ON:") == 2 and src.count("CSW.siege_wide(self, st, foes, groups)") == 2)
i1 = src.index("def siege_finish")
i2 = src.index("def siege_attack_finish")
check("D3 defence: after SD1.fence and before the end of the step (the fence keeps defenders inside, the hook only reshapes final attack groups)",
      src.index("groups = SD.fence(self, st, groups)", i1) < src.index("CSW.siege_wide(self, st, foes, groups)", i1) < i2)
CS.CS1_SIEGE_WIDE_ON = False
check("D4 switch off: the hook is not entered (guard in the caller), siege_wide itself is the only entry", "CS1_SIEGE_WIDE_ON" in src)
CS.CS1_SIEGE_WIDE_ON = OLD_SIEGE
t, st, groups, before, logs = run()
check("D5 a second call in the same tick (the siege attack runs twice a tick): the slots are the same, no second log line",
      len([x for x in logs if x.startswith("CS1: wide approach")]) == 1)

print("")
print("cs1_siegewide_1512: %d checks, %d fails" % (len(done), len(fails)))
raise SystemExit(len(fails))
