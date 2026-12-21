"""test_twai_ts1.py - TS1 (owner 21.12., game test 20261221_154232): towers and ladders set off together; one far ahead
waits, except in reach of enemy artillery or bows. Start: python twai_dev\\tests\\test_twai_ts1.py"""
import _twaipath  # noqa: F401,E402
import os

import twai_towersync as TS

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


ROLE = {"A1.7": "missile_inf"}
DB = {"bow_unit": {"missile": {"type": "arrow", "range": 150}, "land_unit": "x_bowmen", "name": "Bowmen"},
      "xbow_unit": {"missile": {"type": "arrow", "range": 135}, "land_unit": "mk_t1_armbrustschutzen_crossbow", "name": "Armbrust"},
      "sling_unit": {"missile": {"type": "sling", "range": 120}, "land_unit": "slingers", "name": "Slingers"},
      "cat_unit": {"missile": {"type": "rock", "range": 300}, "land_unit": "catapult", "name": "Catapult"}}


class Tac:
    def __init__(self):
        self.logs, self.db, self.city = [], DB, None

    def own(self, st):
        return st["units"]

    def eff_role(self, u):
        return ROLE.get(u["id"], "infantry")

    def foe_role(self, e):
        return "artillery" if e.get("type") == "cat_unit" else "missile_inf"

    def log(self, s):
        self.logs.append(s)


class SA:
    def __init__(self):
        self.tac, self.phase, self.open_gates, self.docked = Tac(), "assault", set(), {}
        self.veh_crew = {1: "A1.5", 2: "A1.6", 3: "A1.7", 4: "A1.9"}
        self.veh_kind = {1: "tower", 2: "tower", 3: "tower", 4: "ram"}
        self.jobs = {u: {"what": "wall piece", "k": 9, "pos": (0.0, 0.0), "since": 1, "start_d": 300.0}
                     for u in ("A1.5", "A1.6", "A1.7")}
        self.veh_job = {}


def st_of(tick, pos=None):
    pos = pos or {1: 300.0, 2: 300.0, 3: 300.0, 4: 300.0}
    units = [{"id": "A1.%d" % n, "kind": "inf", "x": 0.0, "z": pos.get({5: 1, 6: 2, 7: 3, 9: 4}.get(n), 300.0)}
             for n in (5, 6, 7, 8, 9)]
    return {"tick": tick, "units": units, "vehicles": {i: {"x": 0.0, "z": z} for i, z in pos.items()}}


def carrier(sa, uid):
    gs = []
    held = TS.hold(sa, sa.jobs[uid], {"id": uid}, lambda g, why: gs.append(g))
    return held, gs


sa = SA()
TS.step(sa, st_of(10))
h, gs = carrier(sa, "A1.5")
check("1 owner game test: vehicle 3 has a missile crew (MSC1 drops it): the others wait by a pure halt (no march order)",
      h and gs[0]["task"] == "halt" and gs[0]["pure"] and not sa._ts1["go"], (h, gs, sa._ts1["ready"]))
check("2 the ram is no wall vehicle (not waited for)", 4 not in sa._ts1["ready"])
TS.step(sa, st_of(11))
check("3 the held job's no-move timers start again (no 'no siege equipment' drop)",
      sa.jobs["A1.5"]["since"] == 11 and abs(sa.jobs["A1.5"]["start_d"] - 300.0) < 0.1)
sa.veh_crew[3] = "A1.8"       # a melee unit took vehicle 3 over
TS.step(sa, st_of(20))
h, gs = carrier(sa, "A1.5")
check("4 all crews melee: they set off together, one log line", sa._ts1["go"] and not h
      and any("all 3 towers and ladders have a melee crew" in s for s in sa.tac.logs))
sa = SA()
TS.step(sa, st_of(10))
TS.step(sa, st_of(10 + TS.TS1_MAX_S))
check("5 at most TS1_MAX_S: the others set off without vehicle 3", sa._ts1["go"] and any("waited 120 s" in s for s in sa.tac.logs))
sa = SA()
sa.veh_crew[3] = "A1.8"
TS.step(sa, st_of(10, {1: 200.0, 2: 290.0, 3: 300.0, 4: 300.0}))
h, gs = carrier(sa, "A1.5")
check("6 a tower 90 m ahead of the slowest waits (pure halt), one log line", h and any("is 90 m ahead of the slowest tower: it waits" in s for s in sa.tac.logs), sa.tac.logs)
h2, _ = carrier(sa, "A1.6")
check("7 a tower 10 m ahead goes on", not h2)
TS.step(sa, st_of(11, {1: 200.0, 2: 210.0, 3: 210.0, 4: 300.0}))
h, gs = carrier(sa, "A1.5")
check("8 the others came near (10 m): it goes on", not h and any("goes on, the others are near" in s for s in sa.tac.logs))
TS.step(sa, st_of(12, {1: 200.0, 2: 225.0, 3: 230.0, 4: 300.0}))
h, gs = carrier(sa, "A1.5")
check("9 below TS1_AHEAD_M it does not stop again", not h)
sa.jobs["A1.5"]["game"] = 5
TS.step(sa, st_of(13, {1: 100.0, 2: 300.0, 3: 300.0, 4: 300.0}))
check("10 a tower with the game AI is never taken back for a wait", carrier(sa, "A1.5")[0] is False)


def foes(t, z=200.0):
    return [{"id": "E1.3", "type": t, "x": 0.0, "z": z}]


for n, (t, stop, what) in enumerate([("bow_unit", False, "bows"), ("cat_unit", False, "artillery"),
                                     ("xbow_unit", True, "crossbows"), ("sling_unit", True, "slings")], 11):
    sa = SA()
    sa.veh_crew[3] = "A1.8"
    TS.step(sa, st_of(10, {1: 200.0, 2: 300.0, 3: 300.0, 4: 300.0}), foes(t, 120.0))
    h, _ = carrier(sa, "A1.5")
    check("%d owner: in reach of %s it %s" % (n, what, "may wait" if stop else "does not wait"), h is stop,
          (h, sa.tac.logs[-2:]))
sa = SA()
TS.step(sa, st_of(10), foes("bow_unit", 250.0))
check("15 bows reach a tower that waits for the crews: it sets off", carrier(sa, "A1.5")[0] is False
      and any("in reach of E1.3 (artillery or bows): it does not wait" in s for s in sa.tac.logs))
sa = SA()
TS.step(sa, st_of(10), foes("bow_unit", 800.0))
check("16 bows out of reach: the wait stays", carrier(sa, "A1.5")[0] is True)
sa = SA()
sa.open_gates = {"West gate"}
TS.step(sa, st_of(10))
check("17 a gate job or an open gate: no wait", carrier(sa, "A1.5")[0] is False or sa._ts1["go"] is False)
TS.TS1_ON = False
sa = SA()
TS.step(sa, st_of(10))
check("18 switch off: no wait", carrier(sa, "A1.5")[0] is False)
TS.TS1_ON = True
sa = SA()
sa.veh_crew[3] = "A1.8"
for t in range(10, 40):   # vehicle 3 stands still (stuck or lost): 1 and 2 do not wait for it
    TS.step(sa, st_of(t, {1: 200.0 - (t - 10), 2: 205.0 - (t - 10), 3: 300.0, 4: 300.0}))
check("21 a stuck vehicle (no move in TS1_STUCK_S) is no slowest one to wait for", carrier(sa, "A1.5")[0] is False,
      sa._ts1["mv"])
sa = SA()
sa.veh_crew[3] = "A1.8"
for t in range(10, 75):
    TS.step(sa, st_of(t, {1: 200.0, 2: 300.0 - 0.1 * (t - 10), 3: 300.0 - 0.1 * (t - 10), 4: 300.0}))
    h, _ = carrier(sa, "A1.5")
check("22 a tower ahead waits at most TS1_AHEAD_MAX_S, then goes on for good", h is False
      and any("waited 60 s ahead of the others: it goes on" in s for s in sa.tac.logs), sa.tac.logs[-3:])
src = open(os.path.join(MOD_CODE, "twai_siege.py"), encoding="utf-8").read()
check("19 hooks: step after MC1, hold before the LG1 hand-over",
      0 < src.find('"twai_misscrew").step(self, st)') < src.find('"twai_towersync").step(self, st, foes)')
      and 0 < src.find('"twai_towersync").hold(self, j, u, add)') < src.find('"twai_ladgame").hand(self, j, u'))
sa = SA()
sa.veh_kind = None
TS.step(sa, st_of(10))
check("20 an error: no exception, one log line", any("TS1: error" in s for s in sa.tac.logs))
print("RESULT ts1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAIL", 22, len(fails)))
raise SystemExit(len(fails))
