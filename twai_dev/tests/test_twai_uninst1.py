"""test_twai_uninst1.py - UNINST1: the uninstall button "3 Uninstall TWAI.bat" and twai_mod\\start\\twai_uninstall.py.
Temp folders only: a fake TWAI folder, a fake game folder, a fake desktop and a fake Public folder. The mover, the
question, the process check and the link reader are injected; the fake mover moves into a temp bin folder and refuses
any path outside the temp folder. Never touches the real game folder, desktop, Public folder or recycle bin.
Start: python twai_dev\\tests\\test_twai_uninst1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import io
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(_twaipath.TESTS))
sys.path.insert(0, os.path.join(ROOT, "twai_mod", "start"))
import twai_release as R      # noqa: E402
import twai_uninstall as U    # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def put(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class World:
    """One fresh fake PC under tmp: TWAI folder, game folder, desktop, Public folder, a bin for the mover."""

    def __init__(self, tmp, name):
        self.base = os.path.join(tmp, name)
        self.root = os.path.join(self.base, "docs", "TWAI_Rome2")
        self.game = os.path.join(self.base, "game")
        self.desk = os.path.join(self.base, "desk")
        self.pub = os.path.join(self.base, "pub")
        self.bin = os.path.join(self.base, "bin")
        self.home = os.path.join(self.base, "home")
        for d in (self.desk, self.pub, self.bin, self.home):
            os.makedirs(d)
        put(os.path.join(self.root, "twai_mod", "code", "twai_paths.py"), "# fake\n")
        put(os.path.join(self.root, "2 Start TWAI.bat"), "@echo off\n")
        put(os.path.join(self.game, "Rome2.exe"))
        put(os.path.join(self.game, "data", U.PACK))
        put(os.path.join(self.game, "data", U.PNG))
        put(os.path.join(self.game, "data", "data.pack"))                 # a game file: stays
        put(os.path.join(self.game, "twai_state.txt"))
        put(os.path.join(self.game, "TWAI_General_Log.TXT"))               # upper case prefix
        put(os.path.join(self.game, "empire.retail.dll"))                  # a game file: stays
        put(os.path.join(self.game, "twai_maps", "m.png"))                 # old data layout folder
        put(os.path.join(self.game, "twai_other", "keep.txt"))             # a folder that is not listed: stays
        put(os.path.join(self.game, "twai", "TWAI_Rome2", "twai_mod", "x.txt"))   # another TWAI copy: stays
        put(os.path.join(self.pub, "twai_log.txt"))
        put(os.path.join(self.pub, "other.txt"))                           # not ours: stays
        put(os.path.join(self.desk, U.LG.LINK_NAME))
        self.moved, self.cwds = [], []
        self.link = os.path.join(self.root, "2 Start TWAI.bat")
        self.ran = []

    def mover(self, fail=()):
        def mv(p):
            if not U.inside(p, self.base):
                raise RuntimeError("test mover refused a path outside the temp folder: %s" % p)
            self.cwds.append(os.getcwd())
            if os.path.basename(p) in fail:
                return 5
            self.moved.append(p)
            shutil.move(p, os.path.join(self.bin, "%02d_%s" % (len(self.moved), os.path.basename(p))))
            return 0
        return mv

    def run(self, argv=(), answer="j", running=False, fail=(), game="same", on=True, link="same"):
        out, asked = [], []

        def ask(q):
            asked.append(q)
            return answer

        def proc():
            self.ran.append(1)
            return running
        rc = U.main(list(argv), root=self.root, game=self.game if game == "same" else game, desktop=self.desk,
                    public=self.pub, home=self.home, ask=ask, running=proc,
                    read_link=lambda lnk: self.link if link == "same" else link, mover=self.mover(fail),
                    say=out.append, on=on)
        return rc, "\n".join(out), asked


def keys(items):
    return {os.path.normcase(p) for p, _ in items}


cwd0 = os.getcwd()
with tempfile.TemporaryDirectory(prefix="twai_uninst1_test_") as tmp:
    try:
        w = World(tmp, "a")
        items, notes = U.collect(w.root, w.game, w.desk, w.pub, lambda lnk: w.link)
        want = [os.path.join(w.game, "data", U.PACK), os.path.join(w.game, "data", U.PNG),
                os.path.join(w.game, "twai_state.txt"), os.path.join(w.game, "TWAI_General_Log.TXT"),
                os.path.join(w.game, "twai_maps"), os.path.join(w.pub, "twai_log.txt"),
                os.path.join(w.desk, U.LG.LINK_NAME), w.root]
        check("list holds exactly the TWAI items (twai_ prefix case-insensitive), the TWAI folder last",
              keys(items) == {os.path.normcase(p) for p in want} and items[-1][0] == os.path.normpath(w.root),
              sorted(keys(items) ^ {os.path.normcase(p) for p in want}))
        k = keys(items)
        check("game files, data.pack, other Public files and the twai_other folder stay off the list",
              not any(os.path.normcase(os.path.join(*q)) in k for q in ((w.game, "empire.retail.dll"),
                      (w.game, "data", "data.pack"), (w.pub, "other.txt"), (w.game, "twai_other"))))
        check("a TWAI copy inside the game folder is no game item, a note says it stays",
              os.path.normcase(os.path.join(w.game, "twai")) not in k and any("TWAI copy" in n for n in notes), notes)
        w = World(tmp, "foreign")
        put(os.path.join(w.root, "Other Game.exe"))
        items, notes = U.collect(w.root, w.game, w.desk, w.pub, lambda lnk: w.link)
        check("a TWAI folder with a foreign file stays, the note names the file, the other TWAI items are listed",
              os.path.normcase(w.root) not in keys(items) and len(items) == 7
              and any("Other Game.exe" in n and "by hand" in n for n in notes), notes)

        # refusals touch nothing
        w = World(tmp, "dev1")
        put(os.path.join(w.root, "CLAUDE.md"))
        rc, out, asked = w.run(["--list"])
        check("dev copy with CLAUDE.md: refused (1), nothing moved, not even listed",
              rc == 1 and not w.moved and os.path.isdir(w.root) and "REFUSED" in out and "1." not in out, (rc, out))
        w = World(tmp, "dev2")
        put(os.path.join(w.root, "twai_dev", "docs", "STAND.md"))
        rc, out, asked = w.run()
        check("dev copy with twai_dev\\docs\\STAND.md: refused (1), no question, nothing moved",
              rc == 1 and not w.moved and not asked and os.path.isfile(os.path.join(w.game, "twai_state.txt")))
        w = World(tmp, "san")
        os.remove(os.path.join(w.root, "twai_mod", "code", "twai_paths.py"))
        rc, out, asked = w.run()
        check("sanity guard: no twai_paths.py = refused, nothing moved", rc == 1 and not w.moved and not asked, out)
        check("sanity guard: drive root, home, desktop and game folder are refused",
              "drive root" in U.sanity("C:\\") and "user folder" in U.sanity(w.home, home=w.home)
              and "holds the desktop" in U.sanity(w.desk, desktop=w.desk, home=w.home)
              and "game folder" in U.sanity(w.game, game=w.game, home=w.home)
              and "holds the desktop" in U.sanity(os.path.dirname(w.desk), desktop=w.desk, home=os.path.join(tmp, "h")))
        w = World(tmp, "run")
        rc, out, asked = w.run(running=True)
        check("Rome 2 running: refused (1), no question, nothing moved, 'close Rome 2 first'",
              rc == 1 and not w.moved and not asked and "Close Rome 2 first" in out, (rc, out))

        # the question
        w = World(tmp, "no")
        rc, out, asked = w.run(answer="n")
        check("answer n: returns 0, nothing moved, everything still there; the question is English (y/n) (owner 09.12.: English only)",
              rc == 0 and asked and not w.moved and os.path.isdir(w.root) and os.path.isfile(os.path.join(w.game, "data", U.PACK))
              and "(j/n)" not in asked[0] and "(y/n)" in asked[0], asked)
        w = World(tmp, "yes")
        os.makedirs(os.path.join(w.root, ".git", "objects"))
        put(os.path.join(w.root, ".git", "objects", "ab"))
        for name in ("README.md", "LICENSE", ".gitignore", "desktop.ini", "3 Uninstall TWAI.bat", "TWAI_Rome2_v1.zip",
                     os.path.join("docs", "public", "faq.md")):
            put(os.path.join(w.root, name))
        rc, out, asked = w.run(answer="ja")
        check("answer ja: returns 0, all eight items moved, the TWAI folder last",
              rc == 0 and len(w.moved) == 8 and w.moved[-1] == os.path.normpath(w.root) and not os.path.exists(w.root), (rc, w.moved))
        check("known root names, .git and TWAI_Rome2_v1.zip: no refusal, the folder is listed and goes with them",
              os.path.isfile(os.path.join(w.bin, "08_TWAI_Rome2", ".git", "objects", "ab"))
              and os.path.isfile(os.path.join(w.bin, "08_TWAI_Rome2", "TWAI_Rome2_v1.zip")))
        check("game files stay after the move",
              os.path.isfile(os.path.join(w.game, "empire.retail.dll")) and os.path.isfile(os.path.join(w.game, "data", "data.pack"))
              and os.path.isfile(os.path.join(w.pub, "other.txt")) and os.path.isdir(os.path.join(w.game, "twai_other")))
        check("the console left the TWAI folder before it moved", not U.inside(w.cwds[-1], w.root), w.cwds[-1:])
        os.chdir(cwd0)

        w = World(tmp, "fail")
        rc, out, asked = w.run(fail=("twai_state.txt", "TWAI_Rome2"))
        check("failed items are reported, the rest moves, returns 2",
              rc == 2 and len(w.moved) == 6 and "FAILED" in out and os.path.isfile(os.path.join(w.game, "twai_state.txt")), (rc, w.moved))
        check("a failed TWAI folder gives the hint to close the TWAI and Explorer windows",
              "Close the TWAI windows" in out and os.path.isdir(w.root), out)
        os.chdir(cwd0)

        w = World(tmp, "link")
        rc, out, asked = w.run(link=r"D:\Elsewhere\TWAI_Rome2_old\2 Start TWAI.bat")
        check("a desktop link to another folder stays and is named",
              rc == 0 and os.path.isfile(os.path.join(w.desk, U.LG.LINK_NAME)) and "another folder" in out, out)
        os.chdir(cwd0)
        w = World(tmp, "link2")
        items, notes = U.collect(w.root, w.game, w.desk, w.pub, lambda lnk: None)
        check("an unreadable desktop link stays", os.path.normcase(os.path.join(w.desk, U.LG.LINK_NAME)) not in keys(items)
              and any("unreadable" in n for n in notes), notes)

        w = World(tmp, "nogame")
        items, notes = U.collect(w.root, None, w.desk, w.pub, lambda lnk: w.link)
        check("no game folder: the Public twai_ file, the desktop icon and the TWAI folder, with the manual game steps",
              [os.path.basename(p) for p, _ in items] == ["twai_log.txt", U.LG.LINK_NAME, "TWAI_Rome2"]
              and any("Delete by hand" in n and U.PACK in n for n in notes), (items, notes))

        w = World(tmp, "off")
        rc1, out1, asked1 = w.run(on=False)
        rc2, out2, asked2 = w.run(["--list"])
        check("switch off and --list: list printed, no question, no process check, nothing moved, returns 0",
              rc1 == rc2 == 0 and not asked1 and not asked2 and not w.moved and not w.ran and "UNINST1_ON" in out1
              and w.root in out2, (rc1, rc2))
    finally:
        os.chdir(cwd0)

# the button, the release list, privacy
bat_path = os.path.join(ROOT, "3 Uninstall TWAI.bat")
with open(bat_path, "rb") as f:
    raw = f.read()
lines = raw.decode("ascii", "replace").split("\r\n")
i_cd = next((i for i, ln in enumerate(lines) if ln.strip().lower() == 'cd /d "%temp%"'), -1)
i_py = next((i for i, ln in enumerate(lines) if "twai_uninstall.py" in ln and not ln.startswith("rem")), -1)
check("the .bat exists, is CRLF, keeps %~dp0 and changes to %TEMP% before Python",
      raw.count(b"\n") == raw.count(b"\r\n") > 0 and 'set "TWAIROOT=%~dp0"' in lines and 0 <= i_cd < i_py, (i_cd, i_py))
check("Python, pause and the batch end on one line, Python lookup as button 1, manual steps without Python",
      i_py >= 0 and "%TWAIPY%" in lines[i_py] and "& pause &" in lines[i_py] and "(goto) 2>nul" in lines[i_py]
      and "call :findpy" in lines and 'py -3 -c' in raw.decode("ascii")
      and "TWAI entfernen" not in raw.decode("ascii") and "Removing TWAI" in raw.decode("ascii"), lines[i_py] if i_py >= 0 else "")
shipped = R.PLAYER_ROOT + R.PUBLIC_EXTRA_ROOT + [d.split("/")[0] for d in R.PUBLIC_DIRS]
check("PLAYER_ROOT ships the button; every shipped root name is known to the uninstaller (no root file blocks it)",
      "3 Uninstall TWAI.bat" in R.PLAYER_ROOT and not U.foreign_names(shipped), U.foreign_names(shipped))
with open(os.path.join(ROOT, ".gitattributes"), encoding="utf-8") as f:
    attrs = f.read().splitlines()
check(".gitattributes keeps CRLF for .bat and .cmd in every clone", "*.bat text eol=crlf" in attrs and "*.cmd text eol=crlf" in attrs)

toks = R.private_tokens()
mine = [".gitattributes", "3 Uninstall TWAI.bat", "twai_mod/start/twai_uninstall.py", "twai_dev/tests/test_twai_uninst1.py",
        "twai_dev/tests/test_twai_rel1.py", "twai_dev/tools/twai_release.py", "ANLEITUNG.md", "GUIDE.md", "README.md",
        "README_de.md", "twai_dev/docs/nachtraege/Nachtrag_UNINST1.md"]
hits = []
for rel in mine:
    p = os.path.join(ROOT, *rel.split("/"))
    if os.path.isfile(p):
        with io.open(p, encoding="utf-8", errors="replace") as f:
            hits += R.scan_text(rel, f.read(), toks)
    else:
        hits.append((rel, "missing", ""))
check("privacy scan: 0 hits in the new and changed tracked files", not hits, hits[:5])

if fails:
    print("RESULT uninst1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT uninst1: OK (0 errors)")
