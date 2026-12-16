"""test_twai_lr1_kinds_1512.py - LR1 fix 15.12. b: level easy re-plans the battle kinds that only logged before
(twai_localevent decides when, twai_lrkinds what): village defence (holder plan dealt anew, holders in melee stay),
ambush, fort, river (the kind's plan maker again), siege attack (assault sector before the assault only), siege defence
(idle reserve dealt anew). One event -> one re-plan line and one plans log record; the same event again -> none; the 30 s
gap; a running assault is not interrupted; switch off -> the old log line only; Claude plans (levels normal and hard);
full-step guards. A real Commander in the Consentia village data (testdata/vil2d_deployments.json); the village map and
the plan makers that need a map are stubbed (the stubs are named in each section).
Start: python twai_dev\\tests\\test_twai_lr1_kinds_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile
import types

import twai_ambush2 as AM
import twai_battlefield as BF
import twai_fort as FT
import twai_general2 as G2
import twai_localevent as LE
import twai_lrkinds as LK
import twai_paths as P
import twai_quickask as QA
import twai_river as RV
import twai_siege as SG
import twai_tactics as T
import twai_village as V
import twai_vilrecheck as VR

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (LE.LR1_EVENT_ON, LK.LR1_KINDS_ON, QA.QUICKASK_ON, BF.FIELD_CHECK_ON, VR.VIL2I_ON, V.VIL2D_ON, V.VIL2E_ON,
            V.VIL2D_RESUME, V.VIL1B_FILE, AM.local_plan, FT.local_plan, RV.local_plan)
TMP = tempfile.mkdtemp(prefix="twai_lr1k_")
QA.QUICKASK_ON = False          # no real quick claude process in a test
BF.FIELD_CHECK_ON = False       # the village stays a village
VR.VIL2I_ON = False
V.VIL2D_ON = V.VIL2E_ON = False   # no save read
V.VIL2D_RESUME = os.path.join(TMP, "resume")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))
CONS = "20261206_185149_consentia"
VILL_DEF = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified", "text": "VILLAGE TEST"}
BIG = "Own reinforcements: A1.11-A1.14 (4 units) arrived near (950, 391), 120 m from the main army"
BIG2 = "Enemy reinforcements or new units: E1.30, E1.31, E1.32, E1.33"
SMALL = "two units of the first line lost: A1.2, A1.3"
fails = []
N = [0]
FILES = iter(range(1, 1000))


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def scene(tick, extra=0, tweak=None):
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
    if tweak:
        tweak(us)
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def foe_at(uid, near):
    """tweak: enemy unit E1.1 stands next to own unit uid (it is in melee)."""
    def f(us):
        a = next(u for u in us if u["id"] == uid)
        e = next(u for u in us if u["id"] == "E1.1")
        e["x"], e["z"] = a["x"] + 12.0, a["z"]
    return f


def lone(uid, far):
    """tweak: an enemy next to own unit uid, own unit far far away from every enemy (it is idle)."""
    near = foe_at(uid, 12)

    def f(us):
        near(us)
        a = next(u for u in us if u["id"] == far)
        a["x"], a["z"] = a["x"] - 900.0, a["z"] + 900.0
    return f


def commander(battle, level="easy"):
    lg = []
    c = G2.Commander(G2.NoBackend(), DB, TMP, lg.append, G2.NullDiag(), None, os.path.join(TMP, "plans_%d.txt" % next(FILES)))
    c.level = level
    c.setup_done = True
    c.tac.battle = dict(battle)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    s = V.state(c.tac)
    s["tries"], s["load"] = 1, {"model": None, "text": "test", "n": 0, "sure": None}
    return c, lg


def run(c, k0, k1, extra=0):
    for k in range(k0, k1 + 1):
        c.tick(scene(k, extra if k >= k0 + 1 else 0))
        if c.pending:
            c.pending[0].join(5)


def fire(c, t, reason, extra=0, tweak=None):
    """The event reaches the tactician's ask list, the hook of twai_localplan.step runs once."""
    c.tac.ask(reason)
    return LE.step(c, scene(t, extra, tweak))


def lr(lg, text=""):
    return [x for x in lg if x.startswith("LR1 fix:") and text in x]


def records(c, kind=None):
    try:
        rs = [json.loads(x) for x in open(c.plan_log, encoding="utf-8") if x.strip()]
    except OSError:
        return []
    return [r for r in rs if r.get("source") == "local" and not r["why"][0].startswith("Battle start")   # LP1's start plan
            and (kind is None or r["situation"].get("kind") == kind)]


class Model(object):
    """A village model with three gaps: the holder plan needs only gaps, plaza and ring (no map dump)."""
    plaza, ring_r = (-300.0, 0.0), 80.0
    gaps = [{"name": "North gap", "pt": (-300.0, 80.0), "out": (0.0, 1.0), "width": 40.0},
            {"name": "East gap", "pt": (-220.0, 0.0), "out": (1.0, 0.0), "width": 40.0},
            {"name": "South gap", "pt": (-300.0, -80.0), "out": (0.0, -1.0), "width": 40.0}]


def stub_maker(tag):
    n = [0]

    def f(tac, st):
        n[0] += 1
        return {"intent": "Local plan (%s, stub %d)" % (tag, n[0]), "keep_plan": False, "posture": "defend",
                "anchor": [100.0 * n[0], 50.0], "face": [200.0 * n[0], 90.0], "min_reserve": 0}
    return f


try:
    # ------------------------------------------------------------ A. switch, words
    t = types.SimpleNamespace
    words = {k: LK.word_of(t(battle={"ai": ai}), k) for k, ai in (("village", "defender"), ("fort", "attacker"),
             ("ambush", "attacker"), ("river", "attacker"), ("siege (x)", "attacker"), ("siege", "defender"),
             ("sally", "defender"), ("settlement (x)", "defender"))}
    check("switches on; word_of: village defence, fort, ambush, river, siege attack and defence; sally and settlement "
          "have no entry",
          LK.LR1_KINDS_ON and LE.LR1_EVENT_ON and "siege defence" in LK.WORDS and words == {"village": "village defence", "fort": "fort", "ambush": "ambush", "river": "river",
                    "siege (x)": "siege attack", "siege": "siege defence", "sally": None, "settlement (x)": None}, words)

    # ------------------------------------------------------------ B. village defence (stub: model with three gaps)
    c, lg = commander(VILL_DEF)
    run(c, 1, 14)
    s = V.state(c.tac)
    s["model"] = Model()
    s["hplan"] = {"ranked": ["North gap", "East gap", "South gap"], "lost": set(),
                  "plan": {"North gap": ["A1.2"], "East gap": ["A1.3"], "South gap": ["A1.6"]}}
    c.tac.ask_reasons = []
    ok = fire(c, 20, BIG, extra=4, tweak=foe_at("A1.2", 12))   # A1.2 holds the North gap in melee
    hp = s["hplan"]
    new = {u for v in hp["plan"].values() for u in v}
    rl = lr(lg, "village defence re-plan")
    check("village defence: a big event (4 new units) deals the holder plan anew: one 're-plan' line, the new units hold",
          ok and len(rl) == 1 and "big event" in rl[0] and {"A1.11", "A1.12"} & new, (ok, rl, hp))
    check("village defence: the holder in melee (A1.2) stays at its gap", "A1.2" in hp["plan"]["North gap"], hp["plan"])
    rec = records(c, "village defence")
    check("village defence: one plans log record, source local, why names the event, answer has an intent",
          len(rec) == 1 and "Own reinforcements" in rec[0]["why"][0] and rec[0]["answer"].get("intent"), records(c))
    before = json.dumps(hp, default=sorted)
    ok = fire(c, 40, BIG, extra=4)
    s["hplan"]["plan"]["East gap"] = []   # the plan lost its East holder: the next re-plan has something to deal
    ok2 = fire(c, 49, BIG2, extra=4)
    check("village defence: the same event again -> no second re-plan (latched, plan unchanged); another event inside the "
          "30 s gap waits (pending)",
          not ok and json.dumps({k: v for k, v in s["hplan"]["plan"].items() if k != "East gap"}, default=sorted)
          == json.dumps({k: v for k, v in hp["plan"].items() if k != "East gap"}, default=sorted)
          and not ok2 and c.__dict__["_lr1e"]["pend"] and len(lr(lg, "village defence re-plan")) == 1,
          (c.__dict__["_lr1e"]["pend"], lr(lg)))
    ok = fire(c, 60, SMALL, extra=4)
    check("village defence: after the gap the waiting events make one more re-plan, the East gap has a holder again",
          ok and len(lr(lg, "village defence re-plan")) == 2 and s["hplan"]["plan"]["East gap"], lr(lg))
    c, lg = commander(VILL_DEF)
    run(c, 1, 14)
    s = V.state(c.tac)
    check("village defence: no holder plan yet -> 'plan stays (no holder plan yet ...)' line, no record",
          not fire(c, 20, BIG, extra=4) and len(lr(lg, "village defence plan stays (no holder plan yet")) == 1
          and not records(c), lr(lg))

    # ------------------------------------------------------------ C. ambush (stub: the maker needs no column)
    AM.local_plan = stub_maker("ambush")
    c, lg = commander({"kind": "ambush", "ai": "defender", "battle_type": "land_ambush"})
    run(c, 1, 14)
    check("ambush: the start plan came from the maker (LP1 hook), the plan is the stub's",
          (c.tac.plan or {}).get("intent", "").startswith("Local plan (ambush, stub"), (c.tac.plan or {}).get("intent"))
    c.tac.phase = "advance"
    old_anchor = c.tac.anchor
    ok = fire(c, 20, BIG, extra=4)
    check("ambush: a big event before the melee -> full re-plan (set_plan): new plan text and anchor, one line, one record",
          ok and len(lr(lg, "ambush re-plan")) == 1 and "full plan" in lr(lg)[0] and c.tac.anchor != old_anchor
          and len(records(c, "ambush")) == 1 and "stub" in c.tac.plan["intent"], (lr(lg), c.tac.anchor))
    c.tac.phase = "engage"
    anchor = c.tac.anchor
    ok = fire(c, 60, SMALL, extra=4)
    check("ambush: a small event in the melee -> plan stays ('only a big event re-plans'), anchor and text unchanged",
          not ok and lr(lg, "ambush plan stays (the melee runs") and c.tac.anchor == anchor, lr(lg))
    old_text, old_face = c.tac.plan["intent"], tuple(c.tac.face)
    ok = fire(c, 100, BIG2, extra=4)
    check("ambush: a big event in the melee -> light re-plan: text and face renewed, anchor and roles stay",
          ok and c.tac.anchor == anchor and c.tac.plan["intent"] != old_text and tuple(c.tac.face) != old_face
          and "melee" in lr(lg)[-1] and len(records(c, "ambush")) == 2, lr(lg))

    # ------------------------------------------------------------ D. fort (stub: the fort planner needs the fort map)
    AM.local_plan = DEFAULTS[9]
    FT.local_plan = stub_maker("fort")
    c, lg = commander({"kind": "field", "ai": "attacker", "battle_type": "land_normal", "fort": "attacker"})
    run(c, 1, 14)
    fs = FT.state(c.tac)
    fs["aplan"] = {"gaps": ["g1"], "near": ["g1"], "want": {"g1": ["A1.2"]}, "big": False}
    c.tac.phase = "advance"
    ok = fire(c, 20, BIG, extra=4)
    check("fort attack: a big event drops the mass plan of the fort state AND makes the plan again (one line, one record)",
          ok and fs["aplan"] is None and any("VIL4d: the mass plan is made again" in x for x in lg)
          and len(lr(lg, "fort re-plan")) == 1 and len(records(c, "fort")) == 1, lr(lg))
    c, lg = commander({"kind": "field", "ai": "defender", "battle_type": "land_normal", "fort": "defender"})
    run(c, 1, 14)
    c.tac.phase = "advance"
    ok = fire(c, 20, BIG, extra=4)
    check("fort defence: no fort map for the holder plan, the plan maker answers: re-plan, the line names the plan",
          ok and len(lr(lg, "fort re-plan")) == 1 and "full plan" in lr(lg)[0], lr(lg))

    # ------------------------------------------------------------ E. river (stub: the river planner needs crossings)
    FT.local_plan = DEFAULTS[10]
    RV.local_plan = stub_maker("river")
    c, lg = commander({"kind": "field", "ai": "attacker", "battle_type": "river_crossing_battle"})
    run(c, 1, 14)
    c.tac.phase = "advance"
    ok = fire(c, 20, BIG, extra=4)
    check("river: a big event -> the plan maker again, one line, one plans log record",
          ok and len(lr(lg, "river re-plan")) == 1 and len(records(c, "river")) == 1, lr(lg))

    RV.local_plan = DEFAULTS[11]

    # ------------------------------------------------------------ F. siege attack
    SIEGE_ATT = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_standard"}
    c, lg = commander(SIEGE_ATT)
    run(c, 1, 14)
    sa = c.tac.siege_attack = SG.SiegeAttack(c.tac)
    gate_n, gate_e = {"name": "North gate", "pos": (0.0, 0.0)}, {"name": "East gate", "pos": (50.0, 0.0)}
    sa.sector = {"gate": gate_n, "cover": 0, "docks": [], "stage": (0.0, -80.0), "army": (0.0, -200.0)}
    sa.choose_sector = lambda st: {"gate": gate_e, "cover": 0, "docks": [({"k": 1, "pos": (1, 1)}, 0)], "stage": (60.0, -80.0),
                                   "army": (0.0, -200.0)}
    sa.set_phase("approach", 10, "test")
    ok = fire(c, 20, BIG, extra=4)
    check("siege attack: before the assault (phase approach) a big event chooses the sector again: one line, one record",
          ok and sa.sector["gate"] is gate_e and len(lr(lg, "siege attack re-plan")) == 1
          and len(records(c, "siege attack")) == 1, lr(lg))
    sa.sector = {"gate": gate_n, "cover": 0, "docks": [], "stage": (0.0, -80.0), "army": (0.0, -200.0)}
    sa.phase = "assault"
    sa.jobs = {"A1.4": {"job": "tower", "k": 1}}
    sa.docked = {1: {"pos": (1, 1)}}
    ok = fire(c, 60, BIG2, extra=4)
    check("siege attack: from the assault on (a tower is docked, jobs run) nothing is interrupted: plan stays, no record",
          not ok and sa.sector["gate"] is gate_n and sa.jobs and sa.docked and len(records(c, "siege attack")) == 1
          and lr(lg, "siege attack plan stays (assault running"), lr(lg))
    c, lg = commander(SIEGE_ATT)
    run(c, 1, 14)
    ok = fire(c, 20, BIG, extra=4)
    check("siege attack: no assault plan yet -> 'plan stays (no assault plan yet ...)', no record",
          not ok and lr(lg, "siege attack plan stays (no assault plan yet") and not records(c), lr(lg))

    # ------------------------------------------------------------ G. siege defence
    c, lg = commander({"kind": "siege", "ai": "defender", "battle_type": "settlement_standard"})
    run(c, 1, 14)
    c.tac.res_sector = {"A1.2": 1, "A1.6": 2}
    ok = fire(c, 20, BIG, extra=4, tweak=lone("A1.6", "A1.2"))   # A1.6 has an enemy at 12 m: it fights, it keeps its sector
    check("siege defence: the idle reserve (A1.2) is dealt anew (sector dropped), the unit with an enemy near (A1.6) keeps it",
          ok and c.tac.res_sector == {"A1.6": 2} and len(lr(lg, "siege defence re-plan")) == 1
          and len(records(c, "siege defence")) == 1, (c.tac.res_sector, lr(lg)))
    c.tac.res_sector = {"A1.6": 2}
    ok = fire(c, 70, BIG2, extra=4, tweak=lone("A1.6", "A1.2"))
    check("siege defence: every reserve unit has an enemy near -> 'plan stays (... none is idle)', sector kept",
          not ok and c.tac.res_sector == {"A1.6": 2} and lr(lg, "siege defence plan stays"), lr(lg))

    # ------------------------------------------------------------ H. switch off: the old log line only
    LK.LR1_KINDS_ON = False
    c, lg = commander(VILL_DEF)
    run(c, 1, 14)
    s = V.state(c.tac)
    s["model"] = Model()
    s["hplan"] = {"ranked": ["North gap"], "lost": set(), "plan": {"North gap": ["A1.2"]}}
    ok = fire(c, 20, BIG, extra=4)
    c2, lg2 = commander({"kind": "ambush", "ai": "defender", "battle_type": "land_ambush"})
    run(c2, 1, 14)
    anchor2 = c2.tac.anchor
    fire(c2, 20, BIG, extra=4)
    check("switch off (LR1_KINDS_ON): village defence and ambush only log 'has no local re-plan yet', plans stay, no record",
          not ok and s["hplan"]["plan"] == {"North gap": ["A1.2"]} and c2.tac.anchor == anchor2
          and len(lr(lg, "village defence has no local re-plan yet")) == 1
          and len(lr(lg2, "ambush has no local re-plan yet")) == 1 and not records(c) and not lr(lg, "re-plan (")
          and not records(c2), (lr(lg), lr(lg2)))
    LK.LR1_KINDS_ON = True

    # ------------------------------------------------------------ I. Claude plan (levels normal and hard)
    def claude_case(battle, level="normal"):
        cc, ll = commander(battle, level)
        run(cc, 1, 12)
        return cc, ll
    c, lg = claude_case({"kind": "field", "ai": "defender", "battle_type": "land_normal", "fort": "defender"})
    s = FT.state(c.tac)
    s["model"] = Model()
    s["hplan"] = {"ranked": ["North gap", "East gap", "South gap"], "lost": set(), "plan": {"North gap": ["A1.2"]}}
    c.plans = 1
    ok1 = LE.claude_plan(c, scene(30, 4), {"intent": "x", "keep_plan": False})
    ok2 = LE.claude_plan(c, scene(31, 4), {"intent": "x", "keep_plan": False})
    check("normal, fort defence: Claude's plan 1 deals the holders anew once (same plan number: no second time)",
          ok1 and not ok2 and len(lr(lg, "Claude plan 1 overrides")) == 1 and len(s["hplan"]["plan"]["North gap"]) >= 1
          and any(len(v) for k, v in s["hplan"]["plan"].items() if k != "North gap"), lr(lg))
    c.plans = 2
    check("normal: a review (plan stays) and a plan inside the 30 s gap do nothing",
          not LE.claude_plan(c, scene(40, 4), {"keep_plan": True}) and not LE.claude_plan(c, scene(45, 4), {"keep_plan": False})
          and len(lr(lg, "overrides")) == 1, lr(lg))
    c, lg = claude_case(SIEGE_ATT, "hard")
    sa = c.tac.siege_attack = SG.SiegeAttack(c.tac)
    sa.sector = {"gate": gate_n, "cover": 0, "docks": [], "stage": (0.0, -80.0), "army": (0.0, -200.0)}
    sa.choose_sector = lambda st: {"gate": gate_e, "cover": 0, "docks": [], "stage": (60.0, -80.0), "army": (0.0, -200.0)}
    sa.set_phase("approach", 10, "test")
    c.plans = 3
    ok_sa = (LE.claude_plan(c, scene(30, 4), {"keep_plan": False}) and sa.sector["gate"] is gate_e
             and (setattr(sa, "phase", "assault") or setattr(c, "plans", 4) or True)
             and not LE.claude_plan(c, scene(80, 4), {"keep_plan": False}))
    c, lg2 = claude_case({"kind": "ambush", "ai": "defender", "battle_type": "land_ambush"})
    c.plans = 1
    check("hard, siege attack: Claude's plan in the approach makes the sector again, in the assault it does not; normal, "
          "ambush: no cached deal of the units, Claude's plan is left alone",
          ok_sa and not LE.claude_plan(c, scene(30, 4), {"keep_plan": False}) and not lr(lg2), (lr(lg), lr(lg2)))

    # ------------------------------------------------------------ J. full-step guard and error guard
    c, lg = commander(SIEGE_ATT)
    c.tac.siege_attack = SG.SiegeAttack(c.tac)
    c.tac.siege_attack.sector = {"gate": gate_n, "cover": 0, "docks": [], "stage": (0.0, -80.0), "army": (0.0, -200.0)}
    run(c, 1, 14)
    check("full step guard: a real siege battle at easy runs 15 to 60 ticks with LATE1 events through the hook, no error line",
          (run(c, 15, 60, extra=4) or True) and not [x for x in lg if "error" in x.lower() and "LR1" in x],
          [x for x in lg if "error" in x.lower()][:3])
    r = LK.replan(None, {}, "village defence", True, "x")
    r2 = LK.claude(None, {}, "fort", "x")
    check("error guard: twai_lrkinds never raises, a broken tactician gives ok False with the error text",
          r["ok"] is False and r2["ok"] is False and "error" in r["tail"], (r, r2))
finally:
    (LE.LR1_EVENT_ON, LK.LR1_KINDS_ON, QA.QUICKASK_ON, BF.FIELD_CHECK_ON, VR.VIL2I_ON, V.VIL2D_ON, V.VIL2E_ON,
     V.VIL2D_RESUME, V.VIL1B_FILE, AM.local_plan, FT.local_plan, RV.local_plan) = DEFAULTS
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
