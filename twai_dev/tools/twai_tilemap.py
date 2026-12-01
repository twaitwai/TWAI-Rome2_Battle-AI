"""twai_tilemap.py - TR0b probe: reads terrain\\battles\\<campaign>\\tile_map.tiles (battle tile per tile_map pixel) and
the location table of locations.blm (reads only, changes nothing). The layout is partly decoded; the placement of
the tile hf detail inside a group is NOT validated (Nachtrag_TR0b). Nothing in the runtime uses this file.

tile_map.tiles (no header): layer 0 = W x H records of 16 bytes (row-major, row 0 = north), layer 1 the same, then
u32 name count and the names (u16 length + latin-1, terrain\\tiles\\battle\\<set>\\<size>). W, H from tile_map.index.
Record: @0 i32 a: >= 0 name index (the root of a group; index == count also occurs), < 0 = -(root cell + 1);
@4 u8 flags: 0x10 empty (sea) or the one-hot rotation 0x10 / 0x20 / 0x40 / 0x80 = root in the top left / top right /
bottom right / bottom left corner of its group; @5 u8: 0x07 land (layer 0), 0x03 (layer 1, 33976 cells, meaning
unknown); @6 u16, @8 u16: group origin (top left pixel); @10 u16: 65535, on roots a number (unknown, 362 around
Cosentia); @12 u32: byte 0 1..5 (climate?), byte 1 0..4 (variant aa, ab, ...?), byte 2 0..1 (unknown).
A group (all pixels with one root) is a full rectangle; its size often differs from the tile name size (a 4x4 tile in
a 2x3 group), so where the tile hf sits inside the group is open.

locations.blm: "BLMF", u32 version 7, u32 category count, u32 W, u32 H, then per category u16 length + name, u32 n,
n x 9 i32 (x0, y0, x1, y1, cx, cy in tile_map pixels, then 3 unknown), then W x H x 4 bytes (+104, not decoded).

Usage (game folder from twai_paths.game_dir()):
  python twai_tilemap.py check                 layout checks on the installed file
  python twai_tilemap.py at <lx> <ly> [radius] group map around a campaign logical position
  python twai_tilemap.py locations             categories of locations.blm
"""
import os
import string
import struct
import sys

import numpy as np

_CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "twai_mod", "code")
if os.path.isdir(_CODE) and _CODE not in sys.path:
    sys.path.insert(0, _CODE)
import twai_mapfiles as M  # noqa: E402

CAMPAIGN = "main_rome_map"
REC = np.dtype([("a", "<i4"), ("flags", "u1"), ("kind", "u1"), ("ox", "<u2"), ("oy", "<u2"), ("q", "<u2"),
                ("k", "<u4")])
ROT = {0x10: 0, 0x20: 1, 0x40: 2, 0x80: 3}
EMPTY = 0x10   # flags of a sea / empty cell (kind 0)
CORNER = {0: "LT", 1: "RT", 2: "RB", 3: "LB"}


def battle_file(game_dir, name, campaign=CAMPAIGN):
    return M.find_game_file(game_dir, "\\".join(("terrain", "battles", campaign, name)), ("terrain",))


def index_size(data):
    """(W, H) from tile_map.index (u32 version, W, H, chunk count)."""
    _v, w, h = struct.unpack_from("<3I", data, 0)
    return w, h


class TileMap:
    """Parsed tile_map.tiles: layers[0], layers[1] (W*H records), names, root (layer 0 root cell of every cell)."""

    def __init__(self, data, w, h):
        n = w * h
        if len(data) < 2 * n * 16 + 4:
            raise ValueError("tile_map.tiles: %d bytes for %dx%d" % (len(data), w, h))
        self.w, self.h = w, h
        self.layers = [np.frombuffer(data, REC, n, 0), np.frombuffer(data, REC, n, n * 16)]
        o = 2 * n * 16
        cnt = struct.unpack_from("<I", data, o)[0]
        o += 4
        self.names = []
        for _ in range(cnt):
            ln = struct.unpack_from("<H", data, o)[0]
            self.names.append(data[o + 2:o + 2 + ln].decode("latin-1"))
            o += 2 + ln
        if o != len(data):
            raise ValueError("tile_map.tiles: %d bytes left after the names" % (len(data) - o))
        a = self.layers[0]["a"].astype(np.int64)
        self.root = np.where(a < 0, -a - 1, np.arange(n))
        self._grp = {}

    def group(self, i):
        """(x0, y0, x1, y1) of the group of layer 0 cell i."""
        rt = int(self.root[i])
        if rt not in self._grp:
            L = self.layers[0]
            ox, oy = int(L["ox"][i]), int(L["oy"][i])
            x1, y1 = ox, oy
            while x1 + 1 < self.w and self.root[oy * self.w + x1 + 1] == rt:
                x1 += 1
            while y1 + 1 < self.h and self.root[(y1 + 1) * self.w + ox] == rt:
                y1 += 1
            self._grp[rt] = (ox, oy, x1, y1)
        return self._grp[rt]

    def cell(self, px, py):
        """Layer 0 info of tile_map pixel (px, py): tile name, rotation 0..3, variant byte, group, root."""
        i = py * self.w + px
        L = self.layers[0]
        rt = int(self.root[i])
        a, k = int(L["a"][rt]), int(L["k"][rt])
        land = int(L["kind"][i]) != 0
        return {"land": land, "name": self.names[a] if land and a < len(self.names) else None,
                "rot": ROT.get(int(L["flags"][rt]) & 0xF0), "var": (k >> 8) & 0xFF, "clim": k & 0xFF,
                "q": int(L["q"][rt]), "root": (rt % self.w, rt // self.w), "group": self.group(i) if land else None,
                "layer1": int(self.layers[1]["kind"][i]) != 0}

    def checks(self):
        """Layout facts on the whole layer 0: share of resolved pointers, origin equal to the root's, one-hot flags."""
        L = self.layers[0]
        n = self.w * self.h
        land = L["kind"] != 0
        ptr_ok = bool(((self.root >= 0) & (self.root < n)).all()) and bool((L["a"][self.root] >= 0).all())
        same = float(((L["ox"] == L["ox"][self.root]) & (L["oy"] == L["oy"][self.root]))[land].mean())
        fl = L["flags"][self.root][land]
        onehot = float(np.isin(fl, list(ROT)).mean())
        empty = bool((L["flags"][~land] == EMPTY).all())
        return {"pointers_resolve": ptr_ok, "origin_as_root": same, "onehot_rotation": onehot,
                "empty_flags": empty, "land_share": float(land.mean()), "names": len(self.names),
                "layer1_cells": int((self.layers[1]["kind"] != 0).sum())}


def read_tilemap(game_dir, campaign=CAMPAIGN):
    idx, data = battle_file(game_dir, "tile_map.index", campaign), battle_file(game_dir, "tile_map.tiles", campaign)
    if not idx or not data:
        return None
    return TileMap(data, *index_size(idx))


def read_locations(data):
    """{category: [(x0, y0, x1, y1, cx, cy, f6, f7, f8)]}, W, H, offset of the undecoded grid."""
    magic, _ver, ncat, w, h = struct.unpack_from("<4sIIII", data, 0)
    if magic != b"BLMF":
        raise ValueError("not a BLMF file")
    o, out = 20, {}
    for _ in range(ncat):
        ln = struct.unpack_from("<H", data, o)[0]
        name = data[o + 2:o + 2 + ln].decode("latin-1")
        o += 2 + ln
        n = struct.unpack_from("<I", data, o)[0]
        o += 4
        out[name] = [struct.unpack_from("<9i", data, o + 36 * i) for i in range(n)]
        o += 36 * n
    return out, w, h, o


def detail_raster(tmap, hf_of, qx0, qy0, w, h, f=4, conv="A", spp=128.0):
    """EXPERIMENTAL, not validated: tile hf metres on an LF window (cell (j, i) at LF (qx0 + i / f, qy0 + j / f)).
    The tile origin sits in the root corner, axes per conv ("A" rotation by the flag, "B" transposed, "N" none),
    128 hf samples per pixel, clamped at the tile edge. hf_of(name, variant) -> 2D array or None."""
    U, V = np.meshgrid(np.arange(w * f) / f + qx0, np.arange(h * f) / f + qy0)
    pxf, pyf = (U + 0.5) / M.LF_PER_PX, (V + 0.5) / M.LF_PER_PX
    px, py = np.floor(pxf).astype(int), np.floor(pyf).astype(int)
    tsel = {"A": (0, 1, 2, 3), "B": (5, 4, 7, 6), "N": (0, 0, 0, 0)}[conv]
    out = np.zeros(U.shape)
    for yy in range(py.min(), py.max() + 1):
        for xx in range(px.min(), px.max() + 1):
            c = tmap.cell(xx, yy)
            hf = hf_of(c["name"], c["var"]) if c["land"] and c["name"] else None
            if hf is None:
                continue
            m = (px == xx) & (py == yy)
            x0, y0, x1, y1 = c["group"]
            gw, gh = x1 - x0 + 1, y1 - y0 + 1
            lx, ly = pxf[m] - x0, pyf[m] - y0
            t = tsel[c["rot"] or 0]
            if t & 4:
                lx = gw - lx
            a, b = [(lx, ly), (ly, gw - lx), (gw - lx, gh - ly), (gh - ly, lx)][t & 3]
            out[m] = hf[np.clip((b * spp).astype(int), 0, hf.shape[0] - 1), np.clip((a * spp).astype(int), 0, hf.shape[1] - 1)]
    return out


def group_map(tmap, px, py, radius=6):
    """Text lines: one letter per group around a pixel (* = root cell), then the legend."""
    letters = string.ascii_letters + string.digits
    ids, lines = {}, []
    for y in range(py - radius, py + radius + 1):
        row = ""
        for x in range(px - radius, px + radius + 1):
            if not (0 <= x < tmap.w and 0 <= y < tmap.h):
                row += "  "
                continue
            i = y * tmap.w + x
            rt = int(tmap.root[i])
            if tmap.layers[0]["kind"][i] == 0:
                row += ". "
                continue
            ids.setdefault(rt, letters[len(ids) % len(letters)])
            row += ids[rt] + ("*" if rt == i else " ")
        lines.append("%4d %s" % (y, row))
    for rt, ch in ids.items():
        c = tmap.cell(rt % tmap.w, rt // tmap.w)
        nm = (c["name"] or "-").split("battle\\")[-1]
        lines.append("%s %s rot %s (root %s) var %d clim %d q %d group %s" % (ch, nm, c["rot"], CORNER.get(c["rot"]),
                                                                          c["var"], c["clim"], c["q"], c["group"]))
    return lines


def main(argv):
    import twai_paths
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    g = twai_paths.game_dir()
    if argv[0] == "locations":
        data = battle_file(g, "locations.blm")
        if not data:
            print("locations.blm not found")
            return 2
        cats, w, h, o = read_locations(data)
        print("locations.blm %dx%d, grid from offset %d (%d bytes, not decoded)" % (w, h, o, len(data) - o))
        for k, v in cats.items():
            print("  %-24s %6d  first %s" % (k, len(v), v[0] if v else "-"))
        return 0
    tm = read_tilemap(g)
    if tm is None:
        print("tile_map.tiles or tile_map.index not found")
        return 2
    if argv[0] == "check":
        for k, v in tm.checks().items():
            print("  %-18s %s" % (k, v))
        return 0
    if argv[0] == "at" and len(argv) >= 3:
        px, py = M.campaign_pixel(int(argv[1]), int(argv[2]))
        print("tile_map pixel (%d, %d), layer 0 groups:" % (px, py))
        for line in group_map(tm, px, py, int(argv[3]) if len(argv) > 3 else 6):
            print(line)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
