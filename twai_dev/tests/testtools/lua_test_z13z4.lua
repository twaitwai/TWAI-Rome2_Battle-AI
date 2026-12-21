-- Z13z4 test of the bridge in the mock (texlua, and Lua 5.1 via lupa): attack_building with melee mode, teleport with a
-- height, 20th state field = current_special_ability of enemy units under the crash guard "sa".
-- Run from a copy of code: texlua testtools/lua_test_z13z4.lua ok|guard|off ; writes twai_*.txt into the current folder.
-- Prints lines MELEE, ABUILD, TP, ELINE, LOG, TRY for test_twai_z13z4.py.
local case = arg and arg[1] or CASE or "ok"
for _, k in ipairs({"zone", "fire", "skirmish", "guard", "planner", "teleport", "sa"}) do
	os.remove("twai_" .. k .. "_trying.txt"); os.remove("twai_" .. k .. "_bad.txt"); os.remove("twai_" .. k .. "_off.txt")
end
os.remove("twai_phase_off.txt"); os.remove("twai_log.txt"); os.remove("twai_orders.txt"); os.remove("twai_state.txt")
if case == "guard" then
	local w = io.open("twai_sa_trying.txt", "w"); w:write("current_special_ability on E1.1"); w:close()
elseif case == "off" then
	local w = io.open("twai_sa_off.txt", "w"); w:write(""); w:close()
end
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
local melee, abuild, tp = {}, {}, {}
local a2 = bm:alliances():item(2):armies():item(1)
local cuc = a2.create_unit_controller
a2.create_unit_controller = function(s)
	local uc = cuc(s)
	function uc:melee(b) melee[#melee + 1] = tostring(self.us[1].typ) .. ":" .. tostring(b) end
	local ab = uc.attack_building
	function uc:attack_building(b) abuild[#abuild + 1] = tostring(self.us[1].typ); ab(self, b) end
	function uc:teleport_to_location(v, a, w)
		tp[#tp + 1] = string.format("%.1f:%.1f:%.1f", v.x, v.y or -1, v.z)
		for _, u in ipairs(self.us) do u.x, u.z, u.y = v.x, v.z, (v.y and v.y > 10) and 17.2 or 2.3 end
	end
	return uc
end
-- player units: the first one in testudo
local pl = bm:alliances():item(1):armies():item(1):units()
for i = 1, pl:count() do
	local u = pl:item(i)
	u.current_special_ability = function(s) if i == 1 then return "form_testudo" end return nil end
end
local cbs = {}
function bm:register_phase_change_callback(name, fn) cbs[#cbs + 1] = {name, fn} end
local function fire(name) for _, c in ipairs(cbs) do if c[1] == name then c[2]() end end end
-- TK2 21.12.: this test checks the order execution in the same tick, the two-step takeover is off here (test_twai_tk2.py covers it)
do local w = io.open("twai_takeover_off.txt", "w"); if w then w:close() end end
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
step(); step()
orders(501, {"o=A1.7,teleport,60.0,240.0,90,40.0,17.4", "o=A1.6,teleport,50.0,230.0,90,40.0"})
step(); step()
fire("Deployed")
step()
orders(502, {"o=A1.2,attack_building,5,walk,melee", "o=A1.3,attack_building,6,walk"})
for i = 1, 6 do step() end
print("MELEE " .. table.concat(melee, " "))
print("ABUILD " .. table.concat(abuild, " "))
print("TP " .. table.concat(tp, " "))
local st = io.open("twai_state.txt"):read("*a")
for line in string.gmatch(st, "[^\n]+") do
	if string.sub(line, 1, 4) == "u=E1" or string.sub(line, 1, 6) == "u=A1.2" then print("ELINE " .. line) end
	if string.sub(line, 1, 4) == "cap=" then print("CAP " .. line) end
end
local lg = io.open("twai_log.txt"):read("*a")
for line in string.gmatch(lg, "[^\n]+") do
	if string.find(line, "Teleport") or string.find(line, " sa") or string.find(line, "Melee") or string.find(line, "loaded") then
		print("LOG " .. line)
	end
end
local t = io.open("twai_sa_trying.txt", "r")
print("TRY [" .. (t and t:read("*a") or "-") .. "]")
if t then t:close() end
