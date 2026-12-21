"""test_twai_twx1.py - TWX1 (owner game test 20261221_195615): the two northern towers crossed and got in each other's way.
A1.5's tower (272,-402) went to wall piece 28120 (52,-346), A1.3's tower (276,-424), south of it, to 28079 (58,-307), north
of it. TWX1 puts towers and docks in order along the dock line and swaps two jobs that have not set off.
Checks twai_towerorder and its hook in twai_siege._new_jobs (real SiegeAttack, stub tactician).
Start: python twai_dev\\tests\\test_twai_twx1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math

import twai_siege as SG
import twai_towerorder as TW

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# the docks of the owner test (session log "main gate Southeast gate ... 5 docking pieces")
DOCKS = [(28120, (52.0, -346.0)), (28116, (32.0, -464.0)), (28079, (58.0, -307.0)), (28077, (25.0, -504.0)),
         (28098, (19.0, -543.0))]
VEH = {1: (265.0, -443.0), 2: (264.0, -464.0), 3: (276.0, -424.0), 4: (272.0, -402.0)}
CREW = {1: "A1.6", 2: "A1.2", 3: "A1.3", 4: "A1.5"}


class Tac:
    def __init__(self):
        self.logs, self.tick, self.units = [], 120, []
        self.city, self.hands_off = type("City", (), {"gates": [], "pieces": []})(), set()

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return self.units


def mk(jobs=None, docks=DOCKS, veh=VEH, crew=CREW, kinds="tower"):
    tac = Tac()
    sa = SG.SiegeAttack(tac)
    sa.phase = "assault"
    sa.sector = {"docks": [({"k": k, "pos": p}, (p[0] + 15.0, p[1])) for k, p in docks], "gate": {"k": 1, "pos": (30.0, -420.0)}}
    sa.veh_kind = {i: "tower" for i in veh}
    sa.veh_crew = {i: c for i, c in crew.items() if i in veh}
    sa.kinds = {c: kinds for c in sa.veh_crew.values()}
    sa.jobs = {}
    tac.units = [{"id": c, "x": veh[i][0] + 2.0, "z": veh[i][1], "kind": "inf", "width": 7.0, "moving": False}
                 for i, c in sa.veh_crew.items()]
    st = {"tick": 120, "vehicles": {i: {"x": p[0], "z": p[1]} for i, p in veh.items()}}
    for uid, k in (jobs or {}).items():
        p = dict(DOCKS)[k]
        u = next(x for x in tac.units if x["id"] == uid)
        sa.jobs[uid] = {"what": "wall piece", "k": k, "pos": p, "since": 100, "start_d": math.hypot(u["x"] - p[0], u["z"] - p[1])}
    return sa, st, tac


def new_jobs(sa, st):
    foot = [u for u in sa.tac.units if u["id"] not in sa.jobs]
    sa._new_jobs(foot, sa.tac, sa.sector["gate"], st, 120)


# ---------------------------------------------------------------- A. the assignment
ax = TW.axis([p for _k, p in DOCKS])
check("A1 the dock line axis is the principal direction of the docks (here about the z axis)", ax and abs(ax[1]) > 0.97, ax)
a = TW.assign([(i, p) for i, p in VEH.items()], DOCKS)
check("A2 owner test: the four towers keep their order along the line (1 -> 28116, 2 -> 28077, 3 -> 28120, 4 -> 28079)",
      a == {1: 28116, 2: 28077, 3: 28120, 4: 28079}, a)
th = math.radians(40.0)
rot = lambda p: (p[0] * math.cos(th) - p[1] * math.sin(th), p[0] * math.sin(th) + p[1] * math.cos(th))   # noqa: E731
b = TW.assign([(i, rot(p)) for i, p in VEH.items()], [(k, rot(p)) for k, p in DOCKS])
check("A3 no fixed map axis: the same scene turned by 40 degrees gives the same assignment", b == a, b)
check("A4 more towers than docks: no answer", TW.assign([(i, VEH[1]) for i in range(6)], DOCKS) is None)
check("A5 one dock or all docks on one spot: no axis, no answer", TW.axis([(5.0, 5.0)]) is None
      and TW.assign([(1, (0.0, 0.0)), (2, (1.0, 1.0))], [(7, (3.0, 3.0)), (8, (3.0, 3.0))]) is None)
c = TW.assign([(1, (0.0, 0.0)), (2, (0.0, 30.0))], [(7, (0.0, 100.0)), (8, (0.0, 0.0)), (9, (0.0, 40.0))])
check("A6 least total distance among the order-keeping choices (towers at 0 and 30: docks 0 and 40)", c == {1: 8, 2: 9}, c)

# ---------------------------------------------------------------- B. the owner test: A1.3 takes over vehicle 3 after A1.5 holds 28120
sa, st, tac = mk(jobs={"A1.5": 28120, "A1.6": 28116})
sa.veh_job = {4: dict(sa.jobs["A1.5"]), 1: dict(sa.jobs["A1.6"])}
new_jobs(sa, st)
check("B1 owner test: A1.3 (vehicle 3) gets 28120 and A1.5, which had not set off, 28079 (no crossing)",
      sa.jobs["A1.3"]["k"] == 28120 and sa.jobs["A1.5"]["k"] == 28079, {u: j["k"] for u, j in sa.jobs.items()})
check("B2 ... one log line TWX1 with both towers and both pieces",
      [s for s in tac.logs if s.startswith("TWX1: ")] == ["TWX1: towers 3 and 4 swap wall pieces 28079 and 28120 (side by side, no crossing)"],
      [s for s in tac.logs if "TWX1" in s])
check("B3 ... the swapped job has its new position and start distance, veh_job follows",
      sa.jobs["A1.5"]["pos"] == (58.0, -307.0) and abs(sa.jobs["A1.5"]["start_d"] - math.hypot(274.0 - 58.0, -402.0 + 307.0)) < 0.1
      and sa.veh_job[4]["k"] == 28079, (sa.jobs["A1.5"], sa.veh_job))
check("B4 ... no piece twice, all jobs on different pieces", len({j["k"] for j in sa.jobs.values()}) == len(sa.jobs), sa.jobs)
check("B5 A1.2 (vehicle 2) goes to 28077, vehicle 1 keeps 28116: the owner test order",
      (sa.jobs["A1.2"]["k"], sa.jobs["A1.6"]["k"]) == (28077, 28116), {u: j["k"] for u, j in sa.jobs.items()})
check("B6 the tower of A1.3 is south of the one of A1.5 and so is its piece (no crossing)",
      (sa.jobs["A1.3"]["pos"][1] < sa.jobs["A1.5"]["pos"][1]) == (VEH[3][1] < VEH[4][1]))

# ---------------------------------------------------------------- C. no swap of a tower that has set off
sa, st, tac = mk(jobs={"A1.5": 28120, "A1.6": 28116})
u5 = next(x for x in sa.tac.units if x["id"] == "A1.5")
u5["x"], u5["z"] = 259.5, -398.3      # A1.5 walked 15 m towards its wall piece
new_jobs(sa, st)
check("C1 A1.5 gained over 10 m: it keeps 28120, A1.3 takes the nearest free piece (the old rule)",
      sa.jobs["A1.5"]["k"] == 28120 and sa.jobs["A1.3"]["k"] == 28079 and not any("TWX1: towers" in s for s in tac.logs),
      {u: j["k"] for u, j in sa.jobs.items()})
sa, st, tac = mk(jobs={"A1.5": 28120, "A1.6": 28116})
sa.jobs["A1.5"]["game"] = 100
new_jobs(sa, st)
check("C2 a tower with the game AI is never swapped", sa.jobs["A1.5"]["k"] == 28120)
sa, st, tac = mk(jobs={"A1.5": 28120, "A1.6": 28116})
sa.jobs["A1.5"].update(docked=True)
new_jobs(sa, st)
check("C3 a docked tower is never swapped", sa.jobs["A1.5"]["k"] == 28120)
sa, st, tac = mk(jobs={"A1.5": 28120, "A1.6": 28116})
sa.jobs["A1.5"]["ts1"] = True
sa.jobs["A1.5"]["start_d"] = 0.0
new_jobs(sa, st)
check("C4 a tower held by TS1 has not set off (swapped even if its start distance is odd)", sa.jobs["A1.5"]["k"] == 28079)

# ---------------------------------------------------------------- D. the free piece is the matched one, ladders, switch
sa, st, tac = mk(jobs={"A1.6": 28116, "A1.5": 28079})
new_jobs(sa, st)
check("D1 the matched piece is free: A1.3 simply takes it (28120), nothing swaps",
      sa.jobs["A1.3"]["k"] == 28120 and sa.jobs["A1.5"]["k"] == 28079 and not any("swap" in s for s in tac.logs))
sa, st, tac = mk(kinds="ladder")
new_jobs(sa, st)
check("D2 ladders keep the old nearest-piece rule (no TWX1 line, every crew a job)",
      len(sa.jobs) == 4 and not any("TWX1" in s for s in tac.logs), tac.logs)
sa, st, tac = mk(veh={3: VEH[3]}, crew={3: "A1.3"})
new_jobs(sa, st)
check("D3 one tower only: the old nearest-piece pick", sa.jobs["A1.3"]["k"] == 28120 and not any("TWX1" in s for s in tac.logs))
TW.TWX1_ON = False
sa, st, tac = mk(jobs={"A1.5": 28120, "A1.6": 28116})
new_jobs(sa, st)
TW.TWX1_ON = True
check("D4 switch off: A1.3 gets 28079 like before, A1.5 keeps 28120", sa.jobs["A1.3"]["k"] == 28079 and sa.jobs["A1.5"]["k"] == 28120)
check("D5 a broken siege object does not raise", TW.pick(object(), {}, {"id": "A1.3"}, [1]) is None)

if fails:
    print("RESULT twx1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT twx1: OK (0 errors)")
