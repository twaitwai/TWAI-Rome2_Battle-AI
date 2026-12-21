"""test_twai_rcd1.py - RCD1 (owner game test 20261221_195615): a re-crewed tower occupies its vehicle again first, then gets the
dock order; a take-over tower that does not start goes to the game AI after 20 s (not 60 s). The deployment crews are never
touched. Fix 21.12. (owner, test 20261221_212014): with RCD1_AT_ONCE a take-over tower goes to the game AI at once (section H);
sections A to G run the occupy path with RCD1_AT_ONCE off. Checks twai_recrewdock and its two hooks in twai_siege (real SiegeAttack, stub tactician).
Start: python twai_dev\\tests\\test_twai_rcd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math

import twai_ladgame as LG
import twai_recrewdock as RC
import twai_siege as SG
import twai_towersync as TS

fails = []
RC.RCD1_AT_ONCE = False   # sections A to G: the occupy path (RCD1_AT_ONCE off); section H: the default


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class City:
    def wall_dist(self, x, z):
        return 200.0

    def is_inside(self, x, z):
        return False


class Tac:
    def __init__(self):
        self.logs, self.tick, self.city, self.hands_off = [], 0, City(), set()

    def log(self, s):
        self.logs.append(s)

    def elevated(self, u):
        return False


def mk():
    """A siege attack in the assault phase: vehicles 3 (take-over crew A1.3) and 5 (deployment crew A1.5)."""
    tac = Tac()
    sa = SG.SiegeAttack(tac)
    sa.phase, sa.phase_t, sa.open_gates = "assault", 0, set()
    sa.kinds = {"A1.3": "tower", "A1.5": "tower"}
    sa.veh_kind = {3: "tower", 5: "tower"}
    sa.veh_crew = {5: "A1.5", 3: "A1.3"}
    sa.jobs = {"A1.3": {"what": "wall piece", "k": 28079, "pos": (58.0, -307.0), "since": 100, "start_d": 218.0,
                        "claimed": True},
               "A1.5": {"what": "wall piece", "k": 28120, "pos": (52.0, -346.0), "since": 100, "start_d": 220.0,
                        "claimed": True}}
    TS.TS1_ON = False
    return sa


D0 = math.hypot(276.0 - 58.0, -424.0 + 307.0)    # A1.3 at its start to wall piece 28079


def unit(uid, x=276.0, z=-424.0):
    return {"id": uid, "x": x, "z": z, "kind": "inf", "width": 7.0, "moving": False}


def run(sa, uid, tick, x=276.0, z=-424.0):
    """One _carrier_group call; returns the groups added."""
    sa.tac.tick = tick
    gs = []
    sa._carrier_group(unit(uid, x, z), lambda g, why: gs.append(g), sa.tac.city)
    return gs


# ---------------------------------------------------------------- A. the claim of a take-over crew
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
gs = run(sa, "A1.3", 103)
check("A1 owner test: the take-over crew A1.3 gets occupy on vehicle 3 first (no dock order in this tick)",
      len(gs) == 1 and gs[0]["task"] == "occupy" and gs[0]["vehicle"] == 3, gs)
j = sa.jobs["A1.3"]
check("A2 ... the claim clock starts now (not in direct_claim), once, one RCD1 log line naming the unit and the vehicle",
      j["claim"] == (3, 103) and j["rcd1"] == 103
      and sum(1 for s in sa.tac.logs if s.startswith("RCD1: A1.3 took vehicle 3 over by script: occupy again, then the dock order")) == 1,
      (j, sa.tac.logs))
gs = run(sa, "A1.3", 104)
check("A4 the next tick the claim goes on (occupy again, no second claim, no new log)",
      gs and gs[0]["task"] == "occupy" and j["claim"] == (3, 103) and sum(s.startswith("RCD1: ") for s in sa.tac.logs) == 1,
      (gs, sa.tac.logs))
j.pop("claim")      # _update_job popped it after ATT_CLAIM_HOLD_S at the vehicle
j["since"], j["start_d"] = 110, D0
gs = run(sa, "A1.3", 111)
check("A5 after the claim: one dock order (assault on the wall piece), no new claim",
      gs and gs[0]["task"] == "assault" and gs[0]["building"] == 28079 and "claim" not in j, gs)
gs = run(sa, "A1.5", 111, 272.0, -402.0)
check("A6 the deployment crew A1.5 gets the dock order directly: no occupy, no RCD1 line",
      gs and gs[0]["task"] == "assault" and "rcd1" not in sa.jobs["A1.5"] and "claim" not in sa.jobs["A1.5"], gs)

# ---------------------------------------------------------------- B. a claim already set by direct_claim restarts after TS1
sa = mk()
sa.jobs["A1.3"]["claim"] = (3, 91)      # direct_claim set it at the creation, TS1 held the tower since
RC.took_over(sa, "A1.3", 3, 90)
run(sa, "A1.3", 125)
check("B1 a claim of direct_claim that ran during the TS1 hold starts again when the hold is over",
      sa.jobs["A1.3"]["claim"] == (3, 125), sa.jobs["A1.3"])
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
sa.jobs["A1.3"]["claimed"] = True       # direct_claim: "holds its tower since the deployment" (false for a take-over)
gs = run(sa, "A1.3", 103)
check("B2 'claimed' of direct_claim no longer blocks the occupy for a take-over crew", gs and gs[0]["task"] == "occupy", gs)

# ---------------------------------------------------------------- C. TS1 first: the claim starts after its hold
sa = mk()
TS.TS1_ON = True
tm = TS.mem(sa)
tm.update(go=False, now=103, veh=True)
RC.took_over(sa, "A1.3", 3, 90)
gs = run(sa, "A1.3", 103)
check("C1 TS1 holds the tower (pure halt): no claim, no RCD1 line yet",
      gs and gs[0]["task"] == "halt" and "claim" not in sa.jobs["A1.3"] and not sa.tac.logs, (gs, sa.tac.logs))
tm["go"] = True
tm.setdefault("danger", {})
tm["ready"] = {3: True, 5: True}
gs = run(sa, "A1.3", 121)
check("C2 TS1 lets it go: the claim starts that tick", gs and gs[0]["task"] == "occupy" and sa.jobs["A1.3"]["claim"] == (3, 121), gs)
TS.TS1_ON = False

# ---------------------------------------------------------------- D. take-over only
sa = mk()
check("D1 a unit that never took a vehicle over (no marker) gets no claim",
      run(sa, "A1.3", 103)[0]["task"] == "assault" and "rcd1" not in sa.jobs["A1.3"])
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
sa.veh_crew[3] = "A1.9"
check("D2 the marker counts only while the unit is still the crew of that vehicle",
      run(sa, "A1.3", 103)[0]["task"] == "assault")
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
sa.jobs["A1.3"]["what"], sa.jobs["A1.3"]["k"] = "gate", 11
check("D3 a gate job (ram) keeps its own rules", run(sa, "A1.3", 103)[0]["task"] != "occupy" or "rcd1" not in sa.jobs["A1.3"])
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
sa.jobs["A1.3"]["game"] = 95
check("D4 a job already with the game AI is left alone", run(sa, "A1.3", 103)[0]["task"] == "release" and "rcd1" not in sa.jobs["A1.3"])

# ---------------------------------------------------------------- E. one claim per take-over, a new take-over earns a new one
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
run(sa, "A1.3", 103)
sa.jobs["A1.3"].pop("claim")
sa.jobs["A1.3"].update(since=110, start_d=D0)
run(sa, "A1.3", 111)
run(sa, "A1.3", 112)
check("E1 after the claim there is no second one (no loop of occupy orders)",
      "claim" not in sa.jobs["A1.3"] and sum(s.startswith("RCD1: ") for s in sa.tac.logs) == 1, sa.tac.logs)
RC.took_over(sa, "A1.3", 3, 200)
run(sa, "A1.3", 201)
check("E2 a second take-over of the same vehicle claims again", sa.jobs["A1.3"].get("claim") == (3, 201), sa.jobs["A1.3"])

# ---------------------------------------------------------------- F. the tower did not start
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
run(sa, "A1.3", 103)
j = sa.jobs["A1.3"]
j.pop("claim")
j.update(since=110, start_d=D0)
gs = run(sa, "A1.3", 125)
check("F1 15 s after the dock order, no progress: still waiting (RCD1_STUCK_S is 20)", "game" not in j and gs[0]["task"] == "assault", (gs, j))
gs = run(sa, "A1.3", 130, 272.0, -422.0)
check("F2 20 s after the dock order with 4 m gained: it moves, no hand-over", "game" not in j and gs[0]["task"] == "assault", (gs, j))
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
run(sa, "A1.3", 103)
j = sa.jobs["A1.3"]
j.pop("claim")
j.update(since=110, start_d=D0)
gs = run(sa, "A1.3", 130, 276.0, -423.0)
check("F3 owner test: 20 s after the dock order, under 3 m gained: to the game AI at once (release group)",
      j.get("game") == 130 and gs and gs[0]["task"] == "release", (gs, j))
check("F4 ... the log line RCD1 and the LG1 refuse line",
      any(s == "RCD1: A1.3's tower did not start in 20 s: to the game AI" for s in sa.tac.logs)
      and any(s.startswith("LG1: A1.3 did not start in 20 s") for s in sa.tac.logs), sa.tac.logs)
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
run(sa, "A1.3", 103)
j = sa.jobs["A1.3"]
j.pop("claim")
j.update(since=110, start_d=25.0)
check("F5 a tower already at the wall (30 m) is not 'stuck'", run(sa, "A1.3", 140, 58.0, -330.0)[0]["task"] == "assault" and "game" not in j)
sa = mk()
LG.LG1_ON = False
RC.took_over(sa, "A1.3", 3, 90)
run(sa, "A1.3", 103)
j = sa.jobs["A1.3"]
j.pop("claim")
j.update(since=110, start_d=D0)
gs = run(sa, "A1.3", 140)
LG.LG1_ON = True
f6 = "game" not in j and gs[0]["task"] == "assault"
sa = mk()
sa.jobs["A1.5"].update(since=110, start_d=D0)
gs = run(sa, "A1.5", 140, 272.0, -402.0)
check("F6 with LG1 off nothing is handed over; a deployment crew that stands is left to the old 60 s rule",
      f6 and "game" not in sa.jobs["A1.5"] and gs[0]["task"] == "assault")

# ---------------------------------------------------------------- G. switch off, robustness
RC.RCD1_ON = False
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
g1 = run(sa, "A1.3", 103)[0]["task"] == "assault" and "_rcd1" not in sa.__dict__
RC.RCD1_ON = True
check("G1 switch off: the take-over crew gets the dock order directly like before; a broken siege object does not raise",
      g1 and RC.step(object(), {"what": "wall piece"}, {"id": "A1.3"}) is False and RC.took_over(object(), "A1.3", 3, 1) is None)

# ---------------------------------------------------------------- H. fix 21.12.: a take-over tower goes to the game AI at once
RC.RCD1_AT_ONCE = True
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
gs = run(sa, "A1.3", 103)
check("H0 the wall numbers fit (Rome II, no WSH1 shift, LG1 sure): TWAI keeps the tower, occupy first (owner 21.12.)",
      gs and gs[0]["task"] == "occupy" and "game" not in sa.jobs["A1.3"], gs)
_shift = RC._shifted
RC._shifted = lambda sa: True   # the Attila case: WSH1 knows a shift (or LG1 is unsure)
sa = mk()
RC.took_over(sa, "A1.3", 3, 90)
gs = run(sa, "A1.3", 103)
j = sa.jobs["A1.3"]
h1 = (len(gs) == 1 and gs[0]["task"] == "release" and j.get("game") == 103 and "claim" not in j
      and sum(1 for s in sa.tac.logs if s.startswith("RCD1: A1.3 took vehicle 3 over by script: the game AI drives its tower to "
                                                     "wall piece 28079 at once")) == 1)
g1, gs = gs, run(sa, "A1.5", 103, 272.0, -402.0)
check("H1 owner test 212014 (numbers shifted): the take-over crew A1.3 hands its tower to the game AI on its first free tick "
      "(release, no occupy, one RCD1 line); the deployment crew A1.5 still gets TWAI's dock order",
      h1 and gs and gs[0]["task"] == "assault" and "game" not in sa.jobs["A1.5"], (g1, j, sa.tac.logs, gs))
sa = mk()
LG.LG1_ON = False
RC.took_over(sa, "A1.3", 3, 90)
gs = run(sa, "A1.3", 103)
LG.LG1_ON = True
check("H2 LG1 off (no hand-over possible): the occupy path runs as before", gs and gs[0]["task"] == "occupy"
      and sa.jobs["A1.3"]["claim"] == (3, 103), gs)
RC._shifted = _shift

if fails:
    print("RESULT rcd1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT rcd1: OK (0 errors)")
