-- twai_campaign3.lua
-- Version 3f (2026-12-15, PB1 fix, player report): an AI vs AI pending battle (end turn) writes no prebattle; attacker,
--   defender, military_force and region are read only behind has_attacker/has_defender/has_military_force/has_region
--   (a call on an empty interface crashes the engine, pcall cannot catch it).
-- Version 3e (2026-11-29, GT1 and PACK2c): panel_opened() is exported. twai_boot.lua hands it a pre-battle window that opened
--   before the campaign UI (a save loaded at the pre-battle screen opens it before UICreated, so this file, loaded on
--   UICreated, missed it: game test 20261129_163307 wrote no prebattle).
-- Version 3d (2026-11-22, RG2): the write gap (REWRITE_GAP) and the siege window count with os.clock() (seconds since
--   the game started, in fine steps; the game's own lib_misc_campaign.lua times with it), no longer with os.time(): in
--   the game Lua os.time() moves in 128 s steps (float32; 18.11. 22:49:19 and 22:49:23 both wrote time=1795038592), so
--   the next pending battle inside one step wrote no prebattle and no fight file. The gap now holds only the same
--   battle: a pending battle with another key (attacker and defender cqi with army size, siege flag) writes at once.
--   Off with twai_rg2_off.txt in the game folder (old rule: os.time, no battle key).
-- Version 3c (2026-11-17, PB1): a window closed without a fight (retreat, auto-resolve, cancel, continue siege,
--   encircle = button_surround) lets the next pending battle write at once and marks a battle that is gone
--   (line not_fought=... in twai_prebattle.txt). button_surround no longer writes twai_fight.txt.
-- Campaign side, version 3b (2026-11-05 evening): trigger for sieges (see "siege" below).
--   * A click on button_continue_siege and the closing of the window afterwards are not yet a fight.
--   * If a siege is pending (PendingBattle or preview with seige_battle=true, or a click on
--     button_continue_siege, at most SIEGE_PENDING_S ago), a click on a button with "attack"
--     in its name writes twai_fight.txt even if popup_pre_battle is already closed (05.11. 14:23: button_attack in the
--     units_panel 10 s after the window).
-- Version 3 (2026-11-05 night). Like version 2 (state of 2026-11-04 late, trigger Attack), plus:
--   * registers twai/twai_battle4f.lua (since 2026-11-05 afternoon; before that 4e, before that 4d with land probe)
--   * General probe: asks for attacker and defender every skill, trait and ancillary from
--     lua_scripts/twai_keys.lua one by one (has_skill, has_trait, trait_level, has_ancillary) and writes
--     the hits to twai_prebattle.txt (lines attacker.skill=..., attacker.trait=..., ...).
--   Loaded by lua_scripts/twai_boot.lua on the campaign UI (PACK2, way A: hook in lua_scripts/all_scripted.lua, no
--   DeI scripting.lua in the pack); the old require "lua_scripts.twai_campaign3" in a scripting.lua still works.
--
-- From version 2:
-- 1. Registers the battle script for every campaign battle.
-- 2. Before every battle it writes twai_prebattle.txt into the game folder. Python sees the file and
--    photographs the preview. Trigger: PendingBattle and the opening of the preview window (PanelOpenedCampaign).
-- 3. Click on Attack in the preview window: writes twai_fight.txt. Trigger: ComponentLClickUp on a button
--    with "attack" or "fight" in its name, as long as the preview window is open. Fallback: PanelClosedCampaign of the
--    preview window, unless the last click was retreat or auto-resolve.
--
-- Every call runs in pcall. Do not search metatables (lesson from probe 8).

local scripting = require "lua_scripts.EpisodicScripting"

local BATTLE_SCRIPT = "twai/twai_battle4f.lua"   -- 2026-11-05 afternoon: 4f = 4e plus siege and naval probe (before: 4e)
local REWRITE_GAP = 20   -- seconds: no second write for the same battle this long after a write (otherwise three photos)
local SIEGE_PENDING_S = 600   -- a siege counts as pending for this long after the preview or continue_siege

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

local function open(name, mode)
	for _, d in ipairs(DIRS) do
		local f = io.open(d .. name, mode)
		if f then return f end
	end
	return nil
end

local function log(s)
	pcall(function()
		local f = open("twai_log.txt", "a")
		if f then f:write(os.date("%H:%M:%S ") .. "[campaign3] " .. tostring(s) .. "\n"); f:close() end
	end)
end

-- RG2 (2026-11-22): clock of the write gap and the siege window. os.clock() counts seconds since the game started in
-- fine steps (lib_misc_campaign.lua of the game uses it as its timer, the battle bridge for its tick timing); os.time()
-- moves in 128 s steps in the game Lua. The clock is chosen once at load, so a gap never mixes the two clocks.
local RG2_ON = true
pcall(function()
	local r = open("twai_rg2_off.txt", "r")
	if r then r:close(); RG2_ON = false end
end)
local clock_fn, clock_name = os.time, "os.time"
if RG2_ON then
	pcall(function()
		if type(os.clock()) == "number" then clock_fn, clock_name = os.clock, "os.clock" end
	end)
end

local function now_s()
	local ok, v = pcall(clock_fn)
	if ok and type(v) == "number" then return v end
	return nil
end

-- seconds from t to now on the RG2 clock; very large when t or the clock is unknown (then nothing is held back)
local function since(t, now)
	if now == nil then now = now_s() end
	if now == nil or t == nil then return 1000000 end
	return now - t
end

local siege_pending_t = -100000   -- clock (now_s) of the last message "siege pending"
local function siege_pending()
	return since(siege_pending_t) <= SIEGE_PENDING_S
end

local function register_battlefield()
	local ok, err = pcall(function()
		local game = scripting.game_interface
		pcall(function() game:remove_custom_battlefield("twai") end)
		game:add_custom_battlefield("twai", 0, 0, 1000000, false, "", BATTLE_SCRIPT, "", 0)
	end)
	if ok then log("custom battlefield registered (" .. BATTLE_SCRIPT .. ")") else log("ERR register: " .. tostring(err)) end
end

local function val(fn)
	local ok, v = pcall(fn)
	if not ok then return "-" end
	if v == nil then return "nil" end
	local t = type(v)
	if t == "string" or t == "number" or t == "boolean" then return tostring(v) end
	return "<" .. t .. ">"
end

local function obj(fn)
	local ok, v = pcall(fn)
	if ok and v ~= nil and type(v) ~= "function" then return v end
	return nil
end

local CHAR_CALLS = {
	"cqi", "get_forename", "get_surname", "rank", "age", "gravitas", "loyalty", "is_male",
	"has_military_force", "has_garrison_residence", "logical_position_x", "logical_position_y",
	"display_position_x", "display_position_y", "is_ambushing", "in_settlement", "in_port",
	"battles_fought", "battles_won", "number_of_traits", "body_guard_casulties",
	"authority", "cunning", "zeal", "command", "subterfuge", "influence",
}
local ATTRIBUTE_KEYS = {"authority", "cunning", "zeal", "character_attribute_authority",
	"character_attribute_cunning", "character_attribute_zeal"}

-- PB1 fix 15.12. (player report): a method called on an empty interface (no attacker, a character without a force or
-- a region) crashes the engine itself, pcall cannot catch it. has(o, m) is true only when the has_ method m exists on o
-- and returns true; a missing method (old API) counts as false, so the guarded read is skipped.
local function has(o, m)
	if not o then return false end
	local ok, v = pcall(function()
		local f = o[m]
		if type(f) ~= "function" then return false end
		return f(o)
	end)
	return ok and v == true
end

-- PB1 fix 15.12.: one side of a pending battle ("attacker" or "defender"), read only after pb:has_attacker() or
-- pb:has_defender(); nil without one.
local function pb_side(pb, side)
	if not has(pb, "has_" .. side) then return nil end
	return obj(function() return pb[side](pb) end)
end

-- PB1 fix 15.12.: true when the character belongs to a human faction.
local function char_human(c)
	if not c then return false end
	return val(function() return c:faction():is_human() end) == "true"
end

local function describe_char(out, prefix, c)
	if not c then out[#out + 1] = prefix .. "=none"; return end
	for _, m in ipairs(CHAR_CALLS) do
		out[#out + 1] = prefix .. "." .. m .. "=" .. val(function() return c[m](c) end)
	end
	out[#out + 1] = prefix .. ".faction=" .. val(function() return c:faction():name() end)
	if has(c, "has_region") then
		out[#out + 1] = prefix .. ".region=" .. val(function() return c:region():name() end)
	else
		out[#out + 1] = prefix .. ".region=-"
	end
	if has(c, "has_military_force") then
		out[#out + 1] = prefix .. ".units=" .. val(function() return c:military_force():unit_list():num_items() end)
	else
		out[#out + 1] = prefix .. ".units=-"
	end
	for _, k in ipairs(ATTRIBUTE_KEYS) do
		out[#out + 1] = prefix .. ".attr(" .. k .. ")=" .. val(function() return c:attribute(k) end)
		out[#out + 1] = prefix .. ".trait_points(" .. k .. ")=" .. val(function() return c:trait_points(k) end)
	end
end

-- General probe (new 2026-11-05 night) -----------------------------------------------------------
local KEYS = nil
pcall(function() KEYS = require("lua_scripts.twai_keys") end)

local function ask(c, fname, key)
	local ok, v = pcall(function() return c[fname](c, key) end)
	if not ok then return "err" end
	return v
end

local function probe_char(out, prefix, c)
	if not c then return end
	if not KEYS then out[#out + 1] = prefix .. ".probe=no twai_keys.lua"; return end
	local plan = {{"skill", "has_skill", KEYS.skills}, {"trait", "has_trait", KEYS.traits},
		{"ancillary", "has_ancillary", KEYS.ancillaries}}
	for _, p in ipairs(plan) do
		local hits, errs, falses, others = 0, 0, 0, 0
		for _, k in ipairs(p[3]) do
			local v = ask(c, p[2], k)
			if v == true then
				hits = hits + 1
				local extra = ""
				if p[1] == "trait" then
					extra = " level=" .. tostring(ask(c, "trait_level", k)) .. " points=" .. tostring(ask(c, "trait_points", k))
				end
				out[#out + 1] = prefix .. "." .. p[1] .. "=" .. k .. extra
			elseif v == "err" then errs = errs + 1
			elseif v == false then falses = falses + 1
			else others = others + 1 end
		end
		out[#out + 1] = string.format("%s.probe(%s)=hits %d, no %d, errors %d, other %d of %d",
			prefix, p[2], hits, falses, errs, others, #p[3])
	end
end

local PB_CALLS = {"has_attacker", "has_defender", "is_active", "ambush_battle", "night_battle",
	"naval_battle", "seige_battle", "siege_battle", "battle_type", "attacker_is_stronger",
	"percentage_of_attacker_killed", "percentage_of_defender_killed", "has_contested_garrison"}

-- RG2: identity of a pending battle: attacker and defender cqi with their army size, and the siege flag. nil when
-- neither commander can be read (then the time gap alone decides, as before RG2).
local function battle_key(pb)
	if not pb then return nil end
	local parts, known = {}, 0
	for _, side in ipairs({"attacker", "defender"}) do
		local c = nil
		if has(pb, "has_" .. side) then c = obj(function() return pb[side](pb) end) end
		local cqi = c and val(function() return c:cqi() end) or "-"
		if cqi ~= "-" and cqi ~= "nil" then known = known + 1 end
		local n = "-"
		if c and has(c, "has_military_force") then
			n = val(function() return c:military_force():unit_list():num_items() end)
		end
		parts[#parts + 1] = cqi .. "/" .. n
	end
	if known == 0 then return nil end
	parts[#parts + 1] = val(function() return pb:seige_battle() end)
	return table.concat(parts, ",")
end

local last_write = -1000
local last_key = nil   -- RG2: key of the pending battle of the last prebattle write
local seen_key = nil   -- RG2: key of the pending battle looked at last (written or held back); a fight belongs to it

local last_skip_log = -1000   -- PB1 fix 15.12.: time of the last "prebattle skipped" log line

-- PB1 fix 15.12. (player report): true when a human faction fights in the pending battle. Attacker and defender are
-- read only behind has_attacker()/has_defender(). The Rome II pending battle has no secondary attacker or defender list
-- (empire.retail.dll holds no such name), and the PendingBattle context has no character (context_character=none in
-- every logged prebattle). A pre-battle window ("Panel ...") opens only on the player's screen, also when he joins as a
-- reinforcement, so a panel event always counts as human.
local function human_involved(event, pb)
	if string.sub(tostring(event), 1, 6) == "Panel " then return true end
	if not pb then return false end
	return char_human(pb_side(pb, "attacker")) or char_human(pb_side(pb, "defender"))
end

local function write_prebattle(event, context)
	local now = now_s()
	local pb = obj(function() return context:pending_battle() end)
	if not pb then pb = obj(function() return scripting.game_interface:model():pending_battle() end) end
	-- PB1 fix 15.12.: AI vs AI pending battles (end turn) are not written; nothing of them is read beyond the human check
	if not human_involved(event, pb) then
		if since(last_skip_log, now) >= 30 then
			last_skip_log = now
			log("prebattle skipped: no human faction (AI vs AI)")
		end
		return
	end
	local key = nil
	if RG2_ON then
		local okk, k = pcall(battle_key, pb)
		if okk then key = k end
		if key then seen_key = key end
	end
	-- RG2: the gap holds only the same battle; a pending battle with another key writes at once
	local other = key ~= nil and key ~= last_key
	local gap = since(last_write, now)
	if gap < REWRITE_GAP then
		if not other then
			if RG2_ON then
				log("RG2: prebattle held back (" .. event .. ", same battle " .. tostring(key) .. ", "
					.. string.format("%.0f", gap) .. " s after the last write)")
			end
			return
		end
		log("RG2: another pending battle (" .. tostring(key) .. ", before " .. tostring(last_key) .. "), written at once")
	end
	last_write = now
	last_key = key
	local out = {"time=" .. val(os.time), "clock=" .. os.date("%H:%M:%S"), "event=" .. event}
	out[#out + 1] = "pending_battle=" .. (pb and "ok" or "-")
	if RG2_ON then out[#out + 1] = "rg2_key=" .. tostring(key) end
	if pb then
		local both = has(pb, "has_attacker") and has(pb, "has_defender")
		for _, m in ipairs(PB_CALLS) do
			-- PB1 fix 15.12.: side values (attacker_is_stronger, percentage_of_...) only with both sides present
			if both or string.sub(m, 1, 4) == "has_" or not (string.find(m, "attacker") or string.find(m, "defender")) then
				out[#out + 1] = "pb." .. m .. "=" .. val(function() return pb[m](pb) end)
			else
				out[#out + 1] = "pb." .. m .. "=-"
			end
		end
		if val(function() return pb:seige_battle() end) == "true" then
			siege_pending_t = now
			out[#out + 1] = "siege_pending=true"
		end
		local att = pb_side(pb, "attacker")
		local def = pb_side(pb, "defender")
		describe_char(out, "attacker", att)
		describe_char(out, "defender", def)
		local okp, errp = pcall(probe_char, out, "attacker", att)
		if not okp then out[#out + 1] = "attacker.probe_err=" .. tostring(errp) end
		okp, errp = pcall(probe_char, out, "defender", def)
		if not okp then out[#out + 1] = "defender.probe_err=" .. tostring(errp) end
	end
	describe_char(out, "context_character", obj(function() return context:character() end))
	out[#out + 1] = "player_faction=" .. val(function()
		local fl = scripting.game_interface:model():world():faction_list()
		for i = 0, fl:num_items() - 1 do
			local f = fl:item_at(i)
			if f:is_human() then return f:name() end
		end
		return "nil"
	end)
	out[#out + 1] = "end"
	local f = open("twai_prebattle.txt", "w")
	if f then f:write(table.concat(out, "\n") .. "\n"); f:close() end
	log("prebattle written (" .. event .. ", " .. #out .. " lines)")
end

local function on(event)
	local ok, err = pcall(function()
		scripting.AddEventCallBack(event, function(context)
			local ok2, err2 = pcall(write_prebattle, event, context)
			if not ok2 then log("ERR prebattle " .. event .. ": " .. tostring(err2)) end
		end)
	end)
	log("callback " .. event .. (ok and " registered" or (" failed: " .. tostring(err))))
end

-- read the window name from the event (in Rome 2 usually the field context.string)
local function panel_name(context)
	local ok, s = pcall(function() return context.string end)
	if ok and type(s) == "string" then return s end
	ok, s = pcall(function() return context:string() end)
	if ok and type(s) == "string" then return s end
	return nil
end

local seen_panels = {}
local prebattle_open = false
local last_click = ""
local last_fight = -1000
local seen_clicks = {}

-- GT1 (2026-11-29): one opened window. Called by the PanelOpenedCampaign callback, and by twai_boot.lua on the campaign
-- UI for a pre-battle window that was open before this file was loaded (a save loaded at the pre-battle screen opens
-- the window before UICreated; context is nil then and write_prebattle reads model():pending_battle()).
local function panel_opened(name, context, how)
	name = name or "?"
	if not seen_panels[name] then
		seen_panels[name] = true
		log("panel opened: " .. name .. (how and (" (" .. how .. ")") or ""))
	end
	local low = string.lower(name)
	if string.find(low, "pre_battle") or string.find(low, "prebattle") then
		prebattle_open = true
		last_click = ""
		local ok2, err2 = pcall(write_prebattle, "Panel " .. name .. (how and (" " .. how) or ""), context)
		if not ok2 then log("ERR prebattle panel: " .. tostring(err2)) end
	end
end

local function on_panel()
	local ok, err = pcall(function()
		scripting.AddEventCallBack("PanelOpenedCampaign", function(context)
			pcall(function() panel_opened(panel_name(context) or "?", context) end)
		end)
	end)
	log("callback PanelOpenedCampaign" .. (ok and " registered" or (" failed: " .. tostring(err))))
end

-- ---------------------------------------------------------------- Click on Attack

local last_fight_key = nil   -- RG2: battle key of the last fight write

local function write_fight(how)
	local now = now_s()
	-- RG2: the gap holds only the fight of the same battle; the fight of another pending battle writes at once
	local key = nil
	if RG2_ON then key = seen_key end
	local other = key ~= nil and key ~= last_fight_key
	if not other and since(last_fight, now) < REWRITE_GAP then
		if RG2_ON then log("RG2: fight held back (" .. how .. ", same battle " .. tostring(key) .. ")") end
		return
	end
	last_fight = now
	last_fight_key = key
	local f = open("twai_fight.txt", "w")
	if f then f:write("time=" .. val(os.time) .. "\nclock=" .. os.date("%H:%M:%S") .. "\nhow=" .. how .. "\nend\n"); f:close() end
	log("fight written (" .. how .. ")" .. (RG2_ON and (" RG2 battle " .. tostring(key)) or ""))
end

-- PB1 (2026-11-17): the pending battle in the window was not fought. The next pending battle writes at once
-- (REWRITE_GAP is only for the same battle: on 13.11. the Brundisium window came 12 s after "encircle" at Arretium and
-- was not written). gone = the battle is over (retreat, auto-resolve, cancel): the line not_fought=... is added to
-- the existing twai_prebattle.txt, Python then ignores the file. Siege kept (continue siege, encircle): no mark.
local function mark_not_fought(why, gone)
	last_write = -1000
	if not gone then return end
	for _, d in ipairs(DIRS) do
		local r = io.open(d .. "twai_prebattle.txt", "r")
		if r then
			r:close()
			local f = io.open(d .. "twai_prebattle.txt", "a")
			if f then f:write("not_fought=" .. tostring(why) .. " " .. os.date("%H:%M:%S") .. "\n"); f:close() end
			log("prebattle marked: not fought (" .. tostring(why) .. ")")
			return
		end
	end
end

local function on_click()
	local ok, err = pcall(function()
		scripting.AddEventCallBack("ComponentLClickUp", function(context)
			pcall(function()
				local name = panel_name(context) or "?"
				local low = string.lower(name)
				if prebattle_open and not seen_clicks[name] then
					seen_clicks[name] = true
					log("clicked: " .. name)
				end
				last_click = low
				if string.find(low, "retreat") or string.find(low, "withdraw") or string.find(low, "autoresolve")
					or string.find(low, "auto_resolve") then
					siege_pending_t = -100000
				end
				if string.find(low, "continue_siege") then
					-- continue siege: not a fight yet, but the attack may come right away via units_panel
					siege_pending_t = now_s()   -- RG2 clock
					log("siege pending (" .. name .. "), not a fight yet")
				elseif prebattle_open and (string.find(low, "attack") or string.find(low, "fight")) then
					siege_pending_t = -100000
					write_fight("click " .. name)
				elseif (not prebattle_open) and siege_pending() and string.find(low, "attack") then
					-- siege: button_attack in the units_panel after button_continue_siege (05.11. 14:23)
					log("clicked: " .. name .. " (siege pending)")
					siege_pending_t = -100000
					write_fight("click " .. name .. " (siege)")
				end
			end)
		end)
	end)
	log("callback ComponentLClickUp" .. (ok and " registered" or (" failed: " .. tostring(err))))
end

local function on_panel_closed()
	local ok, err = pcall(function()
		scripting.AddEventCallBack("PanelClosedCampaign", function(context)
			pcall(function()
				local low = string.lower(panel_name(context) or "?")
				if string.find(low, "pre_battle") or string.find(low, "prebattle") then
					prebattle_open = false
					local kept = string.find(last_click, "continue_siege") or string.find(last_click, "surround")
						or string.find(last_click, "encircle")
					if string.find(last_click, "retreat") or string.find(last_click, "auto")
						or string.find(last_click, "cancel") or string.find(last_click, "withdraw") or kept then
						log("pre_battle closed after " .. last_click .. ", no fight")
						local okm, errm = pcall(mark_not_fought, last_click, not kept)   -- PB1
						if not okm then log("ERR prebattle mark: " .. tostring(errm)) end
					else
						write_fight("window closed after " .. (last_click ~= "" and last_click or "?"))
					end
				end
			end)
		end)
	end)
	log("callback PanelClosedCampaign" .. (ok and " registered" or (" failed: " .. tostring(err))))
end

log("twai_campaign3.lua loaded (version 3f 2026-12-15: prebattle only with a human faction, has_ guards (player report); "
	.. "version 3e 2026-11-29: GT1 pre-battle window of a loaded save; 3d RG2 write gap "
	.. "per battle on " .. clock_name
	.. (RG2_ON and "" or " (off: twai_rg2_off.txt)") .. "; 3c PB1 not fought mark, siege trigger, battle script 4f, keys "
	.. (KEYS and "loaded" or "MISSING") .. ")")
scripting.AddEventCallBack("UICreated", function(context) register_battlefield() end)
on("PendingBattle")
on_panel()
on_click()
on_panel_closed()

return {register_battlefield = register_battlefield, panel_opened = panel_opened}
