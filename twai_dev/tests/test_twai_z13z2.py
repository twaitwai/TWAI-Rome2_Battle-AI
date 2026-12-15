# -*- coding: utf-8 -*-
"""Z13z2 (game test G13w 08.11., Tigranocerta, TWAI defends; Owner: the archers walked to the right wall but did not
snap into the slots and hardly shot the whole battle). Logs sessions\\20261108_123200 and 20261108_130121: every unit that
reached its wall place by occupy_zone got "halt once" and never shot again (A1.30 ammunition 1575 = 75 x 21 from start to
end, enemies at 75-130 m); A1.16 got no second halt after its occupy_zone and threw all the time; G13u2: A1.11 shot from
its deployed slots, after occupy_zone + halt never again. A1.27 stood 52-60 m from its zone point where the game put it,
TWAI sent it back and forth every few seconds ("left its wall place", "settles at", occupy_zone again).
The scene models the game as the logs show it: a pure halt while a unit still files into its slots after occupy_zone
stops its shooting until the next move or zone order; a halt on a unit deployed on the wall does not; A1.27 ends 50 m
from its zone point; A1.28 reads off the wall for 3 ticks on the stairs; the deployed A1.16 shoots only after a zone order
(for the fire check). Set TWAI_TACTICS to an older twai_tactics.py to see the old faults.
Needs the Tigranocerta map (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_z13z2.py"""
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

T = load(os.environ.get("TWAI_TACTICS") or os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13z2")
import twai_tactics as _UNK1_PIN   # noqa: E402  UNK1 (13.12.2026) pinned off: two types of this scene have no unit data and
_UNK1_PIN.UNK1_ON = False   # were melee_inf at the time of this test; UNK1 itself: test_twai_w1_1312.py, test_twai_w0_unk1.py
T.UNK1_ON = False   # UNK1 pinned off (see above) in the copy this test loads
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
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13z2")
GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  (no twai_karten in %s or no twai_units.json)" % KARTEN)
    sys.exit(0)
import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_persian_cities/persian_city_a", "small")
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner"}
WALL_ALT, GROUND = 17.1, 2.4
RANGE = 165.0


def scene(ticks=420, off_center=("A1.27",), stairs=("A1.28",), stuck=("A1.31",)):
    """G13w-like: five archer units at the square, a javelin unit deployed on the South wall, spears; the enemy comes from
    the south and stands 80-100 m in front of the wall from tick 60 (G13w: E1.1/E1.3 at (13,-408)/(38,-420) for 2 min)."""
    def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0):
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": 180.0,
                "general": uid == "A1.1", "spear": "Spear" in typ}
    wp16 = SG.walk_point(city, 241, -330) or (241.0, -330.0)
    wp31 = SG.walk_point(city, 110, -330) or (110.0, -330.0)
    own = [un("A1.1", "Arm_Noble_Cataphracts_Com", 130, -95, 90, kind="cav"),
           un("A1.2", "Arm_Spearmen", 133, -190), un("A1.3", "Arm_Spearmen", 140, -190),
           un("A1.11", "MERC_Arm_Armoured_Spearmen", 130, -200),
           un("A1.16", "Arm_Javelinmen", wp16[0], wp16[1], 132, 37.0, WALL_ALT, ammo=1188, rng=85),
           un("A1.31", "GAR_Arm_Local_Archers", wp31[0], wp31[1], 132, 37.0, WALL_ALT, ammo=2772, rng=RANGE),
           un("A1.26", "GAR_Arm_Local_Archers", 125, -100, 132, 37.0, ammo=2772, rng=RANGE),
           un("A1.27", "GAR_Arm_Local_Archers", 131, -110, 132, 37.0, ammo=2772, rng=RANGE),
           un("A1.28", "GAR_Arm_Local_Archers", 127, -120, 132, 37.0, ammo=2772, rng=RANGE),
           un("A1.29", "GAR_Arm_Local_Archers", 133, -130, 132, 37.0, ammo=2772, rng=RANGE),
           un("A1.30", "GAR_Arm_Local_Archers", 135, -140, 75, 26.0, ammo=1575, rng=RANGE)]
    foes = [(un("E1.1", "Arm_Thorosanni_Spearmen", 13, -700), (13.0, -408.0)),
            (un("E1.3", "Arm_Amordzalni_Archers", 38, -710, 132, ammo=2000, rng=150), (38.0, -420.0)),
            (un("E1.4", "Geo_Machairaphoroi", -37, -800), (-37.0, -545.0)),
            (un("E1.2", "Geo_Mkhedroba", 615, 57, 90, kind="cav"), (718.0, 138.0))]
    log, cur = [], [0]
    tt = T.Tactician(DB, log=lambda s: log.append((cur[0], s)))
    tt.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    tt.city, tt.city_ok, tt.place_fn = city, True, city.place_of
    exx = X.Executor()
    now_o, lines = {}, []
    sim = {u["id"]: {"zone": None, "goal": None, "still": 0, "slotting": False, "halted": False, "up": 0,
                     "stuck": u["id"] in stuck, "shots": 0, "fire_ticks": 0, "range_ticks": 0} for u in own}
    for tick in range(1, ticks):
        for u in own:
            s = sim[u["id"]]
            o = now_o.get(u["id"])
            moved = False
            if o and o[0] in ("zone", "move") and s["goal"] is not None:
                tx, tz = s["goal"]
                dx, dz = tx - u["x"], tz - u["z"]
                d = math.hypot(dx, dz)
                if d > 1.0:
                    u["x"], u["z"] = u["x"] + dx * min(d, 4.0) / d, u["z"] + dz * min(d, 4.0) / d
                    moved = True
                if o[0] == "zone":
                    wd = city.wall_dist(u["x"], u["z"])
                    if wd is not None and wd < 8:
                        s["up"] += 1
                        # A1.28: on the stairs it reads off the wall for 3 ticks (G13w: "left its wall place (off the wall)")
                        u["alt"] = GROUND if (u["id"] in stairs and 2 <= s["up"] <= 4) else WALL_ALT
                    else:
                        u["alt"] = GROUND
                elif moved:
                    wd = city.wall_dist(u["x"], u["z"])
                    u["alt"] = WALL_ALT if (wd is not None and wd < 8) else GROUND
            u["moving"] = moved
            s["still"] = 0 if moved else s["still"] + 1
            if s["slotting"] and s["still"] >= 6:
                s["slotting"] = False   # every man is in his slot
            # shooting: on the wall, not halted while slotting (the G13w fault), an enemy in range
            if u.get("ammo") and u["alt"] > 10:
                inr = [e for e, _p in foes if e["men"] > 0 and math.hypot(e["x"] - u["x"], e["z"] - u["z"]) <= 0.95 * u["range"]]
                if inr:
                    s["range_ticks"] += 1
                    if not s["halted"] and not s["stuck"] and tick % 4 == 0:
                        u["ammo"] -= max(1, u["men"] // 4)
                        s["shots"] += 1
                        s["fire_ticks"] += 1
        for e, p in foes:
            dx, dz = p[0] - e["x"], p[1] - e["z"]
            d = math.hypot(dx, dz)
            if d > 0.5:
                e["x"], e["z"] = e["x"] + dx * min(d, 4.0) / d, e["z"] + dz * min(d, 4.0) / d
        sx = {"tick": tick, "units": [dict(u) for u in own] + [dict(e) for e, _p in foes if e["men"] > 0],
              "buildings": {}, "vehicles": {}, "caps": CAPS}
        sx["by_id"] = {u["id"]: u for u in sx["units"]}
        cur[0] = tick
        plan, abil = tt.step(sx)
        if plan:
            exx.set_plan(plan, sx)
        ords = exx.step(sx)
        for l in exx.order_lines(sx, ords) + abil:
            lines.append((tick, l))
            f = l[2:].split(",")
            uid, cmd = f[0], f[1]
            s = sim.get(uid)
            if s is None:
                continue
            u = next(x for x in own if x["id"] == uid)
            if cmd == "zone":
                zp = (float(f[2]), float(f[3]))
                s["zone"] = zp
                s["goal"] = zp
                if uid in off_center:
                    # the game puts A1.27 onto the next wall section, 50 m east of the point (G13w: (-40,-287) -> (-6,-322))
                    g = SG.walk_point(city, zp[0] + 50.0, zp[1]) or zp
                    s["goal"] = g
                s["slotting"], s["halted"], s["stuck"], s["up"] = True, False, False, 0
                now_o[uid] = ("zone",)
            elif cmd == "move":
                s["goal"] = (float(f[2]), float(f[3]))
                s["halted"], s["slotting"] = False, False
                now_o[uid] = ("move",)
            elif cmd == "halt":
                if s["slotting"]:
                    s["halted"] = True   # G13w: the halt stopped the slotting and the shooting
                s["goal"] = None
                now_o[uid] = ("halt",)
            elif cmd == "attack":
                s["halted"], s["slotting"] = False, False
                now_o[uid] = ("attack",)
    return tt, log, lines, sim, own


tt, LOG, LINES, SIM, OWN = scene()
arch = ("A1.26", "A1.27", "A1.28", "A1.29", "A1.30")
zone_l = {a: [tk for tk, l in LINES if l.startswith("o=%s,zone," % a)] for a in arch + ("A1.16", "A1.31")}
halt_l = {a: [tk for tk, l in LINES if l == "o=%s,halt" % a or l.startswith("o=%s,halt," % a)] for a in arch}

print("--- 1. archers that go up by occupy_zone get no halt")
check("every archer unit gets occupy_zone (%s)" % {a: len(v) for a, v in zone_l.items()}, all(zone_l[a] for a in arch))
bad = {a: [t for t in halt_l[a] if any(z < t for z in zone_l[a])] for a in arch}
check("no halt after an occupy_zone (G13w: the halt stopped slotting and shooting) %s" % {a: v[:3] for a, v in bad.items() if v},
      not any(bad.values()), bad)
told = [s for _t, s in LOG if "by occupy_zone: no halt" in s]
check("the log says it stands by occupy_zone without halt (%d lines)" % len(told), told, LOG[-5:])

print("--- 2. they shoot")
for a in arch:
    s = SIM[a]
    check("%s shoots while an enemy is in range (%d volleys in %d ticks in range)" % (a, s["shots"], s["range_ticks"]),
          s["range_ticks"] > 40 and s["shots"] >= 0.6 * s["range_ticks"] / 4, s)

print("--- 3. no back and forth")
# Z13z3: one more occupy_zone is allowed when the game put it onto the place of another wall unit (moves once to a free one)
nsh = len([s for _t, s in LOG if s.startswith("Wall: A1.27 would share its wall place")])
check("A1.27 (put 50 m from its point by the game) gets at most 2 occupy_zone, +1 for a shared place (%s)" % zone_l["A1.27"],
      len(zone_l["A1.27"]) <= 2 + min(nsh, 1), zone_l["A1.27"])
ra = [s for _t, s in LOG if s.startswith("Wall: A1.27 stands still on the wall")]
check("A1.27 keeps the place the game gave it (%s)" % (ra[:1],), ra, [s for _t, s in LOG if "A1.27" in s][-6:])
check("A1.28 (3 ticks off the wall on the stairs) gets 1 occupy_zone only (%s)" % zone_l["A1.28"], len(zone_l["A1.28"]) == 1,
      [s for _t, s in LOG if "A1.28" in s][-6:])
left = [(t, s) for t, s in LOG if "left its wall place" in s and s.split()[1] in arch]
check("no 'left its wall place' for the archers (%d)" % len(left), not left, left[:4])

print("--- 4. fire check")
halt31 = [tk for tk, l in LINES if l == "o=A1.31,halt"]
fc = [(t, s) for t, s in LOG if s.startswith("Fire check:")]
fc16 = [(t, s) for t, s in fc if "A1.31" in s]
check("the deployed A1.31 that does not shoot gets a wake order (%s)" % (fc16[:1],), fc16 and zone_l["A1.31"], fc[:3])
check("it comes within %d s of the enemy in range (first at tick %s)" % (T.SIEGE_FIRE_CHECK_S + 15 if hasattr(T, "SIEGE_FIRE_CHECK_S") else 0,
      fc16[0][0] if fc16 else None), fc16 and fc16[0][0] <= 75 + 35, fc16[:1])
check("after it A1.31 shoots (%d volleys)" % SIM["A1.31"]["shots"], SIM["A1.31"]["shots"] >= 20, SIM["A1.31"])
check("A1.31 (deployed on the wall) gets its one halt at the start", halt31 and halt31[0] <= 3, halt31)
check("no fire check for units that shoot (%s)" % [s for _t, s in fc if "A1.31" not in s][:2],
      not [s for _t, s in fc if "A1.31" not in s])
check("at most %d wake orders per unit" % T.SIEGE_FIRE_CHECK_MAX if hasattr(T, "SIEGE_FIRE_CHECK_MAX") else "fire check exists",
      hasattr(T, "SIEGE_FIRE_CHECK_MAX") and len(fc16) <= T.SIEGE_FIRE_CHECK_MAX, len(fc16))

print("--- 5. Claude's halt for a wall unit is refused")
tm, _lm, _lnm, _sm, OWNM = scene(ticks=150)   # mid battle: the archers stand on the wall (at the end they have no ammunition)
st_m = {"tick": 150, "units": [dict(u) for u in OWNM], "caps": CAPS}
st_m["by_id"] = {u["id"]: u for u in st_m["units"]}
why = tm.siege_directive_check({"unit": "A1.26", "action": "halt"}, st_m) if tm.siege_roles.get("A1.26", ("",))[0] == "wall" \
    else "A1.26 not on the wall: %s" % (tm.siege_roles.get("A1.26"),)
check("halt directive for an archer unit on the wall refused (%s)" % why, why and "halt" in why, why)

print("--- 6. no fire check while the state shows no shooting")
T_ammo = T.Tactician(DB, log=lambda s: None)
check("ammo_live starts off", getattr(T_ammo, "ammo_live", None) is False)

print()
print("%d FAILED" % len(FAILS) if FAILS else "ALL PASSED")
sys.exit(1 if FAILS else 0)
