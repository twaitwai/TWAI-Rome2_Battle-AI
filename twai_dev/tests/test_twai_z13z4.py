# -*- coding: utf-8 -*-
"""Z13z4 (game test G13w3 08.11. 18:37-19:13, TWAI defends and attacks Brundisium, mod set dei).
Owner: archers did not start on the wall (teleport landed every walkway unit on the ground, height 2.0); on the wall
half the men snap facing inward (the walkway grid is three deep on each side); the phalanx walked below against the wall;
archers moving along the walkway is not good: down inside within range and shoot from there with attack orders (an attack
order on the wall can end in melee); normal arrows at a ram, flaming at ladders, towers, tortoises; no arrows on a testudo;
attack: the ram crew never rammed (melee mode needed), ladders and ram turned 360 degrees (A1.6 was sent to A1.3's
vehicle), galleries unused, burn a second gate while the defenders are busy.
Needs the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_z13z4.py"""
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
# Z13z5: galleries are off by default since G13w4, the ram goes to the game AI and the pincer runs; this test checks the
# Z13z4 mechanisms, so the gallery step is on and the Z13z5 attack defaults are off here (checked in test_twai_z13z5.py)
for _k, _v in (("ATT_GAL_ON", True), ("ATT_RAM_GAME", False), ("ATT_PINCER_ON", False)):
    if hasattr(SG, _k):
        setattr(SG, _k, _v)

T = load(os.environ.get("TWAI_TACTICS") or os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13z4")
for _k in ("SIEGE_WALL_DOWN_ON",):   # Z13z6 default off here (checked in test_twai_z13z6.py)
    if hasattr(T, _k):
        setattr(T, _k, False)
for _k in ("ATT_CARRIER_KEEP", "ATT_DIRECT_DOCK", "ATT_RAM_DIRECT"):   # Z13z6 defaults off here (checked in test_twai_z13z6.py)
    if hasattr(SG, _k):
        setattr(SG, _k, False)
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13z4")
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



import twai_artillery as A  # noqa: E402
import twai_deploy as D  # noqa: E402
if hasattr(D, "DEPLOY_SIEGE_GAME"):
    D.DEPLOY_SIEGE_GAME = False   # Z13z6 default off here (the deployer itself is checked)
T.SIEGE_BELOW_NO_CLIMB = False    # Z13z10 defaults off here: the Z13z4 shots from below at the towers are checked
T.SIEGE_DOWN_LOCK = False         # (test_twai_z13z10.py checks the new down rule)
T.SIEGE_BEHIND_BLOCK = False  # Z13z11f default off here (test_twai_z13z11f.py checks the blockade spots)

print("--- 1. defence (Tigranocerta, two towers): archers come down inside instead of moving along the walkway")
tt, LOG, LINES, OWN = defence()
down = [(tk, s) for tk, s in LOG if s.startswith("Siege: missiles ") and "come down from the wall before the" in s]
along = [(tk, s) for tk, s in LOG if "move along the walkway" in s]
check("archers near the docks come down before the deck fills (%s)" % [(t, s.split()[2]) for t, s in down], len(down) >= 1,
      [s for _t, s in LOG if "walkway" in s or "come down" in s][:4])
check("none moves along the walkway (owner rule: not good)", not along, along[:2])
ids = {s.split()[2] for _t, s in down}
att = [(tk, l) for tk, l in LINES if ",attack," in l and l.split(",")[0][2:] in ids]
check("they shoot from below with attack orders (%d lines, %s)" % (len(att), att[:2]), len(att) >= 1, att[:3])
first_t = {}
for tk, l in att:
    first_t.setdefault(l.split(",")[0][2:], l.split(",")[2])
mv_first = {}
for tk, l in LINES:
    f = l[2:].split(",")
    if f[0] in ids and f[1] in ("move", "attack") and f[0] not in mv_first and any(t0 <= tk for t0, s in down if s.split()[2] == f[0]):
        mv_first[f[0]] = f[1]
check("after coming down the first order is the move down, not an attack on the wall (%s)" % mv_first,
      mv_first and all(v == "move" for v in mv_first.values()), mv_first)
check("their first target is a tower carrier E1.4/E1.6 (focus on the equipment) %s" % first_t,
      first_t and all(t in ("E1.4", "E1.6") for t in first_t.values()), first_t)
drag = [s for _t, s in LOG if "drawn long on the walkway" in s]
check("archers on their wall place are drawn long once, facing out (%d)" % len(drag), len(drag) >= 1, drag[:2])
w = [l for _t, l in LINES if ",move," in l and len(l.split(",")) == 7 and l.split(",")[0][2:] in
     {s.split()[1] for s in drag}]
ok = any(abs(float(l.split(",")[6]) - 132 / 3.0) < 1.5 for l in w)
check("the drawn-long order has width men / 3 ranks (132 men: 44 m) (%s)" % w[:2], ok, w[:3])
dd = {}
for s in drag:
    dd[s.split()[1]] = dd.get(s.split()[1], 0) + 1
check("one drawn-long order per unit and place (%s)" % dd, dd and max(dd.values()) <= 2, dd)
fl = [l for _t, l in LINES if ",ammo,flaming," in l]
check("flaming against the tower carriers (%d)" % len(fl), len(fl) >= 1, fl[:2])

print("--- 2. ammunition: normal arrows at a ram, flaming at ladders and towers")
am = A.Ammo()
check("a ram carrier counts as ram (normal arrows)", am.ram("E1.9", {"E1.9": {"kind": "ram", "why": "x"}}))
check("a tower carrier is no ram (flaming)", not am.ram("E1.8", {"E1.8": {"kind": "tower", "why": "x"}}))
check("a ladder is no ram (flaming)", not am.ram("E1.7", {"E1.7": {"kind": "ladder", "why": "x"}}))

print("--- 3. below the wall: targets, testudo")
e_t = un("E1.20", "Rom_Hastati", 0, -360, 150, 30.0)
e_t["ability"] = "form_testudo"
e_c = un("E1.21", "Rom_Hastati", 30, -380, 150, 7.0)
e_o = un("E1.22", "Rom_Hastati", -10, -350, 150, 30.0)
tt.carriers = {"E1.21": {"kind": "tower", "why": "test"}}
tt.ladder_foes = []
me = un("A1.40", "GAR_Arm_Local_Archers", 10, -250, 132, 37.0, ammo=2000, rng=165)
order = [e["id"] for e in tt.below_targets(me, 165, [e_t, e_o, e_c], [])]
check("order: siege equipment, then others, testudo last (%s)" % order, order == ["E1.21", "E1.22", "E1.20"], order)
check("testudo seen from the 20th state field", tt.is_testudo(e_t) and not tt.is_testudo(e_o))

print("--- 4. phalanx off before going up onto the wall")
tp = T.Tactician(DB, log=lambda s: None)
tp.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
tp.city, tp.city_ok, tp.place_fn = city, True, city.place_of
ph = un("A1.2", "CiG_Massilia_Veteran_Spear_Inf", 60, -250, 150, 40.0)
keys = set(DB.get(ph["type"]).get("active_abilities") or [])
pk = next((k for k in T.PHALANX if k in keys), None) or next((k for k in T.DEFENSIVE if k in keys), None)
if pk is None:
    print("SKIP  no phalanx key for the test unit in the unit data")
else:
    tp.ability_on["A1.2"] = pk
    sp = {"tick": 50, "units": [dict(ph)], "buildings": {}, "vehicles": {}, "caps": CAPS}
    sp["by_id"] = {u["id"]: u for u in sp["units"]}
    try:
        tp.update_ground(sp)
    except Exception:  # noqa
        pass
    _PH2, T.PHALANX2_ON = T.PHALANX2_ON, False   # PH1 has this rule itself (test_twai_ph1 P10); here the old Z13z4 path
    out = tp.abilities(sp, [{"name": "Wall A1.2", "units": ["A1.2"], "task": "zone", "to": [20.0, -330.0]}], [])
    T.PHALANX2_ON = _PH2
    check("ability off line before the zone order (%s)" % out, "o=A1.2,ability,%s" % pk in out, out)

print("--- 5. executor: assault in melee mode, missile attacks in fire mode, ability field")
ex = X.Executor()
check("attack_building line with melee", X.fmt("A1.6", ("attack_building", 65, "walk", "melee")) ==
      "o=A1.6,attack_building,65,walk,melee")
check("attack_building line without melee (artillery)", X.fmt("A1.9", ("attack_building", 65, "walk")) ==
      "o=A1.9,attack_building,65,walk")
st0 = X.parse_state("tick=5\nlast_seq=0\nai=1\n"
                    "u=E1.3,inf,Rom_Hastati,10.0,20.0,90,150,false,false,0,false,true,false,nil,nil,30,false,nil,2.0,form_testudo\n"
                    "u=E1.4,inf,Rom_Hastati,10.0,20.0,90,150,false,false,0,false,true,false,nil,nil,30,false,nil,2.0\nend\n")
by0 = {u["id"]: u for u in st0["units"]}
check("20th field read as ability (%s)" % by0.get("E1.3", {}).get("ability"), by0.get("E1.3", {}).get("ability") == "form_testudo")
check("19-field line (older bridge): no ability", by0.get("E1.4", {}).get("ability") is None)
check("missile foot attacks in fire mode", X.Executor.attack_mode({"kind": "ranged"}, {}) == "fire")
check("missile foot burning a gate keeps melee (group melee)", X.Executor.attack_mode({"kind": "ranged"}, {"melee": True}) in (None, "melee"))   # L4c: explicit melee

print("--- 6. deployment: teleport with height, landing check waits for the new place")
check("teleport line with height", D.teleport_line("A1.9", (10.0, 20.0), 90.0, 44.0, 17.4) ==
      "o=A1.9,teleport,10.0,20.0,90,44.0,17.4")
check("teleport line without height unchanged", D.teleport_line("A1.9", (10.0, 20.0), 90.0, 44.0) ==
      "o=A1.9,teleport,10.0,20.0,90,44.0")
check("3 ranks on the walkway (owner rule)", D.DEPLOY_WALL_RANKS == 3)

print("--- 7. siege attack: a vehicle with another crew is never claimed; galleries get a crew and an escort")
bcity = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
LOGA = []
ta = T.Tactician(DB, log=lambda s: LOGA.append(s))
ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
ta.city, ta.city_ok, ta.place_fn = bcity, True, bcity.place_of
SPEAR = "Rom_Hastati"
arm = [un("A1.1", "Rom_General", -480, 160, 48, kind="cav"), un("A1.6", SPEAR, -359, 128, 160, 9.0),
       un("A1.3", SPEAR, -350, 147, 160, 7.0)]
arm += [un("A1.%d" % i, SPEAR, -420 - 5 * i, 100 + 15 * i, 160, 30.0) for i in (7, 8, 9, 10)]
foe = [un("E1.1", "Rom_General", 136, 37, 60, kind="cav"), un("E1.2", SPEAR, 140, 60, 150, 30.0)]
VEH = {2: {"x": -345.0, "z": 160.0}, 4: {"x": -362.0, "z": 145.0}, 5: {"x": -380.0, "z": 60.0}}


def st_of(units, tick, vehicles=None):
    s = {"tick": tick, "units": [dict(u) for u in units], "buildings": {65: {"health": 1.0, "owner": 1.0}},
         "vehicles": vehicles if vehicles is not None else VEH, "caps": CAPS}
    s["by_id"] = {u["id"]: u for u in s["units"]}
    return s


ta.step(st_of(arm + foe, 1))
sa = ta.siege_attack
sa.veh_crew = {2: "A1.3", 4: "A1.6"}
by = {u["id"]: u for u in arm}
check("A1.6 (ram crew) gets its own vehicle 4, never A1.3's vehicle 2 (G13w3)",
      sa.vehicle_of(st_of(arm + foe, 2), by["A1.6"]) == 4)
sa.veh_crew = {2: "A1.3"}
check("a unit next to A1.3's vehicle with no known vehicle does not take vehicle 2",
      sa.vehicle_of(st_of(arm + foe, 2, {2: VEH[2]}), by["A1.6"]) is None)
sa.veh_crew = {2: "A1.3", 4: "A1.6"}
sa.veh_kind = {2: "tower", 4: "ram"}
sa.kinds = {"A1.3": "tower", "A1.6": "ram"}
sa.phase, sa.phase_t = "assault", 10
sa.jobs = {"A1.3": {"what": "wall piece", "k": 21, "pos": (-144.0, 68.0), "since": 10, "start_d": 230.0}}
rest = [by["A1.%d" % i] for i in (7, 8, 9, 10)]
grp = []
for k in range(12):
    sa.gallery_step(st_of(arm + foe, 11 + k), rest, lambda g, why: grp.append((11 + k, g, why)))
gl = [s for s in LOGA if "a gallery" in s]
check("vehicle 5 (no crew) is a gallery that goes with the assault on wall piece 21 (%s)" % gl[:1],
      gl and "wall piece 21" in gl[0] and sa.veh_kind.get(5) == "gallery")
occ = [g for _t, g, _w in grp if g["task"] == "occupy" and g.get("vehicle") == 5]
check("a waiting unit goes to take the gallery (occupy vehicle 5)", bool(occ), grp[:2])
cu = occ[0]["units"][0] if occ else None
if cu:
    by[cu].update(x=-375.0, z=70.0, width=8.0)
    grp = []
    sa.gallery_step(st_of(arm + foe, 30), [u for u in rest], lambda g, why: grp.append((30, g, why)))
    j = sa.jobs.get(cu) or {}
    check("%s holds the gallery: job to wall piece 21 by move order (%s)" % (cu, sorted(j)), j.get("gallery") == 5 and
          j.get("walk") is not None)
    esc = [g for _t, g, _w in grp if g["name"].startswith("Escort")]
    check("one unit walks behind the gallery (%s)" % [g["units"] for g in esc], len(esc) == 1, grp)
    grp2 = sa.step(st_of(arm + foe, 31), foe, set())
    gg = next((g for g in grp2 if cu in g["units"]), None)
    check("the gallery crew gets a point move (%s)" % (gg and gg.get("name")), gg and gg["task"] == "move" and
          gg.get("free_form"), gg)

print("--- 8. burn a second gate while the defenders are busy")
sa.gal, sa.jobs, sa.follow, sa.reocc = {}, {}, {}, {}
sa.docked = {21: {"pos": (-144.0, 68.0), "to": (-142.0, 64.0), "since": 40, "by": "A1.3", "sent": 0}}
busy = [un("E1.%d" % i, SPEAR, -140 + 3 * i, 70, 150, 30.0) for i in range(3, 8)]
f3 = foe + busy
gate = sa.sector["gate"]
grp = []
sa.burn_step(st_of(arm + f3, 50), rest, f3, gate, lambda g, why: grp.append(g))
bl = [s for s in LOGA if "go to burn" in s]
check("busy defenders at the wall: two units go to burn another gate (%s)" % bl[:1], bl and sa.burn is not None and
      len(sa.burn["units"]) == 2)
if sa.burn:
    g = next((x for x in bcity.gates if x.get("k") == sa.burn["k"]), None)
    check("the burnt gate is not the main gate and far from the fight (%s)" % sa.burn["gate"],
          sa.burn["gate"] != gate["name"] and g is not None and math.hypot(g["pos"][0] + 144, g["pos"][1] - 68) >= 150)
    grp = []
    sa.burn_step(st_of(arm + f3, 51), rest, f3, gate, lambda g, why: grp.append(g))
    check("burn groups: assault in melee mode (%s)" % grp[:1], grp and all(g["task"] == "assault" and g.get("melee")
                                                                          for g in grp))
    ex2 = X.Executor()
    sb = st_of(arm + f3, 52)
    ex2.set_plan({"groups": grp}, sb)
    ln = ex2.order_lines(sb, ex2.step(sb))
    check("bridge lines carry melee (%s)" % ln[:2], ln and all(l.endswith(",melee") for l in ln if "attack_building" in l)
          and any("attack_building" in l for l in ln), ln)

print("--- 9. bridge mock lua_test_z13z4.lua (texlua 5.3 and Lua 5.1 via lupa)")
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
LEXP = {
    "ok": ["MELEE GAR_Militia:true\n", "ABUILD GAR_Militia GAR_Militia", "TP 60.0:17.4:240.0 50.0:0.0:230.0",
           ",0.0,form_testudo", "Z13y sa: current_special_ability works", "height 17.4 -> now (60, 240) height 17.2",
           "Z13z4: attack_building in melee mode"],
    "guard": ["off: sa (its first call killed the bridge last time", ",0.0,nil\nELINE u=E1.2"],
    "off": ["off: sa (twai_sa_off.txt)"],
}


def lua_cases(runner, label):
    work = tempfile.mkdtemp(prefix="twai_z13z4_lua_")
    try:
        shutil.copytree(os.path.join(HERE, "testtools"), os.path.join(work, "testtools"))
        shutil.copy(os.path.join(MOD_CODE, "twai_battle4f.lua"), work)
        for case, want in LEXP.items():
            out = runner(work, case)
            miss = [w for w in want if w not in out]
            if case != "ok":
                miss += ["testudo read although sa is off"] if "form_testudo" in out else []
            check("%s %s" % (label, case), not miss, (miss, out[-500:]))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def texlua(work, case):
    r = subprocess.run(["texlua", "testtools/lua_test_z13z4.lua", case], cwd=work, capture_output=True, text=True, timeout=60)
    return r.stdout + r.stderr


def lupa51(work, case):
    from lupa.lua51 import LuaRuntime
    old = os.getcwd()
    os.chdir(work)
    buf = []
    try:
        L = LuaRuntime()
        L.globals().print = lambda *a: buf.append(" ".join(str(x) for x in a))
        L.globals().CASE = case
        L.execute(open("testtools/lua_test_z13z4.lua", encoding="utf-8").read())
    except Exception as e:  # noqa
        buf.append("ERROR %r" % e)
    finally:
        os.chdir(old)
    return "\n".join(buf) + "\n"


if shutil.which("texlua"):
    lua_cases(texlua, "texlua (5.3)")
else:
    print("SKIP  texlua missing")
try:
    import lupa.lua51  # noqa
    lua_cases(lupa51, "lupa Lua 5.1")
except ImportError:
    print("SKIP  lupa missing (python -m pip install lupa)")

print()
print("%d FAILED" % len(FAILS) if FAILS else "ALL PASSED")
sys.exit(1 if FAILS else 0)
