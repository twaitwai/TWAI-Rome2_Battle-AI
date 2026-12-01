-- Z13z11b test of the bridge in the mock (texlua, and Lua 5.1 via lupa): a ship unit whose has_ships turns false (its troops
-- landed, owner) is written as a land unit from the next tick on, with one log line.
-- Run from a copy of code: texlua testtools/lua_test_z13z11.lua ; prints KIND1, KIND2, LOG lines for test_twai_z13z11.py.
for _, k in ipairs({"zone", "fire", "skirmish", "guard", "planner", "teleport", "sa", "withdraw"}) do
	os.remove("twai_" .. k .. "_trying.txt"); os.remove("twai_" .. k .. "_bad.txt"); os.remove("twai_" .. k .. "_off.txt")
end
os.remove("twai_phase_off.txt"); os.remove("twai_log.txt"); os.remove("twai_orders.txt"); os.remove("twai_state.txt")
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
-- the AI army gets one transport ship (the last unit of the AI army in the mock is the archer unit: make it a ship)
local ship = MOCK.units[7]
local landed = false
ship.has_ships = function(s) return not landed end
ship.is_infantry = function(s) return landed end
local cbs = {}
function bm:register_phase_change_callback(name, fn) cbs[#cbs + 1] = {name, fn} end
local function fire(name) for _, c in ipairs(cbs) do if c[1] == name then c[2]() end end end
dofile("twai_battle4f.lua")
local function step()
	MOCK.tick = MOCK.tick + 1
	for _, u in ipairs(MOCK.units) do u.moving = false end
	_G[MOCK.timer]()
end
local function kind_of_line(id)
	local st = io.open("twai_state.txt"):read("*a")
	for line in string.gmatch(st, "[^\n]+") do
		if string.sub(line, 1, #id + 3) == "u=" .. id .. "," then
			return string.match(line, "^u=[^,]+,([^,]+),")
		end
	end
	return "?"
end
fire("Deployment")
step()
fire("Deployed")
step()
print("KIND1 " .. kind_of_line("A1.7"))
landed = true
step()
step()
print("KIND2 " .. kind_of_line("A1.7"))
local lg = io.open("twai_log.txt"):read("*a")
local n = 0
for line in string.gmatch(lg, "[^\n]+") do
	if string.find(line, "troops landed") then n = n + 1; print("LOG " .. line) end
	if string.find(line, "loaded %(version") then print("LOAD " .. line) end
end
print("NLOG " .. n)
