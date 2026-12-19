"""twai_fatmem.py - FM1b: reads the real fatigue of every unit from Rome2.exe memory during a battle.
Run as a separate ADMIN process (twai_start3.ps1 starts it elevated). Read-only access 0x0410, nothing is changed.
Every interval it writes <game dir>\\twai_fatigue_mem.json (read by FM1c). Layout from Nachtrag_FM1a.md, valid only
for Empire.Retail.dll with PE date 0x69ce2041. Start: python twai_fatmem.py [--dir D] [--interval 5] [--table] [--once]
"""
import argparse
import ctypes
import json
import math
import os
import struct
import subprocess
import sys
import time
import twai_formmem as FMM, twai_moralemem as MM, twai_dplmem as DPL   # FORM1 form, MOR1 morale, DPL3b deployables (own thread)
import twai_paths

DLL, DLL_TS = "empire.retail.dll", 0x69CE2041
SOLDIER_VT, UNIT_VT, OBJ_SIZE = 0x17B5628, 0x179508C, 1832     # vtable RVAs (module base + RVA), soldier size
O_POS, O_UNIT, O_DEADBYTE, O_FAT, O_LIVE = 0x50, 0x200, 0x1D6, 0x264, 0x26C
U_LEVEL, U_PTS, LEVEL_MAX, PTS_MAX = 0x944, 0x948, 5, 100000
SWEEP_EVERY, LOSS_LIMIT = 60.0, 0.2      # sweep period in a battle; lost share of known objects for a sweep at once
BATTLE_AGE = 5.0                         # state file younger than this (s): battle active
SUMMARY_EVERY, LOG_KEEP, WAIT_GAME = 60.0, 2000, 900
OUT_NAME, LOG_NAME, STATE_NAME = "twai_fatigue_mem.json", "twai_fatmem_log.txt", "twai_state.txt"
LAYOUT = (O_UNIT, O_LIVE, O_DEADBYTE)     # soldier fields for MOR1 and FORM1
PROCESS_QUERY_INFORMATION, PROCESS_VM_READ = 0x0400, 0x0010
READ_ACCESS = PROCESS_QUERY_INFORMATION | PROCESS_VM_READ     # the only access this module asks for
MEM_COMMIT, MEM_PRIVATE, PAGE_GUARD, RW_PROTECT = 0x1000, 0x20000, 0x100, 0x04 | 0x08 | 0x40 | 0x80
CHUNK, PAGE, STILL_ACTIVE = 16 * 1024 * 1024, 4096, 259


# ---------------------------------------------------------------- Windows reader (copied from twai_fatigue_probe)
class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", ctypes.c_ulong), ("PartitionId", ctypes.c_ushort),
                ("RegionSize", ctypes.c_size_t), ("State", ctypes.c_ulong), ("Protect", ctypes.c_ulong),
                ("Type", ctypes.c_ulong)]


class MODINFO(ctypes.Structure):
    _fields_ = [("lpBaseOfDll", ctypes.c_void_p), ("SizeOfImage", ctypes.c_ulong), ("EntryPoint", ctypes.c_void_p)]


class Game:
    """Read-only view of the game process. Raises OSError(winerror) if the process cannot be opened."""
    def __init__(self, pid):
        k = self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.argtypes, k.OpenProcess.restype = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong], ctypes.c_void_p
        k.VirtualQueryEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
        k.VirtualQueryEx.restype = ctypes.c_size_t
        k.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        self.pid = pid
        self.h = k.OpenProcess(READ_ACCESS, False, pid)
        if not self.h:
            err = ctypes.get_last_error()
            raise OSError(err, "OpenProcess failed (error %d)" % err)

    def regions(self):
        """(start, size) of committed, private, writable regions."""
        addr, mbi, out = 0, MBI(), []
        while self.k32.VirtualQueryEx(self.h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
            base, size = mbi.BaseAddress or 0, mbi.RegionSize
            if (mbi.State == MEM_COMMIT and mbi.Type == MEM_PRIVATE and mbi.Protect & RW_PROTECT
                    and not mbi.Protect & PAGE_GUARD):
                out.append((base, size))
            addr = base + size
            if addr >= 0x7FFFFFFFFFFF:
                break
        return out

    def modules(self):
        """32-bit modules of the game (WOW64 list) with PE date."""
        ps = ctypes.WinDLL("psapi", use_last_error=True)
        ps.EnumProcessModulesEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_ulong,
                                            ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong]
        ps.GetModuleBaseNameW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_ulong]
        ps.GetModuleInformation.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(MODINFO),
                                            ctypes.c_ulong]
        arr, need = (ctypes.c_void_p * 4096)(), ctypes.c_ulong(0)
        if not ps.EnumProcessModulesEx(self.h, arr, ctypes.sizeof(arr), ctypes.byref(need), 0x01):
            return []                            # 0x01 = LIST_MODULES_32BIT
        out = []
        for hmod in arr[:min(need.value // ctypes.sizeof(ctypes.c_void_p), len(arr))]:
            if not hmod:
                continue
            name, mi = ctypes.create_unicode_buffer(260), MODINFO()
            ps.GetModuleBaseNameW(self.h, ctypes.c_void_p(hmod), name, 260)
            if ps.GetModuleInformation(self.h, ctypes.c_void_p(hmod), ctypes.byref(mi), ctypes.sizeof(mi)):
                base = mi.lpBaseOfDll or 0
                out.append({"name": name.value, "base": int(base), "ts": parse_pe(self, base)})
        return out

    def read(self, addr, size):
        buf, got = ctypes.create_string_buffer(size), ctypes.c_size_t(0)
        ok = self.k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, size, ctypes.byref(got))
        return buf.raw if ok and got.value == size else None

    def alive(self):
        code = ctypes.c_ulong(0)
        return bool(self.k32.GetExitCodeProcess(self.h, ctypes.byref(code))) and code.value == STILL_ACTIVE


def find_pid(exe="Rome2.exe"):
    txt = subprocess.run(["tasklist", "/FI", "IMAGENAME eq %s" % exe, "/FO", "CSV", "/NH"],
                         capture_output=True).stdout.decode("latin-1")   # console code page, not UTF-8
    for line in txt.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].lower() == exe.lower():
            return int(parts[1])
    return None


def parse_pe(src, base):
    """TimeDateStamp from the PE header in memory, or None."""
    head = src.read(base, PAGE)
    if not head or len(head) < 0x200 or head[:2] != b"MZ":
        return None
    pe = struct.unpack_from("<I", head, 0x3C)[0]
    if pe + 24 > len(head) or head[pe:pe + 4] != b"PE\0\0":
        return None
    return struct.unpack_from("<I", head, pe + 8)[0]


def sweep_objects(src, value):
    """Addresses of every aligned uint32 equal to value in the RW regions (numpy, chunked)."""
    import numpy as np
    hits = set()
    for b, s in src.regions():
        for o in range(0, s, CHUNK):
            addr, n = b + o, min(CHUNK, s - o)
            data = src.read(addr, n)
            if data is None or len(data) != n:
                continue
            idx = np.nonzero(np.frombuffer(data, "<u4", n // 4) == np.uint32(value))[0]
            hits.update(int(addr + 4 * int(i)) for i in idx)
    return sorted(hits)


# ---------------------------------------------------------------- core (testable with a fake memory)
def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def make_doc(status, msg, interval, dll_ts=None, sweep_time=None, sweep_s=None, objects=0, units=None):
    return {"ver": 1, "time": 0.0, "status": status, "msg": msg, "dll_ts": "0x%08x" % (dll_ts or DLL_TS),
            "sweep_time": None if sweep_time is None else float(sweep_time),
            "sweep_s": None if sweep_s is None else float(sweep_s), "objects": int(objects), "interval": interval,
            "units": list(units or []) if status == "ok" else []}


class FatMem:
    """One reader over a memory source (regions(), read(), modules()), a clock and a state file mtime function."""
    def __init__(self, src, clock, state_mtime, log=None, interval=5):
        self.src, self.clock, self.state_mtime, self.interval = src, clock, state_mtime, interval
        self.log = log or (lambda line: None)
        self.base = self.dll_ts = self.sweep_time = self.sweep_s = None
        self.dll_ok, self.known, self.sweeps, self.bad = False, [], 0, set()

    def doc(self, status, msg, units=None):
        return make_doc(status, msg, self.interval, self.dll_ts, self.sweep_time, self.sweep_s,
                        len(self.known), units)

    def check_dll(self):
        """(status, msg). 'ok' only for the known build."""
        m = next((m for m in self.src.modules() if m["name"].lower() == DLL), None)
        if m is None:                            # logged once by the status change in loop()
            return "no_game", "game is starting, Empire.Retail.dll not loaded yet"
        self.base, self.dll_ts = m["base"], m["ts"]
        if m["ts"] != DLL_TS:
            found = "unknown" if m["ts"] is None else "0x%08x" % m["ts"]
            return "wrong_dll", ("Empire.Retail.dll date %s, expected 0x%08x. Offsets unknown for this build."
                                 % (found, DLL_TS))
        self.svt, self.uvt = (self.base + SOLDIER_VT) & 0xFFFFFFFF, (self.base + UNIT_VT) & 0xFFFFFFFF
        self.dll_ok = True
        return "ok", "Empire.Retail.dll 0x%08x at 0x%x" % (DLL_TS, self.base)

    def battle(self, now):
        m = self.state_mtime()
        return m is not None and now - m <= BATTLE_AGE

    def sweep(self):
        t0 = time.perf_counter()
        self.known = sweep_objects(self.src, self.svt)
        self.sweep_s, self.sweep_time = round(time.perf_counter() - t0, 2), float(self.clock())
        self.sweeps += 1

    def read_objects(self):
        """Read every known soldier object. Drop those whose vtable changed. Returns (objects, lost)."""
        keep, objs = [], []
        for a in self.known:
            d = self.src.read(a, OBJ_SIZE)
            if d is not None and len(d) == OBJ_SIZE and u32(d, 0) == self.svt:
                keep.append(a)
                objs.append(d)
        lost, self.known = len(self.known) - len(keep), keep
        return objs, lost

    def drop_once(self, ptr, why):
        if ptr not in self.bad:
            self.bad.add(ptr)
            self.log("unit 0x%x dropped: %s" % (ptr, why))

    def units(self, objs):
        groups = {}
        for d in objs:
            groups.setdefault(u32(d, O_UNIT), []).append(d)
        out = []
        for ptr, g in sorted(groups.items()):
            head, tail = self.src.read(ptr, 4), self.src.read(ptr + U_LEVEL, 8)
            if head is None or tail is None or u32(head, 0) != self.uvt:
                self.drop_once(ptr, "no unit vtable")
                continue
            level, pts = struct.unpack("<ii", tail)
            if not (0 <= level <= LEVEL_MAX and 0 <= pts <= PTS_MAX):
                self.drop_once(ptr, "invalid level %d or points %d" % (level, pts))
                continue
            live = [d for d in g if u32(d, O_LIVE) != 0 and not d[O_DEADBYTE] & 0x80]
            pos = [(x, z) for x, _, z in (struct.unpack_from("<fff", d, O_POS) for d in live) if math.isfinite(x + z)]
            if not live or not pos:
                continue
            fat = sum(struct.unpack_from("<i", d, O_FAT)[0] for d in live) / len(live)
            out.append({"ptr": "0x%x" % ptr, "objs": len(g), "alive": len(live),
                        "x": float(round(sum(p[0] for p in pos) / len(pos), 1)),
                        "z": float(round(sum(p[1] for p in pos) / len(pos), 1)),
                        "pts": int(pts), "level": int(level), "mean_alive": int(round(fat))})
        return out

    def cycle(self):
        """One read cycle. Returns the json document."""
        now = self.clock()
        if not self.dll_ok:
            st, msg = self.check_dll()
            if st != "ok":
                return self.doc(st, msg)
            self.log(msg)                        # once: the dll date, also when it loaded after the start line
        if not self.battle(now):
            self.known, self.bad = [], set()
            return self.doc("no_battle", "no battle (state file older than %d s)" % BATTLE_AGE)
        swept = not self.known or self.sweep_time is None or now - self.sweep_time >= SWEEP_EVERY
        if swept:
            self.sweep()
        objs, lost = self.read_objects()
        if not swept and lost > LOSS_LIMIT * (len(objs) + lost):
            self.log("%d of %d soldier objects lost. Sweep again." % (lost, len(objs) + lost))
            self.sweep()
            swept = True
            objs, lost = self.read_objects()
        units = FMM.helper_step(self, now, MM.helper_step(self, now, self.units(objs), objs, LAYOUT), objs, LAYOUT)
        if swept:
            self.log("sweep: %d objects, %d units, %.1f s" % (len(self.known), len(units), self.sweep_s))
        msg = "%d units" % len(units) if units else "battle, no soldier objects found yet"
        return self.doc("ok", msg, units)


# ---------------------------------------------------------------- files and loop
class Log:
    """Small log file. Keeps the last LOG_KEEP lines at start."""
    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
            if len(lines) > LOG_KEEP:
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(lines[-LOG_KEEP:])
        except OSError:
            pass

    def __call__(self, line):
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
        except OSError:
            pass


def write_json(path, doc, now, log=None):
    """Atomic write: <path>.tmp, then os.replace. Returns True on success. Never raises."""
    doc, tmp = dict(doc, time=float(now)), path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, allow_nan=False)
        for i in range(5):
            try:
                os.replace(tmp, path)
                return True
            except PermissionError:          # the other side may hold the file open
                time.sleep(0.05 * (i + 1))
        raise PermissionError("file is locked")
    except (OSError, ValueError) as e:
        if log:
            log("error: cannot write %s: %s" % (path, e))
        return False


def print_table(doc):
    print("%s  %s  %s  objects %d" % (time.strftime("%H:%M:%S"), doc["status"], doc["msg"], doc["objects"]))
    for u in doc["units"]:
        print("  unit %-12s alive %4d/%-4d pts %6d level %d  x %8.1f  z %8.1f" % (
            u["ptr"], u["alive"], u["objs"], u["pts"], u["level"], u["x"], u["z"]))


def loop(core, out, log, alive, sleep=time.sleep, once=False, table=False):
    """Cycle until the game ends. Returns the exit code."""
    last_status, last_sum = None, None
    while True:
        t0 = core.clock()
        if not alive():
            log("Rome2.exe ended. Exit.")
            write_json(out, core.doc("no_game", "Rome2.exe ended"), core.clock(), log)
            return 0
        try:
            doc = core.cycle()
        except Exception as e:                   # never crash on a read error
            log("error: cycle: %r" % (e,))
            doc = core.doc("error", "read error, retrying: %s" % e)
        write_json(out, doc, core.clock(), log)
        if doc["status"] != last_status:
            last_status = doc["status"]
            log("status %s: %s" % (last_status, doc["msg"]))
            print("status %s: %s" % (last_status, doc["msg"]))
        if last_sum is None or t0 - last_sum >= SUMMARY_EVERY:
            last_sum, alive_n = t0, sum(u["alive"] for u in doc["units"])
            log("summary: %s, %d objects, %d units, %d alive, %d sweeps" % (
                doc["status"], doc["objects"], len(doc["units"]), alive_n, core.sweeps))
        if table:
            print_table(doc)
        if doc["status"] == "wrong_dll" or once:
            return 2 if doc["status"] == "wrong_dll" else 0
        sleep(max(0.5, core.interval - (core.clock() - t0)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="TWAI fatigue reader (FM1b). Run as administrator.")
    ap.add_argument("--dir", default=None, help="game folder (default from twai_paths)")
    ap.add_argument("--interval", type=int, default=5)
    ap.add_argument("--table", action="store_true", help="print a unit table per cycle")
    ap.add_argument("--once", action="store_true", help="one cycle, then exit (no waiting for the game)")
    ap.add_argument("--wait", type=int, default=WAIT_GAME, help="seconds to wait for Rome2.exe")
    ap.add_argument("--battle", action="store_true", help="manual test without TWAI: always treat as battle")
    args = ap.parse_args(argv)
    interval = max(1, args.interval)
    game = args.dir or twai_paths.game_dir()
    if not game or not os.path.isdir(game):
        print("Game folder not found. Use --dir.")
        return 1
    out, state = os.path.join(game, OUT_NAME), os.path.join(game, STATE_NAME)
    log = Log(os.path.join(game, LOG_NAME))

    def status(st, msg):
        print(msg)
        log(msg)
        write_json(out, make_doc(st, msg, interval), time.time(), log)

    if struct.calcsize("P") != 8:
        status("error", "64-bit Python is needed to read the game memory.")
        return 1
    try:
        import numpy  # noqa: F401
    except ImportError:
        status("error", "numpy is missing. Install it with: python -m pip install numpy")
        return 1
    wait = 0 if args.once else max(0, args.wait)
    t_end, pid = time.time() + wait, find_pid()
    if pid is None:
        status("no_game", "Waiting for Rome2.exe (up to %d s)." % wait)
    while pid is None:
        if time.time() >= t_end:
            status("no_game", "Rome2.exe not found. Exit.")
            return 0
        time.sleep(5)
        write_json(out, make_doc("no_game", "Waiting for Rome2.exe.", interval), time.time(), log)
        pid = find_pid()
    try:
        src = Game(pid)
    except OSError as e:
        if e.errno == 5:
            status("error", "Cannot open Rome2.exe (error 5). Please start as administrator.")
        else:
            status("error", "Cannot open Rome2.exe (%s)." % e)
        return 1

    def mtime():                                 # --battle: manual test without the Lua bridge
        return time.time() if args.battle else (os.path.getmtime(state) if os.path.exists(state) else None)

    core = FatMem(src, time.time, mtime, log, interval)
    MM.attach(core, game, log)                   # MOR1: probe on (config.json mor1_probe) -> core.probe, 1 s
    DPL.attach(core, game, log)                  # DPL3b: reader thread, writes twai_deployables_mem.json
    core.check_dll()                            # only for the start line; the loop repeats it and reports
    date = "unknown" if core.dll_ts is None else "0x%08x" % core.dll_ts
    log("start: pid %d, dll date %s, interval %d s" % (pid, date, interval))
    print("Fatigue reader: Rome2.exe pid %d, dll date %s." % (pid, date))
    return loop(core, out, log, src.alive, once=args.once, table=args.table)


if __name__ == "__main__":
    sys.exit(main())
