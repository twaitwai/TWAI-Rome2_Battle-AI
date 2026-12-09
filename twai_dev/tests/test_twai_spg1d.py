"""test_twai_spg1d.py - SPG1d (fix 06.12., game test 20261206_000910 battle 2): SPG1 sent hoplites A1.6, a member of the
PKW1 block, on his general E1.1; A1.6 ended 118 m from the block and was hit in the rear. The owner rule PKW1 says the
block takes no side jobs. With SPG1d a block member (twai_pikewall.block_ids) is never an SPG1 candidate; spears outside
the block go as before. Reuses the scene helpers of test_twai_spg1.py. Start: python twai_dev\\tests\\test_twai_spg1d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_pikewall as PW

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, "test_twai_spg1.py"), encoding="utf-8").read().split("# ---- 1")[0]
H = {"__file__": os.path.join(HERE, "test_twai_spg1.py"), "__name__": "spg1_helpers"}
exec(compile(_src, "test_twai_spg1.py (helpers)", "exec"), H)   # noqa: S102  (our own test file)
SOG, run, spg, tactician = H["SOG"], H["run"], H["spg"], H["tactician"]
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def starts(logs, uid):
    return sum(1 for l in logs if l.startswith("SPG1: %s attacks his general" % uid))


def block_run(members, ticks=range(0, 12), stale=False):
    """SPG1 scene 1 (A1.12 62 m and A1.13 64 m from his general) with a PKW1 pass naming members each tick."""
    logs = []
    t = tactician(logs)

    def mv(k, p):
        t.__dict__["_pkw1"] = {"mt": (k - 50) if stale else k, "phal": list(members)}
        return p
    out, t, logs = run(ticks, t=t, logs=logs, move=mv)
    return out, t, logs


PW.PKW1_ON = True
check("C1 switch on by default", SOG.SPG1D_ON is True)
check("C2 SPG1b still on (pikes stay in the block)", SOG.SPG1B_ON is True)

out, tac, logs = block_run([])
check("C3 no block: one of the spears attacks his general after the stand time (SPG1 as before)",
      len(spg(out[8])) == 1 and spg(out[8])[0] in ("A1.12", "A1.13"), (logs, spg(out[8])))
first = spg(out[8])[0] if spg(out[8]) else "A1.12"
other = "A1.13" if first == "A1.12" else "A1.12"

out, tac, logs = block_run([first])
check("C4 the first pick %s in the block: it never attacks his general" % first,
      all(first not in spg(gs) for gs in out) and starts(logs, first) == 0, logs)
check("C5 the spears %s outside the block go instead" % other, other in spg(out[8]) or other in spg(out[-1]),
      [spg(g) for g in out])

out, tac, logs = block_run(["A1.12", "A1.13"])
check("C6 both spears in the block: no SPG1 job at all", all(not spg(gs) for gs in out), logs)
check("C7 both in the block: no start line in the log", not any(l.startswith("SPG1: A1.1") and "attacks" in l
                                                              for l in logs), logs)

out, tac, logs = block_run(["A1.12", "A1.13"], stale=True)
check("C8 an old PKW1 pass (no block now): SPG1 sends a spear as before", len(spg(out[8])) == 1, logs)

SOG.SPG1D_ON = False
out, tac, logs = block_run(["A1.12", "A1.13"])
check("C9 switch off (the game test): a block member attacks his general", len(spg(out[8])) == 1, logs)
SOG.SPG1D_ON = True

PW.PKW1_ON = False
out, tac, logs = block_run(["A1.12", "A1.13"])
check("C10 PKW1 off (no block exists): SPG1 as before", len(spg(out[8])) == 1, logs)
PW.PKW1_ON = True

check("C11 _in_block never raises on a broken memory",
      SOG._in_block(type("X", (), {"__dict__": {"_pkw1": "junk"}})(), {"tick": 1}, {"id": "A1.12"}) is False)

out, tac, logs = block_run(["A1.99"])
check("C13 an unknown id in the block list: SPG1 as before", len(spg(out[8])) == 1, logs)
out, tac, logs = block_run(["A1.11"])
check("C14 the axemen A1.11 in the block, never a spear candidate anyway: SPG1 still sends a spear",
      len(spg(out[8])) == 1 and all("A1.11" not in spg(gs) for gs in out), logs)
out, tac, logs = block_run([first], ticks=range(0, 16))
check("C15 with %s in the block the job of %s holds to the end of the run (one start, no flip)" % (first, other),
      starts(logs, other) == 1 and all(spg(gs) == [other] for gs in out[9:]), (logs, [spg(g) for g in out]))

# full step: one Tactician.step on the SPG1 scene with a block, switch on and off, without an error
import twai_tactics as T   # noqa: E402
errs = []
for on in (True, False):
    SOG.SPG1D_ON = on
    try:
        logs = []
        t = tactician(logs)
        st = H["scene"](10, H["BASE"])
        t.__dict__["_pkw1"] = {"mt": 10, "phal": ["A1.12"]}
        t.tick = 10
        t.step(st) if hasattr(t, "step") else None
    except Exception as e:  # noqa: BLE001
        errs.append((on, repr(e)))
SOG.SPG1D_ON = True
check("C12 full Tactician.step with a block, switch on and off, runs without an error", not errs, errs)

print("%d checks, %d failed" % (N[0], len(fails)))
print("RESULT spg1d: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
