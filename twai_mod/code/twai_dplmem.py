"""twai_dplmem.py - DPL3b: runtime reader for the battle deployables (stakes, barricades, spike pits, caltrops ...).

Part of the elevated read-only helper twai_fatmem.py (no extra admin process). twai_fatmem.main calls attach() once
after MM.attach(); attach() starts a daemon thread that shares the helper's read-only game handle, so the fatigue and
morale cycle (5 s) is neither slowed down nor changed. Nothing here writes into the game process.

What it does (layout from Nachtrag_DPL3a, per game from twai_memlayout; Rome II: Empire.Retail.dll with PE date 0x69ce2041 = twai_fatmem.DLL_TS):
1. Finds the game DLL (module list, else its PE header at CLASSIC_BASE with the date check) and the pointer size.
   No DLL: status "no_dll" (retried). Another PE date or a pointer size other than 4: status "off", one log line.
2. Scan: aligned 4-byte words equal to base + ITEM_VT in the committed private RW regions, verified by the two other
   vtable words of the class and a definition key that starts with "deployable_". Runs when a battle starts (state
   file fresh), once at the end of deployment (phase deploy -> battle) when the last scan was cheap, then every
   SWEEP_EVERY s in a battle. Time-budgeted (SCAN_BUDGET_S); a cut scan resumes at its region next time.
3. Every READ_EVERY s each known item is read again (ITEM_SIZE bytes). A changed vtable or a failed read marks it
   "gone": true; it stays listed for GONE_KEEP s, then it is dropped. Leaving the battle clears the list.
4. Output <game>\\twai_deployables_mem.json (atomic write, key "t" is the unix time):
   {"v":1,"t":..,"status":"ok"|"off"|"no_dll"|"scanning","scan_s":..,"items":[{"id","kind","x","z","cos","sin","hp",
   "flags","gone"}]}. "no_layout" (DPL4: LAYOUTS[game]["dpl"] is None, nothing else happens). "scanning" only until the first scan of a battle has finished; later re-sweeps stay "ok".
No owner or side field: once the battle runs, traps hurt everyone. Everything is wrapped: step() never raises.
Log lines start with "DPL3b:" and go into the fatmem log. DPL3B_ON False: attach() does nothing, no file is written.
"""
import json
import math
import os
import re
import struct
import threading
import time
import twai_memlayout as ML   # DPL4: the item layout per game (LAYOUTS[game]["dpl"])

DPL3B_ON = True             # DPL3b: deployables reader in the fatmem helper (False = no thread, no file)

DLL, DLL_TS = "empire.retail.dll", 0x69CE2041     # defaults = the Rome II layout, replaced by set_layout() in attach()
ITEM_VT, ITEM_VT2, ITEM_COMP = 0x17C6A04, 0x17C6A08, 0x178408C    # vtable RVAs at O+0x00, O+0x0c, O+0x20
ITEM_SIZE = 0x100           # bytes read per item
DEF_KEY = 0x44              # definition record + 0x44: pointer to the "deployable_*" key string
IT_DEF, IT_ID, IT_FLAGS, IT_POS, IT_ROT, IT_HP = 0x10, 0x1C, 0x34, 0x38, 0x5C, 0x84
PLACED = 0x00010000         # fix 19.12. (game test 20261219_163739): flags bit set when the item is placed on the map
PREFIX = "deployable_"
CLASSIC_BASE = 0x10000000   # the game DLL's own image base, probed when it is not in the module list
# DPL4: the values above are the Rome II defaults; set_layout() overwrites them from twai_memlayout (key -> constant)
_LAYOUT_MAP = {"dll": "DLL", "dll_ts": "DLL_TS", "item_vt": "ITEM_VT", "vt2": "ITEM_VT2", "comp": "ITEM_COMP",
               "def_key": "DEF_KEY", "it_def": "IT_DEF", "it_id": "IT_ID", "it_flags": "IT_FLAGS", "it_pos": "IT_POS",
               "it_rot": "IT_ROT", "it_hp": "IT_HP", "placed": "PLACED", "prefix": "PREFIX", "base": "CLASSIC_BASE"}
DLL_SIZE_GUESS = 0x2000000
PAGE = 4096
OUT_NAME, STATE_NAME = "twai_deployables_mem.json", "twai_state.txt"
CHUNK, AHEAD = 16 * 1024 * 1024, 0x40     # bytes per read; overlap so an item at a chunk end is still complete
SWEEP_EVERY = 60.0          # re-sweep period in a battle
SCAN_BUDGET_S = 45.0        # one scan stops after this many seconds (and resumes at its region next time)
CHEAP_S = 30.0              # the end-of-deployment scan only runs when the last scan took at most this long
READ_EVERY = 1.0            # re-read every known item
GONE_KEEP = 30.0            # a gone item stays listed this long
IMAGE_RETRY = 10.0          # no_dll: look for the game DLL again after this time
IDLE_WRITE = 5.0            # heartbeat of the json file outside a battle
TICK = 0.5                  # thread period
BATTLE_AGE = 5.0            # state file younger than this (s): battle active (as twai_fatmem)
MAX_ITEMS = 400
ERR_LOG_EVERY = 60.0


def set_layout(layout):
    """Reader process only: the layout dict (twai_memlayout, key "dpl") into the module constants."""
    g = globals()
    for k, name in _LAYOUT_MAP.items():
        g[name] = layout[k]


def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


# ---------------------------------------------------------------- game image (module list, else PE header)
def parse_pe(src, base):
    """TimeDateStamp from the PE header in memory, or None."""
    head = src.read(base, PAGE)
    if not head or len(head) < 0x200 or head[:2] != b"MZ":
        return None
    pe = u32(head, 0x3C)
    if pe + 24 > len(head) or head[pe:pe + 4] != b"PE\0\0":
        return None
    return u32(head, pe + 8)


def image_size(src, base):
    head = src.read(base, PAGE)
    if not head or len(head) < 0x200 or head[:2] != b"MZ":
        return None
    pe = u32(head, 0x3C)
    if pe + 24 + 60 > len(head) or head[pe:pe + 4] != b"PE\0\0":
        return None
    return u32(head, pe + 24 + 56)


def pe_export_name(src, base):
    """DLL name from the export directory of a PE image in memory, or None."""
    head = src.read(base, PAGE)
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


def _enum_all_modules(src):
    """Every module of the process (EnumProcessModulesEx flag 0x03) through the reader's own read-only handle."""
    import ctypes

    class ModInfo(ctypes.Structure):
        _fields_ = [("lpBaseOfDll", ctypes.c_void_p), ("SizeOfImage", ctypes.c_ulong), ("EntryPoint", ctypes.c_void_p)]
    ps = ctypes.WinDLL("psapi", use_last_error=True)
    ps.EnumProcessModulesEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_ulong,
                                        ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong]
    ps.GetModuleBaseNameW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_ulong]
    ps.GetModuleInformation.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ModInfo), ctypes.c_ulong]
    arr, need = (ctypes.c_void_p * 4096)(), ctypes.c_ulong(0)
    if not ps.EnumProcessModulesEx(src.h, arr, ctypes.sizeof(arr), ctypes.byref(need), 0x03):
        return None
    out = []
    for hmod in arr[:min(need.value // ctypes.sizeof(ctypes.c_void_p), len(arr))]:
        if not hmod:
            continue
        name, mi = ctypes.create_unicode_buffer(260), ModInfo()
        ps.GetModuleBaseNameW(src.h, ctypes.c_void_p(hmod), name, 260)
        if ps.GetModuleInformation(src.h, ctypes.c_void_p(hmod), ctypes.byref(mi), ctypes.sizeof(mi)):
            base = int(mi.lpBaseOfDll or 0)
            out.append({"name": name.value, "base": base, "size": int(mi.SizeOfImage), "ts": parse_pe(src, base)})
    return out


def list_modules(src):
    """All modules (name, base, ts): own query with flag 0x03 when the reader has a process handle, else its modules()."""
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


def find_image(src):
    """{'base','size','ts','source'} of the game DLL ('module' = module list, 'header' = its PE header at CLASSIC_BASE),
    or None. ts is the PE date, None when it could not be read."""
    for m in list_modules(src):
        if str(m.get("name", "")).lower() == DLL and m.get("base"):
            base = int(m["base"])
            ts = m.get("ts") if m.get("ts") is not None else parse_pe(src, base)
            return {"base": base, "size": m.get("size") or image_size(src, base) or DLL_SIZE_GUESS, "ts": ts,
                    "source": "module"}
    ts = parse_pe(src, CLASSIC_BASE)
    if ts is not None:
        name = pe_export_name(src, CLASSIC_BASE)
        if not name or name.lower() == DLL:
            return {"base": CLASSIC_BASE, "size": image_size(src, CLASSIC_BASE) or DLL_SIZE_GUESS, "ts": ts,
                    "source": "header"}
    return None


def pointer_size(img):
    """Pointer size of the game objects: 4 when the game image lies below 4 GB, else 8 (not supported here)."""
    return 4 if img["base"] + img["size"] <= 1 << 32 else 8


# ---------------------------------------------------------------- item class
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


def parse_item(d, base):
    """Fields of one item from its bytes, or None when the vtables do not match or a position is not finite."""
    try:
        if not d or len(d) < ITEM_SIZE or u32(d, 0) != base + ITEM_VT or u32(d, 0x0C) != base + ITEM_VT2 \
                or u32(d, 0x20) != base + ITEM_COMP:
            return None
        x, _y, z = struct.unpack_from("<fff", d, IT_POS)
        c, s = struct.unpack_from("<ff", d, IT_ROT)
        if not (math.isfinite(x) and math.isfinite(z)):
            return None
        if not (math.isfinite(c) and math.isfinite(s)):
            c, s = 1.0, 0.0
        return {"def": u32(d, IT_DEF), "id": u32(d, IT_ID), "x": round(x, 2), "z": round(z, 2),
                "cos": round(c, 4), "sin": round(s, 4), "hp": float(struct.unpack_from("<i", d, IT_HP)[0]),
                "flags": u32(d, IT_FLAGS)}
    except Exception:  # noqa
        return None


def placed(it):
    """Fix 19.12.: True for an item placed on the map (PLACED bit in its flags and a position other than (0, 0)).
    Unplaced pool items stay watched (they can still be placed in the deployment) but are not written."""
    return bool((it.get("flags") or 0) & PLACED) and not (it.get("x") == 0 and it.get("z") == 0)


def find_state_phase(paths):
    """Phase word of the newest existing state file (read from its first 2 KB), or None."""
    best = None
    for p in paths:
        try:
            m = os.path.getmtime(p)
        except OSError:
            continue
        if best is None or m > best[0]:
            best = (m, p)
    if not best:
        return None
    try:
        with open(best[1], encoding="utf-8", errors="replace") as f:
            head = f.read(2048)
    except OSError:
        return None
    m = re.search(r"^phase=(\S*)", head, re.M)
    return (m.group(1) or None) if m else None


def make_doc(status, scan_s, items, now):
    return {"v": 1, "t": float(now), "status": status, "scan_s": float(scan_s or 0.0), "items": items}


def write_doc(path, doc, log=None):
    """Atomic write (<path>.tmp, then os.replace). Returns True on success. Never raises."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, allow_nan=False)
        for i in range(5):
            try:
                os.replace(tmp, path)
                return True
            except PermissionError:          # the reader of the file may hold it open
                time.sleep(0.05 * (i + 1))
        raise PermissionError("file is locked")
    except (OSError, ValueError) as e:
        if log:
            log("DPL3b: cannot write %s: %s" % (path, e))
        return False


# ---------------------------------------------------------------- reader
class DplMem:
    """src: regions(), read(), modules(). clock(): seconds. state_fn() -> (battle active, phase word or None).
    step() does one tick (the thread calls it every TICK s); tests call it with a fake clock."""

    def __init__(self, src, clock, state_fn, out_path, log=None, chunk=CHUNK, has_layout=True):
        self.has_layout = has_layout            # DPL4: False = no deployables layout for this game (status no_layout)
        self.src, self.clock, self.state_fn, self.out_path = src, clock, state_fn, out_path
        self.log = log or (lambda line: None)
        self.chunk = chunk
        self.stop = threading.Event()
        self.img = self.base = None
        self.status, self.last_img_try, self._logged = "no_dll", None, None
        self.items = {}                          # address -> item dict
        self.active, self.phase, self.first_scan = False, None, False
        self.scan_s, self.last_scan_end, self.resume = 0.0, None, 0
        self.last_read = self.last_write = None
        self.scanning, self.last_err = False, None
        self.scans = 0

    # -- image
    def _check_image(self, now):
        """True when the game DLL is known and fits. Sets self.status and logs a change once."""
        if self.base is not None:
            return True
        if not self.has_layout:
            self._set_status("no_layout", "DPL3b: no_layout, no deployables layout for this game, reader idle")
            return False
        if self.status in ("off",) and self.img is not None:
            return False
        if self.last_img_try is not None and now - self.last_img_try < IMAGE_RETRY:
            return False
        self.last_img_try = now
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.img = {"base": 0, "size": 0, "ts": None, "source": "none"}
            self._set_status("off", "DPL3b: off, numpy is missing")
            return False
        img = find_image(self.src)
        if img is None:
            self._set_status("no_dll", "DPL3b: game DLL not found (module list and header), reader waits")
            return False
        self.img = img
        if img["ts"] != DLL_TS:
            found = "unknown" if img["ts"] is None else "0x%08x" % img["ts"]
            self._set_status("off", "DPL3b: off, game DLL date %s, expected 0x%08x" % (found, DLL_TS))
            return False
        ps = pointer_size(img)
        if ps != 4:
            self._set_status("off", "DPL3b: off, pointer size %d is not supported" % ps)
            return False
        self.base = img["base"]
        self.status = "ok"
        self.log("DPL3b: reader on, game DLL 0x%08x at 0x%x (%s), pointer size 4"
                 % (DLL_TS, self.base, img["source"]))
        return True

    def _set_status(self, status, msg):
        if self._logged != status:
            self.log(msg)
        self.status = self._logged = status

    # -- items
    def _read_all(self, now):
        """Re-read every known item; mark the failed ones gone, drop those gone for GONE_KEEP s."""
        for addr in list(self.items):
            it = self.items[addr]
            f = parse_item(self.src.read(addr, ITEM_SIZE), self.base)
            if f is None:
                if not it["gone"]:
                    it["gone"], it["gone_at"] = True, now
                    self.log("DPL3b: item %s at 0x%x gone" % (it["kind"], addr))
                elif now - it["gone_at"] >= GONE_KEEP:
                    del self.items[addr]
                continue
            if it["gone"]:
                self.log("DPL3b: item %s at 0x%x readable again" % (it["kind"], addr))
            it.update(f, gone=False)
        self.last_read = now

    def _add_scanned(self, addrs):
        """Verify scan hits (vtables, finite floats, kind key) and add the new ones."""
        added = {}
        for a in addrs:
            if len(self.items) >= MAX_ITEMS:
                break
            f = parse_item(self.src.read(a, ITEM_SIZE), self.base)
            if f is None:
                continue
            key = def_key(self.src, f["def"])
            if key is None:
                continue
            if a in self.items:
                self.items[a].update(f, kind=key, gone=False)
            else:
                self.items[a] = dict(f, kind=key, gone=False, gone_at=None)
                added[key] = added.get(key, 0) + 1
        return added

    def _scan(self, label):
        """One time-budgeted pass over the private RW regions. Returns the verified new item counts per kind."""
        import numpy as np
        t0 = self.clock()
        deadline = t0 + SCAN_BUDGET_S
        v1, v2, v3 = self.base + ITEM_VT, self.base + ITEM_VT2, self.base + ITEM_COMP
        regions = list(self.src.regions() or [])
        n = len(regions)
        start = self.resume % n if n else 0
        order = regions[start:] + regions[:start]
        hits, nbytes, unread, cut = [], 0, 0, False
        self.scanning = True
        for idx, (b, s) in enumerate(order):
            for o in range(0, s, self.chunk):
                now = self.clock()
                if now > deadline or self.stop.is_set():
                    self.resume, cut = (start + idx) % n, True
                    break
                if self.last_read is None or now - self.last_read >= READ_EVERY:
                    self._read_all(now)          # keep the 1 s reading and the file going during a long scan
                    self._write(now)
                own = min(self.chunk, s - o)
                data = self.src.read(b + o, min(own + AHEAD, s - o))
                if data is None or len(data) < own:
                    data = self.src.read(b + o, own)
                if data is None or len(data) < own:
                    unread += 1
                    continue
                nbytes += own
                w = np.frombuffer(data, "<u4", len(data) // 4)
                i = np.nonzero(w == v1)[0]
                i = i[i + 8 < len(w)]
                i = i[(w[i + 3] == v2) & (w[i + 8] == v3)]
                hits.extend(b + o + 4 * int(k) for k in i if 4 * int(k) < own)
            if cut:
                break
        if not cut:
            self.resume = 0
        self.scanning = False
        added = self._add_scanned(sorted(set(hits)))
        self.scan_s = round(max(0.0, self.clock() - t0), 2)
        self.last_scan_end = self.clock()
        self.scans += 1
        self.first_scan = True
        live = sum(1 for it in self.items.values() if not it["gone"])
        kinds = ", ".join("%s %d" % (k[len(PREFIX):], c) for k, c in sorted(added.items())) or "none new"
        self.log("DPL3b: scan %s: %d items (%s), %.1f s, %d MiB read%s%s"
                 % (label, live, kinds, self.scan_s, nbytes >> 20, ", %d chunks unread" % unread if unread else "",
                    ", cut by the time budget, resumes at region %d" % self.resume if cut else ""))
        return added

    # -- output
    def doc(self, now):
        status = self.status
        if status == "ok" and self.active and not self.first_scan:
            status = "scanning"
        items, used = [], set()
        for a in sorted(self.items):
            it = self.items[a]
            if not placed(it):
                continue   # fix 19.12.: the scan finds the whole pool of every army; only placed items are written
            ident = it["id"] if it["id"] and it["id"] not in used else a     # a repeated or empty id: the address
            used.add(ident)
            items.append({"id": ident, "kind": it["kind"], "x": it["x"], "z": it["z"], "cos": it["cos"],
                          "sin": it["sin"], "hp": it["hp"], "flags": it["flags"], "gone": bool(it["gone"])})
        return make_doc(status, self.scan_s, items, now)

    def _write(self, now):
        self.last_write = now
        return write_doc(self.out_path, self.doc(now), self.log)

    # -- tick
    def step(self):
        """One tick. Never raises."""
        try:
            self._step(self.clock())
        except Exception as e:  # noqa
            now = self.clock()
            if self.last_err is None or now - self.last_err >= ERR_LOG_EVERY:
                self.last_err = now
                try:
                    self.log("DPL3b: error: %r" % (e,))
                except Exception:  # noqa
                    pass
            self.scanning = False

    def _step(self, now):
        if not self._check_image(now):
            self._heartbeat(now)
            return
        active, phase = self.state_fn()
        if not active:
            if self.active:
                self.log("DPL3b: battle ended, %d items dropped" % len(self.items))
                self.items = {}
                self._write(now)                 # the empty list at once, not with the next heartbeat
            self.active, self.phase, self.first_scan, self.last_scan_end = False, None, False, None
            self._heartbeat(now)
            return
        label = None
        if not self.active:
            self.active, label = True, "battle start"
            self.items = {}
        elif phase == "battle" and self.phase not in (None, "battle") and self.scan_s <= CHEAP_S:
            label = "deployment end"
        elif self.last_scan_end is None or now - self.last_scan_end >= SWEEP_EVERY:
            label = "re-sweep"
        self.phase = phase
        if label:
            self._scan(label)
        elif self.last_read is None or now - self.last_read >= READ_EVERY:
            self._read_all(now)
        self._write(self.clock())

    def _heartbeat(self, now):
        if self.last_write is None or now - self.last_write >= IDLE_WRITE:
            self._write(now)

    def run(self):
        """Thread body: tick until stop is set."""
        while not self.stop.is_set():
            self.step()
            self.stop.wait(TICK)


# ---------------------------------------------------------------- twai_fatmem hook
def attach(core, game, log=None, enabled=None, layout_game=None):
    """twai_fatmem.main: DPL.attach(core, game, log). Starts the reader thread; returns it or None (switch off, error)."""
    if not (DPL3B_ON if enabled is None else enabled):
        return None
    try:
        layout = ML.dpl(layout_game)             # DPL4: None = no layout for this game
        if layout:
            set_layout(layout)
        paths = [os.path.join(game, STATE_NAME)]
        try:
            import twai_paths
            x = twai_paths.exchange_dir()
            if x:
                paths.append(os.path.join(x, STATE_NAME))
        except Exception:  # noqa
            pass

        def state():
            return bool(core.battle(core.clock())), find_state_phase(paths)
        d = DplMem(core.src, core.clock, state, os.path.join(game, OUT_NAME), log, has_layout=bool(layout))
        threading.Thread(target=d.run, name="dpl3b", daemon=True).start()
        if log:
            log("DPL3b: thread started, file %s" % OUT_NAME)
        return d
    except Exception as e:  # noqa
        if log:
            log("DPL3b: not started: %r" % (e,))
        return None
