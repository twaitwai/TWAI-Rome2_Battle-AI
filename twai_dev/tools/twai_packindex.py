"""twai_packindex.py - lists the file names of all Rome 2 packs (directory only, reads no data).

Purpose (2026-11-05): find out whether the fixed city maps in the terrain packs bring pathfinding data
(street network, navigation mesh, AI hints), like the reference mod reads from memory.
Changes nothing. Writes into the game folder:
  twai_packindex.txt          all files: pack <TAB> size <TAB> path
  twai_packindex_karten.txt   only files in folders for battle maps, counted by folder and extension
Start: twai_packindex.bat (or python twai_packindex.py "<game folder>")
"""
import collections
import os
import struct
import sys

import twai_paths as P

GAME = sys.argv[1] if len(sys.argv) > 1 else P.game_dir()
MAPWORDS = ("battle", "settlement", "siege", "terrain", "tile", "path", "nav", "street", "ai_hint", "bmd")


def read_index(path):
    with open(path, "rb") as f:
        h = f.read(28)
        if h[:4] not in (b"PFH4", b"PFH5", b"PFH3"):
            return None, "not a PFH pack (%r)" % h[:4]
        typ, npk, pki, nf, fi, _ts = struct.unpack("<6I", h[4:28])
        if h[:4] == b"PFH5" and typ & 0x100:
            f.read(256)          # extended header
        f.read(pki)
        idx = f.read(fi)
    for with_ts in (bool(typ & 0x40), not (typ & 0x40)):
        out, o = [], 0
        try:
            for _ in range(nf):
                size = struct.unpack_from("<I", idx, o)[0]
                o += 4 + (4 if with_ts else 0)
                if h[:4] == b"PFH5":
                    o += 1       # compression byte
                e = idx.index(b"\0", o)
                out.append((idx[o:e].decode("latin1"), size))
                o = e + 1
            if o == len(idx):
                return out, None
        except Exception:
            pass
    return None, "directory not readable (type %s)" % hex(typ)


def main():
    packs = []
    for where in ("data", os.path.join("..", "..", "workshop", "content", "214950")):
        base = os.path.normpath(os.path.join(GAME, where))
        for root, _dirs, files in os.walk(base):
            packs += [os.path.join(root, n) for n in files if n.lower().endswith(".pack")]
    lines, sel = [], collections.Counter()
    for p in sorted(packs):
        files, err = read_index(p)
        name = os.path.basename(p)
        if err:
            lines.append("%s\t-\t%s" % (name, err))
            print("%-45s %s" % (name, err))
            continue
        print("%-45s %6d files" % (name, len(files)))
        for fn, size in files:
            lines.append("%s\t%d\t%s" % (name, size, fn))
            low = fn.lower().replace("\\", "/")
            if any(w in low for w in MAPWORDS) and "vegetation" not in low:
                parts = low.split("/")
                folder = "/".join(parts[:3]) if len(parts) > 3 else "/".join(parts[:-1])
                ext = parts[-1].split(".", 1)[1] if "." in parts[-1] else "(none)"
                sel[(name, folder, ext)] += 1
    with open(P.data_path(GAME, "twai_packindex.txt", write=True), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    with open(P.data_path(GAME, "twai_packindex_karten.txt", write=True), "w", encoding="utf-8") as f:
        for (pk, folder, ext), n in sorted(sel.items()):
            f.write("%s\t%s\t%s\t%d\n" % (pk, folder, ext, n))
    print("\ndone: twai_packindex.txt (%d lines), twai_packindex_karten.txt (%d groups)" % (len(lines), len(sel)))


if __name__ == "__main__":
    main()
