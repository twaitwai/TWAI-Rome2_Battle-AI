"""test_twai_bk1.py - BK1 (twai_cavbreak.py, hooks in twai_cavhold._unit) and CS1c (twai_cavsweep.py, CS1C_ON).
Frame of test_twai_ch1.py / test_twai_cs1b.py. Synthetic scenes (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_bk1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CS1 bar 2.0; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_strength").STR1_MODEL_ON = False   # STR1b pin 09.12.: red since the fitted model (70cb6b7): CS1 sweep wait scene measured on cost
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12.: the same scene on cost
import copy
import os
import sys
import types

import twai_cavbreak as BK
import twai_cavhold as CH
import twai_cavsweep as CS
import twai_noretreat as NR
import twai_turnchaser as TP
import twai_spearring as SR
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


# A1.4, A1.6, A1.7 Equites (shock_cav, 7.0 m/s); A1.5 Campanian riders (missile_cav); A1.9 Numidian riders (8.0 m/s);
# E1.5, E1.6 Equites (7.0), E1.1 the enemy general (6.5); E1.2 to E1.4 cataphracts (5.6); E1.8 Numidians (8.0);
# A1.2 principes, A1.3 hoplites (spears).
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Rom_Equites", "cav"), "A1.7": ("Rom_Equites", "cav"), "A1.9": ("Aux_Gre_Num_Cav", "cav"),
         "E1.1": ("Rom_General", "cav"), "E1.5": ("Rom_Equites", "cav"), "E1.6": ("Rom_Equites", "cav"),
         "E1.2": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"), "E1.3": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"),
         "E1.4": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"), "E1.8": ("Aux_Gre_Num_Cav", "cav"),
         "E1.7": ("Gal_Axewarriors", "inf")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150, "E1.7": 150}
# GP2: the riders alone would reach mode A (stats a third, flank 1.2); the CS1 scene men (test_twai_cs1) keep mode B
if __import__("twai_gangpower").GP2_ON:
    MEN["A1.1"], MEN["E1.1"] = 75, 74


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men if men is not None else MEN.get(uid, 100),
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right",
               "A1.6": "hammer_left", "A1.7": "hammer_right", "A1.9": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {"A1.4": 100, "A1.9": 100}
    return t


def ch_run(t, st, groups):
    gs = copy.deepcopy(groups)
    CH.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def att(uid, tgt, nm):
    return {"name": nm % uid, "units": [uid], "task": "attack", "target": tgt, "run": True}


def bk(logs):
    return [x for x in logs if x.startswith(("BK1", "CH1"))]


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left waits", "A1.4", -120.0, 20.0), mv("Hammer left waits A1.6", "A1.6", -150.0, 20.0),
          mv("Cover MC1 back A1.5", "A1.5", 120.0, 20.0), mv("General", "A1.1", 0.0, -70.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]


def cs_run(t, st):
    ids = {u["id"] for u in st["units"]}
    gs = copy.deepcopy([g for g in GROUPS if set(g["units"]) & ids])
    CS.apply(t, st, gs, t.foes(st))
    return gs


def cs(logs):
    return [x for x in logs if x.startswith("CS1")]


LINE = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
MELEE = {"E1.5": (40, 165), "E1.6": (55, 160), "E1.1": (25, 160)}
SLOW = {"E1.2": (40, 165), "E1.3": (55, 160), "E1.4": (25, 160)}
OLD = (BK.BK1_ON, CS.CS1C_ON, CS.CS1_ON, CS.CS1B_ON, CH.CH1_ON, CH.CH1B_ON, SR.SR1_ON)
BK.BK1_ON = CS.CS1C_ON = CS.CS1_ON = CS.CS1B_ON = CH.CH1_ON = CH.CH1B_ON = SR.SR1_ON = True

print("--- 1. values")
check("BK1_ON, CS1C_ON on; much faster = NR1's NR_FASTER, catch gap = TP1's TP1_TURN_M, caught by as fast (1.0), "
      "hopeless 0.35 men / H1 level 5, lock 15 s",
      (BK._nr_faster(), BK._catch_m(), BK.BK1_FASTER, BK.BK1_HOPE_MEN, BK.BK1_HOPE_LEVEL, BK.BK1_NO_S)
      == (NR.NR_FASTER, TP.TP1_TURN_M, 1.0, 0.35, 5, 15)
      and OLD[0] is True and OLD[1] is True)

print("--- 2. keep: no back turned to an as fast rider (B3 GL1230/1233)")
logs = []
t = tactician(logs)
M3 = dict(LINE, **{"A1.4": (40, 150)}, **MELEE)
F5G = [att("A1.4", "E1.5", "F5 stays %s")]
g1 = holder(ch_run(t, scene(400, M3), F5G), "A1.4")
g2 = holder(ch_run(t, scene(401, M3), F5G), "A1.4")
check("A1.4 (7.0 m/s) in melee with E1.5, E1.6 (7.0) and E1.1: no break off, F5's group stays",
      g1 == F5G[0] and g2 == F5G[0], (g1, bk(logs)))
check("logged once: 'BK1: A1.4 keeps fighting E1.5 (rider within 15 m, not 1.4 x faster)'",
      logs.count("BK1: A1.4 keeps fighting E1.5 (rider within 15 m, not %s x faster)" % NR.NR_FASTER) == 1, bk(logs))
check("no CH1 break off line, no break state, no lock record",
      not any("breaks off" in x for x in logs) and t._ch1["u"]["A1.4"].get("st") is None
      and "A1.4" not in t._bk1["u"], (bk(logs), t._ch1["u"]["A1.4"]))
logs = []
t = tactician(logs)
M9 = dict(LINE, **{"A1.9": (40, 150)}, **SLOW)
g = holder(ch_run(t, scene(400, M9), [att("A1.9", "E1.2", "F5 stays %s")]), "A1.9")
check("A1.9 (8.0 m/s) at least 1.4 x as fast as the cataphracts (5.6): CH1 breaks off as before, no keep line",
      g.get("name") == "CH1 A1.9 breaks off" and not any(x.startswith("BK1: A1.9 keeps") for x in logs)
      and any(x.startswith("CH1: A1.9 breaks off from E1.2, E1.3, E1.4") for x in logs), (g, bk(logs)))
logs = []
t = tactician(logs)
t._nr = {"pair": {("A1.2", "E1.5"): 390, ("A1.3", "E1.6"): 390}, "said": set()}
M2 = dict(LINE, **{"A1.4": (40, 150), "E1.5": (40, 165), "E1.6": (55, 160)})
g = holder(ch_run(t, scene(400, M2), [att("A1.4", "E1.5", "F5 stays %s")]), "A1.4")
check("not faster, but A1.2 and A1.3 took over E1.5 and E1.6 (NR1 relief): CH1 breaks off",
      g.get("name") == "CH1 A1.4 breaks off" and "BK1: A1.4 may break off (relieved by A1.2, A1.3)" in logs, (g, bk(logs)))
logs = []
t = tactician(logs)
ch_run(t, scene(400, M9), [att("A1.9", "E1.2", "F5 stays %s")])
RUN = dict(LINE, **{"A1.9": (45, 100), "E1.2": (45, 135), "E1.3": (55, 175), "E1.4": (25, 175), "E1.8": (45, 115)})
g = holder(ch_run(t, scene(403, RUN), [att("A1.9", "E1.2", "F5 stays %s")]), "A1.9")
check("on the run E1.8 (8.0, as fast) 15 m behind: the break off ends, 'CH1 A1.9 turns' on E1.8, logged",
      g.get("name") == "CH1 A1.9 turns" and g.get("target") == "E1.8" and t._ch1["u"]["A1.9"].get("st") is None
      and "BK1: A1.9 turns on E1.8 (as fast rider 15 m behind)" in logs, (g, bk(logs)))

print("--- 3. hopeless: run to the own spears (F5 early out)")
logs = []
t = tactician(logs)
st = scene(400, M3, **{"A1.4": {"men": 20}})
g = holder(ch_run(t, st, F5G), "A1.4")
sp = sys.modules["twai_cavcycle"].spear_point(t, st, st["by_id"]["A1.4"], st["by_id"]["E1.5"], CH.Ctx(t, st).fight)
check("20/100 men: breaks off to twai_cavcycle.spear_point (behind the nearest free own spears)",
      g.get("name") == "CH1 A1.4 breaks off" and sp[0] is not None and g.get("to") == [sp[0][0], sp[0][1]]
      and g.get("run") is True, (g, sp))
check("logged 'BK1: A1.4 hold hopeless (20/100 men): runs to own spears <id>' and CH1's break off line",
      any(x == "BK1: A1.4 hold hopeless (20/100 men): runs to own spears %s" % sp[1] for x in logs)
      and any(x.startswith("CH1: A1.4 breaks off from E1.5") for x in logs), bk(logs))
th = tactician([])
th.h1 = types.SimpleNamespace(level=lambda uid: 5)
u100 = unit("A1.4", 0, 0)
lv5 = BK.hopeless(th, u100)
th.h1 = types.SimpleNamespace(level=lambda uid: 4)
check("H1 level 5 holds hopeless, level 4 (wavering) and full men do not", lv5 == "H1 level 5"
      and BK.hopeless(th, u100) is None, lv5)

print("--- 4. lock: no straight re-charge after the break off (hammer 'confronts chaser')")
LOCK = dict(LINE, **{"A1.9": (60, -40), "E1.3": (95, -40), "E1.2": (40, 165), "E1.4": (25, 160)})
HAM = [att("A1.9", "E1.3", "Hammer %s")]


def lock_run(on):
    BK.BK1_ON = on
    lg = []
    tl = tactician(lg)
    ch_run(tl, scene(400, M9), [att("A1.9", "E1.2", "F5 stays %s")])
    out = {k: holder(ch_run(tl, scene(k, LOCK), HAM), "A1.9") for k in (410, 424, 426)}
    BK.BK1_ON = True
    return tl, lg, out


tl, ll, out = lock_run(True)
w = out[410]
check("break off over at 410: the hammer attack on E1.3 (free, 35 m) becomes a CH1 wait without engage reflex",
      w.get("name") == "CH1 A1.9 waits" and w.get("task") == "move" and "engage_within_m" not in w
      and any(x.startswith("CH1: A1.9 break off over") for x in ll), (w, bk(ll)))
check("logged once: 'BK1: A1.9 no re-charge into E1.3 for 15 s'",
      ll.count("BK1: A1.9 no re-charge into E1.3 for 15 s") == 1, bk(ll))
check("still locked at 424 (14 s), free at 426: the hammer attack stands again, the record is gone",
      out[424].get("name") == "CH1 A1.9 waits" and out[426] == HAM[0] and "A1.9" not in tl._bk1["u"],
      (out[424], out[426]))
tl0, ll0, out0 = lock_run(False)
check("BK1 off: the hammer attack stands at once (old behaviour), CH1 breaks off as before, no BK1 state or line",
      out0[410] == HAM[0] and "_bk1" not in tl0.__dict__ and not any(x.startswith("BK1") for x in ll0)
      and any(x.startswith("CH1: A1.9 breaks off from E1.2, E1.3, E1.4") for x in ll0), (out0[410], bk(ll0)))
lr = []
tr = tactician(lr)
ch_run(tr, scene(400, M9), [att("A1.9", "E1.2", "F5 stays %s")])
FAV = dict(LOCK, **{"A1.4": (70, -40), "A1.6": (80, -50)})
gf = holder(ch_run(tr, scene(410, FAV), HAM), "A1.9")
check("local ratio now in its favour (A1.4, A1.6 beside it): no lock, the attack stands",
      gf == HAM[0] and not any("no re-charge" in x for x in lr), (gf, bk(lr)))
lo = []
to = tactician(lo)
ch_run(to, scene(400, M9), [att("A1.9", "E1.2", "F5 stays %s")])
FOOT = dict(LOCK, **{"E1.7": (100, 60)})
go = holder(ch_run(to, scene(410, FOOT), [att("A1.9", "E1.7", "Hammer %s")]), "A1.9")
check("an attack on another target (foot E1.7) is not locked", not any("no re-charge" in x for x in lo)
      and "A1.9" in to._bk1["u"], (go, bk(lo)))
st = scene(411, dict(LOCK, **{"E1.3": (70, -40)}))
ctx = CH.Ctx(to, st, to._ch1)
u9 = st["by_id"]["A1.9"]
check("in contact again during the lock: no lock group (R3 and BK1 keep judge the melee)",
      BK.no_recharge(ctx, u9, HAM[0], to._ch1["u"]["A1.9"], CH._touch(u9, ctx.fight)) is None
      and CH._touch(u9, ctx.fight), CH._touch(u9, ctx.fight))

print("--- 5. CS1c (a): general refused in mode B, without him 2.0 holds (B3 GL1513-1515)")
MB2 = dict(LINE, **{"A1.4": (-120, 20), "A1.5": (120, 20), "E1.1": (100, 300)})
MB3 = dict(MB2, **{"A1.6": (-150, 20)})
AM = {"A1.5": {"ammo": 100.0}}


def gen_run(on):
    CS.CS1C_ON = on
    lg = []
    tg = tactician(lg)
    g100 = cs_run(tg, scene(100, MB2, **AM))
    g105 = cs_run(tg, scene(105, MB3, **AM))
    CS.CS1C_ON = True
    return tg, lg, g100, g105


tg, lg, g100, g105 = gen_run(True)
check("tick 100: mode B, ratio without him under 2.0: no CS1 groups (owner rule kept)",
      tg._cs1["mode"] == "B" and not any(str(g["name"]).startswith("CS1") for g in g100), [g["name"] for g in g100])
check("tick 105 (+A1.6, mode B kept 15 s): GN2 refuses the general, A1.4 and A1.6 hunt E1.1, he keeps 'General'",
      holder(g105, "A1.4").get("target") == "E1.1" and holder(g105, "A1.6").get("target") == "E1.1"
      and holder(g105, "A1.1").get("name") == "General" and tg._cs1["mode"] == "B", [g["name"] for g in g105])
check("logged 'CS1c: general A1.1 refused (GN2): without him <r>, the riders hunt, he covers'",
      any(x.startswith("CS1c: general A1.1 refused (GN2): without him ") and x.endswith("the riders hunt, he covers")
          for x in lg), cs(lg))
tg0, lg0, g1000, g1050 = gen_run(False)
check("CS1c off: no CS1 groups at 105 either, the CS1b line logged",
      not any(str(g["name"]).startswith("CS1") for g in g1050)
      and "CS1b: mode B without the general riding (GN2): no CS1 groups" in lg0
      and not any(x.startswith("CS1c") for x in lg0), [g["name"] for g in g1050])

print("--- 6. CS1c (b): enemy riders bound with own foot keep the sweep on and are prey (B3 GL1543)")
B3 = dict(LINE, **{"A1.4": (-120, 20), "A1.6": (-150, 20), "A1.5": (120, 20), "E1.1": (100, 300)})
BOUND = dict(B3, **{"E1.1": (-60, 20)})


def bound_run(on):
    CS.CS1C_ON = on
    lg = []
    tb = tactician(lg)
    cs_run(tb, scene(100, B3, **AM))
    cs_run(tb, scene(101, BOUND, **AM))
    g = cs_run(tb, scene(116, BOUND, **AM))
    CS.CS1C_ON = True
    return tb, lg, g


tb, lb, gb = bound_run(True)
check("E1.1 bound with A1.2 for 15 s: the sweep stays on, no 'sweep off (no enemy riders left)'",
      tb._cs1["mode"] == "A" and "CS1: sweep off (no enemy riders left)" not in lb, cs(lb))
check("the hunters hunt the bound E1.1 (to help kill it)",
      holder(gb, "A1.4").get("target") == "E1.1" and holder(gb, "A1.6").get("target") == "E1.1",
      [g["name"] for g in gb])
tb0, lb0, gb0 = bound_run(False)
check("CS1c off: the sweep waits 15 s, then ends (CS1b as before)",
      tb0._cs1["mode"] is None and "CS1: sweep off (no enemy riders left)" in lb0, cs(lb0))

BK.BK1_ON, CS.CS1C_ON, CS.CS1_ON, CS.CS1B_ON, CH.CH1_ON, CH.CH1B_ON, SR.SR1_ON = OLD
print("BK1: %d checks, %d fails" % (count[0], len(fails)))
sys.exit(len(fails))
