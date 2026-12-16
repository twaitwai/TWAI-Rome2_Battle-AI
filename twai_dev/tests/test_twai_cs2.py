"""test_twai_cs2.py - CS2: two fixes in the CS1 cavalry sweep (twai_cavkeep.py, hooks in twai_cavsweep.py).
Game test 20261201_000321: battle 4 (ambush, GL 2306 to 3252) CS1 sent A1.10 ahead out of its charge on the owner's
velites E1.10; battle 3 (GL 1071 to 2304) the riding general got a far new hunt on E1.1 (302 m) without a GN2 start
check. Synthetic states: line at z 0, fwd +z, the general's place (0, -70). Frame of test_twai_cs1b.py.
Start: python twai_dev/tests/test_twai_cs2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavjob").CMD4_CHESS_ON = False   # scene reason (CMD4 fix, pinned 15.12.): the control run (CS2 off) asserts CS1's old bug, a CS1 group sending A1.4 ahead out of its attack; with the book A1.4 and A1.6 are offered a ride to the right wing (v 137, eta 37 s) that beats CS1's even-fight value 0.00, so the control group is the ride group
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CS1 bar 2.0 / 2.5; the live KU1 bars are tested in test_twai_ku1_live_1512
import copy
import os

import twai_cavhold as CH
import twai_cavkeep as K
import twai_cavsweep as CS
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


# E1.3 hoplites (spear cover), E1.7 axes, E1.9 velites (the owner's soft prey in battle 4)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Rom_Equites", "cav"), "E1.1": ("Rom_General", "cav"), "E1.3": ("Gre_Hoplites", "inf"),
         "E1.5": ("Rom_Equites", "cav"), "E1.7": ("Gal_Axewarriors", "inf"), "E1.9": ("Rom_Velites", "ranged")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150, "E1.3": 150, "E1.7": 150, "E1.9": 120}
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
               "A1.6": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left waits", "A1.4", -120.0, 20.0), mv("Hammer left waits A1.6", "A1.6", -150.0, 20.0),
          mv("Cover MC1 back A1.5", "A1.5", 120.0, 20.0), mv("General", "A1.1", 0.0, -70.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]
EL3 = {"name": "EL3: backup A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.9", "run": True}


def groups(a14=None):
    gs = [g for g in GROUPS if g["units"] != ["A1.4"]] if a14 else list(GROUPS)
    return gs + [a14] if a14 else gs


def run(t, st, gs=None):
    ids = {u["id"] for u in st["units"]}
    gs = copy.deepcopy([g for g in (GROUPS if gs is None else gs) if set(g["units"]) & ids])
    CS.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


LINE = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
# battle 3 riders, E1.1 under spear cover of E1.3 (no CS1 prey: ride ahead), the velites E1.9 40 m before A1.4
SC = dict(LINE, **{"A1.4": (-120, 20), "A1.6": (-150, 20), "A1.5": (120, 20), "E1.1": (100, 300),
                   "E1.3": (100, 330), "E1.9": (-120, 60)})
AM = {"A1.5": {"ammo": 100.0}, "E1.9": {"ammo": 0.0}}
MB = dict(LINE, **{"A1.4": (-120, 20), "A1.5": (120, 20), "E1.1": (90, -40)})
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, K.CS2_ON)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = True


def battle4(on, k1=101, pos1=None, kw0=None, kw1=None, g0=EL3, tac=None):
    """Tick 100: A1.4 charges E1.9 (EL3 group); tick k1: the EL3 job is gone (A1.4 back in its hammer move)."""
    K.CS2_ON = on
    lg = []
    t = tac or tactician(lg)
    g0s = run(t, scene(100, SC, **dict(AM, **(kw0 or {}))), groups(g0))
    g1s = run(t, scene(k1, pos1 or SC, **dict(AM, **(kw1 or {}))), groups())
    return g0s, g1s, lg, t


print("--- 1. battle 4: a charge on soft foot survives the end of the EL3 job (switch on)")
g0, g1, lg, t = battle4(True)
check("CS1 leaves the running EL3 charge on the velites alone", holder(g0, "A1.4").get("name") == "EL3: backup A1.4",
      holder(g0, "A1.4"))
check("the others still ride ahead (CS1 unchanged for riders without a soft charge)",
      holder(g0, "A1.6").get("name") == "CS1 ahead A1.6", holder(g0, "A1.6"))
h = holder(g1, "A1.4")
check("EL3 job gone a second later: A1.4 keeps the attack on E1.9 as 'CS1 keep A1.4'",
      h.get("name") == "CS1 keep A1.4" and h.get("task") == "attack" and h.get("target") == "E1.9"
      and h.get("run") is True, h)
check("log form 'CS2: A1.4 keeps its attack on E1.9 (missile foot, 40 m), no CS1 ride ahead', logged once",
      lg.count("CS2: A1.4 keeps its attack on E1.9 (missile foot, 40 m), no CS1 ride ahead") == 1,
      [x for x in lg if x.startswith("CS2")])
check("no 'CS1: A1.4 rides ahead' line", not any(x.startswith("CS1: A1.4 rides ahead") for x in lg),
      [x for x in lg if "A1.4" in x])
for k in range(102, 111):
    g2 = run(t, scene(k, SC, **AM), groups())
check("the kept attack refreshes itself (10 s later still kept)", holder(g2, "A1.4").get("name") == "CS1 keep A1.4",
      holder(g2, "A1.4"))

print("--- 2. control: switch off reproduces the bug")
g0, g1, lg, toff = battle4(False)
check("switch off: CS1 takes A1.4 out of its EL3 charge (old bug)",
      holder(g0, "A1.4").get("name") == "CS1 ahead A1.4", holder(g0, "A1.4"))
check("switch off: no CS2 log, no tac._cs2", not any(x.startswith("CS2") for x in lg) and "_cs2" not in toff.__dict__,
      [x for x in lg if x.startswith("CS2")])

print("--- 3. limits")
_, g1, _, _ = battle4(True, k1=107)
check("a charge 7 s ago (over 5 s) is not kept: ride ahead", holder(g1, "A1.4").get("name") == "CS1 ahead A1.4",
      holder(g1, "A1.4"))
_, g1, _, _ = battle4(True, pos1=dict(SC, **{"E1.9": (-120, 120)}))
check("the target 100 m away (over 80 m): ride ahead", holder(g1, "A1.4").get("name") == "CS1 ahead A1.4",
      holder(g1, "A1.4"))
_, g1, _, _ = battle4(True, kw1={"E1.9": {"routing": True, "ammo": 0.0}})
check("a routing target is not kept", holder(g1, "A1.4").get("name") == "CS1 ahead A1.4", holder(g1, "A1.4"))
AX = dict(SC, **{"E1.7": (-120, 60)})
del AX["E1.9"]
EL7 = dict(EL3, target="E1.7")
K.CS2_ON = True
gx = run(tactician([]), scene(100, AX, **AM), groups(EL7))
check("a charge on fresh axemen (no soft target) is taken by CS1 as before",
      holder(gx, "A1.4").get("name") == "CS1 ahead A1.4", holder(gx, "A1.4"))
tw = tactician([])
tw.init_men["E1.7"] = 150
gx = run(tw, scene(100, AX, **dict(AM, **{"E1.7": {"men": 50}})), groups(EL7))
check("a charge on weakened axemen (50 of 150 men) is kept", holder(gx, "A1.4").get("name") == "EL3: backup A1.4",
      holder(gx, "A1.4"))
lm = []
tm = tactician(lm)
run(tm, scene(100, SC, **AM), groups(EL3))
for k in range(101, 133):
    gm = run(tm, scene(k, SC, **AM), groups())
check("a kept attack ends after 30 s: 'CS2: A1.4 lets E1.9 go (kept 30 s), CS1 takes it', ride ahead",
      holder(gm, "A1.4").get("name") == "CS1 ahead A1.4"
      and "CS2: A1.4 lets E1.9 go (kept 30 s), CS1 takes it" in lm, (holder(gm, "A1.4"), lm[-3:]))

print("--- 4. a touch counts too (contact, then pulled 40 m back)")
TC = dict(SC, **{"E1.9": (-120, 35)})
K.CS2_ON = True
lt = []
tt = tactician(lt)
g0 = run(tt, scene(100, TC, **AM), groups())
check("in contact (15 m): CS1 skips A1.4 as before (old move kept)", holder(g0, "A1.4").get("name") ==
      "Hammer left waits", holder(g0, "A1.4"))
g1 = run(tt, scene(103, SC, **AM), groups())
check("3 s after the touch, 40 m apart: the attack on E1.9 is kept", holder(g1, "A1.4").get("name") ==
      "CS1 keep A1.4" and holder(g1, "A1.4").get("target") == "E1.9", holder(g1, "A1.4"))
F5O = mv("F5 out A1.4", "A1.4", -120.0, -20.0)
lf = []
tf = tactician(lf)
run(tf, scene(100, TC, **AM), groups())
g1 = run(tf, scene(103, SC, **AM), groups(F5O))
check("FX2: A1.4 in an F5 pull out ('F5 out A1.4') 3 s after the touch: CS2 yields, no 'CS1 keep', logged "
      "'CS2: A1.4 yields to F5 (F5 out A1.4), no CS1 keep on E1.9'",
      holder(g1, "A1.4").get("name") == "F5 out A1.4"
      and "CS2: A1.4 yields to F5 (F5 out A1.4), no CS1 keep on E1.9" in lf, (holder(g1, "A1.4"), lf[-3:]))
lh = []
th = tactician(lh)
run(th, scene(100, TC, **AM), groups())
th._f5 = {"out": {"A1.4": {"why": "time", "to": (-120.0, -20.0), "face": (-120.0, 35.0), "t0": 101}}}
g1 = run(th, scene(103, SC, **AM), groups())
check("FX2: an F5 pull out ARB2 held (tac._f5 out, old group kept): CS2 yields too, A1.4 keeps 'Hammer left waits'",
      holder(g1, "A1.4").get("name") == "Hammer left waits", holder(g1, "A1.4"))
tw2 = tactician([])
tw2.init_men["E1.7"] = 100
check("FX2: one weak share: twai_tactics.WEAK_F 0.45 drives CS2 soft() (44 of 100 soft, 46 not), no CS2_WEAK_F",
      T.WEAK_F == 0.45 and not hasattr(K, "CS2_WEAK_F")
      and K.soft(tw2, dict(unit("E1.7", 0, 0), men=44)) and not K.soft(tw2, dict(unit("E1.7", 0, 0), men=46)))

print("--- 5. battle 3: the riding general gets a new far hunt target (GN2 start check)")


def battle3(on):
    K.CS2_ON = on
    lg = []
    t = tactician(lg)
    run(t, scene(100, MB, **AM))   # hunts E1.1 95 m away (GN2 start ok)
    a = run(t, scene(101, MB, **dict(AM, **{"E1.1": {"visible": False}})))   # E1.1 out of sight: rides ahead
    b = run(t, scene(102, dict(MB, **{"E1.1": (100, 250)}), **AM))   # seen again 335 m from his place
    return a, b, lg


a, b, lg = battle3(True)
check("the general rides ahead while E1.1 is out of sight", holder(a, "A1.1").get("name") == "CS1 ahead A1.1",
      holder(a, "A1.1"))
check("new hunt 335 m from his place: GN2 refuses, the general keeps his General job",
      holder(b, "A1.1").get("name") == "General"
      and "GN2: CS1 A1.1 refused: 335 m from his place behind the centre (limit 100 m)" in lg
      and "CS2: general A1.1 may not hunt E1.1 (GN2 start check on the new target)" in lg, (holder(b, "A1.1"), lg))
a, b, lg = battle3(False)
check("switch off: the general hunts E1.1 335 m away (old bug)", holder(b, "A1.1").get("name") == "CS1 hunt A1.1"
      and "CS1: A1.1 hunts E1.1 (335 m), charge" in lg, holder(b, "A1.1"))
K.CS2_ON = True
lr = []
tr = tactician(lr)
run(tr, scene(100, MB, **AM))
gr = run(tr, scene(101, dict(MB, **{"E1.1": (90, 50)}), **AM))
check("the same hunt target moving out (150 m from his place) is not re-checked (GN2 end rule with its slack)",
      holder(gr, "A1.1").get("name") == "CS1 hunt A1.1" and not any(x.startswith("CS2") for x in lr),
      (holder(gr, "A1.1"), lr))

print("--- 6. full Tactician.step guard: A1.4 touches the velites, then 40 m apart (on and off)")
for on in (True, False):
    K.CS2_ON = on
    lf = []
    tf = tactician(lf)
    tf.step(scene(700, TC, **AM))
    for k in (701, 702, 703):
        tf.step(scene(k, SC, **AM))
    h = holder(getattr(tf, "last_groups", None) or [], "A1.4")
    if on:
        check("full step, CS2 on: A1.4 still attacks E1.9 after 3 s, no CS1 ride ahead, no error",
              h.get("task") == "attack" and h.get("target") == "E1.9" and not any("error" in x for x in lf)
              and not any(x.startswith("CS1: A1.4 rides ahead") for x in lf), (h, [x for x in lf if "error" in x]))
    else:
        check("full step, CS2 off (control): CS1 sends A1.4 ahead out of its attack (old bug)",
              h.get("name") == "CS1 ahead A1.4", h)

CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, K.CS2_ON = OLD
print("CS2: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
