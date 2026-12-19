"""test_twai_cty1c.py - CTY1c: owner rule B 06.12. for the CTY1b counter-attack (twai_citycounter.py): go with a 40 s
comers window, abort before contact under the keep ratio 1.2, a minimum hold, after the target routs attack a near
enemy (40 m, go ratio) or halt and re-form, then back. "No back and forth, but also not stubbornly the wrong thing."
Same city and garrison as test_twai_cty1b (Brundisium, small; the CTY1b test's helpers and proxy CitySim are loaded
from that file, its checks are not run). A: switch and hooks. B: the rule on single ticks (deterministic assess
stubs where a ratio must sit between two thresholds). C: the proxy table S1 to S8 with CTY1b+CTY1c on, CTY1b alone and
both off (printed; the owner decides on CTY1B_ON). D: full step guard: with CTY1b off, CTY1c on or off changes nothing.
Start: python twai_dev\\tests\\test_twai_cty1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_spearblock").SPR1_ON = False   # SPR1 pin 19.12.: measures the CTY1b/CTY1c proxy table alone (S1 and S5 move with SPR1 on); spear blockers hold since SPR1 (test_twai_spr1)
import ast
import inspect
import json
import os
import sys

import twai_citycounter as CB
import twai_commit as CM
import twai_tactics as T

TESTS = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(TESTS, "test_twai_cty1b.py")).read()
H = {"__name__": "cty1b_helpers"}
for node in ast.parse(SRC).body:   # imports, defs, classes and the constants of the CTY1b test, no check() calls
    keep = isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef))
    if isinstance(node, ast.Assign):
        names = [t.id for t in node.targets if isinstance(t, ast.Name)] + \
            [x.id for t in node.targets if isinstance(t, ast.Tuple) for x in t.elts]
        keep = bool(names) and (node.lineno < 40 or all(x.isupper() for x in names))
    if keep:
        try:
            exec(compile(ast.Module(body=[node], type_ignores=[]), "test_twai_cty1b", "exec"), H)
        except NameError:
            pass          # a constant that needs a single-tick result of the CTY1b test (L1)
        except SystemExit:
            print("SKIP  (no twai_units.json or no twai_karten)")
            sys.exit(0)
un, mkst, tactician, roles, walls_lost, of = H["un"], H["mkst"], H["tactician"], H["roles"], H["walls_lost"], H["of"]
BASE, GR, E7, PRI, HAS, SWO = H["BASE"], H["GR"], H["E7"], H["PRI"], H["HAS"], H["SWO"]
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


def pin(b, c, fn):
    old = CB.CTY1B_ON, CB.CTY1C_ON
    CB.CTY1B_ON, CB.CTY1C_ON = b, c
    try:
        return fn()
    finally:
        CB.CTY1B_ON, CB.CTY1C_ON = old


def lines(log, pre=("CTY1b", "CTY1c")):
    return [x for x in log if x.startswith(pre)]


class Run:
    """One tactician, ticks driven one by one with CTY1b and CTY1c pinned."""

    def __init__(self, units, b=True, c=True, t0=50):
        self.td, self.log = tactician(True)
        self.b, self.c, self.t = b, c, t0
        self.step(units)
        roles(self.td, GR)
        walls_lost(self.td, t0)

    def step(self, units):
        pin(self.b, self.c, lambda: self.td.step(mkst(units, self.t), {}))
        self.t += 1
        return self.td.last_groups

    def cur(self):
        return (getattr(self.td, "_cty1b", None) or {}).get("cur")


# ---------------------------------------------------------------- A. switch and hooks
print("--- A. switch and hooks")
check("A1 switches: CTY1c on, CTY1b stays off (owner decides); constants: go window 40 s, keep window 25 s, near 40 m, "
      "re-form 5 s, minimum hold = ARB7b level S",
      CB.CTY1C_ON is True and CB.CTY1B_ON is False and CB.CTY1C_GO_WINDOW_S == 40 and CB.CTY1B_WINDOW_S == 25.0
      and CB.CTY1C_NEAR_M == 40.0 and CB.CTY1C_REFORM_S == 5 and CB.CTY1C_MIN_HOLD_S == CM.ARB7B_HOLD_S["S"] == 20)
ss = inspect.getsource(T.Tactician.siege_step)
i_re, i_rf, i_if = ss.find("CB.react("), ss.find("CB.reform("), ss.find("if cand:", ss.find("CB.react("))
hk = [ln for ln in ss.splitlines() if "CB." in ln]
check("A2 re-form hook right after the CTY1b react hook, before the attack group (siege_step, at most 10 hook lines)",
      0 < i_re < i_rf < i_if and len(hk) <= 10, (i_re, i_rf, i_if, hk))
td0, _l0 = tactician(True)
check("A3 inert while CTY1b is off: reform() gives None even for a unit marked to re-form",
      pin(False, True, lambda: (td0.__dict__.setdefault("_cty1b", {"reform": {"A1.7": 999}, "rest": {}, "cur": None,
                                                                      "key": None, "err": False, "bl": None}),
                                CB.reform(td0, mkst(BASE, 50), BASE[-2], []))[1]) is None)

# ---------------------------------------------------------------- B. the rule on single ticks
print("--- B. the rule on single ticks")
st0 = mkst(BASE + [E7], 50)
fr0 = next(iter(CB.STR.fronts(H["city"], [E7]).values()))
v = CB.STR.Spread.speed(td0, dict(un("E1.20", PRI, 0, 0)))
c0 = fr0["c"]


def at_s(s, uid="E1.20", typ=PRI):
    """An enemy s seconds (straight line, its run speed) from the front centre."""
    return un(uid, typ, c0[0], c0[1] - v * s)   # south of n19, clear of every own unit


C32 = at_s(32.0)
g_ass = pin(True, True, lambda: CB.assess(td0, mkst(BASE + [E7, C32], 50), fr0, [E7], list(BASE), 50, CB._mem(td0)))
k_ass = pin(True, True, lambda: CB.assess(td0, mkst(BASE + [E7, C32], 50), fr0, [E7], list(BASE), 50, CB._mem(td0),
                                          {"lent": ["A1.7"], "men0": {"A1.7": 200}}))
o_ass = pin(True, False, lambda: CB.assess(td0, mkst(BASE + [E7, C32], 50), fr0, [E7], list(BASE), 50, CB._mem(td0)))
check("B1 go window 40 s: an enemy 32 s away counts for the go (need 1.8, no longer cut off), not for the keep (25 s) "
      "and not with CTY1c off",
      g_ass and "E1.20" in g_ass["enemy"] and g_ass["need"] == 1.8 and k_ass and "E1.20" not in k_ass["enemy"]
      and k_ass["need"] == 1.2 and o_ass and "E1.20" not in o_ass["enemy"], (g_ass and g_ass["enemy"], k_ass and
                                                                            k_ass["enemy"], o_ass and o_ass["enemy"]))

# a running counter-attack on E7 with a stubbed keep ratio (between and under the thresholds)
r1 = Run(BASE + [E7])
for _ in range(2):
    r1.step(BASE + [E7])
cur1 = dict(r1.cur() or {})
L = (cur1.get("lent") or ["A1.7"])[0]
real = CB.assess


def stub(r):
    def f(tac, st, fr, foes_in, own, now, m, cur=None, go=None):
        a = real(tac, st, fr, foes_in, own, now, m, cur, go)
        if a is not None and cur is not None and not go:
            a = dict(a, r=r)
        return a
    return f


CB.assess = stub(1.3)
try:
    for _ in range(3):
        r1.step(BASE + [E7])
    gap_ok = r1.cur() is not None and r1.cur()["target"] == "E1.7"
    CB.assess = stub(1.19)
    r1.step(BASE + [E7])
finally:
    CB.assess = real
ab = [x for x in r1.log if x.startswith("CTY1c: abort before contact")]
check("B2 gap: a keep ratio of 1.3 (under the go 1.5/1.8, over the keep 1.2) keeps the counter-attack",
      cur1.get("target") == "E1.7" and gap_ok, (cur1, lines(r1.log)))
check("B3 before contact a keep ratio of 1.19 aborts at once: one 'CTY1c: abort before contact' line with the ratio, "
      "one end line", r1.cur() is None and len(ab) == 1 and "ratio 1.19 under 1.2" in ab[0] and
      len([x for x in r1.log if "ends (abort before contact" in x]) == 1, lines(r1.log))
rest_t = r1.td._cty1b["rest"].get("TE1.7")
for _ in range(10):
    r1.step(BASE + [E7])
check("B4 after the abort E7 and the lent unit rest 30 s: no new go on E7 although the ratio is back (10 ticks)",
      rest_t == r1.t - 11 + 30 and r1.cur() is None and
      len([x for x in r1.log if "counter-attack at" in x and "on E1.7 (" in x]) == 1, (rest_t, r1.t, lines(r1.log)))
r1.td._cty1b["rest"] = {}
r1.step(BASE + [E7])
check("B5 after the rest a new go needs the full go ratio again (here 1.8 >= 1.5 cut off: one new go line)",
      r1.cur() is not None and r1.cur()["r"] >= r1.cur()["need"] >= 1.5 and
      len([x for x in r1.log if "counter-attack at" in x and "on E1.7 (" in x]) == 2, lines(r1.log))

# comers walk to and fro around the 40 s edge of the go window for 40 ticks: one go, no abort (gap 25 s / 40 s)
r2 = Run(BASE + [E7])
for k in range(40):
    s_k = 38.0 + 4.0 * (k % 6) / 5.0          # 38 .. 42 s away, back and forth
    r2.step(BASE + [E7, at_s(s_k, "E1.21"), at_s(s_k + 0.5, "E1.22")])
gos = [x for x in r2.log if "counter-attack at" in x and "on E1.7 (" in x]
abs_ = [x for x in r2.log if x.startswith("CTY1c: abort before contact on")]
check("B6 two fresh comers walk to and fro between 38 and 42 s from the front for 40 s: exactly one go, no abort "
      "(the go counts 40 s, the keep 25 s)", len(gos) == 1 and not abs_, lines(r2.log))
# comers flicker in and out right at the front every 3 s for 30 s: at most one go and one abort (the 30 s rest)
r2b = Run(BASE + [E7])
COM = [un("E1.21", PRI, 15, 35), un("E1.22", PRI, 10, 45)]
for k in range(30):
    r2b.step(BASE + [E7] + (COM if (k // 3) % 2 == 1 else []))
gos = [x for x in r2b.log if "counter-attack at" in x and "on E1.7 (" in x]
abs_ = [x for x in r2b.log if x.startswith("CTY1c: abort before contact on")]
check("B6b two fresh comers appear and vanish at the front every 3 s for 30 s: at most one go and one abort on E7",
      len(gos) <= 1 and len(abs_) <= 1 and gos, lines(r2b.log))
print("     B6/B6b log: %s" % json.dumps(lines(r2.log) + lines(r2b.log))[:1200])

# minimum hold: the target goes out of sight for 3 ticks inside the hold, then stays out of sight
r3 = Run(BASE + [E7])
r3.step(BASE + [E7])
hid = dict(E7, visible=False)
for _ in range(3):
    r3.step(BASE + [hid])
held_ok = r3.cur() is not None and r3.cur()["target"] == "E1.7"
r3.step(BASE + [E7])
for _ in range(25):
    r3.step(BASE + [hid])
check("B7 minimum hold: the target out of sight inside the 20 s hold keeps the counter-attack; out of sight past the "
      "hold it ends ('target left the streets')", held_ok and r3.cur() is None and
      any("ends (target left the streets" in x for x in r3.log), lines(r3.log))

# the target routs: another enemy within 40 m of the lent unit, go ratio met -> retarget; else re-form, then back
r4 = Run(BASE + [E7])
r4.step(BASE + [E7])
L4 = (r4.cur() or {}).get("lent", ["A1.7"])[0]
u4 = next(u for u in BASE if u["id"] == L4)
NEAR = un("E1.23", HAS, u4["x"] - 25.0, u4["z"] - 10.0, men=60)   # a worn cut off enemy 27 m from the lent unit
dead = dict(E7, men=20, routing=True)
r4.step(BASE + [dead, NEAR])
g4 = of(r4.td, L4)
check("B8 the target routs, a worn enemy 27 m from the lent unit: CTY1c retargets (one line with the ratio), the lent "
      "unit attacks it", (r4.cur() or {}).get("target") == "E1.23" and g4 and g4.get("task") == "attack"
      and g4.get("target") == "E1.23" and len([x for x in r4.log if x.startswith("CTY1c: E1.7 routs; ")]) == 1,
      (g4, lines(r4.log)))
r5 = Run(BASE + [E7])
r5.step(BASE + [E7])
L5 = (r5.cur() or {}).get("lent", ["A1.7"])[0]
gs = []
for k in range(8):
    gs.append(of(r5.td, L5) if k else None)
    r5.step(BASE + [dead])
    gs[-1] = of(r5.td, L5)
names = [(g or {}).get("name", "") + ":" + (g or {}).get("task", "") for g in gs]
check("B9 the target routs, no other enemy near: the lent unit halts and re-forms 5 ticks ('CTY1c re-form', one log "
      "line), then goes back (a move, as the reserve always did); it never attacks the routed target",
      names[:5] == ["CTY1c re-form %s:halt" % L5] * 5 and names[5].endswith(":move") and
      not any((g or {}).get("target") == "E1.7" for g in gs) and
      len([x for x in r5.log if "halt and re-form" in x]) == 1, (names, lines(r5.log)))
check("B10 the re-form halt survives the fall back override (walls lost): keeps() is True for it",
      pin(True, True, lambda: CB.keeps(r5.td, mkst(BASE, 99), L5, [{"name": "CTY1c re-form %s" % L5,
                                                                     "units": [L5], "task": "halt"}])))
r6 = Run(BASE + [E7])
r6.step(BASE + [E7])
L6 = (r6.cur() or {}).get("lent", ["A1.7"])[0]
u6 = next(u for u in BASE if u["id"] == L6)
STRONG = un("E1.24", PRI, u6["x"] - 30.0, u6["z"] - 10.0)
r6.step(BASE + [dead, STRONG])
g6 = of(r6.td, L6)
check("B11 the target routs, a fresh enemy 32 m away fails the go ratio: no retarget (a 'no go' line with the ratio), "
      "the counter-attack ends", r6.cur() is None and any("is no go: ratio" in x for x in r6.log), (g6, lines(r6.log)))
check("B12 ... and the lent unit with that enemy within 40 m gets no re-form halt: old orders (here the fall back "
      "override, walls lost)", g6 is not None and not g6["name"].startswith("CTY1c") and g6["name"].startswith("Fall back"), g6)
old_d = CB.dist


def boom(*a, **k):
    raise ValueError("test")


r7 = Run(BASE + [E7])
r7.td._cty1b["reform"]["A1.7"] = 10 ** 6
CB.dist = boom
try:
    g7 = pin(True, True, lambda: CB.reform(r7.td, mkst(BASE, r7.t), BASE[-2], [E7]))
finally:
    CB.dist = old_d
check("B13 an error in reform: None (old behaviour) and one 'CTY1b: error' line",
      g7 is None and len([x for x in r7.log if x.startswith("CTY1b: error")]) == 1, lines(r7.log))

# ---------------------------------------------------------------- C. proxy table
print("--- C. proxy city fight S1 to S8 (150 s): CTY1b+CTY1c on | CTY1b alone | both off")
rows = []


def pinned_b(on, fn):      # the CTY1b test pins CTY1c off; here CTY1c follows the run
    old = CB.CTY1B_ON
    CB.CTY1B_ON = on
    try:
        return fn()
    finally:
        CB.CTY1B_ON = old


H["pinned"] = pinned_b
for name, us, plan, rr, lost, pre in H["SCENES"]:
    res = []
    for b, c in ((True, True), (True, False), (False, False)):
        old = CB.CTY1C_ON
        CB.CTY1C_ON = c
        try:
            r = H["scene_run"](us, plan, rr, b, lost=lost, pre=pre)
        finally:
            CB.CTY1C_ON = old
        r.pop("sigs")
        res.append(r)
    rows.append((name[:2], res))
    print("  %s  %s" % (name[:2], " | ".join("own lost %d, enemy lost %d, held %s, square %s, lines %d" % (
        r["own_lost"], r["foe_lost"], r["held"], r["square"], r["lines"]) for r in res)))


def worse(a, b):
    return not (a["own_lost"] <= b["own_lost"] + 5 and a["foe_lost"] >= b["foe_lost"] - 5
                and a["held"].split("/")[0] >= b["held"].split("/")[0] and not (a["square"] == "no" and b["square"] == "yes"))


w_off = [n for n, r in rows if worse(r[0], r[2])]
w_b = [n for n, r in rows if worse(r[0], r[1])]
print("     CTY1b+CTY1c worse than off in: %s; worse than CTY1b alone in: %s" % (",".join(w_off) or "none",
                                                                             ",".join(w_b) or "none"))
check("C1 S1 and S3 (no chance) identical in all three runs; S2, S4, S5 as with CTY1b alone",
      all(r[0] == r[1] == dict(r[2], lines=r[0]["lines"]) for n, r in rows if n in ("S1", "S3"))
      and all(r[0] == r[1] for n, r in rows if n in ("S2", "S4", "S5")), rows)
check("C2 CTY1B_ON stays off (owner decides on the table: worse than off in %s)" % (",".join(w_off) or "none"),
      CB.CTY1B_ON is False)

# ---------------------------------------------------------------- D. full step guard
print("--- D. full step guard")


def sigs(c):
    r = Run(H["SCENES"][5][1], b=False, c=c)
    out = []
    for _ in range(40):
        r.step(H["SCENES"][5][1])
        out.append((json.dumps(r.td.last_groups, sort_keys=True, default=str), lines(r.log)))
    return out


check("D1 CTY1b off: 40 ticks of S6 give identical orders and no CTY1 counter line with CTY1c on and off",
      sigs(True) == sigs(False))

print("RESULT cty1c: %d checks, %d FAIL%s" % (N[0], len(fails), (": " + "; ".join(fails)) if fails else ""))
sys.exit(len(fails))
