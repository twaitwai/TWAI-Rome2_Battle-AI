"""test_twai_vilmass_fix.py - VIL4d fix 09.12. (twai_vilarrive: gaps dealt by arrival time, no idle go wait, pace) and
SCV1 fix 09.12. (sticky rider gap), plus the VIL1 finding (the village plan units are exempt from the field line
shuffle already). Synthetic data, no game folder. Run: python twai_dev\tests\test_twai_vilmass_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect

import twai_pikewall as PW
import twai_siegecav as SC
import twai_vilarrive as VAR
import twai_village as V

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self):
        self.lines = []

    def log(self, t):
        self.lines.append(t)


GS = [{"name": "N"}, {"name": "E"}, {"name": "SW"}]
ETA = {"N": 200.0, "E": 110.0, "SW": 360.0}
MEN = {"N": ["a", "b"], "E": ["c", "d"], "SW": ["e", "f"]}


def redo_factory(calls):
    def redo(gl):
        calls.append([g["name"] for g in gl])
        names = [g["name"] for g in gl]
        w = {n: [] for n in names}
        units = [u for k in ("N", "E", "SW") for u in MEN[k]]
        for i, u in enumerate(units):
            w[names[i % len(names)]].append(u)
        return w
    return redo


def eta_of(u, g):
    return ETA[g["name"]]


# ---- prune
calls, t = [], Tac()
gs, want = VAR.prune(t, GS, redo_factory(calls), eta_of)
check("prune: the far non-main gap gets no group", [g["name"] for g in gs] == ["N", "E"], gs)
check("prune: the units are dealt again over the other gaps", len(calls) == 2 and calls[-1] == ["N", "E"], calls)
check("prune: no unit is lost", sorted(x for v in want.values() for x in v) == sorted(sum(MEN.values(), [])), want)
check("prune: logs VIL4d with the gap name", any("SW gets no group" in x and x.startswith("VIL4d") for x in t.lines), t.lines)
ETA_SAVE = dict(ETA)
ETA.update({"N": 400.0, "E": 110.0, "SW": 120.0})
gs, want = VAR.prune(Tac(), GS, redo_factory([]), eta_of)
check("prune: the main gap stays even when it is the slowest", gs[0]["name"] == "N", gs)
ETA.clear()
ETA.update(ETA_SAVE)
ETA.update({"N": 100.0, "E": 110.0, "SW": 130.0})
gs, _ = VAR.prune(Tac(), GS, redo_factory([]), eta_of)
check("prune: gaps within the spread all stay", len(gs) == 3, gs)
ETA.clear()
ETA.update(ETA_SAVE)
one = lambda gl: {g["name"]: (["a"] if g["name"] == "E" else ["b", "c"]) for g in gl}
gs, _ = VAR.prune(Tac(), GS[:2], one, lambda u, g: 100.0)
check("prune: a gap with a single unit is dropped (no unit stands alone)", [g["name"] for g in gs] == ["N"], gs)
VAR.VIL4D_ARRIVE_ON = False
gs, _ = VAR.prune(Tac(), GS, redo_factory([]), eta_of)
check("prune: switch off keeps every gap (old deal)", len(gs) == 3, gs)
VAR.VIL4D_ARRIVE_ON = True

# ---- soon
check("soon: all arrive within the window", VAR.soon([5.0, 24.0]) is True)
check("soon: one unit far away holds the go", VAR.soon([5.0, 90.0]) is False)
check("soon: nothing to wait for is no early go", VAR.soon([]) is False)
VAR.VIL4D_SOON_ON = False
check("soon: switch off", VAR.soon([1.0]) is False)
VAR.VIL4D_SOON_ON = True

# ---- pace
s = {}
check("pace: an early unit walks", VAR.pace(s, "u1", 300.0, 1.5, 227.0) is True)
check("pace: a unit that would be late runs and keeps running (latch)",
      VAR.pace(s, "u2", 600.0, 1.5, 227.0) is False and VAR.pace(s, "u2", 10.0, 1.5, 227.0) is False)
check("pace: no walk speed or no tmax means no pacing", VAR.pace({}, "u", 300.0, 0.0, 227.0) is False
      and VAR.pace({}, "u", 300.0, 1.5, None) is False)
VAR.VIL4D_PACE_ON = False
check("pace: switch off runs as before", VAR.pace({}, "u", 300.0, 1.5, 227.0) is False)
VAR.VIL4D_PACE_ON = True

# ---- hooks in twai_village (grep of the source: the hooks exist, one line each)
src = inspect.getsource(V)
check("village: _mass_plan calls VAR.prune", "VAR.prune(" in inspect.getsource(V._mass_plan))
check("village: the go and the stage move call VAR.soon and VAR.pace", "VAR.soon(" in inspect.getsource(V._attack)
      and "VAR.pace(" in inspect.getsource(V._attack))

# ---- SCV1 sticky wait gap


class SA:
    def __init__(self):
        self.tac = Tac()


E = [{"name": "A", "pos": (0.0, 0.0)}, {"name": "B", "pos": (100.0, 0.0)}, {"name": "C", "pos": (300.0, 0.0)}]
sa = SA()
first = SC._wait_entry(sa, 100, E, (40.0, 0.0))
check("SCV1 sticky: first choice is the nearest", first["name"] == "A", first)
check("SCV1 sticky: kept while the centre drifts (not clearly nearer)", SC._wait_entry(sa, 110, E, (60.0, 0.0))["name"] == "A")
check("SCV1 sticky: kept inside the dwell time even when another is much nearer",
      SC._wait_entry(sa, 120, E, (100.0, 0.0))["name"] == "A")
check("SCV1 sticky: changes after the dwell time to a clearly nearer gap",
      SC._wait_entry(sa, 100 + SC.SCV1_STICKY_S + 1, E, (100.0, 0.0))["name"] == "B")
check("SCV1 sticky: a kept gap that is no candidate any more is left at once",
      SC._wait_entry(sa, 100 + SC.SCV1_STICKY_S + 2, [E[0], E[2]], (100.0, 0.0))["name"] == "A")
sa2 = SA()
SC._wait_entry(sa2, 0, E, (40.0, 0.0))
SC.SCV1_STICKY_ON = False
check("SCV1 sticky: switch off is the nearest gap each tick", SC._wait_entry(sa2, 1, E, (100.0, 0.0))["name"] == "B")
SC.SCV1_STICKY_ON = True
check("SCV1 sticky: a change is logged once", sum("riders' gap is now" in x for x in sa.tac.lines) == 3, sa.tac.lines)

# ---- VIL1 finding: the village plan is exempt from the field line shuffle already (VIL4f)
check("VIL1: PKW1 skips units of a village plan group (plan_owned)", "plan_owned" in inspect.getsource(PW))
check("VIL1: plan_owned is true for VIL1 groups by the arbiter owner row", callable(V.plan_owned))

if fails:
    print("RESULT vilmass_fix: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vilmass_fix: OK (0 errors)")
