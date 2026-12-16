"""test_twai_arb5_rider.py - ARB5 fix 14.12. (owner game test 20261214_005304 battle 4): the rider family in the
ARB5 job resolver (twai_arb5rider.py, switch twai_propose.ARB5_RIDER_LIVE_ON).

CH1 offers both sides of its veto (its wait and the charge it replaced); the resolver rule weighs them with KU1
(twai_caution.weigh, T = T_GOAL + KIND_OFF, both hysteresis ways) and keeps the side that won for ARB7b's hold time.
Real Tactician and real CH1 (twai_cavhold.apply) on the battle 2 scene of test_twai_ch1, then the real resolver slot
(twai_propose.resolve). CH1's judge is scripted where a ratio must be exact (the game seeds 1.34 and 0.97).
Checks: A tables and switch, B KU1 decides the hold, C churn scene (one stable winner), D commitment and the feedback
to CH1, E today's writer keeps the unit (later writer, GH2 mass, premise, shadow), F switch off = the last writer.
Start: python twai_dev\\tests\\test_twai_arb5_rider.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_arb5rider as RDR  # noqa: E402
import twai_cavhold as CH  # noqa: E402
import twai_judge as KU  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:700]))
    if not ok:
        fails.append(name)


class setting:
    """with setting([(module, name, value)]): values set, restored afterwards."""
    def __init__(self, pairs):
        self.pairs, self.old = pairs, []

    def __enter__(self):
        for mod, name, v in self.pairs:
            self.old.append((mod, name, getattr(mod, name)))
            setattr(mod, name, v)
        return self

    def __exit__(self, *exc):
        for mod, name, v in reversed(self.old):
            setattr(mod, name, v)
        return False


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati", "inf"), "A1.3": ("Gre_Hoplites", "inf"),
         "A1.4": ("Rom_Equites", "cav"), "E1.1": ("Rom_General", "cav"), "E1.5": ("Rom_Equites", "cav"),
         "E1.6": ("Rom_Equites", "cav")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150}
B2 = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0), "A1.4": (30, 120), "E1.5": (40, 170),
      "E1.6": (90, 200), "E1.1": (0, 230)}   # test_twai_ch1 battle 2: A1.4 outnumbered by E1.5, E1.6 and E1.1


def unit(uid, x, z, **kw):
    typ, kind = TYPES.get(uid, ("no_such_unit", "cav"))
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN.get(uid, 100), "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=B2, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "pa1_field": True}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def hunt(tgt="E1.5", name="Hammer A1.4"):
    """The charge CH1 judges (the hammer role; CS1's own jobs are exempt from CH1: twai_cavhold.EXEMPT)."""
    return {"name": name, "units": ["A1.4"], "task": "attack", "target": tgt, "run": True}


REAL_JUDGE = CH.judge
SCRIPT = {}


def fake_judge(ctx, u, g, c, t, key):
    """CH1's judge with a scripted ratio per tick: >= 1.5 is CH1's go, else CH1 holds (outnumbered)."""
    r = SCRIPT.get(ctx.now)
    if r is None:
        return REAL_JUDGE(ctx, u, g, c, t, key)
    rec = ctx.mem["u"].get(u["id"]) or {}
    held = rec.get("st") == "hold" and ctx.now - rec.get("t0", ctx.now) < CH.CH1_HOLD_S   # CH1's own 10 s hold
    return (True, "local %.2f" % r, r, r) if r >= 1.5 and not held else (False, "cavalry outnumbered", r * 0.5, r)


def tick(t, now, groups, after=None, **kw):
    """One field tick: today's writers (the given groups, CH1), an optional later writer, then the resolver slot.
    Returns the final groups."""
    st = scene(now, **kw)
    gs = copy.deepcopy(groups)
    CH.apply(t, st, gs, t.foes(st))
    if after is not None:
        after(gs)
    PRO.resolve(t, st, gs, t.foes(st))
    return gs


def job(gs, uid="A1.4"):
    g = next((x for x in gs if uid in (x.get("units") or ())), None) or {}
    if g.get("task") == "attack":
        return ("attack", g.get("target"), g.get("name"))
    return (g.get("task"), tuple(g.get("to") or ()), g.get("name"))


def run(ratios, groups=None, on=True, mode="live", after=None, start=100, **kw):
    """Scripted CH1 ratios per tick on a fresh tactician; returns (jobs per tick, logs, tac)."""
    logs = []
    t = tactician(logs)
    SCRIPT.clear()
    out = []
    with setting([(PRO, "ARB5_RIDER_LIVE_ON", on), (PRO, "ARB5_MODE", mode), (CH, "judge", fake_judge),
                  (CH, "CH1_ON", True), (CH, "CH1B_ON", False)]):
        for i, r in enumerate(ratios):
            SCRIPT[start + i] = r
            gs = groups[i] if isinstance(groups, list) else [hunt()]
            out.append(job(tick(t, start + i, gs, after, **kw)))
    return out, logs, t


def changes(jobs):
    return sum(1 for a, b in zip(jobs, jobs[1:]) if a[:2] != b[:2])


def rlines(logs):
    return [x for x in logs if x.startswith("ARB5 rider:")]


print("--- A. switch, family, rule")
check("A1 switch ARB5_RIDER_LIVE_ON default True; family 'rider' live with it, not without; rule registered; "
      "KU1_MODE live (KU1 fix 15.12.: was 'stays shadow')",
      PRO.ARB5_RIDER_LIVE_ON is True and "rider" in PRO._live_fam() and PRO.fam({"rdr": {}, "src": "CS1"}) == "rider"
      and any(n == "ARB5 rider" for n, _f in PRO._RULES) and KU.KU1_MODE == "live", PRO._live_fam())
with setting([(PRO, "ARB5_RIDER_LIVE_ON", False)]):
    off_fam = "rider" not in PRO._live_fam() and PRO.fam({"rdr": {}, "src": "CS1"}) is None
check("A2 switch off: 'rider' not live, a rider record has no family", off_fam)

print("--- B. KU1 decides CH1's hold against the charge it vetoed")
logs = []
t = tactician(logs)
with setting([(CH, "CH1_ON", True), (CH, "CH1B_ON", False)]):
    gs = tick(t, 200, [hunt()])
rec = ((t.__dict__.get("_prop") or {}).get("A1.4") or {}).get("job") or {}
check("B1 real CH1, outnumbered (battle 2 scene): KU1 says hold, A1.4 waits behind A1.3 as today; the resolver saw "
      "both sides (CH1 hold, the hammer charge on E1.5)",
      job(gs)[2] == "CH1 A1.4 waits" and any(x.startswith("ARB5 rider: A1.4 E1.5 ratio ") and "-> hold (CH1" in x
                                              for x in rlines(logs))
      and RDR.summary(t).get("offer") == 1 and RDR.summary(t).get("hold") == 1, (job(gs), rlines(logs), rec))
jobs, logs, t = run([1.34])
check("B2 game seed 01:31:17 (CH1 ratio 1.34, KU1 T 1.30 goal attack): the charge wins, A1.4 keeps the hammer charge "
      "on E1.5 (the writer's own group), CH1's wait is gone",
      jobs[0] == ("attack", "E1.5", "Hammer A1.4") and any("ratio 1.34 T 1.30 goal attack -> charge (hammer" in x
                                                            for x in rlines(logs)), (jobs, rlines(logs)))
jobs, logs, t = run([0.97])
check("B3 game seed 01:29:02 (ratio 0.97): CH1's hold wins", jobs[0][2] == "CH1 A1.4 waits", (jobs, rlines(logs)))
jobs, logs, t = run([1.34], groups=[[hunt(name="F3 gang A1.4")]])
check("B4 the vetoed charge of another writer (F3 gang up) is weighed the same way, its own group runs",
      jobs[0] == ("attack", "E1.5", "F3 gang A1.4") and any("-> charge (F3" in x for x in rlines(logs)),
      (jobs, rlines(logs)))
t2 = tactician([])
t2.board = {"goal": {"army": "hold"}}
with setting([(PRO, "ARB5_MODE", "live"), (CH, "judge", fake_judge), (CH, "CH1_ON", True), (CH, "CH1B_ON", False)]):
    SCRIPT.clear()
    SCRIPT[300] = 1.34
    g_hold = job(tick(t2, 300, [hunt()]))
check("B5 the CMD2 goal moves T: goal hold (T 1.60) keeps CH1's hold at ratio 1.34", g_hold[2] == "CH1 A1.4 waits",
      g_hold)

print("--- C. churn scene: the hammer charges every tick, CH1 flips between go and hold around its own 1.5")
SEQ = [1.34, 1.6, 1.34, 1.45, 1.6, 1.34, 1.38, 1.6, 1.42, 1.34, 1.6, 1.36]
on_jobs, on_logs, t_on = run(SEQ)
off_jobs, off_logs, t_off = run(SEQ, on=False)
check("C1 switch on: one stable winner over 12 ticks (the charge on E1.5 every tick, 0 order changes)",
      all(j[:2] == ("attack", "E1.5") for j in on_jobs) and changes(on_jobs) == 0, on_jobs)
n_wait = sum(1 for j in off_jobs if j[2] == "CH1 A1.4 waits")
check("C2 switch off: today's CH1 holds the charge (ratio 1.34 to 1.45 under its own 1.5 and its 10 s minimum hold): "
      "the rider waits at least 10 of 12 s; on: KU1 (T 1.30) lets it charge",
      n_wait >= 10 and off_jobs[0][2] == "CH1 A1.4 waits", (n_wait, changes(off_jobs), off_jobs))
check("C3 the decision line is said on a change or once per ARB5R_SAY_S, not every tick",
      1 <= len(rlines(on_logs)) <= 3, rlines(on_logs))

print("--- D. commitment (twai_commit.hold_for('F') = 10 s)")
hs = __import__("twai_commit").hold_for("F")
jobs, logs, t = run([1.34] + [0.9] * 12)
first_hold = next((i for i, j in enumerate(jobs) if j[2] == "CH1 A1.4 waits"), None)
check("D1 a charge that won keeps its target while CH1's ratio falls to 0.9 (KU1 no) until its hold time is over, "
      "then CH1's hold wins", hs == 10 and first_hold == hs and all(j[:2] == ("attack", "E1.5") for j in jobs[:hs]),
      (first_hold, jobs))
jobs, logs, t = run([1.6, 1.6, 1.6] + [0.9] * 10)
first_hold = next((i for i, j in enumerate(jobs) if j[2] == "CH1 A1.4 waits"), None)
check("D2 a started charge (CH1 let it go at tick 0, vetoes from tick 3 at 0.9) counts from its start: kept to "
      "tick 9, hold from tick 10", first_hold == 10, (first_hold, jobs))
jobs, logs, t = run([0.9] + [1.46] * 12)
first_charge = next((i for i, j in enumerate(jobs) if j[0] == "attack"), None)
check("D3 a hold that won stays its hold time against a better ratio (1.46), then the charge (over T + KU1_HYST)",
      first_charge == hs and all(j[2] == "CH1 A1.4 waits" for j in jobs[:hs]), (first_charge, jobs))
jobs, logs, t = run([1.34, 0.9], groups=[[hunt("E1.5")], [hunt("E1.6")]])
check("D4 another target ends the commitment: the new clash is weighed at once (0.9 on E1.6: hold)",
      jobs[0][:2] == ("attack", "E1.5") and jobs[1][2] == "CH1 A1.4 waits", jobs)
check("D5 commitment memory: side, target and start", (RDR.committed(t, "A1.4") or {}).get("side") == "hold"
      and RDR.committed(t, "A1.4").get("tid") == "E1.6", RDR.committed(t, "A1.4"))

jobs, logs, t = run([1.34])
r6 = ((t.__dict__.get("_ch1") or {}).get("u") or {}).get("A1.4") or {}
check("D6 a charge that won is fed back to CH1's memory (go on E1.5), so CH1's own minimum hold does not flip it "
      "back next tick", r6.get("st") == "go" and r6.get("key") == ("t", "E1.5"), r6)

t7 = tactician([])
with setting([(PRO, "ARB5_MODE", "live"), (CH, "judge", fake_judge), (CH, "CH1_ON", True), (CH, "CH1B_ON", False)]):
    SCRIPT.clear()
    SCRIPT[500] = 1.34
    st7 = scene(500)
    gs7 = [hunt()]
    CH.apply(t7, st7, gs7, t7.foes(st7))
    fin7 = {"uid": "A1.4", "dim": "job", "src": "CH1", "kind": "final", "order": 0, "t": 500}
    nat7 = [dict(r, order=1) for r in t7._prop["A1.4"]["job"].values()]
    claim7 = {"uid": "A1.4", "dim": "job", "src": "GH2", "cls": "task", "prio": 70, "kind": "claim", "order": 2,
              "t": 500}
    out7 = RDR.rule(t7, "A1.4", "job", [fin7, claim7] + nat7, 500)
r7 = ((t7.__dict__.get("_ch1") or {}).get("u") or {}).get("A1.4") or {}
check("D7 a task 70 claim still in the list after the charge won: the claim may outrank it, so CH1's memory is not "
      "written back (CH1 keeps its hold state)", any(x is claim7 for x in out7) and r7.get("st") == "hold",
      (r7, [x.get("src") for x in out7]))

print("--- E. today's writer keeps the unit")


def esc1(gs):
    for g in gs:
        if "A1.4" in g["units"]:
            g["units"].remove("A1.4")
    gs.append({"name": "ESC1 counter A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.6", "run": True})


def gh2(gs):
    for g in gs:
        if "A1.4" in g["units"]:
            g["units"].remove("A1.4")
    gs.append({"name": "GH2 mass on E1.1", "units": ["A1.4"], "task": "attack", "target": "E1.1", "run": True})


jobs, logs, t = run([1.34], after=esc1)
check("E1 a later writer (ESC1) took the unit after CH1: its group stays, no rider decision",
      jobs[0] == ("attack", "E1.6", "ESC1 counter A1.4") and not rlines(logs), (jobs, rlines(logs)))
jobs, logs, t = run([1.34], after=gh2)
check("E2 a GH2 mass (task 70, its own ratio commit) is never peeled: A1.4 stays in the mass",
      jobs[0] == ("attack", "E1.1", "GH2 mass on E1.1") and not rlines(logs), (jobs, rlines(logs)))
jobs, logs, t = run([1.34], **{"E1.5": {"routing": True}})
check("E3 premise: the charge target routs, the charge is not executed (CH1's wait stays)",
      jobs[0][2] == "CH1 A1.4 waits", (jobs, rlines(logs)))
jobs, logs, t = run([1.34], mode="shadow")
check("E4 ARB5 shadow: the family is live only (shadow equals off): CH1's wait, no record, no line, no memory",
      jobs[0][2] == "CH1 A1.4 waits" and not rlines(logs) and "_arb5r" not in t.__dict__
      and not any(r.get("rdr") for d in (t.__dict__.get("_prop") or {}).values()
                  for r in (d.get("job") or {}).values()), (jobs, rlines(logs)))
brk = {"name": CH.BREAK % "A1.4", "units": ["A1.4"], "task": "move", "to": [0.0, 0.0]}
mv = {"name": "Hammer A1.4", "units": ["A1.4"], "task": "move", "to": [30.0, 250.0]}
t3 = tactician([])
rec3 = {"arb5r": (1.4, None, 5)}
RDR.offer_ch1(t3, scene(5), scene(5)["by_id"]["A1.4"], hunt(), brk, rec3, 5)
RDR.offer_ch1(t3, scene(5), scene(5)["by_id"]["A1.4"], mv, dict(brk, name=CH.WAIT % "A1.4"), rec3, 5)
check("E5 a CH1 break off and a vetoed move ahead are never offered", not (t3.__dict__.get("_prop") or {}).get("A1.4"),
      t3.__dict__.get("_prop"))
bad = RDR.rule(t3, "A1.4", "job", [{"src": "x"}, {"rdr": 3, "t": 5}], 5)
check("E6 the rule never raises on broken records and drops them", bad == [{"src": "x"}], bad)

print("--- F. switch off: exactly the last writer")
SEQ2 = [1.34, 0.9, 1.6]
jobs_off, logs_off, t_off = run(SEQ2, on=False)
prop_off = t_off.__dict__.get("_prop") or {}
ch1_rec = ((t_off.__dict__.get("_ch1") or {}).get("u") or {}).get("A1.4") or {}
check("F1 off: CH1's groups as today (wait three times: its 10 s hold), no rider record, no arb5r note in CH1's memory, no "
      "'ARB5 rider' line, no tac._arb5r",
      [j[2] for j in jobs_off] == ["CH1 A1.4 waits"] * 3
      and not any(r.get("rdr") for d in prop_off.values() for r in (d.get("job") or {}).values())
      and "arb5r" not in ch1_rec and not rlines(logs_off) and "_arb5r" not in t_off.__dict__,
      (jobs_off, prop_off, ch1_rec))
logs = []
t = tactician(logs)
with setting([(PRO, "ARB5_RIDER_LIVE_ON", False), (CH, "CH1_ON", True), (CH, "CH1B_ON", False)]):
    st = scene(400)
    gs_a = copy.deepcopy([hunt()])
    CH.apply(t, st, gs_a, t.foes(st))
    gs_b = copy.deepcopy(gs_a)
    PRO.resolve(t, st, gs_b, t.foes(st))
check("F2 off, real CH1 and resolver slot: the resolver leaves CH1's final groups unchanged", gs_a == gs_b,
      (gs_a, gs_b))

print("RESULT arb5_rider: %s (%d checks)" % ("OK" if not fails else "%d FAILED" % len(fails), N[0]))
raise SystemExit(len(fails))
