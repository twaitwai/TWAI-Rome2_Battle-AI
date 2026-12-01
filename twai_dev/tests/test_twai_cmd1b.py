"""test_twai_cmd1b.py - CMD1b: own board formations for elephants and chariots, missile riders stay in the cavalry
(owner 23.11., Plan_CMD.md 7a). twai_command.py switch CMD1B_ON, CMD2 (twai_cmdgoal) and CMD3 (twai_cmdboard) read the
new names. Synthetic scene, types from twai_units.json. Start: python twai_dev\\tests\\test_twai_cmd1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_cmdboard as CB
import twai_cmdgoal as CG
import twai_command as CMD
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (T.H1_ON, CMD.CMD1_ON, CMD.CMD1B_ON, CG.CMD2_ON, CB.CMD3_ON)
T.H1_ON = False   # the stub below stands in for tac.h1
CMD.CMD1_ON, CMD.CMD1B_ON, CG.CMD2_ON, CB.CMD3_ON = True, True, True, True   # pinned on, restored at the end
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# unit keys only as test data (the code reads the role from the json): elephants, chariot, javelin rider, horse archer
TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "A1.4": "Afr_War_Elephants", "A1.5": "Bri_Chariots", "A1.6": "3c_Rom_Armoured_Horse_Skirmishers",
         "A1.7": "3c_Rom_Horse_Archers", "A1.8": "Afr_War_Elephants", "A1.9": "GAR_Gre_Local_Archers",
         "E1.1": "Gre_Royal_Cav", "E1.2": "Gre_Bronze_Shield_Pike"}
# plan roles: one elephant in line 1, the other in the reserve, the chariot as left hammer, the javelin rider as missile
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left",
         "A1.6": "missile", "A1.8": "reserve", "A1.9": "line2"}
KIND = {"A1.4": "other", "A1.8": "cav"}   # the second elephant reported as kind cav (must still not be cavalry)
POS = {"A1.1": (0, -80, 100), "A1.2": (-60, 0, 200), "A1.3": (0, 0, 200), "A1.4": (60, 0, 20),
       "A1.5": (-150, -20, 60), "A1.6": (150, -20, 80), "A1.7": (-200, -20, 80), "A1.8": (0, -120, 20),
       "A1.9": (0, -40, 160), "E1.1": (-150, 100, 100), "E1.2": (60, 20, 256)}


def unit(uid, x, z, men0):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    kind = KIND.get(uid) or ("cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf")
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men0, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick):
    us = [unit(k, *v) for k, v in POS.items()]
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
    t.last_groups = [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, 0]}]
    return t


def run(on):
    CMD.CMD1B_ON = on
    logs = []
    t = tactician(logs)
    b = CMD.update(t, scene(100)) or {}
    CMD.CMD1B_ON = True
    return t, b, logs


def members(b, f):
    return sorted(((b.get("formations") or {}).get(f) or {}).get("members", []))


print("--- formations, switch on")
t, b, logs = run(True)
F = b.get("formations") or {}
check("1 elephant with a line 1 role is in elephants", "A1.4" in members(b, "elephants"), F.get("elephants"))
check("2 elephant reported as kind cav with a reserve role is in elephants, not cavalry or reserve",
      "A1.8" in members(b, "elephants") and "A1.8" not in members(b, "cavalry") + members(b, "reserve"))
check("3 chariot with a hammer role is in chariots", members(b, "chariots") == ["A1.5"], members(b, "chariots"))
check("4 javelin rider with a missile role is in cavalry", "A1.6" in members(b, "cavalry"), members(b, "cavalry"))
check("5 horse archer without a plan role is in cavalry", "A1.7" in members(b, "cavalry"), members(b, "cavalry"))
check("6 line 1 keeps only its foot", members(b, "line1") == ["A1.2", "A1.3"], members(b, "line1"))
check("7 missile foot still in missiles, general in general",
      members(b, "missiles") == ["A1.9"] and members(b, "general") == ["A1.1"], (members(b, "missiles"), members(b, "general")))
check("8 formation names in CMD1b order", tuple(F) == CMD.FORMATIONS_B, tuple(F))
allm = [u for f in F.values() for u in f["members"]]
check("9 every own unit in exactly one formation", sorted(allm) == sorted(k for k in POS if k[0] == "A"), sorted(allm))
e = (F.get("elephants") or {}).get("units", {}).get("A1.4") or {}
check("10 elephant member entry has sector, men and contact", e.get("sector") == "right" and e.get("men") == 20
      and e.get("contact") is True, e)
cl = [l for l in logs if l.startswith("CMD1:")]
check("11 formation log names elephants and chariots", any(l.startswith("CMD1: elephants 2 [") for l in cl)
      and any(l.startswith("CMD1: chariots 1 [A1.5") for l in cl), cl)

print("--- switch off")
t0, b0, logs0 = run(False)
check("12 switch off: the CMD1 formation names only", tuple(b0.get("formations") or {}) == CMD.FORMATIONS,
      tuple(b0.get("formations") or {}))
check("13 switch off: old grouping (elephant in line 1, kind cav elephant and chariot in cavalry)",
      "A1.4" in members(b0, "line1") and members(b0, "cavalry") == ["A1.5", "A1.6", "A1.7", "A1.8"],
      (members(b0, "line1"), members(b0, "cavalry")))
check("14 switch off: CMD2 goal has the CMD1 formation names only",
      tuple((b0.get("goal") or {}).get("formations") or {}) == CG.FORMATIONS, (b0.get("goal") or {}).get("formations"))

print("--- CMD2 and CMD3 with the new names")
g = b.get("goal") or {}
gf = g.get("formations") or {}
check("15 CMD2 attacking: elephants and chariots break the main sector",
      gf.get("elephants") == "break " + (g.get("main") or "centre") and gf.get("chariots") == gf.get("elephants"), gf)
fs = CG.formation_tasks(t, scene(100), b, "save the army", None)
check("16 CMD2 save the army: both fall back", fs.get("elephants") == "fall back" and fs.get("chariots") == "fall back", fs)
fh = CG.formation_tasks(t, scene(100), b, "hold", None)
check("17 CMD2 hold: elephants hold, chariots wait", fh.get("elephants") == "hold" and fh.get("chariots") == "wait", fh)
bx = dict(b)
bx["formations"] = dict(F, chariots={"members": [], "units": {}, "sectors": [], "contact": 0, "power": 0})
gx = dict(g, formations=dict(gf, chariots="none"))
line = CG.goal_line(gx)
check("18 CMD2 goal line names a large formation only with members", "elephants break" in line
      and "chariots" not in line and CG.formation_tasks(t, scene(100), bx, "attack", None)["chariots"] == "none", line)
check("19 CMD3 ran on the new board and nothing logged an error", isinstance(b.get("msgs"), dict)
      and not [l for l in logs + logs0 if "error" in l], [l for l in logs + logs0 if "error" in l])
check("20 switch default on", SAVE[2] is True)

T.H1_ON, CMD.CMD1_ON, CMD.CMD1B_ON, CG.CMD2_ON, CB.CMD3_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
