"""test_twai_tw1.py - TW1 (owner 21.12., game test 20261221_152207): melee foot walks 50 m behind the towers and ladders
and climbs as soon as one docks (update_follow takes them). Start: python twai_dev\\tests\\test_twai_tw1.py"""
import _twaipath  # noqa: F401,E402
import math
import os

import twai_towerwalk as TW

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


ROLE = {"A1.7": "missile_inf"}


class Tac:
    def __init__(self):
        self.logs, self.hands_off = [], set()

    def eff_role(self, u):
        return ROLE.get(u["id"], "infantry")

    def log(self, s):
        self.logs.append(s)


class SA:
    def __init__(self):
        self.tac, self.phase, self.open_gates = Tac(), "assault", set()
        self.veh_crew = {1: "A1.5", 2: "A1.6", 3: "A1.9"}
        self.veh_kind = {1: "tower", 2: "tower", 3: "ram"}
        self.jobs = {"A1.5": {"what": "wall piece", "k": 28120, "pos": (0.0, 0.0), "game": 3},
                     "A1.6": {"what": "wall piece", "k": 28116, "pos": (100.0, 0.0)},
                     "A1.9": {"what": "gate", "k": 11, "pos": (300.0, 0.0)}}
        self.veh_job, self.docked, self.follow, self.no_follow, self.reocc, self.burn = {}, {}, {}, set(), {}, None


def st_of():
    return {"tick": 10, "vehicles": {1: {"x": 0.0, "z": 200.0}, 2: {"x": 100.0, "z": 200.0}, 3: {"x": 300.0, "z": 200.0}}}


def foot(ids, z=400.0):
    return [{"id": i, "kind": "inf", "x": 10.0 * n, "z": z} for n, i in enumerate(ids)]


def run(sa, rest):
    gs = []
    TW.step(sa, st_of(), rest, lambda g, why: gs.append(g))
    return gs


REST = foot(["A1.2", "A1.3", "A1.4", "A1.7", "A1.8", "A1.10", "A1.11"]) + [{"id": "A1.12", "kind": "cav", "x": 0, "z": 400}]
sa = SA()
gs = run(sa, REST)
walk = {g["units"][0]: g for g in gs}
check("1 two towers on their way: 3 melee walkers each (6), none for the ram", len(gs) == 6
      and sorted(sa._tw1.values()) == [1, 1, 1, 2, 2, 2], sa._tw1)
check("2 no missile unit and no rider walks", "A1.7" not in walk and "A1.12" not in walk)
p = [walk[u]["to"] for u in walk if sa._tw1[u] == 1]
check("3 owner 21.12.: 50 m behind the tower (away from the wall), side by side 14 m apart",
      all(abs(q[1] - 250.0) < 0.5 for q in p) and sorted(round(q[0]) for q in p) == [-14, 0, 14], p)
check("4 a tower with the game AI (LG1) gets walkers too", any(sa._tw1[u] == 1 for u in walk))
check("5 walk, free form, one unit per group", all(g["task"] == "move" and g["run"] is False and g["free_form"] for g in gs))
check("6 one log line per walker", sum("walks behind the tower" in s for s in sa.tac.logs) == 6)
gs2 = run(sa, REST)
check("7 the next tick keeps the same walkers (no new log line)", sorted(g["units"][0] for g in gs2) == sorted(walk)
      and sum("walks behind" in s for s in sa.tac.logs) == 6)
sa.docked[28120] = {"to": (0, 0)}
gs3 = run(sa, [u for u in REST if sa._tw1.get(u["id"]) != 1])
check("8 docked: its walkers are free (update_follow took them), the other tower keeps its own",
      sorted(sa._tw1.values()) == [2, 2, 2] and len(gs3) == 3, sa._tw1)
sa = SA()
sa.open_gates = {"West gate"}
check("9 a gate is open: no walkers (the gate rules lead)", run(sa, REST) == [])
sa = SA()
sa.phase = "approach"
check("10 not before the assault", run(sa, REST) == [])
sa = SA()
sa.follow = {"A1.2": {}}
sa.tac.hands_off = {"A1.3"}
gs = run(sa, REST)
check("11 followers and units with the game AI do not walk", not {"A1.2", "A1.3"} & {g["units"][0] for g in gs})
TW.TW1_ON = False
check("12 switch off: nothing", run(SA(), REST) == [])
TW.TW1_ON = True
sa = SA()
sa.veh_kind = None
check("13 an error: no exception, one log line", run(sa, REST) == [] and any("TW1: error" in s for s in sa.tac.logs))
src = open(os.path.join(MOD_CODE, "twai_siege.py"), encoding="utf-8").read()
check("14 hook after update_follow and the follow groups", src.find("self.update_follow(st, rest, opened)")
      < src.find('__import__("twai_towerwalk").step(self, st, rest, add)') and '"twai_towerwalk"' in src)
check("15 TW1_UNITS is the follower count of a docked tower", TW.TW1_UNITS == __import__("twai_siege").ATT_FOLLOW_UNITS)
print("RESULT tw1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAIL", 15, len(fails)))
raise SystemExit(len(fails))
