"""test_twai_ng1probe.py - NG1 fix 14.12. (and fix (b): it sets the general flag) Lua probe NG1probe in twai_battle4f.lua (rally/inspire abilities of each
new unit). No Lua runtime needed: text and structure checks of the bridge source.
Start: python twai_dev\\tests\\test_twai_ng1probe.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import re

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
LUA = os.path.join(MOD_CODE, "twai_battle4f.lua")
SRC = open(LUA, encoding="utf-8", errors="replace").read()
LINES = SRC.splitlines()
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def body(start_pat, end_pat):
    i = next((n for n, ln in enumerate(LINES) if re.search(start_pat, ln)), None)
    if i is None:
        return ""
    j = next((n for n in range(i + 1, len(LINES)) if re.search(end_pat, LINES[n])), len(LINES))
    return "\n".join(LINES[i:j + 1])


ROSTER = body(r"^local function update_roster\(\)", r"^end\s*$")
PROBE = body(r"^ng1_probe = function", r"^end\s*$")
CAPS = body(r"^caps_line = function", r"^end\s*$")

# switch and forward declaration
check("switch NG1_PROBE_ON = true", re.search(r"^local NG1_PROBE_ON = true\s*$", SRC, re.M) is not None)
check("switch declared once", len(re.findall(r"^local NG1_PROBE_ON\b", SRC, re.M)) == 1)
check("forward local ng1_probe declared", re.search(r"^local ng1_probe = nil\s*$", SRC, re.M) is not None)
i_sw = SRC.find("local NG1_PROBE_ON")
i_gf = SRC.find("local GENERAL_FUNCS")
check("switch near GENERAL_FUNCS", 0 < i_sw - i_gf < 600, (i_gf, i_sw))
check("forward decl before update_roster", SRC.find("local ng1_probe = nil") < SRC.find("local function update_roster"))
check("body defined after newcall", SRC.find("local function newcall") < SRC.find("ng1_probe = function"))

# call site: only in update_roster, only where a new unit is added, guarded and in pcall
calls = [n for n, ln in enumerate(LINES) if "ng1_probe" in ln and "pcall(ng1_probe" in ln]
check("exactly one call site", len(calls) == 1, calls)
check("call site inside update_roster", "pcall(ng1_probe, id, u" in ROSTER)
check("call guarded by switch", re.search(r"if NG1_PROBE_ON and ng1_probe then pcall\(ng1_probe", ROSTER) is not None)
rl = ROSTER.splitlines()
k = next((n for n, ln in enumerate(rl) if "pcall(ng1_probe" in ln), -1)
check("call right after order append (new unit, not dup)", k > 0 and "order[#order + 1] = id" in rl[k - 1], rl[k - 1:k + 1])
check("call inside 'if not dup' block", "if not dup then" in "\n".join(rl[:k]))

# probe body
check("probe body found", PROBE != "")
check("prefix NG1probe per unit line", 'log("NG1probe " .. id' in PROBE)
check("general line per general found (NG1 fix b)", 'log("NG1: general by ability " .. id' in PROBE)
check("verbose lines capped (NG1 fix b)", re.search(r"^local NG1_PROBE_VERBOSE = 10\s*$", SRC, re.M) is not None
      and "if ng1_lines < NG1_PROBE_VERBOSE then" in PROBE)
for key in ("com_rally", "com_inspire_unit"):
    check("key " + key, '"%s"' % key in SRC)
check("old 120 cap removed (check uncapped)", "NG1_PROBE_CAP" not in SRC)
check("calls only through safe_call", 'safe_call(u, "can_perform_special_ability", k)' in PROBE and ":perform" not in PROBE)
check("no controller / orders in probe",
      not re.search(r"get_ctrl|unitcontroller|(?<!can_)perform_special_ability\b|write\(", PROBE))
check("under crash guard newcall ng1probe", 'newcall("ng1probe"' in PROBE)

# crash guard kind, not in cap= line (state format unchanged)
check("kind ng1probe in NEW_KINDS", 'NEW_KINDS[#NEW_KINDS + 1] = "ng1probe"' in SRC)
check("ng1probe excluded from cap= line", 'k ~= "ng1probe"' in CAPS)
# hold: marker set before the first call, cleared only from the bridge tick after NG1_PROBE_HOLD ticks
TICK = body(r"^function twai_bridge_tick\(\)", r"^end\s*$")
HOLDF = body(r"^local function ng1_hold_tick\(\)", r"^end\s*$")
i_mark = PROBE.find('newk_mark("ng1probe", "NG1probe from')
check("hold: marker set before the first newcall, tested set first",
      0 < PROBE.find("g.tested = true") < i_mark < PROBE.find('newcall("ng1probe"')
      and "ng1_hold = tick + NG1_PROBE_HOLD" in PROBE and re.search(r"^local NG1_PROBE_HOLD = 10\s*$", SRC, re.M))
check("hold: cleared only in ng1_hold_tick when tick >= ng1_hold, called from the bridge tick in pcall",
      'if ng1_hold and tick >= ng1_hold then ng1_hold = nil; newk_mark("ng1probe", "") end' in HOLDF
      and "pcall(ng1_hold_tick)" in TICK and SRC.count('newk_mark("ng1probe", "")') == 1)
check("version line names the NG1 fix (b)",
      re.search(r'log\("twai_battle4f\.lua loaded \(version 2026-12-14b NG1 fix: general flag by rally/inspire', SRC) is not None)

others = [f for f in os.listdir(MOD_CODE) if f.endswith((".py", ".lua")) and f != "twai_battle4f.lua"
          and "NG1probe" in open(os.path.join(MOD_CODE, f), encoding="utf-8", errors="replace").read()]
check("prefix NG1probe free in other modules", others == [], others)

print("RESULT %d fails of NG1probe checks" % len(fails) if fails else "RESULT NG1probe: OK")
raise SystemExit(len(fails))
