"""test_twai_w0_strict.py - W0 (V4): strict mode (TWAI_STRICT=1) and the end-of-battle error summary in twai_diag.
Start: python twai_dev\\tests\\test_twai_w0_strict.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile

import twai_diag as DG
import twai_engineposture as PS
import twai_judge as KU

fails = []
n_checks = [0]


def check(name, ok, info=""):
    n_checks[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Rec:
    def __init__(self):
        self.warns = []

    def warn(self, code, detail=""):
        self.warns.append((code, detail))

    def error(self, *a, **k):
        pass


class BadTac:
    """A tactician stand-in whose calls raise: drives the hooked excepts."""
    def __init__(self):
        self.lines = []
        self.board = {}

    def log(self, s):
        self.lines.append(s)

    def own(self, st):
        raise ValueError("boom own")

    def posture(self):
        raise KeyError("boom posture")


def reset():
    DG._err_counts.clear()
    DG._swallow_seen.clear()


old_env = os.environ.get("TWAI_STRICT")
os.environ.pop("TWAI_STRICT", None)
reset()

# --- swallow, strict off
out = []
check("1 swallow returns the default", DG.swallow(out.append, "XY1", ValueError("bad"), 42) == 42)
check("2 swallow logs '<tag> error: <Type>: <msg>'", out == ["XY1 error: ValueError: bad"], out)
check("3 swallow without default returns None", DG.swallow(out.append, "XY1", ValueError("bad2")) is None)
check("4 swallow with log None does not raise", DG.swallow(None, "XY1", ValueError("x"), 7) == 7)


def bad_log(s):
    raise RuntimeError("log broken")


check("5 swallow survives a failing log", DG.swallow(bad_log, "XY9", ValueError("x"), 8) == 8)
reset()
out = []
for _ in range(5):
    DG.swallow(out.append, "XY2", ValueError("same"))
check("6 the same error is logged once, not every time", len(out) == 1, out)

# --- strict on
os.environ["TWAI_STRICT"] = "1"
check("7 strict() reads the environment", DG.strict() is True)
out = []
try:
    DG.swallow(out.append, "XY3", ValueError("hard"), 1)
    raised = False
except ValueError as e:
    raised = str(e) == "hard"
check("8 strict re-raises the same exception", raised)
check("9 strict logs before it raises", len(out) == 1 and out[0].startswith("XY3 error: ValueError: hard"), out)
try:
    DG.swallow(None, "XY3", KeyError("k"))
    raised = False
except KeyError:
    raised = True
check("10 strict re-raises with log None", raised)
os.environ["TWAI_STRICT"] = "0"
check("11 strict() is off for any value but 1", DG.strict() is False)
os.environ.pop("TWAI_STRICT", None)
check("11b strict() is off when the variable is not set", DG.strict() is False)

# --- counter and summary
reset()
for s in ["UNK1 error: ValueError: a", "12:00:01 KU1 error: KeyError: b", "KU1 error: KeyError: c", "GE1: error x",
          "LND1 fix error: y", "SLOT probe error: z", "Error summary: 3 error lines in 1 modules (KU1 3x)",
          "GU2: first contact at t=5", "WARNING E209: x", "something error in the middle"]:
    DG.count_line(s)
check("12 counter counts module error lines and ignores summary and other lines",
      sum(DG._err_counts.values()) == 6, DG._err_counts)
check("13 counter keeps ids with a fix or probe word", "LND1" in DG._err_counts and "SLOT" in DG._err_counts,
      DG._err_counts)
out = []
d = Rec()
line = DG.error_summary(out.append, d)
check("14 summary line text", bool(out) and line == out[0] and str(line).startswith("Error summary: 6 error lines in 5 modules ("), line)
check("15 summary lists the most frequent module first", "(KU1 2x," in str(line), line)
check("16 diag.warn E209 is called when N > 0", len(d.warns) == 1 and d.warns[0][0] == "E209", d.warns)
check("17 E209 is in the catalog", "E209" in DG.CATALOG)
out = []
d = Rec()
line = DG.error_summary(out.append, d)
check("18 counter is reset after the summary (0 lines, no warn)",
      line == "Error summary: 0 error lines in 0 modules" and not d.warns, (line, d.warns))
_old_sum = DG.DIAG_SUMMARY_ON
try:
    DG.DIAG_SUMMARY_ON = False
    DG.count_line("KU1 error: x")
    out = []
    d = Rec()
    check("19 summary off: no line, no warn", DG.error_summary(out.append, d) is None and not out and not d.warns)
finally:
    DG.DIAG_SUMMARY_ON = _old_sum
try:
    _r20 = DG.error_summary(None, None)
except Exception as e:  # noqa: BLE001
    _r20 = e
check("20 summary with a diag that is None and log None does not raise", isinstance(_r20, str), _r20)

# --- hooked modules
reset()
t = BadTac()
r = PS.missile_power(t, [{"men": 3}])
check("21 PS3 hook without strict: 0.0 as before, an error line", r == 0.0 and any(
    x.startswith("PS3 error: ") for x in t.lines), t.lines)
t = BadTac()
check("22 judge.goal without strict: 'hold' as before", KU.goal(t) == "hold" and any(
    x.startswith("KU1 error: ") for x in t.lines), t.lines)
os.environ["TWAI_STRICT"] = "1"
t = BadTac()
try:
    PS.missile_power(t, [{"men": 3}])
    raised = False
except Exception:  # noqa: BLE001
    raised = True
check("23 PS3 hook under strict raises", raised)
try:
    KU.goal(BadTac())
    raised = False
except KeyError:
    raised = True
check("24 KU1 goal hook under strict raises", raised)
os.environ.pop("TWAI_STRICT", None)
reset()

# the general2 hook is wired
src = open(os.path.join(os.path.dirname(os.path.abspath(DG.__file__)), "twai_general2.py"), encoding="utf-8").read()
check("25 twai_general2 counts lines and ends with the summary", "DGN.count_line(s)" in src and "DGN.error_summary(self.log, self.diag)" in src)

if old_env is not None:
    os.environ["TWAI_STRICT"] = old_env
print("RESULT w0: %s (%d checks, %d fails)" % ("OK" if not fails else "FAIL", n_checks[0], len(fails)))
raise SystemExit(len(fails))
