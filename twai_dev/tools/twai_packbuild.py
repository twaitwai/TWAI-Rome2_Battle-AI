"""twai_packbuild.py - builds the TWAI mod pack without any DeI file (PACK2, 29.11., way A of
twai_dev/docs/PACK_NODEI_research.md).

The pack holds exactly the files in FILES (explicit list, nothing else):
  lua_scripts\\all_scripted.lua    the vanilla CA file byte for byte plus one pcall(require, ...) line (twai_all_scripted.lua)
  lua_scripts\\twai_boot.lua       TWAI entry point: on the campaign UI it loads twai_campaign3.lua
  lua_scripts\\twai_campaign3.lua  prebattle file, fight trigger, general probe, battle bridge registration
  lua_scripts\\twai_keys.lua       keys for the general probe (required by twai_campaign3.lua)
  twai\\twai_battle4f.lua          the battle bridge (registered by twai_campaign3.lua with add_custom_battlefield)
No campaigns\\main_rome\\scripting.lua (DeI's file), no old unused Lua files, no RPFM .rpfm_reserved files.
PFH4 layout (no flags, pack type 3 = mod): magic, type, pf_count, pf_index_size, file_count, file_index_size,
timestamp (7 x 4 bytes = 28), then the file index (uint32 size + zero-terminated path per file, sorted like RPFM), then
the file data in index order.

It writes only into twai_mod\\pack (or the folder given with --out). It refuses any folder that holds a data.pack (the
game data folder): the owner copies the pack into the game himself.

Start (from the TWAI_Rome2 folder):
  python twai_dev\\tools\\twai_packbuild.py                      build twai_mod\\pack\\TWAI_Claude_Rome2.pack
                                                                   (TWAI_Claude_Rome2_new.pack if that file exists)
  python twai_dev\\tools\\twai_packbuild.py --out <file.pack>    build into another file (tests)
  python twai_dev\\tools\\twai_packbuild.py --check <file.pack>  read a built pack back and compare it with the sources
  python twai_dev\\tools\\twai_packbuild.py --make-all-scripted  write twai_mod\\code\\twai_all_scripted.lua from the
                                                                   game's data_rome2.pack (read-only) plus the TWAI line
Exit code = number of problems.
"""
import os
import re
import struct
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
TWAI = os.path.dirname(os.path.dirname(TOOLS))
CODE = os.path.join(TWAI, "twai_mod", "code")
PACK_DIR = os.path.join(TWAI, "twai_mod", "pack")
if CODE not in sys.path:
    sys.path.insert(0, CODE)

PACK_NAME = "TWAI_Claude_Rome2.pack"
NEW_NAME = "TWAI_Claude_Rome2_new.pack"   # used when PACK_NAME already exists in twai_mod\pack
PACK_TYPE = 3                             # mod pack: loads only when ticked in the launcher
FILES = (
    ("lua_scripts\\all_scripted.lua", "twai_all_scripted.lua"),
    ("lua_scripts\\twai_boot.lua", "twai_boot.lua"),
    ("lua_scripts\\twai_campaign3.lua", "twai_campaign3.lua"),
    ("lua_scripts\\twai_keys.lua", "twai_keys.lua"),
    ("twai\\twai_battle4f.lua", "twai_battle4f.lua"),
)
FORBIDDEN = ("campaigns\\main_rome\\scripting.lua",)   # DeI's file: never in the pack
VANILLA_PACKS = ("data_rome2.pack", "data.pack")        # the first one that carries the file is the source
VANILLA_INNER = "lua_scripts\\all_scripted.lua"
BOOT_LINE = b'pcall(require, "data.lua_scripts.twai_boot")'
ADDED = (b"\r\n\r\n-- TWAI (PACK2): loads the TWAI entry point; everything above is the unchanged game file.\r\n"
         + BOOT_LINE + b"\r\n")
USER_DIR = re.compile(rb"[a-z]:[\\/]+users[\\/]+(?!public[\\/])", re.I)   # a user folder other than C:/Users/Public/


# ---------------------------------------------------------------------------------------------------------------
# pack format
def write_pack(path, entries, ptype=PACK_TYPE, stamp=None):
    """entries = [(inner path, bytes)]; written sorted by the lower-case path like RPFM."""
    entries = sorted(entries, key=lambda e: e[0].lower())
    names = [e[0].replace("/", "\\").encode("ascii") for e in entries]
    idx = b"".join(struct.pack("<I", len(data)) + nm + b"\0" for nm, (_i, data) in zip(names, entries))
    head = b"PFH4" + struct.pack("<6I", ptype, 0, 0, len(entries), len(idx), int(time.time() if stamp is None else stamp))
    with open(path, "wb") as f:
        f.write(head + idx + b"".join(data for _i, data in entries))


def read_pack(path):
    """(type, [(inner path, bytes)]) of a PFH4 pack without flags; ValueError when the layout does not add up."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:4] != b"PFH4":
        raise ValueError("not a PFH4 pack")
    ptype, pfc, pfs, n, isz, _ts = struct.unpack("<6I", d[4:28])
    if ptype & ~0xF or pfc or pfs:
        raise ValueError("unsupported pack flags or dependencies (type %x, pf %d)" % (ptype, pfc))
    p, ents = 28, []
    while p < 28 + isz:
        size = struct.unpack_from("<I", d, p)[0]
        p += 4
        e = d.index(b"\0", p)
        ents.append((d[p:e].decode("ascii"), size))
        p = e + 1
    if len(ents) != n:
        raise ValueError("index count %d, header %d" % (len(ents), n))
    off, out = 28 + isz, []
    for name, size in ents:
        out.append((name, d[off:off + size]))
        off += size
    if off != len(d):
        raise ValueError("data size mismatch (%d of %d bytes)" % (off, len(d)))
    return ptype, out


# ---------------------------------------------------------------------------------------------------------------
# sources
def vanilla_all_scripted(game=None):
    """(pack name, bytes) of the game's lua_scripts\\all_scripted.lua, read-only; (None, None) without the game."""
    try:
        import twai_mapfiles as MF
        import twai_paths as P
        game = game or P.game_dir()
        if not game:
            return None, None
        for pk in VANILLA_PACKS:
            data = MF.read_pack_file(os.path.join(game, "data", pk), VANILLA_INNER)
            if data:
                return pk, data
    except Exception:   # noqa: BLE001 - a missing game is not an error of the build
        pass
    return None, None


def split_all_scripted(data):
    """(vanilla part, added part) of twai_all_scripted.lua; (None, None) when the TWAI line is not the end."""
    if data is None or not data.endswith(ADDED):
        return None, None
    return data[:-len(ADDED)], ADDED


def make_all_scripted(game=None, target=None):
    pk, van = vanilla_all_scripted(game)
    if not van:
        print("No game pack with %s found (game folder?). Nothing written." % VANILLA_INNER)
        return 1
    target = target or os.path.join(CODE, "twai_all_scripted.lua")
    with open(target, "wb") as f:
        f.write(van + ADDED)
    print("written %s: %d B vanilla from %s + %d B TWAI" % (target, len(van), pk, len(ADDED)))
    return 0


def sources(code=CODE):
    """[(inner path, bytes)] in FILES order; raises OSError when a source is missing."""
    out = []
    for inner, src in FILES:
        with open(os.path.join(code, src), "rb") as f:
            out.append((inner, f.read()))
    return out


def personal_hits(data):
    """Personal strings in data: a user folder (not Public), this PC's user name or computer name (read at runtime)."""
    hits = []
    if USER_DIR.search(data):
        hits.append("user folder")
    low = data.lower()
    names = {"user name": os.environ.get("USERNAME") or os.environ.get("USER") or "",
             "computer name": os.environ.get("COMPUTERNAME", ""),
             "home folder name": os.path.basename(os.path.expanduser("~"))}
    seen = set()
    for what, val in names.items():
        key = val.lower().encode("utf-8", "ignore")
        if len(key) >= 3 and key not in seen and key in low:
            hits.append(what)
        seen.add(key)
    return hits


# ---------------------------------------------------------------------------------------------------------------
# build and check
def default_out(pack_dir=PACK_DIR):
    first = os.path.join(pack_dir, PACK_NAME)
    return first if not os.path.exists(first) else os.path.join(pack_dir, NEW_NAME)


def out_refused(path):
    """Reason text when the target folder is the game data folder (holds data.pack) or the file name has a space."""
    folder = os.path.dirname(os.path.abspath(path))
    if os.path.exists(os.path.join(folder, "data.pack")):
        return "the folder holds data.pack (game data folder); copy the pack there by hand"
    try:
        import twai_paths as P
        game = P.game_dir()
        if game and os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(
                os.path.join(game, "data"))):
            return "this is the game data folder; copy the pack there by hand"
    except Exception:   # noqa: BLE001
        pass
    if not path.lower().endswith(".pack"):
        return "the file name must end in .pack"
    return None


def check_pack(path, code=CODE, game=None):
    """Problem rows of a built pack (empty = good): readable, type mod, exact file list, bytes equal to the sources,
    no DeI scripting.lua, all_scripted.lua = vanilla + the TWAI line, no personal strings."""
    rows = []
    try:
        ptype, ents = read_pack(path)
    except (OSError, ValueError, struct.error) as e:
        return ["pack not readable: %s" % e]
    if ptype != PACK_TYPE:
        rows.append("pack type %d, not %d (mod)" % (ptype, PACK_TYPE))
    got = {n.lower(): b for n, b in ents}
    want = {i.lower(): b for i, b in sources(code)}
    if sorted(got) != sorted(want):
        rows.append("file list differs: extra %s, missing %s" % (sorted(set(got) - set(want)), sorted(set(want) - set(got))))
    for inner, data in want.items():
        if inner in got and got[inner] != data:
            rows.append("%s differs from its source (%d B, source %d B)" % (inner, len(got[inner]), len(data)))
    for bad in FORBIDDEN:
        if bad.lower() in got:
            rows.append("pack carries %s" % bad)
    van_part, _add = split_all_scripted(got.get(VANILLA_INNER.lower()))
    if van_part is None:
        rows.append("all_scripted.lua does not end with the TWAI line")
    else:
        _pk, van = vanilla_all_scripted(game)
        if van is not None and van_part != van:
            rows.append("all_scripted.lua: the part above the TWAI line is not the game's vanilla file")
    for name, data in ents:
        hits = personal_hits(data)
        if hits:
            rows.append("%s: personal strings (%s)" % (name, ", ".join(hits)))
    if personal_hits(os.path.basename(path).encode("utf-8", "ignore")):
        rows.append("pack file name holds a personal string")
    try:   # the project's own pack reader (twai_mapfiles / twai_packdump) must read it too
        import twai_mapfiles as MF
        info = MF.pack_info(os.path.abspath(path))
        if not info or info["type"] != PACK_TYPE or sorted(info["files"]) != sorted(MF.norm(i) for i in want):
            rows.append("twai_mapfiles.pack_info reads the pack differently")
    except ImportError:
        pass
    return rows


def build(out=None, code=CODE, game=None):
    """Builds the pack. Returns (path, problem rows, written); nothing is written when a source or the target is
    refused."""
    out = out or default_out()
    why = out_refused(out)
    if why:
        return out, ["refused %s: %s" % (out, why)], False
    try:
        ents = sources(code)
    except OSError as e:
        return out, ["source missing: %s" % e], False
    van_part, _add = split_all_scripted(dict(ents)[VANILLA_INNER])
    if van_part is None:
        return out, ["twai_all_scripted.lua does not end with the TWAI line (run --make-all-scripted)"], False
    _pk, van = vanilla_all_scripted(game)
    if van is not None and van_part != van:
        return out, ["twai_all_scripted.lua differs from the game's vanilla file (run --make-all-scripted)"], False
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    write_pack(out, ents)
    return out, check_pack(out, code, game), True


def main(argv):
    args = argv[1:]
    if "--make-all-scripted" in args:
        return make_all_scripted()
    if "--check" in args:
        path = args[args.index("--check") + 1]
        rows = check_pack(path)
    else:
        out = args[args.index("--out") + 1] if "--out" in args else None
        path, rows, written = build(out)
        if written:
            print("built %s" % path)
    try:
        _t, ents = read_pack(path)
        for name, data in ents:
            print("  %-36s %7d B" % (name, len(data)))
    except (OSError, ValueError, struct.error):
        pass
    for r in rows:
        print("PROBLEM " + r)
    print("OK, pack matches the sources" if not rows else "%d problem(s)" % len(rows))
    return len(rows)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
