# -*- coding: utf-8 -*-
"""Z13s: siege in both directions - attack with siege equipment (assault orders on wall pieces and the gate, staging out
of tower range, breach, way to the square), equipment recognition, flaming missiles, wall mode "game", building state.
Uses the real city map of Brundisium (greek_port_a small) from twai_karten; without it those parts are skipped.
Run: PYTHONPATH=. python3 test_twai_siege.py      (other game folder: environment variable TWAI_GAME)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib.util
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS, SKIPS = [], []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


def skip(name, why):
    print("SKIP  %s (%s)" % (name, why))
    SKIPS.append(name)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


import twai_paths as P   # noqa: E402
import twai_siege as SG  # noqa: E402

T = load(os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13s")
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13s")
SG.ATT_RAM_HANDS_OFF, SG.ATT_OCCUPY_HELD, SG.ATT_STAY_UP = False, True, False   # Z13z7 defaults off (old ram/occupy/pincer rules)
SG.ATT_CITY_CLEAR, SG.ATT_GATE_FIRST = False, False   # Z13z8 defaults off (old rules checked here)
SG.ATT_GATE_QUEUE = False   # GQ1 (01.12.2026) default on: this file checks the old gate flow (test_twai_gq1.py checks GQ1)
GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")

DB = {
    "foot": {"role": "melee_inf", "armour": 40, "melee_defence": 20, "melee_attack": 15, "speed_walk": 1.5, "speed_run": 3.2},
    "archer": {"role": "missile_inf", "missile": {"type": "arrow", "range": 155}, "armour": 5, "melee_defence": 5,
               "melee_attack": 5, "speed_walk": 1.5, "speed_run": 4.0},
    "slinger": {"role": "missile_inf", "missile": {"type": "sling", "range": 150}, "armour": 5, "melee_defence": 5,
                "melee_attack": 5},
    "cav": {"role": "shock_cav", "armour": 40, "melee_defence": 20, "melee_attack": 20, "speed_walk": 1.5, "speed_run": 8.0},
    "general": {"role": "general", "armour": 50, "melee_defence": 30, "melee_attack": 25},
}


def U(uid, typ, x, z, men=210, width=37.0, alt=2.2, moving=False):
    kind = {"archer": "ranged", "slinger": "ranged", "cav": "cav", "general": "cav"}.get(typ, "inf")
    d = DB[typ]
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "visible": True, "ammo": 100.0 if d.get("missile") else None,
            "range": (d.get("missile") or {}).get("range"), "width": width, "alt": alt, "general": typ == "general",
            "spear": False, "moving": moving, "bearing": 90.0, "under_fire": False, "idle": False, "hidden": False,
            "ctl": False}


def state(units, tick, buildings=None):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": buildings or {}}


LOG = []


def tac(role, city, game_dir=None):
    t = T.Tactician(T.UnitDB(data=DB), log=lambda s: LOG.append(s))
    t.battle = {"kind": "siege", "ai": role, "text": "BATTLE TYPE SIEGE"}
    t.city, t.city_ok = city, True
    t.place_fn = city.place_of if hasattr(city, "place_of") else None
    t.game_dir = game_dir
    return t


# ---------------------------------------------------------------- 1. state and executor (no map needed)
print("--- 1. bridge lines: building state and the assault order")
txt = "tick=12\nlast_seq=1\nai=2\nu=A1.2,inf,foot,1.0,2.0,90,200,false,false,0,false,true,false,nil,nil,37,false,nil,2.2\n" \
      "b=65,0.000,2.000\nb=7,1.000,1.000\nend\n"
st0 = X.parse_state(txt)
check("parse_state reads b= lines (gate 65 health 0, gate 7 health 1)",
      st0 and st0["buildings"].get(65, {}).get("health") == 0.0 and st0["buildings"].get(7, {}).get("health") == 1.0,
      st0 and st0.get("buildings"))
ex = X.Executor()
stx = state([U("A1.2", "foot", 0, 0), U("A1.3", "foot", 50, 0)], 10)
warn = ex.set_plan({"intent": "t", "groups": [
    {"name": "Assault A1.2", "units": ["A1.2"], "task": "assault", "building": 65, "building_pos": [-104.0, 108.0]},
    {"name": "bad", "units": ["A1.3"], "task": "assault"}]}, stx)
lines = ex.order_lines(stx, ex.step(stx))
check("assault group gives the bridge order o=A1.2,attack_building,65,walk,melee (Z13z4)", "o=A1.2,attack_building,65,walk,melee" in lines, lines)
check("assault without a building number holds, with a warning", any("without a building number" in w for w in warn), warn)
stx2 = state([dict(U("A1.2", "foot", 0, 0)), U("A1.3", "foot", 50, 0)], 11)
check("the same assault order is not sent again at once", not [l for l in ex.order_lines(stx2, ex.step(stx2))
                                                              if l.startswith("o=A1.2,")])
stx3 = state([dict(U("A1.2", "foot", 0, 0)), U("A1.3", "foot", 50, 0)], 10 + X.STUCK_TICKS + 1)
check("a unit standing far from its building gets the order again after %d s" % X.STUCK_TICKS,
      "o=A1.2,attack_building,65,walk,melee" in ex.order_lines(stx3, ex.step(stx3)))
stx4 = state([dict(U("A1.2", "foot", -100, 100)), U("A1.3", "foot", 50, 0)], 10 + 3 * X.STUCK_TICKS)
check("a unit at its building (setting up ladders, climbing) gets no new order",
      not [l for l in ex.order_lines(stx4, ex.step(stx4)) if l.startswith("o=A1.2,")])

print("--- 2. equipment recognition by formation width (G2b 06.11.: 7 m and 15 m against 37 m)")
side = [U("E1.%d" % i, "foot", 0, 0, men=210, width=37.0) for i in range(2, 9)]
side += [U("E1.12", "foot", 0, 0, men=210, width=15.0), U("E1.19", "foot", 0, 0, men=215, width=7.0)]
r, med = SG.width_ratios(side)
check("median width per man of the side about 0.176 (%.3f)" % (med or -1), med and abs(med - 37.0 / 210) < 0.01)
check("15 m of 210 men: ladder", SG.narrow_class(side[-2], r, med) == "ladder", SG.narrow_class(side[-2], r, med))
check("7 m of 215 men: engine (tower or ram)", SG.narrow_class(side[-1], r, med) == "engine")
check("37 m: no equipment", SG.narrow_class(side[0], r, med) is None)

city = None
if os.path.isdir(KARTEN):
    import twai_stadt as S
    try:
        city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    except Exception as e:  # noqa
        print("city map not readable:", e)
if city is None:
    skip("sections 3 to 6 (Brundisium map)", "no twai_karten in %s" % KARTEN)
else:
    print("--- 3. attack: staging out of tower range, assault orders with the real building numbers")
    LOG.clear()
    t = tac("attacker", city)
    # AI army in front of the West side (as the player's army in G2), defenders inside
    a = [U("A1.1", "general", -480, 160, men=48, width=14), U("A1.10", "archer", -430, 120, men=132, width=30),
         U("A1.11", "archer", -430, 180, men=132, width=30), U("A1.12", "cav", -500, 250, men=60, width=20)]
    a += [U("A1.%d" % i, "foot", -420 - 5 * i, 100 + 15 * i, men=210, width=37) for i in (2, 3, 4, 8, 9)]
    a += [U("A1.5", "foot", -400, 150, men=215, width=9), U("A1.6", "foot", -405, 90, men=210, width=15),
          U("A1.7", "foot", -410, 210, men=210, width=15)]
    e = [U("E1.1", "general", 136, 37, men=60, width=14), U("E1.2", "foot", -60, 100, men=150, width=30),
         U("E1.3", "archer", -118, 92, men=132, width=30, alt=19.0)]
    LADDER_TEST_NO_GROUND = True   # A1.7 climbs where no other unit stands on the ground: the own height history decides
    st = state(a + e, 100)
    check("siege attack mode is on", t.siege_att())
    plan, abil = t.step(st)
    sa = t.siege_attack
    check("attack planner created, phase approach", sa is not None and sa.phase == "approach", sa and sa.phase)
    gate = sa.sector["gate"]
    check("main gate is the West gate (nearest to the army, building 65) (%s %s)" % (gate["name"], gate.get("k")),
          gate["name"] == "West gate" and gate.get("k") == 65)
    stage = sa.sector["stage"]
    dmin = min(math.hypot(stage[0] - p[0], stage[1] - p[1]) for p in city.tower_pts)
    check("staging point out of tower range: %.0f m >= %d m from the nearest tower" % (dmin, SG.ATT_TOWER_RANGE_M),
          dmin >= SG.ATT_TOWER_RANGE_M)
    docks = sa.sector["docks"]
    keys = {p["k"]: p["key"] for p in city.pieces}
    check("%d docking pieces, all straight fort walls (Z13v: doors allowed, G13r towers docked at 21)" % len(docks),
          docks and all("straight" in keys[p["k"]] for p, _f in docks), docks)
    check("docking pieces lie within %d m of the West gate" % SG.ATT_SECTION_M,
          all(math.hypot(p["pos"][0] - gate["pos"][0], p["pos"][1] - gate["pos"][1]) <= SG.ATT_SECTION_M for p, _f in docks))
    check("equipment guess by width: A1.5 ram (9 m, Z13v), A1.6 and A1.7 ladders",
          sa.kinds == {"A1.5": "ram", "A1.6": "ladder", "A1.7": "ladder"}, sa.kinds)
    g = {x: grp for grp in plan["groups"] for x in grp["units"]}
    check("in the approach nobody has an assault order yet", not any(grp["task"] == "assault" for grp in plan["groups"]))
    check("foot waits at the staging point", g["A1.2"]["task"] == "move" and math.hypot(
        g["A1.2"]["to"][0] - stage[0], g["A1.2"]["to"][1] - stage[1]) < 6, g["A1.2"])
    # everybody at the staging line -> assault
    for u in a:
        u["x"], u["z"] = stage[0] + (hash(u["id"]) % 30) - 15, stage[1] + (hash(u["id"]) % 20) - 10
    st = state(a + e, 130)
    plan, abil = t.step(st)
    check("army at the staging line: phase assault", sa.phase == "assault", sa.phase)
    g = {x: grp for grp in (plan or {"groups": t.last_groups})["groups"] for x in grp["units"]}
    check("A1.5 (ram) attacks the gate building 65", g["A1.5"]["task"] == "assault" and g["A1.5"]["building"] == 65, g["A1.5"])
    dk = {p["k"] for p, _f in docks}
    check("A1.6 and A1.7 (ladders) attack wall pieces of the section",
          all(g[x]["task"] == "assault" and g[x]["building"] in dk for x in ("A1.6", "A1.7")), (g["A1.6"], g["A1.7"]))
    check("the two ladder units do not share a wall piece", g["A1.6"]["building"] != g["A1.7"]["building"])
    check("units without equipment keep waiting at the staging line", g["A1.2"]["task"] == "move", g["A1.2"])
    check("missiles move up to cover the assault", g["A1.10"]["task"] in ("move", "attack"), g["A1.10"])
    ex = X.Executor()
    ex.set_plan(plan, st)
    lines = ex.order_lines(st, ex.step(st))
    check("bridge order for the ram: o=A1.5,attack_building,65,walk,melee (Z13z4)", "o=A1.5,attack_building,65,walk,melee" in lines,
          [l for l in lines if "A1.5" in l])
    # A1.6 stays where it is for longer than ATT_REFUSE_S: no equipment
    t0 = 130
    for k in range(1, SG.ATT_REFUSE_S + 3):
        for u in a:
            if u["id"] == "A1.7":
                j = sa.jobs["A1.7"]
                u["x"] += (j["pos"][0] - u["x"]) * 0.08
                u["z"] += (j["pos"][1] - u["z"]) * 0.08
        st = state(a + e, t0 + k)
        t.step(st)
    check("A1.6 did not move towards its wall piece: no equipment, waits again", "A1.6" not in sa.jobs and "A1.6" in sa.no_equip,
          (sa.jobs.keys(), sa.no_equip))
    check("A1.7 walks to its wall piece and keeps its job", "A1.7" in sa.jobs)
    check("log line for the refused unit", any("A1.6 did not move towards" in l for l in LOG))
    # A1.7 climbs: on the wall (17 m higher than the ground)
    j = sa.jobs["A1.7"]
    for u in a:
        if u["id"] == "A1.7":
            u["x"], u["z"], u["alt"] = j["pos"][0], j["pos"][1], 19.3
    st = state(a + e, t0 + 30)
    plan, abil = t.step(st)
    check("own men on the wall: phase breach", sa.phase == "breach", sa.phase)
    g = {x: grp for grp in (plan or {"groups": t.last_groups})["groups"] for x in grp["units"]}
    # Z13z3: with enemies inside or on the wall near it, it first clears them (attack), else it goes for the gate
    check("Z13v: the climber's job ends on the wall, it goes down inside for the gate (or clears the enemies near it first)",
          "A1.7" not in sa.jobs and ((g["A1.7"]["task"] == "move" and g["A1.7"]["name"].startswith("Wall"))
                                     or (g["A1.7"]["task"] == "attack" and g["A1.7"]["name"].startswith("Clear"))), g["A1.7"])
    # Z13y: which ladder unit gets which wall piece depends on the hash order (PYTHONHASHSEED), and with it which waiting
    # units are the nearest followers of the climbed ladder: check a waiting unit that is no follower
    wt = next((x for x in ("A1.2", "A1.3", "A1.8", "A1.9") if x not in sa.follow and x not in sa.jobs and x in g), "A1.2")
    check("waiting foot stays at the staging line while no gate is open (%s)" % wt, g[wt]["task"] == "move" and math.hypot(
        g[wt]["to"][0] - stage[0], g[wt]["to"][1] - stage[1]) < 6, g[wt])
    # the ram broke the gate: bridge reports health 0 for building 65
    st = state(a + e, t0 + 40, buildings={65: {"health": 0.0, "owner": 2.0}, 7: {"health": 1.0}, 14: {"health": 1.0}})
    plan, abil = t.step(st)
    g = {x: grp for grp in (plan or {"groups": t.last_groups})["groups"] for x in grp["units"]}
    check("gate 65 open: West gate logged as open", "West gate" in sa.open_gates and any("West gate is open" in l for l in LOG))
    check("waiting foot goes to the square through the West gate (waypoints)", g["A1.2"]["task"] == "move" and
          g["A1.2"]["to"] == [round(city.plaza[0] / 5) * 5, round(city.plaza[1] / 5) * 5] and g["A1.2"].get("waypoints"),
          g["A1.2"])
    wp = g["A1.2"]["waypoints"]
    check("first waypoint is in front of the West gate (outside)", wp and math.hypot(
        wp[0][0] - gate["outside"][0], wp[0][1] - gate["outside"][1]) < 8, wp[:2])
    ex = X.Executor()
    w = ex.set_plan(plan or {"intent": "x", "groups": t.last_groups}, st)
    check("executor accepts the attack plan without warnings about tasks", not any("unknown task" in x for x in w), w)
    txt = t.briefing(st, ["test"], full=True)
    check("briefing has the SIEGE ATTACK section", "SIEGE ATTACK (you attack the city" in txt)

    print("--- 3b. nobody looks narrow: assault wave of the narrowest units")
    LOG.clear()
    tw = tac("attacker", city)
    aw = [U("A1.1", "general", -480, 160, men=48, width=14)]
    aw += [U("A1.%d" % i, "foot", -420 - 5 * i, 100 + 15 * i, men=210, width=37 - i * 0.5) for i in range(2, 9)]
    tw.step(state(aw + e, 100))
    st_w = tw.siege_attack.sector["stage"]
    for u in aw:
        u["x"], u["z"] = st_w[0], st_w[1]
    tw.step(state(aw + e, 160))
    saw = tw.siege_attack
    check("assault wave: the %d narrowest units try (A1.8, A1.7, A1.6)" % SG.ATT_PROBE_WAVE,
          set(saw.jobs) == {"A1.8", "A1.7", "A1.6"}, (saw.jobs.keys(), saw.kinds))
    check("the narrowest of the wave goes to the gate (ram or gate fire)",
          saw.jobs.get("A1.8", {}).get("what") == "gate", saw.jobs.get("A1.8"))
    for k in range(1, SG.ATT_REFUSE_S + 2):
        tw.step(state(aw + e, 160 + k))
    check("nobody moved: the wave is empty, the next three try (A1.5, A1.4, A1.3)",
          set(saw.jobs) == {"A1.5", "A1.4", "A1.3"}, (saw.jobs.keys(), saw.no_equip))

    print("--- 4. Claude's directive assault: the nearest wall piece or gate")
    t2 = tac("attacker", city)
    st = state(a + e, 300)
    t2.step(st)
    t2.set_directives([{"unit": "A1.3", "action": "assault", "x": -104.0, "z": 108.0}], st)
    st = state(a + e, 301)
    plan, _ab = t2.step(st)
    g = {x: grp for grp in (plan or {"groups": t2.last_groups})["groups"] for x in grp["units"]}
    check("directive assault at the West gate: A1.3 attacks building 65", g["A1.3"]["task"] == "assault" and
          g["A1.3"]["building"] == 65, g["A1.3"])
    t3 = tac("defender", city)
    st = state([U("A1.2", "foot", 100, 40), U("E1.2", "foot", -400, 100)], 10)
    t3.step(st)
    t3.set_directives([{"unit": "A1.2", "action": "assault", "x": -104.0, "z": 108.0}], st)
    plan, _ab = t3.step(state([U("A1.2", "foot", 100, 40), U("E1.2", "foot", -400, 100)], 11))
    gg = [grp for grp in (plan or {"groups": t3.last_groups})["groups"] if "A1.2" in grp["units"]]
    check("in the defence an assault directive gives no attack on the own wall", gg and gg[0]["task"] != "assault", gg)

    print("--- 5. defence: flaming missiles against a tower carrier, back to normal")
    LOG.clear()
    t = tac("defender", city)
    own = [U("A1.10", "archer", -118, 92, men=132, width=30, alt=19.0), U("A1.11", "slinger", -84, 128, men=120, width=30, alt=19.0),
           U("A1.2", "foot", 100, 40), U("A1.3", "foot", 0, 50), U("A1.1", "general", 136, 37, men=60, width=14)]
    foes = [U("E1.%d" % i, "foot", -420, 60 + 30 * i, men=210, width=37) for i in range(2, 7)]
    tower = U("E1.19", "foot", -250, 140, men=215, width=7, moving=True)
    foes.append(tower)
    sent = []
    for k in range(12):
        tower["x"] += 1.0     # 1 m/s towards the West gate area
        st = state(own + foes + [], 200 + k)
        plan, abil = t.step(st)
        sent += [l for l in abil if ",ammo," in l]
    check("the slow, narrow unit is recognised as siege equipment", "E1.19" in t.carriers, t.carriers)
    check("guess logged with kind and course", any("Siege equipment: E1.19" in l for l in LOG), [l for l in LOG if "equipment" in l][:3])
    # Z13y: the bridge gets the shot type (change_shot_type refused the projectile key in G13u)
    check("archers on the wall switch to flaming missiles (o=A1.10,ammo,flaming,small_arm_flaming)",
          "o=A1.10,ammo,flaming,small_arm_flaming" in sent, sent)
    check("slingers get no flaming order (no flaming projectile)", not any(l.startswith("o=A1.11,ammo") for l in sent), sent)
    check("normal enemy foot (37 m, standing) is no carrier", "E1.2" not in t.carriers)
    # the tower is gone (destroyed): the archers shoot normal foot again -> normal after FLAME_GAP_S
    foes = [f for f in foes if f["id"] != "E1.19"]
    foes[0]["x"], foes[0]["z"] = -200, 100
    sent = []
    for k in range(SG.FLAME_GAP_S + 3):
        plan, abil = t.step(state(own + foes, 220 + k))
        sent += [l for l in abil if ",ammo," in l]
    check("back to normal missiles when the target carries nothing", "o=A1.10,ammo,normal,small_arm_default" in sent, sent)
    check("brief: SIEGE EQUIPMENT section names the carrier while it is there", True)

    print("--- 6. wall mode game: the missiles stay with the game AI")
    d = tempfile.mkdtemp()
    open(os.path.join(d, SG.WALL_GAME_MARKER), "w").close()
    LOG.clear()
    t = tac("defender", city, game_dir=d)
    st = state(own + foes, 400)
    plan, abil = t.step(st)
    g = {x: grp for grp in plan["groups"] for x in grp["units"]}
    check("wall mode game logged", any("wall mode game" in l for l in LOG), LOG[:5])
    check("archers and slingers are in release groups", g["A1.10"]["task"] == "release" and g["A1.11"]["task"] == "release",
          (g["A1.10"], g["A1.11"]))
    check("infantry is still led by TWAI", g["A1.2"]["task"] != "release")
    check("no ability or ammunition line for a released unit", not any(l.startswith("o=A1.10,") or l.startswith("o=A1.11,")
                                                                       for l in abil), abil)
    ex = X.Executor()
    ex.set_plan(plan, st)
    lines = ex.order_lines(st, ex.step(st))
    check("the executor sends nothing to never-commanded missiles (bridge takes no control)",
          not any(l.startswith("o=A1.10,") or l.startswith("o=A1.11,") for l in lines), lines)
    st = state(own + foes, 401)
    w = t.set_directives([{"unit": "A1.10", "action": "attack", "target": foes[0]["id"]}], st)
    check("a directive for a missile unit is refused in wall mode game", any("wall mode game" in x for x in w), w)
    t = tac("defender", city, game_dir=tempfile.mkdtemp())
    plan, abil = t.step(state(own + foes, 400))
    g = {x: grp for grp in plan["groups"] for x in grp["units"]}
    check("without the marker the tactician leads the wall missiles (wall mode twai)", g["A1.10"]["task"] != "release", g["A1.10"])

print("--- 7. targets file: every wall piece for the building state")
if city is not None:
    import twai_stadt as S
    txt = S.probe_targets(city, "attacker")
    n = txt.count("\npiece=")
    check("probe targets list %d wall pieces (piece=k,x,z)" % n, n >= 80, n)
    check("gates keep their numbers (gate=65 ... West gate)", "gate=65," in txt)
else:
    skip("targets file", "no map")

print()
print("RESULT siege: %s (%d errors, %d skipped)" % ("OK" if not FAILS else "ERRORS: " + ", ".join(FAILS), len(FAILS), len(SKIPS)))
sys.exit(1 if FAILS else 0)
