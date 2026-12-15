"""test_twai_mapfp_1415.py - VIL1 fix 15.12. (owner: get the map from the game): the village map from the building fingerprint
the Lua bridge writes (twai_battle4f.lua section "VIL1 fix mapfp" -> twai_buildings_map.txt -> twai_mapfp.match -> VIL1's pick
with sure "buildings" -> twai_mapgate). Owner test 20261214_005304 battle 1: VIL1 guessed a wrong map of the same ground plan.
A. bridge in the mock (lua51.dll, lupa or texlua; else SKIP): count, getters, a sample of 150 items, way B, crash guard kind mapfp,
   off file, a field battle with 7 buildings, bm:buildings() raising; mapfp not in the cap= line.
B. matcher on synthetic fingerprints from the map dump: greek_minor_port_c and roman_minor_port_b (same ground plan), the
   barbarian ports, noise, missing items, an index shift, buildings left out anywhere in the list, pergamon against
   greek_minor_city_a, a city map and a moved or rotated map (no match, rigid fit named), stale, pending and off files.
C. hook: twai_village._loader and model() take the map with sure "buildings", the map gate lets it pass against the main
   building family (one line), without a file everything as before.
Checks marked "off" FAIL with VIL1_MAPFP_ON off (python twai_dev\\tests\\test_twai_mapfp_1415.py off).
Start: python twai_dev\\tests\\test_twai_mapfp_1415.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import ctypes
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_mapfp as MF  # noqa: E402
import twai_mapgate as MG  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_stadt as S  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(MF.__file__))
MODE = sys.argv[1] if len(sys.argv) > 1 else "on"
if MODE == "off":
    MF.VIL1_MAPFP_ON = False
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:900]))
    if not ok:
        fails.append(name)


# ------------------------------------------------------------------ A. the bridge in the mock
print("--- A. bridge twai_battle4f.lua: building fingerprint (kind mapfp)")
lua = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8", errors="replace").read()
check("A1 Lua source: kind mapfp in NEW_KINDS, kept out of the cap= line, the tick call outside the main pcall in its own pcall, "
      "way B per item, only name / position / central_position",
      'NEW_KINDS[#NEW_KINDS + 1] = "mapfp"' in lua and 'k ~= "planprobe" and k ~= "mapfp"' in lua
      and "local okf, errf = pcall(twai_mfp_tick)" in lua and "pcall(function() b = bm:buildings():item(k) end)" in lua
      and '{"name", "position", "central_position"}' in lua and 'twai_mfp.write("pending\\n")' in lua)

LEXP = {"ok": ["PENDING [pending]", "FILE count=400", "FILE getters=name position central_position", "FILE b=1,1.0,-2.0,1.5,-2.0,house_1",
               "FILE end=150", "NB 150", "VIL1 fix mapfp: count=400, 150 of 150 sampled items written to twai_buildings_map.txt",
               "TRY []", "BAD [-]", "TICK tick=12", "melee,drop,shipland,end,"],
        "few": ["FILE count=7", "FILE end=0", "NB 0", "too few buildings for a settlement map, no items read", "CALLS 1",
                "TICK tick=12"],
        "off": ["FILE off=twai_mapfp_off.txt", "NB 0", "VIL1 fix mapfp: off (twai_mapfp_off.txt)", "CALLS 0", "TICK tick=12"],
        "guard": ["FILE off=its first call killed the bridge last time: sample from item 31 at tick 3", "CALLS 0",
                  "BAD [sample from item 31 at tick 3]", "TICK tick=12"],
        "broken": ["FILE count=nil", "FILE end=0", "bm:buildings() not readable", "TRY []", "TICK tick=12"],
        "stop": ["FILE end=150", "TRY [after the fingerprint at tick 7]", "TICK tick=8"]}
LUA_DLLS = [os.environ.get("TWAI_LUA_DLL") or "", r"C:\Program Files\obs-studio\bin\64bit\lua51.dll"]


def texlua(work, case):
    r = subprocess.run(["texlua", "testtools/lua_test_mapfp.lua", case], cwd=work, capture_output=True, text=True, timeout=60)
    return r.stdout + r.stderr


def lupa51(work, case):
    from lupa.lua51 import LuaRuntime
    old, buf = os.getcwd(), []
    os.chdir(work)
    try:
        L = LuaRuntime()
        L.globals().print = lambda *a: buf.append(" ".join(str(x) for x in a))
        L.globals().CASE = case
        L.execute(open("testtools/lua_test_mapfp.lua", encoding="utf-8").read())
    except Exception as e:  # noqa
        buf.append("ERROR %r" % e)
    finally:
        os.chdir(old)
    return "\n".join(buf) + "\n"


def luadll(path):
    """Runner on a Lua 5.1 C library through ctypes (as test_twai_gal1); print goes to a Python list."""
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
            d.lua_setfield(L, -10002, b"_pyprint")
            d.lua_pushstring(L, case.encode())
            d.lua_setfield(L, -10002, b"CASE")
            src = (b'print = function(...) local t = {} for i = 1, select("#", ...) do t[#t + 1] = tostring((select(i, ...)))'
                   b' end _pyprint(table.concat(t, " ")) end\n' + open("testtools/lua_test_mapfp.lua", "rb").read())
            if d.luaL_loadbuffer(L, src, len(src), b"@lua_test_mapfp.lua") or d.lua_pcall(L, 0, 0, 0):
                buf.append("ERROR " + (d.lua_tolstring(L, -1, None) or b"?").decode("utf-8", "replace"))
        finally:
            d.lua_close(L)
            os.chdir(old)
        return "\n".join(buf) + "\n"
    return run


def lua_cases(runner, label):
    work = tempfile.mkdtemp(prefix="twai_mapfp_lua_")
    try:
        shutil.copytree(os.path.join(HERE, "testtools"), os.path.join(work, "testtools"))
        shutil.copy(os.path.join(MOD_CODE, "twai_battle4f.lua"), work)
        for i, (case, want) in enumerate(LEXP.items()):
            out = runner(work, case)
            miss = [w for w in want if w not in out]
            check("A%d %s %s: %s" % (i + 2, label, case, ", ".join(want[:3])), not miss and "ERR" not in out, (miss, out[-700:]))
    finally:
        shutil.rmtree(work, ignore_errors=True)


ran = False
if shutil.which("texlua"):
    lua_cases(texlua, "texlua (5.3)")
    ran = True
try:
    import lupa.lua51  # noqa
    if not ran:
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

# ------------------------------------------------------------------ B. the matcher
print("--- B. matcher (twai_mapfp.match) on fingerprints from the map dump")
KARTEN = PF.KARTEN
MODELS = [V.load(KARTEN, t, z) for t, z in V.minor_maps(KARTEN)]
BY = {MF._short(m): m for m in MODELS}
GD = tempfile.mkdtemp(prefix="twai_mapfp_")
FILE = os.path.join(GD, MF.MAPFP_FILE)


def sample(pts, n_items=150, noise=0.0, drop=0.0, shift=0, names=True, rot=0.0, off=(0.0, 0.0), leave=0.0, seed=1):
    """Items (k, position, central_position, name) as the bridge samples them from a building list pts [(x, z, key)]."""
    rnd = random.Random(seed)
    if leave:
        pts = [p for p in pts if rnd.random() >= leave]   # objects the game leaves out anywhere in the list
    n, out = len(pts), []
    ca, sa = math.cos(rot), math.sin(rot)
    for i in range(n_items):
        j = (i * n) // n_items
        if rnd.random() < drop:
            continue
        x, z, key = pts[j]
        x, z = ca * x - sa * z + off[0] + rnd.gauss(0, noise), sa * x + ca * z + off[1] + rnd.gauss(0, noise)
        out.append((j + 1 + shift, (x, z), (x + 0.6, z - 0.8), key if names else None))
    return out, n + shift


def run(items_count, getters="name position central_position"):
    MF.write_file(FILE, items_count[0], items_count[1], getters)
    return MF.match(MODELS, GD, wait_s=0)


def picked(r, name):
    return r[0] is not None and MF._short(r[0]) == name and (r[1] or "").startswith(MF.LBL + name + " (")


r = run(sample(MF.points(BY["greek_minor_port_c"])))
check("B1 off: greek_minor_port_c named by the index way, 150 of 150", picked(r, "greek_minor_port_c")
      and "150 of 150 buildings matched, index way, shift 0" in r[1], r)
r = run(sample(MF.points(BY["roman_minor_port_b"])))
check("B2 off: roman_minor_port_b (same ground plan as greek_minor_port_c) named, port_c far behind", picked(r, "roman_minor_port_b")
      and "next greek_minor_port_c" in r[1], r)
r = run(sample(MF.points(BY["greek_minor_port_c"]), noise=0.6, drop=0.15, shift=3, names=False), getters="position")
check("B3 off: greek_minor_port_c without names, 0.6 m noise, 15 % of the items missing, 3 objects before the list",
      picked(r, "greek_minor_port_c") and "shift 3" in r[1], r)
ra = run(sample(MF.points(BY["barbarian_minor_port_a"])))
rb = run(sample(MF.points(BY["barbarian_minor_port_b"]), noise=0.5))
check("B4 off: barbarian_minor_port_a and barbarian_minor_port_b each named", picked(ra, "barbarian_minor_port_a")
      and picked(rb, "barbarian_minor_port_b"), (ra[1], rb[1]))
rp = run(sample(MF.points(BY["greek_minor_city_pergamon"]), leave=0.03, names=False, seed=2))
rg = run(sample(MF.points(BY["greek_minor_port_c"]), leave=0.03, seed=3))
check("B5 off: 3 % of the objects left out anywhere in the list: the pair way names pergamon (not greek_minor_city_a, 97 % of "
      "the same places) and greek_minor_port_c", picked(rp, "greek_minor_city_pergamon") and "pair way" in rp[1]
      and picked(rg, "greek_minor_port_c"), (rp[1], rg[1]))
city = S.City(KARTEN, "settlement_greek_ports/greek_port_a", "small")
cpts = [(lambda g, b: (g[0], g[1], b["key"]))(S.to_game(b["x"], b["y"]), b) for b in S.buildings(city.file("building_list"))]
rc = run(sample(cpts))
rm = run(sample(MF.points(BY["greek_minor_port_c"]), off=(300.0, 0.0)))
check("B6 off: a city map that is not a minor map and a minor map moved by 300 m: no match", rc[0] is None and rm[0] is None
      and (rc[1] or "").startswith(MF.LBL + "no match (no map holds 80 %") and (rm[1] or "").startswith(MF.LBL + "no match ("),
      (rc[1], rm[1]))
rr = run(sample(MF.points(BY["greek_minor_port_c"]), rot=math.radians(90), off=(10.0, -20.0)))
if MF.VIL1_MAPROT_ON:   # VIL1 fix 15.12. (test_twai_maprot_1515): a turned map is named with its angle and offset
    check("B7 off: greek_minor_port_c rotated by 90 deg: named turned by 90 deg, offset (10, -20) m (VIL1_MAPROT_ON)",
          rr[0] is not None and getattr(rr[0], "xf", None) is not None
          and "greek_minor_port_c turned by 90 deg, offset (10, -20) m" in (rr[1] or ""), rr)
else:
    check("B7 off: greek_minor_port_c rotated by 90 deg: no match, the line names the rigid fit (map, rotation, offset)",
          rr[0] is None and "best rigid fit greek_minor_port_c: rotation -90 deg, offset (20, 10) m, rest 0.0 m" in (rr[1] or ""), rr)
MF.write_file(FILE, [], 7, "")
rf = MF.match(MODELS, GD, wait_s=0)
with open(FILE, "w") as f:
    f.write("pending\n")
t0 = time.time()
rpend = MF.match(MODELS, GD, wait_s=0.5)
waited = time.time() - t0
with open(FILE, "w") as f:
    f.write("off=twai_mapfp_off.txt\n")
roff = MF.match(MODELS, GD, wait_s=0)
check("B8 off: a field battle (7 buildings), a pending file (waits, then gives up) and an off file: no match with the reason",
      rf[0] is None and "7 buildings in the battle, 0 in the sample: no settlement map" in (rf[1] or "")
      and rpend[0] is None and "has not written it after 0 s" in (rpend[1] or "") and 0.4 <= waited < 3
      and "the bridge part is off (twai_mapfp_off.txt)" in (roff[1] or ""), (rf, rpend, waited, roff))
MF.write_file(FILE, *sample(MF.points(BY["greek_minor_port_c"])))
with open(os.path.join(GD, "twai_prebattle.txt"), "w") as f:
    f.write("x\n")
tnew = time.time() + 60
os.utime(os.path.join(GD, "twai_prebattle.txt"), (tnew, tnew))
rs = MF.match(MODELS, GD, wait_s=0)
os.remove(os.path.join(GD, "twai_prebattle.txt"))
os.remove(FILE)
rn = MF.match(MODELS, GD, wait_s=0)
check("B9 off: a file older than twai_prebattle.txt (another battle) and no file (old pack): no match with the reason",
      rs[0] is None and "older than twai_prebattle.txt" in (rs[1] or "") and rn[0] is None
      and "no twai_buildings_map.txt" in (rn[1] or ""), (rs, rn))
pc, pb = MF.points(BY["greek_minor_port_c"]), MF.points(BY["roman_minor_port_b"])
it = sample(pc, names=False)[0]
same_place = MF.score_set(BY["roman_minor_port_b"], it)[0]
same_index = MF.score_index(BY["roman_minor_port_b"], it)[0]
check("B10 same ground plan finding: roman_minor_port_b holds >= 90 %% of greek_minor_port_c's sampled places but <= 5 %% by "
      "index; the two lists differ (%d and %d buildings, other keys)" % (len(pc), len(pb)), same_place >= 0.9 and same_index <= 0.05
      and len(pc) != len(pb) and {k for _x, _z, k in pc} != {k for _x, _z, k in pb}, (same_place, same_index))

# ------------------------------------------------------------------ C. the hook
print("--- C. hook: VIL1's loader, model(), the map gate")
MF.write_file(FILE, *sample(MF.points(BY["greek_minor_port_c"])))
lg = []
tac = T.Tactician(PF.DB, log=lg.append)
tac.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
tac.game_dir = GD
s = V.state(tac)
s["vil2d"] = {"type": "settlement_unfortified", "main": "level1_rom_Barbarian"}   # battle 1: the main building is barbarian
s["vil2g_live"] = ([], GD)
pz = BY["greek_minor_port_c"].plaza
dfd = [(pz[0] + 10 * i, pz[1] + 5 * i) for i in range(4)]
att = [(pz[0] + 300 + 10 * i, pz[1]) for i in range(4)]
V._loader(s, KARTEN, dfd, att, None, None)
ld = s["load"]
check("C1 off: VIL1's loader takes greek_minor_port_c from the game's buildings, sure \"buildings\" (decisive: no VIL2f watch)",
      isinstance(ld, dict) and ld.get("model") is BY["greek_minor_port_c"] and ld.get("sure") == "buildings"
      and ld.get("vil2f") is None and "from the game's buildings" in ld.get("text", ""), ld)
m = V.model(tac, {"units": []}, s)
check("C2 off: model() returns the map and logs \"VIL1 map from the game: greek_minor_port_c (150 of 150 buildings matched\"",
      m is BY["greek_minor_port_c"] and any(x.startswith("VIL1 map from the game: greek_minor_port_c (150 of 150 buildings matched")
                                             for x in lg), lg)
g = MG.confirmed_model(tac, "LND1", None)
check("C3 off: the map gate confirms the map against the barbarian main building and says once that the buildings decide",
      g is BY["greek_minor_port_c"] and sum(1 for x in lg if x.startswith("VIL1 map gate: the map greek_minor_port_c from the "
                                                                          "game's buildings is a greek map")) == 1, lg)
ev = V.so1_evidence(tac, {"units": [{"id": "A1.1", "side": "A", "men": 10, "x": 0.0, "z": 0.0}]}, 5.0)
check("C4 off: the sally check (SO1) reads the map as sure from the game's buildings",
      ev == "VIL1 village map greek_minor_port_c minor_c from the game's buildings", ev)
os.remove(FILE)
tac2 = T.Tactician(PF.DB, log=[].append)
tac2.battle = dict(tac.battle)
s2 = V.state(tac2)
s2["vil2g_live"] = ([], GD)
V._loader(s2, KARTEN, dfd, att, None, None)
ld2 = s2["load"]
check("C5 no file (pack older than the fix): the loader picks as before (choose), never sure \"buildings\"",
      isinstance(ld2, dict) and ld2.get("sure") != "buildings" and "loader failed" not in ld2.get("text", "")
      and (ld2.get("mapfp") is None or "no twai_buildings_map.txt" in ld2.get("mapfp")), ld2)
shutil.rmtree(GD, ignore_errors=True)

print("RESULT mapfp_1415 (%s): %s" % (MODE, "OK" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
sys.exit(len(fails))
