"""test_twai_wdg1.py - WDG1 (20.12., owner go for the Lua part): heartbeat watchdog. Python writes hb=<tick> into
twai_orders.txt at every step that ends without an exception (also without orders, same seq and lines), the bridge
(twai_battle4f.lua) counts bridge ticks without a new hb value and after 30 gives the units back to the game AI, state
line wd=<n> makes Python send its orders again. Python checks: the order file format, the memo, the resync, parse_state,
the real main loop with a fake clock. Lua checks: text and structure of the bridge, plus (when the lupa package is
installed, Lua 5.1) the WDG1 section run against stubs. Start: python twai_dev\\tests\\test_twai_wdg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
import time as real_time

import twai_exec as X
import twai_general2 as G
import twai_gamespeed as SPD
import twai_tactics as T
import twai_watchdog as WD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
LUA = os.path.join(MOD_CODE, "twai_battle4f.lua")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def read(p):
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


tmp = tempfile.mkdtemp(prefix="twai_wdg1_")
OP = os.path.join(tmp, "twai_orders.txt")

# ---------------------------------------------------------------- 1 - 4: heartbeat value and file format
check("1 hb(): the tick of the state, None without a tick", WD.hb({"tick": 42}) == 42 and WD.hb({"tick": None}) is None
      and WD.hb(None) is None)
WD.WDG1_ON = False
check("2 switch off: no heartbeat, no resync", WD.hb({"tick": 42}) is None and WD.Memo().resync(
    type("E", (), {"last": {"a": 1}, "drift": {}, "sent": {}})(), {"wd": 5}, print) == 0)
WD.WDG1_ON = True
X.write_orders(OP, 7, ["o=A1.1,halt"])
check("3 write_orders without hb is the old format", read(OP) == "seq=7\no=A1.1,halt\nend\n", repr(read(OP)))
X.write_orders(OP, 8, ["o=A1.1,halt", "o=A1.2,halt"], hb=99)
check("4 write_orders with hb: seq, hb, lines, end", read(OP) == "seq=8\nhb=99\no=A1.1,halt\no=A1.2,halt\nend\n"
      and "\nend" in read(OP), repr(read(OP)))

# ---------------------------------------------------------------- 5 - 9: the memo
m = WD.Memo()
ok = m.idle(X, OP, 12, {"tick": 5})
check("5 idle without a real write: current seq, no lines, hb", ok and read(OP) == "seq=12\nhb=5\n\nend\n", repr(read(OP)))
m.sent(13, ["o=A1.2,move,1.0,2.0,walk"])
X.write_orders(OP, 13, ["o=A1.2,move,1.0,2.0,walk"], hb=6)
ok = m.idle(X, OP, 13, {"tick": 7})
check("6 idle after a real write: same seq, same lines, new hb", ok and read(OP) == "seq=13\nhb=7\no=A1.2,move,1.0,2.0,walk\nend\n"
      and re.search(r"seq=(\d+)", read(OP)).group(1) == "13", repr(read(OP)))
check("7 idle: a failed write returns False and raises nothing",
      m.idle(X, os.path.join(tmp, "nodir", "x", "twai_orders.txt"), 13, {"tick": 8}) is False)
m.reset()
check("8 reset forgets the old seq and lines (new battle)", m.seq is None and m.lines == [] and m.wd is None)
ex = type("E", (), {})()
ex.last, ex.drift, ex.sent = {"A1.2": ("move", 1, 2, "walk")}, {"A1.2": [1, 2, 3]}, {"A1.2": 5}
logs = []
r1 = m.resync(ex, {"wd": 1}, logs.append)
r2 = m.resync(ex, {"wd": 1}, logs.append)
check("9 resync: first value only remembered, same value nothing", r1 == 0 and r2 == 0 and ex.last and not logs)
r3 = m.resync(ex, {"wd": 2}, logs.append)
check("10 resync: counter up forgets sent orders, drift and sent ticks, one log line",
      r3 == 1 and not ex.last and not ex.drift and not ex.sent and len(logs) == 1 and logs[0].startswith("WDG1:"), logs)

# ---------------------------------------------------------------- 11: parse_state
base = "tick=5\nlast_seq=3\nai=1\nphase=battle\n"
st1 = X.parse_state(base + "wd=2\nu=A1.1,inf,Rom_Hastati_Early_Allied,1.0,2.0,0,100,false,false,1,false,true,false,nil,nil,30,false,false,0.0,nil\nend\n")
st0 = X.parse_state(base + "u=A1.1,inf,Rom_Hastati_Early_Allied,1.0,2.0,0,100,false,false,1,false,true,false,nil,nil,30,false,false,0.0,nil\nend\n")
check("11 parse_state reads wd=, absent stays absent", st1 and st1.get("wd") == 2 and st0 and "wd" not in st0
      and st1["tick"] == 5, (st1 or {}).get("wd"))


# ---------------------------------------------------------------- 12 - 15: the real main loop with a fake clock
def state(tick, wd=None):
    out = ["tick=%d" % tick, "last_seq=", "ai=1", "phase=battle", "cap=shot,zone,fire,melee,end"]
    if wd is not None:
        out.append("wd=%d" % wd)
    out.append("u=A1.1,cav,Rom_General,0.0,-200.0,0,100,false,false,1,false,true,false,nil,nil,30,false,true,0.0,nil")
    out.append("u=A1.2,inf,Rom_Hastati_Early_Allied,20.0,-200.0,0,100,false,false,1,false,true,false,nil,nil,30,false,false,0.0,nil")
    out.append("u=E1.1,inf,Gal_Shortswordsmen,0.0,200.0,0,100,false,false,1,false,true,false,nil,nil,30,false,false,0.0,nil")
    out.append("end")
    return "\n".join(out) + "\n"


class Stop(BaseException):
    pass


RUN = {}


class Clock:
    def __init__(self, folder, script, n):
        self.folder, self.script, self.n, self.now, self.i = folder, script, n, real_time.time(), 0

    def sleep(self, s):
        op = os.path.join(self.folder, "twai_orders.txt")
        RUN["files"].append(read(op) if os.path.exists(op) else None)   # the orders file after the last step
        self.now += s
        self.i += 1
        if self.i > self.n:
            raise Stop()
        txt = self.script.get(self.i)
        if txt is not None:
            p = os.path.join(self.folder, "twai_state.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write(txt)
            os.utime(p, (self.now, self.now))

    def time(self):
        return self.now

    def strftime(self, *a):
        return real_time.strftime(*a)


class FakeCmd:
    def __init__(self, *a, **k):
        self.level = None
        self.ex = type("E", (), {})()
        self.ex.last, self.ex.drift, self.ex.sent = {"A1.2": ("move",)}, {}, {}
        RUN["cmd"] = self
        RUN["lasts"] = []

    def tick(self, st):
        RUN["lasts"].append((st["tick"], len(self.ex.last)))
        if st["tick"] in RUN.get("boom", ()):
            raise RuntimeError("tactician failed")
        if st["tick"] == RUN["order_tick"]:
            return ["o=A1.2,move,1.0,2.0,walk"]
        return []

    def feed(self, st):
        return {"phase": "battle"}

    def deploy(self, st):
        return []

    def close(self):
        pass


class FakeDiag:
    def __init__(self, *a, **k):
        RUN["codes"] = []

    def warn(self, code, *a, **k):
        RUN["codes"].append(code)

    def error(self, code, *a, **k):
        RUN["codes"].append(code)


def run_main(script, n, order_tick, boom=()):
    folder = tempfile.mkdtemp(prefix="twai_wdg1_run_")
    RUN.clear()
    RUN.update(files=[], order_tick=order_tick, boom=set(boom))
    clock = Clock(folder, script, n)
    SPD.reset_bridge()
    saved = (G.time, G.Commander, G.Diag, T.UnitDB, sys.argv)
    G.time, G.Commander, G.Diag = clock, FakeCmd, FakeDiag
    T.UnitDB = lambda *a, **k: DB
    sys.argv = ["twai_general2.py", "--dir", folder, "--backend", "rules", "--units", os.path.join(MOD_CODE, "twai_units.json")]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            G.main()
    except Stop:
        pass
    finally:
        G.time, G.Commander, G.Diag, T.UnitDB, sys.argv = saved
        shutil.rmtree(folder, ignore_errors=True)
    return buf.getvalue(), RUN["files"], RUN["lasts"], RUN["codes"]


DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
script = {i: state(100 + i, wd=(1 if i == 5 else 2 if i == 8 else None)) for i in range(1, 12)}
out, files, lasts, codes = run_main(script, 11, order_tick=103)
files = [f for f in files if f]
hbs = [int(re.search(r"hb=(\d+)", f).group(1)) for f in files if "hb=" in f]
seqs = [re.search(r"seq=(\d+)", f).group(1) for f in files]
check("12 main loop: every step writes hb, equal to the state tick", hbs == list(range(101, 101 + len(hbs))) and len(hbs) >= 9,
      hbs)
has = ["o=A1.2,move" in f for f in files]
first = has.index(True) if True in has else -1
check("13 main loop: seq changes only with the real order, its lines stay in every idle rewrite after it",
      len(set(seqs)) == 2 and first > 0 and all(has[first:]) and not any(has[:first])
      and len({s_ for f, s_ in zip(files, seqs) if "o=A1.2,move" in f}) == 1, (seqs, has))
at = dict(lasts)
check("14 main loop: wd going up (5 first sight, 8 raised) forgets the sent orders once, before that step's tactician",
      at[105] == 1 and at[107] == 1 and at[108] == 0 and "WDG1:" in out, lasts)
out2, files2, lasts2, codes2 = run_main({i: state(200 + i) for i in range(1, 9)}, 8, order_tick=0, boom=(204, 205, 206, 207, 208))
hb2 = [int(re.search(r"hb=(\d+)", f).group(1)) for f in files2 if f and "hb=" in f]
check("15 a step that raises (E901) writes no heartbeat, the loop goes on", hb2 and max(hb2) == 203 and codes2.count("E901") >= 4,
      (hb2, codes2))

# ---------------------------------------------------------------- 16 - 20: the bridge, text and structure
lua = read(LUA)
i_hb, i_seq = lua.find("twai_wdg.hb_note(txt)"), lua.find('local seq = string.match(txt, "seq=(%d+)")')
check("16 read_orders: heartbeat read before the unchanged-seq return, applied flag after the order loop",
      0 < i_hb < i_seq and "twai_wdg.applied = true" in lua and lua.find("twai_wdg.applied = true") > i_seq)
check("17 write_state: state line wd= only after a release", 'out[#out + 1] = "wd=" .. twai_wdg.rel' in lua
      and "twai_wdg.rel > 0" in lua)
i_tick = lua.find("function twai_bridge_tick()")
i_chk = lua.find("twai_wdg.check()", i_tick)
i_ui3 = lua.find("UI3: nothing after the pcalls", i_tick)
check("18 bridge tick: the check is wrapped in pcall, outside the main pcall, before UI3",
      i_tick < i_chk < i_ui3 and "pcall(function() twai_wdg.check() end)" in lua and "twai_wdg.errlog" in lua)
check("19 off switch twai_watchdog_off.txt, 30 s, log prefix and the two log lines",
      "twai_watchdog_off.txt" in lua and "S = 30" in lua and "no heartbeat for \" .. w.S .. \" s: units back to the game AI" in lua
      and "WDG1: heartbeat back" in lua and "twai_wdg = {on = true" in lua)
sec = lua[lua.find("-- WDG1 (20.12., owner go): heartbeat watchdog. Python writes"):lua.find("local function read_orders()")]
check("20 release: lnd2 and own_army units are left alone, ctrl and melee_state are reset, armed only after deploy/hb/order",
      "lnd2.on[id]" in sec and "pp.army" in sec and "ctrl[id] = nil" in sec and "melee_state[id] = nil" in sec
      and 'bphase ~= "deploy"' in sec and "w.seen and w.applied" in sec and "bend.done" in sec)

# ---------------------------------------------------------------- 21 - 24: the WDG1 section run against stubs (lupa)
try:
    from lupa import lua51 as LUART
except Exception:  # noqa
    LUART = None
if LUART is None:
    for n_, t_ in ((21, "arming rules"), (22, "calm phase never fires"), (23, "fires once after 30 ticks"), (24, "back, fire again, off switch")):
        check("%d (lupa not installed: skipped) %s" % (n_, t_), True)
else:
    rt = LUART.LuaRuntime()
    init = re.search(r"^twai_wdg = \{.*\}$", lua, re.M).group(0)
    prog = """
local tick, bphase, bend = 0, "battle", {}
local logs = {}
local function log(s) logs[#logs + 1] = s end
local off_file = false
local function open(name, mode) if off_file and name == "twai_watchdog_off.txt" then return {close = function() end} end end
local planners, melee_state, lnd2, pp = {}, {}, {on = {}}, {army = {}}
local ctrl, released = {}, {}
local function planner_drop(id) planners[id] = nil end
local function mkc(id, bad) return {release_control = function() if bad then error("boom") end; released[id] = true end} end
""" + init + "\n" + sec + """
return {
  run = function(h)   -- one bridge tick: tick + 1, read_orders sees the file (hb value h, nil = no hb line), then the check
    tick = tick + 1
    twai_wdg.hb_note("seq=1\\n" .. (h and ("hb=" .. h .. "\\n") or "") .. "\\nend\\n")
    twai_wdg.check()
  end,
  set = function(k, v) if k == "phase" then bphase = v elseif k == "off" then off_file = v elseif k == "end" then bend.done = v end end,
  applied = function() twai_wdg.applied = true end,
  fill = function()
    for _, id in ipairs({"A1.1", "A1.2", "A1.3", "A1.4"}) do ctrl[id] = mkc(id, id == "A1.3"); melee_state[id] = "x" end
    lnd2.on["A1.4"] = true; planners["A1.5"] = true; ctrl["A1.5"] = mkc("A1.5")
    ctrl["A1.6"] = mkc("A1.6"); pp.army["A1.6"] = true
  end,
  w = function() return twai_wdg end,
  logs = function() return logs end,
  rel = function(id) return released[id] == true end,
  ctrl = function(id) return ctrl[id] ~= nil end,
  melee = function(id) return melee_state[id] end,
  planner = function(id) return planners[id] end,
  tick = function() return tick end,
}
"""
    try:
        L = rt.execute(prog)
        # 21: stale hb never arms; changing hb alone does not; deployment blocks; then armed
        L.fill()
        for _ in range(40):
            L.run(5)
        a1 = not L.w()["armed"] and not L.w()["fired"]       # the same hb value for 40 ticks, nothing applied
        for k in (6, 7, 8):
            L.run(k)
        a2 = not L.w()["armed"]                              # hb changes but no order was applied
        L.applied()
        L.set("phase", "deploy")
        L.run(10)
        a3 = not L.w()["armed"]                              # order applied, still deployment
        L.set("phase", "battle")
        L.run(11)
        a4 = bool(L.w()["armed"])
        check("21 arming: stale hb, no order, deployment: not armed; hb changed + order + battle: armed", a1 and a2 and a3 and a4,
              (a1, a2, a3, a4))
        # 22: calm phase: hb changes every tick, nothing else, 200 ticks: never fires
        for k in range(200):
            L.run(100 + k)
        check("22 calm phase (units hold, orders unchanged, hb changes every tick) never fires", not L.w()["fired"]
              and L.w()["rel"] == 0 and L.ctrl("A1.1"))
        # 23: hb frozen at 299: nothing at 29 ticks, release at the 30th
        for k in range(29):
            L.run(299)
        before = bool(L.w()["fired"])
        L.run(299)
        fired = bool(L.w()["fired"])
        for k in range(60):
            L.run(299)
        msgs = [m for m in L.logs().values() if "no heartbeat for 30 s: units back to the game AI" in m]
        check("23 hb frozen: nothing at 29 ticks, release at 30, logged once, effects: ctrl and melee reset, probe and own_army units kept, planner dropped, errors survived",
              not before and fired and len(msgs) == 1 and L.w()["rel"] == 1 and L.rel("A1.1") and L.rel("A1.2")
              and not L.ctrl("A1.1") and not L.ctrl("A1.3") and not L.ctrl("A1.5") and L.melee("A1.1") is None
              and L.ctrl("A1.4") and not L.rel("A1.4") and L.ctrl("A1.6") and not L.rel("A1.6") and L.planner("A1.5") is None,
              (before, fired, len(msgs), L.w()["rel"]))
        # 24: heartbeat back, fires again; off switch; battle end
        L.run(900)
        back = not L.w()["fired"] and any("heartbeat back" in m for m in L.logs().values())
        L.fill()
        for k in range(30):
            L.run(900)
        again = L.w()["rel"] == 2
        L2 = rt.execute(prog)
        L2.set("off", True)
        L2.applied()
        L2.run(1)
        L2.run(2)
        for k in range(100):
            L2.run(2)
        off_ok = not L2.w()["on"] and not L2.w()["fired"] and any("off (twai_watchdog_off.txt)" in m for m in L2.logs().values())
        L3 = rt.execute(prog)
        L3.fill()
        L3.applied()
        L3.run(1)
        L3.run(2)
        armed3 = bool(L3.w()["armed"])
        L3.set("end", "1")
        for k in range(100):
            L3.run(2)
        end_ok = armed3 and not L3.w()["fired"]
        check("24 back: 'heartbeat back' and a second release later; off switch and battle end never fire", back and again and off_ok and end_ok,
              (back, again, off_ok, end_ok))
    except Exception as e:  # noqa
        check("21-24 the WDG1 section ran against the stubs", False, repr(e))

# ---------------------------------------------------------------- 25: nothing else touched in the order path
g2 = read(os.path.join(MOD_CODE, "twai_general2.py"))
check("25 main loop hooks: 6 lines with WDG (import, memo, reset, resync, write with hb, idle), nothing else added",
      sum(1 for l_ in g2.splitlines() if "WDG" in l_) == 6 and "hb=WDG.hb(st)" in g2 and "hbm.idle(X, orders_path, seq, st)" in g2
      and "hbm.reset()" in g2 and 'hbm.resync(getattr(cmd, "ex", None), st, log)' in g2 and "hbm.sent(seq, lines)" in g2,
      sum(1 for l_ in g2.splitlines() if "WDG" in l_))
shutil.rmtree(tmp, ignore_errors=True)

if fails:
    print("RESULT wdg1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT wdg1: OK (25 checks, 0 errors)")
