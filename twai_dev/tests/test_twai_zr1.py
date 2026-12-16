"""test_twai_zr1.py - ZR1: Z15b made visible as a ladder row (stage 1, log only), B5/B7/B8 logged (twai_z15row.py).

Direct executor situations from G15 (as test_twai_z15b.py section 8) for the 60 m branch, the 80 m cycle branch and
B5, B7, B8; the Commander flush into tac._rx with a real Tactician; full steps of the real Commander over the scene
sims 1 to 6 (twai_scene) with ZR1 on and off: the sent lines are equal on every tick. Scene 4 is the full-step G15
guard: a rider or skirmisher that cannot outrun an enemy rider turns to fight it (Z15b 60 m), the ladder gets the
executor row and the post rows keep the executor's order.
Start: python twai_dev\\tests\\test_twai_zr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old forecast, CS1 and CMD4 bars (FC 1.2 / 2.0, CS1 2.0, CMD4 1.5); the live KU1 bars are tested in test_twai_ku1_live_1512
# REPLY1 pin: F3 compares ZR1 on and off by log lines; REPLY1 changes scene 4 so an ARB5 line carries the exec note
__import__("twai_reply").REPLY1_ON = False
import ast
import inspect
import os
import re
import sys

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

import twai_arbiter as ARB  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_ladder as LAD  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_z15row as ZR  # noqa: E402

ZR.ZR2_ON = False   # ZR2 pinned off: this test proves ZR1 = log only over today's Z15b (as test_twai_lad1 pins LAD2)
import twai_planside as _HSD  # noqa: E402
_HSD.HSD1_ON = False   # HSD1 fix 06.12. (hammer sides by position): scene 3 swaps A1.6 to the right hammer, the course
#   reaches t=213 where an executed ARB5 sample of A1.4 (CX1 stay on E1.5) meets ZR1's Z15b exec row, so its suffix
#   '[exec Z15b stay]' shows only with ZR1 on (F5 {3: 'logs'}; sent lines equal); off: logs equal; pinned off
fails = []
N = [0]
DB = S.DB


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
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


# ---------------------------------------------------------------- direct executor situations (G15)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def state(pos, tick, field=True, men=None):
    us = [unit(k, x, z, (men or {}).get(k, 150)) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "pa1_field": field}


BASE = {"A1.1": (0, -220), "A1.4": (0, -150)}
SPEEDS = T.Tactician(DB).speed_table(state(dict(BASE, **{"A1.5": (100, -100), "E1.1": (140, -100),
                                                          "E1.2": (42, 28), "E1.3": (0, -110), "E1.4": (140, -60)}), 1))


def run_ex(groups, pos, ticks, field=True, men=None):
    """Fresh executor over ticks -> (orders per tick, status per tick, mem of the units, executor)."""
    ex = X.Executor()
    st = state(pos, ticks[0], field, men)
    ex.set_plan({"groups": groups, "speeds": SPEEDS}, st)
    out, stat = [], []
    for k in ticks:
        st["tick"] = k
        out.append(ex.step(st))
        stat.append(dict(ex.status))
    mem = dict((u, dict((key, v) for key, v in m.items() if key in ("retreat", "cyc", "contact", "target", "engaged")))
               for u, m in ex.mem.items())
    return out, stat, mem, ex, st


def on_off(groups, pos, ticks, field=True, men=None):
    on = run_ex(groups, pos, ticks, field, men)
    with setting([(ZR, "ZR1_ON", False)]):
        off = run_ex(groups, pos, ticks, field, men)
    return on, off, on[:3] == off[:3]


def ev(ex):
    return dict((ex.__dict__.get("_zr1q") or {}).get("ev") or {})


class Tac:
    """Minimal tactician stand-in for flush (tick, log)."""
    def __init__(self, tick):
        self.tick, self.lines = tick, []

    def log(self, text):
        self.lines.append(text)


print("--- A. module and ladder row")
src = inspect.getsource(ZR)
top = [n for n in ast.parse(src).body if isinstance(n, (ast.Import, ast.ImportFrom))]
check("A1 ZR1_ON default True, Z15b rows fight and stay in twai_z15row.CASES and twai_ladder.EXEC; no module level "
      "import of twai_exec or twai_tactics", ZR.ZR1_ON is True and ZR.CASES["Z15b"] == ("fight", "stay")
      and LAD.EXEC.get("Z15b") == ("fight", "stay")
      and not any(a.name in ("twai_exec", "twai_tactics") for n in top for a in getattr(n, "names", [])),
      (ZR.CASES, getattr(LAD, "EXEC", None)))

print("--- B. Z15b 60 m branch (keep_range reflex)")
G60 = [{"name": "Claude: A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "keep_range_m": 70}]
P60 = dict(BASE, **{"A1.5": (100, -100), "E1.1": (140, -100)})
on, off, same = on_off(G60, P60, [330])
e = ev(on[3])
check("B1 A1.5 turns on the faster E1.1 at 40 m (attack) and the executor records Z15b fight with the executor's "
      "NO_EVADE_M (%s)" % e, on[0][0]["A1.5"][:2] == ("attack", "E1.1")
      and e.get(("A1.5", "Z15b")) == ("fight", "E1.1", X.NO_EVADE_M), (on[0][0]["A1.5"], e))
check("B2 ZR1 off: the same order, status and executor memory (m['retreat']), nothing recorded", same
      and not ev(off[3]), (on[:3], off[:3], ev(off[3])))
tac = T.Tactician(DB, log=None)
lines = []
tac.log = lines.append
tac.tick = 330
ZR.flush(tac, on[3], on[4])
rx = (tac.__dict__.get("_rx") or {}).get("A1.5") or {}
check("B3 flush: tac._rx gets the executor row Z15b fight (until = now) and one 'ZR1:' line with the 60 m radius "
      "(%s)" % lines[:1], rx.get("Z15b", (None,))[:2] == ("fight", 330) and LAD.active(tac, "A1.5", 330)
      == [("Z15b", "fight", 330)] and len([x for x in lines if x.startswith("ZR1: t=330 A1.5 Z15b")]) == 1
      and ("radius %.0f m" % X.NO_EVADE_M) in lines[0] and not ev(on[3]), (rx, lines))
check("B4 the entry ends with the decision: at the next tick it is no longer active", LAD.active(tac, "A1.5", 331) == [],
      LAD.active(tac, "A1.5", 331))

print("--- C. Z15b 80 m branch (cavalry cycle)")
GC = [{"name": "c", "units": ["A1.5"], "task": "attack", "target": "E1.2"}]
PC = dict(BASE, **{"A1.5": (40, 20), "E1.2": (42, 28), "E1.1": (60, -20)})
TK = list(range(340, 352))
on, off, same = on_off(GC, PC, TK)
e = ev(on[3])
r80 = X.NO_EVADE_M + 20   # the executor's cycle radius (cycle_order: NO_EVADE_M + 20)
check("C1 the rider stays in melee with E1.2 (E1.1 at 45 m would catch it) and the executor records Z15b stay with "
      "the cycle radius (%s)" % e, on[0][-1]["A1.5"][:2] == ("attack", "E1.2") and "stays in melee" in on[1][-1]["A1.5"]
      and e.get(("A1.5", "Z15b")) == ("stay", "E1.1", r80) and "NO_EVADE_M + 20" in inspect.getsource(
          X.Executor.cycle_order), (on[0][-1], on[1][-1], e))
check("C2 ZR1 off: the same orders, status and cycle memory (m['cyc'], m['contact']) on all 12 ticks", same,
      (on[2], off[2]))
tac = Tac(351)
ZR.flush(tac, on[3], on[4])
check("C3 flush: Z15b stay in tac._rx and a 'ZR1:' line with the 80 m radius (%s)" % tac.lines[:1],
      LAD.active(tac, "A1.5", 351) == [("Z15b", "stay", 351)] and ("radius %.0f m" % r80) in tac.lines[0]
      and "keeps the melee" in tac.lines[0], (tac.__dict__, tac.lines))

print("--- D. B5 evade, B7 own slot defence, B8 retarget (A6: logged, executor keeps them)")
GB5 = [dict(G60[0], target="E1.4")]
on, off, same = on_off(GB5, dict(BASE, **{"A1.5": (100, -100), "E1.4": (140, -100)}), [330])
check("D1 B5: against slower foot skirmishers the rider evades (move) and B5 evade is recorded; ZR1 off the same",
      on[0][0]["A1.5"][0] == "move" and ev(on[3]).get(("A1.5", "B5"), ("",))[0] == "evade" and same,
      (on[0][0], ev(on[3])))
GB7 = [{"name": "line", "units": ["A1.4"], "task": "halt", "engage_within_m": 60}]
on, off, same = on_off(GB7, dict(BASE, **{"E1.3": (0, -110)}), [100, 101])
check("D2 B7: a halting unit attacks an enemy inside engage_within_m and B7 defend is recorded on both ticks (new "
      "and kept target); ZR1 off the same", on[0][1]["A1.4"][:2] == ("attack", "E1.3")
      and ev(on[3]).get(("A1.4", "B7")) == ("defend", "E1.3", None) and same, (on[0], ev(on[3])))
GB8 = [{"name": "c", "units": ["A1.4"], "task": "attack", "target": "E1.2", "on_target_lost": "nearest"}]
P8 = dict(BASE, **{"E1.2": (0, -60), "E1.3": (60, -120)})
on, off, same = on_off(GB8, P8, [100], men={"E1.2": 0})
check("D3 B8: the target is dead, the unit retargets to the nearest enemy and B8 retarget is recorded; ZR1 off the "
      "same", on[0][0]["A1.4"][:2] == ("attack", "E1.3") and ev(on[3]).get(("A1.4", "B8")) == ("retarget", "E1.3", None)
      and same, (on[0][0], ev(on[3])))


def lost(zr1):
    """on_target_lost halt: the plan is set while E1.2 lives, it dies before the next tick."""
    with setting([(ZR, "ZR1_ON", zr1)]):
        ex = X.Executor()
        st = state(P8, 100)
        ex.set_plan({"groups": [dict(GB8[0], on_target_lost="halt")], "speeds": SPEEDS}, st)
        ex.step(st)
        st["tick"] = 101
        st["by_id"]["E1.2"]["men"] = 0
        return ex.step(st), dict(ex.status), ev(ex)


a, b = lost(True), lost(False)
check("D4 B8: on_target_lost halt, the target dies, the unit holds and B8 hold is recorded; ZR1 off the same (%s)"
      % a[1].get("A1.4"), a[0]["A1.4"][0] == "halt" and a[2].get(("A1.4", "B8"), ("",))[0] == "hold"
      and a[:2] == b[:2] and not b[2], (a, b))

print("--- E. field only, rate limit, LAD1 off, never raises")
on, off, same = on_off(G60, P60, [330], field=False)
tac = Tac(330)
ZR.flush(tac, on[3], on[4])
check("E1 pa1_field false (sieges, streets): the same order, nothing recorded, no tac._rx, no line", same
      and not ev(on[3]) and on[0][0]["A1.5"][:2] == ("attack", "E1.1") and not tac.__dict__.get("_rx")
      and not tac.lines, (ev(on[3]), tac.__dict__))
ex = X.Executor()
tac = Tac(0)
st = {"tick": 0, "pa1_field": True, "by_id": {}}
for k in range(0, 70):
    st["tick"] = tac.tick = k
    ZR.rec(ex, st, "A1.5", "Z15b", "fight", "E1.1" if k < 3 or k > 14 else "E1.3", 60.0)
    ZR.flush(tac, ex, st)
zl = [x for x in tac.lines if x.startswith("ZR1: t=")]
sm = [x for x in tac.lines if x.startswith("ZR1: exec rows")]
check("E2 rate limit: a line on a (row, foe) change at most every ZR1_LOG_S s (t=0 E1.1, the change to E1.3 at t=3 "
      "waits to t=10, the change back at t=15 to t=20), one count line after ZR1_SUM_S s (%s)" % [x[:22] for x in zl],
      [x.split()[1] for x in zl] == ["t=0", "t=10", "t=20"]
      and len(sm) == 1 and "Z15b fight 61" in sm[0], tac.lines)
tac = Tac(5)
ex = X.Executor()
ZR.rec(ex, {"tick": 4, "pa1_field": True}, "A1.5", "Z15b", "fight", "E1.1", 60.0)
ZR.flush(tac, ex, {"tick": 5, "pa1_field": True, "by_id": {}})
check("E3 a buffer from an older tick is not flushed (no ladder entry, no line)", not tac.__dict__.get("_rx")
      and not tac.lines, tac.__dict__)
with setting([(LAD, "LAD1_ON", False)]):
    tac = Tac(7)
    ex = X.Executor()
    ZR.rec(ex, {"tick": 7, "pa1_field": True}, "A1.5", "Z15b", "fight", "E1.1", 60.0)
    ZR.flush(tac, ex, {"tick": 7, "pa1_field": True, "by_id": {}})
check("E4 LAD1 off: twai_ladder.note stays silent (no tac._rx), the ZR1 line still comes (own switch)",
      not tac.__dict__.get("_rx") and len(tac.lines) == 1 and tac.lines[0].startswith("ZR1: t=7"), tac.__dict__)


class Boom:
    def log(self, text):
        raise RuntimeError("log broken")


boom = []
try:
    ZR.rec(None, {"tick": 1, "pa1_field": True}, "A1.5", "Z15b", "fight")
    ZR.rec(type("E", (), {"status": None})(), {"tick": 1, "pa1_field": True}, "A1.5", "B5", None, "E1.1")
    ex = X.Executor()
    ZR.rec(ex, {"tick": 1, "pa1_field": True}, "A1.5", "Z15b", "fight", "E1.1", 60.0)
    ZR.flush(Boom(), ex, {"tick": 1, "pa1_field": True, "by_id": {}})
    ZR.flush(Tac(1), ex, {"tick": 1, "pa1_field": True, "by_id": None})
    ZR.flush(Tac(1), None, {"tick": 1, "pa1_field": True})
except Exception as exc:  # noqa: BLE001
    boom.append(repr(exc))
check("E5 rec and flush never raise (no executor, no status, a broken log, broken state)", not boom, boom)

print("--- F. full steps: the real Commander over the scene sims, ZR1 on and off")
CAP = {}
_MARK, _SENT = ARB.mark, ARB.sent


def mark_spy(tac, gate, orders):
    if gate == "exec":
        CAP["exec"] = dict(orders or {})
    return _MARK(tac, gate, orders)


def sent_spy(tac, st, orders):
    CAP["final"] = dict(orders or {})
    return _SENT(tac, st, orders)


ARB.mark, ARB.sent = mark_spy, sent_spy


def run_sim(sim, ticks, ai_role="AI attacker"):
    """Real Commander over a SceneSim (as test_twai_lad1.run_sim) -> dict(sent, logs, z15b, kept, rx)."""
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
    seq, sent, z15, kept, rx = 1000, [], 0, [], set()
    for _i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        CAP.clear()
        lines = cmd.tick(st) or []
        sent.append(tuple(lines))
        for uid, e in (cmd.tac.__dict__.get("_rx") or {}).items():
            if "Z15b" in e:
                rx.add((uid, e["Z15b"][0]))
                if e["Z15b"][1] == st.get("tick"):   # noted this tick
                    z15 += 1
                    kept.append(CAP.get("exec", {}).get(uid) == CAP.get("final", {}).get(uid))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    return {"sent": sent, "logs": logs, "z15b": z15, "kept": kept, "rx": rx}


def scene(no, zr1=True):
    name, build, ticks = S.SCENES[no]
    with setting([(ZR, "ZR1_ON", zr1)]):
        sim, role = build()
        return run_sim(sim, ticks, role)


# GOLIVE1: the PT1 ask "Plan task broken" carries the wall clock (twai_plancheck.ask): masked before comparing
CLOCK = re.compile(r"\b\d\d:\d\d:\d\d\b")


def quiet(logs):
    return [CLOCK.sub("hh:mm:ss", x) for x in logs if not x.startswith(("ZR1", "LAD1", "ARB0c", "CLT1"))]


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a["sent"], b["sent"])):
        if x != y:
            return "tick %d: %s vs %s" % (i, sorted(set(x) - set(y))[:2], sorted(set(y) - set(x))[:2])
    return None if len(a["sent"]) == len(b["sent"]) else "length"


on4, off4 = scene(4, True), scene(4, False)
zl = [x for x in on4["logs"] if x.startswith("ZR1: t=") and " Z15b " in x]
check("F1 G15 full-step guard (scene 4): a unit that cannot outrun an enemy rider turns to fight it, Z15b fight is "
      "noted in tac._rx and logged with the executor's 60 m (%d unit ticks, %s)" % (on4["z15b"], zl[:1]),
      on4["z15b"] > 0 and any(r == "fight" for _u, r in on4["rx"]) and zl
      and all(("radius %.0f m" % X.NO_EVADE_M) in x for x in zl if "fight" in x), (on4["rx"], zl[:3]))
check("F2 post rows yield to the Z15b row: on every Z15b tick the sent order of that unit equals the executor's "
      "order (%d of %d)" % (sum(on4["kept"]), len(on4["kept"])), on4["kept"] and all(on4["kept"]), on4["kept"])
check("F3 scene 4 ZR1 on vs off: the sent lines are equal on every tick, the other log lines too; off: no ZR1 line "
      "and no Z15b entry", first_diff(on4, off4) is None and quiet(on4["logs"]) == quiet(off4["logs"])
      and not [x for x in off4["logs"] if x.startswith("ZR1")] and not off4["rx"], first_diff(on4, off4))
check("F4 scene 4 logs B5 evade from the executor (A6) and a count line", any(" B5 evades " in x for x in on4["logs"])
      and any(x.startswith("ZR1: exec rows") for x in on4["logs"]), [x for x in on4["logs"] if x.startswith("ZR1")][:4])
diffs = {}
for no in (1, 2, 3, 5, 6):
    a, b = scene(no, True), scene(no, False)
    d = first_diff(a, b) or (None if quiet(a["logs"]) == quiet(b["logs"]) else "logs")
    if d:
        diffs[no] = d
check("F5 scenes 1, 2, 3, 5, 6 ZR1 on vs off: the sent lines and the other log lines are equal on every tick",
      not diffs, diffs)
ARB.mark, ARB.sent = _MARK, _SENT

print()
print("RESULT %s: %d checks, %d errors" % ("OK" if not fails else "FAILED", N[0], len(fails)))
sys.exit(len(fails))
