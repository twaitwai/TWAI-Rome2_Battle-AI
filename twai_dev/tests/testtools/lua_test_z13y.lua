-- Z13y test of the bridge in the mock (texlua): occupy_zone, fire/skirmish/guard, game AI planner, cap line, crash guard,
-- shot types. Run from a copy of code: texlua testtools/lua_test_z13y.lua ok|guard ; writes twai_*.txt into the current folder.
local case = arg[1] or "ok"
for _, k in ipairs({"zone", "fire", "skirmish", "guard", "planner"}) do
	os.remove("twai_" .. k .. "_trying.txt"); os.remove("twai_" .. k .. "_bad.txt"); os.remove("twai_" .. k .. "_off.txt")
end
os.remove("twai_ammo_trying.txt"); os.remove("twai_ammo_bad.txt"); os.remove("twai_ammo_off.txt")
if case == "guard" then
	-- the last battle died in the first occupy_zone call
	local w = io.open("twai_zone_trying.txt", "w"); w:write("occupy_zone on A1.3"); w:close()
end
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
local calls = {}
local a2 = bm:alliances():item(2):armies():item(1)
local cuc = a2.create_unit_controller
a2.create_unit_controller = function(s)
	local uc = cuc(s)
	function uc:occupy_zone(v, run) calls[#calls + 1] = string.format("zone:%.0f:%.0f:%s", v.x, v.z, tostring(run)) end
	function uc:fire_at_will(b) calls[#calls + 1] = "fire:" .. tostring(b) end
	function uc:change_behaviour_active(k, b) calls[#calls + 1] = "beh:" .. k .. ":" .. tostring(b) end
	function uc:guard_mode(b) calls[#calls + 1] = "guard:" .. tostring(b) end
	function uc:change_shot_type(k)
		if k ~= "small_arm_flaming" and k ~= "small_arm_default" then error("unit does not support this shot type") end
		calls[#calls + 1] = "cst:" .. k
	end
	local gl = uc.goto_location
	function uc:goto_location(v, run) calls[#calls + 1] = "goto"; return gl(self, v, run) end
	return uc
end
local al = bm:alliances()
local ai_all = al:item(2)
ai_all.create_ai_unit_planner = function()
	local p = {}
	function p:add_units(u) calls[#calls + 1] = "padd" end
	function p:remove_units(u) calls[#calls + 1] = "premove" end
	function p:defend_position(v, r) calls[#calls + 1] = string.format("pdef:%.0f:%.0f:%.0f", v.x, v.z, r) end
	return p
end
bm.alliances = function() return al end
dofile("twai_battle4f.lua")
local function orders(seq, lines)
	local f = io.open("twai_orders.txt", "w"); f:write("seq=" .. seq .. "\n" .. table.concat(lines, "\n") .. "\nend\n"); f:close()
end
for i = 1, 3 do MOCK.step() end
orders(301, {"o=A1.3,zone,-150.0,46.0,run", "o=A1.7,fire,1", "o=A1.7,skirmish,0", "o=A1.4,guard,1",
	"o=A1.7,ammo,flaming,small_arm_flaming", "o=A1.6,ammo,flaming,bowf1"})
MOCK.step(); MOCK.step()
orders(302, {"o=A1.5,defend,-120,80,35", "o=A1.7,ammo,normal,small_arm_default", "o=A1.4,zone,10,20,walk"})
MOCK.step(); MOCK.step()
orders(303, {"o=A1.5,move,0,0,run", "o=A1.2,ammo,flaming,small_arm_flaming"})
MOCK.step(); MOCK.step()
local st = io.open("twai_state.txt"):read("*a")
print("CAP " .. (string.match(st, "cap=[^\n]*") or "none"))
print("CALLS " .. table.concat(calls, " "))
local b = io.open("twai_zone_bad.txt", "r")
print("ZONEBAD " .. (b and b:read("*a") or "-"))
if b then b:close() end
local t = io.open("twai_zone_trying.txt", "r")
print("ZONETRY [" .. (t and t:read("*a") or "-") .. "]")
if t then t:close() end
