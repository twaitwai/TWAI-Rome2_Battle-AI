-- Z18p test of the naval probe in the mock (texlua): sequence, speed factor on T and on the player ship P, Row Hard keys,
-- command handler with get_ship / hull_damage, crash guard. Run from a copy of code:
--   texlua testtools/lua_test_z18p.lua ok|guard|off ; writes twai_*.txt into the current folder.
local case = arg[1] or "ok"
for _, f in ipairs({"twai_naval_trying.txt", "twai_naval_bad.txt", "twai_naval_off.txt", "twai_navalprobe_on.txt",
	"twai_naval_log.txt", "twai_log.txt", "twai_orders.txt"}) do os.remove(f) end
if case ~= "off" then local w = io.open("twai_navalprobe_on.txt", "w"); w:close() end
if case == "guard" then
	-- the last battle died in the first change_current_walk_speed call
	local w = io.open("twai_naval_trying.txt", "w"); w:write("speed_walk"); w:close()
end
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("naval")
local calls = {}
local function wrap(army, side)
	local cuc = army.create_unit_controller
	army.create_unit_controller = function(s)
		local uc = cuc(s)
		local took = false
		local tc = uc.take_control
		function uc:take_control() took = true; calls[#calls + 1] = side .. ":take"; return tc(self) end
		function uc:change_current_walk_speed(f)
			for _, u in ipairs(self.us) do u.f = f end
			calls[#calls + 1] = side .. ":walk" .. f
		end
		function uc:change_move_speed(b) calls[#calls + 1] = side .. ":move" .. tostring(b) end
		function uc:set_invincible(b) calls[#calls + 1] = side .. ":inv" .. tostring(b) end
		function uc:melee(b) calls[#calls + 1] = side .. ":melee" .. tostring(b) end
		function uc:perform_special_ability(k)
			if k == "board_ship" then error("invalid special ability name") end
			if k ~= "hard_20" then error("error: unit 'x' does not support this special ability") end
			calls[#calls + 1] = side .. ":ability:" .. k
		end
		local at = uc.attack_unit
		function uc:attack_unit(t, a, b) calls[#calls + 1] = side .. ":attack"; return at(self, t, a, b) end
		return uc
	end
end
local al = bm:alliances()
wrap(al:item(1):armies():item(1), "P")
wrap(al:item(2):armies():item(1), "A")
bm.alliances = function() return al end
local handler = nil
bm.battle = {register_command_handler = function(s, name) handler = name end}
-- movement with the walk speed factor
MOCK.step = function()
	MOCK.tick = MOCK.tick + 1
	for _, u in ipairs(MOCK.units) do
		if u.tx then
			local dx, dz = u.tx - u.x, u.tz - u.z
			local d = math.sqrt(dx * dx + dz * dz)
			local st = 4 * (u.f or 1)
			if d < 3 then u.moving = false; u.tx = nil else u.x, u.z = u.x + dx / d * math.min(d, st), u.z + dz / d * math.min(d, st); u.moving = true end
		elseif MOCK.tick > 3 then u.moving = true end
	end
	_G[MOCK.timer]()
end
dofile("twai_battle4f.lua")
-- the player keeps all his ships sailing straight west
local pl = {}
for _, u in ipairs(MOCK.units) do if u.typ == "Rom_Trireme" then pl[#pl + 1] = u end end
for i = 1, 300 do
	for _, u in ipairs(pl) do u.tx, u.tz = -2000, u.z end
	MOCK.step()
	if i == 30 and handler then
		local ship = {x = pl[1].x, z = pl[1].z}
		ship.position = function(s) return {get_x = function() return pl[1].x end, get_z = function() return pl[1].z end} end
		ship.hull_damage = function(s) return 0.25 end
		ship.sail_damage = function(s) return 0 end
		ship.type = function(s) return "rom_trireme" end
		local ev = {get_name = function() return "Change Melee" end, get_bool1 = function() return true end,
			get_unit = function() return pl[1] end, get_ship = function() return ship end}
		_G[handler](ev)
		local ev2 = {get_name = function() return "Entity Hit" end}
		for k = 1, 40 do _G[handler](ev2) end
	end
end
local function read(f) local r = io.open(f, "r"); if not r then return "-" end; local t = r:read("*a"); r:close(); return t end
local lg = read("twai_log.txt")
local function has(s) return string.find(lg, s, 1, true) ~= nil end
print("HANDLER " .. tostring(handler))
print("CALLS " .. table.concat(calls, " "))
for l in lg:gmatch("[^\n]+") do if l:find("Naval probe", 1, true) then print("LOG " .. l:sub(10)) end end
local nl = read("twai_naval_log.txt")
local cmdlines, hullcol = 0, false
for l in nl:gmatch("[^\n]+") do
	if l:sub(1, 4) == "cmd," then cmdlines = cmdlines + 1 end
	if l:sub(1, 2) == "u," and l:find(",0.250,0.000$") then hullcol = true end
end
print("CMDLINES " .. cmdlines .. " HULLCOL " .. tostring(hullcol))
print("BAD [" .. read("twai_naval_bad.txt"):gsub("\n", " ") .. "] TRYING [" .. read("twai_naval_trying.txt") .. "]")
local ok = true
local P = lg:match("player ship P = (E1%.%d+)") or "?"
local function check(c, what) if not c then ok = false; print("FAIL " .. what) end end
if case == "off" then
	check(handler == nil, "no handler when off")
	check(#calls == 0, "no calls when off")
	check(has("Naval probe Z18p: off (no twai_navalprobe_on.txt)"), "off log")
else
	check(handler == "twai_naval_cmd", "handler registered")
	check(has("Naval probe finished"), "finished")
	check(has("Naval probe Row Hard A1.1 hard_20: ok") or has("hard_20: ok"), "row hard hard_20 accepted")
	check(has("perform_special_ability(board_ship) on A1.1: failed"), "board_ship refused is logged")
	check(cmdlines == 31, "cmd lines 1 + 30 Entity Hit (got " .. cmdlines .. ")")
	check(hullcol, "hull column from get_ship")
	check(not table.concat(calls, " "):find("P:take", 1, true), "player ship never taken")
	check(read("twai_naval_trying.txt") == "", "trying file empty at end")
	if case == "ok" then
		check(table.concat(calls, " "):find("A:walk0.5", 1, true) ~= nil, "walk 0.5 on T")
		check(table.concat(calls, " "):find("P:walk0.5", 1, true) ~= nil, "walk 0.5 on P")
		check(has("speed half A1.1: 2.00 m/s"), "T half speed measured 2.00")
		check(has("speed half " .. P .. ": 2.00 m/s"), "P half speed measured 2.00")
		check(has("speed base " .. P .. ": 4.00 m/s"), "P base speed 4.00")
		check(has("speed back " .. P .. ": 4.00 m/s"), "P back to 4.00")
	else
		check(read("twai_naval_bad.txt"):find("speed_walk", 1, true) ~= nil, "speed_walk moved to bad")
		check(not table.concat(calls, " "):find("A:walk0.5", 1, true), "speed_walk skipped")
		check(has("skipped (twai_naval_bad.txt)"), "skip logged")
	end
end
print(ok and ("RESULT ok " .. case) or ("RESULT FAIL " .. case))
