-- Z13z7 test of the bridge in the mock (texlua, and Lua 5.1 via lupa): o=ID,withdraw = unitcontroller:withdraw(true) under
-- the crash guard "withdraw" (cap withdraw).
-- Run from a copy of code: texlua testtools/lua_test_z13z7.lua ok|guard|off ; writes twai_*.txt into the current folder.
-- Prints lines WD, CAP, LOG, TRY for test_twai_z13z7.py.
local case = arg and arg[1] or CASE or "ok"
for _, k in ipairs({"zone", "fire", "skirmish", "guard", "planner", "teleport", "sa", "withdraw"}) do
	os.remove("twai_" .. k .. "_trying.txt"); os.remove("twai_" .. k .. "_bad.txt"); os.remove("twai_" .. k .. "_off.txt")
end
os.remove("twai_phase_off.txt"); os.remove("twai_log.txt"); os.remove("twai_orders.txt"); os.remove("twai_state.txt")
if case == "guard" then
	local w = io.open("twai_withdraw_trying.txt", "w"); w:write("withdraw on A1.1"); w:close()
elseif case == "off" then
	local w = io.open("twai_withdraw_off.txt", "w"); w:write(""); w:close()
end
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
local wd = {}
local a2 = bm:alliances():item(2):armies():item(1)
local cuc = a2.create_unit_controller
a2.create_unit_controller = function(s)
	local uc = cuc(s)
	function uc:withdraw(b) wd[#wd + 1] = tostring(self.us[1].typ) .. ":" .. tostring(b) end
	return uc
end
local cbs = {}
function bm:register_phase_change_callback(name, fn) cbs[#cbs + 1] = {name, fn} end
local function fire(name) for _, c in ipairs(cbs) do if c[1] == name then c[2]() end end end
dofile("twai_battle4f.lua")
local function orders(seq, lines)
	local f = io.open("twai_orders.txt", "w"); f:write("seq=" .. seq .. "\n" .. table.concat(lines, "\n") .. "\nend\n"); f:close()
end
local function step()
	MOCK.tick = MOCK.tick + 1
	for _, u in ipairs(MOCK.units) do u.moving = false end
	_G[MOCK.timer]()
end
fire("Deployment")
step()
fire("Deployed")
step()
orders(701, {"o=A1.2,withdraw", "o=A1.3,move,10.0,20.0,run"})
for i = 1, 3 do step() end
print("WD " .. table.concat(wd, " "))
local st = io.open("twai_state.txt"):read("*a")
for line in string.gmatch(st, "[^\n]+") do
	if string.sub(line, 1, 4) == "cap=" then print("CAP " .. line) end
end
local lg = io.open("twai_log.txt"):read("*a")
for line in string.gmatch(lg, "[^\n]+") do
	if string.find(line, "withdraw") or string.find(line, "loaded") or string.find(line, "calls on") then
		print("LOG " .. line)
	end
end
local t = io.open("twai_withdraw_trying.txt", "r")
print("TRY [" .. (t and t:read("*a") or "-") .. "]")
if t then t:close() end
