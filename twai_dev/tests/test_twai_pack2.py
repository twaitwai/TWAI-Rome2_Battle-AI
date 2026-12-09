"""test_twai_pack2.py - PACK2: the TWAI pack without DeI's scripting.lua (way A of twai_dev/docs/PACK_NODEI_research.md).
Checks the builder twai_dev/tools/twai_packbuild.py (explicit file list, no scripting.lua, no old files, bytes equal to
the sources, pack type mod, no personal strings, refuses the game data folder), lua_scripts/all_scripted.lua (vanilla
file + the TWAI lines), twai_boot.lua and the return line of
twai_campaign3.lua. With the Python package lupa it also
compiles the Lua files with Lua 5.1 and runs the hook chain in a mock (all_scripted -> twai_boot -> UICreated ->
twai_campaign3 -> add_custom_battlefield); without lupa those checks are skipped.
PACK2b: EXCLUDE_CAMPAIGNS (the prologue) is compared with the is_tutorial rows of db campaigns_tables in the game packs
(read-only; fixed list without the game) and run in the mock (excluded key, prologue-style module load, package.path).
PACK2c (GT1): a save loaded at the pre-battle screen opens popup_pre_battle before UICreated and fires no PendingBattle.
twai_boot notes the window and hands it to twai_campaign3.panel_opened (3e) on the campaign UI. A second mock (FLOW)
fires the window events before and after UICreated with a fake pending battle: one prebattle per battle in the owner's
case, the normal flow, the old DeI-copy path and two loads; nothing in the prologue or without a pending battle.
The pack is built into a temp folder; twai_mod\\pack and the game folder are not touched.
Start: python twai_dev\\tests\\test_twai_pack2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import hashlib
import os
import re
import shutil
import sys
import tempfile

import twai_mapfiles as MF
import twai_packbuild as PB
import twai_scriptcheck as SC

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []

VANILLA_SIZE = 650                                            # lua_scripts/all_scripted.lua of data.pack and data_rome2.pack
VANILLA_SHA1 = "5bf238fbcbf7"                                 # first 12 hex digits of its sha1
WANT = ["lua_scripts\\all_scripted.lua", "lua_scripts\\twai_boot.lua", "lua_scripts\\twai_campaign3.lua",
        "lua_scripts\\twai_keys.lua", "twai\\twai_battle4f.lua"]
WANT_PACK = WANT + ([PB.HEADER_INNER] if PB.HEADER_HOOK_ON else [])   # HOOK2: the header is packed too
OLD = ("twai_campaign.lua", "twai_campaign2.lua", "twai_battle3.lua", "twai_battle4.lua", "twai_battle4b.lua",
       "twai_battle4c.lua", "twai_battle4d.lua", "twai_battle4e.lua", "twai_battle_probe8.lua", "twai_battle_probe9.lua",
       ".rpfm_reserved")


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def src(name):
    with open(os.path.join(MOD_CODE, name), "rb") as f:
        return f.read()


def no_trace(log):
    """The log without the boot trace lines (loaded line, foreign UICreated names)."""
    return "\n".join(r for r in log.splitlines() if "[boot] loaded (" not in r and "[boot] UICreated: " not in r)


def code_lines(data):
    """Lua lines that are not empty and not a line comment."""
    rows = data.decode("latin1").replace("\r\n", "\n").split("\n")
    return [r.strip() for r in rows if r.strip() and not r.strip().startswith("--")]


def tutorial_campaigns():
    """Sorted campaign keys with is_tutorial in db campaigns_tables of the game's data packs (read-only), None without
    the game folder or the table."""
    try:
        import twai_db as TD
        import twai_paths as P
        game = P.game_dir()
        schema = TD.load_schema(MF.schema_path(game))
        keys = set()
        for pack in MF.game_packs(game, ("data",)):
            for inner in MF.pack_files(pack, "db\\campaigns_tables\\"):
                _v, rows = TD.read_table(MF.read_pack_file(pack, inner), "campaigns_tables", schema)
                keys |= set(r["campaign_name"] for r in rows if r.get("is_tutorial"))
        return sorted(keys) or None
    except Exception:   # no game folder, no schema: the check uses the fixed list
        return None


TMP = tempfile.mkdtemp(prefix="twai_pack2_")
try:
    # 1 builder file list
    check("builder file list is exactly the five TWAI files", [i for i, _s in PB.FILES] == WANT, PB.FILES)

    # 2-6 build into a temp folder and read it back
    out = os.path.join(TMP, PB.PACK_NAME)
    path, rows, written = PB.build(out)
    check("build writes the pack without problems", written and os.path.isfile(out) and not rows, rows)
    ptype, ents = PB.read_pack(out)
    names = [n for n, _b in ents]
    check("pack readable, type 3 (mod)", ptype == 3, ptype)
    check("pack file list = builder list (RPFM order)", names == sorted(WANT_PACK, key=str.lower), names)
    srcs = dict((i, src(s)) for i, s in PB.files())
    check("every packed file is byte-equal to its source", all(b == srcs[n] for n, b in ents),
          [n for n, b in ents if b != srcs[n]])
    check("no scripting.lua (DeI file), no old unused files and no .rpfm_reserved in the pack",
          not any("scripting.lua" in n.lower() for n in names)
          and not any(n.lower().endswith(o) for n in names for o in OLD), names)

    # 7-8 all_scripted.lua = vanilla + the TWAI line
    allsc = src("twai_all_scripted.lua")
    van, add = PB.split_all_scripted(allsc)
    check("all_scripted.lua: vanilla part is the game file (650 B, sha1 5bf238fbcbf7)",
          van is not None and len(van) == VANILLA_SIZE and hashlib.sha1(van).hexdigest()[:12] == VANILLA_SHA1,
          (len(van) if van else None))
    check("all_scripted.lua: source = game file + ADDED; the added part is one code line, the pcall require of "
          "twai_boot; nothing above the game code",
          add is not None and add == PB.ADDED and PB.PREFIX == b""
          and code_lines(PB.ADDED) == ['pcall(require, "data.lua_scripts.twai_boot")']
          and add.count(b'pcall(require, "data.lua_scripts.twai_boot")') == 1, code_lines(add or b""))

    # 9-11 twai_boot.lua content
    boot = src("twai_boot.lua").decode("latin1")
    check("boot: one UICreated callback, only on the Campaign UI; GT1: two early window callbacks, idle once "
          "twai_campaign3 is loaded, the open window handed to panel_opened",
          "table.insert(ev.UICreated, on_ui_created)" in boot and 'if name ~= "Campaign UI" then return end' in boot
          and "table.insert(ev.PanelOpenedCampaign, on_panel_opened_early)" in boot
          and "table.insert(ev.PanelClosedCampaign, on_panel_closed_early)" in boot
          and boot.count("if c3_loaded() then return end") == 2
          and 'pcall(mod.panel_opened, win, nil, "before the campaign UI")' in boot)
    check("boot: loads twai_campaign3 in pcall and calls register_battlefield; ONLY_CAMPAIGNS empty, off file "
          "twai_boot_off.txt, added once per Lua state, ends with return {}",
          'pcall(require, "lua_scripts.twai_campaign3")' in boot and "pcall(mod.register_battlefield)" in boot
          and "local ONLY_CAMPAIGNS = {}" in boot and '"twai_boot_off.txt"' in boot and 'rawget(_G, "TWAI_BOOT_ADDED")' in boot
          and boot.rstrip().endswith("return {}"))
    m_ex = re.search(r"local EXCLUDE_CAMPAIGNS = \{([^}]*)\}", boot)
    ex_keys = re.findall(r'"([^"]+)"', m_ex.group(1)) if m_ex else []
    tutorial = tutorial_campaigns()
    i_ex, i_req = boot.find("pcall(match, EXCLUDE_CAMPAIGNS)"), boot.find('pcall(require, "lua_scripts.twai_campaign3")')
    check("boot: EXCLUDE_CAMPAIGNS = the is_tutorial campaigns of db campaigns_tables (%s), checked before the "
          "campaign3 require, EpisodicScripting never required" % ("game packs" if tutorial else "no game: fixed list"),
          sorted(ex_keys) == sorted(tutorial or ["prologue_01", "prologue_02", "prologue_03"]) and 0 < i_ex < i_req
          and not re.search(r"require[ (]+\"lua_scripts\.EpisodicScripting\"", boot), (ex_keys, tutorial, i_ex, i_req))

    # 12 twai_campaign3.lua
    c3 = src("twai_campaign3.lua").decode("latin1")
    check("campaign3 3e: last line returns register_battlefield and panel_opened; own UICreated and window "
          "registrations kept (old scripting.lua way still works)",
          c3.rstrip().splitlines()[-1] == "return {register_battlefield = register_battlefield, panel_opened = panel_opened}"
          and "local function register_battlefield()" in c3 and "local function panel_opened(name, context, how)" in c3
          and 'scripting.AddEventCallBack("UICreated", function(context) register_battlefield() end)' in c3
          and 'pcall(function() panel_opened(panel_name(context) or "?", context) end)' in c3
          and "version 3e 2026-11-29" in c3)

    # 13 no personal strings
    hits = [(n, PB.personal_hits(b)) for n, b in ents if PB.personal_hits(b)]
    check("no personal strings in the pack or its name", not hits and not PB.personal_hits(PB.PACK_NAME.encode())
          and not PB.personal_hits(PB.NEW_NAME.encode()), hits)

    # 14 the game data folder is refused, nothing written there
    fake = os.path.join(TMP, "fakegame")
    os.makedirs(fake)
    open(os.path.join(fake, "data.pack"), "wb").close()
    _p, rows2, written2 = PB.build(os.path.join(fake, PB.PACK_NAME))
    check("a folder with data.pack (game data) is refused; default target TWAI_Claude_Rome2_new.pack when "
          "TWAI_Claude_Rome2.pack exists", not written2 and rows2 and rows2[0].startswith("refused")
          and not os.path.exists(os.path.join(fake, PB.PACK_NAME))
          and os.path.basename(PB.default_out(TMP)) == PB.NEW_NAME
          and os.path.basename(PB.default_out(fake)) == PB.PACK_NAME, rows2)

    # 15 the project's pack reader and twai_scriptcheck see the pack
    info = MF.pack_info(out)
    swapped = SC.use_pack([("movies.pack", "m"), ("TWAI_Claude_Rome2.pack", "old"), ("data.pack", "d")], out)
    check("twai_mapfiles reads it (type 3, %d files) and scriptcheck --pack swaps the TWAI entry" % len(WANT_PACK),
          info and info["type"] == 3 and len(info["files"]) == len(WANT_PACK) and swapped[1][1] == os.path.abspath(out)
          and len(swapped) == 3, (info and info["type"], swapped))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

# 16-22 Lua 5.1 (lupa): compile and run the hook chain in a mock
try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None
    print("SKIP  Lua checks: lupa missing (python -m pip install lupa)")

HARNESS = r"""
local ALL, BOOT, C3, KEYS, CAMPAIGN, MODE = ...
local R = {bf = {}, removed = 0, es_loads = 0}
local real_open = io.open   -- twai_boot may write to C:/Users/Public/: the mock keeps it in its folder
io.open = function(p, m) return real_open((string.gsub(tostring(p), "^C:/Users/Public/", "public_")), m) end
local EV = {UICreated = {}, PendingBattle = {}, PanelOpenedCampaign = {}, ComponentLClickUp = {}, PanelClosedCampaign = {}}
local function give(t) return function() return t end end
package.preload["data.lua_scripts.export_triggers"] = give({events = EV})
for _, n in ipairs({"export_ancillaries", "export_historic_characters", "export_missions", "export_encyclopedia",
		"export_experience", "export_political_triggers"}) do
	package.preload["data.lua_scripts." .. n] = give({})
end
local M = {}
function M:campaign_name(k) return k == CAMPAIGN end
local GI = {}
function GI:model() return M end
function GI:add_custom_battlefield(...) R.bf[#R.bf + 1] = {...} end
function GI:remove_custom_battlefield(k) R.removed = R.removed + 1 end
local ES = {game_interface = GI}
if MODE == "nomodel" then ES.game_interface = nil end
function ES.AddEventCallBack(ev, f) table.insert(EV[ev], f) end
package.preload["lua_scripts.EpisodicScripting"] = function() R.es_loads = R.es_loads + 1; return ES end
package.preload["data.lua_scripts.twai_boot"] = function() return assert(loadstring(BOOT))() end
package.preload["lua_scripts.twai_campaign3"] = function() return assert(loadstring(C3))() end
package.preload["lua_scripts.twai_keys"] = function() return assert(loadstring(KEYS))() end
assert(loadstring(ALL))()
-- the campaign's scripting.lua runs next: main_rome requires EpisodicScripting by its name; the prologue loads it via
-- CoreUtils.Require (lower-case name, global scripting) and adds data/campaigns/<key>/ to package.path
if MODE == "prologue" or MODE == "nomodel" then
	package.loaded["lua_scripts.episodicscripting"] = ES
	scripting = ES
	package.path = package.path .. ";data/campaigns/" .. CAMPAIGN .. "/?.lua"
else
	require "lua_scripts.EpisodicScripting"
	R.es_loads = 0
end
R.global_events = (events == EV)
R.cb_load = #EV.UICreated
local function fire(s)
	local list = {}
	for i, f in ipairs(EV.UICreated) do list[i] = f end
	for _, f in ipairs(list) do f({string = s}) end
end
fire("Frontend UI")
R.loaded_frontend = package.loaded["lua_scripts.twai_campaign3"] ~= nil
fire("Campaign UI")
R.loaded = package.loaded["lua_scripts.twai_campaign3"] ~= nil
R.nbf = #R.bf
R.script = R.bf[1] and R.bf[1][7] or "-"
R.pending = #EV.PendingBattle
local before = #EV.UICreated
assert(loadstring(BOOT))()   -- second load (a second hook): no second callback
R.cb_twice = #EV.UICreated - before
return R
"""


def lua_run(boot_src, campaign="main_rome", off=False, mode="main"):
    """mode: main (EpisodicScripting required by name), prologue (CoreUtils-style load), nomodel (no game interface)."""
    d = tempfile.mkdtemp(prefix="twai_pack2_lua_")
    old = os.getcwd()
    os.chdir(d)
    try:
        if off:
            open("twai_boot_off.txt", "w").close()
        r = LuaRuntime().execute(HARNESS, src("twai_all_scripted.lua").decode("latin1"), boot_src,
                                 src("twai_campaign3.lua").decode("latin1"), src("twai_keys.lua").decode("latin1"),
                                 campaign, mode)
        res = {k: r[k] for k in ("global_events", "cb_load", "loaded_frontend", "loaded", "nbf", "script", "pending",
                                 "cb_twice", "removed", "es_loads")}
        log = open("twai_log.txt").read() if os.path.exists("twai_log.txt") else ""
        return res, log
    finally:
        os.chdir(old)
        shutil.rmtree(d, ignore_errors=True)


if LuaRuntime:
    bad = []
    for _i, s in PB.FILES:
        res = LuaRuntime().execute('local s = ...; local f, e = loadstring(s); return f and "ok" or e',
                                   src(s).decode("latin1"))
        if res != "ok":
            bad.append((s, res))
    check("Lua 5.1 compiles all five packed files", not bad, bad)
    boot_src = src("twai_boot.lua").decode("latin1")
    res, log = lua_run(boot_src)
    check("mock: all_scripted adds one UICreated callback, frontend UI loads nothing, second load adds none",
          res["global_events"] and res["cb_load"] == 1 and not res["loaded_frontend"] and res["cb_twice"] == 0, res)
    check("mock: Campaign UI loads twai_campaign3, registers twai/twai_battle4f.lua and the prebattle callback",
          res["loaded"] and res["nbf"] >= 1 and res["script"] == "twai/twai_battle4f.lua" and res["pending"] == 1, res)
    check("mock: log lines [boot] campaign UI (main_rome) and [campaign3] custom battlefield registered, no ERR",
          "[boot] campaign UI (main_rome): twai_campaign3 started, register_battlefield called" in log
          and "[campaign3] custom battlefield registered (twai/twai_battle4f.lua)" in log and "ERR" not in log, log)
    res_off, log_off = lua_run(boot_src, off=True)
    only = re.sub(r"local ONLY_CAMPAIGNS = \{\}", 'local ONLY_CAMPAIGNS = {"main_emperor"}', boot_src)
    res_only, log_only = lua_run(only)
    check("mock: twai_boot_off.txt adds no callback; a campaign not in ONLY_CAMPAIGNS stays off",
          res_off["cb_load"] == 0 and not res_off["loaded"] and log_off == "" and not res_only["loaded"]
          and "not in the TWAI list, TWAI stays off" in log_only, (res_off, log_off, res_only, log_only))
    res_ex, log_ex = lua_run(boot_src, campaign="prologue_01")
    check("mock: excluded key prologue_01: no twai_campaign3, no battlefield, one log line [boot] campaign prologue_01 "
          "excluded", not res_ex["loaded"] and res_ex["nbf"] == 0 and res_ex["pending"] == 0
          and log_ex.strip().endswith("[boot] campaign prologue_01 excluded")
          and len(no_trace(log_ex).strip().splitlines()) == 1,
          (res_ex, log_ex))
    res_p3, log_p3 = lua_run(boot_src, campaign="prologue_03", mode="prologue")
    res_p2, log_p2 = lua_run(boot_src, campaign="prologue_02", mode="nomodel")
    check("mock: prologue-style load (lower-case module name, global scripting) excludes prologue_03 without a second "
          "EpisodicScripting; no game interface: the package.path folder excludes prologue_02",
          not res_p3["loaded"] and res_p3["es_loads"] == 0 and "[boot] campaign prologue_03 excluded" in log_p3
          and not res_p2["loaded"] and res_p2["es_loads"] == 0 and "[boot] campaign prologue_02 excluded" in log_p2,
          (res_p3, log_p3, res_p2, log_p2))

# 23-25 PACK2c (GT1): window events before and after UICreated with a fake pending battle (attacker cqi 4 with 5 units,
# defender cqi 164 with 4 units, the key of the old-pack log 20261124_202720). STEPS: open/close = popup_pre_battle,
# ui = UICreated "Campaign UI", pending = PendingBattle, click = button_attack. OLDREQ: the scripting.lua requires
# twai_campaign3 at load (the old DeI-copy pack).
FLOW = r"""
local ALL, BOOT, C3, KEYS, CAMPAIGN, OLDREQ, PENDING, STEPS = ...
local real_open = io.open   -- twai_boot may write to C:/Users/Public/: the mock keeps it in its folder
io.open = function(p, m) return real_open((string.gsub(tostring(p), "^C:/Users/Public/", "public_")), m) end
local EV = {UICreated = {}, PendingBattle = {}, PanelOpenedCampaign = {}, ComponentLClickUp = {}, PanelClosedCampaign = {}}
local function give(t) return function() return t end end
package.preload["data.lua_scripts.export_triggers"] = give({events = EV})
for _, n in ipairs({"export_ancillaries", "export_historic_characters", "export_missions", "export_encyclopedia",
		"export_experience", "export_political_triggers"}) do
	package.preload["data.lua_scripts." .. n] = give({})
end
local function char(cqi, n)
	local mf = {unit_list = function() return {num_items = function() return n end} end}
	return {cqi = function() return cqi end, military_force = function() return mf end}
end
local PB = {attacker = function() return char(4, 5) end, defender = function() return char(164, 4) end,
	seige_battle = function() return false end}
local M = {}
function M:campaign_name(k) return k == CAMPAIGN end
function M:pending_battle() if PENDING then return PB end end
local GI = {add_custom_battlefield = function() end, remove_custom_battlefield = function() end}
function GI:model() return M end
local ES = {game_interface = GI}
function ES.AddEventCallBack(ev, f) table.insert(EV[ev], f) end
package.preload["lua_scripts.EpisodicScripting"] = give(ES)
package.preload["data.lua_scripts.twai_boot"] = function() return assert(loadstring(BOOT))() end
package.preload["lua_scripts.twai_campaign3"] = function() return assert(loadstring(C3))() end
package.preload["lua_scripts.twai_keys"] = function() return assert(loadstring(KEYS))() end
assert(loadstring(ALL))()
require "lua_scripts.EpisodicScripting"
if OLDREQ then require "lua_scripts.twai_campaign3" end
local CTX = {open = {"PanelOpenedCampaign", {string = "popup_pre_battle"}},
	close = {"PanelClosedCampaign", {string = "popup_pre_battle"}}, ui = {"UICreated", {string = "Campaign UI"}},
	pending = {"PendingBattle", {pending_battle = function() return PB end}},
	click = {"ComponentLClickUp", {string = "button_attack"}}}
for step in string.gmatch(STEPS, "[^,]+") do
	local list = {}
	for i, f in ipairs(EV[CTX[step][1]]) do list[i] = f end
	for _, f in ipairs(list) do f(CTX[step][2]) end
end
return package.loaded["lua_scripts.twai_campaign3"] ~= nil
"""
KEY = "4/5,164/4,false"


def flow(steps, campaign="main_rome", oldreq=False, pending=True, vanilla=False, d=None, loads=1):
    """Runs FLOW in `loads` fresh Lua states (a game load each) in one game folder. Returns (prebattle writes, fight
    writes, log, twai_prebattle.txt)."""
    own = d is None
    d = d or tempfile.mkdtemp(prefix="twai_pack2c_")
    old = os.getcwd()
    os.chdir(d)
    try:
        allsc = src("twai_all_scripted.lua")
        if vanilla:
            allsc = PB.split_all_scripted(allsc)[0]
        for _n in range(loads):
            LuaRuntime().execute(FLOW, allsc.decode("latin1"), src("twai_boot.lua").decode("latin1"),
                                 src("twai_campaign3.lua").decode("latin1"), src("twai_keys.lua").decode("latin1"),
                                 campaign, oldreq, pending, steps)
        log = open("twai_log.txt").read() if os.path.exists("twai_log.txt") else ""
        pre = open("twai_prebattle.txt").read() if os.path.exists("twai_prebattle.txt") else ""
        return log.count("prebattle written"), log.count("fight written"), log, pre
    finally:
        os.chdir(old)
        if own:
            shutil.rmtree(d, ignore_errors=True)


if LuaRuntime:
    p1, f1, l1, pre1 = flow("open,ui,click,close")
    p1b, f1b, l1b, _x = flow("open,ui,pending,open,click,close")
    check("mock GT1: save at the pre-battle screen (window before UICreated, no PendingBattle): boot hands it to "
          "panel_opened, one prebattle from the model's pending battle, fight with its key; PendingBattle and the "
          "window again after UICreated are held back",
          p1 == 1 and f1 == 1 and "prebattle written (Panel popup_pre_battle before the campaign UI" in l1
          and "[boot] window popup_pre_battle was open before the campaign UI: handed to twai_campaign3" in l1
          and "fight written (click button_attack) RG2 battle " + KEY in l1 and "rg2_key=" + KEY in pre1
          and "pending_battle=ok" in pre1 and "ERR" not in l1
          and p1b == 1 and f1b == 1 and l1b.count("RG2: prebattle held back") == 2 and "ERR" not in l1b, (l1, l1b))
    p2, f2, l2, _x = flow("ui,pending,open,click,close")
    p3, f3, l3, _x = flow("open,ui,click,close", oldreq=True, vanilla=True)
    p3b, f3b, l3b, _x = flow("open,ui,click,close", oldreq=True)
    check("mock: one prebattle each in the normal flow (PendingBattle, window held back), the old DeI-copy path "
          "(vanilla all_scripted, campaign3 at load, own window callback) and boot plus an old require (boot idle)",
          (p2, f2, p3, f3, p3b, f3b) == (1, 1, 1, 1, 1, 1) and "prebattle written (PendingBattle" in l2
          and "prebattle written (Panel popup_pre_battle, " in l3 and "[boot]" not in l3
          and "prebattle written (Panel popup_pre_battle, " in l3b and "handed" not in l2 + l3b
          and "ERR" not in l2 + l3 + l3b, (l2, l3, l3b))
    p4, f4, l4, pre4 = flow("open,ui,click,close", campaign="prologue_01")
    p5, f5, l5, _x = flow("open,close,ui", pending=False)
    p6, f6, l6, _x = flow("open,ui,ui,click,close", loads=2)
    check("mock: prologue with the window before UICreated writes nothing; a window closed before the campaign UI is "
          "not handed; a save at the pre-battle screen loaded twice (two Lua states) writes once per load",
          p4 == 0 and f4 == 0 and pre4 == "" and no_trace(l4).strip() == no_trace(l4).strip().splitlines()[0]
          and l4.strip().endswith("[boot] campaign prologue_01 excluded")
          and p5 == 0 and "handed" not in l5 and p6 == 2 and l6.count("handed to twai_campaign3") == 2
          and "ERR" not in l5 + l6, (l4, l5, l6))

# PACK2 fix 09.12. (player report: "no game pack carries lua_scripts\all_scripted.lua"): an unreadable pack does not
# end the search (the next game pack is read, never a mod pack), and the error names the folder and the packs
import tempfile  # noqa: E402
import twai_packbuild as _PB  # noqa: E402
with tempfile.TemporaryDirectory() as _g:
    os.makedirs(os.path.join(_g, "data"))
    with open(os.path.join(_g, "data", "aaa_broken.pack"), "wb") as _f:
        _f.write(b"PFH4" + b"\x02\x00\x00\x00" + b"\xff" * 40)   # a patch-type header, the rest garbage
    _PB.write_pack(os.path.join(_g, "data", "zzz_other.pack"), [(_PB.VANILLA_INNER, b"-- vanilla body\n")], ptype=1)
    _PB.write_pack(os.path.join(_g, "data", "a_mod.pack"), [(_PB.VANILLA_INNER, b"-- a mod copy")], ptype=3)   # never read
    _pk, _data = _PB.vanilla_file(_PB.VANILLA_INNER, _g)
    check("PACK2 fix: a broken game pack does not end the search, the file is found in another pack",
          _pk == "zzz_other.pack" and _data == b"-- vanilla body\n", (_pk, _data))
    _txt = _PB.searched(_g)
    check("PACK2 fix: the error text names the game data folder and the packs it holds",
          "aaa_broken.pack" in _txt and "zzz_other.pack" in _txt and _g in _txt, _txt)
    check("PACK2 fix: a missing data folder is named as such", "not found" in _PB.searched(os.path.join(_g, "nope")))

# PACK2 fix 09.12. (player report: "Waiting for battle" in a custom battle): twai_boot starts the battle bridge on the
# Battle UI when the last game part was the main menu (twai_mode.txt), never after the Campaign UI (static checks: no
# Lua runtime here when lupa is missing)
_boot = src("twai_boot.lua").decode("latin1").replace(chr(13), "")
_b4f = src("twai_battle4f.lua").decode("latin1")
_inner = [i for i, s in PB.FILES if s == "twai_battle4f.lua"][0]
check("PACK2 fix custom: FrontEnd UI writes frontend, Campaign UI writes campaign, Battle UI starts the bridge only "
      "after frontend; switch file twai_boot_custom_off.txt; CUSTOM_ON off since the game test 09.12. (crash)",
      'name == "FrontEnd UI" then\n\t\twrite_mode("frontend")' in _boot and 'write_mode("campaign")' in _boot
      and 'if CUSTOM_ON and mode == "frontend" then start_bridge() end' in _boot and '"twai_boot_custom_off.txt"' in _boot and "local CUSTOM_ON = false" in _boot)
check("PACK2 fix custom: the hook runs in pcall before the campaign UI return, so a fault never stops the campaign path",
      0 <= _boot.find("pcall(custom_battle, name)") < _boot.find('if name ~= "Campaign UI" then return end'))
check("PACK2 fix custom: the module names match the pack path of the bridge (%s)" % _inner,
      _inner.replace("\\", ".")[:-4] == "twai.twai_battle4f" and '"twai.twai_battle4f", "data.twai.twai_battle4f"' in _boot)
check("PACK2 fix custom: no second copy (package.loaded checked, only a 'not found' error tries the next name); the "
      "bridge file has no load guard (a campaign battle restart loads it again)",
      "if package.loaded[name] then" in _boot and 'string.find(tostring(err), "not found", 1, true)' in _boot
      and "TWAI_BRIDGE_LOADED" not in _b4f and "TWAI_BRIDGE_LOADED" not in _boot)

_pr = _boot[_boot.find("local PROBE_ON"):_boot.find("local function custom_battle")]
check("PACK2 fix custom probe: on, log only (no require, no bridge start inside the probe), events table handed over "
      "by install(), at most PROBE_MAX lines, off with twai_boot_custom_off.txt",
      "local PROBE_ON = true" in _pr and "require" not in _pr and "start_bridge" not in _pr
      and "boot_events = ev" in _boot and "probe_lines >= PROBE_MAX" in _pr
      and _boot.find("if custom_off() then") < _boot.find("if PROBE_ON then"))
check("PACK2 fix custom probe: every probe call runs in pcall",
      "pcall(probe_globals" in _boot and "pcall(probe_events, boot_events)" in _boot)

print("RESULT: " + ("OK" if not fails else "FAILED (%d)" % len(fails)))
sys.exit(len(fails))
