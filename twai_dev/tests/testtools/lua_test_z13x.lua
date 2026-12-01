-- Z13x vehicles, occupy and ammo-back test of the bridge in the mock (texlua). Run from a copy of code:
-- texlua testtools/lua_test_z13x.lua ok|crash ; writes twai_*.txt into the current folder.
local case = arg[1] or "ok"
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
local calls = {}
local function V(x, z) return {get_x = function() return x end, get_y = function() return 0 end, get_z = function() return z end} end
local vehicles = {}
for i = 1, 3 do vehicles[i] = {position = function() return V(10 * i, -5 * i) end, health = function() return 1 end} end
bm.assault_equipment = function()
	return {vehicle_item = function(_, i)
		if case == "crash" then error("boom") end
		return vehicles[i] end}
end
local a2 = bm:alliances():item(2):armies():item(1)
local cuc = a2.create_unit_controller
a2.create_unit_controller = function(s)
	local uc = cuc(s)
	function uc:occupy_vehicle(v, run) calls[#calls + 1] = "occupy:" .. tostring(v == vehicles[2]) .. ":" .. tostring(run) end
	function uc:change_shot_type(k) calls[#calls + 1] = "cst:" .. k end
	return uc
end
local al = bm:alliances()
bm.alliances = function() return al end
dofile("twai_battle4f.lua")
local function orders(seq, lines)
	local f = io.open("twai_orders.txt", "w"); f:write("seq=" .. seq .. "\n" .. table.concat(lines, "\n") .. "\nend\n"); f:close()
end
for i = 1, 6 do MOCK.step() end
orders(201, {"o=A1.7,occupy,2,run", "o=A1.8,ammo,flaming,bowf2"})
MOCK.step(); MOCK.step()
orders(202, {"o=A1.8,ammo,normal,bow2", "o=A1.9,occupy,9"})
MOCK.step(); MOCK.step()
local st = io.open("twai_state.txt"):read("*a")
local vl = {}
for l in st:gmatch("v=[^\n]+") do vl[#vl + 1] = l end
print("VLINES " .. table.concat(vl, " "))
print("CALLS " .. table.concat(calls, " "))
