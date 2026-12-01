# -*- coding: utf-8 -*-
"""Z13z3 (game test G13w2 08.11., session sitzungen\\20261108_143729).
Defence of Tigranocerta (persian_city_a small) with two siege towers at the South wall (docks (4,-330) and (36,-330)):
Owner: the archers snap in now, but they must move a few wall pieces away from the melee. Logs: A1.16 and A1.28 were
sent along the walkway away from the docks and pulled back in the same tick ("stands still ... where the game put it"),
A1.28 stayed 6 m from the dock and routed; A1.28's new place lay past both docks; A1.26 and A1.30 shared one place and
hardly shot.
Attack on Brundisium (greek_port_a small, West gate 65): the ram crew A1.6 never moved with attack_building (dropped as
"no siege equipment"), the gate test "own foot inside within 60 m" flickered (followers sent up the towers and called back
again and again: men climbed the ladders and came down halfway), seven units waited in front of the closed gate (health
1.0), "Reform the Line!" on the tower ladder, march repeats in melee on the wall, the army marched to the square past the
defenders. Set TWAI_TACTICS to an older twai_tactics.py to see the defence faults.
Needs the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_z13z3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


import twai_paths as P   # noqa: E402
import twai_siege as SG  # noqa: E402

T = load(os.environ.get("TWAI_TACTICS") or os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13z3")
# Z13z4: this test checks the older wall mechanisms (walkway shift, no orders on the wall place, claim after 20 s);
# the Z13z4 defaults (missiles down, drawn long, occupy first) are switched off here and checked in test_twai_z13z4.py
for _k, _v in (("SIEGE_ARCHER_DOWN", False), ("SIEGE_WALL_DRAG", False)):
    if hasattr(T, _k):
        setattr(T, _k, _v)
if hasattr(SG, "ATT_CLAIM_FIRST"):
    SG.ATT_CLAIM_FIRST = False
if hasattr(SG, "ATT_GAL_ON"):
    SG.ATT_GAL_ON = False
if hasattr(SG, "ATT_BURN_ON"):
    SG.ATT_BURN_ON = False
for _k in ("ATT_RAM_GAME", "ATT_PINCER_ON"):   # Z13z5 defaults off here (checked in test_twai_z13z5.py)
    if hasattr(SG, _k):
        setattr(SG, _k, False)
for _k in ("SIEGE_WALL_DOWN_ON",):   # Z13z6 default off here (checked in test_twai_z13z6.py)
    if hasattr(T, _k):
        setattr(T, _k, False)
for _k in ("ATT_CARRIER_KEEP", "ATT_DIRECT_DOCK", "ATT_RAM_DIRECT"):   # Z13z6 defaults off here (checked in test_twai_z13z6.py)
    if hasattr(SG, _k):
        setattr(SG, _k, False)
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13z3")
SG.ATT_RAM_HANDS_OFF, SG.ATT_OCCUPY_HELD, SG.ATT_STAY_UP = False, True, False   # Z13z7 defaults off (old ram/occupy/pincer rules)
SG.ATT_CITY_CLEAR, SG.ATT_GATE_FIRST = False, False   # Z13z8 defaults off (old rules checked here)
SG.ATT_GATE_QUEUE = False   # GQ1 (01.12.2026) default on: this file checks the old gate flow (test_twai_gq1.py checks GQ1)
GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  (no twai_karten in %s or no twai_units.json)" % KARTEN)
    sys.exit(0)
import twai_stadt as S  # noqa: E402
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner"}
WALL_ALT, GROUND = 17.1, 2.4
DOCKS = ((4.0, -330.0), (36.0, -330.0))


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": 180.0,
            "general": uid == "A1.1", "spear": "Spear" in typ}


# ------------------------------------------------------------------------------------------------ 1. defence, towers
city = S.CityModel(KARTEN, "settlement_persian_cities/persian_city_a", "small")


def defence(ticks=330):
    """Archers go up at the South wall (enemy foot 80-100 m in front of it from tick 60); from tick 150 two towers come
    straight at the docks (4,-330) and (36,-330) at 1.35 m/s (deck ETA 45 s about tick 200)."""
    own = [un("A1.1", "Arm_Noble_Cataphracts_Com", 130, -95, 90, kind="cav"),
           un("A1.2", "Arm_Spearmen", 133, -190), un("A1.3", "Arm_Spearmen", 140, -190),
           un("A1.11", "MERC_Arm_Armoured_Spearmen", 130, -200),
           un("A1.16", "Arm_Javelinmen", 125, -95, 132, 37.0, ammo=1188, rng=85),
           un("A1.26", "GAR_Arm_Local_Archers", 125, -100, 132, 37.0, ammo=2772, rng=165),
           un("A1.27", "GAR_Arm_Local_Archers", 131, -110, 132, 37.0, ammo=2772, rng=165),
           un("A1.28", "GAR_Arm_Local_Archers", 127, -120, 132, 37.0, ammo=2772, rng=165),
           un("A1.29", "GAR_Arm_Local_Archers", 133, -130, 132, 37.0, ammo=2772, rng=165)]
    foes = [(un("E1.1", "Arm_Thorosanni_Spearmen", 13, -700), (13.0, -408.0), 0, 4.0),
            (un("E1.3", "Arm_Amordzalni_Archers", 38, -710, 132, ammo=2000, rng=150), (38.0, -420.0), 0, 4.0),
            (un("E1.4", "Geo_Machairaphoroi", 4, -470, 160, 7.0), (4.0, -348.0), 150, 1.35),
            (un("E1.6", "Geo_Machairaphoroi", 36, -470, 160, 7.0), (36.0, -348.0), 150, 1.35)]
    log, cur = [], [0]
    tt = T.Tactician(DB, log=lambda s: log.append((cur[0], s)))
    tt.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    tt.city, tt.city_ok, tt.place_fn = city, True, city.place_of
    exx = X.Executor()
    goal, lines = {}, []
    for tick in range(1, ticks):
        for u in own:
            g = goal.get(u["id"])
            moved = False
            if g is not None:
                dx, dz = g[0] - u["x"], g[1] - u["z"]
                d = math.hypot(dx, dz)
                if d > 1.0:
                    u["x"], u["z"] = u["x"] + dx * min(d, 4.0) / d, u["z"] + dz * min(d, 4.0) / d
                    moved = True
                wd = city.wall_dist(u["x"], u["z"])
                u["alt"] = WALL_ALT if (wd is not None and wd < 8) else GROUND
            u["moving"] = moved
            if u.get("ammo") and u["alt"] > 10 and tick % 4 == 0 and any(
                    math.hypot(e["x"] - u["x"], e["z"] - u["z"]) <= 0.9 * u["range"] for e, _p, _t, _v in foes):
                u["ammo"] -= 20
        for e, p, t0, v in foes:
            if tick < t0:
                continue
            dx, dz = p[0] - e["x"], p[1] - e["z"]
            d = math.hypot(dx, dz)
            e["moving"] = d > 0.5
            if d > 0.5:
                e["x"], e["z"] = e["x"] + dx * min(d, v) / d, e["z"] + dz * min(d, v) / d
        sx = {"tick": tick, "units": [dict(u) for u in own] + [dict(e) for e, _p, _t, _v in foes],
              "buildings": {}, "vehicles": {}, "caps": CAPS}
        sx["by_id"] = {u["id"]: u for u in sx["units"]}
        cur[0] = tick
        plan, abil = tt.step(sx)
        if plan:
            exx.set_plan(plan, sx)
        for l in exx.order_lines(sx, exx.step(sx)) + abil:
            lines.append((tick, l))
            f = l[2:].split(",")
            if f[1] in ("zone", "move") and len(f) >= 4:
                goal[f[0]] = (float(f[2]), float(f[3]))
            elif f[1] == "halt":
                goal.pop(f[0], None)
    return tt, log, lines, own


print("--- 1. defence: archers move away from the tower docks along the walkway (and get there)")
tt, LOG, LINES, OWN = defence()
shifts = []
for tk, s in LOG:
    if s.startswith("Siege: missiles ") and " move along the walkway from " in s:
        uid = s.split()[2]
        import re
        nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", s.split(" from ", 1)[1])[:4]]
        shifts.append((tk, uid, (nums[0], nums[1]), (nums[2], nums[3])))
check("archers near the docks move along the walkway (%s)" % [(t, u) for t, u, _a, _b in shifts], len(shifts) >= 1,
      [s for _t, s in LOG if "walkway" in s][:4])
for tk, uid, a, b in shifts:
    zl = [(t, l) for t, l in LINES if l.startswith("o=%s,zone," % uid) and tk <= t <= tk + 2]
    ok = any(math.hypot(float(l.split(",")[2]) - b[0], float(l.split(",")[3]) - b[1]) < 3.0 for _t, l in zl)
    check("%s (tick %d): the occupy_zone to its new place (%.0f, %.0f) goes out (G13w2: pulled back at once)" % (
        uid, tk, b[0], b[1]), ok, zl[:3])
    back = [(t, s) for t, s in LOG if tk <= t <= tk + 10 and s.startswith("Wall: %s stands still on the wall" % uid)]
    check("%s: not pulled back to where it stood within 10 s (%s)" % (uid, back[:1]), not back, back[:2])
    for d in DOCKS:
        check("%s: new place not past the dock at (%.0f, %.0f) (from x %.0f to x %.0f)" % (uid, d[0], d[1], a[0], b[0]),
              (a[0] - d[0]) * (b[0] - d[0]) > 0 or abs(b[1] - d[1]) > 25, (a, b))
    u = next(x for x in OWN if x["id"] == uid)
    clear = tt.archer_clear(u) if hasattr(tt, "archer_clear") else 50.0
    dmin = min(math.hypot(b[0] - d[0], b[1] - d[1]) for d in DOCKS)
    check("%s: new place %.0f m from the nearest dock (>= %.0f m, owner: a few wall pieces)" % (uid, dmin, clear - 12),
          dmin >= clear - 12, (b, DOCKS))
end = {u["id"]: u for u in OWN}
for tk, uid, a, b in shifts:
    u = end[uid]
    dmin = min(math.hypot(u["x"] - d[0], u["z"] - d[1]) for d in DOCKS)
    check("%s stands %.0f m from the nearest dock at the end (G13w2: A1.28 6 m, routed)" % (uid, dmin), dmin >= 45, (u["x"], u["z"]))

# ------------------------------------------------------------------------------------------------ 2. shared wall place
print("--- 2. two wall units on one place: the later one moves to a free place once")
if hasattr(tt, "wall_mate"):
    t2 = T.Tactician(DB, log=lambda s: None)
    t2.battle = {"kind": "siege", "ai": "defender"}
    t2.city, t2.city_ok = city, True
    t2.siege_home = {"A1.30": (-42.0, -286.0)}
    t2.siege_roles = {"A1.30": ("wall", "x"), "A1.26": ("wall", "x")}
    check("A1.26 at (-41, -285) shares the place of A1.30", t2.wall_mate("A1.26", (-41.0, -285.0)) == "A1.30")
    check("A1.26 at (60, -330) shares nothing", t2.wall_mate("A1.26", (60.0, -330.0)) is None)
    u26 = un("A1.26", "GAR_Arm_Local_Archers", -41, -285, 132, 37.0, WALL_ALT, ammo=2700, rng=165)
    t2.dock_threats = []
    g = t2.wall_unshare("A1.26", u26, (-41.0, -285.0), "A1.30", 100, "test")
    check("wall_unshare gives a zone order to a free place >= %d m from A1.30 (%s)" % (T.SIEGE_WALL_SHARE_M, g and g.get("to")),
          g and g["task"] == "zone" and math.hypot(g["to"][0] + 42, g["to"][1] + 286) >= T.SIEGE_WALL_SHARE_M, g)
    check("only once per battle (SIEGE_UNSHARE_MAX %d)" % T.SIEGE_UNSHARE_MAX, not t2.unshare_ok("A1.26", 300))
else:
    check("wall_mate / wall_unshare exist (Z13z3)", False)

# ------------------------------------------------------------------------------------------------ 3. attack
print("--- 3. attack on Brundisium: the gate counts open only when taken (sticky), followers keep climbing")
bcity = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
LOGA = []
ta = T.Tactician(DB, log=lambda s: LOGA.append(s))
ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
ta.city, ta.city_ok, ta.place_fn = bcity, True, bcity.place_of
SPEAR = "Rom_Hastati"
arm = [un("A1.1", "Rom_General", -480, 160, 48, kind="cav"), un("A1.5", SPEAR, -400, 150, 160, 9.0)]
arm += [un("A1.%d" % i, SPEAR, -420 - 5 * i, 100 + 15 * i, 160, 30.0) for i in (2, 3, 4, 7, 8, 9)]
foe = [un("E1.1", "Rom_General", 136, 37, 60, kind="cav"), un("E1.2", SPEAR, 140, 60, 150, 30.0)]


def st_of(units, tick, buildings=None, vehicles=None):
    s = {"tick": tick, "units": [dict(u) for u in units], "buildings": buildings or {65: {"health": 1.0, "owner": -1.0}},
         "vehicles": vehicles or {}, "caps": CAPS}
    s["by_id"] = {u["id"]: u for u in s["units"]}
    return s


ta.step(st_of(arm + foe, 1))
sa = ta.siege_attack
gate = sa.sector["gate"]
check("main gate is the West gate 65 (%s)" % gate["name"], gate["name"] == "West gate" and gate.get("k") == 65)
inner = ta.inner_spot(gate, 25)
by = {u["id"]: u for u in arm}
by["A1.3"].update(x=inner[0], z=inner[1])
for k in range(10):
    sa.gate_update(st_of(arm + foe, 10 + k), foe)
check("own foot behind the gate for 9 s: not open yet", not sa.gate_open(st_of(arm + foe, 19), gate))
sa.gate_update(st_of(arm + foe, 20), foe)
check("held 10 s with no enemy within 30 m: taken, open", sa.gate_open(st_of(arm + foe, 20), gate),
      sa.gate_state.get(gate["name"]))
check("log: taken from inside", any("taken from inside" in s for s in LOGA), LOGA[-3:])
by["A1.3"].update(x=60.0, z=40.0)   # it walks off to the square: the old test said "closed" at once
for k in range(5):
    sa.gate_update(st_of(arm + foe, 21 + k), foe)
check("the holder walks off for 5 s: still open (sticky; G13w2: the flicker)", sa.gate_open(st_of(arm + foe, 25), gate))
for k in range(25):
    sa.gate_update(st_of(arm + foe, 26 + k), foe)
check("no own foot inside at the gate for %d s: not open any more" % SG.ATT_GATE_LOST_S,
      not sa.gate_open(st_of(arm + foe, 50), gate))
# taken again, then a unit waits in front of it (the game did not open it)
by["A1.3"].update(x=inner[0], z=inner[1])
for k in range(12):
    sa.gate_update(st_of(arm + foe, 60 + k), foe)
check("taken again", sa.gate_open(st_of(arm + foe, 71), gate))
out = gate.get("outside") or gate["pos"]
fx = gate["pos"][0] + (out[0] - gate["pos"][0]) * 0.35
fz = gate["pos"][1] + (out[1] - gate["pos"][1]) * 0.35
by["A1.7"].update(x=fx, z=fz)
for k in range(SG.ATT_GATE_STUCK_S + 2):
    sa.gate_update(st_of(arm + foe, 72 + k), foe)
check("A1.7 waits %d s right in front of it: not open after all (G13w2: 7 units at the closed gate)" % SG.ATT_GATE_STUCK_S,
      not sa.gate_open(st_of(arm + foe, 100), gate), [s for s in LOGA if "not open" in s][-1:])
for k in range(20):
    sa.gate_update(st_of(arm + foe, 101 + k), foe)
check("then not taken again within %d s" % SG.ATT_GATE_RETRY_S, not sa.gate_open(st_of(arm + foe, 120), gate))

print("--- 4. followers near their tower keep climbing when a gate opens; Claude's directives refused while they climb")
sa.follow = {"A1.8": {"k": 21, "to": (-142.0, 64.0), "since": 100}, "A1.9": {"k": 21, "to": (-142.0, 64.0), "since": 100}}
sa.last_up = {}
by["A1.8"].update(x=-160.0, z=60.0)    # 18 m from its way up: on the tower
by["A1.9"].update(x=-300.0, z=120.0)   # still far away
sa.update_follow(st_of(arm + foe, 130), [by["A1.8"], by["A1.9"]], [gate])
check("A1.8 (18 m from its way up) keeps following", "A1.8" in sa.follow, sa.follow.keys())
check("A1.9 (far away) goes in through the gate instead", "A1.9" not in sa.follow, sa.follow.keys())
why = sa.crew_busy("A1.8")
check("Claude's directive for the climbing A1.8 is refused (%s)" % why, why and "docked tower" in why)

print("--- 5. the ram crew pushes the ram by a move order when attack_building does not move it")
sa.follow, sa.jobs, sa.no_equip = {}, {}, set()
sa.phase, sa.phase_t = "assault", 140
sa.kinds = {"A1.5": "ram"}
sa.veh_crew, sa.veh_kind = {4: "A1.5"}, {4: "ram"}
sa.gate_state = {}
by["A1.3"].update(x=-300.0, z=150.0)
by["A1.7"].update(x=-300.0, z=160.0)
by["A1.5"].update(x=-330.0, z=150.0)
sa.update_jobs(st_of(arm + foe, 141), [u for u in arm if u['kind'] == 'inf'], gate)
check("A1.5 gets the gate job", sa.jobs.get("A1.5", {}).get("what") == "gate", sa.jobs.get("A1.5"))
if "A1.5" in sa.jobs:
    sa.jobs["A1.5"]["claimed"] = True
for k in range(SG.ATT_RAM_WALK_S + 2):
    sa.update_jobs(st_of(arm + foe, 142 + k), [u for u in arm if u['kind'] == 'inf'], gate)
j = sa.jobs.get("A1.5") or {}
check("after %d s without moving: move order first, not dropped (%s)" % (SG.ATT_RAM_WALK_S, sorted(j)),
      j.get("walk") is not None and "A1.5" not in sa.no_equip, (j, sa.no_equip))
groups = sa.step(st_of(arm + foe, 170), foe, set())
g5 = next((g for g in groups if "A1.5" in g["units"]), None)
check("A1.5: point-only move to just outside the gate (%s)" % (g5 and g5.get("to")),
      g5 and g5["task"] == "move" and g5.get("free_form") and math.hypot(g5["to"][0] - gate["pos"][0], g5["to"][1] - gate["pos"][1]) < 10, g5)
by["A1.5"].update(x=-118.0, z=122.0)   # G13w2: the crew stood 20 m from the gate, the ram at it
sa.update_jobs(st_of(arm + foe, 171), [u for u in arm if u['kind'] == 'inf'], gate)
j = sa.jobs.get("A1.5") or {}
check("at the gate: attack_building again", j.get("walk") is None and j.get("at_gate") == 171, j)
for k in range(70):
    sa.update_jobs(st_of(arm + foe, 172 + k), [u for u in arm if u['kind'] == 'inf'], gate)
check("standing at the gate with the ram for 70 s: keeps its job", "A1.5" in sa.jobs and "A1.5" not in sa.no_equip)
groups = sa.step(st_of(arm + foe, 245), foe, set())
g5 = next((g for g in groups if "A1.5" in g["units"]), None)
check("A1.5 attacks gate 65 again (%s)" % (g5 and g5.get("task")), g5 and g5["task"] == "assault" and g5.get("building") == 65, g5)

print("--- 6. inside: clear the enemies near you before the square")
sa.jobs, sa.kinds, sa.veh_crew = {}, {}, {}
sa.phase, sa.phase_t = "breach", 250
by["A1.2"].update(x=-60.0, z=80.0)
wp = SG.walk_point(bcity, -150.0, 60.0) or (-150.0, 60.0)
by["A1.4"].update(x=wp[0], z=wp[1], alt=WALL_ALT)
f2 = [dict(f) for f in foe] + [un("E1.5", SPEAR, -20.0, 60.0, 150, 30.0)]
groups = sa.step(st_of(arm + f2, 251), f2, set())
gm = {u: g for g in groups for u in g["units"]}
check("A1.2 inside, E1.5 inside 45 m away: attacks it first (%s)" % gm.get("A1.2", {}).get("name"),
      gm.get("A1.2", {}).get("task") == "attack" and gm["A1.2"].get("target") == "E1.5", gm.get("A1.2"))
check("log: clears the way first", any("clears the way first" in s for s in LOGA))
f3 = [dict(f) for f in foe]
groups = sa.step(st_of(arm + f3, 252), f3, set())
gm = {u: g for g in groups for u in g["units"]}
check("no enemy near any more: A1.2 does not attack (%s)" % gm.get("A1.2", {}).get("name"),
      gm.get("A1.2", {}).get("task") != "attack", gm.get("A1.2"))

print("--- 7. no 'Reform the Line!' and no disengage repeats on or at the wall in sieges")
w = dict(by["A1.4"])
check("unit on the walkway counts as close to the wall", ta.siege_wall_close(w))
far = dict(by["A1.2"], x=60.0, z=40.0, alt=GROUND)
check("unit 100+ m inside does not", not ta.siege_wall_close(far), bcity.wall_dist(60.0, 40.0))
ta2 = T.Tactician(DB, log=lambda s: None)
check("field battle: never", not ta2.siege_wall_close(w))
check("the siege attack briefing names the gate rule and the clearing", "held it from inside" in sa.text(st_of(arm + foe, 260))
      and "fights the enemies near it" in sa.text(st_of(arm + foe, 260)))

print()
print("RESULT z13z3: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
