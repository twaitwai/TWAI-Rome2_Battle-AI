-- DPL1 test of the bridge in the mock (texlua, Lua 5.1 via lupa, or a lua51.dll via ctypes): deployables probe, every
-- item of bm:buildings() at the battle start and 10 s later, baseline count, crash guard, off marker, list functions.
-- Run from a copy of code: texlua testtools/lua_test_dpl1.lua ok|guard|dumpguard|off|nophase|fn ; writes twai_*.txt
-- into the current folder. Prints lines LOG, STATE, CAP, MOVED, MARK, BAD, TRY for test_twai_dpl1.py.
local case = arg and arg[1] or CASE or "ok"
for _, f in ipairs({"twai_dplprobe_trying.txt", "twai_dplprobe_bad.txt", "twai_dplprobe_off.txt", "twai_phase_off.txt",
		"twai_log.txt", "twai_orders.txt", "twai_state.txt"}) do os.remove(f) end
if case == "guard" then
	local w = io.open("twai_dplprobe_trying.txt", "w"); w:write("getter health"); w:close()
elseif case == "dumpguard" then
	local w = io.open("twai_dplprobe_trying.txt", "w"); w:write("dump start"); w:close()
elseif case == "off" then
	local w = io.open("twai_dplprobe_off.txt", "w"); w:write(""); w:close()
end
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
-- buildings: the 120 map pieces of the mock plus owner, destroyed, central position and capacity getters
local B = {}
local mark_seen = nil
for i = 1, 120 do
	local b = bm:buildings():item(i)
	b.alliance_owner_id = function(s) return -1 end
	b.is_destroyed = function(s) return false end
	b.central_position = function(s) return {get_x = function() return s.px + 1 end, get_z = function() return s.pz end} end
	b.capacity = function(s)
		if i == 1 and not mark_seen then
			local r = io.open("twai_dplprobe_trying.txt", "r"); mark_seen = r and r:read("*a") or "-"; if r then r:close() end
		end
		return 0
	end
	B[i] = b
end
B[5].health = function(s) error("health refused") end   -- one getter raises: the loop goes on
B[7].name = nil                                          -- one item without the getter
local function deployable(name, x, z, owner)
	local b = {px = x, pz = z, hp = 1}
	b.name = function(s) return name end
	b.position = function(s) return {get_x = function() return s.px end, get_z = function() return s.pz end,
		get_y = function() return 2.5 end} end
	b.health = function(s) return s.hp end
	b.alliance_owner_id = function(s) return owner end
	b.is_destroyed = function(s) return s.hp <= 0 end
	b.central_position = b.position
	b.capacity = function(s) return 0 end
	B[#B + 1] = b
	return b
end
function bm:buildings() return {count = function(s) return #B end, item = function(s, i) return B[i] end} end
if case == "fn" then
	function bm:deployables()
		return {count = function(s) return 2 end, item = function(s, i)
			return {position = function() return {get_x = function() return 10 * i end, get_z = function() return 5 end} end}
		end}
	end
end
local cbs = {}
if case ~= "nophase" then
	function bm:register_phase_change_callback(name, fn) cbs[#cbs + 1] = {name, fn} end
end
local function fire(name) for _, c in ipairs(cbs) do if c[1] == name then c[2]() end end end
dofile("twai_battle4f.lua")
local function orders(seq, lines)
	local f = io.open("twai_orders.txt", "w"); f:write("seq=" .. seq .. "\n" .. table.concat(lines, "\n") .. "\nend\n"); f:close()
end
local ticks = {}
local function step()
	MOCK.tick = MOCK.tick + 1
	for _, u in ipairs(MOCK.units) do u.moving = false end
	_G[MOCK.timer]()
	local st = io.open("twai_state.txt"):read("*a")
	ticks[#ticks + 1] = string.match(st, "tick=(%d+)") or "?"
end
fire("Deployment")
step(); step(); step()
-- the player places stakes and a spike trap in the deployment, the engine a barricade for the AI
deployable("deployable_stakes", -380, 120, 1)
local trap = deployable("deployable_spiketrap", -390, 140, 1)
deployable("deployable_barricade", 100, 60, 2)
fire("Deployed")
orders(501, {"o=A1.3,move,10,20,run"})
step()
trap.hp = 0                                              -- the trap is used up before the second dump
for k = 1, 11 do step() end
print("STATE " .. table.concat(ticks, ","))
local st = io.open("twai_state.txt"):read("*a")
print("CAP " .. (string.match(st, "cap=[^\n]*") or "none"))
local moved = false   -- the move order of the battle start tick reached its unit (the probe ran in the same tick)
for _, u in ipairs(MOCK.units) do if u.tx == 10 and u.tz == 20 then moved = true end end
print("MOVED " .. tostring(moved))
print("MARK [" .. tostring(mark_seen) .. "]")
local lg = io.open("twai_log.txt"):read("*a")
for line in string.gmatch(lg, "[^\n]+") do
	if string.find(line, "DPL1", 1, true) or string.find(line, "ERR", 1, true) then print("LOG " .. line) end
end
local b = io.open("twai_dplprobe_bad.txt", "r")
print("BAD [" .. (b and b:read("*a") or "-") .. "]")
if b then b:close() end
local t = io.open("twai_dplprobe_trying.txt", "r")
print("TRY [" .. (t and t:read("*a") or "-") .. "]")
if t then t:close() end
