"""twai_uninstall.py - UNINST1 (owner 03.12.2026): removes TWAI again, behind the third button "3 Uninstall TWAI.bat".

What goes (only what exists, everything to the Windows recycle bin, never a hard delete):
1. <game>\\data\\TWAI_Claude_Rome2.pack and <game>\\data\\TWAI_Claude_Rome2.png (installer, PNG1).
2. Files directly in the game folder whose names start with twai_ (exchange files and logs of the Lua bridge and Python).
3. Folders directly in the game folder named twai, twai_karten, twai_maps or twai_packdump (old data layout), never the
   TWAI folder itself and never a folder that holds twai_mod (another TWAI copy).
4. Files directly in the Public folder whose names start with twai_ (twai_boot.lua fallback when the game folder is not
   writable), also when no game folder is found.
5. The desktop icon TWAI.lnk, only when it points into this TWAI folder (IN3).
6. The TWAI folder itself, last (a .git folder of a clone goes with it). Only when it holds nothing but TWAI names
   (KNOWN_ROOT, names starting with twai): a folder with foreign content stays, a note says what to delete by hand.
What stays: Python, Claude Code, the Steam Workshop subscription, saves and all game files.
Refuses and touches nothing: an odd folder (sanity guard), the development copy (CLAUDE.md or twai_dev\\docs\\STAND.md,
these files never ship) and a running Rome 2. Switch UNINST1_ON (off: prints the list, moves nothing).
Start: double click "3 Uninstall TWAI.bat", or python twai_mod\\start\\twai_uninstall.py [--list]
Exit code: 0 done, nothing to do, answered no or --list; 1 refused; 2 at least one item failed.
"""
import sys

sys.dont_write_bytecode = True   # leave no __pycache__ behind in a folder that is about to go

import ctypes     # noqa: E402
import os         # noqa: E402
import stat       # noqa: E402
import subprocess  # noqa: E402

UNINST1_ON = True
HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
ROOT = os.path.dirname(MOD)
CODE = os.path.join(MOD, "code")
if CODE not in sys.path:
    sys.path.insert(0, CODE)

import twai_paths as P            # noqa: E402  (game folder: TWAI_GAME, config.json, Steam auto-detect)
import twai_install_logo as LG    # noqa: E402  (desktop_dir, LINK_NAME)

PACK = "TWAI_Claude_Rome2.pack"
PNG = "TWAI_Claude_Rome2.png"
PREFIX = "twai_"
GAME_DIRS = ("twai", "twai_karten", "twai_maps", "twai_packdump")
DEV_MARKERS = ("CLAUDE.md", os.path.join("twai_dev", "docs", "STAND.md"))
SANITY_FILE = os.path.join("twai_mod", "code", "twai_paths.py")
GAME_EXE = "Rome2.exe"   # the game process
YES = ("j", "ja", "y", "yes")
# top-level names of a TWAI folder (ZIP or git clone), lower case; also every name starting with "twai" (pack, picture,
# a release zip). Hard-coded: a player PC may not have twai_release.py. Any other name keeps the folder (foreign content).
KNOWN_ROOT = {"twai_mod", "twai_dev", "docs", ".git", ".github", ".gitignore", ".gitattributes", ".claude", "desktop.ini",
              "thumbs.db", "1 install twai.bat", "2 start twai.bat", "3 uninstall twai.bat", "anleitung.md", "guide.md",
              "readme.md", "readme_de.md", "notice.md", "license", "license.md", "license.txt",
              "_update_backup"}   # UPD1: backups of files an update replaced
UNSET = object()

# SHFileOperationW
FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400
FOF_WANTNUKEWARNING = 0x4000   # Windows asks before anything would be deleted for good
FLAGS = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT | FOF_WANTNUKEWARNING
# the link target comes back as UTF-8; the link path goes in as an environment variable, so no quoting is needed
PS_TARGET = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
             "(New-Object -ComObject WScript.Shell).CreateShortcut($env:TWAI_LNK).TargetPath")


def _key(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def inside(path, folder):
    """True when path is folder or lies below it (case-insensitive, no 'TWAI_Rome2_old' match for 'TWAI_Rome2')."""
    a, b = _key(path), _key(folder)
    try:
        return os.path.commonpath([a, b]) == b
    except ValueError:   # different drives
        return False


def public_dir():
    return os.environ.get("PUBLIC") or r"C:\Users\Public"


def exchange_dir():
    """XDIR1: exchange folder from twai_dir.txt (same path as twai_paths.exchange_dir), None without APPDATA."""
    a = os.environ.get("APPDATA")
    return os.path.join(a, "The Creative Assembly", "Rome2", "twai") if a else None


def sanity(root, game=None, home=None, desktop=None):
    """None when root looks like a TWAI folder that may go, else the reason (German / English)."""
    r = _key(root)
    if os.path.dirname(r) == r:
        return "Das ist ein Laufwerk / This is a drive root"
    home = home if home is not None else os.path.expanduser("~")
    for what, p in (("Benutzerordner / user folder", home), ("Desktop / desktop", desktop), ("Spielordner / game folder", game)):
        if p and inside(p, root):
            return "Der Ordner ist oder enthaelt den %s / The folder is or holds the %s" % tuple(what.split(" / "))
    if not os.path.isfile(os.path.join(root, SANITY_FILE)):
        return "Kein TWAI-Ordner (twai_mod\\code\\twai_paths.py fehlt) / Not a TWAI folder (twai_mod\\code\\twai_paths.py is missing)"
    return None


def dev_copy(root):
    """The marker file when root is the development copy (files that never ship), else None."""
    for m in DEV_MARKERS:
        if os.path.isfile(os.path.join(root, m)):
            return m
    return None


def game_running(run=subprocess.run):
    """True while a Rome2.exe process runs. The 'no tasks' text is localized, so only the image name counts."""
    try:
        r = run(["tasklist", "/FI", "IMAGENAME eq %s" % GAME_EXE, "/FO", "CSV", "/NH"], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    out = r.stdout if isinstance(r.stdout, str) else (r.stdout or b"").decode("utf-8", "replace")
    return ('"%s"' % GAME_EXE.lower()) in out.lower()


def link_target(lnk, run=subprocess.run):
    """Target path of a Windows shortcut, None when it cannot be read."""
    env = dict(os.environ, TWAI_LNK=lnk)
    try:
        r = run(["powershell", "-NoProfile", "-Command", PS_TARGET], env=env, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if getattr(r, "returncode", 1) != 0:
        return None
    out = r.stdout if isinstance(r.stdout, str) else (r.stdout or b"").decode("utf-8", "replace")
    out = out.lstrip("\ufeff").strip()
    return out or None


def find_game():
    """The game folder or None (TWAI_GAME is taken as given by twai_paths, so it is checked here)."""
    g = P.game_dir()
    return g if g and os.path.isdir(g) and P.is_game_dir(g) else None


def holds_twai(folder):
    """True when folder holds twai_mod itself or in a direct subfolder (another TWAI copy, e.g. twai\\TWAI_Rome2)."""
    if os.path.isdir(os.path.join(folder, "twai_mod")):
        return True
    try:
        subs = [e.path for e in os.scandir(folder) if e.is_dir(follow_symlinks=False)]
    except OSError:
        return True   # unreadable: keep it
    return any(os.path.isdir(os.path.join(s, "twai_mod")) for s in subs)


def foreign_names(names):
    """The names TWAI never puts at the top of its folder (sorted)."""
    return sorted(n for n in names if n.lower() not in KNOWN_ROOT and not n.lower().startswith("twai"))


def foreign_entries(root):
    """Top-level entries of root that are not TWAI's. Any such entry keeps the whole folder."""
    try:
        return foreign_names(os.listdir(root))
    except OSError:
        return ["?"]


def collect(root, game, desktop, public, read_link=link_target, xdir=None):
    """([(path, what)], [notes]): only what exists, the TWAI folder last, no path twice."""
    items, notes, seen = [], [], set()

    def add(p, what):
        k = _key(p)
        if k not in seen:
            seen.add(k)
            items.append((os.path.normpath(os.path.abspath(p)), what))

    if game:
        for name in (PACK, PNG):
            p = os.path.join(game, "data", name)
            if os.path.isfile(p):
                add(p, "Spiel data / game data")
        try:
            names = sorted(os.listdir(game))
        except OSError:
            names = []
        for name in names:
            p = os.path.join(game, name)
            if os.path.isfile(p) and name.lower().startswith(PREFIX):
                add(p, "Spielordner / game folder")
            elif os.path.isdir(p) and name.lower() in GAME_DIRS:
                if inside(root, p) or holds_twai(p):
                    notes.append("Bleibt (eine TWAI-Kopie) / Stays (a TWAI copy): %s" % p)
                else:
                    add(p, "Spielordner / game folder")
    else:
        notes.append("Spielordner nicht gefunden. Loesche von Hand: im Ordner data des Spiels TWAI_Claude_Rome2.pack und "
                     "TWAI_Claude_Rome2.png, im Spielordner die Dateien twai_* / Game folder not found. Delete by hand: "
                     "TWAI_Claude_Rome2.pack and TWAI_Claude_Rome2.png in the game's data folder, the twai_* files in "
                     "the game folder.")
    if public and os.path.isdir(public):   # twai_boot.lua fallback: independent of the game folder
        for name in sorted(os.listdir(public)):
            p = os.path.join(public, name)
            if os.path.isfile(p) and name.lower().startswith(PREFIX):
                add(p, "Oeffentlich / Public")
    if xdir and os.path.isdir(xdir):   # XDIR1: exchange folder from twai_dir.txt (TWAI made it, only TWAI files)
        add(xdir, "Austauschordner / exchange folder")
    lnk = os.path.join(desktop, LG.LINK_NAME) if desktop else None
    if lnk and os.path.isfile(lnk):
        target = read_link(lnk)
        if target and inside(target, root):
            add(lnk, "Desktop-Symbol / desktop icon")
        elif target:
            notes.append("Bleibt (zeigt auf einen anderen Ordner) / Stays (points to another folder): %s" % lnk)
        else:
            notes.append("Bleibt (Ziel nicht lesbar) / Stays (target unreadable): %s" % lnk)
    foreign = foreign_entries(root)
    if foreign:
        notes.append("Bleibt: der TWAI-Ordner %s enthaelt auch Fremdes (%s). Loesche die TWAI-Dateien darin von Hand. / "
                     "Stays: the TWAI folder %s also holds other things (%s). Delete the TWAI files in it by hand."
                     % (root, ", ".join(foreign[:5]), root, ", ".join(foreign[:5])))
    else:
        add(root, "TWAI-Ordner / TWAI folder")
    return items, notes


# ---------------------------------------------------------------------------------------------------------------
# recycle bin
def _shfo_struct():
    from ctypes import wintypes
    ns = {"_fields_": [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p),
                       ("pTo", ctypes.c_void_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                       ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_void_p)]}
    if ctypes.sizeof(ctypes.c_void_p) == 4:   # the 32-bit shell header packs this struct to 1 byte
        ns = {"_pack_": 1, "_layout_": "ms", **ns}
    return type("SHFILEOPSTRUCTW", (ctypes.Structure,), ns)


def recycle(path):
    """Moves one file or folder to the recycle bin. 0 = gone, else an error code (aborted = 0x4C7)."""
    if sys.platform != "win32":
        return 1
    full = os.path.normpath(os.path.abspath(path))
    buf = ctypes.create_unicode_buffer(full + "\0")   # the buffer adds the second NUL: a double NUL terminated list
    S = _shfo_struct()
    op = S()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.addressof(buf)
    op.pTo = None
    op.fFlags = FLAGS
    fn = ctypes.windll.shell32.SHFileOperationW
    fn.argtypes = [ctypes.POINTER(S)]
    fn.restype = ctypes.c_int
    rc = fn(ctypes.byref(op))
    if rc == 0 and op.fAnyOperationsAborted:
        rc = 0x4C7   # ERROR_CANCELLED: a "no" on the delete-for-good warning
    if rc == 0 and os.path.lexists(full):
        rc = 0x20    # still there
    return rc


def clear_readonly(path):
    """Clears the read-only flag on path and everything below it (folder icon flag, git object files)."""
    todo = [path]
    if os.path.isdir(path) and not os.path.islink(path):
        for d, dirs, files in os.walk(path):
            todo += [os.path.join(d, n) for n in dirs + files]
    for p in todo:
        try:
            if not os.access(p, os.W_OK) or getattr(os.lstat(p), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_READONLY:
                os.chmod(p, stat.S_IREAD | stat.S_IWRITE)
        except (OSError, AttributeError):
            pass


# ---------------------------------------------------------------------------------------------------------------
def show(items, notes, say):
    say("\nTWAI entfernen / Remove TWAI\n")
    say("Das kommt in den Papierkorb / This goes to the recycle bin:")
    for i, (p, what) in enumerate(items, 1):
        say("  %2d. %s   (%s)" % (i, p, what))
    for n in notes:
        say("  - " + n)
    say("\nDas bleibt / This stays: Python, Claude Code, Spielstaende / saves, alle Spieldateien / all game files.")
    say("Steam Workshop: hast du TWAI abonniert, kuendige das Abo dort, sonst behaelt Steam seine Kopie.")
    say("                If you subscribed to TWAI, unsubscribe in the Workshop, else Steam keeps its copy.")


def main(argv=None, root=ROOT, game=UNSET, desktop=UNSET, public=UNSET, home=None, ask=input, running=game_running,
         read_link=link_target, mover=recycle, say=print, on=None, xdir=UNSET):
    argv = sys.argv[1:] if argv is None else argv
    on = UNINST1_ON if on is None else on
    root = os.path.normpath(os.path.abspath(root))
    if xdir is UNSET:   # XDIR1: the real exchange folder only in a real run (tests pass their own game folder)
        xdir = exchange_dir() if game is UNSET else None
    game = find_game() if game is UNSET else game
    desktop = LG.desktop_dir() if desktop is UNSET else desktop
    public = public_dir() if public is UNSET else public
    why = sanity(root, game, home, desktop)
    if why:
        say("ABBRUCH / REFUSED: %s\n  %s" % (why, root))
        return 1
    marker = dev_copy(root)
    if marker:
        say("ABBRUCH / REFUSED: das ist die Entwicklungskopie (%s), hier wird nichts entfernt. / This is the development "
            "copy (%s), nothing is removed here." % (marker, marker))
        return 1
    listing = "--list" in argv or not on
    if not listing and running():
        say("ABBRUCH / REFUSED: Rome 2 laeuft. Schliesse Rome 2 zuerst. / Rome 2 is running. Close Rome 2 first.")
        return 1
    items, notes = collect(root, game, desktop, public, read_link, xdir)
    show(items, notes, say)
    if not items:
        say("\nNichts zu tun / Nothing to do.")
        return 0
    if listing:
        if not on:
            say("\nUNINST1_ON ist aus: nichts wurde verschoben / UNINST1_ON is off: nothing was moved.")
        return 0
    try:
        ans = ask("\nAlles in den Papierkorb verschieben? (j/n) / Move everything to the recycle bin? (y/n) ")
    except (EOFError, KeyboardInterrupt):
        ans = ""
    if (ans or "").strip().lower() not in YES:
        say("Nichts verschoben / Nothing moved.")
        return 0
    failed = []
    for p, what in items:
        if _key(p) == _key(root):
            os.chdir(os.path.dirname(root))   # the console must not hold the folder (sanity: root is no drive root)
        clear_readonly(p)
        try:
            rc = mover(p)
        except Exception as e:   # noqa: BLE001 (one failed item must not stop the rest)
            rc = repr(e)
        if rc == 0:
            say("  OK      %s" % p)
        else:
            failed.append(p)
            say("  FEHLER / FAILED (%s)  %s" % (hex(rc) if isinstance(rc, int) else rc, p))
            if _key(p) == _key(root):
                say("  Schliesse die TWAI-Fenster (Starter, Overlay) und Explorer-Fenster in diesem Ordner, dann noch einmal.\n"
                    "  Close the TWAI windows (starter, overlay) and Explorer windows inside this folder, then run again.")
    if failed:
        say("\n%d von %d nicht verschoben / %d of %d not moved." % (len(failed), len(items), len(failed), len(items)))
        return 2
    say("\nFertig. Alles liegt im Papierkorb. / Done. Everything is in the recycle bin.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
