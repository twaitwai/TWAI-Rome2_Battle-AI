"""test_twai_fr2b.py - FR2 fix 05.12. (twai_flankfall.py, switch FR2W_ON): a reliever whose ways round are blocked walks
up behind the friend it was sent to relieve instead of standing out of reach, and prefers the friend's enemies.
Game test 20261205_130221: LR1 sent A1.7 (Taurisci axemen, line 2) to hit the phalanx E1.2 in the flank to relieve pike
A1.2 (in melee with E1.2, E1.3, E1.5; 192 -> 74 men). FR1 held it ("both ways round blocked by E1.3, E1.4") and FR2 said
"no reachable enemy in melee with own units, holds" every 20 s: A1.7 stood at (242,51), 100 m behind, for over 100 s,
because every enemy was beyond FR2_MAX_M (60 m) from it.
Section A: the owner scene in game coordinates (positions from the session's height log; enemy bearings and the types
of E1.4, E1.6, E1.7 are guesses, no log has them). Section G runs the real Commander over a SceneSim (full step).
Start: python twai_dev\\tests\\test_twai_fr2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_exec as X  # noqa: E402
import twai_flankfall as FF  # noqa: E402
import twai_flankround as FR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402

PIKE, AXE = "Gre_Bronze_Shield_Pike", "AOR_9_Italy_Taurisci_Axemen"
TRI, PED, PRI, HAS = "Rom_Triarii", "Rom_Pedites_Extraordinarii_Early_Allied", "Rom_Principes", "Rom_Hastati"
FR.FR1_ON = True
FF.FR2_ON = True
FF.FR2W_ON = True   # the test pins the switches (control runs turn FR2W_ON off)
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def unit(uid, kind, x, z, typ, width, bearing, men=150):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False,
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def owner(a7=(242.0, 51.0), a10=(183.0, 24.0), extra=()):
    """The 13:10 scene of game test 20261205_130221 (x, z as in the game log; our army east, the enemy faces east)."""
    us = [unit("A1.2", "inf", 137, 72, PIKE, 31, 240), unit("A1.3", "inf", 137, 79, PIKE, 22, 270),
          unit("A1.6", "inf", 145, 22, PIKE, 22, 250), unit("A1.7", "inf", a7[0], a7[1], AXE, 32, 270, 225),
          unit("A1.10", "inf", a10[0], a10[1], "Gre_Slingers", 37, 270), unit("A1.1", "cav", 234, -15, "x", 22, 270),
          unit("E1.2", "inf", 134.5, 54.3, TRI, 30, 21), unit("E1.3", "inf", 129, 75.5, PED, 30, 95),
          unit("E1.4", "inf", 123, 40, HAS, 30, 100), unit("E1.5", "inf", 113.7, 64.8, PRI, 30, 90),
          unit("E1.6", "inf", 131, 15, HAS, 30, 63), unit("E1.7", "inf", 105, 90, HAS, 30, 90),
          unit("E1.1", "cav", -9, 10, "Rom_General", 22, 90)] + list(extra)
    st = {"tick": 350, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True,
          "phase": "battle", "fr1_blocks": {"E1.2": "phalanx", "E1.3": "phalanx"}}
    return st


def att(uid, tgt):
    return {"name": "Claude: " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True,
            "on_target_lost": "nearest", "attack_from": "flank"}


def blocked(st, m=None, foes=None):
    FR.flush(None)
    m = m if m is not None else {"group": att("A1.7", "E1.2")}
    o = FF.blocked(X.Executor(), st["by_id"]["A1.7"], m, st["by_id"]["E1.2"], st, foes=foes, gait="run")
    return o, m, FR.flush(None)


print("--- A. the owner scene (13:10, A1.7 107 m behind the friend A1.2)")
st = owner()
u7 = st["by_id"]["A1.7"]
far = sorted(round(FF._d(u7, e)) for e in st["units"] if e["side"] == "E" and e["id"] != "E1.1")
check("A1 root cause: every enemy is beyond FR2_MAX_M from A1.7 (%s m): no candidate" % far,
      FF.candidates(u7, st) == [] and min(far) > FF.FR2_MAX_M, far)
o, m, lines = blocked(st)
p, c = FF.post(st, st["by_id"]["A1.2"], u7)
check("A2 no candidate, out of reach: walks up to the post %.0f m behind A1.2 (away from its enemies), logged" % (
      math.hypot(p[0] - 137, p[1] - 72)), o is not None and o[0] == "move" and abs(o[1] - p[0]) < 0.5
      and abs(o[2] - p[1]) < 0.5 and o[3] == "run" and abs(math.hypot(p[0] - 137, p[1] - 72) - 25.0) < 0.5
      and p[0] > 137 and m["fr2"].get("walk") == "A1.2"
      and any(s.startswith("FR2: A1.7 both ways round E1.2 blocked, no reachable enemy within 60 m: walks up behind "
                           "A1.2") for s in lines), (o, p, lines))
o_off, m_off, l_off = with_switch(FF, "FR2W_ON", False, lambda: blocked(owner()))
check("A3 FR2W_ON off: today's FR2 (None: FR1's halt, 'no reachable enemy ... holds', no walk memory)",
      o_off is None and "walk" not in m_off["fr2"] and any("no reachable enemy in melee with own units, holds" in s
                                                          for s in l_off), (o_off, m_off, l_off))
st55 = owner(a7=(180.0, 72.0))   # 43 m from A1.2, latched from the walk above: goes on to the post
o2, m2, _l = blocked(st55, m)
o3, m3, _l3 = blocked(owner(a7=(180.0, 72.0)))   # the same place, not walking up: holds (as the 23.11. B2 case)
check("A4 latch: within 60 m of the friend the walk goes on to the post; a unit that did not walk up holds there",
      o2 is not None and o2[0] == "move" and o3 is None, (o2, o3))
st_post = owner(a7=(p[0] + 3.0, p[1] + 3.0))   # at the post: E1.5 (fights A1.2) lies beyond the phalanx E1.3
o4, m4, l4 = blocked(st_post, m)
check("A5 at the post: nothing reachable without crossing a phalanx front: holds, the walk memory is cleared",
      o4 is None and m4["fr2"].get("walk") is None and m4["fr2"].get("eid") is None, (o4, m4.get("fr2"), l4))
u_p = st_post["by_id"]["A1.7"]
old_ids = with_switch(FF, "FR2W_ON", False, lambda: [e["id"] for _d, e, _b in FF.candidates(u_p, st_post)])
bf = FF.block_front(u_p, st_post["by_id"]["E1.5"], st_post)
check("A6 the lane from the post to E1.5 crosses the front of the phalanx E1.2 or E1.3: dropped (block_front); on "
      "23.11. (FR2W_ON off) E1.5 was a candidate", bf in ("E1.2", "E1.3") and "E1.5" not in [
          e["id"] for _d, e, _b in FF.candidates(u_p, st_post)] and "E1.5" in old_ids, (bf, old_ids))
ff = unit("E1.9", "inf", 200, 110, HAS, 30, 180)   # a free enemy foot unit facing the walk leg from the north
o5, m5, _l = blocked(owner(extra=[ff]))
check("A7 the walk would pass the front of a free enemy foot unit: no walk, holds", o5 is None
      and FF.free_front(u7, {"id": None, "x": p[0], "z": p[1]}, owner(extra=[ff])) == "E1.9", o5)
o6, m6, _l = blocked(owner(a7=(30.0, 60.0)))   # behind the enemy (west of the fight), 107 m from A1.2
check("A8 a mover on the enemy side of the fight does not walk through it: holds", o6 is None, o6)

ex = X.Executor()
st_x = owner()
ex.set_plan({"intent": "t", "groups": [att("A1.7", "E1.2")]}, st_x)
FR.flush(None)
ox = ex.step(owner()).get("A1.7")
lx = FR.flush(None)
check("A9 full executor tick (hook passes foes and gait, PA.via): a move, status 'walks up behind A1.2'",
      ox is not None and ox[0] == "move" and ex.status.get("A1.7", "").startswith(
          "FR2: both ways round E1.2 blocked, walks up behind A1.2"), (ox, ex.status.get("A1.7"), lx))
st_p = owner()
st_p["pa1_field"] = False
o_np = X.Executor()
o_np.set_plan({"intent": "t", "groups": [att("A1.7", "E1.2")]}, st_p)
r_on = o_np.step(st_p).get("A1.7")
o_np2 = X.Executor()
o_np2.set_plan({"intent": "t", "groups": [att("A1.7", "E1.2")]}, st_p)
r_off = with_switch(FF, "FR2W_ON", False, lambda: o_np2.step(st_p).get("A1.7"))
check("A10 pa1_field false: FR1 and FR2 stay out, the same order with FR2W_ON on and off", r_on == r_off
      and not (r_on and r_on[0] == "move" and "walks up" in o_np.status.get("A1.7", "")), (r_on, r_off))

print("--- B. friend first, then flank or rear (candidates near the fight)")
# A1.7 at the post behind A1.2; E1.8 fights A1.6 (nearer), E1.9 fights A1.2 (farther): no phalanx, no free front
near = [unit("E1.8", "inf", 178, 40, HAS, 30, 90), unit("E1.9", "inf", 150, 95, HAS, 30, 200),
        unit("A1.11", "inf", 190, 30, PIKE, 22, 270)]
st_b = owner(a7=(170.0, 70.0), extra=near)
for x in st_b["units"]:
    if x["id"] in ("E1.2", "E1.3", "E1.4", "E1.5", "E1.6", "E1.7"):
        x["x"] -= 300.0   # out of the way: only E1.8 and E1.9 near
fr = st_b["by_id"]["A1.2"]
fr["x"], fr["z"] = 150.0, 80.0
cb = FF.candidates(st_b["by_id"]["A1.7"], st_b, friend=fr)
cb_old = FF.candidates(st_b["by_id"]["A1.7"], st_b)
check("B1 the friend's enemy E1.9 comes first though E1.8 (fights A1.11) is nearer; no friend: nearest first",
      [e["id"] for _d, e, _b in cb] == ["E1.9", "E1.8"] and [e["id"] for _d, e, _b in cb_old] == ["E1.8", "E1.9"],
      ([(round(d), e["id"]) for d, e, _b in cb], [(round(d), e["id"]) for d, e, _b in cb_old]))
cb_w = with_switch(FF, "FR2W_ON", False, lambda: FF.candidates(st_b["by_id"]["A1.7"], st_b, friend=fr))
check("B2 FR2W_ON off: nearest first even with a friend (today's order)",
      [e["id"] for _d, e, _b in cb_w] == ["E1.8", "E1.9"], [e["id"] for _d, e, _b in cb_w])
fr2 = [unit("E1.8", "inf", 155, 55, HAS, 30, 348), unit("E1.9", "inf", 172, 85, HAS, 30, 144)]   # both fight A1.2
st_f = owner(a7=(190.0, 60.0), extra=fr2)
for x in st_f["units"]:
    if x["id"] in ("E1.2", "E1.3", "E1.4", "E1.5", "E1.6", "E1.7"):
        x["x"] -= 300.0
st_f["by_id"]["A1.2"]["x"], st_f["by_id"]["A1.2"]["z"] = 150.0, 78.0
u_f = st_f["by_id"]["A1.7"]
cf = FF.candidates(u_f, st_f, friend=st_f["by_id"]["A1.2"])
check("B3 both fight the friend: E1.8 seen from its flank comes before the nearer E1.9 seen from its front",
      [e["id"] for _d, e, _b in cf] == ["E1.8", "E1.9"] and FF._d(u_f, st_f["by_id"]["E1.9"])
      < FF._d(u_f, st_f["by_id"]["E1.8"]) and abs(FR.angle(st_f["by_id"]["E1.8"], u_f, st_f)) > 90,
      [(round(d), e["id"], round(FR.angle(e, u_f, st_f))) for d, e, _b in cf])
check("B4 a broken call never raises: None", FF.blocked(X.Executor(), {"id": "A1.7"}, {}, {"id": "E1.2"}, {},
                                                         foes=[], gait="run") is None)

print("--- G. full step: real Commander over a SceneSim (A1.7 sent from 100 m to relieve pike A1.2)")


class SteadySim(S.SceneSim):
    """SceneSim whose melees cost no men: the friend's fight lasts (the sim's 1:1 melee ends in about 26 ticks)."""

    def step(self):
        men0 = {u.id: u.men for u in self.units.values()}
        S.SceneSim.step(self)
        for u in self.units.values():
            if u.id != "A1.7":
                u.men, u.routing = men0[u.id], False


def run_sim(sim, ticks, probe):
    """Real Commander (easy, no Claude) over a SceneSim (frame of test_twai_aln1stay.run_sim) -> logs."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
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
        probe(i, sim, cmd, st, lines)
    return logs


def g_run(ticks=70):
    """A1.2 (pike) in melee with E1.2 (Triarii) and E1.5 (Principes); E1.3 and E1.4 free beside them block FR1's ways
    round E1.2; slingers A1.10 between; at tick 3 the local review's directive: A1.7 attack E1.2 from the flank."""
    u = S.unit
    A = [u("A1.1", "Gre_Royal_Cav", 0, -250), u("A1.2", PIKE, 0, 0), u("A1.7", AXE, 0, -100),
         u("A1.10", "Gre_Slingers", 0, -50), u("A1.3", PIKE, -110, -5), u("A1.6", PIKE, 110, -5)]
    E = [u("E1.1", "Rom_General", 0, 350), u("E1.2", TRI, 0, 12), u("E1.5", PRI, 20, 4),
         u("E1.3", PED, -45, 35), u("E1.4", HAS, 45, 35)]
    sim = SteadySim(A + E, {"E1.1": S.hold(10), "E1.2": S.hold(40), "E1.5": S.hold(40), "E1.3": S.hold(12),
                            "E1.4": S.hold(12)})
    res = {"stand": 0, "run": 0, "near": None, "attacks": [], "far_stand": 0}

    def probe(i, sim, cmd, st, lines):
        if i == 3:
            cmd.tac.set_directives([{"unit": "A1.7", "action": "attack", "target": "E1.2", "attack_from": "flank",
                                     "seconds": 90}], st)
        a7, a2 = sim.units["A1.7"], sim.units["A1.2"]
        res["attacks"] += [ln.split(",")[2] for ln in lines if ln.startswith("o=A1.7,attack,")]
        busy = a7.moving or (a7.order and a7.order[0] == "attack"
                             and math.dist(a7.pos(), sim.units[a7.order[1]].pos()) <= 12)
        fight = sum(1 for e in sim.live("E") if math.dist(e.pos(), a2.pos()) <= 14) >= 2
        if i > 4 and not busy and fight:
            res["run"] += 1
            res["stand"] = max(res["stand"], res["run"])
            if math.dist(a7.pos(), a2.pos()) >= 80:
                res["far_stand"] += 1
        else:
            res["run"] = 0
        if res["near"] is None and math.dist(a7.pos(), a2.pos()) <= 35:
            res["near"] = i
    logs = run_sim(sim, ticks, probe)
    return res, logs


r_on, l_on = g_run()
r_off, l_off = with_switch(FF, "FR2W_ON", False, g_run)
check("G1 switch on: A1.7 walks up behind A1.2 (logged) and is within 35 m of it at tick %s" % r_on["near"],
      any(s.startswith("FR2: A1.7 both ways round E1.2 blocked, no reachable enemy within 60 m: walks up behind A1.2")
          for s in l_on) and r_on["near"] is not None and r_on["near"] <= 40, (r_on, [s for s in l_on if "A1.7" in s]))
check("G2 switch on: it attacks E1.5, an enemy in melee with the friend (logged)",
      "E1.5" in r_on["attacks"] and "FR2: A1.7 both ways round blocked: attacks E1.5 (in melee with A1.2)" in l_on,
      (r_on["attacks"], [s for s in l_on if s.startswith("FR2")]))
check("G3 switch on: never stands more than 20 s while A1.2 fights two enemies (longest %d s)" % r_on["stand"],
      r_on["stand"] <= 20 and r_on["far_stand"] == 0, r_on)
check("G4 switch on: never an attack order on the phalanx blocks E1.2 or E1.3 (no frontal attack)",
      not set(r_on["attacks"]) & {"E1.2", "E1.3"}, r_on["attacks"])
check("G5 control FR2W_ON off: the owner's fault, A1.7 stands %d s at 80 m or more ('no reachable enemy ... holds')"
      % r_off["far_stand"], r_off["far_stand"] >= 45 and r_off["near"] is None
      and any("FR2: A1.7 both ways round E1.2 blocked: no reachable enemy in melee with own units, holds" in s
              for s in l_off), r_off)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
