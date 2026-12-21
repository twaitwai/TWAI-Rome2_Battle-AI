-- GAL1 test of the bridge in the mock (texlua, Lua 5.1 via lupa, or a lua51.dll via ctypes): o=ID,drop =
-- change_behaviour_active("drop_siege_equipment", true) (GAL2), else perform_special_ability("drop_siege_equipment"), else
-- "abandon_artillery_engines", under the crash guard "drop" (cap drop). Case "special": the behaviour fails, the ability works.
-- Run from a copy of code: texlua testtools/lua_test_gal1.lua ok|special|fallback|refused|guard|off ; writes twai_*.txt into the
-- current folder. Prints lines DROP, CAP, LOG, TRY for test_twai_gal1.py.
local case = arg and arg[1] or CASE or "ok"
for _, k in ipairs({"zone", "fire", "skirmish", "guard", "planner", "teleport", "sa", "withdraw", "rout", "melee", "drop"}) do
	os.remove("twai_" .. k .. "_trying.txt"); os.remove("twai_" .. k .. "_bad.txt"); os.remove("twai_" .. k .. "_off.txt")
end
os.remove("twai_phase_off.txt"); os.remove("twai_log.txt"); os.remove("twai_orders.txt"); os.remove("twai_state.txt")
if case == "guard" then
	local w = io.open("twai_drop_trying.txt", "w"); w:write("drop_siege_equipment on A1.2"); w:close()
elseif case == "off" then
	local w = io.open("twai_drop_off.txt", "w"); w:write(""); w:close()
end
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
local got = {}
local a2 = bm:alliances():item(2):armies():item(1)
local cuc = a2.create_unit_controller
a2.create_unit_controller = function(s)
	local uc = cuc(s)
	local cba = uc.change_behaviour_active
	function uc:change_behaviour_active(k, b)
		if k == "drop_siege_equipment" then
			if case ~= "ok" then error("calling 'change_behaviour_active' on bad self (invalid behaviour name)") end
			got[#got + 1] = tostring(self.us[1].typ) .. ":behaviour " .. k
			return
		end
		if cba then return cba(self, k, b) end
	end
	function uc:perform_special_ability(k)
		if k == "drop_siege_equipment" or k == "abandon_artillery_engines" then
			if case == "refused" or (case == "fallback" and k == "drop_siege_equipment") then
				error("calling 'perform_special_ability' on bad self (invalid special ability name)")
			end
			got[#got + 1] = tostring(self.us[1].typ) .. ":" .. k
		end
	end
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
orders(801, {"o=A1.2,drop", "o=A1.3,drop", "o=A1.4,drop", "o=A1.5,drop", "o=A1.6,move,10.0,20.0,run"})
-- TK2 21.12.: the first orders of units taken now run 2 ticks later, the state line needs one more tick to show the result
for i = 1, 4 do step() end
print("DROP " .. table.concat(got, " "))
local st = io.open("twai_state.txt"):read("*a")
for line in string.gmatch(st, "[^\n]+") do
	if string.sub(line, 1, 4) == "cap=" then print("CAP " .. line .. ",") end
end
local lg = io.open("twai_log.txt"):read("*a")
for line in string.gmatch(lg, "[^\n]+") do
	if string.find(line, "drop") or string.find(line, "loaded") or string.find(line, "calls on") then
		print("LOG " .. line)
	end
end
local t = io.open("twai_drop_trying.txt", "r")
print("TRY [" .. (t and t:read("*a") or "-") .. "]")
if t then t:close() end
