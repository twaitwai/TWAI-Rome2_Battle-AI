"""test_twai_run1.py - RUN1 (owner 08.12.): defenders in villages and walled cities always run."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys

import twai_defrun as RUN1  # noqa: E402
import twai_village as V  # noqa: E402

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  <- %s" % (info,)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self, sdef=False, known=False, ai="defender", vil=False):
        self.battle = {"ai": ai}
        self._sdef, self._known, self._vil = sdef, known, vil
        self.lines = []

    def siege_def(self):
        return self._sdef

    def siege_known_def(self):
        return self._known

    def log(self, s):
        self.lines.append(s)


def groups():
    return [{"name": "Hold A1.2", "run": False}, {"name": "Line", "run": False}, {"name": "Reserve"}]


_old = V.village
try:
    V.village = lambda tac: getattr(tac, "_vil", False)
    t = Tac(sdef=True)
    g = groups()
    RUN1.apply(t, g)
    check("walled city defence: every group runs", all(x.get("run") for x in g), g)
    check("one RUN1 line per battle", sum(1 for l in t.lines if l.startswith("RUN1:")) == 1, t.lines)
    RUN1.apply(t, groups())
    check("no second RUN1 line", sum(1 for l in t.lines if l.startswith("RUN1:")) == 1, t.lines)

    t = Tac(known=True)
    g = groups()
    RUN1.apply(t, g)
    check("siege defence without a city map: runs", all(x.get("run") for x in g), g)

    t = Tac(vil=True, ai="defender")
    g = groups()
    RUN1.apply(t, g)
    check("village defence: every group runs", all(x.get("run") for x in g), g)

    t = Tac(vil=True, ai="attacker")
    g = groups()
    RUN1.apply(t, g)
    check("village attack: gaits unchanged", [x.get("run") for x in g] == [False, False, None], g)

    t = Tac()
    g = groups()
    RUN1.apply(t, g)
    check("field battle: gaits unchanged", [x.get("run") for x in g] == [False, False, None], g)

    RUN1.RUN1_ON = False
    t = Tac(sdef=True)
    g = groups()
    RUN1.apply(t, g)
    check("switch off: gaits unchanged", [x.get("run") for x in g] == [False, False, None], g)
    RUN1.RUN1_ON = True

    class Bad(Tac):
        def siege_def(self):
            raise RuntimeError("x")
    t = Bad()
    g = groups()
    RUN1.apply(t, g)
    check("an error never raises and changes nothing", [x.get("run") for x in g] == [False, False, None], g)
    RUN1.apply(Tac(sdef=True), [])
    check("empty groups: no error", True)
finally:
    V.village = _old

print("RESULT run1: %d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
