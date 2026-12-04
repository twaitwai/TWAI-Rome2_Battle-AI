"""test_twai_hook2.py - HOOK2: second entry point via lua_scripts/campaign_script_header.lua (way B of
twai_dev/docs/PACK_NODEI_research.md) for builds that do not run lua_scripts/all_scripted.lua.
Checks the header source (vanilla game file + the TWAI lines, CRLF), the switch HEADER_HOOK_ON of
twai_dev/tools/twai_packbuild.py (header packed or left out), a pack built into a temp folder (6 files, bytes equal to
the sources, check_pack clean, a header without the TWAI line and a Lua syntax error are reported), twai_luacheck on
every pack source, the refused game data folder, the boot trace of twai_boot.lua (hook name and events source, log()
without os) and the scriptcheck report. With the Python package lupa it also runs the hook chains in a Lua 5.1 mock:
DeI scripting.lua requiring the header without all_scripted.lua, all_scripted.lua first and then the header, the
lua_scripts.twai_boot fallback and a missing events module; without lupa those checks are skipped.
The pack is built into a temp folder; twai_mod\\pack and the game folder are not touched.
Start: python twai_dev\\tests\\test_twai_hook2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import tempfile

import twai_luacheck as LC
import twai_packbuild as PB
import twai_scriptcheck as SC

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []

HEADER_LINE = ('TWAI_HOOK = "campaign_script_header"; if not pcall(require, "data.lua_scripts.twai_boot") then '
               'pcall(require, "lua_scripts.twai_boot") end')
VANILLA_HEADER_SIZE = 488   # lua_scripts/campaign_script_header.lua of data.pack


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def src(name):
    with open(os.path.join(MOD_CODE, name), "rb") as f:
        return f.read()


def code_lines(data):
    """Lua lines that are not empty and not a line comment."""
    rows = data.decode("latin1").replace("\r\n", "\n").split("\n")
    return [r.strip() for r in rows if r.strip() and not r.strip().startswith("--")]


# 1-4 header source = vanilla + ADDED_HEADER
hdr = src(PB.HEADER_SRC)
van_part, add = PB.split_header(hdr)
check("header source ends with ADDED_HEADER (inner path %s)" % PB.HEADER_INNER,
      van_part is not None and add == PB.ADDED_HEADER and PB.HEADER_INNER == "lua_scripts\\campaign_script_header.lua",
      (len(hdr), hdr[-80:]))
_pk, van = PB.vanilla_header()
if van is None:
    print("SKIP  header vanilla part = game file: no game folder")
else:
    check("header vanilla part = the game file (%s, %d B)" % (_pk, VANILLA_HEADER_SIZE),
          van_part == van and len(van) == VANILLA_HEADER_SIZE and _pk == "data.pack", (_pk, len(van)))
check("header added part has exactly one code line: TWAI_HOOK, then the pcall require of twai_boot (fallback name); "
      "all_scripted the PACK2 line alone; nothing above the game code",
      code_lines(PB.ADDED_HEADER) == [HEADER_LINE]
      and code_lines(PB.ADDED) == ['pcall(require, "data.lua_scripts.twai_boot")']
      and PB.PREFIX == PB.PREFIX_HEADER == b"", (code_lines(PB.ADDED_HEADER), code_lines(PB.ADDED)))
check("all TWAI parts are CRLF only, like the vanilla file (no bare LF)",
      all(x.count(b"\n") == x.count(b"\r\n") for x in (PB.ADDED, PB.ADDED_HEADER))
      and b"\r\n" in (van_part or b""), [x.count(b"\n") - x.count(b"\r\n") for x in (PB.ADDED, PB.ADDED_HEADER)])

# 5-7 the switch
old_switch = PB.HEADER_HOOK_ON
try:
    PB.HEADER_HOOK_ON = True
    on = PB.files()
    PB.HEADER_HOOK_ON = False
    off = PB.files()
    off_src = [i for i, _b in PB.sources()]
finally:
    PB.HEADER_HOOK_ON = old_switch
check("switch on: files() = the five FILES plus the header", on == list(PB.FILES) + [PB.HEADER_FILE] and len(on) == 6,
      on)
check("switch off: files() = FILES, sources() without the header", off == list(PB.FILES) and len(off_src) == 5
      and PB.HEADER_INNER not in off_src, (off, off_src))
check("FILES itself stays the five base files (default switch on)", len(PB.FILES) == 5 and PB.HEADER_HOOK_ON is True
      and PB.HEADER_FILE not in PB.FILES, PB.FILES)

# 8 both hook sources = game file + the TWAI lines
allsc = src("twai_all_scripted.lua")
check("both hook sources: the game file with the TWAI lines at the end, the HOOK2 label in the header line",
      PB.split_all_scripted(allsc)[1] == PB.ADDED and hdr.endswith(PB.ADDED_HEADER)
      and b"-- TWAI (HOOK2): second entry point for builds that do not run lua_scripts/all_scripted.lua" in hdr,
      hdr[-200:])
lua_srcs = [s for _i, s in PB.files() if s.endswith(".lua")]
lc_bad = [(s, LC.check(src(s))) for s in lua_srcs if LC.check(src(s))]
check("twai_luacheck: the %d Lua sources of the pack and both TWAI parts alone load in Lua 5.1" % len(lua_srcs),
      len(lua_srcs) == 6 and not lc_bad and all(LC.check(x) is None for x in (PB.ADDED, PB.ADDED_HEADER)), lc_bad)
check("twai_luacheck rejects broken Lua: missing end, goto (5.2), assignment to a call, ambiguous call line",
      "'end' expected" in (LC.check("pcall(function()\n\tlocal s = 1\n") or "") and "goto" in (LC.check("goto x") or "")
      and LC.check("f() = 1") and "ambiguous" in (LC.check("a = b\n(c)()") or "")
      and LC.check('s = "os.date"; t = [[goto]]') is None, LC.check("pcall(function()\n"))

TMP = tempfile.mkdtemp(prefix="twai_hook2_")
try:
    # 8-12 build into a temp folder
    out = os.path.join(TMP, "TWAI_Claude_Rome2_hook2.pack")
    path, rows, written = PB.build(out)
    ptype, ents = PB.read_pack(out) if written else (None, [])
    names = [n for n, _b in ents]
    check("build writes a pack of 6 files (type 3) without problems", written and not rows and ptype == 3
          and len(ents) == 6 and PB.HEADER_INNER in names, (rows, names))
    srcs = dict((i, src(s)) for i, s in PB.files())
    check("every packed file is byte-equal to its source", ents and all(b == srcs.get(n) for n, b in ents),
          [n for n, b in ents if b != srcs.get(n)])
    check("check_pack of the built pack is clean", written and PB.check_pack(out) == [], PB.check_pack(out))
    bad = os.path.join(TMP, "bad.pack")
    PB.write_pack(bad, [(n, (van_part if n == PB.HEADER_INNER else b)) for n, b in ents])
    bad_rows = PB.check_pack(bad)
    check("check_pack reports a header without the TWAI line",
          any("campaign_script_header.lua does not end with the TWAI line" in r for r in bad_rows), bad_rows)
    bad_lua = os.path.join(TMP, "badlua.pack")
    PB.write_pack(bad_lua, [(n, (b + b"\r\nif x then\r\n" if n == "lua_scripts\\twai_boot.lua" else b)) for n, b in ents])
    lua_rows = PB.check_pack(bad_lua)
    check("check_pack reports a Lua syntax error in a packed file (twai_luacheck)",
          any(r.startswith("lua_scripts\\twai_boot.lua: Lua syntax error (line ") for r in lua_rows), lua_rows)
    pk = dict(ents)
    check("built pack: all_scripted and the header are the game file plus the TWAI lines, nothing above the game code",
          PB.split_all_scripted(pk.get(PB.VANILLA_INNER))[1] == PB.ADDED
          and PB.split_header(pk.get(PB.HEADER_INNER)) == (van_part, PB.ADDED_HEADER), names)
    PB.HEADER_HOOK_ON = False
    try:
        out5 = os.path.join(TMP, "five.pack")
        _p5, rows5, written5 = PB.build(out5)
        n5 = [n for n, _b in PB.read_pack(out5)[1]] if written5 else []
    finally:
        PB.HEADER_HOOK_ON = old_switch
    check("switch off: the built pack holds the five files only and passes the check",
          written5 and not rows5 and len(n5) == 5 and PB.HEADER_INNER not in n5, (rows5, n5))

    # 13 the game data folder is refused
    fake = os.path.join(TMP, "fakegame")
    os.makedirs(fake)
    open(os.path.join(fake, "data.pack"), "wb").close()
    _p, rows2, written2 = PB.build(os.path.join(fake, PB.PACK_NAME))
    check("a folder with data.pack (game data) is refused, nothing written",
          not written2 and rows2 and rows2[0].startswith("refused")
          and not os.path.exists(os.path.join(fake, PB.PACK_NAME)), rows2)

    # 14 scriptcheck sees the header in the built pack and reports other mods with it
    have = SC.carriers([("TWAI_Claude_Rome2.pack", out)], PB.HEADER_INNER)
    with open(SC.__file__, encoding="utf-8") as f:
        sc_text = f.read()
    check("scriptcheck: the header is an entry file, found in the built pack, other mods with it are reported",
          PB.HEADER_INNER in SC.ENTRY_FILES and len(have) == 1 and have[0][2] == len(hdr)
          and "Other active mods with lua_scripts\\\\campaign_script_header.lua" in sc_text, have)

    # 15 no personal strings
    hits = [(n, PB.personal_hits(b)) for n, b in ents if PB.personal_hits(b)]
    check("no personal strings in the header, the boot file or the built pack",
          not hits and not PB.personal_hits(hdr) and not PB.personal_hits(src("twai_boot.lua")), hits)
finally:
    shutil.rmtree(TMP, ignore_errors=True)

# 16-19 twai_boot.lua (boot trace, hook name, log without os)
boot = src("twai_boot.lua").decode("latin1")
i_inst = boot.find("local function install()")
inst = boot[i_inst:boot.find("\nend\n", i_inst)]
check("boot keeps BOOT_TRACE, the TWAI_BOOT_ADDED guard, require(\"data.lua_scripts.events\"), return {}",
      "local BOOT_TRACE = true" in boot
      and inst.find('if rawget(_G, "TWAI_BOOT_ADDED") then return end') > 0
      and 'pcall(require, "data.lua_scripts.events")' in inst and 'rawset(_G, "TWAI_BOOT_ADDED", true)' in inst
      and boot.rstrip().endswith("return {}"), inst[:300])
check("boot reads TWAI_HOOK once when the file loads (all_scripted = default)",
      'local HOOK = tostring(rawget(_G, "TWAI_HOOK") or "all_scripted")' in boot
      and 0 < boot.find("local HOOK =") < i_inst
      and sum(r.count("TWAI_HOOK") for r in code_lines(src("twai_boot.lua"))) == 1,
      [r for r in code_lines(src("twai_boot.lua")) if "TWAI_HOOK" in r])
i_glob, i_req = inst.find('rawget(_G, "events")'), inst.find('pcall(require, "data.lua_scripts.events")')
i_log, i_ins = inst.find('log("loaded ('), inst.find("table.insert(ev.UICreated, on_ui_created)")
check("boot install(): global events first, then the require; the loaded line names via and events and comes after "
      "the events table, before the callback; a failed require names itself in the error",
      0 < i_glob < i_req < i_log < i_ins and '", via " .. HOOK' in inst and '", events from " .. ev_from' in inst
      and 'error("no events table (require data.lua_scripts.events: "' in inst, (i_glob, i_req, i_log, i_ins))

i_logf = boot.find("local function log(s)")
logf = boot[i_logf:boot.find("\nend\n", i_logf)]
check("boot log(): the time stamp in its own pcall, so a missing os library does not cost the line",
      'pcall(function() ts = os.date("%H:%M:%S ") end)' in logf
      and 'f:write(ts .. "[boot] " .. tostring(s) .. "\\n")' in logf and logf.count("os.") == 1, logf)

# 20-24 Lua 5.1 (lupa): the hook chains in a mock
try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None
    print("SKIP  Lua checks: lupa missing (python -m pip install lupa)")

# MODE: header (DeI scripting.lua requires the header, no all_scripted), both (all_scripted first, then the header),
# fallback (header, no data.lua_scripts.twai_boot module), noevents (header, no events module)
HARNESS = r"""
local HDR, ALL, BOOT, C3, KEYS, MODE = ...
local R = {bf = {}, boot_data = 0, boot_short = 0, lib = 0}
local real_open = io.open   -- twai_boot may write to C:/Users/Public/: the mock keeps it in its folder
io.open = function(p, m) return real_open((string.gsub(tostring(p), "^C:/Users/Public/", "public_")), m) end
local EV = {UICreated = {}, PendingBattle = {}, PanelOpenedCampaign = {}, ComponentLClickUp = {}, PanelClosedCampaign = {}}
local function give(t) return function() return t end end
package.preload["data.lua_scripts.export_triggers"] = give({events = EV})
for _, n in ipairs({"export_ancillaries", "export_historic_characters", "export_missions", "export_encyclopedia",
		"export_experience", "export_political_triggers"}) do
	package.preload["data.lua_scripts." .. n] = give({})
end
if MODE ~= "noevents" then package.preload["data.lua_scripts.events"] = give(EV) end
package.preload["lua_scripts.lib_types"] = function() __lib_type_campaign = 1; return true end
package.preload["Lib_Header"] = function() R.lib = R.lib + 1; return true end
local M = {}
function M:campaign_name(k) return k == "main_rome" end
local GI = {}
function GI:model() return M end
function GI:add_custom_battlefield(...) R.bf[#R.bf + 1] = {...} end
function GI:remove_custom_battlefield(k) end
local ES = {game_interface = GI}
function ES.AddEventCallBack(ev, f) table.insert(EV[ev], f) end
package.preload["lua_scripts.EpisodicScripting"] = give(ES)
if MODE ~= "fallback" then
	package.preload["data.lua_scripts.twai_boot"] = function() R.boot_data = R.boot_data + 1; return assert(loadstring(BOOT))() end
end
package.preload["lua_scripts.twai_boot"] = function() R.boot_short = R.boot_short + 1; return assert(loadstring(BOOT))() end
package.preload["lua_scripts.twai_campaign3"] = function() return assert(loadstring(C3))() end
package.preload["lua_scripts.twai_keys"] = function() return assert(loadstring(KEYS))() end
package.preload["lua_scripts.Campaign_Script_Header"] = function() return assert(loadstring(HDR))() end
if MODE == "both" then assert(loadstring(ALL))() end
-- DeI campaigns/<key>/scripting.lua (lines 25-26), run twice like two campaign script files of one Lua state
for _ = 1, 2 do
	package.loaded["lua_scripts.Campaign_Script_Header"] = nil
	require "lua_scripts.Campaign_Script_Header"
end
require "lua_scripts.EpisodicScripting"
R.global_events = (rawget(_G, "events") == EV)
R.cb = #EV.UICreated
local list = {}
for i, f in ipairs(EV.UICreated) do list[i] = f end
for _, f in ipairs(list) do f({string = "Campaign UI"}) end
R.loaded = package.loaded["lua_scripts.twai_campaign3"] ~= nil
R.nbf = #R.bf
R.script = R.bf[1] and R.bf[1][7] or "-"
R.hook = tostring(rawget(_G, "TWAI_HOOK"))
return R
"""


def lua_run(mode):
    d = tempfile.mkdtemp(prefix="twai_hook2_lua_")
    old = os.getcwd()
    os.chdir(d)
    try:
        r = LuaRuntime().execute(HARNESS, src(PB.HEADER_SRC).decode("latin1"),
                                 src("twai_all_scripted.lua").decode("latin1"), src("twai_boot.lua").decode("latin1"),
                                 src("twai_campaign3.lua").decode("latin1"), src("twai_keys.lua").decode("latin1"), mode)
        res = {k: r[k] for k in ("boot_data", "boot_short", "lib", "global_events", "cb", "loaded", "nbf", "script",
                                 "hook")}
        log = open("twai_log.txt").read() if os.path.exists("twai_log.txt") else ""
        return res, log
    finally:
        os.chdir(old)
        shutil.rmtree(d, ignore_errors=True)


if LuaRuntime:
    bad = []
    for name in (PB.HEADER_SRC, "twai_boot.lua"):
        res = LuaRuntime().execute('local s = ...; local f, e = loadstring(s); return f and "ok" or e',
                                   src(name).decode("latin1"))
        if res != "ok":
            bad.append((name, res))
    check("Lua 5.1 compiles the header and twai_boot.lua", not bad, bad)
    rh, lh = lua_run("header")
    check("mock header only (no all_scripted, no global events): boot loaded once, one UICreated callback, Campaign UI calls "
          "register_battlefield (twai/twai_battle4f.lua)",
          rh["boot_data"] == 1 and rh["boot_short"] == 0 and rh["lib"] == 2 and not rh["global_events"]
          and rh["cb"] == 1 and rh["loaded"] and rh["nbf"] >= 1 and rh["script"] == "twai/twai_battle4f.lua", rh)
    check("mock header only: log says via campaign_script_header, events from require, campaign UI started, no ERR",
          lh.count("[boot] loaded (") == 1 and "via campaign_script_header, events from require)" in lh
          and "register_battlefield called" in lh and "ERR" not in lh, lh)
    rb, lb = lua_run("both")
    check("mock all_scripted first, then the header twice: boot loaded once, one callback, log via all_scripted",
          rb["boot_data"] == 1 and rb["boot_short"] == 0 and rb["global_events"] and rb["cb"] == 1 and rb["loaded"]
          and rb["hook"] == "campaign_script_header" and lb.count("[boot] loaded (") == 1
          and "via all_scripted, events from global)" in lb and "via campaign_script_header" not in lb
          and "ERR" not in lb, (rb, lb))
    rf, lf = lua_run("fallback")
    check("mock: without data.lua_scripts.twai_boot the header loads lua_scripts.twai_boot once",
          rf["boot_data"] == 0 and rf["boot_short"] == 1 and rf["cb"] == 1 and rf["loaded"]
          and "via campaign_script_header" in lf and "ERR" not in lf, (rf, lf))
    rn, ln = lua_run("noevents")
    check("mock: no events module: ERR boot line names the require and the hook, no callback, no loaded line",
          rn["cb"] == 0 and not rn["loaded"] and "ERR boot: no events table (require data.lua_scripts.events: " in ln
          and "via campaign_script_header" in ln and "[boot] loaded (" not in ln, (rn, ln))

if fails:
    print("RESULT hook2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT hook2: OK (0 errors)")
