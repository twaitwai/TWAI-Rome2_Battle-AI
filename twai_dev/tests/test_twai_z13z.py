# -*- coding: utf-8 -*-
"""Z13z (game tests G13u2 and G13v, 07./08.11.): flaming earlier and without the 8 s on/off flicker, missiles skirmish
near a way into the city (docked tower, ladder, enemy on the wall or inside, broken gate) instead of coming down and going
up by TWAI's orders, back onto the wall grid when no way in is near any more; in the siege attack no second crew for a
vehicle that has one (crews stood 15-16 m from the vehicle point), a crew that does not push first occupies its vehicle
by script, Claude's directives for crews are refused, no phalanx toggle for crews.
Needs the Brundisium map (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_z13z.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_towersync as _TS  # noqa: E402
_TS.TS1_ON = False   # TS1 (21.12.) holds towers for each other; this older scenario checks other rules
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

T = load(os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13z")
# Z13z4: this test checks the older wall mechanisms (walkway shift, no orders on the wall place, claim after 20 s);
# the Z13z4 defaults (missiles down, drawn long, occupy first) are switched off here and checked in test_twai_z13z4.py
for _k, _v in (("SIEGE_ARCHER_DOWN", False), ("SIEGE_WALL_DRAG", False)):
    if hasattr(T, _k):
        setattr(T, _k, _v)
if hasattr(SG, "ATT_CLAIM_FIRST"):
    SG.ATT_CLAIM_FIRST = False
for _k in ("ATT_RAM_GAME", "ATT_PINCER_ON"):   # Z13z5 defaults off here (checked in test_twai_z13z5.py)
    if hasattr(SG, _k):
        setattr(SG, _k, False)
for _k in ("SIEGE_WALL_DOWN_ON",):   # Z13z6 default off here (checked in test_twai_z13z6.py)
    if hasattr(T, _k):
        setattr(T, _k, False)
for _k in ("ATT_CARRIER_KEEP", "ATT_DIRECT_DOCK", "ATT_RAM_DIRECT"):   # Z13z6 defaults off here (checked in test_twai_z13z6.py)
    if hasattr(SG, _k):
        setattr(SG, _k, False)
if hasattr(SG, "ATT_GAL_ON"):
    SG.ATT_GAL_ON = False
if hasattr(SG, "ATT_BURN_ON"):
    SG.ATT_BURN_ON = False
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13z")
SG.ATT_RAM_HANDS_OFF, SG.ATT_OCCUPY_HELD, SG.ATT_STAY_UP = False, True, False   # Z13z7 defaults off (old ram/occupy/pincer rules)
T.SIEGE_DOWN_STAY = False   # Z13z11 default off (the regrid after skirmish is checked here)
T.SIEGE_BEHIND_BLOCK = False  # Z13z11f default off here (test_twai_z13z11f.py checks the blockade spots)
GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  (no twai_karten in %s or no twai_units.json)" % KARTEN)
    sys.exit(0)
import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner"}

# ---------------------------------------------------------------- 1. wall grid
print("--- 1. wall grid")
if not hasattr(SG, "wall_grid"):   # the code before Z13z (run this test against it to see the old faults)
    SG.wall_grid = lambda c, m=25.0: [q for pl in SG._lines(c, 28) for q, _s in SG._samples(pl)][::5]
    SG.grid_spot = lambda *a, **k: None
    T.SIEGE_BREACH_CLEAR_S = 15
    SG.FLAME_EARLY_K = 1.35
grid = SG.wall_grid(city, 25.0)
check("wall grid on the walkway (line 28): %d places" % len(grid), len(grid) >= 20)
near = [min(math.hypot(a[0] - b[0], a[1] - b[1]) for b in grid if b is not a) for a in grid]
check("grid places at least about 20 m apart (min %.1f m)" % min(near), min(near) >= 12.0, sorted(near)[:5])
gs = SG.grid_spot(city, (-160.0, 46.0), 155.0, avoid=[(-160.0, 46.0)], avoid_m=100.0, taken=[], here=(-100.0, 80.0))
check("grid spot keeps away from a way in and stays within reach of the focus (%s)" % (gs,),
      gs is not None and 100.0 <= math.hypot(gs[0] + 160.0, gs[1] - 46.0) <= 0.85 * 155.0 and gs in grid)


# ---------------------------------------------------------------- 2. G13u2-like defence scene
def defence_scene(climb_at=None, kill_at=None, caps=CAPS, blink=False):
    """As test_twai_z13y.g13u_scene (G13u deployment, two towers at the West wall, a ram at the South gate), plus: from
    climb_at E1.2's men stand on the wall at its dock; at kill_at every enemy at the West wall is dead (the way in is
    gone); missiles with skirmish on step away from enemies within 60 m (the game's skirmish) and come off the wall."""
    def un(uid, typ, x, z, men=150, width=20.0, alt=2.4, kind="inf"):
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": 2000 if "Archers" in typ else None, "range": 155 if "Archers" in typ else 0, "width": width,
                "idle": False, "alt": alt, "bearing": 270.0, "general": uid == "A1.1", "spear": "Militia" in typ}
    ow = SG.outward(city, (-160.0, 46.0))
    os_ = SG.outward(city, SG.walk_point(city, 56, -232))
    own = [un("A1.1", "GAR_Gre_Garrisoned_Hoplites", 118, 39), un("A1.10", "GAR_Gre_Local_Archers", -158, 45, 132, 11, 17.1),
           un("A1.11", "GAR_Gre_Local_Archers", -119, 90, 132, 11, 17.1), un("A1.12", "GAR_Gre_Local_Archers", -64, 146, 132, 37),
           un("A1.13", "GAR_Gre_Local_Archers", -162, 24, 132, 11, 17.1), un("A1.14", "GAR_Gre_Local_Archers", -94, 116, 39, 9, 17.1),
           un("A1.2", "GAR_Gre_Citizen_Militia", -94, 72), un("A1.3", "GAR_Gre_Citizen_Militia", -81, 85),
           un("A1.4", "GAR_Gre_Citizen_Militia", 44, 33), un("A1.5", "GAR_Gre_Armed_Citizens", -61, 74),
           un("A1.6", "GAR_Gre_Armed_Citizens", 65, 214), un("A1.7", "GAR_Gre_Armed_Citizens", -72, 103),
           un("A1.8", "GAR_Gre_Armed_Citizens", 26, 11), un("A1.9", "GAR_Gre_Armed_Citizens", -56, 110, 45)]
    d1, d2, gsp = (-160.0, 46.0), (-140.0, 66.0), (56.0, -232.0)

    def at(p, o, k):
        return (p[0] + o[0] * k, p[1] + o[1] * k)
    foes = [(un("E1.3", "Rom_Principes", *at(d1, ow, 230), width=7.0), at(d1, ow, 25)),
            (un("E1.2", "Rom_Triarii", *at(d2, ow, 240), width=7.0), at(d2, ow, 25)),
            (un("E1.4", "Rom_Hastati", *at(gsp, os_, 300), width=9.0), at(gsp, os_, 8)),
            (un("E1.5", "Rom_Hastati", *at(d1, ow, 290), width=25.0), at(d1, ow, 60)),
            (un("E1.6", "Rom_Hastati", *at(d2, ow, 290), width=25.0), at(d2, ow, 60)),
            (un("E1.7", "Rom_Hastati", *at(gsp, os_, 350), width=25.0), at(gsp, os_, 60)),
            (un("E1.1", "Rom_General", -380, 160, 75, 20.0, 2.4, "cav"), (-380.0, 160.0))]
    west = ("E1.2", "E1.3", "E1.5", "E1.6")
    log, cur = [], [0]
    tt = T.Tactician(DB, log=lambda s: log.append((cur[0], s)))
    tt.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    tt.city, tt.city_ok, tt.place_fn = city, True, city.place_of
    exx = X.Executor()
    now_o, lines, phal, skirm, dists = {}, [], {"A1.2", "A1.3", "A1.4"}, set(), []
    for tick in range(1, 300):
        for u in own:
            near = [e for e, _p in foes if e["men"] > 0 and math.hypot(e["x"] - u["x"], e["z"] - u["z"]) < 60.0]
            if u["id"] in skirm and near:
                e = near[0]   # the game's skirmish: away from the enemy, inwards, off the wall
                dx, dz = u["x"] - e["x"], u["z"] - e["z"]
                L = math.hypot(dx, dz) or 1.0
                u["x"], u["z"] = u["x"] + 3.0 * dx / L, u["z"] + 3.0 * dz / L
                if city.wall_dist(u["x"], u["z"]) > 6:
                    u["alt"] = 2.4
                continue
            o = now_o.get(u["id"])
            if not o or o[0] not in ("move", "zone", "attack"):
                continue
            if o[0] == "attack":
                tgt = next((e for e, _p in foes if e["id"] == o[1]), None)
                if tgt is None:
                    continue
                if "Archers" in u["type"] and math.hypot(tgt["x"] - u["x"], tgt["z"] - u["z"]) <= tt.unit_range(u):
                    continue   # SG1b, owner 25.11.: archers stay on the wall when the target of the attack order is in range
                tx, tz = tgt["x"], tgt["z"]
            else:
                tx, tz = o[1], o[2]
            v = (2.5 if "Militia" in u["type"] or "Hoplites" in u["type"] else 4.0) * (0.5 if u["id"] in phal else 1.0)
            dx, dz = tx - u["x"], tz - u["z"]
            d = math.hypot(dx, dz)
            if d > 1.0:
                u["x"], u["z"] = u["x"] + dx * min(d, v) / d, u["z"] + dz * min(d, v) / d
            if o[0] == "zone":
                u["alt"] = 17.1 if math.hypot(u["x"] - tx, u["z"] - tz) < 6.0 else 2.4
            elif city.wall_dist(u["x"], u["z"]) > 6:
                u["alt"] = 2.4
        for e, p in foes:
            if kill_at is not None and tick >= kill_at and e["id"] in west:
                e["men"] = 0
                continue
            dx, dz = p[0] - e["x"], p[1] - e["z"]
            d = math.hypot(dx, dz)
            if d > 0.5 and e["id"] != "E1.1" and not (climb_at is not None and tick >= climb_at and e["id"] in ("E1.2", "E1.3")):
                e["x"], e["z"] = e["x"] + dx * min(d, 1.35) / d, e["z"] + dz * min(d, 1.35) / d
            if climb_at is not None and tick == climb_at and e["id"] in ("E1.2", "E1.3"):
                e["x"], e["z"] = (-140.0, 66.0) if e["id"] == "E1.2" else (-160.0, 46.0)
                e["alt"], e["width"] = 17.1, 20.0
            if climb_at is not None and tick > climb_at and e["id"] in ("E1.2", "E1.3"):
                # on the wall they go for the nearest archers (G13u2: the men off the towers spread along the walkway)
                arch = [u for u in own if "Archers" in u["type"] and u["alt"] > 10]
                if arch:
                    a = min(arch, key=lambda u: math.hypot(u["x"] - e["x"], u["z"] - e["z"]))
                    q = (e["x"], e["z"])
                    dx, dz = a["x"] - e["x"], a["z"] - e["z"]
                    L = math.hypot(dx, dz)
                    if L > 3.0:
                        w = SG.walk_point(city, e["x"] + 1.35 * dx / L, e["z"] + 1.35 * dz / L) or q
                        e["x"], e["z"] = w
        if blink:
            # G13u2 (a guess for the 8 s on/off): the tower crews drop out of the visible enemies now and then
            for e, _p in foes:
                if e["id"] in ("E1.2", "E1.3"):
                    e["visible"] = not ((tick // 8) % 2 and city.wall_dist(e["x"], e["z"]) < 200)
        sx = {"tick": tick, "units": [dict(u) for u in own] + [dict(e) for e, _p in foes if e["men"] > 0],
              "buildings": {}, "vehicles": {}, "caps": caps}
        sx["by_id"] = {u["id"]: u for u in sx["units"]}
        cur[0] = tick
        plan, abil = tt.step(sx)
        if plan:
            exx.set_plan(plan, sx)
        ords = exx.step(sx)
        for uid, o in ords.items():
            if o[0] != "keep":
                now_o[uid] = o
        for l in exx.order_lines(sx, ords) + abil:
            lines.append((tick, l))
            uid = l.split(",")[0][2:]
            if l.endswith(",ability,dylans_test_2"):
                phal.symmetric_difference_update({uid})
            if l.endswith(",skirmish,1"):
                skirm.add(uid)
            elif l.endswith(",skirmish,0"):
                skirm.discard(uid)
            if ",ammo," in l:
                u = sx["by_id"][uid]
                tw = [math.hypot(e["x"] - u["x"], e["z"] - u["z"]) for e in sx["units"] if e["id"] in ("E1.2", "E1.3")]
                dists.append((tick, l, min(tw) if tw else None))
    return tt, log, lines, dists


print("--- 2. G13u2-like defence: flaming in time and steady")
ta, ALOG, ALINES, ADIST = defence_scene()
fl = [(tk, l, d) for tk, l, d in ADIST if ",ammo,flaming," in l]
check("flaming goes on before the towers are in range (first at %.0f m, range 155 m)" % (fl[0][2] if fl else -1),
      fl and fl[0][2] is not None and fl[0][2] > 1.15 * 155.0, fl[:2])
wall_arch = ("A1.10", "A1.11", "A1.13", "A1.14")
flip = [(tk, l, d) for tk, l, d in ADIST if ",ammo,normal," in l and l.split(",")[0][2:] in wall_arch
        and d is not None and d < SG.FLAME_EARLY_K * 155.0]
check("no switch back to normal while a tower comes on (G13u2: on/off every 8 s)", not flip, flip[:4])
fon = {l.split(",")[0][2:] for tk, l, d in fl}
check("every West wall archer unit burns (%s)" % sorted(fon), set(wall_arch) - {"A1.14"} <= fon, sorted(fon))

tz, ZLOG, ZLINES, ZDIST = defence_scene(blink=True)
zflip = [(tk, l, d) for tk, l, d in ZDIST if ",ammo,normal," in l and l.split(",")[0][2:] in wall_arch
         and d is not None and d < SG.FLAME_EARLY_K * 155.0]
check("towers that drop out of sight now and then: flaming stays on (%d switches back)" % len(zflip), not zflip, zflip[:4])

print("--- 3. a tower docks and its men stand on the wall: skirmish, no down/up by orders")
tb, BLOG, BLINES, _bd = defence_scene(climb_at=190)
sk1 = [(tk, l) for tk, l in BLINES if l.endswith(",skirmish,1")]
# Z13z3: the archers stand 80 m from the dock now (was 50 m) and skirmish a bit later (215 instead of 196)
check("missiles near the dock get skirmish on soon after the enemy is on the wall (%s)" % sk1[:3],
      sk1 and min(tk for tk, _l in sk1) <= 215 and {l.split(",")[0][2:] for _t, l in sk1} & set(wall_arch), sk1[:4])
sku = {l.split(",")[0][2:] for _t, l in sk1}
down = [(tk, s) for tk, s in BLOG if tk >= 190 and "come down from the wall" in s and s.split()[2] in sku]
check("skirmishing missiles are not ordered down from the wall any more", not down, down[:3])
up = [(tk, l) for tk, l in BLINES if tk >= 190 and ",zone," in l and l.split(",")[0][2:] in sku]
check("skirmishing missiles get no occupy_zone (no going up and down)", not up, up[:3])
why = [s for _t, s in BLOG if "skirmish (" in s]
check("the log names the way in (%s)" % why[:1], why and ("on the wall" in why[0] or "docked" in why[0] or "ladder" in why[0]), why[:2])
fa = [s for _t, s in BLOG if "Flaming:" in s and "range 155 m" in s]
check("flaming log shows distance and range (%s)" % fa[:1], bool(fa), fa[:1])

print("--- 4. the attack at the West wall is beaten: skirmish off, back onto the wall grid")
tc, CLOG, CLINES, _cd = defence_scene(climb_at=190, kill_at=230)
sk = {}
for tk, l in CLINES:
    if ",skirmish," in l:
        sk.setdefault(l.split(",")[0][2:], []).append((tk, l.rsplit(",", 1)[1]))
off = {uid: v for uid, v in sk.items() if ("1" in [x[1] for x in v]) and v[-1][1] == "0"
       and v[-1][0] >= 230 + T.SIEGE_BREACH_CLEAR_S - 1}
check("skirmish off for the skirmishing missiles %d s or more after the way in is gone (%s)" % (
    T.SIEGE_BREACH_CLEAR_S, {k: v[-2:] for k, v in sk.items()}), off and all(
    v[-1][0] <= 230 + T.SIEGE_BREACH_CLEAR_S + 10 for v in off.values()), sk)
gl = [(tk, s) for tk, s in CLOG if tk >= 230 and ("back onto the wall grid" in s or "stay on the wall" in s)]
check("each of them goes back onto the wall grid or stays on the wall (%s)" % gl[:3], len(gl) >= len(off), gl)
gu = {s.split()[2] for _t, s in gl if "grid" in s}
grid_lines, seen_g = [], set()
for tk, l in CLINES:
    uid_ = l.split(",")[0][2:]
    if tk >= 230 and ",zone," in l and uid_ in gu and uid_ not in seen_g:
        seen_g.add(uid_)
        grid_lines.append((tk, l))   # the first zone order after the way in is gone
pts = [(float(l.split(",")[2]), float(l.split(",")[3])) for _t, l in grid_lines]
check("occupy_zone back to grid places (%s)" % grid_lines[:3],
      not [s for _t, s in gl if "grid" in s] or (pts and all(min(math.hypot(p[0] - g[0], p[1] - g[1]) for g in grid) < 4.0
                                                         for p in pts)), grid_lines[:4])
skr = [l for _t, l in CLINES if ",skirmish,1" in l and _t >= 230 + T.SIEGE_BREACH_CLEAR_S + 10]
check("no new skirmish after the West wall is clear (the ram at the South gate is no way in yet)", not skr, skr[:3])

print("--- 5. without the bridge call skirmish: the old come-down rules stay")
td, DLOG, DLINES, _dd = defence_scene(climb_at=190, caps={"shot", "zone", "fire"})
check("no skirmish lines without cap skirmish", not [l for _t, l in DLINES if ",skirmish," in l])
check("and no skirmish or grid log lines", not [s for _t, s in DLOG if "skirmish" in s or "wall grid" in s])


# ---------------------------------------------------------------- 6. G13v-like attack: crews and vehicles
def attack_scene(directive_at=None, attach_by_attack=False):
    """TWAI attacks Brundisium from the G13r deployment (first tick of testdata/g13r_record.txt, side A). Vehicles 1-3
    (towers) and 4 (ram) stand 15 m in front of their narrow crews A1.2/A1.3/A1.4/A1.6 (G13v: 15-16 m). As in G13v the
    deployed crews ignore attack_building until they got occupy_vehicle for their own vehicle (attach_by_attack: they push
    at once). An attached crew pushes its vehicle at 1.35 m/s to its building; a second unit sent to a crewed vehicle is a
    conflict (the towers went in circles). Other units walk 2.5 m/s to their move point."""
    txt = open(os.path.join(HERE, "testdata", "g13r_record.txt"), encoding="utf-8").read()
    st0 = None
    for b in txt.split("\n# "):
        b = b.split("\n", 1)[1] if "\n" in b else ""
        st0 = X.parse_state(b if b.endswith("\n") else b + "\n")
        if st0:
            break
    units = [dict(u) for u in st0["units"]]
    crews = {"A1.2": 1, "A1.3": 2, "A1.4": 3, "A1.6": 4}
    veh, attached = {}, set(crews) if attach_by_attack else set()
    for u in units:
        if u["id"] in crews:
            u["width"] = 7.0 if u["id"] != "A1.6" else 9.0
            wp = SG.walk_point(city, u["x"], u["z"])
            dx, dz = wp[0] - u["x"], wp[1] - u["z"]
            L = math.hypot(dx, dz) or 1.0
            veh[crews[u["id"]]] = {"x": u["x"] + 15.0 * dx / L, "z": u["z"] + 15.0 * dz / L}
    log, cur = [], [0]
    tt = T.Tactician(DB, log=lambda s: log.append((cur[0], s)))
    tt.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    tt.city, tt.city_ok, tt.place_fn = city, True, city.place_of
    exx = X.Executor()
    now_o, lines, conflicts, warns = {}, [], [], []
    for tick in range(1, 200):
        for u in units:
            if u["side"] != "A":
                continue
            o = now_o.get(u["id"])
            if not o:
                continue
            i = crews.get(u["id"])
            if o[0] == "occupy":
                v = veh.get(o[1])
                if v is None:
                    continue
                owner = next((k for k, j in crews.items() if j == o[1]), None)
                if owner != u["id"] and owner is not None and owner in attached:
                    conflicts.append((tick, u["id"], o[1]))
                    continue
                if owner == u["id"]:
                    attached.add(u["id"])
                continue
            if o[0] == "attack_building" and i is not None and u["id"] in attached:
                bp = ((exx.mem.get(u["id"]) or {}).get("group") or {}).get("building_pos")
                v = veh[i]
                if bp and SG.dock_dist(city, v["x"], v["z"]) > 15.0:
                    dx, dz = bp[0] - v["x"], bp[1] - v["z"]
                    L = math.hypot(dx, dz) or 1.0
                    v["x"], v["z"] = v["x"] + 1.35 * dx / L, v["z"] + 1.35 * dz / L
                    u["x"], u["z"] = u["x"] + 1.35 * dx / L, u["z"] + 1.35 * dz / L
                continue
            if o[0] == "move" and i is None:
                dx, dz = o[1] - u["x"], o[2] - u["z"]
                d = math.hypot(dx, dz)
                if d > 1.0:
                    u["x"], u["z"] = u["x"] + dx * min(d, 2.5) / d, u["z"] + dz * min(d, 2.5) / d
        sx = {"tick": tick, "units": [dict(u) for u in units], "buildings": dict(st0.get("buildings") or {}),
              "vehicles": {i: dict(v) for i, v in veh.items()}, "caps": CAPS}
        sx["by_id"] = {u["id"]: u for u in sx["units"]}
        cur[0] = tick
        if directive_at is not None and tick == directive_at:
            warns += tt.set_directives([{"unit": "A1.3", "action": "move", "x": -330, "z": 140, "seconds": 60},
                                        {"unit": "A1.8", "action": "move", "x": -300, "z": 160, "seconds": 60}], sx)
        plan, abil = tt.step(sx)
        if plan:
            exx.set_plan(plan, sx)
        ords = exx.step(sx)
        for uid, o in ords.items():
            if o[0] != "keep":
                now_o[uid] = o
        for l in exx.order_lines(sx, ords) + abil:
            lines.append((tick, l))
    return tt, log, lines, conflicts, veh, warns


print("--- 6. G13v-like attack: the deployed crews keep their vehicles")
tv, VLOG, VLINES, VCONF, VEH, VW = attack_scene(directive_at=80)
take = [(tk, s) for tk, s in VLOG if "goes to take over" in s]
check("no second unit is sent to a vehicle that has its crew 15 m behind it (G13v: four take-overs at once)", not take, take[:4])
check("no conflict between a take-over and the vehicle's crew", not VCONF, VCONF[:4])
cl = [(tk, s) for tk, s in VLOG if "occupies vehicle" in s and "by script first" in s]
check("crews that ignore the assault order occupy their own vehicle by script (%d)" % len(cl), len(cl) >= 3, cl[:4])
occ = [(tk, l) for tk, l in VLINES if ",occupy," in l]
own_v = {"A1.2": "1", "A1.3": "2", "A1.4": "3", "A1.6": "4"}
check("occupy lines only for the crew's own vehicle (%s)" % occ[:4],
      occ and all(own_v.get(l.split(",")[0][2:]) == l.split(",")[2] for _t, l in occ), occ[:6])
docked = [i for i, v in VEH.items() if SG.dock_dist(city, v["x"], v["z"]) <= 16.0]
check("the vehicles reach the dock line (%s)" % sorted(docked), len(docked) >= 3,
      {i: round(SG.dock_dist(city, v["x"], v["z"])) for i, v in VEH.items()})
check("Claude's move directive for the crew A1.3 is refused, the one for A1.8 is not (%s)" % VW,
      any("A1.3" in w and "siege attack" in w for w in VW) and not any("A1.8" in w for w in VW), VW)
ph = [s for _t, s in VLOG if s.startswith("Phalanx:") and s.split()[1] in own_v and " assumed " not in s]   # PH1: "assumed" is a note, no order
check("no phalanx toggle for crews pushing their vehicle", not ph, ph[:2])

print("--- 7. crews that push at once get no extra occupy order")
tw, WLOG, WLINES, WCONF, WVEH, _ww = attack_scene(attach_by_attack=True)
check("no claim when the crews push (%s)" % [s for _t, s in WLOG if "by script" in s][:2],
      not [s for _t, s in WLOG if "by script" in s])
check("and no take-over (%s)" % [s for _t, s in WLOG if "take over" in s][:2], not [s for _t, s in WLOG if "take over" in s])

print("\nall checks passed" if not FAILS else "\n%d FAILED" % len(FAILS))
sys.exit(1 if FAILS else 0)
