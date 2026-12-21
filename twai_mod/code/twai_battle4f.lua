-- TK2 2026-12-21 (owner go, game crash in the game AI): a unit taken from the game AI gets its first order 2 ticks later (twai_tk2, off with twai_takeover_off.txt)
-- VIL1 fix mapfp 2026-12-15 (owner go 15.12.: get the map from the game): once per battle a sample of bm:buildings() (count,
-- name, position, central_position; way B per item) into twai_buildings_map.txt for twai_mapfp.py. Crash guard kind mapfp
-- (twai_mapfp_trying.txt -> twai_mapfp_bad.txt), off with twai_mapfp_off.txt, not in the cap= line. Section "VIL1 fix mapfp".
-- PLANPROBE 2026-12-13 (LND1 fix, owner go): planner probe variants move, force_defend, snap, own_army behind twai_planprobe.txt (log only switch, kind planprobe)
-- LND1 fix 2026-12-13b: way C default move_to_position (twai_planprobe.txt "defend" = old call)
-- LND2probe watch 2026-12-12: pull source line and method lists (log only); 12.12. late: method lists off (bridge tick died)
-- LND2probe watch 2026-12-11 (LND1 fix 11.12., owner go): log-only ship landing watch with twai_shipland_watch_on.txt,
-- command events plus every ship of both sides per tick into twai_log.txt ("LND2probe watch:"), no order to any unit.
-- LND2probe 2026-12-09 (12): way B2 off (attack_location(v, true) crashed the game). (11): B2 attack_location (owner go): way A skipped (no create_ship_controller in Rome II), way B2
-- after way B: uc:attack_location on the beach point as (v) and (v, true), then on the land point inland, each 20 s.
-- LND1 fix 2026-12-08 (9) (owner go for this Lua change): o=ID,land,<qx>,<qz>,<lx>,<lz> = ship landing probe for one ship,
-- no release (q = beach point on the map's landing hint line, l = land point behind it). Ways per ship in this order, the
-- probe stops at the kind flip ship -> inf: A web ship_controller (army:create_ship_controller, add_ships, take_control,
-- goto), B e3 waypoints (Beach_Ship pattern, final goto inland, dismount once), C planner in Python (o=ID,defend) with a
-- per-tick retake of every scripted controller (lnd2.retake). Other orders for the ship wait while A and B run. Log
-- "LND2probe:". Crash guard twai_shipland_trying.txt -> twai_shipland_bad.txt, off with twai_shipland_off.txt (cap shipland).
-- GAL2 2026-12-01 (owner go): o=ID,drop first calls change_behaviour_active("drop_siege_equipment", true): game test
-- 01.12. refused both special ability names ("invalid special ability name"); drop_siege_equipment is a toggle of the
-- UI ability bar like skirmish and fire_at_will. The two special ability names stay as fallbacks.
-- DPL1 removed 2026-12-05 (owner): the deployables probe found nothing readable (Nachtrag_DPL1) and stopped the
-- bridge at the battle start where its off file was missing; twai_dplprobe_*.txt files are no longer read.
-- GAL1 2026-11-26 (owner go): o=ID,drop = the unit lets go of the siege vehicle it holds (gallery, tower, ladder) and
-- is a normal unit again: unitcontroller:perform_special_ability("drop_siege_equipment"), the game's button "Drop siege
-- equipment" (key in the special ability list of empire.retail.dll next to dismount and board_ship, English text of
-- ability_drop_siege_equipment in local_en.pack; call form as e3_common.lua ship.uc:perform_special_ability("dismount")).
-- When the game refuses that key, abandon_artillery_engines (same button text) is tried. Log "drop A1.5 (<key>)".
-- Crash guard twai_drop_trying.txt -> twai_drop_bad.txt, off with twai_drop_off.txt (cap drop).
-- PH4 2026-11-23 (owner go): field 20 (current_special_ability, crash guard "sa") for OWN units too, cap token own_sa
-- (off with twai_own_sa_off.txt; not with twai_noextra.txt). Python reads the phalanx state instead of believing the
-- toggle. After an own ability toggle the ability is read again on the next 2 ticks and one line goes to the log:
-- "PH4: A1.3 after toggle dylans_test_2: sa=<value> (1 tick: <value>, before: <value>)". No walk attack order (owner:
-- the phalanx stays on when running).
-- F6 2026-11-22 (owner go): "calling 'perform_special_ability' on bad self (error: unit 'N' does not support this special
-- ability)" is the game refusing the key for this unit at that moment, not a wrong call: the call form is the game's own
-- (e3_common.lua: ship.uc:perform_special_ability("dismount")), and the same unit took the same key seconds before
-- (20261112_190916: A1.5 dylans_test_2 taken 19:21:21, refused 19:22:21). The call stays in pcall as before; after a
-- refusal one "F6:" line per unit and key logs what the unit does then (f6_note; off with twai_f6_off.txt).
-- SPD2 2026-11-22 (owner go): battle end line. bm:register_phase_change_callback("Complete") (the game's
-- lib_battlemanager.lua and lib_event_handler.lua use the same phase event) writes one final state at once with the line
-- end=1 just before the closing "end" line, and every later state keeps it. The cap= line carries "end" when the event is
-- registered, so Python knows that a stale state without end=1 is a pause (the battle timer stops in a pause). No winner
-- in the line: the game gives it only to a results command handler, which the bridge does not take over. No pause line:
-- the battle scripts know no real-time callback (all timers run in battle time). VictoryCountdown is only logged. Off
-- with twai_end_off.txt (no cap end, Python as before). Every callback body runs in pcall.
-- Z13z11b 2026-11-09: the kind of a ship unit is read again every tick (has_ships false = its troops are landed, owner),
-- logged "unit <id>: ship -> <kind> (troops landed)".
-- Z13z7 2026-11-09: o=ID,withdraw = unitcontroller:withdraw(true), the unit leaves the battlefield (general alone, battle
-- hopeless); own crash guard kind "withdraw" (cap withdraw).
-- Z13z4 2026-11-08 night: attack_building,<k>,<gait>,melee sets melee mode first (ram, burning a gate); teleport with an
-- optional height (walkway); 20th state field = current_special_ability of enemy units (crash guard sa).
-- Z26a 2026-11-08 evening: deployment of the siege defence. Battle phase from the game's phase events (as the game's own
-- battle scripts: bm:register_phase_change_callback("Deployment" / "Deployed")), state line phase=deploy|battle (no line
-- when the events cannot be registered or with twai_phase_off.txt). Fallback battle start: at least 3 and half of the land
-- units of one side move (not TWAI's own controlled units) for 3 ticks in a row (G13r: 4 carriers move during the whole
-- deployment). New order o=ID,teleport,<x>,<z>[,<angle>[,<width>]] = unitcontroller:teleport_to_location(v(x, z), angle,
-- width) (the game's lib_script_unit.lua, pa_prologue_capua, sc_siege_of_carthage), only while phase=deploy; crash guard
-- twai_teleport_trying.txt -> twai_teleport_bad.txt, off with twai_teleport_off.txt (cap teleport); one tick later the log
-- shows where the unit stands (position, height, bearing, width).
-- Z18p 2026-11-07 evening: new naval probe (section "Z18p naval probe"), only with twai_navalprobe_on.txt, crash guard
-- twai_naval_trying.txt -> twai_naval_bad.txt, off with twai_naval_off.txt. The old 4f naval test (default on, called
-- can_perform_special_ability, which killed the bridge in G2/G2b) is gone. The 2 s ship lines in twai_naval_log.txt have
-- five more columns (crew share, shattered, leaving, hull, sail).
-- twai_battle4f.lua (state of 2026-11-05 afternoon; Z13s 2026-11-06 evening: orders attack_building and ammo,
-- building state lines b=, siege probe and engine probe only on request; Z13t 2026-11-06 20:30: flaming ammo is
-- really called now (three ways with crash guard, see AMMO_WAYS), record mode with twai_record.txt)
-- Z13y 2026-11-07: calls from the game's own battle scripts (twai_scripts.zip): o=ID,zone,<x>,<z>[,run|walk] =
-- unitcontroller:occupy_zone(position, run) (the game puts the unit onto the wall section there and every man into a slot:
-- e3_carthage/e3_main.lua, sc_siege_of_carthage/sc_main.lua, _lib/lib_zone_manager.lua); o=ID,fire,1|0 = fire_at_will;
-- o=ID,skirmish,1|0 = change_behaviour_active("skirmish", b); MM1 2026-11-19: o=ID,melee,0|1 = set_melee (melee mode
-- only, cap melee); o=ID,guard,1|0 = guard_mode; o=ID,defend,<x>,<z>,<r> = the
-- unit goes into a game AI planner (alliance:create_ai_unit_planner(), add_units, defend_position as in
-- _lib/lib_script_ai_planner.lua), any move/attack/halt/zone/release order takes it out again. Each of these kinds has its
-- own crash guard twai_<kind>_trying.txt -> twai_<kind>_bad.txt, off by hand with twai_<kind>_off.txt; the kinds that are
-- on go to Python in the state line cap=... Ammo: change_shot_type takes the shot type key of the projectile table
-- (small_arm_flaming, small_arm_default, ...; G13u: the projectile key bowf1 and "flaming_arrow" were refused), the old
-- ways 2 and 3 are gone; a unit that refuses a shot type no longer switches flaming off for everybody.
-- Z13x 2026-11-07: siege vehicles: state lines v=<i>,<x>,<z> every 5 ticks from bm:assault_equipment():vehicle_item(i)
-- (as in the campaign script e3_armies.lua), order o=ID,occupy,<i>[,run|walk] = occupy_vehicle (e3_common.lua);
-- crash guard twai_vehicles_trying.txt -> twai_vehicles_bad.txt, off with twai_vehicles_off.txt. Ammo back to normal
-- with the unit's own default projectile: o=ID,ammo,normal,<projectile>.
-- New in Z13s:
--  * o=A1.5,attack_building,<k>[,run|walk]: unitcontroller:attack_building(bm:buildings():item(k)). With siege
--    equipment the game sets up ladders, docks the tower or rams the gate (k as in twai_stadt_ziele.txt).
--  * o=A1.10,ammo,flaming[,<projectile>]|normal: flaming missiles. No game function for it is confirmed yet: the
--    candidates (AMMO_FUNCS) are only looked up and logged once; they are called only with twai_ammo_try.txt in the
--    game folder.
--  * State lines b=<k>,<health>,<owner> for the gates and towers of twai_stadt_ziele.txt, every 5 ticks
--    (off with twai_buildings_off.txt).
--  * Siege probe only with twai_siegeprobe_on.txt (it takes AI units for 95 s); the engine probe runs only inside it and
--    no longer calls can_perform_special_ability (G2 and G2b: the bridge died right after that call, at +5 s).
-- Like twai_battle4e.lua, plus probes for siege and naval battle (section "Probes 4f" below):
--  * Siege probe: read buildings via bm:buildings(), order probe (blocked against free point),
--    unit onto the wall, as attacker attack_building on a gate, as defender onto a tower.
--    Only with a fresh twai_stadt_ziele.txt (twai_terrain.py writes it after the city is recognized).
--  * New naval probe: Row Hard, attack with and without melee, fire_at_will. Replaces the old sea test.
--  * Units in a probe do not take orders from Python.
-- From twai_battle4e.lua (state of 2026-11-05 early):
-- Like twai_battle4d.lua, plus for the tactics core (M2):
--  * Order o=A1.3,ability,<key>: unitcontroller:perform_special_ability(key). Every trigger
--    toggles (on/off); Python remembers the state.
--  * Field 19 <height>: position():get_y() in metres.
--  * Land probe M0 now only if twai_landprobe_an.txt is in the game folder (otherwise off).
-- Bridge between battle and Python. Same state line as version 4.
--
-- Compared with version 4:
--  1. Timing: every 30 ticks the log shows how many milliseconds each kind of query cost.
--  2. The seven extra fields are re-read per unit only every EXTRA_EVERY ticks.
--  3. Kind and type of a unit are read only once.
--  4. Switch: if twai_noextra.txt is in the game folder, the seven extra fields are not queried at all.
-- New in the night version:
--  5. move with facing: o=A1.3,move,<x>,<z>,run|walk,<angle>,<width>
--     Angle in degrees like bearing in the state line, width in metres (if missing, the bridge reads the
--     current width of the unit). Without an angle as before goto_location.
--  6. attack with fighting mode: o=A1.8,attack,E1.2,melee|fire
--     melee switches melee mode on (javelin cavalry ride in instead of throwing), fire switches it off.
--     Which game function can do this is tried out and written to the log once.
-- New 2026-11-04 late:
--  7. Field 18 <general>: true for the general's unit. In DeI the bodyguard is often named like a normal
--     unit (cel_boii_champions), so the general cannot be told by type. Which game function can do it
--     (is_commanding_unit, is_general, ...) is tried out and written to the log.
--
-- State line (unchanged):
--   u=<id>,<kind>,<type>,<x>,<z>,<bearing>,<men>,<routing>,<moving>,<controlled>,
--     <hidden>,<visible_to_enemy>,<under_fire>,<ammo>,<range>,<width>,<idle>,<general>
-- Orders (only for A units):
--   o=A1.3,move,<x>,<z>,run|walk[,<angle>[,<width>]]   o=A1.3,attack,E1.2[,melee|fire]
--   o=A1.3,halt   o=A1.3,release

require("lua_scripts.Battle_Script_Header")
bm = battle_manager:new(empire_battle:new())

local EXTRA_EVERY = 5     -- extra fields per unit every 5 ticks
local REPORT_EVERY = 30   -- timing report every 30 ticks into the log

local DIRS = {"", "C:/Users/Public/"}
local XDIR1_ON = true   -- XDIR1 switch: the exchange folder can be given in twai_dir.txt
if XDIR1_ON then   -- one folder per Lua state: the first where twai_log.txt opens for append (game folder, twai_dir.txt, Public)
	pcall(function()
		local cands = {""}
		local f = io.open("twai_dir.txt", "r")
		if f then
			local line = f:read("*l")
			f:close()
			line = line and (line:gsub("^%s+", ""):gsub("%s+$", "")) or ""
			if line ~= "" then
				local last = line:sub(-1)
				if last ~= "/" and last ~= "\\" then line = line .. "/" end
				cands[#cands + 1] = line
			end
		end
		for _, d in ipairs(DIRS) do if d ~= "" then cands[#cands + 1] = d end end
		for _, d in ipairs(cands) do
			local w = io.open(d .. "twai_log.txt", "a")
			if w then w:close(); DIRS = {d}; return end
		end
	end)
end
local dir = nil

local function open(name, mode)
	if dir then return io.open(dir .. name, mode) end
	for _, d in ipairs(DIRS) do
		local f = io.open(d .. name, mode)
		if f then dir = d; return f end
	end
	return nil
end

local function log(s)
	pcall(function()
		local f = open("twai_log.txt", "a")
		if f then f:write(os.date("%H:%M:%S ") .. "[battle4f] " .. tostring(s) .. "\n"); f:close() end
	end)
end

-- Call method m of object o, errors become nil. No new function per call.
local function call(o, m, a)
	local f = o[m]
	if not f then return nil end
	local ok, v
	if a == nil then ok, v = pcall(f, o) else ok, v = pcall(f, o, a) end
	if ok then return v end
	return nil
end

-- safe read of a field of a game userdata (o[m] can itself raise an error)
local function safe_call(o, m, a)
	local ok, v = pcall(call, o, m, a)
	if ok then return v end
	return nil
end

-- Timing --------------------------------------------------------------------------------
local clock = os.clock
local cost, worst_tick = {}, 0
local COST_ORDER = {"roster", "pos", "men", "bearing", "routing", "moving",
	"hidden", "visible", "missile", "ammo", "range", "width", "idle", "write", "orders"}

local function add(key, t0)
	cost[key] = (cost[key] or 0) + (clock() - t0)
end

local function report()
	local parts = {}
	local total = 0
	for _, k in ipairs(COST_ORDER) do
		local v = cost[k] or 0
		total = total + v
		parts[#parts + 1] = k .. "=" .. string.format("%.1f", v * 1000)
	end
	log(string.format("Timing %d ticks (ms): %s | sum=%.1f | longest tick=%.1f",
		REPORT_EVERY, table.concat(parts, " "), total * 1000, worst_tick * 1000))
	cost, worst_tick = {}, 0
end

-- State ------------------------------------------------------------------------------------
local tick, last_seq = 0, ""
local ai_idx, pl_idx = nil, nil
local ctrl = {}
-- WDG1 (20.12., owner go): heartbeat watchdog state. A global on purpose (the main chunk is near Lua's 200 locals limit).
-- Functions and the explanation are in the WDG1 section before read_orders.
twai_wdg = {on = true, S = 30, hb = nil, seen = false, applied = false, armed = false, fired = false, t = 0, rel = 0}
-- TK2 (21.12., owner go): two-step takeover state, also a global (200 locals limit). Functions and the explanation are in the TK2
-- section before the WDG1 section.
twai_tk2 = {on = true, N = 2, held = {}, ids = {}, n = 0, chk = nil, errlog = nil}
local attack_way = nil
local no_extra = false

local function sides()
	if ai_idx then return end
	local la = safe_call(bm, "local_alliance")
	pl_idx = (tostring(la) == "2") and 2 or 1
	ai_idx = (pl_idx == 1) and 2 or 1
	log("local_alliance=" .. tostring(la) .. " ai_alliance=" .. ai_idx)
end

-- roster: id -> {side, a, u, kind, typ, slot, extra = {7 texts}}
local roster, order, known = {}, {}, {}

local function army_of(side, a)
	return bm:alliances():item(side == "A" and ai_idx or pl_idx):armies():item(a)
end

local function pos_of(u)
	local p = safe_call(u, "position")
	if not p then return nil end
	return safe_call(p, "get_x"), safe_call(p, "get_z")
end

local function kind_of(u)
	if safe_call(u, "has_ships") then return "ship" end
	if safe_call(u, "is_cavalry") then return "cav" end
	if safe_call(u, "is_infantry") then return "inf" end
	return "other"
end

local NIL7 = {"nil", "nil", "nil", "nil", "nil", "nil", "nil"}

-- Recognize the general: the first function that returns true for a unit is remembered.
local GENERAL_FUNCS = {"is_commanding_unit", "is_general", "is_commander", "has_commander", "is_character"}
local general_way = nil
local general_probe_logged = false
-- NG1 fix 14.12. (owner go, log only): ask each new unit for the general's rally/inspire abilities. Body in section
-- "NG1 fix probe" below (it needs newcall); crash guard kind ng1probe, off with twai_ng1probe_off.txt.
local NG1_PROBE_ON = true
local ng1_probe = nil
local ng1_ok = nil   -- NG1 fix 14.12. (b): true when the ability check gave a real answer in this battle (cap gen_sa)

local function general_of(id, u)
	if general_way then
		return tostring(safe_call(u, general_way) == true)
	end
	local seen = {}
	local any_bool = false
	for _, name in ipairs(GENERAL_FUNCS) do
		local v = safe_call(u, name)
		seen[#seen + 1] = name .. "=" .. tostring(v)
		if type(v) == "boolean" then any_bool = true end
		if v == true then
			general_way = name
			log("General recognized with unit:" .. name .. "() at " .. id)
			return "true"
		end
	end
	if not general_probe_logged then
		general_probe_logged = true
		log("General probe " .. id .. ": " .. table.concat(seen, " "))
	end
	return any_bool and "false" or "nil"
end

local function update_roster()
	local alls = bm:alliances()
	for _, side in ipairs({{"A", ai_idx}, {"E", pl_idx}}) do
		local armies = alls:item(side[2]):armies()
		for a = 1, armies:count() do
			local key = side[1] .. a
			local units = armies:item(a):units()
			local n = units:count()
			if known[key] == nil or n > known[key].count then
				local first = known[key] == nil
				known[key] = known[key] or {count = 0, next = 1}
				for k = 1, n do
					local u = units:item(k)
					local x, z = pos_of(u)
					local dup = false
					if not first and x then
						for _, id in ipairs(order) do
							local e = roster[id]
							if e.side == side[1] and e.a == a then
								local ex, ez = pos_of(e.u)
								if ex and math.abs(ex - x) < 2 and math.abs(ez - z) < 2 then dup = true; break end
							end
						end
					end
					if not dup then
						local id = key .. "." .. known[key].next
						known[key].next = known[key].next + 1
						roster[id] = {side = side[1], a = a, u = u, kind = kind_of(u),
							typ = tostring(safe_call(u, "type")), slot = #order % EXTRA_EVERY, extra = NIL7,
							gen = general_of(id, u)}
						order[#order + 1] = id
						if NG1_PROBE_ON and ng1_probe then pcall(ng1_probe, id, u, roster[id].typ) end
						if not first then log("new unit " .. id .. " " .. roster[id].typ) end
					end
				end
				if not first then log("army " .. key .. " grew from " .. known[key].count .. " to " .. n) end
			end
			if known[key].count ~= n then known[key].count = n end
		end
	end
end

local function find(id)
	local e = roster[id or ""]
	if not e then return nil end
	return army_of(e.side, e.a), e.u
end

local function numstr(v)
	if type(v) == "number" then return string.format("%.0f", v) end
	return "nil"
end

local function timed(key, u, m, a)
	local t0 = clock()
	local v = safe_call(u, m, a)
	add(key, t0)
	return v
end

local function read_extra(u, foe)
	return {
		tostring(timed("hidden", u, "is_hidden")),
		tostring(foe and timed("visible", u, "is_visible_to_alliance", foe)),
		tostring(timed("missile", u, "is_under_missile_attack")),
		numstr(timed("ammo", u, "ammo_left")),
		numstr(timed("range", u, "missile_range")),
		numstr(timed("width", u, "ordered_width")),
		tostring(timed("idle", u, "is_idle")),
	}
end

local building_lines = nil   -- Z13s: function returning the b= lines (set further down, after the siege section)
local caps_line = nil        -- Z13y: function returning the cap= line (set further down, before exec)
local vehicle_lines = nil    -- Z13x: function returning the v= lines (siege vehicles, set further down)
local bphase = "?"           -- Z26a: "deploy" until the battle starts, then "battle"; "?" = unknown (no phase line, no teleport)
local bend = {on = false, done = nil}   -- SPD2: on = phase event Complete registered (cap end); done = "1" once the battle is over
local sa_read = nil          -- Z13z4: function(id, u) -> current special ability of an enemy unit (set after newcall)
-- PH4: own units' current special ability in field 20 too (cap own_sa, off with twai_own_sa_off.txt or twai_noextra.txt);
-- due[id] = read-back after an own ability toggle (2 ticks, one log line). One local table (the chunk's local limit).
local ownsa = {on = nil, due = {}}

function ownsa.ok()
	if ownsa.on == nil then
		ownsa.on = true
		pcall(function() local r = open("twai_own_sa_off.txt", "r"); if r then r:close(); ownsa.on = false end end)
		log("PH4: own units' special ability in the state " .. (ownsa.on and "on (cap own_sa)" or "off (twai_own_sa_off.txt)"))
	end
	return ownsa.on and not no_extra
end

-- after a toggle in tick T (exec runs after write_state): read again in T+1 and T+2, log once in T+2
function ownsa.back(id, e, u)
	local d = ownsa.due[id]
	if not d or d.at >= tick then return end
	local sv = sa_read(id, u)
	e.sa = sv
	d.n = d.n + 1
	if d.n < 2 then d.first = sv; return end
	ownsa.due[id] = nil
	log(string.format("PH4: %s after toggle %s: sa=%s (1 tick: %s, before: %s)", tostring(id), tostring(d.key),
		tostring(sv), tostring(d.first), tostring(d.before)))
end

function ownsa.mark(id, key)
	if string.sub(tostring(id), 1, 1) ~= "A" or not ownsa.ok() then return end
	local e = roster[id]
	ownsa.due[id] = {key = key, at = tick, n = 0, before = e and e.sa or "nil"}
end
local ship_probe = nil       -- Z13z11e: function(id, e, u) logging the game AI's move target of a ship with a planner (set after planners)

local function write_state()
	local out = {"tick=" .. tick, "last_seq=" .. last_seq, "ai=" .. ai_idx}
	if bphase ~= "?" then out[#out + 1] = "phase=" .. bphase end
	if twai_wdg and twai_wdg.rel > 0 then out[#out + 1] = "wd=" .. twai_wdg.rel end   -- WDG1: watchdog releases so far (Python sends its orders again)
	if caps_line then
		local okc, cl = pcall(caps_line)
		if okc and cl then out[#out + 1] = cl end
	end
	local alls = bm:alliances()
	local ai_all = safe_call(alls, "item", ai_idx)
	local pl_all = safe_call(alls, "item", pl_idx)
	local slot_now = tick % EXTRA_EVERY
	for _, id in ipairs(order) do
		local e = roster[id]
		local u = e.u
		local t0 = clock()
		if e.kind == "ship" and ship_probe then
			local okp, perr = pcall(ship_probe, id, e, u)
			if not okp then
				log("ship probe failed (" .. tostring(perr) .. "), switched off")
				ship_probe = nil
			end
		end
		if e.kind == "ship" then
			-- Z13z11b (owner 09.11. 20:00: the troops are unloaded when the unit is no longer a ship but a land unit): the kind
			-- of a ship is read again every tick (the same calls as at the start), a change is logged and written
			local okk, k = pcall(kind_of, u)
			if okk and k and k ~= "ship" then
				log("unit " .. id .. ": ship -> " .. k .. " (troops landed)")
				e.kind = k
			end
		end
		local x, z = pos_of(u)
		local y = nil
		local pp = safe_call(u, "position")
		if pp then y = safe_call(pp, "get_y") end
		add("pos", t0)
		local men = timed("men", u, "number_of_men_alive")
		if not x then x, z, men = 0, 0, 0 end
		local bearing = timed("bearing", u, "bearing")
		local routing = timed("routing", u, "is_routing")
		local moving = timed("moving", u, "is_moving")
		if not no_extra and (e.extra == NIL7 or e.slot == slot_now) then
			e.extra = read_extra(u, e.side == "A" and pl_all or ai_all)
			-- Z13z4: 20th field = current special ability of enemy units (testudo, phalanx ...), under crash guard "sa"
			-- PH4: own units too (cap own_sa; the phalanx toggle is read back instead of believed)
			if sa_read and (e.side ~= "A" or ownsa.ok()) then
				local oks, sv = pcall(sa_read, id, u)
				e.sa = oks and sv or "nil"
			end
		end
		if ownsa.due[id] and sa_read then   -- PH4: read-back after an own toggle (2 ticks, one log line)
			local okb, errb = pcall(ownsa.back, id, e, u)
			if not okb then ownsa.due[id] = nil; log("PH4: read-back failed for " .. id .. " (" .. tostring(errb) .. ")") end
		end
		local x7 = e.extra
		out[#out + 1] = string.format("u=%s,%s,%s,%.1f,%.1f,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s",
			id, e.kind, e.typ, x, z, tostring(bearing), tostring(men), tostring(routing), tostring(moving),
			ctrl[id] and "1" or "0", x7[1], x7[2], x7[3], x7[4], x7[5], x7[6], x7[7], e.gen or "nil",
			type(y) == "number" and string.format("%.1f", y) or "nil", e.sa or "nil")
	end
	if building_lines then
		local okb, bl = pcall(building_lines)
		if okb and bl then for _, l in ipairs(bl) do out[#out + 1] = l end end
	end
	if vehicle_lines then
		local okv, vl = pcall(vehicle_lines)
		if okv and vl then for _, l in ipairs(vl) do out[#out + 1] = l end end
	end
	if bend.done then out[#out + 1] = "end=" .. bend.done end   -- SPD2: battle over, just before the closing line
	out[#out + 1] = "end"
	local t0 = clock()
	local f = open("twai_state.txt", "w")
	if f then f:write(table.concat(out, "\n") .. "\n"); f:close() end
	add("write", t0)
end

-- Orders ----------------------------------------------------------------------------------------
local function get_ctrl(id)
	if ctrl[id] then return ctrl[id] end
	if string.sub(id, 1, 1) ~= "A" then return nil end
	local army, u = find(id)
	if not u then return nil end
	local uc = army:create_unit_controller()
	uc:add_units(u)
	uc:take_control()
	ctrl[id] = uc
	return uc
end

local function do_attack(uc, t)
	local ways = {
		{"(t,true,true)", function() uc:attack_unit(t, true, true) end},
		{"(t)", function() uc:attack_unit(t) end},
	}
	for _, w in ipairs(ways) do
		if attack_way == nil or attack_way == w[1] then
			local ok, err = pcall(w[2])
			if ok then
				if attack_way == nil then attack_way = w[1]; log("attack_unit works as " .. w[1]) end
				return true
			end
			log("attack_unit" .. w[1] .. " failed: " .. tostring(err))
		end
	end
	return false
end

-- Z13s: attack on a building (wall piece, gate). The way that works is remembered (like attack_unit).
local abuild_way = nil

local function do_attack_building(uc, b, k)
	local ways = {
		{"(b)", function() uc:attack_building(b) end},
		{"(b,true)", function() uc:attack_building(b, true) end},
	}
	for _, w in ipairs(ways) do
		if abuild_way == nil or abuild_way == w[1] then
			local ok, err = pcall(w[2])
			if ok then
				if abuild_way == nil then abuild_way = w[1]; log("attack_building works as " .. w[1] .. " (building " .. tostring(k) .. ")") end
				return true
			end
			log("attack_building" .. w[1] .. " failed: " .. tostring(err))
		end
	end
	return false
end

-- Z13t: flaming missiles. From the game scripts (twai_scripts.zip, 06.11.): the multiplayer siege layouts give archers
-- special_ability flaming_arrows_ability and shot_type flaming_arrow, and the unitcontroller has change_shot_type
-- (found in the game 06.11. 19:08). No game script calls either, so the bridge has three ways and keeps the first
-- one that raises no error (twai_ammo_way.txt with 1, 2 or 3 picks the way to start with).
-- Crash guard: before the first call of a way its name goes to twai_ammo_trying.txt, afterwards the file is emptied.
-- If a battle starts with a name in that file, that way killed the bridge last time: it is written to
-- twai_ammo_bad.txt and never tried again. Everything off: twai_ammo_off.txt.
-- Z13y: G13u (09:37:43) showed that change_shot_type checks its argument against the shot types of the unit ("unit '10'
-- does not support this shot type" for bowf1 and for flaming_arrow; flaming_arrows_ability is no ability name in DeI).
-- The argument is the shot type key of the projectile (projectile_shot_type_enum: small_arm_default, small_arm_flaming,
-- small_arm_heavy, small_arm_poison, small_arm_whistling, small_arm_extended, artillery_*); Python sends it in place of
-- the projectile, also for the way back.
local AMMO_WAYS = {
	{name = "change_shot_type(<shot type>)",
	 on = function(uc, shot) uc:change_shot_type(shot) end,
	 off = function(uc, shot) uc:change_shot_type(shot or "small_arm_default") end},
}
local ammo = {checked = false, off = false, way = nil, bad = {}, tested = {}, state = {}, unit_bad = {}, fails = 0}

local function ammo_mark(txt)
	pcall(function() local w = open("twai_ammo_trying.txt", "w"); if w then w:write(txt); w:close() end end)
end

local function ammo_setup()
	ammo.checked = true
	pcall(function() local r = open("twai_ammo_off.txt", "r"); if r then r:close(); ammo.off = true end end)
	pcall(function()
		local r = open("twai_ammo_bad.txt", "r")
		if r then for l in r:lines() do ammo.bad[l] = true end; r:close() end
	end)
	local first = 1
	pcall(function()
		local r = open("twai_ammo_way.txt", "r")
		if r then first = tonumber(string.match(r:read("*a") or "", "%d")) or 1; r:close() end
	end)
	if first < 1 or first > #AMMO_WAYS then first = 1 end
	ammo.first = first
	local bad = {}
	for k in pairs(ammo.bad) do bad[#bad + 1] = k end
	log("Ammo: " .. (ammo.off and "OFF (twai_ammo_off.txt)" or ("ways from " .. first .. ": " ..
		AMMO_WAYS[first].name .. (#bad > 0 and (" | never again: " .. table.concat(bad, "; ")) or ""))))
end

local function set_ammo(id, uc, mode, shot)
	if not ammo.checked then ammo_setup() end
	if ammo.off then return "ok" end
	local want = (mode == "flaming")
	if (ammo.state[id] or false) == want then return "ok" end
	local w = AMMO_WAYS[1]
	if not want then
		if not ammo.state[id] then ammo.state[id] = false; return "ok" end
		local ok, err = pcall(function() w.off(uc, shot) end)
		ammo.state[id] = false
		if ok then log("Ammo " .. id .. " normal (" .. tostring(shot or "small_arm_default") .. ")"); return "ok" end
		log("Ammo " .. id .. " back to " .. tostring(shot) .. " FAILED: " .. tostring(err))
		return "ammo normal failed: " .. tostring(err)
	end
	shot = shot or "small_arm_flaming"
	if ammo.unit_bad[id] then return "unit " .. id .. " refused a shot type before" end
	if ammo.bad[w.name] then ammo.off = true; return "ammo way in twai_ammo_bad.txt" end
	local fresh = not ammo.tested[1]
	if fresh then ammo_mark(w.name); log("Ammo try " .. w.name .. " on " .. id .. " (" .. shot .. ")") end
	local ok, err = pcall(function() w.on(uc, shot) end)
	if fresh then ammo_mark(""); ammo.tested[1] = true end
	if ok then
		if not ammo.way then ammo.way = 1; log("Ammo: flaming works without error as " .. w.name .. " (" .. shot ..
			"; check in the game whether the unit really shoots fire)") end
		ammo.state[id] = true
		log("Ammo " .. id .. " flaming (" .. shot .. ")")
		return "ok"
	end
	ammo.unit_bad[id] = true
	ammo.fails = ammo.fails + 1
	log("Ammo " .. id .. " " .. shot .. " failed: " .. tostring(err))
	if not ammo.way and ammo.fails >= 3 then
		ammo.off = true
		log("Ammo: the first 3 units all refused flaming, flaming orders are ignored for the rest of the battle")
	end
	return "ammo failed: " .. tostring(err)
end

-- Melee mode: which function exists is tried out the first time and remembered.
-- melee_way = name of the function, or false if none works.
local melee_way = nil
local MELEE_FUNCS = {"melee", "set_melee_mode", "change_melee_mode", "melee_mode"}
local melee_state = {}   -- id -> last mode set, so that not every order calls the function

local function set_melee(id, uc, on)
	if melee_way == false then return end
	if melee_state[id] == on then return end
	if melee_way then
		local ok = pcall(uc[melee_way], uc, on)
		if ok then melee_state[id] = on end
		return
	end
	for _, name in ipairs(MELEE_FUNCS) do
		local ok, f = pcall(function() return uc[name] end)
		if ok and f then
			local ok2, err = pcall(f, uc, on)
			if ok2 then
				melee_way = name
				melee_state[id] = on
				log("Melee mode works with unitcontroller:" .. name .. "(bool)")
				return
			end
			log("Melee mode " .. name .. " failed: " .. tostring(err))
		end
	end
	melee_way = false
	log("Melee mode: no function found (" .. table.concat(MELEE_FUNCS, ", ") .. ")")
end

-- March with facing: goto_location_angle_width, otherwise goto_location.
local angle_way = nil   -- nil = not tried yet, true = works, false = does not work

local function do_move(id, uc, v, run, angle, width)
	if angle and angle_way ~= false then
		if not width then
			local _, u = find(id)
			width = u and safe_call(u, "ordered_width")
			if type(width) ~= "number" or width <= 0 then width = nil end
		end
		if width then
			local ok, err = pcall(function() uc:goto_location_angle_width(v, angle, width, run) end)
			if ok then
				if angle_way == nil then
					angle_way = true
					log(string.format("goto_location_angle_width works (first order %s angle %.0f width %.0f)",
						id, angle, width))
				end
				return
			end
			if angle_way == nil then log("goto_location_angle_width failed: " .. tostring(err)) end
			angle_way = false
		end
	end
	uc:goto_location(v, run)
end

-- Z13y: new kinds of calls, each with its own crash guard (see the header). A kind whose first 3 calls all raise an error
-- is off for the rest of the battle (Python sees it in the cap= line and falls back to the old orders).
local NEW_KINDS = {"zone", "fire", "skirmish", "guard", "planner", "teleport", "sa", "withdraw", "rout", "melee", "drop", "shipland"}   -- Z26a: teleport; Z13z4: sa; Z13z7: withdraw; R1: rout; MM1: melee; GAL1: drop; LND1 fix 08.12. (4): shipland
NEW_KINDS[#NEW_KINDS + 1] = "planprobe"   -- PLANPROBE 13.12.: crash guard only, not in the cap= line (Python has no use for it)
NEW_KINDS[#NEW_KINDS + 1] = "mapfp"   -- VIL1 fix 15.12.: building fingerprint, crash guard only, not in the cap= line
NEW_KINDS[#NEW_KINDS + 1] = "ng1probe"   -- NG1 fix 14.12.: ability probe, crash guard only, not in the cap= line
NEW_KINDS[#NEW_KINDS + 1] = "loose"   -- LSF1 21.12.: o=ID,loose,1|0 = change_formation_spacing, in the cap= line after end (Python: missiles outside)
local newk = {}

local function newk_setup()
	for _, k in ipairs(NEW_KINDS) do
		local g = {off = false, tested = false, works = false, fails = 0, why = nil}
		newk[k] = g
		pcall(function() local r = open("twai_" .. k .. "_off.txt", "r"); if r then r:close(); g.off = true; g.why = "twai_" .. k .. "_off.txt" end end)
		pcall(function() local r = open("twai_" .. k .. "_bad.txt", "r"); if r then r:close(); g.off = true; g.why = "twai_" .. k .. "_bad.txt" end end)
		pcall(function()
			local r = open("twai_" .. k .. "_trying.txt", "r")
			if r then
				local t = r:read("*a") or ""
				r:close()
				if t ~= "" then
					g.off = true
					g.why = "its first call killed the bridge last time: " .. t
					local w = open("twai_" .. k .. "_bad.txt", "w")
					if w then w:write(t); w:close() end
					local e = open("twai_" .. k .. "_trying.txt", "w")
					if e then e:close() end   -- emptied: deleting twai_<kind>_bad.txt is enough to try again
				end
			end
		end)
	end
	local on, off = {}, {}
	for _, k in ipairs(NEW_KINDS) do
		if newk[k].off then off[#off + 1] = k .. " (" .. tostring(newk[k].why) .. ")" else on[#on + 1] = k end
	end
	log("Z13y calls on: " .. (#on > 0 and table.concat(on, " ") or "-") .. (#off > 0 and (" | off: " .. table.concat(off, "; ")) or ""))
end

local function newk_mark(k, txt)
	pcall(function() local w = open("twai_" .. k .. "_trying.txt", "w"); if w then w:write(txt); w:close() end end)
end

-- fn under the crash guard of kind k; returns "ok" or the problem
local function newcall(k, id, label, fn)
	if not newk[k] then newk_setup() end
	local g = newk[k]
	if g.off then return k .. " is off: " .. tostring(g.why) end
	local fresh = not g.tested
	if fresh then newk_mark(k, label .. " on " .. id) end
	local ok, err = pcall(fn)
	if fresh then newk_mark(k, ""); g.tested = true end
	if ok then
		if not g.works then g.works = true; log("Z13y " .. k .. ": " .. label .. " works (first call on " .. id .. ")") end
		return "ok"
	end
	if not g.works then
		g.fails = g.fails + 1
		if g.fails >= 3 then
			g.off = true
			g.why = "the first 3 calls failed: " .. tostring(err)
			log("Z13y " .. k .. " off for this battle: " .. g.why)
		end
	end
	return label .. " failed: " .. tostring(err)
end

caps_line = function()
	if not newk.zone then newk_setup() end
	local on = {}
	if not ammo.off then on[#on + 1] = "shot" end
	for _, k in ipairs(NEW_KINDS) do if not newk[k].off and k ~= "planprobe" and k ~= "mapfp" and k ~= "ng1probe" and k ~= "loose" then on[#on + 1] = k end end
	if bend.on then on[#on + 1] = "end" end   -- SPD2: the bridge writes end=1 when the battle is over
	if not newk.sa.off and ownsa.ok() then on[#on + 1] = "own_sa" end   -- PH4: field 20 for own units too
	if NG1_PROBE_ON and ng1_ok and ng1_ok() then on[#on + 1] = "gen_sa" end   -- NG1 fix 14.12. (b): gen flag from the ability
	if not newk.loose.off then on[#on + 1] = "loose" end   -- LSF1 21.12.: last, the older cap tests keep their order
	return "cap=" .. table.concat(on, ",")
end

-- NG1 fix 14.12. (b), owner go: the general flag by ability. Game test 20261214_224408: can_perform_special_ability
-- (com_rally / com_inspire_unit) was true exactly for the 4 generals (also a reinforcement general A1.9, not its first
-- unit) and false for all 96 other units; is_behaviour_active was always false, has_special_ability always nil. So the
-- check asks can_perform_special_ability only, for EVERY new unit (no cap on the check), and sets roster[id].gen =
-- "true" (field 18 of the u= line) for a unit that has one of the two abilities. Log: one line per general found
-- ("NG1: general by ability"), at most NG1_PROBE_VERBOSE short probe lines per battle. ng1_ok() turns cap gen_sa on once
-- the call returned a real boolean (true or false) and the kind is not off: then Python takes the flag as the proof.
-- Kind ng1probe guards the first call: can_perform_special_ability killed the bridge in G2/G2b ("at +5 s"), so
-- twai_ng1probe_trying.txt is set before the first call and kept NG1_PROBE_HOLD ticks (cleared from the bridge tick, as
-- mapfp); a stop in that time leaves the marker, the next load turns the check off (twai_ng1probe_bad.txt).
-- NG1 fix 15.12. (owner: a general has rally and/or inspire, sometimes only one, sometimes something else): every
-- commander ability com_* of the game data (twai_abilities_*.json, 28 keys; no unit type carries one, they come from the
-- character), rally and inspire first. Any one true marks the general; the loop stops at the first hit.
local NG1_KEYS = {"com_rally", "com_inspire_unit", "com_inspire_group", "com_rally_and_inspire", "com_rally_position",
	"com_battle_rhythm", "com_brace", "com_fast_charge", "com_force_concentration", "com_into_the_breach", "com_loyalty",
	"com_presence", "com_pride", "com_push", "com_raise_banner", "com_relentless", "com_second_wind",
	"com_second_wind_group", "com_shock_and_awe", "com_spirit", "com_taunt", "com_taunt_group", "com_the_fear",
	"com_the_fear_group", "com_unity", "com_war_cry", "com_war_cry_group", "com_we_stand_and_fight"}
local NG1_PROBE_VERBOSE = 10
local NG1_PROBE_HOLD = 10
local ng1_lines, ng1_answered, ng1_hold = 0, false, nil

-- bridge tick: the bridge ran on NG1_PROBE_HOLD ticks after the first probe call, marker cleared
local function ng1_hold_tick()
	if ng1_hold and tick >= ng1_hold then ng1_hold = nil; newk_mark("ng1probe", "") end
end

ng1_ok = function()
	return ng1_answered and newk.ng1probe ~= nil and not newk.ng1probe.off
end

ng1_probe = function(id, u, typ)
	if not newk.ng1probe then newk_setup() end
	local g = newk.ng1probe
	if g.off then return end
	if not g.tested then   -- first call: own marker held NG1_PROBE_HOLD ticks (newcall would clear it at once)
		g.tested = true
		newk_mark("ng1probe", "NG1probe from " .. id .. " at tick " .. tick)
		ng1_hold = tick + NG1_PROBE_HOLD
	end
	newcall("ng1probe", id, "NG1probe", function()
		local vals, hit = {}, nil
		for _, k in ipairs(NG1_KEYS) do   -- every new unit: the check itself is never capped
			local v = safe_call(u, "can_perform_special_ability", k)
			if v == true or v == false then ng1_answered = true end
			if v == true and not hit then hit = k end
			vals[#vals + 1] = k .. "=" .. tostring(v)
			if hit then break end   -- NG1 fix 15.12.: one ability is enough
		end
		if hit then
			if roster[id] then roster[id].gen = "true" end
			log("NG1: general by ability " .. id .. " " .. tostring(typ) .. " (" .. hit .. ")")
		end
		if ng1_lines < NG1_PROBE_VERBOSE then   -- only the log lines are capped
			ng1_lines = ng1_lines + 1
			log("NG1probe " .. id .. " " .. tostring(typ) .. ": " .. table.concat(vals, " "))
		end
	end)
end

local function zvec(x, z, y)
	local v = battle_vector:new()
	v:set(x, y or 0, z)
	return v
end

-- Z13z4: unit:current_special_ability() (method table of battle.unit in empire.retail.dll) for enemy units; first call
-- under the crash guard twai_sa_trying.txt; the value goes out as text without commas or spaces
sa_read = function(id, u)
	local v = nil
	local r = newcall("sa", id, "current_special_ability", function() v = u:current_special_ability() end)
	if r ~= "ok" then return "nil" end
	if v == nil or v == false then return "-" end
	local t = tostring(v)
	t = string.gsub(t, "[,%s=]", "_")
	if t == "" then return "-" end
	return string.sub(t, 1, 60)
end

-- Z13y: game AI planner (wall mode "planner" in Python). Fix 09.12.: ONE planner for the AI alliance, created on the
-- first defend order and reused (add_units per unit, remove_units on drop). Session 20261208_111206 made about 6 planners
-- and every own land unit walked to a game AI point. planners[id] = true while the unit is with the planner.
local planners = {}
local the_planner = nil
local retake_bad = false
local retake_res = {}   -- LND2probe watch 12.12. (log only): id -> tick of the last retake (positive = ok, negative = failed)
-- PLANPROBE 13.12. (LND1 fix, owner go): planner probe behind twai_planprobe.txt, functions after probe_busy below.
-- army = ids held by the second planner (variant own_army); planner_retake leaves them alone while held.
local pp = {read = false, v = nil, first = false, ships = {}, army = nil, p2 = nil, t2 = nil,
	ARMY_R = 300, HOLD_S = 120}

-- after every planner call: each unit TWAI still scripts (ctrl[], not with the planner) is taken back by its controller
local function planner_retake()
	for cid, c in pairs(ctrl) do
		if not planners[cid] and not (pp.army and pp.army[cid]) then
			local ok, err = pcall(function() c:take_control() end)
			retake_res[cid] = ok and tick or -tick
			if not ok and not retake_bad then
				retake_bad = true
				log("planner: take_control back failed on " .. tostring(cid) .. ": " .. tostring(err))
			end
		end
	end
end

local function planner_drop(id)
	if not planners[id] then return end
	planners[id] = nil
	local _, u = find(id)
	if u and the_planner then pcall(function() the_planner:remove_units(u) end) end
	planner_retake()
	log("planner " .. id .. ": back to TWAI")
end

-- Z13z11e (owner 09.11. 20:27: "can we read which order the ship got to unload the troops"): the game AI's own order is
-- not visible to scripts, but ordered_position (the unit's current move target, as lib_script_unit reads it) is. While a
-- ship is with a planner it is read every tick and logged whenever it moves by 3 m or more, with the ship's place, bearing
-- and is_moving: the log then shows where and how the game AI sails the ship to land its troops.
ship_probe = function(id, e, u)
	if not planners[id] then
		e.op_x = nil
		return
	end
	local v = u:ordered_position()
	local ox, oz = v:get_x(), v:get_z()
	if e.op_x and math.abs(ox - e.op_x) < 3 and math.abs(oz - e.op_z) < 3 then return end
	local first = e.op_x == nil
	e.op_x, e.op_z = ox, oz
	local x, z = pos_of(u)
	log(string.format("ship %s with the planner: %s ordered_position (%.1f,%.1f), ship at (%.1f,%.1f), bearing %s, moving %s",
		id, first and "first" or "new", ox, oz, x or 0, z or 0, tostring(safe_call(u, "bearing")),
		tostring(safe_call(u, "is_moving"))))
end

local function planner_defend(id, uc, x, z, r)
	local _, u = find(id)
	if not u then return "unknown unit" end
	local okm, mv = pcall(pp.mv, id)   -- PLANPROBE 13.12.: variant move and a ship: move_to_position in pp.hand
	mv = okm and mv
	local res = newcall("planner", id, "planner defend_position", function()
		if not the_planner then
			the_planner = bm:alliances():item(ai_idx):create_ai_unit_planner()
			log("planner: one AI unit planner for the alliance created (first unit " .. id .. ")")
		end
		if not planners[id] then
			uc:take_control()
			the_planner:add_units(u)
			planners[id] = true
		end
		if not mv then the_planner:defend_position(zvec(x, z), r) end
		planner_retake()
	end)
	if res == "ok" then
		local okh, moved = pcall(pp.hand, id, x, z, mv)
		if not okh then log("PLANPROBE: hand-over " .. id .. " err: " .. tostring(moved)) end
		if mv and not (okh and moved) then   -- the move failed: the ship gets the normal defend order
			local okd, errd = pcall(function() the_planner:defend_position(zvec(x, z), r) end)
			log("PLANPROBE: " .. id .. " fallback defend_position " .. (okd and "ok" or ("err: " .. tostring(errd))))
		end
	end
	return res
end

local PLANNER_OUT = {move = true, attack = true, halt = true, zone = true, attack_building = true, occupy = true}

-- Z26a: battle phase -----------------------------------------------------------------------------------------------
local phase_run = {n = 0}   -- ticks in a row with the movement fallback condition
local tp_check = {}         -- id -> {x, z, a, w, t}: teleported, report its place one tick later

local function phase_setup()
	local off = false
	pcall(function() local r = open("twai_phase_off.txt", "r"); if r then r:close(); off = true end end)
	if off then
		log("Phase: off (twai_phase_off.txt): no phase line, no teleport, Python starts by movement as before")
		return
	end
	local ok, err = pcall(function()
		bm:register_phase_change_callback("Deployment", function()
			if bphase ~= "battle" then bphase = "deploy" end
			log("Phase: Deployment (tick " .. tick .. ")")
		end)
		bm:register_phase_change_callback("Deployed", function()
			if bphase ~= "battle" then log("Phase: Deployed = battle start (tick " .. tick .. ")") end
			bphase = "battle"
		end)
	end)
	if ok then
		bphase = "deploy"
		log("Phase: events Deployment/Deployed registered, phase=deploy until the battle starts")
	else
		log("Phase: register_phase_change_callback failed (" .. tostring(err) .. "): no phase line, no teleport")
	end
end

-- SPD2: battle end (see the header). The phase event "Complete" comes when the battle is over; the callback writes the
-- final state at once (the timer may not tick again) and marks every later state with end=1. Callbacks run in pcall:
-- an error in them would stop the game's other phase callbacks.
local function end_setup()
	local off = false
	pcall(function() local r = open("twai_end_off.txt", "r"); if r then r:close(); off = true end end)
	if off then
		log("SPD2: end line off (twai_end_off.txt): no cap end, Python treats a stale state as before")
		return
	end
	local ok, err = pcall(function()
		bm:register_phase_change_callback("VictoryCountdown", function()
			pcall(function() log("SPD2: phase VictoryCountdown (tick " .. tick .. "): a side has won, no end line yet") end)
		end)
		bm:register_phase_change_callback("Complete", function()
			pcall(function()
				if bend.done then return end
				bend.done = "1"
				log("SPD2: phase Complete (tick " .. tick .. "): battle over, final state with end=1")
				local okw, errw = pcall(write_state)
				if not okw then log("SPD2: final state failed (" .. tostring(errw) .. "), the next tick writes end=1") end
			end)
		end)
	end)
	if ok then
		bend.on = true
		log("SPD2: phase event Complete registered, cap end (end=1 when the battle is over)")
	else
		log("SPD2: register_phase_change_callback failed (" .. tostring(err) .. "): no cap end")
	end
end

-- fallback: the battle runs when at least 3 and half of the land units of one side move for 3 ticks in a row (units under
-- TWAI's control do not count: they only move on TWAI's orders)
local function phase_tick()
	if bphase ~= "deploy" then return end
	local n, m = {A = 0, E = 0}, {A = 0, E = 0}
	for _, id in ipairs(order) do
		local e = roster[id]
		if e.kind ~= "ship" and not ctrl[id] then
			local men = safe_call(e.u, "number_of_men_alive")
			if type(men) == "number" and men > 0 then
				n[e.side] = n[e.side] + 1
				if safe_call(e.u, "is_moving") == true then m[e.side] = m[e.side] + 1 end
			end
		end
	end
	local go = nil
	for _, s in ipairs({"A", "E"}) do
		if m[s] >= 3 and m[s] * 2 >= n[s] then go = s end
	end
	if go then phase_run.n = phase_run.n + 1 else phase_run.n = 0 end
	if phase_run.n >= 3 then
		bphase = "battle"
		log("Phase: battle start by movement at tick " .. tick .. " (" .. m[go] .. " of " .. n[go] .. " " .. go ..
			" land units move; no Deployed event seen)")
	end
end

local function teleport_report()
	for id, c in pairs(tp_check) do
		if tick >= c.t + 1 then
			tp_check[id] = nil
			local _, u = find(id)
			if u then
				local x, z = pos_of(u)
				local p = safe_call(u, "position")
				local y = p and safe_call(p, "get_y")
				log(string.format("Teleport %s: asked (%.1f, %.1f) angle %.0f width %.1f height %s -> now (%s, %s) height %s bearing %s width %s",
					id, c.x, c.z, c.a, c.w, c.y and string.format("%.1f", c.y) or "0", numstr(x), numstr(z),
					type(y) == "number" and string.format("%.1f", y) or "nil",
					numstr(safe_call(u, "bearing")), numstr(safe_call(u, "ordered_width"))))
			end
		end
	end
end

local function do_teleport(id, uc, f)
	if bphase ~= "deploy" then return "teleport refused (phase " .. bphase .. "): only during the deployment" end
	local x, z, a, w, y = tonumber(f[3]), tonumber(f[4]), tonumber(f[5]), tonumber(f[6]), tonumber(f[7])
	if not x or not z then return "bad coords" end
	local _, u = find(id)
	if not a then a = safe_call(u, "bearing") end
	if not w or w <= 0 then w = safe_call(u, "ordered_width") end
	if type(a) ~= "number" or type(w) ~= "number" then return "teleport: no angle or width" end
	-- Z13z4: optional 7th field = height (G13w3: with height 0 every walkway teleport landed on the ground, 2.0 m)
	local r = newcall("teleport", id, "teleport_to_location", function() uc:teleport_to_location(zvec(x, z, y), a, w) end)
	if r == "ok" then tp_check[id] = {x = x, z = z, a = a, w = w, t = tick, y = y} end
	return r
end

local probe_busy = {}       -- id -> true while a probe 4f leads the unit (orders from Python are ignored)

local record = false        -- Z13t: twai_record.txt in the game folder: the bridge only writes the state, no orders

-- PLANPROBE 13.12. (LND1 fix, owner go, log only switch): twai_planprobe.txt (game or exchange folder, the open helper),
-- first word = variant; no file = nothing changes. Hand-over = o=ID,defend for a ship (way C, planner_defend). Variants:
-- move: the planner's move_to_position(land point) instead of defend_position (CA form in lib_script_ai_planner.lua:
-- self.planner:move_to_position(pos)); force_defend and snap: no CA call form in the CA scripts, logged and skipped;
-- own_army: at the first hand-over a second planner takes every scripted AI land unit (probe_busy: Python's orders are
-- ignored, planner_retake leaves them alone) and defends their centre (radius 300); released when every handed ship
-- flipped or is gone, or after 120 s. Each engine call under kind planprobe (twai_planprobe_trying.txt -> _bad.txt).
pp.NOFORM = {force_defend = true, snap = true}

function pp.setup()
	pp.read = true
	if not newk.planprobe then newk_setup() end
	local found, word = false, nil
	pcall(function()
		local r = open("twai_planprobe.txt", "r")
		if r then
			found = true
			local t = r:read("*a") or ""
			r:close()
			word = string.lower(string.match(t, "[%a_]+") or "")
		end
	end)
	local why = nil
	if not found and not newk.planprobe.off then
		word = "move"   -- LND1 fix 13.12. (owner go, test 20261213_124858): move_to_position is the way C default
	end
	if not found and newk.planprobe.off then
		why = "kind planprobe is off: " .. tostring(newk.planprobe.why) .. ", way C uses defend_position"
	elseif word == "defend" then
		why = "old way C call defend_position"
	elseif newk.planprobe.off then
		why = "kind planprobe is off: " .. tostring(newk.planprobe.why)
	elseif word ~= "move" and word ~= "own_army" and not pp.NOFORM[word] then
		why = "unknown variant, nothing changes"
	else
		pp.v = word
	end
	log("PLANPROBE: start, twai_planprobe.txt " .. (found and "found" or "not found (default move)") .. ", variant " ..
		tostring(word or "-") .. (why and (" (" .. why .. ")") or
		(pp.NOFORM[word] and " (no CA call form found: hand-over as normal, skipped)" or " (on)")))
end

-- variant move and the unit is a ship: planner_defend leaves out defend_position, pp.hand moves instead
function pp.mv(id)
	if not pp.read then pp.setup() end
	local e = roster[id]
	return pp.v == "move" and e ~= nil and e.kind == "ship" and newk.planprobe ~= nil and not newk.planprobe.off
end

-- one engine call under the crash guard of kind planprobe (marked before, cleared after), one log line
function pp.call(label, fn)
	local g = newk.planprobe
	if not g or g.off then
		log("PLANPROBE: " .. label .. " skipped (kind planprobe is off: " .. tostring(g and g.why) .. ")")
		return false
	end
	newk_mark("planprobe", label)
	local ok, err = pcall(fn)
	newk_mark("planprobe", "")
	log("PLANPROBE: " .. label .. " " .. (ok and "ok" or ("err: " .. tostring(err))))
	return ok
end

-- after a guarded planner_defend that worked; returns true when move_to_position went out (variant move)
function pp.hand(id, x, z, mv)
	if not pp.read then pp.setup() end
	local e = roster[id]
	if not pp.v or not e or e.kind ~= "ship" then return false end
	pp.ships[id] = true
	local moved = false
	if mv then
		moved = pp.call(string.format("move %s move_to_position (%.1f,%.1f) t=%d", id, x, z, tick),
			function() the_planner:move_to_position(zvec(x, z)) end)
	end
	if pp.first then return moved end
	pp.first = true
	if pp.NOFORM[pp.v] then
		log("PLANPROBE: variant " .. pp.v .. ": no CA call form found, skipped")
	elseif pp.v == "own_army" then
		pp.hold()
	end
	return moved
end

-- own_army: the second planner takes every scripted AI land unit and defends their centre
function pp.hold()
	local ids, sx, sz = {}, 0, 0
	for _, id in ipairs(order) do
		local e = roster[id]
		if e and e.u and e.side == "A" and ctrl[id] and e.kind ~= "ship" and not planners[id] and not probe_busy[id] then
			local x, z = pos_of(e.u)
			if x and z then ids[#ids + 1] = id; sx = sx + x; sz = sz + z end
		end
	end
	if #ids == 0 then log("PLANPROBE: own_army: no scripted AI land unit, no second planner"); return end
	local cx, cz = sx / #ids, sz / #ids
	local made = pp.call("own_army create_ai_unit_planner t=" .. tick, function()
		pp.p2 = bm:alliances():item(ai_idx):create_ai_unit_planner()
	end)
	if not made or not pp.p2 then return end
	pp.army, pp.t2 = {}, tick
	for _, id in ipairs(ids) do
		local u = roster[id].u
		if pp.call("own_army add_units " .. id, function() pp.p2:add_units(u) end) then
			pp.army[id] = true
			probe_busy[id] = true
		end
	end
	pp.call(string.format("own_army defend_position (%.1f,%.1f) radius %d for %d units", cx, cz, pp.ARMY_R, #ids),
		function() pp.p2:defend_position(zvec(cx, cz), pp.ARMY_R) end)
end

-- every tick (bridge tick): the start line; own_army: release after the last handed ship flipped or HOLD_S s
function pp.tick()
	if not pp.read then pp.setup() end
	if not pp.army then return end
	local afloat = nil
	for sid in pairs(pp.ships) do
		local e = roster[sid]
		if e and e.u and e.kind == "ship" then afloat = sid; break end
	end
	if afloat and tick - pp.t2 < pp.HOLD_S then return end
	local army = pp.army
	pp.army = nil
	local n = 0
	for id in pairs(army) do
		n = n + 1
		local e = roster[id]
		if e and e.u then
			local u = e.u
			pp.call("own_army remove_units " .. id, function() pp.p2:remove_units(u) end)
		end
		probe_busy[id] = nil
	end
	planner_retake()
	log(string.format("PLANPROBE: own_army: second planner released at t=%d after %d s (%s), %d units back to TWAI",
		tick, tick - pp.t2, afloat and (pp.HOLD_S .. " s over, " .. tostring(afloat) .. " still a ship") or
		"every handed ship flipped or is gone", n))
end

-- F6 2026-11-22: after the game refused an ability ("calling 'perform_special_ability' on bad self (error: unit 'N' does
-- not support this special ability)"), one line per unit and key with what the unit does at that moment: its current
-- special ability (read under the crash guard "sa", as for enemy units), moving, routing, men, height. Only reads that
-- the state already makes; the order and its log line stay as they are (Python reads that line). Off with
-- twai_f6_off.txt. The log line carries no "ERR" and no "order " (twai_diag counts those as bridge problems).
local f6 = {off = nil, seen = {}}

local function f6_note(id, key)
	if f6.off == nil then
		f6.off = false
		pcall(function() local r = open("twai_f6_off.txt", "r"); if r then r:close(); f6.off = true end end)
	end
	local k = tostring(id) .. "," .. tostring(key)
	if f6.off or f6.seen[k] then return end
	f6.seen[k] = true
	local _, u = find(id)
	if not u then log("F6: " .. tostring(id) .. " " .. tostring(key) .. " refused by the game, unit not in the roster"); return end
	local sa = "nil"
	if sa_read then
		local oks, sv = pcall(sa_read, id, u)
		if oks then sa = tostring(sv) end
	end
	local y = nil
	local pp = safe_call(u, "position")
	if pp then y = safe_call(pp, "get_y") end
	log(string.format("F6: %s %s refused by the game; the unit now: ability=%s moving=%s routing=%s men=%s height=%s",
		tostring(id), tostring(key), sa, tostring(safe_call(u, "is_moving")), tostring(safe_call(u, "is_routing")),
		numstr(safe_call(u, "number_of_men_alive")), type(y) == "number" and string.format("%.1f", y) or "nil"))
end

-- LND1 fix 2026-12-08 (9) (owner 08.12.: all three landing ways in one pack, per ship in the order A, B, C, the probe stops
-- at the first landing = kind flip ship -> inf; a ship is never released). Way A, the web snippet (expected to fail, to be
-- proven in the game): army:ships() once (info only), army:create_ship_controller(), sc:add_ships(ship) (else
-- sc:add_units(ship)), sc:take_control(), sc:goto_location(land point, true); any error ends way A at once, else it is
-- watched lnd2.a_s s. Way B, the E3 pattern (Rome II e3_common.lua Beach_Ship, twai_dev/docs/ATTILA_LANDING.md): the ship's
-- own unit controller takes it back, loose_formation(false) where it exists, lnd2.wp_n sea waypoints on the ship's line to
-- the beach point (the next one within lnd2.wp_r m, at most half a leg, or when the ship stops, or after lnd2.wp_s s), then
-- a run goto lnd2.inland m inland behind the beach point, wait for is_idle() or lnd2.idle_s s (place every 5 s, passed the
-- old lnd2.stop_m m stop or not, 20261208_182349), then the behaviour dismount once and lnd2.after_s s for the flip. Way C is
-- Python's (twai_landing LND1_PROBE_PLANNER_ON): the ship alone to the game AI planner (o=ID,defend); lnd2.retake calls
-- take_control on every scripted controller every tick while any unit is with the planner. lnd2.max_s caps A and B
-- together; Python waits LND1_PROBE_S = LND1_PROBE_MAX_S + 15 s (twai_landing.py): keep both in step. Earlier evidence
-- (fix (4), (7)): perform_special_ability refused "dismount", plain gotos stopped 81 m off the beach. One local table (the
-- main chunk is near Lua's local limit).
-- LND2probe 2026-12-08 (11): B2 attack_location (owner 08.12.: the player's beach landing may be an attack-type order).
-- Way A is skipped (create_ship_controller does not exist in Rome II, game test 20261208_201253); its code stays unused.
-- Way B2 runs only when way B did not land: the ship's own unit controller, dismount off, then one try after the other,
-- each in pcall under the crash guard and watched lnd2.b2_s s: attack_location(beach point) as (v), as (v, true), then
-- attack_location(land point lnd2.inland m inland) with the form that worked ((v) first); a refused try goes on at once.
-- The flip ship -> inf ends it (lnd2.tick). No enemy unit or building target, never an own unit. lnd2.max_s now caps
-- B (3 x 15 + 40 + 10 = 95 s) and B2 (3 x 20 = 60 s) together, plus 5 s slack: 160 s; twai_landing LND1_PROBE_MAX_S is kept in step.
local lnd2 = {on = {}, a_s = 30, wp_n = 3, wp_r = 40, wp_s = 15, inland = 25, idle_s = 40, after_s = 10, b2_s = 20,
	max_s = 100, stop_m = 81}

lnd2.dist = function(ax, az, bx, bz)
	return math.sqrt((ax - bx) ^ 2 + (az - bz) ^ 2)
end

lnd2.dismount = function(uc)
	pcall(function() uc:change_behaviour_active("dismount", false) end)   -- a toggle that is on already would not fire
	uc:change_behaviour_active("dismount", true)
end

lnd2.info = function(id, p)
	local e = roster[id]
	if not e or not e.u then return "unit gone" end
	local x, z = pos_of(e.u)
	local moved, dq = -1, -1
	if x and z then
		moved = lnd2.dist(x, z, p.px, p.pz)
		dq = lnd2.dist(x, z, p.qx, p.qz)
	end
	return string.format("at (%.0f, %.0f), moved %.0f m in this way, kind %s, has_ships %s, dismounted %s, behaviour "
		.. "dismount %s, moving %s, idle %s, %.0f m from the beach point", x or 0, z or 0, moved, tostring(e.kind),
		tostring(safe_call(e.u, "has_ships")), tostring(safe_call(e.u, "is_dismounted_ships")),
		tostring(safe_call(e.u, "is_behaviour_active", "dismount")), tostring(safe_call(e.u, "is_moving")),
		tostring(safe_call(e.u, "is_idle")), dq)
end

-- one engine call of a way under the crash guard (twai_shipland_trying.txt names the call), logged with its result
lnd2.call = function(id, way, label, fn)
	newk_mark("shipland", "way " .. way .. " " .. label .. " on " .. id)
	local ok, r = pcall(fn)
	newk_mark("shipland", "")
	local txt = "ok"
	if not ok then txt = "error " .. tostring(r)
	elseif type(r) == "string" or type(r) == "number" then txt = "ok " .. tostring(r) end
	log(string.format("LND2probe: %s way %s %s -> %s", id, way, label, txt))
	return ok, r
end

-- way A, the web snippet: false at the first error (way B next)
lnd2.way_a = function(id, p)
	p.way, p.t, p.log5 = "A", tick, tick
	local army, u = find(id)
	if not army or not u then
		log("LND2probe: " .. id .. " way A: army or ship not found")
		return false
	end
	lnd2.call(id, "A", "army:ships()", function()   -- info only (count): its result does not end way A
		local s = army:ships()
		local okc, n = pcall(function() return s:count() end)
		if okc then return "count " .. tostring(n) end
		return tostring(s)
	end)
	local ok, sc = lnd2.call(id, "A", "create_ship_controller", function()
		local c = army:create_ship_controller()
		if c == nil then error("returned nil") end
		return c
	end)
	if not ok then return false end
	p.sc = sc   -- never released (owner 08.12.: no release); way B takes the ship back with its own unit controller
	if not lnd2.call(id, "A", "add_ships", function() sc:add_ships(u) end)
		and not lnd2.call(id, "A", "add_units", function() sc:add_units(u) end) then return false end
	if not lnd2.call(id, "A", "take_control", function() sc:take_control() end) then return false end
	return (lnd2.call(id, "A", string.format("goto_location land point (%.0f, %.0f) run", p.lx, p.lz), function()
		sc:goto_location(zvec(p.lx, p.lz), true)
	end))
end

-- way B: the next sea waypoint, after the last one the final goto inland; false when the goto is refused
lnd2.b_next = function(id, p)
	p.k, p.tk = p.k + 1, tick
	local w = p.wp[p.k]
	local label, tx, tz = "final goto inland run", p.fin[1], p.fin[2]
	if w then label, tx, tz = "goto sea waypoint " .. p.k .. " run", w[1], w[2] end
	return (lnd2.call(id, "B", string.format("%s (%.0f, %.0f)", label, tx, tz), function()
		p.uc:goto_location(zvec(tx, tz), true)
	end))
end

-- way B, the E3 pattern (Beach_Ship): false when its first goto is refused
lnd2.way_b = function(id, p)
	p.way, p.t, p.log5, p.dm = "B", tick, tick, false
	local e = roster[id]
	local x, z = nil, nil
	if e and e.u then x, z = pos_of(e.u) end
	x, z = x or p.px, z or p.pz
	p.px, p.pz = x, z
	lnd2.call(id, "B", "take_control (own unit controller back)", function() p.uc:take_control() end)
	lnd2.call(id, "B", "loose_formation(false)", function() p.uc:loose_formation(false) end)
	pcall(function() p.uc:change_behaviour_active("dismount", false) end)   -- fix 08.12. (7): an active dismount held the gotos
	local d = lnd2.dist(x, z, p.qx, p.qz)
	local ux, uz = 0, 0
	if d > 1 then ux, uz = (p.qx - x) / d, (p.qz - z) / d end
	p.wp = {}
	for k = 1, lnd2.wp_n do   -- evenly on the ship's line to the beach point, the last one a quarter of the way off it
		local r = d * (lnd2.wp_n + 1 - k) / (lnd2.wp_n + 1)
		p.wp[k] = {p.qx - ux * r, p.qz - uz * r}
	end
	local dl = lnd2.dist(p.qx, p.qz, p.lx, p.lz)
	local ix, iz = ux, uz
	if dl > 1 then ix, iz = (p.lx - p.qx) / dl, (p.lz - p.qz) / dl end
	p.fin = {p.qx + ix * lnd2.inland, p.qz + iz * lnd2.inland}
	p.wr = math.min(lnd2.wp_r, 0.5 * d / (lnd2.wp_n + 1))
	p.k, p.minq = 0, d
	log(string.format("LND2probe: %s way B e3 waypoints from (%.0f, %.0f), %.0f m from the beach point: %d sea waypoints, "
		.. "the next within %.0f m, final goto (%.0f, %.0f) %d m inland", id, x, z, d, lnd2.wp_n, p.wr, p.fin[1], p.fin[2],
		lnd2.inland))
	return lnd2.b_next(id, p)
end

-- way B2 (fix 08.12. (11)): the next attack_location try; a refused one goes on at once, after the last one way C
lnd2.b2_next = function(id, p)
	while true do
		p.b2k = p.b2k + 1
		local k, tx, tz, where, two = p.b2k, p.qx, p.qz, "beach point", false
		if k == 2 then two = true
		elseif k == 3 then tx, tz, where, two = p.fin[1], p.fin[2], "land point " .. lnd2.inland .. " m inland", p.b2two == true
		elseif k > 3 then
			lnd2.c(id, p, "way B2 attack_location did not land the ship")
			return
		end
		local e = roster[id]
		local x, z = nil, nil
		if e and e.u then x, z = pos_of(e.u) end
		p.px, p.pz, p.tk, p.log5 = x or p.px, z or p.pz, tick, tick
		local ok = lnd2.call(id, "B2", string.format("attack_location %s (%.0f, %.0f) %s", where, tx, tz,
			two and "(v, true)" or "(v)"), function()
			if two then p.uc:attack_location(zvec(tx, tz), true) else p.uc:attack_location(zvec(tx, tz)) end
		end)
		if ok then
			if k == 1 then p.b2v = true elseif k == 2 and not p.b2v then p.b2two = true end
			return
		end
	end
end

-- way B2 starts when way B ended without a landing
-- (12) 09.12.: way B2 is off. attack_location(v, true) crashed the game every time about 1 s after "ok" (game tests
-- 20261208_232317 23:31, 20261209 00:49 and 00:56: the last log line each time); attack_location(v) moved the ship 0 m.
-- A pcall does not catch a crash inside the engine. After way B the probe ends and way C (Python, planner) follows.
lnd2.way_b2 = function(id, p, why)
	log(string.format("LND2probe: %s way B did not land (%s); way B2 is off (attack_location(v, true) crashed the game, "
		.. "(v) moved 0 m: game tests 08./09.12.)", id, why))
	lnd2.c(id, p, "way B did not land the ship")
end

lnd2.b2_tick = function(id, p, e)
	if tick - p.log5 >= 5 then
		p.log5 = tick
		log("LND2probe: " .. id .. " way B2 try " .. p.b2k .. " " .. lnd2.info(id, p))
	end
	if tick - p.tk >= lnd2.b2_s then
		log(string.format("LND2probe: %s way B2 try %d no landing after %d s -> %s", id, p.b2k, tick - p.tk,
			lnd2.info(id, p)))
		lnd2.b2_next(id, p)
	end
end

-- the probe ends without a landing: way C is Python's (planner), the ship stays under TWAI (no release)
lnd2.c = function(id, p, why)
	log(string.format("LND2probe: %s %s: ways B and B2 did not land the ship in %d s; way C next: Python hands the ship alone "
		.. "to the game AI planner (o=ID,defend, LND1_PROBE_PLANNER_ON; off: it stays at sea), no release", id, why,
		tick - p.t0))
	lnd2.on[id] = nil
end

lnd2.b_tick = function(id, p, e)
	local x, z = pos_of(e.u)
	local moving = safe_call(e.u, "is_moving")
	if x and z then
		local dq = lnd2.dist(x, z, p.qx, p.qz)
		if dq < p.minq then p.minq = dq end
		if tick - p.log5 >= 5 then
			p.log5 = tick
			log(string.format("LND2probe: %s way B %s: at (%.0f, %.0f), %.0f m from the beach point (closest %.0f m, %s the "
				.. "old %d m stop), moving %s", id, p.k <= lnd2.wp_n and ("sea waypoint " .. p.k) or
				(p.dm and "after the dismount" or "final goto"), x, z, dq, p.minq,
				p.minq < lnd2.stop_m and "passed" or "not past", lnd2.stop_m, tostring(moving)))
		end
	end
	if p.k <= lnd2.wp_n then
		local w = p.wp[p.k]
		local near = x and z and lnd2.dist(x, z, w[1], w[2]) <= p.wr
		local stopped = tick - p.tk >= 3 and moving == false
		if near or stopped or tick - p.tk >= lnd2.wp_s then
			log(string.format("LND2probe: %s way B sea waypoint %d %s after %d s", id, p.k,
				near and "reached" or (stopped and "not reached, the ship stopped" or "not reached, time over"), tick - p.tk))
			if not lnd2.b_next(id, p) then lnd2.way_b2(id, p, "a way B goto was refused") end
		end
	elseif not p.dm then
		local idle = tick - p.tk >= 3 and safe_call(e.u, "is_idle") == true
		if idle or tick - p.tk >= lnd2.idle_s then
			log(string.format("LND2probe: %s way B final goto %s after %d s -> %s", id, idle and "idle" or "time over",
				tick - p.tk, lnd2.info(id, p)))
			p.dm, p.tk = true, tick
			lnd2.call(id, "B", 'change_behaviour_active("dismount", true) once', function() lnd2.dismount(p.uc) end)
		end
	elseif tick - p.tk >= lnd2.after_s then
		lnd2.way_b2(id, p, string.format("way B dismount without a flip in %d s (closest %.0f m to the beach point)",
			lnd2.after_s, p.minq))
	end
end

lnd2.start = function(id, uc, f)
	local qx, qz, lx, lz = tonumber(f[3]), tonumber(f[4]), tonumber(f[5]), tonumber(f[6])
	if not qx or not qz or not lx or not lz then return "bad coords" end
	return newcall("shipland", id, "ship landing probe", function()
		local e = roster[id]
		if not e or e.kind ~= "ship" then error("not a ship") end
		local x, z = pos_of(e.u)
		local p = {uc = uc, qx = qx, qz = qz, lx = lx, lz = lz, px = x or qx, pz = z or qz, t0 = tick, t = tick, way = "B",
			log5 = tick, held = false}
		lnd2.on[id] = p
		log(string.format("LND2probe: %s start at (%.0f, %.0f): beach point (%.0f, %.0f), land point (%.0f, %.0f); ways B "
			.. "e3 waypoints, B2 attack_location, then C planner in Python; up to %d s", id, x or 0, z or 0, qx, qz, lx, lz,
			lnd2.max_s))
		log("LND2probe: " .. id .. " way A skipped (create_ship_controller does not exist in Rome II, game test "
			.. "20261208_201253)")
		if not lnd2.way_b(id, p) then lnd2.way_b2(id, p, "a way B goto was refused") end
	end)
end

-- while the probe leads a ship, other orders for it wait (one log line); a release ends the probe
lnd2.hold = function(id, cmd)
	local p = lnd2.on[id]
	if not p.held then
		p.held = true
		log("LND2probe: " .. id .. " holds back " .. tostring(cmd) .. " lines while the probe runs (later ones not logged)")
	end
	return "ok"
end

-- way C (PULL_ANALYSIS_0812 measure 3): while any unit is with the game AI planner, every scripted controller (ctrl[],
-- not planners[]) takes its unit back every tick (planner_retake, pcall each); one log line on, one off
lnd2.retake = function()
	local who = next(planners)
	if not who then
		if lnd2.rt then
			log(string.format("LND2probe: way C per-tick retake off (no unit with the planner) after %d ticks", lnd2.rt.n))
			lnd2.rt = nil
		end
		return
	end
	if not lnd2.rt then
		lnd2.rt = {n = 0}
		log("LND2probe: way C per-tick retake on: " .. tostring(who) .. " is with the game AI planner, take_control on "
			.. "every scripted controller every tick")
	end
	planner_retake()
	lnd2.rt.n = lnd2.rt.n + 1
end

-- every tick after write_state (kind read) and before read_orders: the flip or the probe's end frees the ship at once
lnd2.tick = function()
	pcall(lnd2.retake)
	for id, p in pairs(lnd2.on) do
		local e = roster[id]
		if not e or not e.u then
			log("LND2probe: " .. id .. " is gone, probe ended")
			lnd2.on[id] = nil
		elseif e.kind ~= "ship" then
			log(string.format("LND2probe: %s ship -> %s in way %s (%d s in this way, %d s in all)", id, tostring(e.kind),
				p.way, tick - p.t, tick - p.t0))
			lnd2.on[id] = nil
		elseif tick - p.t0 >= lnd2.max_s then
			lnd2.c(id, p, "probe time over in way " .. p.way)
		elseif p.way == "B2" then
			lnd2.b2_tick(id, p, e)
		elseif p.way == "A" then
			if tick - p.log5 >= 5 then
				p.log5 = tick
				log("LND2probe: " .. id .. " way A " .. lnd2.info(id, p))
			end
			if tick - p.t >= lnd2.a_s then
				log(string.format("LND2probe: %s way A watched %d s without a landing, way B next", id, lnd2.a_s))
				if not lnd2.way_b(id, p) then lnd2.c(id, p, "a way B goto was refused") end
			end
		else
			lnd2.b_tick(id, p, e)
		end
	end
end

local function exec(f)
	local id, cmd = f[1], f[2]
	if record then return "ok" end
	if probe_busy[id] then return "ok" end
	if lnd2.on[id] and cmd ~= "release" then return lnd2.hold(id, cmd) end   -- LND1 fix 08.12. (4): the probe leads the ship
	local fresh = planners[id] and PLANNER_OUT[cmd] and true or false   -- TK2: the unit leaves the game AI planner with this order
	if planners[id] and (PLANNER_OUT[cmd] or cmd == "release") then planner_drop(id) end
	if cmd == "release" then
		lnd2.on[id] = nil
		if twai_tk2.held[id] then pcall(twai_tk2.drop, id, "release") end   -- TK2: a release drops the held orders of the unit
		if ctrl[id] then pcall(function() ctrl[id]:release_control() end); ctrl[id] = nil end
		melee_state[id] = nil
		planner_retake()   -- 2026-12-09 release: the game AI must not take the other scripted units (owner test 20261208_140208)
		return "ok"
	end
	local okh, held_res = pcall(twai_tk2.hold, id, cmd, f, fresh)   -- TK2: first order of a unit taken now waits TK2 ticks (twai_tk2.hold)
	if okh and held_res then return held_res end
	if not okh and not twai_tk2.errlog then twai_tk2.errlog = true; log("TK2: hold failed (" .. tostring(held_res) .. "), orders go out at once") end
	local uc = get_ctrl(id)
	if not uc then return "unknown unit" end
	if lnd2.watch then   -- LND2probe watch 12.12. (log only): the bridge's last order per unit for the pull source line
		pcall(function()
			lnd2.lo = lnd2.lo or {}
			lnd2.lo[id] = {t = tick, s = tostring(cmd) .. " " .. tostring(f[3]) .. "," .. tostring(f[4])}
		end)
	end
	if cmd == "move" then
		local x, z = tonumber(f[3]), tonumber(f[4])
		if not x or not z then return "bad coords" end
		local v = battle_vector:new()
		v:set(x, 0, z)
		do_move(id, uc, v, f[5] == "run", tonumber(f[6]), tonumber(f[7]))
		return "ok"
	elseif cmd == "attack" then
		local _, t = find(f[3])
		if not t or string.sub(f[3], 1, 1) ~= "E" then return "unknown target" end
		if f[4] == "melee" then set_melee(id, uc, true) elseif f[4] == "fire" then set_melee(id, uc, false) end
		return do_attack(uc, t) and "ok" or "attack failed"
	elseif cmd == "ability" then
		local key = f[3]
		if not key then return "no ability key" end
		local ok, err = pcall(function() uc:perform_special_ability(key) end)
		if ok then pcall(ownsa.mark, id, key) end   -- PH4: read the ability back on the next 2 ticks (one log line)
		if ok then log("ability " .. id .. " " .. key); return "ok" end
		pcall(f6_note, id, key)   -- F6: the game refused the key for this unit now (call form as the game's own scripts)
		return "ability failed: " .. tostring(err)
	elseif cmd == "attack_building" then
		local k = tonumber(f[3])
		if not k then return "bad building number" end
		local b = nil
		pcall(function() b = bm:buildings():item(k) end)
		if not b then return "unknown building " .. tostring(k) end
		-- Z13z4 (owner G13w3: a gate is rammed or burnt only with melee selected; in fire mode the order does
		-- nothing): o=A1.5,attack_building,<k>,<gait>,melee sets uc:melee(true) first
		if f[4] == "melee" or f[5] == "melee" then set_melee(id, uc, true) end
		return do_attack_building(uc, b, k) and "ok" or "attack_building failed"
	elseif cmd == "ammo" then
		return set_ammo(id, uc, f[3], f[4])
	elseif cmd == "occupy" then
		-- Z13x: o=A1.5,occupy,<i>[,run|walk]: take over siege vehicle i (tower, ram, ladder) of bm:assault_equipment()
		local i = tonumber(f[3])
		if not i then return "bad vehicle number" end
		local v = nil
		pcall(function() v = bm:assault_equipment():vehicle_item(i) end)
		if not v then return "unknown vehicle " .. tostring(i) end
		local ok, err = pcall(function() uc:occupy_vehicle(v, f[4] ~= "walk") end)
		if ok then log("occupy " .. id .. " vehicle " .. i); return "ok" end
		return "occupy failed: " .. tostring(err)
	elseif cmd == "halt" then
		local ok, err = pcall(function() uc:halt() end)
		return ok and "ok" or ("halt failed: " .. tostring(err))
	elseif cmd == "zone" then
		-- Z13y: o=A1.5,zone,<x>,<z>[,run|walk]: occupy_zone, the game puts the unit onto the wall section at that point
		local x, z = tonumber(f[3]), tonumber(f[4])
		if not x or not z then return "bad coords" end
		return newcall("zone", id, "occupy_zone", function() uc:occupy_zone(zvec(x, z), f[5] ~= "walk") end)
	elseif cmd == "fire" then
		return newcall("fire", id, "fire_at_will", function() uc:fire_at_will(f[3] ~= "0") end)
	elseif cmd == "melee" then
		-- MM1 2026-11-19 (owner rule: melee mode only for a wanted melee): o=ID,melee,0|1 = set_melee, the mode only (move
		-- and skirmish lines leave it as it is). The cache is reset first, so the call really goes to the unit. Crash
		-- guard twai_melee_trying.txt -> twai_melee_bad.txt, off with twai_melee_off.txt (cap melee)
		return newcall("melee", id, "set_melee", function() melee_state[id] = nil; set_melee(id, uc, f[3] ~= "0") end)
	elseif cmd == "skirmish" then
		return newcall("skirmish", id, "change_behaviour_active(skirmish)",
			function() uc:change_behaviour_active("skirmish", f[3] ~= "0") end)
	elseif cmd == "loose" then
		-- LSF1 2026-12-21 (owner: missiles outside always in loose formation): o=ID,loose,1|0. Fix 21.12.b (session
		-- 20261221_182558: a land unit's unitcontroller has no loose_formation, "attempt to call method 'loose_formation' (a nil
		-- value)", the guard switched the kind off after 3 calls): the game's behaviour list (UNIT_CAPABILITIES in
		-- empire.retail.dll: defend, drop_siege_equipment, abandon_artillery_engines, change_formation_spacing, dismount, ...)
		-- has change_formation_spacing, so change_behaviour_active("change_formation_spacing", b) as for drop_siege_equipment.
		-- The first 6 calls log the unit's is_behaviour_active (does 1 mean loose?). Crash guard twai_loose_trying.txt ->
		-- twai_loose_bad.txt, off with twai_loose_off.txt (cap loose)
		local res = newcall("loose", id, "change_behaviour_active(change_formation_spacing)",
			function() uc:change_behaviour_active("change_formation_spacing", f[3] ~= "0") end)
		if res == "ok" and (newk.loose.said or 0) < 6 then
			newk.loose.said = (newk.loose.said or 0) + 1
			local _, lu = find(id)
			log("loose " .. id .. "," .. tostring(f[3]) .. ": change_formation_spacing set, is_behaviour_active " ..
				tostring(lu and safe_call(lu, "is_behaviour_active", "change_formation_spacing")))
		end
		return res
	elseif cmd == "guard" then
		return newcall("guard", id, "guard_mode", function() uc:guard_mode(f[3] ~= "0") end)
	elseif cmd == "withdraw" then
		-- Z13z7: o=ID,withdraw = unitcontroller:withdraw(true) (method table in empire.retail.dll; the game's
		-- lib_escape_manager.lua calls it at an exit point): the unit leaves the battlefield (owner rule: it runs off and is
		-- saved). Crash guard twai_withdraw_trying.txt -> twai_withdraw_bad.txt, off with twai_withdraw_off.txt (cap withdraw)
		local r = newcall("withdraw", id, "withdraw", function() uc:withdraw(true) end)
		if r == "ok" then log("withdraw " .. id) end
		return r
	elseif cmd == "rout" then
		-- R1 2026-11-11 (owner rule: "like a rout"): o=ID,rout = unitcontroller:morale_behavior_rout(), the unit breaks and
		-- flees off the field like a routed unit (the game's own rout_all_units in lib_misc_battle.lua and the rout manager
		-- in lib_battlemanager.lua call it). Crash guard twai_rout_trying.txt -> twai_rout_bad.txt, off with twai_rout_off.txt
		local r = newcall("rout", id, "morale_behavior_rout", function() uc:morale_behavior_rout() end)
		if r == "ok" then log("rout " .. id) end
		return r
	elseif cmd == "drop" then
		-- GAL1 2026-11-26 (owner go): o=ID,drop = the unit lets go of its siege vehicle (gallery). GAL2 2026-12-01 (owner
		-- go): game test 01.12. refused both special ability names ("invalid special ability name"); the UI ability bar
		-- (ability_defend, ability_drop_siege_equipment, ability_fire_at_will, ability_skirmish, ...) is a behaviour
		-- toggle like skirmish and fire_at_will, so first change_behaviour_active("drop_siege_equipment", true), then the
		-- two special ability names. Crash guard twai_drop_trying.txt -> twai_drop_bad.txt, off with twai_drop_off.txt
		local used = nil
		local r = newcall("drop", id, "drop_siege_equipment", function()
			local ok0, e0 = pcall(function() uc:change_behaviour_active("drop_siege_equipment", true) end)
			if ok0 then used = "behaviour drop_siege_equipment"; return end
			local ok1, e1 = pcall(function() uc:perform_special_ability("drop_siege_equipment") end)
			if ok1 then used = "drop_siege_equipment"; return end
			local ok2, e2 = pcall(function() uc:perform_special_ability("abandon_artillery_engines") end)
			if ok2 then used = "abandon_artillery_engines"; return end
			error("behaviour drop_siege_equipment: " .. tostring(e0) .. " | drop_siege_equipment: " .. tostring(e1)
				.. " | abandon_artillery_engines: " .. tostring(e2))
		end)
		if r == "ok" then log("drop " .. id .. " (" .. tostring(used) .. ")") end
		return r
	elseif cmd == "land" then
		-- LND1 fix 08.12. (4): o=A1.20,land,<qx>,<qz>,<lx>,<lz> = ship landing probe (lnd2 above)
		return lnd2.start(id, uc, f)
	elseif cmd == "teleport" then
		-- Z26a: o=A1.5,teleport,<x>,<z>[,<angle>[,<width>]]: only during the deployment
		return do_teleport(id, uc, f)
	elseif cmd == "defend" then
		-- Z13y: o=A1.5,defend,<x>,<z>,<radius>: the game AI defends the point with this unit (planner)
		local x, z, r = tonumber(f[3]), tonumber(f[4]), tonumber(f[5]) or 40
		if not x or not z then return "bad coords" end
		return planner_defend(id, uc, x, z, r)
	end
	return "unknown command"
end

-- TK2 (21.12., owner go; game test 21.12., game crash in the game AI): when TWAI takes a unit back from the game AI and gives it a
-- direct order in the same tick, the plan of the game AI can still hold the unit, and the game crashes when that plan ends.
-- Two-step takeover: an order for a unit the bridge does not control yet (get_ctrl would call take_control) takes control at once
-- (get_ctrl), but the order itself is held back for TK2_TICKS = twai_tk2.N = 2 bridge ticks and issued by twai_tk2.flush, which
-- runs every tick right after read_orders. Rules: units already controlled act at once as before. A newer order replaces a held
-- one (its due tick stays, a stream of orders does not postpone it); ability, melee, skirmish, fire, guard and ammo orders wait
-- with the unit (same keyed value: the newer replaces the older, not for ability: it toggles, every one is kept). An order
-- release drops the held orders, a unit that died, is gone or lost its controller (released elsewhere) drops them too. The held
-- order counts as received: exec returns "ok", read_orders has set last_seq before, so Python's acknowledgement (E203, E503R)
-- stays truthful; a failure at the flush is logged like one in read_orders ("order <body>: <result>", twai_diag counts those
-- as bridge problems) with "(TK2, after the hold)" added. A unit that leaves the game AI planner with a move, attack, halt,
-- zone, attack_building or occupy order (planner_drop takes it back inside exec) is held like a fresh takeover. defend hands
-- the unit to the planner and is not delayed (no direct order, the hand-over timing of the landing logic stays). Not delayed: during the deployment (bphase "deploy"): the game AI has no plan then and the
-- teleport order is refused after it. The first orders after the battle start are delayed like all others (2 s of
-- 600 s do not matter, units stand in their deployment zones). Off with twai_takeover_off.txt in the exchange folder. All calls
-- run under pcall, an error never reaches the bridge tick.
twai_tk2.SUB = {ability = true, melee = true, skirmish = true, fire = true, guard = true, ammo = true}

twai_tk2.setup = function()
	local k = twai_tk2
	if k.chk then return end
	k.chk = true
	pcall(function() local r = open("twai_takeover_off.txt", "r"); if r then r:close(); k.on = false end end)
	if k.on then
		log("TK2: two-step takeover on (the first command for a unit taken from the game AI waits " .. k.N .. " ticks, not in the deployment)")
	else
		log("TK2: off (twai_takeover_off.txt): a unit taken from the game AI gets its command at once, as before")
	end
end

twai_tk2.drop = function(id, why)
	local k = twai_tk2
	local h = k.held[id]
	if not h then return end
	k.held[id] = nil
	log("TK2: " .. id .. " " .. #h.q .. " held orders dropped (" .. tostring(why) .. ")")
end

-- exec calls this for every order that is not a release: returns "ok" when the order was held back, nil when exec goes on
twai_tk2.hold = function(id, cmd, f, fresh)
	local k = twai_tk2
	if not k.chk then k.setup() end
	if not k.on or bphase == "deploy" then return nil end
	local h = k.held[id]
	if not h then
		if cmd == "defend" then return nil end   -- hands the unit to the game AI planner, no direct order (Python's hand-over timing stays)
		if ctrl[id] and not fresh then return nil end                         -- controlled already: acts at once
		if string.sub(id, 1, 1) ~= "A" or not roster[id] then return nil end  -- exec answers "unknown unit" as before
		-- step 1: take control now (a unit that just left the planner was taken back by planner_drop in exec: fresh)
		if not ctrl[id] and not get_ctrl(id) then return nil end
		h = {due = tick + k.N, q = {}}
		k.held[id] = h
		k.ids[#k.ids + 1] = id   -- arrival order: the flush issues the units in the order Python sent them
		k.n = k.n + 1
		log("TK2: " .. id .. (fresh and " left the game AI planner" or " taken from the game AI") .. ", first " .. tostring(cmd) .. " held for " .. k.N .. " ticks")
	end
	local key = "main"
	if k.SUB[cmd] then
		key = tostring(cmd) .. ":" .. ((cmd == "ammo") and tostring(f[3]) or "")
		if cmd == "ability" then key = nil end     -- an ability toggles: every one is kept in order
	end
	if key then
		for i = #h.q, 1, -1 do
			if h.q[i].key == key then table.remove(h.q, i) end
		end
	end
	h.q[#h.q + 1] = {key = key, f = f}
	return "ok"
end

-- every tick after read_orders (bridge tick, own pcall): step 2, issue the held orders of the units that are due
twai_tk2.flush = function()
	local k = twai_tk2
	if not next(k.held) then
		if k.ids[1] then k.ids = {} end
		return
	end
	local ids, keep, done = k.ids, {}, {}
	k.ids = keep
	for _, id in ipairs(ids) do
		local h = k.held[id]
		if h then keep[#keep + 1] = id end
		local _, u = find(id)
		local men = u and safe_call(u, "number_of_men_alive")
		if not h then
			-- dropped or issued earlier
		elseif not ctrl[id] then
			k.drop(id, "unit no longer controlled")
		elseif not u or type(men) ~= "number" or men <= 0 then
			k.drop(id, "unit dead or gone")
		elseif tick >= h.due then
			k.held[id] = nil   -- from now on exec treats the unit as controlled and executes at once
			keep[#keep] = nil
			for _, e in ipairs(h.q) do
				local ok, res = pcall(exec, e.f)
				if not ok or res ~= "ok" then
					log("order " .. table.concat(e.f, ",") .. ": " .. tostring(res) .. " (TK2, after the hold)")
				end
			end
			done[#done + 1] = id
		end
	end
	if #done > 0 then
		log("TK2: tick " .. tick .. ": held first orders issued for " .. #done .. " units (" .. table.concat(done, " ", 1, math.min(#done, 6)) .. (#done > 6 and " ..." or "") .. ")")
	end
end

-- WDG1 (20.12., owner go): heartbeat watchdog. Python writes hb=<its tick> into twai_orders.txt at every step
-- (twai_watchdog.py), also when it has no new order. If Python stops (crash, stall, a step that fails every tick) the
-- units TWAI controls would keep their last order for ever. Armed only when a heartbeat has CHANGED once (a stale file of
-- an earlier battle or an old Python never arms it), the deployment is over (bphase not "deploy") and one Python order
-- was applied. Counted in bridge ticks (battle time: pause and fast forward behave), S = 30. Without a new hb value for
-- S ticks every unit in ctrl[] goes back to the game AI (release_control, ctrl[id] = nil and melee_state cleared, so
-- the next order takes it again), once, with one log line; the state line wd=<n> tells Python to send its orders again.
-- A new hb value: log line "heartbeat back". Not touched: units of the landing probe (lnd2.on) and the own_army hold
-- (pp.army), which have their own end. Off with twai_watchdog_off.txt in the exchange folder. All calls are under pcall.
twai_wdg.hb_note = function(txt)
	local w = twai_wdg
	if not w.on then return end
	local hb = string.match(txt, "\nhb=(%d+)")
	if not hb then return end
	if w.hb == nil then w.hb = hb; w.t = tick; return end   -- first sight: may be a stale file, not yet a heartbeat
	if hb ~= w.hb then
		w.hb = hb
		w.t = tick
		w.seen = true
		if w.fired then
			w.fired = false
			log("WDG1: heartbeat back (python tick " .. hb .. "): TWAI orders take the units again")
		end
	end
end

twai_wdg.release = function()
	local w = twai_wdg
	w.fired = true
	w.rel = w.rel + 1
	local n = 0
	for id in pairs(planners) do
		if not lnd2.on[id] then pcall(planner_drop, id) end
	end
	for id, c in pairs(ctrl) do
		if not lnd2.on[id] and not (pp.army and pp.army[id]) then
			pcall(function() c:release_control() end)
			ctrl[id] = nil
			melee_state[id] = nil
			n = n + 1
		end
	end
	log("WDG1: no heartbeat for " .. w.S .. " s: units back to the game AI (" .. n .. " units, release " .. w.rel .. ")")
end

twai_wdg.check = function()
	local w = twai_wdg
	if w.chk == nil then
		w.chk = true
		pcall(function() local r = open("twai_watchdog_off.txt", "r"); if r then r:close(); w.on = false end end)
		if w.on then
			log("WDG1: heartbeat watchdog on (" .. w.S .. " s without hb= in twai_orders.txt: units back to the game AI)")
		else
			log("WDG1: off (twai_watchdog_off.txt): units keep their last order if Python stops, as before")
		end
	end
	if not w.on or bend.done then return end
	if not w.armed then
		if w.seen and w.applied and bphase ~= "deploy" then
			w.armed = true
			w.t = tick
			log("WDG1: armed at tick " .. tick .. " (heartbeat running, first Python order applied, deployment over)")
		end
		return
	end
	if not w.fired and tick - w.t >= w.S then w.release() end
end

local function read_orders()
	local r = open("twai_orders.txt", "r")
	if not r then return end
	local txt = r:read("*a"); r:close()
	if not txt or not string.find(txt, "\nend") then return end
	pcall(function() twai_wdg.hb_note(txt) end)   -- WDG1: heartbeat line hb=, every tick, also when the seq is unchanged
	local seq = string.match(txt, "seq=(%d+)")
	if not seq or seq == last_seq then return end
	last_seq = seq
	local n, bad = 0, 0
	for line in string.gmatch(txt, "[^\r\n]+") do
		local body = string.match(line, "^o=(.+)$")
		if body then
			local f = {}
			for part in string.gmatch(body, "[^,]+") do f[#f + 1] = part end
			local ok, res = pcall(exec, f)
			n = n + 1
			if not ok or res ~= "ok" then
				bad = bad + 1
				log("order " .. body .. ": " .. tostring(res))
			end
		end
	end
	if n - bad > 0 and twai_wdg then twai_wdg.applied = true end   -- WDG1: Python's first applied order arms the watchdog
	log("seq " .. seq .. ": " .. n .. " orders, " .. bad .. " problems")
end

-- Naval probe (new 2026-11-05) ----------------------------------------------------------------------
-- Runs only if at least half of all units are ships. Nothing changes on land.
-- 1. Once per battle: all ships with type, men, ammo, range, ability into the log.
-- 2. Every NAVAL_EVERY ticks: every ship unit (position, speed in m/s, men, routing) and every
--    object from army:ships() (hull damage, sail damage) into twai_naval_log.txt.
-- 3. Test sequence with ONE AI ship (the one with the most men), from battle start in game seconds:
--      +5   Phase 1: sail at the nearest player ship, fast (goto_location, run)
--      +25  Phase 2: attack_unit as before (default)
--      +55  Phase 3: melee(true), then attack_unit
--      +85  Phase 4: melee(false), then attack_unit
--      +115 Phase 5: release_control, the ship belongs to the game AI again
--    The test ship is marked with highlight if that works. Every phase is in twai_log.txt with the time.
--    If twai_navaltest_aus.txt is in the game folder, only the recording runs, without the test sequence.

local NAVAL_EVERY = 2
local naval = nil          -- nil = not checked yet, true/false
local naval_start = nil    -- tick of battle start
local naval_prev = {}      -- id -> {x, z, tick}
local np                   -- Z18p probe state (set in the Z18p section further down)
local np_record_extra       -- Z18p: function id -> extra columns of the 2 s ship line (set further down)
local sw                   -- LND2probe watch (LND1 fix 11.12.): state and functions, set just before twai_bridge_tick

local function nlog(line)
	pcall(function()
		local f = open("twai_naval_log.txt", "a")
		if f then f:write(line .. "\n"); f:close() end
	end)
end

local function v2s(v)
	if v == nil then return "nil" end
	local t = type(v)
	if t == "number" then return string.format("%.3f", v) end
	if t == "string" or t == "boolean" then return tostring(v) end
	return "<" .. t .. ">"
end

local function ship_units(side)
	local out = {}
	for _, id in ipairs(order) do
		local e = roster[id]
		if e.kind == "ship" and (side == nil or e.side == side) then out[#out + 1] = id end
	end
	return out
end

local function alive_unit(id)
	local e = roster[id]
	if not e then return false end
	local men = safe_call(e.u, "number_of_men_alive")
	if type(men) ~= "number" or men <= 0 then return false end
	if safe_call(e.u, "is_routing") == true then return false end
	return true
end

local function dist_ids(a, b)
	local ax, az = pos_of(roster[a].u)
	local bx, bz = pos_of(roster[b].u)
	if not ax or not bx then return nil end
	return math.sqrt((ax - bx) ^ 2 + (az - bz) ^ 2)
end

local function nearest_foe_ship(id)
	local best, bd = nil, nil
	for _, e in ipairs(ship_units("E")) do
		if alive_unit(e) then
			local d = dist_ids(id, e)
			if d and (not bd or d < bd) then best, bd = e, d end
		end
	end
	return best, bd
end

local function plog(line)
	pcall(function()
		local f = open("twai_probe_log.txt", "a")
		if f then f:write(line .. "\n"); f:close() end
	end)
end

-- Probes 4f (new 2026-11-05 afternoon) ------------------------------------------------------------
-- Both probes take over only a few AI units for a short time. During the probe the bridge ignores
-- orders from Python for these units (probe_busy), so that nothing gets in the way.
-- Every probe unit is marked with highlight. Results: twai_log.txt (short), twai_probe_log.txt (detailed),
-- in a naval battle also twai_naval_log.txt.
--
-- Siege probe (only if twai_stadt_ziele.txt is fresh; Python writes it after the city is recognized;
-- off with twai_belagerungsprobe_aus.txt). Sequence from battle start in game seconds:
--   +1  buildings: bm:buildings():item(k) for every gate in two ways, only types and values into the log
--   +3  which functions a unitcontroller and a unit have (only look, call nothing)
--   +4  order probe: unit onto a point in the middle of a block of houses, read ordered_position and movement at once
--   +10 the same unit onto a free point next to it, read again
--   +18 wall probe: send a unit near a wall piece onto exactly that wall piece, record the height
--   +60 AI attacks: gate probe with attack_building on the nearest gate. AI defends: unit onto a tower.
--   +95 all probe units free, end
--
-- New naval probe (replaces the old one from 4c to 4e; off with twai_navaltest_aus.txt). Test ship = AI ship with the
-- most men. Sequence from battle start:
--   +3   every AI ship: can_perform_special_ability for hard_10, hard_20, hard_30 (Row Hard) and focus_fire;
--        look at the functions of the unitcontroller
--   +5   test ship sails fast at the nearest player ship
--   +15  trigger Row Hard (the longest it can)
--   +30  phase A: melee off, attack_unit
--   +70  phase B: melee on, attack_unit
--   +110 phase C: halt, fire_at_will on (if the function exists), then attack_unit
--   +140 test ship free, end
-- In twai_naval_log.txt the last column holds the phase, the distance to the target and the target's men.


local function has_fn(o, name)
	local ok, v = pcall(function() return o[name] end)
	return ok and v ~= nil
end

local UC_FUNCS = {"goto_location", "goto_location_angle_width", "attack_unit", "attack_building", "attack_location",
	"melee", "fire_at_will", "set_fire_at_will", "skirmish", "withdraw", "halt", "perform_special_ability",
	"teleport_to_location", "change_move_speed", "climb", "use_siege_equipment", "deploy_siege_equipment",
	"attack_with_siege_equipment", "board", "ram"}
local UNIT_FUNCS = {"ordered_position", "is_on_walls", "is_on_wall", "on_walls", "is_in_settlement",
	"has_siege_engine", "siege_engine", "has_siege_equipment", "is_attached_to_siege_engine", "is_climbing",
	"is_boarding", "is_ramming", "is_fire_at_will", "fire_at_will", "is_in_melee_mode", "melee_mode"}

local function list_funcs(label, uc, u)
	local a, b = {}, {}
	if uc then for _, n in ipairs(UC_FUNCS) do if has_fn(uc, n) then a[#a + 1] = n end end end
	if u then for _, n in ipairs(UNIT_FUNCS) do if has_fn(u, n) then b[#b + 1] = n end end end
	local txt = "unitcontroller: " .. (#a > 0 and table.concat(a, " ") or "-") .. " | unit: " ..
		(#b > 0 and table.concat(b, " ") or "-")
	plog("funcs " .. label .. " " .. txt)
	log("Probe functions " .. label .. ": " .. txt)
end

local function vec(x, z)
	local v = battle_vector:new()
	v:set(x, 0, z)
	return v
end

local function vec_str(v)
	if type(v) ~= "userdata" and type(v) ~= "table" then return v2s(v) end
	local x, z = safe_call(v, "get_x"), safe_call(v, "get_z")
	if type(x) == "number" and type(z) == "number" then return string.format("(%.1f,%.1f)", x, z) end
	return "<" .. type(v) .. ">"
end

local function unit_line(id)
	local u = roster[id].u
	local x, z = pos_of(u)
	local p = safe_call(u, "position")
	local y = p and safe_call(p, "get_y")
	return string.format("pos=(%s,%s) height=%s moving=%s ordered=%s men=%s",
		x and string.format("%.1f", x) or "nil", z and string.format("%.1f", z) or "nil", v2s(y),
		v2s(safe_call(u, "is_moving")), vec_str(safe_call(u, "ordered_position")), v2s(safe_call(u, "number_of_men_alive")))
end

local function take_probe(id)
	local uc = get_ctrl(id)
	if not uc then return nil end
	probe_busy[id] = true
	pcall(function() uc:highlight(true) end)
	return uc
end

local function free_probe(id)
	probe_busy[id] = nil
	if ctrl[id] then
		pcall(function() ctrl[id]:highlight(false) end)
		pcall(function() ctrl[id]:release_control() end)
		ctrl[id] = nil
	end
end

local function dist_xz(id, x, z)
	local ux, uz = pos_of(roster[id].u)
	if not ux then return nil end
	return math.sqrt((ux - x) ^ 2 + (uz - z) ^ 2)
end

-- not general, alive, no ships; by distance to (x, z); skip = table of ids already used
local function nearest_ai_inf(x, z, skip, want_missile)
	local best, bd = nil, nil
	for _, id in ipairs(order) do
		local e = roster[id]
		if e.side == "A" and e.kind == "inf" and e.gen ~= "true" and alive_unit(id) and not (skip and skip[id]) then
			local rng = safe_call(e.u, "missile_range")
			local missile = type(rng) == "number" and rng > 0
			if want_missile == nil or want_missile == missile then
				local d = dist_xz(id, x, z)
				if d and (not bd or d < bd) then best, bd = id, d end
			end
		end
	end
	return best, bd
end


local function check_naval()
	if naval ~= nil then return naval end
	local ships, all = 0, 0
	for _, id in ipairs(order) do
		all = all + 1
		if roster[id].kind == "ship" then ships = ships + 1 end
	end
	if all == 0 then return false end
	naval = ships * 2 >= all
	log("Naval probe: " .. ships .. " of " .. all .. " units are ships, naval battle=" .. tostring(naval))
	if not naval then return false end
	log("Naval probe: test sequence " .. ((np and np.on) and "ON (Z18p, twai_navalprobe_on.txt)" or "off (needs twai_navalprobe_on.txt)"))
	nlog("# " .. os.date("%Y-%m-%d %H:%M:%S") .. " new naval battle")
	-- one-time list of all ships
	for _, id in ipairs(ship_units()) do
		local u = roster[id].u
		nlog(string.format("info %s typ=%s name=%s men=%s start_men=%s ammo=%s start_ammo=%s range=%s artillery=%s ability=%s dismounted=%s",
			id, roster[id].typ, v2s(safe_call(u, "name")), v2s(safe_call(u, "number_of_men_alive")),
			v2s(safe_call(u, "initial_number_of_men")), v2s(safe_call(u, "ammo_left")),
			v2s(safe_call(u, "starting_ammo")), v2s(safe_call(u, "missile_range")),
			v2s(safe_call(u, "is_artillery")), v2s(safe_call(u, "current_special_ability")),
			v2s(safe_call(u, "is_dismounted_ships"))))
	end
	-- army:ships() per army
	local alls = bm:alliances()
	for _, side in ipairs({{"A", ai_idx}, {"E", pl_idx}}) do
		local armies = alls:item(side[2]):armies()
		for a = 1, armies:count() do
			local sh = safe_call(armies:item(a), "ships")
			local n = sh and safe_call(sh, "count")
			nlog("ships() " .. side[1] .. a .. " count=" .. v2s(n))
		end
	end
	nlog("u,tick,id,x,z,bearing,speed_ms,men,routing,moving,fast,fire,ammo,test,men_unary,shattered,leaving,hull,sail")
	nlog("s,tick,army,nr,name,type,x,z,men,hull,sail,routing,surrendered")
	return true
end

local function naval_record()
	for _, id in ipairs(ship_units()) do
		local u = roster[id].u
		local x, z = pos_of(u)
		local speed = "nil"
		local p = naval_prev[id]
		if x and p and tick > p.t then
			speed = string.format("%.2f", math.sqrt((x - p.x) ^ 2 + (z - p.z) ^ 2) / (tick - p.t))
		end
		if x then naval_prev[id] = {x = x, z = z, t = tick} end
		nlog(string.format("u,%d,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s", tick, id,
			x and string.format("%.1f", x) or "nil", z and string.format("%.1f", z) or "nil",
			v2s(safe_call(u, "bearing")), speed, v2s(safe_call(u, "number_of_men_alive")),
			v2s(safe_call(u, "is_routing")), v2s(safe_call(u, "is_moving")), v2s(safe_call(u, "is_moving_fast")),
			v2s(safe_call(u, "is_under_missile_attack")), v2s(safe_call(u, "ammo_left")),
			(np and (id == np.t or id == np.p) and np.phase > 0 and np.phase < 99) and string.format("%s%d d=%s",
				id == np.t and "T" or "P", np.phase, v2s(np.t and np.p and dist_ids(np.t, np.p))) or "") ..
			(np_record_extra and ("," .. np_record_extra(id)) or ""))
	end
	local alls = bm:alliances()
	for _, side in ipairs({{"A", ai_idx}, {"E", pl_idx}}) do
		local armies = alls:item(side[2]):armies()
		for a = 1, armies:count() do
			local sh = safe_call(armies:item(a), "ships")
			local n = sh and safe_call(sh, "count")
			if type(n) == "number" then
				for k = 1, n do
					local s = safe_call(sh, "item", k)
					if s then
						local p = safe_call(s, "position")
						local sx = p and safe_call(p, "get_x")
						local sz = p and safe_call(p, "get_z")
						nlog(string.format("s,%d,%s%d,%d,%s,%s,%s,%s,%s,%s,%s,%s,%s", tick, side[1], a, k,
							v2s(safe_call(s, "name")), v2s(safe_call(s, "type")), v2s(sx), v2s(sz),
							v2s(safe_call(s, "number_of_men_alive")), v2s(safe_call(s, "hull_damage")),
							v2s(safe_call(s, "sail_damage")), v2s(safe_call(s, "is_routing")),
							v2s(safe_call(s, "is_surrendered"))))
					end
				end
			end
		end
	end
end

-- Z18p naval probe (2026-11-07) ---------------------------------------------------------------------------------------
-- Found in empire.retail.dll (method tables of the Lua classes, Z18p): battle.unit has NO hull getter (43 methods: ...
-- number_of_men_alive, unary_of_men_alive, has_ships, is_shattered, is_leaving_battle, ...). hull_damage / sail_damage
-- exist only on battle.ship (army:ships(), 0 objects on 05.11.) and battle.commandevent:get_ship(). The unitcontroller has
-- change_current_walk_speed, change_move_speed, melee, perform_special_ability, set_invincible, rotate, step_forward.
-- Command events (register_command_handler) are named "Change Melee", "Board Ship", "Special Ability", "Shot Type",
-- "Naval Shot Type", "Attack Unit", "Attack Ship", "Change Speed", "Entity Hit", "Ship Repaired", ... with get_name,
-- get_bool1, get_string1, get_position, get_unit, get_building, get_ship.
-- The probe runs only with twai_navalprobe_on.txt (default off; off for good: twai_naval_off.txt). Crash guard: the name
-- of every new step goes into twai_naval_trying.txt before the call; if the game dies there, the next start moves it to
-- twai_naval_bad.txt and the step is never called again. Test ship T = AI ship with the most men (highlighted); player
-- ship P = player ship nearest to T (highlighted, controller WITHOUT take_control, so the owner keeps command).
-- Sequence from battle start (game seconds):
--   +3   pick T and P, list functions, command handler on (logs every command with its getters, also the owner's key B)
--   +5   T sails at P walking               | +25..+40 speed of T and P (baseline)
--   +40  change_current_walk_speed(0.5) on T and P (P: the owner keeps P sailing straight) | +50..+65 speed
--   +65  walk speed 1.0 again; T change_move_speed(true) | +75..+90 speed
--   +90  T Row Hard: perform_special_ability hard_30, hard_20, hard_10 (first one accepted) | +92..+105 speed
--   +110 phase A: T melee(false), attack P | +135 phase B: melee(true), attack P
--   +160 phase C: perform_special_ability("board_ship"), attack P
--   +185 set_invincible(true) on T and P (owner rule: ram/shoot/board T, does it take damage, can it be boarded?)
--   +240 invincible off, walk speed 1.0, T and P released, end
-- Results: twai_log.txt lines "Naval probe ...", details and the 2 s ship lines in twai_naval_log.txt.

local NP_CMD_MAX = 30      -- command lines per command name before only every 50th is logged
local NP_ROW_KEYS = {"hard_30", "hard_20", "hard_10"}
np = {on = false, off_why = nil, bad = {}, phase = 0, t = nil, p = nil, tuc = nil, puc = nil, cmdn = {},
	cmd_checked = {}, shipobj = {}, meas = {}, handler = false}

local function np_mark(txt)
	pcall(function() local w = open("twai_naval_trying.txt", "w"); if w then w:write(txt); w:close() end end)
end

-- fn under the crash guard of step; returns ok, err
local function np_try(step, fn)
	if np.bad[step] then return false, "skipped (twai_naval_bad.txt)" end
	np_mark(step)
	local ok, err = pcall(fn)
	np_mark("")
	return ok, err
end

local function np_setup()
	pcall(function()
		local r = open("twai_naval_trying.txt", "r")
		if not r then return end
		local last = (r:read("*a") or ""):gsub("%s+$", ""); r:close()
		if last ~= "" then
			local a = open("twai_naval_bad.txt", "a")
			if a then a:write(last .. "\n"); a:close() end
			np_mark("")
			log("Naval probe: the last battle stopped during " .. last .. ": never tried again (twai_naval_bad.txt)")
		end
	end)
	pcall(function()
		local r = open("twai_naval_bad.txt", "r")
		if not r then return end
		for line in (r:read("*a") or ""):gmatch("[^\n]+") do
			local step = line:match("^(%S+)")
			if step then np.bad[step] = true end
		end
		r:close()
	end)
	local on, off = false, false
	pcall(function() local r = open("twai_navalprobe_on.txt", "r"); if r then r:close(); on = true end end)
	pcall(function() local r = open("twai_naval_off.txt", "r"); if r then r:close(); off = true end end)
	np.on = on and not off
	np.off_why = off and "twai_naval_off.txt" or (not on and "no twai_navalprobe_on.txt" or nil)
	local bad = {}
	for k in pairs(np.bad) do bad[#bad + 1] = k end
	table.sort(bad)
	log("Naval probe Z18p: " .. (np.on and "ON" or ("off (" .. np.off_why .. ")")) ..
		(#bad > 0 and (" | bad steps: " .. table.concat(bad, " ")) or ""))
end

-- roster id of a game object: same userdata, else the nearest roster unit within 5 m
local function np_id_of(o)
	for _, id in ipairs(order) do if roster[id].u == o then return id end end
	local x, z = pos_of(o)
	if not x then return "?" end
	local best, bd = nil, nil
	for _, id in ipairs(order) do
		local ex, ez = pos_of(roster[id].u)
		if ex then
			local d = (ex - x) ^ 2 + (ez - z) ^ 2
			if not bd or d < bd then best, bd = id, d end
		end
	end
	if best and bd < 25 then return best end
	return "?"
end

local function np_ship_line(s)
	return string.format("ship=%s/%s hull=%s sail=%s", v2s(safe_call(s, "type")), v2s(safe_call(s, "name")),
		v2s(safe_call(s, "hull_damage")), v2s(safe_call(s, "sail_damage")))
end

-- game calls this for every command event (global by name, as Battle_Manager_Battle_Results in lib_battlemanager.lua)
function twai_naval_cmd(event)
	if sw and sw.on and np.handler_ok then pcall(sw.cmd, event) end   -- LND2probe watch: fed from here while this handler is registered
	local ok, err = pcall(function()
		local name = tostring(safe_call(event, "get_name"))
		local n = (np.cmdn[name] or 0) + 1
		np.cmdn[name] = n
		if n > NP_CMD_MAX and n % 50 ~= 0 then return end
		local parts = {"cmd", tostring(tick), name, "n=" .. n}
		local fresh = not np.cmd_checked[name]
		if not np.bad.cmd_getters then
			if fresh then np_mark("cmd_getters " .. name) end
			parts[#parts + 1] = "bool1=" .. v2s(safe_call(event, "get_bool1"))
			parts[#parts + 1] = "string1=" .. v2s(safe_call(event, "get_string1"))
			local u = safe_call(event, "get_unit")
			parts[#parts + 1] = "unit=" .. (u ~= nil and np_id_of(u) or "nil")
			parts[#parts + 1] = "pos=" .. vec_str(safe_call(event, "get_position"))
			if fresh then np_mark("") end
		end
		if not np.bad.cmd_ship then
			if fresh then np_mark("cmd_ship " .. name) end
			local s = safe_call(event, "get_ship")
			if s ~= nil then
				local id = np_id_of(s)
				parts[#parts + 1] = "ship_of=" .. id .. " " .. np_ship_line(s)
				if id ~= "?" and not np.shipobj[id] then
					np.shipobj[id] = s
					log("Naval probe: battle.ship object for " .. id .. " from command \"" .. name .. "\": " .. np_ship_line(s))
				end
			else
				parts[#parts + 1] = "ship=nil"
			end
			if fresh then np_mark("") end
		end
		np.cmd_checked[name] = true
		local line = table.concat(parts, ",")
		nlog(line)
		if n == 1 then log("Naval probe command: " .. line) end
	end)
	if not ok then log("Naval probe command handler error: " .. tostring(err)) end
end

local function np_handler_on()
	if np.handler then return end
	np.handler = true
	local ok, err = np_try("cmd_handler", function()
		local b = bm.battle
		if not b then error("bm.battle missing") end
		b:register_command_handler("twai_naval_cmd")
	end)
	log("Naval probe: command handler " .. (ok and "registered (twai_naval_cmd)" or ("failed: " .. tostring(err))))
	if ok then np.handler_ok = true end   -- LND2probe watch: its own handler then stays silent (no double lines)
end

local function np_meas_start(label, id)
	local x, z = pos_of(roster[id].u)
	if x then np.meas[label .. id] = {x = x, z = z, t = tick} end
end

local function np_meas_end(label, id)
	local m = np.meas[label .. id]
	local x, z = pos_of(roster[id].u)
	if not m or not x or tick <= m.t then
		log("Naval probe speed " .. label .. " " .. id .. ": no measurement")
		return nil
	end
	local v = math.sqrt((x - m.x) ^ 2 + (z - m.z) ^ 2) / (tick - m.t)
	log(string.format("Naval probe speed %s %s: %.2f m/s over %d s (moving=%s)", label, id, v, tick - m.t,
		v2s(safe_call(roster[id].u, "is_moving"))))
	nlog(string.format("speed,%d,%s,%s,%.2f", tick, label, id, v))
	return v
end

-- one call on T or P under the guard; logs the answer
local function np_call(step, who, uc, label, fn)
	if not uc then log("Naval probe " .. label .. " on " .. tostring(who) .. ": no controller"); return false end
	local ok, err = np_try(step, fn)
	log("Naval probe " .. label .. " on " .. tostring(who) .. ": " .. (ok and "ok" or ("failed: " .. tostring(err))))
	return ok
end

local NP_UC_FUNCS = {"change_current_walk_speed", "change_move_speed", "melee", "perform_special_ability",
	"set_invincible", "change_shot_type", "change_behaviour_active", "fire_at_will", "rotate", "step_forward",
	"attack_unit", "goto_location", "withdraw", "kill"}
local NP_UNIT_FUNCS = {"unary_of_men_alive", "initial_number_of_men", "is_shattered", "is_leaving_battle",
	"is_valid_target", "has_ships", "is_dismounted_ships", "is_behaviour_active", "current_special_ability",
	"hull_damage", "sail_damage"}

local function np_funcs(label, uc, u)
	local a, b = {}, {}
	if uc then for _, n in ipairs(NP_UC_FUNCS) do if has_fn(uc, n) then a[#a + 1] = n end end end
	if u then for _, n in ipairs(NP_UNIT_FUNCS) do if has_fn(u, n) then b[#b + 1] = n end end end
	log("Naval probe functions " .. label .. ": unitcontroller: " .. (#a > 0 and table.concat(a, " ") or "-") ..
		" | unit: " .. (#b > 0 and table.concat(b, " ") or "-"))
end

local function np_attack(label)
	if not np.tuc then return end
	if not np.p or not alive_unit(np.p) then np.p = nearest_foe_ship(np.t) end
	if not np.p then log("Naval probe " .. label .. ": no player ship left"); return end
	local ok = do_attack(np.tuc, roster[np.p].u)
	log(string.format("Naval probe %s: attack_unit %s -> %s %s, distance %s m", label, np.t, np.p,
		ok and "ok" or "failed", v2s(dist_ids(np.t, np.p))))
end

local function np_end()
	np.phase = 99
	if np.tuc then
		pcall(function() np.tuc:set_invincible(false) end)
		pcall(function() np.tuc:change_current_walk_speed(1.0) end)
	end
	if np.puc then
		pcall(function() np.puc:set_invincible(false) end)
		pcall(function() np.puc:change_current_walk_speed(1.0) end)
		pcall(function() np.puc:highlight(false) end)
		pcall(function() np.puc:release_control() end)
	end
	if np.t then free_probe(np.t) end
	local names = {}
	for k, v in pairs(np.cmdn) do names[#names + 1] = k .. "=" .. v end
	table.sort(names)
	log("Naval probe finished (" .. os.date("%H:%M:%S") .. "): T and P released. Commands seen: " ..
		(#names > 0 and table.concat(names, " ") or "-"))
end

-- extra columns of the 2 s ship line: crew share, shattered, leaving, hull and sail of a battle.ship object if one was
-- found for this ship (army:ships() item or command event get_ship); first hull read under the guard step ship_hull
np_record_extra = function(id)
	local u = roster[id].u
	local hull, sail = "nil", "nil"
	local s = np.shipobj[id]
	if s and not np.bad.ship_hull then
		local fresh = not np.hull_ok
		if fresh then np_mark("ship_hull " .. id) end
		hull, sail = v2s(safe_call(s, "hull_damage")), v2s(safe_call(s, "sail_damage"))
		if fresh then np_mark(""); np.hull_ok = true end
	end
	return string.format("%s,%s,%s,%s,%s", v2s(safe_call(u, "unary_of_men_alive")), v2s(safe_call(u, "is_shattered")),
		v2s(safe_call(u, "is_leaving_battle")), hull, sail)
end

local function naval_test()
	if not np.on or not naval_start or np.phase >= 99 then return end
	local s = tick - naval_start
	local T, P = np.t, np.p
	if np.phase == 0 and s >= 3 then
		np.phase = 1
		np_handler_on()
		local best, bmen = nil, -1
		for _, id in ipairs(ship_units("A")) do
			local men = safe_call(roster[id].u, "number_of_men_alive")
			if alive_unit(id) and type(men) == "number" and men > bmen then best, bmen = id, men end
		end
		if not best then log("Naval probe: no AI ship for the test"); np_end(); return end
		np.t = best
		np.p = nearest_foe_ship(best)
		np.tuc = take_probe(best)
		if not np.tuc then log("Naval probe: test ship not controllable"); np_end(); return end
		np_funcs("T " .. best, np.tuc, roster[best].u)
		if np.p then
			local e = roster[np.p]
			np_try("player_uc", function()
				local uc = army_of("E", e.a):create_unit_controller()
				uc:add_units(e.u)
				np.puc = uc
			end)
			if np.puc then pcall(function() np.puc:highlight(true) end) end
			log("Naval probe: player ship P = " .. np.p .. " " .. e.typ .. (np.puc and " (controller without take_control, highlighted)" or " (no controller)"))
		end
		log(string.format("Naval probe start (%s): T = %s %s, P = %s. Owner: from now on keep P sailing straight ahead (walk, not run) until +120 s; at any time press B on P a few times and attack once in every mode.",
			os.date("%H:%M:%S"), best, roster[best].typ, tostring(np.p)))
	elseif np.phase == 1 and s >= 5 then
		np.phase = 2
		if P then
			local tx, tz = pos_of(roster[P].u)
			local ok, err = pcall(function() np.tuc:goto_location(vec(tx, tz), false) end)
			log(string.format("Naval probe: T %s sails (walk) at P %s, distance %s m: %s", T, P, v2s(dist_ids(T, P)),
				ok and "ok" or tostring(err)))
		end
	elseif np.phase == 2 and s >= 25 then
		np.phase = 3
		np_meas_start("base", T); if P then np_meas_start("base", P) end
	elseif np.phase == 3 and s >= 40 then
		np.phase = 4
		np_meas_end("base", T); if P then np_meas_end("base", P) end
		np_call("speed_walk", T, np.tuc, "change_current_walk_speed(0.5)", function() np.tuc:change_current_walk_speed(0.5) end)
		if np.puc then
			np_call("speed_player", P, np.puc, "change_current_walk_speed(0.5) (player ship)", function() np.puc:change_current_walk_speed(0.5) end)
		end
	elseif np.phase == 4 and s >= 50 then
		np.phase = 5
		np_meas_start("half", T); if P then np_meas_start("half", P) end
	elseif np.phase == 5 and s >= 65 then
		np.phase = 6
		np_meas_end("half", T); if P then np_meas_end("half", P) end
		pcall(function() np.tuc:change_current_walk_speed(1.0) end)
		if np.puc then pcall(function() np.puc:change_current_walk_speed(1.0) end) end
		np_call("move_speed", T, np.tuc, "change_move_speed(true)", function() np.tuc:change_move_speed(true) end)
	elseif np.phase == 6 and s >= 75 then
		np.phase = 7
		np_meas_start("back", T); if P then np_meas_start("back", P) end
	elseif np.phase == 7 and s >= 90 then
		np.phase = 8
		np_meas_end("back", T); if P then np_meas_end("back", P) end
		local done = false
		for _, k in ipairs(NP_ROW_KEYS) do
			if not done then
				local ok, err = np_try("rowhard", function() np.tuc:perform_special_ability(k) end)
				log("Naval probe Row Hard " .. T .. " " .. k .. ": " .. (ok and "ok" or ("failed: " .. tostring(err))))
				done = ok
			end
		end
		np_meas_start("row", T)
	elseif np.phase == 8 and s >= 105 then
		np.phase = 9
		np_meas_end("row", T)
	elseif np.phase == 9 and s >= 110 then
		np.phase = 10
		log("Naval probe phase A (" .. os.date("%H:%M:%S") .. "): T melee off, attack P. Owner: does T shoot, ram or board?")
		np_call("melee", T, np.tuc, "melee(false)", function() np.tuc:melee(false) end)
		np_attack("phase A")
	elseif np.phase == 10 and s >= 135 then
		np.phase = 11
		log("Naval probe phase B (" .. os.date("%H:%M:%S") .. "): T melee on, attack P. Owner: shoot, ram or board?")
		np_call("melee", T, np.tuc, "melee(true)", function() np.tuc:melee(true) end)
		np_attack("phase B")
	elseif np.phase == 11 and s >= 160 then
		np.phase = 12
		log("Naval probe phase C (" .. os.date("%H:%M:%S") .. "): T board_ship ability, attack P. Owner: shoot, ram or board?")
		np_call("board_ability", T, np.tuc, "perform_special_ability(board_ship)", function() np.tuc:perform_special_ability("board_ship") end)
		np_attack("phase C")
	elseif np.phase == 12 and s >= 185 then
		np.phase = 13
		log("Naval probe invincible (" .. os.date("%H:%M:%S") .. "): T and P set_invincible(true). Owner: ram, shoot and board T; does T or P lose hull or men?")
		np_call("inv_ai", T, np.tuc, "set_invincible(true)", function() np.tuc:set_invincible(true) end)
		if np.puc then
			np_call("inv_player", P, np.puc, "set_invincible(true) (player ship)", function() np.puc:set_invincible(true) end)
		end
	elseif np.phase == 13 and s >= 240 then
		np_end()
	end
end

function twai_naval_tick()
	if not check_naval() then return end
	if not naval_start then
		local moving = 0
		for _, id in ipairs(order) do
			if safe_call(roster[id].u, "is_moving") == true then moving = moving + 1 end
		end
		if moving >= 3 then
			naval_start = tick
			log("Naval probe: battle start at tick " .. tick .. " (" .. moving .. " units moving)")
		end
	end
	if tick % NAVAL_EVERY == 0 then naval_record() end
	naval_test()
end

-- Land probe M0 (new 2026-11-05) -----------------------------------------------------------------
-- Runs only in land battles (less than half ships) and only if twai_landprobe_aus.txt is missing.
-- Play without the starter: the probe takes over up to 6 AI units for about 70 s.
-- 1. Every PROBE_EVERY ticks every unit with position, facing, movement into twai_probe_log.txt
--    (used to calibrate offline which direction bearing points).
-- 2. Once at battle start: which read functions exist for morale, fatigue, melee and height.
-- 3. Abilities: which ability each probe unit can trigger, trigger, state, off again.
-- 4. halt: unit marches off and is stopped after 5 s. Then released again.
-- Every probe unit is marked with highlight. Sequence from battle start in game seconds:
--   +4 read functions | +8 check abilities | +12 formation on | +22 state | +26 throw at ground
--   +36 formation off | +41 state | +46 march | +51 halt | +55 result | +70 all free, end

local PROBE_EVERY = 2
local ABILITY_KEYS = {
	"form_shield_wall", "form_testudo", "form_testudo_defensive", "dylans_test_1", "dylans_test_2",
	"form_hoplite_phalanx", "form_pike_wall", "form_pike_square", "form_hollow_square", "form_shield_screen",
	"form_flying_wedge", "form_diamond", "form_cavalry_testudo", "cantabrian_circle", "steady_retreat",
	"steady_advance", "frenzy", "draco", "screech", "rapid_volley", "precision_shot", "kill_elephants",
	"cavalry_counter_tactics", "manual_charge", "use_the_whip", "headhunt", "killing_spree",
	"a_mp_test_12", "a_mp_test_6", "a_mp_test_7", "a_mp_test_8", "a_mp_test_9", "a_mp_test_10", "a_mp_test_11",
}
local FORMATION_FIRST = {"form_shield_wall", "form_testudo", "dylans_test_1", "dylans_test_2",
	"form_hoplite_phalanx", "form_pike_wall", "form_hollow_square", "form_flying_wedge", "form_diamond",
	"cantabrian_circle", "form_testudo_defensive", "form_pike_square", "form_shield_screen", "form_cavalry_testudo"}
local THROW_KEYS = {"a_mp_test_11", "a_mp_test_10", "a_mp_test_9", "a_mp_test_8", "a_mp_test_7", "a_mp_test_6",
	"a_mp_test_12"}
local GETTERS = {
	"is_wavering", "is_shattered", "is_rallying", "morale", "current_morale", "morale_state", "get_morale",
	"fatigue", "fatigue_state", "get_fatigue", "is_tired", "is_exhausted", "is_fresh", "is_winded",
	"is_in_melee", "is_fighting", "is_engaged", "is_engaged_in_melee", "in_melee", "is_charging",
	"is_attacking", "is_under_attack", "is_idle", "is_hidden", "is_moving_fast", "is_running",
	"current_special_ability", "is_using_special_ability", "special_ability", "formation", "current_formation",
	"unit_class", "unit_category", "is_commanding_unit", "kill_count", "number_of_enemies_killed",
	"initial_number_of_men", "experience", "rank", "ordered_width", "ordered_position",
}

local land_off = false
local land_start = nil
local lp = {phase = 0, units = {}, can = {}}


local function land_units_of(side)
	local out = {}
	for _, id in ipairs(order) do
		local e = roster[id]
		if e.kind ~= "ship" and e.side == side and alive_unit(id) then out[#out + 1] = id end
	end
	return out
end

local function nearest_foe(id)
	local best, bd = nil, nil
	for _, e in ipairs(land_units_of("E")) do
		local d = dist_ids(id, e)
		if d and (not bd or d < bd) then best, bd = e, d end
	end
	return best, bd
end

local function probe_getters(id)
	local u = roster[id].u
	local parts = {}
	for _, name in ipairs(GETTERS) do
		local present = false
		pcall(function() present = u[name] ~= nil end)
		local v = safe_call(u, name)
		if present or v ~= nil then parts[#parts + 1] = name .. "=" .. v2s(v) end
	end
	local p = safe_call(u, "position")
	parts[#parts + 1] = "get_y=" .. v2s(p and safe_call(p, "get_y"))
	plog("getters " .. id .. " " .. roster[id].typ .. " gen=" .. tostring(roster[id].gen) .. ": " .. table.concat(parts, " "))
	log("Land probe read functions " .. id .. ": " .. table.concat(parts, " "))
end

local function can_list(id)
	local u = roster[id].u
	local yes, raw = {}, {}
	for _, k in ipairs(ABILITY_KEYS) do
		local v = safe_call(u, "can_perform_special_ability", k)
		raw[#raw + 1] = k .. "=" .. v2s(v)
		if v == true then yes[#yes + 1] = k end
	end
	return yes, raw
end

local function perform(id, key, target_id)
	local uc = get_ctrl(id)
	if not uc then return "not controllable" end
	local tu = target_id and roster[target_id] and roster[target_id].u
	local tv = nil
	if tu then
		local tx, tz = pos_of(tu)
		if tx then tv = battle_vector:new(); tv:set(tx, 0, tz) end
	end
	local ways = {
		{"(key)", function() uc:perform_special_ability(key) end},
		{"(key,true)", function() uc:perform_special_ability(key, true) end},
	}
	if tu then table.insert(ways, 1, {"(key,unit)", function() uc:perform_special_ability(key, tu) end}) end
	if tv then table.insert(ways, 1, {"(key,vector)", function() uc:perform_special_ability(key, tv) end}) end
	if not target_id then
		ways = {ways[#ways - 1], ways[#ways]}
	end
	local errs = {}
	for _, w in ipairs(ways) do
		local ok, err = pcall(w[2])
		if ok then return "ok " .. w[1] end
		errs[#errs + 1] = w[1] .. ": " .. tostring(err)
	end
	return "failed " .. table.concat(errs, " | ")
end

local function state_of(id)
	local u = roster[id].u
	return string.format("current=%s moving=%s men=%s", v2s(safe_call(u, "current_special_ability")),
		v2s(safe_call(u, "is_moving")), v2s(safe_call(u, "number_of_men_alive")))
end

local function land_probe_step()
	local s = tick - land_start
	if lp.phase == 0 and s >= 4 then
		lp.phase = 1
		local a, e = land_units_of("A"), land_units_of("E")
		if a[1] then probe_getters(a[1]) end
		for _, id in ipairs(a) do
			if roster[id].gen == "true" then
				if id ~= a[1] then probe_getters(id) end
				break
			end
		end
		if e[1] then probe_getters(e[1]) end
	elseif lp.phase == 1 and s >= 8 then
		lp.phase = 2
		local seen_typ = {}
		for _, id in ipairs(land_units_of("A")) do
			if #lp.units >= 6 then break end
			local typ = roster[id].typ
			if not seen_typ[typ] and roster[id].gen ~= "true" then
				seen_typ[typ] = true
				lp.units[#lp.units + 1] = id
				local yes, raw = can_list(id)
				lp.can[id] = yes
				plog("can " .. id .. " " .. typ .. ": " .. (#yes > 0 and table.concat(yes, " ") or "-"))
				if #lp.units == 1 then plog("can_raw " .. id .. ": " .. table.concat(raw, " ")) end
				log("Land probe " .. id .. " " .. typ .. " can: " .. (#yes > 0 and table.concat(yes, " ") or "-"))
				local uc = get_ctrl(id)
				if uc then pcall(function() uc:highlight(true) end) end
			end
		end
	elseif lp.phase == 2 and s >= 12 then
		lp.phase = 3
		for _, id in ipairs(lp.units) do
			local key = nil
			local can = {}
			for _, k in ipairs(lp.can[id] or {}) do can[k] = true end
			for _, k in ipairs(FORMATION_FIRST) do if can[k] then key = k; break end end
			if not key and #(lp.can[id] or {}) == 0 then key = "form_shield_wall" end   -- if can_... is missing
			lp["form_" .. id] = key
			if key then
				local res = perform(id, key, nil)
				plog("perform " .. id .. " " .. key .. ": " .. res)
				log("Land probe formation " .. id .. " " .. key .. ": " .. res)
			end
		end
	elseif lp.phase == 3 and s >= 22 then
		lp.phase = 4
		for _, id in ipairs(lp.units) do plog("state " .. id .. " after formation on: " .. state_of(id)) end
	elseif lp.phase == 4 and s >= 26 then
		lp.phase = 5
		for _, id in ipairs(lp.units) do
			local can = {}
			for _, k in ipairs(lp.can[id] or {}) do can[k] = true end
			for _, k in ipairs(THROW_KEYS) do
				if can[k] then
					local t, d = nearest_foe(id)
					local res = t and perform(id, k, t) or "no enemy"
					plog(string.format("throw %s %s at %s (%s m): %s", id, k, tostring(t), v2s(d), res))
					log("Land probe throw " .. id .. " " .. k .. ": " .. res)
					break
				end
			end
		end
	elseif lp.phase == 5 and s >= 36 then
		lp.phase = 6
		for _, id in ipairs(lp.units) do
			local key = lp["form_" .. id]
			if key then plog("perform off " .. id .. " " .. key .. ": " .. perform(id, key, nil)) end
		end
	elseif lp.phase == 6 and s >= 41 then
		lp.phase = 7
		for _, id in ipairs(lp.units) do plog("state " .. id .. " after formation off: " .. state_of(id)) end
	elseif lp.phase == 7 and s >= 46 then
		lp.phase = 8
		local id = lp.units[1]
		if id then
			local x, z = pos_of(roster[id].u)
			local t = nearest_foe(id)
			local tx, tz = x, z + 60
			if t then
				local ex, ez = pos_of(roster[t].u)
				local d = math.sqrt((ex - x) ^ 2 + (ez - z) ^ 2)
				if d > 1 then tx, tz = x + (ex - x) / d * 60, z + (ez - z) / d * 60 end
			end
			local v = battle_vector:new(); v:set(tx, 0, tz)
			local ok, err = pcall(function() get_ctrl(id):goto_location(v, false) end)
			lp.halt = {id = id, x = x, z = z}
			plog(string.format("halt-test %s march from (%.0f,%.0f) to (%.0f,%.0f): %s", id, x, z, tx, tz,
				ok and "ok" or tostring(err)))
		end
	elseif lp.phase == 8 and s >= 51 then
		lp.phase = 9
		if lp.halt then
			local x, z = pos_of(roster[lp.halt.id].u)
			lp.halt.hx, lp.halt.hz = x, z
			local ok, err = pcall(function() get_ctrl(lp.halt.id):halt() end)
			plog(string.format("halt-test %s halt at (%.0f,%.0f), %s walked: %s", lp.halt.id, x, z,
				v2s(math.sqrt((x - lp.halt.x) ^ 2 + (z - lp.halt.z) ^ 2)), ok and "ok" or tostring(err)))
		end
	elseif lp.phase == 9 and s >= 55 then
		lp.phase = 10
		if lp.halt and lp.halt.hx then
			local x, z = pos_of(roster[lp.halt.id].u)
			plog(string.format("halt-test %s 4 s after halt: %s m further, moving=%s", lp.halt.id,
				v2s(math.sqrt((x - lp.halt.hx) ^ 2 + (z - lp.halt.hz) ^ 2)),
				v2s(safe_call(roster[lp.halt.id].u, "is_moving"))))
		end
	elseif lp.phase == 10 and s >= 70 then
		lp.phase = 11
		for _, id in ipairs(lp.units) do
			if ctrl[id] then
				pcall(function() ctrl[id]:highlight(false) end)
				pcall(function() ctrl[id]:release_control() end)
				ctrl[id] = nil
			end
		end
		plog("end: all probe units released")
		log("Land probe finished, all probe units released")
	end
end

function twai_land_tick()
	if naval ~= false or land_off then return end
	if not land_start then
		local moving = 0
		for _, id in ipairs(order) do
			if safe_call(roster[id].u, "is_moving") == true then moving = moving + 1 end
		end
		if moving < 3 then return end
		land_start = tick
		log("Land probe: battle start at tick " .. tick)
		plog("# " .. os.date("%Y-%m-%d %H:%M:%S") .. " new land battle, battle start tick " .. tick)
		plog("p,tick,id,side,kind,type,x,z,bearing,moving,fast,men,general")
	end
	if tick % PROBE_EVERY == 0 then
		for _, id in ipairs(order) do
			local e = roster[id]
			local x, z = pos_of(e.u)
			plog(string.format("p,%d,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s", tick, id, e.side, e.kind, e.typ,
				x and string.format("%.1f", x) or "nil", z and string.format("%.1f", z) or "nil",
				v2s(safe_call(e.u, "bearing")), v2s(safe_call(e.u, "is_moving")),
				v2s(safe_call(e.u, "is_moving_fast")), v2s(safe_call(e.u, "number_of_men_alive")), tostring(e.gen)))
		end
	end
	if lp.phase < 11 then land_probe_step() end
end

-- ---------------------------------------------------------------- Siege probe

local siege = {checked = false, on = false, start = nil, phase = 0, t = nil, used = {}, track = {}}

-- Z13s: building state for Python, every 5 ticks: b=<k>,<health>,<owner> for the gates and towers of the targets file.
-- bm:buildings() anew for every building (way B of the building probe, safe in the probes of 05.11. and 06.11.).
local bstate = {lines = nil, tick = -99, off = nil}
building_lines = function()
	local t = siege.t
	if not t then return nil end
	if bstate.off == nil then
		bstate.off = false
		pcall(function()
			local r = open("twai_buildings_off.txt", "r")
			if r then r:close(); bstate.off = true end
		end)
		log("Building state lines " .. (bstate.off and "OFF (twai_buildings_off.txt)" or ("ON: " .. #t.gates .. " gates, " ..
			#t.towers .. " towers every 5 ticks")))
	end
	if bstate.off then return nil end
	if bstate.lines and tick - bstate.tick < 5 then return bstate.lines end
	local out = {}
	local function one(k)
		if not k then return end
		local b = nil
		pcall(function() b = bm:buildings():item(k) end)
		if not b then return end
		out[#out + 1] = string.format("b=%d,%s,%s", k, v2s(safe_call(b, "health")), v2s(safe_call(b, "alliance_owner_id")))
	end
	for _, g in ipairs(t.gates) do one(g.k) end
	for _, w in ipairs(t.towers) do one(w.k) end
	bstate.lines, bstate.tick = out, tick
	return out
end

-- Z13x: siege vehicles for Python, every 5 ticks: v=<i>,<x>,<z>. Their functions are listed once (lookup only).
local veh = {checked = false, off = false, lines = nil, tick = -99, logged = false}
local VEH_COUNT_FUNCS = {"vehicle_count", "count", "num_vehicles", "number_of_vehicles"}
local VEH_FUNCS = {"position", "health", "is_destroyed", "is_alive", "unit", "occupant", "occupying_unit", "is_occupied",
	"alliance_owner_id", "army", "type", "name", "key", "is_siege_tower", "is_battering_ram", "is_ladder"}

local function veh_mark(txt)
	pcall(function() local w = open("twai_vehicles_trying.txt", "w"); if w then w:write(txt); w:close() end end)
end

local function veh_setup()
	veh.checked = true
	pcall(function() local r = open("twai_vehicles_off.txt", "r"); if r then r:close(); veh.off = true end end)
	pcall(function() local r = open("twai_vehicles_bad.txt", "r"); if r then r:close(); veh.off = true end end)
	-- a marker left over means the last read killed the bridge: never again (delete twai_vehicles_bad.txt to retry)
	pcall(function()
		local r = open("twai_vehicles_trying.txt", "r")
		if r then
			local t = r:read("*a") or ""
			r:close()
			if t ~= "" then
				veh.off = true
				local w = open("twai_vehicles_bad.txt", "w")
				if w then w:write(t); w:close() end
			end
		end
	end)
	log("Vehicle state lines " .. (veh.off and "OFF (twai_vehicles_off.txt or twai_vehicles_bad.txt)" or "ON (every 5 ticks)"))
end

vehicle_lines = function()
	if not veh.checked then veh_setup() end
	if veh.off then return nil end
	if veh.lines and tick - veh.tick < 5 then return veh.lines end
	local out = {}
	veh_mark("read tick " .. tick)
	local ae = nil
	pcall(function() ae = bm:assault_equipment() end)
	if ae then
		local n = nil
		for _, f in ipairs(VEH_COUNT_FUNCS) do
			if n == nil and has_fn(ae, f) then pcall(function() n = ae[f](ae) end) end
		end
		local lim = math.min(tonumber(n) or 40, 60)
		for i = 1, lim do
			local v = nil
			local ok = pcall(function() v = ae:vehicle_item(i) end)
			if not ok or not v then break end
			local x, z = nil, nil
			pcall(function() local p = v:position(); x = p:get_x(); z = p:get_z() end)
			if type(x) ~= "number" or type(z) ~= "number" then break end
			out[#out + 1] = string.format("v=%d,%.1f,%.1f", i, x, z)
			if not veh.logged and i == 1 then
				local have = {}
				for _, fn in ipairs(VEH_FUNCS) do if has_fn(v, fn) then have[#have + 1] = fn end end
				log("Vehicle functions: " .. (#have > 0 and table.concat(have, " ") or "-"))
			end
		end
		if not veh.logged then
			local have = {}
			for _, fn in ipairs(VEH_COUNT_FUNCS) do if has_fn(ae, fn) then have[#have + 1] = fn end end
			log(string.format("Vehicles: %d (count function: %s)", #out, #have > 0 and table.concat(have, " ") or "none"))
		end
	elseif not veh.logged then
		log("Vehicles: bm:assault_equipment() not available")
	end
	veh.logged = true
	veh_mark("")
	veh.lines, veh.tick = out, tick
	return out
end

local function read_targets()
	local r = open("twai_stadt_ziele.txt", "r")
	if not r then return nil end
	local txt = r:read("*a"); r:close()
	if not txt or not string.find(txt, "\nend") then return nil end
	local t = {gates = {}, towers = {}, walls = {}, pieces = {}}
	for line in string.gmatch(txt, "[^\r\n]+") do
		local k, v = string.match(line, "^([%w_]+)=(.*)$")
		if k then
			local f = {}
			for part in string.gmatch(v, "[^,]+") do f[#f + 1] = part end
			if k == "time" then t.time = tonumber(v)
			elseif k == "tile" then t.tile = v
			elseif k == "ai_role" then t.role = v
			elseif k == "gate" then t.gates[#t.gates + 1] = {k = tonumber(f[1]), x = tonumber(f[2]), z = tonumber(f[3]), name = f[4]}
			elseif k == "tower" then t.towers[#t.towers + 1] = {k = tonumber(f[1]), x = tonumber(f[2]), z = tonumber(f[3])}
			elseif k == "wall" then t.walls[#t.walls + 1] = {k = tonumber(f[1]), x = tonumber(f[2]), z = tonumber(f[3]), name = f[4]}
			elseif k == "piece" then t.pieces[#t.pieces + 1] = {k = tonumber(f[1]), x = tonumber(f[2]), z = tonumber(f[3])}
			elseif k == "blocked" then t.blocked = {x = tonumber(f[1]), z = tonumber(f[2])}
			elseif k == "free" then t.free = {x = tonumber(f[1]), z = tonumber(f[2])}
			end
		end
	end
	return t
end

local function siege_check()
	if siege.checked then return siege.on end
	if naval == true then siege.checked = true; return false end
	if tick % 5 ~= 0 then return false end
	local t = read_targets()
	if t and t.time and math.abs(os.time() - t.time) < 900 then
		siege.checked = true
		-- Z13s: the probe takes AI units away from TWAI for 95 s: only on request (the old off marker still counts)
		local on, off = false, false
		pcall(function()
			local r = open("twai_siegeprobe_on.txt", "r")
			if r then r:close(); on = true end
			local r2 = open("twai_belagerungsprobe_aus.txt", "r")
			if r2 then r2:close(); off = true end
		end)
		siege.on = on and not off
		siege.t = t
		log(string.format("Siege probe: city %s, AI %s, %d gates, %d towers, %d wall pieces, probe %s",
			tostring(t.tile), tostring(t.role), #t.gates, #t.towers, #t.walls,
			siege.on and "ON (twai_siegeprobe_on.txt)" or "OFF (on only with twai_siegeprobe_on.txt)"))
		plog("# " .. os.date("%Y-%m-%d %H:%M:%S") .. " Siege probe " .. tostring(t.tile) .. " AI " .. tostring(t.role))
	elseif tick > 180 then
		siege.checked = true   -- no fresh target file: no siege or city not recognized
	end
	return siege.on
end

local function building_probe()
	local t = siege.t
	local bs = nil
	local ok, err = pcall(function() bs = bm:buildings() end)
	if not bs then plog("b,bm:buildings() not there: " .. tostring(err)); return end
	plog("b,count=" .. v2s(safe_call(bs, "count")))
	local function one(label, b, k)
		if not b then plog(string.format("b,%s,item(%d)=nil", label, k)); return end
		local name = safe_call(b, "name")
		local p = safe_call(b, "position")
		plog(string.format("b,%s,item(%d) typ=%s name=%s pos=%s health=%s destroyed=%s owner=%s",
			label, k, type(b), type(name) == "string" and name or ("<" .. type(name) .. ">"), vec_str(p),
			v2s(safe_call(b, "health")), v2s(safe_call(b, "is_destroyed")), v2s(safe_call(b, "alliance_owner_id"))))
	end
	-- Way A: one object bm:buildings(), gates first (test 6 started at 1 and got only functions from 2 on)
	for _, g in ipairs(t.gates) do
		local b = nil
		pcall(function() b = bs:item(g.k) end)
		one("A_" .. tostring(g.name), b, g.k)
	end
	-- Way B: bm:buildings() anew for every gate
	for _, g in ipairs(t.gates) do
		local b = nil
		pcall(function() b = bm:buildings():item(g.k) end)
		one("B_" .. tostring(g.name), b, g.k)
	end
	local b1 = nil
	pcall(function() b1 = bm:buildings():item(1) end)
	one("B_one", b1, 1)
	log("Siege probe: buildings read, see twai_probe_log.txt (lines b,)")
end

local function track(label, id, tx, tz)
	siege.track[#siege.track + 1] = {label = label, id = id, x = tx, z = tz}
end

local function siege_track_tick()
	for _, tr in ipairs(siege.track) do
		if roster[tr.id] then
			plog(string.format("t,%d,%s,%s,%s,target=(%.1f,%.1f) distance=%s", tick, tr.label, tr.id, unit_line(tr.id),
				tr.x, tr.z, v2s(dist_xz(tr.id, tr.x, tr.z))))
		end
	end
end

local function siege_order(label, id, x, z, run)
	local uc = take_probe(id)
	if not uc then log("Siege probe " .. label .. ": " .. id .. " not controllable"); return end
	local ok, ret = pcall(function() return uc:goto_location(vec(x, z), run) end)
	local now = unit_line(id)
	plog(string.format("o,%d,%s,%s,goto (%.1f,%.1f) %s return=%s afterwards %s", tick, label, id, x, z,
		ok and "ok" or ("ERROR " .. tostring(ret)), ok and v2s(ret) or "-", now))
	log(string.format("Siege probe %s: %s -> (%.0f,%.0f) %s, at once %s", label, id, x, z,
		ok and "ok" or tostring(ret), now))
	siege.track = {}
	track(label, id, x, z)
end

local function siege_step()
	local t = siege.t
	local s = tick - siege.start
	if siege.phase == 0 and s >= 1 then
		siege.phase = 1
		building_probe()
	elseif siege.phase == 1 and s >= 3 then
		siege.phase = 2
		local p = t.free or t.walls[1] or t.gates[1]
		local id = p and nearest_ai_inf(p.x, p.z, siege.used)
		if id then
			siege.a = id
			siege.used[id] = true
			list_funcs(id, take_probe(id), roster[id].u)
		else
			log("Siege probe: no AI infantry for the probe")
			siege.phase = 9
		end
	elseif siege.phase == 2 and s >= 4 then
		siege.phase = 3
		if t.blocked and siege.a then siege_order("Block", siege.a, t.blocked.x, t.blocked.z, false) end
	elseif siege.phase == 3 and s >= 10 then
		siege.phase = 4
		if t.free and siege.a then siege_order("Free", siege.a, t.free.x, t.free.z, false) end
	elseif siege.phase == 4 and s >= 18 then
		siege.phase = 5
		if siege.a then free_probe(siege.a) end
		local best, bw, bd = nil, nil, nil
		for _, w in ipairs(t.walls) do
			local id, d = nearest_ai_inf(w.x, w.z, siege.used)
			if id and (not bd or d < bd) then best, bw, bd = id, w, d end
		end
		if best then
			siege.used[best] = true
			siege.b = best
			plog(string.format("m,%d,Wall %s (building %d) at (%.1f,%.1f), unit %s %s m away, before %s",
				tick, tostring(bw.name), bw.k, bw.x, bw.z, best, v2s(bd), unit_line(best)))
			siege_order("Wall", best, bw.x, bw.z, true)
		else
			log("Siege probe: no wall piece or no unit for the wall probe")
		end
	elseif siege.phase == 5 and s >= 60 then
		siege.phase = 6
		if siege.b then free_probe(siege.b) end
		if t.role == "attacker" then
			local best, bg, bd = nil, nil, nil
			for _, g in ipairs(t.gates) do
				local id, d = nearest_ai_inf(g.x, g.z, siege.used)
				if id and (not bd or d < bd) then best, bg, bd = id, g, d end
			end
			if best then
				siege.used[best] = true
				siege.c = best
				local uc = take_probe(best)
				local b = nil
				pcall(function() b = bm:buildings():item(bg.k) end)
				local res = {}
				if uc and b then
					local ways = {
						{"(b)", function() uc:attack_building(b) end},
						{"(b,true)", function() uc:attack_building(b, true) end},
					}
					for _, w in ipairs(ways) do
						local ok, err = pcall(w[2])
						res[#res + 1] = w[1] .. "=" .. (ok and "ok" or tostring(err))
						if ok then break end
					end
				else
					res[1] = uc and "gate object nil" or "not controllable"
				end
				log("Siege probe Gate: " .. best .. " -> " .. tostring(bg.name) .. " attack_building " .. table.concat(res, " | "))
				plog(string.format("o,%d,Gate,%s,attack_building %s %s", tick, best, tostring(bg.name), table.concat(res, " | ")))
				siege.track = {}
				track("Gate", best, bg.x, bg.z)
			end
		else
			local best, bt, bd = nil, nil, nil
			for _, tw in ipairs(t.towers) do
				local id, d = nearest_ai_inf(tw.x, tw.z, siege.used, true)
				if id and (not bd or d < bd) then best, bt, bd = id, tw, d end
			end
			if best then
				siege.used[best] = true
				siege.c = best
				siege_order("Tower", best, bt.x, bt.z, true)
			else
				log("Siege probe Tower: no free AI missile unit for the tower probe")
			end
		end
	elseif siege.phase == 6 and s >= 95 then
		siege.phase = 9
		for id, _ in pairs(siege.used) do free_probe(id) end
		siege.track = {}
		log("Siege probe finished, all probe units released")
		plog("end siege probe")
	end
end

-- Engine probe (Z2a, 2026-11-06). Only while the siege probe is ON (siege_check). Read-only except one short
-- take_control / release_control test per run on one AI engine candidate. All log lines start with "Engine probe".
--  * +5 s after battle start and every 10 s: every unit of both sides: id, type, kind, position, height,
--    speed (from the position change), ammo, range, men, moving, abilities that can be performed.
--    Getters and unitcontroller functions are listed once per unit type.
--  * every 2 s: position and height of each engine candidate and of every player unit within 30 m of a wall point.
-- Engine candidate: kind "other" or a type name with ram, tower, ladder, siege, engine, sap, onager, ballista.
-- Off with twai_engineprobe_aus.txt.
local engine = {off = nil, last = nil, lastdock = nil, pos = {}, typ_done = {}, tc = nil, tc_done = false}
local ENG_ABILITY_KEYS = {"deploy_siege_equipment", "use_siege_equipment", "ram", "siege_tower", "ladder",
	"fire_pots", "oil", "release", "start_fire", "set_fire", "burn", "a_mp_test_12"}
local ENG_GETTERS = {"speed", "current_speed", "movement_speed", "unit_speed", "is_siege_engine", "is_siege_equipment",
	"has_siege_equipment", "is_engine", "is_artillery", "is_ram", "is_siege_tower", "is_ladder", "is_attached",
	"is_on_walls", "is_climbing", "can_climb", "unit_class", "unit_category", "hit_points", "health",
	"is_in_settlement", "is_attached_to_siege_engine", "has_siege_engine"}

local function eng_candidate(id)
	local e = roster[id]
	if e.kind == "other" then return true end
	local s = string.lower(e.typ or "")
	return (string.find(s, "ram", 1, true) or string.find(s, "tower", 1, true) or string.find(s, "ladder", 1, true)
		or string.find(s, "siege", 1, true) or string.find(s, "engine", 1, true) or string.find(s, "sap", 1, true)
		or string.find(s, "onager", 1, true) or string.find(s, "ballista", 1, true)) and true or false
end

local function eng_height(u)
	local p = safe_call(u, "position")
	return p and safe_call(p, "get_y")
end

local function eng_nearest_wall(x, z)
	local t = siege.t
	if not t or not x then return nil, nil end
	local best, bk = nil, nil
	for _, w in ipairs(t.walls) do
		local d = math.sqrt((w.x - x) ^ 2 + (w.z - z) ^ 2)
		if not best or d < best then best, bk = d, w.k end
	end
	return best, bk
end

local function eng_type_once(id)
	local e = roster[id]
	local key = e.side .. ":" .. e.typ
	if engine.typ_done[key] then return end
	engine.typ_done[key] = true
	local g = {}
	for _, name in ipairs(ENG_GETTERS) do
		local present = false
		pcall(function() present = e.u[name] ~= nil end)
		local v = safe_call(e.u, name)
		if present or v ~= nil then g[#g + 1] = name .. "=" .. v2s(v) end
	end
	local ab = {}
	for _, k in ipairs(ENG_ABILITY_KEYS) do
		local v = safe_call(e.u, "can_perform_special_ability", k)
		if v ~= nil then ab[#ab + 1] = k .. "=" .. v2s(v) end
	end
	log("Engine probe type " .. id .. " " .. e.side .. " " .. e.typ .. " kind=" .. e.kind .. " cand=" ..
		tostring(eng_candidate(id)) .. " getters: " .. (#g > 0 and table.concat(g, " ") or "-") ..
		" | ability tests: " .. (#ab > 0 and table.concat(ab, " ") or "-"))
end

local function eng_full(s)
	for _, id in ipairs(order) do
		local e = roster[id]
		if alive_unit(id) then
			local x, z = pos_of(e.u)
			local y = eng_height(e.u)
			local speed = nil
			local prev = engine.pos[id]
			if prev and x then speed = math.sqrt((x - prev.x) ^ 2 + (z - prev.z) ^ 2) / math.max(1, tick - prev.tick) end
			if x then engine.pos[id] = {x = x, z = z, tick = tick} end
			local yes = {}   -- Z13s: no can_perform_special_ability here: G2b (16:09) died right after can_list as G2 did
			-- Z2b: eng_type_once removed. In G2 (20261106_152505) every value read after it came back as
			-- <function> and the bridge stopped for the rest of the battle (likely the new siege ability keys).
			log(string.format("Engine probe t=%d %s %s kind=%s cand=%s pos=(%s,%s) h=%s speed=%s men=%s moving=%s ammo=%s range=%s abilities=%s",
				s, id, e.typ, e.kind, tostring(eng_candidate(id)), x and string.format("%.1f", x) or "nil",
				z and string.format("%.1f", z) or "nil", y and v2s(y) or "nil",
				speed and string.format("%.2f", speed) or "nil", v2s(safe_call(e.u, "number_of_men_alive")),
				v2s(safe_call(e.u, "is_moving")), v2s(safe_call(e.u, "ammo_left")), v2s(safe_call(e.u, "missile_range")),
				#yes > 0 and table.concat(yes, ",") or "-"))
		end
	end
end

local function eng_dock(s)
	for _, id in ipairs(order) do
		local e = roster[id]
		if alive_unit(id) and (eng_candidate(id) or e.side == "E") then
			local x, z = pos_of(e.u)
			local d, k = eng_nearest_wall(x, z)
			if eng_candidate(id) or (d and d <= 30) then
				local y = eng_height(e.u)
				log(string.format("Engine probe dock t=%d %s %s %s pos=(%s,%s) h=%s wall_dist=%s wall_k=%s men=%s moving=%s",
					s, id, e.typ, eng_candidate(id) and "ENGINE" or "foot", x and string.format("%.1f", x) or "nil",
					z and string.format("%.1f", z) or "nil", y and v2s(y) or "nil", d and string.format("%.1f", d) or "nil",
					tostring(k), v2s(safe_call(e.u, "number_of_men_alive")), v2s(safe_call(e.u, "is_moving"))))
			end
		end
	end
end

-- take_control test once on the first AI engine candidate (the bridge can only lead AI units)
local function eng_control_test(s)
	if engine.tc_done then return end
	if not engine.tc then
		for _, id in ipairs(order) do
			if roster[id].side == "A" and alive_unit(id) and eng_candidate(id) and not probe_busy[id] then
				local uc = nil
				local ok, err = pcall(function() uc = take_probe(id) end)
				log("Engine probe control test " .. id .. " " .. roster[id].typ .. ": take_control " ..
					((ok and uc) and "OK" or ("FAILED " .. tostring(err))))
				if ok and uc then list_funcs("engine " .. id, uc, roster[id].u) end
				engine.tc = {id = id, tick = tick, ok = ok and uc ~= nil}
				return
			end
		end
		if s > 30 then
			engine.tc_done = true
			log("Engine probe control test: no engine candidate on the AI side")
		end
	elseif tick - engine.tc.tick >= 3 then
		local id = engine.tc.id
		local ok, err = pcall(free_probe, id)
		log("Engine probe control test " .. id .. ": release_control " .. (ok and "OK" or ("FAILED " .. tostring(err))))
		engine.tc_done = true
	end
end

function twai_engine_tick()
	if not siege.on or not siege.start then return end
	if engine.off == nil then
		engine.off = false
		pcall(function()
			local r = open("twai_engineprobe_aus.txt", "r")
			if r then r:close(); engine.off = true end
		end)
		log("Engine probe " .. (engine.off and "OFF (twai_engineprobe_aus.txt)" or "ON"))
	end
	if engine.off then return end
	local s = tick - siege.start
	if s < 5 then return end
	if engine.last == nil or tick - engine.last >= 10 then
		engine.last = tick
		eng_full(s)
	end
	if engine.lastdock == nil or tick - engine.lastdock >= 2 then
		engine.lastdock = tick
		eng_dock(s)
	end
	eng_control_test(s)
end

function twai_siege_tick()
	if not siege_check() then return end
	if not siege.start then
		local moving = 0
		for _, id in ipairs(order) do
			if safe_call(roster[id].u, "is_moving") == true then moving = moving + 1 end
		end
		if moving < 3 and tick < 90 then return end
		siege.start = tick
		log("Siege probe: battle start at tick " .. tick)
	end
	if siege.phase < 9 then
		if tick % 2 == 0 then siege_track_tick() end
		siege_step()
	end
end

-- LND2probe watch (LND1 fix 11.12., owner go): log only, NO order to any unit. Records how a ship lands when the player
-- lands it by hand or the game AI lands it (research SHIP_own_landing.md section 5, probe P1, extended to both sides).
-- On with twai_shipland_watch_on.txt in the exchange folder; off with twai_shipland_off.txt or twai_shipland_bad.txt.
-- Crash guard of kind shipland (shared with o=ID,land): the first call of every getter, the command handler registration
-- and the method listing write twai_shipland_trying.txt first; a crash leaves it filled and the next battle moves it to
-- twai_shipland_bad.txt (watch and o=ID,land off until that file is deleted).
-- Lines into twai_log.txt (the start button copies that file into the session folder), prefix "LND2probe watch:",
-- at most sw.MAX per battle: command events (own handler twai_shipwatch_cmd from the battle start, or fed by
-- twai_naval_cmd while the naval probe holds a handler; after 60 of one name only every 25th, but the last 10 are kept
-- and written when a watched ship's ordered position changes, at its start and at its flip), per tick every unit with
-- has_ships() true on both sides from its first move (at most sw.MAX_SHIPS per side, each until sw.AFTER_S s after its
-- flip: has_ships true -> false, is_dismounted_ships false -> true or kind ship -> land). A ship line comes when a state value changes,
-- every tick for 10 s after a change when it moved > 0.5 m, else when it moved > 2 m and 5 s passed. At the flip one FLIP
-- line with the last 10 positions. Once per ship the method names of its unit object (metatable keys, no calls) and of an
-- existing unitcontroller (none is created). Runs from the bridge timer, so also when Python is not running.
-- 12.12. (still log only): "LND2probe land:" lines (sw.pull_tick, cap sw.LAND_MAX) for the AI land units while a ship
-- is with the game AI planner, and once per battle method lists plus "LND2probe methods hit" lines (sw.methods_tick).
sw = {on = nil, why = nil, lines = 0, MAX = 1500, cmd_lines = 0, MAX_CMD = 600, MAX_SHIPS = 8, AFTER_S = 30, nside = {AI = 0, player = 0}, recent = {},
	EVERY_S = 5, MOVE_M = 2, DENSE_S = 10, ships = {}, tested = {}, handler = false, cmdn = {}, mlists = {},
	errs = 0, capped = false,
	-- 12.12. pull source line (land) and method lists (m*): own caps, own error counts, never sw.err
	land_n = 0, LAND_MAX = 900, LAND_UNITS = 12, PULL_AFTER_S = 20, pull_until = nil, land_op = {}, land_errs = 0,
	METHODS_ON = false, m_done = false, m_plan = false, m_plan_note = false, m_errs = 0, was_ship = {},
	HIT = {"beach", "land", "disembark", "embark", "dock", "ship", "naval", "transport", "board"}}

-- one log line; lines with must = true (track, flip, end, handler) may use the last 60 lines of the cap
function sw.log(s, must)
	if sw.lines >= sw.MAX or (not must and sw.lines >= sw.MAX - 60) then
		if not sw.capped then sw.capped = true; log("LND2probe watch: line cap reached at tick " .. tick .. ", later ship lines dropped") end
		return
	end
	sw.lines = sw.lines + 1
	log("LND2probe watch: " .. s)
end

-- one getter (error = nil); the first call of each getter name runs under the crash guard of kind shipland
function sw.get(o, m, who)
	if sw.tested[m] then return safe_call(o, m) end
	newk_mark("shipland", "LND2 watch getter " .. m .. " on " .. tostring(who))
	local v = safe_call(o, m)
	newk_mark("shipland", "")
	sw.tested[m] = true
	return v
end

function sw.setup()
	sw.on = false
	local on = false
	pcall(function() local r = open("twai_shipland_watch_on.txt", "r"); if r then r:close(); on = true end end)
	if not newk.shipland then newk_setup() end
	local g = newk.shipland
	if not on then
		sw.why = "no twai_shipland_watch_on.txt"
	elseif g and g.off then
		sw.why = "kind shipland is off: " .. tostring(g.why)
	else
		sw.on = true
		lnd2.watch = true   -- 12.12.: exec keeps the last order per unit (lnd2.lo) for the pull source line
	end
	log("LND2probe watch: " .. (sw.on and ("ON (twai_shipland_watch_on.txt): log only, ships of both sides, at most " ..
		sw.MAX_SHIPS .. " moving ships per side, " .. sw.MAX .. " lines") or ("off (" .. tostring(sw.why) .. ")")))
end

-- one command event (name, tick, bool1, string1, unit, position)
function sw.cmd(event)
	if not sw.on then return end
	local name = tostring(sw.get(event, "get_name", "command event"))
	local n = (sw.cmdn[name] or 0) + 1
	sw.cmdn[name] = n
	local u = sw.get(event, "get_unit", "command event")
	local uid = u ~= nil and np_id_of(u) or "nil"
	local line = string.format("cmd %s t=%d n=%d bool1=%s string1=%s unit=%s%s pos=%s phase=%s", name, tick, n,
		v2s(sw.get(event, "get_bool1", "command event")), v2s(sw.get(event, "get_string1", "command event")), uid,
		sw.ships[uid] and " (watched ship)" or "", vec_str(sw.get(event, "get_position", "command event")), bphase)
	local c = {t = tick, line = line, logged = false}
	sw.recent[#sw.recent + 1] = c
	if #sw.recent > 10 then table.remove(sw.recent, 1) end
	if n > 60 and n % 25 ~= 0 then return end
	if sw.cmd_lines >= sw.MAX_CMD then return end
	sw.cmd_lines = sw.cmd_lines + 1
	c.logged = true
	sw.log(line)
end

-- held-back command lines of the last 3 ticks (throttled or over the cap) when a watched ship's order changes
function sw.flush(why)
	for _, c in ipairs(sw.recent) do
		if not c.logged and c.t >= tick - 3 then
			c.logged = true
			sw.log("held back (" .. why .. "): " .. c.line, true)
		end
	end
end

-- the game calls this for every command event (global by name, as twai_naval_cmd)
function twai_shipwatch_cmd(event)
	if np.handler_ok then return end   -- the naval probe's handler feeds the watch: one source, no double lines
	local ok, err = pcall(sw.cmd, event)
	if not ok then log("LND2probe watch: command handler error: " .. tostring(err)) end
end

function sw.handler_on()
	sw.handler = true
	if np.handler_ok then sw.log("command events come from the naval probe handler (twai_naval_cmd)", true); return end
	newk_mark("shipland", "LND2 watch register_command_handler")
	local ok, err = pcall(function()
		local b = bm.battle
		if not b then error("bm.battle missing") end
		b:register_command_handler("twai_shipwatch_cmd")
	end)
	newk_mark("shipland", "")
	sw.log("command handler " .. (ok and "registered (twai_shipwatch_cmd)" or ("failed: " .. tostring(err))) ..
		" at t=" .. tick .. " phase=" .. bphase, true)
end

-- sorted method names reachable on o: keys of its metatable and of the __index chain (names only, nothing is called)
function sw.names(o)
	local seen, out = {}, {}
	local ok, err = pcall(function()
		local t = getmetatable(o)
		local depth = 0
		while type(t) == "table" and depth < 4 do
			depth = depth + 1
			for k in pairs(t) do if type(k) == "string" and not seen[k] then seen[k] = true; out[#out + 1] = k end end
			local idx = rawget(t, "__index")
			if type(idx) ~= "table" then break end
			for k in pairs(idx) do if type(k) == "string" and not seen[k] then seen[k] = true; out[#out + 1] = k end end
			t = getmetatable(idx)
		end
		if depth == 0 then error("no readable metatable (" .. type(t) .. ")") end
	end)
	if not ok then return nil, tostring(err) end
	table.sort(out)
	return out
end

-- once per ship: method names of its unit and of an existing unitcontroller (the same list as before = one short line)
function sw.methods(id, e)
	newk_mark("shipland", "LND2 watch method names on " .. id)
	local uc, ucid = ctrl[id], id
	if not uc then for k, v in pairs(ctrl) do uc, ucid = v, k; break end end
	local objs = {{"unit", e.u}}
	if uc then objs[2] = {"unitcontroller (of " .. ucid .. ")", uc} end
	for _, w in ipairs(objs) do
		local list, why = sw.names(w[2])
		if not list then
			sw.log("methods " .. id .. " " .. w[1] .. ": " .. tostring(why))
		else
			local key = table.concat(list, " ")
			if sw.mlists[key] then
				sw.log("methods " .. id .. " " .. w[1] .. ": same " .. #list .. " names as " .. sw.mlists[key])
			else
				sw.mlists[key] = id .. " " .. w[1]
				local k, parts = 0, math.ceil(#list / 25)
				for i = 1, #list, 25 do
					k = k + 1
					sw.log(string.format("methods %s %s (%d names) %d/%d: %s", id, w[1], #list, k, parts,
						table.concat(list, " ", i, math.min(i + 24, #list))))
				end
				if #list == 0 then sw.log("methods " .. id .. " " .. w[1] .. ": metatable has no string keys") end
			end
		end
	end
	if not uc then sw.log("methods " .. id .. ": no unitcontroller exists (the watch creates none)") end
	newk_mark("shipland", "")
end

function sw.ship_tick(id, e, s)
	local u = e.u
	local x, z = pos_of(u)
	local b = sw.get(u, "bearing", id)
	local hs = sw.get(u, "has_ships", id)
	local dm = sw.get(u, "is_dismounted_ships", id)
	local mv = sw.get(u, "is_moving", id)
	local idle = sw.get(u, "is_idle", id)
	local op = vec_str(sw.get(u, "ordered_position", id))
	local men = sw.get(u, "number_of_men_alive", id)
	local sa = sw.get(u, "current_special_ability", id)
	local bs = type(b) == "number" and string.format("%.2f", b) or v2s(b)
	local spd = "nil"
	if x and s.lx and tick > s.lt then
		spd = string.format("%.1f", math.sqrt((x - s.lx) ^ 2 + (z - s.lz) ^ 2) / (tick - s.lt))
	end
	if x then
		s.lx, s.lz, s.lt = x, z, tick
		s.ring[#s.ring + 1] = string.format("(%.1f,%.1f,b%s)@%d", x, z, bs, tick)
		if #s.ring > 10 then table.remove(s.ring, 1) end
	end
	local st = string.format("kind=%s has_ships=%s dismounted=%s moving=%s idle=%s ordered=%s men=%s sa=%s",
		tostring(e.kind), v2s(hs), v2s(dm), v2s(mv), v2s(idle), op, numstr(men), v2s(sa))
	if s.op and op ~= s.op then sw.flush(id .. " ordered changed") end
	if not s.flip and (e.kind ~= "ship" or (s.hs == true and hs == false) or (s.dm == false and dm == true)) then
		s.flip = tick
		sw.flush(id .. " flip")
		sw.log(string.format("FLIP %s side=%s t=%d has_ships %s->%s dismounted %s->%s kind=%s ordered before=%s now=%s " ..
			"men=%s first soldiers at (%s,%s) | last positions: %s", id, s.side, tick, v2s(s.hs), v2s(hs), v2s(s.dm), v2s(dm),
			tostring(e.kind), tostring(s.op), op, numstr(men), x and string.format("%.1f", x) or "nil",
			z and string.format("%.1f", z) or "nil", table.concat(s.ring, " ")), true)
		log("LND2probe watch: " .. id .. " landed at tick " .. tick .. " (FLIP line above)")
	end
	local moved = 0
	if x and s.px then moved = math.sqrt((x - s.px) ^ 2 + (z - s.pz) ^ 2) end
	local changed = st ~= s.st
	if changed then s.dense = tick + sw.DENSE_S end
	if changed or (x and not s.px) or (tick <= s.dense and moved > 0.5) or
			(moved > sw.MOVE_M and tick - s.pt >= sw.EVERY_S) then
		sw.log(string.format("ship %s t=%d pos=(%s,%s) bearing=%s speed=%s %s%s", id, tick,
			x and string.format("%.1f", x) or "nil", z and string.format("%.1f", z) or "nil", bs, spd, st,
			(changed and s.st) and " (changed)" or ""))
		s.st, s.pt = st, tick
		if x then s.px, s.pz = x, z end
	end
	if hs ~= nil then s.hs = hs end
	s.dm, s.op = dm, op
	if s.flip and tick - s.flip >= sw.AFTER_S then
		s.done = true
		sw.log("ship " .. id .. " watch ended (" .. sw.AFTER_S .. " s after the flip at t=" .. s.flip .. ")", true)
	end
end

function sw.tick()
	if sw.on == nil then sw.setup() end
	if not sw.on then return end
	-- the handler from the battle start (the deployment start crashed other probes); without phase events after 5 ticks
	if not sw.handler and (bphase == "battle" or (bphase == "?" and tick >= 5)) then sw.handler_on() end
	for _, id in ipairs(order) do
		local e = roster[id]
		local s = sw.ships[id]
		local side = (e.side == "A") and "AI" or "player"
		-- a slot from the ship's first move: the ships that land, not the first 8 in roster order
		if not s and e.kind == "ship" and sw.nside[side] < sw.MAX_SHIPS and sw.get(e.u, "is_moving", id) == true and
				sw.get(e.u, "has_ships", id) == true then
			s = {ring = {}, hs = true, pt = tick, dense = -1, side = side}
			sw.ships[id] = s
			sw.nside[side] = sw.nside[side] + 1
			sw.flush(id .. " first move")
			sw.log(string.format("track %s side=%s army=%s type=%s t=%d phase=%s", id, s.side, tostring(e.a),
				tostring(e.typ), tick, bphase), true)
			sw.methods(id, e)
		end
		if s and not s.done then sw.ship_tick(id, e, s) end
	end
end

-- 12.12. (a) pull source line: while a ship is with the game AI planner (way C; a unit that entered as a ship still
-- counts after its flip) and PULL_AFTER_S s after the last one left it, one line per tick for each AI land unit the
-- bridge scripts (ctrl[], not a ship, not with the planner, at most LAND_UNITS in roster order). ordered =
-- unit:ordered_position(); own_order_changed = exec sent this unit an order in this tick (read_orders runs before the
-- watch); ordered_changed = ordered differs from the unit's last line; retake = planner_retake result in this tick.
function sw.pull_tick()
	if sw.land_n > sw.LAND_MAX or sw.land_errs >= 3 then return end
	local ship_in = nil
	for pid in pairs(planners) do
		local e = roster[pid]
		if e and e.kind == "ship" then sw.was_ship[pid] = true end
		if e and sw.was_ship[pid] and not ship_in then ship_in = pid end
	end
	if ship_in then
		if not sw.pull_until then
			log("LND2probe land: window opens at t=" .. tick .. " (" .. tostring(ship_in) .. " is with the game AI planner)")
		end
		sw.pull_until = tick + sw.PULL_AFTER_S
	end
	if not sw.pull_until then return end
	if tick > sw.pull_until then
		log("LND2probe land: window closed at t=" .. tick .. " (" .. sw.PULL_AFTER_S .. " s after the last ship left the planner)")
		sw.pull_until = nil
		return
	end
	local n = 0
	for _, id in ipairs(order) do
		if n >= sw.LAND_UNITS then break end
		local e = roster[id]
		if e and e.u and e.side == "A" and ctrl[id] and e.kind ~= "ship" and not planners[id] then
			n = n + 1
			if sw.land_n >= sw.LAND_MAX then
				sw.land_n = sw.LAND_MAX + 1
				log("LND2probe land: cap reached (" .. sw.LAND_MAX .. " lines) at t=" .. tick .. ", later land lines dropped")
				return
			end
			sw.land_n = sw.land_n + 1
			local u = e.u
			local x, z = pos_of(u)
			local op = vec_str(sw.get(u, "ordered_position", id))
			local rr = retake_res[id]
			local rs = (rr == tick and "ok") or (rr == -tick and "fail") or "none"
			local lo = lnd2.lo and lnd2.lo[id]
			local prev = sw.land_op[id]
			sw.land_op[id] = op
			log(string.format("LND2probe land: %s t=%d pos=(%s,%s) ordered=%s moving=%s idle=%s retake=%s last_order=%s " ..
				"own_order_changed=%s ordered_changed=%s", id, tick, x and string.format("%.1f", x) or "nil",
				z and string.format("%.1f", z) or "nil", tostring(op), v2s(sw.get(u, "is_moving", id)),
				v2s(sw.get(u, "is_idle", id)), rs, lo and (tostring(lo.s) .. "@" .. tostring(lo.t)) or "none",
				tostring(lo ~= nil and lo.t == tick), prev == nil and "first" or tostring(prev ~= op)))
		end
	end
end

-- 12.12. (b) one chunked method list in the line form of sw.methods (dedup via sw.mlists); returns the list or nil
function sw.mlist(label, list, why)
	if not list then sw.log("methods " .. label .. ": " .. tostring(why)); return nil end
	local key = table.concat(list, " ")
	if #list > 0 and sw.mlists[key] then
		sw.log("methods " .. label .. ": same " .. #list .. " names as " .. sw.mlists[key])
	else
		sw.mlists[key] = label
		local k, parts = 0, math.ceil(#list / 25)
		for i = 1, #list, 25 do
			k = k + 1
			sw.log(string.format("methods %s (%d names) %d/%d: %s", label, #list, k, parts,
				table.concat(list, " ", i, math.min(i + 24, #list))))
		end
		if #list == 0 then sw.log("methods " .. label .. ": no names") end
	end
	return list
end

-- one hit line per object: names that contain one of sw.HIT (case ignored)
function sw.mhit(label, list)
	local hit = {}
	for _, nm in ipairs(list or {}) do
		local l = string.lower(nm)
		for _, p in ipairs(sw.HIT) do
			if string.find(l, p, 1, true) then hit[#hit + 1] = nm; break end
		end
	end
	log("LND2probe methods hit " .. label .. ": " .. (#hit > 0 and table.concat(hit, " ") or
		(list and "none" or "none (no list)")))
end

-- function names of a Lua table (bm): own keys and the __index chain, raw values only, nothing is called
function sw.fnames(t)
	local seen, out = {}, {}
	local ok, err = pcall(function()
		local cur, depth = t, 0
		while type(cur) == "table" and depth < 5 do
			depth = depth + 1
			for k, v in pairs(cur) do
				if type(k) == "string" and not seen[k] and type(v) == "function" then seen[k] = true; out[#out + 1] = k end
			end
			local mt = getmetatable(cur)
			if type(mt) ~= "table" then break end
			cur = rawget(mt, "__index")
		end
	end)
	if not ok then return nil, tostring(err) end
	table.sort(out)
	return out
end

-- one engine object: got under pcall and the crash guard of kind shipland, names via sw.names (no calls on it)
function sw.mobj(label, get)
	newk_mark("shipland", "LND2 watch method list " .. label)
	local ok, o = pcall(get)
	local list, why
	if not ok then why = "get failed: " .. tostring(o)
	elseif o == nil then why = "object is nil"
	else list, why = sw.names(o) end
	newk_mark("shipland", "")
	sw.mhit(label, sw.mlist(label, list, why))
	if ok then return o end
	return nil
end

-- once per battle after the first battle tick: AI army, alliance, bm, bm.battle, buildings, units; the planner when
-- way C has created it
function sw.methods_tick()
	if sw.m_errs >= 3 then return end
	if not sw.m_done and (bphase == "battle" or (bphase == "?" and tick >= 5)) then
		sw.m_done = true
		local a = 1
		for _, id in ipairs(order) do
			local e = roster[id]
			if e and e.side == "A" and e.kind == "ship" then a = e.a; break end
		end
		local army = sw.mobj("ai_army A" .. tostring(a), function() return army_of("A", a) end)
		sw.mobj("alliance ai=" .. tostring(ai_idx), function() return bm:alliances():item(ai_idx) end)
		local list, why = sw.fnames(bm)
		sw.mhit("bm", sw.mlist("bm (Lua table, functions)", list, why))
		pcall(function()
			local ud = {}
			for k, v in pairs(bm) do if type(v) == "userdata" then ud[#ud + 1] = tostring(k) end end
			table.sort(ud)
			sw.log("bm userdata fields: " .. (#ud > 0 and table.concat(ud, " ") or "none"))
		end)
		sw.mobj("bm.battle", function() return bm.battle end)
		local bl = sw.mobj("buildings list", function() return bm:buildings() end)
		if bl then
			local cnt = nil
			pcall(function() cnt = bl:count() end)
			if type(cnt) == "number" and cnt > 0 then
				sw.mobj("building 1", function() return bl:item(1) end)
			else
				sw.log("methods building 1: skipped (buildings count " .. tostring(cnt) .. ")")
				log("LND2probe methods hit building 1: none (no building read)")
			end
		end
		if army then sw.mobj("units of A" .. tostring(a), function() return army:units() end) end
	end
	if sw.m_done and not sw.m_plan then
		if the_planner then
			sw.m_plan = true
			sw.mobj("planner", function() return the_planner end)
		elseif not sw.m_plan_note then
			sw.m_plan_note = true
			sw.log("planner: not created yet (listed when way C creates it)")
		end
	end
end

-- both 12.12. parts, each in its own pcall with its own error count (never sw.err, the ship watch stays on)
function sw.extra_tick()
	local okl, errl = pcall(sw.pull_tick)
	if not okl then
		sw.land_errs = sw.land_errs + 1
		log("ERR LND2probe land " .. tick .. ": " .. tostring(errl) .. (sw.land_errs >= 3 and " (land lines off)" or ""))
	end
	if not sw.METHODS_ON then return end   -- 12.12. (owner test 20261212_233319): off, every engine call returned a function
	--                                        right after the method lists and the bridge tick died at t=63; the lists were logged
	local okm, errm = pcall(sw.methods_tick)
	if not okm then
		sw.m_errs = sw.m_errs + 1
		newk_mark("shipland", "")
		log("ERR LND2probe methods " .. tick .. ": " .. tostring(errm) .. (sw.m_errs >= 3 and " (method lists off)" or ""))
	end
end

-- an error in the watch: logged; after 3 errors the watch is off for this battle
function sw.err(err)
	sw.errs = sw.errs + 1
	log("ERR LND2probe watch " .. tick .. ": " .. tostring(err))
	if sw.errs >= 3 then sw.on = false; log("LND2probe watch: off for this battle after 3 errors") end
end

-- ---------------------------------------------------------------- VIL1 fix mapfp: building fingerprint
-- VIL1 fix 2026-12-15 (owner go: "get the map from the game"): which settlement map the battle runs on, for Python
-- (twai_mapfp.py). Once per battle from tick 2: bm:buildings():count() and a sample of at most twai_mfp.N items spread
-- evenly over 1..count, twai_mfp.STEP items per tick. Every item comes from bm:buildings() anew (way B: way A gave
-- functions instead of values from item 2 on, DPL1 30.11.). Per item only the getters DPL1 found on item 1: name,
-- position, central_position (looked up on item 1, each call in pcall), vectors by get_x/get_z as the unit positions.
-- File twai_buildings_map.txt next to twai_state.txt: "pending" at load, at the end in one write
--   count=<n> / getters=<found> / b=<k>,<px>,<pz>,<cx>,<cz>,<name> per sampled item / end=<lines>
-- or "off=<why>". Fewer than twai_mfp.MIN buildings (field battles: 1 to 7): count and end only, no item call.
-- Crash guard kind mapfp: twai_mapfp_trying.txt is set from the first call until twai_mfp.HOLD ticks after the file is
-- written (DPL1 stopped the bridge after its dump had ended), a marker left at the next load -> twai_mapfp_bad.txt, off.
-- Off by hand with twai_mapfp_off.txt.
-- Not in the cap= line. One log line "VIL1 fix mapfp: ...". No order, no state change.
twai_mfp = {N = 150, STEP = 30, MIN = 100, START = 2, HOLD = 4, done = false, hold = nil, list = nil, pos = 0, out = nil,
	count = nil, have = nil, ms = 0}

function twai_mfp.write(text)
	pcall(function()
		local w = open("twai_buildings_map.txt", "w")
		if w then w:write(text); w:close() end
	end)
end

function twai_mfp.xz(v)
	if v == nil then return nil, nil end
	local x, z = safe_call(v, "get_x"), safe_call(v, "get_z")
	if type(x) == "number" and type(z) == "number" then return x, z end
	return nil, nil
end

function twai_mfp.num(v)
	if type(v) ~= "number" then return "nil" end
	return string.format("%.1f", v)
end

function twai_mfp.finish(lines, note)
	twai_mfp.done = true
	twai_mfp.write(table.concat(lines, "\n") .. "\nend=" .. tostring(#lines - 2) .. "\n")
	newk_mark("mapfp", "after the fingerprint at tick " .. tick)   -- kept HOLD ticks: a stop right after it counts too
	twai_mfp.hold = tick + twai_mfp.HOLD
	log("VIL1 fix mapfp: " .. note)
end

-- first tick: off check, count, getters on item 1, the sample list
function twai_mfp.begin()
	local M = twai_mfp
	if not newk.mapfp then newk_setup() end
	local g = newk.mapfp
	if g == nil or g.off then
		M.done = true
		local why = g and tostring(g.why) or "no crash guard"
		M.write("off=" .. why .. "\n")
		log("VIL1 fix mapfp: off (" .. why .. "), no building fingerprint")
		return
	end
	newk_mark("mapfp", "count and getters at tick " .. tick)
	local n = nil
	pcall(function() n = bm:buildings():count() end)
	M.count = n
	if type(n) ~= "number" then
		M.finish({"count=nil", "getters="}, "bm:buildings() not readable, no building fingerprint")
		return
	end
	if n < M.MIN then
		M.finish({"count=" .. n, "getters="}, "count=" .. n .. ", too few buildings for a settlement map, no items read")
		return
	end
	local b1 = nil
	pcall(function() b1 = bm:buildings():item(1) end)
	M.have = {}
	local names = {}
	for _, fn in ipairs({"name", "position", "central_position"}) do
		if b1 ~= nil and has_fn(b1, fn) then M.have[fn] = true; names[#names + 1] = fn end
	end
	M.out = {"count=" .. n, "getters=" .. table.concat(names, " ")}
	if not (M.have.position or M.have.central_position) then
		M.finish(M.out, "count=" .. n .. ", item 1 has no position getter, no items read")
		return
	end
	M.list = {}
	local want = math.min(M.N, n)
	for i = 1, want do
		local k = 1 + math.floor((i - 1) * n / want)
		if M.list[#M.list] ~= k then M.list[#M.list + 1] = k end
	end
	M.pos = 0
end

-- one chunk of the sample (way B per item)
function twai_mfp.chunk()
	local M = twai_mfp
	local t0 = clock()
	newk_mark("mapfp", "sample from item " .. tostring(M.list[M.pos + 1]) .. " at tick " .. tick)
	local last = math.min(#M.list, M.pos + M.STEP)
	for i = M.pos + 1, last do
		local k = M.list[i]
		local b = nil
		pcall(function() b = bm:buildings():item(k) end)
		if b ~= nil then
			local nm = M.have.name and safe_call(b, "name") or nil
			local px, pz = nil, nil
			local cx, cz = nil, nil
			if M.have.position then px, pz = twai_mfp.xz(safe_call(b, "position")) end
			if M.have.central_position then cx, cz = twai_mfp.xz(safe_call(b, "central_position")) end
			if px or cx then
				M.out[#M.out + 1] = string.format("b=%d,%s,%s,%s,%s,%s", k, twai_mfp.num(px), twai_mfp.num(pz), twai_mfp.num(cx),
					twai_mfp.num(cz), type(nm) == "string" and (string.gsub(nm, "[%s,;=]", "_")) or "nil")
			end
		end
	end
	M.pos = last
	M.ms = M.ms + (clock() - t0) * 1000
	if M.pos >= #M.list then
		M.finish(M.out, string.format("count=%d, %d of %d sampled items written to twai_buildings_map.txt (getters %s) in %.0f ms",
			M.count, #M.out - 2, #M.list, string.sub(M.out[2], 9), M.ms))
	end
end

function twai_mfp_tick()
	local M = twai_mfp
	if M.hold and tick >= M.hold then M.hold = nil; newk_mark("mapfp", "") end   -- the bridge ran on: marker cleared
	if M.done or tick < M.START then return end
	if M.list == nil then M.begin(); return end
	M.chunk()
end

twai_mfp.write("pending\n")   -- at load: a file of the last battle is never read as this one's

function twai_bridge_tick()
	local start = clock()
	local ok, err = pcall(function()
		tick = tick + 1
		sides()
		local t0 = clock()
		update_roster()
		add("roster", t0)
		local okp, errp = pcall(phase_tick)
		if not okp then log("ERR phase " .. tick .. ": " .. tostring(errp)) end
		local okt, errt = pcall(teleport_report)
		if not okt then log("ERR teleport report " .. tick .. ": " .. tostring(errt)) end
		write_state()
		local okq, errq = pcall(lnd2.tick)   -- LND1 fix 08.12. (4): ship landing probe
		if not okq then log("ERR LND2probe " .. tick .. ": " .. tostring(errq)) end
		local okpp, errpp = pcall(pp.tick)   -- PLANPROBE 13.12.: start line, own_army release
		if not okpp then log("ERR PLANPROBE " .. tick .. ": " .. tostring(errpp)) end
		t0 = clock()
		read_orders()
		add("orders", t0)
	end)
	if not ok then log("ERR tick " .. tick .. ": " .. tostring(err)) end
	pcall(function()   -- TK2: second step of the takeover (issue the held first orders), own pcall, outside the main pcall
		local okk, errk = pcall(twai_tk2.flush)
		if not okk and not twai_tk2.errlog then twai_tk2.errlog = true; log("TK2: flush failed: " .. tostring(errk)) end
	end)
	local okn, errn = pcall(twai_naval_tick)
	if not okn then log("ERR naval " .. tick .. ": " .. tostring(errn)) end
	local okl, errl = pcall(twai_land_tick)
	if not okl then log("ERR land " .. tick .. ": " .. tostring(errl)) end
	local oks, errs = pcall(twai_siege_tick)
	if not oks then log("ERR siege " .. tick .. ": " .. tostring(errs)) end
	local oke, erre = pcall(twai_engine_tick)
	if not oke then log("ERR engine " .. tick .. ": " .. tostring(erre)) end
	if twai_mfp and (not twai_mfp.done or twai_mfp.hold) then   -- VIL1 fix 15.12.: building fingerprint for twai_mapfp.py, outside the main pcall
		local okf, errf = pcall(twai_mfp_tick)
		if not okf then
			twai_mfp.done = true
			twai_mfp.hold = nil
			pcall(newk_mark, "mapfp", "")
			pcall(twai_mfp.write, "off=error " .. tostring(errf) .. "\n")
			log("ERR mapfp " .. tick .. ": " .. tostring(errf))
		end
	end
	if ng1_hold then   -- NG1 fix 14.12.: probe crash marker, outside the main pcall
		local okg, errg = pcall(ng1_hold_tick)
		if not okg then ng1_hold = nil; pcall(newk_mark, "ng1probe", ""); log("ERR ng1probe " .. tick .. ": " .. tostring(errg)) end
	end
	if sw.on ~= false then   -- LND2probe watch (LND1 fix 11.12.): log only, outside the main pcall, runs without Python
		local okw, errw = pcall(sw.tick)
		if not okw then pcall(sw.err, errw) end
		if sw.on then pcall(sw.extra_tick) end   -- 12.12.: pull source line and method lists (log only)
	end
	pcall(function()   -- WDG1: heartbeat watchdog, own pcall, outside the main pcall (runs even if the main one failed)
		local okd, errd = pcall(function() twai_wdg.check() end)
		if not okd and not twai_wdg.errlog then twai_wdg.errlog = true; log("WDG1: check failed: " .. tostring(errd)) end
	end)
	-- UI3: nothing after the pcalls may raise into the engine (kept from UI2).
	pcall(function()
		local dt = clock() - start
		if dt > worst_tick then worst_tick = dt end
		if tick % REPORT_EVERY == 0 then report() end
	end)
end

log("twai_battle4f.lua loaded (version 2026-12-21f LSF1 fix: o=ID,loose,1|0 = change_behaviour_active(change_formation_spacing) (kind loose); 2026-12-14b NG1 fix: general flag by rally/inspire ability (every new unit, cap gen_sa, kind ng1probe, twai_ng1probe_off.txt); 2026-12-14 NG1 fix probe: rally/inspire ability probe (log only); 2026-12-15 VIL1 fix mapfp: building fingerprint twai_buildings_map.txt (kind mapfp, twai_mapfp_off.txt); 2026-12-13b way C move_to_position default; PLANPROBE variants move, force_defend, snap, own_army (twai_planprobe.txt); 2026-12-12b LND2probe watch: pull source line (log only), method lists off; 2026-12-11 LND2probe watch (log only, twai_shipland_watch_on.txt); 2026-12-09 planner + LND2probe 2026-12-09 (12): B2 off (crash); (11): B2 attack_location, way A skipped, ways B e3 waypoints, B2, C planner; (9): ways A web ship_controller, B e3 waypoints, C planner with per-tick retake; (7): gotos first, dismount last and off before each goto; (4): o=ID,land ship landing probe, cap shipland; planner: one per alliance, scripted units re-taken, also after a release; 2026-12-07 PHP1 probe and CNT1 removed (crash at the deployment start); 2026-12-05 DPL1 probe removed; 2026-12-01 GAL2: o=ID,drop first as the behaviour drop_siege_equipment; 2026-11-26 GAL1: o=ID,drop lets go of a siege vehicle (cap drop); 2026-11-23 PH4: own units' special ability (cap own_sa), read-back after a toggle; 2026-11-22 F6: line after a refused ability; 2026-11-22 SPD2: end=1 line at phase Complete (cap end); 2026-11-19 MM1: o=ID,melee,0|1 (cap melee); 2026-11-17 UI3: UI probe removed, end of the bridge tick in pcall; 2026-11-11 R1: rout; 2026-11-09 Z13z11e: game AI ship target probe; Z13z11b: ship kind live; Z13z7: withdraw; Z13z4: attack_building in melee mode, teleport height, enemy special ability; Z26a: phase line and teleport in the deployment; Z18p: naval probe with twai_navalprobe_on.txt; Z13y: occupy_zone onto the wall, shot types, fire/skirmish/guard, game AI planner; Z13x vehicles; 2026-12-20 WDG1: heartbeat watchdog, hb= line in twai_orders.txt, 30 s without a new one release the units, state line wd=, off with twai_watchdog_off.txt; 2026-12-21 TK2: two-step takeover, the first command for a unit taken from the game AI waits 2 ticks, off with twai_takeover_off.txt)")
pcall(function()
	local r = open("twai_record.txt", "r")
	if r then r:close(); record = true end
end)
log("Record mode " .. (record and "ON (twai_record.txt): no orders are executed, the game AI and the player lead" or "off"))
pcall(twai_tk2.setup)   -- TK2: reads twai_takeover_off.txt, one log line
pcall(function()
	local r = open("twai_ammo_trying.txt", "r")
	if not r then return end
	local last = (r:read("*a") or ""):gsub("%s+$", ""); r:close()
	if last ~= "" then
		local a = open("twai_ammo_bad.txt", "a")
		if a then a:write(last .. "\n"); a:close() end
		ammo_mark("")
		log("Ammo: the last battle stopped during " .. last .. ": never tried again (twai_ammo_bad.txt)")
	end
end)
land_off = true
pcall(function()
	local r = open("twai_landprobe_an.txt", "r")
	if r then r:close(); land_off = false end
end)
log("Land probe " .. (land_off and "off" or "ON (twai_landprobe_an.txt)"))
np_setup()
pcall(function()
	local r = open("twai_noextra.txt", "r")
	if r then r:close(); no_extra = true end
end)
log("Extra fields " .. (no_extra and "OFF (twai_noextra.txt found)" or ("every " .. EXTRA_EVERY .. " ticks")))
pcall(function()
	local r = open("twai_orders.txt", "r")
	if r then
		local old = string.match(r:read("*a") or "", "seq=(%d+)"); r:close()
		if old then last_seq = old; log("old orders file ignored (seq " .. old .. ")") end
	end
end)
phase_setup()
local okend, errend = pcall(end_setup)   -- SPD2: battle end line; an error here must not stop the timer below
if not okend then log("SPD2: end setup failed (" .. tostring(errend) .. "): no cap end") end
bm:register_repeating_timer("twai_bridge_tick", 1000)
log("timer registered (1 s)")
