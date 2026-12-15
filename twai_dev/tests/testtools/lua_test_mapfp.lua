-- VIL1 fix 15.12. (mapfp) test of the bridge in the mock (texlua, Lua 5.1 via lupa, or a lua51.dll via ctypes): the building
-- fingerprint twai_buildings_map.txt (count, getters, a sample of at most 150 items, way B), crash guard kind mapfp.
-- Cases: ok (400 buildings) | few (7 buildings) | off (twai_mapfp_off.txt) | guard (a marker left from the last battle) |
-- broken (bm:buildings() raises) | stop (only 8 ticks: the marker is still set right after the file). Run from a copy of code: texlua testtools/lua_test_mapfp.lua <case>; writes twai_*.txt into
-- the current folder. Prints FILE, LOG, TRY, BAD, CAP and TICK lines for test_twai_mapfp_1415.py.
local case = arg and arg[1] or CASE or "ok"
for _, k in ipairs({"mapfp", "drop", "melee", "planprobe"}) do
	os.remove("twai_" .. k .. "_trying.txt"); os.remove("twai_" .. k .. "_bad.txt"); os.remove("twai_" .. k .. "_off.txt")
end
os.remove("twai_phase_off.txt"); os.remove("twai_log.txt"); os.remove("twai_orders.txt"); os.remove("twai_state.txt")
os.remove("twai_buildings_map.txt")
if case == "off" then
	local w = io.open("twai_mapfp_off.txt", "w"); w:write(""); w:close()
elseif case == "guard" then
	local w = io.open("twai_mapfp_trying.txt", "w"); w:write("sample from item 31 at tick 3"); w:close()
end
dofile("testtools/lua_mock_4f.lua")
MOCK.setup("land")
local function V(x, y, z) return {get_x = function(s) return x end, get_y = function(s) return y end, get_z = function(s) return z end} end
local n = (case == "few") and 7 or 400
local bs = {}
for i = 1, n do
	local b = {}
	b.name = function(s) return "house_" .. i end
	b.position = function(s) return V(i * 1.0, 5.0, -2.0 * i) end
	b.central_position = function(s) return V(i + 0.5, 7.0, -2.0 * i) end
	b.health = function(s) return 1 end
	bs[i] = b
end
local calls = 0
local function blist()
	calls = calls + 1
	if case == "broken" then error("bm:buildings() raised (mock)") end
	return {count = function(s) return #bs end, item = function(s, i) return bs[i] end}
end
local cbs = {}
function bm:register_phase_change_callback(name, fn) cbs[#cbs + 1] = {name, fn} end
dofile("twai_battle4f.lua")
function bm:buildings() return blist() end
local pend = io.open("twai_buildings_map.txt", "r")
print("PENDING [" .. (pend and (pend:read("*a") or ""):gsub("%s+$", "") or "-") .. "]")
if pend then pend:close() end
local function step()
	MOCK.tick = MOCK.tick + 1
	for _, u in ipairs(MOCK.units) do u.moving = false end
	_G[MOCK.timer]()
end
for c = 1, #cbs do if cbs[c][1] == "Deployment" then cbs[c][2]() end end
for i = 1, (case == "stop") and 8 or 12 do step() end   -- stop: the game stops one tick after the file is written
local f = io.open("twai_buildings_map.txt", "r")
local txt = f and f:read("*a") or ""
if f then f:close() end
local nb = 0
for line in string.gmatch(txt, "[^\n]+") do
	if string.sub(line, 1, 2) == "b=" then
		nb = nb + 1
		if nb <= 2 or string.sub(line, 1, 6) == "b=400," then print("FILE " .. line) end
	else
		print("FILE " .. line)
	end
end
print("NB " .. nb)
print("CALLS " .. calls)
local st = io.open("twai_state.txt"):read("*a")
for line in string.gmatch(st, "[^\n]+") do
	if string.sub(line, 1, 4) == "cap=" then print("CAP " .. line .. ",") end
	if string.sub(line, 1, 5) == "tick=" then print("TICK " .. line) end
end
local lg = io.open("twai_log.txt"):read("*a")
for line in string.gmatch(lg, "[^\n]+") do
	if string.find(line, "mapfp") and not string.find(line, "loaded %(version") then print("LOG " .. line) end
end
local t = io.open("twai_mapfp_trying.txt", "r")
print("TRY [" .. (t and t:read("*a") or "-") .. "]")
if t then t:close() end
local b = io.open("twai_mapfp_bad.txt", "r")
print("BAD [" .. (b and b:read("*a") or "-") .. "]")
if b then b:close() end
