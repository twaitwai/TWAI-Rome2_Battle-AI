"""twai_packdump.py - pulls database tables and texts out of the Rome 2 packs (game and workshop mods).

Runs on the owner's PC with plain Python (no extra packages). Reads only the directory of each pack and
copies the files under db\\ and the matching text\\db\\*.loc into the folder twai_packdump in the game folder.
The big DeI packs (2 GB) stay on the PC this way; only the small tables are transferred.

Start (or double-click twai_packdump.bat):
    python twai_packdump.py
Options: --game <game folder> --workshop <workshop folder 214950> --out <target folder>
"""

import argparse
import json
import os
import struct
import sys
import time

import twai_paths as P

GAME = P.game_dir()   # TWAI_GAME, config.json or Steam auto-detect
# workshop mods: <steamapps>\workshop\content\214950 (the game folder is <steamapps>\common\Total War Rome II)
WORKSHOP = os.path.join(os.path.dirname(os.path.dirname(GAME)), "workshop", "content", "214950") if GAME else None

# Texts (.loc) only for these tables, otherwise it gets too big
LOC_WORDS = ("land_units", "unit_abilities", "unit_special_abilities", "unit_attributes", "character_skills",
             "character_trait", "trait", "effects", "ancillar", "melee_weapons", "missile_weapons",
             "unit_description", "names")

# Packs without tables (graphics, sound, maps): skipped to keep it fast
SKIP_PREFIX = ("models", "movies", "music", "sound", "terrain", "tiles", "blood", "local_en_shared")


def read_cstr(b, i):
    j = b.index(b"\0", i)
    return b[i:j].decode("latin-1"), j + 1


def pack_index(path):
    """Returns (entries, data_start). entries = [(path, offset, size)]. PFH4 (Rome 2)."""
    with open(path, "rb") as f:
        head = f.read(28)
        if len(head) < 28 or head[:4] not in (b"PFH4", b"PFH5"):
            raise ValueError("not a PFH4 pack: %r" % head[:4])
        ptype, pf_count, pf_size, file_count, file_size, _ts = struct.unpack("<6I", head[4:28])
        extra = 0
        if head[:4] == b"PFH5" and (ptype & 0x100):
            extra = 20
        f.seek(28 + extra)
        f.read(pf_size)   # list of dependent packs, not needed
        idx = f.read(file_size)
    total = os.path.getsize(path)
    data_start = 28 + extra + pf_size + file_size
    last_err = None
    # Try with and without a timestamp per file; the right variant is the one whose sizes add up exactly.
    for stamps in ((ptype & 0x40) != 0, not (ptype & 0x40) != 0):
        try:
            out, i, off = [], 0, data_start
            for _ in range(file_count):
                size = struct.unpack_from("<I", idx, i)[0]
                i += 4 + (4 if stamps else 0)
                if head[:4] == b"PFH5" and (ptype & 0x80):
                    i += 1   # compression flag
                name, i = read_cstr(idx, i)
                out.append((name.replace("\\", "/"), off, size))
                off += size
            if off == total:
                return out, data_start
            last_err = "sizes do not add up (%d instead of %d)" % (off, total)
        except (struct.error, ValueError) as e:
            last_err = str(e)
    raise ValueError(last_err)


def is_mod_pack(path):
    """Z30: the pack header says mod (3) or movie (4). Such a pack is never skipped by its name: a mod called
    "Terrain effects.pack" or "models_x.pack" in the data folder may hold battle tables."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
        return head[:3] == b"PFH" and (struct.unpack("<I", head[4:8])[0] & 0xF) in (3, 4)
    except (OSError, struct.error):
        return False


def wanted(name):
    low = name.lower()
    if low.startswith("db/"):
        return True
    if low.startswith("text/db/") and low.endswith(".loc"):
        return any(w in low for w in LOC_WORDS)
    return False


def find_packs(game, workshop):
    packs = []
    data = os.path.join(game, "data")
    for n in sorted(os.listdir(data)):
        if n.lower().endswith(".pack"):
            packs.append(("data", os.path.join(data, n)))
    if workshop and os.path.isdir(workshop):
        for d in sorted(os.listdir(workshop)):
            p = os.path.join(workshop, d)
            if os.path.isdir(p):
                for n in sorted(os.listdir(p)):
                    if n.lower().endswith(".pack"):
                        packs.append(("workshop/" + d, os.path.join(p, n)))
    return packs


def dump_one(where, path, out, verbose=True):
    """Dumps the tables and texts of one pack into <out>/<pack name>/. Returns the report record."""
    base = os.path.basename(path)
    rec = {"pack": base, "where": where, "size": os.path.getsize(path)}
    if where == "data" and base.lower().startswith(SKIP_PREFIX) and not is_mod_pack(path):
        rec["skipped"] = "graphics/sound only"
        return rec
    try:
        entries, _ = pack_index(path)
    except Exception as e:  # noqa
        rec["error"] = str(e)
        if verbose:
            print("ERROR", base, e)
        return rec
    take = [e for e in entries if wanted(e[0])]
    rec["files"] = len(entries)
    rec["taken"] = len(take)
    rec["bytes"] = sum(e[2] for e in take)
    if take:
        with open(path, "rb") as f:
            for name, off, size in take:
                dst = P.long_path(os.path.join(out, base, *name.split("/")))   # PACK2 fix: paths over 240 characters
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                f.seek(off)
                with open(dst, "wb") as g:
                    g.write(f.read(size))
    if verbose:
        print("%-60s %6d files, %5d taken, %8.1f KB" % (base[:60], len(entries), len(take), rec["bytes"] / 1024))
    return rec


def dump_packs(items, out):
    """AB1: dumps only the given packs [(where, path)]. A pack folder is first written next to the dump folder and
    then swapped in, so tables removed in an update do not survive. The records are merged into _bericht.json (the
    records of the other packs stay). Returns the records."""
    import shutil
    os.makedirs(out, exist_ok=True)
    root = os.path.normpath(out)
    tmp_root, old_root = root + "_tmp", root + "_old"   # outside the dump folder: never listed as a pack
    recs = []
    for where, path in items:
        base = os.path.basename(path)
        shutil.rmtree(P.long_path(tmp_root, force=True), ignore_errors=True)   # PACK2 fix: long file paths inside
        rec = dump_one(where, path, tmp_root, verbose=False)
        dst = os.path.join(out, base)
        if not rec.get("error"):
            shutil.rmtree(P.long_path(old_root, force=True), ignore_errors=True)
            if os.path.isdir(dst):
                os.makedirs(old_root, exist_ok=True)
                os.replace(dst, os.path.join(old_root, base))
            if os.path.isdir(os.path.join(tmp_root, base)):
                os.replace(os.path.join(tmp_root, base), dst)
        recs.append(rec)
    shutil.rmtree(P.long_path(old_root, force=True), ignore_errors=True)
    shutil.rmtree(P.long_path(tmp_root, force=True), ignore_errors=True)
    rp = os.path.join(out, "_bericht.json")
    try:
        with open(rp, "r", encoding="utf-8") as f:
            report = json.load(f)
    except (OSError, ValueError):
        report = {"packs": []}
    names = {r["pack"] for r in recs}
    report["packs"] = [r for r in report.get("packs", []) if r.get("pack") not in names] + recs
    report["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(rp + ".tmp", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    os.replace(rp + ".tmp", rp)
    return recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default=GAME)
    ap.add_argument("--workshop", default=WORKSHOP)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    out = args.out or P.data_path(args.game, "twai_packdump", write=True)
    os.makedirs(out, exist_ok=True)
    report = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "packs": []}
    t0 = time.time()
    for where, path in find_packs(args.game, args.workshop):
        report["packs"].append(dump_one(where, path, out))
    # Load order of the mods (mod manager), if present
    for cand in (os.path.join(os.environ.get("APPDATA", ""), "The Creative Assembly", "Rome2", "scripts", "user.script.txt"),
                 P.used_mods_path(args.game)):   # ATT64: newer of the two lists
        try:
            with open(cand, "r", encoding="utf-16" if cand.endswith("user.script.txt") else "utf-8", errors="replace") as f:
                report.setdefault("mod_lists", {})[cand] = f.read()
        except (OSError, UnicodeError):
            try:
                with open(cand, "r", encoding="utf-8", errors="replace") as f:
                    report.setdefault("mod_lists", {})[cand] = f.read()
            except OSError:
                pass
    with open(os.path.join(out, "_bericht.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("\nDone in %.0f s. Folder: %s" % (time.time() - t0, out))


if __name__ == "__main__":
    sys.exit(main())
