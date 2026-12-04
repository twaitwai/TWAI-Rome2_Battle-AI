--------------------------------------------------
--
--	Campaign_Script_Header.lua
--
--------------------------------------------------
--	Loads the campaign script library
--

function force_require(file)
	package.loaded[file] = nil;
	require (file);
end;

force_require("lua_scripts.lib_types");

__game_mode = __lib_type_campaign;

-- path to the script folder
package.path = package.path .. ";data/Script/_Lib/?.lua"

-- header file
force_require("Lib_Header");

-- TWAI (HOOK2): second entry point for builds that do not run lua_scripts/all_scripted.lua; everything above is the unchanged game file.
TWAI_HOOK = "campaign_script_header"; if not pcall(require, "data.lua_scripts.twai_boot") then pcall(require, "lua_scripts.twai_boot") end
