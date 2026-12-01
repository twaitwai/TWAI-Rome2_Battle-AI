-- Z13t ammo and record test of the bridge in the mock (cloud only, texlua). Run from a copy of code: texlua testtools/lua_test_z13t.lua plain|shot ; it writes twai_*.txt into the current folder.
local case = arg[1]
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
if case == "shot" then
	-- give the unitcontroller change_shot_type
	local orig = MOCK
end
local calls = {}
_G.CALLS = calls
-- wrap create_unit_controller to add/record functions
local a2 = bm:alliances():item(2):armies():item(1)
local cuc = a2.create_unit_controller
a2.create_unit_controller = function(s)
	local uc = cuc(s)
	local psa = uc.perform_special_ability
	function uc:perform_special_ability(k) calls[#calls + 1] = "psa:" .. k; return psa(self, k) end
	if case == "shot" then function uc:change_shot_type(k) calls[#calls + 1] = "cst:" .. k end end
	local tc = uc.take_control
	function uc:take_control() calls[#calls + 1] = "take_control"; return tc(self) end
	return uc
end
local al = bm:alliances()
bm.alliances = function() return al end
dofile("twai_battle4f.lua")
local function orders(seq, lines)
	local f = io.open("twai_orders.txt", "w"); f:write("seq=" .. seq .. "\n" .. table.concat(lines, "\n") .. "\nend\n"); f:close()
end
for i = 1, 3 do MOCK.step() end
orders(101, {"o=A1.7,ammo,flaming,arrow_flaming", "o=A1.2,move,0,0,run"})
MOCK.step(); MOCK.step()
orders(102, {"o=A1.7,ammo,normal"})
MOCK.step(); MOCK.step()
orders(103, {"o=A1.7,ammo,flaming,arrow_flaming"})
MOCK.step(); MOCK.step()
print("CALLS " .. table.concat(calls, " "))
