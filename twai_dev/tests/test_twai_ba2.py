"""test_twai_ba2.py - BA2 (owner 23.11.): each unit of the phalanx block binds the enemy in front of its own slot,
one to one, left to right (twai_blocktarget.py, hooks in twai_pikewall._battle / _phx_battle and twai_front2._spread).
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json (Gre_Bronze_Shield_Pike
is a pike, AOR_9_lucanian_hoplites a hoplite). Scene 1 is the shape of game test 20261123_200448 battle 1: the old
per-slot pick sent A1.3 and A1.2 onto E1.4 while E1.2 stood free in front of the block. Section 7 is BA2c (fix
05.12.2026, BA2C_ON): no block member walks off the block's front (its full-step guard is test_twai_ws1b.py F).
Start: python twai_dev\\tests\\test_twai_ba2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_blocktarget as BT
import twai_front2 as F2
import twai_pairfront as PRF
import twai_pikewall as PKW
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


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line1"}


def tactician(logs, st, phase="engage", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def block(enemies, tick=10, a3=(-42, 0), a6=(42, 0), extra=()):
    """Block A1.3 (hoplite), A1.2 (pike), A1.6 (hoplite) left to right at z 0, slots -42, 0, 42."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", HOP, a3[0], a3[1]), unit("A1.2", PIKE, 0, 0),
          unit("A1.6", HOP, a6[0], a6[1])] + [unit(eid, SWORD, x, z, width=w) for eid, x, z, w in enemies] + list(extra)
    return scene(tick, us)


def line1():
    return [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.6"], "task": "move", "to": [0, 0], "shape": "line",
             "face": [0, 300], "run": False}]


def run(t, st, groups, pr1=False):
    """One late pass (PR1 off unless pr1: then tac._pr1 is set by the caller), poshist as the tactician's observe."""
    t.tick = st["tick"]
    for u in st["units"]:
        t.poshist.setdefault(u["id"], []).append((st["tick"], u["x"], u["z"]))
    PRF.PR1_ON = pr1
    try:
        PKW.apply(t, st, groups, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return {g["units"][0]: g.get("target") for g in groups if g["name"].startswith(PKW.WALL + " A1.")}


def ba2(logs):
    return [l for l in logs if l.startswith("BA2:")]


GAME = [("E1.2", -66, 30, 40.0), ("E1.4", -21, 30, 40.0), ("E1.5", 60, 30, 40.0)]

print("--- 1. three block units against three enemies: three distinct targets by slot")
logs = []
st = block(GAME)
t = tactician(logs, st)
tg = run(t, st, line1())
check("1a: three wall attacks on three distinct enemies", len(tg) == 3 and len(set(tg.values())) == 3, tg)
check("1b: by slot left to right: A1.3 on E1.2, A1.2 on E1.4, A1.6 on E1.5",
      tg == {"A1.3": "E1.2", "A1.2": "E1.4", "A1.6": "E1.5"}, tg)
check("1c: logged 'BA2: block targets by slot: A1.3 on E1.2, A1.2 on E1.4, A1.6 on E1.5'",
      any(l.startswith("BA2: block targets by slot: A1.3 on E1.2, A1.2 on E1.4, A1.6 on E1.5") for l in logs), logs)
n0 = len(ba2(logs))
run(t, block(GAME, tick=11), line1())
check("1d: same assignment next tick: no new BA2 line (log only on a change)", len(ba2(logs)) == n0 == 1, ba2(logs))
BT.BA2_ON = False
logs0 = []
st = block(GAME)
t0 = tactician(logs0, st)
tg0 = run(t0, st, line1())
BT.BA2_ON = True
check("1e: switch off: the old per-slot pick (A1.3 and A1.2 both on E1.4, E1.2 free), no BA2 line",
      tg0.get("A1.3") == "E1.4" and tg0.get("A1.2") == "E1.4" and "E1.2" not in tg0.values() and not ba2(logs0), tg0)

print("--- 2. three block units against two enemies: the spare joins beside or holds the flank")
logs = []
st = block([("E1.4", -42, 27, 20.0), ("E1.5", 0, 27, 20.0)])
t = tactician(logs, st)
gs = line1()
tg = run(t, st, gs)
g6 = next((g for g in gs if "A1.6" in g["units"]), {})
check("2a: A1.3 on E1.4, A1.2 on E1.5; the spare A1.6 has no target and stays in the wall (not on E1.5 behind A1.2)",
      tg.get("A1.3") == "E1.4" and tg.get("A1.2") == "E1.5" and "A1.6" not in tg
      and g6.get("name", "").startswith(PKW.WALL) and g6.get("task") != "attack", (tg, g6))
check("2b: logged 'A1.6 holds its slot as the block's flank'",
      any("A1.6 holds its slot as the block's flank" in l for l in ba2(logs)), ba2(logs))
logs = []
st = block([("E1.4", -42, 27, 20.0), ("E1.5", 28, 27, 40.0)])
t = tactician(logs, st)
BT.BA2B_ON, keepb = False, BT.BA2B_ON   # OS1 30.11.: BA2b lets a spare join only a losing holder (test_twai_os1)
tg = run(t, st, line1())
BT.BA2B_ON = keepb
check("2c: the wide E1.5 overlaps the spare's slot: A1.6 holds E1.5, the spare A1.2 joins beside it on E1.5 "
      "(its own slot, never behind), logged 'A1.2 beside A1.6 on E1.5' (BA2b off)",
      tg.get("A1.3") == "E1.4" and tg.get("A1.6") == "E1.5" and tg.get("A1.2") == "E1.5"
      and any("A1.2 beside A1.6 on E1.5" in l for l in ba2(logs)), (tg, ba2(logs)))

print("--- 3. the matching: no crossing, unequal counts, bound enemies, frontage")
st = block([])
t = tactician([], st)
FWD, LAT = (0.0, 1.0), (1.0, 0.0)
SLOTS = {"A1.3": -42.0, "A1.2": 0.0, "A1.6": 42.0}


def direct(enemies, a3=(-42, 0), a6=(42, 0), extra=(), tick=20):
    s = block(enemies, tick=tick, a3=a3, a6=a6, extra=extra)
    tt = tactician([], s)
    blk = [s["by_id"][x] for x in ("A1.3", "A1.2", "A1.6")]
    out = BT.assign(tt, s, blk, SLOTS, tt.foes(s), 0.0, 90.0, (0.0, 0.0), FWD, LAT)
    return {k: e["id"] for k, e in (out or {}).items()}, tt


r, _ = direct([("E1.2", -60, 30, 40.0), ("E1.3", -40, 30, 40.0), ("E1.4", 0, 30, 40.0), ("E1.5", 42, 30, 40.0)])
check("3a: 3 against 4: the extra enemy E1.2 on the far left does not shift the pairs (A1.3 E1.3, A1.2 E1.4, "
      "A1.6 E1.5)", r == {"A1.3": "E1.3", "A1.2": "E1.4", "A1.6": "E1.5"}, r)
r, _ = direct([("E1.2", -42, 30, 40.0), ("E1.4", 0, 30, 40.0), ("E1.5", 42, 30, 40.0)], a3=(40, -2), a6=(-40, -2))
check("3b: the bodies of A1.3 and A1.6 swapped (each nearer the other's enemy): targets still by slot, no crossing "
      "(A1.3 E1.2 on the left, A1.6 E1.5 on the right)", r == {"A1.3": "E1.2", "A1.2": "E1.4", "A1.6": "E1.5"}, r)
r, _ = direct([("E1.2", -42, 30, 40.0), ("E1.3", -80, 30, 40.0), ("E1.4", 0, 30, 40.0), ("E1.5", 42, 30, 40.0)],
              extra=[unit("A1.7", SWORD, -50, 45)])
check("3c: E1.2 already fights A1.7 (outside the block): A1.3 takes the free E1.3 instead",
      r.get("A1.3") == "E1.3" and r.get("A1.2") == "E1.4" and r.get("A1.6") == "E1.5", r)
r, _ = direct([("E1.2", -42, 30, 40.0), ("E1.4", 0, 30, 40.0), ("E1.9", 160, 30, 40.0)])
check("3d: E1.9 far beside the block frontage (plus margin) is not taken: A1.6 holds the flank",
      r == {"A1.3": "E1.2", "A1.2": "E1.4"}, r)
r, tt = direct([("E1.4", 0, 30, 40.0)])
check("3e: 3 against 1: one pair, the nearest slot (A1.2 on E1.4); E1.4 does not overlap the outer slots, so A1.3 "
      "and A1.6 hold the flanks (nobody behind A1.2)", r == {"A1.2": "E1.4"}
      and tt._ba2["map"] == {"A1.3": None, "A1.2": "E1.4", "A1.6": None}, (r, tt.__dict__.get("_ba2")))

print("--- 4. PR1 contact pairs of block members take the slot target")


def pr1_run(on):
    BT.BA2_ON = on
    lg = []
    s = block(GAME)
    tt = tactician(lg, s)
    tt._pr1 = {"frozen": True, "order": ["A1.3", "A1.2", "A1.6"], "contact": True,
               "pairs": {"A1.3": "E1.4", "A1.2": "E1.4", "A1.6": "E1.5"}}   # the game's double pair on E1.4
    try:
        return run(tt, s, line1(), pr1=True), lg
    finally:
        BT.BA2_ON = True


tg, lg = pr1_run(True)
check("4a: PR1 owns, its pairs put A1.3 and A1.2 on E1.4: BA2 gives A1.3 E1.2, A1.2 E1.4, A1.6 E1.5",
      tg == {"A1.3": "E1.2", "A1.2": "E1.4", "A1.6": "E1.5"}, (tg, lg))
tg, lg = pr1_run(False)
check("4b: switch off: PR1's pairs unchanged (A1.3 and A1.2 on E1.4)", tg.get("A1.3") == "E1.4"
      and tg.get("A1.2") == "E1.4", tg)
tt = tactician([], block(GAME, tick=30))
tt._ba2 = {"tick": 30, "map": {"A1.3": "E1.2", "A1.2": "E1.4", "A1.6": None}, "said": {}, "key": None}
live = {e["id"]: e for e in tt.foes(block(GAME, tick=30))}
out = BT.pr1(tt, {"tick": 30}, {"A1.3": live["E1.4"], "A1.2": live["E1.4"], "A1.6": live["E1.4"]}, live)
check("4c: a spare's PR1 pair on an enemy another member binds is dropped; the others take their slot targets",
      {k: e["id"] for k, e in out.items()} == {"A1.3": "E1.2", "A1.2": "E1.4"}, out)

out = BT.pr1(tt, {"tick": 30}, {"A1.3": live["E1.4"], "A1.6": live["E1.2"]}, live)
check("4d: distinct PR1 pairs stay as PR1 set them (PR1 owns the pairing in contact; BA2 only splits a shared enemy)",
      {k: e["id"] for k, e in out.items()} == {"A1.3": "E1.4", "A1.6": "E1.2"}, out)

BT.BA2_ON = True
lg = []
s5 = block([("E1.5", -42, 20, 40.0), ("E1.4", 42, 30, 40.0)])
tt = tactician(lg, s5)
tt._pr1 = {"frozen": True, "order": ["A1.3", "A1.2", "A1.6"], "contact": True,
           "pairs": {"A1.3": "E1.5", "A1.6": "E1.5"}}   # game 20:14:14 to 20:14:35: A1.6 by distance onto A1.3's E1.5
tg = run(tt, s5, line1(), pr1=True)
check("4e: A1.3 fights E1.5 (melee, out of the wall), PR1 sends A1.6 onto E1.5 too while E1.4 in front of A1.6 is "
      "free: A1.6 takes E1.4", tg.get("A1.6") == "E1.4" and "A1.3" not in tg, (tg, ba2(lg)))

print("--- 5. H2 never queues a block member that has a slot target")


def h2_run(on):
    BT.BA2_ON = on
    lg = []
    s = block([("E1.4", -40, 60, 40.0)], tick=40, a3=(-42, 0), a6=(-40, 2))
    tt = tactician(lg, s)
    tt.front_ref = (0.0, 0.0)
    tt._ba2 = {"tick": 39, "map": {"A1.3": "E1.4", "A1.2": None, "A1.6": None}, "said": {}, "key": None}
    gs = [{"name": "Claude: A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.4", "run": True,
           "on_target_lost": "nearest"},
          {"name": "Pair A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.4", "run": True,
           "on_target_lost": "nearest"}]
    try:
        F2.apply(tt, s, gs, tt.foes(s))
    finally:
        BT.BA2_ON = True
    return gs, lg


gs, lg = h2_run(True)
check("5a: A1.3 and A1.6 (on one spot) both aimed at E1.4 by earlier writers: no 'H2: ... queued behind' line, "
      "H2 leaves both groups", not any("queued behind" in l for l in lg)
      and [g["name"] for g in gs] == ["Claude: A1.3", "Pair A1.6"], (gs, lg))
gs, lg = h2_run(False)
check("5b: switch off: H2 queues one behind the other as in the game test", any(
    "queued behind" in l for l in lg), lg)
tt = tactician([], block(GAME))
tt._ba2 = {"tick": 10, "map": {"A1.3": "E1.2"}}
check("5c: H2 stays off the member only while the BA2 map is fresh (3 ticks)", BT.held(tt, "A1.3", 12)
      and not BT.held(tt, "A1.3", 20) and not BT.held(tt, "A1.7", 12), tt._ba2)

print("--- 6. switch, single member, errors, full step")
BT.BA2_ON = False
s = block(GAME)
tt = tactician([], s)
blk = [s["by_id"][x] for x in ("A1.3", "A1.2", "A1.6")]
off = BT.assign(tt, s, blk, SLOTS, tt.foes(s), 0.0, 90.0, (0.0, 0.0), FWD, LAT)
BT.BA2_ON = True
one = BT.assign(tt, s, blk[:1], SLOTS, tt.foes(s), 0.0, 90.0, (0.0, 0.0), FWD, LAT)
lg = []
tt = tactician(lg, s)
bad = BT.assign(tt, s, blk, {}, tt.foes(s), 0.0, 90.0, (0.0, 0.0), FWD, LAT)
check("6a: switch off, a single member and a broken input give None (the old pick), the error is caught",
      off is None and one is None and bad is None, (off, one, bad))
logs = []
st = block([("E1.2", -42, 50, 40.0), ("E1.4", 0, 50, 40.0), ("E1.5", 42, 50, 40.0)])
t = tactician(logs, st, phase="hold", posture="defend")
warn = t.set_directives([{"unit": "A1.2", "action": "attack", "target": "E1.5", "seconds": 60}], st)
t.step(st)
check("6b: full step: Claude's attack order moves the block (BA1) and BA2 assigns by slot (A1.3 E1.2, A1.2 E1.4, "
      "A1.6 E1.5); the switch is on by default", BT.BA2_ON is True and any(
          l.startswith("BA2: block targets by slot: A1.3 on E1.2, A1.2 on E1.4, A1.6 on E1.5") for l in logs)
      and not any("BA2" in l and "rror" in l for l in logs), (warn, [l for l in logs if "BA" in l]))

print("--- 7. BA2c (fix 05.12., game test 20261205_130221): no block member walks off the block's front")
import twai_brace as BRC  # noqa: E402

FOUR = [("E1.2", -42, 30, 40.0), ("E1.4", 0, 30, 40.0), ("E1.5", 42, 30, 40.0), ("E1.9", 75, 30, 40.0)]
r, tt = direct(FOUR)
s7 = block(FOUR, tick=20)
fb = {e["id"]: e for e in tt.foes(s7)}
rider = dict(fb["E1.9"], id="E1.8", type="Rom_Equites", kind="cav")
w9, w5, wr = BT.walks_off(tt, s7, "A1.6", fb["E1.9"]), BT.walks_off(tt, s7, "A1.6", fb["E1.5"]), \
    BT.walks_off(tt, s7, "A1.6", rider)
BT.BA2C_ON, keepc = False, BT.BA2C_ON
w9off = BT.walks_off(tt, s7, "A1.6", fb["E1.9"])
BT.BA2C_ON = keepc
check("7a: E1.9 33 m beside A1.6's slot (A1.6 on E1.5 by slot): it would walk off (gap to A1.2); its slot target E1.5,"
      " a rider there and the switch off: no walk off", r == {"A1.3": "E1.2", "A1.2": "E1.4", "A1.6": "E1.5"}
      and "gap" in w9 and "A1.2" in w9 and w5 == "" and wr == "" and w9off == "", (r, w9, w5, wr, w9off))
lg7 = []
tt.log = lg7.append
out = BT.pr1(tt, s7, {"A1.3": fb["E1.2"], "A1.2": fb["E1.4"], "A1.6": fb["E1.9"]}, fb)
check("7b: PR1 pairs A1.6 with the off-lane E1.9 by distance: it takes its free slot target E1.5, logged 'BA2c: A1.6 "
      "does not take E1.9 (PR1 pair)'", {k: e["id"] for k, e in out.items()} == {"A1.3": "E1.2", "A1.2": "E1.4",
                                                                                "A1.6": "E1.5"}
      and any(l.startswith("BA2c: A1.6 does not take E1.9 (PR1 pair)") and "slot target E1.5" in l for l in lg7), (
          out, lg7))
TWO = [("E1.2", -42, 30, 40.0), ("E1.4", 0, 30, 40.0), ("E1.9", 110, 30, 40.0)]
r2, t2 = direct(TWO)
s72 = block(TWO, tick=20)
f2 = {e["id"]: e for e in t2.foes(s72)}
o2 = BT.pr1(t2, s72, {"A1.2": f2["E1.4"], "A1.6": f2["E1.9"]}, f2)
r3, t3 = direct(FOUR, a6=(70, 15))   # A1.6 already within contact of E1.9: its melee
s73 = block(FOUR, tick=20, a6=(70, 15))
f3 = {e["id"]: e for e in t3.foes(s73)}
o3 = BT.pr1(t3, s73, {"A1.2": f3["E1.4"], "A1.6": f3["E1.9"]}, f3)
check("7c: the spare A1.6 (no slot target) loses its PR1 pair E1.9 68 m beside its slot: it holds its slot; a member "
      "within contact of its enemy keeps it", t2._ba2["map"].get("A1.6") is None and {k: e["id"] for k, e in o2.items()}
      == {"A1.2": "E1.4"} and o3["A1.6"]["id"] == "E1.9", (r2, o2, o3))
FAR = [("E1.2", -42, 30, 40.0), ("E1.4", 0, 30, 40.0), ("E1.9", 75, 100, 40.0)]   # E1.9 beyond BA2's depth window
r4, t4 = direct(FAR)
s74 = block(FAR, tick=20)
u6, f4 = s74["by_id"]["A1.6"], t4.foes(s74)
ff_on = BRC.front_foe(t4, s74, u6, f4, 150.0)
BT.BA2C_ON, keepc = False, BT.BA2C_ON
ff_off = BRC.front_foe(t4, s74, u6, f4, 150.0)
BT.BA2C_ON = keepc
check("7d: PR1b front foe of the spare A1.6: E1.9 lies in its WS1b lane but 33 m beside its slot: none (switch off: "
      "E1.9)", t4._ba2["map"].get("A1.6") is None and ff_on is None and ff_off == "E1.9", (r4, ff_on, ff_off))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
