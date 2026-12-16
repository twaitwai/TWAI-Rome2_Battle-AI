"""test_twai_arb5_offers_1512.py - ARB5 fix 15.12.b (session 20261215_083702, village battle, 78 ARB5 decisions all
"CH1 wait v 0.00 wins over VIL1 v 0.00"): (a) the attack group CH1 replaced is offered to the resolver as a valued job on the
ticks of CH1's hold time (twai_arb5rider._harvest, ARB5R_HARVEST_ON), JOB_SRCS names the commander writers; (b) CH1's wait is a
veto with a value (twai_jobvalue.hold_value, ARB5R_HOLDVAL_ON): protected power plus the risk of the best job it blocks, so a
good job beats it and a marginal one does not; its break off stays safety.
Start: python twai_dev\\tests\\test_twai_arb5_offers_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_arb5rider as A5R
import twai_caution as CAU
import twai_cavhold as CH
import twai_jobvalue as JV
import twai_propose as PRO
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
T.H1_ON = False   # the stub below stands in for tac.h1
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False
CH.CH1_ON = CH.CH1B_ON = True
JV0, CAU0 = JV.value, CAU.weigh
SW0 = (PRO.ARB5_RIDER_ALL_ON, PRO.ARB5_MODE, A5R.ARB5R_HARVEST_ON, A5R.ARB5R_HOLDVAL_ON)
PRO.ARB5_MODE, PRO.ARB5_RIDER_ALL_ON = "live", True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


EQ, GEN = ("Rom_Equites", "cav"), ("Rom_General", "cav")
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A2.4": EQ, "A2.5": EQ, "A1.4": EQ, "A1.6": EQ,
         "E1.1": GEN, "E1.17": EQ, "E1.21": ("Gre_Hoplites", "inf")}
MEN = {"A1.1": 75, "A1.2": 150, "A2.4": 60, "A2.5": 60, "A1.4": 100, "A1.6": 100, "E1.1": 55, "E1.17": 100, "E1.21": 120}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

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
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A2.4": "hammer_right", "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


NEAR = (250.0, 215.0)


def scene(tick, over=None):
    pos = {"A1.1": (0, -70), "A1.2": (-60, 0), "A2.4": (250, 0), "A2.5": (270, 10), "A1.4": (-350, 0), "A1.6": (-380, 0),
           "E1.1": (250, 170), "E1.17": NEAR}
    pos.update(over or {})
    us = [unit(k, v[0], v[1]) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True}


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


def att(uid, tgt, name):
    return {"name": name % uid if "%s" in name else name, "units": [uid], "task": "attack", "target": tgt, "run": True,
            "on_target_lost": "nearest"}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


WAIT = CH.WAIT % "A2.4"


def job_tick(table, offers, fin=None, tick=900, t=None, weigh=True):
    """One resolver tick: today's final group of A2.4 (default CH1's wait), the offers [(src, group, how, tid, mates)];
    JV.value and the KU1 weigh are scripted: table[src] = (v, g, p, r), weigh a dict src -> bool or a bool."""
    t = t or tactician([])
    JV.value = lambda tac, st, uid, offer: table[offer["src"]]
    CAU.weigh = lambda tac, uid, cau, now, gl=None: ((weigh.get(cau.get("src"), True) if isinstance(weigh, dict)
                                                      else weigh), 1.0, "x")
    st = scene(tick)
    t.tick, t.notes = tick, {}
    gs = [copy.deepcopy(fin or mv(WAIT, "A2.4", 250.0, -40.0))]
    for src, g, how, tid, mates in offers:
        A5R.offer(t, "A2.4", src, g, how, tid, tick, mates)
    PRO.resolve(t, st, gs, t.foes(st))
    return holder(gs, "A2.4"), t


def restore():
    JV.value, CAU.weigh = JV0, CAU0


HAM = ("hammer", att("A2.4", "E1.17", "Hammer %s"), "hunt", "E1.17", ())
F3O = ("F3", att("A2.4", "E1.1", "F3 gang %s"), "gang", "E1.1", ())
W0 = (0.0, 0.0, 1.0, 0.0)   # CH1's wait before the veto: nothing protected

print("--- A. switches, table, the value")
check("A1 switches default ON, KEEP/HARVEST/HOLDVAL named", SW0[2] is True and SW0[3] is True
      and A5R.ARB5R_KEEP_ON is True)
check("A2 JOB_SRCS names the commander cavalry writers", {"GRP1", "CMD2", "HC1", "VIL3"} <= set(A5R.JOB_SRCS)
      and {"CH1", "F3", "CS1", "FE1", "HS1", "CMD4"} <= set(A5R.JOB_SRCS))
check("A3 hold_value adds the blocked job's risk to v and gain, chance and risk of the wait stay",
      JV.hold_value((2.0, 2.0, 1.0, 0.0), (50.0, 100.0, 0.6, 10.0)) == (12.0, 12.0, 1.0, 0.0))
check("A4 hold_value: a missing or broken blocked value changes nothing, never raises",
      JV.hold_value((2.0, 2.0, 1.0, 0.0), None) == (2.0, 2.0, 1.0, 0.0)
      and JV.hold_value((2.0, 2.0, 1.0, 0.0), (1.0,)) == (2.0, 2.0, 1.0, 0.0))

print("--- B. CH1's wait is a veto with a value (scripted values)")
g, t = job_tick({"CH1": W0, "hammer": (50.0, 100.0, 0.6, 10.0)}, [HAM])
check("B1 a good job (v 50 over the wait's 0 + R 10) beats the wait", g.get("target") == "E1.17", g)
g, t = job_tick({"CH1": W0, "hammer": (5.0, 20.0, 0.6, 10.0)}, [HAM])
check("B2 a marginal job (v 5, R 10) loses to the wait that carries R 10 (before the fix it won at v > 0)",
      g.get("name") == WAIT, g)
g, t = job_tick({"CH1": W0, "hammer": (-5.0, 5.0, 0.3, 30.0)}, [HAM])
check("B3 a bad job loses to the wait", g.get("name") == WAIT, g)
A5R.ARB5R_HOLDVAL_ON = False
g, t = job_tick({"CH1": W0, "hammer": (5.0, 20.0, 0.6, 10.0)}, [HAM])
check("B4 HOLDVAL off: the marginal job wins at v 5 over the wait's v 0 (the old value-0 winner)",
      g.get("target") == "E1.17", g)
A5R.ARB5R_HOLDVAL_ON = True
g, t = job_tick({"CH1": W0, "hammer": (40.0, 80.0, 0.6, 10.0), "F3": (30.0, 80.0, 0.5, 45.0)}, [HAM, F3O])
check("B5 the wait carries the risk of the BEST job (hammer R 10), not the largest risk (F3 R 45)",
      g.get("target") == "E1.17", g)
g, t = job_tick({"CH1": W0, "hammer": (20.0, 40.0, 0.6, 10.0), "F3": (30.0, 80.0, 0.5, 45.0)}, [HAM, F3O],
                weigh={"F3": False})
check("B6 a job KU1 refused (F3) neither wins nor adds its risk to the wait: the hammer (20 over 10) wins",
      g.get("target") == "E1.17", g)
g, t = job_tick({"CH1": W0, "hammer": (500.0, 600.0, 0.9, 10.0)}, [HAM], fin=mv("CH1 A2.4 breaks off", "A2.4", 250.0, -90.0))
check("B7 CH1's break off is safety: no offer takes the rider out of the melee break off, whatever it is worth",
      g.get("name") == "CH1 A2.4 breaks off", g)
A5R.ARB5R_HOLDVAL_ON = False
g, t = job_tick({"CH1": W0, "hammer": (500.0, 600.0, 0.9, 10.0)}, [HAM], fin=mv("CH1 A2.4 breaks off", "A2.4", 250.0, -90.0))
check("B8 HOLDVAL off: the break off competes as before (today's behaviour, the offer wins)",
      g.get("target") == "E1.17", g)
A5R.ARB5R_HOLDVAL_ON = True
restore()

print("--- C. the real values")
logs = []
t = tactician(logs)
A5R.offer(t, "A2.4", "hammer", att("A2.4", "E1.17", "Hammer %s"), "hunt", "E1.17", 800, ("A2.5",))
st = scene(800)
t.tick, t.notes = 800, {}
gs = [mv(WAIT, "A2.4", 250.0, -40.0)]
PRO.resolve(t, st, gs, t.foes(st))
ln = [l for l in logs if l.startswith("ARB5 rider: A2.4 ")]
vh = JV.value(t, st, "A2.4", {"src": "hammer", "job": "attack", "tid": "E1.17", "mates": ("A2.5",)})
check("C1 real values, the KU1 weigh refuses the ride: the wait wins at its own value, the refused job adds no risk to it",
      bool(ln) and ln[0].startswith("ARB5 rider: A2.4 CH1 wait v 0.00") and "weigh no" in ln[0] and vh[3] > 0.0, (ln, vh))
CAU.weigh = lambda tac, uid, cau, now, gl=None: (True, 1.0, "x")   # KU1 lets the ride pass: only the values decide
logs = []
t = tactician(logs)
A5R.offer(t, "A2.4", "hammer", att("A2.4", "E1.17", "Hammer %s"), "hunt", "E1.17", 801, ("A2.5",))
st = scene(801)
t.tick, t.notes = 801, {}
gs = [mv(WAIT, "A2.4", 250.0, -40.0)]
PRO.resolve(t, st, gs, t.foes(st))
ln = [l for l in logs if l.startswith("ARB5 rider: A2.4 ")]
vh = JV.value(t, st, "A2.4", {"src": "hammer", "job": "attack", "tid": "E1.17", "mates": ("A2.5",)})
if ln and " CH1 wait v " in ln[0]:
    ok = ("v %.2f (G %.2f" % (max(0.0, vh[3]) + 0.0, max(0.0, vh[3]))) in ln[0] or ("v %.2f" % max(0.0, vh[3])) in ln[0]
else:
    ok = bool(ln) and vh[0] > max(0.0, vh[3])
check("C2 KU1 passes: the wait's logged value is the job's risk (or the job was worth more and won)", ok, (ln, vh))
restore()

print("--- D. the harvest: the attack group CH1 replaced is an offer")
PRO.ARB5_RIDER_ALL_ON = True
CHW = mv(WAIT, "A2.4", 250.0, -40.0)


def harvest(was, new=CHW, rec=None, now=900, t=None):
    t = t or tactician([])
    st = scene(now)
    t.tick = now
    u = st["by_id"]["A2.4"]
    A5R.offer_ch1(t, st, u, was, new, {} if rec is None else rec, now)
    return ((PRO.registry(t).get("A2.4") or {}).get("job") or {}), t


reg, t = harvest(att("A2.4", "E1.17", "Hammer %s"))
r = reg.get("hammer") or {}
check("D1 no fresh ratio (CH1's hold continues): the hammer attack is a generalized offer, src hammer, kind hunt",
      r.get("rdr", {}).get("gen") and r["rdr"]["how"] == "hunt" and r["rdr"]["tid"] == "E1.17" and r["group"]["units"] == ["A2.4"], reg)
reg, t = harvest(att("A2.4", "E1.17", "Hammer %s"), rec={"arb5r": (1.3, None, 899)})
check("D2 a stale ratio (last tick's) is no fresh pair: harvest", (reg.get("hammer") or {}).get("rdr", {}).get("gen"), reg)
reg, t = harvest(att("A2.4", "E1.17", "Hammer %s"), rec={"arb5r": (1.3, None, 900)})
check("D3 a fresh ratio: the KU1 pair as before (hold and charge records, no generalized offer)",
      {r_["rdr"].get("side") for r_ in reg.values()} == {"hold", "charge"} and not any(
          r_["rdr"].get("gen") for r_ in reg.values()), reg)
t = tactician([])
A5R.offer(t, "A2.4", "hammer", att("A2.4", "E1.17", "Hammer %s"), "hunt", "E1.17", 900, ("A2.5",))
reg, t = harvest(att("A2.4", "E1.17", "Hammer %s"), t=t)
check("D4 the writer's own offer of this tick (with its mates) is not overwritten", reg["hammer"]["rdr"]["mates"] == ("A2.5",),
      reg)
reg, t = harvest(mv("Line A2.4", "A2.4", 0.0, 0.0))
check("D5 a move group is not harvested (its value is the power it protects, as the wait's)", not reg, reg)
reg, t = harvest(att("A2.4", "E1.17", "CH1 hunt %s"))
check("D6 a group CH1 owns itself is not offered against CH1", not reg, reg)
reg, t = harvest(att("A2.4", "E1.17", "Hammer %s"), new=mv("CH1 A2.4 breaks off", "A2.4", 1.0, 2.0))
check("D7 only CH1's wait is harvested, not its break off", not reg, reg)
A5R.ARB5R_HARVEST_ON = False
reg, t = harvest(att("A2.4", "E1.17", "Hammer %s"))
check("D8 HARVEST off: nothing", not reg, reg)
A5R.ARB5R_HARVEST_ON = True
PRO.ARB5_RIDER_ALL_ON = False
reg, t = harvest(att("A2.4", "E1.17", "Hammer %s"))
check("D9 the generalized owner off: nothing", not reg, reg)
PRO.ARB5_RIDER_ALL_ON = True

print("--- E. full step guard (real writers, hooks and CH1, Tactician.step, switches on and off)")
bad, offers = [], {}
for sw in (True, False):
    A5R.ARB5R_HARVEST_ON = A5R.ARB5R_HOLDVAL_ON = A5R.ARB5R_KEEP_ON = sw
    lg = []
    t = tactician(lg)
    for i in range(10):
        st = scene(1700 + i, {"E1.17": NEAR if i % 2 == 0 else (250.0, -120.0)})
        t.tick = 1700 + i
        try:
            t.observe(st)
            t.step(st)
        except Exception as ex:  # noqa: BLE001
            bad.append((sw, repr(ex)))
            break
    bad += [(sw, x) for x in lg if "ARB5 rider" in x and "error" in x.lower()]
    offers[sw] = A5R.summary(t).get("offer", 0)
check("E1 full step, 10 ticks, switches on and off: no exception, no ARB5 rider error line", not bad, bad[:3])
check("E2 the real writers' hooks offered with the switches on", offers[True] > 0, offers)

PRO.ARB5_RIDER_ALL_ON, PRO.ARB5_MODE, A5R.ARB5R_HARVEST_ON, A5R.ARB5R_HOLDVAL_ON = SW0
A5R.ARB5R_KEEP_ON = True
restore()
print("RESULT arb5_offers_1512: %s (%d checks)" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails)),
                                                   len(done)))
sys.exit(len(fails))
