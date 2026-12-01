"""twai_navaldump.py - copies the files that tell where ships can beach out of the Rome 2 tile packs (changes nothing).

Why (owner 09.11. 15:27): ships dock only at certain points, always a sand beach they run onto, like the dock points
of the walls. Candidates in the game data: the ground types (ground_types.dds: sand), the height map (hf_height_map.data:
where the shore rises out of the water) and the AI hint lines (ai_hint_polyline_marker.markers: type 19 beach landing,
36 beach to town, 39 ship deployment line) of the settlement tiles, plus the coast landing tiles (sea_coast_landing).
The packs are too big for Claude to fetch (0.7 to 2.3 GB), so this tool copies only these files, flat into one folder
(Claude fetches at most 7 folders deep): twai\\twai_dev\\data\\twai_naval\\<pack>__<path with __ instead of \\>.

Start: twai_navaldump.bat              (default: greek_port_a in all sizes and every sea_coast_landing tile)
       twai_navaldump.bat <word> ...   (only tile folders whose path contains one of the words, e.g. greek_port carthage)
"""
import os
import sys

import twai_paths as P
from twai_mapdump import read_index

GAME = P.game_dir()   # TWAI_GAME, config.json or Steam auto-detect
NAMES = {"ground_types.dds", "hf_height_map.data", "ai_hint_polyline_marker.markers",
         "ai_hint_polyline_list_marker.markers", "definition.xml", "go_outlines.xml", "terrain_outlines.xml"}
DEFAULT_WORDS = ("greek_port_a", "sea_coast_landing", "_tile_database\\sea_coast_landing")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    game = GAME
    if args and os.path.isdir(args[0]):
        game, args = args[0], args[1:]
    words = tuple(w.lower() for w in args) or DEFAULT_WORDS
    out_root = P.data_path(game, "twai_naval", write=True)
    os.makedirs(out_root, exist_ok=True)
    base = os.path.join(game, "data")
    packs = sorted(os.path.join(base, n) for n in os.listdir(base) if n.lower().startswith("tiles") and n.lower().endswith(".pack"))
    rows, total = [], 0
    for p in packs:
        with open(p, "rb") as f:
            files, end = read_index(f)
            if not files or end != os.path.getsize(p):
                print("%-25s skipped" % os.path.basename(p))
                continue
            n = 0
            for name, off, size in files:
                low = name.lower().replace("/", "\\")
                if not low.startswith("terrain\\tiles\\battle\\") or not any(w in low for w in words):
                    continue
                leaf = low.rsplit("\\", 1)[-1]
                if leaf not in NAMES and not leaf.endswith(".xml"):
                    continue
                f.seek(off)
                data = f.read(size)
                flat = os.path.basename(p) + "__" + name.replace("/", "\\").replace("\\", "__")
                with open(os.path.join(out_root, flat), "wb") as g:
                    g.write(data)
                rows.append("%s\t%d\t%s" % (os.path.basename(p), size, name))
                total += size
                n += 1
            if n:
                print("%-25s %5d files" % (os.path.basename(p), n))
    with open(os.path.join(out_root, "_liste.txt"), "w", encoding="utf-8") as g:
        g.write("\n".join(rows))
    print("\ndone: %d files, %.1f MB in %s" % (len(rows), total / 1e6, out_root))


if __name__ == "__main__":
    main()
