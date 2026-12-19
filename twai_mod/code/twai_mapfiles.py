"""twai_mapfiles.py - TR0: battle terrain and ground effects read from the game's own files (every level, no Claude).

Research, evidence and the TR1 plan: twai_dev/docs/Plan_TR.md. This module only reads; there is no tactician hook
yet (TR1 adds it).

What it reads:
  - CHMF height fields: hf_height_map.data and hf_water_map.data of a battle tile (terrain\\tiles\\battle\\...),
    lf_height_map.data of the campaign battle terrain (terrain\\battles\\<campaign>\\). Layout: header, a table of
    section rectangles, then per section (qmin, qmax, block count, data size, block offsets, data). A section is cut
    into 16x16 blocks, row-major, LSB-first bit packing, two codings: "packed" (first byte bit 7 set: bits =
    low nibble + 1, a u16 base unless bits is 16) and "palette" (bit 7 clear: first byte + 1 u16 entries, then
    indices). Height = fmin + (fmax - fmin) * (q - qmin) / (qmax - qmin).
  - ground_types.dds of a tile: 256x256 bytes, each the enum_value of the db table ground_types.
  - terrain_outlines.xml of a tile: closed outlines in sample units (read as blocked ground; unconfirmed).
  - tile_map.png of the campaign battle terrain: battle tile set per campaign pixel (colour codes of the tile
    database terrain\\tiles\\battle\\_tile_database\\*.xml). Pixel of a campaign logical position: (2 x, 2 (720 - y)).
  - ground effect tables (ground_type_to_stat_effects, unit_ground_type_movement_modifiers, ground_types) from the
    active load order at every start: movie packs in data, then the mods of used_mods.txt (first line wins), then the
    game packs (patch before release). A table file with the same name in a higher pack replaces the lower one;
    other rows merge by key and the higher pack wins (same rules as twai_dbmerge).
Derived per sample: slope (rise over run), steep and cliff cells, peaks, water depth, shallow (ford) and deep
water, blocked cells; plus a coarse summary for the tactician.

Switch: TR0_ON. Off = every public reader returns None.
"""
import hashlib
import json
import os
import re
import struct

TR0_ON = True

CELL_M = 2.0          # metres per height sample of a battle tile (unit_scale 2 of the tile database; owner test)
STEEP_SLOPE = 0.4     # rise over run from which ground counts as steep (about 22 deg; guessed, TR1 tunes it)
CLIFF_SLOPE = 1.0     # rise over run from which ground counts as a cliff (45 deg; guessed, TR1 tunes it)
FORD_DEPTH_M = 1.5    # water up to this depth is shallow (ford); deeper is deep water (guessed)
WATER_EPS_M = 0.05    # water surface must stand this far above the ground to count
PEAK_RADIUS_M = 40.0  # a peak is the highest sample within this radius ...
PEAK_MIN_RISE_M = 3.0  # ... and stands at least this much above the lowest sample there
NO_WATER = -999.0     # water maps use -1000 for "no water"
CAMPAIGN_H = 720      # height of the campaign logical grid (main_rome_map: 1016 x 720)
LF_PER_PX = 4         # samples of the battle LF height map per tile_map pixel (8128 x 5748 over 2032 x 1437)

BASE_DB_ORDER = ("data_rome2.pack", "data.pack")   # used when the pack headers cannot be read (PACK2 fix: patch first)
EFFECT_TABLES = ("ground_types", "ground_type_to_stat_effects", "unit_ground_type_movement_modifiers")
EFFECTS_FILE = "twai_ground_effects.json"

HERE = os.path.dirname(os.path.abspath(__file__))


def norm(path):
    return path.replace("/", "\\").lower()


# ---------------------------------------------------------------------------------------------------------------
# pack access
_PACKS = {}   # path -> ((mtime, size), info)


def pack_info(path):
    """{'type': pack type (1 release, 2 patch, 3 mod, 4 movie), 'files': {lower path: (offset, size)}} or None."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (st.st_mtime, st.st_size)
    hit = _PACKS.get(path)
    if hit and hit[0] == key:
        return hit[1]
    try:
        import twai_packdump as PD
        with open(path, "rb") as f:
            head = f.read(28)
        ptype = struct.unpack_from("<I", head, 4)[0] & 0x0F if head[:4] in (b"PFH4", b"PFH5") else -1
        entries, _start = PD.pack_index(path)
        info = {"type": ptype, "files": {norm(n): (o, s) for n, o, s in entries}}
    except (OSError, ValueError, struct.error):
        info = None
    _PACKS[path] = (key, info)
    return info


def read_pack_file(pack_path, inner):
    info = pack_info(pack_path)
    hit = info and info["files"].get(norm(inner))
    if not hit:
        return None
    with open(pack_path, "rb") as f:
        f.seek(hit[0])
        return f.read(hit[1])


def pack_files(pack_path, prefix):
    """Inner paths of a pack under a folder prefix (lower case, backslashes)."""
    info = pack_info(pack_path)
    pre = norm(prefix)
    return sorted(n for n in (info["files"] if info else ()) if n.startswith(pre))


def _used_mods_file(game):
    """ATT64: path of the active mod list (the newer of used_mods.txt and the second-build list, twai_paths.used_mods_path)."""
    try:
        import twai_paths
        return twai_paths.used_mods_path(game)
    except Exception:  # noqa: BLE001
        return os.path.join(game, "used_mods.txt")


def _root(game_dir):
    """XDIR1: the exchange folder maps to the game folder (twai_paths.game_root)."""
    try:
        import twai_paths
        return twai_paths.game_root(game_dir)
    except Exception:  # noqa: BLE001
        return game_dir


def game_packs(game_dir, prefixes=None):
    """Game packs (release and patch type) of <game>\\data, highest priority first: patch before release, then name."""
    d = os.path.join(_root(game_dir) or "", "data")
    try:
        names = os.listdir(d)
    except OSError:
        return []
    out = []
    for n in names:
        low = n.lower()
        if not low.endswith(".pack") or (prefixes and not low.startswith(prefixes)):
            continue
        p = os.path.join(d, n)
        info = pack_info(p)
        if info and info["type"] in (1, 2):
            out.append((-info["type"], low, p))
    return [p for _t, _n, p in sorted(out)]


def find_game_file(game_dir, inner, prefixes=("tiles", "terrain")):
    """Bytes of a file from the game packs (highest priority pack that has it), None if no pack has it."""
    for p in game_packs(game_dir, prefixes):
        b = read_pack_file(p, inner)
        if b is not None:
            return b
    return None


# ---------------------------------------------------------------------------------------------------------------
# CHMF height fields
class Chmf:
    """Parsed CHMF file. width, height (samples), fmin, fmax, fx, fy (samples per rectangle unit), sections."""

    def __init__(self, data):
        if data[:4] != b"CHMF":
            raise ValueError("not a CHMF file")
        self.data = data
        self.version, self.width, self.height, self.fx, self.fy = struct.unpack_from("<5I", data, 4)
        self.fmin, self.fmax = struct.unpack_from("<2f", data, 0x18)
        _flag, n = struct.unpack_from("<2I", data, 0x20)
        rects = [struct.unpack_from("<4i", data, 0x28 + 16 * i) for i in range(n)]
        o = 0x28 + 16 * n
        self.sections = []
        for r in rects:
            qmin, qmax, nb, size = struct.unpack_from("<HHII", data, o)
            o += 12
            offs = struct.unpack_from("<%dI" % nb, data, o)
            o += 4 * nb
            sw, sh = (r[2] - r[0]) * self.fx, (r[3] - r[1]) * self.fy
            if nb != -(-sw // 16) * -(-sh // 16):
                raise ValueError("CHMF: %d blocks for a %dx%d section" % (nb, sw, sh))
            self.sections.append({"rect": r, "x": r[0] * self.fx, "y": r[1] * self.fy, "w": sw, "h": sh,
                                  "qmin": qmin, "qmax": qmax, "offs": offs, "start": o, "size": size})
            o += size
        if o != len(data):
            raise ValueError("CHMF: %d bytes left over" % (len(data) - o))

    def value(self, sec, q):
        """Height of a raw sample q. qmin and qmax of a section are no scale: qmin is the lowest q of the section,
        qmax 65535 (LF map) or the highest q (flat tiles), so q maps on the file range (TR0b, 26.11.: seams of LF
        sections with qmin > 0 jump 26 raw units like this and 1120 with a rescale by qmin and qmax)."""
        return self.fmin + (self.fmax - self.fmin) * q / 65535.0

    def section_q(self, sec):
        """Raw sample values of a section, row-major, sw x sh."""
        sw, sh = sec["w"], sec["h"]
        bw = -(-sw // 16)
        out = [0] * (sw * sh)
        offs = sec["offs"]
        for k, off in enumerate(offs):
            end = offs[k + 1] if k + 1 < len(offs) else sec["size"]
            vals = _block(self.data, sec["start"] + off, end - off)
            bx, by = (k % bw) * 16, (k // bw) * 16
            for j in range(16):
                y = by + j
                if y >= sh:
                    break
                row = y * sw
                for i in range(16):
                    x = bx + i
                    if x < sw:
                        out[row + x] = vals[j * 16 + i]
        return out

    def window(self, x0, y0, x1, y1):
        """Heights of the samples x0 <= x < x1, y0 <= y < y1 (clipped to the map) as a Grid with cell 1."""
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.width, x1), min(self.height, y1)
        w, h = max(0, x1 - x0), max(0, y1 - y0)
        vals = [None] * (w * h)
        for sec in self.sections:
            sx, sy, sw, sh = sec["x"], sec["y"], sec["w"], sec["h"]
            if sx >= x1 or sy >= y1 or sx + sw <= x0 or sy + sh <= y0:
                continue
            q = self.section_q(sec)
            for y in range(max(y0, sy), min(y1, sy + sh)):
                for x in range(max(x0, sx), min(x1, sx + sw)):
                    vals[(y - y0) * w + (x - x0)] = self.value(sec, q[(y - sy) * sw + (x - sx)])
        return Grid(w, h, vals, 1.0)

    def grid(self, cell=CELL_M):
        g = self.window(0, 0, self.width, self.height)
        g.cell = cell
        return g


def _block(data, o, size):
    """256 raw values of one 16x16 block (row-major)."""
    b0 = data[o]
    if b0 & 0x80:
        bits = (b0 & 0x0F) + 1
        if bits == 16:
            base, p = 0, o + 1
        else:
            base, p = struct.unpack_from("<H", data, o + 1)[0], o + 3
        need = p - o + 32 * bits
        if need != size:
            raise ValueError("CHMF block: %d bytes, expected %d (packed, %d bits)" % (size, need, bits))
        return [base + v for v in _unpack(data, p, bits)]
    n = b0 + 1
    pal = struct.unpack_from("<%dH" % n, data, o + 1)
    bits = (n - 1).bit_length()
    p = o + 1 + 2 * n
    need = p - o + 32 * bits
    if need != size:
        raise ValueError("CHMF block: %d bytes, expected %d (palette of %d)" % (size, need, n))
    if not bits:
        return [pal[0]] * 256
    return [pal[i] for i in _unpack(data, p, bits)]


def _unpack(data, p, bits):
    big = int.from_bytes(data[p:p + 32 * bits], "little")
    mask = (1 << bits) - 1
    return [(big >> (i * bits)) & mask for i in range(256)]


# ---------------------------------------------------------------------------------------------------------------
# grids and terrain analysis
class Grid:
    """w x h samples, row-major flat list, cell = metres per sample."""

    def __init__(self, w, h, vals, cell=CELL_M):
        self.w, self.h, self.vals, self.cell = w, h, vals, cell

    def at(self, x, y):
        x = min(max(int(x), 0), self.w - 1)
        y = min(max(int(y), 0), self.h - 1)
        return self.vals[y * self.w + x]

    def minmax(self):
        v = [a for a in self.vals if a is not None]
        return (min(v), max(v)) if v else (None, None)


def slopes(g):
    """Rise over run per sample (central differences, one-sided at the border)."""
    w, h, v, c = g.w, g.h, g.vals, g.cell
    out = [0.0] * (w * h)
    for y in range(h):
        ya, yb = max(0, y - 1), min(h - 1, y + 1)
        for x in range(w):
            xa, xb = max(0, x - 1), min(w - 1, x + 1)
            dx = (v[y * w + xb] - v[y * w + xa]) / ((xb - xa) * c) if xb > xa else 0.0
            dy = (v[yb * w + x] - v[ya * w + x]) / ((yb - ya) * c) if yb > ya else 0.0
            out[y * w + x] = (dx * dx + dy * dy) ** 0.5
    return out


def peaks(g, radius_m=PEAK_RADIUS_M, min_rise_m=PEAK_MIN_RISE_M):
    """[(x, y, height, rise)] of samples that are the highest within radius_m and stand min_rise_m above the lowest
    sample there. Plateaus give one peak (the first sample in reading order)."""
    w, h, v = g.w, g.h, g.vals
    r = max(1, int(round(radius_m / g.cell)))
    out = []
    for y in range(h):
        for x in range(w):
            hv = v[y * w + x]
            best, low, first = True, hv, True
            for yy in range(max(0, y - r), min(h, y + r + 1)):
                for xx in range(max(0, x - r), min(w, x + r + 1)):
                    o = v[yy * w + xx]
                    if o > hv or (o == hv and (yy, xx) < (y, x)):
                        best = False
                        break
                    low = min(low, o)
                if not best:
                    break
            if best and hv - low >= min_rise_m:
                out.append((x, y, hv, hv - low))
    return out


def water_depth(hg, wg):
    """Water depth per sample (0 where the water map has no water or stands below the ground)."""
    out = [0.0] * (hg.w * hg.h)
    if wg is None:
        return out
    for y in range(hg.h):
        for x in range(hg.w):
            s = wg.at(x * wg.w / float(hg.w), y * wg.h / float(hg.h))
            if s is None or s <= NO_WATER:
                continue
            d = s - hg.vals[y * hg.w + x]
            if d > WATER_EPS_M:
                out[y * hg.w + x] = d
    return out


def read_dds_bytes(data):
    """8 bit uncompressed DDS -> Grid of byte values (cell 1), None for other formats."""
    if not data or data[:4] != b"DDS " or len(data) < 128:
        return None
    h, w = struct.unpack_from("<2I", data, 12)
    bitcount = struct.unpack_from("<I", data, 88)[0]
    if bitcount != 8 or len(data) < 128 + w * h:
        return None
    return Grid(w, h, list(data[128:128 + w * h]), 1.0)


def read_outlines(text):
    """terrain_outlines.xml -> list of polygons [(x, y), ...] in sample units."""
    polys = []
    for block in re.findall(r"<OUTLINE>(.*?)</OUTLINE>", text or "", re.S):
        pts = [(float(a), float(b)) for a, b in re.findall(r"x='([-\d.]+)' y='([-\d.]+)'", block)]
        if len(pts) >= 3:
            polys.append(pts)
    return polys


def rasterize(polys, w, h):
    """Flat list of 0/1: sample centres inside any polygon (even-odd rule, scanlines)."""
    out = [0] * (w * h)
    for pts in polys:
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(h, int(max(ys)) + 1)):
            yc = y + 0.5 if y + 0.5 <= max(ys) else float(y)
            xs = []
            for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
                if (ay <= yc < by) or (by <= yc < ay):
                    xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for a, b in zip(xs[0::2], xs[1::2]):
                for x in range(max(0, int(a)), min(w, int(b) + 1)):
                    if a <= x + 0.5 <= b or int(a) == int(b) == x:
                        out[y * w + x] = 1
    return out


class TileTerrain:
    """Terrain of one battle tile: heights, slope, water, ground types and blocked cells per sample."""

    def __init__(self, height, water=None, ground=None, outlines=None, cell=CELL_M):
        height.cell = cell
        self.height, self.cell = height, cell
        self.w, self.h = height.w, height.h
        self.slope = slopes(height)
        if water is not None:
            water.cell = cell
        self.water = water
        self.depth = water_depth(height, water)
        self.ground = ground
        self.outlines = outlines or []
        self.blocked = rasterize(self.outlines, self.w, self.h) if self.outlines else [0] * (self.w * self.h)
        self._peaks = None

    def ground_at(self, x, y):
        if self.ground is None:
            return None
        return self.ground.at(x * self.ground.w / float(self.w), y * self.ground.h / float(self.h))

    def water_class(self, i):
        d = self.depth[i]
        return 0 if d <= 0 else (1 if d <= FORD_DEPTH_M else 2)

    def peaks(self):
        if self._peaks is None:
            self._peaks = peaks(self.height)
        return self._peaks

    def counts(self):
        n = self.w * self.h
        wc = [self.water_class(i) for i in range(n)]
        return {"samples": n, "steep": sum(1 for s in self.slope if s >= STEEP_SLOPE),
                "cliff": sum(1 for s in self.slope if s >= CLIFF_SLOPE), "shallow": wc.count(1), "deep": wc.count(2),
                "blocked": sum(self.blocked)}

    def coarse(self, step=8):
        """Coarse cells of step x step samples: [{'x', 'y' (cell index), 'h' mean height, 'hmax', 'slope' max,
        'shallow', 'deep', 'blocked' (shares 0..1), 'ground' (most frequent enum value or None)}]."""
        out = []
        for cy in range(0, self.h, step):
            for cx in range(0, self.w, step):
                idx = [y * self.w + x for y in range(cy, min(self.h, cy + step)) for x in range(cx, min(self.w, cx + step))]
                hs = [self.height.vals[i] for i in idx]
                wc = [self.water_class(i) for i in idx]
                gr = {}
                if self.ground is not None:
                    for i in idx:
                        gv = self.ground_at(i % self.w, i // self.w)
                        gr[gv] = gr.get(gv, 0) + 1
                n = float(len(idx))
                out.append({"x": cx // step, "y": cy // step, "h": sum(hs) / n, "hmax": max(hs),
                            "slope": max(self.slope[i] for i in idx), "shallow": wc.count(1) / n,
                            "deep": wc.count(2) / n, "blocked": sum(self.blocked[i] for i in idx) / n,
                            "ground": max(gr, key=gr.get) if gr else None})
        return out


def tile_terrain_from_bytes(hf, water=None, dds=None, outlines_xml=None, cell=CELL_M):
    if not TR0_ON or not hf:
        return None
    hg = Chmf(hf).grid(cell)
    wg = Chmf(water).grid(cell) if water else None
    gg = read_dds_bytes(dds) if dds else None
    ol = read_outlines(outlines_xml.decode("latin-1") if isinstance(outlines_xml, bytes) else outlines_xml)
    return TileTerrain(hg, wg, gg, ol, cell)


def read_tile(game_dir, tile_dir, cell=CELL_M):
    """TileTerrain of a battle tile folder such as terrain\\tiles\\battle\\river_ford\\2x2_bl_rt_ford\\aa, read from the
    game packs (patch packs first). None when the switch is off or the tile has no height map."""
    if not TR0_ON:
        return None
    base = norm(tile_dir).rstrip("\\") + "\\"
    hf = find_game_file(game_dir, base + "hf_height_map.data")
    if hf is None:
        return None
    return tile_terrain_from_bytes(hf, find_game_file(game_dir, base + "hf_water_map.data"),
                                   find_game_file(game_dir, base + "ground_types.dds"),
                                   find_game_file(game_dir, base + "terrain_outlines.xml"), cell)


# ---------------------------------------------------------------------------------------------------------------
# campaign position -> battle tile sets and LF heights
def campaign_pixel(lx, ly, campaign_h=CAMPAIGN_H):
    """tile_map.png pixel (column, row) of a campaign logical position (checked on Brundisium and Arretium)."""
    return 2 * int(lx), 2 * (campaign_h - int(ly))


_COLOURS = {}


def tileset_colours(game_dir):
    """{(r, g, b): tile set name} from the battle tile database of the game packs (higher pack wins)."""
    if game_dir in _COLOURS:
        return _COLOURS[game_dir]
    out = {}
    for p in reversed(game_packs(game_dir, ("tiles",))):
        for inner in pack_files(p, "terrain\\tiles\\battle\\_tile_database\\"):
            txt = (read_pack_file(p, inner) or b"").decode("latin-1")
            for m in re.finditer(r"<TILE_SET name='([^']*)' red='(\d+)' green='(\d+)' blue='(\d+)'", txt):
                out[(int(m.group(2)), int(m.group(3)), int(m.group(4)))] = m.group(1)
    _COLOURS[game_dir] = out
    return out


_TILEMAPS = {}


def campaign_tilesets(game_dir, lx, ly, campaign="main_rome_map", radius=4):
    """{tile set name or 'rgb(r,g,b)': pixel count} in a (2 radius + 1) square of tile_map.png around a campaign logical
    position. One pixel is about 256 m (unconfirmed). None when the switch is off, PIL or the file is missing."""
    if not TR0_ON:
        return None
    key = (game_dir, campaign)
    if key not in _TILEMAPS:
        data = find_game_file(game_dir, "terrain\\battles\\%s\\tile_map.png" % campaign, ("terrain",))
        im = None
        if data:
            try:
                import io
                from PIL import Image
                im = Image.open(io.BytesIO(data)).convert("RGB")
            except Exception:   # noqa: BLE001  (PIL missing or broken image)
                im = None
        _TILEMAPS[key] = im
    im = _TILEMAPS[key]
    if im is None:
        return None
    cols = tileset_colours(game_dir)
    px, py = campaign_pixel(lx, ly)
    out = {}
    for y in range(py - radius, py + radius + 1):
        for x in range(px - radius, px + radius + 1):
            if 0 <= x < im.size[0] and 0 <= y < im.size[1]:
                c = im.getpixel((x, y))
                n = cols.get(c, "rgb(%d,%d,%d)" % c)
                out[n] = out.get(n, 0) + 1
    return out


_LF = {}


def campaign_lf(game_dir, lx, ly, campaign="main_rome_map", radius_px=4):
    """Raw values of the battle LF height map (terrain\\battles\\<campaign>\\lf_height_map.data) around a campaign
    logical position, LF_PER_PX samples per tile_map pixel: raw q 0 to 65535, the tile database lf_height (3000) maps
    65535 to metres (TR1-T1). The battle frame on this grid is known only per battle (twai_t1fit, TR0b).
    None when the switch is off or the file is missing."""
    if not TR0_ON:
        return None
    key = (game_dir, campaign)
    if key not in _LF:
        data = find_game_file(game_dir, "terrain\\battles\\%s\\lf_height_map.data" % campaign, ("terrain",))
        _LF[key] = Chmf(data) if data else None
    ch = _LF[key]
    if ch is None:
        return None
    px, py = campaign_pixel(lx, ly)
    k = LF_PER_PX
    return ch.window((px - radius_px) * k, (py - radius_px) * k, (px + radius_px + 1) * k, (py + radius_px + 1) * k)


# ---------------------------------------------------------------------------------------------------------------
# ground effects from the active load order
def read_used_mods(game_dir):
    """(mods in load order, first = highest priority; add_working_directory folders) of used_mods.txt."""
    try:
        with open(_used_mods_file(_root(game_dir)), "r", encoding="utf-8", errors="replace") as f:
            txt = f.read()
    except OSError:
        return [], [], ""
    mods = re.findall(r'(?:^|;)\s*mod\s+"([^"]+)"', txt, re.M)
    dirs = re.findall(r'(?:^|;)\s*add_working_directory\s+"([^"]+)"', txt, re.M)
    return mods, dirs, txt


def active_db_packs(game_dir):
    """[(pack name, path)] whose db tables the game loads, highest priority first: movie packs of the data folder,
    the mods of used_mods.txt in their order (found in data or a working directory), then the game packs."""
    data = os.path.join(_root(game_dir), "data")
    mods, dirs, _txt = read_used_mods(game_dir)
    out = []
    try:
        names = sorted(os.listdir(data))
    except OSError:
        names = []
    for n in names:
        p = os.path.join(data, n)
        if n.lower().endswith(".pack"):
            info = pack_info(p)
            if info and info["type"] == 4:
                out.append((n, p))
    for m in mods:
        for d in [data] + dirs:
            p = os.path.join(d, m)
            if os.path.isfile(p):
                out.append((m, p))
                break
    base = [os.path.basename(p) for p in game_packs(game_dir, ("data",))]
    base = [b for b in base if b.lower().startswith("data")] or [b for b in BASE_DB_ORDER
                                                                  if os.path.isfile(os.path.join(data, b))]
    out += [(b, os.path.join(data, b)) for b in base]
    return out


def schema_path(game_dir=None):
    import twai_paths as P
    cands = [os.path.join(os.path.dirname(HERE), "data", "schema_rom2.ron"),
             os.path.join(os.path.dirname(os.path.dirname(HERE)), "twai_dev", "data", "schema_rom2.ron")]
    if game_dir:
        cands.insert(0, P.data_path(game_dir, "schema_rom2.ron"))
    return next((p for p in cands if os.path.isfile(p)), None)


def merge_rows(sources, table, schema):
    """sources: [(pack name, {table file name: bytes})], highest priority first. Rows after merging plus the pack
    each row came from (key '_pack')."""
    import twai_db as TD
    seen, keyed, out = set(), set(), []
    for pack, files in sources:
        for fname in sorted(files):
            if fname.lower() in seen:
                continue    # same table file in a higher pack: replaced
            seen.add(fname.lower())
            v, rows = TD.read_table(files[fname], table, schema)
            kf = TD.key_fields(table, v, schema)
            for r in rows:
                k = tuple(r.get(n) for n in kf) if kf else ()
                if k and k in keyed:
                    continue
                if k:
                    keyed.add(k)
                r = dict(r)
                r["_pack"] = pack
                out.append(r)
    return out


def _signature(packs, used_txt):
    """SHA-1 of the used_mods.txt text and the pack names, sizes and times (a hash: no user paths in the cache file)."""
    sig = [used_txt]
    for n, p in packs:
        try:
            st = os.stat(p)
            sig.append("%s|%d|%d" % (n, st.st_size, int(st.st_mtime)))
        except OSError:
            sig.append(n + "|missing")
    return hashlib.sha1("\n".join(sig).encode("utf-8", "replace")).hexdigest()


_EFFECTS = {}


def _grd2():
    import twai_groundall as GA   # GRD2 (switch GA.GRD2_ON)
    return GA


def ground_effects(game_dir, cache_file="auto", schema=None):
    """Ground type effects of the active load order:
      {'stat': {ground: {stat: multiplier}}, 'move': {category: {ground: speed}}, 'enum': {enum_value: [grounds]},
       'packs': [active packs, highest first], 'from': {table: [packs that gave rows]}, 'sig': ...}
    Cached in memory and in twai_ground_effects.json (data folder) by the used_mods.txt text and the pack sizes and
    times. cache_file=None: no file cache. None when the switch is off or no game pack is found."""
    if not TR0_ON or not game_dir:
        return None
    packs = active_db_packs(game_dir)
    if not packs:
        return None
    sig = _signature(packs, read_used_mods(game_dir)[2])
    hit = _EFFECTS.get(game_dir)
    if hit and hit["sig"] == sig and _grd2().cache_ok(hit):
        return hit
    if cache_file == "auto":
        import twai_paths as P
        cache_file = P.data_path(game_dir, EFFECTS_FILE, write=True)
    if cache_file:
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                old = json.load(f)
            if old.get("sig") == sig and _grd2().cache_ok(old):   # GRD2: an older cache format is read again
                old["enum"] = {int(k): v for k, v in old.get("enum", {}).items()}
                old["cached"] = True
                _EFFECTS[game_dir] = old
                return old
        except (OSError, ValueError):
            pass
    import twai_db as TD
    schema = schema or TD.load_schema(schema_path(game_dir))
    res = {"stat": {}, "move": {}, "enum": {}, "packs": [n for n, _p in packs], "from": {}, "sig": sig,
           "cached": False}
    rows = {}
    for t in EFFECT_TABLES:
        tt = t + "_tables"
        src = []
        for n, p in packs:
            files = {inner.rsplit("\\", 1)[-1]: read_pack_file(p, inner) for inner in pack_files(p, "db\\%s\\" % tt)}
            if files:
                src.append((n, files))
        rows[t] = merge_rows(src, tt, schema) if src else []
        res["from"][t] = sorted({r["_pack"] for r in rows[t]})
    for r in rows["ground_type_to_stat_effects"]:
        if r.get("affected_group") and _grd2().GRD2_ON:
            continue   # GRD2: a group's rows go to res["stat_group"] (twai_groundall.extend)
        res["stat"].setdefault(r["ground_type"], {})[r["affected_stat"]] = r["multiplier"]
    for r in rows["unit_ground_type_movement_modifiers"]:
        res["move"].setdefault(r["category"], {})[r["ground_type"]] = r["speed_modifier"]
    for r in rows["ground_types"]:
        res["enum"].setdefault(int(r["enum_value"]), []).append(r["type"])
    if _grd2().GRD2_ON:   # GRD2: groups, immune attributes and kv ground rules of the load order (twai_groundall)
        _grd2().extend(res, rows, packs, schema)
    _EFFECTS[game_dir] = res
    if cache_file:
        try:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(res, f, indent=1, sort_keys=True)
        except OSError:
            pass
    return res


def ground_factor(eff, ground, stat="stat_speed", default=1.0):
    """Multiplier of a stat on a ground type (1.0 when the table has no row)."""
    return ((eff or {}).get("stat", {}).get(ground) or {}).get(stat, default)


def move_factor(eff, category, ground, default=1.0):
    """Speed modifier of a unit category (inf_melee, inf_ranged, cavalry, elephants, artillery) on a ground type."""
    return ((eff or {}).get("move", {}).get(category) or {}).get(ground, default)


def ground_names(eff, enum_value, water_depth=0.0):
    """Ground type name of a ground_types.dds value. Enum 7 is shared by rock and shallow_water: water decides."""
    names = (eff or {}).get("enum", {}).get(int(enum_value)) or []
    if len(names) > 1:
        wet = [n for n in names if "water" in n]
        dry = [n for n in names if "water" not in n]
        return (wet if water_depth > 0 else dry or names)[0]
    return names[0] if names else None
