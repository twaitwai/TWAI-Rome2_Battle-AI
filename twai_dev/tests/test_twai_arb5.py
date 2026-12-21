"""test_twai_arb5.py - ARB5: proposal registry and shadow job resolver (twai_propose.py, rebuild package 12).

A. data and API: OWNERS level column (class column unchanged, frozen checksum), claim API answers, A1 class audit,
   modes, propose() deep copies and tags. B. the resolver on a stub tactician: class, reflex and scope rules, loser
   purge (shadow: registry only), the test-only live mode, executor rows from the exec mark, rate-limited samples and
   the summary, the pure go-live criteria. C. full steps (real Commander, level easy, no Claude): shadow vs off gives
   the same sent orders, gate marks, log lines (ARB5, ARB0c, CLT1 aside) and tactician and executor state over the
   six scene sims and the kf1_replay scenes; the N6 scene (NR1 and MK1 rows on "log") passes the criteria with the
   right rules and FAILS with an injected wrong rule or a slow rule; switch off and non-field ticks; hook placement.
Start: python twai_dev\\tests\\test_twai_arb5.py   (re-runs itself with PYTHONHASHSEED=0, about 2 to 3 min)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import ast
import copy
import hashlib
import inspect
import os
import re
import sys
import time

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_arbclaim as ACL  # noqa: E402
import twai_arbiter as ARB  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_ladder as LAD  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_pikefront as PF  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []
N = [0]
OWNERS3_SHA1 = "a863a0ce2be984ac2a525b6fb831a33c1eca5861"   # (prefix, owner, class) of OWNERS before ARB5 (HEAD 72f82ef)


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
            setattr(mod, name, dict(v) if isinstance(v, dict) else v)
        return self

    def __exit__(self, *exc):
        for mod, name, v in reversed(self.old):
            setattr(mod, name, v)
        return False


class Tac:
    """Stub tactician for the resolver: tick, notes, log."""
    def __init__(self, tick=100):
        self.tick, self.notes, self.lines = tick, {}, []

    def log(self, t):
        self.lines.append(t)


def st_at(tick, field=True, by=()):
    return {"tick": tick, "pa1_field": field, "by_id": {u["id"]: u for u in by}}


def unit(uid, x, z):
    return {"id": uid, "side": uid[0], "x": float(x), "z": float(z), "men": 150, "type": "Rom_Hastati", "kind": "inf"}


# ---------------------------------------------------------------- A. data and API
print("--- A. OWNERS level column, claim API, A1 audit, modes, propose()")
rows3 = [tuple(r[:3]) for r in ARB.OWNERS if r[1] not in ("CAU1", "REAR1", "UF3")]   # W2.3: CAU1, GT-ATT-1812 REAR1 and UF3 rows are new, the old rows stay frozen
bad = [r for r in ARB.OWNERS if len(r) != 4 or r[3] not in PRO.LEVELS]
first = {}
for r in ARB.OWNERS:
    first.setdefault(r[0], r)
own_bad = [r[0] for r in first.values() if ARB.owner_of(r[0]) != (r[1], r[2]) or ARB.level_of(r[0]) != r[3]]
check("A1 every OWNERS row has a level (S, F, U, R); the (prefix, owner, class) columns equal today's (sha1), "
      "owner_of and level_of answer per row (%d rows)" % len(ARB.OWNERS),
      not bad and not own_bad and hashlib.sha1(repr(rows3).encode()).hexdigest() == OWNERS3_SHA1
      and ARB.level_of("CS1") == "F" and ARB.level_of("Cav group A1.5") == "F" and ARB.level_of("RW1") == "R"
      and ARB.level_of("Claude: hold") == "S" and ARB.level_of("nobody") is None, (bad[:3], own_bad[:3]))


def claim_grid():
    """may_take answers for every pair of holder class and asking writer (field tactician stub)."""
    out = []
    srcs = sorted({r[1] for r in ARB.OWNERS}) + list(ACL.CLASSES)
    for hold in sorted(ACL.CLASSES):
        t = Tac(50)
        t.siege_def = t.siege_att = (lambda: False)
        ACL.registry(t)["A1.1"] = {"src": "X9", "cls": hold, "prio": ACL.CLASSES[hold][0], "why": "", "since": 50,
                                   "until": 60, "seen": 50}
        for s in srcs:
            out.append((hold, s, ACL.may_take(t, "A1.1", s, 52), ACL.cls_of(s), ACL.src_of(s)))
    return out


g_sh = claim_grid()
with setting([(PRO, "ARB5_MODE", "off")]):
    g_off = claim_grid()
check("A2 claim API answers (may_take, cls_of, src_of over %d holder and writer pairs) equal with ARB5 off and "
      "shadow; OWNERS 'IR1 round' stays (IR1, other): no new OWNERS class" % len(g_sh),
      g_sh == g_off and ARB.owner_of("IR1 round A1.5") == ("IR1", "other")
      and ACL.cls_of("CS1") == ("safety", 60, 8) and ACL.cls_of("CMD4") == ("safety", 60, 8))
A1 = {"CS1": ("safety", 60, "F"), "CMD4": ("safety", 60, "F"), "IR1": ("cycle", 40, "F"), "GH6": ("safety", 60, "F")}
got = {k: PRO.cls_of(k) for k in A1}
check("A3 class audit = owner A1: CS1 and CMD4 safety 60 F jobs, IR1 cycle 40, GH6 the class of the job it brakes "
      "(CMD4, JG1: safety), OS1 no class but a rule (data)", got == A1 and PRO.CLASS_AUDIT["OS1"][0] is None
      and "rule" in PRO.CLASS_AUDIT["OS1"][2] and PRO.BRAKES["GH6"] == ("CMD4", "JG1")
      and PRO.cls_of("IR1", "IR1 round A1.5")[:2] == ("cycle", 40), got)
t = Tac()
SRC_DEF = re.search(r'^ARB5_MODE = "(\w+)"', open(PRO.__file__, encoding="utf-8").read(), re.M).group(1)
with setting([(PRO, "ARB5_MODE", SRC_DEF)]):
    m_def = PRO.mode()
with setting([(PRO, "ARB5_MODE", "live")]):
    m_live = PRO.mode()
with setting([(PRO, "ARB5_MODE", "off")]):
    r_off = PRO.propose(t, "A1.2", "job", ("attack", "E1.2", "melee"), "ARB7a")
with setting([(PRO, "ARB5_MODE", "bogus")]):
    m_bad = PRO.mode()
check("A4 modes: default live (GOLIVE1, owner 04.12.); live acts without a test flag; unknown values off; "
      "propose() records nothing in off", SRC_DEF == "live" and m_def == "live" and m_live == "live"
      and not hasattr(PRO, "_LIVE_TEST") and m_bad == "off" and r_off is None and "_prop" not in t.__dict__,
      (m_def, m_live, m_bad))
PRO.ARB5_MODE = "shadow"   # the rest runs in shadow unless a check sets a mode (also under an off wrapper)
t = Tac(99)
val = ["attack", "E1.2", "melee"]
grp = {"name": "F5 A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.3", "positions": [{"unit": "A1.5"}]}
r1 = PRO.propose(t, "A1.2", "job", val, "ARB7a", cls="melee", level="R", why="no relief", label="melee stay E1.2",
                 effects=("ex.status", "tac.notes"))
r2 = PRO.propose(t, "A1.5", "job", ("keep", "F5 A1.5"), "F5", group=grp, effects=("_f5.out",))
val[1] = "E9.9"
grp["units"].append("A1.9")
grp["positions"][0]["unit"] = "A1.9"
keys = {"uid", "dim", "value", "src", "level", "cls", "urgency", "why", "hold_s", "pre", "t"}
check("A5 propose() deep copies value and group, tags the side-effect channels with src, holds the TARGET 2.1 "
      "fields; the job group of a melee stay is built (attack the contact enemy)",
      r1 is not None and r1["value"] == ["attack", "E1.2", "melee"] and r2["group"]["units"] == ["A1.5"]
      and r2["group"]["positions"][0]["unit"] == "A1.5" and r1["effects"] == (("ARB7a", "ex.status"),
                                                                              ("ARB7a", "tac.notes"))
      and keys <= set(r1) and r1["prio"] == 95 and r1["hold_s"] is None and r1["t"] == 99
      and r1["group"] == {"name": "melee stay E1.2 A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.2",
                          "melee": True} and t._prop["A1.2"]["job"]["ARB7a"] is r1, (r1, r2))

# ---------------------------------------------------------------- B. resolver on a stub tactician
print("--- B. resolver rules, purge, live (test only), executor rows, samples, criteria")


def one(groups, props=(), claims=None, tick=100, mode=None):
    t = Tac(tick - 1)
    for p in props:
        PRO.propose(t, *p[0], **p[1])
    t.tick = tick
    if claims:
        t.__dict__["arb"] = claims
    g0 = copy.deepcopy(groups)
    if mode:
        with setting([(PRO, "ARB5_MODE", mode)]):
            PRO.resolve(t, st_at(tick), groups, [])
    else:
        PRO.resolve(t, st_at(tick), groups, [])
    return t, t._arb5, g0


MELEE = (("A1.2", "job", ("attack", "E1.2", "melee"), "ARB7a"),
         {"cls": "melee", "level": "R", "label": "melee stay E1.2", "effects": ("ex.status", "tac.notes")})
F5OUT = (("A1.2", "job", ("out", "HAMMER"), "F5"), {"label": "F5 out", "effects": ("tac.notes",)})
ta, ma, _ = one([{"name": "PK1 back A1.2", "units": ["A1.2"], "task": "move", "to": [0, -80]}], [MELEE])
tb, mb, _ = one([{"name": "Withdraw A1.2", "units": ["A1.2"], "task": "withdraw"}], [MELEE])
CL = {"A1.3": {"src": "Claude", "cls": "directive", "prio": 80, "why": "Claude: hold", "since": 90, "until": None,
               "seen": 100}}
tc, mc, _ = one([{"name": "SW1 wait A1.3", "units": ["A1.3"], "task": "halt"}], claims=CL)
td, md, _ = one([{"name": "H2b side A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.1"}], claims=CL)
te, me, _ = one([{"name": "Line 1", "units": ["A1.4"], "task": "move", "to": [0, 0]}],
                [(("A1.4", "job", ("move", 0, -50), "B7"), {"level": "U"}),
                 (("A1.4", "job", ("move", 0, -50), "FA1"), {})])
check("B1 rules: the melee stay (ARB7a R melee 95) beats PK1 (shape 50) and is a disagreement; an exit (WF1) beats "
      "it; a reflex (SW1) beats a Claude claim (directive 80) in its dimension, H2b does not; a U job and an FA1 job "
      "(face only) are out of scope",
      ma["chosen"]["A1.2"]["src"] == "ARB7a" and "A1.2" in ma["pend"] and mb["chosen"]["A1.2"]["src"] == "WF1"
      and not mb["pend"] and mc["chosen"]["A1.3"]["src"] == "SW1" and not mc["pend"]
      and md["chosen"]["A1.3"]["src"] == "Claude" and "A1.3" in md["pend"]
      and me["chosen"]["A1.4"]["src"] == "line" and not me["pend"],
      (ma["chosen"], mb["chosen"], mc["chosen"], md["chosen"], me["chosen"]))
grp0 = [{"name": "Line 2", "units": ["A1.2", "A1.6"], "task": "move", "to": [0, 0]}]
tf, mf, g0 = one(grp0, [MELEE, F5OUT])
tf_notes_ok = tf.notes == {}
check("B2 shadow: the loser (F5 out, cycle 40) leaves tac._prop, its channels are only named; the winner stays; "
      "groups and tac.notes untouched", mf["chosen"]["A1.2"]["src"] == "ARB7a" and "F5" not in tf._prop["A1.2"]["job"]
      and "ARB7a" in tf._prop["A1.2"]["job"] and mf["n"]["purged"] == 1 and mf["fx"] == {"tac.notes": 1}
      and grp0 == g0 and tf_notes_ok, (mf["n"], mf["fx"], tf._prop))
g0b = [{"name": "Line 2", "units": ["A1.2", "A1.6"], "task": "move", "to": [0, -80]}]   # leaves the melee
grp1 = copy.deepcopy(g0b)
tl = Tac(99)
tl.notes["A1.2"] = "F5: rides out"
for p in (MELEE, F5OUT):
    PRO.propose(tl, *p[0], **p[1])
tl.tick = 100
U3 = [unit("A1.2", 0, 0), unit("A1.6", 40, 0), unit("E1.2", 0, 4)]
_sx = PRO._stay_exit
PRO._stay_exit = lambda *a: None   # the may_leave recheck needs a real Tactician (covered in test_twai_golive1.py)
try:
    with setting([(PRO, "ARB5_MODE", "live")]):
        PRO.resolve(tl, st_at(100, by=U3), grp1, [U3[2]])
    grp2 = copy.deepcopy(g0b)
    with setting([(PRO, "ARB5_MODE", "shadow")]):
        t2 = Tac(99)
        for p in (MELEE, F5OUT):
            PRO.propose(t2, *p[0], **p[1])
        t2.tick = 100
        PRO.resolve(t2, st_at(100, by=U3), grp2, [U3[2]])
    grp3 = copy.deepcopy(g0b)
    U3r = [U3[0], U3[1], dict(U3[2], routing=True)]
    with setting([(PRO, "ARB5_MODE", "live")]):
        t3 = Tac(99)
        for p in (MELEE, F5OUT):
            PRO.propose(t3, *p[0], **p[1])
        t3.tick = 100
        PRO.resolve(t3, st_at(100, by=U3r), grp3, [U3r[2]])
finally:
    PRO._stay_exit = _sx
check("B3 live (GOLIVE1, N2): the winner's one-unit group copy is executed (A1.2 attacks E1.2 in its own group), the "
      "loser's tac.notes entry is dropped; shadow changes nothing; a routing target is a broken job (not executed)",
      [g["units"] for g in grp1] == [["A1.6"], ["A1.2"]] and grp1[1]["target"] == "E1.2"
      and "A1.2" not in tl.notes and tl._arb5["n"]["committed"] == 1 and grp2 == g0b and grp3 == g0b
      and "routing" in t3._arb5["done"].get("A1.2", ""), (grp1, tl.notes, t3._arb5["done"]))
tx = Tac(100)
PRO.resolve(tx, st_at(100), [{"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.3"}], [])


class Ex:
    def __init__(self, q=None):
        self.status, self.last = {}, {}
        if q is not None:
            self._zr1q = q


ex = Ex({"tick": 100, "ev": {("A1.5", "B5"): ("evade", "E1.3", None), ("A1.6", "B7"): ("defend", "E1.4", None),
                             ("A1.7", "B8"): ("retarget", "E1.5", None), ("A1.8", "Z15b"): ("fight", "E1.3", 60.0)}})
PRO.exec_mark(tx, ex, st_at(100), {"A1.5": ("move", 0, 0)})
PRO.post(tx, ex, st_at(100), {"A1.5": ("move", 0, 0)})
PRO.summary(tx)
xr = {(u, k): (r["src"], r["dim"], r["level"]) for u, d in tx._prop.items() for dd in d.values() for k, r in dd.items()}
check("B4 B5, B7, B8 (and Z15b) recorded from the exec mark as src exec records (B5 move R, B7 and B8 target U, "
      "Z15b target R), never in the job dimension; counted in the summary line",
      xr == {("A1.5", "exec:B5"): ("exec", "move", "R"), ("A1.6", "exec:B7"): ("exec", "target", "U"),
             ("A1.7", "exec:B8"): ("exec", "target", "U"), ("A1.8", "exec:Z15b"): ("exec", "target", "R")}
      and any("exec rows B5 1, B7 1, B8 1, Z15b 1" in x for x in tx.lines), (xr, tx.lines))
tr = Tac(99)
for k in range(100, 125):
    tr.tick = k - 1
    PRO.propose(tr, *MELEE[0], **MELEE[1])
    tr.tick = k
    PRO.resolve(tr, st_at(k), [{"name": "PK1 back A1.2", "units": ["A1.2"], "task": "move", "to": [0, -80]}], [])
    PRO.exec_mark(tr, Ex(), st_at(k), {"A1.2": ("move", 0.0, -80.0)})
    PRO.post(tr, Ex(), st_at(k), {"A1.2": ("move", 0.0, -80.0)})
PRO.summary(tr)
smp = [x for x in tr.lines if x.startswith("ARB5: t=")]
check("B5 disagreement lines at most once per unit per 10 s (25 ticks: t=100, 110, 120) with the TARGET 8 parts "
      "(job sent, resolver, class, net); one summary and one go-live line at the end",
      [x.split()[1] for x in smp] == ["t=100", "t=110", "t=120"] and "job 'PK1 back A1.2' (PK1 F shape 50)" in smp[0]
      and "resolver 'melee stay E1.2' (ARB7a R melee 95" in smp[0] and "no net fired (open)" in smp[0]
      and sum(x.startswith("ARB5 summary") for x in tr.lines) == 1
      and sum(x.startswith("ARB5 go-live") for x in tr.lines) == 1, tr.lines[-4:])
good = {"covered": 9, "missed": 0, "lag": 1, "total_p95": 40.0, "arb5_p95": 0.3, "open": 2, "disagree": 10}
c_ok = PRO.criteria(good, owner_saw=True, game_test=True)
c_miss = PRO.criteria(dict(good, missed=2), owner_saw=True, game_test=True)
c_none = PRO.criteria(dict(good, covered=0), owner_saw=True, game_test=True)
c_slow = PRO.criteria(dict(good, total_p95=160.0), owner_saw=True, game_test=True)
c_up = PRO.criteria(dict(good, total_p95=70.0), baseline_ms=40.0, owner_saw=True, game_test=True)
c_own = PRO.criteria(good)


def row(c, n):
    return [ok for nm, ok, _d in c["rows"] if nm == n][0]


check("B6 criteria() is pure and can fail: ready with all rows; missed > 0, no evidence, p95 over 150 ms or over "
      "+50 %% of the baseline each FAIL; without the owner's samples and game test it is not ready",
      c_ok["ready"] and not c_miss["ready"] and row(c_miss, "net covered") is False and not c_none["ready"]
      and row(c_slow, "budget") is False and row(c_up, "budget") is False and not c_own["ready"]
      and row(c_own, "net covered") is True and good["missed"] == 0, (c_ok, c_miss["rows"][0], c_up["rows"][1]))

# ---------------------------------------------------------------- C. full steps
print("--- C. full steps: shadow vs off over the scene sims and kf1_replay scenes, N6 scene, hooks")
CAP = {}
NOW = {}
_SENT = ARB.sent
SKIP_STATE = {"_prop", "_arb5", "_arb0c"}   # ARB5's own state and the ARB0c wall clock
WALL_KEYS = {"secs"}   # TERR2 search time (wall clock)


def sent_spy(tac, st, orders):
    g = (tac.__dict__.get("_arb0b") or {}).get("gates") or {}
    NOW["gates"] = tuple(sorted((u, tuple(v)) for u, v in g.items()))
    NOW["orders"] = tuple(sorted((orders or {}).items()))
    return _SENT(tac, st, orders)


ARB.sent = sent_spy


# GOLIVE1: the PT1 ask "Plan task broken" carries the wall clock (twai_plancheck.ask): masked before comparing
CLOCK = re.compile(r"\b\d\d:\d\d:\d\d\b")


def fp(o, seen=None, depth=0):
    """Stable fingerprint of a state object (dicts sorted, sets sorted, objects by their __dict__)."""
    seen = seen or set()
    if depth > 8:
        return "<deep>"
    if isinstance(o, int) and not isinstance(o, bool) and abs(o) > 10 ** 10:
        return "<id>"   # object ids used as cache keys (army1, ch1b, la1, ...) differ per run
    if isinstance(o, str):
        return CLOCK.sub("hh:mm:ss", o)   # GOLIVE1: the PT1 ask in tac.ask_reasons carries the wall clock
    if isinstance(o, (int, bool, type(None))):
        return o
    if isinstance(o, float):
        return "<time>" if abs(o) > 1e8 else repr(o)   # wall clock stamps (FM1c, MOR1 next_t) differ per run
    if id(o) in seen:
        return "<cycle>"
    if isinstance(o, dict):
        s2 = seen | {id(o)}
        return tuple(sorted(((repr(k), fp(v, s2, depth + 1)) for k, v in o.items() if k not in WALL_KEYS),
                            key=lambda kv: kv[0]))
    if isinstance(o, (list, tuple)):
        s2 = seen | {id(o)}
        return tuple(fp(x, s2, depth + 1) for x in o)
    if isinstance(o, (set, frozenset)):
        return tuple(sorted(repr(fp(x, seen, depth + 1)) for x in o))
    if callable(o) or inspect.ismodule(o) or isinstance(o, T.UnitDB):
        return "<%s>" % type(o).__name__
    if hasattr(o, "__dict__"):
        return (type(o).__name__, fp(vars(o), seen | {id(o)}, depth + 1))
    slots = getattr(type(o), "__slots__", None)
    if slots:
        return (type(o).__name__, tuple((n, fp(getattr(o, n, None), seen | {id(o)}, depth + 1)) for n in slots))
    return repr(o)


def state_fp(cmd):
    tac = {k: v for k, v in cmd.tac.__dict__.items() if k not in SKIP_STATE}
    return hashlib.sha1(repr((fp(tac), fp(cmd.ex.__dict__))).encode()).hexdigest()


def run_sim(sim, ticks, ai_role="AI attacker", probe=None):
    """Real Commander over a SceneSim (as test_twai_kf1_replay.run_sim) -> (cmd, logs); fills CAP."""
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
    seq, sent, gates, final, fps = 1000, [], [], [], []
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        NOW.clear()
        lines = cmd.tick(st) or []
        sent.append(tuple(lines))
        gates.append(NOW.get("gates", ()))
        final.append(NOW.get("orders", ()))
        if i % 15 == 0 or i == ticks - 1:
            fps.append((i, state_fp(cmd)))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        if probe:
            probe(i, sim, cmd, st)
    cmd.close()
    CAP.update(sent=sent, gates=gates, final=final, logs=logs, fps=fps, cmd=cmd)
    return cmd, logs


def quiet(logs):
    return [CLOCK.sub("hh:mm:ss", x) for x in logs if not x.startswith(("ARB5", "ARB0c", "CLT1"))]


def first_diff(a, b):
    for key in ("sent", "final", "gates", "fps"):
        for i, (x, y) in enumerate(zip(a[key], b[key])):
            if x != y:
                return "%s at %d: %s | %s" % (key, i, str(x)[:150], str(y)[:150])
    la, lb = quiet(a["logs"]), quiet(b["logs"])
    for i, (x, y) in enumerate(zip(la, lb)):
        if x != y:
            return "log %d: %s | %s" % (i, x[:120], y[:120])
    if len(a["sent"]) != len(b["sent"]) or len(la) != len(lb):
        return "lengths %d/%d sent, %d/%d log" % (len(a["sent"]), len(b["sent"]), len(la), len(lb))
    return None


def scene(no, pairs=()):
    name, build, ticks = S.SCENES[no]
    with setting(list(pairs)):
        sim, role = build()
        run_sim(sim, ticks, role)
    return dict(CAP)


# ARB7b (04.12.) acts live from inside ARB5's slot, so ARB5 "off" also skips it: ARB5's own shadow-equals-off proof
# pins the commitment off in both arms (test_twai_arb7b.py covers ARB7b); the same for the ARB7e pace policy
import twai_commit as CM  # noqa: E402
import twai_gaitrule as GTR  # noqa: E402
SH = [(PRO, "ARB5_MODE", "shadow"), (CM, "ARB7B_MODE", "off"), (GTR, "ARB7E_MODE", "off")]
OFF = [(PRO, "ARB5_MODE", "off"), (CM, "ARB7B_MODE", "off"), (GTR, "ARB7E_MODE", "off")]
scene(1, OFF)   # warm-up: wrappers that attach once per process (CLT1) are attached before the comparison
c1, c2 = scene(1, SH), scene(1, SH)
d = first_diff(c1, c2)
check("C1 control: scene 1 twice in shadow gives the same orders, marks, logs and state (the comparison can bite)",
      d is None and len(c1["fps"]) > 10, d)
_RES = PRO.resolve


def leaky(tac, st, groups, foes):
    _RES(tac, st, groups, foes)
    tac.notes["A1.1"] = "leak"   # a resolver that writes one display note: state only, no order


PRO.resolve = leaky
try:
    c3 = scene(1, SH)
finally:
    PRO.resolve = _RES
d3 = first_diff(c3, c1)
check("C1b negative control: a resolver that leaks one tac.notes entry (no order) is caught by the state "
      "comparison (%s)" % (d3 or "")[:60], d3 is not None and d3.startswith("fps") and c3["sent"] == c1["sent"])
bad, out, a5 = [], {}, {"ms": [], "tot": []}
for no in sorted(S.SCENES):
    r_sh = c1 if no == 1 else scene(no, SH)
    r_off = scene(no, OFF)
    out[no] = r_sh
    d = first_diff(r_sh, r_off)
    if d or not r_sh["sent"]:
        bad.append("scene %d: %s" % (no, d or "no ticks"))
    tac = r_sh["cmd"].tac
    a5["ms"] += list((tac.__dict__.get("_arb5") or {}).get("ms") or [])
    a5["tot"] += list(((tac.__dict__.get("_arb0c") or {}).get("ms") or {}).get("total") or [])
    if no == 1:
        off1 = r_off
check("C2 scenes 1 to 6: shadow equals off (sent orders, final orders, ARB0b gate marks, log lines without ARB5, "
      "ARB0c, CLT1, tactician and executor state every 15 ticks)", not bad, bad)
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
    got = []
    for pairs in (SH, OFF):
        with setting(pairs):
            ns[fn]()
        got.append(dict(CAP))
    d = first_diff(got[0], got[1])
    if d or not got[0]["sent"]:
        bad.append("%s: %s" % (fn, d or "no ticks"))
check("C3 kf1_replay scenes ARMY1, PKW2, ALN1, SPG1, GE6: shadow equals off (orders, marks, logs, state)", not bad,
      bad)
allg = [x for r in out.values() for x in r["logs"]]
props = {}
for r in out.values():
    for k, v in ((r["cmd"].tac.__dict__.get("_arb5") or {}).get("props") or {}).items():
        props[k] = props.get(k, 0) + v
check("C4 shadow output over the scenes: native proposals of both families (ARB7a; CX1 or F5), sample lines, one "
      "summary and go-live line per battle, executor rows counted (%s)" % props,
      props.get("ARB7a") and (props.get("CX1") or props.get("F5")) and any(x.startswith("ARB5: t=") for x in allg)
      and sum(x.startswith("ARB5 summary") for x in allg) == len(out) and any("exec rows B5" in x for x in allg)
      and sum(x.startswith("ARB5 go-live") for x in allg) == len(out), [x for x in allg if "ARB5" in x][:6])

# N6 scene: hastati A1.2 alone in contact with E1.2 (no reliever), a later writer (wrapped ARB0 meter, right before
# the slot) puts it in "PK1 back A1.2" to 80 m behind every tick; the NR1 and MK1 nets on "log" (they decide nothing)
HAS, SWORD = "Rom_Hastati", "Rom_Principes"


def n6_run(rule=None, live_nets=False, ticks=14):
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", HAS, 0, -20, men=150), u("A1.3", SWORD, 200, -60, men=150)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, 0, -14, men=160)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    upd = ARB.Meter.update

    def later_writer(self, tac, st, groups):
        for g in groups:
            if "A1.2" in (g.get("units") or ()):
                g["units"] = [x for x in g["units"] if x != "A1.2"]
        groups[:] = [g for g in groups if g.get("units")]
        groups.append({"name": "PK1 back A1.2", "units": ["A1.2"], "task": "move", "to": [0.0, -100.0]})
        return upd(self, tac, st, groups)

    rows = dict(LAD.LAD1_ROWS)
    if not live_nets:
        rows.update(NR1="log", MK1="log")
    ARB.Meter.update = later_writer
    if rule:
        PRO.register(*rule)
    try:
        with setting([(LAD, "LAD1_ROWS", rows)] + SH):
            run_sim(sim, ticks, "AI defender")
    finally:
        ARB.Meter.update = upd
        if rule:
            PRO.unregister(rule[0])
    return dict(CAP)


n_ok = n6_run()
s_ok = PRO.stats(n_ok["cmd"].tac)
c_ok = PRO.criteria(s_ok, owner_saw=True, game_test=True)
check("C5 N6 scene, nets NR1 and MK1 log-only, the right rules: net covered (ARB7a chosen whenever the net would "
      "hold, %s), budget ok, criteria ready with the owner rows set" % [r for r in c_ok["rows"]][:2],
      row(c_ok, "net covered") is True and s_ok["covered"] >= 2 and s_ok["missed"] == 0
      and row(c_ok, "budget") is True and c_ok["ready"], (s_ok, c_ok))
n_bad = n6_run(("wrong: ignores the melee family", lambda tac, uid, dim, cs, now: [
    c for c in cs if c["src"] not in ("ARB7a", "ARB3")]))   # GOLIVE1: the family is the may_leave stay and ARB3's claim
s_bad = PRO.stats(n_bad["cmd"].tac)
c_bad = PRO.criteria(s_bad, owner_saw=True, game_test=True)
gl = [x for x in n_bad["logs"] if x.startswith("ARB5 go-live")]
check("C6 N6: an injected wrong resolver rule (ignores the melee family) makes the criteria FAIL (missed %d) and "
      "the go-live line says so; the orders are the same as with the right rule (shadow)" % s_bad["missed"],
      s_bad["missed"] >= 2 and row(c_bad, "net covered") is False and not c_bad["ready"]
      and gl and "not ready" in gl[0] and "net covered FAIL" in gl[0] and n_bad["sent"] == n_ok["sent"],
      (s_bad, gl))
n_slow = n6_run(("slow", lambda tac, uid, dim, cs, now: (time.sleep(0.2), cs)[1]), ticks=10)
s_slow = PRO.stats(n_slow["cmd"].tac)
c_slow = PRO.criteria(s_slow, owner_saw=True, game_test=True)
n_live = n6_run(live_nets=True)
s_live = PRO.stats(n_live["cmd"].tac)
check("C7 N6: an injected slow rule (0.2 s) makes the budget row FAIL (p95 total %.0f ms); with the nets live the "
      "same scene counts the disagreements as 'net fired' (%d) and stays covered" % (
          s_slow["total_p95"] or -1, s_live["net"]), row(c_slow, "budget") is False and s_live["net"] >= 2
      and s_live["missed"] == 0 and s_live["covered"] >= 2, (s_slow, s_live))
check("C8 switch off: tac._prop holds no ARB5 record (ARB3 keeps the claims there), no tac._arb5, no ARB5 line, "
      "propose() records nothing (scene 1)",   # ARB3 04.12.: the claims live in tac._prop, changed on purpose
      all(set(d) <= {"claim"} for d in (off1["cmd"].tac.__dict__.get("_prop") or {}).values())
      and "_arb5" not in off1["cmd"].tac.__dict__
      and not any(x.startswith("ARB5") for x in off1["logs"]))
tn = Tac(100)
grpn = [{"name": "PK1 back A1.2", "units": ["A1.2"], "task": "move", "to": [0, -80]}]
PRO.resolve(tn, st_at(100, field=False), grpn, [])
PRO.exec_mark(tn, Ex({"tick": 100, "ev": {("A1.5", "B5"): ("evade", "E1.3", None)}}), st_at(100, field=False), {})
PRO.post(tn, Ex(), st_at(100, field=False), {})
src_t = inspect.getsource(T.Tactician.step)
check("C9 pa1_field false (sieges, streets): resolve, exec_mark and post do nothing; the slot sits on the field "
      "path after the siege returns of Tactician.step", "_arb5" not in tn.__dict__ and "_prop" not in tn.__dict__
      and not tn.lines and src_t.index("siege_finish(") < src_t.index("PRO.resolve("))
lines = src_t.split("\n")
i_m = [i for i, x in enumerate(lines) if "ARB.meter(self).update" in x][0]
i_r = [i for i, x in enumerate(lines) if "PRO.resolve(" in x][0]
i_a = [i for i, x in enumerate(lines) if "ABLL.late(" in x][0]
src_c = inspect.getsource(G2.Commander.tick)
src_close = inspect.getsource(G2.Commander.close)
src_ml = inspect.getsource(__import__("twai_mayleave")._hold)
src_rt = inspect.getsource(__import__("twai_ridertable"))
check("C10 hooks: the Tactician slot (2 lines) after the ARB0 meter and before the ABL1 block; Commander.tick "
      "exec_mark before ZR1's flush and post before ARB.sent; summary in Commander.close; native calls in "
      "may_leave and the rider table (contact_out 3, rider_rule 3)",
      i_m < i_r < i_a and i_r - i_m <= 3 and src_c.index("PRO.exec_mark(") < src_c.index("ZR.flush(")
      and src_c.index("PRO.post(") < src_c.index("ARB.sent(") and "PRO.summary(self.tac)" in src_close
      and "propose(" in src_ml and src_rt.count("_arb5(tac, u, now,") - src_rt.count("def _arb5(") == 6, (i_m, i_r, i_a))
p95_own = PRO._p95(a5["ms"]) if a5["ms"] else -1
p95_tot = PRO._p95(a5["tot"]) if a5["tot"] else -1
check("C11 step time over the six scenes: ARB5 own p95 %.2f ms (at most 5), step p95 total %.0f ms (at most "
      "150, N6)" % (p95_own, p95_tot), 0 <= p95_own <= 5.0 and 0 <= p95_tot <= PRO.ARB5_BUDGET_MS)

ARB.sent = _SENT
if fails:
    print("RESULT arb5: %d FAILED of %d: %s" % (len(fails), N[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT arb5: OK (%d checks)" % N[0])
