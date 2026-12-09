"""test_twai_h5.py: H5, general rear strike (twai_genstrike.py, hooks in general_strike_target, general_escape,
general_guard_groups and general_groups). Synthetic situations (positions in metres, types from twai_units.json).
H1 is a stub here (break scores set by the test). Start: python test_twai_h5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_tactics as T
import twai_genplus as GNP
import twai_genstrike as GS

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False          # the stub below stands in for tac.h1
T.H5_ON = True           # the package under test (also when the regression runs with the switch off in the file)
GNP.GN1_ON = False       # GN1 (owner 18.11.) attacks the enemy general E1.1 before H5; H5 alone is tested here
__import__("twai_strikelane").GS1_ON = False   # GS1 23.11.: old rear strike groups (strike lanes in test_twai_gs1)


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.2": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.4": ("3c_Sas_Armoured_Indian_War_Elephants", "other"), "E1.5": ("3c_Aux_Archers", "ranged")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None, lost=None):
        self.scores, self.lost = scores or {}, lost or {}

    def score(self, uid):
        return self.scores.get(uid)

    def facts(self, uid):
        return {"lost": self.lost[uid]} if uid in self.lost else {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(scores=None, lost=None, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores if scores is not None else {"E1.1": 60}, lost)
    return t


def base(gen=(0, -70), extra=(), gmen=100, **e11):
    """General behind the line, A1.2 in melee with E1.1 at the front, E1.2 and the lancers E1.3 far away."""
    return [unit("A1.1", gen[0], gen[1], gmen), unit("A1.2", 0, 0), unit("A1.3", 60, 0), unit("A1.4", 0, -60),
            unit("E1.1", 0, 15, **e11), unit("E1.2", 400, 500), unit("E1.3", -700, 700)] + list(extra)


def call(t, tick, us):
    st = scene(tick, us)
    t.observe(st)
    g = st["by_id"]["A1.1"]
    return GS.target(t, st, g, t.foes(st), t.own(st))


# ---- who strikes: the mounted general, enough men
check("Rom_General (role general, category cavalry) is mounted, a foot general (category inf_melee) is not",
      GS.mounted(tactician(), unit("A1.1", 0, 0))
      and not GS.mounted(tactician(), dict(unit("A1.1", 0, 0), type="CiG_Rome_Praetorians", kind="inf")))
t = tactician()
t.h1 = None
check("no H1: PASS (the old strike rules decide)", call(t, 10, base()) is GS.PASS)

# ---- a new strike
logs = []
t = tactician(logs=logs)
r = call(t, 10, base())
check("breaking enemy (60) in melee with the front, 85 m away: rear strike on E1.1, in the tactician's gen_strike",
      r is not GS.PASS and r is not None and r["id"] == "E1.1" and t.gen_strike == ("E1.1", 10), (r, t.gen_strike))
check("... log line 'H5: ... rear strike on E1.1'", any(l.startswith("H5:") and "rear strike on E1.1" in l for l in logs),
      logs)

# ---- no strike
check("break score 49: no H5 strike", call(tactician({"E1.1": 49}), 10, base()) is GS.PASS)
us = base()
us[4] = unit("E1.1", 0, 80)
check("enemy not in melee (65 m before the line): no H5 strike", call(tactician(), 10, us) is GS.PASS)
check("enemy 160 m from the general, or out of sight: no H5 strike",
      call(tactician(), 10, base(gen=(0, -145))) is GS.PASS and call(tactician(), 10, base(visible=False)) is GS.PASS)
check("free enemy cavalry 100 m from the general, or 132 m from the target (170 m from the general): no strike",
      call(tactician(), 10, base()[:6] + [unit("E1.3", -100, -70)]) is GS.PASS
      and call(tactician(), 10, base()[:6] + [unit("E1.3", 130, 40)]) is GS.PASS)
t = tactician()
t.init_men["A1.1"] = 100
check("general at 45 % of his start men (H1 facts) or 40 % of his first seen men: no strike",
      call(tactician(lost={"A1.1": 0.55}), 10, base()) is GS.PASS and call(t, 10, base(gmen=40)) is GS.PASS)
side = base(extra=[unit("E1.2", 30, 20)])
del side[5]
check("clearance (target_safe): another fighting enemy 30 m beside the target: no H5 strike",
      call(tactician({"E1.1": 60, "E1.2": 40}), 10, side) is GS.PASS)
ele = base(extra=[unit("E1.4", 60, 15)])
GS.H5_FC_ON = False   # H5 fix 09.12.: the forecast rightly counts the winning elephant as joiner (0.5): only the target rule here
check("elephant (twai_elephant.is_elephant) in melee with A1.3, break 90: no strike on it; Socii (break 60) taken",
      (lambda r: r is not GS.PASS and r is not None and r["id"] == "E1.1")(
          call(tactician({"E1.1": 60, "E1.4": 90}), 10, ele)), DB.role_of(ele[-1]))
GS.H5_FC_ON = True
t = tactician()
foot = base()
foot[0] = dict(foot[0], type="CiG_Rome_Praetorians", kind="inf")
check("foot general: no H5 strike", call(t, 10, foot) is GS.PASS)

# ---- running strike, end 10 s after the impact (owner 17.11.), back phase, no pause without danger
t = tactician()
call(t, 10, base())
r = call(t, 25, base(gen=(0, 32)))
check("15 s in: the strike goes on", r is not GS.PASS and r is not None and r["id"] == "E1.1", r)
on = [unit("E1.1", 0, 15), unit("E1.2", 5, 40)]
t2 = tactician()
call(t2, 10, base())
r = call(t2, 14, base(extra=[unit("E1.2", 25, 30)])[:5] + [unit("E1.3", -700, 700), unit("E1.2", 25, 30)])
check("running strike: another fighting enemy comes 29 m from the target: strike over, back phase",
      r is None and t2.h5gs.mode == "back" and t2.gen_strike is None, (r, t2.h5gs.mode))
check("... general_escape / guard filter drops only the strike target",
      [e["id"] for e in GS.drop(t, on)] == ["E1.2"], GS.drop(t, on))
r = call(t, 35, base(gen=(0, 32)))
check("10 s after the impact (tick 25): strike over (None: no strike at all), gen_strike cleared, back phase",
      r is None and t.gen_strike is None and t.h5gs.mode == "back", (r, t.gen_strike, t.h5gs.mode))
check("back phase, still at the front: no new strike although the target still breaks",
      call(t, 38, base(gen=(0, -20))) is None)
r = call(t, 40, base(gen=(0, -70)))
check("back behind the line, no danger near: new strike at once (no pause)",
      r is not GS.PASS and r is not None and r["id"] == "E1.1", r)

# ---- danger near: pause
t = tactician()
call(t, 10, base())
call(t, 30, base(gen=(0, 32)))   # impact
call(t, 41, base(gen=(0, 32)))   # 11 s after the impact: strike over
arch = [unit("E1.5", 120, -20)]
r = call(t, 45, base(gen=(0, -70), extra=arch))
check("back behind the line, enemy archers 120 m away (range 152): pause, PASS",
      r is GS.PASS and t.h5gs.mode == "cool", (r, t.h5gs.mode))
check("... still in the pause after 20 s: no H5 strike", call(t, 65, base(extra=arch)) is GS.PASS)
r = call(t, 76, base(extra=arch))
check("... after the pause: rear strike again", r is not GS.PASS and r is not None and r["id"] == "E1.1", r)

# ---- through Tactician.step: rear attack, no escape, no guard on his target
t = tactician()
# OS1 30.11.: E1.1 faces its opponent A1.2 (bearing 180); with bearing 0 A1.2 stood at its rear and OS1 rightly
# moves the general's strike off that held side
t.step(scene(10, base(bearing=180.0)))
grp = {x: g for g in t.last_groups for x in g["units"]}
g1 = grp.get("A1.1") or {}
check("step: phase engage, general attacks E1.1 from the rear (attack_from rear)",
      t.phase in ("engage", "pursuit") and g1.get("task") == "attack" and g1.get("target") == "E1.1"
      and g1.get("attack_from") == "rear", (t.phase, g1))
t.step(scene(15, base(gen=(0, 30))))
grp = {x: g for g in t.last_groups for x in g["units"]}
g1 = grp.get("A1.1") or {}
guards = [g for g in t.last_groups if g["name"].startswith("Guard general") and g.get("target") == "E1.1"]
check("step, general in melee behind E1.1: no escape leg, still the rear strike, no guard unit sent onto E1.1",
      g1.get("task") == "attack" and g1.get("target") == "E1.1" and not guards, (g1, guards))
t.step(scene(31, base(gen=(0, 30))))
t.step(scene(33, base(gen=(0, 30))))
grp = {x: g for g in t.last_groups for x in g["units"]}
g1 = grp.get("A1.1") or {}
check("step, back phase, still in melee with E1.1: a move back behind the own line (no escape leg into the enemy's rear)",
      g1.get("task") == "move" and g1.get("to") and g1["to"][1] < 0, g1)
T.H5_ON = False
t = tactician()
t.step(scene(10, base()))
grp = {x: g for g in t.last_groups for x in g["units"]}
g1 = grp.get("A1.1") or {}
check("switch off: no rear strike (old rules: not on a fighting enemy)",
      not (g1.get("task") == "attack" and g1.get("target") == "E1.1"), g1)
T.H5_ON = True

# ---- H5 fix 09.12. (game test 20261208_111206 B2 11:41:54): the way to the strike ran past the fighting E1.12 (A1.3
# losing to it) and the general fell into melee with it. Scene: E1.2 fights A1.3 25 m beside his way to E1.1.
def lane(gs1=False, **e12):
    us = base()
    us[3] = unit("A1.3", 35, -30)                         # A1.3 in melee with E1.2 beside the way
    us[5] = unit("E1.2", 25, -20, **e12)                  # 43 m from the target (target_safe passes), 25 m off the way
    return us


logs = []
t = tactician({"E1.1": 60}, logs=logs)
check("fix 09.12.: fighting foot E1.2 25 m beside his way: no H5 strike, log names E1.2",
      call(t, 10, lane()) is GS.PASS and t.gen_strike is None
      and any("no rear strike on E1.1: E1.2 fights" in l for l in logs), logs[-3:])
r = call(tactician({"E1.1": 60}), 10, lane(routing=True))
check("fix 09.12.: the same unit routing: the strike starts", r is not GS.PASS and r is not None and r["id"] == "E1.1", r)
GS.H5_WAY_ON = GS.H5_FC_ON = False
r = call(tactician({"E1.1": 60}), 10, lane())
GS.H5_WAY_ON = GS.H5_FC_ON = True
check("fix 09.12.: H5_WAY_ON and H5_FC_ON False: the strike starts as before", r is not GS.PASS and r is not None, r)
t = tactician({"E1.1": 60})
r0 = call(t, 10, base())
us = lane()
us[0] = unit("A1.1", 0, -40)                              # on the way, no impact yet
r1 = call(t, 11, us)
check("fix 09.12.: running strike before the impact, a fighting foot unit near his way: strike ends",
      r0 is not GS.PASS and r0 is not None and r1 is None and t.gen_strike is None, (r1, t.gen_strike))
logs = []
t = tactician({"E1.1": 60, "E1.4": 90}, logs=logs)
call(t, 10, base(extra=[unit("E1.4", 60, 15)]))
check("fix 09.12.: forecast under FC_ALONE_R (winning elephant joins E1.1): no strike, log 'forecast 0.5 under 2.0'",
      t.gen_strike is None and any("no rear strike on E1.1: forecast" in l and "under 2.0" in l for l in logs), logs[-3:])
t = tactician({"E1.1": 60})
t.step(scene(10, lane(bearing=180.0)))
t.step(scene(11, lane(bearing=180.0)))
grp = {x: g for g in t.last_groups for x in g["units"]}
g1 = grp.get("A1.1") or {}
to = g1.get("to") or [0.0, -70.0]
check("fix 09.12., full step: no H5 strike past the fighting E1.2; his order (GEN3 may lead round) keeps 30 m off E1.2",
      not (g1.get("task") == "attack" and g1.get("target") in ("E1.1", "E1.2")) and g1.get("name") != "General rear strike"
      and __import__("twai_strikelane")._seg_dist((25.0, -20.0), (0.0, -70.0), tuple(to)) >= GS.H5_WAY_CLEAR_M, g1)

# ---- H5 fix 09.12. (owner): try every free GS1 side by length, the strike and the movement use the clear one
SLM = __import__("twai_strikelane")
SLM.GS1_ON = True


def sides2(*extra):
    """General at x=30: the right side (75 m) is shorter than the left one (113 m); E1.2/E1.5 parked far away."""
    us = base(gen=(30, -70))
    us[2], us[5] = unit("A1.3", 300, 0), unit("E1.2", 400, 500)
    return us + [unit(*e) if isinstance(e, tuple) else e for e in extra]


logs = []
t = tactician({"E1.1": 60}, logs=logs)
r = call(t, 10, sides2())
check("fix 09.12. sides: both sides clear: the shorter right side is taken, log names it",
      r is not GS.PASS and r is not None and GS.state(t).side == "right"
      and any("rear strike on E1.1" in l and "by the right side" in l for l in logs), (r, logs[-2:]))
blk_r = lambda: sides2(("E1.5", 70, -20))      # fighting foot 18 m beside the right way
logs = []
t = tactician({"E1.1": 60}, logs=logs)
us = sides2(); us[5] = unit("E1.2", 70, -20)
r = call(t, 10, us)
check("fix 09.12. sides: short right way blocked by E1.2, long left way clear: strike by the left side",
      r is not GS.PASS and r is not None and r["id"] == "E1.1" and GS.state(t).side == "left"
      and any("by the left side" in l for l in logs), (r, logs[-2:]))
st = scene(11, us)
g1, t1 = st["by_id"]["A1.1"], st["by_id"]["E1.1"]
call(t, 11, us)
out = SLM.shape(t, st, g1, t1, t.own(st), {"units": ["A1.1"], "target": "E1.1", "attack_from": "rear"})
pos = (out or {}).get("positions") or [{}]
check("fix 09.12. sides: the movement rides the left side too (run-up point x < 0, not the shorter right side)",
      pos[0].get("x", 1.0) < 0, out)
logs = []
t = tactician({"E1.1": 60}, logs=logs)
us = sides2(("E1.5", -25, -35)); us[5] = unit("E1.2", 70, -20)
r = call(t, 10, us)
check("fix 09.12. sides: both ways blocked: no strike, log names a blocker",
      r is GS.PASS and t.gen_strike is None and any("no rear strike on E1.1: E1." in l and "fights within" in l for l in logs),
      (r, logs[-2:]))
SLM.GS1_ON = False

if fails:
    print("RESULT h5: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT h5: OK (0 errors)")
