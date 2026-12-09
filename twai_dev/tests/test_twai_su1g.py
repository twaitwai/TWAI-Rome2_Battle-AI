"""test_twai_su1g.py - SU1g: the general covers a losing own rider (twai_genrider.py, hooks in twai_support.general).
Scene like battle C of game test 20261207_114542 at 12:29:37: own rider A1.5 loses in melee with the enemy rider
E1.1 (rear contact), no helper in time; the general 64 m away but 150 m from his place (GN2 would refuse).
Full Tactician.step with the switch on and off. Start: python twai_dev\\tests\\test_twai_su1g.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_arbiter as ARB
import twai_genradius as GR
import twai_genrider as RG
import twai_tactics as T

DB = T.UnitDB(os.path.join(_twaipath.MOD_CODE, "twai_units.json"))
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = RG.SU1G_ON
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("Gre_Royal_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Syr_Greek_Levies", "inf"), "E1.6": ("Gre_Royal_Cav", "cav"),
         "E1.7": ("Gre_Royal_Cav", "cav")}


class H1:
    def __init__(self, sc):
        self.sc = sc

    def score(self, u):
        return self.sc.get(u)

    def level(self, u):
        return None

    def facts(self, u):
        return {}

    def note(self, u):
        return ""


def unit(uid, x, z, men):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(k, gpos=(-60, -60), emen=30, gmen=75, extra=None):
    """A1.5 loses 2 men a second from 80, E1.1 in its rear; A1.2 fights the levies E1.2 in the centre."""
    pos = {"A1.1": tuple(gpos) + (gmen,), "A1.2": (40, 0, 150), "A1.5": (-100, 0, 80 - 2 * k),
           "E1.1": (-100, -10, emen), "E1.2": (40, 20, 150)}
    pos.update(extra or {})
    us = [unit(u, *v) for u, v in pos.items()]
    return {"tick": k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1({"A1.5": 60})
    return t


def run(on, fn=scene, ticks=range(14), t=None, logs=None):
    RG.SU1G_ON = on
    logs = [] if logs is None else logs
    t = t or tactician(logs)
    for k in ticks:
        t.step(fn(k))
    RG.SU1G_ON = SWITCH
    return t, logs, [g for g in t.last_groups if "A1.1" in g["units"]]


def gname(gs):
    return gs[0]["name"] if gs else None


print("--- 1. the scene of 12:29:37: a losing own rider, together they win")
t, logs, gs = run(True)
check("switch on: the general gets the SU1 group 'General SU1 rear strike'", gname(gs) == "General SU1 rear strike",
      (gs, logs[-12:]))
check("... logged 'SU1g: stays with the losing rider A1.5, forecast' (at least 2.0)",
      any("SU1g: stays with the losing rider A1.5, forecast" in x for x in logs), logs[-12:])
j = t.su1.gen or {}
check("... SU1's general job on E1.1 for A1.5, marked su1g", j.get("foe") == "E1.1" and j.get("for") == "A1.5"
      and j.get("su1g") is True, j)
check("one claim: the group name is ARB class emergency (as a rescue), above GEN3's shape",
      ARB.owner_of("General SU1 rear strike")[1] == "emergency" and ARB.owner_of("General GEN3")[1] == "shape")
check("SU1 still logs 'no helper in time for A1.5: general covers'",
      any("no helper in time for A1.5" in x for x in logs), logs[-12:])
st = scene(13)
check("GN2 radius would refuse the old SU1 cover (E1.1 over 110 m from his place)",
      GR.start_ok(t, st, st["by_id"]["A1.1"], (-100.0, -10.0), t.foes(st), "x") is False)

print("--- 2. switch off: SU1 exactly as before")
t0, logs0, gs0 = run(False)
check("switch off: no SU1 general group (the old rule refuses at GN2), no SU1g line",
      gname(gs0) != "General SU1 rear strike" and not any("SU1g" in x for x in logs0), (gs0, logs0[-8:]))
check("switch off: 'no helper in time for A1.5' still logged", any("no helper in time for A1.5" in x for x in logs0))

print("--- 3. no win, no reach: he does not go")
t1, logs1, gs1 = run(True, lambda k: scene(k, emen=160))
check("E1.1 with 160 men: no cover (forecast under 2.0)", gname(gs1) != "General SU1 rear strike"
      and not (t1.su1.gen or {}).get("su1g"), gs1)
check("... logged 'SU1g: general A1.1 cannot cover A1.5 against E1.1: forecast'",
      any("cannot cover A1.5 against E1.1: forecast" in x for x in logs1), [x for x in logs1 if "SU1" in x][-4:])
t2, logs2, gs2 = run(True, lambda k: scene(k, gpos=(250, -250)))
check("general 380 m away: no cover, logged 'eta ... over'", gname(gs2) != "General SU1 rear strike"
      and any("cannot cover A1.5" in x and "eta" in x for x in logs2), [x for x in logs2 if "SU1" in x][-4:])

print("--- 4. he leaves the cover")
t3, logs3, _ = run(True)
run(True, lambda k: scene(k, gmen=75 - 3 * (k - 13)), ticks=range(14, 20), t=t3, logs=logs3)
check("he loses 3 men a second: he leaves ('SU1g: he lost ... men in 10 s')",
      any("ends his strike on E1.1 (SU1g: he lost" in x for x in logs3), [x for x in logs3 if "SU1" in x][-4:])
t4, logs4, _ = run(True)
run(True, lambda k: scene(k, extra={"E1.6": (-110, -15, 100), "E1.7": (-90, -15, 100)}), ticks=range(14, 16),
    t=t4, logs=logs4)
check("two strong enemy riders join E1.1: he leaves ('SU1g: forecast ... under 2.0')",
      any("ends his strike on E1.1 (SU1g: forecast" in x for x in logs4), [x for x in logs4 if "SU1" in x][-4:])
t5, logs5, _ = run(True)
st = scene(14, gmen=30)
t5.hist["A1.1"] = [(k, 30) for k in range(0, 15)]
why = RG.leave(t5, st, st["by_id"]["A1.1"], t5.su1.gen, t5.foes(st), 14)
check("his men share under H5_MEN_MIN 0.5: leave reason 'men share'", why and "men share" in why, why)
st = scene(14)
check("a fresh general and a winning forecast: no leave reason", RG.leave(t5, st, st["by_id"]["A1.1"], t5.su1.gen,
      t5.foes(st), 14) is None)
check("a job without the SU1g mark: no leave reason (old SU1 cover unchanged)",
      RG.leave(t5, st, st["by_id"]["A1.1"], {"foe": "E1.1", "for": "A1.5"}, t5.foes(st), 14) is None)

print("--- 5. GEN3 runs: the cover goes first")
logs6 = []
t6 = tactician(logs6)
run(True, ticks=range(12), t=t6, logs=logs6)
t6.__dict__["gen3"] = {"job": {"tid": "E1.2", "t0": 11, "seen": 11}, "back": None, "rest": None, "said": {},
                       "err": False, "last": 11, "ctx": None, "out": None}
t6.gen_strike = ("E1.2", 11)
t6.su1.gen = None
_, _, gs6 = run(True, ticks=range(12, 14), t=t6, logs=logs6)
check("a running GEN3 strike ends: 'SU1g: general A1.1 leaves his GEN3 strike on E1.2 to cover A1.5'",
      any("leaves his GEN3 strike on E1.2 to cover A1.5" in x for x in logs6), [x for x in logs6 if "SU" in x][-5:])
check("... GEN3 job and gen_strike cleared, the general on the SU1 cover",
      t6.gen3["job"] is None and not (t6.gen_strike and t6.gen_strike[0] == "E1.2") and gname(gs6) == "General SU1 rear strike",
      (t6.gen3.get("job"), t6.gen_strike, gs6))

print("--- 6. rider fights only, guards")
st = scene(13)
s_r = {"u": st["by_id"]["A1.5"], "foe": st["by_id"]["E1.1"]}
s_f = {"u": st["by_id"]["A1.2"], "foe": st["by_id"]["E1.2"]}
check("owns: a rider fight yes, a foot fight no", RG.owns(t, s_r) and not RG.owns(t, s_f))
RG.SU1G_ON = False
check("owns: switch off False", not RG.owns(t, s_r))
RG.SU1G_ON = SWITCH
logs7 = []
t7 = tactician(logs7)
check("pick with a broken SU1 object: None and one 'SU1g: error' line",
      RG.pick(t7, st, st["by_id"]["A1.1"], t7.foes(st), object(), 13) is None
      and RG.pick(t7, st, st["by_id"]["A1.1"], t7.foes(st), object(), 13) is None
      and sum("SU1g: error" in x for x in logs7) == 1, logs7)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
