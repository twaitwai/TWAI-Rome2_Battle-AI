"""test_twai_aln1b.py - ALN1b fix 06.12.: a lone block member runs back only to a near, current line 1 member that never
routed, and ALN1 logs once per unit and kind (twai_alone.py, switch ALN1B_ON).
Game test 20261206_000910, battle 1: 00:21:53 the fresh pikes A1.2 (182 men) left their melee with E1.5 "back beside
A1.3", a 50 men remnant that routed at 20:35 and rallied at 21:46, 205 m away; PH5 then saw A1.2 hit in the rear.
The log said "value 1.50 under 1.5" (rounding). 149 "ALN1: A1.6" lines in 80 s: the stay and nohelp keys reset each
other in _say. Synthetic positions in metres (the line faces +z). Section K runs the real Commander over a SceneSim.
Start: python twai_dev\\tests\\test_twai_aln1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import types

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_alone as AL  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_noretreat as NR  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, SWORD = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=30.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle"}


ROLES = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}


def tactician(logs, st):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender"}
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "defend"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def lone_scene(a3=(-30.0, 60.0), routing=False, tick=400):
    """A1.2 (pike) in contact with E1.3 / E1.4, the next block member A1.3 at a3, A1.6 far off on the right."""
    a = unit("A1.3", PIKE, a3[0], a3[1], men=50)
    a["routing"] = routing
    us = [unit("A1.2", PIKE, 0, 130, men=182), a, unit("A1.6", PIKE, 260, 0),
          unit("E1.3", SWORD, 0, 145), unit("E1.4", SWORD, 20, 140)]
    return scene(tick, us)


FIGHT = {"A1.2": ("attack", "E1.3", "melee"), "A1.3": ("move", -30.0, 60.0, "walk", 0.0),
         "A1.6": ("move", 260.0, 0.0, "walk", 0.0)}


def run(st, rally=(), board=None, fast=True, logs=None, t=None):
    """ALN1 apply with A1.2 much faster (NR1's exit open: the old code runs it back); rally: ids with H1 rally_at."""
    logs = logs if logs is not None else []
    t = t or tactician(logs, st)
    t.h1 = types.SimpleNamespace(mem={i: types.SimpleNamespace(rally_at=st["tick"] - 20) for i in rally})
    if board is not None:
        t.board = {"formations": {"line1": {"members": list(board)}}}
    real = NR.speed
    if fast:
        NR.speed = lambda tac, u: 6.0 if u["id"] == "A1.2" else real(tac, u)
    try:
        o = AL.apply(t, X.Executor(), st, dict(FIGHT))
    finally:
        NR.speed = real
    return t, o, logs


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def runs_back(o):
    return o["A1.2"][0] == "move" and o["A1.2"][3] == "run"


print("--- A. the game case: the nearest block member rallied from a rout (A1.3 remnant): A1.2 keeps its melee")
st = lone_scene()
t, o, logs = run(st, rally=("A1.3",))
check("A1: A1.2 keeps its melee order (no run toward the rallied A1.3)", o["A1.2"] == FIGHT["A1.2"], o["A1.2"])
check("A2: A1.2 is not freed from the NR1d hold", "A1.2" not in AL.nr_free(t, st, st["tick"]), t._aln1)
check("A3: logged 'ALN1b: A1.2 ... nearest block member A1.3 rallied ... hold kept', no 'NR1d hold released'",
      any(l.startswith("ALN1b: A1.2 alone in contact with E1.3, E1.4") and "A1.3 rallied" in l and "hold kept" in l
          for l in logs) and not any("NR1d hold released" in l for l in logs), logs)
t, o, logs = run(lone_scene(routing=True))
check("A4: a routing nearest member is no goal either", o["A1.2"] == FIGHT["A1.2"], o["A1.2"])

print("--- B. control: the same member, never routed, 76 m away: the old run back (NR1 exit much faster)")
st = lone_scene()
t, o, logs = run(st)
check("B1: A1.2 runs back beside A1.3", runs_back(o) and math.dist(o["A1.2"][1:3], (-30.0, 60.0)) < 40.0, o["A1.2"])
check("B2: ... freed from NR1d and logged 'NR1d hold released'", "A1.2" in AL.nr_free(t, st, st["tick"])
      and any("NR1d hold released" in l for l in logs), logs)

print("--- C. distance cap: the nearest member more than %d m away is no goal" % AL.ALN1B_MATE_M)
t, o, logs = run(lone_scene(a3=(-30.0, -80.0)))
check("C1: A1.3 at 212 m: A1.2 keeps its melee", o["A1.2"] == FIGHT["A1.2"], o["A1.2"])
check("C2: logged 'A1.3 far 212 m'", any(l.startswith("ALN1b: A1.2") and "A1.3 far 212 m" in l for l in logs), logs)
check("C3: the cap is the helper reach ALN1_CLOSE_M (one distance both ways)", AL.ALN1B_MATE_M == AL.ALN1_CLOSE_M,
      AL.ALN1B_MATE_M)

print("--- D. the commander board (CMD1 line 1 formation) decides who is a line member")
t, o, logs = run(lone_scene(), board=("A1.2", "A1.6"))
check("D1: A1.3 not in the line 1 formation on the board: no run back", o["A1.2"] == FIGHT["A1.2"]
      and any("A1.3 not in line 1" in l for l in logs), (o["A1.2"], logs))
t, o, logs = run(lone_scene(), board=("A1.2", "A1.3", "A1.6"))
check("D2: A1.3 in the line 1 formation on the board: the run back stays", runs_back(o), o["A1.2"])

print("--- E. switch off: the old fault comes back (control)")
t, o, logs = with_switch(AL, "ALN1B_ON", False, lambda: run(lone_scene(), rally=("A1.3",)))
check("E1: ALN1B_ON off: A1.2 runs toward the rallied A1.3 and no 'ALN1b:' line", runs_back(o)
      and not any(l.startswith("ALN1b:") for l in logs), (o["A1.2"], logs))

print("--- F. log dedupe per unit and kind (149 'ALN1: A1.6' lines in 80 s)")
lg = []
tt = types.SimpleNamespace(log=lg.append)
m = {"said": {}}
for i in range(10):
    AL._say(tt, m, "A1.6", ("stay", "A1.2"), "ALN1: stay")
    AL._say(tt, m, "A1.6", ("nohelp",), "ALN1: nohelp")
check("F1: stay and nohelp alternating 10 times: 2 lines", len(lg) == 2, lg)
lg2 = []
m2 = {"said": {}}
tt2 = types.SimpleNamespace(log=lg2.append)


def _alt():
    for i in range(10):
        AL._say(tt2, m2, "A1.6", ("stay", "A1.2"), "ALN1: stay")
        AL._say(tt2, m2, "A1.6", ("nohelp",), "ALN1: nohelp")


with_switch(AL, "ALN1B_ON", False, _alt)
check("F2 control: switch off: 20 lines (the old spam)", len(lg2) == 20, len(lg2))
AL._say(tt, m, "A1.6", "_fld7", "ALN1: fld7")
AL._say(tt, m, "A1.6", ("stay", "A1.7"), "ALN1: stay A1.7")
check("F3: a plain (not tuple) key works, a new stay key logs again", lg[-2:] == ["ALN1: fld7", "ALN1: stay A1.7"], lg)
logs = []
st = lone_scene(a3=(-30.0, -80.0))
t, o, _l = run(st, fast=False, logs=logs)
for k in range(1, 6):
    st = lone_scene(a3=(-30.0, -80.0), tick=400 + k)
    run(st, fast=False, logs=logs, t=t)
al = [l for l in logs if l.startswith("ALN1") and "A1.2" in l]
check("F4: 6 ticks of a lone pike that stays without helper: one stay line and one nohelp line",
      len(al) == 2 and any("stays in its melee" in l for l in al) and any("no free block member" in l for l in al), al)

print("--- G. clamp reset still works with the new keys")
lg = []
tt = tactician(lg, lone_scene())
m = AL._mem(tt, 400)
AL._say(tt, m, "A1.5", ("clamp", 4), "ALN1: clamp")
line = [unit("A1.3", PIKE, -60, 0), unit("A1.6", PIKE, 0, 0), unit("A1.7", PIKE, 60, 0)]
u5 = unit("A1.5", SWORD, 0, 0)
r = AL._clamp(tt, lone_scene(), m, u5, ("move", 0.0, 10.0, "walk", 0.0), {"A1.5": (0.0, 10.0)}, line, line, [],
              (0.0, 1.0))
check("G1: a target back within ALN1_AHEAD_M resets the clamp key of that unit", r is None and ("A1.5", "clamp")
      not in m["said"], m["said"])

print("--- H. the value print near the threshold")
check("H1: 1.496 prints '1.496' (no 'value 1.50 under 1.5')", AL._v(1.496) == "1.496", AL._v(1.496))
check("H2: other values keep two digits", AL._v(0.67) == "0.67" and AL._v(2.0) == "2.00", (AL._v(0.67), AL._v(2.0)))

print("--- K. full step: real Commander over a SceneSim (lone pike A1.4 in melee, the other pikes 180 m back)")


def run_sim(sim, ticks, ai_role, probe=None):
    """Real Commander (easy, no Claude) over a SceneSim (frame of test_twai_aln1stay.run_sim) -> logs."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle(ai_role)
    logs = []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq = 1000
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        if probe:
            probe(i, sim, cmd, st)
    return logs


def k_run():
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -400), u("A1.2", PIKE, -60, -200), u("A1.3", PIKE, 0, -200),
         u("A1.4", PIKE, 0, -20)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, 0, -14), u("E1.3", SWORD, 25, -5)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    res = {"moved": 0.0}

    def probe(i, sim, cmd, st):
        a4 = sim.units["A1.4"]
        if not a4.routing and a4.men > 0:
            res["moved"] = max(res["moved"], math.dist(a4.pos(), (0.0, -20.0)))
    real = NR.speed
    NR.speed = lambda tac, x: 6.0 if x["id"] == "A1.4" else real(tac, x)   # NR1 exit open: the old code releases it
    try:
        logs = run_sim(sim, 20, "AI defender", probe)
    finally:
        NR.speed = real
    return res, logs


r_on, l_on = k_run()
r_off, l_off = with_switch(AL, "ALN1B_ON", False, k_run)
check("K1: switch on: A1.4 keeps its melee (moved %.0f m while fighting), no 'NR1d hold released'" % r_on["moved"],
      r_on["moved"] <= 3.0 and not any("NR1d hold released" in l for l in l_on),
      (r_on, [l for l in l_on if l.startswith("ALN1")]))
check("K2: switch on: logged 'ALN1b: A1.4 ... far', no 'ALN1 error'",
      any(l.startswith("ALN1b: A1.4 alone in contact") and " far " in l for l in l_on)
      and not any("ALN1 error" in l for l in l_on), [l for l in l_on if l.startswith("ALN1")])
check("K3 control: switch off: A1.4 released and runs 180 m back (moved %.0f m)" % r_off["moved"],
      r_off["moved"] >= 8.0 and any("NR1d hold released" in l for l in l_off),
      (r_off, [l for l in l_off if l.startswith("ALN1")]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
