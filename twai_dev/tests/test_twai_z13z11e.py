"""Z13z11e (owner 09.11. 20:27: "it worked, but I would rather TWAI steers it; can we read which order the ship got to
unload the troops"): tests.
1. Siege defence, SHIP_SELF_LAND: the first ship is not handed over in front of the beach; TWAI sails it itself onto the
   beach point (move, run, angle towards the land, width); standing still -> again; landed -> the troops run to the army;
   no landing in SHIP_SELF_MAX_S -> the game AI hand-over as before. The second ship goes to the game AI (comparison).
2. Bridge (Lua mock, texlua and Lua 5.1): while a ship is with the planner, ordered_position is logged on every change of
   3 m or more, not before the planner and not after release; an error switches the probe off with one log line.
Needs the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13z11e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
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


import twai_paths as P    # noqa: E402
import twai_tactics as T  # noqa: E402
T.LND.LND1_OWN_ON = False   # pin LND1 fix 08.12. (3): this test measures the game AI hand-over (release / planner); the own landing is test_twai_lnd1f.py
T.LND.LND1_ROUTE_ON = False   # pin LND1 fix 08.12. (12): the ship scenes are straight-line ones; the sea routes are test_twai_lnd1l.py

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
GROUND = 2.4


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
            "general": uid == "A1.1", "spear": False}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp_of(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


def d2(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


if UNITS and os.path.isdir(KARTEN):
    import twai_stadt as S  # noqa: E402
    DB = T.UnitDB(UNITS)
    city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    print("--- 1. siege defence: TWAI lands the first ship itself, the second goes to the game AI")

    def dtac(logs):
        t = T.Tactician(DB, log=logs.append)
        t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
        t.city, t.city_ok, t.place_fn = city, True, city.place_of
        t.caps = set(CAPS)
        return t

    def lines(t, uid):
        return [ln for ln in (t.extra_lines or []) if ln.startswith("o=%s," % uid)]

    ship15 = un("A1.15", "Gre_Trireme", 134, 655, 60, width=6.0, kind="ship", alt=0.0)
    ship16 = un("A1.16", "Gre_Trireme", 158, 680, 60, width=6.0, kind="ship", alt=0.0)
    ground = [un("A1.1", "GAR_Gre_Garrisoned_Hoplites", 118, 39), un("A1.4", "GAR_Gre_Armed_Citizens", 44, 33)]
    far = [un("E1.5", "Rom_Hastati", -420, 160), un("E1.6", "Rom_Hastati", -440, 140)]
    T.SHIP_SELF_LAND = True
    L = []
    ts = dtac(L)
    ts.step(mkst(ground + [ship15, ship16] + far, 80), {})
    j15, j16 = ts.ship_hand["A1.15"], ts.ship_hand["A1.16"]
    off15, q15, land15, off16 = j15["off"], j15["q"], j15["land"], j16["off"]
    a15 = dict(ship15, x=off15[0] + 10, z=off15[1] + 5)
    a16 = dict(ship16, x=off16[0] - 5, z=off16[1] + 8)
    ts.step(mkst(ground + [a15, a16] + far, 120), {})
    l15, l16 = lines(ts, "A1.15"), lines(ts, "A1.16")
    f = l15[0].split(",") if l15 else []
    check("the first ship in front of the beach: TWAI sails it itself onto the beach point (%s)" % l15,
          len(l15) == 1 and len(f) == 7 and f[1] == "move" and f[4] == "run" and d2((float(f[2]), float(f[3])), q15) < 1.0, l15)
    import twai_exec as X  # noqa: E402
    want = X.bearing_towards((a15["x"], a15["z"]), land15)
    check("... facing the land (angle %s, wanted %.0f) and at least %d m wide" % (f[5:6], want or -1, T.SIEGE_SHIP_WIDTH_M),
          f and abs(((float(f[5]) - want + 180) % 360) - 180) < 1.5 and float(f[6]) >= T.SIEGE_SHIP_WIDTH_M, f)
    check("... it is no hands_off ship, stage self (%s)" % j15["stage"], j15["stage"] == "self" and "A1.15" not in ts.hands_off)
    check("log: TWAI sails it itself straight onto the beach", any("TWAI sails it itself straight onto the beach" in s for s in L), L[-3:])
    # LND1-OLD 09.12.: old planner fallback removed (owner): the hand-over is the plain release now
    check("the second ship goes to the game AI as before (release) (%s)" % l16,
          len(l16) == 1 and l16[0] == "o=A1.16,release" and "A1.16" in ts.hands_off and j16["stage"] == "game", l16)
    ts.step(mkst(ground + [a15, a16] + far, 121), {})
    check("... no second move while it sails (%s)" % lines(ts, "A1.15"), not lines(ts, "A1.15"))
    mid = dict(a15, x=(a15["x"] + q15[0]) / 2, z=(a15["z"] + q15[1]) / 2)
    again = []
    for k in range(122, 122 + 2 * T.SHIP_SELF_STILL_S + 2):
        ts.step(mkst(ground + [mid, a16] + far, k), {})
        again += lines(ts, "A1.15")
    check("standing still before the beach: the move again (%s)" % again[:1],
          len(again) >= 1 and again[0].split(",")[1] == "move", again)
    check("log: stood still before the beach, sails onto it again", any("sails onto it again" in s for s in L), L[-3:])
    landed = dict(mid, x=q15[0], z=q15[1], alt=1.6, kind="inf")
    ts.step(mkst(ground + [landed, a16] + far, 160), {})
    g15 = grp_of(ts.last_groups, "A1.15")
    check("the unit is no ship any more: the troops run to the army (%s)" % (g15 and (g15["name"], g15.get("run")),),
          j15["stage"] == "done" and g15 is not None and g15["name"] == "Join A1.15" and g15.get("run"), j15)
    check("log: the troops of A1.15 are unloaded", any("troops of A1.15 are unloaded" in s for s in L), L[-3:])
    # no landing in SHIP_SELF_MAX_S: the game AI hand-over
    L2 = []
    t2 = dtac(L2)
    t2.step(mkst(ground + [ship15, ship16] + far, 80), {})
    b15 = dict(ship15, x=t2.ship_hand["A1.15"]["off"][0], z=t2.ship_hand["A1.15"]["off"][1])
    t2.step(mkst(ground + [b15, ship16] + far, 120), {})
    got, k = [], 121
    for k in range(121, 121 + T.SHIP_SELF_MAX_S + 2):
        b15 = dict(b15, x=b15["x"] + 1.5)     # it moves a little (no standing still), but never lands
        t2.step(mkst(ground + [b15, ship16] + far, k), {})
        got = [ln for ln in lines(t2, "A1.15") if ln.endswith(",release")]   # LND1-OLD 09.12.: release, no planner
        if got:
            break
    check("no landing in %d s: handed to the game AI (release) after %d s (%s)" % (T.SHIP_SELF_MAX_S, k - 120, got),
          bool(got) and got[0] in t2.line_pass and "A1.15" in t2.hands_off and k - 120 >= T.SHIP_SELF_MAX_S, L2[-2:])
    check("log: did not land by itself, handed to the game AI", any("did not land by itself" in s and "handed to" in s for s in L2), L2[-2:])
    # the old rule
    T.SHIP_SELF_LAND = False
    L3 = []
    t3 = dtac(L3)
    t3.step(mkst(ground + [ship15, ship16] + far, 80), {})
    c15 = dict(ship15, x=t3.ship_hand["A1.15"]["off"][0], z=t3.ship_hand["A1.15"]["off"][1])
    t3.step(mkst(ground + [c15, ship16] + far, 120), {})
    l3 = lines(t3, "A1.15")
    check("old rule (SHIP_SELF_LAND off): the first ship goes to the game AI too (%s)" % l3,
          len(l3) == 1 and l3[0] == "o=A1.15,release", l3)   # LND1-OLD 09.12.: release, no planner
    T.SHIP_SELF_LAND = True
else:
    print("SKIP  part 1 (no maps or no twai_units.json)")

print("--- 2. bridge: the game AI's move target of a ship with the planner is logged")
import subprocess  # noqa: E402
import shutil as _sh  # noqa: E402
import tempfile as _tf  # noqa: E402
for case in ("ok", "bad"):
    ldir = _tf.mkdtemp(prefix="twai_lua_z13z11e_")
    try:
        os.makedirs(os.path.join(ldir, "testtools"))
        _sh.copy(os.path.join(MOD_CODE, "twai_battle4f.lua"), ldir)
        for fn in ("lua_mock_4f.lua", "lua_test_z13z11e.lua"):
            _sh.copy(os.path.join(HERE, "testtools", fn), os.path.join(ldir, "testtools"))
        runs = []
        if _sh.which("texlua"):
            r = subprocess.run(["texlua", "testtools/lua_test_z13z11e.lua", case], cwd=ldir, capture_output=True, text=True)
            runs.append(("texlua", r.stdout + r.stderr))
        try:
            from lupa import lua51
            LR = lua51.LuaRuntime()
            cwd = os.getcwd()
            os.chdir(ldir)
            out = []
            LR.globals().print = (lambda *a: out.append(" ".join(str(x) for x in a)))
            LR.execute('arg = {"%s"}; dofile("testtools/lua_test_z13z11e.lua")' % case)
            os.chdir(cwd)
            runs.append(("lua51", "\n".join(out)))
        except ImportError:
            print("SKIP  Lua 5.1 run (lupa missing)")
        for name, o in runs:
            probe = [ln for ln in o.splitlines() if ln.startswith("PROBE")]
            if case == "ok":
                check("bridge (%s): two target lines while with the planner, the first (300, 260), then the beach (%d)" % (
                    name, len(probe)), len(probe) == 2 and "first ordered_position (300.0,260.0)" in probe[0]
                      and "new ordered_position (252.0,210.0)" in probe[1] and "TICKS 11" in o, o[-500:])
            else:
                check("bridge (%s): ordered_position fails: one 'switched off' line, the bridge runs on" % name,
                      o.count("OFF ") == 1 and not probe and "TICKS 11" in o, o[-500:])
        if not runs:
            print("SKIP  bridge mock (no texlua, no lupa)")
    finally:
        _sh.rmtree(ldir, ignore_errors=True)

print("\nRESULT z13z11e: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
