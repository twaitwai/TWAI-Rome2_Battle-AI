"""test_twai_z15b.py - Z15b: fixes from the field baseline G15 (session sitzungen/20261106_131030, Rome vs Epirus).
Situations replayed from twai_plans_log.txt of that session (positions from the briefings, types from twai_state.txt).
Needs twai_units.json (and optionally twai_abilities.json) in the same folder. Start: python test_twai_z15b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_tactics as T
import twai_exec as X
import twai_grouporder as GO

GO.ADV7_ON = False   # ADV7 (01.12.) swaps the briefing; this test checks the old text
HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}


def unit(uid, x, z, men=150, ammo=None, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": routing, "moving": False, "visible": True, "ammo": ammo, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def state(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (10.0, -100.0), (40.0, 250.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left"}
    t.phase = "engage"
    t.phase_since = 0
    t.hammer_go = {"hammer_left": True}
    return t


def scene(tick, pos, men=None):
    men = men or {}
    return state([unit(k, x, z, men.get(k, 150)) for k, (x, z) in pos.items()], tick)


# Positions of plan 11 (t=266), 12 (t=280) and 13 (t=284) of the G15 plans log
P266 = {"A1.1": (9, -118), "A1.2": (24, -24), "A1.3": (47, 12), "A1.4": (33, -37), "A1.5": (125, -19),
        "E1.1": (-6, 30), "E1.2": (41, 28), "E1.3": (58, 52), "E1.4": (74, 51)}
P280 = dict(P266, **{"A1.2": (18, -18), "A1.4": (16, -14), "A1.5": (128, -16), "E1.1": (-10, -78), "E1.2": (42, 24)})
P284 = dict(P280, **{"A1.1": (13, -130), "A1.2": (17, -21), "A1.4": (8, -8), "E1.1": (8, -120)})


def feed(t, tick0, tick1, pos_at):
    st = None
    for k in range(tick0, tick1 + 1):
        st = scene(k, pos_at(k))
        t.observe(st)
        t.tick = k
    return st


def ride(k):
    """E1.1 rides from (-6,30) at t=266 to (-10,-78) at t=280 (about 7.7 m/s, the real flank ride)."""
    f = min(1.0, max(0.0, (k - 266) / 14.0))
    return dict(P266, **{"E1.1": (-6 - 4 * f, 30 - 108 * f)})


print("--- 1. item 7: foot does not chase free fast cavalry (G15 13:17:33, A1.4 attack E1.1) ---")
logs = []
t = tactician(logs)
st = feed(t, 266, 280, ride)
st = scene(280, P280)
ok, why = t.catchable(st["by_id"]["A1.4"], st["by_id"]["E1.1"], st)
check("E1.1 riding free at 7.7 m/s is not catchable by A1.4", not ok and "faster" in why, why)
warn = t.set_directives([{"unit": "A1.4", "action": "attack", "target": "E1.1", "seconds": 40}], st)
check("directive refused with the reason for Claude", "A1.4" not in t.directives and any("cannot catch E1.1" in w for w in warn), warn)
check("cavalry directive of A1.5 on E1.1 is accepted", not t.set_directives(
    [{"unit": "A1.5", "action": "attack", "target": "E1.1", "seconds": 40}], st) and "A1.5" in t.directives)
txt = t.briefing(st, ["x"], full=False)
e11 = [l for l in txt.splitlines() if l.startswith("E1.1")][0]
check("briefing: E1.1 shows its motion and 'foot can catch: none'", "moving" in e11 and "foot can catch: none" in e11, e11)

print("--- 2. item 7: allowed when the cavalry is in melee, close and slow, or trapped ---")
st = scene(284, P284)
t.observe(st)
check("E1.1 in melee with the general (t=284): A1.2 may attack it", t.catchable(st["by_id"]["A1.2"], st["by_id"]["E1.1"], st)[0])
warn = t.set_directives([{"unit": "A1.2", "action": "attack", "target": "E1.1", "seconds": 40}], st)
check("A1.2 attack E1.1 accepted while E1.1 fights the general", "A1.2" in t.directives, warn)
# E1.1 leaves the melee and rides away fast: the directive ends after the grace time, Claude is told
logs[:] = []
# PHX1 (owner 21.11.) puts the Pedites A1.2 (DeI role pike_inf, "spear phalanx") into the block and drops its directive,
# so this old directive scene runs with PHX1 off (owner 22.11.: they count as hoplites and join the block; this scene keeps testing the old rule)
import twai_pikewall as _PKW  # noqa: E402
_phx, _PKW.PHX1_ON = _PKW.PHX1_ON, False
for k in range(285, 297):
    p = dict(P284, **{"E1.1": (8 + 7.5 * (k - 284), -120 - 2 * (k - 284))})
    st = scene(k, p)
    t.step(st, {})
_PKW.PHX1_ON = _phx
check("directive ends when E1.1 rides away free", "A1.2" not in t.directives, t.directives.get("A1.2"))
check("reason logged and Claude asked", any("cannot catch" in l for l in logs) and any("Directive ended: A1.2" in r for r in t.ask_reasons),
      [l for l in logs if "A1.2" in l][:3])
t2 = tactician()
st = feed(t2, 300, 312, lambda k: dict(P266, **{"E1.1": (20, -60), "A1.4": (20, -10)}))
check("standing cavalry 50 m away is catchable", t2.catchable(st["by_id"]["A1.4"], st["by_id"]["E1.1"], st)[0])
st = feed(t2, 313, 325, lambda k: dict(P266, **{"E1.1": (-60 + 3 * (k - 313), -60), "A1.4": (-80, -60), "A1.2": (20, -60)}))
check("cavalry between A1.4 and A1.2 (trapped) is catchable", t2.catchable(st["by_id"]["A1.4"], st["by_id"]["E1.1"], st)[0])
check("javelin cavalry A1.5 may always attack", t2.catchable(st["by_id"]["A1.5"], st["by_id"]["E1.1"], st)[0])

print("--- 3. item 1/7: pairing never puts foot on free fast cavalry ---")
t3 = tactician()
for k in range(266, 281):
    st = scene(k, ride(k))
    t3.step(st, {})
pairs = {u: v[0] for u, v in t3.assign.items()}
check("no line unit paired with E1.1", "E1.1" not in pairs.values(), pairs)

print("--- 4. item 3: a directive inside the order cooldown is queued, not dropped (G15 t=362/366) ---")
P362 = {"A1.1": (27, -56), "A1.2": (23, 13), "A1.3": (44, 16), "A1.4": (99, 2), "A1.5": (87, -73),
        "E1.1": (26, -56), "E1.2": (42, 25), "E1.3": (99, 17), "E1.4": (107, 42)}
logs = []
t4 = tactician(logs)
st = scene(362, P362)
t4.observe(st)
t4.set_directives([{"unit": "A1.5", "action": "attack", "target": "E1.1", "seconds": 40}], st)
st = scene(366, dict(P362, **{"A1.1": (24, -59)}))
w = t4.set_directives([{"unit": "A1.5", "action": "attack", "target": "E1.4", "seconds": 60}], st)
check("second directive queued and Claude told", t4.directive_queue.get("A1.5", {}).get("target") == "E1.4"
      and any("queued" in x for x in w), w)
for k in range(367, 376):
    t4.step(scene(k, dict(P362, **{"A1.1": (24, -59)})), {})
check("queued directive applied after the cooldown", t4.directives.get("A1.5", ({},))[0].get("target") == "E1.4",
      t4.directives.get("A1.5"))

print("--- 5. item 4: directive on a routing general names the reason ---")
st = state([unit(k, x, z, routing=(k == "A1.1")) for k, (x, z) in P362.items()], 366)
w = t4.set_directives([{"unit": "A1.1", "action": "attack", "target": "E1.1", "seconds": 30}], st)
check("warning says 'A1.1 is routing'", any("A1.1 is routing" in x for x in w), w)

print("--- 6. items 5 and 10: every line has name and compact values, in every briefing ---")
t5 = tactician()
st = scene(280, P280)
t5.observe(st)
t5.briefing(st, ["start"], full=True)
txt = t5.briefing(st, ["later"], full=False)
a14 = [l for l in txt.splitlines() if l.startswith("A1.4")][0]
e12 = [l for l in txt.splitlines() if l.startswith("E1.2")][0]
check("A1.4 (Rom_Hastati_Early_Allied) has name and stats in a later briefing",
      "Hastati Samnitici (Early)" in a14 and "Att7" in a14 and "Spd 3.2/4.0" in a14 and "Mass16" in a14, a14)
check("enemy E1.2 has values in a later briefing", "Spd 2.5/3.0" in e12 and "HP60" in e12 and "well_trained" in e12, e12)
check("abilities by name", "Defensive Formation (dylans_test_1)" in a14, a14)
print("  length of the A1.4 line: %d characters" % len(a14))

print("--- 7. item 6: formations only when really needed, off at once when the unit must move ---")


def run_form(uid, foe_at, job_at, ticks, foe="E1.1", bearing=0.0):
    t = tactician()
    t.roles = {uid: "line1"}
    sw = []
    for k in ticks:
        e = foe_at(k)
        us = [dict(unit(uid, 30, 0), bearing=bearing), unit(foe, e[0], e[1], 75)]
        st = state(us, k)
        t.observe(st)
        t.tick = k
        out = t.abilities(st, [dict({"units": [uid]}, **job_at(k))], t.foes(st))
        sw += [(k, o.split(",")[2]) for o in out]
    return sw


HOLD = {"task": "halt"}


def ride_at(k):
    if k < 415:
        return (-150 + 12 * (k - 400), 120)       # rides past at 140 m
    if k < 440:
        return (30, 130 - 3 * (k - 415))           # comes straight at A1.4 (down to 55 m)
    if k < 450:
        return (30, 55 + 6 * (k - 440))            # turns away to 115 m
    return (30, 115 + 8 * (k - 450))               # gone


sw = run_form("A1.4", ride_at, lambda k: HOLD, range(400, 480))
check("A1.4: not on while shock cavalry rides past at 140 m", not [s for s in sw if s[0] < 415], sw)
on_t = [s[0] for s in sw if s[1] == "dylans_test_1"]
check("A1.4: on only once it rides at the unit within %d m, off once after it left: 2 switches" % T.FORM_CAV_ON_M,
      len(sw) == 2 and 415 + (130 - T.FORM_CAV_ON_M) / 3 - 1 <= on_t[0] <= 432, sw)
check("A1.4: stays on at least %d s" % T.ABILITY_HOLD_S, len(sw) == 2 and sw[1][0] - sw[0][0] >= T.ABILITY_HOLD_S, sw)
sw = run_form("A1.4", lambda k: (30, 120 - 3 * (k - 400)), lambda k: HOLD if k < 425 else {"task": "move", "to": (30, 80)},
              range(400, 432))
check("A1.4: off at once when it must march 80 m (formation makes it slow)", len(sw) == 2 and sw[0][0] < 425 and sw[1][0] == 425, sw)
sw = run_form("A1.4", lambda k: (30, 120 - 3 * (k - 400)), lambda k: {"task": "move", "to": (30, 50)}, range(400, 430))
check("A1.4: not switched on during a 50 m line step even with cavalry coming", not sw, sw)
TYPES["E1.5"] = ("AOR_9_Campanian_Cav", "cav")
sw = run_form("A1.4", lambda k: (30, 120 - 3 * (k - 400)), lambda k: HOLD, range(400, 430), foe="E1.5")
check("A1.4: javelin cavalry riding at it does not trigger the formation", not sw, sw)
sw = run_form("A1.2", lambda k: (30, -45), lambda k: HOLD, range(400, 420), foe="E1.3", bearing=0.0)
check("A1.2 pikes: enemy foot 45 m BEHIND does not trigger the phalanx", not sw, sw)
sw = run_form("A1.2", lambda k: (30, 45), lambda k: HOLD, range(400, 420), foe="E1.3", bearing=0.0)
check("A1.2 pikes: enemy foot 45 m in front triggers the phalanx once", [s[1] for s in sw] == ["dylans_test_2"], sw)

print("--- 8. item 8: javelin cavalry does not turn away from shock cavalry that charges faster ---")
st = scene(330, dict(P280, **{"A1.5": (100, -100), "E1.1": (140, -100)}))
ex = X.Executor()
plan = {"groups": [{"name": "Claude: A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "keep_range_m": 70}],
        "speeds": T.Tactician(DB).speed_table(st)}
ex.set_plan(plan, st)
o = ex.step(st)["A1.5"]
check("A1.5 attacks E1.1 instead of evading (charge 10 >= run 7)", o[0] == "attack" and o[1] == "E1.1", (o, ex.status.get("A1.5")))
ex2 = X.Executor()
ex2.set_plan({"groups": plan["groups"]}, st)
check("without speed data the old reflex stays (evades)", ex2.step(st)["A1.5"][0] == "move")
st = scene(330, dict(P280, **{"A1.5": (100, -100), "E1.4": (140, -100)}))
ex3 = X.Executor()
ex3.set_plan({"groups": [dict(plan["groups"][0], target="E1.4")], "speeds": plan["speeds"]}, st)
check("against slower foot skirmishers it still keeps its distance", ex3.step(st)["A1.5"][0] == "move")
# cavalry cycle: no pulling out of the melee while faster enemy cavalry is near
st = scene(340, dict(P280, **{"A1.5": (40, 20), "E1.2": (42, 28), "E1.1": (60, -20)}))
ex4 = X.Executor()
ex4.set_plan({"groups": [{"name": "c", "units": ["A1.5"], "task": "attack", "target": "E1.2"}], "speeds": plan["speeds"]}, st)
for k in range(340, 352):
    st["tick"] = k
    o = ex4.step(st)["A1.5"]
check("cycle does not pull out with E1.1 at 45 m", o[0] == "attack" and "stays in melee" in ex4.status.get("A1.5", ""),
      (o, ex4.status.get("A1.5")))

print("--- 9. items 2/9: general behind the real line and never alone ---")
t7 = tactician()
st = scene(250, dict(P266, **{"E1.1": (-200, 200)}))
t7.observe(st)
t7.step(st, {})
g = [x for x in t7.last_groups if "A1.1" in x["units"]][0]
line_c = T.centroid([P266["A1.2"], P266["A1.3"], P266["A1.4"]])
spot = tuple(g.get("to") or (0, 0))
check("general stands behind the middle of the line, not behind the anchor (-100)",
      T.dist(spot, line_c) < T.GENERAL_BACK + 30 and spot[1] > -150, (spot, line_c))
st = scene(281, dict(P280, **{"E1.1": (-60, -150), "A1.1": (9, -119)}))
t7.observe(st)
t7.step(st, {})
g = [x for x in t7.last_groups if "A1.1" in x["units"]][0]
to = tuple(g.get("to") or (0, 0))
near_foot = min(T.dist(to, P280[k]) for k in ("A1.2", "A1.3", "A1.4"))
check("general evades to own foot (within 45 m of a line unit)", g["task"] == "move" and near_foot < 45, (g.get("name"), to))

print()
print("RESULT %s: %d errors" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(1 if fails else 0)
