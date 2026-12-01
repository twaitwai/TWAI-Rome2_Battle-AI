"""test_twai_sr1.py - SR1: riders keep away from enemy spears (twai_spearring.py, hooks in twai_cavsweep, twai_cavcycle
and twai_cavspear). Frame of test_twai_cs1.py. Game test 20261122_231325 battle 1: CS1 sent A1.5 (ammunition 0) and the
wavering A1.4 (36/90) hunting E1.1 round the spears E1.2 / E1.3; E1.1 caught A1.5 with E1.3 30 to 40 m away, F5 held
them ("no back turned"), they left after SP2's 5 s and broke. Synthetic states: line at z 0, fwd +z, lat +x.
Start: python twai_dev/tests/test_twai_sr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_cavcycle as CC
import twai_cavhold as CH
import twai_cavspear as CSP
import twai_cavsweep as CS
import twai_genplus as GNP
import twai_spearring as SR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
count = [0]
T.H1_ON = False   # the stub below stands in for tac.h1


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.2 principes (own foot); A1.4, A1.6 Equites (shock_cav); A1.5 Campanian riders (missile_cav); E1.1 the enemy
# general; E1.3 hoplites (spears); E1.7 axes (no spears).
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Rom_Equites", "cav"),
         "E1.1": ("Rom_General", "cav"), "E1.3": ("Gre_Hoplites", "inf"), "E1.7": ("Gal_Axewarriors", "inf")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150, "E1.3": 150, "E1.7": 150}


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or MEN.get(uid, 100), "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, levels=None):
        self.levels = levels or {}

    def score(self, uid):
        return None

    def level(self, uid):
        return self.levels.get(uid)


def tactician(logs, levels=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right",
               "A1.6": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left waits", "A1.4", -120.0, 20.0), mv("Hammer left waits A1.6", "A1.6", -150.0, 20.0),
          mv("Cover MC1 back A1.5", "A1.5", 120.0, 20.0), mv("General", "A1.1", 0.0, -70.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]


def run(t, st, groups=None):
    gs = copy.deepcopy(GROUPS if groups is None else groups)
    CS.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def name(gs, uid):
    return holder(gs, uid).get("name")


LINE = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
B3 = dict(LINE, **{"A1.4": (-120, 20), "A1.6": (-150, 20), "A1.5": (120, 20), "E1.1": (100, 300)})
AM = {"A1.5": {"ammo": 100.0}}
OLD = (CS.CS1_ON, CS.CS1B_ON, CH.CH1_ON, CH.CH1B_ON, SR.SR1_ON, T.F5_ON)
CS.CS1_ON = CS.CS1B_ON = CH.CH1_ON = CH.CH1B_ON = SR.SR1_ON = T.F5_ON = True

print("--- 1. the 80 m ring round free spears (no hunt target inside it)")
lg = []
gs = run(tactician(lg), scene(100, dict(B3, **{"E1.3": (100, 370)}), **AM))
check("E1.1 70 m from free hoplites E1.3: no hunt, A1.4 rides ahead (spear cover E1.1)",
      name(gs, "A1.4") == "CS1 ahead A1.4" and holder(gs, "A1.5").get("task") == "move"
      and any("under spear cover: E1.1" in x for x in lg), (holder(gs, "A1.4"), lg[-3:]))
gs = run(tactician([]), scene(100, dict(B3, **{"E1.3": (100, 395)}), **AM))
check("E1.1 95 m from the spears (outside the ring): hunted", holder(gs, "A1.4").get("target") == "E1.1",
      holder(gs, "A1.4"))
SR.SR1_ON = False
gs = run(tactician([]), scene(100, dict(B3, **{"E1.3": (100, 370)}), **AM))
SR.SR1_ON = True
check("SR1 off: the old 40 m cover, E1.1 at 70 m is hunted", holder(gs, "A1.4").get("target") == "E1.1",
      holder(gs, "A1.4"))
gs = run(tactician([]), scene(100, dict(B3, **{"E1.3": (100, 370), "A1.6": (100, 355)}), **AM))
check("an own rider beside the spears does not pin them: E1.1 still covered", name(gs, "A1.4") == "CS1 ahead A1.4",
      holder(gs, "A1.4"))
gs = run(tactician([]), scene(100, dict(B3, **{"E1.3": (100, 370), "A1.2": (100, 345)}), **AM))
check("own foot binds the spears: E1.1 is prey again", holder(gs, "A1.4").get("target") == "E1.1", holder(gs, "A1.4"))

print("--- 2. no hunt path through the spear ring (50 m corridor)")
lp = []
gs = run(tactician(lp), scene(100, dict(B3, **{"E1.3": (-10, 160)}), **AM))
check("free spears on the straight way (A1.4, A1.6): ahead; A1.5 with a clear way skirmishes E1.1",
      name(gs, "A1.4") == "CS1 ahead A1.4" and name(gs, "A1.6") == "CS1 ahead A1.6"
      and holder(gs, "A1.5").get("target") == "E1.1", [holder(gs, u).get("name") for u in ("A1.4", "A1.5", "A1.6")])
gs = run(tactician([]), scene(100, dict(B3, **{"E1.3": (-120, -25)}), **AM))
check("spears behind the rider (it rides away from them) do not block", holder(gs, "A1.4").get("target") == "E1.1",
      holder(gs, "A1.4"))

print("--- 3. no hunter: wavering, under half its men, no ammunition, Claude's recover lock")
lb = []
tb = tactician(lb, levels={"A1.4": 4})
tb.init_men["A1.4"] = 90
gs = run(tb, scene(100, dict(B3, **{"E1.3": (100, 360)}), **{"A1.4": {"men": 36}, "A1.5": {"ammo": 0.0}}))
check("battle 1: wavering A1.4 (36/90) and A1.5 (ammo 0) get no CS1 group, A1.6 only rides ahead (ring)",
      name(gs, "A1.4") == "Hammer left waits" and name(gs, "A1.5") == "Cover MC1 back A1.5"
      and name(gs, "A1.6") == "CS1 ahead A1.6", [name(gs, u) for u in ("A1.4", "A1.5", "A1.6")])
check("log: A1.5 no hunter (missile cavalry without ammunition), A1.4 wavering",
      "SR1: A1.5 is no CS1 hunter (missile cavalry without ammunition)" in lb
      and "SR1: A1.4 is no CS1 hunter (wavering (H1 level 4))" in lb, [x for x in lb if x.startswith("SR1")])
lm = []
tm = tactician(lm)
tm.init_men["A1.4"] = 90
gs = run(tm, scene(100, B3, **dict(AM, **{"A1.4": {"men": 40}})))
check("under half its men (40/90), not wavering: no hunter", name(gs, "A1.4") == "Hammer left waits"
      and "SR1: A1.4 is no CS1 hunter (40/90 men)" in lm and holder(gs, "A1.6").get("target") == "E1.1",
      [x for x in lm if x.startswith("SR1")])
lr = []
tr = tactician(lr)
tr.directives["A1.4"] = ({"unit": "A1.4", "action": "move", "x": -120.0, "z": -100.0, "seconds": 60}, 160, 100)
run(tr, scene(100, B3, **AM))
g160 = run(tr, scene(160, B3, **AM))
tr.directives.pop("A1.4")
g215 = run(tr, scene(215, B3, **AM))
check("Claude's pull back: no hunt while it runs and 55 s after it ended",
      name(g160, "A1.4") == "Hammer left waits" and name(g215, "A1.4") == "Hammer left waits"
      and any(x.startswith("SR1: A1.4 pulls back by Claude's directive") for x in lr), [x for x in lr if "SR1" in x])
g221 = run(tr, scene(221, B3, **AM))
check("61 s after the pull back ended: A1.4 hunts again", holder(g221, "A1.4").get("target") == "E1.1",
      holder(g221, "A1.4"))
tf = tactician([])
tf.directives["A1.4"] = ({"unit": "A1.4", "action": "move", "x": 90.0, "z": 280.0, "seconds": 60}, 160, 100)
gs = run(tf, scene(100, B3, **AM))
check("a Claude move towards the enemy is no pull back: no lock", holder(gs, "A1.4").get("target") == "E1.1"
      and not SR.locked(tf, "A1.4", 100), holder(gs, "A1.4"))

print("--- 4. ahead points keep 100 m from enemy foot")
lv = []
tv = tactician(lv)
run(tv, scene(100, B3, **AM))
gs = run(tv, scene(101, dict(B3, **{"E1.7": (100, 120)}), **dict(AM, **{"E1.1": {"visible": False}})))
pts = [holder(gs, u).get("to") for u in ("A1.4", "A1.5", "A1.6")]
check("rider out of sight: every ahead point at least 100 m from the axes E1.7",
      all(p and ((p[0] - 100) ** 2 + (p[1] - 120) ** 2) ** 0.5 >= SR.SR1_AHEAD_FOOT_M - 1e-6 for p in pts), pts)


print("--- 5. break off before the spears arrive (F5 hook)")
MEL = {"A1.2": (-200, -100), "A1.4": (0, 100), "E1.1": (0, 110), "E1.3": (-45, 100)}


def f5_run(t, st, groups=None):
    gs = copy.deepcopy(groups or [{"name": "Hammer A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.1",
                                   "run": True}])
    CC.apply(t, st, gs, t.foes(st))
    return gs


def melee(old=(-60, 100), tick=200, pos=None, **kw):
    lf = []
    t = tactician(lf)
    t.poshist["E1.3"] = [(tick - 5, float(old[0]), float(old[1]))]
    return t, lf, f5_run(t, scene(tick, pos or MEL, **kw))


t5, l5, gs = melee()
o = t5._f5["out"].get("A1.4") or {}
check("battle 1: spears E1.3 45 m away close in at 3 m/s (contact in 7 s): A1.4 breaks off at once",
      name(gs, "A1.4") == "F5 out A1.4" and o.get("why") == "spears"
      and any(x.startswith("SR1: A1.4 breaks off from E1.1 at once: free enemy spears E1.3 close in (45 m, contact "
                           "in 7 s)") for x in l5), (holder(gs, "A1.4"), l5[-3:]))
check("the run leads away from the spears and the melee (to the right, farther from E1.3)",
      o.get("to") and o["to"][0] > 30 and ((o["to"][0] + 45) ** 2 + (o["to"][1] - 100) ** 2) ** 0.5 > 100, o)
gs2 = f5_run(t5, scene(201, dict(MEL, **{"A1.4": (20, 95), "E1.1": (12, 100)})), [holder(gs, "A1.4")])
check("next tick, E1.1 within 40 m: no counter-charge, the run goes on (why spears)",
      name(gs2, "A1.4") == "F5 out A1.4", holder(gs2, "A1.4"))
SR.SR1_ON = False
_, loff, gs = melee()
SR.SR1_ON = True
check("SR1 off: the old rule, A1.4 stays in the melee (no back turned)", name(gs, "A1.4") == "Hammer A1.4"
      and any("F5: A1.4 stays in the melee" in x for x in loff), (holder(gs, "A1.4"), loff[-2:]))
_, _, gs_still = melee(old=(-45, 100))
_, _, gs_far = melee(old=(-85, 100), pos=dict(MEL, **{"E1.3": (-70, 100)}))
_, _, gs_slow = melee(old=(-54, 100), pos=dict(MEL, **{"E1.3": (-50, 100)}))
check("no break off: spears standing still, 70 m away, or contact in 31 s (0.8 m/s)",
      all(name(g, "A1.4") == "Hammer A1.4" for g in (gs_still, gs_far, gs_slow)),
      [name(g, "A1.4") for g in (gs_still, gs_far, gs_slow)])
_, _, gs_pin = melee(pos=dict(MEL, **{"A1.2": (-60, 100)}))
check("spears bound by own foot (A1.2 25 m from E1.3) are not free: no break off", name(gs_pin, "A1.4") == "Hammer A1.4",
      holder(gs_pin, "A1.4"))

print("--- 6. contact with free spears: out at once instead of SP2's 5 s (SP2 hook)")
CT = {"A1.2": (-200, -100), "A1.4": (0, 90), "E1.3": (0, 100)}
l6 = []
t6 = tactician(l6)
st6 = scene(300, CT)
check("A1.4 touches the front of free hoplites E1.3: spear_out at the first contact",
      CSP.spear_out(t6, st6, st6["by_id"]["A1.4"], [st6["by_id"]["E1.3"]], 300) is True
      and any(x.startswith("SR1: A1.4 leaves the free spears E1.3 at once") for x in l6), l6[-2:])
t7 = tactician([])
st7 = scene(300, dict(CT, **{"A1.4": (0, 110)}))
st8 = scene(300, dict(CT, **{"A1.2": (0, 75)}))
check("rear contact or spears pinned by own foot keep SP2's 5 s (False at the first contact)",
      CSP.spear_out(t7, st7, st7["by_id"]["A1.4"], [st7["by_id"]["E1.3"]], 300) is False
      and CSP.spear_out(tactician([]), st8, st8["by_id"]["A1.4"], [st8["by_id"]["E1.3"]], 300) is False)

print("--- 7. switch off, never raises")
SR.SR1_ON = False
st9 = scene(300, CT)
off_sp = CSP.spear_out(tactician([]), st9, st9["by_id"]["A1.4"], [st9["by_id"]["E1.3"]], 300)
lo = []
g_off = run(tactician(lo), scene(100, B3, **AM))
SR.SR1_ON = True
g_on = run(tactician([]), scene(100, B3, **AM))
check("switch off: SP2's 5 s back, and without spears CS1 groups identical on and off",
      off_sp is False and g_off == g_on and not any(x.startswith("SR1") for x in lo), (off_sp, g_off == g_on))
le = []
te = tactician(le)
bad = scene(200, MEL)
del bad["by_id"]["E1.3"]["x"]   # a broken spear unit
te.poshist["E1.3"] = [(195, -60.0, 100.0)]
r1 = SR.f5_out(te, bad, bad["by_id"]["A1.4"], [bad["by_id"]["E1.1"]], [], 200)
r2 = SR.hunter_ok(te, bad, None, 200)
check("never raises: broken units give None / ok and one SR1 error line",
      r1 is None and r2 == (True, "") and sum(1 for x in le if x.startswith("SR1 error")) == 1, (r1, r2, le[-2:]))

CS.CS1_ON, CS.CS1B_ON, CH.CH1_ON, CH.CH1B_ON, SR.SR1_ON, T.F5_ON = OLD
print("SR1: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
