"""test_twai_ge4_runfar_1512.py - GE4 fix 15.12. (game test 20261215_083702, village battle): the general keeps up with
his group. A2.1 (mounted) walked from (965,478) to (322,340) at 1.5 m/s, 300 to 450 m behind his group, because the
slot group of Tactician.general_groups ran only with an enemy within 200 m ("run": near200) and twai_genpos changed
only "to". Fix: twai_genpos._run_far (switch GE4_RUN_FAR_ON): the slot group runs while the general is more than
GENERAL_BACK (70 m) from his slot point and walks again within GENERAL_GIVE_M (45 m): one hysteresis, no new number.
Two generals on one home (3 generals, 2 homes: twai_genhome._compute order[i % len(order)]) is intended: the home is
a group, the point follows it, both generals follow it.
All checks run the full Tactician.step (scenes of test_twai_ge4.py). The guards fail with GE4_RUN_FAR_ON False
(run the file with the argument "off": the guards flip).
Start: python twai_dev\\tests\\test_twai_ge4_runfar_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_exec as X
import twai_genhome as GH
import twai_genpos as GP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False
OLD = (GP.GE4_ON, GP.GE4_RUN_FAR_ON, GH.GE4_MULTI_ON)
GP.GE4_ON = GH.GE4_MULTI_ON = True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


GENS = ("A1.1", "A1.13", "A1.14")
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.13": ("Rom_General", "cav"), "A1.14": ("Rom_General", "cav"),
         "A1.6": ("Rom_Principes_Early_Allied", "inf"), "A1.2": ("Gal_Axewarriors", "inf"),
         "A1.10": ("Rom_Hastati_Early_Allied", "inf"), "A1.7": ("3c_Aux_Archers", "ranged"),
         "E1.4": ("Syr_Greek_Levies", "inf"), "E1.5": ("Gre_Light_Cav", "cav")}
BASE = {"A1.10": (-30, -100), "A1.2": (30, -100), "A1.6": (150, -200), "A1.7": (0, -130)}
FAR = {"E1.5": (300, 300), "E1.4": (0, 300)}   # in front, far, standing: no enemy within 200 m of the generals
ROLES = {"A1.10": "line1", "A1.2": "line1", "A1.6": "line2", "A1.7": "missile"}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid in GENS, "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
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


def tactician(logs, gens):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -150.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(ROLES, **{g: "general" for g in gens})
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def play(seq, gens=("A1.1",), switch=True, t=None, k0=0, logs=None):
    """The full Tactician.step over the scenes of seq ({uid: (x, z)} per tick); the final groups per tick."""
    GP.GE4_RUN_FAR_ON = switch and SWITCH
    logs = [] if logs is None else logs
    t = t or tactician(logs, gens)
    out = []
    for k, pos in enumerate(seq):
        t.step(scene(k0 + k, pos))
        out.append(copy.deepcopy(t.last_groups))
    return t, out, logs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None) or {}


def at(gid, x, z, **kw):
    p = dict(BASE, **FAR)
    p[gid] = (x, z)
    p.update(kw)
    return p


# ---- 1 to 8: one general
check("1 defaults: GE4_RUN_FAR_ON on, GE4_ON on", OLD[1] is True and OLD[0] is True)
_, r, lo = play([at("A1.1", 0, -600)] * 3)
g = holder(r[-1], "A1.1")
check("2 far (430 m from his slot, no enemy within 200 m): the slot group runs", g.get("run") is True, g)
check("3 the slot group still is the General move to the same place (only the gait changed)",
      g.get("name") == "General" and g.get("task") == "move" and g["to"] == [0.0, -170.0], g)
check("4 logged once: 'GE4: general A1.1 runs to his slot, 430 m away'",
      len([x for x in lo if "runs to his slot" in x]) == 1 and any("runs to his slot, 430 m" in x for x in lo), lo[:3])
_, r0, lo0 = play([at("A1.1", 0, -600)] * 3, switch=False)
check("5 switch off: walks as before (run False), no 'runs to his slot' line",
      holder(r0[-1], "A1.1").get("run") is False and not any("runs to his slot" in x for x in lo0), holder(r0[-1], "A1.1"))
_, r1, _lo = play([at("A1.1", 0, -190)] * 3)
check("6 near his slot (20 m): walks (run False)", holder(r1[-1], "A1.1").get("run") is False, holder(r1[-1], "A1.1"))
t, seq, lo2 = play([at("A1.1", 0, -600)] * 2 + [at("A1.1", 0, -240)] * 2 + [at("A1.1", 0, -185)] * 2
                   + [at("A1.1", 0, -240)] * 2)
runs = [holder(x, "A1.1").get("run") for x in seq]
check("7 hysteresis: far runs; 70 m away (not more than GENERAL_BACK) keeps the run; within 45 m walks; at 70 m again "
      "after the walk it stays a walk", runs == [True, True, True, True, False, False, False, False], runs)
check("8 the run line is said again only after a walk (once per far leg)",
      len([x for x in lo2 if "runs to his slot" in x]) == 1, [x for x in lo2 if "runs to his slot" in x])
_, r2, _lo = play([at("A1.1", 0, -600, **{"E1.4": (120, -450)})] * 3, switch=False)
check("9 an enemy within 200 m: the old run (near200) stays with the switch off",
      holder(r2[-1], "A1.1").get("run") is True, holder(r2[-1], "A1.1"))
_, r3, _lo = play([at("A1.1", 0, -190, **{"E1.4": (120, -300)})] * 3)
check("10 an enemy within 200 m near his slot: still a run (the old rule is only added to)",
      holder(r3[-1], "A1.1").get("run") is True, holder(r3[-1], "A1.1"))
t4_logs = []
t4 = tactician(t4_logs, ("A1.1",))
t4.hopeless = True
_, r4, _lo = play([at("A1.1", 0, -600)] * 3, t=t4)
check("11 the battle is lost (hopeless): GE4 does nothing, no forced run, no 'runs to his slot' line",
      not any("runs to his slot" in x for x in t4_logs) and holder(r4[-1], "A1.1").get("run") is not True,
      holder(r4[-1], "A1.1"))

# ---- 12 to 18: two and three generals, each behind his home group
two = lambda a, b: at("A1.1", *a, **{"A1.13": b})   # noqa: E731
_, r5, lo5 = play([two((0, -600), (100, -620))] * 3, gens=("A1.1", "A1.13"))
a, b = holder(r5[-1], "A1.1"), holder(r5[-1], "A1.13")
check("12 two generals far from their homes: both slot groups run, each to his own home point",
      a.get("run") is True and b.get("run") is True and a["to"] != b["to"], (a, b))
check("13 notes say 'behind his own group' and both runs are logged",
      len([x for x in lo5 if "runs to his slot" in x]) == 2, [x for x in lo5 if "GE4" in x][:5])
_, r6, _lo = play([two((0, -600), (100, -620))] * 3, gens=("A1.1", "A1.13"), switch=False)
check("14 two generals, switch off: both walk (as before)",
      holder(r6[-1], "A1.1").get("run") is False and holder(r6[-1], "A1.13").get("run") is False, r6[-1][:3])
_, r7, _lo = play([two((0, -190), (150, -620))] * 3, gens=("A1.1", "A1.13"))
check("15 one near his home walks, the other far runs (per general)",
      holder(r7[-1], "A1.1").get("run") is False and holder(r7[-1], "A1.13").get("run") is True,
      (holder(r7[-1], "A1.1"), holder(r7[-1], "A1.13")))
three = lambda: dict(at("A1.1", 0, -600), **{"A1.13": (100, -620), "A1.14": (-100, -640)})   # noqa: E731
t8, r8, lo8 = play([three()] * 3, gens=GENS)
homes = GH.assign(t8, scene(2, three()))
keys = sorted(h["key"] for h in homes.values())
check("16 3 generals on 2 homes: two share one home (twai_genhome, intended), all three are far and all three run",
      len(homes) == 3 and len(set(keys)) == 2 and all(holder(r8[-1], g).get("run") is True for g in GENS),
      (keys, [holder(r8[-1], g).get("run") for g in GENS]))
shared = [g for g in GENS if sum(1 for h in homes.values() if h["key"] == homes[g]["key"]) == 2]
check("17 the two generals of one home get the same home point",
      len(shared) == 2 and holder(r8[-1], shared[0])["to"] == holder(r8[-1], shared[1])["to"],
      [(g, holder(r8[-1], g).get("to")) for g in shared])
# the home group moves 200 m ahead: the general far behind it runs after it, he does not wait
pa = dict(three(), **{"A1.1": (0, -170), "A1.13": (100, -190), "A1.14": (-100, -190)})
pb = dict(pa, **{"A1.10": (-30, 100), "A1.2": (30, 100), "A1.6": (150, 0), "A1.7": (0, 70)})
_, r9, _lo = play([pa] * 3 + [pb] * 2, gens=GENS)
walk = [holder(x, "A1.1").get("run") for x in r9]
check("18 the home group (line 1) rides ahead 200 m: the general who stood at his slot walks while he is near, then runs "
      "after the group", walk[:3] == [False, False, False] and walk[-1] is True, walk)
check("19 the note of the slot group stays 'General behind ...' (the notes the arbiter and the log read)",
      str(t8.notes.get("A1.1", "")).startswith("General behind"), t8.notes.get("A1.1"))

# ---- 20: the executor really orders a run (Tactician.step AND Executor.step: the gait of the move order)
def gait_of(switch, gid="A1.1", pos=None):
    t, out, _lo = play([pos or at(gid, 0, -600)] * 3, switch=switch)
    st = scene(2, pos or at(gid, 0, -600))
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": copy.deepcopy(t.last_groups)}, st)
    o = ex.step(st).get(gid)
    return o[0], o[3] if o and o[0] == "move" else None


check("20 REPLAY (Tactician.step + Executor.step): the far general's order is a move at a run, a walk with the switch off",
      gait_of(True) == ("move", "run") and gait_of(False) == ("move", "walk") if SWITCH else gait_of(True)[1] == "walk",
      (gait_of(True), gait_of(False)))
GP.GE4_ON, GP.GE4_RUN_FAR_ON, GH.GE4_MULTI_ON = OLD
print("%d checks, %d failed" % (len(done), len(fails)))
sys.exit(len(fails))
