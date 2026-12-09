"""twai_battlemap.py - TERR2a (TERR2_research.md section 5, Nachtrag_TERR2): the game's own battle height map for
every level, attached to the TR1 terrain interface as tac.tr1_game.

Source (research 28.11., proof rms 1.1 to 5.7 m without a fitted parameter):
  heights = terrain\\battles\\<folder>\\lf_height_map.dds of the game packs (plain L16 DDS, 128 byte header),
  height = q * LF_HEIGHT / 65535 - VOFF, LF_PER_PX samples per tile map pixel, SAMPLE_M metres per sample,
  battle x east = +u, z north = -v, no rotation.
Frame, best first (only campaign land battles of kind "field", owner 28.11.: no ambush maps):
  1. save: %APPDATA%\\The Creative Assembly\\Rome2\\resume\\resume (CAAB ESF with an LZMA block, written at the attack
     click). Record AUTO_GENERATOR_INPUT: battle folder, centre as a share of the TILE_W x TILE_H tile map, map size,
     battle type. Used when it is newer than twai_prebattle.txt, at most FRESH_MAX_S old and fits the prebattle (same
     type, centre within FIT_PX tile map pixels of the defender or attacker cell).
  2. defender: centre pixel (2 dx, 2 (719 - dy)), (dx, dy) = defender logical position of twai_prebattle.txt, folder
     DEFENDER_FOLDER, only for battle type land_normal.
  3. none: custom battles (no fresh prebattle), ambush, settlement, siege, naval, missing or unreadable files.
Map: heights only (twai_mapfiles.TileTerrain, MAP_CELL_M cells over +-MAP_HALF_M m, bilinear LF), frame x0 -half,
z0 +half, row 0 north (TR1 GameSource). Loaded once per battle in a background thread (the save takes about 0.9 s),
cached per folder and centre. tile.terr2 marks it.
Live check (the TERR1 rule): CHECK_TICKS ticks after the attach, with at least CHECK_MIN_CELLS live cells (TR1
LiveHeights) on the map, the rms of map minus live height must be at most CHECK_RMS_M; else the map is detached.
Logs: "TERR2: battle map loaded ...", "TERR2: map attached (folder, source save|defender, rms ...)",
"TERR2: map dropped (rms ...)", "TERR2: no battle map (...)".
Ground: source() keeps Claude's or the vision ground (twai_terrainmap hook); without one, TERR2c (twai_terrground)
gives the ground, water and fords of the game's battle tiles on the same grid (tile.terr2c, built in load()).
Hooks: twai_terrainmap._update (update, source). Switch TERR2_ON. Never raises (one "TERR2 error" line).
The research tool twai_dev/tools/twai_terr2.py imports the reader from here.
"""
import lzma
import math
import os
import struct
import sys
import threading
import time

import twai_mapfiles as M
import twai_terrground as TG   # TERR2c: ground, water and fords of the battle tiles (switch TG.TERR2C_ON)
import twai_terrhints as TH    # HINT1: the game AI hint lines of the battle tiles (switch TH.HINT1_ON)
import twai_map2 as MP         # MAP2: tile hf detail in the heights, frame search before a drop (MP.MAP2_ON)

TERR2_ON = True          # TERR2a (owner wish: every new switch on)
ASYNC = True             # load in a background thread (tests set False)

TILE_W, TILE_H = 2032, 1437          # tile_map pixels of main_rome_map / main_emperor (tile_map.index)
LF_PER_PX = 4                        # LF samples per tile map pixel
SAMPLE_M = 64.0                      # metres per LF sample (2048 m battle = 8 pixels = 32 samples)
LF_HEIGHT, VOFF = 3000.0, 20.0       # _settings.xml RENDER_PARAMS lf_height, vertical_offset
CAMPAIGN_FOLDER = {"main_rome_map": "main_emperor"}   # campaign key -> battle terrain folder (grand campaign)
DEFENDER_FOLDER = "main_emperor"     # folder of the defender rule (grand campaign, research B1 to B3)
CAMPAIGN_ROW0 = 719                  # battle centre row = 2 (719 - dy) (research: one cell north of 2 (720 - dy))
MAP_HALF_M = 1100.0                  # the map covers +-this around the battle centre (2048 m battle plus margin)
MAP_CELL_M = 8.0                     # metres per map cell (bilinear LF)
FRESH_MAX_S = 1800.0                 # prebattle and save at most this old (PB1 limit)
FIT_PX = 12                          # save centre at most this many tile map pixels from the defender or attacker
CHECK_TICKS = 10                     # live check this many ticks after the attach ...
CHECK_MIN_CELLS = 6                  # ... with at least this many live cells on the map (TERR1_FIT_MIN)
CHECK_RMS_M = 8.0                    # ... and an rms of map minus live height of at most this (TERR1_FIT_RMS_M)
PREBATTLE = "twai_prebattle.txt"
NO_MAP_TYPES = ("ambush", "settlement", "naval", "port", "siege")   # battle types without a campaign battle map
BS = chr(92)
_MAPS = {}                           # (game_dir, folder, px, py, half) -> (tile, frame)


# ---------------------------------------------------------------- CAAB ESF (campaign saves, replays)

class Esf:
    """Minimal CAAB reader: names and string tables at the end, records parsed on demand (no tree walk)."""

    def __init__(self, data):
        if data[:4] != b"\xca\xab\x00\x00":
            raise ValueError("not a CAAB ESF file")
        self.d = data
        off = struct.unpack_from("<I", data, 12)[0]
        n = struct.unpack_from("<H", data, off)[0]
        p = off + 2
        self.names = []
        for _ in range(n):
            ln = struct.unpack_from("<H", data, p)[0]
            self.names.append(data[p + 2:p + 2 + ln].decode("latin-1"))
            p += 2 + ln
        self.utf16, p = self._table(p, True)
        self.ascii, p = self._table(p, False)

    def _table(self, p, wide):
        cnt = struct.unpack_from("<I", self.d, p)[0]
        p += 4
        out = {}
        for _ in range(cnt):
            ln = struct.unpack_from("<H", self.d, p)[0]
            p += 2
            k = 2 * ln if wide else ln
            s = self.d[p:p + k].decode("utf-16le" if wide else "latin-1")
            p += k
            out[struct.unpack_from("<I", self.d, p)[0]] = s
            p += 4
        return out, p

    def varint(self, p):
        v = 0
        while True:
            b = self.d[p]
            p += 1
            v = (v << 7) | (b & 0x7F)
            if not b & 0x80:
                return v, p

    _FIX = {0x01: ("<?", 1), 0x02: ("<b", 1), 0x03: ("<h", 2), 0x04: ("<i", 4), 0x05: ("<q", 8), 0x06: ("<B", 1),
            0x07: ("<H", 2), 0x08: ("<I", 4), 0x09: ("<Q", 8), 0x0A: ("<f", 4), 0x0B: ("<d", 8),
            0x0C: ("<2f", 8), 0x0D: ("<3f", 12), 0x10: ("<H", 2)}

    def value(self, t, p):
        d = self.d
        if t in self._FIX:
            fmt, k = self._FIX[t]
            v = struct.unpack_from(fmt, d, p)
            return (v[0] if len(v) == 1 else v), p + k
        if t in (0x0E, 0x0F):
            i = struct.unpack_from("<I", d, p)[0]
            return (self.utf16 if t == 0x0E else self.ascii).get(i, ""), p + 4
        if t in (0x12, 0x13):
            return t == 0x12, p
        if t in (0x14, 0x19):
            return 0, p
        if t == 0x1D:
            return 0.0, p
        if t == 0x15:
            return 1, p
        if t in (0x16, 0x17, 0x18):
            k = t - 0x15
            return int.from_bytes(d[p:p + k], "big"), p + k
        if t in (0x1A, 0x1B, 0x1C):
            k = t - 0x19
            return int.from_bytes(d[p:p + k], "big", signed=True), p + k
        raise ValueError("ESF type 0x%02x at %d" % (t, p - 1))

    def header(self, p):
        """(name, version, block, payload size, payload start) of the record at p.
        Byte 0: 0x80 record, 0x40 block of records, 0x20 long form (u16 name, u8 version follow),
        else version in bits 1..4 and name index (bit 0 << 8) | byte 1. Then the payload size as a varint."""
        t = self.d[p]
        if not t & 0x80:
            raise ValueError("no record at %d" % p)
        if t & 0x20:
            name, ver, p = self.names[struct.unpack_from("<H", self.d, p + 1)[0]], self.d[p + 3], p + 4
        else:
            name, ver, p = self.names[((t & 1) << 8) | self.d[p + 1]], (t >> 1) & 0x0F, p + 2
        size, p = self.varint(p)
        return name, ver, bool(t & 0x40), size, p

    def fields(self, start, end):
        """Values of one record payload in order; child records as ('record', name), arrays as ('array', type, bytes)."""
        out, p = [], start
        while p < end:
            t = self.d[p]
            if t & 0x80:
                name, _v, _b, size, q = self.header(p)
                out.append(("record", name))
                p = q + size
            elif 0x40 <= t < 0x60:
                size, q = self.varint(p + 1)
                out.append(("array", t - 0x40, self.d[q:q + size]))
                p = q + size
            else:
                v, p = self.value(t, p + 1)
                out.append(v)
        if p != end:
            raise ValueError("record overrun")
        return out

    def find(self, name, long_only=False):
        """(version, fields) of every plain record with this name. Pattern search on the record header (long form
        and, unless long_only, the 16 short form versions); hits that do not parse are dropped, callers check the
        content. long_only is fast on a 35 MB save (versions over 15 are always long form)."""
        if name not in self.names:
            return []
        i = self.names.index(name)
        pats = [bytes([0xA0, i & 0xFF, i >> 8])]
        if i < 512 and not long_only:
            pats += [bytes([0x80 | (v << 1) | (i >> 8), i & 0xFF]) for v in range(16)]
        hits = set()
        for pat in pats:
            p = self.d.find(pat, 16)
            while p >= 0:
                hits.add(p)
                p = self.d.find(pat, p + 1)
        out = []
        for p in sorted(hits):
            try:
                n, ver, block, size, q = self.header(p)
                if n == name and not block and q + size <= len(self.d):
                    out.append((ver, self.fields(q, q + size)))
            except (ValueError, IndexError, KeyError, struct.error, UnicodeDecodeError):
                continue
        return out


def unpack_save(data):
    """Inner ESF bytes of a campaign save with a COMPRESSED_DATA block (LZMA alone format), else the data unchanged."""
    e = Esf(data)
    if "COMPRESSED_DATA" not in e.names:
        return data
    infos = [f for _v, f in e.find("COMPRESSED_DATA_INFO")
             if len(f) >= 2 and isinstance(f[0], int) and isinstance(f[1], tuple) and f[1][0] == "array" and len(f[1][2]) == 5]
    blobs = [f[0][2] for _v, f in e.find("COMPRESSED_DATA") if f and isinstance(f[0], tuple) and f[0][0] == "array"]
    if not infos or not blobs:
        raise ValueError("COMPRESSED_DATA not found")
    size, props, blob = infos[0][0], bytes(infos[0][1][2]), bytes(max(blobs, key=len))
    try:   # the game writes the stated size and no end marker
        return lzma.decompress(props + struct.pack("<Q", size) + blob, format=lzma.FORMAT_ALONE)
    except lzma.LZMAError:   # a stream with an end marker (other writers) needs the size "unknown"
        return lzma.decompress(props + b"\xff" * 8 + blob, format=lzma.FORMAT_ALONE)


def battle_setup(path):
    """Dict of the AUTO_GENERATOR_INPUT record of a resume save or a replay, None when the file has none."""
    with open(path, "rb") as f:
        raw = f.read()
    e = Esf(unpack_save(raw))
    for long_only in (True, False):
        for ver, f in e.find("AUTO_GENERATOR_INPUT", long_only):
            folder = next((x for x in f if isinstance(x, str) and x.startswith("terrain/battles/")), None)
            if folder is None:
                continue
            k = f.index(folder)
            pos = f[k + 1] if k + 1 < len(f) and isinstance(f[k + 1], tuple) and len(f[k + 1]) == 2 else None
            size = next((x for x in f if isinstance(x, tuple) and len(x) == 2 and not isinstance(x[0], str)
                         and x[0] >= 256), None)
            kind = next((x for x in f if isinstance(x, str) and x.startswith(("land_", "naval", "settlement", "port"))),
                        "")
            main = next((x for x in f if isinstance(x, str) and x.startswith("level") and "_" in x), None)
            return {"file": os.path.basename(path), "mtime": os.path.getmtime(path), "version": ver,
                    "folder": folder.strip("/").split("/")[-1], "share": pos, "size_m": size, "type": kind,
                    "main": main,   # VIL2e: main building level and culture (level1_rom_Roman), None without one
                    "direction": f[1] if len(f) > 1 and isinstance(f[1], tuple) and len(f[1]) == 2 else None}
    return None


def default_resume():
    """The campaign resume save (%APPDATA%, no user path in the code)."""
    return os.path.join(os.environ.get("APPDATA", ""), "The Creative Assembly", "Rome2", "resume", "resume")


# ---------------------------------------------------------------- frame and heights

def centre_px(setup=None, prebattle=None):
    """(px, py, how) of the battle centre on the tile map: from a battle setup, else the defender rule, else None."""
    if setup and setup.get("share"):
        return setup["share"][0] * TILE_W, setup["share"][1] * TILE_H, "file"
    if prebattle:
        dx, dy = int(prebattle["defender.logical_position_x"]), int(prebattle["defender.logical_position_y"])
        return 2.0 * dx, 2.0 * (CAMPAIGN_ROW0 - dy), "defender rule"
    return None


def heights(lf, px, py, x, z, u0=0, v0=0):
    """Map heights (m) at battle points: bilinear LF at u = 4 px + x / 64, v = 4 py - z / 64 (lf may be a crop
    whose sample [0, 0] is LF (u0, v0))."""
    import numpy as np
    u = LF_PER_PX * px + np.asarray(x, float) / SAMPLE_M - u0
    v = LF_PER_PX * py - np.asarray(z, float) / SAMPLE_M - v0
    fu, fv = np.floor(u).astype(int), np.floor(v).astype(int)
    wu, wv = u - fu, v - fv
    q = np.asarray(lf, dtype=float)
    val = (q[fv, fu] * (1 - wu) + q[fv, fu + 1] * wu) * (1 - wv) + (q[fv + 1, fu] * (1 - wu) + q[fv + 1, fu + 1] * wu) * wv
    return val * LF_HEIGHT / 65535.0 - VOFF


def read_window(game_dir, folder, px, py, half=MAP_HALF_M):
    """((q window uint16 [v, u], u0, v0, pack name), why): only the LF rows the map needs, read from the highest game
    pack that has the folder's lf_height_map.dds (seek, about 0.6 MB)."""
    import numpy as np
    inner = M.norm(BS.join(("terrain", "battles", folder, "lf_height_map.dds")))
    for p in M.game_packs(game_dir, ("terrain",)):
        info = M.pack_info(p)
        hit = info and info["files"].get(inner)
        if hit:
            break
    else:
        return None, "no %s in the game packs" % inner
    off, size = hit
    r = int(math.ceil(half / SAMPLE_M)) + 2
    uc, vc = int(math.floor(LF_PER_PX * px)), int(math.floor(LF_PER_PX * py))
    u0, u1, v0, v1 = uc - r, uc + r, vc - r, vc + r
    with open(p, "rb") as f:
        f.seek(off)
        head = f.read(128)
        if len(head) < 128 or head[:4] != b"DDS ":
            return None, "lf_height_map.dds is no DDS"
        h, w = struct.unpack_from("<II", head, 12)
        if w <= 0 or h <= 0 or size < 128 + 2 * w * h:
            return None, "lf_height_map.dds is no 16 bit map (%d x %d, %d bytes)" % (w, h, size)
        if u0 < 0 or v0 < 0 or u1 >= w or v1 >= h:
            return None, "battle centre px (%.1f, %.1f) at the edge of the %d x %d map" % (px, py, w, h)
        f.seek(off + 128 + 2 * w * v0)
        raw = f.read(2 * w * (v1 - v0 + 1))
    a = np.frombuffer(raw, dtype="<u2").reshape(v1 - v0 + 1, w)[:, u0:u1 + 1]
    return (a, u0, v0, os.path.basename(p)), ""


def build(q, u0, v0, px, py, half=MAP_HALF_M, cell=MAP_CELL_M):
    """(tile, frame): heights-only TileTerrain of n x n cells (row 0 north) and the TR1 GameSource frame."""
    import numpy as np
    n = int(round(2 * half / cell))
    c = (np.arange(n) + 0.5) * cell - half
    X, Z = np.meshgrid(c, -c)          # row iy: z = half - (iy + 0.5) cell
    hv = heights(q, px, py, X.ravel(), Z.ravel(), u0, v0)
    tile = M.TileTerrain(M.Grid(n, n, [float(v) for v in hv], cell), cell=cell)
    return tile, {"x0": -half, "z0": half, "cell": cell, "rot": 0.0, "dh": 0.0}


def map_height(tile, frame, x, z):
    """Height of the heights-only map at a battle point (None outside), the GameSource lookup with rot 0."""
    ix = int(math.floor((x - frame["x0"]) / frame["cell"]))
    iy = int(math.floor((frame["z0"] - z) / frame["cell"]))
    if 0 <= ix < tile.w and 0 <= iy < tile.h:
        return tile.height.vals[iy * tile.w + ix]
    return None


# ---------------------------------------------------------------- frame choice

def read_kv(path):
    """(dict of the key=value lines, mtime) of the prebattle file, or (None, None)."""
    try:
        mt = os.path.getmtime(path)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l), mt
    except OSError:
        return None, None


def _rule_px(kv, side):
    try:
        return 2.0 * int(float(kv[side + ".logical_position_x"])), 2.0 * (CAMPAIGN_ROW0 - int(float(kv[side + ".logical_position_y"])))
    except (KeyError, TypeError, ValueError):
        return None


def _no_map_type(t):
    return any(k in (t or "") for k in NO_MAP_TYPES)


def save_fits(s, kv):
    """'' when the battle setup of the save fits the prebattle, else why not."""
    if not s.get("share") or not s.get("folder"):
        return "no centre or folder in the battle setup"
    pbt = kv.get("pb.battle_type") or ""
    if _no_map_type(s.get("type")):
        return "battle type %s of the save has no campaign battle map" % s.get("type")
    if s.get("type") and pbt and s["type"] != pbt:
        return "battle type %s of the save, %s in twai_prebattle.txt" % (s["type"], pbt)
    c = centre_px(s)
    rules = [r for r in (_rule_px(kv, "defender"), _rule_px(kv, "attacker")) if r]
    if rules and min(math.hypot(c[0] - r[0], c[1] - r[1]) for r in rules) > FIT_PX:
        return "save centre px (%.0f, %.0f) far from both armies of twai_prebattle.txt" % (c[0], c[1])
    return ""


def choose(game_dir, battle, now=None, resume=None):
    """(plan or None, why). plan {"folder", "px", "py", "type", "source": "save"|"defender", "half"}."""
    if not game_dir:
        return None, "no game folder"
    if battle is None:
        return None, "no fresh twai_prebattle.txt (custom battle or another battle)"
    if battle.get("kind") != "field":
        return None, "%s battle: no campaign field map" % battle.get("kind")
    kv, pmt = read_kv(os.path.join(game_dir, PREBATTLE))
    now = time.time() if now is None else now
    if kv is None:
        return None, "no twai_prebattle.txt"
    if __import__("twai_battlefield").open_sally(battle):   # SO1b: a sally on open ground is fought on a field map
        kv = dict(kv, **{"pb.battle_type": "land_normal"})
    if now - pmt > FRESH_MAX_S:
        return None, "twai_prebattle.txt older than %.0f min" % (FRESH_MAX_S / 60)
    pbt = kv.get("pb.battle_type") or battle.get("battle_type") or ""
    if _no_map_type(pbt) or kv.get("pb.ambush_battle") == "true":
        return None, "battle type %s: no campaign field map" % (pbt or "ambush")
    rp = resume or default_resume()
    why, s = "", None
    try:
        rmt = os.path.getmtime(rp)
    except OSError:
        rmt, why = None, "no resume save"
    if rmt is not None:
        if rmt <= pmt:
            why = "resume save older than twai_prebattle.txt"
        elif now - rmt > FRESH_MAX_S:
            why = "resume save older than %.0f min" % (FRESH_MAX_S / 60)
        else:
            try:
                s = battle_setup(rp)
                why = "" if s else "no battle setup in the resume save"
            except Exception as e:  # noqa: BLE001  (any broken save: no frame from it)
                s, why = None, "resume save unreadable (%s: %s)" % (type(e).__name__, e)
            if s:
                why = save_fits(s, kv)
                if why:
                    s = None
    if s:
        c = centre_px(s)
        half = MAP_HALF_M
        if s.get("size_m") and s["size_m"][0] > 2 * MAP_HALF_M - 2 * SAMPLE_M:
            half = min(2 * MAP_HALF_M, s["size_m"][0] / 2.0 + 2 * SAMPLE_M)
        return {"folder": s["folder"], "px": c[0], "py": c[1], "type": s.get("type") or pbt, "source": "save",
                "half": half}, ""
    if pbt != "land_normal":
        return None, "%s; the defender rule is only for land_normal (type %s)" % (why, pbt or "?")
    okc, whyc = __import__("twai_campaign").defender_ok(game_dir, now)   # PACK2 fix: grand campaign map only
    if not okc:
        return None, "%s; %s" % (why, whyc)
    c = _rule_px(kv, "defender")
    if c is None:
        return None, "%s; no defender position in twai_prebattle.txt" % why
    return {"folder": DEFENDER_FOLDER, "px": c[0], "py": c[1], "type": pbt, "source": "defender",
            "half": MAP_HALF_M}, why


def load(game_dir, plan):
    """(tile, frame) or (None, why) for a plan (cached per folder and centre)."""
    key = (game_dir, plan["folder"], round(plan["px"], 3), round(plan["py"], 3), plan["half"])
    if key in _MAPS:
        return _MAPS[key], ""
    if MP.MAP2_ON:   # MAP2: LF + the tiles' hf detail, and the raster for the frame search
        tile, frame, why = MP.build(game_dir, plan, plan["half"], MAP_CELL_M)
        if tile is None:
            return None, why
        w = (None, None, None, tile.map2["pack"])
    else:
        w, why = read_window(game_dir, plan["folder"], plan["px"], plan["py"], plan["half"])
        if w is None:
            return None, why
        tile, frame = build(w[0], w[1], w[2], plan["px"], plan["py"], plan["half"])
    tile.terr2 = dict(plan, pack=w[3])
    if TG.TERR2C_ON:   # TERR2c: the tiles' ground on the same grid (tile.terr2c), in the same background load
        TG.attach(game_dir, plan, tile, frame)
    if TH.HINT1_ON:   # HINT1: the ai_hint polylines of the battle tiles (tile.hints), same background load
        TH.attach(game_dir, plan, tile, frame)
    _MAPS[key] = (tile, frame)
    return (tile, frame), ""


def job(game_dir, battle, now=None, resume=None):
    """The whole load (choose + load) as one result dict {"map", "plan", "why", "secs"}; never raises."""
    t0 = time.time()
    try:
        plan, why = choose(game_dir, battle, now, resume)
        m = None
        if plan is not None:
            m, why2 = load(game_dir, plan)
            why = why2 if m is None else why
        return {"map": m, "plan": plan, "why": why, "secs": time.time() - t0}
    except Exception as e:  # noqa: BLE001
        return {"map": None, "plan": None, "why": "%s: %s" % (type(e).__name__, e), "secs": time.time() - t0}


# ---------------------------------------------------------------- tactician side

def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


def update(tac, st):
    """Every TR1 tick of a field battle: start the load once, attach the map, run the live check."""
    if not TERR2_ON:
        return
    try:
        _update(tac, st)
    except Exception as e:  # noqa: BLE001
        d = tac.__dict__.setdefault("terr2", {})
        if not d.get("err"):
            d["err"] = True
            _log(tac, "TERR2 error: %s: %s (no battle map, behaviour as before)" % (type(e).__name__, e))


def _update(tac, st):
    d = tac.__dict__.setdefault("terr2", {"state": "new"})
    tick = st.get("tick") or 0
    state = d.get("state", "new")
    if state == "checked" and (d.get("map2") or {}).get("guess"):   # MAP2: a guessed frame is checked again
        bt = tac.__dict__.get("tr1")
        MP.recheck(tac, d, list(bt.live.samples()) if bt is not None else [], tick)
        return
    if state == "new":
        box = d["box"] = {}
        args = (getattr(tac, "game_dir", None), getattr(tac, "battle", None))
        if getattr(tac, "city", None) is not None:
            box["res"] = {"map": None, "plan": None, "why": "city map: no campaign field map", "secs": 0.0}
        elif ASYNC:
            th = threading.Thread(target=lambda: box.__setitem__("res", job(*args)), name="twai_battlemap",
                                  daemon=True)
            th.start()
        else:
            box["res"] = job(*args)
        d["state"] = state = "loading"
    if state == "loading":
        res = d["box"].get("res")
        if res is None:
            return
        if res["map"] is None:
            d["state"] = "none"
            _log(tac, "TERR2: no battle map (%s): heights as before" % res["why"])
            return
        if tac.__dict__.get("tr1_game"):
            d["state"] = "other"
            _log(tac, "TERR2: battle map loaded but a game map is already attached: kept the other one")
            return
        p = res["plan"]
        tac.tr1_game = res["map"]
        d.update(state="attached", tick=tick, plan=p, map=res["map"])
        _log(tac, "TERR2: battle map loaded (%s, source %s, centre px (%.1f, %.1f), type %s, %.0f m cells, %.2f s%s); "
                  "live check after %d ticks" % (p["folder"], p["source"], p["px"], p["py"], p["type"], MAP_CELL_M,
                                                 res["secs"], "; save not used: " + res["why"] if res["why"] else "",
                                                 CHECK_TICKS))
        if TG.TERR2C_ON:   # TERR2c: one line about the ground of the game tiles
            _log(tac, TG.summary(res["map"][0]))
        if TH.HINT1_ON:   # HINT1: one line about the hint lines
            _log(tac, TH.summary(res["map"][0]))
        return
    if state == "attached":
        if tac.__dict__.get("tr1_game") is not d["map"]:
            d["state"] = "other"   # someone else replaced or removed it
            return
        if tick - d["tick"] < CHECK_TICKS:
            return
        bt = tac.__dict__.get("tr1")
        res, smp = [], list(bt.live.samples()) if bt is not None else []
        for x, z, h in smp:
            m = map_height(d["map"][0], d["map"][1], x, z)
            if m is not None:
                res.append(m - h)
        if len(res) < CHECK_MIN_CELLS:
            return
        rms = math.sqrt(sum(r * r for r in res) / len(res))
        p = d["plan"]
        lim = MP.CHECK_RMS_M if MP.MAP2_ON else CHECK_RMS_M   # MAP2: with the tile detail a true frame fits to 1 m
        if rms <= lim:
            d["state"] = "checked"
            _log(tac, "TERR2: map attached (%s, source %s, rms %.1f m on %d live cells)" % (
                p["folder"], p["source"], rms, len(res)))
        elif MP.MAP2_ON and MP.rescue(tac, d, smp, tick):   # MAP2: a searched frame as a guess before a drop
            return
        else:
            d["state"] = "dropped"
            tac.__dict__["tr1_game"] = None
            _log(tac, "TERR2: map dropped (rms %.1f m on %d live cells over %.0f m; %s, source %s): live heights "
                      "only" % (rms, len(res), lim, p["folder"], p["source"]))


class BattleMapSource:
    """TR1 source with the heights of the battle map and the ground of Claude's (vision) map when it exists."""
    name = "game"

    def __init__(self, game, vision=None):
        self.game, self.vision = game, vision
        self.t = game.t

    def height(self, x, z):
        return self.game.height(x, z)

    def slope(self, x, z):
        return self.game.slope(x, z)

    def _v(self, fn, x, z):
        if self.vision is None:   # TERR2c: no Claude map: ground and water of the game tiles (house, blocked unknown)
            return TG.query(self.game, fn, x, z) if TG.TERR2C_ON else None
        return getattr(self.vision, fn)(x, z)

    def ground(self, x, z):
        return self._v("ground", x, z)

    def water(self, x, z):
        return self._v("water", x, z)

    def house(self, x, z):
        return self._v("house", x, z)

    def blocked(self, x, z):
        return self._v("blocked", x, z)

    def bounds(self):
        return self.game.bounds()

    def crossings(self):
        if self.vision is None:   # TERR2c: fords and bridges of the game tiles
            return TG.cross(self.game) if TG.TERR2C_ON else []
        return self.vision.crossings()


def source(tac, game_src, vision):
    """(TR1 source, why) for an attached battle map: heights from it, ground from Claude's map (cached per pair)."""
    tile = game_src.t
    ter = vision[0] if vision else None
    c = tac.__dict__.get("_terr2_src")
    if c is None or c[0] is not tile or c[1] is not ter:
        vs = None
        if vision:
            tm = sys.modules.get("twai_terrainmap")
            vs = tm.VisionSource(vision[0], vision[1]) if tm is not None else None
        c = tac.__dict__["_terr2_src"] = (tile, ter, BattleMapSource(game_src, vs))
    info = getattr(tile, "terr2", None) or {}
    why = "game battle map heights (TERR2, %s, source %s), ground %s" % (
        info.get("folder", "?"), info.get("source", "?"),
        "from Claude's map" if c[2].vision is not None else TG.why_text(game_src) if TG.TERR2C_ON else
        "unknown (no Claude map)")
    return c[2], why
