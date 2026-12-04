"""twai_xdir.py - XDIR1: a movable exchange folder.

The exchange folder can be given in twai_dir.txt. The starter writes <game>\\twai_dir.txt with the exchange folder
(twai_paths.exchange_dir(), under %APPDATA%) before the game starts. The Lua code takes the first folder where
twai_log.txt opens for append: the game folder, else the folder in twai_dir.txt, else C:/Users/Public/. Once the game runs, the
starter asks this module which folder the Python programs get as --dir: the exchange folder when the game process does
not run from the game folder, else the game folder. Game files (used_mods.txt, data packs) are still read
from the game folder (twai_paths.game_root).

The pointer command also copies the switch files (twai_*_off.txt and the like) into the exchange folder.
Switch XDIR1_ON (default on). Off: no twai_dir.txt is written (an old one is removed) and --dir is always the game folder.
Start: python twai_xdir.py pointer --game <game folder>   prints the exchange folder ("" when off or not possible)
       python twai_xdir.py pick --game <game folder> --exe <path of the running game program>   prints the --dir folder
"""
import argparse
import os
import re
import shutil
import sys

import twai_paths as P

XDIR1_ON = True   # XDIR1 switch: movable exchange folder (from twai_dir.txt)
POINTER = "twai_dir.txt"


def _norm(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def lua_path(folder):
    """Folder as the Lua code reads it: forward slashes and a trailing slash."""
    s = folder.replace("\\", "/")
    return s if s.endswith("/") else s + "/"


def write_pointer(game, xdir=None, on=None):
    """Writes <game>\\twai_dir.txt and creates the exchange folder. Returns the exchange folder, or None (switch off,
    no APPDATA, or a folder or file that cannot be written). Off: an old pointer file is removed."""
    on = XDIR1_ON if on is None else on
    ptr = os.path.join(game, POINTER)
    if not on:
        try:
            os.remove(ptr)
        except OSError:
            pass
        return None
    xdir = xdir or P.exchange_dir()
    if not xdir:
        return None
    try:
        os.makedirs(xdir, exist_ok=True)
        with open(ptr, "w", encoding="mbcs" if os.name == "nt" else "utf-8", newline="\n") as f:   # Lua opens ANSI paths
            f.write(lua_path(xdir) + "\n")
    except (OSError, UnicodeEncodeError):
        return None
    return xdir


MARKER_RE = re.compile(r"^twai_[a-z0-9_]+_(off|aus|on|an|bad)\.txt$|^twai_(noextra|record)\.txt$", re.I)


def sync_markers(game, xdir):
    """XDIR1 fix 04.12.: the switch files of the game folder (twai_*_off/_aus/_on/_an/_bad.txt, twai_noextra.txt,
    twai_record.txt) are copied into the exchange folder; a switch file there that the game folder no longer has is
    removed (a _bad file stays: the crash guard of the Lua there wrote it). Returns (copied, removed)."""
    if not xdir or not os.path.isdir(xdir) or _norm(xdir) == _norm(game):
        return 0, 0
    try:
        have = {n for n in os.listdir(game) if MARKER_RE.match(n) and os.path.isfile(os.path.join(game, n))}
        there = {n for n in os.listdir(xdir) if MARKER_RE.match(n)}
    except OSError:
        return 0, 0
    copied = removed = 0
    for n in sorted(have):
        try:
            shutil.copyfile(os.path.join(game, n), os.path.join(xdir, n))
            copied += 1
        except OSError:
            pass
    for n in sorted(there - have):
        if n.lower().endswith("_bad.txt"):
            continue
        try:
            os.remove(os.path.join(xdir, n))
            removed += 1
        except OSError:
            pass
    return copied, removed


def read_pointer(game):
    """Folder named in <game>\\twai_dir.txt, None without the file."""
    try:
        with open(os.path.join(game, POINTER), "r", encoding="utf-8", errors="replace") as f:
            line = f.readline().strip()
    except OSError:
        return None
    return line or None


def runs_elsewhere(exe, game):
    """True when the running game program is not the Rome2.exe of the game folder (then the exchange folder is used)."""
    if not exe or not game:
        return False
    return _norm(os.path.dirname(exe)) != _norm(game)


def pick(game, exe, xdir=None, on=None):
    """Folder the Python programs get as --dir: the exchange folder when the game program runs elsewhere, else the game folder."""
    on = XDIR1_ON if on is None else on
    if not on or not runs_elsewhere(exe, game):
        return game
    xdir = xdir or P.exchange_dir()
    if not xdir or not os.path.isdir(xdir):
        return game
    return xdir


def main(argv=None):
    ap = argparse.ArgumentParser(description="XDIR1: exchange folder when the game program runs elsewhere")
    ap.add_argument("cmd", choices=("pointer", "pick"))
    ap.add_argument("--game", required=True)
    ap.add_argument("--exe", default="")
    a = ap.parse_args(argv)
    if a.cmd == "pointer":
        x = write_pointer(a.game)
        if x:
            sync_markers(a.game, x)   # XDIR1 fix: the switch files of the game folder count there too
        print(x or "")
    else:
        print(pick(a.game, a.exe))
    return 0


if __name__ == "__main__":
    sys.exit(main())
