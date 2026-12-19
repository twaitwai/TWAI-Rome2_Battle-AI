"""twai_att64.py - ATT64: TWAI with a second build of the game ("attila64", in <game>\\attila64).

Licence rule: that build is closed source under its own licence. TWAI only starts its exe, waits for its process and reads
plain text it writes (mod_list.txt, see twai_paths.used_mods_path). It never opens, copies or loads its code or packs, and
it never writes into its folder.

The starter (twai_start3.ps1) asks this module:
  names   --game G              the process names to wait for, one per line (the 32-bit one, and the second-build one when offered)
  choice  --game G [--ask]      none (no second build or switch off), ask (ask the player now), yes or no (remembered answer)
  remember --value yes|no       keeps the answer in twai_mod\\config.json ("use64")
  launch  --game G              exe and working folder of the second build, two lines (nothing when it is not there)
The answer is asked once. It is asked again with --ask, or after the second-build exe was gone (the remembered answer is dropped).
Everything comes from twai_game.py (GAME64_EXE, PROCESS64, ATT64_ON); without it (Rome II) the module offers nothing.
"""
import argparse
import json
import os
import sys

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)
import twai_paths as P   # noqa: E402

try:
    import twai_game as GM   # noqa: E402
except ImportError:          # Rome II has no twai_game.py
    GM = None

KEY = "use64"


def _gv(name, default):
    return getattr(GM, name, default) if GM is not None else default


def enabled():
    """True when this game has a second build entry and the switch ATT64_ON is on."""
    return bool(_gv("ATT64_ON", True)) and bool(_gv("GAME64_EXE", ""))


def exe64(game):
    """Path of the second-build exe in the game folder, None when the switch is off, the game has none or the file is missing."""
    if not enabled() or not game:
        return None
    p = os.path.join(game, _gv("GAME64_EXE", ""))
    return p if os.path.isfile(p) else None


def process_names():
    """Process names (without .exe) the starter waits for: the 32-bit one, plus the second-build one when it is offered."""
    names = [_gv("PROCESS", "Rome2")]
    if enabled() and _gv("PROCESS64", ""):
        names.append(_gv("PROCESS64", ""))
    return names


def launch_spec(game):
    """(exe, working folder) to start the second build directly, as its desktop shortcut does; None when not available."""
    exe = exe64(game)
    return (exe, os.path.dirname(exe)) if exe else None


def config_file():
    return P.config_path() or os.path.join(os.path.dirname(CODE_DIR), "config.json")


def _load(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path, d):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, indent=2)
        f.write("\n")


def remember(value, path=None):
    """Keeps the answer ("yes" or "no") in config.json next to the other keys. Returns True when written."""
    if value not in ("yes", "no"):
        return False
    path = path or config_file()
    d = _load(path)
    d[KEY] = value
    try:
        _save(path, d)
    except OSError:
        return False
    return True


def forget(path=None):
    path = path or config_file()
    d = _load(path)
    if KEY in d:
        del d[KEY]
        try:
            _save(path, d)
        except OSError:
            pass


def choice(game, ask=False, path=None):
    """none: nothing to offer. ask: ask the player (first time, or ask=True). yes / no: the remembered answer.
    A remembered answer is dropped when the second-build exe is gone, so the question comes back when it returns."""
    path = path or config_file()
    if not exe64(game):
        if enabled() and KEY in _load(path):
            forget(path)
        return "none"
    if ask:
        return "ask"
    v = _load(path).get(KEY)
    return v if v in ("yes", "no") else "ask"


def main(argv=None):
    ap = argparse.ArgumentParser(description="ATT64: start the second build of the game")
    ap.add_argument("cmd", choices=("names", "choice", "remember", "launch"))
    ap.add_argument("--game", default="")
    ap.add_argument("--ask", action="store_true")
    ap.add_argument("--value", default="")
    a = ap.parse_args(argv)
    if a.cmd == "names":
        print("\n".join(process_names()))
    elif a.cmd == "choice":
        print(choice(a.game, a.ask))
    elif a.cmd == "remember":
        print("ok" if remember(a.value) else "failed")
    else:
        s = launch_spec(a.game)
        if s:
            print(s[0])
            print(s[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
