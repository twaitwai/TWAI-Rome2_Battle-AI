"""test_twai_passorder.py - pass-order contract (architecture review 02.12.2026, step 2): the order of the passes in
Tactician.step and of the order gates in Commander.tick that other passes depend on. Static (ast over the source of
the two functions), no game, no behaviour. It matches call names, never line numbers.
Known exceptions are printed as KNOWN and do not fail: the "last field (group) writer" comments of SV1 and SW1 are
stale (many group writers follow them). A new stale "last ... writer" comment fails until it is fixed or listed here.
Start: python twai_dev\\tests\\test_twai_passorder.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import ast
import inspect
import re
import textwrap

import twai_general2 as G2
import twai_tactics as T

fails = []
N = [0]
KNOWN_STALE = {"SV1", "SW1"}   # "last field writer" comments the real order contradicts (owner may fix the comments)


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def dotted(node):
    if isinstance(node, ast.Attribute):
        d = dotted(node.value)
        return (d + "." + node.attr) if d else node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


class Src:
    """Call names and assignments of one function in source order: first(name) is the (line, col) of the first one."""

    def __init__(self, fn):
        self.text = textwrap.dedent(inspect.getsource(fn))
        self.tree = ast.parse(self.text)
        self.calls = sorted((n.lineno, n.col_offset, dotted(n.func)) for n in ast.walk(self.tree)
                            if isinstance(n, ast.Call) and dotted(n.func))
        self.assigns = sorted((n.lineno, n.col_offset, dotted(t)) for n in ast.walk(self.tree)
                              if isinstance(n, ast.Assign) for t in n.targets if dotted(t))
        self.lines = self.text.split("\n")

    def first(self, name, assign=False, arg=None):
        for ln, col, nm in (self.assigns if assign else self.calls):
            if nm == name and (arg is None or arg in self.lines[ln - 1]):
                return ln, col
        return None

    def last(self, name):
        hit = [(ln, col) for ln, col, nm in self.calls if nm == name]
        return hit[-1] if hit else None


def before(src, a, b):
    """True when a and b exist and a comes first; a, b: (name, assign, arg)."""
    pa, pb = src.first(*a), src.first(*b)
    return pa is not None and pb is not None and pa < pb, (a[0], pa, b[0], pb)


def c(name, arg=None):
    return (name, False, arg)


tick = Src(G2.Commander.tick)
step = Src(T.Tactician.step)

print("--- A. Commander order gates (twai_general2.Commander.tick)")
gates = [c("AL.apply"), c("BRC.freeze"), c("NR.gate"), c("MK.gate"), c("TC.apply"), c("MR.apply")]
ok, info = before(tick, c("self.ex.step"), gates[0])
check("A1 the gates run on the executor's orders (ex.step before ALN1)", ok, info)
ok, info = before(tick, c("AL.apply"), c("BRC.freeze"))
check("A2 ALN1 before WS1b (a lone member's release is frozen by WS1b only when braced)", ok, info)
ok, info = before(tick, c("BRC.freeze"), c("NR.gate"))
check("A3 WS1b before NR1 (NR1 still holds a braced member in melee)", ok, info)
pos = [tick.first(*g) for g in gates]
check("A4 gate chain ALN1 -> WS1b -> NR1 -> MK1 -> TP1 -> RP1", None not in pos and pos == sorted(pos), pos)
ok, info = before(tick, c("MR.apply"), c("self.ex.order_lines"))
check("A5 every gate before the order lines", ok, info)
ok1, i1 = before(tick, c("self.ex.step"), c("ARB.mark", '"exec"'))
ok2, i2 = before(tick, c("ARB.mark", '"exec"'), c("AL.apply"))
ok3, i3 = before(tick, c("MR.apply"), c("ARB.sent"))
ok4, i4 = before(tick, c("ARB.sent"), c("self.ex.order_lines"))
check("A6 ARB0b: snapshot right after ex.step, meter after RP1 and before the order lines", ok1 and ok2 and ok3 and ok4,
      (i1, i2, i3, i4))
ok, info = before(tick, c("self.tac.want_claude"), c("self.tac.step"))
check("A7 Claude's ask (want_claude) before Tactician.step: a reason raised in step N goes out at N+1", ok, info)

print("--- B. Tactician.step passes (twai_tactics.Tactician.step)")
ok, info = before(step, c("self.set_plan"), c("self.observe"))
check("B1 a plan exists before observe (set_plan(None) on the first step)", ok, info)
ok, info = before(step, c("self.observe"), c("LT.roles"))
check("B2 observe (LATE1 ask, start army) before the LATE1 roles", ok, info)
sa, sd, lr = step.first("self.siege_attack_finish"), step.first("self.siege_finish"), step.first("LT.roles")
check("B3 LATE1 roles in the field step only (after both siege returns)", None not in (sa, sd, lr) and sa < lr and sd < lr,
      (sa, sd, lr))
ok1, i1 = before(step, c("LT.roles"), ("line1", True, None))
ok2, i2 = before(step, c("LT.roles"), c("self.update_phase"))
check("B4 LATE1 roles before line1 is read and before update_phase (no 'others' tick)", ok1 and ok2, (i1, i2))
ok1, i1 = before(step, c("PV.pivot"), c("GTR.update"))
ok2, i2 = before(step, c("GTR.update"), ("line1_center", True, None))
check("B5 GATHER1 after the pivot and before line1_center (its anchor is the line 1 centre)", ok1 and ok2, (i1, i2))
frame = [c("TW.update"), c("LA.align"), c("PV.save"), c("PV.pivot"), c("GTR.update")]
pos = [step.first(*g) for g in frame]
check("B6 frame order TWO1 -> LA1 -> PV1 save -> pivot -> GATHER1", None not in pos and pos == sorted(pos), pos)
mt = step.first("ARB.meter")
late = [step.last(n) for n in ("LD.settle", "FS.apply", "SF.apply", "PAD.mark", "SV.apply", "SWT.apply", "SK.apply")]
check("B7 ARB0 meter after the last group writers (CMD6b, VIS1e, VIS1c, PA2; FX3)", mt is not None and None not in late
      and all(p < mt for p in late), (mt, late))
ab, ar = step.first("ABLL.late"), step.first("round", False, "/ 5.0")
check("B8 ABL1 ability block after the ARB0 meter (resolver slot between) and before the rounding",
      None not in (mt, ab, ar) and mt < ab < ar and before(step, c("ABLL.early"), c("SWT.apply"))[0], (mt, ab, ar))
fin, afin = Src(T.Tactician.siege_finish), Src(T.Tactician.siege_attack_finish)
ls, ss = step.first("LT.siege_attack"), step.first("self.siege_attack_finish")
ok1, i1 = before(fin, c("self.siege_step"), c("LT.siege_defence"))
ok2, i2 = before(fin, c("LT.siege_defence"), c("SNN.keep"))
check("B9 LATE1s: siege attack entry right before the siege attack return; defence entry after siege_step, before SN3b",
      None not in (ls, ss) and ls < ss and ok1 and ok2, (ls, ss, i1, i2))
ok1, i1 = before(fin, c("SC.groups"), c("SX.groups"))
ok2, i2 = before(fin, c("SX.groups"), c("RG.groups"))
ok3, i3 = before(afin, c("self.siege_attack.step"), c("SX.groups"))
check("B10 SX1 after the SN3a SC.groups call (before RG1) and after SiegeAttack.step in the siege attack",
      ok1 and ok2 and ok3, (i1, i2, i3))

print("--- C. 'last writer' comments against the real order")
WRITER = re.compile(r"^\s*(\w+)\.apply\(self, st, groups")
writers = [(i, m.group(1)) for i, ln in enumerate(step.lines) if (m := WRITER.match(ln))]
stale = {}
for i, ln in enumerate(step.lines):
    m = re.search(r"#\s*(\w+):.*\blast field (?:group )?writer\b", ln)
    if not m:
        continue
    later = [w for j, w in writers if j > i + 1]
    if later:
        stale[m.group(1)] = later
for pkg in sorted(stale):
    print("KNOWN " if pkg in KNOWN_STALE else "NEW   ", "%s says 'last field writer', %d group writers follow (%s ...)"
          % (pkg, len(stale[pkg]), ", ".join(stale[pkg][:4])))
check("C1 stale 'last field writer' comments are only the known ones (SV1, SW1)", set(stale) <= KNOWN_STALE, sorted(stale))

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
