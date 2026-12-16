"""test_twai_zr2.py - ZR2: Z15b decided by the ladder (stage 2, owner A6 and H), twai_z15row.verdict.

Direct executor situations (as test_twai_zr1.py) for the 60 m keep_range branch and the 80 m cycle branch: riders keep
today's catcher (H: 60 m, 80 m), a foot missile gets the LAD2 band (turn under 20 m, run over 30 m, keep the last
choice between) and m["retreat"] / m["cyc"] follow the verdict; gates (field, LAD1, switch, no unit data); never
raises; the "ZR2:" lines. Full steps of the real Commander over SceneSims: the G15 guard (a javelin rider with
keep_range_m never shows its back to a faster shock rider within 60 m, ZR2 on and off equal), the foot missile band
in a full step, scene 4 (javelin rider Z15b fight at 60 m, slingers run at 59 m), and scenes 1 to 6: with the band set
to today's 60 m every sent line equals ZR2 off; with the owner band only scene 4 changes, first at the slingers.
Start: python twai_dev\\tests\\test_twai_zr2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old forecast, CS1 and CMD4 bars (FC 1.2 / 2.0, CS1 2.0, CMD4 1.5), the slingers' run from the catcher is judged by the old forecast bar; the live KU1 bars are tested in test_twai_ku1_live_1512
# REPLY1 pin: scene 4 F4 needs the lone javelin hammer A1.2 near the faster E1.2; REPLY1 holds it (no wing hammer, 0.45)
__import__("twai_reply").REPLY1_ON = False
# ARB5 rider pin: scene 4 F4 needs CH1 to hold A1.2 so Z15b turns it on E1.2 at t=140; the rider resolver lets the
# hammer charge E1.2 already at t=133 (same target, no Z15b tick). The rider family is tested in test_twai_arb5_rider.py
__import__("twai_propose").ARB5_RIDER_LIVE_ON = False
import ast
import inspect
import math
import os
import sys

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import
__import__("twai_strength").STR1_GLOBAL_ON = False   # pinned (STR1b 09.12.): exact old ZR2 scenes measured on cost ratios

S.ensure_hashseed()   # deterministic scene runs (set order of unit ids decides ties), as test_twai_lad1

import twai_arbiter as ARB  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_ladder as LAD  # noqa: E402
import twai_ladrules as LR  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_turnchaser as TC  # noqa: E402
import twai_z15row as ZR  # noqa: E402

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


# ---------------------------------------------------------------- direct executor situations
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf")}


def unit(uid, x, z):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 150, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def state(pos, tick, field=True, db=True):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "pa1_field": field}
    if db:
        st["pj2_db"] = DB   # the tactician's unit data, as twai_pilanow.mark sets it before ex.step
    return st


BASE = {"A1.1": (0, -220), "A1.4": (0, -150)}
SPEEDS = T.Tactician(DB).speed_table(state(dict(BASE, **{"A1.5": (100, -100), "A1.6": (100, -100),
                                                          "E1.1": (140, -100), "E1.2": (42, 28)}), 1))
GF6 = [{"name": "Claude: A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.2", "keep_range_m": 70}]
PF6 = dict(BASE, **{"A1.6": (100, -100), "E1.2": (100, 120), "E1.1": (145, -100)})


def foot_run(gaps, field=True, db=True, ex=None, t0=500, step=1, replan_at=None):
    """Foot missile A1.6 against the rider E1.1 at the given centre gaps (one per tick) -> list of
    (order, m["retreat"], status, ZR1 queue entry of Z15b), executor."""
    ex = ex or X.Executor()
    st = state(PF6, t0, field, db)
    ex.set_plan({"groups": GF6, "speeds": SPEEDS}, st)
    out = []
    for i, d in enumerate(gaps):
        if replan_at is not None and i == replan_at:
            ex.set_plan({"groups": GF6, "speeds": SPEEDS}, st)   # a new plan clears ex.mem (m["retreat"])
        st["tick"] = t0 + i * step
        a = st["by_id"]["A1.6"]
        a["x"], a["z"] = 100.0, -100.0
        e = st["by_id"]["E1.1"]
        e["x"], e["z"] = 100.0 + d, -100.0
        o = ex.step(st)["A1.6"]
        q = ((ex.__dict__.get("_zr1q") or {}).get("ev") or {}).get(("A1.6", "Z15b"))
        out.append((o, ex.mem["A1.6"]["retreat"], ex.status.get("A1.6"), q))
    return out, ex, st


def kinds(res):
    return ["fight" if o[0] == "attack" and o[1] == "E1.1" else o[0] for o, _r, _s, _q in res]


class Tac:
    """Minimal tactician stand-in for flush (tick, log)."""
    def __init__(self, tick):
        self.tick, self.lines = tick, []

    def log(self, text):
        self.lines.append(text)


print("--- A. module, values and hooks")
src = inspect.getsource(ZR)
top = [n for n in ast.parse(src).body if isinstance(n, (ast.Import, ast.ImportFrom))]
check("A1 ZR2_ON default True; band() = (TP1_TURN_M, LAD2_RUN_M) = (20, 30); MISSILE_FOOT = TP1b's roles; ZR1 rows and "
      "twai_ladder.EXEC unchanged; no module level import of twai_exec or twai_tactics",
      ZR.ZR2_ON is True and ZR.band() == (TC.TP1_TURN_M, LR.LAD2_RUN_M) == (20.0, 30.0)
      and tuple(ZR.MISSILE_FOOT) == tuple(TC.MISSILE_FOOT) and LAD.EXEC.get("Z15b") == ("fight", "stay")
      and not any(a.name in ("twai_exec", "twai_tactics") for n in top for a in getattr(n, "names", [])),
      (ZR.band(), ZR.MISSILE_FOOT, LAD.EXEC))
uo, co = inspect.getsource(X.Executor.unit_order), inspect.getsource(X.Executor.cycle_order)
tick_src = inspect.getsource(G2.Commander.tick)
check("A2 hooks: one ZR.verdict call behind ZR.ZR2_ON in each executor Z15b branch (unit_order 'fight', cycle_order "
      "'stay'); the Commander flush runs with ZR1 or ZR2 on",
      uo.count("ZR.verdict(") == 1 and '"fight")' in uo and co.count("ZR.verdict(") == 1 and '"stay")' in co
      and uo.count("if ZR.ZR2_ON and catcher is not None") == 1 and co.count("if ZR.ZR2_ON and catcher is not None") == 1
      and "if ZR.ZR1_ON or ZR.ZR2_ON:" in tick_src, (uo.count("ZR.verdict("), co.count("ZR.verdict(")))

print("--- B. riders keep Z15b's 60 m and 80 m (owner H)")
G60 = [{"name": "Claude: A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "keep_range_m": 70}]
P60 = dict(BASE, **{"A1.5": (100, -100), "E1.1": (145, -100), "E1.2": (42, 28)})


def rider(groups, pos, ticks):
    ex = X.Executor()
    st = state(pos, ticks[0])
    ex.set_plan({"groups": groups, "speeds": SPEEDS}, st)
    out = []
    for k in ticks:
        st["tick"] = k
        out.append((ex.step(st), dict(ex.status), {u: dict((key, v) for key, v in m.items() if key in (
            "retreat", "cyc", "contact")) for u, m in ex.mem.items()}))
    return out, ex


r_on, ex_on = rider(G60, P60, [330])
with setting([(ZR, "ZR2_ON", False)]):
    r_off, _x = rider(G60, P60, [330])
check("B1 60 m branch: the javelin rider A1.5 turns on the faster E1.1 at 45 m (attack, melee), m['retreat'] False; "
      "ZR2 off the same order, status and memory; no ZR2 band verdict for a rider",
      r_on[0][0]["A1.5"][:2] == ("attack", "E1.1") and r_on[0][2]["A1.5"]["retreat"] is False and r_on == r_off
      and not (ex_on.__dict__.get("_zr2") or {}).get("ev"), (r_on, r_off))
GC = [{"name": "c", "units": ["A1.5"], "task": "attack", "target": "E1.2"}]
PC = dict(BASE, **{"A1.5": (40, 20), "E1.2": (42, 28), "E1.1": (60, -20)})
c_on, _x = rider(GC, PC, list(range(340, 352)))
with setting([(ZR, "ZR2_ON", False)]):
    c_off, _x = rider(GC, PC, list(range(340, 352)))
check("B2 80 m cycle branch: the rider stays in melee with E1.2 (E1.1 at 45 m), m['cyc'] never 'out'; ZR2 off the same "
      "orders, status and cycle memory on all 12 ticks", c_on[-1][0]["A1.5"][:2] == ("attack", "E1.2")
      and "stays in melee" in c_on[-1][1]["A1.5"] and all(m["A1.5"].get("cyc") != "out" for _o, _s, m in c_on)
      and c_on == c_off, (c_on[-1], c_off[-1]))

print("--- C. foot missiles: the LAD2 band (run over 30 m, turn under 20 m, keep the choice between)")
res, ex6, st6 = foot_run([45])
with setting([(ZR, "ZR2_ON", False)]):
    res_off, _x, _s = foot_run([45])
check("C1 a foot missile at 45 m runs (B5 evade, move, m['retreat'] True); today (ZR2 off) it turned at 60 m (attack "
      "E1.1, m['retreat'] False)", res[0][0][0] == "move" and res[0][1] is True and res[0][3] is None
      and res_off[0][0][:2] == ("attack", "E1.1") and res_off[0][1] is False, (res[0], res_off[0]))
res, ex6, st6 = foot_run([15])
check("C2 at 15 m it turns: attack E1.1 without melee (it shoots), m['retreat'] False, the ZR1 row gets the band "
      "radius 20 m", res[0][0] == ("attack", "E1.1", None) and res[0][1] is False
      and res[0][3] == ("fight", "E1.1", 20.0), res[0])
res, ex6, st6 = foot_run([45, 25, 15, 25, 28, 35])
check("C3 hysteresis 45 -> 25 -> 15 -> 25 -> 28 -> 35 m: run, keeps running, turns, keeps the turn, keeps it, runs; "
      "m['retreat'] follows the verdict (%s)" % kinds(res),
      kinds(res) == ["move", "move", "fight", "fight", "fight", "move"]
      and [r for _o, r, _s, _q in res] == [True, True, False, False, False, True], [(k, r) for k, (_o, r, _s, _q)
                                                                                     in zip(kinds(res), res)])
res, _x, _s = foot_run([25])
res2, _x, _s = foot_run([15, 25], replan_at=1)
check("C4 inside the band without a choice it runs (it came in running); a new plan (ex.mem cleared) keeps the last "
      "choice (ex._zr2), so the turn holds", kinds(res) == ["move"] and kinds(res2) == ["fight", "fight"],
      (kinds(res), kinds(res2)))
res, _x, _s = foot_run([15, 25], step=ZR.ZR2_KEEP_S + 1)
check("C5 a choice older than ZR2_KEEP_S s does not count: 15 m, then 25 m %d s later runs" % (ZR.ZR2_KEEP_S + 1),
      kinds(res) == ["fight", "move"], kinds(res))

print("--- D. gates and never raises")
res, ex6, _s = foot_run([45], field=False)
check("D1 pa1_field false (sieges, streets): today's turn at 45 m, no ZR2 verdict", kinds(res) == ["fight"]
      and not (ex6.__dict__.get("_zr2") or {}).get("ev"), (kinds(res), ex6.__dict__.get("_zr2")))
with setting([(LAD, "LAD1_ON", False)]):
    res, ex6, _s = foot_run([45])
res2, ex2, _s = foot_run([45], db=False)
check("D2 LAD1 off (no ladder) and no unit data (st['pj2_db'] missing): today's turn at 45 m", kinds(res) == ["fight"]
      and kinds(res2) == ["fight"] and not (ex6.__dict__.get("_zr2") or {}).get("ev"), (kinds(res), kinds(res2)))
with setting([(ZR, "ZR2_ON", False)]):
    res, ex6, _s = foot_run([45, 25, 15, 25, 35])
check("D3 ZR2 off: today's turn on every tick within 60 m, no ex._zr2", kinds(res) == ["fight"] * 5
      and "_zr2" not in ex6.__dict__, kinds(res))


def bad_band():
    raise RuntimeError("band broken")


boom = []
try:
    with setting([(ZR, "band", bad_band)]):
        res, ex6, st6 = foot_run([45])
    tac = Tac(500)
    ZR.flush(tac, ex6, st6)
    ZR.flush(tac, ex6, st6)
    v1 = ZR.verdict(None, st6, None, {"id": "E1.1"}, "fight")
    v2 = ZR.verdict(X.Executor(), {"tick": 1, "pa1_field": True, "pj2_db": DB}, {"id": "A1.6", "kind": "ranged",
                                                                                 "type": TYPES["A1.6"][0]},
                    {"id": "E1.1"}, "fight")
    ZR.flush(Tac(1), X.Executor(), {"tick": 1, "pa1_field": True, "by_id": None})
    ZR.flush(Tac(1), ex6, None)
except Exception as exc:  # noqa: BLE001
    boom.append(repr(exc))
    tac, v1, v2 = Tac(0), None, None
check("D4 never raises: a broken band gives today's turn and one 'ZR2 error' line per battle; broken units and "
      "states return the executor's catcher", not boom and kinds(res) == ["fight"]
      and len([x for x in tac.lines if x.startswith("ZR2 error")]) == 1 and v1 == {"id": "E1.1"}
      and v2 == {"id": "E1.1"}, (boom, tac.lines, v1, v2))

print("--- E. lines and the ladder row")
res, ex6, st6 = foot_run([45])
tac = Tac(500)
ZR.flush(tac, ex6, st6)
z2 = [x for x in tac.lines if x.startswith("ZR2:")]
check("E1 a run verdict: one 'ZR2:' line (runs from catcher E1.1 at 45 m, over 30 m), the ZR1 B5 evade line, no Z15b "
      "entry in tac._rx (%s)" % z2[:1], len(z2) == 1 and "A1.6 foot missile runs from catcher E1.1 at 45 m" in z2[0]
      and "over 30 m" in z2[0] and any(" B5 evades " in x for x in tac.lines)
      and not LAD.active(tac, "A1.6", 500), tac.lines)
ex6 = X.Executor()
tac = Tac(0)
for i, d in enumerate([45, 44, 25, 15, 14, 25]):
    _r, ex6, st6 = foot_run([d], ex=ex6, t0=600 + i)
    tac.tick = 600 + i
    ZR.flush(tac, ex6, st6)
z2 = [x for x in tac.lines if x.startswith("ZR2:")]
z1 = [x for x in tac.lines if x.startswith("ZR1: t=603 A1.6 Z15b")]
check("E2 a line per (choice, catcher) change at most every ZR2_LOG_S s (t=600 run; the turn at t=603 waits for the "
      "rate limit); the ZR1 Z15b line of the turn shows the 20 m radius and 'ladder decides (ZR2)'; tac._rx gets Z15b "
      "fight (%s)" % [x[:30] for x in z2], len(z2) == 1 and z2[0].startswith("ZR2: t=600 A1.6") and len(z1) == 1
      and "radius 20 m" in z1[0] and "ladder decides (ZR2)" in z1[0]
      and LAD.active(tac, "A1.6", 605) == [("Z15b", "fight", 605)], (z2, z1, tac.__dict__.get("_rx")))
with setting([(ZR, "ZR1_ON", False)]):
    res, ex6, st6 = foot_run([15])
    tac = Tac(500)
    ZR.flush(tac, ex6, st6)
check("E3 ZR1 off, ZR2 on: ZR2 still decides (turn at 15 m) and logs its line; no ZR1 line and no tac._rx entry",
      kinds(res) == ["fight"] and len(tac.lines) == 1 and tac.lines[0].startswith("ZR2: t=500 A1.6 foot missile turns")
      and not tac.__dict__.get("_rx"), tac.lines)

print("--- F. full steps: the real Commander over SceneSims")
CAP = {}
_MARK, _SENT = ARB.mark, ARB.sent


def mark_spy(tac, gate, orders):
    if gate == "exec":
        CAP["exec"] = dict(orders or {})
    return _MARK(tac, gate, orders)


def sent_spy(tac, st, orders):
    CAP["final"] = dict(orders or {})
    return _SENT(tac, st, orders)


def run_sim(sim, ticks, ai_role="AI attacker", watch=None, inject=None):
    """Real Commander over a SceneSim -> dict(sent [(tick, lines)], logs, z15b, kept, rx, seen [(tick, d, exec order,
    final order, standing order, rider routs)] for watch = (own unit, enemy rider))."""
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
    if inject is not None:   # the unit's own keep_range group (as a shoot job or Claude's directive gives it)
        real = cmd.ex.set_plan
        uid, grp = inject

        def set_plan(plan, st):
            gs = [dict(g, units=[x for x in g.get("units", []) if x != uid]) for g in plan.get("groups") or []]
            return real(dict(plan, groups=[g for g in gs if g["units"]] + [dict(grp, units=[uid])]), st)
        cmd.ex.set_plan = set_plan
    seq, sent, z15, kept, rx, seen = 1000, [], 0, [], set(), []
    ARB.mark, ARB.sent = mark_spy, sent_spy
    try:
        for _i in range(ticks):
            sim.step()
            st = X.parse_state(sim.state_text())
            CAP.clear()
            lines = cmd.tick(st) or []
            sent.append((st.get("tick"), tuple(lines)))
            for uid, e in (cmd.tac.__dict__.get("_rx") or {}).items():
                if "Z15b" in e:
                    rx.add((uid, e["Z15b"][0]))
                    if e["Z15b"][1] == st.get("tick"):   # noted this tick
                        z15 += 1
                        kept.append(CAP.get("exec", {}).get(uid) == CAP.get("final", {}).get(uid))
            if watch:
                a, h = st["by_id"].get(watch[0]), st["by_id"].get(watch[1])
                if a and h and a["men"] > 0 and h["men"] > 0:
                    seen.append((st.get("tick"), math.hypot(a["x"] - h["x"], a["z"] - h["z"]),
                                 CAP.get("exec", {}).get(watch[0]), CAP.get("final", {}).get(watch[0]),
                                 cmd.ex.last.get(watch[0]), bool(h.get("routing"))))
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    finally:
        ARB.mark, ARB.sent = _MARK, _SENT
    return {"sent": sent, "logs": logs, "z15b": z15, "kept": kept, "rx": rx, "seen": seen}


def hunter(tid):
    """Enemy script: charges the own unit tid every tick."""
    def s(sim, e):
        e.order = ("attack", tid, "melee")
        return True
    return s


def g15_scene(own_type, hx, ticks=30, zr2=True):
    """Own unit A1.4 (ammunition 0: no SK1 skirmish mode) with its keep_range group against the hunter E1.3, a faster
    charging shock rider (Gre_Royal_Cav) starting at (hx, -100), A1.4 at (120, -120)."""
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -260), u("A1.2", "Car_Infantry", -40, -200), u("A1.3", "Car_Infantry", 40, -200),
         u("A1.4", own_type, 120, -120)]
    A[3].ammo = 0
    E = [u("E1.1", "Car_General", 0, 300), u("E1.2", "Rom_Hastati", 120, -20), u("E1.3", "Gre_Royal_Cav", hx, -100)]
    sim = S.SceneSim(A + E, {"E1.1": S.hold(40), "E1.2": S.hold(40), "E1.3": hunter("A1.4")})
    grp = {"name": "Keep range A1.4", "task": "attack", "target": "E1.2", "keep_range_m": 70}
    with setting([(ZR, "ZR2_ON", zr2)]):
        return run_sim(sim, ticks, "AI defender", ("A1.4", "E1.3"), ("A1.4", grp))


def lines_of(r, uid):
    return [(t, tuple(x for x in ls if x.startswith("o=%s," % uid))) for t, ls in r["sent"]]


g_on, g_off = g15_scene("AOR_9_Campanian_Cav", 165), g15_scene("AOR_9_Campanian_Cav", 165, zr2=False)
near = [s for s in g_on["seen"] if s[1] < X.NO_EVADE_M and not s[5]]
bad = [s for s in near if (s[2] is not None and s[2][:2] != ("attack", "E1.3")) or (s[3] is not None and s[3][0] == "move")
       or (s[4] is not None and s[4][:2] != ("attack", "E1.3"))]
zl = [x for x in g_on["logs"] if x.startswith("ZR1: t=") and " A1.4 Z15b " in x]
check("F1 G15 full-step guard: the javelin rider A1.4 (Campanian cavalry, run 7) with keep_range_m never shows its back "
      "to the faster Gre_Royal_Cav (charge 10) within 60 m: on all %d such ticks the executor order and the standing "
      "order are the attack on it, no final move; Z15b fight noted with the 60 m radius (%s)" % (len(near), zl[:1]),
      len(near) >= 10 and not bad and zl and "radius 60 m" in zl[0] and ("A1.4", "fight") in g_on["rx"]
      and g_on["kept"] and all(g_on["kept"]), (bad[:3], zl[:2], g_on["seen"][:3]))
check("F2 G15 guard control: the rider's sent lines are equal with ZR2 on and off (riders keep 60 m, H)",
      lines_of(g_on, "A1.4") == lines_of(g_off, "A1.4"), [x for x in zip(lines_of(g_on, "A1.4"), lines_of(g_off, "A1.4"))
                                                          if x[0] != x[1]][:2])
f_on, f_off = g15_scene("Gre_Peltasts", 170), g15_scene("Gre_Peltasts", 170, zr2=False)
first = [s for s in f_on["seen"] if s[1] < X.NO_EVADE_M and not s[5]]
runs = [s for s in first if s[1] > 30.0]
turned = [s for s in first if s[1] < 20.0]
check("F3 foot missile band in a full step (Gre_Peltasts, javelin_inf, run 4): over 30 m the executor runs it (move), "
      "under 20 m it never shows its back (the standing order is an attack on the rider until it routs); today (ZR2 "
      "off) it turned at once within 60 m (%s)" % [(t, round(d), (e or ("-",))[0]) for t, d, e, _f, _l, _r in first[:5]],
      runs and all(s[2] is not None and s[2][0] == "move" for s in runs) and turned
      and all(s[4] is not None and s[4][:2] == ("attack", "E1.3") for s in turned)
      and [s for s in f_off["seen"] if s[1] < X.NO_EVADE_M and not s[5]][0][2][:2] == ("attack", "E1.3")
      and any(x.startswith("ZR2: t=") and "A1.4 foot missile runs from catcher E1.3" in x for x in f_on["logs"]),
      (first[:6], turned[:3], [x for x in f_on["logs"] if x.startswith(("ZR2", "TP1"))][:4]))


def scene(no, zr2=True, band=None):
    name, build, ticks = S.SCENES[no]
    pairs = [(ZR, "ZR2_ON", zr2)] + ([(ZR, "band", band)] if band else [])
    with setting(pairs):
        sim, role = build()
        return run_sim(sim, ticks, role)


def diff_ticks(a, b):
    return [(t, sorted(set(x) - set(y)), sorted(set(y) - set(x))) for (t, x), (_t, y) in zip(a["sent"], b["sent"])
            if x != y] + ([("length", [], [])] if len(a["sent"]) != len(b["sent"]) else [])


on4 = scene(4)
z2 = [x for x in on4["logs"] if x.startswith("ZR2: t=")]
rz = [x for x in on4["logs"] if x.startswith("ZR1: t=") and " A1.2 Z15b " in x]
check("F4 scene 4 (missile cav): the javelin rider A1.2 (Prodromoi) turns on the faster E1.2 with the 60 m radius, the "
      "slingers A1.7 run from E1.3 at 59 m (ZR2 line); on every Z15b tick the post rows keep the executor's order "
      "(%s | %s)" % (rz[:1], z2[:1]), rz and "radius 60 m" in rz[0] and any(
          x.startswith("ZR2: t=128 A1.7 foot missile runs from catcher E1.3 at 59 m") for x in z2)
      and on4["kept"] and all(on4["kept"]), (rz[:2], z2[:3], on4["kept"]))
SAME = (lambda: (X.NO_EVADE_M, X.NO_EVADE_M))   # the band at today's 60 m: ZR2 must reproduce today's orders
offs, eq = {}, {}
for no in sorted(S.SCENES):
    offs[no] = scene(no, False)
    d = diff_ticks(scene(no, True, SAME), offs[no])
    if d:
        eq[no] = d[:2]
check("F5 scenes 1 to 6 with the band set to today's 60 m: every sent line equals ZR2 off on every tick (the verdict "
      "path itself changes nothing)", not eq, eq)
chg = {}
for no in sorted(S.SCENES):
    d = diff_ticks(on4 if no == 4 else scene(no), offs[no])
    if d:
        chg[no] = d
f4 = chg.get(4, [None])[0]
check("F6 owner band: scenes 1, 2, 3, 5, 6 equal ZR2 off; scene 4 first differs at t=128 and only in the slingers "
      "A1.7's line (run instead of attack E1.3), the intended foot skirmisher change (%s)" % (f4,),
      sorted(chg) == [4] and f4[0] == 128 and f4[1] and f4[2]
      and all(x.startswith("o=A1.7,") for x in f4[1] + f4[2]) and f4[1][0].startswith("o=A1.7,move,")
      and f4[2][0].startswith("o=A1.7,attack,E1.3"), {k: v[:2] for k, v in chg.items()})

print()
print("RESULT %s: %d checks, %d errors" % ("OK" if not fails else "FAILED", N[0], len(fails)))
sys.exit(len(fails))
