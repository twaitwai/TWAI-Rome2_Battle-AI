"""twai_scriptdump.py - copies the game's own battle scripts and the siege tech files out of the Rome 2 packs into one
zip file (changes nothing in the packs). Written 2026-11-06 (siege package Z13s).

Why: the packs that hold them are too big for Claude to fetch (data.pack 1.4 GB, models2.pack 1.5 GB, limit 400 MB).
The scripts show which game functions the developers used for siege towers, ladders, rams and flaming missiles
(e3_carthage, sc_siege_of_carthage, script\\_lib); the tech files hold the wall pieces' collision and docking data.

Result: twai\\twai_dev\\data\\twai_scripts.zip (TWAI_DATA set by the .bat) (paths inside: <pack>/<path in the pack>, plus _list.txt).
Start: twai_scriptdump.bat
"""
import os
import re
import struct
import sys
import zipfile

import twai_paths as P

GAME = P.game_dir()   # TWAI_GAME, config.json or Steam auto-detect

SCRIPT_PACKS = ("data.pack", "data_rome2.pack")
TECH_PACKS = ("models2.pack", "models2_rome2.pack")
SCRIPT_RX = [
    re.compile(r"^script\\_lib\\[^\\]+\.lua$"),
    re.compile(r"^script\\(e3_carthage|sc_siege_of_carthage|siege_equipment_testbed|settlement_testbed|"
               r"major_settlement_level_01|multiplayer_major_settlement_level_01|multiplayer_carthage_simple_layout|"
               r"pa_prologue_capua|tb_template_battle|ti_tigranocerta)\\[^\\]+\.(lua|xml)$"),
    re.compile(r"^lua_scripts\\(battle|all_scripted|autorun)[^\\]*\.lua$"),
]
TECH_RX = re.compile(r"^rigidmodels\\buildings\\[^\\]*(fort_|gateway|siege_|battering_ram|gallery|sambuca|tortoise)"
                     r"[^\\]*\\[^\\]+(_tech\.cs2\.parsed|_zone_tech\.xml)$")


def read_index(f):
    """PFH4 directory: list of (name, offset, size) and the end offset, or (None, 0)."""
    h = f.read(28)
    if h[:4] != b"PFH4":
        return None, 0
    typ, _npk, pki, nf, fi, _ts = struct.unpack("<6I", h[4:28])
    f.read(pki)
    idx = f.read(fi)
    for with_ts in (bool(typ & 0x40), not (typ & 0x40)):
        out, o, off = [], 0, 28 + pki + fi
        try:
            for _ in range(nf):
                size = struct.unpack_from("<I", idx, o)[0]
                o += 4 + (4 if with_ts else 0)
                e = idx.index(b"\0", o)
                out.append((idx[o:e].decode("latin1"), off, size))
                off += size
                o = e + 1
            if o == len(idx):
                return out, off
        except Exception:
            pass
    return None, 0


def wanted(pack, name):
    low = name.lower().replace("/", "\\")
    if pack in SCRIPT_PACKS:
        return any(rx.match(low) for rx in SCRIPT_RX)
    if pack in TECH_PACKS:
        return bool(TECH_RX.match(low))
    return False


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else GAME
    dst = P.data_path(game, "twai_scripts.zip", write=True)
    rows, total = [], 0
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for pack in SCRIPT_PACKS + TECH_PACKS:
            p = os.path.join(game, "data", pack)
            if not os.path.exists(p):
                print("%-22s missing" % pack)
                continue
            with open(p, "rb") as f:
                files, end = read_index(f)
                if not files:
                    print("%-22s directory not readable" % pack)
                    continue
                if end != os.path.getsize(p):
                    print("%-22s skipped: size does not match the directory" % pack)
                    continue
                take = [x for x in files if wanted(pack, x[0])]
                for name, off, size in take:
                    f.seek(off)
                    z.writestr(pack + "/" + name.replace("\\", "/"), f.read(size))
                    rows.append("%s\t%d\t%s" % (pack, size, name))
                    total += size
                print("%-22s %5d files" % (pack, len(take)))
        z.writestr("_list.txt", "\n".join(rows))
    print("\ndone: %d files, %.1f MB unpacked, zip %.1f MB: %s" % (len(rows), total / 1e6, os.path.getsize(dst) / 1e6, dst))
    return 0


if __name__ == "__main__":
    sys.exit(main())
