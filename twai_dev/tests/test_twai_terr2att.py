"""test_twai_terr2att.py - TERR2ATT: the Attila tile_map.tiles layout (20 byte records, the variant folder in the tile
name) in twai_terrground, so the TERR2 heights get the tile hf detail in Attila too (twai_map2). Synthetic files for the
layout choice (Rome II 16 bytes stays), then the live unit heights of the Attila field battle of game test
20261217_220713 (testdata/terr2att_battle2.csv) against the installed game's main_attila_map (SKIP without it), and the
Rome II main_emperor layout when that game is installed (SKIP without it).
Start: python twai_dev\\tests\\test_twai_terr2att.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import io
import os
import struct

import numpy as np

import twai_battlemap as BM
import twai_map2 as MP
import twai_paths
import twai_terrground as TG

HERE = os.path.dirname(os.path.abspath(__file__))
SHARE = (0.2923228442668915, 0.2094641625881195)   # resume save of battle 2 (centre px 594.0, 301.0)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def has_folder(gd, folder):
    try:
        return bool(gd) and TG._entry(gd, "terrain\\battles\\%s\\tile_map.tiles" % folder) is not None
    except Exception:  # noqa: BLE001
        return False


GD = twai_paths.game_dir()
HAVE_ATT, HAVE_ROME = has_folder(GD, "main_attila_map"), has_folder(GD, "main_emperor")


def game_check(name, have, what, fn):
    if not have:
        print("PASS  %s  (SKIP: no installed game with %s)" % (name, what))
        return
    ok, info = fn()
    check(name, ok, info)


def names_blob(names):
    b = struct.pack("<I", len(names))
    for n in names:
        b += struct.pack("<H", len(n)) + n.encode("latin-1")
    return b


def fake_tiles(rs, w=3, h=2, names=("terrain\\tiles\\battle\\plains\\1x1",)):
    return io.BytesIO(b"\0" * (2 * w * h * rs) + names_blob(names))


# ---------------------------------------------------------------- 1. layout choice (synthetic)
print("1. record size and name table")
blob = names_blob(["terrain\\tiles\\battle\\a\\2x2", "terrain\\tiles\\battle\\b\\1x1\\aa"])
check("names_end: an exact table ends at the data end", TG.names_end(blob) == len(blob), TG.names_end(blob))
check("names_end: a cut table gives None", TG.names_end(blob[:-3]) is None, TG.names_end(blob[:-3]))
f16, f20 = fake_tiles(16), fake_tiles(20)
check("rec_size: a Rome II file (16 byte records) stays 16",
      TG.rec_size(f16, 0, len(f16.getvalue()), 3, 2) == 16)
check("rec_size: an Attila file (20 byte records) is 20", TG.rec_size(f20, 0, len(f20.getvalue()), 3, 2) == 20)
bad = io.BytesIO(b"\1" * 300)
check("rec_size: a file of no known layout falls back to 16 (the old reading)",
      TG.rec_size(bad, 0, 300, 3, 2) == TG.REC_SIZES[0] == 16)
check("record dtypes: 16 and 20 bytes, the same field names", TG._rec_dtype(16).itemsize == 16
      and TG._rec_dtype(20).itemsize == 20 and TG._rec_dtype(16).names == TG._rec_dtype(20).names[:7])

# ---------------------------------------------------------------- 2. group and variant (synthetic)
print("2. tile names with and without the variant folder")
rec = np.zeros(1, TG._rec_dtype(20))
rec["a"], rec["flags"], rec["kind"], rec["ox"], rec["oy"], rec["k"] = 1, 0x80, 7, 10, 20, 0x3E000000
win = {"w": 40, "h": 40, "y0": 20, "y1": 20, "rows": np.zeros(40, TG._rec_dtype(20)), "roots": {},
       "names": ["terrain\\tiles\\battle\\dense_forest_rugged\\8x8\\ab"], "var_in_name": True}
win["rows"][10] = rec[0]
win["roots"][20 * 40 + 10] = rec[0]
g = TG.group(win, 10, 20)
check("Attila name: folder 8x8, variant ab, size (8, 8), rot 3",
      g and g["name"].endswith("dense_forest_rugged\\8x8") and g["var"] == "ab" and g["size"] == (8, 8)
      and g["rot"] == 3, g)
win16 = dict(win, names=["terrain\\tiles\\battle\\plains\\2x2"], var_in_name=False)
r16 = np.zeros(1, TG._rec_dtype(16))
r16["a"], r16["flags"], r16["kind"], r16["k"] = 1, 0x10, 7, 0x0200
win16["rows"] = np.zeros(40, TG._rec_dtype(16))
win16["rows"][10] = r16[0]
win16["roots"] = {20 * 40 + 10: r16[0]}
g16 = TG.group(win16, 10, 20)
check("Rome II name: variant from byte 1 of @12 (int 2), size (2, 2)",
      g16 and g16["var"] == 2 and g16["size"] == (2, 2) and g16["name"].endswith("plains\\2x2"), g16)
_old = dict(TG._INDEX)
TG._INDEX["fake"] = {"terrain\\tiles\\battle\\x\\2x2": ["aa", "ab"]}
check("_variant: a named variant folder (Attila) is taken as named, int indexes stay (Rome II)",
      TG._variant("fake", "terrain\\tiles\\battle\\x\\2x2", "ab") == "ab"
      and TG._variant("fake", "terrain\\tiles\\battle\\x\\2x2", "zz") is None
      and TG._variant("fake", "terrain\\tiles\\battle\\x\\2x2", 1) == "ab")
TG._INDEX.clear()
TG._INDEX.update(_old)

# ---------------------------------------------------------------- 3. Attila battle 2 against the live heights
print("3. Attila field battle of 20261217_220713 (live heights)")
PTS = np.loadtxt(os.path.join(HERE, "testdata", "terr2att_battle2.csv"), delimiter=",", comments="#", skiprows=3)
check("fixture: 300 live cells over 600 x 600 m", len(PTS) == 300 and np.ptp(PTS[:, 0]) > 600
      and np.ptp(PTS[:, 1]) > 600, (len(PTS), np.ptp(PTS[:, 0]), np.ptp(PTS[:, 1])))
PLAN = {"folder": "main_attila_map", "px": SHARE[0] * BM.TILE_W, "py": SHARE[1] * BM.TILE_H, "type": "land_normal",
        "source": "save", "half": BM.MAP_HALF_M}
_M = {}


def att_map(map2_on):
    if map2_on not in _M:
        old = MP.MAP2_ON
        MP.MAP2_ON = map2_on
        BM._MAPS.clear()
        try:
            _M[map2_on] = BM.load(GD, PLAN)[0]
        finally:
            MP.MAP2_ON = old
            BM._MAPS.clear()
    return _M[map2_on]


def rms_of(map2_on):
    tile, frame = att_map(map2_on)
    d = np.array([h - BM.map_height(tile, frame, x, z) for x, z, h in PTS])
    return float(np.sqrt((d ** 2).mean())), float(d.mean())


def att_window():
    TG._ROWS.clear()
    return TG.read_window(GD, "main_attila_map", 590, 297, 598, 305)[0]


game_check("main_attila_map tile_map.tiles read with 20 byte records and 665 names", HAVE_ATT, "main_attila_map",
           lambda: ((lambda w: (w is not None and w["rec"] == 20 and len(w["names"]) == 665 and w["var_in_name"],
                                w and (w["rec"], len(w["names"]))))(att_window())))
game_check("battle centre (594, 301) lies on dense_forest_rugged 8x8 variant ab, rot 3, origin (592, 298)", HAVE_ATT,
           "main_attila_map",
           lambda: ((lambda g: (g is not None and g["name"].endswith("dense_forest_rugged\\8x8") and g["var"] == "ab"
                                and g["rot"] == 3 and (g["ox"], g["oy"]) == (592, 298), g))(TG.group(att_window(), 594, 301))))
def sized_names_resolve():
    miss, sized = [], 0
    for n in att_window()["names"]:
        folder, _s, var = n.rpartition("\\")
        if TG._size(folder) is None:   # impassable mountain or forest ovals and settlement tiles: no WxH in the name
            continue
        sized += 1
        if TG._variant(GD, folder, var) is None:
            miss.append(n)
    return sized > 400 and not miss, "%d sized names, missing: %s" % (sized, miss[:5])


game_check("every sized Attila tile name resolves to its variant folder in the tiles packs", HAVE_ATT,
           "main_attila_map", sized_names_resolve)
game_check("TERR2 map with the tile detail fits the live heights: rms at most 3.5 m (Rome II standard)", HAVE_ATT,
           "main_attila_map", lambda: (lambda r: (r[0] <= 3.5, "rms %.2f m" % r[0]))(rms_of(True)))
game_check("no height offset: mean of live minus map within 1 m", HAVE_ATT, "main_attila_map",
           lambda: (lambda r: (abs(r[1]) <= 1.0, "mean %.2f m" % r[1]))(rms_of(True)))
game_check("LF alone misses by over 30 m (why Attila needs the tile hf: rugged tiles carry up to 148 m)", HAVE_ATT,
           "main_attila_map", lambda: (lambda r: (r[0] > 30.0, "rms %.2f m" % r[0]))(rms_of(False)))
game_check("TERR2c ground from the Attila tiles (groups, forest seen)", HAVE_ATT, "main_attila_map",
           lambda: ((lambda t: (t.terr2c is not None and t.terr2c.info["groups"] > 0
                                and t.terr2c.shares().get("forest", 0) > 0.1,
                                getattr(t, "terr2c_why", "")))(att_map(True)[0])))
game_check("HINT1 hint lines from the Attila tiles", HAVE_ATT, "main_attila_map",
           lambda: ((lambda h: (bool(h) and sum(len(v) for v in h.values()) > 0, h))(getattr(att_map(True)[0], "hints",
                                                                                              None))))

if HAVE_ATT:
    print("      rms with the tile detail %.2f m (mean %+.2f m), LF alone %.2f m, on %d live cells" % (
        rms_of(True)[0], rms_of(True)[1], rms_of(False)[0], len(PTS)))

# ---------------------------------------------------------------- 4. Rome II layout unchanged
print("4. Rome II main_emperor layout")


def rome_window():
    TG._ROWS.clear()
    return TG.read_window(GD, "main_emperor", 690, 750, 705, 765)[0]


game_check("main_emperor tile_map.tiles still read with 16 byte records, int variants", HAVE_ROME, "main_emperor",
           lambda: ((lambda w: (w is not None and w["rec"] == 16 and not w["var_in_name"] and len(w["names"]) == 427
                                and all(isinstance(g["var"], int) for g in
                                        (TG.group(w, x, y) for x in range(690, 705) for y in range(750, 765)) if g),
                                w and (w["rec"], len(w["names"]))))(rome_window())))

if fails:
    print("RESULT terr2att: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT terr2att: OK (0 errors)")
