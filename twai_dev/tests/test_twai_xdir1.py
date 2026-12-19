"""test_twai_xdir.py - XDIR1: exchange folder when the game program runs elsewhere (twai_xdir.py, twai_paths.game_root, the Lua folder
choice in twai_boot/twai_campaign3/twai_battle4f, the starter and the uninstaller). Temp folders only; APPDATA and
TWAI_GAME are set for the test. Start: python twai_dev\\tests\\test_twai_xdir.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import re
import subprocess
import sys
import tempfile

import twai_autobuild as AB
import twai_luacheck as LC
import twai_mapfiles as MF
import twai_paths as P
import twai_unitload as UL
import twai_unitset as US
import twai_xdir as X

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.dirname(os.path.abspath(P.__file__))
START = os.path.join(os.path.dirname(CODE), "start")
sys.path.insert(0, START)
import twai_uninstall as U  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def same(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


tmp = tempfile.mkdtemp(prefix="twai_xdir_")
game = os.path.join(tmp, "Total War Rome II")
os.makedirs(os.path.join(game, "data"))
with open(os.path.join(game, "used_mods.txt"), "w", encoding="utf-8") as f:
    f.write('mod "a_battle.pack";\nmod "b_mod.pack";\n')
appdata = os.path.join(tmp, "Roaming")
old_env = {k: os.environ.get(k) for k in ("APPDATA", "TWAI_GAME")}
os.environ["APPDATA"] = appdata
os.environ["TWAI_GAME"] = game
xdir = os.path.join(appdata, "The Creative Assembly", "Rome2", "twai")

# 1-4 twai_paths
check("01 exchange_dir under APPDATA", same(P.exchange_dir() or "", xdir), P.exchange_dir())
check("02 game_root maps the exchange folder to the game folder", same(P.game_root(xdir), game), P.game_root(xdir))
check("03 game_root keeps any other folder", P.game_root(game) == game and P.game_root(tmp) == tmp)
check("04 game_root of None is None", P.game_root(None) is None)

# 5-9 pointer file
check("05 lua_path: forward slashes, trailing slash", X.lua_path("C:\\a\\b") == "C:/a/b/" and X.lua_path("C:/a/") == "C:/a/")
got = X.write_pointer(game, on=True)
with open(os.path.join(game, X.POINTER), "rb") as f:
    raw = f.read()
check("06 write_pointer creates the exchange folder", got == xdir and os.path.isdir(xdir), got)
check("07 twai_dir.txt holds the Lua path, ascii, one line", raw == (X.lua_path(xdir) + "\n").encode("ascii"), raw)
check("08 read_pointer gives the folder back", X.read_pointer(game) == X.lua_path(xdir), X.read_pointer(game))
check("09 switch off removes the pointer", X.write_pointer(game, on=False) is None
      and not os.path.exists(os.path.join(game, X.POINTER)))
X.write_pointer(game, on=True)

# 10-14 which folder the Python programs get
exe32 = os.path.join(game, "Rome2.exe")
exe_other = os.path.join(tmp, "Other Game", "bin", "Rome2.exe")
check("10 runs_elsewhere: not for the game folder's Rome2.exe", not X.runs_elsewhere(exe32, game) and not X.runs_elsewhere("", game))
check("11 runs_elsewhere: another Rome2.exe", X.runs_elsewhere(exe_other, game))
check("12 pick: game folder's Rome2.exe -> game folder", X.pick(game, exe32) == game)
check("13 pick elsewhere -> exchange folder", same(X.pick(game, exe_other), xdir), X.pick(game, exe_other))
check("14 pick: switch off or missing folder -> game folder", X.pick(game, exe_other, on=False) == game
      and X.pick(game, exe_other, xdir=os.path.join(tmp, "nope")) == game)

# 15-18 game files are read from the game folder when --dir is the exchange folder
check("15 unitset.read_used_mods(exchange folder)", US.read_used_mods(xdir) == ["a_battle.pack", "b_mod.pack"],
      US.read_used_mods(xdir))
check("16 mapfiles.read_used_mods(exchange folder)", MF.read_used_mods(xdir)[0] == ["a_battle.pack", "b_mod.pack"])
check("17 unitload.mods_sig(exchange folder) = game folder", UL.mods_sig(xdir) is not None
      and UL.mods_sig(xdir) == UL.mods_sig(game))
check("18 autobuild.config(exchange folder) reads used_mods of the game",
      same(AB.config(xdir)["used_mods"], os.path.join(game, "used_mods.txt")), AB.config(xdir)["used_mods"])

# 19-21 Lua
SNIP = "local XDIR1_ON = true   -- XDIR1 switch: the exchange folder can be given in twai_dir.txt"
OPENS = {"twai_boot.lua": 1, "twai_campaign3.lua": 3, "twai_battle4f.lua": 2}   # io.open outside the XDIR1 block
bad = []
for name, n_old in OPENS.items():
    with open(os.path.join(CODE, name), "rb") as f:
        b = f.read()
    t = b.decode("utf-8").replace("\r\n", "\n")
    i, j = t.find('local DIRS = {"", "C:/Users/Public/"}\n'), t.find(SNIP)
    blk_end = t.find("\nend\n", j)
    block = t[j:blk_end]
    rest = t[:j] + t[blk_end:]
    if not (0 <= i < j and t[i:j].count("\n") == 1):
        bad.append((name, "block not right after DIRS"))
    if 'io.open("twai_dir.txt", "r")' not in block or 'DIRS = {d}' not in block or 'twai_log.txt", "a"' not in block:
        bad.append((name, "block content"))
    if len(re.findall(r"io\.open\(", rest)) != n_old:
        bad.append((name, "io.open outside DIRS: %d" % len(re.findall(r"io\.open\(", rest))))
    if LC.check(b) is not None:
        bad.append((name, "syntax " + str(LC.check(b))))
check("19 Lua: folder choice right after DIRS in boot, campaign3, battle4f", not bad, bad)
check("20 Lua: no new io.open outside the folder choice (all go through DIRS)", not [x for x in bad if "io.open" in x[1]])
check("21 Lua: 5.1 syntax of the three files", not [x for x in bad if x[1].startswith("syntax")])

# 22-24 starter
ps1 = os.path.join(START, "twai_start3.ps1")
with open(ps1, encoding="utf-8-sig") as f:
    s = f.read()
r = subprocess.run(["powershell", "-NoProfile", "-Command",
                    "$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$null,[ref]$e);"
                    "$e.Count" % ps1], capture_output=True, text=True)
check("22 starter parses", r.stdout.strip() == "0", r.stdout + r.stderr)
check("23 starter: pointer before the game, Python programs after it with --dir $xd",
      s.find("$xdirPy pointer") < s.find("steam://rungameid") < s.find("$xdirPy pick") < s.find("twai_general2.py", s.find("steam://rungameid"))
      and "twai_general2.py" not in s[s.find("$xdirPy pointer"):s.find("steam://rungameid")]
      and '"--dir", "`"$xd`"", "--level"' in s and 'twai_terrain.py`"", "watch", "--dir", "`"$xd`""' in s)
check("24 starter: memory reader (fatmem) also in the exchange-folder setup, with --dir $xd; report and session copy from $xd",
      'twai_fatmem.py`"", "--dir", "`"$xd`""' in s and 'report --dir "$xd"' in s
      and "$src = Join-Path $xd $f" in s)

# 25 uninstaller
items, _n = U.collect(os.path.join(tmp, "root"), None, None, None, lambda lnk: None, xdir=xdir)
items0, _n = U.collect(os.path.join(tmp, "root"), None, None, None, lambda lnk: None)
check("25 uninstaller lists the exchange folder only when given", any(same(p, xdir) for p, _w in items)
      and not any(same(p, xdir) for p, _w in items0), items)

# 26-28 switch files (fix 04.12.: switch files of the game folder count in the exchange folder too)
for n in ("twai_dplprobe_off.txt", "twai_landprobe_an.txt", "twai_noextra.txt", "twai_ammo_bad.txt", "twai_notes.txt"):
    with open(os.path.join(game, n), "w") as f:
        f.write("x")
for n in ("twai_old_off.txt", "twai_sa_bad.txt", "twai_state.txt"):
    with open(os.path.join(xdir, n), "w") as f:
        f.write("y")
c, r = X.sync_markers(game, xdir)
have = set(os.listdir(xdir))
check("26 switch files of the game folder are copied", c == 4 and {"twai_dplprobe_off.txt", "twai_landprobe_an.txt",
      "twai_noextra.txt", "twai_ammo_bad.txt"} <= have and "twai_notes.txt" not in have, (c, sorted(have)))
check("27 a switch file the game folder no longer has is removed, a _bad file and data files stay",
      r == 1 and "twai_old_off.txt" not in have and "twai_sa_bad.txt" in have and "twai_state.txt" in have, (r, sorted(have)))
check("28 no copy when the exchange folder is the game folder", X.sync_markers(game, game) == (0, 0))

for k, v in old_env.items():
    if v is None:
        os.environ.pop(k, None)
    else:
        os.environ[k] = v
print("RESULT %d FAIL" % len(fails) if fails else "RESULT: all %d OK" % 28)
sys.exit(len(fails))
