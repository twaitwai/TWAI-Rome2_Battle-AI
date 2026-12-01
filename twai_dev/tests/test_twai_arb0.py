"""test_twai_arb0.py - ARB0 order churn meter (twai_mod/code/twai_arbiter.py, plan twai_dev/docs/Plan_ARB.md).
Fake tactician and fake final groups, one tick per call; plus the hook in Tactician.step.
FX3 (01.12.): the "by" tag (ARB.tag) names the writing package, the meter runs after the late writers (PA2).
Start: python twai_dev\\tests\\test_twai_arb0.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import sys

import twai_arbiter as ARB
import twai_linedirect as PAD
import twai_pikeback as PKB
import twai_tactics as T

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self):
        self.lines = []

    def log(self, s):
        self.lines.append(s)


def run(seq, uid="A1.4", start=100):
    """seq: one group name, group dict (FX3: tagged) or None (no group) per tick. Returns the tactician."""
    tac = Tac()
    for k, name in enumerate(seq):
        groups = [] if name is None else [dict(name, units=[uid]) if isinstance(name, dict) else {"name": name, "units": [uid]}]
        ARB.meter(tac).update(tac, {"tick": start + k}, groups)
    return tac


def churn(tac):
    return [l for l in tac.lines if "owners in" in l]


def ping(tac):
    return [l for l in tac.lines if "ping-pong" in l]


# owner table
check("owner by prefix, longest prefix wins (H2b before H2)", ARB.owner_of("PK1 flanker A1.4") == ("PK1", "shape")
      and ARB.owner_of("H2b hold A1.4") == ("H2b", "shape") and ARB.owner_of("H2 side A1.4") == ("H2", "shape"))
check("GE1 escape and guard; SV1 escape is skirmish, plain escape is emergency",
      ARB.owner_of("General escapes GE1 A1.1")[0] == "GE1" and ARB.owner_of("Guard general GE1 A1.4")[0] == "GE1"
      and ARB.owner_of("Escape SV1 A1.9") == ("SV1", "skirmish") and ARB.owner_of("Escape A1.1")[1] == "emergency")
check("Claude and plan tasks; withdraw is exit", ARB.owner_of("Claude: A1.3")[0] == "Claude"
      and ARB.owner_of("Plan: A1.5") == ("PT1", "task") and ARB.owner_of("Withdraw A1.2")[1] == "exit")
check("unknown name: first word", ARB.owner_of("Zebra thing") == ("Zebra", "other") and ARB.owner_of(None)[0] == "?")

# the game test example: PK1, H2b, GE1, H2b within 4 s
t = run(["Line 1"] * 5 + ["PK1 flanker A1.4", "H2b hold A1.4", "Guard general GE1 A1.4", "H2b hold A1.4"])
c = churn(t)
check("A1.4 example gives one churn line", len(c) == 1, t.lines)
check("churn line names the owners in order", c and c[0] == "ARB0: A1.4 3 owners in 10 s: line, PK1, H2b", c)
check("the same window is not reported twice", len(c) == 1)
t = run(["PK1 a", "H2b a", "PK1 a"])
t2 = run(["Line 1", "PK1 a"] + ["PK1 a"] * 12 + ["H2b a"])
check("two owners only: no churn, no ping-pong; an old owner outside the window does not count",
      not churn(t) and not ping(t) and not churn(t2), (t.lines, t2.lines))

# FX3: the "by" tag names the writing package
pk4 = ARB.tag({"name": PKB.NAME_BACK, "units": ["A1.4"]}, "PK4")
check("FX3: a PK4 group (name 'PK1 back (PK4)') shows as PK4, class from the name",
      ARB.group_owner(pk4) == ("PK4", "shape") and ARB.owner_of(PKB.NAME_BACK)[0] == "PK1", ARB.group_owner(pk4))
t = run(["Line 1", "PK1 flanker A1.4", ARB.tag({"name": PKB.NAME_BACK}, "PK4")])
check("FX3: the churn line names PK4, not PK1 twice", churn(t) == ["ARB0: A1.4 3 owners in 10 s: line, PK1, PK4"], t.lines)
check("FX3: a renamed copy (dict(g, name=...)) falls back to the prefix; untagged groups as before",
      ARB.group_owner(dict(pk4, name="H2b hold A1.4")) == ("H2b", "shape")
      and ARB.group_owner({"name": "Flank A1.4"}) == ARB.owner_of("Flank A1.4"))
t = run(["Line 1", "PK1 a", "H2b a"] + ["H2b a"] * 10 + ["GE1x a", "F3 gang a"])
check("a new window can report again", len(churn(t)) == 2, t.lines)

# exit and missing groups
t = run(["Line 1", "PK1 a", "Withdraw A1.4", "H2b a"])
check("exit owners are not counted and clear the history", not churn(t), t.lines)
t = run(["Line 1", None, "PK1 a", None, "Line 1"])
check("ticks without a group are ignored", not churn(t) and ARB.meter(t).owner == {"A1.4": "line"}, t.lines)

# ping-pong
t = run(["H2b a", "GE1x a", "H2b a", "GE1x a", "H2b a"])
p = ping(t)
check("ping-pong after 4 switches", len(p) == 1 and "H2b" in p[0] and "GE1x" in p[0], t.lines)
t = run(["H2b a", "GE1x a", "H2b a", "GE1x a"])
check("3 switches are no ping-pong", not ping(t), t.lines)
t = run(["H2b a", "GE1x a"] + ["GE1x a"] * 25 + ["H2b a", "GE1x a", "H2b a"])
check("switches spread over more than 20 s are no ping-pong", not ping(t), t.lines)

# summary, owners, robustness
t = run(["Line 1"] * 3 + ["PK1 a", "H2b a", "GE1x a"] + ["GE1x a"] * 70)
s = [l for l in t.lines if l.startswith("ARB0 summary")]
check("summary line after 60 s with the unit count", len(s) == 1 and "1 units with 3+ owners (A1.4 x1)" in s[0], s)
tac = Tac()
ARB.meter(tac).update(tac, {"tick": 1}, [{"name": "Line 1", "units": ["A1.1", "A1.2"]}, {"name": "PK1 x", "units": ["A1.2"]}])
check("first group wins for a unit in two groups", ARB.meter(tac).owner == {"A1.1": "line", "A1.2": "line"})
tac = Tac()
ARB.meter(tac).update(tac, {}, [{"name": "Line 1", "units": ["A1.1"]}])
check("bad input never raises, logs an error", any(l.startswith("ARB0 error") for l in tac.lines), tac.lines)
check("one meter per tactician", ARB.meter(tac) is ARB.meter(tac) and ARB.meter(Tac()) is not ARB.meter(tac))

# hook (FX3: after the late writers CMD6b, VIS1e, VIS1c, PA2)
src = inspect.getsource(T.Tactician.step)
j = src.find("ARB.meter(self).update(self, st, groups)")
late = [src.find(x) for x in ("LD.settle(self, st, groups, foes)", "FS.apply(self, st, groups, foes)",
                              "SF.apply(self, st, groups)", "PAD.mark(self, st, groups, foes)")]
check("FX3: hook after CMD6b, VIS1e, VIS1c and PA2 in Tactician.step, behind ARB0_ON, once",
      min(late) > 0 and max(late) < j and "if ARB.ARB0_ON:" in src[max(late):j] and src.count("ARB.meter(self)") == 1,
      (late, j))
check("switch on by default", ARB.ARB0_ON is True)


# FX3: a real scene, PA2 renames a group in place at its late write; the meter must see it
def scene(on, ticks=12):
    import twai_scene as S
    seen, orig, was, pa = {}, PAD.mark, ARB.ARB0_ON, PAD.PA2_ON

    def mk(tac, st, groups, foes):
        orig(tac, st, groups, foes)
        for g in groups:
            if "A1.1" in (g.get("units") or []):
                g["name"] = "Zfx3 late A1.1"
        seen["tac"] = tac
    PAD.mark, ARB.ARB0_ON, PAD.PA2_ON = mk, on, True
    try:
        S.run_scene(1, ticks=ticks)
    finally:
        PAD.mark, ARB.ARB0_ON, PAD.PA2_ON = orig, was, pa
    tac = seen.get("tac")
    return tac.__dict__.get("arb0") if tac is not None else "no tick"


m_on, m_off = scene(True), scene(False)
check("FX3: a late PA2 write is counted (A1.1 owner 'Zfx3' after the rename)",
      getattr(m_on, "owner", {}).get("A1.1") == "Zfx3", getattr(m_on, "owner", m_on))
check("FX3: switch off: no meter in the same scene", m_off is None, m_off)

print("RESULT arb0: OK (0 errors)" if not fails else "RESULT arb0: %d FAILED: %s" % (len(fails), ", ".join(fails)))
sys.exit(len(fails))
