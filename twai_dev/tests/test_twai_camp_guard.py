"""test_twai_camp_guard.py - PB1 fix 15.12. (player report): twai_campaign3.lua writes the prebattle only when a human
faction fights, and reads attacker/defender/military_force/region only behind their has_ guards (a call on an empty
interface crashes the engine, pcall cannot catch it). Text and structure checks of the Lua source, plus a syntax check
with luaparser when it is installed. Start: python twai_dev\\tests\\test_twai_camp_guard.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import re

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
SRC = open(os.path.join(MOD_CODE, "twai_campaign3.lua"), encoding="utf-8").read()
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def body(fname):
    """Source of 'local function fname' up to its closing 'end' at column 0, '' if missing."""
    m = re.search(r"^local function %s\(.*?^end$" % re.escape(fname), SRC, re.S | re.M)
    return m.group(0) if m else ""


def code_only(text):
    """Text without Lua line comments."""
    return "\n".join(line.split("--", 1)[0] for line in text.splitlines())


WP = code_only(body("write_prebattle"))
BK = code_only(body("battle_key"))
DC = code_only(body("describe_char"))
HAS = code_only(body("has"))
SIDE = code_only(body("pb_side"))
HUM = code_only(body("human_involved"))

# 1 the helpers exist
check("has() helper exists", bool(HAS))
check("has() treats a missing method as false", 'type(f) ~= "function"' in HAS and "return false" in HAS, HAS)
check("has() is true only for a true result", "v == true" in HAS, HAS)
check("pb_side reads the side only behind has_<side>", SIDE.find('has(pb, "has_" .. side)') != -1
      and SIDE.find('has(pb, "has_" .. side)') < SIDE.find("pb[side](pb)"), SIDE)
check("human_involved checks the faction with is_human", "char_human(pb_side(pb" in HUM
      and "is_human()" in code_only(body("char_human")), HUM)
check("a pre-battle window (Panel event) counts as human", '"Panel "' in HUM, HUM)

# 2 write_prebattle: human skip before any side read
i_skip = WP.find("human_involved(event, pb)")
i_first_side = min([p for p in (WP.find("battle_key"), WP.find("pb_side("), WP.find("pb[m](pb)"),
                                WP.find("describe_char")) if p != -1])
check("write_prebattle has the human check", i_skip != -1)
check("human check comes before any side read or RG2 key", i_skip != -1 and i_skip < i_first_side, (i_skip, i_first_side))
check("skip returns before the write", "return" in WP[i_skip:WP.find("local key")], WP[i_skip:i_skip + 300])
check("skip log line, throttled to 30 s", "prebattle skipped: no human faction (AI vs AI)" in WP
      and "since(last_skip_log, now) >= 30" in WP)
check("write_prebattle has no direct pb:attacker()/pb:defender()", "pb:attacker()" not in WP and "pb:defender()" not in WP)
check("write_prebattle takes the sides from pb_side", 'pb_side(pb, "attacker")' in WP and 'pb_side(pb, "defender")' in WP)
check("side values of the pending battle only with both sides", 'has(pb, "has_attacker") and has(pb, "has_defender")' in WP)

# 3 battle_key guards
check("battle_key: side read behind has_<side>", BK.find('has(pb, "has_" .. side)') != -1
      and BK.find('has(pb, "has_" .. side)') < BK.find("pb[side](pb)"), BK)
check("battle_key: military_force behind has_military_force", BK.find('has(c, "has_military_force")') != -1
      and BK.find('has(c, "has_military_force")') < BK.find("c:military_force()"), BK)

# 4 describe_char guards
check("describe_char: region behind has_region", DC.find('has(c, "has_region")') != -1
      and DC.find('has(c, "has_region")') < DC.find("c:region()"), DC)
check("describe_char: military_force behind has_military_force", DC.find('has(c, "has_military_force")') != -1
      and DC.find('has(c, "has_military_force")') < DC.find("c:military_force()"), DC)

# 5 every risky call in the whole file sits in a guarded place
code = code_only(SRC)
check("no pb:attacker()/pb:defender() anywhere", "pb:attacker()" not in code and "pb:defender()" not in code)
check("military_force() only twice (both guarded)", code.count(":military_force()") == 2, code.count(":military_force()"))
check("region() only once (guarded)", code.count(":region()") == 1, code.count(":region()"))

# 6 output keys unchanged
for k in ('"time="', '"pending_battle="', '"rg2_key="', '"pb." .. m .. "="', '".region="', '".units="',
          '"=none"', '"player_faction="', '"end"', '"context_character"'):
    if k not in SRC:
        check("output key %s kept" % k, False)
check("output keys kept (time, pending_battle, rg2_key, pb., region, units, none, player_faction, end)",
      all(k in SRC for k in ('"time="', '"pending_battle="', '"rg2_key="', '".region="', '".units="', '"=none"',
                             '"player_faction="', '"end"')))

# 7 version line
check("version line 3f in front of 3e", SRC.find("version 3f 2026-12-15: prebattle only with a human faction, has_ guards "
                                                  "(player report)") != -1
      and SRC.find("version 3f 2026-12-15") < SRC.find("3e 2026-11-29: GT1"))

# 8 syntax (luaparser, optional)
try:
    from luaparser import ast as LA
    try:
        LA.parse(SRC)
        check("Lua syntax (luaparser)", True)
    except Exception as e:  # noqa: BLE001
        check("Lua syntax (luaparser)", False, e)
except ImportError:
    print("SKIP  Lua syntax (luaparser not installed)")

if fails:
    print("RESULT camp_guard: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT camp_guard: OK (0 errors)")
