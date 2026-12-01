"""test_twai_gh3.py - GH3 (game test 20261130_151845 battle 1, twai_genmass.py, switch GH3_ON): his group is his
general, his escort within DD2G_ESCORT_M and only his free riders that reach him by our contact; later riders count
only as help; the help test is measured at his position; each rider the help test drops is logged with its reason.
Scenes: battle 1 tick 300 (positions of the heights log, types of the briefing): his general E1.1 alone at
(-62, 359), his riders E1.5 and E1.6 365 and 387 m from him beside his foot line.
Start: python twai_dev\\tests\\test_twai_gh3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_detailstrike as DS
import twai_genmass as GM
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Gre_Royal_Cav", "A1.4": "Gre_Tarantine_Cav", "A1.5": "AOR_9_Campanian_Cav",
         "A1.2": "Gre_Bronze_Shield_Pike", "A1.3": "Gre_Hoplites", "A1.6": "Gre_Hoplites", "A1.7": "Rom_Hastati",
         "A1.8": "Rom_Hastati", "E1.1": "Rom_General", "E1.2": "Rom_Hastati", "E1.3": "Rom_Principes",
         "E1.4": "Rom_Hastati", "E1.5": "AOR_9_Campanian_Cav", "E1.6": "MERC_Sam_Hired_Riders", "E1.7": "Rom_Hastati",
         "E1.10": "AOR_9_Campanian_Cav", "A1.9": "MERC_Ind_Mercenary_Elephants",
         "A1.10": "AOR_10_Sicily_Lucanian_Light_Infantry"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line2", "A1.8": "line2",
         "A1.4": "hammer_left", "A1.5": "hammer_right", "A1.9": "hammer_left", "A1.10": "missile"}
B1 = {"A1.1": (151, 168), "A1.4": (68, -12), "A1.5": (-19, 167), "A1.2": (44, 65), "A1.3": (44, 90),
      "A1.6": (38, 101), "A1.7": (70, 110), "A1.8": (132, 96), "A1.9": (93, -43), "A1.10": (169, 114),
      "E1.1": (-62, 359), "E1.2": (-163, -50), "E1.3": (-176, -96), "E1.4": (-170, -127), "E1.5": (-189, 17),
      "E1.6": (-189, -7), "E1.7": (-170, -29)}
BACK = dict(B1, **{"E1.5": (-320, -120), "E1.6": (-320, -144)})   # his riders 545 m back behind his line
THREE = ["A1.1", "A1.4", "A1.5"]


def unit(uid, x, z):
    typ = TYPES[uid]
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ == "Rom_General" else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": d.get("men") or 100, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": uid.endswith("1.1"), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, *v) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (58.0, 144.0), (-170.0, -30.0)   # B1: TWAI attacks west
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}
    t.init_men = {}
    t.notes, t.tick = {}, 1
    return t, logs


GROUPS = [{"name": "Hammer left", "units": ["A1.4"], "task": "halt"},
          {"name": "Hammer right", "units": ["A1.5"], "task": "halt"},
          {"name": "General", "units": ["A1.1"], "task": "halt"},
          {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6"], "task": "halt"},
          {"name": "Line 2", "units": ["A1.7", "A1.8"], "task": "halt"},
          {"name": "Hammer elephant", "units": ["A1.9"], "task": "halt"},
          {"name": "Missiles", "units": ["A1.10"], "task": "halt"}]


def run(t, st):
    gs = copy.deepcopy(GROUPS)
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    t.tick, t.notes = st["tick"], {}
    GM.apply(t, st, gs, t.foes(st))
    return gs


def mass(gs):
    return next((g for g in gs if str(g.get("name") or "").startswith("GH2 mass")), None)


def fit(t, st, team_ids):
    """GM._fit on the scene: (result, drops)."""
    b = st["by_id"]
    his = [u for u in st["units"] if u["side"] == "E"]
    own = [u for u in st["units"] if u["side"] == "A"]
    team = [b[i] for i in team_ids]
    eta = {u["id"]: DS._eta(t, u, GM._p(b["E1.1"])) for u in team}
    drops = []
    return GM._fit(t, b["E1.1"], team, eta, his, own, drops), drops


print("--- 1. switch")
check("1a: GH3_ON on (with GH2_ON)", GM.GH3_ON is True and GM.GH2_ON is True)

print("--- 2. B1 tick 300 as in the game: his riders E1.5 and E1.6 reach him before the strike is over")
t, logs = tactician()
st = scene(300, B1)
gs = run(t, st)
drop = [x for x in logs if x.startswith("GH3: the mass on E1.1 drops A1.4")]
no = [x for x in logs if x.startswith("GH2: his general E1.1 not committed")]
check("2a: real help before contact plus fight: no mass (refused)", mass(gs) is None and len(no) == 1, logs)
check("2b: the help test drops A1.4 (contact 51 s) and logs it: his help E1.6 in 54 s before contact plus fight",
      len(drop) == 1 and "contact in 51 s" in drop[0] and "his help E1.6 in 54 s" in drop[0], logs)
b = st["by_id"]
check("2c: E1.5 (51 s) reaches him by our contact (51 s): a member; E1.6 (54 s) is no member, only help",
      [e["id"] for e in GM.group_of(t, b["E1.1"], [u for u in st["units"] if u["side"] == "E"],
                                    [u for u in st["units"] if u["side"] == "A"], 51.3)] == ["E1.1", "E1.5"])
GM.GH3_ON = False
t0, logs0 = tactician()
gs0 = run(t0, scene(300, B1))
GM.GH3_ON = True
check("2d: GH3 off (the game test): the old loop, ratio 0.35 under 1.5 with one rider",
      mass(gs0) is None and any("ratio 0.35 under 1.5 (1 riders)" in x for x in logs0), logs0)

print("--- 3. B1 with his riders back behind his line (545 m from him): 3 riders mass on the lone general")
t, logs = tactician()
st = scene(300, BACK)
gs = run(t, st)
g = mass(gs)
line = [x for x in logs if x.startswith("GH2: mass on his general E1.1 with A1.1, A1.4, A1.5")]
check("3a: group 'GH2 mass on E1.1' attacks E1.1 at a run with A1.1, A1.4, A1.5 (our general at 2.0)",
      g is not None and g["task"] == "attack" and g["target"] == "E1.1" and g["run"] and sorted(g["units"]) == THREE,
      (gs, logs))
check("3b: log: his group E1.1 alone, ratio over 2.0, his help E1.5 measured at his position",
      len(line) == 1 and "his group E1.1;" in line[0] and "ratio 2." in line[0] and "his help in 7" in line[0], logs)
res, drops = fit(t, st, THREE)
eh = DS._eta(t, st["by_id"]["E1.5"], GM._p(st["by_id"]["E1.1"]))
check("3c: _fit: help time = E1.5's arrival at E1.1's spot (%.1f s), not at a group centre; nothing dropped" % eh,
      res is not None and res[7] == "E1.5" and abs(res[6] - eh) < 1e-6 and drops == [] and len(res[0]) == 3, res)
gs1 = run(t, scene(303, BACK))
check("3d: next check (3 s later): the mass keeps all three", sorted((mass(gs1) or {}).get("units") or []) == THREE,
      logs[-2:])
gs2 = run(t, scene(318, BACK))
check("3e: after GH2_HOLD_S the mass still holds (no help in time)", sorted((mass(gs2) or {}).get("units") or [])
      == THREE and not any(x.startswith("GH2: the mass on E1.1 stops") for x in logs), logs[-2:])
NEAR = dict(BACK, **{"E1.6": (-120, 250)})   # his rider E1.6 comes: 124 m from him, help in 16 s
gs3 = run(t, scene(321, NEAR))
check("3f: real help comes (E1.6 124 m from him) after the hold: the mass stops ('his help')",
      mass(gs3) is None and any(x.startswith("GH2: the mass on E1.1 stops (his help in") for x in logs), logs[-2:])

print("--- 4. later riders count only as help")
MID = dict(BACK, **{"E1.5": (-200, -40)})   # E1.5 about 60 s from him: after our contact (51 s), inside the fight
t, logs = tactician()
st = scene(300, MID)
res, drops = fit(t, st, THREE)
GM.GH3_ON = False
res0, _d0 = fit(t, st, THREE)
GM.GH3_ON = True
check("4a: E1.5 after our contact: no member of his group (the ratio is against E1.1 alone)",
      res is not None and [e["id"] for e in res[3]] == ["E1.1"], res and res[3])
check("4b: ... but it is his help and the help test drops riders for it, each logged with its reason",
      len(drops) >= 1 and drops[0][0] == "A1.4" and "his help E1.5 in" in drops[0][1], drops)
check("4c: GH3 off: the same late rider was a member of his group (the low ratio loop)",
      res0 is not None and "E1.5" in [e["id"] for e in res0[3]], res0 and res0[3])
gs = run(t, st)
check("4d: the whole step refuses the mass (his help E1.5 before the strike is over) and logs the drops",
      mass(gs) is None and any(x.startswith("GH3: the mass on E1.1 drops") for x in logs)
      and any(x.startswith("GH2: his general E1.1 not committed") for x in logs), logs)

print("--- 5. escort within DD2G_ESCORT_M stays a member")
ESC = dict(BACK, **{"E1.10": (-40, 400)})   # a rider 46 m from him
t, logs = tactician()
st = scene(300, ESC)
res, drops = fit(t, st, THREE)
check("5a: his escort E1.10 (46 m) is a member of his group", res is not None
      and sorted(e["id"] for e in res[3]) == ["E1.1", "E1.10"], res and res[3])
eh = DS._eta(t, st["by_id"]["E1.5"], GM._p(st["by_id"]["E1.1"]))
check("5b: with the escort in the group the help time is still taken at his position (%.1f s), not the centre" % eh,
      res is not None and res[7] == "E1.5" and abs(res[6] - eh) < 1e-6, res)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
