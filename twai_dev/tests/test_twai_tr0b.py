"""test_twai_tr0b.py - TR0b: raw q decode of CHMF sections (twai_mapfiles.Chmf.value fix) and the tile_map.tiles /
locations.blm probe (twai_dev/tools/twai_tilemap.py). Synthetic files first, then the installed game (skipped when the
game is missing). Start: python twai_dev\\tests\\test_twai_tr0b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import io
import random
import struct

import numpy as np

import twai_mapfiles as M
import twai_t1fit as T
import twai_tilemap as TM

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------------------------------------------------------
# synthetic CHMF with several sections (16-bit packed blocks only)
def enc16(vals):
    big = 0
    for i, v in enumerate(vals):
        big |= v << (i * 16)
    return bytes([0x8F]) + big.to_bytes(32 * 16, "little")


def make_chmf(w, h, q, fmin, fmax, secs):
    """secs: [(x0, y0, x1, y1)] in samples (fx = fy = 1); each section gets qmin = its lowest q, qmax 65535 (LF style)
    or its highest q when fmin == fmax (flat tile style)."""
    head = b"CHMF" + struct.pack("<5I", 5, w, h, 1, 1) + struct.pack("<2f", fmin, fmax) + struct.pack("<2I", 1, len(secs))
    head += b"".join(struct.pack("<4i", *r) for r in secs)
    body = b""
    for x0, y0, x1, y1 in secs:
        sw, sh = x1 - x0, y1 - y0
        vals = [q[y][x] for y in range(y0, y1) for x in range(x0, x1)]
        bw, bh = -(-sw // 16), -(-sh // 16)
        blocks = []
        for by in range(bh):
            for bx in range(bw):
                blocks.append(enc16([q[y0 + min(by * 16 + j, sh - 1)][x0 + min(bx * 16 + i, sw - 1)]
                                     for j in range(16) for i in range(16)]))
        offs, o = [], 0
        for b in blocks:
            offs.append(o)
            o += len(b)
        data = b"".join(blocks)
        qmax = max(vals) if fmin == fmax else 0xFFFF
        body += struct.pack("<HHII", min(vals), qmax, len(blocks), len(data)) + struct.pack("<%dI" % len(offs), *offs)
        body += data
    return head + body


# 1 to 6: raw q decode
ramp = [[1000 + 40 * x + 3 * y for x in range(32)] for y in range(16)]     # one slope across both sections
lf = M.Chmf(make_chmf(32, 16, ramp, 0.0, 65535.0, [(0, 0, 16, 16), (16, 0, 32, 16)]))
check("1 synthetic LF map: two sections, the second with qmin > 0", [s["qmin"] for s in lf.sections] == [1000, 1640],
      [s["qmin"] for s in lf.sections])
g = lf.window(0, 0, 32, 16)
check("2 window gives the raw q in both sections (exact)",
      all(abs(g.vals[y * 32 + x] - ramp[y][x]) < 1e-9 for y in range(16) for x in range(32)), g.vals[:3])
seam = abs(g.vals[5 * 32 + 16] - g.vals[5 * 32 + 15])
check("3 no jump at the section seam (step 40 like inside)", abs(seam - 40) < 1e-9, seam)
s2 = lf.sections[1]
old = (ramp[5][16] - s2["qmin"]) * 65535.0 / (s2["qmax"] - s2["qmin"])
check("4 the old rescale by qmin/qmax would jump at that seam (> 500 raw units)", abs(old - ramp[5][15]) > 500, old)
tile = M.Chmf(make_chmf(16, 16, [[(x * 4099 + y * 257) % 65536 for x in range(16)] for y in range(16)], -10.0, 10.0,
                        [(0, 0, 16, 16)]))
tq = tile.window(0, 0, 16, 16).vals
check("5 tile style section (fmin -10, fmax 10): -10 + 20 q / 65535 as before",
      all(abs(tq[y * 16 + x] - (-10.0 + 20.0 * ((x * 4099 + y * 257) % 65536) / 65535.0)) < 1e-9
          for y in range(16) for x in range(16)) and tile.sections[0]["qmin"] == 0, tq[:2])
flat = M.Chmf(make_chmf(16, 16, [[0] * 16 for _ in range(16)], 0.0, 0.0, [(0, 0, 16, 16)]))
check("6 flat tile section (fmin = fmax = 0): every height 0", set(flat.window(0, 0, 16, 16).vals) == {0.0},
      set(flat.window(0, 0, 16, 16).vals))


# 7 to 9: synthetic tile_map.tiles and locations.blm
def rec(a, flags, kind, ox, oy, q=0xFFFF, k=0):
    return struct.pack("<iBBHHHI", a, flags, kind, ox, oy, q, k)


W3, H3 = 4, 3
L0 = [None] * (W3 * H3)
for y in range(3):            # group A: x 0..1, y 0..2, root bottom left (rot 3), tile 1
    for x in range(2):
        L0[y * W3 + x] = rec(1 if (x, y) == (0, 2) else -(2 * W3 + 0) - 1, 0x80 if (x, y) == (0, 2) else 0x10, 7, 0, 0,
                             362 if (x, y) == (0, 2) else 0xFFFF, 0x0102 if (x, y) == (0, 2) else 0)
for y in range(3):            # x 2: sea; x 3: group B (1 x 3), root top left (rot 0), tile 0
    L0[y * W3 + 2] = rec(0, 0x10, 0, 0, 0, 0xFFFF, 0)
    L0[y * W3 + 3] = rec(0 if y == 0 else -(0 * W3 + 3) - 1, 0x10, 7, 3, 0)
names = ["terrain\\tiles\\battle\\roads\\2x2", "terrain\\tiles\\battle\\terrain_rolling_hills\\8x8"]
blob = b"".join(L0) + rec(0, 0x10, 0, 0, 0) * (W3 * H3) + struct.pack("<I", 2)
blob += b"".join(struct.pack("<H", len(n)) + n.encode("latin-1") for n in names)
sm = TM.TileMap(blob, W3, H3)
ca, cb, cs = sm.cell(1, 1), sm.cell(3, 2), sm.cell(2, 0)
check("7 synthetic tile_map: pointers resolve to the root, name, rotation, variant byte, q and the group",
      ca["name"].endswith("8x8") and ca["rot"] == 3 and ca["var"] == 1 and ca["clim"] == 2 and ca["q"] == 362
      and ca["group"] == (0, 0, 1, 2) and ca["root"] == (0, 2) and cb["name"].endswith("roads\\2x2")
      and cb["group"] == (3, 0, 3, 2) and not cs["land"], (ca, cb))
try:
    TM.TileMap(blob + b"\0", W3, H3)
    check("8 bytes after the name table raise ValueError", False, "no error")
except ValueError:
    check("8 bytes after the name table raise ValueError", True)
blm = b"BLMF" + struct.pack("<4I", 7, 2, W3, H3)
for nm, rows in (("land_normal", [(1, 1, 3, 3, 2, 2, -1, 0, 0)]), ("naval_normal", [])):
    blm += struct.pack("<H", len(nm)) + nm.encode() + struct.pack("<I", len(rows))
    blm += b"".join(struct.pack("<9i", *r) for r in rows)
grid_at = len(blm)
blm += b"\0" * (W3 * H3 * 4)
cats, bw, bh, off = TM.read_locations(blm)
check("9 synthetic locations.blm: categories, records, size and grid offset",
      cats == {"land_normal": [(1, 1, 3, 3, 2, 2, -1, 0, 0)], "naval_normal": []} and (bw, bh, off) == (W3, H3, grid_at),
      (cats, bw, bh, off))

# 10 to 21: the installed game
try:
    import twai_paths
    GAME = twai_paths.game_dir()
    CH = T.lf_chmf(GAME) if GAME else None
except Exception:   # noqa: BLE001  (no game on this PC)
    GAME, CH = None, None
if CH is None:
    print("SKIP  10 to 21: game files not found")
else:
    px, py = M.campaign_pixel(349, 338)
    k = M.LF_PER_PX
    lfw = M.campaign_lf(GAME, 349, 338, radius_px=2)
    raw = T.lf_raw_window(CH, (px - 2) * k, (py - 2) * k, (px + 3) * k, (py + 3) * k)
    check("10 campaign_lf at Cosentia (349, 338) equals the raw q of twai_t1fit sample for sample",
          lfw is not None and np.array_equal(np.array(lfw.vals, float).reshape(raw.shape), raw), raw.shape)
    secs = {(s["x"], s["y"]): s for s in CH.sections}
    jumps, inner = [], []
    for (x, y), s in list(secs.items()):
        nb = secs.get((x + s["w"], y))
        if nb is None or s["qmin"] == 0 or nb["qmin"] == 0 or len(jumps) >= 40:
            continue
        gw = CH.window(x + s["w"] - 2, y, x + s["w"] + 2, y + s["h"])
        v = np.array(gw.vals, float).reshape(gw.h, gw.w)
        jumps.append(np.abs(v[:, 2] - v[:, 1]).mean())
        inner.append(np.abs(v[:, 1] - v[:, 0]).mean())
    check("11 real LF map: seams of sections with qmin > 0 are as smooth as the steps inside (40 seams)",
          len(jumps) >= 20 and np.mean(jumps) < 2.0 * np.mean(inner) + 10, (np.mean(jumps), np.mean(inner)))
    part, bad = 0, []
    for p in M.game_packs(GAME, ("tiles",)):
        for inner_name in M.pack_files(p, "terrain\\tiles\\battle\\"):
            if not inner_name.endswith(("hf_height_map.data", "hf_water_map.data")):
                continue
            try:
                c = M.Chmf(M.read_pack_file(p, inner_name))
            except ValueError:
                continue
            for s in c.sections:
                if not (s["qmin"] == 0 and s["qmax"] == 65535):
                    part += 1
                    if c.fmin != c.fmax:
                        bad.append(inner_name)
    check("12 every tile hf and water section with other qmin/qmax is flat (the fix changes no tile)",
          part > 0 and not bad, (part, bad[:3]))
    TMAP = TM.read_tilemap(GAME)
    check("13 tile_map.tiles: 2032 x 1437 from tile_map.index, two layers, 422 names",
          TMAP is not None and (TMAP.w, TMAP.h) == (2032, 1437) and len(TMAP.names) == 422, TMAP and (TMAP.w, TMAP.h))
    ck = TMAP.checks()
    check("14 every pointer resolves to a root in one step, the origin equals the root's",
          ck["pointers_resolve"] and ck["origin_as_root"] == 1.0, ck)
    check("15 land roots carry a one-hot rotation flag, empty cells 0x10; layer 1 has 33976 cells",
          ck["onehot_rotation"] == 1.0 and ck["empty_flags"] and ck["layer1_cells"] == 33976, ck)
    random.seed(5)
    L = TMAP.layers[0]
    roots = [i for i in random.sample(range(TMAP.w * TMAP.h), 400000) if TMAP.root[i] == i and L["kind"][i] != 0]
    want = {0: "LT", 1: "RT", 2: "RB", 3: "LB"}
    corner_ok = full = n2 = 0
    for rt in roots[:3000]:
        c = TMAP.cell(rt % TMAP.w, rt // TMAP.w)
        x0, y0, x1, y1 = c["group"]
        cells_in = sum(1 for yy in range(y0, y1 + 1) for xx in range(x0, x1 + 1) if TMAP.root[yy * TMAP.w + xx] == rt)
        full += cells_in == (x1 - x0 + 1) * (y1 - y0 + 1)
        if x1 > x0 and y1 > y0:
            n2 += 1
            rx, ry = c["root"]
            corner_ok += ("L" if rx == x0 else "R" if rx == x1 else "M") + ("T" if ry == y0 else "B" if ry == y1 else "M") \
                == want[c["rot"]]
    check("16 groups are full rectangles (3000 sampled roots, 99 %; a few are not)", full >= 0.99 * min(3000, len(roots)),
          (full, len(roots)))
    check("17 the root sits in the corner of its rotation flag (groups of 2 x 2 and more, 99 %)",
          n2 > 500 and corner_ok >= 0.99 * n2, (corner_ok, n2))
    c = TMAP.cell(px, py)
    check("18 Cosentia pixel (698, 764): roads 6x2 tile, root bottom left, group 2 x 2, q 362",
          c["name"] == "terrain\\tiles\\battle\\roads\\6x2_straight_l0_r0" and c["rot"] == 3
          and c["group"] == (698, 764, 699, 765) and c["q"] == 362, c)
    try:
        from PIL import Image
        im = np.array(Image.open(io.BytesIO(M.find_game_file(GAME, "terrain\\battles\\main_rome_map\\tile_map.png",
                                                             ("terrain",)))).convert("RGB"))
    except Exception:   # noqa: BLE001  (PIL missing)
        im = None
    if im is None:
        print("SKIP  19 PIL or tile_map.png missing")
    else:
        cols = M.tileset_colours(GAME)
        land = [i for i in random.sample(range(TMAP.w * TMAP.h), 30000) if L["kind"][i] != 0][:2000]
        sets = [TMAP.cell(i % TMAP.w, i // TMAP.w)["name"].split("\\")[3] for i in land]

        def hits(dx, dy, flip=False):
            n = 0
            for i, s in zip(land, sets):
                x, y = i % TMAP.w + dx, (TMAP.h - 1 - i // TMAP.w if flip else i // TMAP.w) + dy
                n += 0 <= x < TMAP.w and 0 <= y < TMAP.h and cols.get(tuple(int(v) for v in im[y, x])) == s
            return n
        h0 = hits(0, 0)
        hs = [hits(dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        hf = hits(0, 0, True)
        check("19 tile sets of the tiles file match tile_map.png best unshifted, a flipped grid far less",
              h0 > max(hs) and hf * 3 < h0, (h0, hs, hf))
    blmd = TM.battle_file(GAME, "locations.blm")
    cats, bw, bh, off = TM.read_locations(blmd)
    check("20 locations.blm: 9 categories, the tile_map size, a 4 byte grid after the table",
          len(cats) == 9 and (bw, bh) == (TMAP.w, TMAP.h) and len(blmd) - off - 4 * bw * bh in range(0, 200)
          and "land_normal" in cats, (len(cats), bw, bh, len(blmd) - off))
    det = TM.detail_raster(TMAP, lambda n, v: np.full((257, 257), 3.0) if "roads" in n else None,
                           4 * px, 4 * py, 8, 8, 1)
    check("21 detail_raster (experimental): tile values land on the pixels of that group only",
          det[0, 0] == 3.0 and det[7, 7] == 3.0 and set(np.unique(det)) <= {0.0, 3.0}, np.unique(det))

if fails:
    print("RESULT tr0b: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT tr0b: OK (0 errors)")
