"""Offline tests for twai_exec.py and twai_report.py with the simulator. Start: python test_twai_offline.py"""

import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math

from twai_exec import Executor, BattleWatch, parse_state, PLAN_SCHEMA, centroid, pos, dist, own_units
from twai_report import Reporter, ChangeWatch
from twai_sim import standard_battle, SimUnit, Sim

failed = []


def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + (("  " + info) if info and not ok else ""))
    if not ok:
        failed.append(name)


SEQ = [1000]


def run(sim, ex, plan=None, ticks=60, every=None, plan_at=None):
    """Runs the simulator and the executor. every: function(tick, st) for own checks."""
    if plan_at is None:
        plan_at = sim.tick
    for _ in range(ticks):
        sim.step()
        st = parse_state(sim.state_text())
        if plan is not None and sim.tick == plan_at + 1:
            ex.set_plan(plan, st)
        orders = ex.step(st)
        lines = ex.order_lines(st, orders)
        if lines:
            SEQ[0] += 1
            sim.apply("seq=%d\n%s\nend\n" % (SEQ[0], "\n".join(lines)))
        if every:
            every(sim.tick, st)
    return parse_state(sim.state_text())


# 1. Read the state: bridge 4 and the old bridge 3
sim = standard_battle()
st = parse_state(sim.state_text())
check("parse: 14 units", len(st["units"]) == 14)
check("parse: archers as missile", st["by_id"]["A1.5"]["kind"] == "ranged")
check("parse: Thureophoroi with javelins stay infantry", st["by_id"]["A1.3"]["kind"] == "inf")
check("parse: Velites as missile", st["by_id"]["E1.4"]["kind"] == "ranged")
check("parse: hoplites as spear", st["by_id"]["A1.1"]["spear"])
check("parse: general found", st["by_id"]["A1.8"]["general"])
check("parse: hidden enemy invisible", st["by_id"]["E1.6"]["visible"] is False)
old = "tick=5\nlast_seq=\nai=1\nu=A1.1,inf,Gre_Hoplites,1.0,2.0,90,160,false,true,0\nend\n"
o = parse_state(old)
check("parse: old bridge 3 readable", o and o["units"][0]["visible"] is None and o["units"][0]["men"] == 160)
check("parse: half written file dropped", parse_state("tick=5\nu=A1.1,inf") is None)

# 2. Check the plan
ex = Executor()
warn = ex.set_plan({"intent": "t", "groups": [
    {"name": "X", "units": ["A1.1", "E1.1", "A9.9"], "task": "attack", "target": "A1.2", "on_target_lost": "halt"},
    {"name": "Y", "units": ["A1.1", "A1.2"], "task": "attack", "target": "E1.6"},
    {"name": "Z", "units": ["A1.3"], "task": "fly"}]}, st)
txt = " | ".join(warn)
check("plan: foreign unit reported", "E1.1 is not an own unit" in txt, txt)
check("plan: unknown unit reported", "A9.9" in txt, txt)
check("plan: attack on an own unit dropped", "an own unit" in txt and ex.groups[0]["task"] == "halt", txt)
check("plan: unit in two groups reported", "already in another group" in txt, txt)
check("plan: invisible target dropped", "not visible" in txt, txt)
check("plan: unknown task reported", "unknown task" in txt, txt)
check("plan: missing units hold", "not in the plan" in txt, txt)

# 3. Line: places side by side, no crossing, units arrive
sim = standard_battle()
sim.enemy_ai = False
ex = Executor()
plan = {"intent": "form a line", "groups": [
    {"name": "Centre", "units": ["A1.4", "A1.1", "A1.3", "A1.2"], "task": "move", "to": [0, -200], "shape": "line",
     "face": [0, 300]},
    {"name": "Rest", "units": ["A1.5", "A1.6", "A1.7", "A1.8"], "task": "halt"}]}
st = run(sim, ex, plan, ticks=80)
slots = ex.groups[0]["slots"]
xs = sorted(slots[u][0] for u in slots)
gaps = [b - a for a, b in zip(xs, xs[1:])]
check("line: places across the facing", all(abs(slots[u][1] + 200) < 1 for u in slots), str(slots))
check("line: spacing width plus gap", all(45 < g < 55 for g in gaps), str(gaps))
check("line: order as in the current situation (no crossing)",
      slots["A1.1"][0] < slots["A1.2"][0] < slots["A1.3"][0] < slots["A1.4"][0], str(slots))
arrived = all(math.dist((st["by_id"][u]["x"], st["by_id"][u]["z"]), slots[u]) < 15 for u in slots)
check("line: all arrived", arrived)
check("line: the bridge understands all orders", not sim.bad_lines, str(sim.bad_lines))
held = all(math.dist((st["by_id"][u]["x"], st["by_id"][u]["z"]), (sx, sz)) < 1
           for u, (sx, sz) in [("A1.5", (-40, -340)), ("A1.7", (-250, -310))])
check("halt: units stay", held)

# 4. Waypoints: the unit goes over the waypoint first
sim = standard_battle(); sim.enemy_ai = False
ex = Executor()
path = []
plan = {"intent": "detour", "groups": [{"name": "W", "units": ["A1.7"], "task": "move", "to": [-250, 0],
                                       "waypoints": [[-400, -150]], "run": True}]}
run(sim, ex, plan, ticks=70, every=lambda t, s: path.append((s["by_id"]["A1.7"]["x"], s["by_id"]["A1.7"]["z"])))
check("waypoint: reached", min(math.dist(p, (-400, -150)) for p in path) < 30)
check("waypoint: then at the goal", math.dist(path[-1], (-250, 0)) < 15, str(path[-1]))

# 5. attack_from rear: the rider comes from behind, attack only there
sim = standard_battle(); sim.enemy_ai = False
ex = Executor()
plan = {"intent": "rear", "groups": [{"name": "R", "units": ["A1.7"], "task": "attack", "target": "E1.2",
                                         "attack_from": "rear", "run": True}]}
first_attack = []


def watch_rear(t, s):
    if not first_attack and any(l.startswith("o=A1.7,attack") for _, l in sim.log):
        u = s["by_id"]["A1.7"]
        first_attack.append((u["x"], u["z"]))


run(sim, ex, plan, ticks=150, every=watch_rear)
check("rear: the attack was given", bool(first_attack))
check("rear: attack only behind the target (z > 300)", first_attack and first_attack[0][1] > 300, str(first_attack))
check("rear: the flank was bypassed on the way", any(l.startswith("o=A1.7,move") for _, l in sim.log))

# 6. engage_within_m: a holding group strikes back and returns to its place
sim = standard_battle(); sim.enemy_ai = False
ex = Executor()
plan = {"intent": "hold", "groups": [{"name": "H", "units": ["A1.1"], "task": "halt", "engage_within_m": 60}]}
sim.units["E1.5"].x, sim.units["E1.5"].z = -120, -150
sim.units["E1.5"].order = ("move", -120, -260, False); sim.units["E1.5"].ctl = True
st = run(sim, ex, plan, ticks=40)
check("engage: attack on a near enemy", any(l == "o=A1.1,attack,E1.5" for _, l in sim.log), str(sim.log[-3:]))
sim.units["E1.5"].order = ("move", -120, 200, True)
st = run(sim, ex, None, ticks=80)
back = math.dist((st["by_id"]["A1.1"]["x"], st["by_id"]["A1.1"]["z"]), (-120, -300))
check("engage: then back to the place", back < 20, "%.0f m" % back)

# 7. keep_range_m: missiles evade and shoot again
sim = standard_battle(); sim.enemy_ai = False
ex = Executor()
plan = {"intent": "shoot", "groups": [{"name": "S", "units": ["A1.5"], "task": "attack", "target": "E1.2",
                                           "keep_range_m": 80}]}
sim.units["E1.2"].x, sim.units["E1.2"].z = -40, -200
sim.units["E1.2"].order = ("move", -40, -330, False); sim.units["E1.2"].ctl = True
mind = []
st = run(sim, ex, plan, ticks=60, every=lambda t, s: mind.append(math.dist(
    (s["by_id"]["A1.5"]["x"], s["by_id"]["A1.5"]["z"]), (s["by_id"]["E1.2"]["x"], s["by_id"]["E1.2"]["z"]))))
check("keep_range: evades", any(",move," in l and l.startswith("o=A1.5") and ",run" in l for _, l in sim.log))
check("keep_range: the enemy never comes under 60 m", min(mind) > 60, "%.0f" % min(mind))
check("keep_range: shoots", any(l in ("o=A1.5,attack,E1.2", "o=A1.5,attack,E1.2,fire") for _, l in sim.log))   # Z13z4: ,fire

# 8. on_target_lost: the target routs -> nearest enemy
sim = standard_battle(); sim.enemy_ai = False
ex = Executor()
plan = {"intent": "x", "groups": [{"name": "A", "units": ["A1.2"], "task": "attack", "target": "E1.1",
                                   "on_target_lost": "nearest"}]}
run(sim, ex, plan, ticks=3)
sim.units["E1.1"].routing = True
run(sim, ex, None, ticks=3)
check("target_lost: new target", any(l.startswith("o=A1.2,attack,E1.") and not l.endswith("E1.1") for _, l in sim.log),
      str([l for _, l in sim.log if "A1.2" in l]))

# 9. A routing own unit goes to the game AI, ships never
sim = standard_battle(); sim.enemy_ai = False
sim.units["A2.1"] = SimUnit("A2.1", "ship", "Gre_Trireme", 0, -500, 100)
ex = Executor()
run(sim, ex, {"intent": "x", "groups": [{"name": "A", "units": ["A1.1", "A2.1"], "task": "move", "to": [0, -250]}]}, ticks=3)
sim.units["A1.1"].routing = True
run(sim, ex, None, ticks=3)
check("routs: no release, it stays under control (RK1)", not any(l == "o=A1.1,release" for _, l in sim.log))
import twai_exec as _X   # RK1 guard (game crash 21.12.): a release of a routing unit and a retake after its rally
_ex, _st = _X.Executor(), {"tick": 1, "units": [{"id": "A1.1", "side": "A", "kind": "inf", "type": "t", "x": 0.0, "z": 0.0,
    "men": 50, "routing": True, "moving": True}], "by_id": {}, "buildings": {}, "vehicles": {}}
_st["by_id"] = {u["id"]: u for u in _st["units"]}
check("RK1: a routing unit with men gets keep", _ex.step(_st).get("A1.1") == ("keep",))
_st["units"][0]["men"] = 0
check("RK1: a destroyed unit is still released", _ex.step(_st).get("A1.1") == ("release",))
_st["units"][0]["men"], _X.ROUTKEEP_ON = 50, False
check("RK1 off: release as before", _ex.step(_st).get("A1.1") == ("release",))
_X.ROUTKEEP_ON = True
check("ship: never ordered", not any("A2.1" in l for _, l in sim.log))

# 10. Situation report: only visible enemies, last seen, hints
sim = standard_battle()
ex, rep = Executor(), Reporter()
st = parse_state(sim.state_text())
ex.set_plan({"intent": "x", "groups": [{"name": "A", "units": ["A1.1"], "task": "halt"}]}, st)
ex.step(st)
txt = rep.text(st, ex)
check("report: hidden enemy missing", "E1.6" not in txt)
check("report: never seen counted", "Enemies never seen: 1" in txt, txt[-200:])
check("report: hint on missing units", "not in the plan" in txt)
check("report: the task is shown", "A: holds" in txt)
sim.units["E1.6"].hidden = False
rep.text(parse_state(sim.state_text()), ex)
sim.units["E1.6"].hidden = True
txt = rep.text(parse_state(sim.state_text()), ex)
check("report: last seen", "E1.6" in txt and "last seen" in txt)
print("\n--- example situation report ---\n" + txt + "\n---")

# 11. Replanning
sim = standard_battle()
cw = ChangeWatch()
st = parse_state(sim.state_text())
check("replanning: first plan at once", cw.due(st)[0])
cw.mark_planned(st)
sim.step(); st = parse_state(sim.state_text())
check("replanning: not after 1 s", not cw.due(st)[0])
for _ in range(30):
    sim.step()
st = parse_state(sim.state_text())
ok, why = cw.due(st)
check("replanning: after 30 s at the latest", ok, str(why))

# 11b. Replanning in a long melee (run 2026-11-04 21:55: 69 plans in 7 minutes)
import copy
sim = standard_battle()
base = parse_state(sim.state_text())
for u in base["units"]:      # all units close together, as in melee
    u["z"] = -5.0 if u["side"] == "A" else 5.0
cw = ChangeWatch()
plans_at = []
for t in range(0, 121):
    s2 = copy.deepcopy(base)
    s2["tick"] = t
    for u in s2["units"]:
        u["men"] = max(1, u["men"] - t // 2)   # every unit loses one man every 2 s
    s2["by_id"] = {u["id"]: u for u in s2["units"]}
    if t == 70:
        s2["by_id"]["A1.3"]["routing"] = True
    ok, why = cw.due(s2)
    if ok:
        plans_at.append((t, why))
        cw.mark_planned(s2)
check("melee: at most 8 plans in 120 s", len(plans_at) <= 8, str([p[0] for p in plans_at]))
check("melee: at least 4 s apart", all(b[0] - a[0] >= 4 for a, b in zip(plans_at, plans_at[1:])), str(plans_at))
check("melee: a rout triggers fast", any(70 <= p[0] <= 74 and any("routing A1.3" in w for w in p[1]) for p in plans_at),
      str(plans_at))

# 11c. Overlap between groups and evading towards the army (run 2026-11-04 22:30)
sim = standard_battle()
st = parse_state(sim.state_text())
ex = Executor()
w = ex.set_plan({"intent": "t", "groups": [
    {"name": "line", "units": ["A1.1", "A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, -150], "shape": "line", "face": [0, 1]},
    {"name": "cav", "units": ["A1.7", "A1.8"], "task": "move", "to": [20, -165], "shape": "line", "face": [0, 1]},
    {"name": "rear", "units": ["A1.5", "A1.6"], "task": "move", "to": [0, -220], "shape": "line", "face": [0, 1]}]}, st)
cav = next(g for g in ex.groups if g["name"] == "cav")
rear = next(g for g in ex.groups if g["name"] == "rear")
check("overlap: riders moved back", all(p[1] <= -150 - 35 + 0.1 for p in cav["slots"].values()),
      str(cav["slots"]))
check("overlap: hint to Claude", any("cav: slots lay on those of line" in x for x in w), str(w))
check("overlap: rear group never forward", rear["to"][1] <= -220, str(rear["to"]))
# missile unit far behind the army, the enemy comes from the rear side: evade not further away from the army
st2 = parse_state(sim.state_text())
a5 = st2["by_id"]["A1.5"]; a5["x"], a5["z"] = 150.0, -500.0
e = st2["by_id"]["E1.1"]; e["x"], e["z"], e["visible"] = 150.0, -560.0, True
ex2 = Executor()
ex2.set_plan({"intent": "t", "groups": [{"name": "s", "units": ["A1.5"], "task": "attack", "target": "E1.2",
                                          "keep_range_m": 80}]}, st2)
o = ex2.step(st2)["A1.5"]
check("evade: the order is a move", o[0] == "move", str(o))
army_c = centroid(pos(u) for u in own_units(st2) if u["kind"] in ("inf", "other") and u["id"] != "A1.5")
check("evade: closer to the army", dist((o[1], o[2]), army_c) < dist((150.0, -500.0), army_c), str(o))
check("evade: away from the enemy", dist((o[1], o[2]), (150.0, -560.0)) > 60, str(o))

# 11d. General = unit 1, rider cycle, leash for missiles (2026-11-04 23:00)
st = parse_state("tick=1\nlast_seq=\nai=1\nu=A1.1,inf,cel_boii_champions,0,0,0,100,false,false,0\n"
                 "u=A1.2,inf,cel_levy,30,0,0,100,false,false,0\nu=E1.1,inf,ger_sword,0,300,0,100,false,false,0\nend\n")
check("general: unit 1 without a bridge report", st["by_id"]["A1.1"]["general"] and not st["by_id"]["A1.2"]["general"]
      and st["by_id"]["E1.1"]["general"])
st = parse_state("tick=1\nlast_seq=\nai=1\nu=A1.1,inf,x,0,0,0,100,false,false,0,nil,nil,nil,nil,nil,30,nil,false\n"
                 "u=A1.2,cav,y,30,0,0,100,false,false,0,nil,nil,nil,nil,nil,30,nil,true\nend\n")
check("general: the bridge report comes first", st["by_id"]["A1.2"]["general"] and not st["by_id"]["A1.1"]["general"])

# Rider cycle: the target stands still, rider A1.7 is moved by hand
sim = standard_battle()
st = parse_state(sim.state_text())
ex = Executor()
ex.set_plan({"intent": "t", "groups": [{"name": "r", "units": ["A1.7"], "task": "attack", "target": "E1.1"}]}, st)
tgt = (st["by_id"]["E1.1"]["x"], st["by_id"]["E1.1"]["z"])
cav_pos = [tgt[0] - 200.0, tgt[1] - 200.0]
seen = []
for t in range(1, 80):
    s2 = parse_state(sim.state_text()); s2["tick"] = t
    a = s2["by_id"]["A1.7"]; a["x"], a["z"] = cav_pos
    o = ex.step(s2)["A1.7"]
    seen.append(o[0])
    goal = tgt if o[0] == "attack" else (o[1], o[2])
    d = dist(cav_pos, goal)
    stepm = min(12.0, d)
    if d > 0.1:
        cav_pos = [cav_pos[0] + (goal[0] - cav_pos[0]) / d * stepm, cav_pos[1] + (goal[1] - cav_pos[1]) / d * stepm]
switches = sum(1 for a_, b_ in zip(seen, seen[1:]) if a_ != b_)
check("cycle: riders pull out and charge again", switches >= 3, "".join(x[0] for x in seen))
ex2 = Executor()
ex2.set_plan({"intent": "t", "groups": [{"name": "r", "units": ["A1.7"], "task": "attack", "target": "E1.1",
                                          "cycle": False}]}, st)
s2 = parse_state(sim.state_text()); s2["tick"] = 50
a = s2["by_id"]["A1.7"]; a["x"], a["z"] = tgt[0], tgt[1] - 5
ex2.mem["A1.7"]["contact"] = 1
check("cycle: cycle false stays in melee", ex2.step(s2)["A1.7"][0] == "attack")

# Leash: missile unit 250 m behind the army, chaser near the army -> back towards the army
st2 = parse_state(sim.state_text())
army_c = centroid(pos(u) for u in own_units(st2) if u["kind"] in ("inf", "other") and u["id"] != "A1.5")
a5 = st2["by_id"]["A1.5"]; a5["x"], a5["z"] = army_c[0], army_c[1] - 160.0
e = st2["by_id"]["E1.1"]; e["x"], e["z"], e["visible"] = army_c[0] + 60.0, army_c[1] - 120.0, True
for k in ("E1.2", "E1.3", "E1.4", "E1.5"):
    st2["by_id"][k]["z"] = 900.0
ex3 = Executor()
ex3.set_plan({"intent": "t", "groups": [{"name": "s", "units": ["A1.5"], "task": "attack", "target": "E1.2",
                                          "keep_range_m": 80}]}, st2)
o = ex3.step(st2)["A1.5"]
check("leash: over 150 m and chaser at the army -> closer to the army", o[0] == "move" and
      dist((o[1], o[2]), army_c) < dist((a5["x"], a5["z"]), army_c), str(o))
# chaser far from the army (lured away): free to go further while under 300 m
e["x"], e["z"] = a5["x"], a5["z"] - 60.0
o = ex3.step(st2)["A1.5"]
check("leash: chaser lured away -> evades freely", o[0] == "move" and "lures" in ex3.status["A1.5"], ex3.status.get("A1.5"))

# 12. BattleWatch: new battle and battle start
bw = BattleWatch()
s1 = parse_state(standard_battle().state_text())
check("watch: first battle new", bw.update(s1) == "new")
check("watch: same tick is skipped", bw.update(s1) == "old_tick")
check("watch: not started before movement", not bw.check_start(s1))
s2sim = Sim([SimUnit("A1.1", "inf", "X", 0, 0, 100)]); s2sim.tick = 7
s2 = parse_state(s2sim.state_text())
check("watch: missing units = new battle", bw.update(s2) == "new")

# 13. Whole battle 300 s without errors, the player AI attacks
sim = standard_battle()
ex, rep, cw = Executor(), Reporter(), ChangeWatch()
plan = {"intent": "hold the line, riders into the flank", "groups": [
    {"name": "Line", "units": ["A1.1", "A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, -250], "engage_within_m": 50},
    {"name": "Missiles", "units": ["A1.5", "A1.6"], "task": "attack", "target": "E1.2", "keep_range_m": 70},
    {"name": "Riders", "units": ["A1.7", "A1.8"], "task": "attack", "target": "E1.5", "attack_from": "flank", "run": True}]}
replans = []
errors = []


def full(t, s):
    try:
        rep.text(s, ex)
        ok, why = cw.due(s, ex)
        if ok:
            replans.append(t)
            cw.mark_planned(s)
    except Exception as e:  # noqa
        errors.append(repr(e))


try:
    run(sim, ex, plan, ticks=300, every=full)
except Exception as e:  # noqa
    errors.append(repr(e))
check("battle: no exception", not errors, str(errors[:3]))
check("battle: all lines in the bridge format", not sim.bad_lines, str(sim.bad_lines[:3]))
check("battle: replans within range (8 to 70)", 8 <= len(replans) <= 70, str(len(replans)))
sent = len(sim.log)
check("battle: not every order every second (< 600 lines)", sent < 600, str(sent))
check("schema: required fields", PLAN_SCHEMA["required"] == ["intent", "groups"])


# 14. Melee and recent losses in the situation report
sim = standard_battle(); sim.enemy_ai = False
ex, rep = Executor(), Reporter()
sim.units["E1.2"].x, sim.units["E1.2"].z = -60, -290
txt = ""
def watch14(t, s):
    global txt
    txt = rep.text(s, ex)
run(sim, ex, {"intent": "x", "groups": [{"name": "A", "units": ["A1.2"], "task": "attack", "target": "E1.2"}]},
    ticks=8, every=watch14)
line_a = [l for l in txt.splitlines() if l.startswith("A1.2 ")][0]
line_e = [l for l in txt.splitlines() if l.startswith("E1.2 ")][0]
check("report: melee found", "melee with E1.2" in line_a, line_a)
check("report: recent losses at the enemy", "men in 10 s" in line_e, line_e)
print(line_a); print(line_e)
print("\n%d checks FAILED" % len(failed) if failed else "\nall checks passed")
