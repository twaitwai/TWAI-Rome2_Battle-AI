-- Z13z11e test of the bridge in the mock (texlua, and Lua 5.1 via lupa): while a ship is with the game AI planner, its
-- ordered_position (the game AI's move target) is logged whenever it changes; nothing is logged before the planner or after
-- release. Arg "bad": ordered_position raises an error -> one log line, the probe switches itself off, the bridge runs on.
-- Run from a copy of code: texlua testtools/lua_test_z13z11e.lua [ok|bad] ; prints PROBE, OFF, TICKS lines.
local case = arg and arg[1] or CASE or "ok"
for _, k in ipairs({"zone", "fire", "skirmish", "guard", "planner", "teleport", "sa", "withdraw"}) do
	os.remove("twai_" .. k .. "_trying.txt"); os.remove("twai_" .. k .. "_bad.txt"); os.remove("twai_" .. k .. "_off.txt")
end
os.remove("twai_phase_off.txt"); os.remove("twai_log.txt"); os.remove("twai_orders.txt"); os.remove("twai_state.txt")
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
local ship = MOCK.units[7]
ship.has_ships = function(s) return true end
ship.is_infantry = function(s) return false end
if case == "bad" then ship.ordered_position = function(s) error("no such call") end end
local al = bm:alliances()
al:item(2).create_ai_unit_planner = function()
	local p = {}
	function p:add_units(u) end
	function p:remove_units(u) end
	function p:defend_position(v, r) end
	return p
end
bm.alliances = function() return al end
local cbs = {}
function bm:register_phase_change_callback(name, fn) cbs[#cbs + 1] = {name, fn} end
local function fire(name) for _, c in ipairs(cbs) do if c[1] == name then c[2]() end end end
-- TK2 21.12.: this test checks the order execution in the same tick, the two-step takeover is off here (test_twai_tk2.py covers it)
do local w = io.open("twai_takeover_off.txt", "w"); if w then w:close() end end
dofile("twai_battle4f.lua")
local ticks = 0
local function step()
	MOCK.tick = MOCK.tick + 1
	_G[MOCK.timer]()
	ticks = ticks + 1
end
local function orders(seq, lines)
	local f = io.open("twai_orders.txt", "w"); f:write("seq=" .. seq .. "\n" .. table.concat(lines, "\n") .. "\nend\n"); f:close()
end
fire("Deployment"); step(); fire("Deployed"); step()
ship.tx, ship.tz = 50, 50          -- a target before the planner: not logged
step()
orders(401, {"o=A1.7,defend,264,176,40"})
step()
ship.tx, ship.tz = 300, 260        -- the game AI's first target
step(); step()
ship.tx, ship.tz = 301, 261        -- less than 3 m: no new line
step()
ship.tx, ship.tz = 252, 210        -- the beach
step()
orders(402, {"o=A1.7,release"})
step()
ship.tx, ship.tz = 0, 0            -- after the planner: not logged
step(); step()
local lg = io.open("twai_log.txt"):read("*a")
for line in string.gmatch(lg, "[^\n]+") do
	if string.find(line, "with the planner:", 1, true) then print("PROBE " .. line) end
	if string.find(line, "ship probe failed", 1, true) then print("OFF " .. line) end
end
print("TICKS " .. ticks)
