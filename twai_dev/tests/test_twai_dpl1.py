"""test_twai_dpl1.py - DPL1: deployables probe of the battle bridge (twai_battle4f.lua, section "DPL1 deployables probe")
and its table tool twai_dev/tools/twai_dplprobe.py; the twai_campaign3.lua 3e date fix (29.11.).
The bridge part runs the mock testtools/lua_test_dpl1.lua with texlua, lupa or a lua51.dll through ctypes (TWAI_LUA_DLL,
else known places), else SKIP. Start: python twai_dev\\tests\\test_twai_dpl1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import ctypes
import io
import os
import re
import shutil
import subprocess
import tempfile

import twai_dplprobe as DP
import twai_exec as X
import twai_paths as P

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- 1. sources
print("--- 1. sources: bridge header, hook, getters only, campaign3 date")
lua = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8", errors="replace").read()
c3 = open(os.path.join(MOD_CODE, "twai_campaign3.lua"), encoding="utf-8", errors="replace").read()
check("battle4f: header entry DPL1 2026-11-30 (GAL2 01.12. may stand above it), load line has 2026-11-30 DPL1, "
      "twai_diag load pattern matches",
      any(l.startswith("-- DPL1 2026-11-30 (owner go)") for l in lua.splitlines()[:12]) and "2026-11-30 DPL1:" in lua
      and re.search(r"twai_battle4[a-z]?\.lua loaded", lua) is not None)
tick_fn = lua[lua.index("function twai_bridge_tick()"):]
check("hook: twai_dpl_tick in pcall at the end of the bridge tick, after the state, the orders and the engine tick",
      "local okd, errd = pcall(twai_dpl_tick)" in tick_fn
      and tick_fn.index("pcall(twai_dpl_tick)") > tick_fn.index("pcall(twai_engine_tick)") > tick_fn.index("read_orders()"))
kinds = [l for l in lua.splitlines() if l.startswith("local NEW_KINDS")]
check("no new phase callback (still Deployment, Deployed, VictoryCountdown, Complete), no new cap kind",
      lua.count("\t\tbm:register_phase_change_callback(\"") == 4 and kinds and "dpl" not in kinds[0])
sec = lua[lua.index("-- ---------------------------------------------------------------- DPL1 deployables probe"):
          lua.index("function twai_bridge_tick()")]
getters = re.search(r"dpl\.GETTERS = \{(.*?)\}", sec, re.S).group(1)
unsafe = [w for w in ("destroy", "hide", "show", "change_", "kill", "teleport") if '"' + w in getters]
check("probe calls getters only (no destroy, hide, show, change_*), its log texts carry no ERR and no 'order '",
      not unsafe and not re.search(r'"[^"\n]*(ERR|order )[^"\n]*"', sec.replace('"ERR dpl', '')), unsafe)
check("campaign3: version 3e dated 2026-11-29 in the header and the load line, no 2026-11-30 left",
      "-- Version 3e (2026-11-29, GT1 and PACK2c)" in c3 and "version 3e 2026-11-29: GT1" in c3 and "2026-11-30" not in c3)

# ---------------------------------------------------------------- 2. the bridge in the mock
print("--- 2. bridge twai_battle4f.lua in the mock: dumps, guard, off, no phase, list functions")
LUA_DLLS = [os.environ.get("TWAI_LUA_DLL") or "", r"C:\Program Files\obs-studio\bin\64bit\lua51.dll"]
CASES = ("ok", "guard", "dumpguard", "off", "nophase", "fn")


def texlua(work, case):
    r = subprocess.run(["texlua", "testtools/lua_test_dpl1.lua", case], cwd=work, capture_output=True, text=True, timeout=60)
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
        L.execute(open("testtools/lua_test_dpl1.lua", encoding="utf-8").read())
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
                   b' end _pyprint(table.concat(t, " ")) end\n' + open("testtools/lua_test_dpl1.lua", "rb").read())
            if d.luaL_loadbuffer(L, src, len(src), b"@lua_test_dpl1.lua") or d.lua_pcall(L, 0, 0, 0):
                buf.append("ERROR " + (d.lua_tolstring(L, -1, None) or b"?").decode("utf-8", "replace"))
        finally:
            d.lua_close(L)
            os.chdir(old)
        return "\n".join(buf) + "\n"
    return run


def run_cases(runner):
    work = tempfile.mkdtemp(prefix="twai_dpl1_lua_")
    out, logs = {}, {}
    try:
        shutil.copytree(os.path.join(HERE, "testtools"), os.path.join(work, "testtools"))
        shutil.copy(os.path.join(MOD_CODE, "twai_battle4f.lua"), work)
        for case in CASES:
            out[case] = runner(work, case)
            lp = os.path.join(work, "twai_log.txt")
            logs[case] = open(lp, encoding="utf-8", errors="replace").read() if os.path.exists(lp) else ""
            if case == "ok":
                sp = os.path.join(work, "twai_state.txt")
                logs["state"] = open(sp, encoding="utf-8").read() if os.path.exists(sp) else ""
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out, logs


runner, label = None, ""
if shutil.which("texlua"):
    runner, label = texlua, "texlua (5.3)"
else:
    try:
        import lupa.lua51  # noqa
        runner, label = lupa51, "lupa Lua 5.1"
    except ImportError:
        dll = next((p for p in LUA_DLLS if p and os.path.exists(p)), None)
        if dll:
            runner, label = luadll(dll), "lua51.dll (ctypes)"

OKLOG = ""
if runner is None:
    print("SKIP  no Lua (texlua, lupa or a lua51.dll in TWAI_LUA_DLL): the bridge mock did not run")
else:
    out, logs = run_cases(runner)
    OKLOG = logs.get("ok", "")
    o = out["ok"]
    dl = [l for l in o.splitlines() if l.startswith("LOG ") and "DPL1" in l]
    items = [l for l in dl if " DPL1 start i=" in l]
    plus = [l for l in dl if " DPL1 plus10s i=" in l]
    check("%s ok: the file loads and runs, no ERR line, baseline count=120 at tick 1 in the deployment" % label,
          "ERROR" not in o and not any("ERR" in l for l in o.splitlines() if l.startswith("LOG "))
          and any("DPL1 baseline count=120 tick=1 phase=deploy" in l for l in dl), o[-800:])
    check("ok: battle start dump lists all 123 items (120 map pieces, stakes, spike trap, barricade), one line each, "
          "count line with like=3",
          len(items) == 123 and any("DPL1 start count=123 listed=123 like=3 tick=4 phase=battle ai_alliance=2 "
                                    "player_alliance=1" in l for l in dl), (len(items), [l for l in dl if "count=" in l]))
    stakes = next((l for l in items if "name=deployable_stakes" in l), "")
    check("ok: the stakes line carries position x/z/y, central position, owner 1, health, destroyed false, like=1",
          "position=-380.0/120.0/2.5" in stakes and "central_position=-380.0/120.0/2.5" in stakes
          and "alliance_owner_id=1" in stakes and "health=1" in stakes and "is_destroyed=false" in stakes
          and stakes.endswith("like=1"), stakes)
    i5 = next((l for l in items if " i=5 " in l), "")
    i7 = next((l for l in items if " i=7 " in l), "")
    check("ok: a raising getter gives health=fail and the loop goes on; an item without the getter gives name=fail",
          "health=fail" in i5 and "name=fail" in i7 and any(" i=6 " in l for l in items), (i5, i7))
    trap = next((l for l in plus if "name=deployable_spiketrap" in l), "")
    check("ok: plus10s dump 10 ticks later lists all 123 again, the used spike trap reads health=0 is_destroyed=true",
          len(plus) == 123 and "health=0" in trap and "is_destroyed=true" in trap
          and any("DPL1 plus10s count=123 listed=123 like=3 tick=14" in l for l in dl), (len(plus), trap))
    check("ok: getter line names the present getters in order and the absent ones",
          any("DPL1 getters on item 1: name position central_position alliance_owner_id health is_destroyed capacity "
              "| absent: key type building_type" in l for l in dl), [l for l in dl if "getters" in l])
    check("ok: functions line: no deployable list on the battle, alliance, army or unitcontroller (as the game DLL)",
          any("DPL1 functions bm: - | buildings: count item | alliance: - | army: - | unitcontroller: -" in l for l in dl),
          [l for l in dl if "functions" in l])
    st = [int(x) for x in re.search(r"STATE ([\d,]+)", o).group(1).split(",")] if "STATE " in o else []
    check("ok: the state is written every tick (1..15), the move order of the start tick reached its unit, cap unchanged",
          st == list(range(1, 16)) and "MOVED true" in o
          and "CAP cap=shot,zone,fire,skirmish,guard,planner,teleport,withdraw,rout,melee,drop,end\n" in o, (st, o[-300:]))
    check("ok: the first getter call ran under its marker (capacity saw 'getter capacity'), marker empty at the end, no bad",
          "MARK [getter capacity]" in o and "TRY []" in o and "BAD [-]" in o, o[-300:])
    g = out["guard"]
    gl = [l for l in g.splitlines() if l.startswith("LOG ") and " DPL1 start i=" in l]
    check("guard: a marker left over goes to twai_dplprobe_bad.txt, that getter is skipped, the rest is listed",
          "BAD [getter health\n]" in g and "the last battle stopped during 'getter health'" in g
          and "| skipped: health" in g and len(gl) == 123 and not any("health=" in l for l in gl) and "TRY []" in g,
          g[-600:])
    d = out["dumpguard"]
    check("dumpguard: a stop inside the item loop switches the probe off, the bridge runs on",
          "deployables probe off (the item loop stopped the bridge: dump start)" in d
          and " DPL1 start i=" not in d and "MOVED true" in d, d[-400:])
    f = out["off"]
    check("off: twai_dplprobe_off.txt switches the probe off, no DPL1 dump or baseline line",
          "deployables probe off (twai_dplprobe_off.txt)" in f and "DPL1 baseline" not in f
          and " DPL1 start" not in f and "MOVED true" in f, f[-400:])
    n = out["nophase"]
    check("nophase: without phase events the start dump runs at tick 1 (start_nophase), plus10s at tick 11",
          "DPL1 start_nophase count=120 listed=120 like=0 tick=1 phase=?" in n and "DPL1 plus10s count=123" in n
          and "tick=11" in n, [l for l in n.splitlines() if "count=" in l])
    fn = out["fn"]
    check("fn: a found list function is called once under the guard and its items are logged",
          "DPL1 functions bm: deployables |" in fn and "DPL1 call bm:deployables() -> " in fn and " count=2" in fn
          and "DPL1 call bm:deployables i=2 str=" in fn and "position=20.0/5.0/nil" in fn,
          [l for l in fn.splitlines() if "call" in l or "functions" in l])
    stp = X.parse_state(logs.get("state", ""))
    check("ok: parse_state reads the mock state of the last tick (units, phase, caps), the probe adds nothing to it",
          stp and len(stp.get("units") or []) == 11 and "drop" in (stp.get("caps") or ()) and "DPL1" not in logs["state"],
          (stp or {}).get("caps"))

# ---------------------------------------------------------------- 3. the table tool
print("--- 3. twai_dplprobe.py")
SYN = """12:00:00 [battle4f] twai_battle4f.lua loaded (version 2026-11-30 DPL1: x)
12:00:01 [battle4f] DPL1: deployables probe on (count now, every building at the battle start and 10 s later)
12:00:01 [battle4f] DPL1 baseline count=2 tick=1 phase=deploy
12:00:09 [battle4f] DPL1 start i=1 str=battle.building_01 name=farm_house position=1.0/2.0/0.0 alliance_owner_id=-1 health=1 is_destroyed=false
12:00:09 [battle4f] DPL1 start i=2 str=battle.building_02 name=fence position=5.0/6.0/0.0 alliance_owner_id=-1 health=1 is_destroyed=false
12:00:09 [battle4f] DPL1 start i=3 str=battle.building_03 name=siege_barricade_stakes position=-50.5/80.0/3.0 alliance_owner_id=1 health=1 is_destroyed=false like=1
12:00:09 [battle4f] DPL1 start count=3 listed=3 like=1 tick=9 phase=battle ai_alliance=2 player_alliance=1 ms=3
12:00:09 [battle4f] DPL1 start like: siege_barricade_stakesx1
12:00:19 [battle4f] DPL1 plus10s i=3 str=battle.building_03 name=siege_barricade_stakes position=-50.5/80.0/3.0 alliance_owner_id=1 health=0.4 is_destroyed=false like=1
12:00:19 [battle4f] DPL1 plus10s count=3 listed=1 like=1 tick=19 phase=battle ai_alliance=2 player_alliance=1 ms=1
12:00:20 [battle4f] Timing 30 ticks (ms): roster=3.0
13:00:00 [battle4f] twai_battle4f.lua loaded (version 2026-11-30 DPL1: x)
13:00:01 [battle4f] Timing 30 ticks (ms): roster=3.0
"""
bs = DP.parse_lines(SYN.splitlines(True))
b = bs[0] if bs else {}
check("parser: one battle kept (the second has no DPL1 line), baseline 2, counts start and plus10s, other lines ignored",
      len(bs) == 1 and b["baseline"]["count"] == "2" and set(b["counts"]) == {"start", "plus10s"}
      and len(b["items"]["start"]) == 3 and b["items"]["start"][2]["x"] == -50.5 and b["items"]["start"][2]["owner"] == "1",
      [(x["n"], x["baseline"], list(x["counts"])) for x in bs])
ch = DP.changed(b["items"]["start"], b["items"]["plus10s"]) if bs else []
rep = "\n".join(DP.report(bs))
check("parser: report shows the like item, the item above the baseline and the health change start -> plus10s",
      len(ch) == 1 and ch[0][1]["health"] == 0.4 and "deployable-like items: 2" in rep
      and "appeared during the deployment): 2" in rep and "changed between start and plus10s: 1" in rep
      and "siege_barricade_stakes" in rep, rep)
tmp = tempfile.mkdtemp(prefix="twai_dpl1_csv_")
try:
    lp, cp = os.path.join(tmp, "twai_log.txt"), os.path.join(tmp, "dpl.csv")
    open(lp, "w", encoding="utf-8").write(OKLOG or SYN)
    with contextlib.redirect_stdout(io.StringIO()):
        rc = DP.main(["twai_dplprobe.py", tmp, "--csv", cp])
    rows = open(cp, encoding="utf-8").read().splitlines()
    want = 1 + (246 if OKLOG else 4)
    check("parser: main on a folder writes the csv (header + every item of every dump) and exits 0",
          rc == 0 and len(rows) == want and rows[0].startswith("battle,label,i,name,x,z"), (rc, len(rows), want))
    if OKLOG:
        ob = DP.parse_lines(OKLOG.splitlines(True))
        orep = "\n".join(DP.report(ob))
        check("parser on the mock log: 3 like items per dump, 3 new items above the baseline 120, the trap changed",
              len(ob) == 1 and "deployable-like items: 6" in orep and "appeared during the deployment): 6" in orep
              and "changed between start and plus10s: 1" in orep and "deployable_spiketrap" in orep, orep[:1500])
finally:
    shutil.rmtree(tmp, ignore_errors=True)
diag_errs = re.findall(r".*ERR.*", OKLOG or SYN)
check("twai_diag would list no DPL1 line as a Lua error (pattern .*ERR.*) and none as a refused order ('order ')",
      not [e for e in diag_errs if "DPL1" in e] and not [l for l in (OKLOG or SYN).splitlines()
                                                         if "DPL1" in l and "order " in l], diag_errs[:3])

print("RESULT: %s (%d)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
