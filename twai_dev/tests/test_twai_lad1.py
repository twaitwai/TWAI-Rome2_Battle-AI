"""test_twai_lad1.py - LAD1: the post-executor gate chain as one gate-major ladder (twai_ladder.py), today's orders.

Proof of equality: the real Commander (level easy, no Claude) runs the six scene sims (twai_scene.py) and the
kf1_replay SceneSim scenes (ARMY1, PKW2, ALN1, SPG1, GE6; taken from test_twai_kf1_replay.py by ast, its own checks
do not run) once with LAD1 on and once with LAD1 off: the sent order lines per tick (per unit), the ARB0b gate marks
per tick and the log lines (without "LAD1" and wall clock "ARB0c" lines) must be identical. A determinism control
runs one scene twice with LAD1 off first, so the comparison can bite. MK1's own path is compared with ARB7a off.
Row modes: a "log" row leaves the orders unchanged, logs the would-be change and its observe memory still runs
(stub rows and full steps over the scenes). N4: each row reads the whole output of the previous row (frozen copy).
Full step (N4): TP1 turns the would-be reliever Y after NR1 released X because of Y; X stays released, as today.
Plan-time registry tac._rx (note, prune, active); field only; switch off; hook size.
Start: python twai_dev\\tests\\test_twai_lad1.py   (re-runs itself with PYTHONHASHSEED=0, about 1 to 2 min)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import ast
import inspect
import math
import os
import re
import sys
import types

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_arbiter as ARB  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_ladder as LAD  # noqa: E402
import twai_ladrules as LR  # noqa: E402
LR.LAD2_ON = False   # pinned: LAD1 proves today's orders; LAD2 changes the TP1 rule (test_twai_lad2.py)
__import__("twai_tactics").REFORM_MELEE_ON = True   # pinned (BR1 fix 09.12.): scene 5 TP1 rows measure the old melee reform
__import__("twai_bracecharge").BR1_ON = False   # pinned (BR1 fix 09.12.): LAD1 proves the orders of 05.12.
import twai_z15row as ZR  # noqa: E402
ZR.ZR2_ON = False    # pinned: ZR2 (ladder on only) gives foot missiles the 30/20 m Z15b band (test_twai_zr2.py)
import twai_mayleave as MLV  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_meleekeep as MK  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_pikefront as PF  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


class setting:
    """with setting([(module, name, value)]): values set, restored afterwards (LAD1_ROWS is copied)."""
    def __init__(self, pairs):
        self.pairs, self.old = pairs, []

    def __enter__(self):
        for mod, name, v in self.pairs:
            self.old.append((mod, name, getattr(mod, name)))
            setattr(mod, name, dict(v) if isinstance(v, dict) else v)
        return self

    def __exit__(self, *exc):
        for mod, name, v in reversed(self.old):
            setattr(mod, name, v)
        return False


def rows(**modes):
    r = dict(LAD.LAD1_ROWS)
    r.update(modes)
    return r


CAP = {}
NOW = {}
_SENT = ARB.sent


def sent_spy(tac, st, orders):
    """ARB.sent wrapper: the ARB0b gate marks and the final orders of this tick (ARB.sent clears the marks)."""
    g = (tac.__dict__.get("_arb0b") or {}).get("gates") or {}
    NOW["gates"] = tuple(sorted((u, tuple(v)) for u, v in g.items()))
    NOW["orders"] = tuple(sorted((orders or {}).items()))
    return _SENT(tac, st, orders)


ARB.sent = sent_spy


def run_sim(sim, ticks, ai_role="AI attacker", probe=None):
    """Real Commander over a SceneSim (as test_twai_kf1_replay.run_sim) -> (cmd, logs); fills CAP: sent lines,
    ARB0b gates per tick, observe probes."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle(ai_role)
    fresh()
    logs = []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq, sent, gates, final, obs = 1000, [], [], [], {"nr_pair": 0, "rp1_u": 0, "ws1b_lat": 0, "tp1": 0, "mk1": 0, "aln1": 0,
                                           "field": 0, "rx": set()}
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        NOW.clear()
        lines = cmd.tick(st) or []
        sent.append(tuple(lines))
        tac = cmd.tac
        gates.append(NOW.get("gates", ()))
        final.append(NOW.get("orders", ()))
        obs["field"] += bool(st.get("pa1_field"))
        obs["nr_pair"] = max(obs["nr_pair"], len((getattr(tac, "_nr", None) or {}).get("pair") or {}))
        obs["rp1_u"] = max(obs["rp1_u"], len((getattr(tac, "_rp1", None) or {}).get("u") or {}))
        obs["ws1b_lat"] = max(obs["ws1b_lat"], len((tac.__dict__.get("_ws1b") or {}).get("lat") or {}))
        obs["tp1"] += getattr(tac, "_tp1", None) is not None
        obs["mk1"] += (tac.__dict__.get("_mk1") or {}).get("tick") == st.get("tick")
        obs["aln1"] += (tac.__dict__.get("_aln1") or {}).get("tick") == st.get("tick")
        for uid, e in (tac.__dict__.get("_rx") or {}).items():
            obs["rx"] |= {s for s in e}
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        if probe:
            probe(i, sim, cmd, st)
    CAP.update(sent=sent, gates=gates, final=final, logs=logs, obs=obs)
    return cmd, logs


# GOLIVE1: the PT1 ask "Plan task broken" carries the wall clock (twai_plancheck.ask): masked before comparing
CLOCK = re.compile(r"\b\d\d:\d\d:\d\d\b")


def quiet(logs):
    """Log lines to compare: without LAD1's own, ARB0c (wall clock) and CLT1 (wrappers attach once per process)."""
    return [CLOCK.sub("hh:mm:ss", l) for l in logs if not l.startswith(("LAD1", "ARB0c", "CLT1"))]


def fresh():
    """Empties the log memories kept per process across battles (FL1 pending lines, PIKE1 lines and said keys), so
    every run logs as the first one."""
    del FLR._LINES[:]
    del PF._LINES[:]
    PF._SAID.clear()


def scene(no, pairs=()):
    """Scene sim `no` with the settings pairs -> dict(sent, gates, logs, obs)."""
    name, build, ticks = S.SCENES[no]
    with setting(list(pairs)):
        sim, role = build()
        run_sim(sim, ticks, role)
    return dict(CAP)


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a["sent"], b["sent"])):
        if x != y:
            return "tick %d sent: %s vs %s" % (i, sorted(set(x) - set(y))[:2], sorted(set(y) - set(x))[:2])
    for i, (x, y) in enumerate(zip(a["final"], b["final"])):
        if x != y:
            return "tick %d final orders: %s vs %s" % (i, sorted(set(x) - set(y))[:2], sorted(set(y) - set(x))[:2])
    for i, (x, y) in enumerate(zip(a["gates"], b["gates"])):
        if x != y:
            return "tick %d ARB0b gates: %s vs %s" % (i, x[:3], y[:3])
    la, lb = quiet(a["logs"]), quiet(b["logs"])
    for i, (x, y) in enumerate(zip(la, lb)):
        if x != y:
            return "log %d: %s | %s" % (i, x[:100], y[:100])
    if len(a["sent"]) != len(b["sent"]) or len(la) != len(lb):
        return "lengths %d/%d sent, %d/%d log" % (len(a["sent"]), len(b["sent"]), len(la), len(lb))
    return None


def row_count(r, row):
    return sum(1 for t in r["gates"] for u, gs in t if row in gs)


ON = [(LAD, "LAD1_ON", True)]
OFF = [(LAD, "LAD1_ON", False)]

# ---------------------------------------------------------------- A. determinism control, scene equality
print("--- A. LAD1 on vs off: sent orders per unit per tick, ARB0b gate marks, log lines")
c1, c2 = scene(1, OFF), scene(1, OFF)
d = first_diff(c1, c2)
check("A1 control: scene 1 twice with LAD1 off gives the same orders, marks and logs (the comparison can bite)",
      d is None and c1["obs"]["field"] > 100, d)
base = {}
for no in sorted(S.SCENES):
    r_on = scene(no, ON)
    r_off = c1 if no == 1 else scene(no, OFF)
    base[no] = r_on
    d = first_diff(r_on, r_off)
    n = sum(1 for t in r_on["sent"] for _l in t)
    check("A%d scene %d %s: LAD1 on equals the old chain (%d ticks, %d lines, rows acting: %s)" % (
        no + 1, no, S.SCENES[no][0], len(r_on["sent"]), n,
        ", ".join("%s %d" % (k, row_count(r_on, k)) for k in ("ALN1", "WS1b", "NR1", "TP1", "RP1"))), d is None, d)

# ---------------------------------------------------------------- B. kf1_replay scenes, MK1 path
print("--- B. kf1_replay scenes and MK1's own path")
KF1 = os.path.join(HERE, "test_twai_kf1_replay.py")
tree = ast.parse(open(KF1, encoding="utf-8").read())
keep = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef)) or (
    isinstance(n, ast.Assign) and all(isinstance(t, ast.Name) and t.id in (
        "PIKES", "HERE", "PREBATTLE", "PENDING_TICKS", "TICKS") for t in n.targets))]
ns = {"__name__": "kf1_scenes", "__file__": KF1}
exec(compile(ast.Module(body=keep, type_ignores=[]), KF1, "exec"), ns)   # noqa: S102 (the repo's own test file)
ns["run_sim"] = run_sim
bad = []
for fn in ("army1_run", "pkw2_run", "aln1_run", "spg1_run", "ge6_run"):
    got = []
    for pairs in (ON, OFF):
        with setting(pairs):
            ns[fn]()
        got.append(dict(CAP))
    d = first_diff(got[0], got[1])
    if d or not got[0]["sent"]:
        bad.append("%s: %s" % (fn, d or "no ticks"))
check("B1 kf1_replay scenes ARMY1, PKW2, ALN1, SPG1, GE6: LAD1 on equals the old chain", not bad, bad)
mk_on = scene(6, ON + [(MLV, "ARB7A_ON", False)])
mk_off = scene(6, OFF + [(MLV, "ARB7A_ON", False)])
d = first_diff(mk_on, mk_off)
check("B2 ARB7a off (NR1 and MK1 their own paths, scene 6): LAD1 on equals the old chain (MK1 acts in E2)",
      d is None, d)
acted = {k: sum(row_count(r, k) for r in list(base.values()) + [mk_on]) for k in ("ALN1", "WS1b", "NR1", "TP1",
                                                                                  "RP1")}
rp1_lines = sum(1 for r in base.values() for l in r["logs"] if l.startswith("RP1"))
check("B3 the equality bites: every row changed orders in the scenes (%s; RP1 lines %d)" % (acted, rp1_lines),
      all(acted[k] > 0 for k in ("ALN1", "WS1b", "NR1", "TP1")) and (acted["RP1"] > 0 or rp1_lines > 0), acted)

# ---------------------------------------------------------------- C. stub rows: log mode, frozen input, off, error
print("--- C. ladder rows on stub gates")
fake = types.ModuleType("lad1_fake")
fake.ON, fake.OFF_SW, fake.seen = True, False, []


def g_change(tac, ex, st, orders):
    fake.seen.append(("F1", dict(orders)))
    out = dict(orders)
    out["A1.1"] = ("attack", "E1.1", "melee")
    orders["A1.3"] = ("halt",)        # a write into its own input: must not reach the next row
    ex.status["A1.1"], tac.notes["A1.1"] = "stub status", "stub note"
    ex.last.pop("A1.2", None)         # RP1 style repeat
    return out


def g_seen(tac, ex, st, orders):
    fake.seen.append(("F2", dict(orders)))
    out = dict(orders)
    out["A1.2"] = ("move", 10.0, 20.0, "walk", None)
    return out


def g_boom(tac, ex, st, orders):
    raise ValueError("stub")


fake.g_change, fake.g_seen, fake.g_boom = g_change, g_seen, g_boom
sys.modules["lad1_fake"] = fake


class FakeTac:
    def __init__(self):
        self.lines, self.notes, self.tick = [], {"A1.1": "old note"}, 10

    def log(self, t):
        self.lines.append(t)


class FakeEx:
    def __init__(self):
        self.status = {"A1.1": "old status"}
        self.last = {"A1.2": ("attack", "E1.2", "melee")}


IN = {"A1.1": ("move", 0.0, 0.0, "walk", None), "A1.2": ("attack", "E1.2", "melee"), "A1.3": ("move", 5.0, 5.0)}
POST = (("F1", "lad1_fake", "g_change", "lad1_fake", "ON"), ("F2", "lad1_fake", "g_seen", "lad1_fake", "ON"),
        ("F3", "lad1_fake", "g_boom", "lad1_fake", "ON"), ("F4", "lad1_fake", "g_seen", "lad1_fake", "OFF_SW"))
marks = []
old_mark = ARB.mark
ARB.mark = lambda tac, gate, orders: marks.append((gate, dict(orders or {})))
try:
    with setting([(LAD, "POST", POST), (LAD, "LAD1_ROWS", {"F1": "log", "F2": "live", "F3": "live", "F4": "live"})]):
        tac, ex, inp = FakeTac(), FakeEx(), dict(IN)
        out = LAD.run(tac, ex, {"tick": 10, "pa1_field": True}, inp)
        lg = [l for l in tac.lines if l.startswith("LAD1: F1 log")]
        check("C1 a \"log\" row: orders unchanged, ex.status, tac.notes and ex.last restored, the would-be change "
              "logged (%s)" % (lg[:1],), out["A1.1"] == IN["A1.1"] and ex.status == {"A1.1": "old status"}
              and tac.notes == {"A1.1": "old note"} and "A1.2" in ex.last and bool(lg) and "A1.1 move" in lg[0]
              and "attack E1.1" in lg[0] and "A1.2 sends its order again" in lg[0], (out, ex.status, tac.notes, lg))
        f2 = [s for k, s in fake.seen if k == "F2"]
        check("C2 N4 frozen input: the next row reads every unit as the row before left it (a write into a row's "
              "input copy does not leak; the caller's dict untouched)", f2 == [IN] and inp == IN
              and out["A1.3"] == IN["A1.3"], (f2, inp))
        errs = [l for l in tac.lines if l.startswith("LAD1 error: F3")]
        marks1 = [m[0] for m in marks]
        fake.seen[:] = []
        marks[:] = []
        LAD.LAD1_ROWS.update(F1="off", F2="live")
        tac2, ex2 = FakeTac(), FakeEx()
        out2 = LAD.run(tac2, ex2, {"tick": 10, "pa1_field": True}, dict(IN))
        check("C3 an error row logs one \"LAD1 error\" line and passes its input on; a row whose switch is off or "
              "whose mode is \"off\" does not run and gets no ARB0b mark (marks %s, then %s)" % (
                  marks1, [m[0] for m in marks]),
              len(errs) == 1 and marks1 == ["F1", "F2", "F3"] and out["A1.2"][0] == "move"
              and not [k for k, s in fake.seen if k == "F1"] and [m[0] for m in marks] == ["F2", "F3"]
              and out2["A1.2"][0] == "move" and out2["A1.1"] == IN["A1.1"], (errs, marks1, fake.seen, marks))
finally:
    ARB.mark = old_mark

# ---------------------------------------------------------------- D. log mode per real row (full steps)
print("--- D. each real row on \"log\": orders pass on, the change is logged, observe parts run")
LOGSCENE = {"ALN1": (2, "aln1"), "WS1b": (2, "ws1b_lat"), "NR1": (5, "nr_pair"), "TP1": (5, "tp1"),
            "RP1": (1, "rp1_u")}   # MK1 acts in no scene: its "log" check is E3 (crafted full step)
for k, (no, ob) in LOGSCENE.items():
    pin = [(PRO, "ARB5_MODE", "shadow")] if k == "NR1" else []   # pin 05.12. (GOLIVE1): ARB5 live keeps the units
    live = scene(no, ON + pin) if pin else base[no]               # in melee at plan time, NR1 has nothing left to change
    r = scene(no, ON + pin + [(LAD, "LAD1_ROWS", rows(**{k: "log"}))])
    lg = [l for l in r["logs"] if l.startswith("LAD1: %s log only" % k)]
    n_live = row_count(live, k) + (sum(1 for l in live["logs"] if l.startswith("RP1")) if k == "RP1" else 0)
    check("D%d %s on \"log\" (scene %d): never marked as changing an order, %d \"LAD1: %s log only\" lines, observe "
          "memory ran (%s %s; live run acted %d times)" % (list(LOGSCENE).index(k) + 1, k, no,
                                                           len(lg), k, ob, r["obs"][ob], n_live),
          row_count(r, k) == 0 and len(lg) > 0 and r["obs"][ob] > 0 and n_live > 0,
          (row_count(r, k), lg[:2], r["obs"][ob], n_live))

# ---------------------------------------------------------------- E. full step N4: TP1 turns the would-be reliever
print("--- E. full step: NR1 releases X because Y relieves it, TP1 then turns Y (gate-major, as today)")


def stand(sim, e):
    e.order = ("halt", None)
    return True


def chase(target):
    def s(sim, e):
        e.order = ("attack", target, "melee")
        return True
    return s


def reliever_sim():
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -250), u("A1.2", "Rom_Principes", -7, 0), u("A1.3", "Rom_Hastati", 15, 0)]
    E = [u("E1.1", "Rom_General", 0, 400), u("E1.2", "Rom_Hastati", 0, 0), u("E1.3", "Car_Cav", 45, -85)]
    for a in A[1:]:
        a.bearing = 0.0
    return S.SceneSim(A + E, {"E1.1": stand, "E1.2": stand, "E1.3": chase("A1.3")})


def reliever_run(pairs):
    """Feeds the scene (lines not applied: own units stand) until the rider E1.3 is 11 to 20 m behind Y (A1.3); at
    that tick the executor's orders are crafted: X (A1.2) marches 60 m away, Y walks 2 m on. -> final orders."""
    got = {}
    old_sent = ARB.sent
    with setting(list(pairs)):
        fresh()
        for f in os.listdir(S.GAME_DIR):
            p = os.path.join(S.GAME_DIR, f)
            if f != "twai_trace_off.txt" and os.path.isfile(p):
                os.remove(p)
        S._write_prebattle("AI attacker")
        logs = []
        GF.new_battle(S.DB, logs.append, None)
        cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
        cmd.level = "easy"
        sim = reliever_sim()
        try:
            for i in range(40):
                sim.step()
                st = X.parse_state(sim.state_text())
                y, r = sim.units["A1.3"], sim.units["E1.3"]
                d = math.dist(y.pos(), r.pos())
                if i >= 6 and 11.0 < d <= 20.0:
                    crafted = {"A1.2": ("move", -7.0, -60.0, "run", None), "A1.3": ("move", 15.0, 2.0, "walk", None)}
                    cmd.ex.step = lambda s, _o=crafted: dict(_o)
                    ARB.sent = lambda tac, s, orders: got.update(orders=dict(orders or {}), tick=i, d=d, gates={
                        u: list(v) for u, v in ((tac.__dict__.get("_arb0b") or {}).get("gates") or {}).items()})
                    cmd.tick(st)
                    break
                cmd.tick(st)
        finally:
            ARB.sent = old_sent
    got["logs"], got["mk1"] = logs, dict((cmd.tac.__dict__.get("_mk1") or {}).get("kept") or {})
    return got


rel_on = reliever_run(ON + [(MLV, "ARB7A_ON", False), (MK, "MK1_ON", False)])
rel_off = reliever_run(OFF + [(MLV, "ARB7A_ON", False), (MK, "MK1_ON", False)])
o = rel_on.get("orders") or {}
nr = [l for l in rel_on["logs"] if l.startswith("NR1: A1.2 leaves the melee")]
check("E1 TP1 turns the would-be reliever A1.3 (%s), NR1 released A1.2 on its frozen input (%s), same as the "
      "old chain (ARB7a and MK1 off: NR1's own relief path)" % (o.get("A1.3"), o.get("A1.2")),
      bool(o) and o == rel_off.get("orders") and o.get("A1.3", ("",))[0] == "attack" and o["A1.3"][1] == "E1.3"
      and o.get("A1.2", ("",))[0] == "move" and bool(nr), (rel_on.get("tick"), rel_on.get("d"), o, rel_off.get("orders"),
                                                          nr[:1]))
mk_live = reliever_run(ON + [(MLV, "ARB7A_ON", False)])
mk_old = reliever_run(OFF + [(MLV, "ARB7A_ON", False)])
o = mk_live.get("orders") or {}
check("E2 MK1's own path (ARB7a off): the released A1.2 in a won or even melee is kept by MK1 (%s), same as the old "
      "chain" % (o.get("A1.2"),), bool(o) and o == mk_old.get("orders") and o.get("A1.2", ("",))[0] == "attack"
      and "MK1" in (mk_live.get("gates") or {}).get("A1.2", ()), (o, mk_old.get("orders"), mk_live.get("gates")))
mk_log = reliever_run(ON + [(MLV, "ARB7A_ON", False), (LAD, "LAD1_ROWS", rows(MK1="log"))])
o = mk_log.get("orders") or {}
lg = [l for l in mk_log["logs"] if l.startswith("LAD1: MK1 log only")]
check("E3 MK1 on \"log\": A1.2 leaves as NR1 let it (%s), no MK1 mark, the hold is logged (%s), MK1's hold memory "
      "ran (%s)" % (o.get("A1.2"), lg[:1], mk_log.get("mk1")), o.get("A1.2", ("",))[0] == "move"
      and "MK1" not in (mk_log.get("gates") or {}).get("A1.2", ()) and bool(lg) and "A1.2" in lg[0]
      and "A1.2" in mk_log.get("mk1", {}), (o, mk_log.get("gates"), lg, mk_log.get("mk1")))

# ---------------------------------------------------------------- F. registry, field only, switch, hook
print("--- F. plan-time registry tac._rx, field only, switch off, hook")
t = FakeTac()
t.tick = 100
LAD.note(t, "A1.4", "FA1", "face", 100)
LAD.note(t, "A1.4", "CX1", "exit", 103)
a100 = LAD.active(t, "A1.4", 100)
silent = list(t.lines)
LAD.run(t, FakeEx(), {"tick": 100, "pa1_field": True}, {})   # the summary line of run()
LAD.run(t, FakeEx(), {"tick": 101, "pa1_field": True}, {})   # prunes, no second summary within LAD1_SUM_S
a101 = LAD.active(t, "A1.4", 101)
LAD.prune(t, 104)
t.tick = 104
LAD.note(t, "A1.5", "PK4", "pull", 104)
LAD.note(t, "A1.5", "PK4", "pull", 103)   # the module ended its decision
summ = [l for l in t.lines if l.startswith("LAD1: plan rows")]
check("F1 tac._rx: entries (src, row, until) end at until; a note in the past ends an entry; note is silent, run "
      "sums up (%s, %s, %s)" % (a100, a101, summ[:1]), a100 == [("CX1", "exit", 103), ("FA1", "face", 100)]
      and a101 == [("CX1", "exit", 103)] and t.__dict__.get("_rx") == {} and not silent and len(summ) == 1
      and "CX1 exit 1" in summ[0] and "FA1 face 1" in summ[0], (a100, a101, t.__dict__, t.lines))
src = set()
for r in list(base.values()) + [mk_on]:
    src |= r["obs"]["rx"]
check("F2 full steps: plan-time sources (and ZR1's executor row Z15b) noted their R decisions in tac._rx and the "
      "orders stayed equal (%s)" % (sorted(src)), len(src) >= 3 and src <= set(LAD.PLAN) | set(LAD.EXEC), sorted(src))
calls = []
old_run = LAD.run
LAD.run = lambda tac, ex, st, orders: calls.append(1) or old_run(tac, ex, st, orders)
try:
    sg = [(S.SceneSim([S.unit("A1.1", "Rom_General", 0, -250), S.unit("A1.2", "Rom_Hastati", 0, -200)] +
                      [S.unit("E1.1", "Rom_General", 0, 300)], {"E1.1": stand}), 5)]
    st0 = {"tick": 1}
    field = LAD.on({"tick": 1, "pa1_field": True}), LAD.on(st0), LAD.on(None)
    with setting(OFF):
        off_on = LAD.on({"tick": 1, "pa1_field": True})
        t2 = FakeTac()
        LAD.note(t2, "A1.2", "PK4", "pull", 5)
    cmd, logs = run_sim(sg[0][0], 3)
    n_field = CAP["obs"]["field"]
finally:
    LAD.run = old_run
check("F3 field only: no pa1_field (sieges, early ticks) or no state: the old chain; field ticks: the ladder (%d "
      "of %d calls); switch off: LAD.on False (the old chain verbatim), note records nothing" % (len(calls), n_field),
      field == (True, False, False) and len(calls) == n_field > 0 and off_on is False and "_rx" not in t2.__dict__,
      (field, len(calls), n_field, off_on, t2.__dict__))
tick_src = inspect.getsource(G2.Commander.tick)
hook = [l for l in tick_src.splitlines() if "LAD." in l or l.strip().startswith("else:   # LAD1")]
old = ["AL.apply(", "BRC.freeze(", "NR.gate(", "MK.gate(", "TC.apply(", "MR.apply("]
pos = [tick_src.find(x) for x in old]
check("F4 Commander.tick: ladder hook of %d lines before the old chain, which keeps its six gates in order; rows in "
      "today's order, every row \"live\" by default" % len(hook),
      len(hook) <= 10 and tick_src.find("LAD.run(") < min(pos) and -1 not in pos and pos == sorted(pos)
      and [p[0] for p in LAD.POST] == ["ALN1", "WS1b", "NR1", "MK1", "TP1", "RP1"]
      and set(LAD.LAD1_ROWS.values()) == {"live"} and LAD.LAD1_ON is True, (hook, pos, LAD.LAD1_ROWS))

if fails:
    print("RESULT lad1: %d FAILED of %d: %s" % (len(fails), N[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT lad1: OK (%d checks)" % N[0])
