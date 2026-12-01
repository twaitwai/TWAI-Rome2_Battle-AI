"""test_twai_lh1.py - LH1: the line stays intact until every enemy land unit is engaged (twai_lineintact.py, owner
23.11.). Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_lh1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_exec as X
import twai_lineintact as LH
import twai_patharound as PA
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SWORD, CAV, GEN = "Gal_Shortswordsmen", "Gal_Medium_Cav", "Rom_General"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, roles, st, phase="engage", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def pos_of(g, uid):
    return next(((q["x"], q["z"]) for q in g.get("positions") or [] if q.get("unit") == uid), None)


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}
LINE = ("A1.2", "A1.3", "A1.4", "A1.5")


def bait_scene(tick, a13=(-40, 0), e12=(-40, 23)):
    """Line A1.2..A1.5 at x -120, -40, 40, 120. E1.2 stands 23 m in front of A1.3 (contact, no losses); the enemy
    line E1.3..E1.5 stands 70 m out (free), so the line is closed."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -120, 0), unit("A1.3", SWORD, a13[0], a13[1]),
          unit("A1.4", SWORD, 40, 0), unit("A1.5", SWORD, 120, 0), unit("E1.2", SWORD, e12[0], e12[1]),
          unit("E1.3", SWORD, -120, 70), unit("E1.4", SWORD, 40, 70), unit("E1.5", SWORD, 120, 70)]
    return scene(tick, us)


def run_bait(on):
    LH.LH1_ON = on
    logs = []
    st = bait_scene(10)
    t = tactician(logs, ROLES, st)
    t.step(st)
    g1 = dict(gof(t.last_groups).get("A1.3") or {})
    st = bait_scene(11, a13=(-40, 30), e12=(-40, 55))   # E1.2 backed off 32 m, A1.3 followed 30 m (still 25 m)
    t.step(st)
    g2 = dict(gof(t.last_groups).get("A1.3") or {})
    st = bait_scene(12, a13=(-40, 26), e12=(-40, 55))   # on its way back, E1.2 stands: not taken again
    t.step(st)
    g3 = dict(gof(t.last_groups).get("A1.3") or {})
    LH.LH1_ON = True
    return logs, t, g1, g2, g3


print("--- 1. bait: the enemy draws a line unit forward 30 m, it returns to its slot")
logs, t, g1, g2, g3 = run_bait(True)
check("1a: contact with E1.2 at 23 m (in its lane): A1.3 attacks it, on_target_lost halt, no attack_from",
      g1.get("task") == "attack" and g1.get("target") == "E1.2" and g1.get("on_target_lost") == "halt"
      and not g1.get("attack_from"), g1)
check("1c: logged 'LH1: line closed, free enemy E1.x (<d> m)' (E1.3 to E1.5 free)",
      any(l.startswith("LH1: line closed, free enemy E1.") for l in logs), [l for l in logs if "LH1" in l])
check("1d: E1.2 backed off 32 m while A1.3 ran 30 m ahead of the line (leash 15 m): the attack is dropped",
      g2.get("task") == "move" and g2.get("name") == "Line 1 LH1 A1.3", g2)
p = pos_of(g2, "A1.3") or (999, 999)
check("1e: A1.3 walks back to its slot (x -40, the line depth 0), walking, facing forward",
      abs(p[0] + 40) <= 5 and abs(p[1]) <= 5 and g2.get("run") is False and not g2.get("engage_within_m"), g2)
want = "LH1: A1.3 stays in the line (E1.2 backs off 32 m, 30 m ahead of the line, 3 free enemy units)"
check("1f: logged '%s'" % want, want in logs, [l for l in logs if "LH1" in l])
check("1g: next tick on its way back (26 m ahead): E1.2 is not taken again (dropped bait), it walks on to its slot",
      g3.get("name") == "Line 1 LH1 A1.3" and g3.get("task") == "move", g3)
logs0, t0, g10, g20, g30 = run_bait(False)
check("1h: switch off: A1.3 follows E1.2 (old behaviour), no LH1 log line",
      g20.get("task") == "attack" and g20.get("target") == "E1.2" and not any("LH1" in l for l in logs0), g20)

print("--- 2. side walk: an enemy 43 m beside the lane gets no sideways pair")
ROLES2 = {"A1.1": "general", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}


def side_scene(tick):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", SWORD, -40, 0), unit("A1.4", SWORD, 40, 0),
          unit("A1.5", SWORD, 120, 0), unit("E1.2", SWORD, -83, 8), unit("E1.5", SWORD, 120, 20),
          unit("E1.6", SWORD, 60, 200)]
    return scene(tick, us)


def run_side(on):
    LH.LH1_ON = on
    logs = []
    st = side_scene(10)
    t = tactician(logs, ROLES2, st)
    t.step(st)
    LH.LH1_ON = True
    return logs, t, dict(gof(t.last_groups).get("A1.3") or {})


logs, t, g = run_side(False)
check("2a: switch off (old): A1.3 is paired with E1.2 43 m beside its lane", g.get("target") == "E1.2", g)
logs, t, g = run_side(True)
check("2b: LH1: A1.3 does not attack E1.2, it holds its slot (x -40) in 'Line 1 LH1 A1.3'",
      g.get("task") == "move" and g.get("name") == "Line 1 LH1 A1.3"
      and abs((pos_of(g, "A1.3") or (0, 0))[0] + 40) <= 5, g)
check("2c: logged 'LH1: A1.3 stays in the line (E1.2 43 m beside its lane, ...)'",
      any(l.startswith("LH1: A1.3 stays in the line (E1.2 43 m beside its lane") for l in logs),
      [l for l in logs if "LH1" in l])

print("--- 3. all bound: the line dissolves, the groups are the old ones")


def bound_scene(tick, extra=()):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", SWORD, -40, 0), unit("A1.4", SWORD, 40, 0),
          unit("A1.5", SWORD, 120, 0), unit("E1.2", SWORD, -40, 20), unit("E1.4", SWORD, 40, 22),
          unit("E1.5", SWORD, 120, 20)] + list(extra)
    return scene(tick, us)


def run_bound(on, extra=()):
    LH.LH1_ON = on
    logs = []
    st = bound_scene(10, extra)
    t = tactician(logs, ROLES2, st)
    t.step(st)
    LH.LH1_ON = True
    return logs, json.dumps(t.last_groups, sort_keys=True, default=str), st


l_on, s_on, st_on = run_bound(True)
l_off, s_off, _ = run_bound(False)
check("3a: every enemy touched: groups with LH1 on equal those with LH1 off", s_on == s_off, (s_on, s_off))
check("3b: logged once 'LH1: line dissolves (every enemy land unit is bound)', no 'lh1_line' in the state",
      l_on.count("LH1: line dissolves (every enemy land unit is bound)") == 1 and "lh1_line" not in st_on,
      [l for l in l_on if "LH1" in l])

print("--- 4. a free enemy cavalry: far behind (> 400 m) ignored, nearer it closes the line")
l_on, s_on, _ = run_bound(True, [unit("E1.7", CAV, 0, 520)])
l_off, s_off, _ = run_bound(False, [unit("E1.7", CAV, 0, 520)])
check("4a: E1.7 cavalry 520 m away (beyond 400 m from every own unit): ignored, the line dissolves (as off)",
      s_on == s_off and any("line dissolves" in l for l in l_on), [l for l in l_on if "LH1" in l])
l_on, s_on, _ = run_bound(True, [unit("E1.7", CAV, 0, 300)])
check("4b: E1.7 cavalry 300 m out (303 m from A1.4) and free: 'LH1: line closed, free enemy E1.7 (303 m)'",
      "LH1: line closed, free enemy E1.7 (303 m)" in l_on, [l for l in l_on if "LH1" in l])

print("--- 5. side jobs refused, other groups untouched (LH.apply on hand-made groups)")
logs = []
st = side_scene(10)
t = tactician(logs, ROLES2, st)
t.step(st)
foes = t.foes(st)


def apply_on(groups):
    gs = [dict(g) for g in groups]
    LH.apply(t, st, gs, foes)
    return gof(gs)


o = apply_on([{"name": "PR2 side A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.5", "run": True},
              {"name": "H2 A1.3", "units": ["A1.3"], "task": "move", "to": [-90, 30], "shape": "free",
               "positions": [{"unit": "A1.3", "x": -90, "z": 30}]},
              {"name": "Withdraw A1.5", "units": ["A1.5"], "task": "move", "to": [120, -300]}])
check("5a: PR2 side on A1.4 is refused: A1.4 back in the line ('Line 1 LH1 A1.4')",
      o["A1.4"].get("name") == "Line 1 LH1 A1.4", o["A1.4"])
check("5b: an H2 side walk of A1.3 is refused ('Line 1 LH1 A1.3')", o["A1.3"].get("name") == "Line 1 LH1 A1.3",
      o["A1.3"])
check("5c: an exit group (Withdraw) is never touched", o["A1.5"].get("name") == "Withdraw A1.5", o["A1.5"])
__import__("twai_lhdirect").LH1B_ON = False   # LH1b (own test test_twai_lh1b) refuses this directive beside the lane
o = apply_on([{"name": "Line 1", "units": ["A1.3", "A1.4"], "task": "move", "to": [0, 0], "engage_within_m": 40},
              {"name": "Claude: hold", "units": ["A1.5"], "task": "attack", "target": "E1.6"}])
__import__("twai_lhdirect").LH1B_ON = True
check("5d: a line move of line members only loses engage_within_m (no 60 m slot reflex); a Claude directive is "
      "never touched by LH1 itself (LH1b off)", o["A1.3"].get("name") == "Line 1" and "engage_within_m" not in o["A1.3"]
      and o["A1.5"].get("name") == "Claude: hold", (o["A1.3"], o["A1.5"]))

print("--- 6. PA1: a closed line member does not walk round another line member; CO2 block exemption")


def mk(tk):
    return [unit("A1.2", SWORD, 0, 0), unit("A1.3", SWORD, 0, 150), unit("E1.1", SWORD, 70, 180)]


def pa_run(extra):
    cross, PA.PA1_CROSS_M = PA.PA1_CROSS_M, 0.0
    try:
        ex = X.Executor()
        g = {"name": "M A1.2", "units": ["A1.2"], "task": "move", "shape": "free", "run": False,
             "positions": [{"unit": "A1.2", "x": 0.0, "z": 300.0}], "to": [0.0, 300.0]}
        s = scene(1, mk(1))
        s.update(extra)
        ex.set_plan({"intent": "t", "groups": [g]}, s)
        return ex.step(s).get("A1.2")
    finally:
        PA.PA1_CROSS_M = cross


o_old = pa_run({"pa1_field": True, "phase": "battle"})
o_new = pa_run({"pa1_field": True, "phase": "battle", "lh1_line": ["A1.2", "A1.3"]})
check("6a: without lh1_line A1.2 goes round A1.3 (side point, not straight to its slot)",
      o_old and o_old[0] == "move" and abs(o_old[1]) > 5, o_old)
check("6b: with lh1_line (both line members) A1.2 walks straight to its slot",
      o_new and o_new[0] == "move" and abs(o_new[1]) < 1 and abs(o_new[2] - 300) < 1, o_new)
t.__dict__["_lh1"] = {"tick": 10, "closed": True, "members": {"A1.3"}, "depth": {"A1.3": 0.0}}
st10 = scene(10, [unit("A1.3", SWORD, -40, 30)])
st10b = scene(10, [unit("A1.3", SWORD, -40, 0)])
LH.LH1_ON = False
off = LH.block_exempt(t, st10, st10["by_id"]["A1.3"])
LH.LH1_ON = True
check("6c: a block member 30 m ahead of its line depth on a closed line: no CO2 block exemption (CO1 may hold it); "
      "on its line depth exempt as before; switch off: always exempt",
      LH.block_exempt(t, st10, st10["by_id"]["A1.3"]) is False
      and LH.block_exempt(t, st10b, st10b["by_id"]["A1.3"]) is True and off is True)

print("--- 7. an attacking line closes in on a standing enemy line 40-70 m ahead (as a line)")
ELINE = {"E1.2": (-120, 40), "E1.3": (-40, 70), "E1.4": (40, 70), "E1.5": (120, 55)}


def close_in(on, ticks=45):
    """Kinematic sim: executor orders move own units 3 m (walk) or 5 m (run) per tick; enemies stand. A free enemy
    reserve 200 m out keeps the line closed. Returns (tick when every line unit touches an enemy or None, the largest
    sideways offset from its lane, logs)."""
    LH.LH1_ON = on
    logs = []
    pos = {"A1.1": (0.0, -80.0), "A1.2": (-120.0, 0.0), "A1.3": (-40.0, 0.0), "A1.4": (40.0, 0.0),
           "A1.5": (120.0, 0.0)}
    t = ex = None
    done = None
    try:
        for k in range(ticks):
            us = [unit(uid, GEN if uid == "A1.1" else SWORD, x, z) for uid, (x, z) in pos.items()]
            us += [unit(e, SWORD, x, z) for e, (x, z) in ELINE.items()] + [unit("E1.9", SWORD, 0, 200)]
            st = scene(10 + k, us)
            if t is None:
                t = tactician(logs, ROLES, st)
                ex = X.Executor()
            plan, _abil = t.step(st)
            if plan:
                ex.set_plan(plan, st)
            orders = ex.step(st)
            touch = [uid for uid in LINE if any(((pos[uid][0] - x) ** 2 + (pos[uid][1] - z) ** 2) ** 0.5 <= 25.0
                                                for x, z in ELINE.values())]
            if len(touch) == len(LINE):
                done = 10 + k
                break
            for uid, o in orders.items():
                if uid not in pos or not o:
                    continue
                if o[0] == "attack" and o[1] in st["by_id"]:
                    goal, stop, v = (st["by_id"][o[1]]["x"], st["by_id"][o[1]]["z"]), 20.0, 5.0
                elif o[0] in ("move", "halt") and len(o) >= 3 and o[1] is not None:
                    goal, stop = (float(o[1]), float(o[2])), 0.0
                    v = 5.0 if o[0] == "move" and len(o) > 3 and o[3] == "run" else 3.0
                else:
                    continue
                dx, dz = goal[0] - pos[uid][0], goal[1] - pos[uid][1]
                d = (dx * dx + dz * dz) ** 0.5
                step = min(v, max(0.0, d - stop))
                if d > 0:
                    pos[uid] = (pos[uid][0] + dx / d * step, pos[uid][1] + dz / d * step)
    finally:
        LH.LH1_ON = True
    side = max(abs(pos[u][0] - x0) for u, x0 in (("A1.2", -120), ("A1.3", -40), ("A1.4", 40), ("A1.5", 120)))
    return done, side, logs


d_on, side_on, logs_on = close_in(True)
d_off, side_off, _ = close_in(False)
check("7a: LH1 on: every line unit makes contact with the standing enemy line within 40 ticks, no sideways walk "
      "(at most 10 m from its lane)", d_on is not None and d_on <= 50 and side_on <= 10.0,
      (d_on, side_on, [l for l in logs_on if "LH1" in l][:6]))
check("7b: LH1 on closes in about as fast as off (at most 5 ticks later)",
      d_on is not None and d_off is not None and d_on <= d_off + 5, (d_on, d_off, side_off))

print("--- 8. latch: dissolved for 20 s even when an enemy leaves its melee; then the line closes again")
LH.LH1_ON = True
logs = []
st = bound_scene(10)
t = tactician(logs, ROLES2, st)
t.step(st)
free_e14 = [unit("E1.4", SWORD, 40, 60)]
for tk in range(11, 26):
    us = [u for u in bound_scene(tk)["units"] if u["id"] != "E1.4"] + free_e14
    t.step(scene(tk, us))
check("8a: E1.4 left its melee at t=11 (60 m free): at t=25 the line is still dissolved, no 'closes again'",
      not t.__dict__["_lh1"]["closed"] and not any("closes again" in l for l in logs), [l for l in logs if "LH1" in l])
for tk in range(26, 32):
    us = [u for u in bound_scene(tk)["units"] if u["id"] != "E1.4"] + free_e14
    t.step(scene(tk, us))
check("8b: E1.4 free for 20 s: 'LH1: line closes again (E1.4 free for 20 s)', the line is closed",
      "LH1: line closes again (E1.4 free for 20 s)" in logs and t.__dict__["_lh1"]["closed"],
      [l for l in logs if "LH1" in l])

print("--- 9. LH1e: two equally near targets: stay with the current one (owner 29.11.)")
LH.LH1_ON = True
tt = tactician([], ROLES, scene(10, [unit("A1.1", GEN, 0, -80), unit("A1.3", SWORD, -40, 0)]))
ctx9 = {"drop": {}, "away": {}, "back": set(), "place": {}, "a": (0.0, 0.0), "lat": (1.0, 0.0), "fwd": (0.0, 1.0)}
u9 = unit("A1.3", SWORD, -40, 0)


def pick_run(on, dz, prev_id="E1.2"):
    """10 ticks: E1.2 and E1.3 touch A1.3; their distances alternate by dz m. Returns the list of picks."""
    LH.LH1E_ON = on
    prev, out = prev_id, []
    for k in range(10):
        z2, z3 = (10.0, 10.0 + dz) if k % 2 == 0 else (10.0 + dz, 10.0)
        foes = [unit("E1.2", SWORD, -40, z2), unit("E1.3", SWORD, -40, z3)]
        e = LH._pick(tt, ctx9, u9, foes, prev)
        prev = e["id"]
        out.append(prev)
    return out


r_eq = pick_run(True, 1.0)
check("9a: LH1e on: two targets alternating by 1 m for 10 ticks: no switch", set(r_eq) == {"E1.2"}, r_eq)
r_far = pick_run(True, 8.0)
check("9b: LH1e on: one target clearly nearer (8 m, over 5 m): switches to it", "E1.3" in r_far, r_far)
r_off9 = pick_run(False, 1.0)
check("9c: LH1e off: the old behaviour (flips with the nearer one)", len(set(r_off9)) == 2, r_off9)
LH.LH1E_ON = True

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
