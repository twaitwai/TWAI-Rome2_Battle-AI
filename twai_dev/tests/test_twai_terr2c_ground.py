"""test_twai_terr2c_ground.py - TERR2c: ground types, water and fords of the game's battle tiles on the TERR2 frame
(twai_terrground.py), the photo switch (twai_terrain.PHOTO_ON) and the error report with the game map (twai_diag).
A fake game folder with test packs: an L16 LF map, a 16 x 16 tile_map.tiles with four 2x2 tiles in the four rotations,
a 4x2 tile turned once, the real river ford tile of testdata/tr0 and a rock tile. The installed game is only used
when present (B1 fixture heights through the tile detail, the layer at Cosentia). test_twai_terr2c.py is the TERR2b
run fix of 29.11. (same ID, other part). Start: python twai_dev\\tests\\test_twai_terr2c_ground.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import struct
import sys
import tempfile
import time

import numpy as np

import twai_battlemap as BM
import twai_diag as D
import twai_groundfx as GX
import twai_t1fit as T1
import twai_tactics as T
import twai_terrain as TER
import twai_terrainmap as TM
import twai_terrground as TG

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
FIX = os.path.join(HERE, "testdata", "tr0", "terrain__tiles__battle__river_ford__2x2_bl_rt_ford__aa__")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def dds(a, bits):
    h, w = a.shape
    head = bytearray(128)
    head[:4] = b"DDS "
    struct.pack_into("<IIII", head, 4, 124, 0x100F, h, w)
    struct.pack_into("<I", head, 88, bits)
    return bytes(head) + a.astype("<u2" if bits == 16 else "u1").tobytes()


def write_pack(path, files, ptype=1):
    names = sorted(files)
    idx = b"".join(struct.pack("<I", len(files[n])) + n.encode("latin-1") + b"\0" for n in names)
    with open(path, "wb") as f:
        f.write(b"PFH4" + struct.pack("<6I", ptype, 0, 0, len(names), len(idx), 0) + idx)
        for n in names:
            f.write(files[n])


# ---------------------------------------------------------------- fake tile map (16 x 16 pixels, centre (8, 8))
W = H = 16
NAMES = ["terrain\\tiles\\battle\\test_set\\2x2", "terrain\\tiles\\battle\\test_set\\4x2",
         "terrain\\tiles\\battle\\river_ford\\2x2_bl_rt_ford", "terrain\\tiles\\battle\\test_rock\\2x2"]
REC = np.dtype([("a", "<i4"), ("flags", "u1"), ("kind", "u1"), ("ox", "<u2"), ("oy", "<u2"), ("q", "<u2"), ("k", "<u4")])
L0 = np.zeros(W * H, REC)
L0["flags"] = 0x10


def place(ox, oy, name, rot, sw, sh, var=0):
    gw, gh = (sw, sh) if rot % 2 == 0 else (sh, sw)
    rx, ry = [(ox, oy), (ox + gw - 1, oy), (ox + gw - 1, oy + gh - 1), (ox, oy + gh - 1)][rot]   # root corner
    root = ry * W + rx
    for y in range(oy, oy + gh):
        for x in range(ox, ox + gw):
            i = y * W + x
            L0[i] = (-(root + 1), 0x10, 7, ox, oy, 65535, 2)
    L0[root] = (name + 1, (0x10, 0x20, 0x40, 0x80)[rot], 7, ox, oy, 362, (var << 8) | 2)   # 1-based name index


for r in range(4):
    place(4 + 2 * r, 4, 0, r, 2, 2)          # test_set 2x2 in rotation 0..3 at x 4..11, y 4..5
place(4, 7, 1, 1, 4, 2)                      # test_set 4x2 turned once: 2 wide, 4 tall at (4..5, 7..10)
place(7, 8, 2, 0, 2, 2)                      # real river ford tile at (7..8, 8..9)
place(10, 8, 3, 0, 2, 2)                     # rock tile at (10..11, 8..9)
TILES = L0.tobytes() + bytes(W * H * 16) + struct.pack("<I", len(NAMES)) + b"".join(
    struct.pack("<H", len(n)) + n.encode("latin-1") for n in NAMES)
G22 = np.ones((256, 256), np.uint8)          # grass; file top left quarter sand, file top right forest
G22[:128, :128], G22[:128, 128:] = 3, 0
G42 = np.ones((256, 512), np.uint8)          # 4x2: file top left 128 x 128 sand
G42[:128, :128] = 3
GR = np.full((256, 256), 7, np.uint8)        # rock tile: enum 7 without a water map
U, V = np.meshgrid(np.arange(64), np.arange(64))
Q = (20000 + 300 * U - 200 * V).astype(np.uint16)

tmp = tempfile.mkdtemp(prefix="terr2c_")
GAME = os.path.join(tmp, "game")
os.makedirs(os.path.join(GAME, "data"))
write_pack(os.path.join(GAME, "data", "terrain3_rome2.pack"), {
    "terrain\\battles\\main_emperor\\lf_height_map.dds": dds(Q, 16),
    "terrain\\battles\\main_emperor\\tile_map.index": struct.pack("<4I", 1, W, H, 0),
    "terrain\\battles\\main_emperor\\tile_map.tiles": TILES})
tiles = {NAMES[0] + "\\aa\\ground_types.dds": dds(G22, 8), NAMES[1] + "\\aa\\ground_types.dds": dds(G42, 8),
         NAMES[3] + "\\aa\\ground_types.dds": dds(GR, 8)}
for fn in ("ground_types.dds", "hf_height_map.data", "hf_water_map.data"):
    tiles[NAMES[2] + "\\aa\\" + fn] = open(FIX + fn, "rb").read()
write_pack(os.path.join(GAME, "data", "tiles_rome2.pack"), tiles)
os.environ["APPDATA"] = os.path.join(tmp, "appdata")          # no resume save: the defender rule gives (8, 8)
os.environ["TWAI_DATA"] = os.path.join(tmp, "data")            # twai_maps of the test, never the real data folder
PB = os.path.join(GAME, BM.PREBATTLE)
FIELD = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
PLAN = {"folder": "main_emperor", "px": 8.0, "py": 8.0, "type": "land_normal", "source": "defender", "half": 1100.0}
EFF = {"stat": {"forest": {"stat_speed": 0.7}}, "move": {"inf_melee": {"forest": 0.7}},
       "enum": {0: ["forest"], 1: ["grass"], 3: ["sand"], 6: ["deep_water"], 7: ["rock", "shallow_water"], 8: ["road"]}}


def prebattle(kind="land_normal", siege="false"):
    with open(PB, "w") as f:
        f.write("event=PendingBattle\npb.ambush_battle=false\npb.seige_battle=%s\npb.battle_type=%s\n" % (siege, kind))
        f.write("defender.logical_position_x=4\ndefender.logical_position_y=715\n")   # (2 x 4, 2 (719 - 715)) = (8, 8)
        f.write("attacker.logical_position_x=4\nattacker.logical_position_y=717\n")


def pix(X, Y):
    """Battle point at the centre of tile map pixel (X, Y) (centre px (8, 8), 256 m per pixel)."""
    return (X + 0.5 - 8.0) * 256.0, (8.0 - (Y + 0.5)) * 256.0


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(FIELD)
    t.gabil.avail = {}
    t.gabil.known = True
    t.game_dir = GAME
    t._tr1_eff = EFF
    return t


def scene(tick):
    us = [{"id": "A1.%d" % (i + 1), "side": "A", "kind": "inf", "x": -200.0 + 50 * i, "z": 0.0, "men": 100,
           "visible": True, "alt": 400.0} for i in range(4)]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "phase": "battle"}


try:
    check("1 switches: TERR2C_ON on, photo capture PHOTO_ON off (owner 30.11.)", TG.TERR2C_ON is True and TER.PHOTO_ON is False)

    win, why = TG.read_window(GAME, "main_emperor", 3, 3, 12, 12)
    g = TG.group(win, 5, 5)
    check("2 tile map window by seek: the 1-based name index (TERR2c fix of TR0b), size, rotation, origin, variant",
          win is not None and g["name"] == NAMES[0] and g["size"] == (2, 2) and g["rot"] == 0 and (g["ox"], g["oy"]) == (4, 4)
          and g["var"] == 0 and TG.group(win, 8, 4)["rot"] == 2 and TG.group(win, 0, 0) is None, (why, g))

    m, why = BM.load(GAME, PLAN)
    tile = m[0] if m else None
    lay = getattr(tile, "terr2c", None)
    check("3 TERR2a load attaches the layer on the same 8 m grid (275 x 275 cells, row 0 north)",
          lay is not None and lay.n == tile.w == 275 and lay.cell == 8.0 and lay.half == 1100.0, (why, getattr(tile, "terr2c_why", "")))

    def at(X, Y):
        return lay.ground(*pix(X, Y), eff=EFF)
    exp = {0: ((4, 5), (5, 5)), 1: ((6, 4), (6, 5)), 2: ((9, 4), (8, 4)), 3: ((11, 5), (11, 4))}   # (sand, forest) pixels
    for r in range(4):
        sp, fp = exp[r]
        others = [(4 + 2 * r + dx, 4 + dy) for dx in (0, 1) for dy in (0, 1) if (4 + 2 * r + dx, 4 + dy) not in (sp, fp)]
        check("%d rotation %d: file flipped top to bottom, %d quarter turns clockwise: sand at %s, forest at %s, grass "
              "elsewhere" % (4 + r, r, r, sp, fp), at(*sp) == "sand" and at(*fp) == "forest"
              and all(at(*o) == "grass" for o in others), [(p, at(*p)) for p in (sp, fp) + tuple(others)])
    g42 = [at(X, Y) for X in (4, 5) for Y in (7, 8, 9, 10)]
    check("8 a 4x2 tile turned once fills a 2 x 4 group, the file corner at the north west pixel", g42.count(None) == 0
          and at(4, 7) == "sand" and g42.count("sand") == 1 and g42.count("grass") == 7, g42)

    xs = [pix(7, 8)[0] - 128 + 2 * i for i in range(256)]
    zs = [pix(7, 8)[1] + 128 - 2 * j for j in range(256)]
    PXs = np.array([8.0 + x / 256 for x in xs for _z in zs])
    PYs = np.array([8.0 - z / 256 for _x in xs for z in zs])
    codes, _g = TG.sample(win, PXs, PYs, TG.tile_codes, TG._img_of(GAME))
    deep = sum(1 for c in lay.codes if c == 6)
    check("9 real river ford tile: enum 6 deep water, enum 7 under the water map = shallow water (no rock left)",
          (codes == 6).any() and (codes == TG.SHALLOW).any() and not (codes == 7).any() and deep > 0,
          (np.bincount(codes.astype(int) + 1), deep))
    check("10 enum 7 without water is rock; cells without a tile stay unknown (ground and water None)",
          at(10, 8) == "rock" and lay.water(*pix(10, 8)) == "none" and at(13, 13) is None
          and lay.water(*pix(13, 13)) is None, (at(10, 8), at(13, 13)))

    sub = np.array([[1] * 10 + [8] * 6, [1] * 11 + [8] * 5, [6] * 8 + [1] * 8, [6] * 3 + [TG.SHALLOW] * 6 + [1] * 7,
                    [TG.UNKNOWN] * 9 + [1] * 7, [2] * 9 + [0] * 7])
    check("11 cell vote of the 16 samples: road from 6, water from 8 (deep or shallow by count), unknown over half, "
          "else the most frequent", TG.vote(sub).tolist() == [8, 1, 6, TG.SHALLOW, TG.UNKNOWN, 2], TG.vote(sub).tolist())

    c = np.ones((24, 24), np.int16)
    c[0:8, 0:8] = TG.SHALLOW
    c[8:16, 16:24] = 6
    c[10:13, 10:14] = 9
    cr = TG.crossings(c.ravel().tolist(), 24, 8.0, 96.0)
    kinds = sorted(x["kind"] for x in cr)
    check("12 crossings for RIV1: a block of shallow water is a ford, wooden floor next to deep water a bridge",
          kinds == ["bridge", "ford"] and abs(cr[[x["kind"] for x in cr].index("ford")]["pos"][0] - (-64.0)) < 1e-6, cr)

    # 13-17 the TR1 hook at level 1 (no Claude map)
    BM.ASYNC = False
    BM._MAPS.clear()
    prebattle()
    logs = []
    tac = tactician(logs)
    TM.update(tac, scene(1))
    bt = TM.terrain(tac)
    check("13 TR1 at level 1: source game, ground from the game tiles (sand, forest), why text and one TERR2c line",
          bt.name == "game" and bt.ground(*pix(4, 5)) == "sand" and bt.forest(*pix(5, 5)) is True
          and "ground from the game tiles (TERR2c)" in bt.why
          and sum(1 for s in logs if s.startswith("TERR2c: ground from the game tiles (")) == 1, (bt.name, bt.why, logs))
    check("14 water and crossings reach TR1 (deep water of the ford tile not passable; house and blocked unknown)",
          any(bt.water(x, pix(7, 8)[1]) == "deep" and not bt.passable(x, pix(7, 8)[1])
              for x in range(int(pix(7, 8)[0]) - 128, int(pix(8, 8)[0]) + 128, 8))
          and bt.house(0.0, 0.0) is None and bt.blocked(0.0, 0.0) is None and isinstance(bt.crossings(), list))
    u = {"id": "A1.1", "x": -700.0, "z": 700.0, "type": "x"}
    pf, pg = GX.path_speed(tac, u, (-560.0, 560.0)), GX.path_speed(tac, dict(u, x=-1000.0, z=900.0), (-560.0, 900.0))
    check("15 forest speed reaches TR1 consumers (groundfx path speed 0.7 in the forest, 1.0 on grass)",
          abs(pf - 0.7) < 1e-6 and abs(pg - 1.0) < 1e-6, (pf, pg))

    rows = ["." * 24] * 24
    ter = {"terrain": rows, "heights": ["5" * 24] * 24, "crossings": []}
    fr = TER.MapFrame(complex(100, 0), complex(-1200, 1200), False)
    TER.LAST_MAP[GAME] = (ter, fr)
    logs2 = []
    tac2 = tactician(logs2)
    tac2.map_bounds = TER.bounds(ter, fr)
    TM.update(tac2, scene(1))
    b2 = TM.terrain(tac2)
    del TER.LAST_MAP[GAME]
    check("16 Claude's map wins when present: grass from the vision map where the tiles say forest",
          b2.name == "game" and b2.ground(*pix(5, 5)) == "grass" and "from Claude's map" in b2.why, (b2.ground(*pix(5, 5)), b2.why))

    TG.TERR2C_ON = False
    BM._MAPS.clear()
    logs3 = []
    tac3 = tactician(logs3)
    TM.update(tac3, scene(1))
    b3 = TM.terrain(tac3)
    TG.TERR2C_ON = True
    check("17 switch off = TERR2a as before: heights only, ground and water None, no crossings, no TERR2c line",
          b3.name == "game" and b3.ground(*pix(5, 5)) is None and b3.water(*pix(7, 8)) is None and b3.crossings() == []
          and "unknown (no Claude map)" in b3.why and not any("TERR2c" in s for s in logs3), (b3.why, logs3))

    # 18-19 photos off
    calls = []
    TER.SHOT_PURGE_ON = False                                   # never delete photos of the real data folder here
    res = TER.on_click(time.time(), lambda *a: calls.append(a), lambda *a, **k: calls.append(a), GAME,
                       os.path.join(tmp, "terrain_log.txt"))
    st = TER.read_status(GAME)
    TER.PHOTO_ON, real_burst = True, TER.burst
    TER.burst = lambda *a, **k: "burst"
    res2 = TER.on_click(time.time(), None, None, GAME)
    TER.PHOTO_ON, TER.burst = False, real_burst
    check("18 photo switch off: a click on Attack takes no photo (no shoot, no evaluation), status off, log line; on = "
          "the photo series", res == "off" and not calls and st.get("state") == "off" and res2 == "burst"
          and "Photos off (TERR2c)" in open(os.path.join(tmp, "terrain_log.txt")).read() and not TER.map_pending(GAME),
          (res, calls, st, res2))

    class Diag:
        def __init__(self):
            self.w = []

        def warn(self, code, detail=""):
            self.w.append(code)

        def error(self, code, detail="", exc=None):
            self.w.append(code)
    d1, d2, lg = Diag(), Diag(), []
    prebattle()
    t1 = TER.terrain_text(GAME, {"units": []}, lg.append, d1)
    prebattle("settlement_standard", "true")
    t2 = TER.terrain_text(GAME, {"units": []}, lg.append, d2)
    check("19 no photo map in a field battle: no E306 (the game battle map is expected), a siege still warns",
          t1 is None and "E306" not in d1.w and "E306" in d2.w and any("no photo map (photos off)" in s for s in lg)
          and TG.game_map_expected(GAME) is False, (d1.w, d2.w, lg))

    # 20 error report
    rep = os.path.join(tmp, "report")
    os.makedirs(rep)

    def report(general, terrain):
        for n, t in (("twai_general_log.txt", general), ("twai_terrain_log.txt", terrain)):
            with open(os.path.join(rep, n), "w", encoding="utf-8") as f:
                f.write(t)
        txt = D.report(rep)
        part = txt[txt.index("CHAIN TERRAIN MAP"):].split("\n\n")[0]
        return part
    new = report("00:07:45 TERR2: map attached (main_emperor, source save, rms 6.7 m on 28 live cells)\n"
                 "00:05:50 no current terrain map (the evaluation after the click on Attack may still be running)\n",
                 "00:05:40 Photos off (TERR2c): no loading screen photo\n")
    old = report("00:05:50 no current terrain map (the evaluation after the click on Attack may still be running)\n",
                 "00:05:41 Photo (Loading screen +2.0 s, dxcam): x.png\n")
    check("20 error report: with the game battle map and photos off no ERROR in the terrain chain (16 OK); without "
          "the game map the old ERROR stays", "ERROR" not in new and "OK      12. Photos taken: off" in new
          and "OK      16. every battle had a map" in new and "ERROR   16. every battle had a map" in old, (new, old))

    # 21-22 installed game (skipped without it)
    import twai_paths
    real = twai_paths.game_dir()
    if real and os.path.isdir(os.path.join(real, "data")) and BM.read_window(real, "main_emperor", 698.0, 758.0)[0] is not None:
        d = json.load(open(os.path.join(HERE, "testdata", "t1fit_b1.json")))
        P = np.array(d["points"], float)[:, :3]
        L = d["lf"]
        q = T1.decode_window(L["q"], L["w"], L["h"])
        lf = BM.heights(q, 698.0, 758.0, P[:, 0], P[:, 1], L["x0"], L["y0"])
        rw, _w = TG.window_for(real, {"folder": "main_emperor", "px": 698.0, "py": 758.0}, 1400.0)
        hf, _g = TG.sample(rw, 698.0 + P[:, 0] / 256.0, 758.0 - P[:, 1] / 256.0, TG.tile_hf, TG._img_of(real))
        r0, r1 = P[:, 2] - lf, P[:, 2] - lf - hf
        rms0, rms1 = float(np.sqrt((r0 ** 2).mean())), float(np.sqrt(np.nanmean(r1 ** 2)))
        check("21 B1 fixture (real unit heights at Cosentia): LF + tile hf with this placement rms under 1 m (LF alone "
              "about 5 m): the placement is right", rms1 < 1.0 and rms0 > 3.0 and not np.isnan(hf).any(), (rms0, rms1))
        rp = {"folder": "main_emperor", "px": 698.0, "py": 756.0, "type": "land_normal", "source": "save", "half": 1100.0}
        BM._MAPS.clear()
        mr, _w = BM.load(real, rp)
        rl = getattr(mr[0], "terr2c", None) if mr else None
        sh = rl.shares() if rl else {}
        check("22 real battle at Cosentia (698, 756): forest, grass and road from the tiles, no unknown cells",
              rl is not None and sh.get("grass", 0) > 0.5 and sh.get("forest", 0) > 0.05 and sh.get("road", 0) > 0.002
              and TG.UNKNOWN not in rl.codes, sh)
    else:
        print("SKIP  21-22 installed game not found")
finally:
    BM.ASYNC, TG.TERR2C_ON, TER.PHOTO_ON, TER.SHOT_PURGE_ON = True, True, False, True
    BM._MAPS.clear()
    shutil.rmtree(tmp, ignore_errors=True)

print("RESULT: %s (%d)" % ("OK" if not fails else "FAILED", len(fails)))
sys.exit(len(fails))
