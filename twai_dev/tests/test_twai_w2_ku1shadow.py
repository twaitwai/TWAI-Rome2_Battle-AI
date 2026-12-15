"""test_twai_w2_ku1shadow.py - W2.1: KU1 shadow calls at CS1, CMD4, CMD4F, F3, SL, ALN1 (advance clamp), SEEK1, SPG1
(twai_cavsweep, twai_cmdcav, twai_cmdbait, twai_gangup, twai_sally, twai_alone, twai_seek, twai_spearsongen) and the
end-of-battle line "KU1 shadow total" (twai_judge.end_summary, called in twai_general2.Commander.close). Each module
runs one scene in which it decides: KU1 is made stricter or looser through twai_judge.T_GOAL so that it differs from
the module, the shadow line must appear, the module's answer must be the same with KU1_MODE off and shadow, and off
logs nothing. Synthetic scenes (frames of test_twai_cs1, cmd4, cmd4f, f3, aln1c, seek1, sn5b, spg1).
Start: python twai_dev\\tests\\test_twai_w2_ku1shadow.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_wingpic").REPLY1_PIC_ON = False   # REPLY1 fix 15.12. pin: the wing picture vetoes the F3 gang of the "strong general, short" scene before KU1 is asked (this test compares KU1 shadow calls)
import copy
import math
import os
import sys

import twai_scene as SC   # sets TWAI_GAME to a fresh temp folder before any runtime import
import twai_alone as AL
import twai_arbclaim as ACL
import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cmdbait as BT
import twai_cmdcav as C4
import twai_cmdgoal as CG
import twai_easykill as EK
import twai_gangup as GU
import twai_genradius as GR
import twai_judge as KU
import twai_sally as SL
import twai_seek as SK
import twai_spearsongen as SOG
import twai_tactics as T
import twai_enemyview as VI
import twai_general2 as G2
import twai_exec as X
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
UNITS = os.path.join(MOD_CODE, "twai_units.json")
DB = T.UnitDB(UNITS)
fails = []
N = [0]
T.H1_ON = False
EK.EK1_ON = False
V.VIL4G_ALN_ON = False
SOG.SPG1_ON = ACL.ARB1_ON = GR.GN2_ON = True
GR.GN2_MARGIN_M = 10.0
VI.VIS1_ON, SK.SEEK1_ON = True, True
CH.CH1_ON = CH.CH1B_ON = CS.CS1_ON = C4.CMD4_ON = True
CS.CS1B_ON = False
GU.T.F3_ON = True
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


class Stricter:
    """KU1 thresholds for every goal set to val while the block runs (a module go then differs when val is high)."""
    def __init__(self, val):
        self.val = val

    def __enter__(self):
        self.old = dict(KU.T_GOAL), KU.KU1_MODE
        for k in KU.T_GOAL:
            KU.T_GOAL[k] = self.val
        KU.KU1_MODE = "shadow"

    def __exit__(self, *a):
        KU.T_GOAL.clear()
        KU.T_GOAL.update(self.old[0])
        KU.KU1_MODE = self.old[1]


def lines(logs, who=None):
    return [x for x in logs if x.startswith("KU1 shadow:") and (who is None or (": %s " % who) in x)]


def trio(fn, who, hi=99.0, lo=0.05, key=None):
    """fn() -> (answer, logs, tac). Runs it with KU1 off, then shadow with T high (module go differs) and T low
    (module no differs). Returns (off, hi, lo): each (answer, KU1 lines of `who`, tac)."""
    out = []
    for mode, val in (("off", 1.0), ("shadow", hi), ("shadow", lo)):
        with Stricter(val):
            KU.KU1_MODE = mode
            ans, lg, tac = fn()
            out.append((ans, lines(lg, who), tac, lg))
    return out


def same(a, b):
    return json_s(a) == json_s(b)


def json_s(x):
    return repr(x)


# ================================================================ CS1 (twai_cavsweep, frame of test_twai_cs1)
TY1 = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
       "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
       "A1.6": ("Rom_Equites", "cav"), "E1.1": ("Rom_General", "cav"), "E1.3": ("Gre_Hoplites", "inf"),
       "E1.5": ("Rom_Equites", "cav")}
GP2 = __import__("twai_gangpower").GP2_ON
MEN1 = {"A1.1": 75 if GP2 else 40, "E1.1": 74 if GP2 else 40, "A1.2": 150, "A1.3": 150, "E1.3": 150}


def unit1(uid, x, z, men=None, **kw):
    typ, kind = TY1.get(uid, ("Rom_Equites", "cav"))
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or MEN1.get(uid, 100), "routing": False,
         "moving": False, "visible": True, "ammo": 100.0 if uid == "A1.5" else None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene1(tick, pos):
    us = [unit1(k, v[0], v[1]) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tac1(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right",
               "A1.6": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def mv1(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


G1 = [mv1("Hammer left waits", "A1.4", -120.0, 20.0), mv1("Hammer left waits A1.6", "A1.6", -150.0, 20.0),
      mv1("Cover MC1 back A1.5", "A1.5", 120.0, 20.0), mv1("General", "A1.1", 0.0, -70.0),
      {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]
LINE1 = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
B3 = dict(LINE1, **{"A1.4": (-120, 20), "A1.6": (-150, 20), "A1.5": (120, 20), "E1.1": (100, 300)})


def cs1_scene(pos=B3):
    logs = []
    t = tac1(logs)
    gs = copy.deepcopy(G1)
    CS.apply(t, scene1(100, pos), gs, t.foes(scene1(100, pos)))
    return [(g["name"], g.get("target"), g.get("task")) for g in gs], logs, t


print("--- 1. CS1: the sweep decides (mode A at 2.97, KU1 stricter), no sweep (KU1 looser)")
o, h, _l = trio(cs1_scene, "CS1")
check("CS1 sweep on: a shadow line 'KU1 would hold' appears with T 99 and the caller go", len(h[1]) == 1
      and "caller go (T 2.00)" in h[1][0] and "KU1 no" in h[1][0], h[1])
check("CS1: the answer (groups) is identical with KU1 off, shadow strict and shadow loose; off logs nothing",
      same(o[0], h[0]) and same(o[0], _l[0]) and not o[1], (o[0], h[0]))
weak = {k: v for k, v in B3.items() if k not in ("A1.4", "A1.6")}   # one missile rider only: no sweep
o2, h2, _l2 = trio(lambda: cs1_scene(dict(weak, **{"E1.5": (-100, 250), "E1.1": (100, 300)})), "CS1")
check("CS1 no sweep (ratio under 2.0): 'caller no (T 2.00)', KU1 loose says go, the answer is the same in every mode",
      not o2[1] and len(_l2[1]) >= 1 and "caller no (T 2.00)" in _l2[1][0] and "KU1 go" in _l2[1][0]
      and same(o2[0], h2[0]) and same(o2[0], _l2[0]), _l2[1])

# ================================================================ CMD4 (twai_cmdcav, frame of test_twai_cmd4)
print("--- 2. CMD4: the cavalry group acts")
TY4 = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf"),
       "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("AOR_9_Campanian_Cav", "cav"),
       "A1.7": ("Rom_Principes_Early_Allied", "inf"), "E1.1": ("Gre_Royal_Cav", "cav")}
GPM = __import__("twai_gangpower").GP2_ON
MEN4 = {"A1.1": 60, "A1.2": 150, "A1.3": 150, "A1.4": 100, "A1.5": 100, "A1.6": 100, "A1.7": 150,
        "E1.1": 118 if GPM else 50}


def unit4(uid, x, z, **kw):
    typ, kind = TY4[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN4[uid], "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid in ("A1.5", "A1.6") else None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene4(tick, pos):
    us = [unit4(k, v[0], v[1]) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tac4(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
               "A1.6": "hammer_left", "A1.7": "line2"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN4)
    return t


G4 = [mv1("Hammer left waits", "A1.4", -130.0, 100.0), mv1("Hammer left waits A1.5", "A1.5", -100.0, 100.0),
      mv1("Hammer left waits A1.6", "A1.6", -70.0, 100.0), mv1("General", "A1.1", 0.0, -70.0),
      {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}, {"name": "Line 2", "units": ["A1.7"], "task": "halt"}]
L4 = {"A1.1": (-60, 60), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.7": (0, -30)}
S4 = dict(L4, **{"A1.5": (-100, 80), "A1.6": (-70, 80), "E1.1": (-90, 230)})


def cmd4_scene(pos=S4, ticks=(100, 101)):
    logs = []
    t = tac4(logs)
    ans = []
    for k in ticks:
        st = scene4(k, pos)
        gs = [g for g in copy.deepcopy(G4) if all(u in st["by_id"] for u in g["units"])]
        C4.apply(t, st, gs, t.foes(st))
        ans.append([(g["name"], g.get("target"), g.get("task")) for g in gs])
    return ans, logs, t


o, h, _l = trio(cmd4_scene, "CMD4")
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0): the general's need is 1.5 now, the scene ratio 2.08 is over both
check("CMD4 start (gen mode, ratio over the general's need %.1f, owner 15.12.): shadow line with T 99 and the caller go "
      "at T %.2f" % (C4.CMD4_GEN_R, C4.CMD4_GEN_R),
      len(h[1]) >= 1 and "caller go (T %.2f)" % C4.CMD4_GEN_R in h[1][0] and "KU1 no" in h[1][0], h[1])
check("CMD4: the answer over two ticks is identical in every KU1 mode; off logs nothing",
      same(o[0], h[0]) and same(o[0], _l[0]) and not o[1], (o[0], h[0]))
no_gen = {k: v for k, v in S4.items() if k != "A1.1"}   # the riders alone stay under 1.5: no group
o2, h2, _l2 = trio(lambda: cmd4_scene(no_gen, (100,)), "CMD4")
check("CMD4 no group (riders alone under 1.5): KU1 loose would attack, 'caller no (T 1.50)', answer unchanged",
      len(_l2[1]) >= 1 and "caller no (T 1.50)" in _l2[1][0] and "KU1 go" in _l2[1][0] and same(o2[0], h2[0])
      and same(o2[0], _l2[0]), _l2[1])

# ================================================================ CMD4F (twai_cmdbait, frame of test_twai_cmd4f)
print("--- 3. CMD4F: the bait gate (rider superiority)")
TYF = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
       "A1.4": "Rom_Equites", "A1.5": "AOR_9_Campanian_Cav", "A1.6": "AOR_9_Campanian_Cav",
       "A1.7": "Rom_Principes_Early_Allied", "E1.2": "GAR_Gre_Armed_Citizens", "E1.3": "Gre_Hoplites",
       "E1.4": "Gre_Hoplites", "E1.5": "GAR_Gre_Armed_Citizens", "E1.8": "Gal_Medium_Cav", "E1.9": "Gal_Medium_Cav"}
ROLF = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
        "A1.6": "hammer_left", "A1.7": "line2"}
POSF = {"A1.1": (0, -70), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.7": (0, -30), "A1.4": (-140, 0), "A1.5": (-110, 0),
        "A1.6": (-80, 0), "E1.2": (-300, 320), "E1.3": (-220, 320), "E1.4": (-140, 320), "E1.5": (-60, 320)}
CAVF = ("A1.4", "A1.5", "A1.6", "E1.8", "E1.9")


class H1:
    def score(self, uid):
        return None
    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def unitf(uid, x, z, men=100):
    typ = TYF[uid]
    cav = uid in CAVF or uid == "A1.1" or typ.endswith("_Cav")
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if cav else "inf", "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": 100.0 if uid in ("A1.5", "A1.6") else None, "general": uid == "A1.1", "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def cmd4f_scene(extra=None, goal="attack"):
    """BT.task as the board calls it (formation_tasks hook): the cavalry formation's task for one state."""
    old = BT.CMD4F_ON
    BT.CMD4F_ON = True
    lg = []
    try:
        P = dict(POSF, **(extra or {}))
        by = {k: unitf(k, *v) for k, v in P.items()}
        st0 = {"tick": 300, "units": list(by.values()), "by_id": by}
        board0 = {"tick": 300, "sectors": {"left": {"enemy": [k for k in P if k[0] == "E"]}}, "formations": {}}
        F = {"members": ["A1.4", "A1.5", "A1.6"], "sectors": ["left"]}
        tb = T.Tactician(DB, log=lg.append)
        tb.anchor, tb.face = (0.0, 0.0), (0.0, 300.0)
        ans = [BT.task(tb, st0, board0, F, goal, "hammer left")]
    finally:
        BT.CMD4F_ON = old
    return ans, lg, tb


NS = {"E1.8": (300, 700), "E1.9": (340, 700)}
o, h, _l = trio(lambda: cmd4f_scene(NS), "CMD4F")
check("CMD4F gate no (two free enemy riders, superiority under 2.0): KU1 loose says go, 'caller no (T 2.00)'",
      len(_l[1]) >= 1 and "caller no (T 2.00)" in _l[1][0] and "KU1 go" in _l[1][0], _l[1])
check("CMD4F: the task is identical in every KU1 mode; off logs nothing",
      same(o[0], h[0]) and same(o[0], _l[0]) and not o[1] and o[0] == ["hammer left"], (o[0], h[0]))
o2, h2, _l2 = trio(lambda: cmd4f_scene({"E1.8": (300, 700, 20)}), "CMD4F")
check("CMD4F gate go (one enemy rider only, superiority over 2.0): shadow line, caller go, KU1 no at T 99; task unchanged",
      len(h2[1]) >= 1 and "caller go (T 2.00)" in h2[1][0] and "KU1 no" in h2[1][0] and same(o2[0], h2[0])
      and same(o2[0], _l2[0]), (h2[1], o2[0], h2[0]))

# ================================================================ F3 (twai_gangup, frame of test_twai_f3)
print("--- 4. F3: a gang forms")
SAM, GENT = ("MERC_Sam_Hired_Riders", "cav"), ("Rom_General", "cav")
TYG = {"A1.1": GENT, "A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Hastati_Early_Allied", "inf"),
       "A1.5": SAM, "A1.6": SAM, "E1.1": GENT, "E1.3": ("GAR_Gre_Armed_Citizens", "inf")}


def unitg(uid, x, z, men=100):
    t, kind = TYG[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


class H1G:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def update(self, tac, st):
        pass


def atk(uid, target):
    return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": target, "run": True,
            "on_target_lost": "nearest"}


def f3_scene(men_e=50):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.6": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1G()
    us = [unitg("A1.2", -100, 0), unitg("A1.3", -60, 0), unitg("A1.5", 150, 100), unitg("A1.6", 180, 110),
          unitg("E1.1", 200, 250, men_e), unitg("E1.3", -300, 400)]
    st = {"tick": 1, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    t.tick, t.notes = 1, {}
    gs = [atk("A1.5", "E1.3"), atk("A1.6", "E1.3")]
    GU.apply(t, st, gs, t.foes(st))
    return [(g["name"], g.get("target")) for g in gs], logs, t


o, h, _l = trio(f3_scene, "F3")
check("F3 gang forms on the uncovered general: shadow line, caller go (T 1.50), KU1 no at T 99",
      len(h[1]) >= 1 and "caller go (T 1.50)" in h[1][0] and "KU1 no" in h[1][0], h[1])
check("F3: groups identical in every mode, the gang is there; off logs nothing",
      same(o[0], h[0]) and same(o[0], _l[0]) and not o[1] and all(n.startswith("F3 gang") for n, _t in o[0]), o[0])
o2, h2, _l2 = trio(lambda: f3_scene(men_e=400), "F3")
check("F3 no gang (strong general, short): caller no, KU1 loose says go",
      len(_l2[1]) >= 1 and "caller no (T 1.50)" in _l2[1][0] and "KU1 go" in _l2[1][0] and same(o2[0], h2[0]), _l2[1])

# ================================================================ SPG1 (twai_spearsongen, frame of test_twai_spg1)
print("--- 5. SPG1: spears on his general")
TYS = {"A1.1": ("Rom_General", "cav"), "A1.4": ("Gre_Light_Cav", "cav"), "A1.11": ("Gal_Axewarriors", "inf"),
       "A1.12": ("Rom_Hastati_Early_Allied", "inf"), "A1.13": ("Rom_Hastati_Early_Allied", "inf"),
       "E1.1": ("Car_General", "cav"), "E1.4": ("Syr_Greek_Levies", "inf"), "E1.5": ("Gre_Light_Cav", "cav")}
BASE = {"A1.1": (-54, 456, 75), "A1.11": (-6, 490), "A1.12": (63, 506), "A1.13": (70, 440),
        "E1.1": (120, 482, 60), "E1.4": (130, 640, 200)}


def units_s(uid, x, z, men=150):
    typ, kind = TYS[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
            uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


class H1S:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


LINE2 = {"name": "Line 2", "units": ["A1.11", "A1.12", "A1.13"], "task": "move", "to": [20.0, 440.0], "shape": "line"}


def spg_scene(pos=BASE, ticks=range(0, 10)):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 300.0), (200.0, 500.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.4": "hammer_left", "A1.11": "line2", "A1.12": "line2", "A1.13": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1S()
    ans = []
    for k in ticks:
        us = [units_s(u, *v) for u, v in pos.items()]
        st = {"tick": k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        t.tick = k
        t.observe(st)
        gs = copy.deepcopy([LINE2])
        SOG.apply(t, st, gs, t.foes(st))
        ans.append(sorted((g["name"], g.get("target")) for g in gs))
    return ans, logs, t


o, h, _l = trio(spg_scene, "SPG1")
check("SPG1 spears go (value 1.7 over 1.5): shadow line, caller go (T 1.50), KU1 no at T 99",
      len(h[1]) >= 1 and "caller go (T 1.50)" in h[1][0] and "KU1 no" in h[1][0], h[1])
check("SPG1: the groups over ten ticks are identical in every mode, one spear group is sent; off logs nothing",
      same(o[0], h[0]) and same(o[0], _l[0]) and not o[1] and any("SPG1" in str(n) for n in o[0][-1]), o[0][-1])
weakpos = dict(BASE, **{"E1.1": (120, 482, 100), "E1.5": (125, 490, 60)})
o2, h2, _l2 = trio(lambda: spg_scene(weakpos, range(0, 9)), "SPG1")
check("SPG1 no spears (value 1.4 under 1.5): caller no (T 1.50), KU1 loose says go; answer unchanged",
      len(_l2[1]) >= 1 and "caller no (T 1.50)" in _l2[1][0] and "KU1 go" in _l2[1][0] and same(o2[0], h2[0]), _l2[1])

# ================================================================ ALN1 clamp (twai_alone, frame of test_twai_aln1c)
print("--- 6. ALN1: the advance clamp")
PIKE, SWORD = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen"


def unita(uid, typ, x, z, men=150):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


LINEA = [unita("A1.2", PIKE, -60, 0), unita("A1.3", PIKE, -30, 0), unita("A1.4", PIKE, 0, 0), unita("A1.6", PIKE, 30, 0)]
GA = [unita("A1.7", PIKE, -20, 290), unita("A1.8", PIKE, 0, 280), unita("A1.9", PIKE, 20, 295)]
HA = [unita("E1.1", SWORD, 0, 410, men=120), unita("E1.2", SWORD, 30, 420, men=120)]
OA = {"A1.7": ("attack", "E1.1", "melee"), "A1.8": ("move", -70.0, 300.0, "run", 0.0),
      "A1.9": ("move", 80.0, 310.0, "run", 0.0)}
GB = [unita("A1.7", PIKE, 0, 400), unita("A1.8", PIKE, -20, 280), unita("A1.9", PIKE, 20, 280)]


def aln_scene(gap, his, orders, on=True):
    units = LINEA + gap + his
    st = {"tick": 400, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle"}
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.phase, t.phase_since, t.plan = "hold", 0, {"intent": "x", "posture": "attack"}
    t.roles = {u["id"]: "line1" for u in units if u["side"] == "A"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in units}
    t.notes, t.tick = {}, 400
    ex = X.Executor()
    for uid in ("A1.7", "A1.8", "A1.9"):
        ex.mem[uid] = {"group": {"name": "VIL1 East gap %s attack" % uid, "task": "move"}, "home": None}
    old = AL.ALN1C_ON
    AL.ALN1C_ON = on
    try:
        out = AL.apply(t, ex, st, dict(orders))
    finally:
        AL.ALN1C_ON = old
    return out, logs, t


AL.ALN1_VIL_HOLD_ON = False
o, h, _l = trio(lambda: aln_scene(GA, HA, OA), "ALN1")
check("ALN1 advance free (value over 1.5): shadow line, caller go (T 1.50), KU1 no at T 99",
      len(h[1]) >= 1 and "caller go (T 1.50)" in h[1][0] and "KU1 no" in h[1][0], h[1])
check("ALN1: the orders are identical in every mode; off logs nothing", same(o[0], h[0]) and same(o[0], _l[0])
      and not o[1], (o[0], h[0]))
HB = [unita("E1.1", SWORD, 0, 520, men=300), unita("E1.2", SWORD, 30, 520, men=300)]
OB = {"A1.7": ("attack", "E1.1", "melee"), "A1.8": ("move", -70.0, 300.0, "run", 0.0),
      "A1.9": ("move", 80.0, 310.0, "run", 0.0)}
o2, h2, _l2 = trio(lambda: aln_scene(GB, HB, OB), "ALN1")
check("ALN1 clamp (far ahead of its gap into strong foot): caller no, KU1 loose says go; orders unchanged",
      len(_l2[1]) >= 1 and "caller no (T 1.50)" in _l2[1][0] and "KU1 go" in _l2[1][0] and same(o2[0], h2[0])
      and o2[0]["A1.7"][0] == "move", (_l2[1], o2[0]))

# ================================================================ SEEK1 (twai_seek, frame of test_twai_seek1)
print("--- 7. SEEK1: a single enemy found")
TYK = {"A1.1": "Rom_General", "A1.2": "Rom_Hastati", "A1.3": "Rom_Principes", "A1.4": "Rom_Velites",
       "A1.5": "Rom_Equites", "A1.6": "Rom_Equites", "A1.7": "Rom_Hastati", "A1.8": "Rom_Hastati",
       "E1.1": "Gre_Royal_Cav", "E1.2": "Syr_Greek_Levies", "E1.3": "GAR_Gre_Local_Archers", "E1.4": "Syr_Greek_Levies"}
MENK = {"A1.1": 100, "A1.2": 200, "A1.3": 200, "A1.4": 175, "A1.5": 100, "A1.6": 100, "A1.7": 200, "A1.8": 200,
        "E1.1": 100, "E1.2": 300, "E1.3": 175, "E1.4": 300}
POSK = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (0, -40), "A1.5": (-200, 0), "A1.6": (200, 0),
        "A1.7": (60, 0), "A1.8": (120, 0),
        "E1.1": (-300, 600), "E1.2": (100, 700), "E1.3": (300, 650), "E1.4": (0, 1000)}


def unitk(uid, x, z, **kw):
    typ = TYK[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MENK[uid],
         "routing": False, "moving": False, "visible": uid[0] == "A", "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scenek(tick, pos, kw=None):
    kw = kw or {}
    us = [unitk(k, v[0], v[1], **dict({"men": 0} if k == "E1.4" and k not in kw else {}, **kw.get(k, {})))
          for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def seek_scene(find="E1.3", fpos=(-200, 120), mine=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.7": "line1", "A1.8": "line1",
               "A1.4": "missile", "A1.5": "hammer", "A1.6": "hammer"}
    t.phase, t.phase_since = "advance", 0
    t.init_men = dict(MENK)
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    pos = dict(POSK, **(mine or {}))

    def run(st):
        groups = [{"name": "others", "units": [u["id"] for u in st["units"] if u["side"] == "A"], "task": "halt"}]
        SK.apply(t, st, groups, t.foes(st))
        return groups

    run(scenek(5, pos, {"E1.4": {"visible": True}}))
    for tick in range(10, 22):
        run(scenek(tick, pos))
    pos[find] = fpos
    g = run(scenek(30, pos, {find: {"visible": True}}))
    return sorted((x["name"], x.get("target"), x.get("task")) for x in g), logs, t


o, h, _l = trio(seek_scene, "SEEK1")
check("SEEK1 strike (power ratio over 1.5): shadow line, caller go (T 1.50), KU1 no at T 99",
      len(h[1]) >= 1 and "caller go (T 1.50)" in h[1][0] and "KU1 no" in h[1][0], h[1])
check("SEEK1: the groups are identical in every mode; off logs nothing; the strike happened",
      same(o[0], h[0]) and same(o[0], _l[0]) and not o[1] and any(x[0].startswith("SEEK1") and x[2] == "attack"
                                                                   for x in o[0]), o[0])
o2, h2, _l2 = trio(lambda: seek_scene("E1.1", (-600, 450), {"A1.5": (-600, 300)}), "SEEK1")
check("SEEK1 no strike (royal riders too strong): caller no, KU1 loose says go; groups unchanged",
      len(_l2[1]) >= 1 and "caller no (T 1.50)" in _l2[1][0] and "KU1 go" in _l2[1][0] and same(o2[0], h2[0])
      and same(o2[0], _l2[0]), (_l2[1], o2[0]))

print("--- 8. SL: the sortie ratio (frame of test_twai_sn5b, needs twai_karten)")
import twai_stadt as STD
KARTEN = __import__("twai_paths").data_path(__import__("twai_paths").game_dir(), "twai_karten")
SL_OK = os.path.isdir(KARTEN)
if SL_OK:
    T.SD.SD1_ON = False
    city = STD.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    CAV, HOP, HAS, ROY = "AOR_9_Campanian_Cav", "GAR_Gre_Garrisoned_Hoplites", "Rom_Hastati", "Gre_Royal_Cav"

    def un(uid, typ, x, z, men=150, kind="inf"):
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": 0.0,
                "general": uid in ("A1.1", "E1.1")}

    def sl_scene():
        U = [un("A1.1", ROY, 139, 36, 39, "cav"), un("A1.2", CAV, 139, 60, 100, "cav"),
             un("A1.3", CAV, 120, 60, 100, "cav"), un("A1.4", HOP, 100, 40), un("E1.1", ROY, 101, 360, 39, "cav"),
             un("E1.5", HAS, -300, -300, 200)]
        SL.SL_ON = True
        log = []
        td = T.Tactician(DB, log=log.append)
        td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
        td.city, td.city_ok, td.place_fn = city, True, city.place_of
        st = {"tick": 50, "phase": "battle", "units": [dict(u) for u in U], "buildings": {}, "vehicles": {},
              "caps": {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}}
        st["by_id"] = {u["id"]: u for u in st["units"]}
        td.step(st, {})
        return [(g["name"], g.get("task")) for g in td.last_groups], log, td

    o, h, _l = trio(sl_scene, "SL")
    check("SL sortie (general alone outside, ratio 2.0): shadow line, caller go, KU1 no at T 99; groups identical in "
          "every mode; off logs nothing; the sortie happened",
          len(h[1]) >= 1 and "caller go" in h[1][0] and "KU1 no" in h[1][0] and same(o[0], h[0]) and same(o[0], _l[0])
          and not o[1] and any(n.startswith("Sally") for n, _t in o[0]), (h[1], o[0]))
else:
    check("SL: no twai_karten here, the SL scene is skipped (as test_twai_sn5b)", True)

print("--- 9. end of battle line")
tk = T.Tactician(DB, log=lambda s: None)
tk.lines = []
tk.log = tk.lines.append
none_first = KU.end_summary(tk) is None and not tk.lines   # no shadow call yet: no line
KU.KU1_MODE = "shadow"
a1, e1 = unita("A1.7", PIKE, 0, 0), unita("E1.1", SWORD, 0, 50)
for now in range(10, 20):
    KU.shadow(tk, {"tick": now}, "CS1", a1, e1, "rider_rider", 1.4, False, 1.5)
    KU.shadow(tk, {"tick": now}, "F3", a1, e1, "line", 5.0, True, 1.5)
tk.lines.clear()
line = KU.end_summary(tk)
check("end_summary: no line without a call; then 'KU1 shadow total:' with calls/disagree per caller, sorted",
      none_first and line == ("KU1 shadow total: CS1 10 calls/10 disagree (KU1 would attack 10, would hold 0); "
               "F3 10 calls/0 disagree (KU1 would attack 0, would hold 0)") and tk.lines == [line], (line, tk.lines))
check("Commander.close calls end_summary next to PRO.summary", "end_summary(self.tac)" in open(
    os.path.join(MOD_CODE, "twai_general2.py"), encoding="utf-8").read())
check("W2.1 hooks never raise: a broken tactician stand-in changes nothing (CS1, CMD4F helpers)",
      CS._ku1(object(), {"tick": 1}, type("C", (), {"own": [], "free": []})(), None, 1.0, 1.0) is None
      and BT._ku1(object(), {"tick": 1}, [], 1.0, False, 2.0) is None)

n = N[0]
print("RESULT w2_ku1shadow: %s (%d checks, %d fails)" % ("OK" if not fails else "FAILED", n, len(fails)))
sys.exit(len(fails))
