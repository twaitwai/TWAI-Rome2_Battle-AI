"""twai_mapdump.py - pulls the map data of the fixed city maps out of the Rome 2 packs (changes nothing).

Finding 2026-11-05 (twai_packindex.txt): Every city map is its own folder in
terrain\\tiles\\battle\\settlement_*\\<city>\\<size>\\ and brings along:
  building_list, building_list_sprawl     buildings with position (also walls, gates, towers?)
  terrain_outlines.xml, non_terrain_outlines.xml, go_outlines.xml   outlines (probably walkable and not walkable)
  capture_location_list.xml               capture points, including the main square
  ai_hint_polyline_*.markers              AI hints (probably paths and lines for the game AI)
  deployment_areas.xml, zones.xml         deployment zones
  loading_screen_radar.jpg                exactly the map image of the loading screen
Only these small files are copied, no images for terrain, trees or models.

Result: <game folder>\\twai_karten\\<pack>\\<path in the pack>  and  twai_karten\\_liste.txt
Start: twai_mapdump.bat   (with --felder also the tiles for field battles, a good 100 MB more)
REL2 (2026-11-29): --walls also writes twai_mauer_objekte.zip next to twai_karten (wall, tower and gate models of the
game packs models2.pack and models2_rome2.pack, filter twai_derived.wall_wanted, about 9 MB unpacked), --walls-only
writes only that zip. TWAI ships no game files: every player builds both from his own game.
"""
import os
import struct
import sys

import zipfile

import twai_derived as D   # REL2: wall model filter and zip name
import twai_paths as P

GAME = P.game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KEEP_NAMES = {"building_list", "building_list_sprawl", "loading_screen_radar.jpg", "definition.xml"}
KEEP_EXT = {"xml", "markers", "outlines"}
SKIP_WORDS = ("particle_emitter", "prop_marker", "point_light")


def read_index(f):
    h = f.read(28)
    if h[:4] != b"PFH4":
        return None, 0
    typ, npk, pki, nf, fi, _ts = struct.unpack("<6I", h[4:28])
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


def wanted(path, felder):
    low = path.lower().replace("/", "\\")
    if not low.startswith("terrain\\tiles\\battle\\"):
        return False
    if not felder and "\\settlement_" not in low:
        return False
    name = low.rsplit("\\", 1)[-1]
    if any(w in name for w in SKIP_WORDS):
        return False
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    return name in KEEP_NAMES or ext in KEEP_EXT or name.startswith("building_list")


def dump_walls(game, out_zip):
    """REL2: wall, tower and gate models of the game packs into out_zip (layout <pack>/<path>, _report.txt), written
    to a temp file first. Returns the number of model files (0: no pack found, no zip written)."""
    rows, taken = [], []
    for pk in D.WALL_PACKS:
        p = os.path.join(game, "data", pk)
        if not os.path.isfile(p):
            continue
        with open(p, "rb") as f:
            files, end = read_index(f)
            if not files or end != os.path.getsize(p):
                rows.append("%s unreadable" % pk)
                continue
            take = [x for x in files if D.wall_wanted(x[0])]
            rows.append("%s files=%d taken=%d" % (pk, len(files), len(take)))
            for name, off, size in take:
                f.seek(off)
                taken.append((pk + "/" + name.replace("\\", "/"), f.read(size)))
    if not taken:
        return 0
    os.makedirs(os.path.dirname(out_zip), exist_ok=True)
    with zipfile.ZipFile(out_zip + ".part", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("_report.txt", "\n".join(rows) + "\n")
        for n, data in taken:
            z.writestr(n, data)
    os.replace(out_zip + ".part", out_zip)
    return len(taken)


def main():
    game = next((a for a in sys.argv[1:] if not a.startswith("--")), GAME)
    felder = "--felder" in sys.argv
    out_root = P.data_path(game, "twai_karten", write=True)
    if "--walls" in sys.argv or "--walls-only" in sys.argv:   # REL2: wall models next to twai_karten
        zp = os.path.join(os.path.dirname(out_root), D.WALL_ZIP)
        n = dump_walls(game, zp)
        print("wall models: %d files in %s" % (n, zp) if n else "wall models: no models2 pack found, no zip")
        if "--walls-only" in sys.argv:
            return
    packs = []
    for where in ("data", os.path.join("..", "..", "workshop", "content", "214950")):
        base = os.path.normpath(os.path.join(game, where))
        for root, _d, files in os.walk(base):
            packs += [os.path.join(root, n) for n in files if n.lower().endswith(".pack")]
    rows, total = [], 0
    for p in sorted(packs):
        with open(p, "rb") as f:
            files, end = read_index(f)
            if not files:
                continue
            if end != os.path.getsize(p):
                print("%-40s skipped: size does not match the directory" % os.path.basename(p))
                continue
            take = [x for x in files if wanted(x[0], felder)]
            for name, off, size in take:
                f.seek(off)
                data = f.read(size)
                dst = os.path.join(out_root, os.path.basename(p), *name.replace("/", "\\").split("\\"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as g:
                    g.write(data)
                rows.append("%s\t%d\t%s" % (os.path.basename(p), size, name))
                total += size
            if take:
                print("%-40s %5d files" % (os.path.basename(p), len(take)))
    os.makedirs(out_root, exist_ok=True)
    with open(os.path.join(out_root, "_liste.txt"), "w", encoding="utf-8") as g:
        g.write("\n".join(rows))
    print("\ndone: %d files, %.1f MB in %s" % (len(rows), total / 1e6, out_root))


if __name__ == "__main__":
    main()
