"""twai_dplmemprobe.py - DPL3a: read-only memory probe that looks for the battlefield deployables in Rome II (18.12.).

Why (owner 18.12.): TWAI must know where the player (and the AI) placed stakes, barricades, caltrops, spike traps and
fire pits, for example to never send cavalry through a street blocked by stakes. DPL1 showed the battle script cannot
see them (not in bm:buildings(), no list function). DPL2 only forecasts kinds and counts. This tool searches the game
memory for the placed deployable objects. It never writes into the game process: it uses twai_fatmem.Game
(OpenProcess with PROCESS_QUERY_INFORMATION | PROCESS_VM_READ = 0x0410 and ReadProcessMemory only).

Run (opt-in, by hand, from an ADMIN console while a battle is loaded; the TWAI starter does not start it):
  python twai_dev\\tools\\twai_dplmemprobe.py run --placed barricade=2,stakes=1 [--before] [--out DIR|newest]
Flow: [--before: scan "empty", then wait for Enter after placing] -> scan "deploy" (only while the phase is still
deploy; after the battle start it is labelled "deploy_late") -> wait for phase=battle in twai_state.txt -> scan
"battle" -> re-read the best candidates every --interval s for --watch-s s -> report.

Vtable range and pointer size (19.12.): the game DLL from the module list (all modules, flag 0x03), else its PE
header at the classic base 0x10000000 when the DLL is not in the module list, else the main module. --ptr 0 (auto)
takes pointer size 4 when the game image lies below 4 GB, else 8.

Search angles (each scan is one bounded pass over the private writable memory plus two pointer passes):
  1. kind chain first: base key strings "deployable_<kind>" of twai_deployables.json (ASCII and UTF-16LE; model,
     piece and animation names are only counted) -> pointers to them (R1, definition records) -> pointers to those
     records (R2, instances), counted per record offset and kind; new since the "empty" scan is the strongest sign.
     The window around every chosen instance is read: position floats near a unit, vtable, hit points.
  2. float positions (x, height, z) or (x, z) within --radius m of a unit in twai_state.txt. Memory x, z equal
     the state x, z (FM1c locked transform "x,z" with 33/33 units, session 20261209). Soldier objects (FM1a vtable)
     are filtered out. Hits are grouped by the nearest preceding vtable (pointer into the game image) and its offset;
     hits without a vtable are only counted when a vtable range is known.
  3. per candidate object window: kind pointer, hit points of the kind (twai_deployables.json), army pointer of the
     player's or the AI's soldiers (owner), pointer lists that hold the objects (count).
  4. watch: which fields change (health falls, an object is freed) and whether the positions stay static.
Everything the report says about a field is a GUESS with a confidence; the raw candidates are always dumped.
Output files: dpl3a_report.txt, dpl3a_report.json, dpl3a_candidates.jsonl, dpl3a_watch.jsonl.

Run 3 mode "items" (19.12.): uses the item class found in run 2 (three vtable words, see ITEM_VT). One pass finds the
items and the soldier objects (army map), one pass finds every pointer to the items (container search), then the
items are re-read every --interval s for --watch-s s with clock time, phase and the nearest unit of each change:
  python twai_dev\\tools\\twai_dplmemprobe.py items --placed barricade=2,stakes=1 --interval 1
Output: dpl3a_items.txt, dpl3a_items.json, dpl3a_items_watch.jsonl.
"""
import argparse
import json
import math
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
CODE = os.path.join(ROOT, "twai_mod", "code")
if CODE not in sys.path:
    sys.path.append(CODE)

import twai_fatmem as FMEM   # noqa: E402  read-only reader (Game, find_pid) and the FM1a soldier layout

AI_SIDE = "A"                       # TWAI commands side A (twai_fatsync.OWN_SIDE); any other side is the player
PREFIX = "deployable_"
PATTERNS = ((PREFIX.encode("ascii"), "ascii"), (PREFIX.encode("utf-16-le"), "utf16"))
KEY_CHARS = set(b"abcdefghijklmnopqrstuvwxyz0123456789_")
CHUNK = 16 * 1024 * 1024            # bytes per read; tests make it small
BACK, AHEAD = 0x800, 0x80           # chunk overlap: soldier object and vtable look back, string and triple ahead
VT_BACK = 0x200                     # the vtable guess is at most this many bytes before the position
RADIUS_M = 60.0
Y_MAX = 5000.0                      # |height| limit for an (x, height, z) triple
STR_BACK = (0, 4, 8, 12, 16)        # a pointer may point to the string or to a small header before it (guess)
DEF_BACK = 0x100                    # an instance points to the start of its definition record, at most this before
JOIN_B = 0x300                      # a position hit this close to an instance pointer belongs to the same object
MAX_STR, MAX_R1, MAX_R2, MAX_HITS = 60000, 100000, 200000, 400000   # MAX_HITS: hits without a vtable;
#                                    MAX_R2 binds only without R2_BUCKET buckets
R2_BUCKET = 128                     # stored instances per (record offset, kind); the count goes on
MIN_FLOAT = 1e-3                    # |x|, |z| below this: an int or pointer read as float, not a position
MIN_UNIT_DIST = 0.5                 # closer to a unit centre than this: a copy of the unit position, not an object
CHAIN_DELTAS, CHAIN_MAX_N, CHAIN_INST = 6, 5000, 300   # instance windows read per scan: best record offsets only
CLASSIC_BASE = 0x10000000           # the game DLL's own image base; probed when it is not in the module list
NOT_BASE = ("_piece", "_anim", "_tech", "_destruct", "_gate", "enabled", "_marker", "_card", "_icon", "_template")
GROUP_KEEP = 121                    # stored hits per vtable group (the count goes on); bigger groups are noise
GROUP_STORE = 400000                # stored hits with a vtable, over all groups
MAX_SOLDIERS = 6000
MAX_GROUP = 120                     # more members than this: not a deployable group (soldiers, terrain, render data)
TOP_GROUPS, TOP_MEMBERS, WATCH_MAX = 60, 24, 160   # windows read per scan: at most 60 x 24 x 0x600 bytes
MAX_ROWS = 20000                    # compact group rows in the raw dump (1 to MAX_GROUP members)
CHAIN_BUDGET_S = 90.0               # the pointer chain passes get at least this long after the float pass
WIN_BEFORE, WIN_AFTER = 0x200, 0x400   # candidate window around the position field
SCAN_BUDGET_S, WATCH_S, INTERVAL_S, WAIT_BATTLE_S = 240.0, 600.0, 2.0, 900.0
MAX_CHANGES = 64                    # changed words logged per object and cycle
WATCH_MAX_MB = 50
DLL_SIZE_GUESS = 0x2000000          # the game DLL is 28.7 MB; used only if the PE header cannot be read
TRANSFORMS = {"x,z": lambda x, z: (x, z), "x,-z": lambda x, z: (x, -z), "-x,z": lambda x, z: (-x, z),
              "-x,-z": lambda x, z: (-x, -z), "z,x": lambda x, z: (z, x), "z,-x": lambda x, z: (z, -x),
              "-z,x": lambda x, z: (-z, x), "-z,-x": lambda x, z: (-z, -x)}   # memory (x, z) -> state (x, z)


def _np():
    import numpy as np
    return np


def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


# ---------------------------------------------------------------- inputs: state file, placed spec, kinds
def parse_units(txt):
    """phase and units from twai_state.txt text (same field order as twai_exec.parse_state: id, kind, type, x, z, ...)."""
    phase, units = None, []
    for line in (txt or "").splitlines():
        if line.startswith("phase="):
            phase = line[6:].strip() or None
        elif line.startswith("u="):
            p = line[2:].split(",")
            if len(p) < 10:
                continue
            try:
                x, z = float(p[3]), float(p[4])
                men = int(float(p[6]))
            except ValueError:
                continue
            units.append({"id": p[0], "side": p[0][:1], "type": p[2], "x": x, "z": z, "men": men,
                          "general": "general" in p[2].lower() or (len(p) > 17 and p[17] == "true")})
    return phase, units


def state_paths(game):
    out = []
    if game:
        out.append(os.path.join(game, "twai_state.txt"))
    try:
        import twai_paths
        x = twai_paths.exchange_dir()
        if x:
            out.append(os.path.join(x, "twai_state.txt"))
    except Exception:  # noqa
        pass
    return out


def read_state(paths):
    """(path, phase, units) of the newest existing state file, or (None, None, [])."""
    best = None
    for p in paths:
        try:
            m = os.path.getmtime(p)
        except OSError:
            continue
        if best is None or m > best[0]:
            best = (m, p)
    if not best:
        return None, None, []
    try:
        with open(best[1], encoding="utf-8", errors="replace") as f:
            phase, units = parse_units(f.read())
    except OSError:
        return best[1], None, []
    return best[1], phase, units


def parse_placed(spec):
    """'barricade=2,stakes=1' -> {'deployable_barricade': 2, 'deployable_stakes': 1}."""
    out = {}
    for part in (spec or "").split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip().lower()
        try:
            n = int(v)
        except ValueError:
            continue
        if k and n > 0:
            out[k if k.startswith(PREFIX) else PREFIX + k] = n
    return out


def load_kinds(game):
    """{key: hit points} from twai_deployables.json (DPL2 data); {} without it (the string angle still works)."""
    data = None
    try:
        import twai_deployables as DPL
        data = DPL.load(game)
    except Exception:  # noqa
        data = None
    if not data:
        try:
            with open(os.path.join(ROOT, "twai_mod", "data", "twai_deployables.json"), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = None
    out = {}
    for k, v in ((data or {}).get("deployables") or {}).items():
        hp = (v or {}).get("hitpoints")
        out[k] = hp if isinstance(hp, (int, float)) and hp > 0 else None
    return out


# ---------------------------------------------------------------- memory helpers
def image_size(src, base):
    head = src.read(base, FMEM.PAGE)
    if not head or len(head) < 0x200 or head[:2] != b"MZ":
        return None
    pe = u32(head, 0x3C)
    if pe + 24 + 60 > len(head) or head[pe:pe + 4] != b"PE\0\0":
        return None
    return u32(head, pe + 24 + 56)      # optional header SizeOfImage


def dll_info(src):
    """{'base','size','ts','size_guess'} of empire.retail.dll, or None."""
    try:
        mods = src.modules() or []
    except Exception:  # noqa
        mods = []
    for m in mods:
        if str(m.get("name", "")).lower() == FMEM.DLL:
            base = int(m["base"])
            size = m.get("size") or image_size(src, base)
            return {"base": base, "size": size or DLL_SIZE_GUESS, "ts": m.get("ts"), "size_guess": not size}
    return None


def _enum_all_modules(src):
    """Every module of the process (EnumProcessModulesEx flag 0x03 = all) through the reader's own handle, with size
    and PE date. Read-only: the same query and read access the reader already holds. None when not available."""
    import ctypes
    ps = ctypes.WinDLL("psapi", use_last_error=True)
    ps.EnumProcessModulesEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_ulong,
                                        ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong]
    ps.GetModuleBaseNameW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_ulong]
    ps.GetModuleInformation.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(FMEM.MODINFO), ctypes.c_ulong]
    arr, need = (ctypes.c_void_p * 4096)(), ctypes.c_ulong(0)
    if not ps.EnumProcessModulesEx(src.h, arr, ctypes.sizeof(arr), ctypes.byref(need), 0x03):
        return None
    out = []
    for hmod in arr[:min(need.value // ctypes.sizeof(ctypes.c_void_p), len(arr))]:
        if not hmod:
            continue
        name, mi = ctypes.create_unicode_buffer(260), FMEM.MODINFO()
        ps.GetModuleBaseNameW(src.h, ctypes.c_void_p(hmod), name, 260)
        if ps.GetModuleInformation(src.h, ctypes.c_void_p(hmod), ctypes.byref(mi), ctypes.sizeof(mi)):
            base = int(mi.lpBaseOfDll or 0)
            out.append({"name": name.value, "base": base, "size": int(mi.SizeOfImage), "ts": FMEM.parse_pe(src, base)})
    return out


def list_modules(src):
    """All modules (name, base, size, ts), main module first: own query with flag 0x03 when the reader has a process
    handle, else the reader's modules(). twai_fatmem itself is not changed."""
    mods = None
    if getattr(src, "h", None) and os.name == "nt":
        try:
            mods = _enum_all_modules(src)
        except Exception:  # noqa
            mods = None
    if not mods:
        try:
            mods = src.modules() or []
        except Exception:  # noqa
            mods = []
    return mods


def pe_export_name(src, base):
    """DLL name from the export directory of a PE image in memory, or None."""
    head = src.read(base, FMEM.PAGE)
    if not head or len(head) < 0x200 or head[:2] != b"MZ":
        return None
    pe = u32(head, 0x3C)
    if pe + 24 + 0x78 > len(head) or head[pe:pe + 4] != b"PE\0\0":
        return None
    magic = struct.unpack_from("<H", head, pe + 24)[0]
    dd = pe + 24 + (112 if magic == 0x20B else 96)
    rva = u32(head, dd) if dd + 4 <= len(head) else 0
    d = src.read(base + rva, 40) if rva else None
    if not d:
        return None
    s = src.read(base + u32(d, 12), 64) if u32(d, 12) else None
    return s.split(b"\0")[0].decode("ascii", "replace") if s else None


def game_image(src):
    """Vtable range: {'base','size','ts','size_guess','source','mods'}. source 'module' (game DLL in the module list),
    'header' (its PE header at CLASSIC_BASE, the DLL not in the module list), 'vtable' (header page unreadable, but
    the FM1a soldier vtable at CLASSIC_BASE points into the image), 'main' (main module) or None."""
    mods = list_modules(src)
    info = {"base": None, "size": None, "ts": None, "size_guess": False, "source": None,
            "mods": [{"name": m.get("name"), "base": m.get("base"), "size": m.get("size")} for m in mods[:64]]}

    def fill(base, size, ts, source):
        size = size or image_size(src, base)
        info.update({"base": int(base), "size": size or DLL_SIZE_GUESS, "ts": ts, "size_guess": not size,
                     "source": source})
        return info
    for m in mods:
        if str(m.get("name", "")).lower() == FMEM.DLL:
            return fill(m["base"], m.get("size"), m.get("ts") or FMEM.parse_pe(src, int(m["base"])), "module")
    ts = FMEM.parse_pe(src, CLASSIC_BASE)
    if ts is not None:
        name = pe_export_name(src, CLASSIC_BASE)
        if not name or name.lower() == FMEM.DLL:
            return fill(CLASSIC_BASE, None, ts, "header")
    d = src.read(CLASSIC_BASE + FMEM.SOLDIER_VT, 4)       # header page unreadable: the FM1a soldier vtable's first
    if d and CLASSIC_BASE <= u32(d, 0) < CLASSIC_BASE + DLL_SIZE_GUESS:   # entry points into the image itself
        info.update({"base": CLASSIC_BASE, "size": DLL_SIZE_GUESS, "ts": None, "size_guess": True, "source": "vtable"})
        return info
    if mods and mods[0].get("base"):
        m = mods[0]
        return fill(m["base"], m.get("size"), m.get("ts"), "main")
    return info


def resolve_ptr(wsize, img):
    """Pointer size of the game objects: an explicit 4 or 8 wins; auto (0) takes 4 when the game image lies below
    4 GB (or nothing is known), 8 when only a main module above 4 GB is known."""
    if wsize in (4, 8):
        return wsize
    src = (img or {}).get("source")
    if src in ("module", "header", "vtable") and img["base"] + img["size"] <= 1 << 32:
        return 4
    if src == "main" and img["base"] >= 1 << 32:
        return 8
    return 4


def is_base_key(key, kinds):
    """A definition key of a deployable kind (the json keys), not a model, piece or animation name."""
    if kinds:
        return key in kinds
    return not any(p in key for p in NOT_BASE) and not key[-1:].isdigit()


def chunks(src, regions, clock, deadline, stats):
    """(data_start, data, own_lo, own_hi) per chunk; data overlaps the neighbours by BACK and AHEAD bytes.
    Stops at the deadline (stats['truncated'] = 'time')."""
    for b, s in regions:
        for o in range(0, s, CHUNK):
            if clock() > deadline:
                stats["truncated"] = stats.get("truncated") or "time"
                return
            lo, hi = max(0, o - BACK), min(s, o + CHUNK + AHEAD)
            stats["chunks"] = stats.get("chunks", 0) + 1
            data = src.read(b + lo, hi - lo)
            if data is None or len(data) != hi - lo:
                stats["unread"] = stats.get("unread", 0) + 1
                continue
            yield b + lo, data, b + o, b + min(s, o + CHUNK)


def read_key(data, i, enc):
    """The deployable key that starts at data[i] ('deployable_' + identifier chars), or None."""
    step = 2 if enc == "utf16" else 1
    j, out = i + len(PREFIX) * step, bytearray(PREFIX.encode("ascii"))
    while j < len(data) and len(out) < 64:
        c = data[j]
        if c not in KEY_CHARS or (step == 2 and (j + 1 >= len(data) or data[j + 1] != 0)):
            break
        out.append(c)
        j += step
    return out.decode("ascii") if len(out) > len(PREFIX) else None


class Anchors:
    """Unit positions in state coordinates and a vectorised 'nearest unit within radius' test."""
    def __init__(self, units, radius, tf="x,z"):
        np = _np()
        self.units, self.radius, self.tf_name, self.tf = list(units), float(radius), tf, TRANSFORMS[tf]
        self.ax = np.array([u["x"] for u in self.units], dtype=np.float32)
        self.az = np.array([u["z"] for u in self.units], dtype=np.float32)
        if self.units:
            self.box = (float(self.ax.min()) - radius, float(self.ax.max()) + radius,
                        float(self.az.min()) - radius, float(self.az.max()) + radius)

    def nearest(self, x, z):
        """For arrays of memory x, z: (unit index or -1, distance) arrays."""
        np = _np()
        tx, tz = self.tf(np.asarray(x, dtype=np.float32), np.asarray(z, dtype=np.float32))
        idx = np.full(len(tx), -1, dtype=np.int64)
        dist = np.full(len(tx), np.inf, dtype=np.float32)
        for s in range(0, len(tx), 100000):
            dx = tx[s:s + 100000, None] - self.ax[None, :]
            dz = tz[s:s + 100000, None] - self.az[None, :]
            d = np.sqrt(dx * dx + dz * dz)
            j = np.argmin(d, axis=1)
            dj = d[np.arange(len(j)), j]
            ok = dj <= self.radius
            idx[s:s + 100000] = np.where(ok, j, -1)
            dist[s:s + 100000] = dj
        return idx, dist

    def side(self, i):
        return self.units[i]["side"] if 0 <= i < len(self.units) else None


# ---------------------------------------------------------------- one scan
def _floats(np, f, start, own_lo, own_hi, anchors, gap):
    """Byte offsets, x, z, y, unit index and distance of the float pairs (gap 1) or triples (gap 2) near a unit."""
    empty = (np.zeros(0, dtype=np.int64),) + (np.zeros(0, dtype=np.float32),) * 3 + \
        (np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.float32))
    if len(f) <= gap:
        return empty
    x, z = f[:-gap], f[gap:]
    with np.errstate(invalid="ignore", over="ignore"):
        tx, tz = anchors.tf(x, z)
        x0, x1, z0, z1 = anchors.box
        m = (tx >= x0) & (tx <= x1) & (tz >= z0) & (tz <= z1) & (np.abs(x) > MIN_FLOAT) & (np.abs(z) > MIN_FLOAT)
        if gap == 2:
            y = f[1:-1]
            m &= np.isfinite(y) & (np.abs(y) < Y_MAX)
    off = np.nonzero(m)[0].astype(np.int64) * 4
    off = off[(start + off >= own_lo) & (start + off < own_hi)]
    if not len(off):
        return empty
    hx, hz = f[off // 4], f[off // 4 + gap]
    ui, dist = anchors.nearest(hx, hz)
    ok = ui >= 0
    off, hx, hz, ui, dist = off[ok], hx[ok], hz[ok], ui[ok], dist[ok]
    hy = f[off // 4 + 1] if gap == 2 else np.full(len(off), np.nan, dtype=np.float32)
    return off, hx, hz, hy, ui, dist


def _key(vt, vo, lay):
    return ((vt + 1) << 11) | ((vo + 1) << 1) | lay


def unkey(k):
    return (k >> 11) - 1, ((k >> 1) & 1023) - 1, "xz" if k & 1 else "xyz"


def _cap(stats, what, n=1, flag=True):
    """Count what a cap dropped (stats['caps']) and keep the first reason in stats['truncated'] (flag)."""
    caps = stats.setdefault("caps", {})
    caps[what] = caps.get(what, 0) + n
    if flag:
        stats["truncated"] = stats.get("truncated") or what


def pass_main(src, regions, clock, deadline, anchors, dll, svt, wsize, stats, kinds=None, key_counts=None):
    """Strings, soldier objects and position hits with their nearest preceding image pointer (vtable guess).
    Vectorised; every hit is counted per group, but a group stores at most GROUP_KEEP hits. Hits without a vtable are
    stored (at most MAX_HITS) only when no vtable range is known. Only base kind keys are stored; every key is
    counted in key_counts."""
    np = _np()
    dt = "<u4" if wsize == 4 else "<u8"
    strings, soldiers, hits, counts, novt = [], [], [], {}, [0]
    key_counts = {} if key_counts is None else key_counts
    for start, data, own_lo, own_hi in chunks(src, regions, clock, deadline, stats):
        for pat, enc in PATTERNS:
            i = data.find(pat)
            while i >= 0:
                a = start + i
                if own_lo <= a < own_hi:
                    key = read_key(data, i, enc)
                    if key:
                        kk = key + "/" + enc
                        key_counts[kk] = key_counts.get(kk, 0) + 1
                        if is_base_key(key, kinds):
                            if len(strings) < MAX_STR:
                                strings.append({"addr": a, "enc": enc, "key": key})
                            else:
                                _cap(stats, "strings")
                i = data.find(pat, i + 1)
        w = np.frombuffer(data, dt, len(data) // wsize)
        so_off = (np.nonzero(w == svt)[0].astype(np.int64) * wsize if svt is not None
                  else np.zeros(0, dtype=np.int64))
        soldiers.extend(int(start + o) for o in so_off if own_lo <= start + o < own_hi)
        if anchors is None or not anchors.units:
            continue
        f = np.frombuffer(data, "<f4", len(data) // 4)
        t = _floats(np, f, start, own_lo, own_hi, anchors, 2)
        p = _floats(np, f, start, own_lo, own_hi, anchors, 1)
        pk = ~(np.isin(p[0], t[0]) | np.isin(p[0] - 4, t[0]))          # (x, h) or (h, z) of a triple
        off, hx, hz, hy, ui, dist = (np.concatenate([a, b[pk]]) for a, b in zip(t, p))
        lay = np.concatenate([np.zeros(len(t[0]), dtype=np.int64), np.ones(int(pk.sum()), dtype=np.int64)])
        if not len(off):
            continue
        j = np.searchsorted(so_off, off, side="right") - 1
        sold = (j >= 0) & (off - so_off[np.maximum(j, 0)] < FMEM.OBJ_SIZE) if len(so_off) else np.zeros(len(off), bool)
        stats["soldier_hits"] = stats.get("soldier_hits", 0) + int(sold.sum())
        centre = ~sold & (dist < MIN_UNIT_DIST)      # copies of a unit position (unit and UI data), not objects
        stats["pos_centre"] = stats.get("pos_centre", 0) + int(centre.sum())
        keep = ~sold & ~centre
        off, hx, hz, hy, ui, dist, lay = off[keep], hx[keep], hz[keep], hy[keep], ui[keep], dist[keep], lay[keep]
        vt = np.full(len(off), -1, dtype=np.int64)
        vo = np.full(len(off), -1, dtype=np.int64)
        if dll and len(off):
            dl = np.nonzero((w >= dll["base"]) & (w < dll["base"] + dll["size"]))[0]
            if len(dl):
                dl_off = dl.astype(np.int64) * wsize
                j = np.searchsorted(dl_off, off, side="right") - 1
                jj = np.maximum(j, 0)
                d = off - dl_off[jj]
                ok = (j >= 0) & (d > 0) & (d <= VT_BACK)
                vt = np.where(ok, w[dl[jj]].astype(np.int64) - dll["base"], -1)
                vo = np.where(ok, d, -1)
        if not len(off):
            continue
        key = _key(vt, vo, lay)
        uk, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
        inv = inv.reshape(-1)
        prev = np.array([counts.get(int(k), 0) for k in uk], dtype=np.int64)
        order = np.argsort(inv, kind="stable")
        si = inv[order]
        rank = np.empty(len(inv), dtype=np.int64)
        rank[order] = np.arange(len(inv)) - np.searchsorted(si, si, side="left")
        pos = prev[inv] + rank
        store = np.where(vt >= 0, pos < GROUP_KEEP, not dll)
        stats["pos_novt"] = stats.get("pos_novt", 0) + int((vt < 0).sum())
        for k, c in zip(uk.tolist(), cnt.tolist()):
            counts[k] = counts.get(k, 0) + c
        for i in np.nonzero(store)[0]:
            if vt[i] < 0:
                if novt[0] >= MAX_HITS:
                    _cap(stats, "hits")
                    continue
                novt[0] += 1
            if len(hits) >= MAX_HITS + GROUP_STORE:
                _cap(stats, "hits", int(len(store) - i))
                break
            h = {"addr": int(start + off[i]), "layout": "xz" if lay[i] else "xyz", "x": float(hx[i]),
                 "z": float(hz[i]), "y": None if lay[i] else float(hy[i]), "unit": int(ui[i]),
                 "dist": float(dist[i])}
            if vt[i] >= 0:
                h["vt"], h["vt_off"] = int(vt[i]), int(vo[i])
            hits.append(h)
    return strings, sorted(set(soldiers)), hits, {unkey(k): c for k, c in counts.items()}


def pass_values(src, regions, clock, deadline, targets, wsize, stats, cap, lo_back=0, groups=None, bucket_counts=None):
    """Addresses of words equal to a target (lo_back 0) or at most lo_back below a target (record starts).
    Returns [(addr, value, target)]. groups ({target: group id}) with bucket_counts (dict): every hit is counted per
    (target - value, group) bucket, but a bucket stores at most R2_BUCKET hits, so a flood of chance matches at one
    offset never pushes the real instances out."""
    np = _np()
    if not targets:
        return []
    dt = "<u4" if wsize == 4 else "<u8"
    t = np.array(sorted(set(targets)), dtype=np.uint64)
    tg = np.array([(groups or {}).get(int(x), 0) for x in t], dtype=np.int64)
    ng = int(tg.max()) + 1 if len(tg) else 1
    tmin, tmax = int(t[0]) - lo_back, int(t[-1])
    out = []
    for start, data, own_lo, own_hi in chunks(src, regions, clock, deadline, stats):
        w = np.frombuffer(data, dt, len(data) // wsize).astype(np.uint64)
        cand = np.nonzero((w >= max(tmin, 1)) & (w <= tmax))[0]
        if not len(cand):
            continue
        wv = w[cand]
        j = np.searchsorted(t, wv, side="left")
        jc = np.minimum(j, len(t) - 1)
        diff = t[jc].astype(np.int64) - wv.astype(np.int64)
        addr = start + cand.astype(np.int64) * wsize
        ok = (j < len(t)) & (diff >= 0) & (diff <= lo_back) & (addr >= own_lo) & (addr < own_hi)
        idx = np.nonzero(ok)[0]
        if bucket_counts is not None and len(idx):
            bk = diff[idx] * ng + tg[jc[idx]]
            uk, inv, cnt = np.unique(bk, return_inverse=True, return_counts=True)
            inv = inv.reshape(-1)
            prev = np.array([bucket_counts.get(int(k), 0) for k in uk], dtype=np.int64)
            order = np.argsort(inv, kind="stable")
            si = inv[order]
            rank = np.empty(len(inv), dtype=np.int64)
            rank[order] = np.arange(len(inv)) - np.searchsorted(si, si, side="left")
            keep = prev[inv] + rank < R2_BUCKET
            for k, c in zip(uk.tolist(), cnt.tolist()):
                bucket_counts[k] = bucket_counts.get(k, 0) + c
            if not keep.all():
                _cap(stats, "r2_bucket", int((~keep).sum()), False)
            idx = idx[keep]
        for k in idx:
            out.append((int(addr[k]), int(wv[k]), int(t[jc[k]])))
            if len(out) >= cap and bucket_counts is None:      # buckets already bound the stored matches
                _cap(stats, "pointers")
                return out
    return out


def soldier_armies(src, soldiers, anchors):
    """{army pointer: side} from soldier objects (FM1a: army at obj+0x4c, position at obj+0x50), majority side."""
    votes = {}
    if anchors is None or not anchors.units:
        return {}
    pts = []
    for a in soldiers[:MAX_SOLDIERS]:
        d = src.read(a + 0x4C, 16)
        if d is None:
            continue
        army = u32(d, 0)
        x, _, z = struct.unpack_from("<fff", d, 4)
        if math.isfinite(x + z):
            pts.append((army, x, z))
    if not pts:
        return {}
    ui, _ = anchors.nearest([p[1] for p in pts], [p[2] for p in pts])
    for (army, _, _), i in zip(pts, ui):
        s = anchors.side(int(i))
        if s:
            votes.setdefault(army, {}).setdefault(s, 0)
            votes[army][s] += 1
    return {a: max(v, key=v.get) for a, v in votes.items() if a}


def _inside(sorted_starts, addr, size):
    import bisect
    j = bisect.bisect_right(sorted_starts, addr) - 1
    return j >= 0 and addr - sorted_starts[j] < size


def scan(src, label, anchors, kinds, clock, budget=SCAN_BUDGET_S, wsize=4, log=print, img=None):
    """One bounded scan. Returns a dict with every raw candidate list and the stats."""
    t0 = clock()
    deadline = t0 + budget
    stats = {"label": label, "chunks": 0, "unread": 0, "truncated": None, "ptr": wsize}
    regions = list(src.regions())
    stats["regions"], stats["mb"] = len(regions), round(sum(s for _, s in regions) / 1048576.0, 1)
    img = img or game_image(src)
    dll = img if img.get("source") else None
    stats["vt_range"] = img.get("source")
    svt = dll["base"] + FMEM.SOLDIER_VT if (dll and wsize == 4 and (dll["source"] == "vtable" or (
        dll["source"] in ("module", "header") and dll.get("ts") == FMEM.DLL_TS))) else None
    stats["soldier_filter"] = svt is not None
    key_counts = {}
    strings, soldiers, hits, counts = pass_main(src, regions, clock, deadline, anchors, dll, svt, wsize, stats,
                                                kinds, key_counts)
    n_raw = sum(counts.values()) + stats.get("soldier_hits", 0)
    if soldiers:     # objects that started in the previous chunk beyond the overlap
        hits = [h for h in hits if not _inside(soldiers, h["addr"], FMEM.OBJ_SIZE)]
    stats.update({"strings": len(strings), "soldiers": len(soldiers), "pos_raw": n_raw, "pos": sum(counts.values()),
                  "pos_kept": len(hits), "groups": len(counts)})
    # pointer chain: strings -> definition records (R1) -> instances (R2)
    tmap = {}
    for s in strings:
        for b in STR_BACK:
            tmap.setdefault(s["addr"] - b, (s["key"], b))
    deadline = max(deadline, clock() + CHAIN_BUDGET_S)    # the cheapest, most telling angle is never starved
    r1 = pass_values(src, regions, clock, deadline, list(tmap), wsize, stats, MAX_R1)
    r1 = [{"addr": a, "kind": tmap[t][0], "str_back": tmap[t][1]} for a, _, t in r1]
    r1map = {r["addr"]: r for r in r1}
    knames = sorted({r["kind"] for r in r1})
    kid = {k: i for i, k in enumerate(knames)}
    buckets = {}
    r2 = pass_values(src, regions, clock, deadline, list(r1map), wsize, stats, MAX_R2, lo_back=DEF_BACK,
                     groups={a: kid[r["kind"]] for a, r in r1map.items()}, bucket_counts=buckets)
    r2 = [{"addr": a, "def": v, "r1": t, "delta": t - v, "kind": r1map[t]["kind"]} for a, v, t in r2
          if a not in r1map]
    ng = max(len(knames), 1)
    r2_counts = {(k // ng, knames[k % ng]): c for k, c in buckets.items() if k % ng < len(knames)}
    stats.update({"r1": len(r1), "r2": len(r2), "r2_all": sum(buckets.values()), "seconds": round(clock() - t0, 1)})
    armies = soldier_armies(src, soldiers, anchors)
    log("DPL3a scan %s: %s" % (label, json.dumps(stats)))
    return {"label": label, "stats": stats, "dll": dll, "img": img, "strings": strings, "r1": r1, "r2": r2,
            "r2_counts": r2_counts, "key_counts": key_counts, "hits": hits, "counts": counts, "armies": armies,
            "soldiers": len(soldiers), "kinds": kinds}


# ---------------------------------------------------------------- analysis
def _fit(counts, placed):
    if not placed:
        return 0.0
    ratios = {counts.get(k, 0) / float(n) for k, n in placed.items()}
    atleast = sum(1 for k, n in placed.items() if counts.get(k, 0) >= n)
    r = ratios.pop() if len(ratios) == 1 else 0
    return 1.0 if r >= 1 and r == int(r) else 0.5 * atleast / len(placed)


def def_chain(sc, placed, seen_r2=None):
    """Instance counts per kind for each definition offset (delta); the delta whose counts fit placed best first.
    seen_r2: instance addresses of the scan before placing; then the fit uses only the NEW instances (the strongest
    sign: what appeared when the owner placed). n counts every match, also those a bucket did not store."""
    by, new = {}, {}
    for r in sc["r2"]:
        by.setdefault(r["delta"], {}).setdefault(r["kind"], 0)
        by[r["delta"]][r["kind"]] += 1
        if seen_r2 is not None and r["addr"] not in seen_r2:
            new.setdefault(r["delta"], {}).setdefault(r["kind"], 0)
            new[r["delta"]][r["kind"]] += 1
    full = {}
    for (d, k), c in (sc.get("r2_counts") or {}).items():
        full[d] = full.get(d, 0) + c
    rows = []
    for delta, counts in by.items():
        nw = new.get(delta, {}) if seen_r2 is not None else None
        fit = _fit(nw if nw is not None else counts, placed)
        rows.append({"delta": delta, "counts": counts, "new": nw, "fit": round(fit, 2),
                     "n": max(full.get(delta, 0), sum(counts.values()))})
    rows.sort(key=lambda r: (-r["fit"], -sum((r["new"] or {}).values()), r["n"]))
    return rows


def join_hits(sc):
    """Position hits within JOIN_B bytes of an instance pointer (R2): (kind, delta, pos offset) groups."""
    import bisect
    addrs = sorted((h["addr"], i) for i, h in enumerate(sc["hits"]))
    keys = [a for a, _ in addrs]
    groups, joined = {}, set()
    for r in sc["r2"]:
        j = bisect.bisect_left(keys, r["addr"] - JOIN_B)
        best = None
        while j < len(keys) and keys[j] <= r["addr"] + JOIN_B:
            d = keys[j] - r["addr"]
            if best is None or abs(d) < abs(best[0]):
                best = (d, addrs[j][1])
            j += 1
        if best:
            h = sc["hits"][best[1]]
            joined.add(h["addr"])
            g = groups.setdefault((r["delta"], best[0], h["layout"]), {"members": [], "kinds": {}})
            g["members"].append({"inst": r["addr"], "pos": h["addr"], "kind": r["kind"]})
            g["kinds"][r["kind"]] = g["kinds"].get(r["kind"], 0) + 1
    out = [{"delta": k[0], "pos_off": k[1], "layout": k[2], "n": len(v["members"]), "kinds": v["kinds"],
            "members": v["members"][:TOP_MEMBERS]} for k, v in groups.items()]
    out.sort(key=lambda g: -g["n"])
    return out, joined


def chain_groups(src, sc, anchors, seen_r2=None):
    """Kind chain first: read the window around the instances of the best record offsets (new ones first), take the
    position floats near a unit closest to the instance pointer, the vtable before them, and group by (record offset,
    position offset, layout). Returns (groups, dump rows of every instance window read)."""
    np = _np()
    deltas = [r["delta"] for r in (sc.get("chain") or []) if r["n"] <= CHAIN_MAX_N][:CHAIN_DELTAS]
    rank = {d: i for i, d in enumerate(deltas)}
    insts = [r for r in sc["r2"] if r["delta"] in rank]
    for r in insts:
        r["new"] = seen_r2 is not None and r["addr"] not in seen_r2
    insts.sort(key=lambda r: (not r["new"], rank[r["delta"]], r["addr"]))
    img = sc.get("dll") or {}
    vlo, vhi = (img["base"], img["base"] + img["size"]) if img.get("base") else (None, None)
    wsize = sc["stats"].get("ptr", 4)
    groups, dump = {}, []
    for r in insts[:CHAIN_INST]:
        base = r["addr"] - WIN_BEFORE
        data = src.read(base, WIN_BEFORE + WIN_AFTER)
        row = {"inst": r["addr"], "kind": r["kind"], "delta": r["delta"], "new": r["new"], "base": base,
               "data": data, "pos": None}
        dump.append(row)
        if not data or anchors is None or not anchors.units:
            continue
        f = np.frombuffer(data, "<f4", len(data) // 4)
        t = _floats(np, f, base, base, base + len(data), anchors, 2)
        p = _floats(np, f, base, base, base + len(data), anchors, 1)
        pk = ~(np.isin(p[0], t[0]) | np.isin(p[0] - 4, t[0]))
        off, hx, hz, hy, ui, dist = (np.concatenate([a, b[pk]]) for a, b in zip(t, p))
        lay = np.concatenate([np.zeros(len(t[0]), dtype=np.int64), np.ones(int(pk.sum()), dtype=np.int64)])
        far = dist >= MIN_UNIT_DIST
        off, hx, hz, hy, ui, dist, lay = off[far], hx[far], hz[far], hy[far], ui[far], dist[far], lay[far]
        if not len(off):
            continue
        i = int(np.argmin(np.abs(off - WIN_BEFORE)))
        o = int(off[i])
        h = {"addr": base + o, "layout": "xz" if lay[i] else "xyz", "x": float(hx[i]), "z": float(hz[i]),
             "y": None if lay[i] else float(hy[i]), "unit": int(ui[i]), "dist": float(dist[i]), "inst": r["addr"],
             "kind": r["kind"], "new": r["new"]}
        if vlo is not None:
            for vo in range((o - 1) // wsize * wsize, max(-1, o - VT_BACK - 1), -wsize):
                v = u32(data, vo) if wsize == 4 else struct.unpack_from("<Q", data, vo)[0]
                if vlo <= v < vhi:
                    h["vt"], h["vt_off"] = v - vlo, o - vo
                    break
        rel = h["addr"] - r["addr"]
        row["pos"] = [rel, round(h["x"], 1), round(h["z"], 1), anchors.units[h["unit"]]["id"], round(h["dist"], 1)]
        groups.setdefault((r["delta"], rel, h["layout"]), []).append(h)
    out = []
    for (delta, rel, lay), ms in groups.items():
        vts = {(h.get("vt", -1), h.get("vt_off", -1)) for h in ms}
        vt, vo = vts.pop() if len(vts) == 1 else (-1, -1)
        g = _group((vt, vo, lay), ms, len(ms), anchors, "chain +0x%x pos %+#x" % (delta, rel))
        g["chain"], g["delta"] = True, delta
        g["members"] = sorted(ms, key=lambda h: (not h["new"], h["dist"]))[:TOP_MEMBERS]
        out.append(g)
    out.sort(key=lambda g: (-sum(1 for m in g["members"] if m.get("new")), rank[g["delta"]], -g["n"]))
    return out, dump


def _group(key, ms, n, anchors, src="vt"):
    sides = {}
    for h in ms:
        s = anchors.side(h["unit"]) if anchors else None
        sides[s] = sides.get(s, 0) + 1
    return {"vt": key[0], "vt_off": key[1], "layout": key[2], "n": n, "sides": sides, "src": src,
            "members": sorted(ms, key=lambda h: h["dist"])[:TOP_MEMBERS]}


def group_hits(sc, anchors, joins=()):
    """Position groups by (vtable, offset, layout), plus one group per joined (definition, position) pattern."""
    groups = {}
    for h in sc["hits"]:
        groups.setdefault((h.get("vt", -1), h.get("vt_off", -1), h["layout"]), []).append(h)
    out = [_group(k, ms, max(len(ms), (sc.get("counts") or {}).get(k, 0)), anchors) for k, ms in groups.items()]
    by_addr = {h["addr"]: h for h in sc["hits"]}
    for j in joins:
        ms = [by_addr[m["pos"]] for m in j["members"] if m["pos"] in by_addr]
        if ms:
            vts = {(h.get("vt", -1), h.get("vt_off", -1)) for h in ms}
            vt, vo = vts.pop() if len(vts) == 1 else (-1, -1)
            out.append(_group((vt, vo, j["layout"]), ms, j["n"], anchors, "join +0x%x %+#x" % (j["delta"],
                                                                                                j["pos_off"])))
    return out


def player_count(g):
    return sum(n for s, n in g["sides"].items() if s and s != AI_SIDE)


def placed_fit(pc, placed_total):
    """1 when the player-side members are 1 to 4 times what was placed (an item may have several cells)."""
    if not placed_total:
        return 0.5
    if pc and pc % placed_total == 0 and pc // placed_total <= 4:
        return 1.0
    return 0.5 if any(abs(pc - k * placed_total) <= 1 for k in range(1, 5)) else 0.0


def _is_new(m, seen):
    """A member that was not there before placing: chain members by their instance, others by the hit address."""
    if "new" in m:
        return bool(m["new"])
    return seen is not None and m["addr"] not in seen


def pre_rank(groups, placed_total, joined, seen=None):
    def key(g):
        size_ok = 1 <= g["n"] <= MAX_GROUP
        new = any(_is_new(m, seen) for m in g["members"])
        j = sum(1 for m in g["members"] if m["addr"] in joined)
        return (not size_ok, not g.get("chain"), not j, not new, -placed_fit(player_count(g), placed_total),
                g["vt"] < 0, g["n"])
    return sorted(groups, key=key)


def window(src, h):
    base = h["addr"] - WIN_BEFORE
    return base, src.read(base, WIN_BEFORE + WIN_AFTER)


def analyze_window(data, sc, kind_ptrs, wsize=4):
    """Offsets (relative to the position field) of kind pointers, inline keys, hit point values and army pointers."""
    out = {"kind": [], "hp": [], "army": []}
    if not data:
        return out
    hps = {k: v for k, v in (sc.get("kinds") or {}).items() if v}
    for o in range(0, len(data) - 3, 4):
        rel = o - WIN_BEFORE
        v = u32(data, o)
        if wsize == 8 and o + 8 <= len(data):
            v = struct.unpack_from("<Q", data, o)[0]
        if v in kind_ptrs:
            out["kind"].append((rel, kind_ptrs[v]))
        if v in sc["armies"]:
            out["army"].append((rel, sc["armies"][v]))
        fv = struct.unpack_from("<f", data, o)[0]
        for k, hp in hps.items():
            if v == hp or (math.isfinite(fv) and fv == float(hp)):
                out["hp"].append((rel, k, "i32" if v == hp else "f32"))
    for pat, enc in PATTERNS:
        i = data.find(pat)
        while i >= 0:
            key = read_key(data, i, enc)
            if key:
                out["kind"].append((i - WIN_BEFORE, key + " (inline " + enc + ")"))
            i = data.find(pat, i + 1)
    return out


def _share_field(rows, n):
    """Most common offset over members: (offset, share, values)."""
    cnt = {}
    for r in rows:
        for rel in {x[0] for x in r}:
            cnt[rel] = cnt.get(rel, 0) + 1
    if not cnt or not n:
        return None
    rel = max(cnt, key=lambda k: (cnt[k], -abs(k)))
    vals = [x[1] for r in rows for x in r if x[0] == rel]
    return {"rel": rel, "share": round(cnt[rel] / float(n), 2), "values": sorted(set(map(str, vals)))[:6]}


def conf(share, strong=0.8, mid=0.5):
    return "high" if share >= strong else "medium" if share >= mid else "low" if share > 0 else "none"


def analyze_groups(src, sc, anchors, placed, joined, wsize=4, seen=None, extra=()):
    """Rank the position groups, read the windows of the best ones and guess the fields.
    seen: hit addresses of the scan before placing (--before), new members rank and score higher.
    extra: kind chain groups (rank first); a float group with exactly the same members as one of them is dropped."""
    kind_ptrs = {}
    for r in sc["r2"]:
        kind_ptrs[r["def"]] = r["kind"]
    for s in sc["strings"]:
        kind_ptrs.setdefault(s["addr"], s["key"])
    placed_total = sum(placed.values())
    extra = list(extra)
    taken = [{m["addr"] for m in g["members"]} for g in extra]
    allg = extra + [g for g in group_hits(sc, anchors, sc.get("joins", ()))
                    if not any({m["addr"] for m in g["members"]} <= t for t in taken)]
    sc["group_rows"] = [{"vt_rva": g["vt"], "vt_off": g["vt_off"], "layout": g["layout"], "n": g["n"],
                         "player_n": player_count(g), "ai_n": g["sides"].get(AI_SIDE, 0), "src": g["src"],
                         "first": [[m["addr"], round(m["x"], 1), round(m["z"], 1)] for m in g["members"][:5]]}
                        for g in allg if 1 <= g["n"] <= MAX_GROUP][:MAX_ROWS]
    ranked = pre_rank(allg, placed_total, joined, seen)[:TOP_GROUPS]
    out = []
    for g in ranked:
        wins = []
        for h in g["members"]:
            base, data = window(src, h)
            a = analyze_window(data, sc, kind_ptrs, wsize)
            wins.append({"pos": h["addr"], "base": base, "data": data, "a": a, "side": anchors.side(h["unit"]),
                         "unit": anchors.units[h["unit"]]["id"], "dist": round(h["dist"], 1),
                         "x": round(h["x"], 1), "z": round(h["z"], 1), "new": _is_new(h, seen),
                         "inst": h.get("inst"), "kind_key": h.get("kind")})
        n = len(wins)
        kind = _share_field([w["a"]["kind"] for w in wins], n)
        hp = _share_field([[(x[0], x[1]) for x in w["a"]["hp"]] for w in wins], n)
        army = _share_field([w["a"]["army"] for w in wins], n)
        size_ok = 1.0 if 1 <= g["n"] <= MAX_GROUP else 0.2
        pc = player_count(g)
        fit = placed_fit(pc, placed_total)
        js = sum(1 for w in wins if w["pos"] in joined) / float(n or 1)
        ks, hs, os_ = (kind or {}).get("share", 0), (hp or {}).get("share", 0), (army or {}).get("share", 0)
        score = size_ok * (0.25 * fit + 0.2 * max(ks, js) + 0.2 * hs + 0.15 * os_ + 0.1 * (g["vt"] >= 0) + 0.1 * js)
        new = None
        if seen is not None:
            new = sum(1 for w in wins if w["new"])
            score = 0.8 * score + 0.2 * size_ok * new / float(n or 1)
        if g.get("chain"):
            score += 0.1 * size_ok          # reached from a definition record: the kind is known, not guessed
        out.append({"vt_rva": g["vt"], "vt_off": g["vt_off"], "layout": g["layout"], "n": g["n"], "sides": g["sides"],
                    "player_n": pc, "joined": round(js, 2), "kind": kind, "hp": hp, "army": army, "src": g["src"],
                    "chain": bool(g.get("chain")), "new": new, "score": round(score, 3), "wins": wins})
    out.sort(key=lambda r: (not r["chain"], -r["score"]))     # kind chain groups first: fields and watch use them
    return out


def pointer_lists(src, regions, clock, deadline, groups, wsize, stats):
    """Pointer arrays that hold the candidate objects (count angle). Object start = vtable address if known."""
    targets = {}
    for gi, g in enumerate(groups[:4]):
        for w in g["wins"]:
            start = w["pos"] - g["vt_off"] if g["vt_rva"] >= 0 else w["pos"]
            targets[start] = gi
    refs = pass_values(src, regions, clock, deadline, list(targets), wsize, stats, 4000)
    refs.sort()
    lists, run = [], []
    for a, v, _ in refs:
        if run and a - run[-1][0] in (wsize, 2 * wsize) and targets[v] == targets[run[-1][1]]:
            run.append((a, v))
            continue
        if len(run) >= 2:
            lists.append({"addr": run[0][0], "n": len(run), "group": targets[run[0][1]],
                          "stride": run[1][0] - run[0][0]})
        run = [(a, v)]
    if len(run) >= 2:
        lists.append({"addr": run[0][0], "n": len(run), "group": targets[run[0][1]], "stride": run[1][0] - run[0][0]})
    return {"refs": len(refs), "lists": sorted(lists, key=lambda r: -r["n"])[:10]}


# ---------------------------------------------------------------- watch (re-read candidates only)
def watch(src, groups, clock, sleep, seconds, interval, out_path=None, state_fn=None, log=print):
    """Re-read the candidate windows every interval for at most seconds. Never calls src.regions()."""
    cands = []
    for gi, g in enumerate(groups):
        for w in g["wins"]:
            if len(cands) < WATCH_MAX and w["data"]:
                cands.append({"g": gi, "base": w["base"], "prev": w["data"], "first": w["data"], "gone": False})
    stats = {}      # (group, rel) -> [changes, falls, rises]
    t0, cycles, phases, written = clock(), 0, [], 0
    f = open(out_path, "a", encoding="utf-8") if out_path else None
    try:
        while clock() - t0 < seconds:
            if hasattr(src, "alive") and not src.alive():
                log("DPL3a watch: game process ended")
                break
            cycles += 1
            if state_fn:
                ph = state_fn()
                if ph and (not phases or phases[-1][1] != ph):
                    phases.append((round(clock() - t0, 1), ph))
            for c in cands:
                d = src.read(c["base"], len(c["prev"]))
                if d is None:
                    if not c["gone"]:
                        c["gone"] = True
                        _wl(f, {"t": round(clock() - t0, 1), "base": c["base"], "gone": True})
                    continue
                g = groups[c["g"]]
                if g["vt_rva"] >= 0 and d[WIN_BEFORE - g["vt_off"]:WIN_BEFORE - g["vt_off"] + 4] != \
                        c["first"][WIN_BEFORE - g["vt_off"]:WIN_BEFORE - g["vt_off"] + 4] and not c["gone"]:
                    c["gone"] = True
                    _wl(f, {"t": round(clock() - t0, 1), "base": c["base"], "gone": "vtable changed"})
                ch = []
                for o in range(0, len(d) - 3, 4):
                    a, b = u32(c["prev"], o), u32(d, o)
                    if a != b:
                        rel = o - WIN_BEFORE
                        st = stats.setdefault((c["g"], rel), [0, 0, 0])
                        fa, fb = struct.unpack_from("<f", c["prev"], o)[0], struct.unpack_from("<f", d, o)[0]
                        st[0] += 1
                        lower = (fb < fa) if (_plain_float(fa) and _plain_float(fb)) else (b < a)
                        st[1 if lower else 2] += 1
                        if len(ch) < MAX_CHANGES:
                            ch.append([rel, a, b])
                if ch and f and written < WATCH_MAX_MB * 1048576:
                    written += _wl(f, {"t": round(clock() - t0, 1), "base": c["base"], "g": c["g"], "ch": ch})
                c["prev"] = d
            sleep(interval)
    finally:
        if f:
            f.close()
    rows = [{"group": k[0], "rel": k[1], "changes": v[0], "falls": v[1], "rises": v[2]} for k, v in stats.items()]
    rows.sort(key=lambda r: (-r["falls"], -r["changes"]))
    static = {}
    for gi, g in enumerate(groups):
        cs = [c for c in cands if c["g"] == gi]
        moved = sum(1 for c in cs if c["prev"][WIN_BEFORE:WIN_BEFORE + 12] != c["first"][WIN_BEFORE:WIN_BEFORE + 12])
        static[gi] = round(1.0 - moved / float(len(cs)), 2) if cs else None
    return {"seconds": round(clock() - t0, 1), "cycles": cycles, "objects": len(cands),
            "gone": sum(1 for c in cands if c["gone"]), "phases": phases, "fields": rows[:40], "static": static}


def _plain_float(v):
    """True when a word read as float looks like a real float value (not an int or a pointer seen as float)."""
    return math.isfinite(v) and (v == 0.0 or 1e-4 < abs(v) < 1e7)


def _wl(f, obj):
    if not f:
        return 0
    s = json.dumps(obj) + "\n"
    f.write(s)
    return len(s)


# ---------------------------------------------------------------- result and report
def diff_groups(old, new):
    """Members of the new groups whose position address was not a hit in the old scan."""
    if not old:
        return {}
    seen = old.get("hit_addrs") or {h["addr"] for h in old.get("hits", [])}
    seen_r2 = old.get("r2_addrs") or set()
    return {i: sum(1 for w in g["wins"] if (w["inst"] not in seen_r2 if w.get("inst") else w["pos"] not in seen))
            for i, g in enumerate(new)}


def fields_of(best, chain, lists, watched, placed):
    """Confidence per field for the best group (all are guesses until a second battle confirms them)."""
    f = {}
    if not best:
        return {k: {"where": None, "conf": "none", "why": "no candidate group"} for k in
                ("position", "kind", "owner", "health", "count")}
    vt = "vtable rva 0x%x, position at +0x%x" % (best["vt_rva"], best["vt_off"]) if best["vt_rva"] >= 0 else \
        "no vtable found before the position"
    if best.get("chain"):
        vt = "%s (%s)" % (best["src"], vt)
    pfit = best["player_n"] == sum(placed.values()) if placed else None
    st = (watched or {}).get("static", {}).get(0)
    pc = "high" if pfit and best["score"] >= 0.6 else "medium" if best["score"] >= 0.35 else "low"
    f["position"] = {"where": "%s, floats %s" % (vt, best["layout"]), "conf": pc,
                     "why": "%d members, %d near player units (placed %s), static share %s, score %.2f" %
                            (best["n"], best["player_n"], sum(placed.values()) if placed else "?", st, best["score"])}
    k = best["kind"]
    f["kind"] = {"where": None if not k else "pos %+#x" % k["rel"], "conf": conf(k["share"]) if k else "none",
                 "why": "kind pointer or inline key in %s of the members: %s" % (k["share"], k["values"]) if k else
                 "no kind pointer in the window"}
    if chain and chain[0]["fit"] > 0:
        f["kind"]["why"] += "; def chain: record key at +0x%x, counts %s (fit %.2f)" % (
            chain[0]["delta"], chain[0]["counts"], chain[0]["fit"])
        if f["kind"]["conf"] == "none":
            f["kind"]["conf"] = "low"
    a = best["army"]
    f["owner"] = {"where": None if not a else "pos %+#x (army pointer)" % a["rel"],
                  "conf": conf(a["share"]) if a else "none",
                  "why": ("army pointer of the %s soldiers in %s of the members" % (a["values"], a["share"])) if a else
                  "no soldier army pointer in the window; owner/alliance needs a battle with AI deployables"}
    h = best["hp"]
    falls = [r for r in (watched or {}).get("fields", []) if r["group"] == 0 and r["falls"] > 0]
    hc = conf(h["share"], 0.9, 0.6) if h else "none"
    why = ("hit points of the kind (json) in %s of the members: %s" % (h["share"], h["values"])) if h else \
        "no hit point value of the json in the window"
    if h and any(r["rel"] == h["rel"] for r in falls):
        hc, why = "high", why + "; it fell during the watch"
    elif falls:
        why += "; falling fields in the watch: %s" % ", ".join("%+#x" % r["rel"] for r in falls[:5])
    f["health"] = {"where": None if not h else "pos %+#x" % h["rel"], "conf": hc, "why": why}
    li = [x for x in (lists or {}).get("lists", []) if x["group"] == 0]
    f["count"] = {"where": None if not li else "pointer list at 0x%x (%d entries)" % (li[0]["addr"], li[0]["n"]),
                  "conf": "medium" if li and li[0]["n"] == best["n"] else "low" if li else "none",
                  "why": "pointer arrays holding the members" if li else "no pointer list found"}
    return f


def resolve_out(out, root=ROOT, clock=time.time):
    sess = os.path.join(root, "twai_dev", "sessions")
    if out == "newest":
        try:
            ds = [os.path.join(sess, d) for d in os.listdir(sess) if os.path.isdir(os.path.join(sess, d))]
        except OSError:
            ds = []
        if ds:
            return max(ds, key=os.path.getmtime)
        out = None
    if out:
        return out
    return os.path.join(sess, "dpl3a_" + time.strftime("%Y%m%d_%H%M%S", time.localtime(clock())))


def _hexwin(data):
    return data.hex() if data else None


def write_report(out_dir, res):
    """dpl3a_report.txt (human), dpl3a_report.json (fields and summaries), dpl3a_candidates.jsonl (raw dump)."""
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "dpl3a_candidates.jsonl"), "w", encoding="utf-8") as f:
        for sc in res["scans"]:
            f.write(json.dumps({"scan": sc["label"], "type": "keys", "counts": sc.get("key_counts", {})}) + "\n")
            top = {r["delta"]: i for i, r in enumerate(sc.get("chain", [])[:20])}
            r2 = sorted(sc["r2"], key=lambda r: (top.get(r["delta"], 99), r["addr"]))
            for kind, rows in (("strings", sc["strings"][:5000]), ("r1", sc["r1"][:20000]), ("r2", r2[:20000])):
                for r in rows:
                    f.write(json.dumps({"scan": sc["label"], "type": kind, **r}) + "\n")
            for r in sc.get("inst_dump", []):
                f.write(json.dumps({"scan": sc["label"], "type": "inst", **{k: v for k, v in r.items() if k != "data"},
                                    "hex": _hexwin(r["data"])}) + "\n")
            for gi, g in enumerate(sc.get("groups", [])):
                for w in g["wins"]:
                    f.write(json.dumps({"scan": sc["label"], "type": "window", "group": gi, "vt_rva": g["vt_rva"],
                                        "vt_off": g["vt_off"], "pos": w["pos"], "base": w["base"], "unit": w["unit"],
                                        "side": w["side"], "x": w["x"], "z": w["z"], "dist": w["dist"],
                                        "new": w.get("new"), "inst": w.get("inst"), "kind": w.get("kind_key"),
                                        "hex": _hexwin(w["data"])}) + "\n")
            for j in sc.get("joins", [])[:50]:
                f.write(json.dumps({"scan": sc["label"], "type": "join", **j}) + "\n")
            for r in sc.get("group_rows", []):
                f.write(json.dumps({"scan": sc["label"], "type": "group", **r}) + "\n")
    summ = {"ver": 2, "dll": res.get("dll"), "ptr": res.get("ptr"), "state": res.get("state"), "placed": res.get("placed"),
            "fields": res.get("fields"), "watch": res.get("watch"), "notes": res.get("notes", []), "scans": []}
    for sc in res["scans"]:
        summ["scans"].append({"label": sc["label"], "stats": sc["stats"], "chain": sc.get("chain", [])[:10],
                              "wall": sc.get("wall"), "units": sc.get("units"),
                              "inst": [{k: v for k, v in r.items() if k != "data"} for r in sc.get("inst_dump", [])[:60]],
                              "joins": [{k: v for k, v in j.items() if k != "members"} for j in sc.get("joins", [])[:10]],
                              "lists": sc.get("lists"), "diff": sc.get("diff"),
                              "groups": [{k: v for k, v in g.items() if k != "wins"} for g in sc.get("groups", [])]})
    with open(os.path.join(out_dir, "dpl3a_report.json"), "w", encoding="utf-8") as f:
        json.dump(summ, f, indent=1, default=str)
    img = res.get("dll") or {}
    L = ["DPL3a deployables memory probe (read-only). All fields below are GUESSES with a confidence.",
         "vtable range: %s" % ({k: (hex(v) if isinstance(v, int) and k in ("base", "size", "ts") else v)
                                for k, v in img.items() if k != "mods"} or None),
         "pointer size: %s" % res.get("ptr"), "state: %s" % res.get("state"),
         "placed by the owner: %s" % res.get("placed")]
    for sc in res["scans"]:
        s = sc["stats"]
        L.append("")
        L.append("scan %s (%s): %.0f MB, %s chunks, %s s, truncated %s, caps %s, strings %s, r1 %s, r2 %s (all %s), "
                 "positions %s (raw %s, no vtable %s, soldier objects %s, filter %s)" % (
                     sc["label"], "-".join(sc.get("wall") or []), s.get("mb", 0), s.get("chunks"), s.get("seconds"),
                     s.get("truncated"), s.get("caps"), s.get("strings"), s.get("r1"), s.get("r2"), s.get("r2_all"),
                     s.get("pos"), s.get("pos_raw"), s.get("pos_novt"), s.get("soldiers"), s.get("soldier_filter")))
        keys = {}
        for r in sc["strings"]:
            keys[r["key"] + "/" + r["enc"]] = keys.get(r["key"] + "/" + r["enc"], 0) + 1
        L.append("  base key strings (stored): %s" % (", ".join("%s %d" % kv for kv in sorted(keys.items())) or "none"))
        kc = sc.get("key_counts") or {}
        L.append("  all key strings: %d kinds, %d strings (full list in dpl3a_candidates.jsonl)" % (
            len(kc), sum(kc.values())))
        for r in sc.get("chain", [])[:5]:
            L.append("  def chain: key at record +0x%x, instances %s, new %s, all matches %d, fit %.2f" % (
                r["delta"], r["counts"], r.get("new"), r["n"], r["fit"]))
        ins = [r for r in sc.get("inst_dump", []) if r.get("pos")]
        L.append("  instance windows read: %d, with a position near a unit: %d, new: %d" % (
            len(sc.get("inst_dump", [])), len(ins), sum(1 for r in sc.get("inst_dump", []) if r.get("new"))))
        for r in sorted(ins, key=lambda r: not r["new"])[:8]:
            L.append("    inst 0x%x %s record +0x%x new %s: position %+#x x %.1f z %.1f near %s %.1f m" % (
                r["inst"], r["kind"], r["delta"], r["new"], r["pos"][0], r["pos"][1], r["pos"][2], r["pos"][3],
                r["pos"][4]))
        for j in sc.get("joins", [])[:3]:
            L.append("  joined: record +0x%x, position at instance pointer %+#x (%s), %d objects %s" % (
                j["delta"], j["pos_off"], j["layout"], j["n"], j["kinds"]))
        for i, g in enumerate(sc.get("groups", [])[:6]):
            L.append("  group %d (%s): score %.2f, vtable %s +0x%x, %s, %d members (player %d), sides %s, joined %s, "
                     "kind %s, hp %s, army %s%s" % (
                         i, g["src"], g["score"], hex(g["vt_rva"]) if g["vt_rva"] >= 0 else "none",
                         max(g["vt_off"], 0), g["layout"], g["n"], g["player_n"], g["sides"], g["joined"], g["kind"],
                         g["hp"], g["army"], ", new %s" % sc["diff"][i] if sc.get("diff") else ""))
            for w in g["wins"][:4]:
                L.append("    0x%x  x %.1f z %.1f  near %s (%s) %.1f m" % (w["pos"], w["x"], w["z"], w["unit"],
                                                                         w["side"], w["dist"]))
        if sc.get("lists"):
            L.append("  pointer lists: %s" % sc["lists"]["lists"][:3])
    if res.get("watch"):
        w = res["watch"]
        L.append("")
        L.append("watch: %s s, %d cycles, %d objects, %d gone, phases %s, static per group %s" % (
            w["seconds"], w["cycles"], w["objects"], w["gone"], w["phases"], w["static"]))
        for r in w["fields"][:8]:
            L.append("  group %d pos %+#x: %d changes, %d falls, %d rises" % (r["group"], r["rel"], r["changes"],
                                                                          r["falls"], r["rises"]))
    L.append("")
    L.append("fields (best group of the last scan):")
    for k, v in (res.get("fields") or {}).items():
        L.append("  %-8s %-6s %s | %s" % (k, v["conf"], v["where"], v["why"]))
    for n in res.get("notes", []):
        L.append("note: " + n)
    with open(os.path.join(out_dir, "dpl3a_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    return L


def finish_scan(src, sc, anchors, placed, clock, budget, wsize, seen=None, seen_r2=None):
    """Chain, joins and groups of a scan. Afterwards only the hit addresses are kept (memory next to the game).
    seen / seen_r2: hit and instance addresses of the scan before placing."""
    sc["chain"] = def_chain(sc, placed, seen_r2)
    sc["joins"], joined = join_hits(sc)
    cg, sc["inst_dump"] = chain_groups(src, sc, anchors, seen_r2)
    for g in cg:
        joined |= {m["addr"] for m in g["members"]}
    sc["groups"] = analyze_groups(src, sc, anchors, placed, joined, wsize, seen, cg) if anchors and anchors.units \
        else []
    sc["hit_addrs"] = {h["addr"] for h in sc["hits"]}
    sc["r2_addrs"] = {r["addr"] for r in sc["r2"]}
    sc["hits"], sc["counts"] = [], {}
    return sc


def run(src, units, placed, kinds, out_dir, clock=time.time, sleep=time.sleep, state_fn=None, before=False,
        ask=input, radius=RADIUS_M, tf="x,z", budget=SCAN_BUDGET_S, watch_s=WATCH_S, interval=INTERVAL_S,
        wait_battle_s=WAIT_BATTLE_S, wsize=4, state_info=None, log=print):
    """The whole probe. state_fn() -> (phase, units) of the current state file, or None.
    wsize 0 = auto pointer size (resolve_ptr)."""
    anchors = Anchors(units, radius, tf)
    img = game_image(src)
    asked = wsize
    wsize = resolve_ptr(wsize, img)
    where = {"module": "game DLL in the module list", "header": "game DLL PE header at 0x%x (not in the module list)"
             % CLASSIC_BASE, "vtable": "game DLL at 0x%x by its soldier vtable (header unreadable, size guessed)"
             % CLASSIC_BASE, "main": "main module (game DLL not found)"}.get(img.get("source"), "none found")
    log("DPL3a: vtable range %s, pointer size %d%s" % (where, wsize, " (auto)" if asked not in (4, 8) else ""))
    notes = ["memory x, z are taken as state x, z (transform %s); FM1c locked x,z in session 20261209" % tf,
             "a kind pointer may point to a small header before the key string (tried -0, -4, -8, -12, -16)",
             "vtable = nearest pointer into the vtable range (%s) at most 0x%x bytes before the position"
             % (where, VT_BACK), "pointer size %d%s" % (wsize, " (auto)" if asked not in (4, 8) else " (--ptr)")]
    if asked == 8 and img.get("source") in ("module", "header", "vtable") and img["base"] + img["size"] <= 1 << 32:
        msg = ("the game DLL lies below 4 GB at 0x%x: its objects hold 4-byte pointers, so --ptr 8 finds only chance "
               "matches; use --ptr 0 (auto) or 4" % img["base"])
        log("DPL3a: WARNING " + msg)
        notes.append(msg)
    if not units:
        notes.append("no units in the state file: the position angle was skipped")
    scans = []

    def phase_now():
        got = state_fn() if state_fn else None
        return got if got else (None, [])

    def do(label):
        nonlocal anchors
        us = phase_now()[1]
        if us:
            anchors = Anchors(us, radius, tf)       # fresh unit positions before every scan
        base = next((x for x in scans if x["label"] == "empty"), None)
        t_start = time.strftime("%H:%M:%S")
        sc = finish_scan(src, scan(src, label, anchors, kinds, clock, budget, wsize, log, img), anchors, placed,
                         clock, budget, wsize, base["hit_addrs"] if base else None, base["r2_addrs"] if base else None)
        sc["wall"] = [t_start, time.strftime("%H:%M:%S")]
        sc["units"] = [[u["id"], u["side"], round(u["x"], 1), round(u["z"], 1), bool(u.get("general"))]
                       for u in anchors.units]
        scans.append(sc)
    battle = False
    if before:
        do("empty")
        ask("Place the deployables now. Then press Enter here WHILE STILL IN THE DEPLOYMENT PHASE "
            "(do not start the battle yet) ... ")
        if phase_now()[0] == "battle":
            msg = ("the battle has started, the deploy scan needs the deployment phase: scanning now as 'deploy_late' "
                   "(placed items may have moved or been hit); restart the battle for a clean run")
            log("DPL3a: " + msg)
            notes.append(msg)
            do("deploy_late")
            battle = None                           # the late scan is the battle-time scan
        else:
            took = scans[-1]["stats"].get("seconds")
            log("DPL3a: deploy scan starts now (the empty scan took %s s). Do NOT start the battle until "
                "'DPL3a scan deploy' appears." % took)
    elif phase_now()[0] == "battle":
        battle = True
    if battle is False:
        do("deploy")
        if phase_now()[0] == "battle":
            notes.append("the battle started during the deploy scan: objects may have moved while it ran")
        t0 = clock()
        while state_fn and clock() - t0 < wait_battle_s:
            if phase_now()[0] == "battle":
                battle = True
                break
            sleep(INTERVAL_S)
        if state_fn and not battle:
            notes.append("no phase=battle within %d s: no battle scan" % wait_battle_s)
    if battle:
        do("battle")
    last = scans[-1]
    if last["groups"]:
        last["lists"] = pointer_lists(src, list(src.regions()), clock, clock() + budget, last["groups"], wsize, {})
    for i, sc in enumerate(scans[1:], 1):     # against the empty scan if there is one, else the scan before
        base = scans[0] if scans[0]["label"] == "empty" else scans[i - 1]
        sc["diff"] = diff_groups(base, sc["groups"])
    last = scans[-1]
    os.makedirs(out_dir, exist_ok=True)
    w = watch(src, last["groups"], clock, sleep, watch_s, interval, os.path.join(out_dir, "dpl3a_watch.jsonl"),
              (lambda: (state_fn() or (None,))[0]) if state_fn else None, log) if last["groups"] and watch_s > 0 \
        else None
    if img.get("source") in ("module", "header") and img.get("ts") != FMEM.DLL_TS:
        notes.append("game DLL date differs from the FM1a build: soldier filter off, more noise")
    elif not last["stats"].get("soldier_filter"):
        notes.append("soldier filter off (no game DLL with the FM1a date or pointer size 8): float hits without a "
                     "vtable are only counted, the kind chain leads")
    res = {"scans": scans, "dll": img, "ptr": wsize, "placed": placed, "watch": w, "notes": notes,
           "state": state_info,
           "fields": fields_of(last["groups"][0] if last["groups"] else None, last["chain"], last.get("lists"), w,
                               placed)}
    write_report(out_dir, res)
    return res


# ---------------------------------------------------------------- command line
# ---------------------------------------------------------------- run 3: the item class found in run 2
# Run 2 (19.12.): every placed item is one object. Offsets from its start: outer vtable +0x00, second vtable +0x0c,
# component vtable +0x20 (RVAs below, relative to the game DLL base). Fields: see the IT_ offsets and Nachtrag_DPL3a.
ITEM_VT, ITEM_VT2, ITEM_COMP = 0x17C6A04, 0x17C6A08, 0x178408C
ITEM_SIZE = 0x100
DEF_KEY = 0x44                      # definition record + 0x44: pointer to its "deployable_*" key string
IT_INDEX, IT_MGR, IT_DEF, IT_P14, IT_KIND_N, IT_ID = 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C
IT_FLAGS, IT_POS, IT_POS2, IT_ROT, IT_HP = 0x34, 0x38, 0x48, 0x5C, 0x84
REF_MAX, CTX = 2000, 0x40           # stored pointers to items; bytes read on each side of a pointer
MGR_READ = 0x200                    # bytes read at the shared pointers (+0x08, +0x14) to look for a container


def find_items(src, regions, clock, deadline, base, stats, svt=None):
    """(item addresses, soldier object addresses) in one pass: the three vtable words of the item class."""
    np = _np()
    v1, v2, v3 = base + ITEM_VT, base + ITEM_VT2, base + ITEM_COMP
    items, soldiers = set(), set()
    for start, data, own_lo, own_hi in chunks(src, regions, clock, deadline, stats):
        w = np.frombuffer(data, "<u4", len(data) // 4)
        i = np.nonzero(w == v1)[0]
        i = i[i + 8 < len(w)]
        i = i[(w[i + 3] == v2) & (w[i + 8] == v3)]
        items.update(a for a in (start + 4 * int(k) for k in i) if own_lo <= a < own_hi)
        if svt is not None and len(soldiers) < MAX_SOLDIERS:
            soldiers.update(a for a in (start + 4 * int(k) for k in np.nonzero(w == svt)[0]) if own_lo <= a < own_hi)
    return sorted(items), sorted(soldiers)[:MAX_SOLDIERS]


def def_key(src, defp):
    """The 'deployable_*' key of a definition record (pointer at record + DEF_KEY), or None. Never raises."""
    try:
        d = src.read(defp + DEF_KEY, 4) if defp else None
        s = src.read(u32(d, 0), 64) if d else None
        if not s:
            return None
        key = s.split(b"\0", 1)[0].decode("ascii", "replace")
        return key if key.startswith(PREFIX) else None
    except Exception:  # noqa
        return None


def read_item(src, addr, base, data=None, key=True):
    """One item as a dict, or None when the bytes no longer carry the class vtables. Never raises."""
    try:
        d = data if data is not None else src.read(addr, ITEM_SIZE)
        if not d or len(d) < ITEM_SIZE or u32(d, 0) != base + ITEM_VT or u32(d, 0x20) != base + ITEM_COMP:
            return None
        x, y, z = struct.unpack_from("<fff", d, IT_POS)
        x2, z2 = struct.unpack_from("<ff", d, IT_POS2)
        c, s = struct.unpack_from("<ff", d, IT_ROT)
        defp = u32(d, IT_DEF)
        return {"addr": addr, "kind": def_key(src, defp) if key else None, "def": defp,
                "x": round(x, 2), "y": round(y, 2), "z": round(z, 2), "x2": round(x2, 2), "z2": round(z2, 2),
                "rot": [round(c, 3), round(s, 3)], "hp": struct.unpack_from("<i", d, IT_HP)[0],
                "flags": u32(d, IT_FLAGS), "index": u32(d, IT_INDEX), "id": u32(d, IT_ID),
                "kind_n": u32(d, IT_KIND_N), "mgr": u32(d, IT_MGR), "p14": u32(d, IT_P14), "hex": d.hex()}
    except Exception:  # noqa
        return None


def nearest_unit(units, x, z):
    best = None
    for u in units or ():
        dd = math.hypot(u["x"] - x, u["z"] - z)
        if best is None or dd < best[1]:
            best = (u["id"], round(dd, 1))
    return best


def item_refs(src, regions, clock, deadline, items, stats):
    """Every word that points to an item (start, +0x0c or +0x20), with the number of item pointers next to it
    (an array of them is the container a runtime reader could walk)."""
    targets = {}
    for it in items:
        for o in (0, 0x0C, 0x20):
            targets[it["addr"] + o] = (it["addr"], o)
    hits = pass_values(src, regions, clock, deadline, list(targets), 4, stats, REF_MAX)
    starts = {it["addr"] for it in items}
    out = []
    for a, v, t in hits:
        if a - targets[t][0] in range(0, ITEM_SIZE):
            continue                                          # inside the item itself
        d = src.read(a - CTX, 2 * CTX)
        near = sum(1 for o in range(0, len(d) - 3, 4) if u32(d, o) - targets[t][1] in starts) if d else 0
        out.append({"ref": a, "item": targets[t][0], "off": targets[t][1], "near": near, "hex": _hexwin(d)})
    return out


def shared_ptrs(src, items, refs):
    """Read MGR_READ bytes at the pointers that all items share (+0x08, +0x14) and mark the words that point close
    to a found reference (begin, end or capacity of a container)."""
    out = []
    ref_addrs = [r["ref"] for r in refs]
    for off in (IT_MGR, IT_P14):
        for p in sorted({it[{IT_MGR: "mgr", IT_P14: "p14"}[off]] for it in items}):
            d = src.read(p, MGR_READ) if p else None
            marks = []
            for o in range(0, len(d) - 3, 4) if d else ():
                w = u32(d, o)
                if any(0 <= w - r + 0x40 <= 0x80 for r in ref_addrs):
                    marks.append(o)
            out.append({"field": off, "ptr": p, "n": sum(1 for it in items
                                                         if it["mgr" if off == IT_MGR else "p14"] == p),
                        "marks": marks, "hex": _hexwin(d)})
    return out


def watch_items(src, items, base, clock, sleep, seconds, interval, out_path=None, state_fn=None, log=print,
                wall=time.time):
    """Re-read every item each interval; log every changed word with clock time, phase and the nearest unit."""
    prev = {it["addr"]: bytes.fromhex(it["hex"]) for it in items}
    pos = {it["addr"]: (it["x"], it["z"]) for it in items}
    gone, stats, cycles, t0 = set(), {}, 0, clock()
    f = open(out_path, "a", encoding="utf-8") if out_path else None
    try:
        while clock() - t0 < seconds:
            if hasattr(src, "alive") and not src.alive():
                log("DPL3a items: game process ended")
                break
            cycles += 1
            st = state_fn() if state_fn else None
            ph, us = (st if isinstance(st, tuple) else (st, [])) if st else (None, [])
            stamp = {"t": round(clock() - t0, 1), "clock": time.strftime("%H:%M:%S", time.localtime(wall())),
                     "phase": ph}
            for a in list(prev):
                if a in gone:
                    continue
                d = src.read(a, ITEM_SIZE)
                if read_item(src, a, base, d, key=False) is None:
                    gone.add(a)
                    _wl(f, dict(stamp, addr=a, gone=True))
                    log("DPL3a items: %s item 0x%x gone" % (stamp["clock"], a))
                    continue
                ch = [[o, u32(prev[a], o), u32(d, o)] for o in range(0, ITEM_SIZE, 4) if u32(prev[a], o) != u32(d, o)]
                if ch:
                    _wl(f, dict(stamp, addr=a, ch=ch, near=nearest_unit(us, *pos[a])))
                    for o, x, y in ch:
                        stats.setdefault(o, [0, 0])
                        stats[o][0] += 1
                        stats[o][1] += 1 if y < x else 0
                        if o in (IT_HP, IT_FLAGS):
                            log("DPL3a items: %s item 0x%x %s 0x%x -> 0x%x (nearest %s)" % (
                                stamp["clock"], a, "hp" if o == IT_HP else "flags", x, y, nearest_unit(us, *pos[a])))
                prev[a] = d
            sleep(interval)
    finally:
        if f:
            f.close()
    return {"seconds": round(clock() - t0, 1), "cycles": cycles, "gone": len(gone),
            "fields": [{"off": o, "changes": v[0], "falls": v[1]} for o, v in sorted(stats.items())]}


def write_items(out_dir, res):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "dpl3a_items.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    L = ["DPL3a items (run 3 mode, read-only). Item class from run 2: vtables at +0x00, +0x0c, +0x20.",
         "game DLL base %s, scan %s" % (hex(res["base"]) if res.get("base") else None, res.get("stats")),
         "placed %s, found %s" % (res.get("placed"), res.get("counts")),
         "army map (soldier army pointer -> side): %s" % res.get("armies")]
    for it in res.get("items", []):
        L.append("  item 0x%x %s x %.1f z %.1f (2nd x %.1f z %.1f) rot %s hp %d flags 0x%x index %d id %d mgr 0x%x "
                 "+0x14 0x%x nearest %s owner words %s" % (
                     it["addr"], it["kind"], it["x"], it["z"], it["x2"], it["z2"], it["rot"], it["hp"], it["flags"],
                     it["index"], it["id"], it["mgr"], it["p14"], it.get("near"), it.get("owner")))
    L.append("pointers to items: %d (with other item pointers next to them: %d)" % (
        len(res.get("refs", [])), sum(1 for r in res.get("refs", []) if r["near"] > 1)))
    for r in sorted(res.get("refs", []), key=lambda r: -r["near"])[:20]:
        L.append("  ref 0x%x -> item 0x%x +0x%x, item pointers around it: %d" % (r["ref"], r["item"], r["off"],
                                                                                  r["near"]))
    for s in res.get("shared", []):
        L.append("  shared +0x%x 0x%x (%d items): words pointing near a ref at %s" % (s["field"], s["ptr"], s["n"],
                                                                                     [hex(o) for o in s["marks"]]))
    if res.get("watch"):
        L.append("watch: %s" % res["watch"])
    with open(os.path.join(out_dir, "dpl3a_items.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def run_items(src, units, placed, out_dir, clock=time.time, sleep=time.sleep, state_fn=None, budget=SCAN_BUDGET_S,
              watch_s=WATCH_S, interval=INTERVAL_S, log=print, wall=time.time):
    img = game_image(src)
    base = img.get("base")
    res = {"mode": "items", "base": base, "placed": placed, "items": [], "refs": [], "shared": []}
    if not base or resolve_ptr(0, img) != 4:
        log("DPL3a items: game DLL not found (or not below 4 GB): the run 2 item class does not apply, stop")
        res["error"] = "no game image"
        write_items(out_dir, res)
        return res
    regions = list(src.regions())
    stats = {"chunks": 0, "unread": 0, "truncated": None}
    svt = base + FMEM.SOLDIER_VT if img.get("ts") == FMEM.DLL_TS or img.get("source") == "vtable" else None
    t0 = clock()
    addrs, soldiers = find_items(src, regions, clock, t0 + budget, base, stats, svt)
    armies = soldier_armies(src, soldiers, Anchors(units, 1e6) if units else None)
    items = [it for it in (read_item(src, a, base) for a in addrs) if it]
    for it in items:
        it["near"] = nearest_unit(units, it["x"], it["z"])
        d = bytes.fromhex(it["hex"])
        it["owner"] = [[o, armies[u32(d, o)]] for o in range(0, ITEM_SIZE, 4) if u32(d, o) in armies]
    counts = {}
    for it in items:
        counts[it["kind"]] = counts.get(it["kind"], 0) + 1
    stats["seconds_items"] = round(clock() - t0, 1)
    log("DPL3a items: %d items %s (placed %s), %d soldier objects, %d armies, %.1f s" % (
        len(items), counts, placed, len(soldiers), len(armies), stats["seconds_items"]))
    for it in items:
        log("  0x%x %s x %.1f z %.1f hp %d flags 0x%x nearest %s owner words %s" % (
            it["addr"], it["kind"], it["x"], it["z"], it["hp"], it["flags"], it["near"], it["owner"]))
    refs = item_refs(src, regions, clock, clock() + budget, items, stats) if items else []
    shared = shared_ptrs(src, items, refs) if items else []
    stats["seconds"] = round(clock() - t0, 1)
    res.update({"stats": stats, "armies": {hex(k): v for k, v in armies.items()}, "items": items, "counts": counts,
                "refs": refs, "shared": shared})
    log("DPL3a items: %d pointers to items, %d with more item pointers next to them" % (
        len(refs), sum(1 for r in refs if r["near"] > 1)))
    write_items(out_dir, res)
    if items and watch_s > 0:
        log("DPL3a items: watch starts now (%d s). Start the battle and ride into the stakes." % watch_s)
        res["watch"] = watch_items(src, items, base, clock, sleep, watch_s, interval,
                                   os.path.join(out_dir, "dpl3a_items_watch.jsonl"), state_fn, log, wall)
        write_items(out_dir, res)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="DPL3a read-only deployables memory probe (Rome II). Admin console.")
    ap.add_argument("cmd", choices=("run", "items"))
    ap.add_argument("--placed", default="", help="what you placed, e.g. barricade=2,stakes=1")
    ap.add_argument("--before", action="store_true", help="scan first, then wait for Enter after placing")
    ap.add_argument("--out", default=None, help="output folder, 'newest' = newest session folder; "
                                                "default twai_dev/sessions/dpl3a_<time>")
    ap.add_argument("--game", default=None)
    ap.add_argument("--state", default=None, help="twai_state.txt (default: game folder or exchange folder, newest)")
    ap.add_argument("--radius", type=float, default=RADIUS_M)
    ap.add_argument("--tf", default="x,z", choices=sorted(TRANSFORMS))
    ap.add_argument("--watch-s", type=float, default=WATCH_S)
    ap.add_argument("--interval", type=float, default=INTERVAL_S)
    ap.add_argument("--scan-budget-s", type=float, default=SCAN_BUDGET_S)
    ap.add_argument("--wait-battle-s", type=float, default=WAIT_BATTLE_S)
    ap.add_argument("--ptr", type=int, default=0, choices=(0, 4, 8),
                    help="pointer size of the game objects: 0 = auto (4 when the game DLL lies below 4 GB), 4 or 8")
    ap.add_argument("--pid", type=int, default=None)
    a = ap.parse_args(argv)
    try:
        import twai_paths
        game = a.game or twai_paths.game_dir()
    except Exception:  # noqa
        game = a.game
    paths = [a.state] if a.state else state_paths(game)
    spath, phase, units = read_state(paths)
    age = round(time.time() - os.path.getmtime(spath), 1) if spath else None
    print("DPL3a: state %s, phase %s, %d units, %s s old" % (spath, phase, len(units), age))
    if age is None or age > 30:
        print("DPL3a: WARNING the state file is missing or old: is TWAI running and a battle loaded?")
    pid = a.pid or FMEM.find_pid()
    if not pid:
        print("DPL3a: Rome2.exe is not running")
        return 2
    try:
        src = FMEM.Game(pid)
    except OSError as e:
        print("DPL3a: cannot open the game process (%s). Start this console as administrator." % e)
        return 3
    out = resolve_out(a.out)
    placed = parse_placed(a.placed)

    def state_fn():
        _, ph, us = read_state(paths)
        return ph, us
    if a.cmd == "items":
        res = run_items(src, units, placed, out, state_fn=state_fn, budget=a.scan_budget_s, watch_s=a.watch_s,
                        interval=a.interval)
        print("DPL3a: report in %s" % out)
        return 0 if res.get("items") else 4
    res = run(src, units, placed, load_kinds(game), out, state_fn=state_fn, before=a.before, radius=a.radius,
              tf=a.tf, budget=a.scan_budget_s, watch_s=a.watch_s, interval=a.interval,
              wait_battle_s=a.wait_battle_s, wsize=a.ptr,
              state_info={"phase": phase, "units": len(units), "age_s": age,
                          "player": sum(1 for u in units if u["side"] != AI_SIDE)})
    print("DPL3a: report in %s" % out)
    for k, v in res["fields"].items():
        print("  %-8s %-6s %s" % (k, v["conf"], v["where"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
