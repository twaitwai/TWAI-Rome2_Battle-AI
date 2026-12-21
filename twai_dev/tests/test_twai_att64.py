"""test_twai_att64.py - ATT64: TWAI with a second build of the game (twai_att64.py, twai_xdir.pick with a fresh twai_log.txt,
twai_paths.used_mods_path, the uninstaller's game_running, the starter). Same file in the Attila and the Rome II copy:
Rome II has no twai_game.py, so the second-build entry is faked where a check needs one and the Rome II case is checked as
unchanged. Temp folders only: nothing is written into a game folder. Start: python twai_dev\\tests\\test_twai_att64.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stdout

import twai_att64 as A
import twai_paths as P
import twai_unitset as US
import twai_xdir as X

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


def put(path, text="x", mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    if mtime is not None:
        os.utime(path, (mtime, mtime))


class Fake:   # a twai_game.py with a second build entry
    PROCESS = "Attila"
    GAME64_EXE = r"attila64\attila64.exe"
    PROCESS64 = "attila64"
    USED_MODS64 = r"attila64\mod_list.txt"
    ATT64_ON = True


real_gm = A.GM
real_um64 = P._used_mods64
has_real = real_gm is not None and bool(getattr(real_gm, "GAME64_EXE", ""))
tmp = tempfile.mkdtemp(prefix="twai_att64_")
game = os.path.join(tmp, "game")
exe64 = os.path.join(game, "attila64", "attila64.exe")
cfg = os.path.join(tmp, "config.json")
put(os.path.join(game, "Attila.exe"))
now = time.time()

# 01-05 process choice, switch, exe, launch command
A.GM = Fake
names64 = A.process_names()
A.GM = None
check("01 process choice: Attila and attila64 with a second-build entry; only Rome2 without twai_game (Rome II)",
      names64 == ["Attila", "attila64"] and A.process_names() == ["Rome2"] and not A.enabled(), (names64, A.process_names()))
A.GM = Fake
none_ok = A.exe64(game) is None and A.launch_spec(game) is None and A.choice(game, path=cfg) == "none"
put(exe64)
spec = A.launch_spec(game)
check("02 launch command with a fake exe: the exe and its own folder as working folder (nothing without the exe)",
      none_ok and spec is not None and same(spec[0], exe64) and same(spec[1], os.path.dirname(exe64)), spec)
Fake.ATT64_ON = False
check("03 switch ATT64_ON off: only the 32-bit process, no exe, choice none",
      A.process_names() == ["Attila"] and A.exe64(game) is None and A.choice(game, path=cfg) == "none")
Fake.ATT64_ON = True

# 06-09 ask once, remember, --ask, file disappears
first = A.choice(game, path=cfg)
put(cfg, json.dumps({"game_dir": "D:/g"}))
check("04 remember keeps the other keys of config.json",
      A.remember("yes", cfg) and json.load(open(cfg, encoding="utf-8")) == {"game_dir": "D:/g", "use64": "yes"})
check("05 asks the first time; yes / no are used without asking; a wrong value is refused; --ask asks again",
      first == "ask" and A.choice(game, path=cfg) == "yes" and A.remember("no", cfg) and A.choice(game, path=cfg) == "no"
      and not A.remember("maybe", cfg) and A.choice(game, path=cfg) == "no" and A.choice(game, ask=True, path=cfg) == "ask")
os.remove(exe64)
check("06 exe gone: none, the kept answer is dropped, and it asks again when the exe returns",
      A.choice(game, path=cfg) == "none" and "use64" not in json.load(open(cfg, encoding="utf-8")) and (put(exe64) or True)
      and A.choice(game, path=cfg) == "ask")
buf = io.StringIO()
with redirect_stdout(buf):
    A.main(["launch", "--game", game])
lines = buf.getvalue().split()
check("07 CLI launch prints the exe and the working folder", len(lines) == 2 and same(lines[0], exe64), lines)
A.GM = real_gm
check("08 real twai_game: the second-build entry exists (Attila) or is absent (Rome II)",
      (has_real and real_gm.GAME64_EXE.lower().endswith("attila64.exe") and real_gm.PROCESS64 == "attila64"
       and real_gm.USED_MODS64.lower().endswith("mod_list.txt") and A.process_names() == [real_gm.PROCESS, "attila64"])
      if has_real else (real_gm is None and A.process_names() == ["Rome2"]))

# 13-20 exchange folder by a fresh twai_log.txt
appdata = os.path.join(tmp, "Roaming")
old_env = os.environ.get("APPDATA")
os.environ["APPDATA"] = appdata
xdir = P.exchange_dir()
pub = os.path.join(tmp, "Public")
os.makedirs(pub)
sepdir = os.path.join(tmp, "sepdir_game")   # Rome II second build: a game folder the Lua cannot write to
os.makedirs(sepdir)
since = now
exe32 = os.path.join(game, "Attila.exe")


def clear():
    for d in (game, xdir, pub, sepdir):
        for n in (X.LOG, X.POINTER):
            try:
                os.remove(os.path.join(d, n))
            except OSError:
                pass


clear()
put(os.path.join(game, X.LOG), mtime=now + 5)
check("09 32-bit game: fresh log in the game folder, game exe of the game folder -> game folder",
      same(X.pick(game, exe32, since=since, public=pub), game))
check("10 Attila 64: exe in attila64, fresh log in the game folder -> game folder (not the exchange folder)",
      same(X.pick(game, exe64, since=since, public=pub), game))
clear()
X.write_pointer(sepdir, on=True)
put(os.path.join(xdir, X.LOG), mtime=now + 5)
exe_rome64 = os.path.join(tmp, "elsewhere", "Rome2.exe")
check("11 Rome II second build: no log in the game folder, fresh log in the pointer folder -> exchange folder, as the old rule",
      same(X.pick(sepdir, exe_rome64, since=since, public=pub), xdir)
      and same(X.pick(sepdir, exe_rome64, since=since, public=pub), X.pick(sepdir, exe_rome64)))
clear()
put(os.path.join(pub, X.LOG), mtime=now + 5)
check("12 only the Public folder has the fresh log -> Public", same(X.pick(sepdir, exe64, since=since, public=pub), pub))
clear()
X.write_pointer(game, on=True)
put(os.path.join(game, X.LOG), mtime=now + 5)
put(os.path.join(xdir, X.LOG), mtime=now + 5)
both = same(X.pick(game, exe64, since=since, public=pub), game)
clear()
X.write_pointer(game, on=True)
put(os.path.join(game, X.LOG), mtime=now - 3600)
put(os.path.join(xdir, X.LOG), mtime=now + 5)
check("13 logs in game folder and exchange folder: the Lua order wins (game folder); a stale log (before the launch) does not count",
      both and same(X.pick(game, exe64, since=since, public=pub), xdir))
clear()
X.write_pointer(game, on=True)
state = {"t": now, "sleeps": 0}


def fake_sleep(s):
    state["sleeps"] += 1
    state["t"] += s
    if state["sleeps"] == 3:
        put(os.path.join(game, X.LOG), mtime=now + 5)


r = X.pick(game, exe64, since=since, wait=60, public=pub, sleep=fake_sleep, clock=lambda: state["t"])
check("14 waits for the log after the process appears (3 polls), then takes it", same(r, game) and state["sleeps"] == 3, (r, state))
clear()
X.write_pointer(game, on=True)
state = {"t": now, "sleeps": 0}


def idle_sleep(s):
    state["sleeps"] += 1
    state["t"] += s


r = X.pick(game, exe64, since=since, wait=5, public=pub, sleep=idle_sleep, clock=lambda: state["t"])
ok21 = same(r, game) and state["sleeps"] == 5   # ATT64 fix: attila64 lies inside the game folder
state = {"t": now, "sleeps": 0}
r = X.pick(game, exe32, since=since, wait=60, public=pub, sleep=idle_sleep, clock=lambda: state["t"])
check("15 no log within the wait: attila64 (inside the game folder) -> game folder; 32-bit game without a log: no waiting, game folder",
      ok21 and same(r, game) and state["sleeps"] == 0, (r, state))
check("16 call without since: attila64 -> game folder (ATT64 fix), 32-bit -> game folder; switch off gives the game folder",
      same(X.pick(game, exe64), game) and same(X.pick(game, exe32), game) and same(X.pick(game, exe64, on=False, since=since), game))
if old_env is None:
    os.environ.pop("APPDATA", None)
else:
    os.environ["APPDATA"] = old_env

# 24-28 the active mod list
P._used_mods64 = lambda: Fake.USED_MODS64   # the second-build list is set (Attila); Rome II is checked below without it
g2 = os.path.join(tmp, "game2")
p32, p64 = os.path.join(g2, "used_mods.txt"), os.path.join(g2, "attila64", "mod_list.txt")
none_p = same(P.used_mods_path(g2), p32)
put(p32, 'mod "old32.pack";\n', mtime=now - 100)
check("17 used_mods_path: no list at all or only used_mods.txt -> the plain used_mods.txt path",
      none_p and same(P.used_mods_path(g2), p32))
put(p64, 'add_working_directory "C:/w";\nmod "new64.pack";\n', mtime=now)
check("18 the second-build list is newer: it wins, and unitset reads it", same(P.used_mods_path(g2), p64)
      and US.read_used_mods(g2) == ["new64.pack"], US.read_used_mods(g2))
os.utime(p32, (now + 50, now + 50))
newer32 = same(P.used_mods_path(g2), p32) and US.read_used_mods(g2) == ["old32.pack"]
os.remove(p32)
check("19 used_mods.txt newer again: it wins; only the second-build list exists: it", newer32 and same(P.used_mods_path(g2), p64))
P._used_mods64 = lambda: ""
os.utime(p32 if os.path.exists(p32) else p64, None)
put(p32, 'mod "old32.pack";\n', mtime=now - 100)
check("20 Rome II (no second-build list): used_mods.txt always, even when another list is newer",
      same(P.used_mods_path(g2), p32) and US.read_used_mods(g2) == ["old32.pack"])
P._used_mods64 = real_um64

# 30-32 uninstaller
seen_args = []


def fake_run(argv, **kw):
    seen_args.append(argv[2])
    name = argv[2].split(" ", 2)[2]
    class R:
        stdout = ('"%s","1234","Console","1","1 K"\n' % name) if name.lower() == fake_run.alive.lower() else "INFO: none\n"
    return R


fake_run.alive = "nothing.exe"
no_proc = U.game_running(run=fake_run) is False
fake_run.alive = U.GAME_EXE
exe_ok = U.game_running(run=fake_run) is True
if len(U.GAME_EXES) > 1:
    fake_run.alive = "attila64.exe"
    b64 = U.game_running(run=fake_run) is True and U.GAME_EXES[1] == "attila64.exe"
else:
    b64 = U.GAME_EXES == (U.GAME_EXE,)   # Rome II: only Rome2.exe is watched
check("21 uninstaller game_running: no process -> False, the game exe -> True, the second build counts too (Attila)",
      no_proc and exe_ok and b64)
g3 = os.path.join(tmp, "game3")
put(os.path.join(g3, "attila64", "attila64.exe"))
put(os.path.join(g3, "attila64", "twai_log.txt"))
put(os.path.join(g3, "attila64", "mod_list.txt"))
put(os.path.join(g3, "twai_log.txt"))
root3 = os.path.join(tmp, "TWAI_x")
os.makedirs(os.path.join(root3, "twai_mod"))
items, notes = U.collect(root3, g3, None, None)
check("22 uninstaller never lists anything in the attila64 folder (only twai_log.txt of the game folder)",
      not any(U.inside(p, os.path.join(g3, "attila64")) for p, _ in items) and any(p.endswith("twai_log.txt") for p, _ in items), items)

# 34-37 the starter
ps1 = os.path.join(START, "twai_start3.ps1")
env = dict(os.environ, TWAI_PS1=ps1)
try:
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($env:TWAI_PS1,[ref]$t,[ref]$e);"
                        " 'errors: ' + @($e).Count"], capture_output=True, text=True, timeout=120, env=env)
    out = (r.stdout or "").strip()
except (OSError, subprocess.SubprocessError):
    out = "no powershell"
if out == "no powershell":
    print("SKIP  23 PowerShell syntax parse (no powershell here)")
else:
    check("23 starter: PowerShell syntax parse, no errors", out.endswith("errors: 0"), out)
with open(ps1, encoding="utf-8", errors="replace") as f:
    st = f.read()
bat = os.path.join(os.path.dirname(os.path.dirname(CODE)), "2 Start TWAI.bat")
bat_ok = os.path.isfile(bat) and "%*" in open(bat, encoding="utf-8", errors="replace").read()
check("24 starter: waits for either process and watches the found one; uses an installed build without a question (asks only with --ask); launches the exe with its folder; picks with --since; "
      "the .bat passes --ask on",
      "Get-Process -Name $procNames" in st and "Get-Process -Name $procFound" in st
      and '$ch -eq "ask" -and -not $ask64' in st and "Second game build found. Start it? [Y/n]" in st and "twai_att64.py" in st and "-WorkingDirectory" in st
      and "--since $t0 --wait $wait" in st and bat_ok)

# ATT64 fix (orchestrator review 18.12.): a second-build boot slower than the wait must still give the game folder when the
# game program lies inside it (attila64), and the exchange folder for a program outside it (second Rome 2 build sepdir)
_g = tempfile.mkdtemp(); _x = tempfile.mkdtemp(); os.makedirs(os.path.join(_g, "attila64"))
check("25 slow boot: attila64 inside the game folder falls back to the game folder; a sepdir exe to the exchange folder",
      X.pick(_g, os.path.join(_g, "attila64", "attila64.exe"), xdir=_x, on=True, since=time.time() + 3600, wait=0) == _g
      and X.pick(_g, os.path.join(_x, "sepdir", "Rome2.exe"), xdir=_x, on=True, since=time.time() + 3600, wait=0) == _x
      and X.inside_game(os.path.join(_g, "attila64", "attila64.exe"), _g) and not X.inside_game("", _g))

print("\nRESULT: %d fail" % len(fails))
sys.exit(len(fails))
