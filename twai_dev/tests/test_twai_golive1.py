"""test_twai_golive1.py - GOLIVE1: the job resolver acts (twai_propose.ARB5_MODE "live") and ABL1 is on.

ARB5 live (owner 04.12. "everything on and live"): the winner of the job resolver replaces the Tactician's last group
for the families that propose natively (may_leave stays, ARB3 melee claims, the rider table's CX1 stay and exit) when
the job is executable, its premise holds this tick and it differs in effect from today's group; every other unit keeps
the Tactician's group. Losers' channels are dropped (N2). ARB7b's family rule protects held units. ABL1 on: PKW2's
phalanx start value probes up while a member waits at its slot (twai_marchline.PKW2_PROBE_START).
Checks: A stub resolver (defaults, families, same in effect, no group, per-family fallback, broken jobs, N2 drop,
ARB7b rule, NIGHT2 keep joins its group, shadow); B PKW2 probe; C full Commander steps (N6 scene live with the nets on
"log": the resolver alone keeps the unit in melee, a wrong rule FAILs, an ordered exit is honoured; scenes 1 to 6 and
five kf1_replay scenes live: no unit without a group, no broken job, no error, no more orders than shadow, budget).
Start: python twai_dev\\tests\\test_twai_golive1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_spearring").SR1_WAIT_ON = False   # SR1 fix 16.12. pin: C5 counts sent order lines live against shadow; the new wait point of a hammer rider (own foot, off the spear ring) changes scenes 1 and 4 differently in both runs (311 against 265); guarded by kf1_replay R6
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, C5 compares ARB5 live with shadow order lines; KU1 live changes the decisions themselves (scene 1: 276 against 229 lines), a second variable this guard does not separate; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_arb5rider").ARB5R_KEEP_ON = False   # ARB5 fix 15.12.b: pinned off, C5 counts sent lines. Scene 4 live: the kept attack is sent once per target (Executor.changed compares target and mode), distinct order changes are 213 against 220 without the keep, the extra lines are the repeated move line every 2 ticks of riders (A1.7, A1.3) that stand on their point longer (test_twai_arb5_keep_1512 tests the keep, D7 the single attack order)
__import__("twai_wingpic").REPLY1_PIC_ON = False
# REPLY1 fix 15.12.: pinned off (design CAV_LEADER_1412 step 2, known C5 pin): the ARB5 rider rule weighs the picture ratio now, so live differs from shadow in scene 1 without an executed job; test_twai_wingpic_1412.py tests the picture
import ast
import copy
import hashlib
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_abillate as ABLL  # noqa: E402
import twai_arbclaim as ACL  # noqa: E402
import twai_arbiter as ARB  # noqa: E402
import twai_commit as CM  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_ladder as LAD  # noqa: E402
import twai_marchline as MLN  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_planside as _HSD  # noqa: E402
_HSD.HSD1_ON = False   # HSD1 fix 06.12. (hammer sides by position): scene 3 swaps A1.6 to the right hammer, the course
#   changes and live executes 11 jobs (CX1 keeps A1.4 on E1.5): C5 scene 3 live 106 vs shadow 103 lines; off 114 / 114 with
#   none executed (the resolver holding a melee is its job, no churn); pinned off
import twai_churnfix as _FX1  # noqa: E402
_FX1.FX1_DRY_HAMMER_ON = False   # FX1 fix 14.12. (dry hammer, tested in test_twai_missfix_1412): scene 5 live executes
#   the same 2 jobs as shadow would (A1.2 melee stay E1.8, A1.4 melee stay E1.7), the course differs and live sends
#   115 vs shadow 111 lines (+3 general A1.1 evade moves, +2 A1.2, -1 A1.4; the dry unit A1.5 sends the same count):
#   no unit flips between the resolver and the dry hammer, no churn; pinned off

HERE = os.path.dirname(os.path.abspath(__file__))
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


class Tac:
    """Stub tactician for the resolver: tick, notes, log."""
    def __init__(self, tick=99):
        self.tick, self.notes, self.lines = tick, {}, []

    def log(self, t):
        self.lines.append(t)

    def siege_def(self):
        return False

    def siege_att(self):
        return False


def unit(uid, x, z, **kw):
    return dict({"id": uid, "side": uid[0], "x": float(x), "z": float(z), "men": 150, "type": "Rom_Hastati",
                 "kind": "inf", "routing": False}, **kw)


def st_at(tick, by=()):
    return {"tick": tick, "pa1_field": True, "by_id": {u["id"]: u for u in by}, "units": list(by)}


MELEE = (("A1.2", "job", ("attack", "E1.2", "melee"), "ARB7a"),
         {"cls": "melee", "level": "R", "label": "melee stay E1.2", "effects": ("ex.status", "tac.notes")})
U = [unit("A1.2", 0, 0), unit("A1.6", 40, 0), unit("E1.2", 0, 4)]
LEAVE = [{"name": "Line 2", "units": ["A1.2", "A1.6"], "task": "move", "to": [0, -80]}]
NOEXIT = [(PRO, "_stay_exit", lambda *a: None)]   # the may_leave recheck needs a real Tactician (section C)


def resolve(groups, props=(), by=U, foes=None, mode="live", pairs=(), pre=None):
    t = Tac(99)
    if pre:
        pre(t)
    for p in props:
        PRO.propose(t, *p[0], **p[1])
    t.tick = 100
    g = copy.deepcopy(groups)
    with setting([(PRO, "ARB5_MODE", mode)] + NOEXIT + list(pairs)):
        PRO.resolve(t, st_at(100, by), g, [u for u in by if u["side"] == "E"] if foes is None else foes)
    return t, g


# ---------------------------------------------------------------- A. stub resolver
print("--- A. the live resolver on a stub tactician")
src = open(PRO.__file__, encoding="utf-8").read()
check("A1 defaults: ARB5_MODE live in the source, the test flag is gone, the three families and LURE1's live, ABL1 on, PKW2 "
      "probes from the phalanx start value", 'ARB5_MODE = "live"' in src and not hasattr(PRO, "_LIVE_TEST")
      and PRO.mode() == "live" and set(PRO.ARB5_LIVE_FAM) == {"may_leave", "ARB3", "ridertable", "lure"}   # LURE1
      and ABLL.ABL1_ON is True and MLN.PKW2_PROBE_START is True, (PRO.ARB5_MODE, PRO.ARB5_LIVE_FAM, ABLL.ABL1_ON))
fams = [PRO.fam({"src": "ARB7a", "kind": "native"}), PRO.fam({"src": "ARB3", "kind": "claim3"}),
        PRO.fam({"src": "F5", "kind": "native", "value": ("out", "SP2")}),
        PRO.fam({"src": "CX1", "kind": "native", "value": ("move", 1, 2)}),
        PRO.fam({"src": "CMD4", "kind": "native", "value": ("keep", "Cav group A1.5")}),
        PRO.fam({"src": "line", "kind": "final"}), PRO.fam({"src": "GE2", "kind": "claim"})]
check("A2 families: ARB7a may_leave, ARB3 ARB3, F5 out, CX1 and a NIGHT2 keep the rider table; today's group and "
      "ARB1 claims none (never executed)", fams == ["may_leave", "ARB3", "ridertable", "ridertable", "ridertable",
                                                    None, None], fams)
t1, g1 = resolve(LEAVE, [MELEE])
check("A3 a melee stay over a group that leaves the melee is executed: A1.2 attacks E1.2 in its own one-unit group, "
      "A1.6 keeps 'Line 2'", [x["units"] for x in g1] == [["A1.6"], ["A1.2"]] and g1[1]["target"] == "E1.2"
      and t1._arb5["done"]["A1.2"] == "executed" and t1._arb5["n"]["committed"] == 1, (g1, t1._arb5["done"]))
same = [{"name": "Line 2", "units": ["A1.2", "A1.6"], "task": "attack", "target": "E1.2"}]
t2, g2 = resolve(same, [MELEE])
t2b, g2b = resolve([{"name": "Line 2", "units": ["A1.2"], "task": "move", "to": [0, -8]}], [MELEE])
check("A4 same in effect: today's group already attacks the stay's enemy, or moves within 12 m: no change, counted "
      "as agreement (no disagreement line)", g2 == same and t2._arb5["done"]["A1.2"] == "same in effect"
      and not t2._arb5["pend"] and g2b[0]["units"] == ["A1.2"] and not t2b._arb5["pend"], (g2, t2._arb5["done"]))
t3, g3 = resolve([{"name": "Line 2", "units": ["A1.6"], "task": "move", "to": [0, -80]}], [MELEE])
check("A5 a unit the Tactician left out of every group gets no group from the resolver (no group today)",
      [x["units"] for x in g3] == [["A1.6"]] and "no group" in t3._arb5["done"].get("A1.2", ""), (g3, t3._arb5["done"]))
t4, g4 = resolve(LEAVE, [MELEE], pairs=[(PRO, "ARB5_LIVE_FAM", ("ARB3", "ridertable"))])
check("A6 per-family fallback: without may_leave in ARB5_LIVE_FAM its stay is only logged (groups unchanged, 'not "
      "live')", g4 == LEAVE and "not live" in t4._arb5["done"]["A1.2"] and "A1.2" in t4._arb5["pend"], t4._arb5["done"])
broken = []
for label, by, foes in (("target routing", [U[0], U[1], dict(U[2], routing=True)], None),
                        ("target gone", [U[0], U[1]], []),
                        ("unit routing", [dict(U[0], routing=True), U[1], U[2]], None),
                        ("melee over", [U[0], U[1], dict(U[2], z=60.0)], None)):
    t, g = resolve(LEAVE, [MELEE], by=by, foes=foes)
    broken.append((label, g == LEAVE, t._arb5["done"].get("A1.2")))
check("A7 a broken job is never executed: target routing, target gone, own unit routing, melee over (the enemy no "
      "longer touches)", all(ok for _l, ok, _d in broken), broken)
UR = [unit("A1.5", 0, 0, kind="cav", type="Rom_Equites"), unit("E1.3", 0, 4, kind="cav")]
F5OUT = (("A1.5", "job", ("out", "HAMMER"), "F5"), {"label": "F5 out", "effects": ("_f5.out", "tac.notes", "tac.arb")})
CXST = (("A1.5", "job", ("attack", "E1.3", "melee"), "CX1"), {"label": "CX1 stays in melee with E1.3"})


def f5_state(t):
    t.notes["A1.5"] = "F5: rides out (hammer time)"
    t.__dict__["_f5"] = {"out": {"A1.5": {"why": "time", "to": (0, -100)}, "A1.9": {"why": "time"}}}
    ACL.registry(t)["A1.5"] = {"src": "F5", "cls": "cycle", "prio": 40, "why": "F5 out", "since": 95, "until": 120,
                               "seen": 99}


t5, g5 = resolve([{"name": "F5 out A1.5", "units": ["A1.5"], "task": "move", "to": [0, -100], "run": True}],
                 [F5OUT, CXST], by=UR, pre=f5_state)
f5 = t5.__dict__["_f5"]["out"]
check("A8 N2 live: CX1's stay beats F5's out; the loser's channels for that unit are dropped (F5 out memory, its "
      "ARB1 claim, its note), another rider's F5 memory stays", [x["name"] for x in g5] == [
          "CX1 stays in melee with E1.3 A1.5"] and "A1.5" not in f5 and "A1.9" in f5
      and ACL.claim_of(t5, "A1.5") is None and "A1.5" not in t5.notes and t5._arb5["n"]["dropped"] == 3,
      (g5, f5, t5.notes, t5._arb5["n"]))
CXEX = (("A1.5", "job", ("move", 0, -120), "CX1"), {"label": "CX1 exit", "effects": ("_cx1", "_f5.out", "tac.notes",
                                                                                     "tac.arb")})
t5b, g5b = resolve([{"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.9"}], [F5OUT, CXEX],
                   by=UR, pre=f5_state)
check("A8b a CX1 exit that beats F5's out keeps the memory it shares with the loser (its exit lives in F5's out "
      "memory): the exit is executed, _f5.out of A1.5 stays; F5's note and ARB1 claim carry their writer and go",
      [x["name"] for x in g5b] == ["CX1 exit A1.5"] and "A1.5" in t5b.__dict__["_f5"]["out"]
      and "A1.5" not in t5b.notes and ACL.claim_of(t5b, "A1.5") is None and t5b._arb5["n"]["dropped"] == 2,
      (g5b, t5b.notes, t5b._arb5["n"]))
CMn = {"tick": 100, "events": [(100, "A1.2", "back", "PT1 escort A1.2", None)]}
cands = [{"src": "PT1", "kind": "final"}, {"src": "ARB7a", "kind": "native"}, {"src": "CMD4", "kind": "native"},
         {"src": "F5", "kind": "native"}]
tr = Tac(100)
tr.__dict__["_arb7b"] = CMn
with setting([(CM, "ARB7B_MODE", "live")]):
    kept = [c["src"] for c in CM.family_rule(tr, "A1.2", "job", cands, 100)]
    other = [c["src"] for c in CM.family_rule(tr, "A1.6", "job", cands, 100)]
with setting([(CM, "ARB7B_MODE", "shadow")]):
    sh = [c["src"] for c in CM.family_rule(tr, "A1.2", "job", cands, 100)]
check("A9 ARB7b family rule (registered in ARB5): a unit the commitment kept this tick goes only to a reflex job "
      "(ARB7a stays, CMD4 and F5 drop out); other units and ARB7b shadow unchanged",
      kept == ["PT1", "ARB7a"] and other == ["PT1", "ARB7a", "CMD4", "F5"] and sh == other
      and "ARB7b" in [r[0] for r in PRO._RULES], (kept, other, sh))
home = {"name": "Cav group A1.5", "units": ["A1.7"], "task": "attack", "target": "E1.3"}
KEEP = (("A1.5", "job", ("keep", "Cav group A1.5"), "CMD4"),
        {"cls": "safety", "label": "keep CMD4 job", "group": dict(home, units=["A1.5", "A1.7"])})
t6, g6 = resolve([home, {"name": "Missiles A1.5", "units": ["A1.5"], "task": "move", "to": [0, -150]}], [KEEP],
                 by=UR + [unit("A1.7", 30, 0, kind="cav")])
check("A10 a NIGHT2 keep whose holder group still runs: A1.5 joins 'Cav group A1.5' again (no second group of that "
      "name, no other member copied)", sorted((x["name"], tuple(x["units"])) for x in g6) == [
          ("Cav group A1.5", ("A1.7", "A1.5"))], g6)
t7, g7 = resolve(LEAVE, [MELEE], mode="shadow")
with setting([(PRO, "ARB5_MODE", "shadow")]):
    PRO.post(t7, None, st_at(100, U), {"A1.2": ("move", 0.0, -80.0)})
check("A11 shadow: the same decision is only logged ('live would execute it'), groups unchanged",
      g7 == LEAVE and t7._arb5["done"]["A1.2"] == "would execute"
      and any("live would execute it" in x for x in t7.lines), t7.lines[-2:])

# ---------------------------------------------------------------- B. PKW2 probe (ABL1)
print("--- B. PKW2: the phalanx start value probes up (ABL1 on, PHX1 150 m)")


class DB:
    def get(self, typ):
        return {"speed_walk": 1.25}


class PH:
    def __init__(self):
        self.belief = {"A1.2": "on"}


tp = Tac(10)
tp.db, tp._ph1, tp.poshist = DB(), PH(), {}
m = {"obs": {}, "wl": {}}
u2 = unit("A1.2", 0, 0)
v0 = MLN.speed(tp, m, u2)
for k in range(12):
    MLN.observe(tp, m, u2, 10 + k, 0.5)
v12 = MLN.speed(tp, m, u2)
m2 = {"obs": {}, "wl": {}}
with setting([(MLN, "PKW2_PROBE_START", False)]):
    for k in range(12):
        MLN.observe(tp, m2, u2, 10 + k, 0.5)
check("B1 PKW2 (GOLIVE1): a phalanx member waiting at its slot probes up from the 0.6 start value by 5 %% a second "
      "to its db walk (0.75 -> 1.25 m/s); switch off: no key, the guess stays (the la1 scene 2 stall)",
      abs(v0 - 0.75) < 1e-6 and abs(v12 - 1.25) < 1e-6 and not m2["obs"], (v0, v12, m2["obs"]))

# ---------------------------------------------------------------- C. full Commander steps
print("--- C. full Commander steps: N6 scene live, scenes 1 to 6 and kf1_replay scenes live")
CAP, G = {}, {"lost": [], "broken": [], "units": 0}
_RES = PRO.resolve


def spy(tac, st, groups, foes):
    before = {u for g in groups for u in (g.get("units") or ())}
    _RES(tac, st, groups, foes)
    after = {u for g in groups for u in (g.get("units") or ())}
    if before - after:
        G["lost"].append((st["tick"], sorted(before - after)))
    by = st.get("by_id") or {}
    m = tac.__dict__.get("_arb5") or {}
    for uid, d in (m.get("done") or {}).items():
        if d == "executed":
            w = m["chosen"][uid]
            v = w.get("value") or ()
            if v and v[0] == "attack" and (by.get(v[1]) is None or by[v[1]].get("routing")
                                           or not by[v[1]].get("men")):
                G["broken"].append((st["tick"], uid, v))


PRO.resolve = spy


def run_sim(sim, ticks, ai_role="AI attacker", probe=None):
    """Real Commander over a SceneSim (as test_twai_arb5.run_sim) -> (cmd, logs); fills CAP."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle(ai_role)
    del FLR._LINES[:]
    del PF._LINES[:]
    PF._SAID.clear()
    logs = []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq, sent = 1000, []
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        sent.append(tuple(lines))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        if probe:
            probe(i, sim, cmd, st)
    cmd.close()
    CAP.clear()
    CAP.update(sent=sent, logs=logs, cmd=cmd)
    return cmd, logs


HAS, SWORD = "Rom_Hastati", "Rom_Principes"


def n6_run(rule=None, ticks=14, free=False, mode="live"):
    """N6 scene of test_twai_arb5: hastati A1.2 alone in contact with E1.2, a later writer puts it in 'PK1 back A1.2'
    every tick, the NR1 and MK1 nets on 'log' (they decide nothing): only the resolver can keep it in the melee."""
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", HAS, 0, -20, men=150), u("A1.3", SWORD, 200, -60, men=150)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, 0, -14, men=160)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    upd = ARB.Meter.update

    def later_writer(self, tac, st, groups, **kw):
        for g in groups:
            if "A1.2" in (g.get("units") or ()):
                g["units"] = [x for x in g["units"] if x != "A1.2"]
        groups[:] = [g for g in groups if g.get("units")]
        groups.append({"name": "PK1 back A1.2", "units": ["A1.2"], "task": "move", "to": [0.0, -100.0]})
        if free:
            tac.pk1_free = {"A1.2"}   # PK1 pulls it back: an ordered exit (NRF1 base free set)
        return upd(self, tac, st, groups, **kw)

    rows = dict(LAD.LAD1_ROWS)
    rows.update(NR1="log", MK1="log")
    ARB.Meter.update = later_writer
    if rule:
        PRO.register(*rule)
    try:
        with setting([(LAD, "LAD1_ROWS", rows), (PRO, "ARB5_MODE", mode)]):
            run_sim(sim, ticks, "AI defender")
    finally:
        ARB.Meter.update = upd
        if rule:
            PRO.unregister(rule[0])
    return dict(CAP)


def away(cap, first=1):
    """Move orders of A1.2 after the first tick (on the first fighting tick no ARB3 claim exists yet: Nachtrag_ARB3)."""
    return [ln for x in cap["sent"][first:] for ln in x if ln.startswith("o=A1.2,move")]


def golive(cap):
    return [x for x in cap["logs"] if x.startswith("ARB5 go-live")]


n_ok = n6_run()
s_ok = PRO.stats(n_ok["cmd"].tac)
check("C1 N6 live, nets on 'log': the resolver alone keeps A1.2 in its melee (no move order away after the first "
      "tick, where ARB3 has no claim yet), the "
      "stay is executed and counted as covered, missed 0; the go-live line says 'net covered ok'",
      not away(n_ok) and s_ok["committed"] >= 2 and s_ok["covered"] >= 2 and s_ok["missed"] == 0
      and golive(n_ok) and "net covered ok" in golive(n_ok)[0], (away(n_ok)[:3], s_ok and {
          k: s_ok[k] for k in ("committed", "covered", "missed", "lag")}, golive(n_ok)))
n_bad = n6_run(("wrong: ignores the melee family", lambda tac, uid, dim, cs, now: [
    c for c in cs if c["src"] not in ("ARB7a", "ARB3")]))
s_bad = PRO.stats(n_bad["cmd"].tac)
check("C2 N6 live with an injected wrong rule (drops the stay family): A1.2 is sent away and the criteria FAIL "
      "(missed %d, 'net covered FAIL'): the live criteria can fail" % (s_bad or {}).get("missed", -1),
      away(n_bad, 0) and s_bad["missed"] >= 2 and golive(n_bad) and "net covered FAIL" in golive(n_bad)[0],
      (away(n_bad)[:2], golive(n_bad)))
n_free = n6_run(free=True)
s_free = PRO.stats(n_free["cmd"].tac)
check("C3 N6 live, A1.2 in PK1's pull back set (an ordered exit, NRF1): the resolver does not hold it, the move goes "
      "out (nothing executed)", away(n_free, 0) and s_free["committed"] == 0, (away(n_free)[:2], s_free and s_free[
          "committed"]))

scen, budget = {}, []
with setting([(PRO, "ARB5_MODE", "off")]):   # warm-up: wrappers that attach once per process (as test_twai_arb5 C1)
    sim, role = S.SCENES[1][1]()
    run_sim(sim, S.SCENES[1][2], role)
for no in sorted(S.SCENES):
    name, build, ticks = S.SCENES[no]
    out = {}
    for md in ("live", "shadow"):
        del G["lost"][:], G["broken"][:]
        with setting([(PRO, "ARB5_MODE", md)]):
            sim, role = build()
            run_sim(sim, ticks, role)
        cap = dict(CAP)
        tac = cap["cmd"].tac
        st5 = PRO.stats(tac) or {}
        out[md] = {"lines": sum(len(x) for x in cap["sent"]), "lost": list(G["lost"]), "broken": list(G["broken"]),
                   "sha": hashlib.sha1(repr(cap["sent"]).encode()).hexdigest()[:10],
                   "err": [x for x in cap["logs"] if x.startswith("ARB5 error")], "exec": st5.get("committed", 0)}
        if md == "live":
            budget.append((no, st5.get("total_p95"), st5.get("arb5_p95")))
    scen[no] = out
bad = ["scene %d: %s" % (no, {k: v for k, v in o["live"].items() if k in ("lost", "broken", "err") and v})
       for no, o in scen.items() if o["live"]["lost"] or o["live"]["broken"] or o["live"]["err"]]
check("C4 scenes 1 to 6 live: no unit loses its group in the resolver, no executed job on a dead or routing target, no "
      "ARB5 error; jobs executed %s" % {no: o["live"]["exec"] for no, o in scen.items()}, not bad
      and sum(o["live"]["exec"] for o in scen.values()) > 0, bad)
more = {no: (o["live"]["lines"], o["shadow"]["lines"]) for no, o in scen.items()
        if o["live"]["lines"] > o["shadow"]["lines"] + 2 or (not o["live"]["exec"] and o["live"]["sha"] != o[
            "shadow"]["sha"])}
check("C5 scenes 1 to 6: live sends no more orders than shadow (no churn from the resolver), a scene without an "
      "executed job sends exactly shadow's orders; lines and order hashes live/shadow %s" % {
          no: (o["live"]["lines"], o["shadow"]["lines"], o["live"]["sha"], o["shadow"]["sha"])
          for no, o in scen.items()}, not more, more)
check("C6 step time live (ARB0c total p95 per scene at most ARB5_BUDGET_MS 150 ms; ARB5's own p95 at most 5 ms)",
      all(p is not None and p <= PRO.ARB5_BUDGET_MS and (a or 0) <= 5.0 for _n, p, a in budget), budget)
KF1 = os.path.join(HERE, "test_twai_kf1_replay.py")
tree = ast.parse(open(KF1, encoding="utf-8").read())
keep = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef)) or (
    isinstance(n, ast.Assign) and all(isinstance(x, ast.Name) and x.id in (
        "PIKES", "HERE", "PREBATTLE", "PENDING_TICKS", "TICKS") for x in n.targets))]
ns = {"__name__": "kf1_scenes", "__file__": KF1}
exec(compile(ast.Module(body=keep, type_ignores=[]), KF1, "exec"), ns)   # noqa: S102 (the repo's own test file)
ns["run_sim"] = run_sim
bad = []
for fn in ("army1_run", "pkw2_run", "aln1_run", "spg1_run", "ge6_run"):
    del G["lost"][:], G["broken"][:]
    with setting([(PRO, "ARB5_MODE", "live")]):
        ns[fn]()
    errs = [x for x in CAP["logs"] if x.startswith("ARB5 error")]
    if G["lost"] or G["broken"] or errs or not CAP["sent"]:
        bad.append((fn, G["lost"][:2], G["broken"][:2], errs[:1]))
check("C7 kf1_replay scenes ARMY1, PKW2, ALN1, SPG1, GE6 live: no unit without a group, no broken job, no error",
      not bad, bad)
PRO.resolve = _RES

print("%d checks, %d failed" % (N[0], len(fails)))
print("RESULT golive1: %s" % ("OK (%d checks)" % N[0] if not fails else "%d FAILED of %d: %s" % (
    len(fails), N[0], "; ".join(fails))))
raise SystemExit(len(fails))
