"""test_twai_hint1.py - HINT1: the game's ai_hint polylines of the battle tiles on the TERR2 frame (twai_terrhints.py):
type names, the .markers parser (twai_stadt) on bytes, the placement in all four rotations, near(), crossings, the
switch, tiles without or with empty hint files, the log line and the capped briefing part. A fake game folder with test
packs (16 x 16 tile map, a 2x2 test tile with a hint file in rotations 0 to 3, a tile without, one with an empty hint
file, one with a list file). The installed game is only used when present (Cosentia, one river crossing).
Start: python twai_dev\\tests\\test_twai_hint1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import shutil
import struct
import tempfile

import numpy as np

import twai_battlemap as BM
import twai_tactics as T
import twai_terrainmap as TM
import twai_terraintac as TT
import twai_terrground as TG
import twai_terrhints as TH

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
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


def markers(entries, types, lst=False):
    """Bytes of a .markers file in the layout twai_stadt.read_types reads: entries = polylines (list file: groups of
    polylines), types = {type number: [entry index]}."""
    name = "AI_HINT_POLYLINE_LIST_MARKER" if lst else "AI_HINT_POLYLINE_MARKER"
    b = bytearray(b"\0" * 6 + struct.pack("<H", len(name)) + name.encode("utf-16-le") + b"\0" * 12)
    b += struct.pack("<3I", 1, 1, len(entries))

    def poly(pl):
        return struct.pack("<I", len(pl)) + b"".join(struct.pack("<2f", x, y) for x, y in pl)
    for e in entries:
        b += (struct.pack("<I", len(e)) + b"".join(poly(pl) for pl in e)) if lst else poly(e)
    b += struct.pack("<H", len(types))
    for t, ix in types.items():
        b += struct.pack("<HII", 1, t, len(ix)) + struct.pack("<%dI" % len(ix), *ix)
    return bytes(b)


# ---------------------------------------------------------------- fake tile map (16 x 16 pixels, centre (8, 8))
W = H = 16
NAMES = ["terrain\\tiles\\battle\\test_set\\2x2", "terrain\\tiles\\battle\\test_plain\\2x2",
         "terrain\\tiles\\battle\\test_empty\\2x2", "terrain\\tiles\\battle\\test_list\\2x2"]
REC = np.dtype([("a", "<i4"), ("flags", "u1"), ("kind", "u1"), ("ox", "<u2"), ("oy", "<u2"), ("q", "<u2"), ("k", "<u4")])
L0 = np.zeros(W * H, REC)
L0["flags"] = 0x10


def place(ox, oy, name, rot, sw, sh, var=0):
    gw, gh = (sw, sh) if rot % 2 == 0 else (sh, sw)
    rx, ry = [(ox, oy), (ox + gw - 1, oy), (ox + gw - 1, oy + gh - 1), (ox, oy + gh - 1)][rot]
    root = ry * W + rx
    for y in range(oy, oy + gh):
        for x in range(ox, ox + gw):
            L0[y * W + x] = (-(root + 1), 0x10, 7, ox, oy, 65535, 2)
    L0[root] = (name + 1, (0x10, 0x20, 0x40, 0x80)[rot], 7, ox, oy, 362, (var << 8) | 2)


for r in range(4):
    place(4 + 2 * r, 4, 0, r, 2, 2)          # test_set 2x2 with hints in rotation 0..3 at x 4..11, y 4..5
place(4, 8, 1, 0, 2, 2)                      # no hint file
place(7, 8, 2, 0, 2, 2)                      # empty hint file
place(10, 8, 3, 0, 2, 2)                     # list file (siege_palisade_edge)
TILES = L0.tobytes() + bytes(W * H * 16) + struct.pack("<I", len(NAMES)) + b"".join(
    struct.pack("<H", len(n)) + n.encode("latin-1") for n in NAMES)
EDGE = [(0.0, 0.0), (256.0, 0.0)]                                          # north edge of the unturned tile
BOX = [(100.0, 120.0), (156.0, 120.0), (156.0, 136.0), (100.0, 136.0), (100.0, 120.0)]   # 112 x 32 m
HINTS = markers([EDGE, BOX, [(10.0, 10.0), (20.0, 20.0)]], {20: [0], 18: [1], 8: [2]})
LIST = markers([[[(0.0, 128.0), (256.0, 128.0)], [(128.0, 0.0), (128.0, 256.0)]]], {40: [0]}, lst=True)
G = np.ones((256, 256), np.uint8)

tmp = tempfile.mkdtemp(prefix="hint1_")
GAME = os.path.join(tmp, "game")
os.makedirs(os.path.join(GAME, "data"))
write_pack(os.path.join(GAME, "data", "terrain3_rome2.pack"), {
    "terrain\\battles\\main_emperor\\lf_height_map.dds": dds(np.full((64, 64), 20000, np.uint16), 16),
    "terrain\\battles\\main_emperor\\tile_map.index": struct.pack("<4I", 1, W, H, 0),
    "terrain\\battles\\main_emperor\\tile_map.tiles": TILES})
tiles = {n + "\\aa\\ground_types.dds": dds(G, 8) for n in NAMES}
tiles[NAMES[0] + "\\aa\\ai_hint_polyline_marker.markers"] = HINTS
tiles[NAMES[2] + "\\aa\\ai_hint_polyline_marker.markers"] = b""
tiles[NAMES[3] + "\\aa\\ai_hint_polyline_list_marker.markers"] = LIST
write_pack(os.path.join(GAME, "data", "tiles_rome2.pack"), tiles)
os.environ["APPDATA"] = os.path.join(tmp, "appdata")          # no resume save: the defender rule gives (8, 8)
os.environ["TWAI_DATA"] = os.path.join(tmp, "data")
PB = os.path.join(GAME, BM.PREBATTLE)
PLAN = {"folder": "main_emperor", "px": 8.0, "py": 8.0, "type": "land_normal", "source": "defender", "half": 1100.0}


def pix(X, Y):
    """Battle point of tile map pixel corner (X, Y) (centre px (8, 8), 256 m per pixel)."""
    return (X - 8.0) * 256.0, (8.0 - Y) * 256.0


def prebattle():
    with open(PB, "w") as f:
        f.write("event=PendingBattle\npb.ambush_battle=false\npb.seige_battle=false\npb.battle_type=land_normal\n")
        f.write("defender.logical_position_x=4\ndefender.logical_position_y=715\n")
        f.write("attacker.logical_position_x=4\nattacker.logical_position_y=717\n")


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.gabil.avail = {}
    t.gabil.known = True
    t.game_dir = GAME
    t._tr1_eff = {"stat": {}, "move": {}, "enum": {1: ["grass"]}}
    return t


def scene(tick, z=900.0):
    us = [{"id": "A1.%d" % (i + 1), "side": "A", "kind": "inf", "x": -900.0 + 60 * i, "z": z, "men": 100,
           "visible": True, "alt": 400.0, "routing": False, "type": "Rom_Hastati_Early_Allied", "bearing": 0.0,
           "general": False, "moving": False, "ammo": None, "width": None, "hidden": False} for i in range(4)]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "phase": "battle"}


def close(a, b, tol=1e-3):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


try:
    check("1 switch HINT1_ON on; type names: 20 river_edge, 18 bridge_crossing, 39 default_deployment_line, unknown 8 "
          "keeps its number (type_8), names pass through",
          TH.HINT1_ON is True and TH.type_name(20) == "river_edge" and TH.type_name(18) == "bridge_crossing"
          and TH.type_name(39) == "default_deployment_line" and TH.type_name(8) == "type_8"
          and TH.type_name("type_8") == "type_8" and TH.type_name("20") == "river_edge")

    p = TH.parse(HINTS)
    pl = TH.parse(LIST)
    check("2 parser of twai_stadt on bytes: types with their polylines, the list file flattened to its polylines",
          sorted(p) == ["bridge_crossing", "river_edge", "type_8"] and p["river_edge"] == [EDGE]
          and len(p["bridge_crossing"][0]) == 5 and list(pl) == ["siege_palisade_edge"] and len(pl["siege_palisade_edge"]) == 2,
          (p, pl))
    check("3 an empty, a broken or a missing file gives no hints and no exception",
          TH.parse(b"") == {} and TH.parse(b"\x00" * 40) == {} and TH.parse(HINTS[:-7]) == {} and TH.parse(None) == {})

    rng = np.random.default_rng(3)
    ok, bad = True, []
    for size in ((2, 2), (4, 2), (2, 3)):
        for rot in range(4):
            g = {"size": size, "rot": rot, "ox": 10, "oy": 20}
            for x, y in rng.uniform(0, 1, (20, 2)) * (size[0] * 128, size[1] * 128):
                PX, PY = TH.place(g, x, y)
                u, v = TG.tile_uv(g, np.array([PX]), np.array([PY]))
                if not close((float(u[0]), float(v[0])), (x, size[1] * 128 - y)):
                    ok = False
                    bad.append((size, rot, x, y, float(u[0]), float(v[0])))
    check("4 placement is the forward of the TERR2c rule: tile_uv(place(x, y)) = (x, H - y) for 3 sizes, 4 rotations, "
          "240 points", ok, bad[:3])

    g = {"size": (4, 2), "ox": 10, "oy": 20}
    corners = [TH.place(dict(g, rot=r), 0.0, 0.0) for r in range(4)]
    check("5 the north west corner of the tile turns clockwise: rotation 0 NW, 1 NE, 2 SE, 3 SW of its group "
          "(4x2 tile: 4 x 2 group, turned 2 x 4)", corners == [(10.0, 20.0), (12.0, 20.0), (14.0, 22.0), (10.0, 24.0)],
          corners)

    m, why = BM.load(GAME, PLAN)
    tile = m[0] if m else None
    lay = getattr(tile, "hints", None)
    check("6 the TERR2a load attaches tile.hints with every type (4 river edges, 4 crossings, 4 type_8, 2 palisade)",
          lay is not None and len(lay.get("river_edge", [])) == 4 and len(lay.get("bridge_crossing", [])) == 4
          and len(lay.get("type_8", [])) == 4 and len(lay.get("siege_palisade_edge", [])) == 2,
          (why, getattr(tile, "hints_why", None), lay and {k: len(v) for k, v in lay.items()}))

    exp = {0: (pix(4, 4), pix(6, 4)), 1: (pix(8, 4), pix(8, 6)), 2: (pix(10, 6), pix(8, 6)), 3: (pix(10, 6), pix(10, 4))}
    for r in range(4):
        e = [pl for pl in (lay or {}).get("river_edge", []) if close(pl[0], exp[r][0]) and close(pl[1], exp[r][1])]
        check("%d rotation %d: the north edge of the tile lies on the %s edge of its group in battle (x, z)" % (
            7 + r, r, ("north", "east", "south", "west")[r]), len(e) == 1, ((lay or {}).get("river_edge"), exp[r]))

    info = getattr(tile, "hints_info", {})
    check("11 tiles without a hint file or with an empty one: no crash, counted (5 of 7 tiles carry hints)",
          info.get("tiles") == 7 and info.get("tiles_with_hints") == 5, info)

    line = TH.summary(tile)
    check("12 one log line per battle: 'HINT1: 14 lines: bridge_crossing 4, river_edge 4, type_8 4, siege_palisade_edge 2'",
          line.startswith("HINT1: 14 lines: bridge_crossing 4, river_edge 4, type_8 4, siege_palisade_edge 2 ("), line)

    pz = pix(4, 4)[1]
    q = (pix(5, 4)[0], pz - 30.0)
    n = TH.near(tile, q, "river_edge")
    check("13 near(): nearest point on the segment and its distance; a radius cuts it off; type by number or list",
          n is not None and close(n["point"], (q[0], pz)) and abs(n["dist"] - 30.0) < 1e-6 and n["type"] == "river_edge"
          and TH.near(tile, q, 20, radius=10.0) is None and TH.near(tile, q, [18, 20])["type"] == "river_edge"
          and TH.near(tile, q, "type_99") is None, n)

    cr = TH.crossings(tile)
    c0 = [c for c in cr if pix(4, 4)[0] <= c["pos"][0] <= pix(6, 4)[0]][0]
    exp_pos = (pix(4, 4)[0] + 2.0 * 128.0, pz - 2.0 * 128.0)
    check("14 crossing of a bridge box: its centre, the midpoints of the short sides as the way over, width 32 m",
          len(cr) == 4 and close(c0["pos"], exp_pos) and abs(c0["width"] - 32.0) < 1e-6 and abs(c0["length"] - 112.0) < 1e-6
          and close(c0["ends"][0], (pix(4, 4)[0] + 312.0, pz - 256.0)), c0)
    seg = TH.crossing_of([(0.0, 0.0), (10.0, 20.0)])
    check("15 crossing of an open line: the segment midpoint", close(seg["pos"], (5.0, 10.0)) and seg["width"] == 0.0, seg)

    many = {t: [[(0.0, 50.0 + 10 * i), (100.0, 50.0 + 10 * i)] for i in range(6)] for t in TH.TEXT_ORDER}
    many["type_8"] = [[(0.0, 0.0), (5.0, 5.0)]]
    many["river_edge"].append([(5000.0, 5000.0), (5100.0, 5000.0)])
    txt = TH.text_lines(many, [(0.0, 0.0)])
    check("16 Claude text: header plus at most 7 type lines, each at most 160 characters, unnamed types left out, "
          "bridge first", len(txt) == TH.TEXT_MAX_LINES and all(len(s) <= TH.TEXT_LINE_CHARS for s in txt)
          and not any("type_8" in s for s in txt) and txt[1].startswith("- bridge_crossing:")
          and "river_edge: 6 lines" in txt[2], txt)
    check("17 Claude text: only lines near the armies (none within 400 m: no text)",
          TH.text_lines({"river_edge": [[(5000.0, 5000.0), (5100.0, 5000.0)]]}, [(0.0, 0.0)]) == [])

    BM.ASYNC = False
    BM._MAPS.clear()
    prebattle()
    logs = []
    tac = tactician(logs)
    st = scene(1)
    TM.update(tac, st)
    check("18 the TR1 tick logs one HINT1 line per battle and hints(tac) finds the layer through the TERR2 map",
          sum(1 for s in logs if s.startswith("HINT1: 14 lines:")) == 1 and len(TH.hints(tac, "river_edge")) == 4, logs)
    bl = TT.brief_lines(tac, st)
    hl = [s for s in bl if s.startswith("GAME MAP HINTS") or s.startswith("- river_edge") or s.startswith("- bridge")]
    check("19 the TR1 briefing (TERRAIN FACTS) carries the hint part for the lines near the units",
          len(hl) >= 2 and hl[0].startswith("GAME MAP HINTS ("), bl)
    tac.terr2["state"] = "dropped"
    check("20 a dropped TERR2 map (live heights disagree) gives no hints", TH.hints(tac) == {} and TH.brief_lines(tac, st) == [])

    TH.HINT1_ON = False
    BM._MAPS.clear()
    m2, _w = BM.load(GAME, PLAN)
    logs2 = []
    tac2 = tactician(logs2)
    TM.update(tac2, scene(1))
    bl2 = TT.brief_lines(tac2, scene(1))
    TH.HINT1_ON = True
    check("21 switch off: no layer (tile.hints None), no HINT1 log line, no briefing part, queries empty",
          getattr(m2[0], "hints", None) is None and not any("HINT1" in s for s in logs2)
          and not any("GAME MAP HINTS" in s for s in bl2) and TH.hints(m2[0]) == {}, (logs2, bl2))

    import twai_paths
    real = twai_paths.game_dir()
    if real and os.path.isdir(os.path.join(real, "data")) and BM.read_window(real, "main_emperor", 698.0, 756.0)[0] is not None:
        BM._MAPS.clear()
        rm, _w = BM.load(real, {"folder": "main_emperor", "px": 698.0, "py": 756.0, "type": "land_normal",
                                "source": "test", "half": 1100.0})
        rl = rm[0].hints or {}
        check("22 real game, Cosentia (698, 756): hint lines of the ambush types, no river (TERR2c: no water)",
              len(rl.get("ambush_missile_line", [])) > 0 and not rl.get("river_edge"), TH.summary(rm[0]))
        BM._MAPS.clear()
        rm, _w = BM.load(real, {"folder": "main_emperor", "px": 542.0, "py": 404.0, "type": "land_normal",
                                "source": "test", "half": 600.0})
        lay3 = rm[0].terr2c
        wet = [(-lay3.half + (i % lay3.n + 0.5) * lay3.cell, lay3.half - (i // lay3.n + 0.5) * lay3.cell)
               for i, c in enumerate(lay3.codes) if c in (6, TG.SHALLOW, 9)]
        ds = [min(math.hypot(c["pos"][0] - w[0], c["pos"][1] - w[1]) for w in wet) for c in TH.crossings(rm[0])
              if abs(c["pos"][0]) < 500 and abs(c["pos"][1]) < 500]
        check("23 real game, river crossing tile (541, 403, turned once): bridge_crossing centres on TERR2c water "
              "(within 16 m)", len(ds) >= 1 and max(ds) <= 16.0, (ds, TH.summary(rm[0])))
    else:
        print("      (no installed game: checks 22 and 23 skipped)")
finally:
    BM.ASYNC, TH.HINT1_ON = True, True
    BM._MAPS.clear()
    shutil.rmtree(tmp, ignore_errors=True)

if fails:
    print("RESULT hint1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT hint1: OK (0 errors)")
