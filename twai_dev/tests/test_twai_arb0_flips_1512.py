"""test_twai_arb0_flips_1512.py - ARB0 fix 15.12. (session 20261215_083702): the meter also counts target flips per unit and
owner changes by untagged groups (twai_arbiter.Meter, switch ARB0_FLIP_ON), and names them in the summary and in a flip line.
Before: "3 units with 3+ owners ..., 0 ping-pong" every minute while riders flipped targets up to 25 times.
Start: python twai_dev\\tests\\test_twai_arb0_flips_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys

import twai_arbiter as ARB

fails, done = [], []


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self):
        self.lines = []

    def log(self, s):
        self.lines.append(s)


def att(uid, tid, name="GE2 attack", **kw):
    g = {"name": name, "units": [uid], "task": "attack", "target": tid}
    g.update(kw)
    return g


def run(seq, start=100, tac=None):
    """seq: one group (dict) or None per tick, one unit each. Returns the fake tactician."""
    tac = tac or Tac()
    for k, g in enumerate(seq):
        ARB.meter(tac).update(tac, {"tick": start + k}, [] if g is None else [g])
    return tac


def flip_lines(t):
    return [l for l in t.lines if "target flips in" in l]


print("--- A. switch and constants")
check("A1 switch default ON, constants 3 flips, 5 s gap", ARB.ARB0_FLIP_ON is True and ARB.ARB0_FLIP_N == 3
      and ARB.ARB0_FLIP_GAP_S == 5)

print("--- B. target flips")
seq = [att("A2.1", "E1.32"), att("A2.1", "E1.33"), att("A2.1", "E1.33"), att("A2.1", "E1.1"), att("A2.1", "E1.39")]
t = run(seq)
m = ARB.meter(t)
check("B1 five ticks, four targets in a row: 3 flips counted for A2.1", m.flips == {"A2.1": 3}, m.flips)
check("B2 the same target again is no flip", ARB.meter(run([att("A2.1", "E1.1")] * 6)).flips == {})
check("B3 one flip line after the third flip, naming the targets in order", flip_lines(t) == [
    "ARB0: A2.1 3 target flips in 10 s: E1.32, E1.33, E1.1, E1.39"], t.lines)
t2 = run([att("A2.1", "E1.32"), att("A2.1", "E1.33"), att("A2.1", "E1.1")])
check("B4 two flips give no line yet", not flip_lines(t2) and ARB.meter(t2).flips == {"A2.1": 2})
t3 = run([att("A2.1", "E1.32"), None, None, att("A2.1", "E1.33")])
check("B5 a gap of 2 s in between keeps the memory: still a flip", ARB.meter(t3).flips == {"A2.1": 1})
t4 = run([att("A2.1", "E1.32")] + [None] * 7 + [att("A2.1", "E1.33")])
check("B6 a gap over ARB0_FLIP_GAP_S forgets the old target: no flip", ARB.meter(t4).flips == {}, ARB.meter(t4).flips)
t5 = run([att("A2.1", "E1.32"), {"name": "Line 1", "units": ["A2.1"]}, att("A2.1", "E1.33")])
check("B7 a non-attack group in between does not reset the memory", ARB.meter(t5).flips == {"A2.1": 1})
t6 = run([att("A2.1", "E%d" % (k % 2)) for k in range(30)])
check("B8 an endless two-target flipping reports once per window, not every tick", 2 <= len(flip_lines(t6)) <= 3,
      len(flip_lines(t6)))
check("B9 flips are counted per unit (two units)", ARB.meter(run([
    att("A2.1", "E1.1"), att("A2.1", "E1.2")])).flips == {"A2.1": 1})
check("B10 a group without a target never raises or counts", not ARB.meter(run([
    {"name": "Hammer A1.4", "units": ["A1.4"], "task": "attack"}] * 3)).flips)

print("--- C. untagged writers")
tag = ARB.tag(dict(name="PK1 back (PK4)", units=["A1.4"]), "PK4")
t = run([{"name": "Line 1", "units": ["A1.4"]}, tag, {"name": "H2b hold A1.4", "units": ["A1.4"]},
         ARB.tag({"name": "GE1 x", "units": ["A1.4"]}, "GE1x")])
m = ARB.meter(t)
check("C1 owner changes by untagged groups are counted per owner (line, H2b), tagged ones are not",
      m.untag == {"line": 1, "H2b": 1} and m.untag_n == 2, (m.untag, m.untag_n))
renamed = dict(tag, name="H2b hold A1.4")
t = run([{"name": "Line 1", "units": ["A1.4"]}, renamed])
check("C2 a renamed copy of a tagged group counts as untagged (FX3: tag valid only while the name is unchanged)",
      ARB.meter(t).untag.get("H2b") == 1, ARB.meter(t).untag)
t = run([{"name": "Line 1", "units": ["A1.4"]}] * 6)
check("C3 the same untagged owner every tick counts once (a change, not a tick)", ARB.meter(t).untag_n == 1)
t = run([{"name": "Line 1", "units": ["A1.4"]}, {"name": "Withdraw A1.4", "units": ["A1.4"]}])
check("C4 an exit owner is not counted", "withdraw" not in ARB.meter(t).untag and ARB.meter(t).untag_n == 1,
      ARB.meter(t).untag)

print("--- D. summary")
seq = [att("A2.1", "E%d" % (k % 3 + 1)) for k in range(70)]
t = run(seq)
s = [l for l in t.lines if l.startswith("ARB0 summary")]
check("D1 the summary starts with the old text and appends the flips and the untagged owners", len(s) == 1
      and "0 units with 3+ owners, 0 ping-pong; " in s[0] and "target flips on 1 units (A2.1 x" in s[0]
      and "owner changes by untagged groups (GE2 x1)" in s[0], s)
t = run([{"name": "Line 1", "units": ["A1.4"], "by": "LN1"}] * 70)
s = [l for l in t.lines if l.startswith("ARB0 summary")]
check("D2 nothing counted: the summary text is exactly the old one", s == [
    "ARB0 summary t=160: 0 units with 3+ owners, 0 ping-pong"], s)

print("--- E. switch off")
ARB.ARB0_FLIP_ON = False
try:
    t = run(seq)
    s = [l for l in t.lines if l.startswith("ARB0 summary")]
    check("E1 switch off: no flip counted, no flip line, the old summary text", not ARB.meter(t).flips
          and not flip_lines(t) and not ARB.meter(t).untag_n and s and "flips" not in s[0] and "untagged" not in s[0], s)
finally:
    ARB.ARB0_FLIP_ON = True

print("--- F. full step guard (the real Tactician.step, scene 1)")
import twai_linedirect as PAD  # noqa: E402
import twai_scene as S  # noqa: E402


def scene(flip_on, ticks=15):
    seen, orig, was = {}, PAD.mark, ARB.ARB0_FLIP_ON

    def mk(tac, st, groups, foes):
        orig(tac, st, groups, foes)
        seen["tac"] = tac
    PAD.mark, ARB.ARB0_FLIP_ON = mk, flip_on
    try:
        S.run_scene(1, ticks=ticks)
    finally:
        PAD.mark, ARB.ARB0_FLIP_ON = orig, was
    return seen.get("tac")


for on in (True, False):
    tac = scene(on)
    m = tac.__dict__.get("arb0") if tac is not None else None
    check("F%d switch %s: the meter runs in the full step, flips %s" % (
        1 if on else 2, "on" if on else "off", "may count" if on else "stay empty"),
        m is not None and (on or (not m.flips and not m.untag_n)), None if m is not None else "no meter")

print("RESULT arb0_flips_1512: %s (%d checks)" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails)),
                                                   len(done)))
sys.exit(len(fails))
