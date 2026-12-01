"""test_twai_bruecke4f.py - trial run of the bridge twai_battle4f.lua against a mock of the game objects
(testtools/lua_mock_4f.lua). Finds Lua errors and wrong sequences, but no quirks of the engine.
Needs the Python package lupa (python -m pip install lupa); without lupa the test is skipped.
Start: python test_twai_bruecke4f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    print("SKIP lupa missing (python -m pip install lupa)")
    sys.exit(0)

TARGETS = ("time=%d\ntile=x|small\nai_role=%s\ngate=7,106.0,248.0,North gate\ngate=14,56.0,-232.0,South gate\n"
           "tower=11,166.0,248.0\ntower=15,76.0,-252.0\nwall=9,66.0,248.0,North gate\nblocked=32.1,114.6\nfree=74.0,74.0\nend\n")


def run(kind, role="defender", ticks=200, markers=()):
    d = tempfile.mkdtemp(prefix="twai_4f_")
    old = os.getcwd()
    os.chdir(d)
    try:
        for m in markers:
            open(m, "w").close()
        if kind == "siege":
            with open("twai_stadt_ziele.txt", "w") as f:
                f.write(TARGETS % (int(time.time()), role))
        lua = LuaRuntime()
        lua.execute(open(os.path.join(HERE, "testtools", "lua_mock_4f.lua")).read())
        lua.execute("MOCK.setup(...)", "naval" if kind == "naval" else "siege")
        lua.execute(open(os.path.join(MOD_CODE, "twai_battle4f.lua")).read())
        for i in range(ticks):
            lua.execute("MOCK.step()")
            if i == 20:
                with open("twai_orders.txt", "w") as f:
                    f.write("seq=%d\no=A1.1,move,0,0,run\nend\n" % int(time.time()))
        out = {}
        for n in os.listdir("."):
            with open(n, "r", encoding="utf-8", errors="replace") as f:
                out[n] = f.read()
        return out
    finally:
        os.chdir(old)
        shutil.rmtree(d, ignore_errors=True)


for f in ("twai_battle4f.lua", "twai_campaign3.lua"):
    src = open(os.path.join(MOD_CODE, f)).read()
    res = LuaRuntime().execute('local s = ...; local f, e = loadstring(s); return f and "ok" or e', src)
    check("Lua 5.1 compiles %s" % f, res == "ok", res)
check("campaign script registers 4f", 'BATTLE_SCRIPT = "twai/twai_battle4f.lua"' in open(os.path.join(MOD_CODE, "twai_campaign3.lua")).read())

for role in ("defender", "attacker"):
    o = run("siege", role)
    log = o.get("twai_log.txt", "")
    pl = o.get("twai_probe_log.txt", "")
    check("siege %s: no Lua errors" % role, "ERR" not in log, [l for l in log.splitlines() if "ERR" in l][:3])
    check("siege %s: role read" % role, "AI %s" % role in log)
    check("siege %s: buildings A and B read" % role, "b,A_North gate,item(7)" in pl and "b,B_South gate,item(14)" in pl)
    check("siege %s: order probe Block and Free" % role, "Siege probe Block" in log and "Siege probe Free" in log)
    check("siege %s: wall probe with course" % role, "Siege probe Wall" in log and "\nt," in pl)
    check("siege %s: everything released" % role, "Siege probe finished" in log)
    if role == "attacker":
        check("siege attacker: gate probe attack_building", "Siege probe Gate" in log)
    check("siege %s: order for the probe unit ignored, the tick goes on" % role, "seq " in log)

# Z18p: the naval probe runs only with twai_navalprobe_on.txt
o = run("naval")
log = o.get("twai_log.txt", "")
check("Naval without marker: no Lua errors", "ERR" not in log, [l for l in log.splitlines() if "ERR" in l][:3])
check("Naval without marker: no probe phases", "Naval probe phase" not in log and "Naval probe Z18p: off" in log)
o = run("naval", ticks=260, markers=("twai_navalprobe_on.txt",))
log, nl = o.get("twai_log.txt", ""), o.get("twai_naval_log.txt", "")
check("Naval: no Lua errors", "ERR" not in log, [l for l in log.splitlines() if "ERR" in l][:3])
check("Naval: Row Hard triggered", "Naval probe Row Hard" in log and " ok" in log)
check("Naval: phases A, B, C", all(("Naval probe phase %s" % p) in log for p in "ABC"))
check("Naval: T and P columns in the naval log", ",T" in nl and ",P" in nl, nl[-300:])
check("Naval: test ship released", "Naval probe finished" in log)
check("Naval: crash guard file empty at the end", o.get("twai_naval_trying.txt", "") == "")
check("Naval: no siege probe", "Siege probe" not in log)

o = run("land")
check("field battle without target file: no probe", "Siege probe" not in o.get("twai_log.txt", "") and "ERR" not in o.get("twai_log.txt", ""))

print("\nRESULT bruecke4f: %s (%d errors)" % ("OK" if not fails else "FAILED", len(fails)))
sys.exit(1 if fails else 0)
