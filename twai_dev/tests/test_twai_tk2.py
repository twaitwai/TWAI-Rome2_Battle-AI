"""test_twai_tk2.py - TK2 (21.12., owner go for the Lua part): two-step takeover in the bridge (twai_battle4f.lua).
Why: when TWAI takes a unit back from the game AI and gives it a direct order in the same tick, the plan of the game AI can
still hold the unit and the game crashes when that plan ends (owner game test 21.12.). Now an order for a unit the bridge
does not control yet takes control at once, but the order waits 2 bridge ticks (a newer order replaces it, a release or a
dead unit drops it, sub-orders wait with it), units already controlled act at once, the deployment is not delayed.
Checks 1 to 9: text and structure of the bridge (always). Checks 10 to 22: the real exec function and the TK2 section run
against stubs (needs the lupa package, Lua 5.1; without it these checks are reported as skipped and pass).
Start: python twai_dev\\tests\\test_twai_tk2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import re

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
LUA = os.path.join(MOD_CODE, "twai_battle4f.lua")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


with open(LUA, "r", encoding="utf-8", errors="replace", newline="") as fh:
    lua = fh.read().replace("\r\n", "\n")

A = "-- TK2 (21.12., owner go; game test 21.12., game crash in the game AI)"
B = "-- WDG1 (20.12., owner go): heartbeat watchdog. Python writes"
sec = lua[lua.find(A):lua.find(B)]
i_exec = lua.find("local function exec(f)")
exec_txt = lua[i_exec:lua.find(A)]

# ---------------------------------------------------------------- 1 - 9: text and structure
check("1 global state table twai_tk2 (200 locals limit), N = 2, default on, no new top-level local in the TK2 section",
      "twai_tk2 = {on = true, N = 2, held = {}" in lua and len(sec) > 500
      and not [l_ for l_ in sec.splitlines() if l_.startswith("local ")])
check("2 off switch twai_takeover_off.txt, read in pcall, both log lines with the TK2: prefix",
      'open("twai_takeover_off.txt", "r")' in sec and "TK2: two-step takeover on" in sec and "TK2: off (twai_takeover_off.txt)" in sec
      and "pcall(function() local r = open(\"twai_takeover_off.txt\"" in sec)
i_rel = exec_txt.find('if cmd == "release" then')
i_hook = exec_txt.find("pcall(twai_tk2.hold, id, cmd, f, fresh)")
i_get = exec_txt.find("local uc = get_ctrl(id)")
check("3 exec: the hold sits after the release branch and before get_ctrl, wrapped in pcall (an error lets the order go out at once)",
      0 < i_rel < i_hook < i_get and "if okh and held_res then return held_res end" in exec_txt
      and "TK2: hold failed" in exec_txt)
check("4 exec: a release drops the held orders of the unit before the controller is released",
      exec_txt.find("twai_tk2.drop, id, \"release\"") > i_rel and exec_txt.find("twai_tk2.drop, id, \"release\"") < exec_txt.find("release_control()"))
i_main = lua.find("function twai_bridge_tick()")
i_ord = lua.find("read_orders()", i_main)
i_fl = lua.find("pcall(twai_tk2.flush)", i_main)
i_ui3 = lua.find("UI3: nothing after the pcalls", i_main)
check("5 bridge tick: flush after read_orders, in its own pcall, before the UI3 end, error logged once",
      i_main < i_ord < i_fl < i_ui3 and "TK2: flush failed" in lua and "twai_tk2.errlog" in lua)
i_ro = lua.find("local function read_orders()")
ro = lua[i_ro:lua.find("-- Naval probe (new 2026-11-05)")]
check("6 acknowledgement: read_orders sets last_seq before the order loop; a held order returns \"ok\" (counts as received, no problem line)",
      ro.find("last_seq = seq") < ro.find("pcall(exec, f)") and 'return "ok"' in sec[sec.find("twai_tk2.hold = "):sec.find("twai_tk2.flush = ")]
      and 'res ~= "ok"' in ro)
check("7 a failure at the flush is logged like one in read_orders ('order <body>: <result>', twai_diag counts those as problems)",
      'log("order " .. table.concat(e.f, ",") .. ": " .. tostring(res) .. " (TK2, after the hold)")' in sec
      and 'log("order " .. body .. ": " .. tostring(res))' in ro)
check("8 deployment is not delayed (bphase deploy), only the controllable A units are held, defend (planner hand-over) is not delayed, "
      "a unit leaving the planner is held (fresh flag from exec, before planner_drop)",
      'bphase == "deploy" then return nil' in sec and 'string.sub(id, 1, 1) ~= "A"' in sec and 'if cmd == "defend" then return nil end' in sec
      and exec_txt.find("local fresh = planners[id]") < exec_txt.find("planner_drop(id) end") and "ctrl[id] and not fresh" in sec)
check("9 version line and header mention TK2, Rome II / Attila twin has the same section",
      "2026-12-21 TK2: two-step takeover" in lua and lua.startswith("-- TK2 2026-12-21"))

# ---------------------------------------------------------------- 10 - 22: the real exec and the TK2 section against stubs
try:
    from lupa import lua51 as LUART
except Exception:  # noqa
    LUART = None
NAMES = ["a unit not controlled: take control now, order waits 2 ticks, issued at tick 3",
         "a controlled unit acts at once",
         "a newer order replaces the held one, the due tick stays",
         "a stream of unchanged resends does not postpone the order",
         "release drops the held orders and frees the unit",
         "a dead unit drops its held orders",
         "sub-orders wait with the unit (ability kept in order, melee: last value only)",
         "deployment: no delay",
         "off file: no delay, one log line",
         "controller lost (released elsewhere): held orders dropped",
         "unknown unit and enemy unit: answered at once, nothing held",
         "a failing order at the flush is logged, the others go out; an error in hold lets the order go out at once",
         "two units taken in different ticks leave in different ticks, then act at once",
         "a unit leaving the game AI planner with a move is held like a fresh takeover; defend is not delayed"]
if LUART is None:
    for n_, t_ in enumerate(NAMES, 10):
        check("%d (lupa not installed: skipped) %s" % (n_, t_), True)
else:
    init = re.search(r"^twai_tk2 = \{.*\}$", lua, re.M).group(0)
    prog = """
local tick, bphase = 0, "battle"
local logs, issued, taken = {}, {}, {}
local function log(s) logs[#logs + 1] = s end
local off_file = false
local function open(name, mode) if off_file and name == "twai_takeover_off.txt" then return {close = function() end} end end
local roster, ctrl, men, melee_state = {}, {}, {}, {}
local record, probe_busy, planners, PLANNER_OUT = false, {}, {}, {move = true, attack = true}
local get_ctrl
local lnd2 = {on = {}, watch = false, hold = function() return "ok" end}
local fail_move = false
local function planner_drop(id) planners[id] = nil; get_ctrl(id) end
local function planner_retake() end
local function find(id) if not roster[id] then return nil end return {}, {id = id} end
local function safe_call(u, m) if m == "number_of_men_alive" then return men[u.id] end end
function get_ctrl(id)
	if ctrl[id] then return ctrl[id] end
	if string.sub(id, 1, 1) ~= "A" or not roster[id] then return nil end
	taken[#taken + 1] = tick .. ":" .. id
	ctrl[id] = {release_control = function() ctrl[id] = nil end}
	return ctrl[id]
end
battle_vector = {new = function() return {set = function() end} end}
local function do_move(id, uc, v, run) if fail_move and id == "A1.3" then error("boom") end issued[#issued + 1] = tick .. ":" .. id .. ":move" end
local function do_attack(uc, t) issued[#issued + 1] = tick .. ":attack" return true end
local function set_melee(id, uc, on) issued[#issued + 1] = tick .. ":" .. id .. ":melee" .. tostring(on) end
local function newcall(kind, id, name, fn) fn(); return "ok" end
""" + init + "\n" + exec_txt + sec + """
local function ords(s) local r = {} for line in string.gmatch(s, "[^;]+") do local f = {} for p in string.gmatch(line, "[^,]+") do f[#f + 1] = p end r[#r + 1] = f end return r end
return {
	step = function(s)   -- one bridge tick: read_orders (every line through exec in pcall), then the flush
		tick = tick + 1
		local res = {}
		if s and s ~= "" then
			for _, f in ipairs(ords(s)) do local ok, r = pcall(exec, f); res[#res + 1] = ok and r or ("ERR " .. tostring(r)) end
		end
		pcall(twai_tk2.flush)
		return table.concat(res, "|")
	end,
	unit = function(id, n) roster[id] = true; men[id] = n end,
	kill = function(id) men[id] = 0 end,
	setctrl = function(id) get_ctrl(id) end,
	planner = function(id) planners[id] = true; get_ctrl(id) end,
	unctrl = function(id) ctrl[id] = nil end,
	phase = function(p) bphase = p end,
	off = function(v) off_file = v end,
	failmove = function(v) fail_move = v end,
	breakhold = function() twai_tk2.SUB = nil end,
	issued = function() return table.concat(issued, ",") end,
	taken = function() return table.concat(taken, ",") end,
	logs = function() return table.concat(logs, "\\n") end,
	held = function(id) return twai_tk2.held[id] ~= nil end,
	ctrl = function(id) return ctrl[id] ~= nil end,
	tick = function() return tick end,
	clear = function() issued = {}; logs = {} end,
}
"""
    rt = LUART.LuaRuntime()

    def new():
        L = rt.execute(prog)
        for i in range(1, 6):
            L.unit("A1.%d" % i, 100)
        L.unit("E1.1", 100)
        return L

    def run(n_, fn):
        try:
            fn(n_)
        except Exception as e:  # noqa
            check("%d %s" % (n_, NAMES[n_ - 10]), False, repr(e))

    def t10(n_):
        L = new()
        r1 = L.step("A1.1,move,10,20,run")
        a = (r1 == "ok" and L.taken() == "1:A1.1" and L.ctrl("A1.1") and L.held("A1.1") and L.issued() == "")
        L.step("")
        b = L.issued() == "" and L.held("A1.1")
        L.step("")
        c = L.issued() == "3:A1.1:move" and not L.held("A1.1")
        check("%d %s" % (n_, NAMES[n_ - 10]), a and b and c and "TK2: A1.1 taken from the game AI, first move held for 2 ticks" in L.logs(),
              (r1, L.taken(), L.issued(), a, b, c))

    def t11(n_):
        L = new()
        L.setctrl("A1.1")
        r = L.step("A1.1,move,10,20,run")
        check("%d %s" % (n_, NAMES[n_ - 10]), r == "ok" and L.issued() == "1:A1.1:move" and not L.held("A1.1"), (r, L.issued()))

    def t12(n_):
        L = new()
        L.step("A1.1,move,10,20,run")
        L.step("A1.1,attack,E1.1,melee")
        L.step("")
        check("%d %s" % (n_, NAMES[n_ - 10]), L.issued() == "3:A1.1:meleetrue,3:attack", L.issued())

    def t13(n_):
        L = new()
        L.step("A1.1,move,10,20,run")
        L.step("A1.1,move,11,20,run")
        L.step("A1.1,move,12,20,run")
        check("%d %s" % (n_, NAMES[n_ - 10]), L.issued() == "3:A1.1:move" and L.tick() == 3, L.issued())

    def t14(n_):
        L = new()
        L.step("A1.1,move,10,20,run")
        r = L.step("A1.1,release")
        L.step("")
        L.step("")
        check("%d %s" % (n_, NAMES[n_ - 10]), r == "ok" and L.issued() == "" and not L.held("A1.1") and not L.ctrl("A1.1")
              and "held orders dropped (release)" in L.logs(), (r, L.issued(), L.logs()))

    def t15(n_):
        L = new()
        L.step("A1.1,move,10,20,run")
        L.kill("A1.1")
        L.step("")
        L.step("")
        check("%d %s" % (n_, NAMES[n_ - 10]), L.issued() == "" and not L.held("A1.1") and "unit dead or gone" in L.logs(),
              (L.issued(), L.logs()))

    def t16(n_):
        L = new()
        L.step("A1.1,move,10,20,run;A1.1,ability,att_x;A1.1,melee,1;A1.1,ability,att_x;A1.1,melee,0;A1.1,skirmish,1")
        L.step("")
        pre = L.issued()
        L.step("")
        # move, ability (twice, toggles), melee 0 only once (the 1 was replaced), skirmish is not a stubbed branch (newcall ok)
        got = L.issued()
        check("%d %s" % (n_, NAMES[n_ - 10]), pre == "" and got.count("move") == 1 and got.count("melee") == 1
              and got.count("melee") == 1 and "meleefalse" in got and "meleetrue" not in got, (pre, got))

    def t17(n_):
        L = new()
        L.phase("deploy")
        r = L.step("A1.1,move,10,20,run")
        check("%d %s" % (n_, NAMES[n_ - 10]), r == "ok" and L.issued() == "1:A1.1:move" and not L.held("A1.1"), (r, L.issued()))

    def t18(n_):
        L = new()
        L.off(True)
        L.step("A1.1,move,10,20,run")
        # the off file is read by setup (first hold call or load): off before the first order here
        check("%d %s" % (n_, NAMES[n_ - 10]), L.issued() == "1:A1.1:move" and "TK2: off (twai_takeover_off.txt)" in L.logs()
              and L.logs().count("TK2: off") == 1, (L.issued(), L.logs()))

    def t19(n_):
        L = new()
        L.step("A1.1,move,10,20,run")
        L.unctrl("A1.1")
        L.step("")
        L.step("")
        check("%d %s" % (n_, NAMES[n_ - 10]), L.issued() == "" and not L.held("A1.1") and "no longer controlled" in L.logs(),
              (L.issued(), L.logs()))

    def t20(n_):
        L = new()
        r = L.step("E1.1,move,1,2;A9.9,move,1,2")
        check("%d %s" % (n_, NAMES[n_ - 10]), r == "unknown unit|unknown unit" and L.taken() == "" and not L.held("E1.1"), r)

    def t21(n_):
        L = new()
        L.failmove(True)
        L.step("A1.2,move,1,2,run;A1.3,move,3,4,run")
        L.step("")
        L.step("")
        a = L.issued() == "3:A1.2:move" and "order A1.3,move,3,4,run: " in L.logs() and "(TK2, after the hold)" in L.logs()
        L2 = new()
        L2.breakhold()
        r = L2.step("A1.1,move,1,2,run")
        b = r == "ok" and L2.issued() == "1:A1.1:move" and "TK2: hold failed" in L2.logs()
        check("%d %s" % (n_, NAMES[n_ - 10]), a and b, (L.issued(), L.logs(), r, L2.issued(), L2.logs()))

    def t22(n_):
        L = new()
        L.step("A1.1,move,1,2,run")
        L.step("A1.2,move,1,2,run")
        L.step("")
        a = L.issued() == "3:A1.1:move"
        L.step("")
        b = L.issued() == "3:A1.1:move,4:A1.2:move"
        L.step("A1.1,move,50,60,run")
        c = L.issued().endswith("5:A1.1:move")
        check("%d %s" % (n_, NAMES[n_ - 10]), a and b and c, (L.issued(),))

    def t23(n_):
        L = new()
        L.planner("A1.1")
        r = L.step("A1.1,move,10,20,run")
        a = r == "ok" and L.issued() == "" and L.held("A1.1") and "left the game AI planner" in L.logs()
        L.step("")
        L.step("")
        b = L.issued() == "3:A1.1:move"
        L2 = new()
        L2.planner("A1.2")
        r2 = L2.step("A1.2,defend,10,20,40")
        c = r2 != "ok" or not L2.held("A1.2")   # defend is not held (the stub exec has no defend branch: any answer but a hold)
        L3 = new()
        r3 = L3.step("A1.3,defend,10,20,40")
        d = not L3.held("A1.3") and L3.ctrl("A1.3")
        check("%d %s" % (n_, NAMES[n_ - 10]), a and b and c and d, (r, L.issued(), L.logs(), r2, r3))

    for n_, fn in zip(range(10, 24), (t10, t11, t12, t13, t14, t15, t16, t17, t18, t19, t20, t21, t22, t23)):
        run(n_, fn)

if fails:
    print("RESULT tk2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT tk2: OK (23 checks, 0 errors)")
