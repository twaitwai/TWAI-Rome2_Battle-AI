"""test_twai_ir1.py - IR1 (twai_idlerider.py, hook in Tactician.step right after CH1): an idle shock or melee rider
gets a job (hammer on a bound enemy, or a ride round behind the own line to a rider fight on the other flank).
Frame of test_twai_bk1.py. Synthetic scenes (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_ir1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_cavhold as CH
import twai_idlerider as IR
import twai_linekeep as LK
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


# A1.4, A1.6 Equites (shock_cav); A1.1 the general; A1.2 principes, A1.3 hoplites (line 1); E1.5 Equites, E1.1 the
# enemy general, E1.2 / E1.3 cataphracts, E1.7 axe warriors (foot), E1.9 hoplites (spears).
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.6": ("Rom_Equites", "cav"),
         "E1.1": ("Rom_General", "cav"), "E1.5": ("Rom_Equites", "cav"), "E1.7": ("Gal_Axewarriors", "inf"),
         "E1.2": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"), "E1.3": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"),
         "E1.9": ("Gre_Hoplites", "inf")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150, "E1.7": 150, "E1.9": 150}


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
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "reserve", "A1.6": "reserve"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {"A1.4": 100, "A1.6": 100}
    return t


BASE = [{"name": "Line", "units": ["A1.2", "A1.3"], "task": "halt"},
        {"name": "others", "units": ["A1.4"], "task": "halt", "engage_within_m": 40},
        {"name": "General behind the line", "units": ["A1.1"], "task": "halt"}]
# line 1 at z 0, the axe warriors in melee with the principes, A1.4 idle 160 m off on the left
P0 = {"A1.1": (0, -60), "A1.2": (0, 0), "A1.3": (60, 0), "A1.4": (-150, -40), "E1.7": (0, 15)}


def run(t, st, groups):
    gs = copy.deepcopy(groups)
    IR.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def idle_run(t, pos, groups=BASE, t0=100, secs=15, kw=None, moves=None):
    """Same groups every second from t0 to t0 + secs; moves: tick -> {uid: (x, z)}. Returns the last groups."""
    gs = None
    for k in range(t0, t0 + secs + 1):
        p = dict(pos, **((moves or {}).get(k) or {}))
        gs = run(t, scene(k, p, **(kw or {})), groups)
    return gs


def ir(logs):
    return [x for x in logs if x.startswith("IR1")]


OLD_ON = IR.IR1_ON
IR.IR1_ON = True
# 1-4 idle time and the hammer on a bound foot enemy
logs = []
t = tactician(logs)
gs = idle_run(t, P0, secs=14)
check("14 s idle: no job yet", holder(gs, "A1.4").get("name") == "others", holder(gs, "A1.4"))
gs = run(t, scene(115, P0), BASE)
h = holder(gs, "A1.4")
check("15 s idle: IR1 hammer on the bound E1.7 from the rear", h.get("name") == "IR1 hammer A1.4"
      and h.get("task") == "attack" and h.get("target") == "E1.7" and h.get("attack_from") == "rear", h)
check("log 'IR1: A1.4 idle 15 s: hammer on E1.7 (bound with A1.2'",
      any(x.startswith("IR1: A1.4 idle 15 s: hammer on E1.7 (bound with A1.2") for x in logs), ir(logs))
check("the rider left the others group, the line group stays", "A1.4" not in holder(gs, "A1.2").get("units", [])
      and holder(gs, "A1.2").get("name") == "Line" and not any(g.get("name") == "others" for g in gs), gs)
# 5 the general never gets a job
logs = []
t = tactician(logs)
gs = idle_run(t, P0, groups=[BASE[0], {"name": "others", "units": ["A1.1"], "task": "halt"}])
check("the general idle 15 s: no IR1 job (GN2 keeps him)", holder(gs, "A1.1").get("name") == "others", ir(logs))
# 6 a rider that moves is not idle
logs = []
t = tactician(logs)
mv = {k: {"A1.4": (-150, -40 + 2 * (k - 100))} for k in range(100, 116)}
gs = idle_run(t, P0, moves=mv)
check("a rider moving 2 m/s is not idle", holder(gs, "A1.4").get("name") == "others", ir(logs))
# 7 an order change restarts the count
logs = []
t = tactician(logs)
idle_run(t, P0, secs=9)
g2 = [BASE[0], {"name": "Reserve", "units": ["A1.4"], "task": "halt"}, BASE[2]]
gs = idle_run(t, P0, groups=g2, t0=110, secs=10)
check("an order change at 10 s restarts the idle count (no job 10 s later)", holder(gs, "A1.4").get("name")
      == "Reserve", ir(logs))
# 8 running jobs are left alone (attack, hammer wait move, CH1 wait, Claude directive)
kept = []
for gx in ({"name": "Hammer A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.7"},
           {"name": "Hammer A1.4", "units": ["A1.4"], "task": "move", "to": [-150, -40]},
           {"name": "CH1 A1.4 waits", "units": ["A1.4"], "task": "move", "to": [-150, -40]},
           {"name": "Claude: hold", "units": ["A1.4"], "task": "halt"}):
    logs = []
    t = tactician(logs)
    gs = idle_run(t, P0, groups=[BASE[0], gx, BASE[2]], secs=20)
    kept.append(holder(gs, "A1.4").get("name") == gx["name"] and not ir(logs))
check("no job under an attack, a Hammer move, a CH1 wait or a Claude directive", all(kept), kept)
# 9-10 a free enemy rider within 40 m: no job (no back turned), and a running job waits
logs = []
t = tactician(logs)
gs = idle_run(t, dict(P0, **{"E1.5": (-150, -5)}))
check("free enemy rider E1.5 35 m off: no hammer (no back turned)", holder(gs, "A1.4").get("name") == "others",
      (holder(gs, "A1.4"), ir(logs)))
logs = []
t = tactician(logs)
idle_run(t, P0)
gs = run(t, scene(117, dict(P0, **{"E1.5": (-150, -5)})), BASE)
gs2 = run(t, scene(118, P0), BASE)
check("a running job waits while a free enemy rider is within 40 m, then goes on",
      holder(gs, "A1.4").get("name") == "others" and holder(gs2, "A1.4").get("name") == "IR1 hammer A1.4",
      (holder(gs, "A1.4"), holder(gs2, "A1.4")))
# 11 enemy riders bound with own riders come first
P1 = dict(P0, **{"A1.6": (-100, 60), "E1.5": (-100, 75)})
logs = []
t = tactician(logs)
gs = idle_run(t, P1, groups=BASE + [{"name": "Fight", "units": ["A1.6"], "task": "attack", "target": "E1.5"}])
check("prefers the enemy rider E1.5 bound with own rider A1.6 over the foot E1.7", holder(gs, "A1.4").get("target")
      == "E1.5", (holder(gs, "A1.4"), ir(logs)))
# 12 a spear unit bound only by a rider is a free spear: never the target
P2 = dict(P0, **{"A1.6": (-100, 60), "E1.9": (-100, 75)})
logs = []
t = tactician(logs)
gs = idle_run(t, P2, groups=BASE + [{"name": "Fight", "units": ["A1.6"], "task": "attack", "target": "E1.9"}])
check("free spears E1.9 (bound only by a rider) never the target: E1.7 instead", holder(gs, "A1.4").get("target")
      == "E1.7", (holder(gs, "A1.4"), ir(logs)))
# 13 a target within the SR1 ring of a free spear is not taken
P3 = dict(P0, **{"E1.9": (20, 70)})
logs = []
t = tactician(logs)
gs = idle_run(t, P3)
check("target with free spears within 80 m: no job", holder(gs, "A1.4").get("name") == "others", ir(logs))
# 14-16 the ride round behind the line to a rider fight on the other flank (E1.7 305 m off: no hammer)
P4 = {"A1.1": (0, -60), "A1.2": (0, 0), "A1.3": (60, 0), "A1.4": (-300, -40), "E1.7": (0, 15), "A1.6": (300, 40),
      "E1.5": (300, 55)}
G4 = BASE + [{"name": "Fight", "units": ["A1.6"], "task": "attack", "target": "E1.5"}]
logs = []
t = tactician(logs)
gs = idle_run(t, P4, groups=G4)
h = holder(gs, "A1.4")
fwd = LK.axes(t)[0]
wps = (h.get("waypoints") or []) + [h.get("to") or [0, 0]]
back = min(LK.dot(P4[k], fwd) for k in ("A1.2", "A1.3"))
check("fight beyond 250 m: IR1 round move over waypoints behind the line", h.get("name") == "IR1 round A1.4"
      and h.get("task") == "move" and all(LK.dot(w, fwd) <= back - IR.IR1_BEHIND_M for w in wps), (h, ir(logs)))
check("log 'IR1: A1.4 idle 15 s: rides round behind the line to E1.5'",
      any(x.startswith("IR1: A1.4 idle 15 s: rides round behind the line to E1.5") for x in logs), ir(logs))
legs = list(zip([P4["A1.4"]] + [tuple(w) for w in wps], [tuple(w) for w in wps] + [P4["E1.5"]]))
gap = min(IR._seg(P4["E1.7"], a, b) for a, b in legs)
check("every leg keeps 60 m from E1.7 at the line front", gap >= IR.IR1_CLEAR_M, gap)
b = tuple(h.get("to") or (0, 0))
gs = run(t, scene(117, dict(P4, **{"A1.4": (b[0] - 10, b[1])})), G4)
check("near the last waypoint it turns in: IR1 strike on E1.5", holder(gs, "A1.4").get("name") == "IR1 strike A1.4"
      and holder(gs, "A1.4").get("target") == "E1.5", holder(gs, "A1.4"))
# 17 a blocked route: no round ride
P5 = dict(P4, **{"E1.2": (300, -20)})   # between the line end and the fight, 75 m from E1.5
logs = []
t = tactician(logs)
gs = idle_run(t, P5, groups=G4)
check("an enemy on the last leg (75 m from the fight): no round ride", holder(gs, "A1.4").get("name") == "others",
      (holder(gs, "A1.4"), ir(logs)))
# 18 outnumbered rider fight: not worth joining
P6 = dict(P1, **{"E1.2": (-90, 80), "E1.3": (-110, 80)})
logs = []
t = tactician(logs)
gs = idle_run(t, P6, groups=BASE + [{"name": "Fight", "units": ["A1.6"], "task": "attack", "target": "E1.5"}])
check("rider fight against three (local and forecast low): not joined", holder(gs, "A1.4").get("target")
      not in ("E1.5", "E1.2", "E1.3"), (holder(gs, "A1.4"), ir(logs)))
# 19-21 the job: kept 15 s, paused by F5, ended softly after 15 s
logs = []
t = tactician(logs)
idle_run(t, P0)
free = dict(P0, **{"E1.7": (0, 60)})   # E1.7 out of the melee
gs = run(t, scene(120, free), BASE)
check("job kept within 15 s although E1.7 is out of the melee", holder(gs, "A1.4").get("name") == "IR1 hammer A1.4",
      holder(gs, "A1.4"))
f5 = [BASE[0], {"name": "F5 out", "units": ["A1.4"], "task": "move", "to": [-200, -80]}, BASE[2]]
gs = run(t, scene(122, P0), f5)
gs2 = run(t, scene(123, P0), BASE)
check("an F5 out ride pauses the job, then it goes on", holder(gs, "A1.4").get("name") == "F5 out"
      and holder(gs2, "A1.4").get("name") == "IR1 hammer A1.4", (holder(gs, "A1.4"), holder(gs2, "A1.4")))
gs = run(t, scene(131, free), BASE)
check("after 15 s with nobody in melee with E1.7 the job ends (log)", holder(gs, "A1.4").get("name") == "others"
      and any("IR1: A1.4 job on E1.7 ends (nobody in melee with it)" in x for x in logs), ir(logs))
# 22 a Claude directive ends a running job at once
logs = []
t = tactician(logs)
idle_run(t, P0)
gs = run(t, scene(117, P0), [BASE[0], {"name": "Plan: A1.4 holds", "units": ["A1.4"], "task": "halt"}, BASE[2]])
check("a Claude plan task ends the job at once", holder(gs, "A1.4").get("name") == "Plan: A1.4 holds"
      and any("ends (Claude directive)" in x for x in logs), ir(logs))
# 23 switch off: identical groups
IR.IR1_ON = False
logs = []
t = tactician(logs)
gs = idle_run(t, P0, secs=20)
IR.IR1_ON = True
check("switch off: groups identical, no IR1 line", gs == BASE and not ir(logs), ir(logs))
# 24 the hook in Tactician.step is live (and silent with the switch off)
res = {}
for on in (True, False):
    IR.IR1_ON = on
    logs = []
    t = tactician(logs)
    t.gabil.avail, t.gabil.known = {}, True
    for k in range(200, 222):
        t.step(scene(k, P0))
    res[on] = ([g for g in t.last_groups or [] if "A1.4" in g.get("units", [])], ir(logs),
               [x for x in logs if "IR1 error" in x])
IR.IR1_ON = OLD_ON
check("full Tactician.step: A1.4 idle gets an IR1 group (on), none (off), no IR1 error",
      any(g["name"].startswith("IR1 ") for g in res[True][0]) and not any(
          g["name"].startswith("IR1 ") for g in res[False][0]) and not res[True][2] and not res[False][1],
      (res[True][0], res[True][1][:3], res[False][0]))

print("IR1: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
