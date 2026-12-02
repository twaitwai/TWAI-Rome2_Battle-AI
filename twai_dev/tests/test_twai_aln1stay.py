"""test_twai_aln1stay.py - ALN1 fix 02.12.: a lone block member in melee stays unless NR1 lets it go (twai_alone.py,
switch ALN1_STAY_ON), a free block member closes up, no ping-pong; NR1 takes no losing reliever (twai_noretreat.py,
switch NR1_HELP_WIN_ON).
Game test 20261202_003728: ALN1 rule 4 released lone pikes and hoplites from the NR1d hold and ran them back to the
block (01:09:46 A1.15: 70 men, 50 after 15 s, routing after 30 s; 00:54:29 pike A1.2 released at contact), A1.2 and
A1.3 were sent toward each other (00:57:20), A1.21 left E1.4 "relieved by A1.11, A1.7" while H4 rated both losing.
Owner rule 02.12.: a foot unit that is not relieved stays in its melee (phalanx, slow heavy foot).
Synthetic positions in metres (the line faces +z). Section G runs the real Commander over a SceneSim (full step).
Start: python twai_dev\\tests\\test_twai_aln1stay.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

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


def tactician(logs, st, roles):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender"}
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "defend"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


ROLES = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.4": "line1", "A1.7": "line2"}


def block_scene(tick=400, extra=(), drop=()):
    """A1.2 (pike) 130 m ahead of the pikes A1.3 / A1.6 in contact with E1.3 and E1.4 (the A1.15 / A1.2 case)."""
    us = [unit("A1.4", SWORD, -90, 0), unit("A1.3", PIKE, -30, 0), unit("A1.2", PIKE, 0, 130), unit("A1.6", PIKE, 30, 0),
          unit("A1.7", SWORD, 100, 10), unit("E1.3", SWORD, 0, 145), unit("E1.4", SWORD, 20, 140)]
    us = [u for u in us if u["id"] not in drop] + list(extra)
    return scene(tick, us)


def run(st, orders, t=None, logs=None):
    t = t or tactician(logs if logs is not None else [], st, ROLES)
    return t, AL.apply(t, X.Executor(), st, orders)


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def fast_speed(ids):
    """NR.speed with the units ids at 6 m/s (much faster than swordsmen at 3.2): the real much_faster test runs."""
    real = NR.speed
    return lambda tac, u: 6.0 if u["id"] in ids else real(tac, u)


FIGHT = {"A1.2": ("attack", "E1.3", "melee"), "A1.3": ("move", -30.0, 0.0, "walk", 0.0),
         "A1.6": ("move", 30.0, 0.0, "walk", 0.0)}

print("--- S. a lone pike in contact, not faster, not relieved: stays in its melee (owner rule 02.12.)")
logs = []
st = block_scene()
t, o = run(st, dict(FIGHT), logs=logs)
check("S1: A1.2 keeps its melee order (no run back to the block)", o["A1.2"] == ("attack", "E1.3", "melee"), o["A1.2"])
check("S2: A1.2 is not freed from the NR1d hold (nr_free empty)", "A1.2" not in AL.nr_free(t, st, st["tick"]), t._aln1)
check("S3: logged 'stays in its melee (not relieved, not faster: 2.5 vs 3.2 m/s)', no 'NR1d hold released'",
      any(l.startswith("ALN1: A1.2 alone in contact with E1.3, E1.4") and "stays in its melee (not relieved, not "
          "faster: 2.5 vs 3.2 m/s)" in l for l in logs) and not any("NR1d hold released" in l for l in logs), logs)
t._nr = {"pair": {}, "said": set(), "ph": {"A1.2": st["tick"] - 1}}
g = NR.gate(t, X.Executor(), st, dict(o, **{"A1.2": ("move", -30.0, 40.0, "run", 0.0)}))
check("S4: NR1 gate keeps a later move of A1.2 in the melee (NR1d keep or attack)", g["A1.2"][0] in ("keep", "attack"),
      g["A1.2"])

print("--- C. the nearest free block member closes up beside it (one helper, latched)")
h = o["A1.3"]
check("C1: A1.3 (nearest free member, id order on a tie) runs to a point beside A1.2",
      h[0] == "move" and h[3] == AL.ALN1_CLOSE_PACE and math.dist((h[1], h[2]), (0.0, 130.0)) < 40.0, h)
check("C2: logged 'ALN1: A1.3 closes up beside lone A1.2'",
      any(l.startswith("ALN1: A1.3 closes up beside lone A1.2 (in melee with E1.3, E1.4") for l in logs), logs)
check("C3: one helper only: A1.6 keeps its order", o["A1.6"] == FIGHT["A1.6"], o["A1.6"])
st2 = block_scene(401)
st2["by_id"]["A1.3"].update(x=-5.0, z=90.0)   # 40 m from A1.2: A1.2 is no longer lone, the latch goes on
o2 = AL.apply(t, X.Executor(), st2, dict(FIGHT))
check("C4: next tick, 40 m away (A1.2 not lone any more): A1.3 still closes up (latched, no flip at 50 m)",
      o2["A1.3"][0] == "move" and o2["A1.3"][2] > 90.0, o2["A1.3"])
st3 = block_scene(402)
st3["by_id"]["A1.3"].update(x=-10.0, z=125.0)   # A1.3 touches E1.3 now: it is in the melee, the latch ends
o3 = AL.apply(t, X.Executor(), st3, dict(FIGHT))
check("C5: A1.3 reached the melee (touches E1.3): its own order again, helper latch over",
      o3["A1.3"] == FIGHT["A1.3"] and "A1.3" not in t._aln1["help"], (o3["A1.3"], t._aln1["help"]))
logs = []
st = block_scene(extra=[unit("E1.8", SWORD, -30, 15), unit("E1.9", SWORD, 30, 15)])
t, o = run(st, dict(FIGHT), logs=logs)
check("C6: block mates in contact themselves are no helpers: no close-up, logged 'no free block member'",
      o["A1.3"] == FIGHT["A1.3"] and o["A1.6"] == FIGHT["A1.6"]
      and any(l.startswith("ALN1: A1.2 alone in its melee: no free block member") for l in logs), (o, logs))

print("--- F. NR1's own exits stay open: much faster, or relieved")
logs = []
st = block_scene()
real = NR.speed
NR.speed = fast_speed({"A1.2"})
try:
    t, o = run(st, dict(FIGHT), logs=logs)
finally:
    NR.speed = real
check("F1: a much faster lone member in contact still runs back beside the block (old rule 4)",
      o["A1.2"][0] == "move" and o["A1.2"][3] == "run" and o["A1.2"][2] < 40.0, o["A1.2"])
check("F2: ... freed from NR1d and logged 'NR1d hold released'", "A1.2" in AL.nr_free(t, st, st["tick"])
      and any(l.startswith("ALN1: A1.2 alone in contact") and "NR1d hold released" in l for l in logs), logs)
st = block_scene(extra=[unit("A1.8", SWORD, -15, 150), unit("A1.9", SWORD, 30, 150), unit("E1.5", SWORD, 40, 175),
                        unit("E1.6", SWORD, -40, 175), unit("E1.7", SWORD, 0, 190)])   # local value 0.60
t = tactician([], st, ROLES)
t._nr = {"pair": {("A1.8", "E1.3"): st["tick"] - 10, ("A1.9", "E1.4"): st["tick"] - 10}, "said": set()}
t, o = run(st, dict(FIGHT, **{"A1.8": ("attack", "E1.3", "melee"), "A1.9": ("attack", "E1.4", "melee")}), t=t)
check("F3: relieved (A1.8 / A1.9 fight E1.3 / E1.4 for 10 s, not losing): the lone member may go back (NR1 relief exit)",
      o["A1.2"][0] == "move" and "A1.2" in AL.nr_free(t, st, st["tick"]), o["A1.2"])

print("--- P. no ping-pong between two lone members")
two = lambda tick=400: scene(tick, [unit("A1.2", PIKE, 0, 130), unit("A1.3", PIKE, -200, 130),   # noqa: E731
                                    unit("E1.3", SWORD, 0, 145), unit("E1.5", SWORD, -200, 145)])
PP = {"A1.2": ("attack", "E1.3", "melee"), "A1.3": ("attack", "E1.5", "melee")}
st = two()
t, o = run(st, dict(PP))
check("P1: two lone pikes in contact 200 m apart: both stay, nobody is sent", o == PP, o)
NR.speed = fast_speed({"A1.2", "A1.3"})
try:
    t, o = run(two(), dict(PP))
    t_off, o_off = with_switch(AL, "ALN1_STAY_ON", False, lambda: run(two(), dict(PP)))
finally:
    NR.speed = real
check("P2: both much faster: still no run toward the other lone member (no target, both stay)",
      o == PP and not AL.nr_free(t, st, st["tick"]), o)
check("P3 control: ALN1_STAY_ON off: the old ping-pong (both run toward each other)",
      o_off["A1.2"][0] == "move" and o_off["A1.2"][1] < -100 and o_off["A1.3"][0] == "move" and o_off["A1.3"][1] > -100,
      o_off)

print("--- O. out of contact the latched walk back goes on (old rule 4)")
st = block_scene(drop=("E1.3", "E1.4"))
st["by_id"]["A1.2"].update(z=100.0)
t = tactician([], st, ROLES)
AL._mem(t, st["tick"])["back"]["A1.2"] = st["tick"] - 5
t, o = run(st, dict(FIGHT, **{"A1.2": ("move", 0.0, 160.0, "walk", 0.0)}), t=t)
check("O1: A1.2 latched 5 s ago, out of contact 100 m from the block: runs on back beside it",
      o["A1.2"][0] == "move" and o["A1.2"][2] < 40.0 and "A1.2" not in AL.nr_free(t, st, st["tick"]), o["A1.2"])
logs = []
st = block_scene()
t, o = with_switch(AL, "ALN1_STAY_ON", False, lambda: run(st, dict(FIGHT), logs=logs))
check("O2: switch ALN1_STAY_ON off: the old release (run back, nr_free, no helper)", o["A1.2"][0] == "move"
      and "A1.2" in AL.nr_free(t, st, st["tick"]) and o["A1.3"] == FIGHT["A1.3"], o)

print("--- R. NR1 relievers: a helper that H4 scores as clearly losing is no relief (A1.21 / A1.11 case)")


def rel_scene():
    us = [unit("A1.21", SWORD, 0, 0, men=150), unit("A1.11", SWORD, 20, 0, men=80), unit("E1.4", SWORD, 5, 4, men=140)]
    return scene(500, us)


def rel_tac(st, losing):
    t = tactician([], st, {})
    t.init_men = {"A1.21": 150, "A1.11": 120, "E1.4": 150}
    t.fatigue.level = lambda uid, default=None: 3.0 if (losing and uid == "A1.11") else default
    if losing:   # H4 test frame (test_twai_h4.hurt): 20 men lost in 30 s against 2 of the enemy
        t.hist = {"A1.11": [(470, 100), (500, 80)], "E1.4": [(470, 142), (500, 140)]}
    t._nr = {"pair": {("A1.11", "E1.4"): 490, ("A1.21", "E1.4"): 490}, "said": set()}
    return t


def rel(st, t, with_tac=True):
    own = [u for u in st["units"] if u["side"] == "A"]
    near = NR.touching(st["by_id"]["A1.21"], [st["by_id"]["E1.4"]])
    return NR.relievers(t._nr, own, st["by_id"]["A1.21"], near, st["tick"], {}, [st["by_id"]["E1.4"]], set(),
                        t if with_tac else None)


st = rel_scene()
t = rel_tac(st, True)
check("R1: A1.11 clearly losing against E1.4 (H4 losing): no reliever for A1.21",
      __import__("twai_relief2").losing(t, st["by_id"]["A1.11"], [st["by_id"]["E1.4"]], 500)[0]
      and rel(st, t) is None, rel(st, t))
check("R2: without tac (H4 hand-over, BK1) the candidate list is unchanged", rel(st, t, False) == ["A1.11"],
      rel(st, t, False))
check("R3: switch NR1_HELP_WIN_ON off: the losing helper counts again",
      with_switch(NR, "NR1_HELP_WIN_ON", False, lambda: rel(st, t)) == ["A1.11"])
check("R4: a helper that is not losing still relieves", rel(st, rel_tac(st, False)) == ["A1.11"],
      rel(st, rel_tac(st, False)))
away = {"A1.21": ("move", 0.0, -60.0, "walk", 0.0)}
t = rel_tac(st, True)
g = NR.gate(t, X.Executor(), st, dict(away))
t2 = rel_tac(st, True)
g_off = with_switch(NR, "NR1_HELP_WIN_ON", False, lambda: NR.gate(t2, X.Executor(), st, dict(away)))
check("R5: NR1 gate: A1.21 stays in melee with E1.4 (only a losing helper); switch off: it leaves (old fault)",
      g["A1.21"] == ("attack", "E1.4", "melee") and g_off["A1.21"] == away["A1.21"], (g, g_off))

print("--- G. full step: real Commander over a SceneSim (lone pike A1.4 130 m ahead of A1.3 in melee with E1.2)")


def run_sim(sim, ticks, ai_role, probe=None):
    """Real Commander (easy, no Claude) over a SceneSim (frame of test_twai_kf1_replay.run_sim) -> logs."""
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


def g_run():
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", PIKE, -60, -150), u("A1.3", PIKE, 0, -150), u("A1.4", PIKE, 0, -20)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, 0, -14), u("E1.3", SWORD, 25, -5)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    res = {"moved": 0.0, "gap": None}

    def probe(i, sim, cmd, st):
        a4, a3 = sim.units["A1.4"], sim.units["A1.3"]
        if not a4.routing and a4.men > 0:   # while the lone pike fights: how far it went, how close the helper is
            res["moved"] = max(res["moved"], math.dist(a4.pos(), (0.0, -20.0)))
            res["gap"] = math.dist(a4.pos(), a3.pos())
    logs = run_sim(sim, 20, "AI defender", probe)
    return res, logs


r_on, l_on = g_run()
r_off, l_off = with_switch(AL, "ALN1_STAY_ON", False, g_run)
check("G1: switch on: A1.4 stays in its melee (moved %.0f m while fighting), logged 'stays in its melee', no release"
      % r_on["moved"], r_on["moved"] <= 3.0 and any(l.startswith("ALN1: A1.4 alone in contact") and "stays in its melee"
                                                     in l for l in l_on)
      and not any("NR1d hold released" in l for l in l_on), (r_on, [l for l in l_on if l.startswith("ALN1")]))
check("G2: switch on: A1.3 closes up (logged; %.0f m from A1.4 at the end of the fight, %.0f m with the switch off)"
      % (r_on["gap"], r_off["gap"]), any(l.startswith("ALN1: A1.3 closes up beside lone A1.4") for l in l_on)
      and r_on["gap"] < r_off["gap"] - 15.0, (r_on, r_off))
check("G3 control: switch off: the old fault, A1.4 released and turns its back (moved %.0f m)" % r_off["moved"],
      r_off["moved"] >= 8.0 and any("NR1d hold released" in l for l in l_off), (r_off, [l for l in l_off
                                                                                      if l.startswith("ALN1")]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
