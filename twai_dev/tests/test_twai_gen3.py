"""test_twai_gen3.py - GEN3: the mounted general strikes the flank or rear of bound enemy foot when his free riders
cannot catch him (twai_genrear.py). Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_gen3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_tactics as T
import twai_genplus as GNP
import twai_genrear as GR3

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
GNP.GN1_ON = False      # GN1 (pinned pikes, one strike) stays out of the step checks, as in test_twai_h5
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("Rom_Equites", "cav"), "A1.6": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.7": ("Rom_Hastati_Early_Allied", "inf"),
         "E1.1": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.4": ("Gre_Hoplites", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None, levels=None, lost=None):
        self.scores, self.levels, self.lost = scores or {}, levels or {}, lost or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {"lost": self.lost[uid]} if uid in self.lost else {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(scores=None, levels=None, lost=None, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "cav"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores if scores is not None else {"E1.2": 20}, levels, lost)
    return t


def base(gen=(0, -70), rider=None, extra=(), gmen=100, bind=True):
    """General behind the line, A1.2 binds the pikes E1.2 at the front (facing the own line), A1.3 on the right."""
    us = [unit("A1.1", gen[0], gen[1], gmen), unit("A1.2", 0, 0 if bind else -80), unit("A1.3", 70, 0),
          unit("A1.4", 0, -60), unit("E1.2", 0, 22)]
    if rider is not None:
        us.append(unit("E1.1", rider[0], rider[1]))
    return us + list(extra)


def call(t, tick, us):
    st = scene(tick, us)
    t.observe(st)
    g = st["by_id"]["A1.1"]
    return GR3.target(t, st, g, t.foes(st), t.own(st)), st


def tid(r):
    return r["id"] if isinstance(r, dict) else ("PASS" if r is GR3.PASS else r)


# ---- (a) no free enemy riders (owner 203230: his general dead or fled): the general strikes the bound pikes
logs = []
t = tactician(logs=logs)
r, _st = call(t, 10, base())
check("no enemy riders on the field: rear strike on the bound pikes E1.2", tid(r) == "E1.2" and t.gen_strike == (
    "E1.2", 10), (tid(r), t.gen_strike, logs[-3:]))
go = [x for x in logs if x.startswith("GEN3: A1.1 strikes")]
check("log: 'GEN3: A1.1 strikes the ... of E1.2 (bound by A1.2, no free enemy riders, back in N s)'",
      go and "E1.2 (bound by A1.2, no free enemy riders, back in" in go[-1], go)

logs = []
t = tactician(logs=logs)
r, _st = call(t, 10, base(rider=(-700, 700)))
go = [x for x in logs if x.startswith("GEN3: A1.1 strikes")]
check("his rider E1.1 far (1000 m): strike, the log names his rider and its time",
      tid(r) == "E1.2" and go and "his riders E1.1" in go[-1] and " s away" in go[-1], (tid(r), go))

t = tactician()
r, _st = call(t, 10, base(rider=(100, 40), extra=[unit("A1.5", 100, 20)]))
t2 = tactician()
r2, _st = call(t2, 10, base(rider=(150, 150))[:-1] + [unit("E1.1", 150, 150, routing=True)])
check("his rider E1.1 near but bound in melee with own A1.5, or routing: strike",
      tid(r) == "E1.2" and tid(r2) == "E1.2", (tid(r), tid(r2)))

# ---- his free rider close: no strike
logs = []
t = tactician(logs=logs)
r, _st = call(t, 10, base(rider=(120, 140)))
no = [x for x in logs if x.startswith("GEN3: no rear strike on E1.2 (E1.1 free")]
check("his free rider E1.1 close (180 m): no strike (PASS, old rules)", r is GR3.PASS and t.gen_strike is None, tid(r))
check("log: 'GEN3: no rear strike on E1.2 (E1.1 free N s away, way back M s)'",
      no and "s away, way back" in no[-1], logs[-3:])

# ---- (b) the target
t = tactician()
r, _st = call(t, 10, base(bind=False))
check("pikes not bound (no own unit in melee with them): no strike", r is GR3.PASS, tid(r))

t = tactician(scores={"E1.3": 20})
r, _st = call(t, 10, base()[:-1] + [unit("E1.3", 0, 22)])
check("bound plain foot, steady (break 20): not worth it, no strike", r is GR3.PASS, tid(r))
t = tactician(scores={"E1.3": 45})
r, _st = call(t, 10, base()[:-1] + [unit("E1.3", 0, 22)])
check("bound plain foot, losing (break 45): strike", tid(r) == "E1.3", tid(r))

t = tactician()
blk = [unit("A1.6", -40, 30), unit("A1.7", 0, 45), unit("A1.3", 40, 30)]
r, _st = call(t, 10, [u for u in base() if u["id"] != "A1.3"] + blk)
check("pikes bound, rear and both flanks taken by own units: no strike (never into the pike front)",
      r is GR3.PASS, tid(r))

t = tactician(scores={"E1.4": 45})
r, st = call(t, 10, base()[:-1] + [unit("E1.4", 0, 22)])
grp = {"name": "General strike", "units": ["A1.1"], "task": "attack", "target": "E1.4", "run": True}
GR3.group(t, grp)
to = grp.get("to") or [0, 0]
check("bound hoplites: strike, the general rides to a run-up point beside or behind them, never in front (z > 22)",
      tid(r) == "E1.4" and grp["name"] == "General GEN3 rear strike" and grp.get("task") == "move" and to[1] > 22,
      (tid(r), grp))

far = base()[:-1] + [unit("E1.2", 240, 22), unit("A1.6", 240, 0)]
t = tactician()
r, _st = call(t, 10, far)
check("bound pikes 230 m from his place (limit %.0f m): no strike" % GR3.GEN3_RADIUS_M, r is GR3.PASS, tid(r))

# ---- (c) the general
t = tactician()
t.observe(scene(5, base()))
r, _st = call(t, 10, base(gmen=55))
t2 = tactician(lost={"A1.1": 0.45})
r2, _st = call(t2, 10, base())
check("general at 55 %% men (first seen) or 55 %% by H1 facts: no strike (needs %.0f %%)" % (100 * GR3.GEN3_MEN_MIN),
      r is GR3.PASS and r2 is GR3.PASS, (tid(r), tid(r2)))
t = tactician(levels={"A1.1": 4})
r, _st = call(t, 10, base())
check("general wavering (H1 level 4): no strike", r is GR3.PASS, tid(r))

# ---- (d) the owner's general rules: 80 m after running clear, GE1 escape wins
t = tactician()
t.gen_esc_last = ("E1.3", 5)
r, _st = call(t, 10, base(extra=[unit("E1.3", 60, 60)]))
check("ran clear from E1.3 5 s ago and E1.3 is 70 m from the target: no strike (keeps 80 m)", r is GR3.PASS, tid(r))
t = tactician()
t.ge1 = {"job": {"seen": 10, "eid": "E1.1"}}
r, _st = call(t, 10, base())
check("a GE1 escape job runs: no strike (GE1 wins)", r is GR3.PASS, tid(r))

# ---- together with a free own rider
logs = []
t = tactician(logs=logs)
r, st = call(t, 10, base(extra=[unit("A1.5", 60, -40)]))
used = {"A1.1"}
mg = GR3.mate_groups(t, st, t.foes(st), used)
go = [x for x in logs if x.startswith("GEN3: A1.1 strikes")]
m0 = mg[0] if mg else {}
p = m0.get("to") or [0, 99]
check("a free own rider A1.5 near: it strikes with him (log 'with A1.5', its group on E1.2, joins used)",
      tid(r) == "E1.2" and go and "with A1.5" in go[-1] and m0.get("name") == "GEN3 mate E1.2" and "A1.5" in used,
      (go, mg))
check("the mate rides to a free side, never in front of the pikes (z > 22)",
      m0.get("task") == "move" and p[1] > 22, m0)
t = tactician()
t.last_groups = [{"name": "Plan: A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.3"}]
r, st = call(t, 10, base(extra=[unit("A1.5", 60, -40)]))
check("a rider with a plan task is not taken as the mate", tid(r) == "E1.2" and GR3.job(t)["mate"] is None,
      GR3.job(t))

# ---- running strike: rider closes in, strike time, drop
logs = []
t = tactician(logs=logs)
call(t, 10, base())
r, _st = call(t, 11, base(gen=(0, 46)))
check("running: at the rear of E1.2 he stays on it; drop() takes E1.2 out of his escape and guard lists",
      tid(r) == "E1.2" and GR3.drop(t, [{"id": "E1.2"}, {"id": "E1.1"}]) == [{"id": "E1.1"}], tid(r))
GR3.GEN3C_ON = False   # GEN3c (fix 05.12.) keeps a hit strike for this 20 s rider: today's rule pinned here
r, _st = call(t, 12, base(gen=(0, 46), rider=(60, 120)))
GR3.GEN3C_ON = True
check("running: his free rider E1.1 comes close: the strike ends, he rides back (None, log 'ends the rear strike')",
      r is None and t.gen_strike is None and any("ends the rear strike on E1.2 (E1.1 free" in x for x in logs),
      (tid(r), logs[-2:]))
t = tactician()
call(t, 10, base())
call(t, 11, base(gen=(0, 46)))
r, _st = call(t, 11 + GR3.GEN3_STRIKE_S, base(gen=(0, 46)))
check("running: %d s after the impact the strike is over (None, back phase)" % GR3.GEN3_STRIKE_S,
      r is None and GR3.job(t) is None, tid(r))

# ---- through Tactician.step: GEN3 group, no escape leg, no guard on his target; switch off gives today
t = tactician()
t.step(scene(10, base()))
grp = {x: g for g in t.last_groups for x in g["units"]}
g1 = grp.get("A1.1") or {}
check("step: the general's group is 'General GEN3 rear strike' on E1.2 (a move to a free side first)",
      g1.get("name") == "General GEN3 rear strike" and (g1.get("target") == "E1.2" or g1.get("task") == "move"), g1)
t.step(scene(11, base(gen=(0, 46))))
grp = {x: g for g in t.last_groups for x in g["units"]}
g1 = grp.get("A1.1") or {}
guards = [g for g in t.last_groups if g["name"].startswith("Guard general") and g.get("target") == "E1.2"]
check("step, in melee at the rear of E1.2: still the GEN3 attack, no escape leg, no guard sent onto E1.2",
      g1.get("name") == "General GEN3 rear strike" and g1.get("task") == "attack" and g1.get("target") == "E1.2"
      and not guards, (g1, guards))
GR3.GEN3_ON = False
t = tactician()
r, _st = call(t, 10, base())
t.step(scene(11, base()))
grp = {x: g for g in t.last_groups for x in g["units"]}
g1 = grp.get("A1.1") or {}
check("switch off: target() is PASS and the step gives no strike on the bound pikes (today)",
      r is GR3.PASS and not str(g1.get("name", "")).startswith("General GEN3") and g1.get("target") != "E1.2", g1)
GR3.GEN3_ON = True

# ---- fix 01.12. (GEN3R_ON, game test 20261201_182202): relief of an outnumbered own unit first ------------------
import twai_arbclaim as ACL  # noqa: E402
import twai_cmdroute as CR  # noqa: E402
GR3.GEN3R_ON = True   # the fix under test (the regression may run the file with the switch off)


def relief_scene():
    """A1.3 fights E1.4 at its front and E1.3 in its rear (outnumbered); A1.2 binds the pikes E1.2."""
    return base(extra=(unit("E1.4", 70, 22), unit("E1.3", 70, -20, bearing=0.0)))


def sweep(t, now):
    t.__dict__["_cs1"] = {"mode": "A", "tick": now, "u": {"A1.1": ("ahead", "E1.1", False)}}


logs = []
t = tactician(logs=logs)
r, st = call(t, 10, relief_scene())
check("relief: E1.3 in the rear of the outnumbered A1.3 is struck before the bound pikes E1.2", tid(r) == "E1.3",
      (tid(r), logs[-4:]))
check("log: 'GEN3: A1.1 strikes ... E1.3 (bound by A1.3, ..., relief of the outnumbered A1.3)'",
      any(x.startswith("GEN3: A1.1 strikes") and "E1.3 (bound by A1.3" in x and "relief of the outnumbered A1.3" in x
          for x in logs), logs[-3:])
check("relief(): only the enemy outside the front cone of the outnumbered unit (E1.4 at its front is no relief)",
      sorted(GR3.relief(t, st, st["by_id"]["A1.1"], t.foes(st), t.own(st))) == ["E1.3"])
GR3.GEN3R_ON = False
logs = []
t = tactician(logs=logs)
r, st = call(t, 10, relief_scene())
check("switch GEN3R_ON off: the old choice (bound pikes E1.2), relief() empty", tid(r) == "E1.2"
      and GR3.relief(t, st, st["by_id"]["A1.1"], t.foes(st), t.own(st)) == {}, tid(r))
GR3.GEN3R_ON = True
SAVE8 = CR.CMD8A_ON
CR.CMD8A_ON = True
logs = []
t = tactician(logs=logs)
sweep(t, 10)
r, st = call(t, 10, relief_scene())
check("CS1 sweep drives him but a relief is open: CMD8 does not hand him to the sweep, the relief strike starts",
      tid(r) == "E1.3" and not any("CMD8: GEN3 yields A1.1" in x for x in logs), (tid(r), logs[-4:]))
got = []
for k in (11, 12, 13):
    sweep(t, k)
    got.append(tid(call(t, k, relief_scene())[0]))
check("the running relief strike keeps its target while the sweep stays on (3 ticks)", got == ["E1.3"] * 3,
      (got, logs[-3:]))
logs = []
t = tactician(logs=logs)
sweep(t, 10)
r, st = call(t, 10, base())
check("no relief open: the sweep still holds him ('his leader cavalry holds him', old rule)", r is GR3.PASS
      and any("his leader cavalry holds him" in x for x in logs), (tid(r), logs[-3:]))
logs = []
t = tactician(logs=logs)
ACL.write(t, "A1.1", "GE2", "General GE2", 10)
r, st = call(t, 10, relief_scene())
check("safety: a GE2 claim still holds him with a relief open (no strike)", r is GR3.PASS, (tid(r), logs[-3:]))
CR.CMD8A_ON = SAVE8
logs = []
t = tactician(logs=logs)
err = None
try:
    t.step(scene(10, relief_scene()))
except Exception as e:  # noqa: BLE001
    err = "%s: %s" % (type(e).__name__, e)
g1 = {x: g for g in t.last_groups for x in g["units"]}.get("A1.1") or {}
check("step guard: relief scene through Tactician.step, no exception, no GEN3 error, strike line and group on E1.3",
      err is None and not any("GEN3: error" in x for x in logs) and any(x.startswith("GEN3: A1.1 strikes") and "E1.3"
                                                                      in x for x in logs)
      and g1.get("name") == "General GEN3 rear strike", (err, g1, [x for x in logs if "GEN3" in x][:4]))


if fails:
    print("RESULT gen3: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT gen3: OK (0 errors)")
