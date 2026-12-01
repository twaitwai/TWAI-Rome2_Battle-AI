"""test_twai_terr2a.py - TERR2a: the game's battle height map as the TR1 game source (twai_battlemap.py).
A fake game folder with a small test pack (an L16 lf_height_map.dds with a known plane), a fake resume save (CAAB ESF
with an LZMA block) under a test %APPDATA%, prebattle files, the TR1 hook with live unit heights, Claude's map, and the
B1 fixture (testdata/t1fit_b1.json, real unit heights at Cosentia). The installed game is only used when present.
Start: python twai_dev\\tests\\test_twai_terr2a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import lzma
import os
import shutil
import struct
import sys
import tempfile
import time

import numpy as np

import twai_battlemap as BM
import twai_position as TP
import twai_t1fit as T1
import twai_tactics as T
import twai_terr2 as R
import twai_terrain as TER
import twai_terrainmap as TM

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- writers (test only)

def varint(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    return bytes(reversed(out))


def rec(idx, ver, payload):
    if ver > 15:
        return bytes([0xA0]) + struct.pack("<HB", idx, ver) + varint(len(payload)) + payload
    return bytes([0x80 | (ver << 1) | (idx >> 8), idx & 0xFF]) + varint(len(payload)) + payload


def esf(names, body, ascii_strings=()):
    root = bytes([0x80]) + struct.pack("<HB", 0, 0) + varint(len(body)) + body
    tail = struct.pack("<H", len(names)) + b"".join(struct.pack("<H", len(n)) + n.encode() for n in names)
    tail += struct.pack("<I", 0)
    tail += struct.pack("<I", len(ascii_strings)) + b"".join(struct.pack("<H", len(s)) + s.encode() +
                                                             struct.pack("<I", i) for i, s in enumerate(ascii_strings))
    return b"\xca\xab\x00\x00" + struct.pack("<III", 0, 0, 16 + len(root)) + root + tail


def save_bytes(share, btype="land_normal", folder="main_emperor"):
    """A campaign save with the battle setup (AUTO_GENERATOR_INPUT v26) in an LZMA block, like the game's resume."""
    strs = ["", btype, "terrain/battles/%s/" % folder]
    agi = (b"\x0f" + struct.pack("<I", 0) + b"\x0c" + struct.pack("<2f", 0.0, -1.0) + b"\x0c"
           + struct.pack("<2f", 2048.0, 2048.0) + b"\x0f" + struct.pack("<I", 1) + b"\x13" + b"\x0f"
           + struct.pack("<I", 2) + b"\x0c" + struct.pack("<2f", share[0], share[1]) + b"\x12")
    names = ["root", "BATTLE_SETUP", "BATTLE_SETUP_INFO", "AUTO_GENERATOR_INPUT"]
    inner = esf(names, rec(1, 1, rec(2, 32, rec(3, 26, agi))), strs)
    packed = lzma.compress(inner, format=lzma.FORMAT_ALONE)
    props, blob = packed[:5], packed[13:]
    snames = ["CAMPAIGN_SAVE_GAME", "SAVE_GAME_HEADER", "COMPRESSED_DATA", "COMPRESSED_DATA_INFO"]
    info = rec(3, 0, b"\x08" + struct.pack("<I", len(inner)) + b"\x46" + varint(5) + props)
    return esf(snames, rec(1, 5, b"\x12") + rec(2, 0, b"\x46" + varint(len(blob)) + blob + info))


def dds_l16(q):
    h, w = q.shape
    head = bytearray(128)
    head[:4] = b"DDS "
    struct.pack_into("<IIII", head, 4, 124, 0x100F, h, w)
    struct.pack_into("<I", head, 88, 16)
    return bytes(head) + q.astype("<u2").tobytes()


def write_pack(path, files, ptype=1):
    names = sorted(files)
    idx = b"".join(struct.pack("<I", len(files[n])) + n.encode("latin-1") + b"\0" for n in names)
    with open(path, "wb") as f:
        f.write(b"PFH4" + struct.pack("<6I", ptype, 0, 0, len(names), len(idx), 0) + idx)
        for n in names:
            f.write(files[n])


def prebattle(path, btype="land_normal", dx=5, dy=714, ax=5, ay=716, ambush="false"):
    with open(path, "w") as f:
        f.write("event=PendingBattle\npb.ambush_battle=%s\npb.battle_type=%s\n" % (ambush, btype))
        f.write("defender.logical_position_x=%d\ndefender.logical_position_y=%d\n" % (dx, dy))
        f.write("attacker.logical_position_x=%d\nattacker.logical_position_y=%d\n" % (ax, ay))


def touch(path, t):
    os.utime(path, (t, t))


# ---------------------------------------------------------------- fake game folder and %APPDATA%

tmp = tempfile.mkdtemp(prefix="terr2a_")
GAME = os.path.join(tmp, "game")
os.makedirs(os.path.join(GAME, "data"))
U, V = np.meshgrid(np.arange(64), np.arange(64))
Q = (20000 + 300 * U - 200 * V).astype(np.uint16)       # plane: rises east and north
write_pack(os.path.join(GAME, "data", "terrain3_rome2.pack"),
           {"terrain\\battles\\main_emperor\\lf_height_map.dds": dds_l16(Q),
            "terrain\\battles\\main_bad\\lf_height_map.dds": b"DDS " + bytes(124) + b"\0\0"})
os.environ["APPDATA"] = os.path.join(tmp, "appdata")
RES = BM.default_resume()
os.makedirs(os.path.dirname(RES))
PB = os.path.join(GAME, BM.PREBATTLE)
SHARE = (10.0 / BM.TILE_W, 10.0 / BM.TILE_H)          # centre pixel (10, 10) = defender (5, 714): LF (40, 40)
FIELD = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
NOW = time.time()


def true_h(x, z, px=10.0, py=10.0):
    u, v = 4 * px + x / 64.0, 4 * py - z / 64.0
    return (20000 + 300 * u - 200 * v) * 3000.0 / 65535.0 - 20.0


def scenario(save=True, save_age=10, pb_age=20, btype="land_normal", save_type="land_normal", share=SHARE, raw=None):
    prebattle(PB, btype)
    touch(PB, NOW - pb_age)
    if os.path.exists(RES):
        os.remove(RES)
    if save:
        with open(RES, "wb") as f:
            f.write(raw if raw is not None else save_bytes(share, save_type))
        touch(RES, NOW - save_age)


try:
    # 1-9 frame choice
    scenario()
    p, why = BM.choose(GAME, FIELD, NOW)
    check("1 fresh save newer than the prebattle: source save, folder, centre px (10, 10), type",
          p and p["source"] == "save" and p["folder"] == "main_emperor" and abs(p["px"] - 10) < 1e-3
          and abs(p["py"] - 10) < 1e-3 and p["type"] == "land_normal" and why == "", (p, why))
    scenario(save_age=2000, pb_age=20)
    p, why = BM.choose(GAME, FIELD, NOW)
    check("2 stale save of an earlier battle (2000 s old): defender rule, reason given", p and p["source"] == "defender"
          and (p["px"], p["py"]) == (10.0, 10.0) and "older than" in why, (p, why))
    scenario(save_age=30, pb_age=10)
    p, why = BM.choose(GAME, FIELD, NOW)
    check("3 save older than twai_prebattle.txt: not used, defender rule", p and p["source"] == "defender"
          and "older than twai_prebattle" in why, (p, why))
    scenario(share=(400.0 / BM.TILE_W, 300.0 / BM.TILE_H))
    p, why = BM.choose(GAME, FIELD, NOW)
    check("4 save centre far from both armies of the prebattle: not used, defender rule",
          p and p["source"] == "defender" and "far from both armies" in why, (p, why))
    scenario(save=False, btype="land_bridge")
    p, why = BM.choose(GAME, dict(FIELD, battle_type="land_bridge"), NOW)
    check("5 defender rule only for land_normal: land_bridge without a save gives no map",
          p is None and "only for land_normal" in why, (p, why))
    scenario(btype="land_ambush", save_type="land_ambush")
    a1 = BM.choose(GAME, dict(FIELD, kind="ambush", battle_type="land_ambush"), NOW)
    a2 = BM.choose(GAME, dict(FIELD, battle_type="land_ambush"), NOW)
    scenario(save_type="land_ambush")
    a3 = BM.choose(GAME, FIELD, NOW)
    check("6 ambush gives none (battle kind, prebattle type); an ambush save is not used",
          a1[0] is None and a2[0] is None and a3[0] is not None and a3[0]["source"] == "defender"
          and "land_ambush" in a3[1], (a1, a2, a3))
    scenario()
    c1 = BM.choose(GAME, None, NOW)
    c2 = BM.choose(GAME, dict(FIELD, kind="siege"), NOW)
    c3 = BM.choose(None, FIELD, NOW)
    check("7 custom battle (no fresh prebattle), siege, no game folder: no map",
          c1[0] is None and "custom battle" in c1[1] and c2[0] is None and c3[0] is None, (c1, c2, c3))
    scenario(raw=b"\xca\xab\x00\x00garbage")
    p, why = BM.choose(GAME, FIELD, NOW)
    check("8 unreadable save: defender rule, reason 'unreadable'", p and p["source"] == "defender"
          and "unreadable" in why, (p, why))
    scenario(pb_age=4000)
    p4, why4 = BM.choose(GAME, FIELD, NOW)
    os.remove(PB)
    p5, why5 = BM.choose(GAME, FIELD, NOW)
    check("9 old or missing twai_prebattle.txt: no map", p4 is None and p5 is None and "older" in why4
          and "no twai_prebattle" in why5, (why4, why5))

    # 10-14 rows from the test pack, heights at known points, cache
    w, why = BM.read_window(GAME, "main_emperor", 10.0, 10.0)
    check("10 rows read from the test pack: window around LF (40, 40), raw q as written",
          w is not None and w[3] == "terrain3_rome2.pack" and (w[1], w[2]) == (20, 20) and w[0].shape == (41, 41)
          and int(w[0][20, 20]) == int(Q[40, 40]), (why, w and (w[1], w[2], w[0].shape)))
    plan = {"folder": "main_emperor", "px": 10.0, "py": 10.0, "type": "land_normal", "source": "save", "half": 1100.0}
    m, why = BM.load(GAME, plan)
    tile, fr = m
    pts = [(0.0, 0.0), (640.0, 0.0), (0.0, 640.0), (-1000.0, 1000.0)]
    err = max(abs(BM.map_height(tile, fr, x, z) - true_h(x, z)) for x, z in pts)
    check("11 heights at known points: q * 3000 / 65535 - 20, x east = +u, z north = -v (cell centres exact)",
          err < 1e-6 and tile.w == 275 and fr["x0"] == -1100.0 and fr["z0"] == 1100.0, (err, tile.w, fr))
    gs = TM.GameSource(tile, fr)
    check("12 TR1 GameSource reads the same heights (frame convention)", abs(gs.height(640.0, 0.0) - true_h(640, 0)) < 1e-6
          and gs.height(1200.0, 0.0) is None, gs.height(640.0, 0.0))
    m2, _w = BM.load(GAME, plan)
    check("13 the decoded map is cached (same object)", m2[0] is tile, m2)
    e1 = BM.read_window(GAME, "main_bad", 10.0, 10.0)
    e2 = BM.read_window(GAME, "main_emperor", 3.0, 3.0)
    e3 = BM.read_window(GAME, "nowhere", 10.0, 10.0)
    check("14 broken DDS, a centre at the map edge, a missing folder: no map with a reason",
          e1[0] is None and "16 bit" in e1[1] and e2[0] is None and "edge" in e2[1] and e3[0] is None, (e1, e2, e3))

    # 15-21 the TR1 hook with live heights
    def tactician(logs):
        t = T.Tactician(DB, log=logs.append)
        t.battle = dict(FIELD)
        t.gabil.avail = {}
        t.gabil.known = True
        t.game_dir = GAME
        t._tr1_eff = None
        return t

    def units(dh=0.0, n=8):
        out = []
        for i in range(n):
            x, z = -300.0 + 84.0 * i, -200.0 + 50.0 * (i % 3)
            out.append({"id": "A1.%d" % (i + 1), "side": "A", "kind": "inf", "x": x, "z": z, "men": 100,
                        "visible": True, "alt": true_h(x, z) + dh})
        return out

    def scene(tick, us):
        return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "phase": "battle"}

    BM.ASYNC = False
    scenario()
    logs = []
    tac = tactician(logs)
    TM.update(tac, scene(1, units()))
    bt = TM.terrain(tac)
    check("15 attach at the first tick: tac.tr1_game, TR1 source game, map heights, log 'battle map loaded'",
          tac.__dict__.get("tr1_game") is not None and bt.name == "game" and abs(bt.height(500.0, 500.0) - true_h(500, 500)) < 1.5
          and any("TERR2: battle map loaded (main_emperor, source save" in s for s in logs), logs)
    TM.update(tac, scene(5, units()))
    check("16 no live check before 10 ticks", tac.__dict__["terr2"]["state"] == "attached"
          and not any("map attached" in s for s in logs), tac.__dict__["terr2"]["state"])
    TM.update(tac, scene(12, units()))
    check("17 live check after 10 ticks passes: 'TERR2: map attached (main_emperor, source save, rms ...)', map kept",
          any(s.startswith("TERR2: map attached (main_emperor, source save, rms") for s in logs)
          and tac.__dict__.get("tr1_game") is not None and TM.terrain(tac).name == "game", logs)
    src, txt = TP.source(tac)
    check("18 TERR1 takes the map at once (game map files, checked against the live cells)",
          "game map files, checked against" in txt, txt)

    logs2 = []
    tac2 = tactician(logs2)
    for tk in (1, 6, 11, 12):
        TM.update(tac2, scene(tk, units(dh=30.0)))
    check("19 live heights 30 m off: 'TERR2: map dropped (rms ...)', tr1_game removed, TR1 back to live",
          any(s.startswith("TERR2: map dropped (rms ") for s in logs2) and not tac2.__dict__.get("tr1_game")
          and TM.terrain(tac2).name == "live", logs2)

    rows = ["TTTTTTTTTTTT....HHHH...."] * 24
    ter = {"terrain": rows, "heights": ["9" * 24] * 24, "crossings": []}
    frame = TER.MapFrame(complex(25, 0), complex(-300, 300), False)
    TER.LAST_MAP[GAME] = (ter, frame)
    logs3 = []
    tac3 = tactician(logs3)
    tac3.map_bounds = TER.bounds(ter, frame)
    TM.update(tac3, scene(1, units()))
    TM.update(tac3, scene(2, units()))
    b3 = TM.terrain(tac3)
    vs = TM.VisionSource(ter, frame)
    probe = [(-250.0, 0.0), (-150.0, 100.0), (150.0, -100.0), (250.0, 0.0)]
    same = all(b3.ground(x, z) == vs.ground(x, z) and b3.house(x, z) == vs.house(x, z) for x, z in probe)
    check("20 Claude's ground kept with the game heights: forest and houses from the vision map, heights from the map",
          b3.name == "game" and same and any(b3.ground(x, z) == "forest" for x, z in probe)
          and any(b3.house(x, z) for x, z in probe) and abs(b3.height(-250.0, 0.0) - true_h(-250, 0)) < 1.5, (
              b3.name, [(b3.ground(x, z), vs.ground(x, z)) for x, z in probe]))
    del TER.LAST_MAP[GAME]
    check("21 without Claude's map: heights known, ground and water unknown (None), no crossings",
          bt.ground(0.0, 0.0) is None and bt.water(0.0, 0.0) is None and bt.crossings() == []
          and bt.height(0.0, 0.0) is not None)

    # 22 switch off
    BM.TERR2_ON = False
    logs4 = []
    tac4 = tactician(logs4)
    TM.update(tac4, scene(1, units()))
    BM.TERR2_ON = True
    check("22 switch off: no map, no TERR2 line, TR1 as before (live)", not tac4.__dict__.get("tr1_game")
          and not any("TERR2" in s for s in logs4) and TM.terrain(tac4).name == "live", logs4)

    # 23 background load and the no-map log
    BM.ASYNC = True
    BM._MAPS.clear()
    logs5 = []
    tac5 = tactician(logs5)
    t0 = time.time()
    tk = 1
    while not tac5.__dict__.get("tr1_game") and time.time() - t0 < 10:
        TM.update(tac5, scene(tk, units()))
        tk += 1
        time.sleep(0.02)
    logs6 = []
    tac6 = tactician(logs6)
    tac6.battle = dict(FIELD, kind="ambush", battle_type="land_ambush")
    for tk2 in range(1, 200):
        TM.update(tac6, scene(tk2, units()))
        if tac6.__dict__["terr2"]["state"] != "loading":
            break
        time.sleep(0.01)
    check("23 background thread: the map attaches on a later tick; an ambush logs 'no battle map' once",
          tac5.__dict__.get("tr1_game") is not None and sum(1 for s in logs6 if "TERR2: no battle map" in s) == 1
          and not tac6.__dict__.get("tr1_game"), (logs5[-2:], logs6))
    BM.ASYNC = False

    # 24 B1 fixture: real unit heights at Cosentia on the defender rule frame through the module's map
    d = json.load(open(os.path.join(HERE, "testdata", "t1fit_b1.json")))
    L = d["lf"]
    q = T1.decode_window(L["q"], L["w"], L["h"])
    P = np.array(d["points"], float)[:, :3]
    tb, fb = BM.build(q, L["x0"], L["y0"], 698.0, 758.0)
    r = [BM.map_height(tb, fb, x, z) - h for x, z, h in P if BM.map_height(tb, fb, x, z) is not None]
    rms = (sum(v * v for v in r) / len(r)) ** 0.5
    check("24 B1 fixture: map minus logged unit heights rms under 5 m (no fitted parameter)", rms < 5.0 and len(r) == len(P),
          (rms, len(r)))

    # 25 the research tool uses this reader; the long form search finds the v26 record of a save
    with open(RES, "wb") as f:
        f.write(save_bytes(SHARE))
    inner = BM.Esf(BM.unpack_save(save_bytes(SHARE)))
    check("25 research tool imports the runtime reader; fast long form search finds AUTO_GENERATOR_INPUT v26",
          R.battle_setup is BM.battle_setup and R.Esf is BM.Esf and [v for v, _f in inner.find("AUTO_GENERATOR_INPUT", True)] == [26]
          and BM.battle_setup(RES)["folder"] == "main_emperor", inner.find("AUTO_GENERATOR_INPUT", True))
finally:
    BM.ASYNC, BM.TERR2_ON = True, True
    shutil.rmtree(tmp, ignore_errors=True)

print("RESULT: %s (%d)" % ("OK" if not fails else "FAILED", len(fails)))
sys.exit(len(fails))
