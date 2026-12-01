"""test_twai_meleecav.py - MCAV1: melee cavalry (json role melee_cav) stays in the melee, shock cavalry keeps its cycle
(twai_meleecav.py; hooks in twai_cavcycle._cav, twai_exec.Executor.attack_order, twai_streetcav._rider and
Tactician.step). Synthetic situations (positions in metres, types from twai_units.json). H1 is a stub (break scores
set by the test). Start: python twai_dev\\tests\\test_twai_meleecav.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_tactics as T
import twai_cavcycle as CC
import twai_exec as X
import twai_genplus as GNP
import twai_meleecav as MCV
import twai_strikecycle as CY

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False          # the stub below stands in for tac.h1
T.F5_ON = True
GNP.GN1_ON = False       # GN1's forecast is not under test here (as test_twai_cyc1.py)
MCV.MCAV1_ON = True      # the package under test (also when the regression runs with the switch off in the file)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("MERC_Sam_Hired_Riders", "cav"),
         "A1.6": ("AOR_44_Tarantine_Cav", "cav"), "A1.7": ("3c_Ala_Alani_Horsemen", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.4": ("Gre_Bronze_Shield_Pike", "inf"), "E1.6": ("GAR_Gre_Armed_Citizens", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None):
        self.scores = scores or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(scores=None, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.7": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores)
    return t


def attack(uid, target):
    return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": target, "run": True,
            "on_target_lost": "nearest"}


def run(t, tick, us, groups):
    """One F5 pass on a copy of groups; returns {unit id: group}."""
    st = scene(tick, us)
    t.notes = {}
    t.kick.clear()
    gs = copy.deepcopy(groups)
    CC.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}


def foot():
    return [unit("A1.2", 0, 0), unit("A1.3", 60, -30)]


def contact(uid, ticks, logs=None, scores=None, tgt="E1.2"):
    """uid in contact with tgt for the given ticks; returns (tactician, last groups)."""
    t = tactician(scores, logs)
    us = foot() + [unit(uid, 100, 20), unit(tgt, 100, 35)]
    g = None
    for k in ticks:
        g = run(t, k, us, [attack(uid, tgt)])
    return t, g


# --- 1. the predicate ------------------------------------------------------------------------------------------------
t = tactician()
check("stays(): melee_cav yes; shock_cav, missile_cav and the general no",
      MCV.stays(t, unit("A1.7", 0, 0)) and not MCV.stays(t, unit("A1.5", 0, 0))
      and not MCV.stays(t, unit("A1.6", 0, 0)) and not MCV.stays(t, unit("A1.1", 0, 0)))
st = scene(1, foot() + [unit("A1.5", 0, 0), unit("A1.7", 10, 0), unit("A1.1", 20, 0), unit("E1.2", 0, 200)])
MCV.publish(t, st)
check("publish(): st['mcav1'] holds only the own melee rider", st.get("mcav1") == {"A1.7"}, st.get("mcav1"))

# --- 2. F5: melee cavalry stays past F5_CONTACT_S, shock cavalry cycles --------------------------------------------
logs = []
t, g = contact("A1.7", range(0, 31), logs)
check("melee_cav 30 s in contact (F5_CONTACT_S %d): still attacks, no F5 out" % CC.F5_CONTACT_S,
      g["A1.7"]["task"] == "attack" and g["A1.7"]["target"] == "E1.2" and "A1.7" not in t._f5["out"], g["A1.7"])
check("melee_cav stays led by F5: the executor cycle is off for its group", g["A1.7"].get("cycle") is False, g["A1.7"])
said = [x for x in logs if x.startswith("MCAV1: A1.7 stays in the melee with E1.2")]
check("one log line 'MCAV1: A1.7 stays in the melee' per contact", len(said) == 1, said)
t, g = contact("A1.5", range(0, 16))
check("shock_cav after 15 s in contact: F5 out (cycle charge unchanged)",
      g["A1.5"]["name"] == "F5 out A1.5" and t._f5["out"]["A1.5"]["why"] == "time", g["A1.5"])

# --- 3. safety exits stay -------------------------------------------------------------------------------------------
t, g = contact("A1.7", range(0, 3), scores={})
t.h1.scores["A1.7"] = CC.F5_BREAK
g = run(t, 3, foot() + [unit("A1.7", 100, 20), unit("E1.2", 100, 35)], [attack("A1.7", "E1.2")])
check("melee_cav at break score %d: pulls out (break)" % CC.F5_BREAK,
      g["A1.7"]["name"] == "F5 out A1.7" and t._f5["out"]["A1.7"]["why"] == "break", g["A1.7"])
t = tactician()
us = foot() + [unit("A1.7", 100, 20), unit("E1.2", 100, 35), unit("E1.3", 100, 140)]
t.poshist["E1.3"] = [(4, 100.0, 166.0), (5, 100.0, 160.0), (8, 100.0, 148.0), (9, 100.0, 144.0), (10, 100.0, 140.0)]
for k in range(8, 11):
    g = run(t, k, us, [attack("A1.7", "E1.2")])
check("melee_cav: a closing enemy shock rider at 120 m pulls it out early behind the own foot (cav)",
      g["A1.7"]["name"] == "F5 out A1.7" and t._f5["out"]["A1.7"]["why"] == "cav", g["A1.7"])
t, g = contact("A1.7", range(0, 8), tgt="E1.4")
check("melee_cav on pikes: SP2's 5 s pull out stays (safety)",
      g["A1.7"]["name"] == "F5 out A1.7", g["A1.7"])


# --- 4. CYC1: no way back after a flank charge for melee cavalry --------------------------------------------------
def flank(uid):
    logs = []
    t = tactician(logs=logs)
    t.poshist[uid] = [(0, 170.0, 60.0), (1, 150.0, 50.0), (2, 130.0, 40.0), (3, 112.0, 30.0)]
    us = foot() + [unit(uid, 112, 30), unit("E1.6", 100, 35)]
    kicks = []
    for k in range(3, 23):
        g = run(t, k, us, [attack(uid, "E1.6")])
        kicks.append(uid in t.kick)
    return t, g, logs, kicks


t, g, logs, kicks = flank("A1.7")
check("melee_cav after a flank charge, 19 s in contact: no out move, no 2 s resend",
      g["A1.7"]["task"] == "attack" and not any(kicks) and "A1.7" not in t._f5["out"], (g["A1.7"], kicks))
check("melee_cav: no 'out the way it came' log line", not any("out the way it came" in x for x in logs), logs[-3:])
t, g, logs, kicks = flank("A1.5")
check("shock_cav after a flank charge: rides out the way it came (CYC1), resent every 2 s",
      g["A1.5"]["name"] == "F5 out A1.5" and any("A1.5 pulls out" in x and "out the way it came" in x for x in logs)
      and any(kicks), (g["A1.5"], logs[-3:]))


# --- 5. the executor's own cycle ----------------------------------------------------------------------------------
def ex_run(uid, mcav, spear=False, ticks=12):
    """Executor alone: uid in contact (15 m) with E1.2; returns the orders of uid per tick."""
    ex = X.Executor()
    us = [unit(uid, 0, 0), unit("E1.2", 0, 15, spear=spear)]
    ex.set_plan({"intent": "t", "groups": [attack(uid, "E1.2")]}, scene(0, us))
    out = []
    for k in range(1, ticks + 1):
        st = scene(k, [unit(uid, 0, 0), unit("E1.2", 0, 15, spear=spear)])
        if mcav is not None:
            st["mcav1"] = mcav
        out.append(ex.step(st).get(uid))
    return out


def pulls(orders):
    return any(o and o[0] == "move" for o in orders)


o_m = ex_run("A1.7", {"A1.7"})
check("executor: melee rider in st['mcav1'] stays in the melee for 12 s (no cycle pull back)", not pulls(o_m), o_m)
o_s = ex_run("A1.5", {"A1.7"})
check("executor: shock rider pulls back after CYCLE_MELEE %d s (cycle unchanged)" % X.CYCLE_MELEE, pulls(o_s), o_s)
o_p = ex_run("A1.7", {"A1.7"}, spear=True)
check("executor: melee rider on a spear target keeps SP2's 5 s cycle (safety)", pulls(o_p), o_p)
check("executor: no st['mcav1'] (no tactician step): the cycle as before", pulls(ex_run("A1.7", None)))

# --- 6. Tactician.step writes st['mcav1'] -------------------------------------------------------------------------
t = tactician()
st = scene(5, foot() + [unit("A1.7", 100, 20), unit("A1.5", 140, 20), unit("E1.2", 100, 300)])
try:
    t.step(st)
except Exception as e:  # noqa: BLE001
    print("  step raised %s: %s" % (type(e).__name__, e))
check("Tactician.step publishes st['mcav1'] (the executor hook's input)", st.get("mcav1") == {"A1.7"}, st.get("mcav1"))

# --- 7. switch off = as before ------------------------------------------------------------------------------------
MCV.MCAV1_ON = False
t, g = contact("A1.7", range(0, 16))
check("switch off: melee_cav pulls out after 15 s (old F5 cycle)",
      g["A1.7"]["name"] == "F5 out A1.7" and t._f5["out"]["A1.7"]["why"] == "time", g["A1.7"])
check("switch off: the executor cycles the melee rider, stays() False",
      pulls(ex_run("A1.7", {"A1.7"})) and not MCV.stays(tactician(), unit("A1.7", 0, 0)))
t, g, logs, kicks = flank("A1.7")
check("switch off: melee_cav rides out the way it came after a flank charge (CYC1)",
      any("A1.7 pulls out" in x and "out the way it came" in x for x in logs), logs[-3:])
MCV.MCAV1_ON = True
CY.CYC1_ON = True

print("RESULT: %s" % ("OK (all passed)" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
