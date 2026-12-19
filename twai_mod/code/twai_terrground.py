"""twai_terrground.py - TERR2c (owner 30.11.): ground types, water and fords of the game's battle tiles on the exact
TERR2 frame, for every level without Claude (forest, roads, mud, sand, scrub, rock, snow, deep and shallow water).

Source (research 30.11., Nachtrag_TERR2c): terrain\\battles\\<folder>\\tile_map.tiles (no header): layer 0 = W x H
records of 16 bytes, row-major, row 0 north (W, H from tile_map.index), then a second layer, then u32 name count and
the names (u16 length + text, terrain\\tiles\\battle\\<set>\\<size>). Record: @0 i32 a (root cell: the 1-based name
index; other cells: -(root + 1)), @4 u8 flags (rotation, one-hot 0x10 / 0x20 / 0x40 / 0x80 = 0 / 1 / 2 / 3 quarter
turns clockwise), @5 u8 kind (0 = no tile), @6 u16 and @8 u16 the group origin (top left pixel), @12 u32 (byte 1 =
variant: index into the sorted variant folders of the tile). The tile name "WxH" is its size in tile map pixels
(256 m each, TILE_SPP samples of 2 m per pixel); rotations 1 and 3 swap it.
TERR2ATT (17.12.): Attila writes 20 byte records (tile_map.index version 9; @12 and @16 two f32, the LF range under
the tile) and its names end in the variant folder (terrain\\tiles\\battle\\<set>\\<size>\\<variant>). The record size
is the one of REC_SIZES whose name table ends exactly at the file end (Rome II: 16, Attila: 20); a 16 byte read of an
Attila file found 0 tiles, so the heights had no tile detail (Attila rugged tiles carry up to 148 m).
Placement (proof on 7 battle segments of 4 places, all four rotations: the game height = LF + tile hf to 0.06 to 0.12 m
rms against the live unit heights; the same rule joins roads and rivers across tile borders): the tile image
(ground_types.dds, hf maps; row 0 = top of the file) is flipped top to bottom (its row 0 is the south edge), turned
the flag's quarter turns clockwise and laid on the group from its origin. A battle point (x east, z north) lies at
tile map pixel (px + x / 256, py - z / 256), (px, py) the TERR2 centre (twai_battlemap).
Errors found on the way: TR0b read the name index 0-based (one name off: that is why the group sizes never matched
the tile sizes and the tile detail never fitted).
Per map cell (the TERR2 heights grid: MAP_CELL_M cells, row 0 north) SUB x SUB ground samples of 2 m vote: water
(enum 6 deep_water, enum 7 under the water map = shallow_water) from WATER_MIN samples, a road or wooden floor (bridge
deck) from LINE_MIN samples (thin lines), else the most frequent type. Enum 7 without water is rock. Cells of no tile
(sea or a missing file) stay unknown (None).
Crossings for RIV1: blocks of CROSS_BLOCK x CROSS_BLOCK cells with a FORD_SHARE share of shallow water (ford) or at
least BRIDGE_MIN wooden floor cells next to deep water (bridge).
Hooks: twai_battlemap.load (attach in the background load), BattleMapSource (ground, water and crossings from here
when there is no Claude map: the vision map wins), twai_battlemap._update (one log line), twai_terrain.terrain_text
(no E306 when the game map is expected). Switch TERR2C_ON. Never raises (tile.terr2c_why says why there is no layer).
Houses and blocked ground stay unknown (building_list and the outline meaning are not decoded).
"""
import math
import os
import struct

import twai_mapfiles as M

TERR2C_ON = True       # TERR2c (owner wish: every new switch on)

PX_M = 256.0           # metres per tile map pixel (TERR2: 4 LF samples of 64 m)
TILE_SPP = 128         # tile samples per tile map pixel (2 m; a 4x4 tile has 513 hf samples, 512 ground cells)
SUB = 4                # ground samples per map cell side (8 m cell -> 4 x 4 samples of 2 m)
WATER_MIN = 8          # of SUB * SUB samples: water from this many (guessed: half the cell)
LINE_MIN = 6           # of SUB * SUB samples: road or wooden floor from this many (guessed: roads are 6 to 10 m wide)
WET_EPS_M = 0.05       # water surface this far above the tile ground counts as water (twai_mapfiles.WATER_EPS_M)
CROSS_BLOCK = 8        # crossing blocks of this many cells (64 m)
FORD_SHARE = 0.2       # shallow water share of a block that makes a ford (twai_terrainmap.GameSource.crossings)
BRIDGE_MIN = 3         # wooden floor cells of a block next to deep water that make a bridge
CACHE_TILES = 64       # tile images kept in memory
SHALLOW = 13           # cell code of enum 7 under water (shallow_water)
UNKNOWN = -1
# ground_types.enum_value of the base game and DeI (db ground_types); the load order's names win (effects)
GROUND_DEFAULT = {0: "forest", 1: "grass", 2: "mud", 3: "sand", 4: "scrub", 6: "deep_water", 7: "rock", 8: "road",
                  9: "wooden_floor", 10: "snow", 12: "sharp_stones", SHALLOW: "shallow_water"}
ROT = {0x10: 0, 0x20: 1, 0x40: 2, 0x80: 3}
REC_SIZES = (16, 20)   # TERR2ATT: tile_map.tiles record bytes (Rome II 16, Attila 20); the first is the fallback
VAR_IN_NAME = {16: False, 20: True}   # TERR2ATT: names end in the variant folder (Attila) instead of byte 1 of @12
BS = chr(92)
_LAYOUT = {}           # TERR2ATT: (pack, offset, size) -> record bytes of a tile_map.tiles
_INDEX = {}            # game_dir -> {tile folder: sorted variant folders}
_IMG = {}              # (game_dir, name, variant, what) -> array or None
_ROWS = {}             # cache of tile map windows: (game_dir, folder, y0, y1) -> window


def _np():
    import numpy as np
    return np


# ---------------------------------------------------------------- tile map window (seek, a few rows only)

def _entry(game_dir, inner, prefixes=("terrain",)):
    """(pack path, offset, size) of a file in the highest game pack that has it, else None."""
    inner = M.norm(inner)
    for p in M.game_packs(game_dir, prefixes):
        info = M.pack_info(p)
        hit = info and info["files"].get(inner)
        if hit:
            return p, hit[0], hit[1]
    return None


def _rec_dtype(size=16):
    np = _np()
    f = [("a", "<i4"), ("flags", "u1"), ("kind", "u1"), ("ox", "<u2"), ("oy", "<u2"), ("q", "<u2"), ("k", "<u4")]
    if size == 20:   # TERR2ATT: Attila, @12 and @16 are f32 (the LF range under the tile)
        f.append(("k2", "<u4"))
    return np.dtype(f)


def names_end(data):
    """TERR2ATT: byte offset where the name table at the start of data ends, None when it runs past the data."""
    if len(data) < 4:
        return None
    cnt, o = struct.unpack_from("<I", data, 0)[0], 4
    for _ in range(cnt):
        if o + 2 > len(data):
            return None
        o += 2 + struct.unpack_from("<H", data, o)[0]
    return o if o <= len(data) else None


def rec_size(f, off, size, w, h):
    """TERR2ATT: record bytes of a tile_map.tiles (open file f, entry at off): the REC_SIZES entry whose name table ends
    exactly at the file end, else REC_SIZES[0] (the old reading). The biggest first: its name table is the short tail."""
    key = (getattr(f, "name", ""), off, size, w, h)
    if key not in _LAYOUT:
        _LAYOUT[key] = REC_SIZES[0]
        for rs in sorted(REC_SIZES, reverse=True):
            o = 2 * w * h * rs
            if o + 4 <= size:
                f.seek(off + o)
                if names_end(f.read(size - o)) == size - o:
                    _LAYOUT[key] = rs
                    break
    return _LAYOUT[key]


def read_names(data):
    """Tile folder names of the name table (u32 count, then u16 length + text each)."""
    cnt = struct.unpack_from("<I", data, 0)[0]
    o, out = 4, []
    for _ in range(cnt):
        ln = struct.unpack_from("<H", data, o)[0]
        out.append(data[o + 2:o + 2 + ln].decode("latin-1"))
        o += 2 + ln
    return out


def read_window(game_dir, folder, x0, y0, x1, y1):
    """(window, why): the layer 0 records of tile map rows y0..y1 (whole rows), the root records of their groups and
    the name table, read by seek from the pack (about 33 KB per row). window {"w", "h", "y0", "rows", "roots", "names"}."""
    base = BS.join(("terrain", "battles", folder, ""))
    idx, til = _entry(game_dir, base + "tile_map.index"), _entry(game_dir, base + "tile_map.tiles")
    if not idx or not til:
        return None, "no tile_map.index or tile_map.tiles of %s in the game packs" % folder
    np = _np()
    with open(idx[0], "rb") as f:
        f.seek(idx[1])
        _v, w, h = struct.unpack("<3I", f.read(12))
    if til[2] < 2 * w * h * 16 + 4:
        return None, "tile_map.tiles of %s too small for %d x %d" % (folder, w, h)
    y0, y1 = max(0, y0), min(h - 1, y1)
    if x0 < 0 or x1 >= w or y0 > y1:
        return None, "battle at the edge of the tile map"
    key = (game_dir, folder, x0, y0, x1, y1)
    if key in _ROWS:
        return _ROWS[key], ""
    with open(til[0], "rb") as f:
        rs = rec_size(f, til[1], til[2], w, h)   # TERR2ATT: 16 (Rome II) or 20 (Attila) bytes per record
        rec = _rec_dtype(rs)
        f.seek(til[1] + rs * w * y0)
        rows = np.frombuffer(f.read(rs * w * (y1 - y0 + 1)), rec)
        cols = rows.reshape(y1 - y0 + 1, w)[:, x0:x1 + 1].ravel()
        a = cols["a"].astype(np.int64)
        land = cols["kind"] != 0
        cell = (np.arange(y0, y1 + 1)[:, None] * w + np.arange(x0, x1 + 1)[None, :]).ravel()
        need = set(np.where(a < 0, -a - 1, cell)[land].tolist())
        roots = {}
        for g in sorted(need):
            if y0 <= g // w <= y1:
                roots[g] = rows[g - w * y0]
            else:   # the root of a big group lies outside the rows: one record by seek
                f.seek(til[1] + rs * g)
                roots[g] = np.frombuffer(f.read(rs), rec)[0]
        f.seek(til[1] + 2 * w * h * rs)
        names = read_names(f.read(til[2] - 2 * w * h * rs))
    win = {"w": w, "h": h, "x0": x0, "x1": x1, "y0": y0, "y1": y1, "rows": rows, "roots": roots, "names": names,
           "folder": folder, "rec": rs, "var_in_name": VAR_IN_NAME.get(rs, False)}
    if len(_ROWS) > 8:
        _ROWS.clear()
    _ROWS[key] = win
    return win, ""


def group(win, X, Y):
    """Tile of tile map pixel (X, Y) of the window: {"name", "size" (w, h) in pixels, "rot", "ox", "oy", "var",
    "root"}, or None (no tile: sea, or outside the window)."""
    if not (win["y0"] <= Y <= win["y1"]) or not (0 <= X < win["w"]):
        return None
    r = win["rows"][(Y - win["y0"]) * win["w"] + X]
    if r["kind"] == 0:
        return None
    a = int(r["a"])
    root = -a - 1 if a < 0 else Y * win["w"] + X
    rr = win["roots"].get(root)
    if rr is None:
        return None
    n = int(rr["a"])
    if not 1 <= n <= len(win["names"]):
        return None
    name = win["names"][n - 1]   # 1-based (TERR2c; TR0b read it 0-based)
    if win.get("var_in_name"):   # TERR2ATT: Attila names end in the variant folder (str var, see _variant)
        name, _s, var = name.rpartition(BS)
    else:
        var = (int(rr["k"]) >> 8) & 0xFF
    size = _size(name)
    if size is None:
        return None
    return {"name": name, "size": size, "rot": ROT.get(int(rr["flags"]) & 0xF0, 0), "ox": int(rr["ox"]),
            "oy": int(rr["oy"]), "var": var, "root": root}


def _size(name):
    tail = name.rsplit(BS, 1)[-1]
    head = tail.split("_", 1)[0]
    if "x" not in head:
        return None
    a, _x, b = head.partition("x")
    try:
        return int(a), int(b)
    except ValueError:
        return None


# ---------------------------------------------------------------- placement

def tile_uv(g, PX, PY, spp=TILE_SPP):
    """Tile image coordinates (u column, v row of the file, in samples) of tile map pixel coordinates (arrays): the
    inverse of flip top to bottom, then g["rot"] quarter turns clockwise, laid from the group origin."""
    np = _np()
    sw, sh = g["size"]
    k = g["rot"] % 4
    gw, gh = (sw, sh) if k % 2 == 0 else (sh, sw)
    u = (np.asarray(PX, float) - g["ox"]) * spp
    v = (np.asarray(PY, float) - g["oy"]) * spp
    wc, hc = gw * spp, gh * spp
    for _ in range(k):   # undo one clockwise turn (u, v) -> (H - v, u)
        u, v = v, wc - u
        wc, hc = hc, wc
    return u, sh * spp - v


def tile_index(game_dir):
    """{tile folder (lower case): sorted variant folders} of the tiles packs (cached per game folder)."""
    hit = _INDEX.get(game_dir)
    if hit is not None:
        return hit
    out = {}
    for p in M.game_packs(game_dir, ("tiles", "terrain")):
        info = M.pack_info(p)
        for f in (info["files"] if info else ()):
            if f.startswith("terrain\\tiles\\battle\\") and f.endswith(("\\ground_types.dds", "\\hf_height_map.data")):
                parts = f.split(BS)
                out.setdefault(BS.join(parts[:-2]), set()).add(parts[-2])
    out = {k: sorted(v) for k, v in out.items()}
    _INDEX[game_dir] = out
    return out


def _variant(game_dir, name, var):
    vs = tile_index(game_dir).get(M.norm(name))
    if not vs:
        return None
    if isinstance(var, str):   # TERR2ATT: the variant folder named in the tile map (Attila)
        return var.lower() if var.lower() in vs else None
    return vs[var] if var < len(vs) else vs[0]


def _img(game_dir, name, var, what):
    """Tile image: "ground" (uint8 [v, u]), "hf" and "water" (float32 [v, u], CHMF), None when missing."""
    key = (game_dir, M.norm(name), var, what)
    if key in _IMG:
        return _IMG[key]
    v = _variant(game_dir, name, var)
    out = None
    if v is not None:
        base = M.norm(name) + BS + v + BS
        fn = {"ground": "ground_types.dds", "hf": "hf_height_map.data", "water": "hf_water_map.data"}[what]
        b = M.find_game_file(game_dir, base + fn)
        try:
            out = _decode(b, what) if b else None
        except (ValueError, struct.error, IndexError):
            out = None
    if len(_IMG) >= CACHE_TILES:
        _IMG.clear()
    _IMG[key] = out
    return out


def _decode(b, what):
    np = _np()
    if what == "ground":
        if b[:4] != b"DDS " or struct.unpack_from("<I", b, 88)[0] != 8:
            return None
        h, w = struct.unpack_from("<2I", b, 12)
        return np.frombuffer(b, np.uint8, w * h, 128).reshape(h, w)
    c = M.Chmf(b)
    out = np.zeros((c.height, c.width), np.float32)
    for sec in c.sections:
        q = np.asarray(c.section_q(sec), np.float64).reshape(sec["h"], sec["w"])
        out[sec["y"]:sec["y"] + sec["h"], sec["x"]:sec["x"] + sec["w"]] = c.fmin + (c.fmax - c.fmin) * q / 65535.0
    return out


def _at(a, u, v):
    """Nearest-cell values of an image at tile coordinates (clipped to the image)."""
    np = _np()
    iu = np.clip(np.floor(u).astype(int), 0, a.shape[1] - 1)
    iv = np.clip(np.floor(v).astype(int), 0, a.shape[0] - 1)
    return a[iv, iu]


def tile_codes(g, u, v, img):
    """Ground codes of the samples of one tile: the enum, SHALLOW for enum 7 under the water map; UNKNOWN without a
    ground image. img(what) -> array or None."""
    np = _np()
    gr = img("ground")
    if gr is None:
        return np.full(np.shape(u), UNKNOWN, np.int16)
    codes = _at(gr, u * gr.shape[1] / (g["size"][0] * TILE_SPP), v * gr.shape[0] / (g["size"][1] * TILE_SPP)).astype(np.int16)
    seven = codes == 7
    if seven.any():
        wa = img("water")
        hf = img("hf") if wa is not None else None
        if wa is not None and hf is not None:
            uu, vv = u[seven], v[seven]
            sw = _at(wa, uu * (wa.shape[1] - 1) / (g["size"][0] * TILE_SPP), vv * (wa.shape[0] - 1) / (g["size"][1] * TILE_SPP))
            sh = _at(hf, uu * (hf.shape[1] - 1) / (g["size"][0] * TILE_SPP), vv * (hf.shape[0] - 1) / (g["size"][1] * TILE_SPP))
            wet = (sw > M.NO_WATER) & (sw - sh > WET_EPS_M)
            c7 = codes[seven]
            c7[wet] = SHALLOW
            codes[seven] = c7
    return codes


def tile_hf(g, u, v, img):
    """Tile detail heights (m, bilinear) at tile coordinates; NaN without an hf map. Height = LF + this (proof)."""
    np = _np()
    a = img("hf")
    if a is None:
        return np.full(np.shape(u), np.nan)
    uu = np.clip(np.asarray(u, float), 0, a.shape[1] - 1.001)
    vv = np.clip(np.asarray(v, float), 0, a.shape[0] - 1.001)
    iu, iv = np.floor(uu).astype(int), np.floor(vv).astype(int)
    fu, fv = uu - iu, vv - iv
    return ((a[iv, iu] * (1 - fu) + a[iv, iu + 1] * fu) * (1 - fv) +
            (a[iv + 1, iu] * (1 - fu) + a[iv + 1, iu + 1] * fu) * fv)


def sample(win, PX, PY, fn, img_of):
    """Values of fn (tile_codes or tile_hf) at tile map pixel coordinates (flat arrays), group by group.
    img_of(name, var) -> img(what)."""
    np = _np()
    PX, PY = np.asarray(PX, float), np.asarray(PY, float)
    out = np.full(PX.shape, UNKNOWN if fn is tile_codes else np.nan, np.int16 if fn is tile_codes else float)
    ix, iy = np.floor(PX).astype(int), np.floor(PY).astype(int)
    if not ix.size:
        return out, []
    xa, ya = int(ix.min()), int(iy.min())
    lut = np.full((int(iy.max()) - ya + 1, int(ix.max()) - xa + 1), -1, int)   # pixel -> group number
    groups, num = [], {}
    for Y in range(ya, ya + lut.shape[0]):
        for X in range(xa, xa + lut.shape[1]):
            g = group(win, X, Y)
            if g is not None:
                if g["root"] not in num:
                    num[g["root"]] = len(groups)
                    groups.append(g)
                lut[Y - ya, X - xa] = num[g["root"]]
    gi = lut[iy - ya, ix - xa]
    for k, g in enumerate(groups):
        m = gi == k
        if m.any():
            u, v = tile_uv(g, PX[m], PY[m])
            out[m] = fn(g, u, v, img_of(g["name"], g["var"]))
    return out, groups


# ---------------------------------------------------------------- the ground layer of a battle

class Layer:
    """Ground codes per map cell (n x n, row 0 north, the TERR2 heights grid) and the crossings."""

    def __init__(self, codes, n, cell, half, info):
        self.codes, self.n, self.cell, self.half, self.info = codes, n, cell, half, info
        self._cross = None

    def code(self, x, z):
        ix = int(math.floor((x + self.half) / self.cell))
        iy = int(math.floor((self.half - z) / self.cell))
        if 0 <= ix < self.n and 0 <= iy < self.n:
            return int(self.codes[iy * self.n + ix])
        return UNKNOWN

    def ground(self, x, z, eff=None):
        c = self.code(x, z)
        return None if c == UNKNOWN else name_of(c, eff)

    def water(self, x, z):
        c = self.code(x, z)
        return None if c == UNKNOWN else "deep" if c == 6 else "ford" if c == SHALLOW else "none"

    def crossings(self):
        if self._cross is None:
            self._cross = crossings(self.codes, self.n, self.cell, self.half)
        return self._cross

    def shares(self):
        """{name: share of the known cells}, biggest first."""
        cnt = {}
        for c in self.codes:
            cnt[int(c)] = cnt.get(int(c), 0) + 1
        known = sum(v for k, v in cnt.items() if k != UNKNOWN) or 1
        out = {}
        for k, v in cnt.items():
            if k != UNKNOWN:
                nm = name_of(k) or "other"   # enum values without a ground_types name (5 at Cosentia)
                out[nm] = out.get(nm, 0.0) + v / known
        return dict(sorted(out.items(), key=lambda t: -t[1]))


def name_of(code, eff=None):
    """Ground type name of a cell code (the load order's ground_types names when known)."""
    names = ((eff or {}).get("enum") or {}).get(7 if code == SHALLOW else code) or []
    if names:
        if code == SHALLOW:
            wet = [n for n in names if "water" in n]
            if wet:
                return wet[0]
        else:
            dry = [n for n in names if "water" not in n or code == 6]
            if dry:
                return dry[0]
    return GROUND_DEFAULT.get(code)


def vote(sub):
    """Cell codes from the sub-sample codes (array [cells, SUB * SUB])."""
    np = _np()
    cnt = np.stack([(sub == c).sum(axis=1) for c in range(SHALLOW + 1)], axis=1)
    unk = (sub == UNKNOWN).sum(axis=1)
    out = np.argmax(cnt, axis=1).astype(np.int16)
    for c in (8, 9):   # thin lines first ...
        out = np.where(cnt[:, c] >= LINE_MIN, c, out)
    wet = cnt[:, 6] + cnt[:, SHALLOW]   # ... water over them
    out = np.where(wet >= WATER_MIN, np.where(cnt[:, 6] >= cnt[:, SHALLOW], 6, SHALLOW), out)
    return np.where(unk * 2 > sub.shape[1], UNKNOWN, out).astype(np.int16)


def crossings(codes, n, cell, half):
    """RIV1 crossings [{"pos", "kind", "width"}] from the cell codes (fords and bridges, one per block)."""
    np = _np()
    a = np.asarray(codes).reshape(n, n)
    b = CROSS_BLOCK
    out = []
    for by in range(0, n, b):
        for bx in range(0, n, b):
            blk = a[by:by + b, bx:bx + b]
            ring = a[max(0, by - b):by + 2 * b, max(0, bx - b):bx + 2 * b]
            for kind, mask, ok in (("ford", blk == SHALLOW, (blk == SHALLOW).mean() > FORD_SHARE),
                                   ("bridge", blk == 9, (blk == 9).sum() >= BRIDGE_MIN and (ring == 6).sum() >= BRIDGE_MIN)):
                if ok:
                    iy, ix = np.nonzero(mask)
                    out.append({"pos": (-half + (bx + ix.mean() + 0.5) * cell, half - (by + iy.mean() + 0.5) * cell),
                                "kind": kind, "width": b * cell})
    return out


def build(win, plan, n, cell, half, img_of):
    """Layer of the battle map grid: n x n cells of cell metres over +-half around the centre (px, py) of the plan."""
    np = _np()
    c = (np.arange(n * SUB) + 0.5) * (cell / SUB) - half
    X, Z = np.meshgrid(c, -c)                       # fine sample (j, i): x = c[i], z = -c[j] (row 0 north)
    PX = plan["px"] + X.ravel() / PX_M
    PY = plan["py"] - Z.ravel() / PX_M
    codes, groups = sample(win, PX, PY, tile_codes, img_of)
    sub = codes.reshape(n, SUB, n, SUB).transpose(0, 2, 1, 3).reshape(n * n, SUB * SUB)
    names = sorted({g["name"].split("battle" + BS)[-1] for g in groups})
    return Layer(vote(sub).tolist(), n, cell, half, {"groups": len(groups), "tiles": names, "folder": plan["folder"]})


def _img_of(game_dir):
    return lambda name, var: (lambda what: _img(game_dir, name, var, what))


def window_for(game_dir, plan, half):
    """Tile map window of the battle (the rows the map covers plus one)."""
    r = half / PX_M
    return read_window(game_dir, plan["folder"], int(math.floor(plan["px"] - r)) - 1, int(math.floor(plan["py"] - r)) - 1,
                       int(math.floor(plan["px"] + r)) + 1, int(math.floor(plan["py"] + r)) + 1)


def attach(game_dir, plan, tile, frame):
    """TERR2a load hook (background thread): tile.terr2c = Layer on the heights grid, else None and tile.terr2c_why."""
    tile.terr2c, tile.terr2c_why = None, "switch off"
    if not TERR2C_ON:
        return None
    import time
    t0 = time.time()
    try:
        half = -float(frame["x0"])
        n = tile.w
        win, why = window_for(game_dir, plan, half)
        if win is None:
            tile.terr2c_why = why
            return None
        lay = build(win, plan, n, float(frame["cell"]), half, _img_of(game_dir))
        lay.info["secs"] = time.time() - t0
        if all(c == UNKNOWN for c in lay.codes):
            tile.terr2c_why = "no ground types in the battle tiles (%d tiles)" % lay.info["groups"]
            return None
        tile.terr2c, tile.terr2c_why = lay, ""
        return lay
    except Exception as e:  # noqa: BLE001  (a broken file: no ground, heights stay)
        tile.terr2c_why = "%s: %s" % (type(e).__name__, e)
        return None


# ---------------------------------------------------------------- TR1 side

def layer(game_src):
    """The ground layer of a TR1 game source (twai_terrainmap.GameSource of a TERR2 map), else None."""
    return getattr(getattr(game_src, "t", None), "terr2c", None) if TERR2C_ON else None


def query(game_src, fn, x, z):
    """BattleMapSource without a Claude map: ground and water from the layer; house and blocked stay unknown."""
    lay = layer(game_src)
    if lay is None:
        return None
    if fn == "ground":
        return lay.ground(x, z, getattr(game_src, "eff", None))
    if fn == "water":
        return lay.water(x, z)
    return None


def cross(game_src):
    lay = layer(game_src)
    return lay.crossings() if lay is not None else []


def summary(tile):
    """One log line about the ground layer of a TERR2 map."""
    lay = getattr(tile, "terr2c", None)
    if lay is None:
        return "TERR2c: no ground from the game tiles (%s): ground only from Claude's map" % (
            getattr(tile, "terr2c_why", None) or "not built")
    sh = lay.shares()
    cr = lay.crossings()
    return "TERR2c: ground from the game tiles (%d tiles, %.2f s): %s; crossings %s" % (
        lay.info.get("groups", 0), lay.info.get("secs", 0.0),
        ", ".join("%s %.0f %%" % (k, 100 * v) for k, v in list(sh.items())[:6]),
        ", ".join("%s (%.0f, %.0f)" % (c["kind"], c["pos"][0], c["pos"][1]) for c in cr[:4]) or "none")


def why_text(game_src):
    """Ground part of the TR1 source text when there is no Claude map."""
    lay = layer(game_src)
    if lay is not None:
        return "from the game tiles (TERR2c)"
    return "unknown (no Claude map%s)" % ("; TERR2c: %s" % getattr(game_src.t, "terr2c_why", "")
                                          if TERR2C_ON and getattr(getattr(game_src, "t", None), "terr2c_why", "") else "")


def game_map_expected(game_dir, now=None, max_age=1800.0):
    """True when TERR2 and TERR2c can give heights and ground for the coming battle: a fresh twai_prebattle.txt of a
    land battle that is no siege, settlement, naval or ambush battle (the TERR2a rules without the save read)."""
    if not TERR2C_ON:
        return False
    try:
        import sys
        import time
        BM = sys.modules.get("twai_battlemap")
        if BM is None:
            import twai_battlemap as BM
        if not BM.TERR2_ON:
            return False
        kv, mt = BM.read_kv(os.path.join(game_dir, BM.PREBATTLE))
        if kv is None or (now or time.time()) - mt > max_age:
            return False
        t = kv.get("pb.battle_type") or ""
        if kv.get("pb.seige_battle") == "true" or kv.get("pb.naval_battle") == "true" or kv.get("pb.ambush_battle") == "true":
            return False
        return t.startswith("land_") and not BM._no_map_type(t)
    except Exception:  # noqa: BLE001
        return False
