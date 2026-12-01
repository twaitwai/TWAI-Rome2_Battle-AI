"""test_twai_arb1d.py - ARB1d: the F3 gang asks the claim registry before it takes or keeps a rider and writes its claim
(twai_gangup.py switch F3_ARB_ON, registry twai_arbclaim.py). Gang scenes of test_twai_f3.py (uncovered enemy general,
weak riders); claims of other modules are written by hand (GE1, MC1, H2, F5). Start: python twai_dev\\tests\\test_twai_arb1d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as ACL
import twai_gangup as GU
import twai_tactics as T
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # as test_twai_f3

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULT = GU.F3_ARB_ON
T.H1_ON, T.F3_ON = False, True
GU.F3_ARB_ON, ACL.ARB1_ON = True, True
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SAM, ALANI, GEN = ("MERC_Sam_Hired_Riders", "cav"), ("3c_Ala_Alani_Riders", "cav"), ("Rom_General", "cav")
LEG = ("Rom_Legionaries", "inf")
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": SAM, "A1.6": SAM, "A1.7": SAM, "A1.8": SAM,
         "E1.1": GEN, "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("GAR_Gre_Armed_Citizens", "inf")}


def unit(uid, x, z, men=100, typ=None, **kw):
    t, kind = typ or TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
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

    def update(self, tac, st):
        pass


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.6": "hammer_right",
               "A1.7": "hammer_right", "A1.8": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def atk(uid, target, name="Hammer"):
    return {"name": "%s %s" % (name, uid), "units": [uid], "task": "attack", "target": target, "run": True,
            "on_target_lost": "nearest"}


def run(t, tick, us, groups):
    st = scene(tick, us)
    t.tick, t.notes = tick, {}
    gs = copy.deepcopy(groups)
    GU.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}


own_foot = [unit("A1.2", -100, 0), unit("A1.3", -60, 0)]
far = unit("E1.3", -300, 400)
GEN_US = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.1", 200, 250, men=50), far]
RIDERS = [unit(x, 150 + 20 * k, 100, typ=ALANI) for k, x in enumerate(("A1.5", "A1.6", "A1.7"))]
# GP2: one Alani rider is worth 1.40 of 60 legionaries (alone enough); 160 men keep a gang of three (0.52 each)
WEAK_US = own_foot + RIDERS + [unit("E1.2", 200, 250, men=160 if GU.GP.GP2_ON else 60, typ=LEG), far]


def gang(t, tick, us, ids, extra=()):
    return run(t, tick, us, [atk(x, "E1.3") for x in ids] + list(extra))


def ganged(g, uid, eid="E1.1"):
    return str(g[uid]["name"]).startswith("F3 gang") and g[uid].get("target") in (eid, None)   # None: far side walk


def cl(t, uid):
    return ACL.claim_of(t, uid) or {}


check("switch F3_ARB_ON is on by default", DEFAULT is True)

# --- 1. claim written, refreshed, respected
logs = []
t = tactician(logs)
g = gang(t, 1, GEN_US, ["A1.5", "A1.6"])
c5, c6 = cl(t, "A1.5"), cl(t, "A1.6")
check("gang on the uncovered general forms as in test_twai_f3", ganged(g, "A1.5") and ganged(g, "A1.6"), g)
check("claims written: src F3, class shape, prio 50, why 'F3 gang E1.1'",
      all((c.get("src"), c.get("cls"), c.get("prio"), c.get("why")) == ("F3", "shape", 50, "F3 gang E1.1")
          for c in (c5, c6)), (c5, c6))
g = gang(t, 2, GEN_US, ["A1.5", "A1.6"])
check("kept gang: claims refreshed (seen 2, since 1)", ganged(g, "A1.5") and cl(t, "A1.5").get("seen") == 2
      and cl(t, "A1.5").get("since") == 1, cl(t, "A1.5"))
check("H2 or H2b (shape 50, RL2 asks as H2b) may not take a gang rider; GE1 (emergency) may",
      not ACL.may_take(t, "A1.6", "H2", 2) and not ACL.may_take(t, "A1.6", "H2b", 2) and ACL.may_take(t, "A1.6", "GE1", 2))
check("units outside the gang get no F3 claim", cl(t, "A1.2") == {} and cl(t, "A1.3") == {})

# --- 2. a higher or equal claim blocks a new gang rider
for src, prio in (("GE1", 90), ("MC1", 60), ("H2", 50)):
    t = tactician()
    ACL.write(t, "A1.6", src, "%s job" % src, 0)
    g = gang(t, 1, GEN_US, ["A1.5", "A1.6"])
    check("%s claim (%d) on A1.6: no gang (one free rider), the claim stays, no F3 claim" % (src, prio),
          not ganged(g, "A1.5") and not ganged(g, "A1.6") and not t._f3["gang"] and cl(t, "A1.6").get("src") == src
          and cl(t, "A1.5") == {}, (g, ACL.registry(t)))
t = tactician()
ACL.write(t, "A1.5", "MC1", "Cover MC1 A1.9", 0)
us3 = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("A1.7", 200, 100), unit("E1.1", 200, 250, men=50), far]
g = gang(t, 1, us3, ["A1.5", "A1.6", "A1.7"])
check("three riders, the nearest (A1.5) held by MC1: the gang on the general takes A1.6 and A1.7 only",
      not ganged(g, "A1.5") and ganged(g, "A1.6") and ganged(g, "A1.7") and cl(t, "A1.5").get("src") == "MC1", g)

# --- 3. a lower claim is overridden
t = tactician()
ACL.write(t, "A1.6", "F5", "F5 cycle", 0)
g = gang(t, 1, GEN_US, ["A1.5", "A1.6"])
check("F5 cycle claim (40) on A1.6: the gang takes it, claim now F3", ganged(g, "A1.6") and cl(t, "A1.6").get("src") == "F3",
      (g, cl(t, "A1.6")))

# --- 4. kept gang meets a higher claim
logs = []
t = tactician(logs)
gang(t, 1, GEN_US, ["A1.5", "A1.6"])
ACL.write(t, "A1.6", "GE1", "General GE1 help", 2)
g = gang(t, 2, GEN_US, ["A1.5", "A1.6"])
check("GE1 takes A1.6 mid-gang: the gang ends (log), A1.5's F3 claim released, GE1's claim stays",
      "E1.1" not in t._f3["gang"] and any("gang on E1.1 ends" in x for x in logs) and cl(t, "A1.5") == {}
      and cl(t, "A1.6").get("src") == "GE1", (logs, ACL.registry(t)))
check("refusal logged 'ARB1: A1.6 GE1 -> F3 refused'", any(x.startswith("ARB1: A1.6 GE1 -> F3 refused") for x in logs), logs)
t = tactician()
g = gang(t, 1, WEAK_US, ["A1.5", "A1.6", "A1.7"])
three = all(ganged(g, x, "E1.2") for x in ("A1.5", "A1.6", "A1.7"))
ACL.write(t, "A1.7", "GE1", "General GE1 help", 2)
g = gang(t, 2, WEAK_US, ["A1.5", "A1.6", "A1.7"])
check("gang of three, A1.7 taken by GE1: the other two stay (claims refreshed), A1.7 back to its group",
      three and ganged(g, "A1.5", "E1.2") and ganged(g, "A1.6", "E1.2") and g["A1.7"]["name"] == "Hammer A1.7"
      and cl(t, "A1.5").get("seen") == 2 and cl(t, "A1.7").get("src") == "GE1", (g, ACL.registry(t)))

# --- 5. claims released when the job ends
t = tactician()
gang(t, 1, GEN_US, ["A1.5", "A1.6"])
rout = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 180, 110), unit("E1.1", 200, 250, men=50, routing=True), far]
gang(t, 2, rout, ["A1.5", "A1.6"])
check("target routs: gang ends, both F3 claims released", cl(t, "A1.5") == {} and cl(t, "A1.6") == {}, ACL.registry(t))
t = tactician()
gang(t, 1, GEN_US, ["A1.5", "A1.6"])
run(t, 2, GEN_US, [atk("A1.5", "E1.3"), atk("A1.6", "E1.1", "Guard general")])
check("a member gets a new job (guard general): gang ends, F3 claims released",
      cl(t, "A1.5") == {} and cl(t, "A1.6") == {}, ACL.registry(t))

# --- 6. pursuit and the angle rule take nothing
t = tactician()
rt = own_foot + [unit("A1.5", 150, 100), unit("A1.6", 160, 100), unit("E1.2", 200, 200, routing=True), far]
run(t, 1, rt, [dict(atk("A1.5", "E1.2"), pursue=True), dict(atk("A1.6", "E1.2"), pursue=True)])
check("one pursuer per router: no claim written", ACL.registry(t) == {}, ACL.registry(t))


# --- 7. switch off, ARB1 off, siege, broken registry
def once(f3_on, arb_on, ge1=False, siege=False, broken=False):
    GU.F3_ARB_ON, ACL.ARB1_ON = f3_on, arb_on
    try:
        lg = []
        t = tactician(lg)
        if siege:
            t.siege_def = lambda: True
        if ge1:
            ACL.registry(t)["A1.6"] = {"src": "GE1", "cls": "emergency", "prio": 90, "why": "x", "since": 0,
                                      "until": 100, "seen": 0}
        if broken:
            t.arb = "broken"
        g1 = gang(t, 1, GEN_US, ["A1.5", "A1.6"])
        g2 = gang(t, 2, GEN_US, ["A1.5", "A1.6"])
        return (g1, g2), t.__dict__.get("arb"), [x for x in lg if x.startswith("F3")]
    finally:
        GU.F3_ARB_ON, ACL.ARB1_ON = True, True


on, off = once(True, True), once(False, True)
check("switch off: same groups and F3 log lines as on (no claim conflict), no claim written",
      on[0] == off[0] and on[2] == off[2] and not off[1], (on, off))
o = once(False, True, ge1=True)
check("switch off with a GE1 claim on A1.6: the gang forms as before, the GE1 claim untouched",
      ganged(o[0][0], "A1.6") and o[1]["A1.6"]["src"] == "GE1", o)
a = once(True, False, ge1=True)
s = once(True, True, ge1=True, siege=True)
check("ARB1_ON off or a siege: no gate (gang forms), no F3 claim written",
      ganged(a[0][0], "A1.6") and a[1]["A1.6"]["src"] == "GE1" and "A1.5" not in a[1]
      and ganged(s[0][0], "A1.6") and "A1.5" not in s[1], (a, s))
b = once(True, True, broken=True)
check("broken registry: the gang still forms, no raise, no F3 error line",
      ganged(b[0][0], "A1.5") and not any("error" in x for x in b[2]), b)

print("%d checks, %d failed%s" % (count[0], len(fails), (": " + "; ".join(fails)) if fails else ""))
raise SystemExit(len(fails))
