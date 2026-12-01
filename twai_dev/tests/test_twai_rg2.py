"""test_twai_rg2.py - RG2 and F6 (owner go 22.11. for the Lua change and the pack).
RG2: twai_campaign3.lua (3d) times the write gap REWRITE_GAP and the siege window with os.clock() instead of os.time()
(in the game Lua os.time() moves in 128 s steps: session 20261118_221526 wrote time=1795038592 at 22:49:19 and 22:49:23,
the next pending battle at 22:49:51 wrote no prebattle and no fight file), and the gap holds only the same battle (key:
attacker and defender cqi with army size, siege flag). Off with twai_rg2_off.txt.
F6: "calling 'perform_special_ability' on bad self (error: unit 'N' does not support this special ability)" is the game
refusing the key for the unit at that moment; the call form stays (the game's own e3_common.lua calls it the same way).
The bridge logs one "F6:" diagnostic line per unit and key after a refusal (off with twai_f6_off.txt).
No Lua interpreter here (no lua, texlua, lupa): text checks, a rough block balance, the Python readers of the log lines,
and the pack in twai_mod/pack (both Lua entries equal the source, every other entry equals the SPD2 backup).
Start: python twai_dev\\tests\\test_twai_rg2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import re
import struct
import sys
import zipfile

import twai_genabil as GA
import twai_genfind as GF

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
MOD = os.path.dirname(MOD_CODE)
DEV = os.path.dirname(HERE)
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def code_only(src):
    """Lua source without comments; strings replaced by S (rough, enough for these sources)."""
    out, i, n = [], 0, len(src)
    while i < n:
        if src.startswith("--", i):
            m = re.match(r"--\[(=*)\[", src[i:])
            if m:
                j = src.find("]" + m.group(1) + "]", i)
                i = n if j < 0 else j + len(m.group(1)) + 2
            else:
                j = src.find("\n", i)
                i = n if j < 0 else j
            continue
        c = src[i]
        if c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append("S")
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def balanced(src):
    code = code_only(src)
    toks = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", code)
    opens = sum(1 for t in toks if t in ("function", "if", "do"))
    ifs = sum(1 for t in toks if t in ("if", "elseif"))
    pairs = all(code.count(a) == code.count(b) for a, b in ("()", "{}", "[]"))
    return opens == toks.count("end") and ifs == toks.count("then") and pairs, (opens, toks.count("end"), ifs)


def body(src, head):
    """Text of a top-level Lua function from its head line to the first line 'end' at column 0."""
    i = src.find(head)
    if i < 0:
        return ""
    j = src.find("\nend\n", i)
    return src[i:j + 5]


c3 = open(os.path.join(MOD_CODE, "twai_campaign3.lua"), encoding="utf-8").read()
b4 = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8").read()
c3code, b4code = code_only(c3), code_only(b4)

# --- RG2 1. the cause: float32 numbers step 128 s at the epoch of 18.11.
T0 = 1795038592.0


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


check("RG2 cause: as float32 every second within 63 s of time=1795038592 is the same number (128 s steps)",
      all(f32(T0 + d) == T0 for d in range(-63, 64)) and f32(T0 + 128) == T0 + 128)

# --- RG2 2. the campaign script
check("RG2: no os.time() call left in the code (gap, fight, siege window); only the fallback clock and the time= line",
      "os.time()" not in c3code and c3code.count("os.time") == 3, c3code.count("os.time"))
check("RG2: the clock is os.clock, chosen once at load in pcall, os.time only as fallback",
      re.search(r"local clock_fn, clock_name = os\.time, S\nif RG2_ON then\n\tpcall\(function\(\)\n\t\tif type\(os\.clock\(\)\) "
                r"== S then clock_fn, clock_name = os\.clock, S end", c3code) is not None)
now_b, since_b = body(c3, "local function now_s()"), body(c3, "local function since(t, now)")
check("RG2: now_s reads the clock in pcall (nil on failure); since() is very large for an unknown time, else now - t",
      "pcall(clock_fn)" in now_b and "return nil" in now_b and "return 1000000" in since_b and "return now - t" in since_b)
check("RG2: off file twai_rg2_off.txt read in pcall before the clock is chosen",
      re.search(r"pcall\(function\(\)\n\tlocal r = open\(\"twai_rg2_off\.txt\", \"r\"\)\n\tif r then r:close\(\); RG2_ON = false",
                c3) is not None and c3.index("twai_rg2_off.txt") < c3.index("local clock_fn"))
key_b = body(c3, "local function battle_key(pb)")
check("RG2: battle key from attacker and defender cqi, army size and the siege flag; nil without any commander",
      all(s in key_b for s in ("c:cqi()", "unit_list():num_items()", "pb:seige_battle()", "if known == 0 then return nil"))
      and '{"attacker", "defender"}' in key_b)
wp = body(c3, "local function write_prebattle(event, context)")
check("RG2: write_prebattle computes the key in pcall before the gap and remembers it for the fight",
      "pcall(battle_key, pb)" in wp and "if key then seen_key = key end" in wp
      and wp.index("pcall(battle_key, pb)") < wp.index("since(last_write, now)"))
check("RG2: write_prebattle holds back only the same battle inside the gap, another key writes at once",
      "local other = key ~= nil and key ~= last_key" in wp and "if gap < REWRITE_GAP then" in wp
      and "if not other then" in wp and "written at once" in wp and "last_key = key" in wp)
check("RG2: the prebattle file keeps time= (epoch, read in pcall) and gets the line rg2_key=",
      '"time=" .. val(os.time)' in wp and '"rg2_key=" .. tostring(key)' in wp)
wf = body(c3, "local function write_fight(how)")
check("RG2: write_fight uses the RG2 clock and the key of the battle in the window (seen_key)",
      "now_s()" in wf and "key = seen_key" in wf and "key ~= last_fight_key" in wf
      and "since(last_fight, now) < REWRITE_GAP" in wf and "last_fight_key = key" in wf)
check("RG2: the siege window runs on the RG2 clock",
      "since(siege_pending_t) <= SIEGE_PENDING_S" in c3 and "siege_pending_t = now_s()" in c3)
mk = body(c3, "local function mark_not_fought(why, gone)")
check("RG2: PB1 kept (a window closed without a fight still resets the prebattle gap)", "last_write = -1000" in mk)
rg2_logs = re.findall(r'log\("RG2:[^\n]*', c3)
check("RG2: its log lines carry no ERR and never say 'prebattle written' (twai_diag counts both)",
      len(rg2_logs) == 3 and not any("ERR" in l or "prebattle written" in l for l in rg2_logs), rg2_logs)
check("RG2: load line names version 3e (PACK2c) with 3d RG2 and the clock; the twai_diag load pattern still matches",
      "version 3e 2026-11-29: GT1" in c3 and "3d RG2 write gap" in c3
      and "clock_name" in c3[c3.index('log("twai_campaign3.lua loaded'):]
      and 'BATTLE_SCRIPT = "twai/twai_battle4f.lua"' in c3)
ok3, info3 = balanced(c3)
check("RG2: campaign script blocks and brackets balanced (no Lua interpreter here)", ok3, info3)

# --- F6. the battle bridge
ex = body(b4, "local function exec(f)")
ab = ex[ex.find('elseif cmd == "ability" then'):ex.find('elseif cmd == "attack_building" then')]
check("F6: the call form stays the game's own (colon on the unitcontroller, in pcall)",
      "pcall(function() uc:perform_special_ability(key) end)" in ab)
zp = os.path.join(DEV, "data", "twai_scripts.zip")
if os.path.exists(zp):
    with zipfile.ZipFile(zp) as z:
        e3 = z.read("data.pack/script/e3_carthage/e3_common.lua").decode("latin-1")
    check("F6: the game script e3_common.lua calls it the same way (ship.uc:perform_special_ability)",
          'ship.uc:perform_special_ability("dismount")' in e3)
else:
    print("SKIP  twai_dev/data/twai_scripts.zip missing (other PC)")
check("F6: after a refusal the note runs in pcall, then the old failure text is returned unchanged",
      re.search(r'if ok then log\("ability " \.\. id \.\. " " \.\. key\); return "ok" end\n\t\tpcall\(f6_note, id, key\)[^\n]*\n'
                r'\t\treturn "ability failed: " \.\. tostring\(err\)', ab) is not None)
fn = body(b4, "local function f6_note(id, key)")
check("F6: one note per unit and key, off with twai_f6_off.txt, current ability under the crash guard (sa_read in pcall)",
      "f6.seen[k]" in fn and "twai_f6_off.txt" in fn and "pcall(sa_read, id, u)" in fn
      and "can_perform_special_ability" not in fn and "perform_special_ability" not in code_only(fn))
check("F6: f6_note is defined before exec and uses only helpers defined above it",
      0 < b4.index("local function f6_note(id, key)") < b4.index("local function exec(f)")
      and all(b4.index(h) < b4.index("local function f6_note") for h in
              ("local function find(id)", "local function safe_call(", "local function numstr(", "local sa_read = nil")))
f6_line = ("23:10:01 [battle4f] F6: A1.5 dylans_test_2 refused by the game; the unit now: ability=- moving=false "
           "routing=false men=120 height=0.4")
fmt = re.search(r'log\(string\.format\("(F6: [^"]*)"', fn)
check("F6: the note (this format) is read by no Python reader as a refusal or a bridge problem (genabil, genfind, diag)",
      fmt is not None and fmt.group(1) == "F6: %s %s refused by the game; the unit now: ability=%s moving=%s routing=%s "
                                          "men=%s height=%s"
      and GA.parse_log_line(f6_line) is None and not GF.game_refused(f6_line) and not re.search(r".*order .*", f6_line)
      and "ERR" not in f6_line, fmt and fmt.group(1))
old = ("19:22:21 [battle4f] order A1.5,ability,dylans_test_2: ability failed: [string \"twai/twai_battle4f.lua\"]:896: "
       "calling 'perform_special_ability' on bad self (error: unit '5' does not support this special ability)")
check("F6: the refusal line itself is still read as before (genabil and genfind)",
      GA.parse_log_line(old) == ("A1.5", "dylans_test_2", False, old.split("dylans_test_2: ", 1)[1])
      and GF.game_refused(old))
ok4, info4 = balanced(b4)
check("F6: bridge blocks and brackets balanced (no Lua interpreter here)", ok4, info4)

# --- the pack built in twai_mod/pack
sys.path.insert(0, os.path.join(HERE, "testtools"))
import pack_replace as PR  # noqa: E402

KB = ("twai" + chr(92) + "twai_battle4f.lua").encode()
KC = ("lua_scripts" + chr(92) + "twai_campaign3.lua").encode()
KK = ("lua_scripts" + chr(92) + "twai_keys.lua").encode()   # ANON1 25.11.: comment of the keys file translated
KS = ("campaigns" + chr(92) + "main_rome" + chr(92) + "scripting.lua").encode()
built = os.path.join(MOD, "pack", "TWAI_Claude_Rome2.pack")
if os.path.exists(os.path.join(MOD, "pack", "TWAI_Claude_Rome2_new.pack")):   # PACK2 29.11.: the newest build
    built = os.path.join(MOD, "pack", "TWAI_Claude_Rome2_new.pack")
spd2 = os.path.join(MOD, "pack", "backup_20261122", "TWAI_Claude_Rome2_spd2.pack")
if os.path.exists(built):
    t1, n1, d1 = PR.read_pack(built)
    check("pack: both Lua entries equal the sources byte for byte (rebuild after a Lua change)",
          d1.get(KB) == open(os.path.join(MOD_CODE, "twai_battle4f.lua"), "rb").read()
          and d1.get(KC) == open(os.path.join(MOD_CODE, "twai_campaign3.lua"), "rb").read()
          and d1.get(KK) == open(os.path.join(MOD_CODE, "twai_keys.lua"), "rb").read())
    if KS not in n1:
        print("SKIP  pack: PACK2 layout (no DeI scripting.lua, no old files), no comparison with the SPD2 pack")
    elif os.path.exists(spd2):
        t0, n0, d0 = PR.read_pack(spd2)
        check("pack: every other entry equals the SPD2 pack of 22.11. (same type and order)",
              t0 == t1 and n0 == n1 and all(d0[k] == d1[k] for k in n0 if k not in (KB, KC, KK)),
              [k.decode() for k in n0 if k not in (KB, KC, KK) and d0[k] != d1.get(k)])
    else:
        print("SKIP  backup twai_mod/pack/backup_20261122/TWAI_Claude_Rome2_spd2.pack missing (other PC)")
else:
    print("SKIP  twai_mod/pack/TWAI_Claude_Rome2.pack missing (other PC)")

if fails:
    print("RESULT rg2: %d of %d FAILED: %s" % (len(fails), N[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT rg2: OK (%d checks, 0 errors)" % N[0])
