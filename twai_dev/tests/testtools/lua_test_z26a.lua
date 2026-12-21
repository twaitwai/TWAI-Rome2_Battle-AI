-- Z26a test of the bridge in the mock (texlua, and Lua 5.1 via lupa): phase line from the phase events, teleport only in the
-- deployment, crash guard, off marker, movement fallback, report one tick later.
-- Run from a copy of code: texlua testtools/lua_test_z26a.lua ok|guard|off|nophase|move ; writes twai_*.txt into the
-- current folder. Prints lines PHASE1/PHASE2, CAP, CALLS, LOG, BAD, TRY for test_twai_z26a.py.
local case = arg and arg[1] or CASE or "ok"
for _, k in ipairs({"zone", "fire", "skirmish", "guard", "planner", "teleport"}) do
	os.remove("twai_" .. k .. "_trying.txt"); os.remove("twai_" .. k .. "_bad.txt"); os.remove("twai_" .. k .. "_off.txt")
end
os.remove("twai_phase_off.txt"); os.remove("twai_log.txt"); os.remove("twai_orders.txt"); os.remove("twai_state.txt")
if case == "guard" then
	local w = io.open("twai_teleport_trying.txt", "w"); w:write("teleport_to_location on A1.3"); w:close()
elseif case == "off" then
	local w = io.open("twai_teleport_off.txt", "w"); w:write(""); w:close()
end
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
local calls = {}
local a2 = bm:alliances():item(2):armies():item(1)
local cuc = a2.create_unit_controller
a2.create_unit_controller = function(s)
	local uc = cuc(s)
	function uc:teleport_to_location(v, a, w)
		if type(a) ~= "number" or type(w) ~= "number" then error("bad args") end
		for _, u in ipairs(self.us) do u.x, u.z, u.y, u.tx = v.x, v.z, (w > 50 and 17.2 or 2.3), nil end
		calls[#calls + 1] = string.format("tp:%.0f:%.0f:%.0f:%.0f", v.x, v.z, a, w)
	end
	return uc
end
local cbs = {}
if case ~= "nophase" then
	function bm:register_phase_change_callback(name, fn) cbs[#cbs + 1] = {name, fn} end
end
local function fire(name) for _, c in ipairs(cbs) do if c[1] == name then c[2]() end end end
-- TK2 21.12.: this test checks the order execution in the same tick, the two-step takeover is off here (test_twai_tk2.py covers it)
do local w = io.open("twai_takeover_off.txt", "w"); if w then w:close() end end
dofile("twai_battle4f.lua")
local function orders(seq, lines)
	local f = io.open("twai_orders.txt", "w"); f:write("seq=" .. seq .. "\n" .. table.concat(lines, "\n") .. "\nend\n"); f:close()
end
local function step(move)
	MOCK.tick = MOCK.tick + 1
	for _, u in ipairs(MOCK.units) do u.moving = move and true or false end
	_G[MOCK.timer]()
end
local function phase() return string.match(io.open("twai_state.txt"):read("*a"), "phase=(%a+)") or "none" end
fire("Deployment")
step(false); step(false)
print("PHASE1 " .. phase())
orders(401, {"o=A1.3,teleport,-120.5,46.0,195,70.2", "o=A1.7,teleport,60,230", "o=A1.4,teleport,x,1"})
step(false); step(false)
if case == "move" then
	for i = 1, 4 do step(true) end
else
	fire("Deployed")
	step(false)
end
orders(402, {"o=A1.5,teleport,10,20,90,30"})
step(false); step(false)
print("PHASE2 " .. phase())
local st = io.open("twai_state.txt"):read("*a")
print("CAP " .. (string.match(st, "cap=[^\n]*") or "none"))
print("CALLS " .. table.concat(calls, " "))
local lg = io.open("twai_log.txt"):read("*a")
for line in string.gmatch(lg, "[^\n]+") do
	if string.find(line, "Teleport") or string.find(line, "teleport") or string.find(line, "Phase") then print("LOG " .. line) end
end
local b = io.open("twai_teleport_bad.txt", "r")
print("BAD " .. (b and b:read("*a") or "-"))
if b then b:close() end
local t = io.open("twai_teleport_trying.txt", "r")
print("TRY [" .. (t and t:read("*a") or "-") .. "]")
if t then t:close() end
