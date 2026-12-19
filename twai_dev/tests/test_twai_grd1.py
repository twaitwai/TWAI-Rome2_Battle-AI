"""test_twai_grd1.py - GRD1: guard mode for the holders of a walled-city defence (twai_guardmode.py, owner rule C 06.12.).
Same city and garrison as test_twai_cty1b (Brundisium, small; helpers loaded from that file, its checks not run):
the West gate block A1.4 (spot (-85, 90)), the passage holder A1.5 (spot (-40, 80)), reserves, the general.
A: switch and hook. B: on, off, no spam, hysteresis, cap, who gets it. C: full step guard (groups identical, ability
lines identical apart from the guard lines). Start: python twai_dev\\tests\\test_twai_grd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_spearblock").SPR1_ON = False   # SPR1 pin 19.12.: measures the GRD1 guard toggles on the block's old attack; spear blockers hold since SPR1 (test_twai_spr1)
import ast
import inspect
import json
import os
import sys

import twai_guardmode as GDM
GRD1_DEFAULT = GDM.GRD1_ON
GDM.GRD1_ON = True   # owner 07.12.: GRD1 is off by default; the scenes below measure the module with the switch on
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
            pass
        except SystemExit:
            print("SKIP  (no twai_units.json or no twai_karten)")
            sys.exit(0)
un, tactician, roles, of = H["un"], H["tactician"], H["roles"], H["of"]
GR, PRI, HAS, CAPS = H["GR"], H["PRI"], H["HAS"], H["CAPS"]
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


def mkst(units, tick, caps=CAPS):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(caps) if caps is not None else None}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def place(units, **at):
    return [dict(u, x=float(at[u["id"]][0]), z=float(at[u["id"]][1])) if u["id"] in at else u for u in units]


GARR = place(H["BASE"], **{"A1.4": (-85, 90), "A1.5": (-40, 80)})
FAR = [un("E1.5", PRI, -200, 150), un("E1.9", HAS, -210, 130)]


class Run:
    def __init__(self, on=True, caps=CAPS, t0=50):
        self.td, self.log = tactician(True)
        self.on, self.caps, self.t = on, caps, t0
        self.abil = []

    def step(self, units):
        old = GDM.GRD1_ON
        GDM.GRD1_ON = self.on
        try:
            st = mkst(units, self.t, self.caps)
            res = self.td.step(st, {})
            if self.t == 50:
                roles(self.td, GR)
        finally:
            GDM.GRD1_ON = old
        self.t += 1
        ab = list(res[1]) if isinstance(res, tuple) and len(res) > 1 and res[1] else []
        self.abil.append(ab)
        return ab

    def guard(self, uid=None):
        return [(k, l) for k, ab in enumerate(self.abil) for l in ab if ",guard," in l and (uid is None or
                                                                                           l.startswith("o=%s," % uid))]


def swap(groups, g):
    """The tick's groups with g's units moved into g."""
    return [dict(x, units=[u for u in x["units"] if u not in g["units"]]) for x in groups] + [g]


def glog(log):
    return [x for x in log if x.startswith("GRD1")]


# ---------------------------------------------------------------- A. switch and hook
print("--- A. switch and hook")
fin = inspect.getsource(T.Tactician.siege_finish)
i_x, i_g, i_a = fin.find("self.extra_lines if"), fin.find("GDM.lines("), fin.find("self.ammo.lines(")
hk = [ln for ln in fin.splitlines() if "GDM." in ln]
check("A1 GRD1_ON default False (owner 07.12.); hook in siege_finish after the Z13y extra lines (after the release filter), before the ammo "
      "lines, behind siege_def, 2 lines", GRD1_DEFAULT is False and 0 < i_x < i_g < i_a and len(hk) == 2
      and "self.siege_def()" in hk[0], (i_x, i_g, i_a, hk))
check("A2 constants: on within 15 m, kept within 30 m, 2 ticks settle; holders block, choke, square, door, fall back, "
      "rear guard", (GDM.GRD1_AT_M, GDM.GRD1_LEAVE_M, GDM.GRD1_SETTLE_S) == (15.0, 30.0, 2)
      and GDM.HOLD_ROLES == ("block", "choke", "square", "door") and GDM.HOLD_GROUPS == ("Fall back ", "Rear guard "))
check("A3 the old dock guard (SIEGE_GUARD_DOCK) is unchanged off", T.SIEGE_GUARD_DOCK is False)

# ---------------------------------------------------------------- B. the rule
print("--- B. the rule")
r = Run()
for _ in range(12):
    r.step(GARR + FAR)
g4, g5 = r.guard("A1.4"), r.guard("A1.5")
check("B1 the gate block at its spot: one 'o=A1.4,guard,1' after 2 ticks in the hold, no repeat in 12 ticks",
      [l for _k, l in g4] == ["o=A1.4,guard,1"] and g4[0][0] == 1, g4)
check("B2 the passage holder at its passage: one 'o=A1.5,guard,1'", [l for _k, l in g5] == ["o=A1.5,guard,1"], g5)
others = [l for _k, l in r.guard() if not l.startswith(("o=A1.4,", "o=A1.5,"))]
check("B3 reserves, the general and units on their way get no guard line", not others, others)
check("B4 one log line per change ('GRD1: A1.4 guard mode on (holds: Block A1.4)')",
      len(glog(r.log)) == 2 and any("A1.4 guard mode on (holds: Block A1.4)" in x for x in glog(r.log)), glog(r.log))
IN = un("E1.20", HAS, -70, 80)          # an enemy inside right at the gate block: the block attacks it
n0 = len(r.abil)
r.step(GARR + FAR + [IN])
g = of(r.td, "A1.4")
off = [l for k, l in r.guard("A1.4") if k >= n0]
check("B5 an enemy inside at the gate: the block attacks and gets 'o=A1.4,guard,0' in the same tick (one line)",
      g and g["task"] == "attack" and off == ["o=A1.4,guard,0"], (g, off))
for _ in range(4):
    r.step(GARR + FAR + [IN])
check("B6 while it fights: no more guard lines for A1.4", [l for k, l in r.guard("A1.4") if k >= n0] == ["o=A1.4,guard,0"],
      r.guard("A1.4"))
n1 = len(r.abil)
for _ in range(5):
    r.step(GARR + FAR)
back = [(k - n1, l) for k, l in r.guard("A1.4") if k >= n1]
check("B7 the enemy is gone, the block stands at its spot again: guard on again after the settle time, once",
      [l for _k, l in back] == ["o=A1.4,guard,1"] and back[0][0] == 1, back)
n2 = len(r.abil)
for _ in range(4):
    r.step(place(GARR, **{"A1.4": (-85, 112)}) + FAR)        # 22 m off its spot: between 15 and 30 m
check("B8 hysteresis: a guarded block 22 m off its spot keeps the mode (no off line)",
      not [l for k, l in r.guard("A1.4") if k >= n2], r.guard("A1.4"))
r2 = Run()
for _ in range(6):
    r2.step(place(GARR, **{"A1.4": (-85, 112)}) + FAR)
check("B9 ... but an unguarded block 22 m off its spot is not in its hold yet: no on line", not r2.guard("A1.4"),
      r2.guard("A1.4"))
r3 = Run(caps=CAPS - {"guard"})
for _ in range(6):
    r3.step(GARR + FAR)
check("B10 the bridge without the guard call: no guard line, one log line",
      not r3.guard() and len([x for x in r3.log if "reports no guard call" in x]) == 1, glog(r3.log))
r4 = Run()
r4.step(GARR + FAR)
r4.td.extras_sent["A1.4"] = {"guard"}
for _ in range(5):
    r4.step(GARR + FAR)
check("B11 a unit the old dock guard already put in guard mode is left alone", not r4.guard("A1.4"), r4.guard("A1.4"))
r5 = Run()
for _ in range(4):
    r5.step(GARR + FAR)
td5 = r5.td
rel = swap(td5.last_groups, {"name": "Game AI A1.4", "units": ["A1.4"], "task": "release"})
out = GDM.lines(td5, mkst(GARR + FAR, r5.t), rel)
check("B12 a guarded holder that is released to the game AI gets its off line", out == ["o=A1.4,guard,0"], out)
old_hyp = GDM.math.hypot


def boom(*a, **k):
    raise ValueError("test")


GDM.math.hypot = boom
try:
    out_e = GDM.lines(td5, mkst(GARR + FAR, r5.t + 1), td5.last_groups)
finally:
    GDM.math.hypot = old_hyp
check("B13 an error: no lines, one 'GRD1: error' line", out_e == [] and
      len([x for x in r5.log if x.startswith("GRD1: error")]) == 1, glog(r5.log))
rf, lf = tactician(True)
rf.battle = {"kind": "land", "ai": "defender", "text": "BATTLE TYPE LAND"}
rf.city = None
check("B14 a field battle: siege_def is False, the hook never runs", rf.siege_def() is not True)
MISS = un("A1.30", "Rom_Velites", -40, 80) if H["DB"].get("Rom_Velites") else None
r6 = Run()
for _ in range(4):
    r6.step(GARR + FAR + ([MISS] if MISS else []))
mu = MISS and r6.td.eff_role(MISS)
fb = swap(r6.td.last_groups, {"name": "Fall back A1.30", "units": ["A1.30"], "task": "halt"})
check("B15 missiles in a holder group get no guard (melee foot only)", not MISS or
      [l for l in GDM.lines(r6.td, mkst(GARR + FAR + [MISS], r6.t), fb) if "A1.30" in l] == [], (mu, MISS))
fb8 = swap(r6.td.last_groups, {"name": "Fall back A1.8", "units": ["A1.8"], "task": "halt"})
o1 = GDM.lines(r6.td, mkst(GARR + FAR, r6.t), fb8)
o2 = GDM.lines(r6.td, mkst(GARR + FAR, r6.t + 1), fb8)
check("B16 a melee unit holding the fall back line (halt) gets guard after the settle time", o1 == [] and
      o2 == ["o=A1.8,guard,1"], (o1, o2))

# ---------------------------------------------------------------- C. full step guard
print("--- C. full step guard")


def run(on):
    rr = Run(on=on)
    sig = []
    for k in range(30):
        us = GARR + FAR + ([IN] if 10 <= k < 16 else [])
        ab = rr.step(us)
        sig.append((json.dumps(rr.td.last_groups, sort_keys=True, default=str), [l for l in ab if ",guard," not in l]))
    return sig, rr


son, ron = run(True)
soff, roff = run(False)
check("C1 30 ticks with an enemy coming and going: per tick identical groups and ability lines apart from the guard "
      "lines with GRD1 on and off", son == soff)
check("C2 ... GRD1 off sends no guard line, on sends on/off pairs only (on, off, on per holder at most)",
      not roff.guard() and len(ron.guard()) <= 6 and len(ron.guard()) >= 3, ron.guard())

print("RESULT grd1: %d checks, %d FAIL%s" % (N[0], len(fails), (": " + "; ".join(fails)) if fails else ""))
sys.exit(len(fails))
