"""test_twai_arb0c.py - ARB0c (twai_arbiter.py, ARB0b module): step timer per stage and wire meter in Commander.tick,
p95/max summary in Commander.close. Measure only, switch ARB0B_ON (reused), field ticks only.
A: clock and summary on a fake tactician. B: real Commander over a SceneSim, timer on and off. C: hook placement.
Start: python twai_dev\\tests\\test_twai_arb0c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_arbiter as ARB  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


class Tac(object):
    def __init__(self):
        self.logs = []
        self.hands_off = set()

    def log(self, s):
        self.logs.append(s)


FIELD = {"tick": 50, "pa1_field": True}
FAST = [0.0, 0.010, 0.011, 0.015, 0.017, 0.018]          # 10, 1, 4, 2, 1 ms, total 18 ms
SLOW = [0.0, 0.3, 0.6, 0.9, 1.2, 1.3]                     # 300 ms per stage, total 1300 ms

print("--- A. clock and summary (fake tactician)")
t = Tac()
ARB.ARB0B_ON = False
try:
    ARB.clock(t, FIELD, FAST, (3, 1, 2), ["a"] * 6)
    ARB.clock_summary(t)
finally:
    ARB.ARB0B_ON = True
check("A1 switch off: no state, no line", "_arb0c" not in t.__dict__ and not t.logs, (t.__dict__.keys(), t.logs))

t = Tac()
ARB.clock(t, {"tick": 50}, FAST, (3, 1, 2), ["a"] * 6)
ARB.clock(t, {"tick": 51, "pa1_field": False}, FAST, (3, 1, 2), ["a"] * 6)
check("A2 siege or street tick (no pa1_field): nothing stored, nothing logged", "_arb0c" not in t.__dict__ and not t.logs)

t = Tac()
ARB.clock(t, FIELD, FAST, (3, 1, 2), ["a"] * 6)
s = t.__dict__.get("_arb0c") or {}
got = {k: round(v[0], 3) for k, v in (s.get("ms") or {}).items()}
check("A3 field tick: ms per stage tac, plan, ex, gates, lines and total",
      got == {"tac": 10.0, "plan": 1.0, "ex": 4.0, "gates": 2.0, "lines": 1.0, "total": 18.0}, got)
check("A4 a fast tick writes no line", not t.logs, t.logs)
check("A5 wire meter: order lines, DG1, ability lines, final lines counted",
      s.get("wire") == {"orders": 3, "dg1": 1, "abil": 2, "dropped": 0, "out": 6} and s.get("out_max") == 6, s.get("wire"))

t = Tac()
t.hands_off = {"A1.3", "A1.4"}
ARB.clock(t, FIELD, FAST, (5, 1, 2), ["a"] * 5)
s = t.__dict__["_arb0c"]
check("A6 hands_off: 3 lines dropped by the filter, 2 units held", s["wire"]["dropped"] == 3 and s["ho_max"] == 2,
      (s["wire"], s["ho_max"]))

t = Tac()
ARB.clock(t, {"tick": 212, "pa1_field": True}, SLOW, (0, 0, 0), [])
check("A7 slow tick warning line with the stage times",
      t.logs == ["ARB0c: slow tick t=212 1300 ms (tac 300, plan 300, ex 300, gates 300, lines 100)"], t.logs)
check("A8 slow tick counted", t.__dict__["_arb0c"]["slow"] == 1)

check("A9 p95 nearest rank: 1..100 gives 95, one value gives itself, none gives 0",
      ARB.p95(range(1, 101)) == 95 and ARB.p95([7.0]) == 7.0 and ARB.p95([]) == 0.0
      and ARB.p95([1, 2, 3, 4, 100]) == 100, ARB.p95(range(1, 101)))

t = Tac()
ARB.clock(t, {"tick": 60, "pa1_field": True}, FAST, (3, 1, 2), ["a"] * 6)
ARB.clock(t, {"tick": 61, "pa1_field": True}, SLOW, (1, 0, 0), ["a"])
ARB.clock_summary(t)
want = ("ARB0c summary t=61: 2 field ticks, ms p95/max total 1300/1300, tac 300/300, plan 300/300, ex 300/300, "
        "gates 300/300, lines 100/100; wire per tick avg 3.5 max 6 lines (orders 4, DG1 1, abilities 2, "
        "hands_off dropped 0, hands_off max 0 units); 1 ticks over 1000 ms; p95 over the 150 ms budget")
check("A10 summary format (p95/max per stage, wire, slow ticks, budget note)", t.logs[-1] == want, t.logs[-1])

t = Tac()
ARB.clock(t, FIELD, FAST, (3, 1, 2), ["a"] * 6)
ARB.clock_summary(t)
check("A11 summary under budget has no budget note", t.logs and "budget" not in t.logs[-1]
      and t.logs[-1].startswith("ARB0c summary t=50: 1 field ticks, ms p95/max total 18/18,"), t.logs)

t = Tac()
ARB.clock_summary(t)
check("A12 summary silent without field ticks", not t.logs, t.logs)

t = Tac()
try:
    ARB.clock(t, FIELD, [0.0, None], (1, 2), None)
    raised = False
except Exception:  # noqa: BLE001
    raised = True
check("A13 bad input never raises, one 'ARB0c error' line", not raised and len(t.logs) == 1
      and t.logs[0].startswith("ARB0c error:"), t.logs)

print("--- B. real Commander over a SceneSim, timer on and off")
GEN, HOP, HAS, CAV = "Rom_General", "Gre_Hoplites", "Rom_Hastati", "Rom_Equites"


def army(n, side, types, z, sign):
    out = [S.unit("%s1.1" % side, GEN, 0, z + sign * 60)]
    for i in range(n - 1):
        row, col = divmod(i, 10)
        out.append(S.unit("%s1.%d" % (side, i + 2), types[i % len(types)], (col - 4.5) * 50, z + sign * row * 45))
    return out


def run_sim(n=6, ticks=14):
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    A = army(n, "A", ["Car_Infantry", "Car_Libyan_Spears", "Gre_Slingers", "Car_Cav"], -300, -1)
    E = army(n, "E", [HAS, "Rom_Principes", "Rom_Velites", CAV], 300, 1)
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    logs, sent = [], []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq = 1000
    for _ in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        sent.append(sorted(lines))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    cmd.close()
    return sent, logs, cmd


def arb0c(logs):
    return [x for x in logs if x.startswith("ARB0c")]


s_on, l_on, c_on = run_sim()
ARB.ARB0B_ON = False
try:
    s_off, l_off, c_off = run_sim()
finally:
    ARB.ARB0B_ON = True
check("B1 orders identical with the timer on and off (every tick's order lines)", s_on == s_off,
      [(i, a, b) for i, (a, b) in enumerate(zip(s_on, s_off)) if a != b][:2])
check("B2 switch off: no ARB0c line and no state", not arb0c(l_off) and "_arb0c" not in c_off.tac.__dict__,
      arb0c(l_off))
st_on = c_on.tac.__dict__.get("_arb0c") or {}
check("B3 timer on: every field tick timed, all stages filled", st_on.get("n") == 14
      and all(len(v) == 14 for v in st_on["ms"].values()), st_on.get("n"))
check("B4 timer on: one summary line at close, no error line",
      len([x for x in l_on if x.startswith("ARB0c summary")]) == 1 and not [x for x in l_on if "ARB0c error" in x],
      arb0c(l_on))
check("B5 wire meter in the full step: order lines counted", st_on.get("wire", {}).get("orders", 0) > 0
      and st_on["wire"]["out"] == sum(len(x) for x in s_on), st_on.get("wire"))

s40, l40, c40 = run_sim(40, 60)
p40 = ARB.p95(c40.tac.__dict__["_arb0c"]["ms"]["total"])
print("      40 v 40, 60 ticks: p95 %.1f ms" % p40)
check("B6 40 v 40 scene: step p95 under the 150 ms budget", p40 < ARB.ARB0C_BUDGET_MS, p40)

print("--- C. hook placement: field only, naval and siege untouched")
src = inspect.getsource(G2.Commander.tick)
hook = [x for x in src.splitlines() if "ARB0c" in x]
check("C1 Commander.tick hook: at most 10 lines", 0 < len(hook) <= 10, len(hook))
check("C2 every ARB0c stamp comes after the naval return (NV.tick)",
      src.index("return NV.tick") < min(src.index(x) for x in hook), hook[:1])
check("C3 Commander.close calls ARB.clock_summary", "ARB.clock_summary(self.tac)" in inspect.getsource(G2.Commander.close))
users = sorted(f for f in os.listdir(MOD_CODE) if f.endswith(".py")
               and ("ARB.clock(" in open(os.path.join(MOD_CODE, f), encoding="utf-8").read()
                    or "clock_summary(" in open(os.path.join(MOD_CODE, f), encoding="utf-8").read()))
check("C4 only twai_general2 (hooks) and twai_arbiter (definition) use the timer; sieges and naval untouched",
      users == ["twai_arbiter.py", "twai_general2.py"], users)
check("C5 state lives on the tactician (tac._arb0c), no module global", not [k for k, v in vars(ARB).items()
      if k.lower().startswith("_arb0c") or (k.isupper() and k.startswith("ARB0C") and isinstance(v, (list, dict)))])

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
