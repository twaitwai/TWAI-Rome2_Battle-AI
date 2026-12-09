"""test_twai_spg1c.py - SPG1c (fix 06.12., game test 20261206_000910 battle 2): SPG1 picked spear units within
SPG1_REACH_M (120 m) of his general but ended a job beyond SPG1_END_M (100 m), so hoplites A1.6 at 115 to 118 m started
and ended five times in 5 s. With SPG1c a candidate stands SPG1C_BAND_M inside SPG1_END_M. Reuses the scene helpers
of test_twai_spg1.py (its part before the first scene). Start: python twai_dev\\tests\\test_twai_spg1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, "test_twai_spg1.py"), encoding="utf-8").read().split("# ---- 1")[0]
H = {"__file__": os.path.join(HERE, "test_twai_spg1.py"), "__name__": "spg1_helpers"}
exec(compile(_src, "test_twai_spg1.py (helpers)", "exec"), H)   # noqa: S102  (our own test file)
SOG, run, spg, BASE = H["SOG"], H["run"], H["spg"], H["BASE"]
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def starts(logs):
    return sum(1 for l in logs if l.startswith("SPG1: A1.12 attacks his general"))


def ends(logs):
    return sum(1 for l in logs if l.startswith("SPG1: A1.12 on E1.1 ends"))


# his general E1.1 at (120, 482) stands 60 m from the axemen A1.11 (near foot), the spears A1.12 110 m away
FAR = dict(BASE, **{"A1.11": (60, 482), "A1.12": (10, 482), "A1.13": (-300, 482)})
NEAR = dict(FAR, **{"A1.12": (40, 482)})   # 80 m

check("C1 switch on by default", SOG.SPG1C_ON is True)
check("C2 effective pick reach 85 m (end 100 m minus band 15 m), end distance unchanged",
      min(SOG.SPG1_REACH_M, SOG.SPG1_END_M - SOG.SPG1C_BAND_M) == 85.0 and SOG.SPG1_END_M == 100.0)

SOG.SPG1C_ON = False
out, tac, logs = run(range(0, 16), pos=FAR)
check("C3 switch off (the game test): the spears 110 m away start and end again and again (%d starts, %d ends)"
      % (starts(logs), ends(logs)), starts(logs) >= 3 and ends(logs) >= 3, logs)
SOG.SPG1C_ON = True
out, tac, logs = run(range(0, 16), pos=FAR)
check("C4 switch on: no job for spears 110 m away, no start and no end line", starts(logs) == 0 and ends(logs) == 0
      and all(not spg(gs) for gs in out), logs)
check("C5 switch on: the axemen are never sent", all("A1.11" not in spg(gs) for gs in out))

out, tac, logs = run(range(0, 16), pos=NEAR)
check("C6 spears 80 m away: one job starts after the stand time", starts(logs) == 1 and spg(out[8]) == ["A1.12"], logs)
check("C7 spears 80 m away: the job holds to the end of the run (no end line, no second start)",
      ends(logs) == 0 and all(spg(gs) == ["A1.12"] for gs in out[8:]), (logs, [spg(g) for g in out]))

# a running job still ends beyond SPG1_END_M (unchanged): he rides off to 130 m from the spears
out, tac, logs = run(range(0, 16), pos=NEAR,
                     move=lambda k, p: dict(p, **{"E1.1": (170, 482, 60)}) if k >= 11 else p)
check("C8 he rides off beyond 100 m from the spears: the job ends once, no restart",
      starts(logs) == 1 and ends(logs) == 1 and not spg(out[-1]), logs)

# the original SPG1 scene still runs (62 m spears)
out, tac, logs = run(range(0, 10))
check("C9 SPG1 scene 1 unchanged: A1.12 at 62 m attacks after 8 s", spg(out[8]) == ["A1.12"], (logs, spg(out[8])))

print("%d checks, %d failed" % (N[0], len(fails)))
print("RESULT spg1c: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
