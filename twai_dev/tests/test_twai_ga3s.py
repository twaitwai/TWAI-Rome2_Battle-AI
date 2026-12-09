"""test_twai_ga3s.py - GA3s: the general steps up for rally and inspire in every battle kind (twai_genabil.py, switch
GA3S_ON). Owner 07.12.: "the general should ride briefly into reach of the units that need it (the ability does not
reach endlessly), and then go back". Checks: inspire step-up to a spot that covers the needy units, the GA3 inspire rule
(2+ units, one shaken or losing), safety refusal, the return after STEP_MAX_S and the cool-down, no step on an SU1g job,
a strike or an escape, the village and fort clamp (ring_keep), the hooks in village, fort and siege defence, a full
Tactician.step with the switch on and off. Start: python test_twai_ga3s.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_genabil as GA
# GA3 fix 09.12.: these checks test the GA3 rules, not the inspire reach: old 75 m and no target limit (see test_twai_ga3_fix.py)
GA.GA3_INSPIRE_RANGE_M = 75.0
GA.GA3_INSPIRE_TARGETS = {}
GA.GA3_INSPIRE_TARGETS_DEFAULT = 99
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
DEFAULT_ON = GA.GA3S_ON


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "E1.1": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Gre_Bronze_Shield_Pike", "inf")}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


POS = {"A1.1": (0, -140), "A1.2": (-20, -10), "A1.3": (25, -12), "E1.1": (-20, 25), "E1.2": (25, 23),
       "E1.3": (300, 300)}


def scene(tick, pos=POS):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


class FakeH1:
    def __init__(self, scores):
        self.s = scores

    def score(self, uid):
        return self.s.get(uid, 10)

    def level(self, uid):
        return 2


def tactician(logs, keys=("com_rally", "com_inspire_unit"), scores=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
    t.gabil.avail = {k: "test" for k in keys}
    t.gabil.known = True
    t.gabil.probe = set()
    t.h1 = FakeH1(scores if scores is not None else {"A1.2": 45, "A1.3": 10})   # A1.2 shaken, no rally (under 55)
    return t


def spot(t, tick=10, pos=POS, keep=None):
    st = scene(tick, pos)
    for u in st["units"]:
        t.init_men.setdefault(u["id"], 150)
    foes = [u for u in st["units"] if u["side"] == "E"]
    return t.gabil.step_spot(st["by_id"]["A1.1"], None, st, t, foes, keep), st, foes


GA.GA3S_ON = True
print("--- 1. inspire step-up")
logs = []
t = tactician(logs)
p, st, foes = spot(t)
R = t.gabil.reach("com_inspire_unit")
check("1a: two line units in melee out of reach, one shaken: he steps up", p is not None, p)
check("1b: the spot brings both units into inspire reach",
      p is not None and all(GA.dist(p, GA.pos(st["by_id"][k])) <= R for k in ("A1.2", "A1.3")), p)
check("1c: the spot is safe (no enemy within STEP_SAFE_M)",
      p is not None and all(GA.dist(p, GA.pos(e)) >= GA.STEP_SAFE_M for e in foes), p)
check("1d: one 'GA3s:' log line names the units", sum(1 for l in logs if l.startswith("GA3s:")) == 1, logs)
t2 = tactician([], keys=("com_inspire_unit",))
check("1e: inspire only (no rally key): still a step-up", spot(t2)[0] is not None)
t3 = tactician([], scores={"A1.2": 10, "A1.3": 10})
check("1f: nobody shaken or losing: no inspire step-up (GA3: sparingly)", spot(t3)[0] is None)
one = dict(POS, **{"E1.2": (300, 250)})
check("1g: only one unit in melee: no inspire step-up", spot(tactician([]), pos=one)[0] is None)
t4 = tactician([])
t4.gabil.ga3_cover["inspire"] = (5.0, {"A1.2"})
check("1h: an inspire still working (GA3_ACTIVE_S): no step-up", spot(t4)[0] is None)

print("--- 2. safety and the return")
near = dict(POS, **{"E1.3": (0, -75)})
check("2a: an enemy near every candidate spot: refused", spot(tactician([]), pos=near)[0] is None)
t = tactician([])
p1 = spot(t, 10)[0]
p2 = spot(t, 30)[0]
p3 = spot(t, 36)[0]
p4 = spot(t, 60)[0]
p5 = spot(t, 77)[0]
check("2b: the step holds within STEP_MAX_S, ends after it (back to his place) and pauses STEP_COOL_S",
      p1 is not None and p2 is not None and p3 is None and p4 is None and p5 is not None, (p1, p2, p3, p4, p5))
t = tactician([])
p1 = spot(t, 10)[0]
at = dict(POS, **{"A1.1": p1})
check("2c: arrived at the spot (all in reach): he holds it until the reflex inspires", spot(t, 12, pos=at)[0] == p1)
check("2d: already in reach without a running step: no step-up (the reflex fires from his place)",
      spot(tactician([]), pos=at)[0] is None)

print("--- 3. no step-up on another job")
for name, setup in (("SU1g cover job", lambda t: t.__dict__.__setitem__("su1", type("S", (), {"gen": {"su1g": True}})())),
                    ("general strike", lambda t: setattr(t, "gen_strike", ("E1.1", 5))),
                    ("escape leg", lambda t: setattr(t, "gen_esc", ((0, -150), 5, "E1.1")))):
    t = tactician([])
    setup(t)
    check("3: %s: no step-up" % name, spot(t)[0] is None)

print("--- 4. village, fort and siege clamp")
keep = GA.ring_keep((0.0, -140.0), [(0.0, -60.0), (40.0, -140.0)])   # nearest slot 40 m: ring 30 m
q = keep((0.0, -40.0))
check("4a: ring_keep pulls a far spot onto the inner ring (nearest slot - 10 m); slots inside the margin: None",
      q is not None and abs(GA.dist(q, (0.0, -140.0)) - 30.0) < 0.01
      and GA.ring_keep((0, 0), [(5.0, 0.0)])((1.0, 1.0)) is None, q)
check("4b: village: a clamped spot that loses the units' reach: no step-up", spot(tactician([]), keep=keep)[0] is None)
wide = GA.ring_keep((0.0, -60.0), [(0.0, 40.0)])
p = spot(tactician([]), keep=wide)[0]
check("4c: village: a spot inside the ring stays as it is", p is not None and GA.dist(p, (0.0, -60.0)) <= 90.0, p)
check("4d: fort/siege: a spot outside (`inside` False): no step-up",
      spot(tactician([]), keep=GA.ring_keep((0, 0), inside=lambda x, z: False))[0] is None)
srcs = {"twai_vildef": "GA.step_at(tac, st, g, foes, GA.ring_keep(m.plaza",
        "twai_fort": "GA.step_at(tac, st, u, foes, GA.ring_keep(m.plaza",
        "twai_tactics": "GA.step_at(self, st, u, foes, GA.ring_keep(self.city.plaza"}
check("4f: hooks in the village (VIL4h general), fort (FORT1 plaza) and siege defence (behind the fight)",
      all(v in inspect.getsource(__import__(k)) for k, v in srcs.items()))
st = scene(10)
GA.GA3S_ON = False
off = GA.step_at(tactician([]), st, st["by_id"]["A1.1"], [u for u in st["units"] if u["side"] == "E"])
GA.GA3S_ON = True
check("4g: step_at with the switch off or without GenAbil: None",
      off is None and GA.step_at(object(), st, st["by_id"]["A1.1"], []) is None)

print("--- 5. switch off and the full Tactician.step guard")
GA.GA3S_ON = False
check("5a: switch off: no inspire step-up (old rally-only step_spot)", spot(tactician([]))[0] is None)
res = {}
for on in (True, False):
    GA.GA3S_ON = on
    logs = []
    t = tactician(logs)
    t.h1 = None   # the real H1 (rebuilt by step) or none: the old waver rule
    err = None
    try:
        for k in range(0, 120):
            t.step(scene(k))
    except Exception as ex:  # noqa: BLE001
        err = repr(ex)
    res[on] = (err, [l for l in logs if "GA3s" in l])
check("5b: full Tactician.step, switch on and off: no error, no 'GA3s: step-up error'",
      res[True][0] is None and res[False][0] is None and not any("error" in l for l in res[True][1]), res)
check("5c: switch off: no GA3s log line", not res[False][1], res[False][1])
GA.GA3S_ON = DEFAULT_ON
check("5d: switch default on", DEFAULT_ON is True)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
