"""twai_inst1.py - INST1 (owner 29.11.2026): one download for every player; without Claude TWAI plays level 1.

Used by "2 Start TWAI.bat" (twai_start3.ps1) and "1 Install TWAI.bat" (twai_install.py):
1. Claude check without a prompt (no tokens): "claude --version" and "claude auth status".
   States: 'missing' (no claude.exe), 'out' (installed, not logged in), 'in' (logged in), 'unknown' (old version
   without "claude auth": it is taken as ready, a failure in the battle falls back to the tactician alone).
2. Level choice: with Claude ready the player picks 1, 2 or 3 (default 3 as before); else level 1 at once with a
   message in German and English how to get levels 2 and 3 later.
3. Game folder: twai_paths.game_dir() (TWAI_GAME, config.json, Steam default libraries), then the Steam folder from the
   Windows registry and its libraries. The installer writes a found folder into config.json when the one there is wrong.
Command line (the state words go to stdout, every message to stderr, so PowerShell can catch the words):
   python twai_inst1.py claude   ->  missing | out | in | unknown
   python twai_inst1.py level    ->  "<easy|normal|hard> <claude|rules>" (asks the player when Claude is ready)
   python twai_inst1.py game     ->  the game folder, empty line when none is found
Switch INST1_ON: off = the old behaviour (menu always, Claude only checked by the path search).
"""
import json
import os
import sys

INST1_ON = True

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(os.path.dirname(HERE), "code")
# Internal level words (stdout of "level", general2 --level). Owner 04.12.: the player sees 1 standard, 2 advisor,
# 3 strategist in MENU and in twai_start3.ps1; the internal words stay so old scripts keep working.
LEVELS = {"1": "easy", "2": "normal", "3": "hard"}
DEFAULT_CHOICE = "3"
READY = ("in", "unknown")
STEAM_KEYS = (("HKEY_CURRENT_USER", r"Software\Valve\Steam", "SteamPath"),
              ("HKEY_LOCAL_MACHINE", r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
              ("HKEY_LOCAL_MACHINE", r"SOFTWARE\Valve\Steam", "InstallPath"))

MSG = {
    "missing": [
        "DE: Claude Code ist nicht installiert. TWAI spielt jetzt auf Stufe 1 (standard, nur Python, ohne Claude).",
        "    Stufe 2 und 3 brauchen Claude Code und ein bezahltes Claude-Abo (Pro oder Max). Dafuer spaeter",
        "    '1 Install TWAI.bat' doppelklicken: es installiert Claude Code und hilft beim Einloggen.",
        "EN: Claude Code is not installed. TWAI plays level 1 now (standard, Python only, without Claude).",
        "    Levels 2 and 3 need Claude Code and a paid Claude plan (Pro or Max). For them, double click",
        "    '1 Install TWAI.bat' later: it installs Claude Code and helps you log in."],
    "out": [
        "DE: Claude Code ist installiert, aber nicht eingeloggt. TWAI spielt jetzt auf Stufe 1 (nur Python).",
        "    Fuer Stufe 2 und 3: '1 Install TWAI.bat' doppelklicken (hilft beim Einloggen) oder 'claude auth login'.",
        "EN: Claude Code is installed but not logged in. TWAI plays level 1 now (Python only).",
        "    For levels 2 and 3: double click '1 Install TWAI.bat' (it helps you log in) or type 'claude auth login'."],
    "unknown": [
        "DE: Claude Code gefunden, die Anmeldung liess sich nicht pruefen. Antwortet Claude im Kampf nicht,",
        "    fuehrt TWAI allein weiter wie auf Stufe 1.",
        "EN: Claude Code found, the login could not be checked. If Claude does not answer in the battle,",
        "    TWAI carries on alone like on level 1."],
    "in": [
        "DE: Claude Code ist bereit. Antwortet Claude im Kampf nicht, fuehrt TWAI allein weiter wie auf Stufe 1.",
        "EN: Claude Code is ready. If Claude does not answer in the battle, TWAI carries on alone like on level 1."],
}
MENU = ["Difficulty / Stufe:",
        "  1  standard     (without Claude, the tactician alone / ohne Claude, nur Python)",
        "  2  advisor      (Claude plans / Claude plant)",
        "  3  strategist   (Claude plans and checks more often / Claude plant und prueft oefter)"]


# ---------------------------------------------------------------- 1. Claude check (no prompt, no tokens)

def _cl():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import twai_install_claude as CL
    return CL


def claude_state(find=None, run=None):
    """(state, exe): state 'missing', 'out', 'in' or 'unknown'. Only --version and auth status run, never a prompt."""
    CL = _cl()
    find = find or CL.find_claude
    exe = find()
    if not exe:
        return "missing", None
    kw = {"run": run} if run else {}
    if CL.version(exe, **kw) is None:   # the program does not start: like missing
        return "missing", exe
    return CL.auth_status(exe, **kw), exe


def ready(state):
    return state in READY


def message(state):
    return list(MSG.get(state, MSG["unknown"]))


def level_for(choice, state):
    """(level, backend) for the typed choice. Without a ready Claude always level easy with the rules backend."""
    if INST1_ON and not ready(state):
        return "easy", "rules"
    level = LEVELS.get(str(choice or "").strip().lstrip("\ufeff").strip() or DEFAULT_CHOICE, LEVELS[DEFAULT_CHOICE])
    return level, ("rules" if state == "missing" or level == "easy" else "claude")


def choose(state, ask=None, say=None):
    """Messages, the menu only with a ready Claude, the answer. Returns (level, backend)."""
    say = say or _err
    for line in message(state):
        say(line)
    if INST1_ON and not ready(state):
        return level_for(None, state)
    for line in MENU:
        say(line)
    try:
        choice = (ask or _ask)("Choice / Wahl [%s]: " % DEFAULT_CHOICE)
    except (EOFError, KeyboardInterrupt):
        choice = ""
    return level_for(choice, state)


def _err(text):
    sys.stderr.write(text + "\n")
    sys.stderr.flush()


def _ask(prompt):
    sys.stderr.write(prompt)
    sys.stderr.flush()
    line = sys.stdin.readline()
    if not line:
        raise EOFError
    return line.strip()


# ---------------------------------------------------------------- 2. game folder

def _paths():
    if CODE not in sys.path:
        sys.path.insert(0, CODE)
    import twai_paths as P
    return P


def registry_steam(read=None):
    """Steam folders from the Windows registry (Steam installed outside the default folder). [] without winreg."""
    read = read or _read_reg
    out = []
    for hive, key, name in STEAM_KEYS:
        v = read(hive, key, name)
        if isinstance(v, str) and v.strip():
            p = os.path.normpath(v.strip().replace("/", "\\"))
            if p.lower() not in [o.lower() for o in out]:
                out.append(p)
    return out


def _read_reg(hive, key, name):
    try:
        import winreg
        with winreg.OpenKey(getattr(winreg, hive), key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except Exception:   # noqa: BLE001 (no key, no Windows)
        return None


def find_game(game_dir=None, steams=None, find=None):
    """Game folder: twai_paths.game_dir(), then each registry Steam folder with its libraries. None if not found."""
    P = _paths()
    g = (game_dir or P.game_dir)()
    if g:
        return g
    for steam in (registry_steam() if steams is None else steams):
        g = (find or P.find_game)(steam)
        if g:
            return g
    return None


def fix_config(game, path=None, is_game=None):
    """Writes game into config.json ("game_dir") when the folder there is missing or no game folder. Other keys stay.
    Returns 'written', 'kept' or 'skipped' (no game found or the file is not writable)."""
    P = _paths()
    is_game = is_game or P.is_game_dir
    if not game or not is_game(game):
        return "skipped"
    path = path or P.config_path() or os.path.join(os.path.dirname(HERE), "config.json")
    cfg = {}
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    cur = cfg.get("game_dir")
    if isinstance(cur, str) and is_game(cur):
        return "kept"
    cfg["game_dir"] = game
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(cfg) + "\n")
    except OSError:
        return "skipped"
    return "written"


# ---------------------------------------------------------------- 3. command line

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "claude"
    if cmd == "game":
        print(find_game() or "")
        return 0
    state, _exe = claude_state()
    if cmd == "level":
        level, backend = choose(state)
        print("%s %s" % (level, backend))
        return 0
    print(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
