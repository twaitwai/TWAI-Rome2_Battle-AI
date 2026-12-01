"""test_twai_mc1.py - MC1: missile cavalry forward only with cavalry cover against fast enemy cavalry
(twai_mcavcover.py, hook at the end of twai_skirmevade.apply, OWNERS row in twai_arbiter). Synthetic states
(positions in metres, types from twai_units.json): line 1 at z 0, fwd +z, so the line front lies 40 m from the
anchor and a rider is forward beyond z 60. Start: python twai_dev/tests/test_twai_mc1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbiter as ARB
import twai_mcavcover as MCC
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


# A1.5 Campanian riders (missile_cav, run 7.0), A1.4 and A1.6 Equites (shock_cav), E1.6 Armoured Steppe Lancers
# (shock_cav, run 7.0: fast), E1.7 Noble Steppe Cataphracts (shock_cav, run 5.6: slow), E1.2 citizen foot.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Equites", "cav"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("Rom_Equites", "cav"),
         "E1.6": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "E1.7": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right",
               "A1.6": "hammer_left"}
    t.phase, t.phase_since = "advance", 0
    t.gabil.avail, t.gabil.known = {}, True
    return t


def scene(tick, us, phase="battle"):
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}}


def base(rider=(60, 200), cover=(-80, -20), **extra):
    us = [unit("A1.1", 0, -120, 40), unit("A1.2", -25, 0, 150), unit("A1.3", 25, 0, 150),
          unit("A1.5", rider[0], rider[1], ammo=200.0)]
    if cover is not None:
        us.append(unit("A1.4", *cover))
    for k, p in extra.items():
        us.append(unit(k.replace("_", "."), *p))
    return us


def full(t, tick, us):
    """One Tactician.step; returns ({uid: group}, groups)."""
    t.step(scene(tick, us))
    gs = t.last_groups or []
    return {x: g for g in gs for x in g["units"]}, gs


def direct(t, tick, us, groups, phase="battle"):
    """MC1 alone on a copy of groups (the hook's call). Returns ({uid: group}, groups)."""
    st = scene(tick, us, phase)
    t.tick, t.notes = tick, {}
    gs = copy.deepcopy(groups)
    MCC.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g.get("units") or []}, gs


def mc(logs):
    return [x for x in logs if x.startswith("MC1")]


FWD = {"name": "Hammer right", "units": ["A1.5"], "task": "move", "to": [60.0, 250.0], "shape": "free",
       "positions": [{"unit": "A1.5", "x": 60.0, "z": 250.0}], "face": [60.0, 400.0], "run": True}
REST = {"name": "others", "units": ["A1.1", "A1.2", "A1.3", "A1.4", "A1.6"], "task": "halt"}

OLD_ON = MCC.MC1_ON
MCC.MC1_ON = True   # pinned on for the checks (one switch off check pins False), restored at the end
__import__("twai_cavsweep").CS1_ON = False   # CS1 22.11.: on superiority the cover rider hunts; MC1 scenes pin it off

print("--- 1. constants, owner table")
check("constants 60, 0.5, 40, 80, 10; OWNERS: Cover MC1 is MC1, class safety", (
    MCC.MC1_FWD_M, MCC.MC1_SPEED_PAD, MCC.MC1_COVER_M, MCC.MC1_ENGAGE_M, MCC.MC1_FREE_S) == (60, 0.5, 40, 80, 10)
      and ARB.owner_of("Cover MC1 A1.5") == ("MC1", "safety") and ARB.owner_of("Cover MC1 back A1.5") == (
    "MC1", "safety"))

print("--- 2. forward rider, fast enemy cavalry: cover (Tactician.step)")
logs = []
tac = tactician(logs)
gof, gs = full(tac, 100, base(E1_6=(150, 420), E1_2=(0, 400)))
g = gof.get("A1.4") or {}
check("A1.4 gets the group Cover MC1 A1.5 (move)", g.get("name") == "Cover MC1 A1.5" and g.get("task") == "move", g)
check("log line once per change", mc(logs) == ["MC1: A1.4 covers missile cavalry A1.5 against E1.6 "
                                               "(as fast, 7.0 vs 7.0 m/s)"], mc(logs))
fwd, lat = tac.axes()
to = g.get("to") or [0, 0]
rel = (to[0] - 60.0, to[1] - 200.0)
check("cover point 40 m from the rider, behind it, on the side of E1.6",
      abs(T.dist(to, (60, 200)) - 40.0) <= 5.0 and T.dot(rel, fwd) < 0 and T.dot(rel, lat) > 0, (to, fwd))
check("run to the point (farther than 60 m)", g.get("run") is True, g)
c = (tac.__dict__.get("arb") or {}).get("A1.4") or {}
check("claim of the cover: src MC1, class safety, prio 60", (c.get("src"), c.get("cls"), c.get("prio")) == (
    "MC1", "safety", 60), c)
check("the rider keeps its own group", not str((gof.get("A1.5") or {}).get("name")).startswith("Cover MC1"),
      gof.get("A1.5"))

print("--- 3. slower enemy cavalry, switch off")
logs2 = []
tac2 = tactician(logs2)
gof, gs = full(tac2, 100, base(E1_7=(150, 420), E1_2=(0, 400)))
check("slower enemy (5.6 < 7.0 - 0.5): no cover, no MC1 line", not any(
    str(x["name"]).startswith("Cover MC1") for x in gs) and not mc(logs2), mc(logs2))
MCC.MC1_ON = False
logs3, logs4 = [], []
tac3, tac4 = tactician(logs3), tactician(logs4)
gof_off, gs_off = full(tac3, 100, base(E1_6=(150, 420), E1_2=(0, 400)))
MCC.MC1_ON = True
gof_ref, gs_ref = full(tac4, 100, base(E1_6=(150, 420), E1_2=(0, 400)))
ref = [x for x in gs_ref if not str(x["name"]).startswith("Cover MC1")]
check("switch off: no cover, no MC1 line, A1.4 keeps its old group", not mc(logs3) and not any(
    str(x["name"]).startswith("Cover MC1") for x in gs_off) and (gof_off.get("A1.4") or {}).get("name") != "Cover MC1 A1.5",
      gof_off.get("A1.4"))
check("switch off: the other groups equal those with the switch on", [x["name"] for x in gs_off if "A1.4" not in x[
    "units"]] == [x["name"] for x in ref if "A1.4" not in x["units"]], ([x["name"] for x in gs_off], [x["name"] for x in ref]))

print("--- 4. no free own cavalry: pulled back; untouched cases")
logs5 = []
tac5 = tactician(logs5)
us = base(cover=None, E1_6=(150, 420), E1_2=(0, 400))
gof, gs = direct(tac5, 100, us, [FWD, dict(REST, units=["A1.1", "A1.2", "A1.3"])])
g = gof.get("A1.5") or {}
lim = tac5.anchor[1] + 40.0 + 60.0
check("no cover: the forward target is pulled back to 60 m beyond the line front (x kept)",
      g.get("name") == "Cover MC1 back A1.5" and abs(g["to"][1] - lim) < 0.5 and g["to"][0] == 60.0, g)
check("the general A1.1 is never the cover", (gof.get("A1.1") or {}).get("name") == "others", gof.get("A1.1"))
gof, gs = direct(tac5, 101, us, [FWD, dict(REST, units=["A1.1", "A1.2", "A1.3"])])
check("pull log line once: stays within 60 m of the line", mc(logs5) == [
    "MC1: A1.5 stays within 60 m of the line: no cover against E1.6"], mc(logs5))
melee = base(cover=None, E1_6=(150, 420), E1_2=(60, 215))
gof, _ = direct(tactician([]), 100, melee, [FWD])
check("rider in melee: untouched", gof["A1.5"]["name"] == "Hammer right", gof["A1.5"])
ev = dict(FWD, name="Escape SV1 A1.5")
gof, _ = direct(tactician([]), 100, us, [ev])
check("SV1 evade group: untouched", gof["A1.5"]["name"] == "Escape SV1 A1.5", gof["A1.5"])
cl = dict(FWD, name="Claude: raid the camp")
gof, _ = direct(tactician([]), 100, us, [cl])
check("Claude directive: untouched", gof["A1.5"]["name"] == "Claude: raid the camp", gof["A1.5"])

SHOOT = {"name": "Plan task A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True,
         "keep_range_m": 70, "on_target_lost": "nearest"}
logs_f = []
tac_f = tactician(logs_f)
direct(tac_f, 100, us, [SHOOT, dict(REST, units=["A1.1", "A1.2", "A1.3"])])
gof, _ = direct(tac_f, 101, us, [SHOOT, dict(REST, units=["A1.1", "A1.2", "A1.3"])])
logs_g = []
gof_g, _ = direct(tactician(logs_g), 100, base(cover=(40, 120), E1_6=(150, 420), E1_2=(0, 400)),
                  [SHOOT, REST])
check("SK1 fire attack (owner A): not pulled back, logged once; with a free rider a cover still comes",
      gof["A1.5"]["name"] == "Plan task A1.5" and mc(logs_f) == [
          "MC1: A1.5 in a fire attack: no cover against E1.6, skirmish mode evades"]
      and gof_g["A1.5"]["name"] == "Plan task A1.5" and (gof_g.get("A1.4") or {}).get("name") == "Cover MC1 A1.5",
      (mc(logs_f), mc(logs_g)))

print("--- 5. candidates: directive skipped, nearest taken, attack within 80 m")
logs6 = []
tac6 = tactician(logs6)
us6 = base(cover=(40, 120), A1_6=(-120, -20), E1_6=(150, 420))
gof, gs = direct(tac6, 100, us6, [FWD, {"name": "Claude: hold the ford", "units": ["A1.4"], "task": "halt"},
                                  dict(REST, units=["A1.1", "A1.2", "A1.3", "A1.6"])])
check("A1.4 in a Claude directive is no cover, the next one A1.6 is",
      gof["A1.4"]["name"].startswith("Claude:") and gof["A1.6"]["name"] == "Cover MC1 A1.5", (gof["A1.4"], gof["A1.6"]))
logs7 = []
tac7 = tactician(logs7)
us7 = base(cover=(40, 150), A1_6=(-120, -20), E1_6=(120, 250))
gof, gs = direct(tac7, 100, us7, [FWD, REST])
g = gof.get("A1.4") or {}
check("nearest cover A1.4 attacks E1.6 within 80 m of the rider (run)",
      g.get("task") == "attack" and g.get("target") == "E1.6" and g.get("run") is True and
      (gof.get("A1.6") or {}).get("name") == "others", g)

print("--- 6. end rules")
logs8 = []
tac8 = tactician(logs8)
us8 = base(cover=(40, 120), E1_6=(150, 420))
direct(tac8, 100, us8, [FWD, REST])
back = base(rider=(60, 40), cover=(40, 120), E1_6=(150, 420))
gof, _ = direct(tac8, 101, back, [dict(FWD, to=[60.0, 30.0], positions=[{"unit": "A1.5", "x": 60.0, "z": 30.0}]), REST])
check("rider back within 60 m of the line: cover over, claim released",
      "MC1: cover A1.4 over (A1.5 back within 60 m of the line)" in logs8 and gof["A1.4"]["name"] == "others"
      and "A1.4" not in (tac8.__dict__.get("arb") or {}), mc(logs8))
logs9 = []
tac9 = tactician(logs9)
direct(tac9, 100, us8, [FWD, REST])
gone = base(cover=(40, 120), E1_6=(150, 420))
gone[-1]["routing"] = True
for tk in range(101, 110):
    gof, _ = direct(tac9, tk, gone, [FWD, REST])
held = gof["A1.4"]["name"] == "Cover MC1 A1.5"
gof, _ = direct(tac9, 110, gone, [FWD, REST])
check("danger gone: cover kept 9 s, over after 10 s", held and gof["A1.4"]["name"] == "others" and
      "MC1: cover A1.4 over (no fast enemy cavalry for 10 s)" in logs9, mc(logs9))
logs10 = []
tac10 = tactician(logs10)
direct(tac10, 100, us8, [FWD, REST])
ge = {"name": "Guard general GE1 A1.1", "units": ["A1.4"], "task": "move", "to": [0.0, -110.0]}
gof, _ = direct(tac10, 101, us8, [FWD, ge, dict(REST, units=["A1.1", "A1.2", "A1.3"])])
check("cover needed for an emergency (GE1): cover over, GE1 group untouched",
      gof["A1.4"]["name"] == "Guard general GE1 A1.1" and any("cover A1.4 over (needed by GE1)" in x for x in logs10),
      mc(logs10))

print("--- 7. siege, deployment, no raise")
logs11 = []
tac11 = tactician(logs11)
direct(tac11, 100, us8, [FWD, REST])
tac11.siege_def = lambda: True
gs0 = [FWD, REST]
gof, gs = direct(tac11, 101, us8, gs0)
gof, gs2 = direct(tactician([]), 100, us8, gs0, phase="deploy")
check("siege and deployment: groups unchanged, a running cover is over in the siege",
      gs == gs0 and gs2 == gs0 and "MC1: cover A1.4 over (siege)" in logs11, (mc(logs11), gs2))
logs12 = []
tac12 = tactician(logs12)
tac12.axes = None
try:
    direct(tac12, 100, us8, [FWD, REST, {"name": "bad", "units": None}])
    MCC.apply(tac12, {"tick": 3}, [], None)
    raised = False
except Exception as ex:  # noqa: BLE001
    raised = ex
check("no raise on bad input, one MC1 error line", raised is False and len(
    [x for x in logs12 if x.startswith("MC1: error")]) == 1, (raised, logs12))
logs13 = []
tac13 = tactician(logs13)
gof, gs = full(tac13, 100, base(E1_6=(150, 420), E1_2=(0, 400)))
import twai_skirmevade as SV  # noqa: E402
check("the hook sits in SV.apply (MC1 runs after SV1's evade groups)",
      "MCC.apply" in open(SV.__file__, encoding="utf-8").read() and (gof.get("A1.4") or {}).get("name") == "Cover MC1 A1.5")

MCC.MC1_ON = OLD_ON
print("%d checks, %d FAIL" % (count[0], len(fails)))
raise SystemExit(len(fails))
