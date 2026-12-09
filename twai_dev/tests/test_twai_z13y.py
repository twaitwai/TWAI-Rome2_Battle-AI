# -*- coding: utf-8 -*-
"""Z13y (game test G13u, 07.11.): wall places by occupy_zone (bridge cap zone), units docked on their wall place get no
march order, missiles on the wall get no attack orders, flaming as shot types, blocks only where the attack comes and
parallel to the wall, no idle square unit, reserve and general near the fight, missiles below go up, phalanx off on the
march, retired dock probe, wall modes game/planner. Executor: zone/keep/defend/pure halt lines, cap line.
Replays G13r (testdata/g13r_record_swapped.txt) once with the Z13y cap line and once without (old pack).
Needs the Brundisium map (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_z13y.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import collections
import importlib.util
import math
import os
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


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


import twai_paths as P   # noqa: E402
import twai_siege as SG  # noqa: E402

T = load(os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13y")
T.SIEGE_BEHIND_BLOCK = False  # Z13z11f default off here (test_twai_z13z11f.py checks the blockade spots)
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
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13y")
GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)

# ---------------------------------------------------------------- 1. executor and state
print("--- 1. executor: cap line, zone, keep, defend, pure halt")
st0 = X.parse_state("tick=5\nlast_seq=1\nai=2\ncap=shot,zone,fire\nu=A1.1,inf,x,10,20,0,100,false,false,1,false,true,false,0,0,20,false,nil,17.0\nend\n")
check("cap line parsed", st0["caps"] == {"shot", "zone", "fire"}, st0.get("caps"))
check("no cap line: caps None (bridge older than Z13y)",
      X.parse_state("tick=5\nlast_seq=1\nai=2\nu=A1.1,inf,x,10,20,0,100,false,false,1,false,true,false,0,0,20,false,nil,2\nend\n")["caps"] is None)
u = {"id": "A1.1", "side": "A", "kind": "ranged", "type": "x", "x": 100.0, "z": 100.0, "men": 100, "routing": False,
     "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False, "ammo": 50, "range": 150,
     "width": 20, "idle": False, "alt": 2.0, "bearing": 0.0, "general": False, "spear": False}
st = {"tick": 5, "units": [u], "by_id": {"A1.1": u}, "buildings": {}}
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": [{"name": "Wall A1.1", "units": ["A1.1"], "task": "zone", "to": [10, 20], "run": True}]}, st)
check("zone order line", ex.order_lines(st, ex.step(st)) == ["o=A1.1,zone,10.0,20.0,run"])
check("the same zone order is not sent again", ex.order_lines(dict(st, tick=6), ex.step(dict(st, tick=6))) == [])
ex.set_plan({"intent": "t", "groups": [{"name": "Wall A1.1", "units": ["A1.1"], "task": "keep"}]}, st)
check("keep: no line", ex.order_lines(dict(st, tick=7), ex.step(dict(st, tick=7))) == [])
ex.set_plan({"intent": "t", "groups": [{"name": "Wall A1.1", "units": ["A1.1"], "task": "zone", "to": [10, 20], "run": True}]}, st)
check("after keep the same zone order goes out again", ex.order_lines(dict(st, tick=8), ex.step(dict(st, tick=8))) == ["o=A1.1,zone,10.0,20.0,run"])
ex2 = X.Executor()
ex2.set_plan({"intent": "t", "groups": [{"name": "Wall A1.1", "units": ["A1.1"], "task": "halt", "pure": True}]}, st)
check("pure halt: the bridge's halt, no march order", ex2.order_lines(st, ex2.step(st)) == ["o=A1.1,halt"])
ex3 = X.Executor()
ex3.set_plan({"intent": "t", "groups": [{"name": "Wall A1.1", "units": ["A1.1"], "task": "defend", "to": [-120, 80], "radius": 30}]}, st)
check("defend: game AI planner line", ex3.order_lines(st, ex3.step(st)) == ["o=A1.1,defend,-120.0,80.0,30"])
check("zone without a point holds", X.normalize_plan({"groups": [{"name": "z", "units": ["A1.1"], "task": "zone"}]}, st)[0][0]["task"] == "halt")

# ---------------------------------------------------------------- 2. shot types
print("--- 2. shot types and flaming without an attack order")
check("bowf1 -> small_arm_flaming", SG.shot_type("bowf1", True) == "small_arm_flaming")
check("bow1 -> small_arm_default", SG.shot_type("bow1", False) == "small_arm_default")
check("arrow_long -> small_arm_extended (its own default)", SG.shot_type("arrow_long", False) == "small_arm_extended")
check("unknown flaming projectile -> small_arm_flaming", SG.shot_type("xyz_flaming", True) == "small_arm_flaming")

if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  sections 3 to 7 (no twai_karten in %s or no twai_units.json)" % KARTEN)
    sys.exit(1 if FAILS else 0)
import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
DB = T.UnitDB(UNITS)


def replay(caps):
    txt = open(os.path.join(HERE, "testdata", "g13r_record_swapped.txt"), encoding="utf-8").read()
    ticks = []
    for b in txt.split("\n#\n"):
        if caps is not None:
            b = b.replace("\nai=2\n", "\nai=2\ncap=%s\n" % caps, 1)
        s = X.parse_state(b + ("\n" if not b.endswith("\n") else ""))
        if s:
            ticks.append(s)
    log, cur = [], [0]
    t = T.Tactician(DB, log=lambda s: log.append((cur[0], s)))
    t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    t.city, t.city_ok = city, True
    t.place_fn = city.place_of
    ex = X.Executor()
    lines, groups = [], []
    for s in ticks:
        s["by_id"] = {x["id"]: x for x in s["units"]}
        cur[0] = s["tick"]
        plan, abil = t.step(s)
        if plan:
            ex.set_plan(plan, s)
            groups.append((s["tick"], plan["groups"], dict(t.notes), dict(t.siege_roles)))
        for l in ex.order_lines(s, ex.step(s)) + abil:
            lines.append((s["tick"], l))
    return t, log, lines, groups, ticks


# ---------------------------------------------------------------- 3. replay with the Z13y bridge
print("--- 3. replay G13r with the Z13y bridge (cap zone, fire, skirmish, guard, planner)")
t, LOG, LINES, GROUPS, TICKS = replay("shot,zone,fire,skirmish,guard,planner")
first = TICKS[0]
wall0 = [x["id"] for x in first["units"] if x["side"] == "A" and t.siege_roles.get(x["id"], ("",))[0] == "wall"
         and T.is_missile(t.eff_role(x))]
by_u = collections.defaultdict(list)
for tk, l in LINES:
    by_u[l.split(",")[0][2:]].append((tk, l))
check("log: bridge calls seen", any("Bridge calls:" in s for _t, s in LOG))
held = [s for _t, s in LOG if "stands on its wall place" in s]
check("archers standing on their wall place: halt once, then no orders (%d)" % len(held), len(held) >= 2, held[:3])
for uid in ("A1.9", "A1.10"):
    # Z13z3: the move along the walkway comes earlier (deck ETA 45 s instead of 30 s): take its tick from the log
    mv = min([tk for tk, s in LOG if s.startswith("Siege: missiles %s move along the walkway" % uid)] or [254])
    ul = [l for tk, l in by_u[uid] if tk < mv]
    check("%s (deployed on the wall): only the pure halt and fire/skirmish/ammo before its move along the wall (%s)" % (uid, ul[:4]),
          ul and ul[0] == "o=%s,halt" % uid and not [l for l in ul if ",move," in l or ",zone," in l], ul[:6])
zl = [l for tk, l in LINES if ",zone," in l]
check("dock defenders and archers get occupy_zone lines (%d)" % len(zl), len(zl) >= 3, zl[:4])
dz = [(tk, l) for tk, l in LINES if l.startswith("o=A1.5,zone,") or l.startswith("o=A1.6,zone,")]
check("dock defenders A1.5/A1.6: zone order before the first men stand on the deck (t303): %s" % dz[:2], dz and dz[0][0] < 303, dz[:2])
att_wall, att_in = [], []
AT_TICK = {s["tick"]: s for s in TICKS}


def full_range(u):
    return ((DB.get(u["type"]) or {}).get("missile") or {}).get("range") or 0


for tk, gs, notes, roles in GROUPS:
    for g in gs:
        uid = g["units"][0]
        if g.get("task") == "attack" and roles.get(uid, ("",))[0] == "wall" and T.is_missile(t.eff_role(TICKS[0]["by_id"].get(uid) or {"type": "x"})) \
                and "in melee on the wall" not in str(notes.get(uid, "")):
            s_ = AT_TICK[tk]["by_id"]
            u_, e_ = s_.get(uid), s_.get(g.get("target") or "")
            dd = None if u_ is None or e_ is None else math.sqrt(
                (u_["x"] - e_["x"]) ** 2 + (u_["z"] - e_["z"]) ** 2 + ((u_.get("alt") or 0) - (e_.get("alt") or 0)) ** 2)
            (att_in if dd is not None and dd <= full_range(u_) else att_wall).append((tk, uid, g.get("target"), dd))
# SG1b (owner rule 25.11.): archers stay on the wall when the target of the attack order is within their range
check("missiles on the wall get attack orders only on targets within range (melee on the wall excepted; %d in range)"
      % len(att_in), not att_wall, att_wall[:4])
ext = [l for tk, l in LINES if ",fire," in l or ",skirmish," in l]
# Z13z: skirmish on again near a way in (tower docked), so only fire at will and the first skirmish off are once-only
ext0 = [l for l in ext if ",fire," in l] + [l for l in ext if l.endswith(",skirmish,0")][:2]
check("fire at will on, skirmish off once per wall missile unit (%s)" % ext[:4],
      any(l.endswith(",fire,1") for l in ext) and any(l.endswith(",skirmish,0") for l in ext)
      and len(ext0) == len(set(ext0)), ext)
flam = [l for tk, l in LINES if ",ammo," in l]
check("flaming as shot types only (%d lines)" % len(flam), flam and all(l.split(",")[3] in ("small_arm_flaming", "small_arm_default") for l in flam), flam[:3])
aside = [s for _t, s in LOG if "move along the walkway" in s]
check("archers near a dock move along the walkway (%d)" % len(aside), bool(aside), aside[:2])
up = [s for _t, s in LOG if "go up onto the wall at" in s]
check("missiles below go up onto a free wall place near the fight (%d)" % len(up), bool(up), up[:2])
sq = [s for _t, s in LOG if "holds the square" in s]
check("no unit holds the square while no enemy is inside on the ground", not sq, sq[:2])
blocks = [s for _t, s in LOG if "blocks" in s and "inside" in s]
check("a block at the West gate (the ram E1.6 comes there in G13r)", any("West gate" in s for s in blocks), blocks[:3])
# block facing: the front parallel to the wall = facing along the outward normal at the gate
bg = [(tk, g) for tk, gs, _n, _r in GROUPS for g in gs if g["name"].startswith("Block") and g.get("task") == "move"]
if bg:
    tk, g = bg[-1]
    gate = {x["name"]: x for x in city.gates}["West gate"]
    ov = SG.outward(city, t.wall_point(*gate["pos"]))
    fv = (g["face"][0] - g["to"][0], g["face"][1] - g["to"][1])
    L = math.hypot(*fv) or 1.0
    ang = math.degrees(math.acos(max(-1.0, min(1.0, (fv[0] * ov[0] + fv[1] * ov[1]) / L))))
    check("block faces the gate along the wall's normal (front parallel to the wall): %.0f deg off" % ang, ang < 20.0, (g, ov))
    check("block order has the block width %.0f m" % T.SIEGE_BLOCK_W, g.get("width") == T.SIEGE_BLOCK_W, g)
    sp = tuple(g["to"])
    check("block place inside, 15-45 m behind the gate (%.0f m)" % math.hypot(sp[0] - gate["pos"][0], sp[1] - gate["pos"][1]),
          city.is_inside(*sp) is not False and 15.0 <= math.hypot(sp[0] - gate["pos"][0], sp[1] - gate["pos"][1]) <= 45.0, sp)
else:
    check("block group present", False)
# reserve and general near the fight
res_notes = [(tk, n) for tk, _gs, notes, _r in GROUPS for uid, n in notes.items() if str(n).startswith("Reserve behind the fight")]
check("reserve stands behind the fight sectors (%d notes)" % len(res_notes), bool(res_notes), res_notes[:2])
gen = [(tk, n) for tk, _gs, notes, _r in GROUPS for uid, n in notes.items() if str(n).startswith("General") and "behind the fight" in str(n)]
check("general stands behind the main fight", bool(gen), gen[:2])
moves = collections.Counter(l.split(",")[0] for tk, l in LINES if ",move," in l)
check("no unit gets a march order nearly every tick (most %s)" % (moves.most_common(1),), moves and moves.most_common(1)[0][1] < 40, moves)
check("no Python error in the replay", not [s for _t, s in LOG if "Traceback" in s or "Error" in s])

# ---------------------------------------------------------------- 4. replay with the old bridge (no cap line)
print("--- 4. replay G13r with the old bridge (no cap line)")
t2, LOG2, LINES2, GROUPS2, _T2 = replay(None)
check("log: bridge without cap line", any("Bridge without cap line" in s for _t, s in LOG2))
check("no zone, fire, skirmish lines without the cap line", not [l for _t, l in LINES2 if ",zone," in l or ",fire," in l or ",skirmish," in l])
held2 = [s for _t, s in LOG2 if "stands on its wall place" in s]
check("old bridge too: archers on their place get the halt once and keep their slots (%d)" % len(held2), len(held2) >= 2)
dm = [l for _t, l in LINES2 if l.startswith("o=A1.5,move,") or l.startswith("o=A1.6,move,")]
check("old bridge: dock defenders get point moves (the old way)", bool(dm), dm[:2])
check("old bridge: no missiles go up (a point move does not climb)", not [s for _t, s in LOG2 if "go up onto the wall at" in s])

# ---------------------------------------------------------------- 5. phalanx on the march
print("--- 5. phalanx switched off on the march")
pk = next(k for k, d in DB.units.items() if d.get("role") == "pike_inf" and "dylans_test_2" in (d.get("active_abilities") or [])) \
    if hasattr(DB, "units") else "GAR_Gre_Citizen_Militia"
tp = T.Tactician(DB, log=lambda s: PLOG.append(s))
PLOG = []


def mk(uid, x, z, typ):
    return {"id": uid, "side": uid[0], "kind": "inf", "type": typ, "x": x, "z": z, "men": 150, "routing": False,
            "moving": True, "ctl": True, "hidden": False, "visible": True, "under_fire": False, "ammo": None, "range": 0,
            "width": 20, "idle": False, "alt": 2.0, "bearing": 90.0, "general": False, "spear": True}


g = {"name": "Block A1.2", "units": ["A1.2"], "task": "move", "to": [400.0, 0.0], "run": True, "shape": "free",
     "positions": [{"unit": "A1.2", "x": 400.0, "z": 0.0}]}
toggles = []
x = 0.0
for tick in range(1, 60):
    x += 2.4 if toggles else 1.2            # 1.2 m/s on a run order (run 2.5): phalanx; after the toggle 2.4 m/s
    s = {"tick": tick, "units": [mk("A1.2", x, 0.0, "GAR_Gre_Citizen_Militia"), mk("E1.1", 900.0, 900.0, "Rom_Triarii")]}
    s["by_id"] = {q["id"]: q for q in s["units"]}
    tp.tick = tick
    tp.siege_motion.update(s)
    out = []
    tp.phal_march(s["by_id"]["A1.2"], g, "dylans_test_2", [s["by_id"]["E1.1"]], s, out)
    toggles += [(tick, l) for l in out]
check("slow pike march: one toggle (%s)" % toggles, len(toggles) >= 1 and toggles[0][1] == "o=A1.2,ability,dylans_test_2", PLOG)
check("faster after the toggle: it was phalanx, no toggle back", len(toggles) == 1 and any("it was in phalanx" in s for s in PLOG), PLOG)
tq = T.Tactician(DB, log=lambda s: QLOG.append(s))
QLOG = []
tg = []
x = 0.0
for tick in range(1, 60):
    x += 1.2                                # stays slow: not phalanx (crowd, fatigue), the toggle goes back
    s = {"tick": tick, "units": [mk("A1.2", x, 0.0, "GAR_Gre_Citizen_Militia")]}
    s["by_id"] = {q["id"]: q for q in s["units"]}
    tq.siege_motion.update(s)
    out = []
    tq.phal_march(s["by_id"]["A1.2"], g, "dylans_test_2", [], s, out)
    tg += [(tick, l) for l in out]
check("still slow after the toggle: switched back once (%s)" % tg, len(tg) == 2 and any("switched back" in s for s in QLOG), QLOG)

# ---------------------------------------------------------------- 6. directives, probe, wall modes
print("--- 6. directives, retired dock probe, wall modes")
d = {"unit": wall0[0] if wall0 else "A1.9", "action": "attack", "target": "E1.2"}
t.siege_roles[d["unit"]] = ("wall", None)   # Z13z: at the end of the replay it skirmishes below; the check is for the wall role
why = t.siege_directive_check(d, TICKS[150])
check("attack directive for a missile unit on the wall is refused (%s)" % why, why is not None and "slots" in why, why)
tm = T.Tactician(DB, log=lambda s: MLOG.append(s))
MLOG = []
tm.battle = {"kind": "siege", "ai": "defender", "text": ""}
tm.city, tm.city_ok, tm.place_fn = city, True, city.place_of
gd = tempfile.mkdtemp()
open(os.path.join(gd, "twai_dockprobe_an.txt"), "w").close()
tm.dock_probe_path = os.path.join(gd, "twai_dockprobe_an.txt")
tm.game_dir = gd
s = dict(TICKS[10])
s = X.parse_state("\n".join(["tick=%d" % s["tick"], "last_seq=1", "ai=2"] + [l for l in open(os.path.join(HERE, "testdata", "g13r_record_swapped.txt"), encoding="utf-8").read().split("\n#\n")[10].splitlines() if l.startswith("u=")] + ["end"]) + "\n")
s["by_id"] = {q["id"]: q for q in s["units"]}
tm.step(s)
check("retired dock probe: the old marker file changes nothing", not [m for m in MLOG if "Dock probe" in m], [m for m in MLOG if "Dock probe" in m][:2])
open(os.path.join(gd, "twai_wall_planner.txt"), "w").close()
tw = T.Tactician(DB, log=lambda s: WLOG.append(s))
WLOG = []
tw.battle, tw.city, tw.city_ok, tw.place_fn, tw.game_dir = {"kind": "siege", "ai": "defender", "text": ""}, city, True, city.place_of, gd
s2 = dict(s, caps={"zone", "planner"})
plan, _a = tw.step(s2)
dg = [g for g in (plan or {}).get("groups", []) if g.get("task") == "defend"]
check("wall mode planner (marker + cap planner): wall units go to the game AI planner (%d groups)" % len(dg),
      tw.wall_mode_used == "planner" and len(dg) >= 1, WLOG[:3])
tw2 = T.Tactician(DB, log=lambda s: None)
tw2.battle, tw2.city, tw2.city_ok, tw2.place_fn, tw2.game_dir = {"kind": "siege", "ai": "defender", "text": ""}, city, True, city.place_of, gd
tw2.step(dict(s, caps=None))
check("wall mode planner without the bridge call planner: TWAI leads the wall", tw2.wall_mode_used == "twai", tw2.wall_mode_used)
os.remove(os.path.join(gd, "twai_wall_planner.txt"))
open(os.path.join(gd, "twai_wall_game.txt"), "w").close()
tg2 = T.Tactician(DB, log=lambda s: None)
tg2.battle, tg2.city, tg2.city_ok, tg2.place_fn, tg2.game_dir = {"kind": "siege", "ai": "defender", "text": ""}, city, True, city.place_of, gd
for k in range(40, 140):
    sk = TICKS[k]
    sk["by_id"] = {q["id"]: q for q in sk["units"]}
    p3, _a = tg2.step(sk)
rel = {x for g in (tg2.last_groups or []) if g.get("task") == "release" for x in g["units"]}
infw = [uid for uid, (r, _g) in tg2.siege_roles.items() if r == "wall" and not T.is_missile(tg2.eff_role(TICKS[139]["by_id"][uid]))]
check("wall mode game: missiles and wall infantry with the game AI (released %s, wall infantry %s)" % (sorted(rel), infw),
      rel and all(x in rel for x in infw), (rel, infw))


# ---------------------------------------------------------------- 8. G13u-like scene (Brundisium, the owner's complaints)
print("--- 8. G13u-like scene: two towers at the West wall, a ram at the South gate")


def g13u_scene(caps, climb_at=None):
    """Own units as deployed in G13u (09:36:37); enemies on straight paths at 1.35 m/s. Own units follow their orders in a
    crude imitation of the game: move/zone/attack at 2.5 m/s (pikes) or 4 m/s, half speed for the pikes the game AI put
    into phalanx until TWAI toggles it; a zone order puts a unit 17.1 m high once it stands on the point."""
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
    d1, d2, gs = (-160.0, 46.0), (-140.0, 66.0), (56.0, -232.0)

    def at(p, o, k):
        return (p[0] + o[0] * k, p[1] + o[1] * k)
    foes = [(un("E1.3", "Rom_Principes", *at(d1, ow, 230), width=7.0), at(d1, ow, 25)),
            (un("E1.2", "Rom_Triarii", *at(d2, ow, 240), width=7.0), at(d2, ow, 25)),
            (un("E1.4", "Rom_Hastati", *at(gs, os_, 300), width=9.0), at(gs, os_, 8)),
            (un("E1.5", "Rom_Hastati", *at(d1, ow, 290), width=25.0), at(d1, ow, 60)),
            (un("E1.6", "Rom_Hastati", *at(d2, ow, 290), width=25.0), at(d2, ow, 60)),
            (un("E1.7", "Rom_Hastati", *at(gs, os_, 350), width=25.0), at(gs, os_, 60)),
            (un("E1.1", "Rom_General", -380, 160, 75, 20.0, 2.4, "cav"), (-380.0, 160.0))]
    log, cur = [], [0]
    tt = T.Tactician(DB, log=lambda s: log.append((cur[0], s)))
    tt.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    tt.city, tt.city_ok, tt.place_fn = city, True, city.place_of
    exx = X.Executor()
    now_o, lines, phal = {}, [], {"A1.2", "A1.3", "A1.4"}
    walked = tt.sim_walked = []   # SG1b: West wall archers that walked after an attack target or stood off the wall
    for tick in range(1, 230):
        for u in own:
            o = now_o.get(u["id"])
            if not o or o[0] not in ("move", "zone", "attack"):
                continue
            if o[0] == "attack":
                tgt = next((e for e, _p in foes if e["id"] == o[1]), None)
                if tgt is None:
                    continue
                if "Archers" in u["type"] and math.hypot(tgt["x"] - u["x"], tgt["z"] - u["z"]) <= tt.unit_range(u):
                    continue   # owner 25.11.: archers stay on the wall when the target of the attack order is in range
                tx, tz = tgt["x"], tgt["z"]
                if u["id"] in WEST_ARCH:
                    walked.append((tick, u["id"], o[1]))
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
        for u in own:   # while it attacks it stands up on the wall (the sim's height marker of a reached zone point)
            if u["id"] in WEST_ARCH and (now_o.get(u["id"]) or ("",))[0] == "attack" and u["alt"] < 17.0:
                walked.append((tick, u["id"], "below the wall at (%.0f, %.0f)" % (u["x"], u["z"])))
        for e, p in foes:
            dx, dz = p[0] - e["x"], p[1] - e["z"]
            d = math.hypot(dx, dz)
            if d > 0.5 and e["id"] != "E1.1":
                e["x"], e["z"] = e["x"] + dx * min(d, 1.35) / d, e["z"] + dz * min(d, 1.35) / d
            if climb_at is not None and tick >= climb_at and e["id"] == "E1.2":
                e["x"], e["z"], e["alt"], e["width"] = -140.0, 66.0, 17.1, 20.0   # its men stand on the wall at the dock
        sx = {"tick": tick, "units": [dict(u) for u in own] + [dict(e) for e, _p in foes], "buildings": {}, "vehicles": {},
              "caps": caps}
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
            if l.endswith(",ability,dylans_test_2"):
                phal.symmetric_difference_update({l.split(",")[0][2:]})
    return tt, log, lines


WEST_ARCH = ("A1.10", "A1.11", "A1.13", "A1.14")
ts, SLOG, SLINES = g13u_scene({"shot", "zone", "fire", "skirmish", "guard", "planner"})
south = [(tk, l) for tk, l in SLINES if l.split(",")[0][2:] in ("A1.10", "A1.11", "A1.13", "A1.14") and ",zone," in l
         and float(l.split(",")[3]) < -100]
check("West wall archers do not walk off to the ram at the South gate", not south, south[:3])
sa = [(tk, l) for tk, l in SLINES if l.split(",")[0][2:] in WEST_ARCH and ",attack," in l]
check("SG1b: West wall archers with an attack order stay on the wall every tick (targets in range, %d attack lines)"
      % len(sa), not ts.sim_walked, ts.sim_walked[:4])
aside = [s for _t, s in SLOG if "move along the walkway" in s]
check("West wall archers step aside along the walkway before the deck fills (%d)" % len(aside), len(aside) >= 2, aside[:2])
check("the quiet West gate gives up its block or never gets one (owner rule: no idle phalanx at a quiet gate; "
      "SG1 fix 08.12. (2): no precaution block)",
      (any("gives up the block at West gate" in s for _t, s in SLOG) or not any("blocks West gate" in s for _t, s in SLOG))
      and ts.siege_roles.get("A1.3", ("",))[0] != "block"
      and ("block", "West gate") not in ts.siege_roles.values())
check("the South gate keeps its block against the ram", any(r == ("block", "South gate") for r in ts.siege_roles.values()),
      ts.siege_roles)
ph = [s for _t, s in SLOG if s.startswith("Phalanx:")]
check("the South gate block marches without phalanx (found slow, switched off, then faster): %s" % ph[:2],
      any("it was in phalanx" in s or " off (marches " in s for s in ph), ph)   # PH1 wording: "off (marches N m)"
up = [(tk, s) for tk, s in SLOG if "goes up to the tower dock" in s]
deck = [float(s.split("deck in about ")[1].split()[0]) for _t, s in up]
check("dock defenders go up at least 40 s before the deck fills (%s)" % deck, deck and min(deck) >= 40.0, up[:2])
gn = ts.notes.get("A1.1", "")
check("the general stands behind the tower fight, not at the square (%s)" % gn, "behind the fight at (-1" in gn, gn)
rs = [n for k, n in ts.notes.items() if str(n).startswith("Reserve behind the fight")]
# SG1 city.3 (owner): the wall doors at the tower docks are blocked from below by reserve fighters; with the wall door
# data (twai_mauer_objekte.zip) these door holders take the tower side of the split, the reserve left goes to the ram
dh = [(uid, j["k"]) for uid, j in sorted((getattr(ts, "_sg1", None) or {}).get("doors", {}).items())
      if math.hypot(j["door"]["ground"][0] + 160.0, j["door"]["ground"][1] - 46.0) < 80.0]
check("reserve split between the towers and the ram, or city.3 door holders at the tower docks (%s, %s)" % (rs, dh),
      (any("(tower)" in n for n in rs) or dh) and any("(ram)" in n for n in rs), (rs, dh))
check("no unit holds the square (no enemy inside)", not [k for k, (r, _g) in ts.siege_roles.items() if r == "square"])
tc, CLOG, _cl = g13u_scene({"shot", "zone", "fire", "skirmish", "guard", "planner"}, climb_at=190)
back = [s for tk, s in CLOG if tk >= 190 and "blocks West gate inside" in s]
check("enemy on the wall 55 m from the West gate: the gate gets a block again (it could be taken) (%s)" % back[:1],
      bool(back) and any(r == ("block", "West gate") for r in tc.siege_roles.values()), [s for tk, s in CLOG if tk >= 185][:6])

# ---------------------------------------------------------------- 7. briefing
br = t.briefing(TICKS[-1], ["check"], None, None, full=True)
check("briefing says: occupy_zone, no attack orders for wall missiles, blocks only where needed",
      "occupy_zone" in br and "shoot at will" in br and "only gates with a ram coming" in br, br[:400])

print("\nall checks passed" if not FAILS else "\n%d FAILED" % len(FAILS))
sys.exit(1 if FAILS else 0)
