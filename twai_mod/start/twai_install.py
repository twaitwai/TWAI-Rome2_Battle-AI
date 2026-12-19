"""twai_install.py - sets up and checks what TWAI needs on a new PC (owner 20.11.2026, list in twai_mod\\REQUIREMENTS.md).

Start: double click "1 Install TWAI.bat" in the TWAI folder, or
       python twai_mod\\start\\twai_install.py [--no-pip] [--no-pack] [--no-maps] [--no-units] [--no-claude] [--no-logo] [--no-bar]
1. Installs the missing Python packages of twai_mod\\requirements.txt with pip.
2. Copies TWAI_Claude_Rome2.pack into the game's data folder when it is not there yet (never overwrites a pack).
   PACK2 fix 08.12.: the pack is built first from this PC's own game files (twai_packlocal.ensure), then copied.
   PNG1: also copies the picture TWAI_Claude_Rome2.png next to it (the mod manager shows it), an outdated one is replaced (PNG2).
3. Pulls the map data out of the game packs when it is missing (twai_dev\\tools\\twai_mapdump.py --felder: city maps and
   field battle tiles, about 230 MB, into twai_mod\\data\\twai_karten; the game packs are only read). REL2: --walls
   also writes the wall models twai_mauer_objekte.zip; a missing zip alone is pulled with --walls-only.
3b. REL2: builds the unit data once from the installed game and mods (twai_autobuild.install_build, AB1 for the mod
   list in used_mods.txt), so the first battle never runs without unit values. TWAI ships no game or DeI values.
4. IN2: Claude Code missing or not logged in: asks, installs it, walks through the login (twai_install_claude.py).
5. IN3: logo icon for the TWAI folder and, on a yes, a desktop icon (twai_install_logo.py).
6. Checks everything and prints a list. Exit code = number of missing required parts.
"""
import datetime
import glob
import hashlib
import importlib
import os
import shutil
import subprocess
import sys

import twai_install_claude as CL   # IN2: Claude Code install and login (switch CL.IN2_ON)
import twai_install_logo as LG     # IN3: logo on the TWAI folder and a desktop icon (switch LG.IN3_ON)
import twai_install_bar as BR     # INST3: progress bar (switch BR.INST3_ON, off with TWAI_NO_BAR=1 or --no-bar)
import twai_inst1 as I1            # INST1: game folder from the registry, config.json, Claude optional (switch I1.INST1_ON)
import twai_packlocal as PL        # PACK2 fix 08.12.: pack built from this PC's game files (switch PL.LOCAL_BUILD_ON)

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
ROOT = os.path.dirname(MOD)
CODE = os.path.join(MOD, "code")
REQ = os.path.join(MOD, "requirements.txt")
MAPDUMP = os.path.join(ROOT, "twai_dev", "tools", "twai_mapdump.py")
PACK = "TWAI_Claude_Rome2.pack"
PNG = "TWAI_Claude_Rome2.png"   # PNG1: mod manager picture, same base name as the pack, next to it in <game>\data
MIN_PY = (3, 10)
OPTIONAL = {"mss"}          # pip names that may fail without harm
FIELD_SET = "terrain_plains"   # a field battle tile set: present = the field tiles were pulled
WALL_ZIP = "twai_mauer_objekte.zip"   # REL2: wall models next to twai_karten (twai_mapdump.py --walls)
MSG_UNITS = ("Building unit data from your installed game and mods, about 1 minute ...",
)


BAR = None   # INST3: the running Progress, None = plain output as before


def _say(text=""):
    """Warning, error or question context: always visible (the bar line is ended first)."""
    (BAR.say if BAR else print)(text)


def _info(text=""):
    """Plain progress info: no new line while the bar is live (install log only)."""
    (BAR.info if BAR else print)(text)


def run_cmd(cmd, **kw):
    """subprocess.call; with the bar on the output is held back and only printed when the command fails (INST3)."""
    if BAR is None or not BAR.enabled:
        return subprocess.call(cmd, **kw)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    if p.returncode:
        _say((p.stdout or b"").decode("utf-8", "replace").rstrip())
    return p.returncode


def read_requirements(path):
    """[(pip name, import name)] from requirements.txt lines like "pillow  # import: PIL ..."."""
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            body, _, note = line.partition("#")
            name = body.strip()
            if not name:
                continue
            imp = name
            if "import:" in note:
                imp = note.split("import:", 1)[1].split()[0]
            out.append((name, imp))
    return out


def has_module(name):
    try:
        importlib.import_module(name)
        return True
    except Exception:   # noqa: BLE001 (any import problem counts as missing)
        return False


def pip_install(names):
    if not names:
        return 0
    return run_cmd([sys.executable, "-m", "pip", "install"] + list(names))


def pack_sources(root=ROOT, mod=MOD):
    """Existing copies of the pack next to TWAI (twai_mod\\pack, the TWAI folder), the newest first: on 20.11. the copy in
    twai_mod\\pack was two days older than the one in the TWAI folder."""
    found = [p for p in (os.path.join(mod, "pack", PACK), os.path.join(root, PACK)) if os.path.isfile(p)]
    return sorted(found, key=os.path.getmtime, reverse=True)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def same_file(a, b):
    """INST1 fix: equal size and equal SHA-256 (dates do not count)."""
    return os.path.getsize(a) == os.path.getsize(b) and _sha256(a) == _sha256(b)


def copy_pack(game, sources, info=None, stamp=None):
    """'copied', 'current', 'replaced', 'locked', 'no game' or 'no source'.
    INST1 fix 09.12.: a pack in data that differs from the shipped one (size or SHA-256) is replaced under the same name.
    The old file is moved to data\\<pack>.bak_<stamp> first (one backup only). A locked file (game running) gives
    'locked' and nothing changes. info['backup'] gets the backup path."""
    if not game or not os.path.isdir(os.path.join(game, "data")):
        return "no game"
    if not sources:
        return "no source"
    dst = os.path.join(game, "data", PACK)
    if not os.path.isfile(dst):
        shutil.copy2(sources[0], dst)
        return "copied"
    if same_file(sources[0], dst):
        return "current"
    stamp = stamp or datetime.date.today().strftime("%Y%m%d")
    bak = "%s.bak_%s" % (dst, stamp)
    tmp = dst + ".new"
    try:
        shutil.copy2(sources[0], tmp)
        os.replace(dst, bak)   # fails while Rome 2 holds the file
    except OSError:
        if os.path.isfile(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        return "locked"
    try:
        os.replace(tmp, dst)
    except OSError:
        os.replace(bak, dst)   # put the old pack back
        return "locked"
    for old in glob.glob(dst + ".bak_*"):   # keep at most one backup (the new one)
        if os.path.normcase(old) != os.path.normcase(bak):
            try:
                os.remove(old)
            except OSError:
                pass
    if info is not None:
        info["backup"] = bak
    return "replaced"


def png_sources(root=ROOT, mod=MOD):
    """PNG1: existing copies of the mod manager picture (twai_mod\\pack, the TWAI folder), the newest first."""
    found = [p for p in (os.path.join(mod, "pack", PNG), os.path.join(root, PNG)) if os.path.isfile(p)]
    return sorted(found, key=os.path.getmtime, reverse=True)


def copy_png(game, sources):
    """PNG1: 'present', 'copied', 'updated', 'no game' or 'no source'. PNG2 (16.12., owner: players often had no picture):
    a picture under TWAI's own name that differs from TWAI's newest copy is replaced, an equal one stays."""
    if not game or not os.path.isdir(os.path.join(game, "data")):
        return "no game"
    dst = os.path.join(game, "data", PNG)
    if not sources:
        return "present" if os.path.isfile(dst) else "no source"
    if os.path.isfile(dst):
        try:
            with open(dst, "rb") as a, open(sources[0], "rb") as b:
                if a.read() == b.read():
                    return "present"
        except OSError:
            return "present"
        shutil.copy2(sources[0], dst)
        return "updated"
    shutil.copy2(sources[0], dst)
    return "copied"


def karten_dir(game):
    if game:
        try:
            sys.path.insert(0, CODE)
            import twai_paths as P
            return P.data_path(game, "twai_karten")
        except Exception:   # noqa: BLE001
            pass
    return os.path.join(MOD, "data", "twai_karten")


def map_state(karten):
    """(city maps there, field tiles there) for a twai_karten folder (layout <pack>\\terrain\\tiles\\battle\\<set>)."""
    if not karten or not os.path.isdir(karten):
        return False, False
    city = field = False
    for p in os.listdir(karten):
        battle = os.path.join(karten, p, "terrain", "tiles", "battle")
        if not os.path.isdir(battle):
            continue
        sets = os.listdir(battle)
        city = city or any(s.startswith("settlement_") for s in sets)
        field = field or FIELD_SET in sets
    return city, field


def new_map_packs(game, kd):
    """CITY-ATT: active mod packs with battle maps that the map dump has not read (twai_attmaps.new_tile_packs; Rome II: [])."""
    try:
        if CODE not in sys.path:
            sys.path.insert(0, CODE)
        if os.path.dirname(MAPDUMP) not in sys.path:
            sys.path.insert(0, os.path.dirname(MAPDUMP))
        import twai_attmaps as AM
        import twai_mapdump as MD
        new = AM.new_tile_packs(game, kd, MD.read_index)
    except Exception:   # noqa: BLE001  (no check possible: keep the dump as it is)
        return []
    if new:
        _info("New battle maps in %s: pulling the map data again." % ", ".join(new))
    return new


def run_mapdump(game, walls_only=False):
    """Pulls city maps, field tiles and the wall models into twai_mod\\data (the game packs are only read)."""
    if not os.path.isfile(MAPDUMP):
        _say("twai_mapdump.py not found (%s): map data skipped" % MAPDUMP)
        return 1
    os.makedirs(os.path.join(MOD, "data"), exist_ok=True)
    env = dict(os.environ, PYTHONPATH=CODE, TWAI_DATA=os.path.join(MOD, "data"))
    if walls_only:
        _info("Pulling the wall models out of the game packs ...")
        args = ["--walls-only"]
    else:
        _info("Pulling the map data out of the game packs (about 230 MB, a few minutes) ...")
        args = ["--felder", "--walls"]
    return run_cmd([sys.executable, MAPDUMP, game] + args, env=env, cwd=os.path.dirname(MAPDUMP))


def units_ready(game):
    """REL2: the unit data manifest of this PC names at least one set whose units file is there."""
    try:
        sys.path.insert(0, CODE)
        import twai_unitset as US
        man, mp = US.load_manifest(game)
        return any(os.path.isfile(os.path.join(os.path.dirname(mp), (s.get("files") or {}).get("units") or "?"))
                   for s in ((man or {}).get("sets") or {}).values())
    except Exception:   # noqa: BLE001
        return False


def build_units(game, ab=None, out=None):
    """REL2: first unit build in the foreground (AB1 for the current mod list). Never raises.
    Returns 'done', 'ready', 'no used_mods', 'failed' or 'error'."""
    warn = out or _say
    out = out or _info
    try:
        if ab is None:
            sys.path.insert(0, CODE)
            import twai_autobuild as ab
        for m in MSG_UNITS:
            out(m)
        r, res = ab.install_build(game, log=out)
        st = (res or r).get("status")
        if st == "no used_mods":
            warn("No used_mods.txt in the game folder yet: TWAI builds the unit data at the first game start.")
            return st
        if st in ("ok", "state"):
            return "ready"
        return "done" if st == "done" else "failed"
    except Exception as e:   # noqa: BLE001
        warn("Unit data build failed (%s). TWAI builds it at the game start." % e)
        return "error"


def checks(game, have=has_module, which=shutil.which, reqs=None, version=None, karten=None, units=None):
    """[(item, ok, required, hint)] for the given game folder (None = not found)."""
    version = version or sys.version_info[:2]
    rows = [("Python %d.%d (need %d.%d or newer)" % (tuple(version) + MIN_PY), tuple(version) >= MIN_PY, True,
             "install Python 3 from python.org, tick 'Add Python to PATH'")]
    for pipname, imp in reqs or []:
        rows.append(("Python package %s" % pipname, have(imp), pipname not in OPTIONAL,
                     "python -m pip install %s" % pipname))
    rows.append(("Game folder", bool(game) and os.path.isdir(game), True,
                 "write the Rome 2 folder into twai_mod\\config.json (\"game_dir\")"))
    pack = os.path.join(game or "", "data", PACK)
    rows.append(("Pack data\\%s" % PACK, bool(game) and os.path.isfile(pack), True,
                 "copy the pack into the game's data folder"))
    rows.append(("Mod manager picture data\\%s" % PNG, bool(game) and os.path.isfile(os.path.join(game or "", "data", PNG)),
                 False, "run this installer again (copies the picture from twai_mod\\pack)"))
    city, field = map_state(karten if karten is not None else (karten_dir(game) if game else None))
    rows.append(("City maps twai_karten", city, True, "run this installer again, or twai_dev\\tools\\twai_mapdump.bat"))
    rows.append(("Field battle tiles (development)", field, False, "python twai_dev\\tools\\twai_mapdump.py --felder"))
    kd = karten if karten is not None else (karten_dir(game) if game else None)
    rows.append(("Wall models %s" % WALL_ZIP, bool(kd) and os.path.isfile(os.path.join(os.path.dirname(kd), WALL_ZIP)),
                 False, "run this installer again (sieges then also know the ways up the walls)"))
    rows.append(("Unit data (built from your game and mods)", units_ready(game) if units is None else units, False,
                 "start Rome 2 once with your mods, then run this installer again (TWAI also builds it at the start)"))
    rows.append(("Claude Code (levels 2 and 3 only)", bool(which("claude")), False,
                 "optional: without it TWAI plays level 1; for levels 2 and 3 run 1 Install TWAI.bat again"))
    return rows


def find_game():
    try:
        sys.path.insert(0, CODE)
        import twai_paths as P
        return P.game_dir()
    except Exception:   # noqa: BLE001
        return None


def main(argv=None):
    global BAR
    argv = sys.argv[1:] if argv is None else argv
    on = BR.bar_enabled(argv=argv)
    BAR = BR.Progress(enabled=on, log=os.path.join(MOD, "twai_install_log.txt")) if on else None
    P = BAR or _NoBar()
    try:
        return _run(argv, P)
    finally:
        BAR = None


class _NoBar:
    """Stands in when the bar is off: every call does nothing, questions go straight to input()."""
    enabled = False

    def start(self, *a, **k):
        pass

    def finish(self, *a, **k):
        pass

    def done(self):
        pass

    def finish_line(self):
        pass

    def ask(self, text):
        return input(text)

    def say(self, text=""):
        print(text)


def _run(argv, P):
    reqs = read_requirements(REQ)
    P.start(1)
    P.finish()
    P.start(2, animate=True)
    if "--no-pip" not in argv:
        missing = [p for p, imp in reqs if not has_module(imp)]
        if missing:
            _info("Installing: %s" % ", ".join(missing))
            pip_install([p for p in missing if p not in OPTIONAL])
            for p in [p for p in missing if p in OPTIONAL]:
                pip_install([p])
            importlib.invalidate_caches()
    P.finish()
    P.start(3)
    game = find_game()
    if I1.INST1_ON:   # INST1: Steam folder from the registry too; a found folder goes into config.json
        game = game or I1.find_game()
        if I1.fix_config(game) == "written":
            _info("Game folder written into config.json: %s" % game)
    P.finish()
    P.start(4)
    if "--no-pack" not in argv:
        pinfo = {}
        if PL.LOCAL_BUILD_ON and PL.PB is not None:   # PACK2 fix 08.12.: built from this PC's own game files
            res = PL.ensure(game, force=True, say=_say, info=pinfo)
        else:
            res = copy_pack(game, pack_sources(), pinfo)
        if res == "copied":
            _info("Pack installed into %s\\data. Activate it in the mod manager." % game)
        elif res == "replaced":
            _say("Pack: replaced the old pack in %s\\data with the new one. Backup at %s" % (game, pinfo.get("backup")))
        elif res == "current":
            _info("Pack: already current.")
        elif res == "locked":
            _say("Pack: could not replace the old pack, the file is in use. Close Rome II and run the installer again.")
        elif res == "no source":
            _say("No copy of %s found next to TWAI (twai_mod\\pack or the TWAI folder)." % PACK)
            _say("Put the pack file into twai_mod\\pack and run this installer again.")
        pres = copy_png(game, png_sources())   # PNG1: picture for the mod manager, also when the pack was present
        if pres in ("copied", "updated"):
            _say("Picture %s copied into %s\\data: the mod manager now shows the TWAI picture." % (PNG, game))
        elif pres == "no source":
            _info("No picture %s next to TWAI: the mod manager shows TWAI without a picture." % PNG)
    P.finish()
    P.start(5, animate=True)
    if "--no-maps" not in argv and game:
        kd = karten_dir(game)
        city, field = map_state(kd)
        if not (city and field):
            run_mapdump(game)
        elif new_map_packs(game, kd):   # CITY-ATT: a mod with battle maps came after the dump (Rome II: never)
            run_mapdump(game)
        elif not os.path.isfile(os.path.join(os.path.dirname(kd), WALL_ZIP)):   # REL2: wall models alone
            run_mapdump(game, walls_only=True)
    P.finish()
    P.start(6, animate=True)
    if "--no-units" not in argv and game:   # REL2: unit data from the player's own game and mods, once at install
        build_units(game)
    P.finish()
    P.start(7)   # questions: the bar line is finished before each one (P.ask)
    if CL.IN2_ON and "--no-claude" not in argv:   # IN2: install Claude Code and walk through the login, asks first
        try:   # INST1: Claude Code is optional, a problem there never stops the installer
            CL.guide(ask=P.ask, say=_say)
        except Exception as e:   # noqa: BLE001
            _say("Claude Code check failed (%s). TWAI plays level 1 without it." % e)
    P.finish()
    P.start(8)
    if LG.IN3_ON and "--no-logo" not in argv:   # IN3: logo as folder icon and desktop icon, asks first
        LG.guide(ask=P.ask, say=_say)
    P.finish()
    P.start(9)
    rows = checks(game, reqs=reqs, which=lambda _n: CL.find_claude())
    P.finish()
    P.done()
    bad = 0
    for item, ok, req, hint in rows:
        mark = "OK     " if ok else ("MISSING" if req else "missing (optional)")
        print("%-8s %s%s" % (mark, item, "" if ok else "  ->  " + hint))
        bad += (not ok) and req
    print("\nAll required parts are there. Next: double click '2 Start TWAI.bat' (or the TWAI icon on the desktop)."
          if not bad else "\n%d required part(s) missing, see above." % bad)
    if I1.INST1_ON:   # INST1: the one step the installer cannot do
        print("Last step: in the Rome 2 mod manager tick DeI and TWAI_Claude_Rome2 (GUIDE.md, part 2).")
    return bad


if __name__ == "__main__":
    sys.exit(main())
