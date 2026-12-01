"""test_twai_ba1.py - PKW1 fix 22.11. (no wait deadlock in the pike and hoplite wall, twai_pikewall.py) and BA1 (owner
22.11.: a Claude attack order for a block member makes the whole block advance straight ahead, twai_blockattack.py).
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json (Gre_Bronze_Shield_Pike
is a pike, AOR_9_lucanian_hoplites a hoplite). The deadlock scene is game test 20261122_133832 battle 2: A1.2 and A1.6
wait 6 m ahead of A1.3, which walks round them to the block centre.
Start: python twai_dev\\tests\\test_twai_ba1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_marchline as MLN
MLN.PKW2_ON = False   # PKW2 replaces PKW1's waits and walks the wall to its depth step by step (test_twai_pkw2.py); these checks pin PKW1's own wait and one-step depth rule
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General"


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


def tactician(logs, roles, st, phase="advance", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def run(t, st, groups):
    """One late pass with PR1 off (as test_twai_phx1), poshist as the tactician's observe writes it."""
    for u in st["units"]:
        t.poshist.setdefault(u["id"], []).append((st["tick"], u["x"], u["z"]))
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, groups, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return gof(groups)


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line1"}


def dl_units(tick, z2=6.0, z6=6.0, x3=-63.0, z3=0.0, enemy_z=700.0, extra=()):
    """Block A1.3 (hoplite), A1.2 (pike), A1.6 (hoplite) from left to right, sword A1.7 right of it; A1.2 and A1.6
    6 m ahead of A1.3."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", HOP, x3, z3), unit("A1.2", PIKE, -21, z2),
          unit("A1.6", HOP, 21, z6), unit("A1.7", SWORD, 63, 0), unit("E1.1", SWORD, -60, enemy_z),
          unit("E1.2", SWORD, 60, enemy_z)] + list(extra)
    return scene(tick, us)


def line1(depth=100.0):
    return [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.6", "A1.7"], "task": "move", "to": [0, depth],
             "shape": "line", "face": [0, depth + 300], "run": False}]


print("--- 1. single run placement (fix a)")
logs = []
st = dl_units(10)
t = tactician(logs, ROLES, st)
o = run(t, st, line1())
w3 = o.get("A1.3", {})
check("1a: A1.2 and A1.6 6 m ahead wait (pure halt 'Line 1 pike wall waits')",
      o.get("A1.2", {}).get("name") == PKW.WALL + " waits" and o.get("A1.6", {}).get("name") == PKW.WALL + " waits",
      (o.get("A1.2"), o.get("A1.6")))
check("1b: the one moving unit A1.3 walks to its own place on the left (x about -65), not to the block centre "
      "behind its waiting neighbours", w3.get("name") == PKW.WALL and abs(w3["to"][0] + 65.0) <= 5.0, w3)
PKW.PKW1_FIX_ON = False
logs0 = []
t0 = tactician(logs0, ROLES, st)
o0 = run(t0, dl_units(10), line1())
PKW.PKW1_FIX_ON = True
check("1c: fix off: the old placement (A1.3 sent to the block centre, x about -25)",
      abs(o0.get("A1.3", {}).get("to", [99])[0] + 25.0) <= 5.0, o0.get("A1.3"))


print("--- 2. the deadlock scene resolves (fix b, c): A1.3 never comes level")


def deadlock(fix, ticks=50, hist3=True):
    """A1.3 swings sideways at z 0 (it walks round its neighbours); a waiting unit stands, a walking one gains 1.5 m."""
    PKW.PKW1_FIX_ON = fix
    logs = []
    z = {"A1.2": 6.0, "A1.6": 6.0}
    st = dl_units(10)
    t = tactician(logs, ROLES, st)
    waited = {}
    try:
        for k in range(ticks):
            tick = 10 + k
            st = dl_units(tick, z["A1.2"], z["A1.6"], x3=-63.0 + (30.0 if k % 2 else 0.0))
            if not hist3:
                t.poshist.pop("A1.3", None)
            o = run(t, st, line1())
            if not hist3:
                t.poshist.pop("A1.3", None)
            for uid in z:
                if o.get(uid, {}).get("name") == PKW.WALL + " waits":
                    waited.setdefault(uid, []).append(tick)
                else:
                    z[uid] += 1.5
    finally:
        PKW.PKW1_FIX_ON = True
    return t, st, logs, waited


t, st, logs, waited = deadlock(True)
last = max([x for v in waited.values() for x in v] or [10])
check("2a: fix on: the waits end within PKW1_WAIT_MAX_S (%d s) of the start" % PKW.PKW1_WAIT_MAX_S,
      waited and last - 10 < PKW.PKW1_WAIT_MAX_S, waited)
check("2b: the stuck A1.3 is left out of the wall line, logged 'PKW1: A1.3 does not hold the wall line'",
      any(l.startswith("PKW1: A1.3 does not hold the wall line") for l in logs), [l for l in logs if "PKW1" in l])
bl = PKW.block_line(t, st)
check("2c: CO1's anchor (block_line) follows the walking members, not the stuck A1.3 at z 0",
      bl is not None and bl[0] > 20.0, bl)
t0, st0, logs0, waited0 = deadlock(False)
check("2d: fix off: the old deadlock (A1.2 and A1.6 wait all 50 s)",
      len(waited0.get("A1.2", [])) == 50 and len(waited0.get("A1.6", [])) == 50, {k: len(v) for k, v in waited0.items()})

print("--- 3. max wait (fix c) without the stuck rule (A1.3 has no position history)")
t, st, logs, waited = deadlock(True, ticks=40, hist3=False)
w2 = waited.get("A1.2", [])
check("3a: A1.2 waits at most PKW1_WAIT_MAX_S, then walks on, logged 'PKW1: A1.2 waited 20 s for the wall line'",
      w2 and w2[0] == 10 and 10 + PKW.PKW1_WAIT_MAX_S not in w2 and any(
          l.startswith("PKW1: A1.2 waited 20 s for the wall line") for l in logs), (w2, [l for l in logs if "PKW1" in l]))
check("3b: after the max wait it walks PKW1_WAIT_FREE_S before it may wait again",
      not any(10 + PKW.PKW1_WAIT_MAX_S <= x < 10 + PKW.PKW1_WAIT_MAX_S + PKW.PKW1_WAIT_FREE_S for x in w2), w2)

print("--- 4. a member with a PR1 contact pair never waits (fix d, full Tactician.step)")
LINE4 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "line1", "A1.6": "line1"}


def pr1_units(tick, ez, z5=0.0):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -110, 0), unit("A1.3", HOP, -22, 0),
          unit("A1.5", PIKE, 22, z5), unit("A1.6", SWORD, 110, 0)]
    us += [unit("E1.%d" % (k + 1), SWORD, x, ez[k]) for k, x in enumerate((-110, -22, 22, 110))]
    return scene(tick, us)


def pr1_run(fix):
    PKW.PKW1_FIX_ON = fix
    try:
        logs = []
        st = pr1_units(60, (90, 90, 90, 90))
        t = tactician(logs, LINE4, st, phase="engage")
        t.step(st)
        st = pr1_units(61, (20, 60, 70, 90), z5=10.0)
        t.step(st)
        return gof(t.last_groups), PRF.contact_pairs(t) or {}
    finally:
        PKW.PKW1_FIX_ON = True


o, pr = pr1_run(True)
check("4a: fix on: the pike A1.5 10 m ahead with its PR1 pair E1.3 60 m away attacks it (no wait)",
      pr.get("A1.5") == "E1.3" and o.get("A1.5", {}).get("task") == "attack"
      and o["A1.5"].get("target") == "E1.3", (pr, o.get("A1.5")))
o0, pr0 = pr1_run(False)
check("4b: fix off: it waits and its PR1 attack is dropped (the old rule)",
      o0.get("A1.5", {}).get("name") == PKW.WALL + " waits", (pr0, o0.get("A1.5")))

print("--- 5. an even march is unchanged")


def even(fix):
    PKW.PKW1_FIX_ON = fix
    try:
        logs = []
        st = dl_units(10, 0.0, 0.0, z3=0.0)
        t = tactician(logs, ROLES, st)
        gs = line1()
        run(t, st, gs)
        return json.dumps(gs, sort_keys=True), logs
    finally:
        PKW.PKW1_FIX_ON = True


g1, l1 = even(True)
g0, l0 = even(False)
check("5a: all members level: the same groups with the fix on and off, one 'Line 1 pike wall' with all three",
      g1 == g0 and '"Line 1 pike wall"' in g1 and l1 == l0, (g1, g0))

print("--- 6. BA1: Claude's attack order for one member moves the whole block straight ahead")
import twai_blockattack as BA  # noqa: E402
import twai_blockorder as BO  # noqa: E402


def ba_scene(tick, e7=(-21.0, 200.0), extra=()):
    """The block level at z 0, the sword A1.7 right of it; E1.7 in front of the block, Claude's target E1.2 far right."""
    return dl_units(tick, 0.0, 0.0, enemy_z=700.0, extra=[unit("E1.7", SWORD, e7[0], e7[1]),
                                                          unit("E1.9", SWORD, 250, 150)] + list(extra))


def claude(t, uid="A1.3", eid="E1.9", now=10, secs=60):
    t.directives[uid] = ({"unit": uid, "action": "attack", "target": eid}, now + secs, now)
    return {"name": "Claude: %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
            "on_target_lost": "nearest"}


def ba_groups(t, uid="A1.3"):
    gs = line1(0.0)
    gs[0]["units"].remove(uid)
    return gs + [claude(t, uid)]


logs = []
st = ba_scene(10)
t = tactician(logs, ROLES, st, phase="hold", posture="defend")
gs = ba_groups(t)
o = run(t, st, gs)
walls = [g for g in gs if g["name"].startswith(PKW.WALL)]
inwall = {u for g in walls for u in g["units"]}
check("6a: A1.3's order: all three members in the wall (no Claude group), the wall walks straight to E1.7's depth "
      "(z 200), logged 'BA1: Claude ordered A1.3 to attack E1.9: the whole block advances ... (E1.7'",
      inwall == {"A1.3", "A1.2", "A1.6"} and not any(g["name"].startswith("Claude") for g in gs)
      and all(abs(g["to"][1] - 200.0) <= 5.0 for g in walls) and any(
          l.startswith("BA1: Claude ordered A1.3 to attack E1.9: the whole block advances straight into the enemy in "
                       "front (E1.7") for l in logs), ([(g["name"], g["units"], g.get("to")) for g in gs], logs))
check("6b: the side target E1.9 does not wheel the block: the wall faces straight ahead at the block's own place, "
      "nobody attacks E1.9", walls and all(abs(g["face"][0] - g["to"][0]) <= 0.01 and abs(g["to"][0]) <= 40.0
                                           for g in walls) and not any(g.get("target") == "E1.9" for g in gs),
      [(g["name"], g.get("to"), g.get("face"), g.get("target")) for g in gs])
check("6c: the rest of line 1 (A1.7) keeps its place at z 0; the directive is kept while the block attacks",
      abs(o.get("A1.7", {}).get("positions", [{"z": 99}])[0]["z"]) <= 5.0 and "A1.3" in t.directives
      and BA.running(t, st), (o.get("A1.7"), t.directives))
w = PKW.phalanx_wish(t, st["by_id"]["A1.2"], walls[0], t.foes(st), st)
check("6d: the phalanx stays on during the block attack (200 m from the enemy, a march)", w and w[0] == "on", w)

print("--- 7. BA1 ends: no foot in front, contact, the directive ends")
logs = []
st = ba_scene(10, e7=(300.0, 200.0))
t = tactician(logs, ROLES, st, phase="hold", posture="defend")
gs = ba_groups(t)
o = run(t, st, gs)
check("7a: no enemy foot in front of the block: the directive is popped, logged 'BA1: no enemy foot in front of the "
      "block: directive for A1.3 ignored', the block stays in line 1 at z 0",
      "A1.3" not in t.directives and any(l == "BA1: no enemy foot in front of the block: directive for A1.3 ignored"
                                         for l in logs) and abs(o.get("A1.3", {}).get("to", [0, 99])[1]) <= 5.0,
      (o.get("A1.3"), logs))
logs = []
st = ba_scene(10)
t = tactician(logs, ROLES, st, phase="hold", posture="defend")
run(t, st, ba_groups(t))
st = ba_scene(11, e7=(-21.0, 15.0))
gs = line1(0.0)
gs[0]["units"].remove("A1.3")
gs.append({"name": "Claude: A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.9", "run": True})
BO.BO1_ON = False   # BO1 pin: in contact BO1 drops the side target E1.9 first (test_twai_bo1); here BA1's own contact end
run(t, st, gs)
BO.BO1_ON = True
check("7b: a member in melee: logged 'BA1: block in contact: normal block fight', the directives are popped",
      any(l == "BA1: block in contact: normal block fight" for l in logs) and "A1.3" not in t.directives
      and not BA.running(t, st), (logs, t.directives))
logs = []
st = ba_scene(10)
t = tactician(logs, ROLES, st, phase="hold", posture="defend")
run(t, st, ba_groups(t))
t.directives.pop("A1.3", None)
st = ba_scene(11)
o = run(t, st, line1(0.0))
check("7c: the directive ended: logged 'BA1: Claude's directive ended', the block back in line 1 at z 0",
      any(l.startswith("BA1: Claude's directive ended") for l in logs) and not BA.running(t, st)
      and abs(o.get("A1.3", {}).get("to", [0, 99])[1]) <= 5.0, (o.get("A1.3"), logs))


def holder_melee(fix):
    """RT1: the directive holder A1.3 itself reaches melee (E1.7 15 m in front of it, 42 m from A1.2)."""
    BA.BA1_HOLDER_ON = fix
    try:
        logs = []
        st = ba_scene(10)
        t = tactician(logs, ROLES, st, phase="hold", posture="defend")
        run(t, st, ba_groups(t))
        st = ba_scene(11, e7=(-63.0, 15.0))
        gs = line1(0.0)
        gs[0]["units"].remove("A1.3")
        gs.append({"name": "Claude: A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.9", "run": True})
        BO.BO1_ON = False   # BO1 pin as in 7b: BO1 would drop the side target E1.9 itself
        run(t, st, gs)
        return logs, dict(t.directives), BA.running(t, st)
    finally:
        BO.BO1_ON = True
        BA.BA1_HOLDER_ON = True


logs, dirs, runs = holder_melee(True)
check("7d (RT1): the holder A1.3 itself in melee (exempt from the wall): 'BA1: block in contact', its directive is "
      "popped (no lone Claude attack out of the block)",
      any(l == "BA1: block in contact: normal block fight" for l in logs) and "A1.3" not in dirs and not runs,
      ([l for l in logs if "BA1" in l], dirs))
logs, dirs, runs = holder_melee(False)
check("7e (RT1): fix off: the old gap ('BA1: Claude's directive ended', the directive stays)",
      any(l.startswith("BA1: Claude's directive ended") for l in logs) and "A1.3" in dirs,
      ([l for l in logs if "BA1" in l], dirs))

print("--- 8. BA1 off, siege, full Tactician.step")
BA.BA1_ON = False
logs = []
st = ba_scene(10)
t = tactician(logs, ROLES, st, phase="hold", posture="defend")
gs = ba_groups(t)
run(t, st, gs)
BA.BA1_ON = True
check("8a: switch off: the directive is dropped as before ('PHX1: directive for A1.3 dropped'), no BA1 line",
      "A1.3" not in t.directives and any(l.startswith("PHX1: directive for A1.3 dropped") for l in logs)
      and not any(l.startswith("BA1") for l in logs), logs)
logs = []
st = ba_scene(10)
t = tactician(logs, ROLES, st, phase="hold", posture="defend")
t.siege_def = lambda: True
gs = ba_groups(t)
before = json.dumps(gs, sort_keys=True)
run(t, st, gs)
check("8b: siege: groups and the directive unchanged, no BA1 line",
      json.dumps(gs, sort_keys=True) == before and "A1.3" in t.directives and not any("BA1" in l for l in logs), gs)
logs = []
st = ba_scene(10)
t = tactician(logs, ROLES, st, phase="hold", posture="defend")
warn = t.set_directives([{"unit": "A1.2", "action": "attack", "target": "E1.9", "seconds": 60}], st)
t.step(st)
walls = [g for g in t.last_groups if g["name"].startswith(PKW.WALL)]
check("8c: full step: Claude's attack order for the pike A1.2 moves the whole block (the wall to z about 200), "
      "the switch is on by default", BA.BA1_ON is True and walls and {u for g in walls for u in g["units"]} >= {
          "A1.2", "A1.3", "A1.6"} and all(g.get("task") != "move" or abs(g["to"][1] - 200.0) <= 5.0 for g in walls)
      and any(l.startswith("BA1: Claude ordered A1.2") for l in logs),
      (warn, [(g["name"], g["units"], g.get("to")) for g in t.last_groups], [l for l in logs if "BA1" in l
                                                                             or "irective" in l]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
