"""test_twai_cs1.py - CS1: cavalry superiority sweep (twai_cavsweep.py, hook in Tactician.step right before CH1).
Frame of test_twai_ch1b.py. Game test 20261122_194728 battle 3 (one enemy rider unit, his general E1.1; own A1.4,
A1.5, the general and more riders). Synthetic states: line at z 0, fwd +z, lat +x, the general's place (0, -70).
Start: python twai_dev/tests/test_twai_cs1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavjob").CMD4_CHESS_ON = False   # scene reason (CMD4 fix step 5, pinned 15.12.): the full-step scene sends CS1's hunt on E1.1 through the KU1 weigh and it says no ('CS1 v 165 weigh no'), so the idle riders take the best other job, the book's ride over to the other wing (v 138); this test checks that the CS1 hunt survives CH1, not the chess offers
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CS1 bar 2.0 / 2.5; the live KU1 bars are tested in test_twai_ku1_live_1512
import copy
import os

import twai_arbiter as ARB
import twai_cavhold as CH
import twai_cavsweep as CS
CS.CS1_PACK_ON = CS.CS1_PAIR_ON = False   # scene reason (CS1 fix 15.12. e, pack): these scenes assert the single hunt group, hunt target keeping and the matchup of 3 shock riders at once; the pack gathers first and pairs the targets (test_twai_cs1_pack_1512)
import twai_front2 as F2
import twai_pikes as PK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.2 principes, A1.3 hoplites (own line 1); A1.4, A1.6 Equites (shock_cav); A1.5 Campanian riders (missile_cav);
# E1.1 the enemy general; E1.3 hoplites (spears); E1.5 Equites; E1.7 axes (no spears).
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Rom_Equites", "cav"),
         "E1.1": ("Rom_General", "cav"), "E1.3": ("Gre_Hoplites", "inf"), "E1.5": ("Rom_Equites", "cav"),
         "E1.7": ("Gal_Axewarriors", "inf")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150, "E1.3": 150, "E1.7": 150}
# GP2: with the owner's numbers the riders alone reach mode A in every scene (stats a third, flank 1.2). The scenes keep
# their meaning with a bigger enemy general (x1.85) and own general (75 men): mode A 2.99, mode B 1.39 / 3.06,
# sweep off 1.62 / 2.34, kept 1.81, then mode B 2.63 (switch off: the old men)
GP2 = __import__("twai_gangpower").GP2_ON
EM = {40: 74, 80: 148, 70: 130} if GP2 else {40: 40, 80: 80, 70: 70}
MEN["A1.1"], MEN["E1.1"] = (75 if GP2 else 40), EM[40]


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES.get(uid, ("no_such_unit", "cav"))
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or MEN.get(uid, 100), "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, phase="battle", **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, kind="field"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right",
               "A1.6": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": kind, "ai": "attacker"}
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


def cs(logs):
    return [x for x in logs if x.startswith("CS1")]


LINE = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
B3 = dict(LINE, **{"A1.4": (-120, 20), "A1.6": (-150, 20), "A1.5": (120, 20), "E1.1": (100, 300)})
AM = {"A1.5": {"ammo": 100.0}}
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = True
CS.CS1B_ON = False   # CS1b pinned off: check 2c expects riders hunting in mode B while the general stays (CS1b: no groups)

print("--- 1. battle 3 scene, mode A: riders hunt, the general covers")
logs = []
t = tactician(logs)
st = scene(100, B3, **AM)
gs = run(t, st)
on = [x for x in logs if x.startswith("CS1: sweep on")]
check("sweep on in mode A with the exact log form",
      len(on) == 1 and on[0].startswith("CS1: sweep on (mode A, without general %s): "
                                    % ("2.99" if GP2 else "2.97"))
      and "A1.4, A1.5, A1.6 hunt" in on[0] and on[0].endswith("; general A1.1 covers"), on)
g4 = holder(gs, "A1.4")
check("shock rider A1.4 charges E1.1 at a run (no keep range), no flank walk on a free rider (R-FL1)",
      g4.get("name") == "CS1 hunt A1.4" and g4.get("task") == "attack" and g4.get("target") == "E1.1"
      and g4.get("run") is True and not g4.get("keep_range_m")
      and all(not holder(gs, u).get("attack_from") for u in ("A1.4", "A1.5", "A1.6")), g4)
g5 = holder(gs, "A1.5")
check("missile rider A1.5 skirmishes E1.1 and keeps range (0.8 x 85 m)",
      g5.get("target") == "E1.1" and g5.get("keep_range_m") == 68, g5)
check("the general keeps his General job as cover", holder(gs, "A1.1").get("name") == "General", holder(gs, "A1.1"))
gs = run(t, scene(101, B3, **AM), [mv("Hammer", "A1.1", 0.0, 100.0)] + GROUPS[:3])
g1 = holder(gs, "A1.1")
check("from another engine group the general covers 40 m behind the line centre",
      g1.get("name") == "CS1 cover A1.1" and g1.get("task") == "move" and g1.get("to") == [0.0, -40.0], g1)
near = dict(B3, **{"E1.1": (0, -15)})
gs = run(t, scene(102, near, **AM), [mv("Hammer", "A1.1", 0.0, 100.0)] + GROUPS[:3])
g1 = holder(gs, "A1.1")
check("the covering general strikes an enemy rider within 80 m", g1.get("task") == "attack"
      and g1.get("target") == "E1.1" and g1.get("name") == "CS1 cover A1.1", g1)

print("--- 2. mode B: 2.0 not reached without the general, 2.5 with him")
lb = []
tb = tactician(lb)
MB = {k: v for k, v in B3.items() if k != "A1.6"}
MB["E1.1"] = (90, -40)
gs = run(tb, scene(100, MB, **AM), [g for g in GROUPS if g["units"] != ["A1.6"]])
on = [x for x in lb if x.startswith("CS1: sweep on")]
check("sweep on in mode B (without 1.61, with 3.26)",
      len(on) == 1 and on[0].startswith("CS1: sweep on (mode B, with general %s): " % ("3.06" if GP2 else "3.26"))
      and "A1.1, A1.4, A1.5 hunt" in on[0], on)
check("the general rides with them (target within GN2's radius)",
      holder(gs, "A1.1").get("name") == "CS1 hunt A1.1" and holder(gs, "A1.1").get("target") == "E1.1", gs)
lb2 = []
tb2 = tactician(lb2)
MB2 = dict(MB, **{"E1.1": (100, 300)})
gs = run(tb2, scene(100, MB2, **AM), [g for g in GROUPS if g["units"] != ["A1.6"]])
check("GN2 forbids a target far from his place: the general stays, the riders hunt",
      holder(gs, "A1.1").get("name") == "General" and holder(gs, "A1.4").get("name") == "CS1 hunt A1.4"
      and any("general A1.1 does not ride (GN2)" in x for x in lb2), cs(lb2))

print("--- 3. no sweep: 2.43 with the general, 1.61 without")
ln = []
tn = tactician(ln)
gs = run(tn, scene(100, B3, **dict(AM, **{"E1.1": {"men": EM[80]}})))
check("no sweep and the groups unchanged", gs == GROUPS and not cs(ln), (cs(ln), gs))

print("--- 4. hysteresis: superiority lost mid-hunt")
lh = []
th = tactician(lh)
run(th, scene(100, B3, **AM))
gs = run(th, scene(105, B3, **dict(AM, **{"E1.1": {"men": EM[80]}})))
check("under 0.85 x 2.0 but within the 15 s minimum: the sweep stays",
      holder(gs, "A1.4").get("name") == "CS1 hunt A1.4" and not any("sweep off" in x for x in lh), cs(lh))
gs = run(th, scene(116, B3, **dict(AM, **{"E1.1": {"men": EM[80]}})))
check("after 15 s under 0.85 x 2.0 (1.61, with him 2.43): sweep off, old groups",
      holder(gs, "A1.4").get("name") == "Hammer left waits"
      and any(x == "CS1: sweep off (superiority lost: without general %s)" % ("1.62" if GP2 else "1.61")
          for x in lh), cs(lh))
lh2 = []
th2 = tactician(lh2)
run(th2, scene(100, B3, **AM))
run(th2, scene(116, B3, **dict(AM, **{"E1.1": {"men": EM[70]}})))
gs = run(th2, scene(120, B3, **dict(AM, **{"E1.1": {"men": EM[70]}})))
check("1.80 without him (between 1.7 and 2.0): kept under 10 s", th2._cs1["mode"] == "A", cs(lh2))
gs = run(th2, scene(126, B3, **dict(AM, **{"E1.1": {"men": EM[70]}})))
check("after 10 s under 2.0 with 2.74 counted with him: mode B, the general rides too",
      th2._cs1["mode"] == "B" and any("sweep on (mode B, with general %s)" % ("2.63" if GP2 else "2.74") in x
                                   for x in lh2), cs(lh2))
gs = run(th2, scene(127, B3, **dict(AM, **{"E1.1": {"routing": True}})))
check("no enemy rider left: sweep off at once", th2._cs1["mode"] is None
      and any(x == "CS1: sweep off (no enemy riders left)" for x in lh2) and gs == GROUPS, cs(lh2))

print("--- 5. spear cover, rider out of sight, ahead point")
ls = []
ts = tactician(ls)
SC = dict(B3, **{"E1.3": (100, 330)})
gs = run(ts, scene(100, SC, **AM))
g4 = holder(gs, "A1.4")
check("enemy rider within 40 m of free hoplites is not chased: ahead move",
      g4.get("name") == "CS1 ahead A1.4" and g4.get("task") == "move"
      and any("under spear cover: E1.1" in x for x in ls), (g4, cs(ls)))
la = []
ta = tactician(la)
gs = run(ta, scene(100, dict(B3, **{"E1.7": (100, 330)}), **AM))
check("axes near the rider are no spear cover: chased", holder(gs, "A1.4").get("target") == "E1.1", holder(gs, "A1.4"))
lv = []
tv = tactician(lv)
run(tv, scene(100, B3, **AM))
gs = run(tv, scene(101, dict(B3, **{"E1.7": (100, 120)}), **dict(AM, **{"E1.1": {"visible": False}})))
pts = [holder(gs, u).get("to") for u in ("A1.4", "A1.5", "A1.6")]
check("rider out of sight: sweep stays, ahead points within 250 m of the line front on the right wing (last seen), "
      "60 m off the enemy foot E1.7",
      tv._cs1["mode"] == "A" and all(p and 0 <= p[1] <= CS.CS1_MAX_AHEAD_M and p[0] > 60 for p in pts)
      and all(((p[0] - 100) ** 2 + (p[1] - 120) ** 2) ** 0.5 >= CS.CS1_FOOT_M for p in pts), pts)

print("--- 6. priorities and target keeping")
lc = []
tc = tactician(lc)
claude = {"name": "Claude: A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.7", "run": True}
esc = mv("Escape SV1 A1.5", "A1.5", 120.0, -60.0)
gs = run(tc, scene(100, dict(B3, **{"E1.7": (0, 200)}), **AM), [claude, esc] + GROUPS[1:2] + GROUPS[3:])
check("a Claude rider directive keeps priority, an SV1 escape is kept",
      holder(gs, "A1.4") == claude and holder(gs, "A1.5") == esc, (holder(gs, "A1.4"), holder(gs, "A1.5")))
lk = []
tk = tactician(lk)
KP = dict(B3, **{"E1.5": (-120, 260)})
KM = dict(AM, **{"E1.5": {"men": 20}})
run(tk, scene(100, KP, **KM))
gs = run(tk, scene(101, dict(KP, **{"E1.1": (-100, 250)}), **KM))
check("a hunter keeps its target unless another is 30 m nearer", holder(gs, "A1.4").get("target") == "E1.5"
      and holder(gs, "A1.5").get("target") == "E1.1", (holder(gs, "A1.4"), holder(gs, "A1.5")))
lm = []
tm = tactician(lm)
gs = run(tm, scene(100, dict(B3, **{"E1.5": (-120, 35)}), **AM))
check("a rider in melee is left alone", holder(gs, "A1.4").get("name") == "Hammer left waits", holder(gs, "A1.4"))

print("--- 7. lists, switch off, never raises, full step")
check("CS1 in CH1 EXEMPT, H2 KEEP_PREFIX, PK1 NO_RECRUIT and the ARB OWNERS",
      "CS1 " in CH.EXEMPT and "CS1 " in F2.KEEP_PREFIX and "CS1 " in PK.NO_RECRUIT
      and ARB.owner_of("CS1 hunt A1.4")[0] == "CS1", ARB.owner_of("CS1 hunt A1.4"))
CS.CS1_ON = False
lo = []
gs = run(tactician(lo), scene(100, B3, **AM))
check("switch off: groups identical, no CS1 line", gs == GROUPS and not cs(lo), cs(lo))
CS.CS1_ON = True
le = []
te = tactician(le)
bad = scene(100, B3, **AM)
bad["units"].append(unit("E1.5", 0, 0))
del bad["units"][-1]["x"]
try:
    gs = run(te, bad)
    ok = True
except Exception as ex:  # noqa
    ok = ex
check("never raises on a broken unit (logs CS1 error)", ok is True and any("CS1 error" in x for x in le), (ok, le[-2:]))
lf = []
tf = tactician(lf)
for k in (700, 701, 702):
    tf.step(scene(k, B3, **AM))
last = getattr(tf, "last_groups", None) or []
check("full Tactician.step: no CS1 error, the CS1 hunt survives CH1",
      not any("CS1 error" in x for x in lf) and holder(last, "A1.4").get("name") == "CS1 hunt A1.4",
      ([x for x in lf if "CS1" in x or "CH1" in x][-4:], holder(last, "A1.4")))

CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON = OLD
print("CS1: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
