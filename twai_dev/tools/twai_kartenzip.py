"""twai_kartenzip.py - packs twai_karten into a zip file in the game folder (changes nothing in the packs).

Reason: Claude can only fetch files up to 7 folders deep, the city maps are 8 deep.
Result: <game folder>\\twai\\data\\twai_karten.zip (without the data folder: <game folder>\\twai_karten.zip)
"""
import os
import sys
import zipfile

import twai_paths as P

GAME = P.game_dir()   # TWAI_GAME, config.json or Steam auto-detect


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else GAME
    src = P.data_path(game, "twai_karten")
    dst = P.data_path(game, "twai_karten.zip", write=True)
    if not os.path.isdir(src):
        print("twai_karten is missing, please run twai_mapdump.bat first")
        return 1
    n = 0
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for root, _d, files in os.walk(src):
            for name in files:
                p = os.path.join(root, name)
                z.write(p, os.path.relpath(p, src))
                n += 1
    print("done: %d files, %.1f MB in %s" % (n, os.path.getsize(dst) / 1e6, dst))
    return 0


if __name__ == "__main__":
    sys.exit(main())
