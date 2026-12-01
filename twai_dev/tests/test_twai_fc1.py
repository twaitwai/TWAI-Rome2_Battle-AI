"""test_twai_fc1.py - FC1: the line faces his heavy foot before contact, idle line groups face the nearest enemies in
engage (twai_frontface.py). Threat point, turn gates and rate on a Tactician with a synthetic state, line_group faces,
and scene 1 of the IV3 runner with FC1 on and off. Start: python twai_dev\\tests\\test_twai_fc1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import sys

import twai_scene as S   # first: sets a temp TWAI_GAME before the runtime imports
import twai_frontface as FC
import twai_onefront as OF
import twai_tactics as T

DB = S.DB
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def deg(v):
    return math.degrees(math.atan2(v[0], v[1]))


def u(uid, typ, kind, x, z, men=160):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 0, "general": False, "width": 60.0,
            "hidden": False, "under_fire": False, "range": 0, "idle": False, "ctl": True, "spear": False}


def own():
    return [u("A1.%d" % (i + 2), "Gre_Bronze_Shield_Pike", "inf", x, -200.0) for i, x in enumerate((-200, -100, 0, 100, 200))]


def state(foe, tick=50):
    units = own() + foe
    return {"tick": tick, "units": units, "by_id": {x["id"]: x for x in units}, "phase": "battle"}


def heavy(dz=0.0):
    """Six foot units: two heavy ones on his right (triarii, pikes), four light spears; one rider."""
    return [u("E1.2", "Rom_Triarii", "inf", 300, 300 + dz), u("E1.3", "Gre_Bronze_Shield_Pike", "inf", 400, 300 + dz),
            u("E1.4", "Car_Libyan_Spears", "inf", -300, 300 + dz), u("E1.5", "Car_Libyan_Spears", "inf", -200, 300 + dz),
            u("E1.6", "Car_Libyan_Spears", "inf", -100, 300 + dz), u("E1.7", "Car_Libyan_Spears", "inf", 0, 300 + dz),
            u("E1.8", "Car_Cav", "cav", -400, 250 + dz)]


def tac(phase="hold", posture="defend"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.plan = {"intent": "x", "posture": posture}
    t.roles = {"A1.%d" % k: "line1" for k in range(2, 7)}
    t.anchor = (0.0, -170.0)
    t.face = (0.0, 130.0)   # straight north
    t.phase = phase
    return t, logs


def run(t, st):
    t.tick = st["tick"]
    FC.update(t, st, t.with_role(st, "line1"), t.foes(st))


# ---------------------------------------------------------------- threat point
t, _ = tac()
st = state(heavy())
tp, kind, ids = FC.compute(t, st)
check("threat: foot majority gives his heavy foot, the top third of 6 = 2 strongest", kind == "foot"
      and sorted(ids) == ["E1.2", "E1.3"], (kind, ids))
p2, p3 = t.power(st["by_id"]["E1.2"]), t.power(st["by_id"]["E1.3"])
wx = (300 * p2 + 400 * p3) / (p2 + p3)
check("threat: strength weighted centre of the top third (not the plain mean)", abs(tp[0] - wx) < 1e-6
      and abs(tp[1] - 300) < 1e-6 and abs(p2 - p3) > 1.0, (tp, wx, p2, p3))
riders = [u("E1.2", "Car_Cav", "cav", -400, 200), u("E1.3", "Car_Cav", "cav", -350, 250), u("E1.4", "Car_Cav", "cav", -300, 200),
          u("E1.5", "Car_Cav", "cav", 400, 200), u("E1.6", "Car_Cav", "cav", 420, 260),
          u("E1.7", "Car_Libyan_Spears", "inf", 0, 250), u("E1.9", "Car_Libyan_Spears", "inf", 100, 250)]
tp, kind, ids = FC.compute(t, state(riders))
check("threat: rider majority gives the centre of his largest rider cluster", kind == "riders"
      and sorted(ids) == ["E1.2", "E1.3", "E1.4"] and abs(tp[0] + 350) < 1e-6 and abs(tp[1] - 650 / 3.0) < 1e-6, (tp, kind, ids))
mis = [u("E1.2", "Car_Cav", "cav", -400, 200), u("E1.3", "Car_Cav", "cav", -350, 250),
       u("E1.4", "Car_Libyan_Spears", "inf", 0, 250)] + [u("E1.%d" % k, "Rom_Velites", "inf", 100 * k, 250) for k in (5, 6, 7)]
check("threat: missile foot does not count as foot (2 riders beat 1 spear and 3 velites)",
      FC.compute(t, state(mis))[1] == "riders", FC.compute(t, state(mis)))
rt = heavy()
rt[0]["routing"] = True
rt[1]["routing"] = True
check("threat: routing units do not count", sorted(FC.compute(t, state(rt))[2]) == ["E1.4", "E1.5"],
      FC.compute(t, state(rt)))
FC.threat_point(t, st)
m = t._fc1
check("threat: stored in tac._fc1 with the tick, once per tick", m.get("tp_tick") == 50 and m["tp"][1] == "foot", m)

# ---------------------------------------------------------------- before contact: turn
st = state(heavy())
want = deg((wx - 0.0, 300.0 + 170.0))
t, logs = tac()
run(t, st)
f1 = deg(t.axes()[0])
check("turn: hold/defend, the facing turns towards his heavy foot by 3 deg in the first second", abs(f1 - 3.0) < 1e-6
      and t.anchor == (0.0, -170.0), (f1, want, t.anchor))
check("turn: one log line names his heavy foot and the whole turn",
      [x for x in logs if x.startswith("FC1:")] == ["FC1: line faces his heavy foot (E1.2, E1.3) turn %.0f deg" % want], logs)
run(t, state(heavy(), tick=52))
f2 = deg(t.axes()[0])
run(t, state(heavy(), tick=80))
f3 = deg(t.axes()[0])
check("turn: at most 3 deg per game second (2 s -> 6 deg, a long gap counts at most 5 s)",
      abs(f2 - 9.0) < 1e-6 and abs(f3 - 24.0) < 1e-6, (f2, f3))
for k in range(81, 120):
    run(t, state(heavy(), tick=k))
f4 = deg(t.axes()[0])
check("turn: the running turn ends on the threat direction (not at the dead band), one log line",
      abs(f4 - want) < FC.FC1_DONE_DEG + 1e-6 and sum(1 for x in logs if x.startswith("FC1:")) == 1, (f4, want, logs))
t, logs = tac()
t.face = (math.sin(math.radians(want - 6)) * 300.0, -170.0 + math.cos(math.radians(want - 6)) * 300.0)
face0 = t.face
run(t, st)
check("dead band: 6 deg off is left alone, no log", t.face == face0 and not logs, (deg(t.axes()[0]), logs))
t, logs = tac()
near = heavy()
near[5]["z"] = -100.0   # E1.7 stands 100 m in front of A1.4
run(t, state(near))
check("near: his foot within 120 m of line 1: no turn", t.face == (0.0, 130.0) and not logs, (t.face, logs))

for name, kw, mod in (("attack posture (form)", {"phase": "form", "posture": "attack"}, None),
                      ("engage phase", {"phase": "engage"}, None), ("switch off", {}, "off"),
                      ("siege", {}, "siege"), ("sea battle", {}, "naval")):
    t, logs = tac(**kw)
    if mod == "off":
        FC.FC1_ON = False
    if mod == "siege":
        t.siege_def = lambda: True
    if mod == "naval":
        t.battle = {"kind": "naval"}
    run(t, st)
    FC.FC1_ON = True
    check("gate: %s leaves tac.face alone" % name, t.face == (0.0, 130.0) and t.anchor == (0.0, -170.0)
          and (mod != "off" or "_fc1" not in t.__dict__), (t.face, logs))

# ---------------------------------------------------------------- engage: line groups
OF.LF2_ON = False   # LF2 pin: the FC1 local mean of these scenes (LF2 faces line 2 to one rear threat, test_twai_lf2)
foe = heavy() + [u("E1.9", "Car_Libyan_Spears", "inf", -260, -380), u("E1.10", "Car_Libyan_Spears", "inf", -160, -380)]
st = state(foe, tick=200)
t, logs = tac(phase="engage")
run(t, st)
l2 = [st["by_id"]["A1.2"]]
c2 = (-200.0, -300.0)
g = t.line_group("Line 2", l2, c2, 30.0)
d = (g["face"][0] - c2[0], g["face"][1] - c2[1])
check("engage: tac.face stays, Line 2 faces the strength weighted centre of the enemies near it (south-west)",
      t.face == (0.0, 130.0) and abs(deg(d) - deg((-10.0, -80.0))) < 0.5, (t.face, deg(d)))
check("engage: one log line names the local enemies (nearest first)", any(x == "FC1: Line 2 faces E1.10, E1.9 (local)" for x in logs), logs)
st2 = state([dict(x, x=x["x"] + (8.0 if x["id"] in ("E1.9", "E1.10") else 0.0)) for x in foe], tick=201)
run(t, st2)
g2 = t.line_group("Line 2", l2, c2, 30.0)
check("engage: hysteresis, a few deg change keeps the old group face", g2["face"] == g["face"], (g2["face"], g["face"]))
gr = t.line_group("Reserve", l2, (0.0, -250.0), 45.0)
dr = (gr["face"][0], gr["face"][1] + 250.0)
tpe = t._fc1["tp"][0]
check("engage: Reserve without enemies near faces the threat point", abs(deg(dr) - deg((tpe[0], tpe[1] + 250.0))) < 1e-6
      and FC.FC1_LOCAL_M < min(T.dist((0.0, -250.0), T.pos(e)) for e in foe), (deg(dr), tpe))
fwd = t.axes()[0]
gh = t.line_group("Hammer left waits", l2, c2)
ge = t.line_group("Escort A1.2", l2, c2, 40.0)
check("engage: hammer waits and escort groups keep the plan face",
      gh["face"] == list(T.add(c2, fwd, 300.0)) and ge["face"] == list(T.add(c2, fwd, 300.0)), (gh["face"], ge["face"]))
OF.LF2_ON = True
FC.FC1_ON = False
t3, _ = tac(phase="engage")
run(t3, st)
g3 = t3.line_group("Line 2", l2, c2, 30.0)
FC.FC1_ON = True
ref = {"name": "Line 2", "units": ["A1.2"], "task": "move", "to": [c2[0], c2[1]], "shape": "line",
       "face": list(T.add(c2, (0.0, 1.0), 300.0)), "run": False, "engage_within_m": 30.0}
check("switch off: the Line 2 group is byte identical to the old one", json.dumps(g3) == json.dumps(ref), g3)
t4, _ = tac(phase="engage")
t4.siege_def = lambda: True
run(t4, st)
g4 = t4.line_group("Line 2", l2, c2, 30.0)
check("siege: line groups keep the plan face", g4["face"] == ref["face"], g4["face"])

# ---------------------------------------------------------------- scene 1 with FC1 on and off
r_on = S.run_scene(1)
with S.switches_off(S.resolve(["twai_frontface.FC1_ON"])):
    r_off = S.run_scene(1)
check("scene 1: no FC1 error, no run error, invariants not worse than with FC1 off",
      not any("FC1" in x for x in r_on["logged_errors"]) and not r_on["errors"]
      and sum(r_on["invariants"].values()) <= sum(r_off["invariants"].values()),
      (r_on["logged_errors"], r_on["errors"], r_on["invariants"], r_off["invariants"]))

print("all checks passed" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails)))
sys.exit(len(fails))
