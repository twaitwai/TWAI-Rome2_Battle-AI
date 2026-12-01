# -*- coding: utf-8 -*-
"""Z26a (owner G13w2 08.11.: the game AI deployed 4 missile units 450 m from the attacked wall of Tigranocerta; "directly
spawn there, or don't walk and stand better"; on the wall the formation must be dragged long so that all men face out).
1. parse_state reads phase=, BattleWatch starts only at phase=battle (G13r: 4 carriers moved during the whole deployment).
2. Tigranocerta (persian_city_a small), attacker south with 2 tower carriers, TWAI's missiles at the north gate: plan.
3. Brundisium (greek_port_a small), first tick of G13r with the sides swapped (attacker west, 4 carriers): plan.
4. Landing check: a walkway unit on the ground outside -> marker twai_teleport_wall_bad.txt, stair foot; next battle all stair.
5. Re-plan when the attacker moves to another side, at most DEPLOY_MAX_PLANS; nothing without phase=deploy / cap teleport.
6. After the start: the walkway unit keeps its place (one halt), the stair-foot units take exactly their wall place.
7. Commander.deploy (twai_general2) with a city from the terrain hook, then the normal tick.
8. Bridge mock (lua_test_z26a.lua) with texlua and with Lua 5.1 (lupa): ok|guard|off|nophase|move.
Needs the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_z26a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


import twai_paths as P    # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_exec as X     # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_deploy as DP  # noqa: E402
if hasattr(DP, "DEPLOY_SIEGE_GAME"):
    DP.DEPLOY_SIEGE_GAME = False   # Z13z6 default off here (the deployer itself is checked)
# Z13z5: this test checks the Z26a deployment (walkway probe, stair foot below the place); the Z13z5 defaults (no walkway
# teleport, game wall units kept, occupy_zone in the deployment, wall doors) are switched off here and checked in
# test_twai_z13z5.py
for _k, _v in (("DEPLOY_WALL_SHARE", 0.5), ("DEPLOY_KEEP_GAME_WALL", False), ("DEPLOY_ZONE_IN_DEPLOY", False),
               ("DEPLOY_DOOR_FOOT", False)):
    if hasattr(DP, _k):
        setattr(DP, _k, _v)

# ------------------------------------------------------------------------------------------------ 1. phase line
print("--- 1. phase line and battle start")
base = "tick=5\nlast_seq=1\nai=2\n%scap=shot,zone,teleport\n%send\n"
mv = "".join("u=E1.%d,inf,x,%d,0,0,100,false,true,0,false,true,false,0,0,7,false,nil,2.0\n" % (i, i * 10) for i in range(1, 5))
st_d = X.parse_state(base % ("phase=deploy\n", mv))
st_b = X.parse_state(base % ("phase=battle\n", mv))
st_n = X.parse_state(base % ("", mv))
check("phase=deploy read", st_d and st_d["phase"] == "deploy", st_d and st_d.get("phase"))
check("no phase line: None", st_n and st_n["phase"] is None)
w = X.BattleWatch()
w.update(st_d)
check("4 units moving in phase=deploy: not started (G13r carriers)", w.check_start(st_d) is False)
check("in_deployment only with phase=deploy", X.BattleWatch.in_deployment(st_d) and not X.BattleWatch.in_deployment(st_n)
      and not X.BattleWatch.in_deployment(st_b))
check("phase=battle: started (how = phase line)", w.check_start(st_b) is True and w.how == "phase line", w.how)
w2 = X.BattleWatch()
w2.update(st_n)
check("no phase line: old rule (3 moving)", w2.check_start(st_n) is True and "no phase line" in (w2.how or ""), w2.how)

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  parts 2-7 (no twai_karten in %s or no twai_units.json)" % KARTEN)
    city = None
else:
    import twai_stadt as S
    DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "teleport"}
WALL_ALT, GROUND = 17.1, 2.4


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": False, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
            "general": uid == "A1.1"}


def mkst(units, tick=3, phase="deploy", caps=CAPS, vehicles=None):
    st = {"tick": tick, "phase": phase, "units": units, "buildings": {}, "vehicles": vehicles or {}, "caps": set(caps)}
    st["by_id"] = {u["id"]: u for u in units}
    return st


def tactician(c, log):
    tt = T.Tactician(DB, log=log)
    tt.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    tt.city, tt.place_fn = c, c.place_of
    return tt


def parse(lines):
    out = {}
    for l in lines:
        f = l[2:].split(",")
        out[f[0]] = {"x": float(f[2]), "z": float(f[3]), "a": float(f[4]) if len(f) > 4 else None,
                     "w": float(f[5]) if len(f) > 5 else None, "line": l}
    return out


def outward_ok(c, p, angle):
    ov = SG.outward(c, SG.walk_point(c, *p) or p)
    if ov is None or angle is None:
        return False
    f = T.facing_vec(angle)
    return ov[0] * f[0] + ov[1] * f[1] > 0.7


def tig_scene():
    own = [un("A1.1", "Arm_Noble_Cataphracts_Com", 130, -60, 90, kind="cav"),
           un("A1.2", "Arm_Spearmen", 150, -60), un("A1.3", "Arm_Spearmen", 160, -40),
           un("A1.11", "MERC_Arm_Armoured_Spearmen", 120, -40),
           un("A1.5", "Arm_Noble_Cataphracts_Com", 110, -20, 90, kind="cav"),
           # G13w2: the game AI put the missiles at the north gate, 450 m from the attacked south wall
           un("A1.16", "Arm_Javelinmen", 200, 120, 132, 37.0, ammo=1188, rng=85),
           un("A1.26", "GAR_Arm_Local_Archers", 210, 125, 132, 37.0, ammo=2772, rng=165),
           un("A1.27", "GAR_Arm_Local_Archers", 220, 120, 132, 37.0, ammo=2772, rng=165),
           un("A1.28", "GAR_Arm_Local_Archers", 230, 110, 132, 37.0, ammo=2772, rng=165),
           un("A1.29", "GAR_Arm_Local_Archers", 240, 100, 132, 37.0, ammo=2772, rng=165)]
    foes = [un("E1.1", "Arm_Thorosanni_Spearmen", 13, -700), un("E1.2", "Arm_Thorosanni_Spearmen", 60, -700),
            un("E1.3", "Arm_Amordzalni_Archers", 38, -710, 132, ammo=2000, rng=150),
            un("E1.4", "Geo_Machairaphoroi", 4, -600, 160, 7.0), un("E1.6", "Geo_Machairaphoroi", 36, -600, 160, 7.0)]
    return own, foes


def plan_checks(label, c, tt, d, lines, own, foes, side_pt, side_m):
    tp = parse(lines)
    miss = [u for u in own if T.is_missile(tt.eff_role(u)) and not T.is_cav(tt.eff_role(u))]
    check("%s: every own land unit gets a teleport (%d of %d)" % (label, len(tp), len(own)),
          len(tp) == len(own), sorted(set(u["id"] for u in own) - set(tp)))
    check("%s: every point inside the defender zone" % label, all(d.in_zone((v["x"], v["z"])) for v in tp.values()),
          [k for k, v in tp.items() if not d.in_zone((v["x"], v["z"]))])
    homes = tt.deploy_homes
    check("%s: missiles: at most one without a wall place (%d of %d have one)" % (label, len(homes), len(miss)),
          len(homes) >= len(miss) - 1 and len(homes) >= 2, [u["id"] for u in miss if u["id"] not in homes])
    rest = [u for u in miss if u["id"] not in homes]
    check("%s: a missile unit without a wall place stands inside within range of the threatened section" % label,
          all(u["id"] in tp and c.is_inside(tp[u["id"]]["x"], tp[u["id"]]["z"]) is True and
              T.dist((tp[u["id"]]["x"], tp[u["id"]]["z"]), side_pt) <= 0.8 * tt.unit_range(u) + 60.0 for u in rest),
          [(u["id"], tp.get(u["id"])) for u in rest])
    far = [k for k, q in homes.items() if T.dist(q, side_pt) > side_m]
    check("%s: all wall places at the threatened side (within %d m of (%.0f, %.0f))" % (label, side_m, side_pt[0], side_pt[1]),
          not far, [(k, homes[k]) for k in far])
    walk = [k for k, v in tp.items() if k in homes and v["w"] is not None]
    stair = [k for k, v in tp.items() if k in homes and v["w"] is None]
    check("%s: probe: half onto the walkway (%s), half to the stair foot (%s)" % (label, walk, stair),
          abs(len(walk) - len(stair)) <= 1 and walk and stair)
    check("%s: walkway units on line 28 with a long width and the outward angle" % label,
          all(T.dist((tp[k]["x"], tp[k]["z"]), SG.walk_point(c, tp[k]["x"], tp[k]["z"])) < 1.0 and tp[k]["w"] >= 30.0
              and outward_ok(c, (tp[k]["x"], tp[k]["z"]), tp[k]["a"]) for k in walk),
          [(k, tp[k]["w"], tp[k]["a"]) for k in walk])
    straight = [(k, tp[k]["w"], tt.wall_straight_len((tp[k]["x"], tp[k]["z"]))) for k in walk]
    check("%s: a long width never beyond its straight wall section" % label,
          all(s is None or w <= s for _k, w, s in straight), straight)
    check("%s: stair-foot units inside, at most 40 m below their wall place, facing out" % label,
          all(c.is_inside(tp[k]["x"], tp[k]["z"]) is True and T.dist((tp[k]["x"], tp[k]["z"]), homes[k]) <= 40.0
              and outward_ok(c, homes[k], tp[k]["a"]) for k in stair),
          [(k, tp[k]["x"], tp[k]["z"], homes[k]) for k in stair])
    pl = sorted(homes.values())
    close = [(a, b) for i, a in enumerate(pl) for b in pl[i + 1:] if T.dist(a, b) < 15.0]
    check("%s: no two wall places closer than 15 m" % label, not close, close)
    lanes = d.sig[1] if d.sig else []
    near = [(k, round(min(T.dist(q, l) for l in lanes))) for k, q in homes.items() if lanes and
            min(T.dist(q, l) for l in lanes) < 0.75 * tt.archer_clear(next(u for u in own if u["id"] == k))]
    check("%s: no wall place inside 0.75 x archer_clear of a tower lane" % label, not near, near)
    return tp


if os.path.isdir(KARTEN) and UNITS:
    # ------------------------------------------------------------------------------------------------ 2. Tigranocerta
    print("--- 2. Tigranocerta: attacker south with two towers, the missiles start at the north gate")
    tig = S.CityModel(KARTEN, "settlement_persian_cities/persian_city_a", "small")
    own, foes = tig_scene()
    LOG = []
    tt = tactician(tig, LOG.append)
    tmp = tempfile.mkdtemp(prefix="twai_z26a_")
    d = DP.Deployer(tt, tmp, LOG.append)
    st = mkst(own + foes)
    lines = d.step(st)
    tp = plan_checks("Tigranocerta", tig, tt, d, lines, own, foes, (28.0, -330.0), 200.0)
    check("order lines o=ID,teleport,x,z,angle[,width]", all(l.startswith("o=A1.") and ",teleport," in l for l in lines), lines[:3])
    blk = [k for k, v in tp.items() if v["w"] == T.SIEGE_BLOCK_W]
    check("a block at the South gate (heavy spearmen)", len(blk) == 1 and T.dist((tp[blk[0]]["x"], tp[blk[0]]["z"]), (132, -336)) < 40,
          [(k, tp[k]) for k in blk])
    res = [k for k in ("A1.2", "A1.3", "A1.11") if k in tp and k not in blk]
    gd = tig.wall_dist(tp["A1.1"]["x"], tp["A1.1"]["z"])
    check("the general stands behind the reserve (farther from the wall)",
          all(gd > tig.wall_dist(tp[k]["x"], tp[k]["z"]) for k in res), (gd, [(k, tig.wall_dist(tp[k]["x"], tp[k]["z"])) for k in res]))
    check("the reserve inside within 120 m of the threatened section",
          all(T.dist((tp[k]["x"], tp[k]["z"]), (28, -330)) < 120 and tig.is_inside(tp[k]["x"], tp[k]["z"]) for k in res),
          [(k, tp[k]["x"], tp[k]["z"]) for k in res])
    check("the plan is logged (sections, lanes)", any("Deployment: threatened wall sections" in s and "lanes (6, -330)" in s
                                                      for s in LOG), [s for s in LOG if "sections" in s])
    check("same tick again: no new orders", d.step(mkst(own + foes, 4)) == [])

    # ------------------------------------------------------------------------------------------------ 4. landing check
    print("--- 4. landing check")
    walk = [k for k, v in tp.items() if k in tt.deploy_homes and v["w"] is not None]
    for k, v in tp.items():
        u = next(x for x in own if x["id"] == k)
        u["x"], u["z"] = v["x"], v["z"]
        u["alt"] = WALL_ALT if k in walk else GROUND
    bad = walk[-1]
    ub = next(x for x in own if x["id"] == bad)
    ov = SG.outward(tig, (ub["x"], ub["z"]))
    ub["x"], ub["z"], ub["alt"] = ub["x"] + ov[0] * 12.0, ub["z"] + ov[1] * 12.0, GROUND   # fell off the outside
    LOG.clear()
    l2 = d.step(mkst(own + foes, 6))
    check("a walkway unit on the wall is logged as on the wall", any("Deployment check: %s stands on the wall" % walk[0] in s for s in LOG),
          [s for s in LOG if "check" in s])
    mk = os.path.join(tmp, DP.WALL_BAD_MARKER)
    check("a unit on the ground outside: marker %s written" % DP.WALL_BAD_MARKER, os.path.exists(mk))
    p2 = parse(l2)
    check("... and that unit goes to its stair foot inside (one teleport without width)",
          bad in p2 and p2[bad]["w"] is None and tig.is_inside(p2[bad]["x"], p2[bad]["z"]) is True, l2)
    d2 = DP.Deployer(tactician(tig, LOG.append), tmp, LOG.append)
    own_b, foes_b = tig_scene()
    l3 = d2.step(mkst(own_b + foes_b))
    check("next battle with the marker: all missiles to the stair foot (no width)",
          all(v["w"] is None for k, v in parse(l3).items() if k in d2.tac.deploy_homes) and d2.tac.deploy_homes,
          [v["line"] for k, v in parse(l3).items() if k in d2.tac.deploy_homes])
    os.remove(mk)

    # ------------------------------------------------------------------------------------------------ 5. re-plan, not ready
    print("--- 5. re-plan and no plan")
    own_c, foes_c = tig_scene()
    LOG5 = []
    d3 = DP.Deployer(tactician(tig, LOG5.append), tmp, LOG5.append)
    d3.step(mkst(own_c + foes_c, 3))
    for e in foes_c:
        e["z"] = 650.0    # the player drags his army to the north
    l5 = d3.step(mkst(own_c + foes_c, 5))
    check("attacker moved: no new plan within DEPLOY_GAP_TICKS", l5 == [] and d3.plans == 1)
    l6 = d3.step(mkst(own_c + foes_c, 9))
    north = [q for q in d3.tac.deploy_homes.values() if q[1] > 0]
    check("attacker moved to the north: plan 2, the wall places now at the north wall",
          d3.plans == 2 and l6 and len(north) == len(d3.tac.deploy_homes), (d3.plans, d3.tac.deploy_homes))
    check("plan 2 logged with the reason", any("Deployment plan 2 (the main section moved" in s for s in LOG5))
    for k in range(20):
        for e in foes_c:
            e["z"] = -700.0 if k % 2 == 0 else 650.0
        d3.step(mkst(own_c + foes_c, 15 + 6 * k))
    check("at most DEPLOY_MAX_PLANS plans (%d)" % DP.DEPLOY_MAX_PLANS, d3.plans == DP.DEPLOY_MAX_PLANS, d3.plans)
    for label, stx, why in (("phase=battle", mkst(own_c + foes_c, 3, phase="battle"), "phase=deploy"),
                            ("no phase line", mkst(own_c + foes_c, 3, phase=None), "phase=deploy"),
                            ("cap without teleport", mkst(own_c + foes_c, 3, caps=CAPS - {"teleport"}), "teleport off")):
        L = []
        dd = DP.Deployer(tactician(tig, L.append), tmp, L.append)
        check("%s: no teleport, reason logged once" % label, dd.step(stx) == [] and dd.step(stx) == [] and
              sum(1 for s in L if "Deployment: no teleport" in s and why in s) == 1, L)
    L = []
    tf = T.Tactician(DB, log=L.append)
    tf.battle = {"kind": "field", "ai": "defender", "text": ""}
    check("field battle: no teleport", DP.Deployer(tf, tmp, L.append).step(mkst(own_c + foes_c)) == [])
    L = []
    ta = tactician(tig, L.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": ""}
    check("TWAI attacks: no teleport", DP.Deployer(ta, tmp, L.append).step(mkst(own_c + foes_c)) == [])
    L = []
    tn = tactician(tig, L.append)
    tn.city = None
    check("city map not there yet: no teleport, nothing logged (waits)", DP.Deployer(tn, tmp, L.append).step(mkst(own_c + foes_c)) == []
          and not any("no teleport" in s for s in L), L)
    own_z, _f = tig_scene()
    L = []
    dz = DP.Deployer(tactician(tig, L.append), tmp, L.append)
    lz = dz.step(mkst(own_z))
    check("no enemy unit in the state: the attacker zone of deployment_areas.xml gives the section",
          lz and any("attacker's deployment zone" in s for s in L), [s for s in L if "Deployment" in s][:3])

    # ------------------------------------------------------------------------------------------------ 6. after the start
    print("--- 6. after the start: walkway units keep their place, stair-foot units take theirs")
    own6, foes6 = tig_scene()
    L6 = []
    t6 = tactician(tig, L6.append)
    d6 = DP.Deployer(t6, tmp, L6.append)
    tp6 = parse(d6.step(mkst(own6 + foes6)))
    homes6 = dict(t6.deploy_homes)
    walk6 = [k for k, v in tp6.items() if k in homes6 and v["w"] is not None]
    stair6 = [k for k, v in tp6.items() if k in homes6 and v["w"] is None]
    for u in own6:
        v = tp6[u["id"]]
        u["x"], u["z"] = v["x"], v["z"]
        u["alt"] = WALL_ALT if u["id"] in walk6 else GROUND
        if v["w"]:
            u["width"] = v["w"]
    ex = X.Executor()
    out = []
    for tick in range(10, 16):
        stx = mkst(own6 + foes6, tick, phase="battle")
        plan, abil = t6.step(stx)
        if plan:
            ex.set_plan(plan, stx)
        out += [(tick, l) for l in ex.order_lines(stx, ex.step(stx)) + abil]
    zone = {}
    for tk, l in out:
        f = l[2:].split(",")
        if f[1] == "zone":
            zone.setdefault(f[0], (float(f[2]), float(f[3])))
    check("walkway units: no zone or move order, one halt (they keep the long formation)",
          all(k not in zone and not any(l.startswith("o=%s,move" % k) for _t, l in out) for k in walk6)
          and all(sum(1 for _t, l in out if l == "o=%s,halt" % k) == 1 for k in walk6),
          [(t, l) for t, l in out if any(l.startswith("o=%s," % k) for k in walk6)])
    check("stair-foot units: occupy_zone onto exactly their deployment wall place",
          all(k in zone and T.dist(zone[k], homes6[k]) < 3.0 for k in stair6), (zone, homes6))
    check("the deployment wall places are used once (deploy_homes empty after siege_assign)", not t6.deploy_homes, t6.deploy_homes)
    check("log: go up onto their deployment wall place", sum(1 for s in L6 if "deployment wall place" in s) == len(stair6))

    # ------------------------------------------------------------------------------------------------ 3. Brundisium
    print("--- 3. Brundisium (G13r tick 1, sides swapped): attacker west with 4 carriers")
    txt = open(os.path.join(HERE, "testdata", "g13r_record.txt"), encoding="utf-8").read().split("\n# ")[0]
    txt = txt.split("\n", 1)[1].replace("u=A", "u=X").replace("u=E", "u=A").replace("u=X", "u=E")
    txt = txt.replace("ai=1", "phase=deploy\ncap=%s\nai=2" % ",".join(sorted(CAPS)), 1)
    stb = X.parse_state(txt)
    bru = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    LB = []
    tb = tactician(bru, LB.append)
    db_ = DP.Deployer(tb, tmp, LB.append)
    lb = db_.step(stb)
    ownb = [u for u in stb["units"] if u["side"] == "A" and u["kind"] != "ship"]
    tpb = plan_checks("Brundisium", bru, tb, db_, lb, ownb, None, (-160.0, 44.0), 260.0)
    check("ships are not teleported", not any(k in tpb for k in ("A1.13", "A1.14")))
    blkb = [k for k, v in tpb.items() if v["w"] == T.SIEGE_BLOCK_W]
    check("a block at the West gate", blkb and T.dist((tpb[blkb[0]]["x"], tpb[blkb[0]]["z"]), (-104, 108)) < 40,
          [(k, tpb[k]) for k in blkb])

    # ------------------------------------------------------------------------------------------------ 7. Commander
    print("--- 7. twai_general2.Commander: deploy in the deployment, then the normal tick")
    import twai_general2 as G2
    import twai_terrain
    gdir = tempfile.mkdtemp(prefix="twai_z26a_g_")
    LG = []
    cm = G2.Commander(G2.NoBackend(), DB, gdir, LG.append, G2.NullDiag() if hasattr(G2, "NullDiag") else None,
                      terrain=lambda st, quiet=False: "CITY TEXT")
    cm.setup_done = True
    cm.tac.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    twai_terrain.LAST_CITY[gdir] = tig
    twai_terrain.LAST_PLACE[gdir] = tig.place_of
    own7, foes7 = tig_scene()
    l7 = cm.deploy(mkst(own7 + foes7))
    check("Commander.deploy loads the city by the terrain hook and teleports", cm.tac.city is tig and len(parse(l7)) == len(own7),
          [s for s in LG][:5])
    check("no Claude during the deployment (backend not started)", cm.started is False)
    for u in own7:
        v = parse(l7)[u["id"]]
        u["x"], u["z"] = v["x"], v["z"]
    lt = cm.tick(mkst(own7 + foes7, 10, phase="battle"))
    check("Commander.tick after the start gives orders (zone for the stair-foot units)",
          any(",zone," in l for l in lt), lt[:6])
    shutil.rmtree(gdir, ignore_errors=True)
    shutil.rmtree(tmp, ignore_errors=True)

# ------------------------------------------------------------------------------------------------ 8. bridge mock
print("--- 8. bridge mock lua_test_z26a.lua")
EXPECT = {
    "ok": ["PHASE1 deploy", "PHASE2 battle", "teleport", "CALLS tp:-120:46:195:70 tp:60:230:0:30", "Teleport A1.3: asked",
           "height 17.2", "teleport refused (phase battle)", "Phase: Deployed = battle start", "BAD -"],
    "guard": ["PHASE1 deploy", "CALLS \n", "BAD teleport_to_location on A1.3", "TRY []", "teleport is off"],
    "off": ["CALLS \n", "teleport is off: twai_teleport_off.txt"],
    "nophase": ["PHASE1 none", "PHASE2 none", "CALLS \n", "teleport refused (phase ?)"],
    "move": ["PHASE2 battle", "battle start by movement", "CALLS tp:-120:46"],
}


def run_cases(runner, label):
    work = tempfile.mkdtemp(prefix="twai_z26a_lua_")
    try:
        shutil.copytree(os.path.join(HERE, "testtools"), os.path.join(work, "testtools"))
        shutil.copy(os.path.join(MOD_CODE, "twai_battle4f.lua"), work)
        for case, want in EXPECT.items():
            out = runner(work, case)
            miss = [w for w in want if w not in out]
            if case == "ok":
                miss += ["teleport in CAP"] if "CAP cap=shot,zone,fire,skirmish,guard,planner,teleport" not in out else []
            if case in ("guard", "off"):
                miss += ["teleport not in CAP"] if ",teleport" in out.split("CAP ", 1)[1].split("\n", 1)[0] else []
            check("%s %s" % (label, case), not miss, (miss, out[-600:]))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def texlua(work, case):
    r = subprocess.run(["texlua", "testtools/lua_test_z26a.lua", case], cwd=work, capture_output=True, text=True, timeout=60)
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
        L.execute(open("testtools/lua_test_z26a.lua", encoding="utf-8").read())
    except Exception as e:  # noqa
        buf.append("ERROR %r" % e)
    finally:
        os.chdir(old)
    return "\n".join(buf) + "\n"


if shutil.which("texlua"):
    run_cases(texlua, "texlua (5.3)")
else:
    print("SKIP  texlua missing")
try:
    import lupa.lua51  # noqa
    run_cases(lupa51, "lupa Lua 5.1")
except ImportError:
    print("SKIP  lupa missing (python -m pip install lupa)")

print()
print("RESULT z26a: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
