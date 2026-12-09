"""test_twai_os1.py - OS1: never attack an enemy from the side where an own unit already fights it, unless that unit is
losing (twai_oneside.py, hooks in Tactician.step after FC2, Tactician.free_flank_groups and twai_exec flank_point),
plus BA2b in twai_blocktarget.py (lane cap, spare only beside a losing holder, the touching member keeps in pr1).
Synthetic scenes in metres (army faces +z), types from twai_units.json. Scene 1 is battle 1 of game test
20261130_000308 (A1.3 holds E1.7 from the east, A1.6 sent about 20 deg from A1.3's side), scene 2 is battle 2 (A1.2
holds E1.4, BA2 kept A1.3 on it). Start: python twai_dev\\tests\\test_twai_os1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import inspect
import os

import twai_tactics as T
import twai_oneside as OS
import twai_blocktarget as BT
import twai_exec as X
import twai_gangup as GU

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
OS.OS1_ON = BT.BA2B_ON = True   # the package under test (also when the regression runs with the switch off)
HOP, PIKE, SWORD, RIDER = "AOR_9_lucanian_hoplites", "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "MERC_Sam_Hired_Riders"


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0, bearing=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(st, logs):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "attack"}
    t.roles = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.5": "hammer_right", "A1.8": "line2"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def atk(uid, target, name="Pair", **kw):
    g = {"name": "%s %s" % (name, uid), "units": [uid], "task": "attack", "target": target, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def run(t, st, groups):
    gs = copy.deepcopy(groups)
    t.tick = st["tick"]
    OS.apply(t, st, gs, t.foes(st))
    return gs, {x: g for g in gs for x in g["units"]}


def approach(st, g, uid, eid):
    """Direction (from the enemy) the attack of uid comes from, as twai_gangup._dir sees it."""
    c = __import__("twai_front2")._Ctx(t, st, [g], t.foes(st))
    return GU._dir(c, st["by_id"][eid], st["by_id"][uid], g.get("attack_from"))


def make_losing(t, uid, now):
    t.hist[uid] = [(now - 40, 300), (now, 100)]


# --- scene 1: battle 1, A1.3 holds E1.7 from the east ---------------------------------------------------------------
logs = []
S1 = [unit("A1.3", HOP, -9, 52), unit("A1.2", PIKE, 0, 0), unit("A1.6", HOP, 40, 74),
      unit("E1.7", SWORD, -29, 49, men=200, bearing=90.0)]
st = scene(100, copy.deepcopy(S1))
t = tactician(st, logs)
e7, a3 = st["by_id"]["E1.7"], st["by_id"]["A1.3"]
hd = (a3["x"] - e7["x"], a3["z"] - e7["z"])
g0 = atk("A1.6", "E1.7")
old = T.angle_between(approach(st, g0, "A1.6", "E1.7"), hd)
check("scene 1 setup: A1.6 comes within 60 deg of A1.3's side (about 20 deg, game log GL599)", old < 30, old)
gs, by = run(t, st, [g0])
g6 = by["A1.6"]
new = T.angle_between(approach(st, g6, "A1.6", "E1.7"), hd)
check("scene 1: a free A1.6 keeps E1.7 and attacks from a free side",
      g6["task"] == "attack" and g6["target"] == "E1.7" and g6.get("attack_from") in ("flank", "rear"), g6)
check("scene 1: the new approach is at least 60 deg from A1.3's", new >= 60.0, new)
line = [x for x in logs if x.startswith("OS1: A1.6 on E1.7: attacks from the")]
ok1 = len(line) == 1 and "(holder A1.3 from" in line[0] and line[0].endswith("losing no)")
run(t, scene(101, copy.deepcopy(S1)), [g0])
check("log 'OS1: A1.6 on E1.7: <what> (holder A1.3 from <deg> deg, losing no)', not again one tick later",
      ok1 and len([x for x in logs if x.startswith("OS1: A1.6 on E1.7: attacks")]) == 1, logs)
_, by2 = run(t, scene(102, copy.deepcopy(S1)), [g0])
check("no churn: the same re-aim on the next ticks", by2["A1.6"] == g6, (by2["A1.6"], g6))

# LH1 member (the game case: LH1 sent A1.6 at E1.7 from its line place): it holds its line slot
st = scene(110, copy.deepcopy(S1))
st["lh1_line"] = ["A1.2", "A1.3", "A1.6"]
t = tactician(st, [])
t._pr1 = {"place": {"A1.6": (42.0, 0.0), "A1.3": (-42.0, 0.0), "A1.2": (0.0, 0.0)}}
_, by = run(t, st, [atk("A1.6", "E1.7", name="Line 1 LH1")])
g6 = by["A1.6"]
check("scene 1: the LH1 member A1.6 holds its line slot (Line 1 OS1, PR1 place lateral 42)",
      g6["name"] == "Line 1 OS1 A1.6" and g6["task"] == "move" and abs(g6["to"][0] - 42.0) < 0.5, g6)

# the owner exception: a losing holder lets the attack through
st = scene(120, copy.deepcopy(S1))
t = tactician(st, logs)
make_losing(t, "A1.3", 120)
# STR1b 09.12.: stats measure (owner): 150 hoplites against 200 swordsmen are not clearly losing on stats; 80 left are
st["by_id"]["A1.3"]["men"], t.hist["A1.3"] = 80, [(80, 300), (120, 80)]
check("losing setup: A1.3 is clearly losing (twai_relief2.losing)",
      OS.holder_losing(t, st["by_id"]["A1.3"], t.foes(st), 120))
_, by = run(t, st, [g0])
check("losing holder: A1.6 attacks as ordered (owner exception)", by["A1.6"] == g0, by["A1.6"])
check("losing holder: logged with 'losing yes'", any("losing yes" in x for x in logs), logs[-2:])

# Claude's direct attacks too (owner: never); a group of two is split
st = scene(130, copy.deepcopy(S1))
t = tactician(st, [])
gs, by = run(t, st, [atk("A1.6", "E1.7", name="Claude: strike")])
check("Claude's direct attack is re-aimed (name kept, attack_from set)",
      by["A1.6"]["name"] == "Claude: strike A1.6" and by["A1.6"].get("attack_from") in ("flank", "rear"), by["A1.6"])
cg = {"name": "Claude: both", "units": ["A1.3", "A1.6"], "task": "attack", "target": "E1.7", "run": True}
gs, by = run(t, st, [cg])
check("a group of two: the holder A1.3 stays, A1.6 gets a group of its own with a free side",
      by["A1.3"]["units"] == ["A1.3"] and by["A1.6"]["units"] == ["A1.6"] and by["A1.6"].get("attack_from")
      and len(gs) == 2, gs)
gs, by = run(t, st, [atk("A1.6", "E1.7", name="Relief"), atk("A1.2", "E1.7", name="Withdraw")])
check("relief and exit groups are never touched", gs == [atk("A1.6", "E1.7", name="Relief"),
                                                         atk("A1.2", "E1.7", name="Withdraw")], gs)

# --- rider spear-front rule: a pike held from the front; foot takes the flank, a rider only the rear ---------------
PS = [unit("E1.4", PIKE, 0, 60, men=200), unit("A1.2", SWORD, 0, 54), unit("A1.6", SWORD, 10, 20),
      unit("A1.5", RIDER, -10, 20)]
st = scene(140, copy.deepcopy(PS))
t = tactician(st, [])
t.hist["A1.2"] = [(130, 160), (140, 150)]   # melee evidence: the pike's front faces A1.2
_, by = run(t, st, [atk("A1.6", "E1.4"), atk("A1.5", "E1.4", name="Hammer")])
check("foot behind the holder of a pike: attacks from the flank", by["A1.6"].get("attack_from") == "flank", by["A1.6"])
check("rider behind the holder of a pike: the rear, never the pike flank (D1 90 deg)",
      by["A1.5"].get("attack_from") == "rear", by["A1.5"])

# no free side at all: it holds facing the enemy
RS = [unit("E1.4", SWORD, 0, 0, men=200), unit("A1.2", SWORD, 0, -20), unit("A1.3", SWORD, 20, 0),
      unit("A1.6", SWORD, -20, 0), unit("A1.7", SWORD, 0, 20), unit("A1.8", SWORD, 10, -80)]
st = scene(150, copy.deepcopy(RS))
t = tactician(st, [])
_, by = run(t, st, [atk("A1.8", "E1.4")])
check("every side held: it holds facing the enemy (OS1 holds, no engage reflex)",
      by["A1.8"]["name"] == "OS1 holds A1.8" and by["A1.8"]["task"] == "halt" and "engage_within_m" not in by["A1.8"],
      by["A1.8"])

# --- F3 groups unchanged: a hammer from the rear and an attack with no holder stay as they are ---------------------
st = scene(160, copy.deepcopy(PS))
t = tactician(st, [])
t.hist["A1.2"] = [(150, 160), (160, 150)]
f3 = [atk("A1.5", "E1.4", name="F3 gang", attack_from="rear"),
      atk("A1.6", "E1.9")]
st["units"].append(unit("E1.9", SWORD, 200, 200))
st["by_id"]["E1.9"] = st["units"][-1]
gs, _ = run(t, st, f3)
check("F3 groups unchanged: rear gang rider and an attack on an enemy nobody holds", gs == f3, gs)

# --- scene 2: battle 2, A1.2 holds E1.4; the block member A1.3 behind A1.2 holds its slot --------------------------
S2 = [unit("A1.3", HOP, 5, -15), unit("A1.2", PIKE, 0, 0), unit("A1.6", HOP, 42, 0),
      unit("E1.4", SWORD, 0, 20, men=200)]
st = scene(170, copy.deepcopy(S2))
t = tactician(st, [])
t._pkw1 = {"mt": 170, "phal": {"A1.2", "A1.3", "A1.6"}}
t._pr1 = {"place": {"A1.3": (-42.0, 0.0), "A1.2": (0.0, 0.0), "A1.6": (42.0, 0.0)}}
_, by = run(t, st, [atk("A1.3", "E1.4", name="Line 1 pike wall"), atk("A1.2", "E1.4", name="Line 1 pike wall")])
check("scene 2: block member A1.3 does not walk onto A1.2: holds its slot (lateral -42); A1.2 keeps E1.4",
      by["A1.3"]["name"] == "Line 1 OS1 A1.3" and abs(by["A1.3"]["to"][0] + 42.0) < 0.5
      and by["A1.2"]["target"] == "E1.4" and by["A1.2"]["task"] == "attack", by)

# BA2b in pr1: the member already touching keeps the enemy (old: the slot owner A1.3)
live = {"E1.4": st["by_id"]["E1.4"]}
t._ba2 = {"tick": 170, "map": {"A1.3": "E1.4", "A1.2": None, "A1.6": None}, "held": {}}
att = {"A1.3": live["E1.4"], "A1.2": live["E1.4"]}
new = BT.pr1(t, st, dict(att), live)
BT.BA2B_ON = False
old = BT.pr1(t, st, dict(att), live)
BT.BA2B_ON = True
check("BA2b pr1: A1.2 (touching) keeps E1.4, A1.3 holds its slot; old: the slot owner A1.3 kept it",
      sorted(new) == ["A1.2"] and sorted(old) == ["A1.3"], (sorted(new), sorted(old)))

# BA2b lane cap and the spare rule
BL = [unit("A1.3", HOP, -42, 0), unit("A1.2", PIKE, 0, 0), unit("A1.6", HOP, 42, 0)]


def ba2(enemies, tick, losing=None):
    st = scene(tick, copy.deepcopy(BL) + enemies)
    t = tactician(st, [])
    if losing:
        make_losing(t, losing, tick)
    block = [st["by_id"][x] for x in ("A1.3", "A1.2", "A1.6")]
    sl = {"A1.3": -42.0, "A1.2": 0.0, "A1.6": 42.0}
    out = BT.assign(t, st, block, sl, t.foes(st), 0.0, 80.0, (0.0, 0.0), (0.0, 1.0), (1.0, 0.0)) or {}
    return {k: v["id"] for k, v in out.items()}


far = [unit("E1.2", SWORD, 0, 40), unit("E1.3", SWORD, 95, 40)]
on = ba2(copy.deepcopy(far), 180)
BT.BA2B_ON, keepc = False, BT.BA2C_ON
BT.BA2C_ON = False   # the old code: BA2c (05.12.) also refuses E1.3, its centre lies beyond the frontage margin
off = ba2(copy.deepcopy(far), 181)
BT.BA2B_ON, BT.BA2C_ON = True, keepc
check("BA2b lane cap: no pair 53 m beside A1.6's slot (lane 45 m); old code paired it",
      "A1.6" not in on and off.get("A1.6") == "E1.3", (on, off))
wide = [unit("E1.2", SWORD, 15, 15, men=300, width=100.0)]
on = ba2(copy.deepcopy(wide), 190)
BT.BA2B_ON = False
off = ba2(copy.deepcopy(wide), 191)
BT.BA2B_ON = True
los = ba2(copy.deepcopy(wide), 192, losing="A1.2")
check("BA2b spare: no join beside the holder A1.2 while it is not losing (old: joined)",
      on == {"A1.2": "E1.2"} and off.get("A1.6") == "E1.2", (on, off))
check("BA2b spare: joins beside a losing holder", los.get("A1.6") == "E1.2" and los.get("A1.2") == "E1.2", los)

# --- executor flank_point: the run-up goes to the side free of own units -------------------------------------------
FX = [unit("E1.4", SWORD, 0, 0), unit("A1.2", SWORD, 0, -20), unit("A1.3", SWORD, 22, 0),
      unit("A1.5", RIDER, 60, -40)]
st = scene(200, copy.deepcopy(FX))
st["pa1_field"] = True
m = {"since": 200, "group": {"units": ["A1.5"]}, "phase": None}
p_on = X.Executor.flank_point(None, st["by_id"]["A1.5"], st["by_id"]["E1.4"], "flank", dict(m), st)
OS.OS1_ON = False
p_off = X.Executor.flank_point(None, st["by_id"]["A1.5"], st["by_id"]["E1.4"], "flank", dict(m), st)
OS.OS1_ON = True
st.pop("pa1_field")
p_sg = X.Executor.flank_point(None, st["by_id"]["A1.5"], st["by_id"]["E1.4"], "flank", dict(m), st)
check("executor: near flank held by A1.3: the run-up goes to the free far flank (old and sieges: the near one)",
      p_on is not None and p_off is not None and p_sg is not None and p_on[0] < -30 and p_off[0] > 30
      and p_sg[0] > 30, (p_on, p_off, p_sg))

# --- Free flank: an enemy without a free side is no flank target -------------------------------------------------
st = scene(210, copy.deepcopy(RS))
t = tactician(st, [])
e4 = st["by_id"]["E1.4"]
two = [x for x in copy.deepcopy(RS) if x["id"] not in ("A1.6", "A1.7")]
st2 = scene(211, two)
check("Free flank pool: an enemy held on every side is dropped, held from two sides it stays",
      OS.flank_pool(t, st, st["by_id"]["A1.8"], [e4], t.foes(st)) == []
      and [e["id"] for e in OS.flank_pool(t, st2, st2["by_id"]["A1.8"], [st2["by_id"]["E1.4"]], t.foes(st2))]
      == ["E1.4"])
src = inspect.getsource(T.Tactician.free_flank_groups) + inspect.getsource(T.Tactician.step)
check("hooks: Tactician.step calls OS.apply, free_flank_groups calls OS.flank_pool",
      "OS.apply(self, st, groups, foes)" in src and "OS.flank_pool(" in src)

# --- switch off: old behaviour -------------------------------------------------------------------------------------
OS.OS1_ON = False
st = scene(220, copy.deepcopy(S1))
t = tactician(st, [])
gs, by = run(t, st, [g0])
pool = OS.flank_pool(t, scene(221, copy.deepcopy(RS)), unit("A1.8", SWORD, 10, -80), [e4], [e4])
OS.OS1_ON = True
check("switch off: groups and the Free flank pool unchanged", gs == [g0] and pool == [e4], (gs, pool))

print("RESULT: %s (%d)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
