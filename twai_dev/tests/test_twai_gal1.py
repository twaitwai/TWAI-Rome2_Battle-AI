"""test_twai_gal1.py - GAL1: the gallery crews let go of their gallery once a ladder or tower of ours reached the wall
or a gate is open (twai_galdrop.py, switch twai_galdrop.GAL1_ON, hooks in twai_gallery._step, twai_gallery._lost and
Tactician.siege_attack_finish; bridge order o=ID,drop in twai_battle4f.lua, cap drop).
Scene on greek_port_a as in test_twai_se2.py: tower crews A1.2 (vehicle 1, wall piece 62) and A1.3 (vehicle 2, wall
piece 21), ram crew A1.4, gallery vehicle 5 pushed by A1.5 to wall piece 21. The bridge part runs the mock
testtools/lua_test_gal1.lua with texlua, lupa or a lua51.dll through ctypes (TWAI_LUA_DLL, else known places), else SKIP.
Needs the maps (TWAI_GAME with twai_karten) and twai_units.json. Start: python twai_dev\\tests\\test_twai_gal1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import ctypes
import math
import os
import shutil
import subprocess
import tempfile

import twai_enginelost as SE
import twai_exec as X
import twai_galdrop as GD
import twai_gallery as GAL
import twai_paths as P
import twai_siege as SG
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- 1. the bridge
print("--- 1. bridge twai_battle4f.lua: o=ID,drop under the crash guard drop (cap drop)")
lua = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8", errors="replace").read()
kinds = [l for l in lua.splitlines() if l.startswith("local NEW_KINDS")]
check("Lua: drop in NEW_KINDS, exec branch o=ID,drop through newcall with drop_siege_equipment, else "
      "abandon_artillery_engines, not the old release order",
      len(kinds) == 1 and '"drop"' in kinds[0] and 'elseif cmd == "drop" then' in lua
      and 'newcall("drop", id, "drop_siege_equipment"' in lua
      and 'uc:change_behaviour_active("drop_siege_equipment", true)' in lua
      and 'uc:perform_special_ability("drop_siege_equipment")' in lua
      and 'uc:perform_special_ability("abandon_artillery_engines")' in lua and 'if cmd == "release" then' in lua, kinds)

LEXP = {"ok": ["DROP GAR_Militia:behaviour drop_siege_equipment", "drop,shipland,end,", "drop: drop_siege_equipment works",
               "drop A1.2 (behaviour drop_siege_equipment)", "TRY []"],
        "special": ["DROP GAR_Militia:drop_siege_equipment", "drop A1.2 (drop_siege_equipment)", "drop,shipland,end,"],
        "fallback": ["DROP GAR_Militia:abandon_artillery_engines", "drop A1.2 (abandon_artillery_engines)", "drop,shipland,end,"],
        "refused": ["DROP \n", "Z13y drop off for this battle: the first 3 calls failed", "order A1.5,drop: drop is off",
                    "melee,shipland,end,"],
        "guard": ["off: drop (its first call killed the bridge last time: drop_siege_equipment on A1.2)", "DROP \n",
                  "melee,shipland,end,"],
        "off": ["off: drop (twai_drop_off.txt)", "DROP \n", "melee,shipland,end,"]}
LUA_DLLS = [os.environ.get("TWAI_LUA_DLL") or "", r"C:\Program Files\obs-studio\bin\64bit\lua51.dll"]


def lua_cases(runner, label):
    work = tempfile.mkdtemp(prefix="twai_gal1_lua_")
    try:
        shutil.copytree(os.path.join(HERE, "testtools"), os.path.join(work, "testtools"))
        shutil.copy(os.path.join(MOD_CODE, "twai_battle4f.lua"), work)
        for case, want in LEXP.items():
            out = runner(work, case)
            miss = [w for w in want if w not in out]
            check("%s %s" % (label, case), not miss, (miss, out[-600:]))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def texlua(work, case):
    r = subprocess.run(["texlua", "testtools/lua_test_gal1.lua", case], cwd=work, capture_output=True, text=True, timeout=60)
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
        L.execute(open("testtools/lua_test_gal1.lua", encoding="utf-8").read())
    except Exception as e:  # noqa
        buf.append("ERROR %r" % e)
    finally:
        os.chdir(old)
    return "\n".join(buf) + "\n"


def luadll(path):
    """Runner on a Lua 5.1 C library (lua51.dll, for example LuaJIT) through ctypes; print goes to a Python list."""
    def run(work, case):
        d = ctypes.CDLL(path)
        vp = ctypes.c_void_p
        d.luaL_newstate.restype = vp
        d.luaL_openlibs.argtypes = [vp]
        d.lua_tolstring.restype = ctypes.c_char_p
        d.lua_tolstring.argtypes = [vp, ctypes.c_int, vp]
        d.lua_pushstring.argtypes = [vp, ctypes.c_char_p]
        d.lua_setfield.argtypes = [vp, ctypes.c_int, ctypes.c_char_p]
        d.luaL_loadbuffer.argtypes = [vp, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p]
        d.lua_pcall.argtypes = [vp, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        d.lua_pushcclosure.argtypes = [vp, vp, ctypes.c_int]
        d.lua_close.argtypes = [vp]
        buf = []

        def pr(ls):
            s = d.lua_tolstring(ls, 1, None)
            buf.append(s.decode("utf-8", "replace") if s else "")
            return 0
        cb = ctypes.CFUNCTYPE(ctypes.c_int, vp)(pr)
        old = os.getcwd()
        os.chdir(work)
        L = d.luaL_newstate()
        try:
            d.luaL_openlibs(L)
            d.lua_pushcclosure(L, ctypes.cast(cb, vp), 0)
            d.lua_setfield(L, -10002, b"_pyprint")      # LUA_GLOBALSINDEX of Lua 5.1
            d.lua_pushstring(L, case.encode())
            d.lua_setfield(L, -10002, b"CASE")
            src = (b'print = function(...) local t = {} for i = 1, select("#", ...) do t[#t + 1] = tostring((select(i, ...)))'
                   b' end _pyprint(table.concat(t, " ")) end\n' + open("testtools/lua_test_gal1.lua", "rb").read())
            if d.luaL_loadbuffer(L, src, len(src), b"@lua_test_gal1.lua") or d.lua_pcall(L, 0, 0, 0):
                buf.append("ERROR " + (d.lua_tolstring(L, -1, None) or b"?").decode("utf-8", "replace"))
        finally:
            d.lua_close(L)
            os.chdir(old)
        return "\n".join(buf) + "\n"
    return run


ran = False
if shutil.which("texlua"):
    lua_cases(texlua, "texlua (5.3)")
    ran = True
try:
    import lupa.lua51  # noqa
    lua_cases(lupa51, "lupa Lua 5.1")
    ran = True
except ImportError:
    pass
dll = next((p for p in LUA_DLLS if p and os.path.exists(p)), None)
if not ran and dll:
    lua_cases(luadll(dll), "lua51.dll (ctypes)")
    ran = True
if not ran:
    print("SKIP  no Lua (texlua, lupa or a lua51.dll in TWAI_LUA_DLL): the bridge mock did not run")

st0 = X.parse_state("tick=5\nlast_seq=1\nai=2\ncap=shot,zone,melee,drop,end\n"
                    "u=A1.1,inf,x,10,20,0,100,false,false,1,false,true,false,0,0,20,false,nil,17.0\nend\n")
check("state line cap=...,drop parsed: Python sees the drop call", "drop" in (st0.get("caps") or ()), st0.get("caps"))

# ---------------------------------------------------------------- the siege scene (as test_twai_se2.py)
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json"))
              if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  no twai_karten in %s or no twai_units.json" % KARTEN)
    raise SystemExit(len(fails) or 1)
import twai_stadt as S  # noqa: E402

DB = T.UnitDB(UNITS)
bru = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
SPEAR, GROUND = "Rom_Hastati", 2.4
GATE_K = 65
P62, P21 = (-164.0, 18.0), (-144.0, 68.0)
A12, A13 = (-207.0, 57.0), (-180.0, 100.0)
A14, V4 = (-324.0, 125.0), (-320.0, 122.0)
G5 = (-230.0, 140.0)
ON5 = (G5[0] + 1.0, G5[1])
S5, S8, S9 = (-270.0, 160.0), (-340.0, 200.0), (-350.0, 215.0)
CAPS = {"zone", "skirmish", "planner", "teleport", "drop"}


def toward(a, b, v, t):
    L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    s = max(0.0, min(L, v * t))
    return (a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L)


def un(uid, x, z, men=144, width=30.0, kind="inf", typ=SPEAR, moving=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": moving, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": not moving, "alt": GROUND, "bearing": 0.0,
            "general": uid == "A1.1"}


def towers(t):
    return toward(A12, P62, 0.25, t), toward(A13, P21, 0.25, t)


def army(t, a15=S5, m15=False):
    q2, q3 = towers(t)
    return [un("A1.1", -423, 338, 48, 21.0, "cav", "Rom_General"), un("A1.2", q2[0], q2[1], 144, 7.0),
            un("A1.3", q3[0], q3[1], 144, 7.0), un("A1.4", A14[0], A14[1], 120, 9.0),
            un("A1.5", a15[0], a15[1], moving=m15), un("A1.8", S8[0], S8[1]), un("A1.9", S9[0], S9[1]),
            un("E1.1", 136, 37, 60, 21.0, "cav", "Rom_General")]


def vehs(t, g5=G5):
    q2, q3 = towers(t)
    out = {1: {"x": q2[0] + 7.0, "z": q2[1] - 7.0}, 2: {"x": q3[0] + 6.0, "z": q3[1] - 6.0}, 4: {"x": V4[0], "z": V4[1]}}
    if g5 is not None:
        out[5] = {"x": g5[0], "z": g5[1]}
    return out


def mk(units, tick, veh, h=0.9, caps=CAPS):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units],
          "vehicles": {i: dict(v) for i, v in veh.items()},
          "buildings": {GATE_K: {"health": h, "owner": 1.0}}, "caps": set(caps)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def fresh(caps=CAPS, on=True):
    GD.GAL1_ON = on
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = bru, True, bru.place_of
    ta.step(mk(army(0), 1, vehs(0), caps=caps))
    sa = ta.siege_attack
    sa.step(mk(army(0), 2, vehs(0), caps=caps), [], set())
    sa.phase, sa.phase_t = "assault", 2
    sa.veh_crew, sa.veh_kind = {1: "A1.2", 2: "A1.3"}, {1: "tower", 2: "tower"}
    sa.kinds = {"A1.2": "tower", "A1.3": "tower", "A1.4": "ram"}
    sa.jobs = {"A1.2": {"what": "wall piece", "k": 62, "pos": P62, "since": 3, "start_d": 230.0},
               "A1.3": {"what": "wall piece", "k": 21, "pos": P21, "since": 3, "start_d": 200.0}}
    return ta, sa, log


def run(ta, sa, t, veh, units, h=0.9, caps=CAPS):
    st = mk(units, t, veh, h, caps)
    gr = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
    return {x: g for g in gr for x in g["units"]}, GD.lines(ta)


def gal1(log, word=""):
    return [s for s in log if s.startswith("GAL1:") and word in s]


def to_push(ta, sa, caps=CAPS):
    """Pick (tick 3), walk to the gallery, stand on it, settle, first push tick (as test_twai_se2.py)."""
    run(ta, sa, 3, vehs(3), army(3), caps=caps)
    for t in range(4, 13):
        run(ta, sa, t, vehs(t), army(t, toward(S5, ON5, 5.0, t - 3), True), caps=caps)
    g = None
    for t in range(13, 14 + GAL.SE2_SETTLE_S):
        g = run(ta, sa, t, vehs(t), army(t, ON5), caps=caps)
    return t, g


def push(ta, sa, t0, n, caps=CAPS):
    """n ticks of pushing at 3 m/s from ON5 towards the push point; returns (t, crew position, groups, lines)."""
    out = sa.se2["gal"][5]["out"]
    tasks, lines = [], []
    p, g = ON5, None
    for t in range(t0 + 1, t0 + 1 + n):
        p = toward(ON5, out, 3.0, t - t0)
        g, ln = run(ta, sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p, True), caps=caps)
        tasks.append(g["A1.5"]["task"])
        lines += ln
    return t, p, g, lines, tasks


def dock62(sa, t):
    to = SG.walk_point(bru, P62[0], P62[1]) if SG.has_walkway(bru) else P62
    sa.docked[62] = {"pos": P62, "to": to, "since": t, "by": "A1.2", "sent": 0}


# ---------------------------------------------------------------- 2. a tower docks elsewhere while A1.5 pushes
print("--- 2. A1.5 pushes the gallery to wall piece 21, our tower A1.2 docks at wall piece 62: A1.5 lets go")
check("switch default: GAL1_ON True", GD.GAL1_ON is True, GD.GAL1_ON)
ta, sa, log = fresh()
t, _ = to_push(ta, sa)
t, p, g, lines, tasks = push(ta, sa, t, 5)
check("no dock, no open gate: the crew keeps pushing (move every tick), no drop line",
      set(tasks) == {"move"} and not lines and sa.se2["gal"][5]["uid"] == "A1.5" and not gal1(log), (tasks, lines))
dock62(sa, t)
t += 1
st = mk(army(t, p), t, vehs(t, (p[0] + 0.5, p[1] + 0.5)))
plan, abil = ta.step(st)
g = {x: gg for gg in (ta.last_groups or []) for x in gg["units"]}
check("through Tactician.step (siege_attack_finish hook): the line o=A1.5,drop goes out once, A1.5 gets keep (no move)",
      abil.count("o=A1.5,drop") == 1 and g.get("A1.5", {}).get("task") == "keep", (abil, g.get("A1.5")))
check("log 'GAL1: A1.5 releases gallery v5 (our tower A1.2 reached wall piece 62)'",
      any("A1.5 releases gallery v5 (our tower A1.2 reached wall piece 62)" in s for s in gal1(log)), gal1(log))
ks, ln = [], []
for t in range(t + 1, t + GD.GAL1_WAIT_S):
    g, lx = run(ta, sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p))
    ks.append(g["A1.5"]["task"])
    ln += lx
check("no order while it lets go (%d s), no second line" % GD.GAL1_WAIT_S, set(ks) == {"keep"} and not ln, (ks, ln))
gp = (p[0] + 0.5, p[1] + 0.5)
t += 1
g, ln = run(ta, sa, t, vehs(t, gp), army(t, p))
x = g.get("A1.5") or {}
check("then A1.5 is a normal foot unit of the siege attack (no gallery group, not in veh_crew, gallery done)",
      not x.get("name", "").startswith("Gallery") and x.get("task") in ("move", "zone") and 5 not in sa.veh_crew
      and sa.se2["gal"][5]["state"] == "done" and any("A1.5 let go of its gallery (GAL1:" in s for s in log),
      (x, sa.veh_crew, sa.se2["gal"][5]["state"]))
o, ln2, q = [], [], p
tf = t
for t in range(tf + 1, tf + GD.GAL1_WATCH_S + 2):
    q = toward(p, P62, 3.0, t - tf)
    g, lx = run(ta, sa, t, vehs(t, gp), army(t, q, True))
    o += [u for u, gg in g.items() if gg.get("task") == "occupy" and gg.get("vehicle") == 5]
    ln2 += lx
check("the gallery stays where it was dropped: no new crew for it, no drop line again", not o and not ln2, (o, ln2))
check("closing line 'GAL1: A1.5 let go of gallery v5: it stays at ...'",
      any("A1.5 let go of gallery v5: it stays at" in s for s in gal1(log)), gal1(log)[-2:])

# ---------------------------------------------------------------- 3. the crew still holds it: the line again
print("--- 3. after the drop the gallery moves on with A1.5: the line again, at most %d" % GD.GAL1_TRIES)
ta, sa, log = fresh()
t, _ = to_push(ta, sa)
t, p, g, lines, tasks = push(ta, sa, t, 3)
dock62(sa, t)
ln, tf = [], t
for t in range(tf + 1, tf + 120):
    q = toward(p, P62, 2.0, max(0, t - tf - GD.GAL1_WAIT_S - 1))
    g, lx = run(ta, sa, t, vehs(t, (q[0] + 0.5, q[1] + 0.5)), army(t, q, q != p))
    ln += lx
check("the gallery moved with its crew: 'drop line again (2 of 3)', %d lines in all" % GD.GAL1_TRIES,
      ln == ["o=A1.5,drop"] * GD.GAL1_TRIES and any("A1.5 still moves gallery v5" in s and "(2 of 3)" in s
                                                   for s in gal1(log)), (ln, gal1(log)))
check("then one line 'still holds gallery v5 after 3 drop lines' and no more lines",
      len(gal1(log, "still holds gallery v5 after 3 drop lines")) == 1, gal1(log)[-2:])

# ---------------------------------------------------------------- 4. a broken gate
print("--- 4. the gate is broken (bridge health 0) while A1.5 pushes")
ta, sa, log = fresh()
t, _ = to_push(ta, sa)
t, p, g, lines, tasks = push(ta, sa, t, 3)
t += 1
g, ln = run(ta, sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p), h=0.0)
check("gate broken: the line o=A1.5,drop, keep, log '... is broken'",
      ln == ["o=A1.5,drop"] and g["A1.5"]["task"] == "keep" and sa.open_gates
      and any("A1.5 releases gallery v5" in s and "is broken)" in s for s in gal1(log)), (ln, g.get("A1.5"), gal1(log)))
for t in range(t + 1, t + GD.GAL1_WAIT_S + 1):
    g, ln = run(ta, sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p), h=0.0)
x = g.get("A1.5") or {}
check("after the wait A1.5 goes for the open gate with the others (no gallery group, not keep)",
      not x.get("name", "").startswith("Gallery") and x.get("task") != "keep" and sa.se2["gal"][5]["uid"] is None,
      (x, sa.se2["gal"][5]["state"]))

# ---------------------------------------------------------------- 5. a crew still on its way to the gallery
print("--- 5. dock while A1.5 still walks to the gallery: freed without a line")
ta, sa, log = fresh()
run(ta, sa, 3, vehs(3), army(3))
dock62(sa, 4)
g, ln = run(ta, sa, 4, vehs(4), army(4, S5))
check("A1.5 never held the gallery (45 m off): no line, freed at once ('never held it'), no GAL1 release line",
      not ln and sa.se2["gal"][5]["uid"] is None and any("A1.5 stops before its gallery, it never held it" in s for s in log)
      and not gal1(log, "releases"), (ln, sa.se2["gal"][5], gal1(log)))

# ---------------------------------------------------------------- 6. stuck: the drop first, then SE1
print("--- 6. A1.5 stands %d s with its gallery (stuck): drop line first, then back to the staging line" % SE.SE1_STUCK_S)
ta, sa, log = fresh()
t, _ = to_push(ta, sa)
ln, ks, tf = [], [], t
for t in range(tf + 1, tf + SE.SE1_STUCK_S + 3):
    g, lx = run(ta, sa, t, vehs(t, G5), army(t, ON5))
    ln += lx
    if lx:
        break
check("stuck with a live gallery: the line o=A1.5,drop and keep, log 'releases gallery v5 (stands with its gallery'",
      ln == ["o=A1.5,drop"] and g["A1.5"]["task"] == "keep" and any("A1.5 releases gallery v5 (stands with its gallery" in s
                                                                     for s in gal1(log))
      and not [s for s in log if s.startswith("SE1:") and "back to the staging line" in s], (ln, g.get("A1.5"), gal1(log)))
for t in range(t + 1, t + GD.GAL1_WAIT_S + 1):
    g, lx = run(ta, sa, t, vehs(t, G5), army(t, ON5))
check("after the wait SE1.drop_crew as before: 'back to the staging line', A1.5 in no_reocc, gallery done",
      any("SE1: A1.5" in s and "back to the staging line" in s for s in log) and "A1.5" in sa.no_reocc
      and sa.se2["gal"][5]["state"] == "done", ([s for s in log if "staging" in s][-2:], sa.se2["gal"][5]["state"]))

# ---------------------------------------------------------------- 7. old bridge and switch off
print("--- 7. bridge without cap drop, switch off: SE2 as before")
nocap = CAPS - {"drop"}
ta, sa, log = fresh(nocap)
t, _ = to_push(ta, sa, nocap)
t, p, g, lines, tasks = push(ta, sa, t, 3, nocap)
dock62(sa, t)
t, p2, g, lines, tasks = push(ta, sa, t, 3, nocap)
check("no cap drop: no line, A1.5 keeps pushing to its own wall piece (SE2 rule 5 as before), one GAL1 line "
      "'cap drop missing'", not lines and set(tasks) == {"move"} and len(gal1(log, "cap drop missing")) == 1,
      (lines, tasks, gal1(log)))
ta, sa, log = fresh(CAPS, on=False)
t, _ = to_push(ta, sa)
t, p, g, lines, tasks = push(ta, sa, t, 3)
dock62(sa, t)
t, p2, g, lines, tasks = push(ta, sa, t, 3)
GD.GAL1_ON = True
check("switch GAL1_ON False: no line, no GAL1 log, A1.5 keeps pushing", not lines and not gal1(log)
      and set(tasks) == {"move"}, (lines, tasks, gal1(log)))
check("lines() never raises and is empty without a siege attack", GD.lines(object()) == [] and GD.lines(None) == [])

if fails:
    print("RESULT gal1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT gal1: OK (0 errors)")
