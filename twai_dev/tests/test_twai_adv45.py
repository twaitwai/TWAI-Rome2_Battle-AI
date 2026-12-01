"""test_twai_adv45.py - ADV45: Claude's missile and rider orders become hints for TWAI's own roles (twai_advhint.py,
hooks in Tactician.directive_groups and briefing, twai_plantask._groups / locked / spare, twai_plancheck._check,
twai_planbrief.row, twai_startplan.missile_focus_m / focus_bonus). Scenes after session 20261201_000321: A1.10 (javelin
foot) shot from inside a melee for 3 min under a PT1 task; A1.5 (javelin riders) "ride down E1.4" became a 70 m
"Claude:" shoot group. Positions in metres, types from twai_units.json. Full steps with the switch off and on.
Start: python twai_dev\\tests\\test_twai_adv45.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import os

import twai_advhint as ADH
import twai_plancheck as PTC
import twai_plantask as PT
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
CHECKS = [0]
SWITCH = ADH.ADV45_ON      # the regression may run this file with the switch off: the package checks pin it
PT.PT1_ON = True
import twai_shieldside as MSH   # MSH1 (01.12.): its shield metres in missile_focus_m and its half range keep
MSH.MSH1_ON = False             # range change the exact hint metres and the 70 m evidence measured here: pinned off


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati", "inf"), "A1.3": ("Rom_Hastati", "inf"),
         "A1.5": ("Gre_Colchis_Scout_Cav", "cav"), "A1.6": ("Rom_Equites", "cav"), "A1.10": ("Rom_Velites", "inf"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.3": ("Gre_Hoplites", "inf"), "E1.4": ("Gre_Helot_Javelinmen", "ranged"),
         "E1.5": ("Rom_Hastati", "inf")}
# own line at z 20 facing north (+z); his foot in melee with it at z 42; A1.10 in melee with E1.4 (the evidence)
MELEE = {"A1.1": (0, -150, 0), "A1.2": (0, 20, 0), "A1.3": (60, 20, 0), "A1.10": (-60, 20, 0), "A1.5": (-250, -60, 0),
         "A1.6": (250, -60, 0), "E1.1": (150, 400, 180), "E1.3": (0, 42, 180), "E1.4": (-60, 40, 180),
         "E1.5": (60, 42, 180)}
# before contact: E1.3 (armoured, javelin bonus -40) at 120 m, E1.4 at 160 m from A1.10 behind the line
FAR = dict(MELEE, **{"A1.10": (-60, 0, 0), "E1.3": (-60, 120, 180), "E1.4": (-60, 160, 180), "E1.5": (60, 160, 180)})
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.10": "missile", "A1.5": "hammer_left",
         "A1.6": "hammer_right"}
TASKS = [{"unit": "A1.10", "action": "shoot", "target": "E1.4", "then": "E1.5"},
         {"unit": "A1.6", "action": "attack", "target": "E1.4", "then": "E1.5"}]
AMMO = {"A1.5": {"ammo": 6}, "A1.10": {"ammo": 6}}


def unit(uid, x, z, b, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b, "men": 150,
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid in ("A1.1", "E1.1"),
         "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=MELEE, kw=AMMO):
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, tasks=(), phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.roles = dict(ROLES)
    t.phase, t.phase_since = phase, 0
    t.set_plan({"intent": "x", "keep_plan": False, "posture": "attack",
                "roles": [{"unit": u, "role": r} for u, r in ROLES.items()], "tasks": list(tasks)}, scene(10))
    t.phase = phase
    return t


def run(t, k0, n, pos=MELEE, kw=AMMO):
    st = None
    for k in range(k0, k0 + n):
        st = scene(k, pos, kw)
        t.step(st, {})
    return st, {u: g for g in t.last_groups for u in g["units"]}


def claude(g):
    return str((g or {}).get("name") or "").startswith(("Claude:", "Plan:"))


# ---- control, switch off: the evidence of session 20261201_000321
ADH.ADV45_ON = False
logs = []
t = tactician(logs, TASKS)
t.directives = {"A1.5": ({"action": "attack", "target": "E1.4"}, 100, 10)}
st, gof = run(t, 11, 3)
g = gof.get("A1.10") or {}
check("control, switch off: A1.10 in melee with E1.4 keeps its 'Plan: A1.10' shoot group (70 m, the evidence)",
      g.get("name") == "Plan: A1.10" and g.get("keep_range_m") == PT.PT1_KEEP_M and t.contacts(
          st["by_id"]["A1.10"], [st["by_id"]["E1.4"]]), g)
check("control, switch off: 'ride down E1.4' for A1.5 is a 'Claude: A1.5' shoot group from 70 m",
      (gof.get("A1.5") or {}).get("name") == "Claude: A1.5" and gof["A1.5"].get("keep_range_m") == 70, gof.get("A1.5"))
check("control, switch off: A1.6 rides a 'Plan: A1.6' group, both tasks locked, no ADV45 line, no tac._adv45",
      (gof.get("A1.6") or {}).get("name") == "Plan: A1.6" and PT.locked(t, st) == {"A1.6", "A1.10"}
      and not any("ADV45" in x for x in logs) and "_adv45" not in t.__dict__, (gof.get("A1.6"), PT.locked(t, st)))

# ---- full step, switch on: the same scene
ADH.ADV45_ON = True
logs = []
t = tactician(logs, TASKS)
t.directives = {"A1.5": ({"action": "attack", "target": "E1.4"}, 100, 10)}
st, gof = run(t, 11, 3)
foes = t.foes(st)
by = st["by_id"]
tk = PT.state(t)["tasks"]
check("full step on: no 'Claude:' or 'Plan:' group for A1.10, A1.5, A1.6 (they fall under the normal rules)",
      not any(claude(gof.get(u)) for u in ("A1.10", "A1.5", "A1.6")), {u: (gof.get(u) or {}).get("name")
                                                                          for u in ("A1.10", "A1.5", "A1.6")})
check("full step on: A1.10 is led by its engine missile role ('Missiles A1.10'), task status 'hint'",
      str((gof.get("A1.10") or {}).get("name")).startswith("Missiles") and tk["A1.10"]["status"] == ADH.STATUS,
      (gof.get("A1.10"), tk["A1.10"]["status"]))
check("full step on: A1.10's hint: 120 m off the distance for E1.4, 40 m for its 'then' E1.5, none for E1.3",
      SP.missile_focus_m(t, by["A1.10"], by["E1.4"], foes) == ADH.ADV45_MISSILE_M
      and SP.missile_focus_m(t, by["A1.10"], by["E1.5"], foes) == ADH.ADV45_THEN_M
      and SP.missile_focus_m(t, by["A1.10"], by["E1.3"], foes) == 0.0,
      [SP.missile_focus_m(t, by["A1.10"], by[e], foes) for e in ("E1.4", "E1.5", "E1.3")])
check("full step on: converted tasks lock nothing, are no SU1 spares, no NR1 melee exit, no PT2 off-task line",
      PT.locked(t, st) == set() and PT.spare(t, st) == set() and PT.nr_free(t, st) == set()
      and not any("off its plan task" in x for x in logs), (PT.locked(t, st), PT.spare(t, st), PT.nr_free(t, st)))
want = dict(T.Tactician.free_group("A1.6", "E1.4", "hammer"))
check("full step on: A1.6's attack task is TWAI's rear job (free_group 'hammer', group 'Flank A1.6'), status 'hint'",
      all((gof.get("A1.6") or {}).get(k) == v for k, v in want.items()) and tk["A1.6"]["status"] == ADH.STATUS
      and t.assign.get("A1.6", (None,))[0] == "E1.4", (gof.get("A1.6"), want, tk["A1.6"]["status"]))
check("full step on: A1.5 (javelins left) keeps Claude's directive in tac.directives, its hammer role leads it",
      "A1.5" in t.directives and (gof.get("A1.5") or {}).get("name", "").startswith("Hammer"), gof.get("A1.5"))
check("full step on: A1.5's hint in the hammer pick (focus_bonus): +60 for E1.4, nothing for E1.3",
      SP.focus_bonus(t, by["A1.5"], by["E1.4"], foes) == ADH.ADV45_HAMMER
      and SP.focus_bonus(t, by["A1.5"], by["E1.3"], foes) == 0.0,
      [SP.focus_bonus(t, by["A1.5"], by[e], foes) for e in ("E1.4", "E1.3")])
pb = PTC.brief_lines(t, st)
check("briefing: 'A1.10: shoot E1.4 then E1.5 (plan 1) | hint, the engine executes (missile focus)' and A1.6's row",
      "  A1.10: shoot E1.4 then E1.5 (plan 1) | hint, the engine executes (missile focus)" in pb
      and "  A1.6: attack E1.4 (plan 1) | hint, the engine executes (TWAI's rear job)" in pb, pb)
bl = t.briefing(st, ["test"])
bl = "\n".join(bl) if isinstance(bl, list) else str(bl)
check("briefing: HINTS block 'A1.5: attack E1.4 (directive) | hint, the engine executes (missile focus)'",
      "  A1.5: attack E1.4 (directive) | hint, the engine executes (missile focus)" in bl
      and ADH.brief_lines(t, st)[0].startswith("HINTS"), ADH.brief_lines(t, st))
al = [x for x in logs if x.startswith("ADV45: ")]
check("one 'ADV45:' line per unit and target over 3 ticks, no 'ADV45 error'",
      len(al) == 3 and "ADV45: A1.10 task E1.4 then E1.5 is a hint: the engine's missile roles shoot, Claude's target "
      "first" in al and not any("ADV45 error" in x for x in logs), al)

# ---- javelin riders out of javelins: the hint becomes TWAI's rear job (b)
st, gof = run(t, 14, 1, kw={"A1.5": {"ammo": 0}, "A1.10": {"ammo": 6}})
want = dict(T.Tactician.free_group("A1.5", "E1.4", "hammer"))
check("A1.5 out of javelins: Claude's directive on E1.4 becomes TWAI's rear job ('Flank A1.5', attack_from rear)",
      all((gof.get("A1.5") or {}).get(k) == v for k, v in want.items()) and "A1.5" in t.directives
      and any(x.startswith("HS1: A1.5 on E1.4") for x in logs), gof.get("A1.5"))

# ---- (c) expiry: the hint lives as long as its directive or task, with their timers
t.directives = {}
st, gof = run(t, 15, 1)
check("expiry: the directive ends -> no hint for A1.5 in the next tick, no HINTS block",
      SP.focus_bonus(t, st["by_id"]["A1.5"], st["by_id"]["E1.4"], t.foes(st)) == 0.0 and ADH.brief_lines(t, st) == [],
      ADH.brief_lines(t, st))
PT.state(t)["tasks"]["A1.10"]["until"] = 15
st, gof = run(t, 16, 1)
check("expiry: A1.10's task time is up (PT1 until) -> part 2 on E1.5, the hint follows (E1.5 120 m, E1.4 none)",
      SP.missile_focus_m(t, st["by_id"]["A1.10"], st["by_id"]["E1.5"], t.foes(st)) == ADH.ADV45_MISSILE_M
      and SP.missile_focus_m(t, st["by_id"]["A1.10"], st["by_id"]["E1.4"], t.foes(st)) == 0.0
      and PT.current(PT.state(t)["tasks"]["A1.10"]) == "E1.5", PT.state(t)["tasks"]["A1.10"])

# ---- the pick itself, before contact (pre-engage pref): Claude's target over the engine's nearer pick
T_MC = T.MCOVER_ON
T.MCOVER_ON = False   # MS1 cover would hold A1.10 back (safety keeps priority); this check looks at the pick only
picks = {}
for d in (None, "E1.4"):
    t = tactician([], phase="advance")
    if d:
        t.directives = {"A1.10": ({"action": "attack", "target": d}, 100, 10)}
    st, gof = run(t, 11, 3, FAR)
    picks[d] = (gof.get("A1.10") or {}).get("target"), t.phase
T.MCOVER_ON = T_MC
check("pre-engage pick: without a hint A1.10 shoots E1.3 (120 m, armoured), with Claude's E1.4 it shoots E1.4",
      picks[None] == ("E1.3", "advance") and picks["E1.4"] == ("E1.4", "advance"), picks)

# ---- unchanged: the general, sieges, foot, hold_off
logs = []
t = tactician(logs)
t.directives = {"A1.1": ({"action": "attack", "target": "E1.4"}, 100, 10)}
st = scene(11)
t.tick = 11
t.observe(st)
gs = {g["units"][0]: g for g in t.directive_groups(st, t.foes(st), set())}
check("the general: no hint, his directive keeps the old path (GN1 / GW3 / GH5), no ADV45 line",
      ADH.kind(t, st["by_id"]["A1.1"]) is None and (gs.get("A1.1") is None or gs["A1.1"]["name"] == "Claude: A1.1")
      and not any("ADV45" in x for x in logs), (gs.get("A1.1"), logs[-3:]))
t.battle = {"kind": "siege", "ai": "defender"}
x = st["by_id"]["E1.4"]
check("siege: no conversion (directive False, plan task None, not unlocked): the old groups stay",
      not ADH.directive(t, st, st["by_id"]["A1.10"], x)
      and ADH.plan(t, st, st["by_id"]["A1.6"], x, {"kind": "attack", "part": 1, "then": None}) is None
      and not ADH.unlocked(t, st, "A1.6", {"kind": "attack", "group": True}), t.__dict__.get("_adv45"))
t.battle = None
check("foot line units and hold_off tasks: no conversion (ADV6 later)",
      ADH.kind(t, st["by_id"]["A1.2"]) is None
      and ADH.plan(t, st, st["by_id"]["A1.10"], x, {"kind": "hold_off", "part": 1, "then": None}) is None, "")

# ---- review fix 01.12. (iv3 scene 4, I4): no charge job from a hint on a spear or pike unit (E1.5 Rom_Hastati)
logs = []
t = tactician(logs)
t.directives = {"A1.5": ({"action": "attack", "target": "E1.5"}, 100, 10)}
st, gof = run(t, 11, 2)
by, foes = st["by_id"], t.foes(st)
pg = ADH.plan(t, st, by["A1.6"], by["E1.5"], {"kind": "attack", "part": 1, "then": None})
check("spear target: a rider's plan task makes no 'Flank' rear job (False, 'spear target dropped'); javelin rider "
      "A1.5's directive only throws by the hint (missile metres 120, hammer bonus 0)",
      pg is False and "spear target dropped" in ADH.brief(t, "A1.6")
      and SP.focus_bonus(t, by["A1.5"], by["E1.5"], foes) == 0.0
      and SP.missile_focus_m(t, by["A1.5"], by["E1.5"], foes) == ADH.ADV45_MISSILE_M
      and not claude(gof.get("A1.5")), (pg, ADH.brief(t, "A1.6"), t.assign.get("A1.6"), gof.get("A1.5")))
no_jav = dict(by["A1.5"], ammo=0)
ge3 = (ADH.ge3_spear(t, by["A1.6"], by["E1.5"]), ADH.ge3_spear(t, no_jav, by["E1.5"]),
       ADH.ge3_spear(t, by["A1.5"], by["E1.5"]), ADH.ge3_spear(t, by["A1.6"], by["E1.4"]),
       ADH.ge3_spear(t, by["A1.1"], by["E1.5"]))
ADH.ADV45_ON = False
ge3 += (ADH.ge3_spear(t, by["A1.6"], by["E1.5"]),)
ADH.ADV45_ON = True
check("GE3 hold (twai_genguard): riders without javelins are not held on a spear unit; throwing riders, other "
      "targets, the general and the switch off unchanged", ge3 == (True, True, False, False, False, False), ge3)

# ---- errors
logs = []
t = tactician(logs)
r1 = ADH.plan(t, {"tick": 1}, {"id": "A1.10"}, x, {"kind": "attack", "part": 1})
r2 = ADH.plan(t, {"tick": 2}, {"id": "A1.10"}, x, {"kind": "attack", "part": 1})
check("a broken input returns None (the old group) and one 'ADV45 error' line per minute",
      r1 is None and r2 is None and sum("ADV45 error" in x for x in logs) == 1, logs)

ADH.ADV45_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
