--[[
Import all the lua scripts
--]]

local triggers = require "data.lua_scripts.export_triggers"
local ancillaries  = require "data.lua_scripts.export_ancillaries"
local historic_characters = require "data.lua_scripts.export_historic_characters"
local missions = require "data.lua_scripts.export_missions"
local encyclopedia = require "data.lua_scripts.export_encyclopedia"
local experience = require "data.lua_scripts.export_experience"
local political = require "data.lua_scripts.export_political_triggers"

events = triggers.events
--[[
print(events, #events)
 
for n,v in ipairs(events.historical_events) do print(n, v) end
--]]

-- TWAI (PACK2): loads the TWAI entry point; everything above is the unchanged game file.
pcall(require, "data.lua_scripts.twai_boot")
