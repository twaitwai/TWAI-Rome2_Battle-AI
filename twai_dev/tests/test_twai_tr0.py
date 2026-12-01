"""test_twai_tr0.py - TR0: battle terrain and ground effects from the game files (twai_mapfiles.py).
Real tile data: the river ford tile 2x2_bl_rt_ford (testdata/tr0, copied with twai_tiledump.py from tiles_rome2.pack).
Ground tables: the vanilla, DeI part 1 and "Terrain effects" table files (testdata/tr0/db) packed into small test packs
of a fake game folder. Checks on the installed game run only when the game folder is found.
Start: python twai_dev\\tests\\test_twai_tr0.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import struct
import tempfile

import twai_db as TD
import twai_mapfiles as M
import twai_paths as P

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "testdata", "tr0")
TILE = "terrain__tiles__battle__river_ford__2x2_bl_rt_ford__aa__"
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def fix(name):
    with open(os.path.join(FIX, TILE + name), "rb") as f:
        return f.read()


# ---------------------------------------------------------------------------------------------------------------
# synthetic CHMF writer (both block codings) and pack writer
def enc_block(vals, mode):
    if mode == "pal" and len(set(vals)) <= 128:   # a palette holds at most 128 values (first byte below 0x80)
        pal = sorted(set(vals))
        n = len(pal)
        bits = (n - 1).bit_length()
        hdr = bytes([n - 1]) + struct.pack("<%dH" % n, *pal)
        idx = [pal.index(v) for v in vals]
    else:
        base = min(vals)
        bits = max(1, (max(vals) - base).bit_length())
        if bits >= 16:
            bits, hdr, idx = 16, bytes([0x8F]), vals
        else:
            hdr = bytes([0x80 | (bits - 1)]) + struct.pack("<H", base)
            idx = [v - base for v in vals]
    big = 0
    for i, v in enumerate(idx):
        big |= v << (i * bits)
    return hdr + (big.to_bytes(32 * bits, "little") if bits else b"")


def make_chmf(w, h, q, fmin, fmax, modes):
    bw, bh = -(-w // 16), -(-h // 16)
    blocks = []
    for by in range(bh):
        for bx in range(bw):
            vals = [q[min(by * 16 + j, h - 1) * w + min(bx * 16 + i, w - 1)] for j in range(16) for i in range(16)]
            blocks.append(enc_block(vals, modes[(by * bw + bx) % len(modes)]))
    offs, o = [], 0
    for b in blocks:
        offs.append(o)
        o += len(b)
    data = b"".join(blocks)
    head = (b"CHMF" + struct.pack("<5I", 5, w, h, 1, 1) + struct.pack("<2f", fmin, fmax) + struct.pack("<2I", 1, 1)
            + struct.pack("<4i", 0, 0, w, h) + struct.pack("<HHII", 0, 0xFFFF, len(blocks), len(data))
            + struct.pack("<%dI" % len(offs), *offs))
    return head + data


def write_pack(path, files, ptype):
    names = sorted(files)
    idx = b"".join(struct.pack("<I", len(files[n])) + n.encode("latin-1") + b"\0" for n in names)
    with open(path, "wb") as f:
        f.write(b"PFH4" + struct.pack("<6I", ptype, 0, 0, len(names), len(idx), 0) + idx)
        for n in names:
            f.write(files[n])


def db_files(pack):
    out = {}
    root = os.path.join(FIX, "db", pack)
    for t in os.listdir(root):
        for fn in os.listdir(os.path.join(root, t)):
            with open(os.path.join(root, t, fn), "rb") as f:
                out["db\\%s\\%s" % (t, fn)] = f.read()
    return out


# ---------------------------------------------------------------------------------------------------------------
# 1 to 9: the real ford tile
hf = fix("hf_height_map.data")
ch = M.Chmf(hf)
check("CHMF header: version 5, 257x257, one section of 17x17 blocks, fmin -11.85",
      ch.version == 5 and (ch.width, ch.height) == (257, 257) and len(ch.sections) == 1
      and len(ch.sections[0]["offs"]) == 289 and abs(ch.fmin + 11.854) < 0.01, (ch.version, ch.width, ch.fmin))

tt = M.tile_terrain_from_bytes(hf, fix("hf_water_map.data"), fix("ground_types.dds"), fix("terrain_outlines.xml"))
lo, hi = tt.height.minmax()
check("grid 257x257, heights inside the header range", (tt.w, tt.h) == (257, 257) and ch.fmin - 1e-6 <= lo
      and hi <= ch.fmax + 1e-6 and hi - lo > 10, (tt.w, tt.h, lo, hi))

v, w = tt.height.vals, tt.w
seam = max(abs(v[y * w + x] - v[y * w + x - 1]) for y in range(w) for x in range(16, 257, 16))
inner = max(abs(v[y * w + x] - v[y * w + x - 1]) for y in range(w) for x in range(1, 257) if x % 16)
check("no jumps at the block seams (seam step <= inner step)", seam <= inner, (seam, inner))

bad = bytearray(hf)
bad[ch.sections[0]["start"]] ^= 0x05          # first block: wrong bit count or palette size
try:
    M.Chmf(bytes(bad)).grid()
    check("a damaged block raises ValueError", False, "no error")
except ValueError:
    check("a damaged block raises ValueError", True)

cnt = tt.counts()
check("ford tile: deep river and a shallow ford band", cnt["deep"] > 2000 and cnt["shallow"] > 500, cnt)


def water_in(x0, x1, y0, y1):
    return sum(1 for y in range(y0, y1) for x in range(x0, x1) if tt.depth[y * w + x] > 0)


check("river runs bottom left to top right (tile 2x2_bl_rt): water there, none in the other corners",
      water_in(0, 128, 128, 257) > 1000 and water_in(128, 257, 0, 128) > 300 and water_in(0, 64, 0, 64) == 0
      and water_in(193, 257, 193, 257) == 0)

enum_set = {0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12}
gvals = set(tt.ground.vals)
check("ground_types.dds: 256x256 bytes, values are ground_types enum values",
      (tt.ground.w, tt.ground.h) == (256, 256) and gvals <= enum_set, sorted(gvals))

wet = [i for i in range(w * w) if tt.depth[i] > 0]
on_water = sum(1 for i in wet if tt.ground_at(i % w, i // w) in (6, 7))
check("water cells lie on deep_water or shallow_water ground (70 % or more)", on_water >= 0.7 * len(wet),
      (on_water, len(wet)))

check("terrain_outlines.xml: polygons read and rasterised", len(tt.outlines) >= 1 and cnt["blocked"] > 0,
      (len(tt.outlines), cnt["blocked"]))

# 10 to 13: synthetic grids and a synthetic CHMF
ramp = M.Grid(40, 40, [0.5 * x for y in range(40) for x in range(40)], 2.0)
sl = M.slopes(ramp)
check("ramp 0.5 m per 2 m sample: slope 0.25 everywhere", all(abs(s - 0.25) < 1e-9 for s in sl), (min(sl), max(sl)))

step = M.Grid(40, 40, [0.0 if x < 20 else 6.0 for y in range(40) for x in range(40)], 2.0)
ss = M.slopes(step)
check("6 m step: cliff at the edge only", ss[5 * 40 + 19] >= M.CLIFF_SLOPE and ss[5 * 40 + 5] == 0.0
      and ss[5 * 40 + 30] == 0.0, (ss[5 * 40 + 19], ss[5 * 40 + 5]))

cone = M.Grid(61, 61, [max(0.0, 20.0 - ((x - 30) ** 2 + (y - 40) ** 2) ** 0.5) for y in range(61) for x in range(61)], 2.0)
pk = M.peaks(cone)
check("cone: one peak at the apex", len(pk) == 1 and pk[0][:2] == (30, 40) and pk[0][3] >= 19, pk)

q = [(x * 37 + y * 101) % 65536 if (x // 16 + y // 16) % 3 else 1000 + (x * y) % 90 for y in range(40) for x in range(40)]
syn = make_chmf(40, 40, q, -10.0, 10.0, ["pal", "packed", "packed", "pal"])
sc = M.Chmf(syn)
g = sc.window(0, 0, 40, 40)
kinds = {syn[sc.sections[0]["start"] + o] >= 0x80 for o in sc.sections[0]["offs"]}
check("synthetic CHMF with palette and packed blocks decodes exactly", kinds == {True, False}
      and all(abs(g.vals[i] - (-10.0 + 20.0 * q[i] / 65535.0)) < 1e-9 for i in range(1600)), kinds)

# 14 to 20: ground effects from a fake game folder with test packs
SCHEMA = TD.load_schema(M.schema_path())
tmp = tempfile.mkdtemp(prefix="tr0_")
game = os.path.join(tmp, "game")
ws = os.path.join(tmp, "ws")
os.makedirs(os.path.join(game, "data"))
os.makedirs(os.path.join(ws, "dei"))
os.makedirs(os.path.join(ws, "te"))
write_pack(os.path.join(game, "data", "data.pack"), db_files("data.pack"), 1)
write_pack(os.path.join(ws, "dei", "dei_part1.pack"), db_files("___divide_et_impera_010_part1.pack"), 3)
write_pack(os.path.join(ws, "te", "Terrain effects.pack"), db_files("Terrain effects.pack"), 3)


def used(mods):
    with open(os.path.join(game, "used_mods.txt"), "w", encoding="utf-8") as f:
        f.write('add_working_directory "%s";\nadd_working_directory "%s";\n' % (os.path.join(ws, "dei"),
                                                                              os.path.join(ws, "te")))
        f.write("".join('mod "%s";\n' % m for m in mods))
    M._EFFECTS.clear()


used([])
e = M.ground_effects(game, cache_file=None, schema=SCHEMA)
check("no mods (vanilla): road speed 1.5, forest 0.7, forest movement 0.8",
      M.ground_factor(e, "road") == 1.5 and abs(M.ground_factor(e, "forest") - 0.7) < 1e-6
      and abs(M.move_factor(e, "inf_melee", "forest") - 0.8) < 1e-6 and e["packs"] == ["data.pack"],
      (M.ground_factor(e, "road"), M.ground_factor(e, "forest"), e["packs"]))
check("per category row: cavalry on sharp_stones 0.1, artillery 0.05",
      abs(M.move_factor(e, "cavalry", "sharp_stones") - 0.1) < 1e-6
      and abs(M.move_factor(e, "artillery", "sharp_stones") - 0.05) < 1e-6)

used(["dei_part1.pack"])
e = M.ground_effects(game, cache_file=None, schema=SCHEMA)
check("DeI active: DeI values win (road 1.1, rock 0.65), rows from the DeI pack",
      abs(M.ground_factor(e, "road") - 1.1) < 1e-6 and abs(M.ground_factor(e, "rock") - 0.65) < 1e-6
      and e["from"]["ground_type_to_stat_effects"] == ["dei_part1.pack"], e["from"])

used(["Terrain effects.pack", "dei_part1.pack"])
e = M.ground_effects(game, cache_file=None, schema=SCHEMA)
check("Terrain effects first: forest speed 0.33, bonus vs cavalry 1.5, cavalry in forest 0.33",
      abs(M.ground_factor(e, "forest") - 0.33) < 1e-6
      and abs(M.ground_factor(e, "forest", "stat_bonus_vs_cavalry") - 1.5) < 1e-6
      and abs(M.move_factor(e, "cavalry", "forest") - 0.33) < 1e-6, e["stat"].get("forest"))

used(["dei_part1.pack", "Terrain effects.pack"])
e = M.ground_effects(game, cache_file=None, schema=SCHEMA)
check("Terrain effects after DeI: DeI keeps forest speed 0.7, the new stats of Terrain effects still come in",
      abs(M.ground_factor(e, "forest") - 0.7) < 1e-6
      and abs(M.ground_factor(e, "forest", "stat_bonus_vs_cavalry") - 1.5) < 1e-6, e["stat"].get("forest"))

cache = os.path.join(tmp, "effects.json")
used(["dei_part1.pack"])
e1 = M.ground_effects(game, cache_file=cache, schema=SCHEMA)
M._EFFECTS.clear()
e2 = M.ground_effects(game, cache_file=cache, schema=SCHEMA)
used(["Terrain effects.pack"])
e3 = M.ground_effects(game, cache_file=cache, schema=SCHEMA)
check("cache: file reused unchanged, new used_mods.txt reads again",
      not e1["cached"] and e2["cached"] and M.ground_factor(e2, "road") == M.ground_factor(e1, "road")
      and not e3["cached"] and abs(M.ground_factor(e3, "forest") - 0.33) < 1e-6,
      (e1["cached"], e2["cached"], e3["cached"]))

check("enum 7 is rock on dry ground and shallow_water in water",
      M.ground_names(e3, 7, 0.0) == "rock" and M.ground_names(e3, 7, 0.4) == "shallow_water"
      and M.ground_names(e3, 0) == "forest", (M.ground_names(e3, 7, 0.0), M.ground_names(e3, 7, 0.4)))

# 21 to 22: switch off and missing files
M.TR0_ON = False
off = (M.tile_terrain_from_bytes(hf), M.ground_effects(game, cache_file=None, schema=SCHEMA),
       M.read_tile(game, "terrain\\tiles\\battle\\x"), M.campaign_tilesets(game, 1, 1), M.campaign_lf(game, 1, 1))
M.TR0_ON = True
check("TR0_ON off: every reader returns None", off == (None, None, None, None, None), off)
check("missing files: None, no exception",
      M.read_tile(game, "terrain\\tiles\\battle\\nothing\\aa") is None
      and M.ground_effects(os.path.join(tmp, "nogame"), cache_file=None) is None
      and M.campaign_tilesets(game, 349, 339) is None)
shutil.rmtree(tmp, ignore_errors=True)

# 23 to 24: the installed game (skipped without it)
real = P.game_dir()
if real and os.path.isdir(os.path.join(real, "data")) and M.game_packs(real, ("tiles",)):
    rt = M.read_tile(real, "terrain\\tiles\\battle\\river_ford\\2x2_bl_rt_ford\\aa")
    check("game packs: the ford tile from the highest pack equals the test copy",
          rt is not None and rt.height.vals == tt.height.vals and rt.counts() == cnt)
    br = M.campaign_tilesets(real, 370, 355) or {}
    co = M.campaign_tilesets(real, 349, 339) or {}
    check("tile_map.png: Brundisium (port) has sea and coast, Cosentia field has forest and roads",
          ("sea" in br or "sea_coast" in br) and any("forest" in k for k in co) and "roads" in co, (br, co))
else:
    print("SKIP  game folder not found: 2 checks on the installed game")

print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
