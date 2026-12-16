"""test_twai_lr1_replan_1512.py - LR1 fix 15.12.: level easy answers the events that ask Claude in every battle kind
(twai_localevent): village attack -> twai_vilfill.replan (latched per event, one per REPLAN_GAP_S, after the go only a
big event), village defence, siege, ambush: one "has no local re-plan yet" line; plain field battles stay with LR1.
Levels normal and hard: Claude's plan always overrides (a village mass plan is made again once per plan number).
A real Commander in the Consentia village battle (testdata/vil2d_deployments.json), the village map is not loaded: the
mass plan state (s["aplan"]) is seeded by the test, so the checks run without the map dump.
Start: python twai_dev\\tests\\test_twai_lr1_replan_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import json
import os
import shutil
import tempfile
import types

import twai_battlefield as BF
import twai_general2 as G2
import twai_localevent as LE
import twai_localplan as LP
import twai_lrkinds as LK
import twai_paths as P
import twai_quickask as QA
import twai_tactics as T
import twai_village as V
import twai_vilrecheck as VR
import twai_vilreplan as VRP

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (LE.LR1_EVENT_ON, LK.LR1_KINDS_ON, QA.QUICKASK_ON, BF.FIELD_CHECK_ON, VR.VIL2I_ON, V.VIL2D_ON, V.VIL2E_ON, V.VIL2D_RESUME,
            V.VIL1B_FILE)
TMP = tempfile.mkdtemp(prefix="twai_lr1e_")
QA.QUICKASK_ON = False          # no real quick claude process in a test
BF.FIELD_CHECK_ON = False       # the village stays a village
VR.VIL2I_ON = False
V.VIL2D_ON = V.VIL2E_ON = False   # no save read
V.VIL2D_RESUME = os.path.join(TMP, "resume")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))
CONS = "20261206_185149_consentia"
VILLAGE = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified", "text": "VILLAGE TEST"}
PLAN = {"intent": "Claude holds", "posture": "defend", "keep_plan": False}
LATE = "Own reinforcements: A1.11-A1.14 (4 units) arrived near (950, 391), 120 m from the main army"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def scene(tick, extra=0):
    us = []
    for r in DATA[CONS]["units"]:
        us.append({"id": r[0], "side": r[0][0], "type": r[1], "kind": r[2], "x": float(r[4]), "z": float(r[5]),
                   "bearing": 90.0 if r[0][0] == "A" else 270.0, "men": r[3], "routing": False, "moving": False,
                   "visible": True, "ammo": None, "general": r[0] == "A1.1", "width": 30.0, "hidden": False,
                   "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
                   "ability": None})
    base = next(u for u in us if u["id"] == "A1.3")
    for k in range(extra):   # own reinforcements A1.11 ...
        us.append(dict(base, id="A1.%d" % (11 + k), x=base["x"] - 300.0, z=base["z"] + 20.0 * k))
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


class Fake(object):
    model, exe, usage, tokens = "opus", None, None, None

    def __init__(self, answer=None):
        self.answer, self.err, self.asked = dict(answer or PLAN), None, []

    def start(self):
        pass

    def stop(self):
        pass

    def restart(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        return json.loads(json.dumps(self.answer)), self.err


def seed(c):
    """A mass plan as _attack_plan keeps it (the village map is not loaded in this test)."""
    s = V.state(c.tac)
    s["aplan"] = {"gaps": ["g1"], "near": ["g1"], "want": {"g1": ["A1.2", "A1.3"]}, "big": False}
    return s


def commander(level, backend=None, battle=VILLAGE):
    lg = []
    be = backend if backend is not None else Fake()
    c = G2.Commander(be, DB, TMP, lg.append, G2.NullDiag(), None, os.path.join(TMP, "plans_%s_%d.txt" % (level, N[0])))
    c.level = level
    c.setup_done = True
    c.tac.battle = dict(battle)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    s = V.state(c.tac)
    s["tries"], s["load"] = 1, {"model": None, "text": "test", "n": 0, "sure": None}
    return c, be, lg


def run(c, k0, k1, extra=0):
    outs = []
    for k in range(k0, k1 + 1):
        outs.append(c.tick(scene(k, extra if k >= k0 + 1 else 0)) or [])
        if c.pending:
            c.pending[0].join(5)
    return outs


def lr(lg, text=""):
    return [x for x in lg if x.startswith("LR1 fix:") and text in x]


def records(c):
    try:
        return [json.loads(x) for x in open(c.plan_log, encoding="utf-8") if x.strip()]
    except OSError:
        return []


try:
    # ------------------------------------------------------------ A. switch, hooks, constants
    tick_src, col_src = inspect.getsource(G2.Commander.tick), inspect.getsource(G2.Commander.collect)
    check("hooks: twai_localplan.step (no plain field battle), Commander.collect after set_plan; tick order unchanged "
          "(VIL2h pin: RT.observe < VRP.step < want_claude( < LP.step)",
          "twai_localevent" in inspect.getsource(LP.step) and col_src.index("set_plan") < col_src.index("LE.claude_plan(")
          and tick_src.index("RT.observe(") < tick_src.index("VRP.step(") < tick_src.index("self.tac.want_claude(")
          < tick_src.index("LP.step(self, st)"))
    check("switch on by default, constants: gap 30 s, big 4 units, window 60 s",
          DEFAULTS[0] is True and (LE.REPLAN_GAP_S, LE.BIG_UNITS, LE.BIG_WINDOW_S) == (30.0, 4, 60.0))

    # ------------------------------------------------------------ B. classify
    s0 = {"foe": [], "own": [], "done": set()}
    check("classify: own reinforcements of 4 units are big, 2 units are not, a new army is big; a timed review and "
          "the battle start are no events",
          LE.classify("Review of the objectives after 240 s", 100, s0) is None
          and LE.classify("Battle start", 100, s0) is None
          and LE.classify(LATE, 100, dict(s0, own=[]))[1] is True
          and LE.classify("Own reinforcements: A1.11-A1.12 (2 units) arrived near (1, 2)", 100, dict(s0, own=[]))[1] is False
          and LE.classify("Own reinforcements: A2.1 (1 unit, new army A2) arrived near (1, 2)", 100, dict(s0, own=[]))[1] is True)
    sf = {"foe": [], "own": [], "done": set()}
    a = LE.classify("Enemy reinforcements or new units: E1.12, E1.13", 100, sf)
    b = LE.classify("Enemy reinforcements or new units: E1.14, E1.15", 130, sf)
    c3 = LE.classify("Enemy reinforcements or new units: E1.16", 300, sf)
    check("classify: his units add up within 60 s to a relief army (4), later ones start again",
          a[1] is False and b[1] is True and c3[1] is False, (a[1], b[1], c3[1]))
    check("classify: own general lost is big, two first line units and battle state are small",
          LE.classify("own general routed or fallen", 1, s0)[1] is True
          and LE.classify("General A1.1 withdraws from the battlefield (alone, E1.2 catches him)", 1, s0)[1] is True
          and LE.classify("two units of the first line routed or destroyed", 1, s0)[1] is False
          and LE.classify("Battle state change: x", 1, s0)[1] is False)

    # ------------------------------------------------------------ C. easy, village attacker, full step
    c, be, lg = commander("easy", backend=G2.NoBackend())
    run(c, 1, 14)
    s = seed(c)
    check("easy village: LP1 finished without a plan (no map), tac.last_ask stays None (nothing was asked), no error line",
          c.__dict__["_lp1"]["done"] and not c.__dict__["_lp1"].get("set") and c.tac.last_ask is None
          and not [x for x in lg if "error" in x.lower()], [x for x in lg if "error" in x.lower()])
    # four own units arrive: twai_late asks, the local planner answers (the village plan text needs the map: a stub)
    old_lp = V.local_plan
    V.local_plan = lambda tac, st: {"intent": "Local plan (village, VIL1): attack by mass", "posture": "attack"}
    try:
        run(c, 15, 40, extra=4)
        late = [x for x in lg if x.startswith("LATE1: Claude asked")]
        rp = lr(lg, "village re-plan")
        check("easy village: LATE1 event -> one 'LR1 fix: village re-plan' line (big, before the go)",
              len(late) == 1 and len(rp) == 1 and "big event" in rp[0] and "Own reinforcements" in rp[0], (late, rp))
        check("easy village: the mass plan was dropped (VIL4d line), the reason is consumed, nothing is asked",
              s["aplan"] is None and any("VIL4d: the mass plan is made again" in x for x in lg)
              and not c.tac.ask_reasons and not getattr(c.backend, "asked", None), (s["aplan"], c.tac.ask_reasons))
        rec = [r for r in records(c) if r.get("source") == "local" and any("einforcements" in w for w in r["why"])]
        check("easy village: a fresh plans log record, source local, why names the event; the plan text is the new one",
              len(rec) == 1 and rec[0]["plan"] >= 1 and rec[0]["answer"]["intent"].endswith("by mass")
              and c.tac.plan["intent"].endswith("by mass"), records(c))
        # the same event again (the text LATE1 asked with): no second re-plan
        seed(c)
        c.tac.ask(late[0].split("Claude asked: ", 1)[1])
        run(c, 41, 60)
        check("easy village: the same event again -> no second re-plan (latched per event), plan stays",
              len(lr(lg, "village re-plan")) == 1 and s["aplan"] is not None, lr(lg))
        # another event inside the 30 s gap waits, then goes
        last = c.__dict__["_lr1e"]["last"] = 60   # a re-plan just now
        seed(c)
        c.tac.ask("Enemy reinforcements or new units: E1.30, E1.31, E1.32, E1.33")
        run(c, 61, 62)
        inside = 62 - last < LE.REPLAN_GAP_S
        check("easy village: an event inside the 30 s gap waits (no re-plan yet, pending)",
              inside and c.__dict__["_lr1e"]["pend"] and len(lr(lg, "village re-plan")) == 1 and s["aplan"] is not None,
              (last, inside, c.__dict__["_lr1e"]["pend"]))
        run(c, 63, last + 40)
        rp = lr(lg, "village re-plan")
        check("easy village: after the gap the waiting event makes one re-plan (his relief army, big)",
              len(rp) == 2 and "Enemy reinforcements" in rp[1] and "big" in rp[1] and s["aplan"] is None
              and not c.__dict__["_lr1e"]["pend"], rp)
    finally:
        V.local_plan = old_lp

    # ------------------------------------------------------------ D. after the go
    c, be, lg = commander("easy", backend=G2.NoBackend())
    run(c, 1, 14)
    s = seed(c)
    s["go"] = True
    c.tac.ask("two units of the first line routed or destroyed")
    run(c, 15, 30)
    small_kept = s["aplan"] is not None and len(lr(lg, "village mass plan stays")) == 1 \
        and "no big event" in lr(lg, "village mass plan stays")[0]
    c.tac.ask("own general routed or fallen")
    run(c, 31, 50)
    check("after the go a small event does not re-plan (one log line says so), a big one (own general lost) does",
          small_kept and s["aplan"] is None and len(lr(lg, "village re-plan")) == 1
          and "big event" in lr(lg, "village re-plan")[0], lr(lg))

    # ------------------------------------------------------------ E. the plan text follows a mode change
    c, be, lg = commander("easy", backend=G2.NoBackend())
    run(c, 1, 14)
    vs = V.state(c.tac)
    old_lp = V.local_plan
    V.local_plan = lambda tac, st: {"intent": "Local plan (village, VIL1): attack by attrition", "posture": "attack"}
    try:
        vs["amode"] = "mass"
        run(c, 15, 16)
        vs["amode"] = "attrition"
        run(c, 17, 18)
    finally:
        V.local_plan = old_lp
    check("a VIL4d mode change rewrites the plan intent and writes a plans log record",
          len(lr(lg, "attack mode attrition now (was mass)")) == 1
          and c.tac.plan["intent"] == "Local plan (village, VIL1): attack by attrition"
          and any("VIL4d attack mode now attrition" in " ".join(r["why"]) for r in records(c)), lr(lg))

    # ------------------------------------------------------------ F. other battle kinds
    # Scene reason (LR1 fix 15.12. b): section F tests the log-only fallback of the kinds ("has no local re-plan yet").
    # With LR1_KINDS_ON the kinds re-plan (test_twai_lr1_kinds_1512.py), so the switch is pinned off here.
    LK.LR1_KINDS_ON = False
    c, be, lg = commander("easy", backend=G2.NoBackend(), battle=dict(VILLAGE, ai="defender"))
    run(c, 1, 14)
    seed(c)
    c.tac.ask(LATE)
    run(c, 15, 30)
    check("village defender: log 'has no local re-plan yet', no re-plan, plan untouched",
          len(lr(lg, "village defence has no local re-plan yet")) == 1 and not lr(lg, "village re-plan")
          and V.state(c.tac)["aplan"] is not None, lr(lg))
    bad = []
    for label, battle, word in (("ambush", {"kind": "field", "ai": "attacker", "battle_type": "land_ambush"}, "ambush"),
                                ("river", {"kind": "field", "ai": "attacker", "battle_type": "river_crossing_battle"}, "river"),
                                ("siege", {"kind": "siege", "ai": "attacker", "battle_type": "settlement_standard"}, "siege")):
        c, be, lg = commander("easy", backend=G2.NoBackend(), battle=battle)
        run(c, 1, 14)
        c.tac.ask(LATE)
        run(c, 15, 30)
        c.tac.ask("Own reinforcements: A1.15-A1.18 (4 units) arrived near (5, 5)")
        run(c, 31, 50)
        ln = lr(lg, "has no local re-plan yet")
        if not (len(ln) == 1 and ln[0].startswith("LR1 fix: " + word) and "Own reinforcements" in ln[0]
                and not c.tac.ask_reasons and (word != "siege" or "LATE1s" in ln[0])):
            bad.append((label, ln))
    check("ambush, river, siege: one 'LR1 fix: <kind> has no local re-plan yet: <reason>' line each, latched per kind "
          "and event prefix, the siege line names LATE1s, the reasons are consumed", not bad, bad)

    LK.LR1_KINDS_ON = True

    # ------------------------------------------------------------ G. plain field battle stays with LR1
    c, be, lg = commander("easy", backend=G2.NoBackend(),
                          battle={"kind": "field", "ai": "attacker", "battle_type": "land_normal", "text": "FIELD"})
    run(c, 1, 14)
    c.tac.ask(LATE)
    run(c, 15, 40)
    check("plain field battle: no 'LR1 fix' line, LR1 (twai_localreview) answers the reason",
          not lr(lg) and not c.tac.ask_reasons and ("_lr1e" not in c.__dict__ or not c.__dict__["_lr1e"]["said"]), lr(lg))

    # ------------------------------------------------------------ H. switch off
    LE.LR1_EVENT_ON = False
    c, be, lg = commander("easy", backend=G2.NoBackend())
    run(c, 1, 14)
    s = seed(c)
    run(c, 15, 40, extra=4)
    check("switch off: no re-plan, no 'LR1 fix' line, no module state, the plan stays (as before)",
          not lr(lg) and "_lr1e" not in c.__dict__ and s["aplan"] is not None, lr(lg))
    LE.LR1_EVENT_ON = True

    # ------------------------------------------------------------ I. Claude plan overrides (levels normal and hard)
    c, be, lg = commander("normal")
    s = seed(c)
    run(c, 1, 12)
    check("normal: the start plan of Claude arrives, overrides the local plan, the mass plan is made again once",
          (c.tac.plan or {}).get("intent") == "Claude holds" and s["aplan"] is None
          and len(lr(lg, "Claude plan 1 overrides")) == 1,
          ((c.tac.plan or {}).get("intent", ""), lr(lg)))
    check("normal: no local event answer (no 'village re-plan' line, no replan from LR1 fix events)",
          not lr(lg, "village re-plan") and not lr(lg, "has no local"), lr(lg))
    t1 = c.__dict__["_lr1e"]["last"]
    seed(c)
    c.plans += 1
    ok1 = LE.claude_plan(c, scene(t1 + 18), {"intent": "x", "keep_plan": True, "directives": [{"unit": "A1.2"}]})
    ok2 = LE.claude_plan(c, scene(t1 + 20), {"intent": "x", "keep_plan": False})
    check("normal: a review (plan stays, even with directives) does not re-deal; a new plan inside the 30 s gap does not "
          "either (directives win by themselves, no flip-flop)",
          ok1 is False and ok2 is False and V.state(c.tac)["aplan"] is not None, (ok1, ok2, t1))
    ok3 = LE.claude_plan(c, scene(t1 + 40), {"intent": "x", "keep_plan": False})
    seed(c)
    ok4 = LE.claude_plan(c, scene(t1 + 90), {"intent": "x", "keep_plan": False})
    check("normal: a new plan after the gap makes the village plan again, the same plan number only once",
          ok3 is True and ok4 is False and V.state(c.tac)["aplan"] is not None, (ok3, ok4))
    c.plans += 1
    s["go"] = True
    ok5 = LE.claude_plan(c, scene(t1 + 130), {"intent": "x", "keep_plan": False})
    check("normal: Claude's plan after the go overrides too (after_go): the mass plan is dropped",
          ok5 is True and V.state(c.tac)["aplan"] is None, ok5)
    cf, bf, lgf = commander("hard", battle={"kind": "field", "ai": "attacker", "battle_type": "land_normal", "text": "F"})
    fld = LE.claude_plan(cf, scene(1), dict(PLAN))
    LE.LR1_EVENT_ON = False
    c.plans += 1
    seed(c)
    check("claude_plan: a field battle is not touched, switch off: no re-plan",
          LE.claude_plan(c, scene(240), dict(PLAN)) is False and V.state(c.tac)["aplan"] is not None
          and fld is False)
    LE.LR1_EVENT_ON = True

    # ------------------------------------------------------------ J. error guards
    class Broken(object):
        level = "easy"
        tac = types.SimpleNamespace(battle=dict(VILLAGE), siege_def=lambda: False, siege_att=lambda: False, _vil1="no")

        def __init__(self):
            self.lines = []
            self.plans = 1

        def log(self, x):
            self.lines.append(x)
    b = Broken()
    r1 = LE.step(b, scene(3))
    r2 = LE.step(b, scene(4))
    check("error guard: a broken commander logs 'LR1 fix: error' once, never raises; claude_plan returns False",
          r1 is False and r2 is False and len(b.lines) == 1 and "error" in b.lines[0]
          and LE.claude_plan(b, scene(5), dict(PLAN)) is False, b.lines)
finally:
    (LE.LR1_EVENT_ON, LK.LR1_KINDS_ON, QA.QUICKASK_ON, BF.FIELD_CHECK_ON, VR.VIL2I_ON, V.VIL2D_ON, V.VIL2E_ON, V.VIL2D_RESUME,
     V.VIL1B_FILE) = DEFAULTS
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
