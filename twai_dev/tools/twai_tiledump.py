"""twai_tiledump.py - TR0 dev tool: battle terrain straight from the game packs (reads only, changes nothing).

Commands (game folder from twai_paths.game_dir()):
  python twai_tiledump.py show <tile folder>          analysis of one battle tile, e.g.
                                                      terrain\\tiles\\battle\\river_ford\\2x2_bl_rt_ford\\aa
  python twai_tiledump.py copy <out folder> <word>..  copies the small map files (height, water, ground types,
                                                      outlines, AI hints) of every tile folder whose path contains
                                                      all words, from the highest priority pack, flat into <out>
  python twai_tiledump.py at <x> <y> [campaign]       battle tile sets and LF height values around a campaign
                                                      logical position (twai_prebattle.txt logical_position_x/_y)
  python twai_tiledump.py effects                     ground effects of the active load order (used_mods.txt)
"""
import os
import sys

import twai_mapfiles as M
import twai_paths as P

SMALL = ("hf_height_map.data", "hf_water_map.data", "ground_types.dds", "terrain_outlines.xml",
         "ai_hint_polyline_marker.markers", "definition.xml")


def show(game, tile):
    t = M.read_tile(game, tile)
    if t is None:
        print("no height map for %s" % tile)
        return 1
    print("%s: %dx%d samples, %.1f m per sample" % (tile, t.w, t.h, t.cell))
    print("height min/max %.2f / %.2f m" % t.height.minmax())
    print("counts %s" % t.counts())
    print("peaks %s" % [(x, y, round(h, 1), round(r, 1)) for x, y, h, r in t.peaks()[:8]])
    step = max(1, t.w // 32)
    for y in range(0, t.h, step * 2):
        row = ""
        for x in range(0, t.w, step):
            i = y * t.w + x
            c = t.water_class(i)
            row += ("X" if t.blocked[i] else "~" if c == 2 else "f" if c == 1 else
                    "^" if t.slope[i] >= M.CLIFF_SLOPE else "/" if t.slope[i] >= M.STEEP_SLOPE else ".")
        print(row)
    print("legend: ~ deep water, f shallow (ford), ^ cliff, / steep, X blocked outline, . open")
    return 0


def copy(game, out, words):
    words = [w.lower() for w in words]
    os.makedirs(out, exist_ok=True)
    done = set()
    n = 0
    for p in M.game_packs(game, ("tiles",)):
        for inner in M.pack_files(p, "terrain\\tiles\\battle\\"):
            leaf = inner.rsplit("\\", 1)[-1]
            if leaf not in SMALL or inner in done or not all(w in inner for w in words):
                continue
            done.add(inner)
            data = M.read_pack_file(p, inner)
            with open(os.path.join(out, inner.replace("\\", "__")), "wb") as f:
                f.write(data)
            n += 1
    print("%d files to %s" % (n, out))
    return 0


def at(game, x, y, campaign):
    ts = M.campaign_tilesets(game, x, y, campaign)
    print("tile sets around (%d, %d), pixel %s: %s" % (x, y, M.campaign_pixel(x, y),
                                                     sorted((ts or {}).items(), key=lambda kv: -kv[1])))
    lf = M.campaign_lf(game, x, y, campaign, radius_px=2)
    if lf is None:
        print("no LF height map")
        return 1
    lo, hi = lf.minmax()
    print("LF raw %d..%d (x 3000/65535 = %.0f..%.0f m, scale unconfirmed)" % (lo, hi, lo * 3000 / 65535.,
                                                                              hi * 3000 / 65535.))
    return 0


def effects(game):
    e = M.ground_effects(game, cache_file=None)
    if e is None:
        print("no game packs found")
        return 1
    print("active packs: %s" % ", ".join(e["packs"]))
    print("rows from: %s" % e["from"])
    for g in sorted(e["stat"]):
        print("  %-14s %s" % (g, ", ".join("%s %.2f" % kv for kv in sorted(e["stat"][g].items()))))
    for c in sorted(e["move"]):
        print("  move %-11s %s" % (c, ", ".join("%s %.2f" % kv for kv in sorted(e["move"][c].items()))))
    return 0


def main(argv):
    game = P.game_dir()
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd == "show" and len(argv) > 1:
        return show(game, argv[1])
    if cmd == "copy" and len(argv) > 2:
        return copy(game, argv[1], argv[2:])
    if cmd == "at" and len(argv) > 2:
        return at(game, int(argv[1]), int(argv[2]), argv[3] if len(argv) > 3 else "main_rome_map")
    if cmd == "effects":
        return effects(game)
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
