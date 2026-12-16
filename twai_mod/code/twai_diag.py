"""twai_diag.py - error list for TWAI: where something fails, why, and what to do.

Three parts:
  1. Diag: all programs (twai_general, twai_terrain) report errors and warnings with a fixed error number
     to twai_errors.txt in the game folder. Identical messages are combined instead of being written a hundred times.
  2. Pre-check before playing:
        python twai_diag.py check --dir "<game folder>"           (without a Claude call)
        python twai_diag.py check --dir "<game folder>" --online  (with one short Claude call, costs almost nothing)
  3. Evaluation after playing: reads all logs and ticks off the chain step by step.
        python twai_diag.py report --dir "<game folder>"
     The result is also in twai_error_report.txt in the game folder. This one file is enough to send.
     REP1: the start script writes it at the end of a session only in the owner's working copy; run it by hand.

Error numbers: 1xx Claude, 2xx bridge and state, 3xx terrain map, 4xx display, 5xx plan and executor,
6xx campaign script, 9xx unexpected program errors.
"""

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback

import twai_genfind as GF   # NG1: ability orders the game refused get their own report section

# Number: (part, title, probable cause, what to do)
CATALOG = {
    "E101": ("Claude", "claude not found",
             "Claude Code is not installed or not in the PATH.",
             "PowerShell: irm https://claude.ai/install.ps1 | iex, new window, claude --version."),
    "E102": ("Claude", "claude process does not start",
             "Wrong path, missing rights or antivirus blocks it.",
             "Test claude --version in PowerShell; read the message in the detail."),
    "E103": ("Claude", "claude process exits",
             "Not logged in, subscription expired, unknown flag (old version) or crash.",
             "Start claude once and log in; claude update; read the stderr lines in the detail."),
    "E104": ("Claude", "no answer in time",
             "Claude overloaded, network slow or subscription limit reached.",
             "Check the internet; look at the subscription usage in the display; if frequent, raise ANSWER_TIMEOUT."),
    "E105": ("Claude", "no valid plan",
             "Claude refused or missed the schema.",
             "Read the text in the detail; if it repeats, send the briefing and plan to Claude (chat)."),
    "E106": ("Claude", "API error with retry",
             "authentication_failed: not logged in. rate_limit: subscription limit. overloaded: Claude overloaded.",
             "For authentication_failed: start claude and log in again. For rate_limit: wait until the reset time."),
    "E107": ("Claude", "failed twice, game AI takes over",
             "Consequence of E103 to E106.",
             "Look at the previous errors in this list."),
    "E108": ("Claude", "login or subscription problem",
             "The result reports an error with the login or the subscription.",
             "Start claude, /login, check the subscription."),
    "E201": ("Bridge", "twai_state.txt missing",
             "No battle loaded, pack not active or battle script not registered.",
             "Check twai_log.txt: does it contain 'custom battlefield registered' and 'twai_battle4.lua loaded'?"),
    "E202": ("Bridge", "twai_state.txt outdated",
             "Game paused, Alt-Tab or battle ended. Normal outside of battles.",
             "Only a problem if it happens in the middle of a running battle."),
    "E203": ("Bridge", "Orders are not executed",
             "The bridge does not confirm the written seq: battle script hangs, file locked or wrong folder.",
             "Check twai_log.txt for 'ERR tick' and 'seq ...: ... orders'; is twai_orders.txt in the game folder?"),
    "E204": ("Bridge", "Bridge reports problems with orders",
             "Unknown unit, unknown target, attack or halt failed.",
             "Look at the lines 'order ...' in twai_log.txt."),
    "E205": ("Bridge", "Lua error in the battle",
             "Error in the battle script (ERR tick).",
             "Send the line from twai_log.txt to Claude."),
    "E206": ("Bridge", "State not readable",
             "File half written or format changed.",
             "Harmless once; if frequent, send twai_state.txt."),
    "E207": ("Bridge", "Battle does not start",
             "Fewer than 3 units are moving; deployment phase not finished.",
             "Start the battle; if it stays, send twai_state.txt."),
    "E208": ("Units", "unit types without unit data (UNK1)",
             "A unit mod (e.g. Pantheon) adds unit types the unit data set does not know; TWAI guesses their role "
             "from the type key and uses default stats.",
             "Build the unit data again with the mods active (1 Install TWAI.bat); send twai_log.txt (UNK1 lines)."),
    "E209": ("Code", "module error lines in the battle (W0)",
             "One or more TWAI modules caught an unexpected program error in the battle and went on with a safe default.",
             "Send twai_general_log.txt (lines '<ID> error: ...' and the 'Error summary' line); play with TWAI_STRICT=1 to stop at the first one."),
    "E301": ("Terrain", "no trigger before the battle",
             "Campaign script twai_campaign2.lua not loaded or the event PendingBattle does not exist.",
             "twai_log.txt: 'twai_campaign2.lua loaded' and 'prebattle written'? Otherwise photo by hand: twai_terrain.py snap."),
    "E302": ("Terrain", "screenshot failed",
             "Pillow missing, exclusive fullscreen mode or screen locked.",
             "python -m pip install pillow; Rome 2 in borderless window mode."),
    "E303": ("Terrain", "no map in the photo",
             "Photo too early or too late (preview not visible) or fullscreen covers it.",
             "Wait a few seconds on the preview; adjust --delay; look at the photo in twai_maps."),
    "E304": ("Terrain", "evaluation of the map failed",
             "Claude error (see E1xx) or crop too small.",
             "Read the detail; look at the photo in twai_maps."),
    "E305": ("Terrain", "calibration failed",
             "Army markers not recognizable or player and AI not distinguishable.",
             "Create twai_map_calib.json (player_colors, mirror) or send the photos to Claude."),
    "E306": ("Terrain", "no current map for the battle",
             "No photo in the last 20 minutes or evaluation failed.",
             "Look at the previous E30x errors. The battle continues without a map."),
    "E307": ("Terrain", "city map not readable",
             "City recognized in the photo, but twai_karten incomplete or twai_stadt.py missing.",
             "Run twai_mapdump.bat again; check twai_stadt.py and twai_building_cats.json (data folder, built with the unit data)."),
    "E401": ("Display", "feed not writable",
             "No write rights in the game folder.",
             "Check the game folder rights or start as administrator."),
    "E501": ("Plan", "notes on the plan",
             "Claude forgot units, set wrong targets or invalid values.",
             "Go back to Claude automatically. Check only if frequent."),
    "E502": ("Executor", "units are stuck (STUCK)",
             "Target unreachable (house, water, wall) or path blocked.",
             "Is reported to Claude. If frequent, check coordinates and map."),
    "E503": ("Executor", "orders not writable",
             "No write rights in the game folder or file locked.",
             "Check the game folder rights."),
    "E601": ("Campaign", "campaign values not readable",
             "Call does not exist in Rome 2 (probe).",
             "Normal in the first test; twai_prebattle.txt shows what works."),
    "E602": ("Campaign", "unit data does not fit the mods",
             "used_mods.txt lists battle packs for which no unit data set was built, or a pack that is not in the "
             "pack dump (Z18d).",
             "Run twai_packdump.py, then twai_units_build.py --set <NAME> --used-mods used_mods.txt (see the "
             "warning). TWAI plays on with the nearest set."),
    "E603": ("Campaign", "automatic unit data build failed",
             "AB1: twai_autobuild.py could not dump a new or updated battle mod or build its unit data set (reason "
             "in the warning, build output in twai_autobuild_log.txt in the data folder).",
             "TWAI plays on with the last good files of the set (Z30) or the nearest set. Fix the reason or build "
             "by hand (twai_packdump.bat, then twai_units_build.bat <NAME>); the next game start tries again."),
    "E604": ("Campaign", "unit data file not usable",
             "Z30: the units file of the set for the active mods is missing, broken or empty, or the Z30 check failed "
             "(reason in the warning).",
             "TWAI plays on with the last good set (twai_unitload_state.json in the data folder), else the default "
             "set. Z30 rebuilds a broken set once in the background (the next battle takes it); else build by hand "
             "(twai_packdump.bat, then twai_units_build.bat <NAME>)."),
    "E901": ("Program", "unexpected error in the commander",
             "Program error.",
             "Send twai_errors.txt with the traceback to Claude. The commander keeps running."),
    "E902": ("Program", "unexpected error in the terrain map",
             "Program error.",
             "Send twai_errors.txt with the traceback to Claude."),
}

REPEAT_WINDOW_S = 60.0


# ---------------------------------------------------------------- W0 strict mode and error summary (V4)

DIAG_SUMMARY_ON = True       # W0: one "Error summary" line at the end of a battle (and E209 when N > 0)
STRICT_ENV = "TWAI_STRICT"   # W0: TWAI_STRICT=1 makes swallow() re-raise (tests and dev runs, never for players)
SWALLOW_REPEAT = 100         # W0: the same (tag, error type) is logged at 1 and then every 100th time
ERR_LINE_RE = re.compile(r"^(?:\d\d:\d\d:\d\d )?([A-Z][A-Za-z0-9]*)(?:[: ]+[a-z][a-z-]*)?:? error\b")
STRICT = os.environ.get(STRICT_ENV, "") == "1"   # value at import; strict() re-reads the environment
_err_counts = {}             # module ID -> error lines since the last summary
_swallow_seen = {}           # (tag, exception type) -> count


def strict():
    """True with TWAI_STRICT=1 in the environment (read at every call, so tests can toggle it)."""
    return os.environ.get(STRICT_ENV, "") == "1"


def count_line(s):
    """Count a log line that is an error line of a module ("UNK1 error: ...", "GE1: error ..."). Never raises."""
    try:
        m = ERR_LINE_RE.match(str(s))
        if m:
            _err_counts[m.group(1)] = _err_counts.get(m.group(1), 0) + 1
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def swallow(log, tag, exc, default=None):
    """An except block calls this instead of passing silently: logs "<tag> error: <Type>: <msg>" (the first time
    and every SWALLOW_REPEAT-th time per tag and type) and returns default. With strict mode on it re-raises exc.
    Never raises otherwise, also not when log fails."""
    if strict():
        try:
            if callable(log):
                log("%s error: %s: %s (strict)" % (tag, type(exc).__name__, exc))
        except Exception:  # noqa: BLE001
            pass
        raise exc
    try:
        k = (tag, type(exc).__name__)
        n = _swallow_seen[k] = _swallow_seen.get(k, 0) + 1
        if callable(log) and (n == 1 or n % SWALLOW_REPEAT == 0):
            log("%s error: %s: %s%s" % (tag, type(exc).__name__, exc, " (%d times)" % n if n > 1 else ""))
    except Exception:  # noqa: BLE001
        pass
    return default


def error_summary(log, diag=None):
    """End of battle: one line "Error summary: N error lines in M modules (ID x, ...)" and, with N > 0 and a
    diag, a warning E209 for twai_errors.txt. Resets the counters. Returns the line (None when switched off)."""
    try:
        counts = dict(_err_counts)
        _err_counts.clear()
        _swallow_seen.clear()
        if not DIAG_SUMMARY_ON:
            return None
        n = sum(counts.values())
        top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        line = "Error summary: %d error lines in %d modules%s" % (
            n, len(counts), " (%s)" % ", ".join("%s %dx" % kv for kv in top) if top else "")
        if callable(log):
            log(line)
        if n > 0 and diag is not None:
            diag.warn("E209", line[len("Error summary: "):300])
        return line
    except Exception as e:  # noqa: BLE001
        try:
            if callable(log):
                log("DIAG error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
        return None


def find_claude():
    """find claude: first in the PATH, then in the usual install folders on Windows.
    The installer (irm https://claude.ai/install.ps1 | iex) puts claude.exe in %USERPROFILE%\\.local\\bin;
    a new window knows the folder, an old one often does not."""
    exe = shutil.which("claude")
    if exe:
        return exe
    home = os.path.expanduser("~")
    cands = [os.path.join(home, ".local", "bin", "claude.exe"), os.path.join(home, ".local", "bin", "claude"),
             os.path.join(os.environ.get("APPDATA", ""), "npm", "claude.cmd"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "claude", "claude.exe"),
             os.path.join(home, ".claude", "local", "claude.exe"), os.path.join(home, ".claude", "local", "claude")]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def plain_os_error(path, e):
    """REL4: plain English text for a file error; the raw system text stays at the end in brackets."""
    code = getattr(e, "winerror", None) or getattr(e, "errno", None)
    name = os.path.basename(str(path)) or str(path)
    if isinstance(e, PermissionError) or code in (5, 13, 32, 33):
        why = ("Windows refused access to %s (no write rights, or another program such as the game or a virus "
               "scanner holds it). Start TWAI as administrator or give your user write rights on the game "
               "folder, then try again" % name)
    elif isinstance(e, FileNotFoundError) or code in (2, 3):
        why = "%s or its folder was not found. Check the game folder in twai_mod/config.json" % name
    elif code in (28, 112):
        why = "The disk is full, so %s could not be written. Free some space" % name
    else:
        why = "%s could not be written. Check the game folder and its rights" % name
    return "%s (%s: %s)" % (why, type(e).__name__, e)


class Diag:
    """Errors and warnings to twai_errors.txt. The same message (number and detail) within
    60 s is only counted; at the next occurrence after that the count is included."""

    def __init__(self, game_dir, component, echo=print):
        self.path = os.path.join(game_dir, "twai_errors.txt")
        self.component = component
        self.echo = echo
        self.lock = threading.Lock()
        self.recent = {}    # (code, detail) -> [first time, count since last write]
        self.counts = {}    # code -> total count in this run

    def _write(self, level, code, detail, exc=None):
        part, title, cause, action = CATALOG.get(code, ("?", "unknown number", "", ""))
        key = (code, detail)
        now = time.time()
        with self.lock:
            self.counts[code] = self.counts.get(code, 0) + 1
            r = self.recent.get(key)
            if r and now - r[0] < REPEAT_WINDOW_S:
                r[1] += 1
                return
            suppressed = r[1] if r else 0
            self.recent[key] = [now, 0]
            lines = ["%s %s %s [%s/%s] %s: %s%s" % (time.strftime("%Y-%m-%d %H:%M:%S"), level, code, self.component,
                                                      part, title, detail,
                                                      (" (%d more times before)" % suppressed) if suppressed else ""),
                     "    Cause: " + cause, "    To do: " + action]
            if exc is not None:
                tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                lines += ["    " + l for l in tb.rstrip().splitlines()]
            text = "\n".join(lines)
            try:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(text + "\n")
            except OSError:
                pass
        if self.echo:
            self.echo("%s %s: %s: %s" % (level, code, title, detail))

    def error(self, code, detail="", exc=None):
        self._write("ERROR", code, str(detail)[:500], exc)

    def warn(self, code, detail=""):
        self._write("WARNING", code, str(detail)[:500])


class NullDiag:
    counts = {}

    def error(self, *a, **k):
        pass

    def warn(self, *a, **k):
        pass


# ---------------------------------------------------------------- Pre-check

def check(game_dir, online=False, here=None):
    here = here or os.path.dirname(os.path.abspath(__file__))
    res = []

    def item(ok, what, detail="", fix=""):
        res.append((ok, what, detail, fix))

    item(sys.version_info >= (3, 8), "Python version", sys.version.split()[0], "Install Python 3.8 or newer")
    try:
        import PIL
        item(True, "Pillow (photos)", PIL.__version__)
    except ImportError:
        item(False, "Pillow (photos)", "missing", "python -m pip install pillow")
    try:
        import tkinter  # noqa
        item(True, "tkinter (display)")
    except ImportError:
        item(False, "tkinter (display)", "missing", "Reinstall Python with the normal Windows installer")
    for f in ("twai_general.py", "twai_exec.py", "twai_report.py", "twai_terrain.py", "twai_overlay.py",
              "rules.md", "strategy.md"):
        item(os.path.exists(os.path.join(here, f)), "File " + f, "", "put it in the same folder")
    exe = find_claude()
    item(bool(exe), "Claude Code found", exe or "", CATALOG["E101"][3])
    if exe:
        try:
            v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30)
            item(v.returncode == 0, "claude --version", (v.stdout or v.stderr).strip()[:80], "claude update")
        except Exception as e:  # noqa
            item(False, "claude --version", str(e)[:120], CATALOG["E102"][3])
        if online:
            try:
                work = os.path.join(os.environ.get("TEMP", "/tmp"))
                r = subprocess.run([exe, "-p", "Answer only with ok", "--output-format", "json", "--tools", "",
                                    "--strict-mcp-config", "--no-session-persistence", "--model", "haiku"],
                                   capture_output=True, text=True, timeout=90, cwd=work)
                ok = False
                detail = (r.stdout or r.stderr).strip()[:200]
                try:
                    out = json.loads(r.stdout)
                    ok = not out.get("is_error") and "ok" in str(out.get("result", "")).lower()
                    detail = "Answer: %s" % str(out.get("result"))[:40]
                except ValueError:
                    pass
                item(ok, "Claude answers (login, subscription)", detail, CATALOG["E108"][3])
            except Exception as e:  # noqa
                item(False, "Claude answers (login, subscription)", str(e)[:120], CATALOG["E108"][3])
    item(os.path.isdir(game_dir), "Game folder", game_dir, "Give the path with --dir")
    if os.path.isdir(game_dir):
        probe = os.path.join(game_dir, "twai_write_test.tmp")
        try:
            with open(probe, "w") as f:
                f.write("x")
            os.remove(probe)
            item(True, "Write rights in the game folder")
        except OSError as e:
            item(False, "Write rights in the game folder", str(e)[:120], CATALOG["E401"][3])
        lg = os.path.join(game_dir, "twai_log.txt")
        try:   # INST1 fix 15.12.: the Lua writes into the exchange folder (XDIR1) when the game folder is not writable for it
            xl = os.path.join(__import__("twai_paths").exchange_dir() or "", "twai_log.txt")
            if not os.path.exists(lg) and os.path.exists(xl):
                lg = xl
        except Exception:  # noqa
            pass
        if os.path.exists(lg):
            txt = open(lg, "r", encoding="utf-8", errors="replace").read()
            item(bool(re.search(r"\[campaign[23]\]", txt)), "Campaign script loaded at least once", "",   # INST1: 3 too
                 "Activate the TWAI pack in the mod manager and load a campaign")
            item("battle4" in txt, "Bridge 4 loaded at least once")
        else:
            item(False, "twai_log.txt present", "no TWAI script has ever run in the game",
                 "Activate the pack and load a campaign")
    return res


def print_check(res):
    lines = ["PRE-CHECK " + time.strftime("%Y-%m-%d %H:%M"), ""]
    for ok, what, detail, fix in res:
        lines.append("%s  %s%s" % ("OK    " if ok else "MISS  ", what, (": " + detail) if detail else ""))
        if not ok and fix:
            lines.append("        To do: " + fix)
    bad = sum(1 for r in res if not r[0])
    lines += ["", "All ready." if not bad else "%d items open." % bad]
    return "\n".join(lines)


# ---------------------------------------------------------------- Evaluation after playing

def _read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def report(game_dir):
    """Reads all logs and ticks off the chain. Returns text."""
    L = _read(os.path.join(game_dir, "twai_log.txt")) or ""
    G = _read(os.path.join(game_dir, "twai_general_log.txt")) or ""
    T = _read(os.path.join(game_dir, "twai_terrain_log.txt")) or ""
    O = _read(os.path.join(game_dir, "twai_overlay_log.txt")) or ""
    E = _read(os.path.join(game_dir, "twai_errors.txt")) or ""
    P = _read(os.path.join(game_dir, "twai_prebattle.txt"))
    out = ["ERROR REPORT TWAI " + time.strftime("%Y-%m-%d %H:%M"), "Game folder: " + game_dir, ""]

    def step(ok, name, detail=""):
        mark = {True: "OK    ", False: "ERROR ", None: "?     "}[ok]
        out.append("%s  %s%s" % (mark, name, (": " + detail) if detail else ""))

    out.append("CHAIN IN THE GAME")
    step(bool(re.search(r"\[campaign[23]\] twai_campaign[23]\.lua loaded", L)) if L else None, "1. Campaign script loaded",
         "" if L else "twai_log.txt missing")
    step(("registered (battle4" in L or "custom battlefield registered" in L) if L else None,
         "2. Battle script registered (bridge 4)")
    pre = len(re.findall(r"prebattle written", L))
    step(pre > 0 if L else None, "3. Trigger before the battle (PendingBattle)", "%d times" % pre)
    loaded = len(re.findall(r"twai_battle4[a-z]?\.lua loaded", L))
    step(loaded > 0 if L else None, "4. Bridge 4 loaded in battles", "%d battles" % loaded)
    seqs = re.findall(r"seq \d+: (\d+) orders, (\d+) problems", L)
    n_orders, n_bad = sum(int(a) for a, b in seqs), sum(int(b) for a, b in seqs)
    step(bool(seqs) if L else None, "5. Bridge executes orders",
         "%d packets, %d orders, %d problems" % (len(seqs), n_orders, n_bad))
    errs = re.findall(r".*ERR.*", L)
    step(not errs, "6. no Lua errors", "%d error lines" % len(errs))
    plans = re.findall(r"Battle plan (\d+) \(tick (\d+), ([\d.]+) s\)", G) + [
        (n, "", t) for n, t in re.findall(r"Battle plan (\d+) \(([\d.]+) s\)", G)]  # twai_general2
    lat = [float(p[2]) for p in plans]
    step(bool(plans) if G else None, "7. Claude delivers plans",
         ("%d plans, mean answer time %.1f s, max %.1f s" % (len(lat), sum(lat) / len(lat), max(lat))) if lat else
         ("twai_general_log.txt missing" if not G else "no plans"))
    fails = re.findall(r"Claude failure \d+: (.*)", G)
    step(not fails, "8. no Claude failures", "; ".join(sorted(set(fails)))[:300])
    gave = G.count("failed twice: all units to the game AI")   # F10 07.12.: not ship hand-overs (SEA, Siege)
    step(gave == 0, "9. Claude never failed completely", "%d battles to the game AI" % gave if gave else "")
    step(("Screen" in O) if O else None, "10. Display started", "" if O else "twai_overlay_log.txt missing")
    crash = "CRASH" in O
    step(not crash, "11. Display without crash")

    out += ["", "CHAIN TERRAIN MAP"]
    game = len(re.findall(r"TERR2: map attached", G))   # TERR2c: battles with the game battle map (heights, ground)
    off = "Photos off (TERR2c)" in T                    # TERR2c: photo capture switched off (twai_terrain.PHOTO_ON)

    def soft(ok):   # TERR2c: with the game map or photos off a missing photo or photo map is no ERROR
        return None if ok is False and (game or off) else ok
    shots = re.findall(r"Photo \((.*?)\)", T)
    if off and not shots:
        step(True, "12. Photos taken", "off (TERR2c: heights and ground from the game battle map)")
    else:
        step(soft(bool(shots)) if T else None, "12. Photos taken", "%d (%s)" % (len(shots), ", ".join(sorted(set(shots)))))
    if not (off and not shots):   # DIAG2: photos off and none taken: the photo map steps 13 to 15 are not shown
        vis = len(re.findall(r"map visible", T))
        invis = len(re.findall(r"map NOT visible|no map in the image", T))
        skipped = len(re.findall(r"Pass 1 skipped", T))   # MZ1: remembered crop, pass 1 did not look: not "not found"
        step(soft(vis > 0 if (vis or not skipped) else None) if shots else None, "13. Map found in the photo",
             "%d found, %d not, %d with remembered crop" % (vis, invis, skipped))
        maps = len(re.findall(r"Pass 2", T))
        step(soft(maps > 0 if (vis or skipped) else None), "14. Map evaluated", "%d maps" % maps)
        cal_ok = re.findall(r"Terrain map .*: Calibration.*", G)
        cal_bad = re.findall(r"Terrain map .*: (Army markers.*|no two.*|implausible.*)", G)
        step(soft(bool(cal_ok) if (cal_ok or cal_bad) else None), "15. Map calibrated",
             "; ".join(sorted(set(c.split(": ", 1)[-1] for c in cal_ok + cal_bad)))[:300])
    nomap = G.count("no current terrain map")
    left = max(0, nomap - game)   # TERR2c: a battle with the game battle map is no battle without a map
    step((soft(left == 0) if nomap else True) if G else None, "16. every battle had a map",
         "; ".join(x for x in ("%d without photo map" % nomap if nomap else "",
                               "%d with the game battle map (TERR2)" % game if game else "") if x))

    if P:
        known = [l for l in P.splitlines() if "=" in l and not l.endswith("=-") and not l.startswith(("time=", "clock="))]
        out += ["", "CAMPAIGN VALUES (twai_prebattle.txt, readable ones only)"] + ["  " + l for l in known[:60]]

    if E:
        codes = re.findall(r"^\S+ \S+ (ERROR|WARNING) (E\d+) \[[^\]]*\] ([^:]+):", E, re.M)
        summary = {}
        for lvl, code, title in codes:
            summary.setdefault((code, lvl, title), 0)
            summary[(code, lvl, title)] += 1
        out += ["", "ERROR LIST (twai_errors.txt, summarized)"]
        for (code, lvl, title), n in sorted(summary.items()):
            cat = CATALOG.get(code)
            out.append("  %s %s %dx %s" % (code, lvl, n, title))
            if cat:
                out.append("      To do: " + cat[3])
        last = E.strip().splitlines()[-40:]
        out += ["", "LAST ENTRIES"] + ["  " + l for l in last]
    else:
        out += ["", "ERROR LIST: no entries"]
    if errs:
        out += ["", "LUA ERRORS (twai_log.txt)"] + ["  " + e for e in errs[-15:]]
    probs = re.findall(r".*order .*", L)
    refused = [p for p in probs if GF.game_refused(p)] if GF.NOGEN_ON else []   # NG1: the game refused, not the bridge
    probs = [p for p in probs if p not in refused]
    if probs:
        out += ["", "ORDER PROBLEMS OF THE BRIDGE (last 15)"] + ["  " + p for p in probs[-15:]]
    if refused:
        out += ["", "ORDERS THE GAME REFUSED (TWAI side)"] + ["  " + p for p in refused[-15:]]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "report", "codes"])
    import twai_paths
    ap.add_argument("--dir", default=twai_paths.game_dir() or ".")
    ap.add_argument("--online", action="store_true", help="for check: short Claude call")
    ap.add_argument("--no-claude", action="store_true", help="for check: level 1, no Claude lines (INST1)")
    args = ap.parse_args()
    if args.cmd == "codes":
        for k, (part, title, cause, action) in CATALOG.items():
            print("%s [%s] %s\n    Cause: %s\n    To do: %s" % (k, part, title, cause, action))
        return
    if args.cmd == "check":
        res = check(args.dir, args.online and not args.no_claude)
        if args.no_claude:   # INST1: level 1 without Claude: Claude lines are no problem there
            res = [r for r in res if not str(r[1]).lower().startswith("claude")]
        text = print_check(res)
    else:
        text = report(args.dir)
        try:
            with open(os.path.join(args.dir, "twai_error_report.txt"), "w", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
    print(text)


if __name__ == "__main__":
    main()
