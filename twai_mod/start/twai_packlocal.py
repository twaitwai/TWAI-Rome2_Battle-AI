"""twai_packlocal.py - PACK2 fix 08.12.: the TWAI pack is built on this PC from the player's own game files.

Why: the shipped pack carried fixed copies of the two vanilla Lua files (lua_scripts\\all_scripted.lua,
lua_scripts\\campaign_script_header.lua) taken from one game version. On another version (beta update, other campaign
packs) they overwrite the game's newer files. Now the installer and the start button build the pack here:
  - the two vanilla files come from the first game pack in load order that carries them (twai_packbuild.vanilla_packs:
    patch before release, then by name: data_rome2.pack before data.pack, DLC packs too), plus the one TWAI line;
  - the TWAI Lua (twai_boot, twai_campaign3, twai_keys, twai_battle4f) comes from twai_mod\\code;
  - the pack is written to twai_mod\\pack\\local\\ and copied into <game>\\data with twai_install.copy_pack (backup of the
    old pack as .bak_<date>, 'locked' while Rome 2 holds the file).
Start check (every start of "2 Start TWAI.bat", decide()): the build stamp twai_mod\\pack\\local\\twai_pack_stamp.json
holds what the pack in data was built from. Rebuild when the stamp or the pack is missing, the TWAI Lua changed (hash),
the pack in data is not the one built here (SHA-256), or the vanilla Lua files of the game changed (hash). When the
game packs (name, size, mtime) are unchanged nothing is read but a few file stats and the pack hash (fast). Game packs
changed but the same vanilla files: only the stamp is renewed. The unit data follows by itself (twai_autobuild
fingerprints the same game packs, AB1).
Console line prefix "PACK2:". Switch LOCAL_BUILD_ON (default True): False = the installer copies the shipped pack as
before and the start check does nothing.
Start: python twai_mod\\start\\twai_packlocal.py check [--game <game folder>] [--force]   (exit code 0 always)
"""
import hashlib
import json
import os
import sys
import time

LOCAL_BUILD_ON = True   # PACK2 fix switch: pack built from this PC's game files, checked at every start

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
ROOT = os.path.dirname(MOD)
CODE = os.path.join(MOD, "code")
TOOLS = os.path.join(ROOT, "twai_dev", "tools")
LOCAL_DIR = os.path.join(MOD, "pack", "local")   # git-ignored, per PC
PACK = "TWAI_Claude_Rome2.pack"
STAMP_NAME = "twai_pack_stamp.json"
STAMP_VERSION = 1
for _p in (CODE, TOOLS):
    if _p not in sys.path:
        sys.path.append(_p)
try:
    import twai_packbuild as PB
except ImportError:   # twai_dev\tools missing: no local build possible
    PB = None


def _inst():
    import twai_install as I   # late: twai_install imports this module
    return I


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lua_hash(code=CODE):
    """SHA-256 over the TWAI Lua sources of the pack (not the two vanilla copies), the TWAI lines and the HOOK2 switch."""
    h = hashlib.sha256()
    for inner, src in PB.files():
        if inner in (PB.VANILLA_INNER, PB.HEADER_INNER):
            continue
        with open(os.path.join(code, src), "rb") as f:
            h.update(inner.encode("utf-8") + b"\0" + f.read() + b"\0")
    h.update(PB.ADDED + PB.PREFIX + PB.ADDED_HEADER + PB.PREFIX_HEADER + str(PB.HEADER_HOOK_ON).encode("ascii"))
    return h.hexdigest()


def game_fp(game):
    """[[pack name, size, mtime]] of the game packs that may carry the vanilla Lua files (vanilla_packs order)."""
    out = []
    for n in PB.vanilla_packs(game):
        try:
            st = os.stat(os.path.join(game, "data", n))
            out.append([n, st.st_size, int(st.st_mtime)])
        except OSError:
            out.append([n, None, None])
    return out


def vanilla_hashes(game):
    """{inner path: [game pack or None, SHA-256 or None]} of the two vanilla Lua files the pack wraps."""
    out = {}
    for inner in (PB.VANILLA_INNER, PB.HEADER_INNER):
        pk, data = PB.vanilla_file(inner, game)
        out[inner] = [pk, sha256_bytes(data) if data else None]
    return out


def read_stamp(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) and st.get("version") == STAMP_VERSION else None
    except (OSError, ValueError):
        return None


def write_stamp(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def decide(game, stamp, code=CODE):
    """('ok' | 'restamp' | 'build', reason). Cheap when nothing changed: file stats and the hash of the pack in data."""
    dst = os.path.join(game, "data", PACK)
    if not stamp:
        return "build", "no build stamp on this PC yet"
    if not os.path.isfile(dst):
        return "build", "no TWAI pack in the game's data folder"
    if stamp.get("lua") != lua_hash(code):
        return "build", "the TWAI Lua changed"
    try:
        if stamp.get("pack_sha") != sha256_file(dst):
            return "build", "the pack in data is not the one built for this game (update or copied by hand)"
    except OSError:
        return "build", "the pack in data is not readable"
    if stamp.get("game_fp") == game_fp(game):
        return "ok", "game files unchanged"
    old, new = stamp.get("vanilla") or {}, vanilla_hashes(game)
    diff = [k for k in sorted(set(old) | set(new)) if old.get(k) != new.get(k)]
    if diff:
        return "build", "the game's vanilla Lua changed (%s)" % ", ".join(
            "%s now from %s" % (k.rsplit("\\", 1)[-1], (new.get(k) or [None])[0] or "no pack") for k in diff)
    return "restamp", "game packs changed, their vanilla Lua files are the same"


def _stamp(game, code, pack_path, origin, why):
    return {"version": STAMP_VERSION, "lua": lua_hash(code), "game_fp": game_fp(game), "vanilla": vanilla_hashes(game),
            "pack_sha": sha256_file(pack_path), "origin": origin, "reason": why,
            "time": time.strftime("%Y-%m-%d %H:%M:%S")}


def ensure(game, code=CODE, local_dir=LOCAL_DIR, force=False, say=print, info=None, builder=None, copier=None):
    """Start check and build. Returns 'ok', 'copied', 'replaced', 'current', 'locked', 'failed', 'no game' or 'off'.
    force=True (installer) builds without asking the stamp. builder/copier: tests (default twai_packbuild.build_local,
    twai_install.copy_pack). Never raises; prints one 'PACK2:' line."""
    info = info if info is not None else {}
    if not LOCAL_BUILD_ON or PB is None:
        return "off"
    if not game or not os.path.isdir(os.path.join(game, "data")):
        say("PACK2: no game folder found, the TWAI pack was not checked.")
        return "no game"
    stamp_path = os.path.join(local_dir, STAMP_NAME)
    try:
        st = read_stamp(stamp_path)
        action, why = ("build", "install") if force else decide(game, st, code)
        info["why"] = why
        if action == "ok":
            say("PACK2: the TWAI pack fits this game (%s)." % why)
            return "ok"
        if action == "restamp":
            st.update(game_fp=game_fp(game), time=time.strftime("%Y-%m-%d %H:%M:%S"))
            write_stamp(stamp_path, st)
            say("PACK2: the TWAI pack fits this game (%s)." % why)
            return "ok"
        out = os.path.join(local_dir, PACK)
        path, rows, written, origin = (builder or PB.build_local)(game, out, code)
        if rows or not written:
            say("PACK2: pack build failed (%s): %s. The pack in data was not changed." % (why, "; ".join(rows[:3])))
            return "failed"
        res = (copier or _inst().copy_pack)(game, [path], info)
        if res == "locked":
            say("PACK2: pack rebuilt (%s), but Rome 2 holds the old one: close Rome 2 and start TWAI again." % why)
            return res
        write_stamp(stamp_path, _stamp(game, code, path, origin, why))
        say("PACK2: pack rebuilt for this game (%s): all_scripted.lua from %s, campaign_script_header.lua from %s." % (
            why, origin.get(PB.VANILLA_INNER) or "-", origin.get(PB.HEADER_INNER) or "no game pack (left out)"))
        return res
    except Exception as e:   # noqa: BLE001 - the start must go on
        say("PACK2: pack check failed (%s: %s). The pack in data was not changed." % (type(e).__name__, e))
        return "failed"


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    game = args[args.index("--game") + 1] if "--game" in args and args.index("--game") + 1 < len(args) else None
    if not game:
        try:
            import twai_paths as P
            game = P.game_dir()
        except Exception:   # noqa: BLE001
            game = None
    ensure(game, force="--force" in args)
    ensure_png(game)
    try:   # LNK2: the old desktop shortcut TWAI.lnk of this folder becomes "TWAI Rome 2.lnk" (updated players too)
        import twai_install_logo as LG
        if LG.migrate_link() == "renamed":
            print("LNK2: desktop icon renamed to %s" % LG.LINK_NAME)
    except Exception:   # noqa: BLE001
        pass
    return 0


def ensure_png(game, say=print):
    """PNG2 (16.12., owner: players often had no TWAI picture in the mod manager): at every start the mod manager picture
    is put next to the pack in <game>\\data (same name as the pack) when it is missing or outdated, not only by the
    installer. Never raises; one 'PNG2:' line only when it copied."""
    try:
        I = _inst()
        res = I.copy_png(game, I.png_sources())
        if res in ("copied", "updated"):
            say("PNG2: mod manager picture %s %s into %s" % (I.PNG, res, os.path.join(game, "data")))
        return res
    except Exception as e:   # noqa: BLE001
        return "failed: %s" % e


if __name__ == "__main__":
    sys.exit(main())
