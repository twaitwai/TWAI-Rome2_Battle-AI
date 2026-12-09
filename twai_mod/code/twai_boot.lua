-- twai_boot.lua (PACK2, 2026-11-29): TWAI entry point, required by the last line of lua_scripts/all_scripted.lua
-- (pcall(require, "data.lua_scripts.twai_boot")). The game runs all_scripted.lua in the frontend, in every battle and in
-- every campaign, before the campaign's scripting.lua. This file adds one UICreated callback (GT1, PACK2c: and two
-- window callbacks that note a pre-battle window opened before the campaign UI; it is handed to twai_campaign3 then).
-- On the campaign UI it loads lua_scripts/twai_campaign3.lua (prebattle file, fight trigger, general probe) and calls its
-- register_battlefield (battle bridge twai/twai_battle4f.lua for every campaign battle). So TWAI ships no campaign
-- scripting.lua and no DeI file. Frontend and battles stay untouched (no log line there unless the hook fails).
-- Campaign scope: every campaign (ONLY_CAMPAIGNS empty) except EXCLUDE_CAMPAIGNS (PACK2b: the prologue, the three
-- is_tutorial campaigns of db campaigns_tables, with scripted tutorial battles). twai_campaign3.lua and the battle bridge
-- hold no region, faction or map data of main_rome. A list like {"main_rome"} limits TWAI to those campaign keys.
-- Campaign key: model:campaign_name(key), the game's own check (model interface of empire.retail.dll, used in
-- lua_scripts/politics_trait_defs.lua), on the EpisodicScripting module the campaign has loaded. This file never loads
-- that module itself (the prologue loads it through CoreUtils.Require; a second copy would add its callbacks twice).
-- No model: the last campaigns/<key>/ folder on package.path (the prologue start scripts add it).
-- The old way (a scripting.lua that requires lua_scripts.twai_campaign3) still works next to this one: require loads
-- the file once, a second registration is harmless (remove, then add). Safe to load twice: the callback is added once
-- per Lua state. Every call runs in pcall. Off with twai_boot_off.txt in the game folder.
-- BOOT_TRACE (2026-12-03): with BOOT_TRACE on, the file writes one "loaded" line per Lua state (frontend, each
-- campaign, each battle) with the campaign folder, and the first three UICreated names that are not the campaign UI.
-- So the log tells "the hook never ran" (no line at all) apart from "the hook ran but the campaign UI was not
-- recognised" (loaded line, no campaign line).
-- HOOK2 (2026-12-03): second hook. lua_scripts/campaign_script_header.lua (vanilla file plus one TWAI line, required by
-- every DeI campaign scripting.lua) sets TWAI_HOOK = "campaign_script_header" and requires this file, as the second
-- entry point for builds that do not run lua_scripts/all_scripted.lua. HOOK is read once when this file loads
-- (all_scripted sets nothing), and the loaded line names it and where the events table came from (global or require).
-- Safe to load twice: require caches per module name and TWAI_BOOT_ADDED adds the callback once per Lua state.
-- log() writes its line also when the os library is missing (no time stamp then).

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
local BOOT_TRACE = true   -- switch: loaded line per Lua state, foreign UICreated names
local HOOK = tostring(rawget(_G, "TWAI_HOOK") or "all_scripted")   -- HOOK2: the entry point that loaded this file
local ONLY_CAMPAIGNS = {}   -- empty = every campaign; e.g. {"main_rome"} = only the grand campaign
local EXCLUDE_CAMPAIGNS = {"prologue_01", "prologue_02", "prologue_03"}   -- the prologue (tutorial): TWAI stays off
local NAME_KEYS = {"main_rome", "main_emperor", "main_gaul", "main_greek", "main_invasion", "main_3c", "main_punic",
	"prologue_01", "prologue_02", "prologue_03"}   -- only to name the campaign in the log line

local function open(name, mode)
	for _, d in ipairs(DIRS) do
		local f = io.open(d .. name, mode)
		if f then return f end
	end
	return nil
end

local function log(s)
	pcall(function()
		local ts = ""
		pcall(function() ts = os.date("%H:%M:%S ") end)   -- a missing os library must not cost the line
		local f = open("twai_log.txt", "a")
		if f then f:write(ts .. "[boot] " .. tostring(s) .. "\n"); f:close() end
	end)
end

-- the EpisodicScripting module the campaign loaded (under its own name, the lower-case name of CoreUtils.Require, the
-- global module table or the prologue's global scripting), only one with a game interface
local function loaded_scripting()
	local pl = type(package) == "table" and type(package.loaded) == "table" and package.loaded or {}
	local ls = rawget(_G, "lua_scripts")
	if type(ls) ~= "table" then ls = {} end
	local cands = {pl["lua_scripts.EpisodicScripting"], pl["lua_scripts.episodicscripting"], ls.EpisodicScripting,
		ls.episodicscripting, rawget(_G, "scripting"), rawget(_G, "EpisodicScripting")}
	for i = 1, 6 do
		local m = cands[i]
		if type(m) == "table" and m.game_interface then return m end
	end
	return nil
end

-- the last campaign folder on package.path (";data/campaigns/<key>/?.lua"), nil when there is none
local function path_campaign()
	local last = nil
	local pp = type(package) == "table" and package.path
	if type(pp) == "string" then
		for k in string.gmatch(string.lower(pp), "campaigns[/\\]([%w_]+)[/\\]") do last = k end
	end
	return last
end

-- first key of the list that is the running campaign; false when the campaign is known and not in the list; nil when
-- it cannot be told
local function match(keys)
	local m = loaded_scripting()
	if m then
		local ok, res = pcall(function()
			local model = m.game_interface:model()
			for _, key in ipairs(keys) do
				if model:campaign_name(key) then return key end
			end
			return false
		end)
		if ok then return res end
	end
	local cur = path_campaign()
	if not cur then return nil end
	for _, key in ipairs(keys) do
		if key == cur then return key end
	end
	return false
end

-- name of the running campaign and where it came from: the global CampaignName, model:campaign_name over NAME_KEYS,
-- else (PACK2 fix 08.12.: also when the model works but the key is not in NAME_KEYS, e.g. a DLC campaign) the
-- campaign folder on package.path
local function campaign_label()
	local okn, cn = pcall(function() return CampaignName end)
	if okn and type(cn) == "string" and cn ~= "" then return cn, "global" end
	local ok, key = pcall(match, NAME_KEYS)
	if ok and key then return key, "model" end
	local okp, cur = pcall(path_campaign)
	if okp and cur then return cur, "path" end
	return "name unknown", "none"
end

-- PACK2 fix 08.12.: twai_campaign.txt in the exchange folder (name, source) for the Python side (its time = file time)
local function write_campaign(label, source)
	pcall(function()
		local f = open("twai_campaign.txt", "w")
		if f then f:write(tostring(label) .. "\n" .. tostring(source) .. "\n"); f:close() end
	end)
end

-- GT1 (2026-11-29, game test 20261129_163307): a save loaded at the pre-battle screen opens popup_pre_battle BEFORE
-- UICreated (old logs 20261124_202720, 20261125_203230: "panel opened: popup_pre_battle" before "custom battlefield
-- registered"), and PendingBattle does not fire (the battle was pending in the save). twai_campaign3 starts only on
-- UICreated, so it missed the window: no prebattle, a stale file, no photo. These two callbacks are added with the
-- UICreated one (at all_scripted time, before any window), note a pre-battle window that opens or closes while
-- twai_campaign3 is not loaded, and on_ui_created hands an open one to twai_campaign3.panel_opened.
local early_panel = nil   -- name of a pre-battle window that is open and was not seen by twai_campaign3

local function window_name(context)
	local s = nil
	pcall(function() s = context.string end)
	if type(s) ~= "string" then pcall(function() s = context:string() end) end
	return type(s) == "string" and s or nil
end

local function is_prebattle(name)
	local low = string.lower(name or "")
	return string.find(low, "pre_battle") ~= nil or string.find(low, "prebattle") ~= nil
end

local function c3_loaded()
	return type(package) == "table" and type(package.loaded) == "table"
		and package.loaded["lua_scripts.twai_campaign3"] ~= nil
end

-- Once twai_campaign3 is loaded (by this file or by an old scripting.lua) its own callbacks hear every window: these do
-- nothing then, so a window is never written twice. In pcall: an error must not stop the game's other callbacks.
local function on_panel_opened_early(context)
	pcall(function()
		if c3_loaded() then return end
		local name = window_name(context)
		if is_prebattle(name) then early_panel = name end
	end)
end

local function on_panel_closed_early(context)
	pcall(function()
		if c3_loaded() then return end
		if is_prebattle(window_name(context)) then early_panel = nil end
	end)
end

-- PACK2 fix 09.12. (player report "Waiting for battle" in a custom battle): the battle bridge was registered only by
-- the campaign (add_custom_battlefield), so a battle begun from the main menu never ran it. Each UICreated names its
-- game part; the last one before a battle is written to twai_mode.txt (the frontend, campaign and battle are separate
-- Lua states, so a global cannot carry it). On the Battle UI after the FrontEnd UI this file starts the bridge itself.
-- A campaign battle (Campaign UI before) is left to the campaign's registration. twai_boot_custom_off.txt: off.
local CUSTOM_ON = false   -- off 09.12.: the require at the Battle UI failed (battle_vector nil in Lib_Convex_Area) and the custom battle crashed
local BRIDGE_MODULES = {"twai.twai_battle4f", "data.twai.twai_battle4f"}   -- the pack file twai\twai_battle4f.lua

local function write_mode(m)
	pcall(function()
		local f = open("twai_mode.txt", "w")
		if f then f:write(m .. "\n"); f:close() end
	end)
end

local function read_mode()
	local m = nil
	pcall(function()
		local f = open("twai_mode.txt", "r")
		if f then m = f:read("*l"); f:close() end
	end)
	return m
end

local function custom_off()
	local off = false
	pcall(function()
		local f = open("twai_boot_custom_off.txt", "r")
		if f then f:close(); off = true end
	end)
	return off
end

local function start_bridge()
	-- the battle4f file itself has no guard (a campaign battle restart must load it again); require loads a module
	-- once per Lua state, and only a "not found" error tries the next name (a file that failed inside is not run twice)
	for _, name in ipairs(BRIDGE_MODULES) do
		if package.loaded[name] then
			log("custom battle: the battle bridge runs already")
			return
		end
	end
	local errs = {}
	for _, name in ipairs(BRIDGE_MODULES) do
		local ok, err = pcall(require, name)
		if ok then
			log("custom battle: battle bridge started (" .. name .. ")")
			return
		end
		errs[#errs + 1] = name .. ": " .. tostring(err)
		if not string.find(tostring(err), "not found", 1, true) then break end
	end
	log("ERR custom battle: battle bridge not started (" .. table.concat(errs, "; ") .. ")")
end

-- PACK2 fix 09.12. (owner): custom battle probe, log only, it loads nothing. On the Battle UI it writes which battle
-- script globals this Lua state has (after the main menu and, for comparison, after the campaign). In a custom battle
-- it also writes every event name of the events table to twai_custom_probe.txt and logs the first call of each event
-- (at most PROBE_MAX lines) with the globals then: so a later test shows whether and when the battle commands appear.
local PROBE_ON = true
local PROBE_MAX = 40
local PROBE_GLOBALS = {"battle_vector", "empire_battle", "battle_manager", "bm", "BattleManager", "scripting",
	"FrontEnd", "effect", "Component", "core", "events"}
local boot_events = nil   -- the events table install() hooked
local probe_lines = 0

local function probe_globals(tag)
	local parts = {}
	for _, g in ipairs(PROBE_GLOBALS) do
		local v = rawget(_G, g)
		parts[#parts + 1] = g .. "=" .. (v == nil and "-" or type(v))
	end
	log("custom probe " .. tag .. ": " .. table.concat(parts, " "))
end

local function probe_events(ev)
	local names = {}
	for k, v in pairs(ev) do
		if type(v) == "table" then names[#names + 1] = tostring(k) end
	end
	table.sort(names)
	pcall(function()
		local f = open("twai_custom_probe.txt", "w")
		if f then f:write(table.concat(names, "\n") .. "\n"); f:close() end
	end)
	local seen = {}
	for _, n in ipairs(names) do
		if n ~= "UICreated" then
			table.insert(ev[n], function()
				if seen[n] or probe_lines >= PROBE_MAX then return end
				seen[n] = true
				probe_lines = probe_lines + 1
				pcall(probe_globals, "event " .. n)
			end)
		end
	end
	log("custom probe: " .. #names .. " events watched (names in twai_custom_probe.txt)")
end

local function custom_battle(name)
	if not (CUSTOM_ON or PROBE_ON) then return end
	if name == "FrontEnd UI" then
		write_mode("frontend")
	elseif name == "Campaign UI" then
		write_mode("campaign")
	elseif name == "Battle UI" then
		local mode = read_mode()
		if custom_off() then
			log("custom battle: off (twai_boot_custom_off.txt)")
			return
		end
		if PROBE_ON then
			pcall(probe_globals, "Battle UI after " .. tostring(mode))
			if mode == "frontend" and boot_events then pcall(probe_events, boot_events) end
		end
		if CUSTOM_ON and mode == "frontend" then start_bridge() end
	end
end

local foreign_ui = 0   -- BOOT_TRACE: UICreated names written so far (at most 3)

local function on_ui_created(context)
	local name = nil
	pcall(function() name = context.string end)
	if BOOT_TRACE and name ~= "Campaign UI" and foreign_ui < 3 then   -- names the game really sends
		foreign_ui = foreign_ui + 1
		log("UICreated: " .. tostring(name) .. " (not the campaign UI)")
	end
	pcall(custom_battle, name)   -- PACK2 fix 09.12.: custom battles
	if name ~= "Campaign UI" then return end
	local oke, ex = pcall(match, EXCLUDE_CAMPAIGNS)
	if oke and ex then
		log("campaign " .. ex .. " excluded")
		return
	end
	if #ONLY_CAMPAIGNS > 0 then
		local okc, key = pcall(match, ONLY_CAMPAIGNS)
		if okc and key == false then
			log("campaign " .. campaign_label() .. " not in the TWAI list, TWAI stays off")
			return
		end
	end
	local ok, mod = pcall(require, "lua_scripts.twai_campaign3")
	if not ok then
		log("ERR twai_campaign3: " .. tostring(mod))
		return
	end
	local reg = "no register_battlefield in twai_campaign3 (old version)"
	if type(mod) == "table" and type(mod.register_battlefield) == "function" then
		local okr, err = pcall(mod.register_battlefield)
		reg = okr and "register_battlefield called" or ("ERR register: " .. tostring(err))
	end
	local label, lsrc = campaign_label()
	write_campaign(label, lsrc)
	log("campaign UI (" .. label .. "): twai_campaign3 started, " .. reg)
	if early_panel then   -- GT1: the pre-battle window of a loaded save opened before the campaign UI
		local win = early_panel
		early_panel = nil
		if type(mod) == "table" and type(mod.panel_opened) == "function" then
			local okp, errp = pcall(mod.panel_opened, win, nil, "before the campaign UI")
			log(okp and ("window " .. win .. " was open before the campaign UI: handed to twai_campaign3")
				or ("ERR window " .. win .. ": " .. tostring(errp)))
		else
			log("window " .. win .. " was open before the campaign UI, twai_campaign3 has no panel_opened (old version)")
		end
	end
end

local function install()
	if rawget(_G, "TWAI_BOOT_ADDED") then return end
	local ev, ev_from = rawget(_G, "events"), "global"
	if type(ev) ~= "table" or type(ev.UICreated) ~= "table" then
		-- keep this module name: EpisodicScripting gets the same table through core.require (another name = a second
		-- table the game never calls)
		local okr, mod = pcall(require, "data.lua_scripts.events")
		if not okr or type(mod) ~= "table" or type(mod.UICreated) ~= "table" then
			local why = okr and ("returned " .. type(mod) .. " without UICreated") or tostring(mod)
			error("no events table (require data.lua_scripts.events: " .. why .. "), via " .. HOOK, 0)
		end
		ev, ev_from = mod, "require"
	end
	if BOOT_TRACE then   -- one line per Lua state, after the events table is known
		log("loaded (" .. (path_campaign() or "no campaign folder") .. ", via " .. HOOK
			.. ", events from " .. ev_from .. ")")
	end
	table.insert(ev.UICreated, on_ui_created)
	boot_events = ev   -- PACK2 fix 09.12.: the custom battle probe watches this table
	-- GT1: the pre-battle window of a loaded save opens before UICreated (see on_panel_opened_early)
	if type(ev.PanelOpenedCampaign) == "table" then table.insert(ev.PanelOpenedCampaign, on_panel_opened_early) end
	if type(ev.PanelClosedCampaign) == "table" then table.insert(ev.PanelClosedCampaign, on_panel_closed_early) end
	rawset(_G, "TWAI_BOOT_ADDED", true)
end

local off = false
pcall(function()
	local f = open("twai_boot_off.txt", "r")
	if f then f:close(); off = true end
end)
if not off then
	local ok, err = pcall(install)
	if not ok then log("ERR boot: " .. tostring(err)) end
end

return {}
