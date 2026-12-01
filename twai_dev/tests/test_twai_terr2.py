"""test_twai_terr2.py - TERR2 research tool twai_dev/tools/twai_terr2.py: CAAB ESF reader, battle setup of a campaign
save (LZMA block) and a replay, battle frame (file share, defender rule), LF heights and the proof on real unit
heights (fixture testdata/t1fit_b1.json, place B1 of Cosentia). The game install is only used when present.
Start: python twai_dev\\tests\\test_twai_terr2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import lzma
import os
import struct
import sys
import tempfile

import numpy as np

import twai_t1fit as T1
import twai_terr2 as R

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- a small CAAB writer (test only)

def varint(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    return bytes(reversed(out))


def rec(idx, ver, payload, long=False):
    if long or ver > 15:
        return bytes([0xA0]) + struct.pack("<HB", idx, ver) + varint(len(payload)) + payload
    return bytes([0x80 | (ver << 1) | (idx >> 8), idx & 0xFF]) + varint(len(payload)) + payload


def esf(names, body, ascii_strings=(), utf16=()):
    root = bytes([0x80]) + struct.pack("<HB", 0, 0) + varint(len(body)) + body
    tail = struct.pack("<H", len(names)) + b"".join(struct.pack("<H", len(n)) + n.encode() for n in names)
    tail += struct.pack("<I", len(utf16)) + b"".join(struct.pack("<H", len(s)) + s.encode("utf-16le") +
                                                     struct.pack("<I", i) for i, s in enumerate(utf16))
    tail += struct.pack("<I", len(ascii_strings)) + b"".join(struct.pack("<H", len(s)) + s.encode() +
                                                             struct.pack("<I", i) for i, s in enumerate(ascii_strings))
    return b"\xca\xab\x00\x00" + struct.pack("<III", 0, 0, 16 + len(root)) + root + tail


A = ["", "land_normal", "terrain/battles/main_emperor/"]
AGI = (b"\x0f" + struct.pack("<I", 0) + b"\x0c" + struct.pack("<2f", 0.0, -1.0) + b"\x16\x03" + b"\x17\x01\x02"
       + b"\x1b\xff\xfe" + b"\x0c" + struct.pack("<2f", 2048.0, 2048.0) + b"\x0f" + struct.pack("<I", 1) + b"\x13"
       + b"\x08" + struct.pack("<I", 55559) + b"\x0f" + struct.pack("<I", 2)
       + b"\x0c" + struct.pack("<2f", 0.3435039222240448, 0.5260960459709167) + b"\x12" + b"\x1d" + b"\x0e"
       + struct.pack("<I", 0))
REPLAY_NAMES = ["root", "BATTLE_REPLAY", "BATTLE_SETUP", "BATTLE_SETUP_INFO", "AUTO_GENERATOR_INPUT"]
replay = esf(REPLAY_NAMES, rec(1, 1, b"\x12" + rec(2, 1, rec(3, 32, b"\x0f\x00\x00\x00\x00" + rec(4, 26, AGI)))),
             A, ["Battle of Somewhere"])

# 1-4 reader basics
e = R.Esf(replay)
check("1 names and string tables read", e.names == REPLAY_NAMES and e.ascii[2] == A[2] and e.utf16[0] == "Battle of Somewhere",
      (e.names, e.ascii, e.utf16))
f = e.find("AUTO_GENERATOR_INPUT")
check("2 long form record (version 26) found and parsed", len(f) == 1 and f[0][0] == 26, f)
vals = f[0][1] if f else []
check("3 compact ints: 0x16 byte, 0x17 u16 big endian, 0x1b i16 big endian", vals[2:5] == [3, 258, -2], vals[2:5])
check("4 bools, float zero, ascii and utf16 strings", vals[6] == "land_normal" and vals[7] is False and vals[11] is True
      and vals[12] == 0.0 and vals[13] == "Battle of Somewhere", vals)
sh = e.find("BATTLE_SETUP")
check("5 short form record (version 1) with a child record marker", len(sh) == 1 and sh[0][0] == 1
      and sh[0][1] == [("record", "BATTLE_SETUP_INFO")], sh)

# 6-8 battle setup of a replay and of a campaign save with the LZMA block
tmp = tempfile.mkdtemp()
p_rep = os.path.join(tmp, "auto_save.replay")
open(p_rep, "wb").write(replay)
s = R.battle_setup(p_rep)
check("6 replay: folder, share, size, type, direction", s and s["folder"] == "main_emperor" and s["type"] == "land_normal"
      and abs(s["share"][0] - 0.3435039) < 1e-6 and s["size_m"] == (2048.0, 2048.0) and s["direction"] == (0.0, -1.0), s)
packed = lzma.compress(replay, format=lzma.FORMAT_ALONE)
props, blob = packed[:5], packed[13:]
SAVE_NAMES = ["CAMPAIGN_SAVE_GAME", "SAVE_GAME_HEADER", "DATE", "MAPS", "COMPRESSED_DATA", "COMPRESSED_DATA_INFO"]
info = rec(5, 0, b"\x08" + struct.pack("<I", len(replay)) + b"\x46" + varint(5) + props)
save = esf(SAVE_NAMES, rec(1, 5, b"\x0f\x00\x00\x00\x00") + rec(4, 0, b"\x46" + varint(len(blob)) + blob + info), ["rom_rome"])
p_sav = os.path.join(tmp, "resume")
open(p_sav, "wb").write(save)
check("7 campaign save: LZMA block unpacked to the inner ESF", R.unpack_save(save) == replay)
s2 = R.battle_setup(p_sav)
check("8 campaign save: same battle setup as the replay", s2 and s2["share"] == s["share"] and s2["folder"] == "main_emperor", s2)
p_none = os.path.join(tmp, "empty.replay")
open(p_none, "wb").write(esf(REPLAY_NAMES, rec(1, 1, b"\x12"), A))
check("9 a file without the record gives None", R.battle_setup(p_none) is None
      and R.Esf(esf(["root"], b"")).find("AUTO_GENERATOR_INPUT") == [])

# 10-11 frame
c = R.centre_px(s)
check("10 centre from the file share: tile map pixel (698, 756) (B3, 22.11.)", abs(c[0] - 698) < 1e-3 and abs(c[1] - 756) < 1e-3
      and c[2] == "file", c)
b1 = R.centre_px(None, {"defender.logical_position_x": "349", "defender.logical_position_y": "340"})
b2 = R.centre_px(None, {"defender.logical_position_x": "349", "defender.logical_position_y": "346"})
b3 = R.centre_px(None, {"defender.logical_position_x": "349", "defender.logical_position_y": "341"})
check("11 defender rule: B1 (698, 758), B2 (698, 746), B3 (698, 756) = the file of B3",
      b1[:2] == (698.0, 758.0) and b2[:2] == (698.0, 746.0) and abs(b3[0] - c[0]) < 1e-3 and abs(b3[1] - c[1]) < 1e-3
      and b1[2] == "defender rule", (b1, b2, b3))

# 12-15 heights on a synthetic LF
U, V = np.meshgrid(np.arange(200), np.arange(200))
ramp = (U * 100.0).astype(float)          # rises to the east, 100 raw per sample
h0 = R.heights(ramp, 25.0, 25.0, [0.0], [0.0])[0]
he = R.heights(ramp, 25.0, 25.0, [64.0], [0.0])[0]
hn = R.heights(ramp, 25.0, 25.0, [0.0], [640.0])[0]
check("12 height formula q * 3000 / 65535 - 20 at the centre sample", abs(h0 - (100 * 100 * 3000 / 65535 - 20)) < 1e-6, h0)
check("13 x east: +64 m is one LF sample east; z north does not change an east ramp",
      abs(he - h0 - 100 * 3000 / 65535) < 1e-6 and abs(hn - h0) < 1e-6, (h0, he, hn))
north = (5000.0 - V * 100.0)               # rises to the north (v falls)
check("14 z north is -v: +640 m north is 10 samples higher on a north ramp",
      abs(R.heights(north, 25, 25, [0.0], [640.0])[0] - R.heights(north, 25, 25, [0.0], [0.0])[0] - 1000 * 3000 / 65535) < 1e-6)
win, u0, v0 = R.crop(ramp, 25.0, 25.0, radius=20)
check("15 crop gives the same heights as the full map", abs(R.heights(win, 25, 25, [300.0], [-200.0], u0, v0)[0]
                                                            - R.heights(ramp, 25, 25, [300.0], [-200.0])[0]) < 1e-9)

# 16-17 compare and blind search on a synthetic cone
cone = 20000.0 - 300.0 * np.hypot(U - 103.0, V - 97.0)
pts = np.array([(x, z, 0.0) for x in range(-900, 901, 150) for z in range(-900, 901, 150)], float)
pts[:, 2] = R.heights(cone, 25.0, 25.0, pts[:, 0], pts[:, 1])
r0 = R.compare(cone, 25.0, 25.0, pts)
check("16 compare: perfect data gives rms 0 and R2 1", r0["rms"] < 1e-9 and abs(r0["r2"] - 1) < 1e-9, r0)
best, _sec = R.search(cone, 25.0 - 1.0, 25.0 + 0.5, pts, radius=8)   # frame given 4 samples west, 2 south
check("17 blind search finds the true centre (4, -2) samples away", best[1] == 4.0 and best[2] == -2.0 and best[0] < 1e-6, best)

# 18-19 real data: B1 unit heights (fixture) on the LF crop with the defender rule, no fitted parameter
d = json.load(open(os.path.join(HERE, "testdata", "t1fit_b1.json")))
L = d["lf"]
q = T1.decode_window(L["q"], L["w"], L["h"])
P = np.array(d["points"], float)[:, :3]
rb = R.compare(q, 698.0, 758.0, P, L["x0"], L["y0"])
check("18 B1 real heights: defender rule frame rms under 5 m, R2 over 0.98, extra offset under 2 m",
      rb["rms"] < 5.0 and rb["r2"] > 0.98 and abs(rb["b_extra"]) < 2.0, rb)
bb, sb = R.search(q, 698.0, 758.0, P, radius=12, u0=L["x0"], v0=L["y0"])
check("19 B1 blind search lands on the rule frame, the next distinct spot is at least 1.5 times worse",
      abs(bb[1]) <= 1 and abs(bb[2]) <= 1 and sb and sb[0] > 1.5 * bb[0], (bb, sb))

# 20 session parser: heights log segments, the last one is used
sess = os.path.join(tmp, "sess")
os.makedirs(sess)
with open(os.path.join(sess, "twai_heights_log.txt"), "w") as fh:
    fh.write("# battle\n10 A1.1 0 0 100\n11 A1.1 40 0 101\n# battle\n5 A1.1 500 500 300\n6 E1.1 520 500 302\n")
pp, src = R.session_points(sess)
check("20 session points: last heights log segment, cells of 16 m", pp is not None and len(pp) == 2 and pp[:, 2].min() == 300
      and "segment 2 of 2" in src, (pp, src))

# 21 installed game (skipped without it): the main_emperor LF map is the 8128 x 5748 battle world
try:
    import twai_paths
    g = twai_paths.game_dir()
except Exception:   # noqa: BLE001
    g = None
lf = R.load_lf("main_emperor", g) if g and os.path.isdir(os.path.join(g, "data")) else None
if lf is None:
    check("21 game not installed: LF check skipped", True)
else:
    ok = lf.shape == (5748, 8128)
    win2, u2, v2 = R.crop(lf, 698.0, 758.0)
    rg = R.compare(win2, 698.0, 758.0, P, u2, v2)
    check("21 installed game: main_emperor LF 8128 x 5748, B1 fixture rms as on the crop", ok and abs(rg["rms"] - rb["rms"]) < 1.0,
          (lf.shape, rg))

print("RESULT: %s (%d)" % ("OK" if not fails else "FAILED", len(fails)))
sys.exit(len(fails))
