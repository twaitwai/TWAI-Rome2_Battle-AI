"""twai_fatigue_probe.py: standalone fatigue experiments for Rome 2 (DeI). Not part of TWAI.

Imports nothing from TWAI and reads no TWAI file. Start it by hand:

    python twai_fatigue_probe.py pack            (builds test packs with guessed fatigue flags)
    python twai_fatigue_probe.py pack --names a,b,c --carriers x,y,z
    python twai_fatigue_probe.py pack control   (two control packs kA and kB, see build_controls)
    python twai_fatigue_probe.py scan            (reads Rome2.exe memory during a battle, read only)
    python twai_fatigue_probe.py watch scan_....txt --int --min 1000   (live values of saved candidates)
    python twai_fatigue_probe.py modules         (base, size, PE date, sections of empire.retail.dll, Rome2.exe)
    python twai_fatigue_probe.py find [--label NAME]           (soldiers of one unit, 3 paused steps)
    python twai_fatigue_probe.py analyze <dump> [<dump2>]      (soldier object layout report)
    python twai_fatigue_probe.py sweep --vt-rva 0x.. --vt-off N [--size 1832] [--fat-off F]
                                       [--unit-off U] [--pos-off P] [--label NAME]
    python twai_fatigue_probe.py selftest        (offline test with fake memory, no game needed)
    python twai_fatigue_probe.py refilter <label_findlog_....npz>   (find filters on a saved log)
    python twai_fatigue_probe.py peek --addr 0x..,0x.. [--before 1024] [--size 8192]   (copy memory, read only)

Without arguments a small menu asks which mode to run.

PACK mode
  Idea: Rome 2 decides by flag NAME whether a special ability may be used
  (table special_ability_invalid_usage_flags). Warhammer 3 knows flags like
  fatigue_is_below_winded. Maybe Rome 2 knows them too, unused. Each test pack adds
  guessed flag names to existing DeI abilities (one guess per ability, so a grey button
  points to exactly one name). Output: fatigue_probe_out\\twai_fattest_bN.pack, an RPFM
  TSV copy of both tables and a test card (which button = which guess).
  Reading the result: a "below" flag makes the button grey while the unit is fresher
  than that level. An "is"/"above" flag makes it grey once the unit is that tired.
  A crash while loading means the game rejects unknown flag names.

SCAN mode
  Reads the memory of the running game (never writes) and narrows down 4-byte values
  (float or int, 0..100000) that behave like fatigue: rise while one unit runs, fall
  while it rests, stay equal while the game is paused. Needs 64-bit Python and numpy.
  Snapshots go to the system temp folder and are deleted at the end.

FIND, ANALYZE, SWEEP (package FM1a, all read only)
  find: snapshot with the unit fresh, run 60 s, stand 10 s (game paused at every step).
  It keeps int32 values that rose and have a partner at exactly +-1832 bytes with a similar
  value and rise, stay equal while paused and fall while the unit stands. Every re-read is
  saved to a find log (refilter mode). It writes two dumps (fresh, run) around every soldier to
  fatigue_probe_out\\dumps. analyze finds the vtable, object start, unit pointer, position
  and alive marker in those dumps. sweep then finds every object by its vtable value.
  Alive marker: sweep, cause casualties, move the living units, sweep again, analyze both.
"""
import bisect
import ctypes
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "fatigue_probe_out")

# ---------------------------------------------------------------- PACK mode
CARRIERS = ["dylans_test_1", "dylans_test_2", "form_shield_wall", "form_testudo",
            "steady_retreat", "form_wedge"]   # DeI abilities that already have usage flags
LEVELS = ["active", "winded", "tired", "very_tired", "exhausted"]
BATCHES = [
    ["fatigue_is_below_" + l for l in LEVELS],          # exact Warhammer 3 names
    ["fatigue_is_above_" + l for l in LEVELS],
    ["fatigue_below_" + l for l in LEVELS],
    ["unit_is_" + l for l in LEVELS] + ["unit_is_fatigued"],
    ["is_" + l for l in LEVELS] + ["is_fatigued"],
    ["threshold_" + l for l in LEVELS] + ["fatigued"],
    ["fatigue_" + l for l in LEVELS] + ["unit_is_fresh"],
]
FLAG_TABLE = "special_ability_invalid_usage_flags_tables"
JUNC_TABLE = "special_ability_to_invalid_usage_flags_tables"
DB_NAME = "twai_fattest"


def _s8(text):
    raw = text.encode("utf-8")
    return struct.pack("<H", len(raw)) + raw


def db_table(rows):
    """Rome 2 db table, version 0 (no version marker), GUID header like the vanilla files."""
    guid = str(uuid.uuid4())
    out = b"\xfd\xfe\xfc\xff" + struct.pack("<H", len(guid)) + guid.encode("utf-16-le")
    out += b"\x01" + struct.pack("<I", len(rows))
    for row in rows:
        out += b"".join(_s8(c) for c in row)
    return out


def pack_pfh4(files):
    """Minimal PFH4 mod pack (type 3), no dependencies, no timestamps in the index."""
    index = b""
    for path, data in files:
        index += struct.pack("<I", len(data)) + path.replace("/", "\\").encode("latin-1") + b"\x00"
    head = b"PFH4" + struct.pack("<6I", 3, 0, 0, len(files), len(index), int(time.time()))
    return head + index + b"".join(d for _, d in files)


def read_pack(blob):
    """Read back a pack written by pack_pfh4 (self check)."""
    assert blob[:4] == b"PFH4", "not PFH4"
    _, _, _, count, isize, _ = struct.unpack_from("<6I", blob, 4)
    pos, entries = 28, []
    for _ in range(count):
        size = struct.unpack_from("<I", blob, pos)[0]
        end = blob.index(b"\x00", pos + 4)
        entries.append((blob[pos + 4:end].decode("latin-1"), size))
        pos = end + 1
    assert pos == 28 + isize, "index size mismatch"
    files = []
    for path, size in entries:
        files.append((path, blob[pos:pos + size]))
        pos += size
    return files


def read_table(data, ncols):
    pos = 0
    if data[:4] == b"\xfd\xfe\xfc\xff":
        pos = 6 + 2 * struct.unpack_from("<H", data, 4)[0]
    count = struct.unpack_from("<I", data, pos + 1)[0]
    pos += 5
    rows = []
    for _ in range(count):
        row = []
        for _ in range(ncols):
            n = struct.unpack_from("<H", data, pos)[0]
            row.append(data[pos + 2:pos + 2 + n].decode("utf-8"))
            pos += 2 + n
        rows.append(row)
    return rows


def write_tsv(path, table, version, header, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(header) + "\n")
        f.write("#%s;%d;db/%s/%s\n" % (table, version, table, DB_NAME))
        for r in rows:
            f.write("\t".join(r) + "\n")


def write_pack(name, flag_rows, junc_rows):
    """Write fatigue_probe_out/<name>.pack (+ TSVs); an empty table is left out."""
    files = []
    if flag_rows:
        files.append(("db/%s/%s" % (FLAG_TABLE, DB_NAME), db_table(flag_rows)))
    if junc_rows:
        files.append(("db/%s/%s" % (JUNC_TABLE, DB_NAME), db_table(junc_rows)))
    blob = pack_pfh4(files)
    back = read_pack(blob)                               # self check before writing
    for (path, data), rows in zip(back, [r for r in (flag_rows, junc_rows) if r]):
        assert read_table(data, len(rows[0])) == rows, path
    base = os.path.join(OUT_DIR, name)
    with open(base + ".pack", "wb") as f:
        f.write(blob)
    if flag_rows:
        write_tsv(base + "_flags.tsv", FLAG_TABLE, 0, ["flag_key"], flag_rows)
    if junc_rows:
        write_tsv(base + "_junction.tsv", JUNC_TABLE, 0, ["invalid_usage_flag", "special_ability"], junc_rows)
    print("  %s.pack (%d bytes)" % (name, len(blob)))
    return base


def build_pack(nr, names, carriers):
    pairs = list(zip(names, carriers))
    if len(names) > len(carriers):
        print("  note: only %d carriers, %d guesses dropped: %s" % (
            len(carriers), len(names) - len(carriers), ", ".join(names[len(carriers):])))
    base = write_pack("twai_fattest_b%d" % nr, [[n] for n, _ in pairs], [[n, c] for n, c in pairs])
    card = ["Test card batch %d (pack twai_fattest_b%d.pack)" % (nr, nr), "",
            "Button (ability)        guessed flag                 grey at start?  grey later? (level)"]
    card += ["%-23s %-28s %-15s %s" % (c, n, "[ ]", "[ ]") for n, c in pairs]
    card += ["", "Check after deployment, enemy far away. Run the unit and note the tooltip level",
             "at which a button changes. Crash while loading = game rejects these names."]
    with open(base + "_card.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(card) + "\n")
    for n, c in pairs:
        print("     %-22s -> %s" % (c, n))


def build_controls():
    """kA: known flag on a new ability (tests only the pack format; shield wall greys near enemies).
    kC: known flag that is always true for melee units (shield wall always grey, no distance needed).
    kB: only a new flag name in the flag table, used by no ability (tests unknown names)."""
    write_pack("twai_fattest_kA", [], [["enemy_in_proximity", "form_shield_wall"]])
    write_pack("twai_fattest_kB", [["fatigue_is_below_winded"]], [])
    # kC: known flag that is always true for a pure melee unit -> its shield wall button stays grey
    write_pack("twai_fattest_kC", [], [["cannot_perform_missile_attack", "form_shield_wall"]])
    print("  kA loads = pack format is fine. Then kB: crash = Rome 2 rejects unknown flag names.")
    print("  kC: shield wall of a melee unit always grey = our junction rows really work in battle.")


def run_pack(args):
    os.makedirs(OUT_DIR, exist_ok=True)
    carriers = CARRIERS
    if "--carriers" in args:
        carriers = [x.strip() for x in args[args.index("--carriers") + 1].split(",") if x.strip()]
    if "control" in args:
        build_controls()
    elif "--names" in args:
        names = [x.strip() for x in args[args.index("--names") + 1].split(",") if x.strip()]
        build_pack(0, names, carriers)
    else:
        for i, names in enumerate(BATCHES, 1):
            build_pack(i, names, carriers)
    print("\nOutput folder: %s" % OUT_DIR)
    print("Use ONE test pack at a time (copy it to Rome II\\data and enable it), custom battle only.")


# ---------------------------------------------------------------- SCAN mode
PROCESS_QUERY_INFORMATION, PROCESS_VM_READ = 0x0400, 0x0010
READ_ACCESS = PROCESS_QUERY_INFORMATION | PROCESS_VM_READ     # the only access the tool asks for
MEM_COMMIT, MEM_PRIVATE, PAGE_GUARD = 0x1000, 0x20000, 0x100
RW_PROTECT = 0x04 | 0x08 | 0x40 | 0x80
CHUNK = 16 * 1024 * 1024
VMAX = 100000.0


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", ctypes.c_ulong), ("PartitionId", ctypes.c_ushort),
                ("RegionSize", ctypes.c_size_t), ("State", ctypes.c_ulong),
                ("Protect", ctypes.c_ulong), ("Type", ctypes.c_ulong)]


class MODINFO(ctypes.Structure):
    _fields_ = [("lpBaseOfDll", ctypes.c_void_p), ("SizeOfImage", ctypes.c_ulong), ("EntryPoint", ctypes.c_void_p)]


class Game:
    def __init__(self, pid):
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k32.OpenProcess.restype = ctypes.c_void_p
        self.k32.VirtualQueryEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
        self.k32.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                               ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
        self.pid = pid
        self.h = self.k32.OpenProcess(READ_ACCESS, False, pid)
        if not self.h:
            raise SystemExit("Cannot open the game process (error %d). Use an ADMIN console."
                             % ctypes.get_last_error())

    def regions(self):
        """(start, size) of committed, private, writable regions, not split."""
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

    def chunks(self):
        """(address, size) pieces of committed, private, writable memory."""
        return [(b + o, min(CHUNK, s - o)) for b, s in self.regions() for o in range(0, s, CHUNK)]

    def modules(self):
        """32-bit modules of the game (WOW64 list) with PE date and sections."""
        ps = ctypes.WinDLL("psapi", use_last_error=True)
        ps.EnumProcessModulesEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_ulong,
                                            ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong]
        ps.GetModuleBaseNameW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_ulong]
        ps.GetModuleInformation.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(MODINFO),
                                            ctypes.c_ulong]
        arr, need = (ctypes.c_void_p * 4096)(), ctypes.c_ulong(0)
        for flag in (0x01, 0x03):                # LIST_MODULES_32BIT, then LIST_MODULES_ALL
            if ps.EnumProcessModulesEx(self.h, arr, ctypes.sizeof(arr), ctypes.byref(need), flag) and need.value:
                break
        out = []
        for hmod in arr[:min(need.value // ctypes.sizeof(ctypes.c_void_p), len(arr))]:
            if not hmod:
                continue
            name, mi = ctypes.create_unicode_buffer(260), MODINFO()
            ps.GetModuleBaseNameW(self.h, ctypes.c_void_p(hmod), name, 260)
            if ps.GetModuleInformation(self.h, ctypes.c_void_p(hmod), ctypes.byref(mi), ctypes.sizeof(mi)):
                out.append(module_info(self, name.value, mi.lpBaseOfDll or 0, mi.SizeOfImage))
        return out

    def read(self, addr, size):
        buf, got = ctypes.create_string_buffer(size), ctypes.c_size_t(0)
        ok = self.k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, size, ctypes.byref(got))
        return buf.raw if ok and got.value == size else None


def find_pid(exe="Rome2.exe"):
    txt = subprocess.run(["tasklist", "/FI", "IMAGENAME eq %s" % exe, "/FO", "CSV", "/NH"],
                         capture_output=True).stdout.decode("latin-1")   # console code page, not UTF-8
    for line in txt.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].lower() == exe.lower():
            return int(parts[1])
    return None


class Scanner:
    def __init__(self, np, game):
        self.np, self.g = np, game
        self.tmp = tempfile.mkdtemp(prefix="twai_fatscan_")
        self.snap = None      # list of (addr, file) after "s"
        self.cand = None      # {addr: {"f": (idx, vals), "i": (idx, vals)}}
        self.steps = []

    def snapshot(self):
        self.cand, self.snap, total = None, [], 0
        for n, (addr, size) in enumerate(self.g.chunks()):
            data = self.g.read(addr, size)
            if data is None:
                continue
            path = os.path.join(self.tmp, "%d.bin" % n)
            with open(path, "wb") as f:
                f.write(data)
            self.snap.append((addr, size, path))
            total += size
        self.steps = ["s"]
        print("  snapshot: %d pieces, %.0f MB" % (len(self.snap), total / 1e6))

    def _keep(self, op, old, new, is_f):
        np = self.np
        ok = (old >= 0) & (new >= 0) & (old <= VMAX) & (new <= VMAX)
        if is_f:   # finite, and no denormals (those are ints read as float)
            ok &= np.isfinite(old) & np.isfinite(new)
            ok &= ((old == 0) | (old >= 1e-6)) & ((new == 0) | (new >= 1e-6))
        if op == "+":
            return ok & (new > old)
        if op == "-":
            return ok & (new < old)
        if op == "=":
            return ok & (new == old)
        return ok & (new != old)          # "~" changed

    def compare(self, op):
        np = self.np
        if self.snap is None:
            print("  first type s (snapshot)")
            return
        new_cand = {}
        if self.cand is None:             # first compare: against the snapshot files
            for addr, size, path in self.snap:
                data = self.g.read(addr, size)
                if data is None:
                    continue
                with open(path, "rb") as f:
                    old_raw = f.read()
                entry = {}
                for key, dt in (("f", "<f4"), ("i", "<i4")):
                    old = np.frombuffer(old_raw, dt, len(old_raw) // 4)
                    new = np.frombuffer(data, dt, len(data) // 4)
                    with np.errstate(invalid="ignore"):
                        idx = np.nonzero(self._keep(op, old, new, key == "f"))[0]
                    entry[key] = (idx, new[idx].copy())
                if len(entry["f"][0]) or len(entry["i"][0]):
                    new_cand[addr] = (size, entry)
            shutil.rmtree(self.tmp, ignore_errors=True)
            os.makedirs(self.tmp, exist_ok=True)
        else:
            for addr, (size, entry) in self.cand.items():
                data = self.g.read(addr, size)
                if data is None:
                    continue
                out = {}
                for key, dt in (("f", "<f4"), ("i", "<i4")):
                    idx, old = entry[key]
                    new = np.frombuffer(data, dt, len(data) // 4)[idx]
                    with np.errstate(invalid="ignore"):
                        keep = self._keep(op, old, new, key == "f")
                    out[key] = (idx[keep], new[keep].copy())
                if len(out["f"][0]) or len(out["i"][0]):
                    new_cand[addr] = (size, out)
        self.cand = new_cand
        self.steps.append(op)
        print("  after '%s': %d float and %d int candidates  (steps: %s)" % (
            op, self.count("f"), self.count("i"), " ".join(self.steps)))

    def count(self, key):
        return sum(len(e[key][0]) for _, e in (self.cand or {}).values())

    def listing(self, limit=25):
        rows = []
        for addr, (_, entry) in sorted((self.cand or {}).items()):
            for key in ("f", "i"):
                idx, vals = entry[key]
                rows += [(addr + 4 * int(i), key, float(v)) for i, v in zip(idx, vals)]
        return rows[:limit] if limit else rows

    def watch(self):
        rows = self.listing(20)
        if not rows:
            print("  no candidates")
            return
        print("  watching %d values every second, Ctrl+C to stop" % len(rows))
        last = {a: v for a, _, v in rows}
        try:
            while True:
                time.sleep(1.0)
                line = []
                for addr, key, _ in rows:
                    raw = self.g.read(addr, 4)
                    v = struct.unpack("<f" if key == "f" else "<i", raw)[0] if raw else float("nan")
                    line.append("%s %.4g(%+.4g)" % (hex(addr)[-6:], v, v - last[addr]))
                    last[addr] = v
                print("  " + " | ".join(line[:6]))
                if len(line) > 6:
                    print("    " + " | ".join(line[6:]))
        except KeyboardInterrupt:
            print()

    def save(self):
        os.makedirs(OUT_DIR, exist_ok=True)
        path = os.path.join(OUT_DIR, "scan_%s.txt" % time.strftime("%Y%m%d_%H%M%S"))
        with open(path, "w", encoding="utf-8") as f:
            f.write("steps: %s\n" % " ".join(self.steps))
            for addr, key, v in self.listing(0):
                f.write("%s\t%s\t%.6g\n" % (hex(addr), "float" if key == "f" else "int", v))
        print("  saved: %s" % path)

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


SCAN_HELP = """
Steps (custom battle, ONE own unit moves, every other unit stands still, enemy far away):
  1. After deployment pause the game. Type  s   (snapshot, unit fresh).
  2. Unpause, let the unit RUN about 20 s, pause.       Type  +
  3. Stay paused, wait 5 s.                              Type  =
  4. Unpause, RUN 20 s more, pause.                      Type  +
  5. Unpause, let the unit STAND 40 s, pause.            Type  -
  Repeat 4 and 5 until fewer than about 50 candidates are left, then  w  (watch live).
Commands: s snapshot | + rose | - fell | = unchanged | ~ changed | l list | w watch
          | f save list to file | h help | q quit
"""


def run_scan(args):
    if struct.calcsize("P") != 8 or os.name != "nt":
        raise SystemExit("Scan needs 64-bit Python on Windows.")
    try:
        import numpy as np
    except ImportError:
        raise SystemExit("Scan needs numpy:  python -m pip install numpy")
    pid = int(args[args.index("--pid") + 1]) if "--pid" in args else find_pid()
    if not pid:
        raise SystemExit("Rome2.exe is not running. Start the game first.")
    print("Rome2.exe pid %d. Memory is only read, never written." % pid)
    sc = Scanner(np, Game(pid))
    print(SCAN_HELP)
    try:
        while True:
            cmd = input("scan> ").strip().lower()
            if cmd == "s":
                sc.snapshot()
            elif cmd in ("+", "-", "=", "~"):
                sc.compare(cmd)
            elif cmd == "l":
                for addr, key, v in sc.listing(25):
                    print("  %s  %-5s %.6g" % (hex(addr), "float" if key == "f" else "int", v))
            elif cmd == "w":
                sc.watch()
            elif cmd == "f":
                sc.save()
            elif cmd == "h":
                print(SCAN_HELP)
            elif cmd == "q":
                break
    finally:
        sc.close()


def run_watch(args):
    """watch <scan file> [--int|--float] [--min N] [--max N]: live values of saved candidates."""
    if struct.calcsize("P") != 8 or os.name != "nt":
        raise SystemExit("Watch needs 64-bit Python on Windows.")
    files = [a for a in args if a.lower().endswith(".txt")]
    if not files:
        raise SystemExit("Usage: python twai_fatigue_probe.py watch <scan_....txt> [--int] [--min 1000]")
    path = files[0] if os.path.isabs(files[0]) else os.path.join(OUT_DIR, os.path.basename(files[0]))
    kind = "int" if "--int" in args else ("float" if "--float" in args else None)
    vmin = float(args[args.index("--min") + 1]) if "--min" in args else None
    vmax = float(args[args.index("--max") + 1]) if "--max" in args else None
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines()[1:]:
            a, t, v = line.split("\t")
            v = float(v)
            if (kind and t != kind) or (vmin is not None and v < vmin) or (vmax is not None and v > vmax):
                continue
            rows.append((int(a, 16), t))
    rows = rows[:20]
    if not rows:
        raise SystemExit("No saved candidate matches the filter.")
    pid = int(args[args.index("--pid") + 1]) if "--pid" in args else find_pid()
    if not pid:
        raise SystemExit("Rome2.exe is not running.")
    g = Game(pid)
    print("Watching %d addresses (Ctrl+C to stop). Columns:" % len(rows))
    for n, (a, t) in enumerate(rows):
        print("  c%-2d %s %s" % (n, hex(a), t))
    last = [None] * len(rows)
    try:
        while True:
            vals = []
            for n, (a, t) in enumerate(rows):
                raw = g.read(a, 4)
                v = struct.unpack("<i" if t == "int" else "<f", raw)[0] if raw else float("nan")
                d = "" if last[n] is None else "%+.6g" % (v - last[n])
                last[n] = v
                vals.append("c%d=%.6g(%s)" % (n, v, d))
            print(time.strftime("%H:%M:%S ") + "  ".join(vals))
            time.sleep(1.0)
    except KeyboardInterrupt:
        print()


# ---------------------------------------------------------------- FM1a: soldier object research
# The logic below is pure. It takes a memory source with the Game interface:
#   chunks() -> [(addr, size)], read(addr, size) -> bytes or None (short bytes count as failed),
#   regions() -> [(start, size)] committed private RW, modules() -> [module dict].
# Prompts (input) live only in the run_* wrappers. Pointers are uint32 (4 GB patch).
DLL = "empire.retail.dll"
SOLDIER = 1832                 # probable soldier object size, stride between neighbours
FAT_MAX = 92500
FAT_LEVELS = [(90000, "exhausted"), (72000, "very_tired"), (54000, "tired"), (36000, "winded"),
              (18000, "active")]
PAGE = 4096
DUMP_MAGIC = b"TWFPDUMP1\n"
DUMP_DIR = os.path.join(OUT_DIR, "dumps")
FIND_S0, FIND_S1 = (0, 5000), (3000, FAT_MAX)    # value ranges at step 0 and step 1
FIND_RISE = 2000               # step 1: minimum rise
FIND_PAIR = 2000               # partner at +-1832: max difference of step 1 value and of rise
FIND_CLUSTER, FIND_CLUSTER_MIN = 8000, 2000    # densest value window, used only above this count
FIND_FALL = (300, 6000)        # step 2: fall range (10 s idle is about -2500)
FIND_WAIT = 2.0                # seconds between the paused re-reads
FIND_MAX = 20000               # more candidates than this after step 1: stop
CONST_FRAC, VALID_FRAC, MIN_VALID, POS_FRAC = 0.95, 0.8, 5, 0.9


def _np():
    try:
        import numpy
    except ImportError:
        raise SystemExit("This mode needs numpy:  python -m pip install numpy")
    return numpy


def _arg(args, key, default=None):
    return args[args.index(key) + 1] if key in args and args.index(key) + 1 < len(args) else default


def level_name(v):
    for lim, name in FAT_LEVELS:
        if v >= lim:
            return name
    return "fresh"


def sx(v):
    return ("-0x%x" if v < 0 else "+0x%x") % abs(v)


def parse_pe(src, base):
    """TimeDateStamp and sections [name, rva, vsize, flags] from the PE header in memory."""
    head = src.read(base, PAGE)
    if not head or len(head) < 0x200 or head[:2] != b"MZ":
        return None
    pe = struct.unpack_from("<I", head, 0x3C)[0]
    if pe + 24 > len(head) or head[pe:pe + 4] != b"PE\0\0":
        return None
    nsec, ts = struct.unpack_from("<HI", head, pe + 6)
    pos, secs = pe + 24 + struct.unpack_from("<H", head, pe + 20)[0], []
    for _ in range(nsec):
        if pos + 40 > len(head):
            break
        vsize, rva = struct.unpack_from("<II", head, pos + 8)
        flags = struct.unpack_from("<I", head, pos + 36)[0]
        secs.append([head[pos:pos + 8].rstrip(b"\0").decode("latin-1"), rva, vsize, flags])
        pos += 40
    return {"ts": ts, "sections": secs}


def module_info(src, name, base, size):
    pe = parse_pe(src, base) or {}
    return {"name": name, "base": int(base), "size": int(size), "ts": pe.get("ts"),
            "sections": pe.get("sections", [])}


def mod_find(mods, name):
    return next((m for m in mods if m["name"].lower() == name.lower()), None)


def where(v, mods):
    """(module, rva, section or None) for a value inside a module, else None."""
    for m in mods:
        if m["base"] <= v < m["base"] + m["size"]:
            rva = v - m["base"]
            return m, rva, next((s for s in m["sections"] if s[1] <= rva < s[1] + max(s[2], 1)), None)
    return None


def is_vtable_ptr(v, mods):
    """Pointer into empire.retail.dll .rdata (no .rdata: any section that is not executable)."""
    hit = where(v, mods)
    if not hit or hit[0]["name"].lower() != DLL or not hit[2]:
        return False
    if any(s[0] == ".rdata" for s in hit[0]["sections"]):
        return hit[2][0] == ".rdata"
    return not hit[2][3] & 0x20000000


def module_lines(m):
    ts = m.get("ts")
    date = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(ts)) if ts else "?"
    out = ["%s  base 0x%08x  size 0x%x (%.1f MB)  PE date %s (0x%08x)"
           % (m["name"], m["base"], m["size"], m["size"] / 1048576.0, date, ts or 0)]
    for want in (".text", ".rdata", ".data"):
        s = next((s for s in m["sections"] if s[0] == want), None)
        out.append("  %-7s %s" % (want, "0x%08x..0x%08x (rva 0x%x, size 0x%x)" % (
            m["base"] + s[1], m["base"] + s[1] + s[2], s[1], s[2]) if s else "missing"))
    return out


class RegionMap:
    def __init__(self, regions):
        rs = sorted((int(a), int(b)) for a, b in regions)
        self.starts, self.ends = [a for a, _ in rs], [a + b for a, b in rs]

    def has(self, v):
        i = bisect.bisect_right(self.starts, v) - 1
        return i >= 0 and v < self.ends[i]


def classify(v, mods, rmap):
    if v == 0:
        return "zero"
    hit = where(v, mods)
    if hit:
        return "ptr %s+0x%x %s" % (hit[0]["name"], hit[1], hit[2][0] if hit[2] else "?")
    if rmap.has(v):
        return "heap ptr"
    s = v - (1 << 32) if v >= 1 << 31 else v
    if -65536 <= s <= 65536:
        return "int %d" % s
    f = struct.unpack("<f", struct.pack("<I", v))[0]
    return "float %.6g" % f if math.isfinite(f) and 1e-4 <= abs(f) <= 1e7 else "other"


def _add_range(ranges, s, e):
    if ranges and ranges[-1][1] == s:
        ranges[-1][1] = e
    else:
        ranges.append([s, e])


def read_window(src, addr, size):
    """(bytes, valid ranges) of [addr, addr+size). Unreadable pages are zero. Ranges are
    relative to addr. None means every byte is valid."""
    data = src.read(addr, size) if addr >= 0 else None
    if data is not None and len(data) == size:
        return data, None
    buf, ranges, pos, end = bytearray(size), [], addr, addr + size
    while pos < end:
        nxt = min((pos // PAGE + 1) * PAGE, end)
        d = src.read(pos, nxt - pos) if pos >= 0 else None
        if d is not None and len(d) == nxt - pos:
            buf[pos - addr:nxt - addr] = d
            _add_range(ranges, pos - addr, nxt - addr)
        pos = nxt
    return bytes(buf), ranges


class Snapshot:
    """Full copy of all RW pieces in a temp folder (find step 0)."""
    def __init__(self, src, tmp):
        self.pieces, self.total = [], 0
        for n, (addr, size) in enumerate(src.chunks()):
            data = src.read(addr, size)
            if data is None or len(data) != size:
                continue
            path = os.path.join(tmp, "%d.bin" % n)
            with open(path, "wb") as f:
                f.write(data)
            self.pieces.append((addr, size, path))
            self.total += size
        self.pieces.sort()
        self.starts = [p[0] for p in self.pieces]

    def cut_many(self, addrs, size):
        """Windows from the snapshot, (bytes, ranges) like read_window. Works across pieces."""
        files, out = {}, []
        try:
            for addr in addrs:
                buf, ranges, end = bytearray(size), [], addr + size
                i = max(bisect.bisect_right(self.starts, addr) - 1, 0)
                while i < len(self.pieces) and self.pieces[i][0] < end:
                    p, n, path = self.pieces[i]
                    s, e = max(p, addr), min(p + n, end)
                    if s < e:
                        f = files.get(path) or files.setdefault(path, open(path, "rb"))
                        f.seek(s - p)
                        buf[s - addr:e - addr] = f.read(e - s)
                        _add_range(ranges, s - addr, e - addr)
                    i += 1
                out.append((bytes(buf), None if ranges == [[0, size]] else ranges))
        finally:
            for f in files.values():
                f.close()
        return out

    def close(self):
        for _, _, path in self.pieces:
            try:
                os.remove(path)
            except OSError:
                pass
        self.pieces, self.starts = [], []


# ---- dump files: magic, uint32 header length, JSON header, raw windows (count * win_size)
def dump_header(src, label, mode, anchor, win_start, win_size, mods=None, **extra):
    return dict(label=label, time=time.strftime("%Y-%m-%d %H:%M:%S"), pid=getattr(src, "pid", None),
                mode=mode, anchor=anchor, win_start=win_start, win_size=win_size,
                modules=mods if mods is not None else src.modules(),
                regions=[[int(a), int(b)] for a, b in src.regions()], **extra)


def make_dump(header, anchors, blobs, ranges):
    np = _np()
    w = header["win_size"]
    data = (np.frombuffer(b"".join(blobs), np.uint8).reshape(len(blobs), w).copy() if blobs
            else np.zeros((0, w), np.uint8))
    mask = np.ones(data.shape, bool)
    for i, rg in enumerate(ranges):
        if rg is not None:
            mask[i] = False
            for s, e in rg:
                mask[i, s:e] = True
    h = dict(header, count=len(blobs), anchors=[int(a) for a in anchors],
             valid=[None if rg is None else [[int(s), int(e)] for s, e in rg] for rg in ranges])
    return {"h": h, "anchors": h["anchors"], "data": data, "mask": mask}


def write_dump(dump, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, "%s_%s" % (dump["h"]["label"], time.strftime("%Y%m%d_%H%M%S")))
    path, n = base + ".dmp", 1
    while os.path.exists(path):
        path, n = "%s_%d.dmp" % (base, n), n + 1
    head = json.dumps(dump["h"]).encode("utf-8")
    with open(path, "wb") as f:
        f.write(DUMP_MAGIC + struct.pack("<I", len(head)) + head + dump["data"].tobytes())
    return path


def read_dump(path):
    with open(path, "rb") as f:
        blob = f.read()
    if not blob.startswith(DUMP_MAGIC):
        raise SystemExit("Not a probe dump: %s" % path)
    pos = len(DUMP_MAGIC) + 4
    n = struct.unpack_from("<I", blob, pos - 4)[0]
    h = json.loads(blob[pos:pos + n].decode("utf-8"))
    pos, w = pos + n, h["win_size"]
    blobs = [blob[pos + i * w:pos + (i + 1) * w] for i in range(h["count"])]
    return make_dump(h, h["anchors"], blobs, h["valid"])


def column(d, r, dt):
    """Values of type dt at offset r (relative to the anchor) and their valid mask."""
    np = _np()
    w, c, n = np.dtype(dt).itemsize, r - d["h"]["win_start"], d["data"].shape[0]
    if c < 0 or c + w > d["data"].shape[1]:
        return np.zeros(n, dt), np.zeros(n, bool)
    return (np.ascontiguousarray(d["data"][:, c:c + w]).view(dt).reshape(n),
            d["mask"][:, c:c + w].all(axis=1))


def dwords(d):
    np = _np()
    n, w = d["data"].shape
    w4 = w // 4 * 4
    return (np.ascontiguousarray(d["data"][:, :w4]).view("<u4").reshape(n, w4 // 4),
            d["mask"][:, :w4].reshape(n, w4 // 4, 4).all(axis=2))


# ---- find: the steps as methods, run_find adds the prompts
def pair_mask(a, s0, s1):
    """Addresses with a partner at exactly +-1832 whose step 1 value and rise are both close."""
    np = _np()
    out = np.zeros(len(a), bool)
    if not len(a):
        return out
    order = np.argsort(a)
    A, S1 = a[order], s1[order]
    R = S1 - s0[order]
    keep = np.zeros(len(a), bool)
    for d in (SOLDIER, -SOLDIER):
        j = np.minimum(np.searchsorted(A, A + d), len(A) - 1)
        keep |= (A[j] == A + d) & (np.abs(S1[j] - S1) <= FIND_PAIR) & (np.abs(R[j] - R) <= FIND_PAIR)
    out[order] = keep
    return out


def densest(vals, width):
    """Lower end of the value window of this width that holds the most values."""
    np = _np()
    v = np.sort(vals)
    cnt = np.searchsorted(v, v + width, side="right") - np.arange(len(v))
    return int(v[int(cnt.argmax())])


def find_filter(log):
    """The find filters on a log of the rising set: a, s0, s1 (step 1), s1b/ok1b (re-read 2 s
    later), s2/ok2 (step 2), s3/ok3 (stable re-read). Uses the re-reads the log holds.
    Returns (stages [(name, count)], kept indices, info with 'vals' and 'cluster')."""
    np = _np()
    a, s0, s1 = log["a"], log["s0"], log["s1"]
    inrange = lambda v: (v >= 0) & (v <= FAT_MAX)
    stages, info = [("rising", len(a))], {}
    stages.append(("stride", int((np.isin(a + SOLDIER, a) | np.isin(a - SOLDIER, a)).sum())))
    keep = pair_mask(a, s0, s1)
    stages.append(("pair", int(keep.sum())))
    prev = s1
    if "s1b" in log:
        keep &= log["ok1b"] & (log["s1b"] == s1)
        stages.append(("settle", int(keep.sum())))
        if keep.sum() > FIND_CLUSTER_MIN:
            lo = densest(s1[keep], FIND_CLUSTER)
            keep &= (s1 >= lo) & (s1 <= lo + FIND_CLUSTER)
            info["cluster"] = (lo, lo + FIND_CLUSTER)
            stages.append(("cluster", int(keep.sum())))
        else:
            info["cluster"] = "skipped"
    if "s2" in log:
        v = log["s2"]
        fall = prev - v
        keep &= log["ok2"] & inrange(v) & (fall >= FIND_FALL[0]) & (fall <= FIND_FALL[1])
        stages.append(("fell", int(keep.sum())))
        prev = v
    if "s3" in log:
        v = log["s3"]
        keep &= log["ok3"] & inrange(v) & (v == prev)
        stages.append(("stable", int(keep.sum())))
        prev = v
    idx = np.nonzero(keep)[0]
    info["vals"] = prev[idx]
    return stages, idx, info


def stage_lines(stages, info, start=0):
    out = []
    for name, n in stages[start:]:
        out.append("  %-8s %d candidates" % (name, n))
        if name == "cluster":
            out[-1] += " (values %d..%d)" % info["cluster"]
        if name == "settle" and info.get("cluster") == "skipped":
            out.append("  cluster  skipped (%d <= %d)" % (n, FIND_CLUSTER_MIN))
    return out


def find_summary(addrs, vals):
    np = _np()
    if not len(addrs):
        return ["No candidate left."]
    a, v = np.asarray(addrs, np.int64), np.asarray(vals, np.int64)
    nb = int((np.isin(a + SOLDIER, a) | np.isin(a - SOLDIER, a)).sum())
    return ["Found %d candidates. Fatigue mean %.0f (%s), min %d, median %.0f, max %d."
            % (len(a), v.mean(), level_name(v.mean()), v.min(), np.median(v), v.max()),
            "With a %d byte neighbour inside the final set: %d of %d." % (SOLDIER, nb, len(a))]


def load_findlog(path):
    np = _np()
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


class FindSession:
    """The find steps as methods; run_find adds the prompts. wait(s) is called before the two
    paused re-reads (time.sleep in the game, a world tick in the selftest)."""
    def __init__(self, src, tmp, say=print, wait=None, log_path=None):
        os.makedirs(tmp, exist_ok=True)
        self.src, self.tmp, self.say, self.log_path = src, tmp, say, log_path
        self.wait = wait or (lambda s: time.sleep(s))
        self.snap = self.addrs = self.vals = None
        self.fresh, self.run, self.counts, self.log = {}, {}, [], {}
        self.mods = src.modules()

    def _apply(self):
        stages, idx, info = find_filter(self.log)
        for line in stage_lines(stages, info, len(self.counts)):
            self.say(line)
        self.counts, self.addrs, self.vals = stages, self.log["a"][idx], info["vals"]
        if self.log_path:
            os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
            _np().savez(self.log_path, **self.log)

    def _reread(self, key):
        """Re-read every rising address (not only the survivors) into the log."""
        np = _np()
        vals, ok = [], []
        for a in self.log["a"]:
            d = self.src.read(int(a), 4)
            ok.append(d is not None and len(d) == 4)
            vals.append(struct.unpack("<i", d)[0] if ok[-1] else 0)
        self.log["s" + key], self.log["ok" + key] = np.array(vals, np.int64), np.array(ok, bool)

    def step0(self):
        self.snap = Snapshot(self.src, self.tmp)
        self.say("  snapshot: %d pieces, %.0f MB" % (len(self.snap.pieces), self.snap.total / 1e6))

    def step1(self):
        np = _np()
        aa, ww, vv = [np.zeros(0, np.int64)], [np.zeros(0, np.int64)], [np.zeros(0, np.int64)]
        for addr, size, path in self.snap.pieces:
            data = self.src.read(addr, size)
            if data is None or len(data) != size:
                continue
            old, new = np.fromfile(path, "<i4"), np.frombuffer(data, "<i4", size // 4)
            keep = ((old >= FIND_S0[0]) & (old <= FIND_S0[1]) & (new >= FIND_S1[0]) & (new <= FIND_S1[1])
                    & (new.astype(np.int64) - old >= FIND_RISE))
            idx = np.nonzero(keep)[0]
            aa.append(addr + 4 * idx.astype(np.int64))
            ww.append(old[idx].astype(np.int64))
            vv.append(new[idx].astype(np.int64))
        self.log = {"a": np.concatenate(aa), "s0": np.concatenate(ww), "s1": np.concatenate(vv)}
        self.wait(FIND_WAIT)                       # still paused: churning values show up now
        self._reread("1b")
        self._apply()
        if len(self.addrs) > FIND_MAX:
            raise SystemExit("Too many candidates (%d). Let the unit run longer." % len(self.addrs))
        keys = [int(x) for x in self.addrs]
        self.fresh = dict(zip(keys, self.snap.cut_many([k - SOLDIER for k in keys], 2 * SOLDIER + 4)))
        self.run = {k: read_window(self.src, k - SOLDIER, 2 * SOLDIER + 4) for k in keys}
        self.snap.close()                          # S0 is not needed any more

    def step2(self):
        self._reread("2")
        self._apply()

    def stable(self):
        self.wait(FIND_WAIT)
        self._reread("3")
        self._apply()

    def dumps(self, name):
        keys = [int(a) for a in self.addrs]
        out = []
        for tag, wins in (("fresh", self.fresh), ("run", self.run)):
            h = dump_header(self.src, "%s_%s" % (name, tag), "find", "fatigue", -SOLDIER, 2 * SOLDIER + 4,
                            mods=self.mods)
            out.append(make_dump(h, keys, [wins[k][0] for k in keys], [wins[k][1] for k in keys]))
        return out

    def close(self):
        if self.snap:
            self.snap.close()
        shutil.rmtree(self.tmp, ignore_errors=True)


# ---- sweep
def sweep_objects(src, value, vt_off):
    """Object starts (hit - vt_off) of every aligned dword equal to value in the RW chunks."""
    np = _np()
    hits = set()
    for addr, n in src.chunks():
        data = src.read(addr, n)
        if data is None or len(data) != n:
            continue
        idx = np.nonzero(np.frombuffer(data, "<u4", n // 4) == np.uint32(value))[0]
        hits.update(int(addr + 4 * int(i) - vt_off) for i in idx)
    return sorted(hits)


def do_sweep(src, vt_rva, vt_off, size, label, **extra):
    mods = src.modules()
    m = mod_find(mods, DLL)
    if not m:
        raise SystemExit("%s not found in the game process." % DLL)
    value = (m["base"] + vt_rva) & 0xFFFFFFFF
    t = time.time()
    starts = sweep_objects(src, value, vt_off)
    wins = [read_window(src, s, size) for s in starts]
    secs = time.time() - t
    h = dump_header(src, label, "sweep", "object start", 0, size, mods=mods, vt_rva=vt_rva, vt_off=vt_off,
                    vt_value=value, size=size, **extra)
    return make_dump(h, starts, [w[0] for w in wins], [w[1] for w in wins]), secs


def unit_table(d, fat_off, unit_off, pos_off=None):
    """[unit ptr, objects, mean fatigue, level, (x, z)] per unit pointer, biggest first."""
    np = _np()
    u, uok = column(d, unit_off, "<u4")
    f, fok = column(d, fat_off, "<i4")
    if pos_off is not None:
        x, xok = column(d, pos_off, "<f4")
        z, zok = column(d, pos_off + 8, "<f4")
    rows = []
    for ptr in np.unique(u[uok]):
        sel = uok & (u == ptr)
        fs = f[sel & fok].astype(np.int64)
        mean = float(fs.mean()) if len(fs) else float("nan")
        row = [int(ptr), int(sel.sum()), mean, level_name(mean) if len(fs) else "?"]
        if pos_off is not None:
            ps = sel & xok & zok
            row += [float(x[ps].mean()), float(z[ps].mean())] if ps.any() else [float("nan")] * 2
        rows.append(row)
    rows.sort(key=lambda r: -r[1])
    return rows


# ---- analyze
def analyze_dumps(d1, d2=None):
    """Report lines and a result dict for one dump or two dumps of the same objects."""
    np = _np()
    out, res = [], {}
    say = out.append
    h = d1["h"]
    mods, rmap, ws = h["modules"], RegionMap(h["regions"]), h["win_start"]
    sweep = h["mode"] == "sweep"
    fat_rel = h.get("fat_off") if sweep else 0
    objsz = h.get("size") or SOLDIER
    for k, d in enumerate([d1, d2] if d2 else [d1], 1):
        say("dump %d: %s, mode %s, anchor = %s, %d entries, window %+d..%+d"
            % (k, d["h"]["label"], d["h"]["mode"], d["h"]["anchor"], d["h"]["count"],
               d["h"]["win_start"], d["h"]["win_start"] + d["h"]["win_size"]))
    dll = mod_find(mods, DLL)
    say("module: " + (module_lines(dll)[0] if dll else "%s not in the dump header" % DLL))
    D, V = dwords(d1)
    n, ncol = D.shape
    if n == 0:
        say("empty dump")
        return out, res
    roff = [ws + 4 * c for c in range(ncol)]
    floor = max(MIN_VALID, VALID_FRAC * n)

    say("\n== Fatigue")
    for k, d in enumerate([d1, d2] if d2 else [d1], 1):
        fr = d["h"].get("fat_off") if d["h"]["mode"] == "sweep" else 0
        v, ok = column(d, fr, "<i4") if fr is not None else (None, None)
        v = v[ok].astype(np.int64) if fr is not None else []
        if len(v):
            say("  dump %d: n=%d min=%d mean=%.0f median=%.0f max=%d level=%s" % (
                k, len(v), v.min(), v.mean(), np.median(v), v.max(), level_name(v.mean())))
        else:
            say("  dump %d: fatigue offset unknown or no valid value" % k)

    consts, zeros, groups = [], 0, []
    for c in range(ncol):
        ok = V[:, c]
        nv = int(ok.sum())
        if nv < floor:
            continue
        vals, cnt = np.unique(D[ok, c], return_counts=True)
        k = int(cnt.argmax())
        if cnt[k] >= CONST_FRAC * nv:
            if vals[k] == 0:
                zeros += 1
            else:
                consts.append((roff[c], int(vals[k])))
            continue
        big = cnt >= 5
        if (2 <= big.sum() <= 30 and cnt[big].sum() >= CONST_FRAC * nv
                and all(rmap.has(int(x)) for x in vals[big])):
            groups.append((roff[c], [int(x) for x in vals[big]]))

    say("\n== Object start")
    lo, hi = (0, h["win_size"] - 4) if sweep else (-SOLDIER, 0)
    vts = [(r, v) for r, v in consts if lo <= r <= hi and is_vtable_ptr(v, mods)]
    vt_rel, vt_val = vts[0] if vts else (None, None)
    obj_rel = 0 if sweep else vt_rel
    rva = vt_val - dll["base"] if vt_val is not None and dll else None
    res.update(vt_rel=vt_rel, vt_rva=rva, obj_rel=obj_rel, fat_rel=fat_rel)

    def off(r):
        f = "fat%+d" % (r - fat_rel) if fat_rel is not None else "fat ?"
        return "%s obj%s" % (f, sx(r - obj_rel) if obj_rel is not None else " ?")

    if vt_rel is None:
        say("  no constant pointer into %s .rdata at offsets %+d..%+d" % (DLL, lo, hi))
    elif sweep:
        say("  object start = anchor, vtable at obj%s, vtable RVA = 0x%x%s" % (
            sx(vt_rel), rva, "" if fat_rel is None else ", fatigue offset = %d (0x%x)" % (fat_rel, fat_rel)))
    else:
        say("  object start = fatigue - %d, fatigue offset = %d (0x%x), vtable RVA = 0x%x"
            % (-vt_rel, -vt_rel, -vt_rel, rva))
        say("  (assumes the vtable is the first field. A sweep with --vt-off checks that.)")
    if vt_rel is not None:
        hit, cols = np.zeros(n, bool), [(r - ws) // 4 for r in (vt_rel + SOLDIER, vt_rel - SOLDIER)]
        for c in [c for c in cols if 0 <= c < ncol]:
            hit |= V[:, c] & (D[:, c] == vt_val)
        if any(0 <= c < ncol for c in cols):
            res["stride_pct"] = 100.0 * hit.mean()
            say("  stride check: same vtable value at +-%d for %.0f%% of entries" % (SOLDIER, res["stride_pct"]))
        else:
            say("  stride check: not possible, the window holds no neighbour")

    say("\n== Constant offsets (equal in >= 95%% of entries): %d, plus %d constant zero offsets"
        % (len(consts), zeros))
    for r, v in consts:
        say("  %-22s 0x%08x  %s" % (off(r), v, classify(v, mods, rmap)))

    say("\n== Unit pointer candidates (constant heap pointers inside the object)")
    rel = (lambda r: r - obj_rel) if obj_rel is not None else (lambda r: r)
    heap = [(r, v) for r, v in consts if rmap.has(v) and not where(v, mods)
            and (obj_rel is None or 0 <= r - obj_rel < objsz)]
    res["unit_cands"] = [rel(r) for r, _ in heap]
    for r, v in heap:
        say("  %-22s 0x%08x" % (off(r), v))
    if not heap:
        say("  none")

    say("\n== Groups (2..30 heap pointer values, each >= 5 times)")
    fv, fok = column(d1, fat_rel, "<i4") if fat_rel is not None else (None, None)
    res["groups"] = []
    for r, vals in groups:
        col, cok = column(d1, r, "<u4")
        parts, sizes = [], []
        for x in vals:
            sel = cok & (col == x)
            sizes.append(int(sel.sum()))
            fs = fv[sel & fok] if fv is not None else []
            parts.append("0x%08x n=%d%s" % (x, sizes[-1], " fat %.0f %s" % (
                fs.mean(), level_name(fs.mean())) if len(fs) else ""))
        res["groups"].append((rel(r), sorted(sizes, reverse=True)))
        say("  %s: %d groups, sizes %s" % (off(r), len(vals), " ".join(map(str, sorted(sizes, reverse=True)))))
        for p in parts[:30]:
            say("      " + p)
    if not groups:
        say("  none")

    # positions: floats at r, r+4, r+8 look like x, height, z
    F = D.view("<f4")
    with np.errstate(invalid="ignore", over="ignore"):
        fin = np.isfinite(F)
        a = np.abs(np.where(fin, F, np.inf))
    G, Y = V & fin & (a <= 2500), V & fin & (a <= 1000)
    pos = []
    if ncol >= 3:
        T = G[:, :-2] & Y[:, 1:-1] & G[:, 2:]
        Vt = (V[:, :-2] & V[:, 1:-1] & V[:, 2:]).sum(0)
        for c in np.nonzero((Vt >= floor) & (T.sum(0) >= POS_FRAC * np.maximum(Vt, 1)))[0]:
            g = T[:, c]
            if F[g, c].std() > 0.5 and F[g, c + 2].std() > 0.5:
                pos.append(int(c))
    pairs = None
    if d2 is not None:
        if (d2["h"]["win_start"], d2["h"]["win_size"]) != (ws, h["win_size"]):
            say("\ndump 2 has another window. Two-dump checks skipped.")
        else:
            i2map = {x: i for i, x in enumerate(d2["anchors"])}
            i1 = np.array([i for i, x in enumerate(d1["anchors"]) if x in i2map], int)
            i2 = np.array([i2map[d1["anchors"][i]] for i in i1], int)
            D2, V2 = dwords(d2)
            pairs = (i1, i2, D2, V2, D2.view("<f4"))
            say("\nmatched entries (same anchor in both dumps): %d" % len(i1))
    ranked = []
    for c in pos:
        info = {}
        key = (0, c)
        if pairs:
            i1, i2, D2, V2, F2 = pairs
            with np.errstate(invalid="ignore"):
                ok = (G[i1, c] & Y[i1, c + 1] & G[i1, c + 2] & V2[i2, c:c + 3].all(1)
                      & np.isfinite(F2[i2, c:c + 3]).all(1))
            p1, p2 = F[i1[ok], c:c + 3].astype(float), F2[i2[ok], c:c + 3].astype(float)
            dd = p2 - p1
            key = (2, 0)
            if len(dd) >= MIN_VALID:
                dxz = np.hypot(dd[:, 0], dd[:, 2])
                mvec = math.hypot(dd[:, 0].mean(), dd[:, 2].mean())
                ratio = math.sqrt(dd[:, 0].var() + dd[:, 2].var()) / mvec if mvec > 0 else float("inf")
                same = dxz.mean() > 5 and ratio < 0.5 and abs(dd[:, 1].mean()) < max(1.0, 0.25 * dxz.mean())
                moved = float((dxz > 2).mean())
                key = (0, ratio) if same else (1, -moved)
                info = dict(same=same, ratio=ratio, moved=moved, d=dd.mean(0), c1=p1.mean(0), c2=p2.mean(0))
        ranked.append((key, c, info))
    ranked.sort(key=lambda t: t[0])
    res["pos"] = [roff[c] for _, c, _ in ranked]
    say("\n== Position candidates (x, height, z): %d" % len(ranked))
    for key, c, info in ranked[:5 if pairs else 10]:
        g = G[:, c]
        line = "  %-22s mean %.1f %.1f %.1f  std x %.1f z %.1f" % (
            off(roff[c]), F[g, c].mean(), F[g, c + 1].mean(), F[g, c + 2].mean(), F[g, c].std(), F[g, c + 2].std())
        if info:
            line += ("\n      same vector %s (spread/mean %.2f), moved %.0f%%, mean move %.1f %.1f %.1f,"
                     " centroid x/z %.1f/%.1f -> %.1f/%.1f" % (
                         "yes" if info["same"] else "no", info["ratio"], 100 * info["moved"], info["d"][0],
                         info["d"][1], info["d"][2], info["c1"][0], info["c1"][2], info["c2"][0], info["c2"][2]))
        say(line)

    if pairs:
        i1, i2, D2, V2, F2 = pairs
        m = len(i1)
        mfloor = max(MIN_VALID, VALID_FRAC * m)
        ok = V[i1] & V2[i2]
        ch = (D[i1] != D2[i2]) & ok
        nok, nch = ok.sum(0), ch.sum(0)
        cols = np.nonzero((nok >= mfloor) & (nch >= 0.9 * np.maximum(nok, 1)))[0]
        res["changed"] = [roff[c] for c in cols]
        say("\n== Changed offsets (>= 90%% of matched entries changed): %d" % len(cols))
        for c in cols[:80]:
            o = ok[:, c]
            a1, a2 = D[i1[o], c], D2[i2[o], c]
            f1, f2 = a1.view("<f4").astype(float), a2.view("<f4").astype(float)
            with np.errstate(invalid="ignore", over="ignore"):
                fl = lambda f: np.isfinite(f) & ((f == 0) | ((np.abs(f) >= 1e-4) & (np.abs(f) <= 1e7)))
                isf = (fl(f1) & fl(f2)).mean() >= 0.9
            dv = (f2 - f1) if isf else a2.view("<i4").astype(np.int64) - a1.view("<i4").astype(np.int64)
            if isf:
                dv = dv[np.isfinite(dv)]
            say("  %-22s %s delta min %.6g mean %.6g max %.6g" % (
                off(roff[c]), "float" if isf else "int  ", dv.min(), dv.mean(), dv.max()))

        say("\n== Alive marker")
        res["alive"], res["dead"] = [], None
        if not ranked:
            say("  no position candidate, cannot split moving and frozen objects")
        else:
            c = ranked[0][1]
            with np.errstate(invalid="ignore"):
                okp = (V[i1, c:c + 3].all(1) & V2[i2, c:c + 3].all(1)
                       & np.isfinite(F[i1, c:c + 3]).all(1) & np.isfinite(F2[i2, c:c + 3]).all(1))
                dxz = np.hypot(F2[i2, c] - F[i1, c], F2[i2, c + 2] - F[i1, c + 2])
            mov, frz = okp & (dxz > 2), okp & ~(dxz > 2)
            res["dead"] = int(frz.sum())
            say("  position offset %s: %d moving, %d frozen" % (off(roff[c]), mov.sum(), frz.sum()))
            if not mov.any() or not frz.any():
                say("  one set is empty. Use two sweeps with casualties in between, and move the living"
                    " units between the sweeps. Dead men stay in place.")
            else:
                cands = []
                B1, B2 = d1["data"][i1], d2["data"][i2]
                M1, M2 = d1["mask"][i1], d2["mask"][i2]
                for width, A1, A2, O1, O2, step in ((4, D[i1], D2[i2], V[i1], V2[i2], 4), (1, B1, B2, M1, M2, 1)):
                    for k in range(A2.shape[1]):
                        okm, okf = O2[:, k] & mov, O2[:, k] & frz
                        if okm.sum() < 0.9 * mov.sum() or okf.sum() < 0.9 * frz.sum():
                            continue
                        vm, vf = A2[okm, k], A2[okf, k]
                        lm, hm, lf, hf = int(vm.min()), int(vm.max()), int(vf.min()), int(vf.max())
                        if not (hm < lf or hf < lm):
                            continue
                        st = O1[:, k] & okm
                        stable = bool((A1[st, k] == A2[st, k]).all())
                        score = int(lm == hm) + int(lf == hf) + int(stable)
                        cands.append((-score, width == 1, ws + step * k, width, lm, hm, lf, hf))
                cands.sort()
                res["alive"] = [(t[2], t[3]) for t in cands]
                for t in cands[:8]:
                    say("  %-22s %s  moving %d..%d  frozen %d..%d  score %d" % (
                        off(t[2]), "dword" if t[3] == 4 else "byte ", t[4], t[5], t[6], t[7], -t[0]))
                if not cands:
                    say("  no offset separates moving and frozen objects")

    if d2 is not None:
        s2 = set(d2["anchors"])
        gone = [x for x in d1["anchors"] if x not in s2]
        if pairs and vt_rel is not None:
            i1, i2, D2, V2, _ = pairs
            c = (vt_rel - ws) // 4
            chg = V[i1, c] & V2[i2, c] & (D[i1, c] != D2[i2, c])
            gone += [d1["anchors"][i] for i in i1[chg]]
        res["vanished"] = sorted(gone)
        say("\n== Vanished vtable (freed or reused between the dumps): %d" % len(gone))
        for x in res["vanished"][:20]:
            say("  0x%08x" % x)
    return out, res


# ---- run wrappers (prompts and printing only)
def open_game(args, need64=True):
    if os.name != "nt":
        raise SystemExit("This mode needs Windows.")
    pid = int(_arg(args, "--pid", "0"), 0) or find_pid()
    if not pid:
        raise SystemExit("Rome2.exe not running. Start the game first.")
    if need64 and struct.calcsize("P") != 8:
        raise SystemExit("This mode needs 64-bit Python.")
    return Game(pid)


def run_modules(args):
    g = open_game(args, need64=False)
    mods = g.modules()
    print("Rome2.exe pid %d, %d modules in the 32-bit list. Memory is only read." % (g.pid, len(mods)))
    for want in (DLL, "Rome2.exe"):
        m = mod_find(mods, want)
        print("\n".join(module_lines(m)) if m else "%s: not found" % want)


FIND_HELP = """
find: ONE own unit runs, every other unit stands still, enemy far away.
The game must be paused at every step. Ctrl+C stops and removes the temp files."""


def run_find(args):
    g = open_game(args)
    _np()
    name = _arg(args, "--label", "unit")
    need = sum(s for _, s in g.chunks())
    tmp = tempfile.mkdtemp(prefix="twai_fatfind_")
    free = shutil.disk_usage(tmp).free
    if free < need * 1.05 + 200e6:
        shutil.rmtree(tmp, ignore_errors=True)
        raise SystemExit("Not enough free disk space in %s: need about %.1f GB, free %.1f GB."
                         % (tmp, need / 1e9, free / 1e9))
    print("Rome2.exe pid %d. Memory is only read. RW memory %.2f GB, temp %s" % (g.pid, need / 1e9, tmp))
    print(FIND_HELP)
    log = os.path.join(DUMP_DIR, "%s_findlog_%s.npz" % (name, time.strftime("%Y%m%d_%H%M%S")))
    fs = FindSession(g, tmp, log_path=log)
    try:
        input("\nStep 0: unit fresh, game paused. Press Enter for the snapshot.")
        fs.step0()
        input("\nStep 1: Unpause, let the unit RUN about 60 s, pause, press Enter.")
        print("  stay paused, re-reading after %.0f s" % FIND_WAIT)
        fs.step1()
        print("  find log: %s" % log)
        if input("\nStep 2: Unpause, let the unit STAND about 10 s, pause, press Enter"
                 " (s + Enter skips this step). ").strip().lower() != "s":
            fs.step2()
        print("  stay paused, re-reading after %.0f s" % FIND_WAIT)
        fs.stable()
        print("\n" + "\n".join(find_summary(fs.addrs, fs.vals)))
        if not len(fs.addrs):
            print("Try again with a longer run. Offline check:  refilter %s" % os.path.basename(log))
            return
        paths = [write_dump(d, DUMP_DIR) for d in fs.dumps(name)]
        print("Dumps:\n  %s\n  %s" % tuple(paths))
        print("Next: python twai_fatigue_probe.py analyze %s %s"
              % (os.path.basename(paths[0]), os.path.basename(paths[1])))
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        fs.close()
        print("Temp snapshot removed.")


def _dump_path(p):
    if os.path.exists(p):
        return p
    for base in (DUMP_DIR, OUT_DIR):
        q = os.path.join(base, os.path.basename(p))
        if os.path.exists(q):
            return q
    raise SystemExit("Dump not found: %s" % p)


def run_refilter(args):
    """refilter <findlog.npz>: run the current find filters on a saved find log."""
    files = [a for a in args if a.lower().endswith(".npz")]
    if not files:
        raise SystemExit("Usage: python twai_fatigue_probe.py refilter <label_findlog_....npz>")
    path = _dump_path(files[0])
    log = load_findlog(path)
    stages, idx, info = find_filter(log)
    print("find log: %s (%s)" % (path, ", ".join(sorted(log))))
    print("\n".join(stage_lines(stages, info)))
    print("\n".join(find_summary(log["a"][idx], info["vals"])))
    for a, v in list(zip(log["a"][idx], info["vals"]))[:20]:
        print("  0x%08x  %d" % (a, v))


def run_analyze(args):
    paths = [_dump_path(a) for a in args if not a.startswith("--")][:2]
    if not paths:
        raise SystemExit("Usage: python twai_fatigue_probe.py analyze <dump> [<dump2>]")
    lines, _ = analyze_dumps(*[read_dump(p) for p in paths])
    lines = ["files: " + "  ".join(paths)] + lines
    os.makedirs(OUT_DIR, exist_ok=True)
    rep = os.path.join(OUT_DIR, "report_%s.txt" % time.strftime("%Y%m%d_%H%M%S"))
    with open(rep, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("\nreport: %s" % rep)


def print_unit_table(rows, pos):
    print("unit ptr     objects  mean fat  level       %s" % ("  centroid x / z" if pos else ""))
    for r in rows[:40]:
        print("0x%08x  %7d  %8.0f  %-10s %s" % (r[0], r[1], r[2], r[3],
                                                 " %8.1f / %.1f" % (r[4], r[5]) if pos else ""))
    if len(rows) > 40:
        print("... %d more groups" % (len(rows) - 40))


def run_sweep(args):
    if "--vt-rva" not in args:
        raise SystemExit("Usage: python twai_fatigue_probe.py sweep --vt-rva 0x.. --vt-off N [--size 1832]"
                         " [--fat-off F] [--unit-off U] [--pos-off P] [--label NAME]")
    num = lambda k, d=None: int(_arg(args, k), 0) if _arg(args, k) is not None else d
    vt_rva, vt_off, size = num("--vt-rva"), num("--vt-off", 0), num("--size", SOLDIER)
    fat, unit, pos = num("--fat-off"), num("--unit-off"), num("--pos-off")
    g = open_game(args)
    _np()
    print("Searching all RW memory for the vtable value. Memory is only read.")
    dump, secs = do_sweep(g, vt_rva, vt_off, size, _arg(args, "--label", "sweep"),
                          fat_off=fat, unit_off=unit, pos_off=pos)
    print("%d objects in %.1f s (vtable value 0x%08x)" % (dump["h"]["count"], secs, dump["h"]["vt_value"]))
    print("dump: %s" % write_dump(dump, DUMP_DIR))
    if fat is not None and unit is not None and dump["h"]["count"]:
        print_unit_table(unit_table(dump, fat, unit, pos), pos is not None)


def run_peek(args):
    """Read-only copy of memory around given addresses (for example unit objects) into one dump."""
    addrs = [int(a, 0) for a in (_arg(args, "--addr") or "").split(",") if a]
    if not addrs:
        raise SystemExit("Usage: python twai_fatigue_probe.py peek --addr 0x..,0x.. [--before 1024]"
                         " [--size 8192] [--label NAME]")
    before, size = int(_arg(args, "--before", "1024"), 0), int(_arg(args, "--size", "8192"), 0)
    g = open_game(args)
    _np()
    wins = [read_window(g, a - before, size) for a in addrs]
    h = dump_header(g, _arg(args, "--label", "peek"), "peek", "given address", -before, size)
    print("dump: %s" % write_dump(make_dump(h, addrs, [w[0] for w in wins], [w[1] for w in wins]), DUMP_DIR))


# ---- selftest: fake memory, no game needed
ST_FAT, ST_UNIT, ST_DECOY, ST_ALIVE, ST_POS, ST_VT2 = 0x2A0, 0x40, 0x48, 0x5D, 0x100, 0x30
ST_BASE, ST_VT, ST_VT2RVA, ST_TS = 0x10000000, 0x1450A10, 0x1452B30, 0x53A1C2F0
ST_REGIONS = [(0x02000000, 0x200000), (0x02400000, 0x180000), (0x90000000, 0x100000)]
ST_UREG = (0xA0000000, 0x10000)          # unit objects above 2 GB (uint32 pointers)
ST_NOISE = (0x05000000, 0x40000)         # dense rising noise and churn
ST_SECS = [[".text", 0x1000, 0x1400000, 0x60000020], [".rdata", 0x1401000, 0x500000, 0x40000040],
           [".data", 0x1901000, 0x200000, 0xC0000040]]


def fake_pe(ts, sections):
    h = bytearray(PAGE)
    h[0:2] = b"MZ"
    struct.pack_into("<I", h, 0x3C, 0x80)
    h[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", h, 0x84, 0x14C, len(sections), ts, 0, 0, 0xE0, 0x2102)
    pos = 0x80 + 24 + 0xE0
    for name, rva, vs, fl in sections:
        h[pos:pos + 8] = name.encode().ljust(8, b"\0")
        struct.pack_into("<IIIIIIHHI", h, pos + 8, vs, rva, vs, 0, 0, 0, 0, 0, fl)
        pos += 40
    return bytes(h)


class FakeMem:
    """Fake game memory with the Game interface. Addresses in self.volatile tick on every read."""
    def __init__(self, chunk=1 << 19):
        self.reg, self.img, self.mods, self.volatile, self.chunk = {}, {}, [], set(), chunk
        self.none_on_partial = False

    def add(self, start, data, image=False):
        (self.img if image else self.reg)[start] = bytearray(data)

    def regions(self):
        return sorted((s, len(b)) for s, b in self.reg.items())

    def chunks(self):
        return [(s + o, min(self.chunk, n - o)) for s, n in self.regions() for o in range(0, n, self.chunk)]

    def _at(self, addr):
        for d in (self.reg, self.img):
            for s, b in d.items():
                if s <= addr < s + len(b):
                    return s, b
        return None, None

    def read(self, addr, size):
        s, b = self._at(addr)
        if b is None:
            return None
        out = bytes(b[addr - s:addr - s + size])
        if len(out) < size and self.none_on_partial:
            return None
        for v in self.volatile:
            if addr <= v < addr + size:
                self.put(v, self.get(v) + 1)
        return out

    def get(self, a, fmt="<i"):
        s, b = self._at(a)
        return struct.unpack_from(fmt, b, a - s)[0]

    def put(self, a, v, fmt="<i"):
        s, b = self._at(a)
        struct.pack_into(fmt, b, a - s, v)

    def modules(self):
        return [module_info(self, name, base, size) for name, base, size in self.mods]


class FakeWorld:
    """Two units of soldier objects in scattered groups of 2 or 3, noise and decoys."""
    def __init__(self, np, seed, vt_off):
        self.np, self.rng, self.vt_off = np, np.random.default_rng(seed), vt_off
        rng, m = self.rng, FakeMem()
        self.m = m
        for s, n in ST_REGIONS + [ST_UREG]:
            m.add(s, rng.integers(0, 256, n, dtype=np.uint8).tobytes())
        m.add(ST_BASE, fake_pe(ST_TS, ST_SECS), image=True)
        m.add(0x400000, fake_pe(ST_TS + 1, ST_SECS[:1]), image=True)
        m.mods = [(DLL, ST_BASE, 0x1C00000), ("Rome2.exe", 0x400000, 0x200000)]
        self.units = {"A": 0xA0000100, "B": 0xA0000900}
        self.used, self.sold = [], []          # sold: [obj, unit, alive, freed]
        (r1, _), (r2, n2), (r3, _) = ST_REGIONS
        self.special = [r2 + n2 - 2 * SOLDIER, r3, r1 + m.chunk - 1000]   # region end, start, chunk edge
        centers = {"A": (100.0, 5.0, -200.0), "B": (-300.0, 8.0, 400.0)}
        for unit, count in (("A", 60), ("B", 40)):
            sizes = [2, 3, 2] if unit == "A" else []
            while sum(sizes) < count:
                left = count - sum(sizes)
                sizes.append(left if left in (2, 3) else 2 if left == 4 else int(rng.integers(2, 4)))
            for gi, k in enumerate(sizes):
                at = self.special[gi] if unit == "A" and gi < 3 else None
                a = self.place(k * SOLDIER, at)
                for j in range(k):
                    obj = a + j * SOLDIER
                    self.sold.append([obj, unit, True, False])
                    m.put(obj + vt_off, ST_BASE + ST_VT, "<I")
                    m.put(obj + ST_VT2, ST_BASE + ST_VT2RVA, "<I")
                    m.put(obj + ST_UNIT, self.units[unit], "<I")
                    m.put(obj + ST_DECOY, 0xA0001000, "<I")
                    m.put(obj + ST_ALIVE, 1, "<B")
                    cx, cy, cz = centers[unit]
                    for i, v in enumerate((cx + rng.uniform(-30, 30), cy + rng.uniform(-1, 1),
                                           cz + rng.uniform(-30, 30))):
                        m.put(obj + ST_POS + 4 * i, v, "<f")
                    m.put(obj + ST_FAT, int(rng.integers(0, 1000)))
        self.iso = [self.place(4 + 2 * 1840) + 1840 for _ in range(100)]
        self.pairs = {k: self.place(SOLDIER + 4 + 2 * 1840) + 1840 for k in ("band", "timer", "vol")}
        for a in self.iso:
            m.put(a, int(rng.integers(0, 5001)))
        self.pairs.update({k: self.place(SOLDIER + 4 + 2 * 1840) + 1840 for k in ("late", "neg", "big")})
        for k, v in (("band", 100), ("timer", 300), ("vol", 500), ("late", 400), ("neg", 200), ("big", 250)):
            m.put(self.pairs[k], v)
            m.put(self.pairs[k] + SOLDIER, v)
        m.volatile = {self.pairs["vol"], self.pairs["vol"] + SOLDIER}
        # dense noise region: spacing 12 gives no false +-1832 partners
        m.add(ST_NOISE[0], rng.integers(0, 256, ST_NOISE[1], dtype=np.uint8).tobytes())
        self.noise = []          # 1500 pairs, unrelated step 1 values around 40000
        for i in range(1500):
            x = ST_NOISE[0] + 12 * i
            s = [int(v) for v in rng.integers(0, 5001, 2)] + [int(v) for v in rng.integers(30000, 50001, 2)]
            self.noise.append([x] + s)
            m.put(x, s[0])
            m.put(x + SOLDIER, s[1])
        self.churn = []          # 300 pairs near the soldier values that change while paused
        for i in range(300):
            x, s0 = ST_NOISE[0] + 0x20000 + 12 * i, int(rng.integers(0, 3001))
            self.churn += [x, x + SOLDIER]
            m.put(x, s0)
            m.put(x + SOLDIER, s0)
        self.waits = 0

    def wait(self, secs):
        """A paused wait: churn noise changes at the first wait, the late pair at the second."""
        self.waits += 1
        if self.waits == 1:
            for a in self.churn:
                self.m.put(a, self.m.get(a) + int(self.rng.integers(1, 500)))
        elif self.waits == 2:
            for a in (self.pairs["late"], self.pairs["late"] + SOLDIER):
                self.m.put(a, self.m.get(a) + 50)

    def place(self, size, at=None):
        for _ in range(20000):
            if at is None:
                s0, n = ST_REGIONS[int(self.rng.integers(0, 3))]
                a = s0 + int(self.rng.integers(0, (n - size) // 8)) * 8
            else:
                a = at
            if all(a + size <= u or a >= v for u, v in self.used):
                self.used.append((a, a + size))
                return a
            if at is not None:
                break
        raise RuntimeError("fake world: no room")

    def act(self, unit, dfat, spread, vec=None):
        m, rng = self.m, self.rng
        for s in self.sold:
            if s[1] != unit or not s[2]:
                continue
            f = m.get(s[0] + ST_FAT) + dfat + int(rng.integers(-spread, spread + 1))
            m.put(s[0] + ST_FAT, max(0, min(FAT_MAX, f)))
            for i, dv in enumerate(vec or ()):
                a = s[0] + ST_POS + 4 * i
                m.put(a, m.get(a, "<f") + dv + float(rng.uniform(-0.3, 0.3)), "<f")

    def find_step1(self):
        self.act("A", 9000, 500, (60.0, 0.3, 40.0))
        for a in self.iso:
            self.m.put(a, self.m.get(a) + int(self.rng.integers(3000, 30000)))
        p = self.pairs
        for k, v1, v2 in (("band", 60000, 61000), ("timer", 9600, 9700), ("vol", 9500, 9400),
                          ("late", 9300, 9200), ("neg", 9000, 9100), ("big", 9800, 9900)):
            self.m.put(p[k], v1)
            self.m.put(p[k] + SOLDIER, v2)
        for x, _, _, s1x, s1p in self.noise:
            self.m.put(x, s1x)
            self.m.put(x + SOLDIER, s1p)
        for i in range(0, len(self.churn), 2):
            b = int(self.rng.integers(8500, 10501))
            self.m.put(self.churn[i], b)
            self.m.put(self.churn[i + 1], b + int(self.rng.integers(-300, 301)))

    def find_step2(self):
        self.act("A", -2500, 50)
        p = self.pairs
        for k, v1, v2 in (("timer", 11000, 11100), ("vol", 7000, 6900), ("late", 6800, 6700),
                          ("neg", -72565351, -400), ("big", 1000, 1100)):
            self.m.put(p[k], v1)
            self.m.put(p[k] + SOLDIER, v2)

    def kill(self, unit, count):
        alive = [s for s in self.sold if s[1] == unit and s[2]]
        for i in self.rng.choice(len(alive), count, replace=False):
            alive[int(i)][2] = False
            self.m.put(alive[int(i)][0] + ST_ALIVE, 0, "<B")


def _selftest(np, check, tmp):
    with open(os.path.abspath(__file__), encoding="utf-8") as f:
        text = f.read()
    bad = ["Write" + "ProcessMemory", "PROCESS_VM_" + "WRITE", "PROCESS_VM_" + "OPERATION"]
    check("no write API named in the source", not any(b in text for b in bad))
    check("OpenProcess asks only for query and read access",
          READ_ACCESS == 0x0410 and not READ_ACCESS & 0x28 and "OpenProcess(READ_ACCESS," in text)

    w = FakeWorld(np, 7, 0)
    m = w.m
    e = mod_find(m.modules(), DLL)
    check("PE header: date and sections", e and e["ts"] == ST_TS and e["sections"] == ST_SECS)

    r2s, r2n = ST_REGIONS[1]
    want = bytes(m.reg[r2s][r2n - 100:])
    b1, g1 = read_window(m, r2s + r2n - 100, 300)
    m.none_on_partial = True
    b2, g2 = read_window(m, r2s + r2n - 100, 300)
    m.none_on_partial = False
    b3, g3 = read_window(m, 0x50000000, 64)
    check("partial reads at region ends", g1 == g2 == [[0, 100]] and b1 == b2 == want + bytes(200)
          and g3 == [] and b3 == bytes(64))

    copy0 = {s: bytes(b) for s, b in m.reg.items()}
    logp = os.path.join(tmp, "logs", "st_findlog.npz")
    fs = FindSession(m, os.path.join(tmp, "find"), say=lambda *a: None, wait=w.wait, log_path=logp)
    try:
        fs.step0()
        w.find_step1()
        fs.step1()
        mid = [int(a) for a in fs.addrs]
        w.find_step2()
        fs.step2()
        fs.stable()
        fresh, run = fs.dumps("st")
    finally:
        fs.close()
    npass = sum(2 for _, s0x, s0p, s1x, s1p in w.noise
                if abs(s1x - s1p) <= FIND_PAIR and abs((s1x - s0x) - (s1p - s0p)) <= FIND_PAIR)
    pair = 60 + 12 + 600 + npass
    exp = [("rising", 3772), ("stride", 3672), ("pair", pair), ("settle", pair - 602), ("fell", 62),
           ("stable", 60)]
    check("find stages with dense noise and churn (no cluster step)", fs.counts == exp, (fs.counts, exp))
    want = sorted(s[0] + ST_FAT for s in w.sold if s[1] == "A")
    check("find returns exactly the running unit, no decoys", [int(a) for a in fs.addrs] == want)
    p = w.pairs
    bad = {p[k] + d for k in ("neg", "big") for d in (0, SOLDIER)}
    check("fell drops a negative value and a too big fall", bad <= set(mid) and not bad & set(want)
          and len(fs.vals) and int(fs.vals.min()) >= 0)
    lg = load_findlog(logp)
    st2, ix2, inf2 = find_filter(lg)
    check("find log round trip: refilter gives the same stages and soldiers",
          st2 == fs.counts and [int(a) for a in lg["a"][ix2]] == want
          and inf2["vals"].tolist() == fs.vals.tolist() and set(lg) >= {"s1b", "ok1b", "s2", "ok2", "s3"})
    summ = find_summary(fs.addrs, fs.vals)
    check("find summary: min/median/max and neighbour count", "min %d" % fs.vals.min() in summ[0]
          and "max %d" % fs.vals.max() in summ[0] and summ[1].endswith("60 of 60."), summ)

    rs = np.random.default_rng(3)                    # cluster step on a synthetic log
    sa = np.array([0x01000000 + g * 0x10000 + j * SOLDIER for g in range(50) for j in range(3)], np.int64)
    s0 = rs.integers(0, 201, 150)
    s1 = s0 + 9000 + rs.integers(-200, 201, 150)
    na = 0x40000000 + 12 * np.arange(1250, dtype=np.int64)
    n0 = rs.integers(0, 5001, 1250)
    n1 = rs.integers(3000, 92001, 1250)
    lg = {"a": np.concatenate([sa, na, na + SOLDIER]), "s0": np.concatenate([s0, n0, n0]),
          "s1": np.concatenate([s1, n1, n1 + rs.integers(0, 501, 1250)])}
    n = len(lg["a"])
    lg.update(s1b=lg["s1"].copy(), ok1b=np.ones(n, bool), ok2=np.ones(n, bool), ok3=np.ones(n, bool))
    lg["s2"] = lg["s1"] - np.where(np.arange(n) < 150, 2500, 0)
    lg["s3"] = lg["s2"].copy()
    stc, ixc, infc = find_filter(lg)
    lo, hi = infc.get("cluster") if isinstance(infc.get("cluster"), tuple) else (0, -1)
    check("cluster step: densest 8000 window holds the soldiers", any(nm == "cluster" for nm, _ in stc)
          and lo <= int(s1.min()) and int(s1.max()) <= hi and ixc.tolist() == list(range(150)), stc)

    W = 2 * SOLDIER + 4
    idx = {a: i for i, a in enumerate(fresh["anchors"])}
    a = w.special[2] + ST_FAT
    r1s = ST_REGIONS[0][0]
    i = idx.get(a)
    check("fresh window across a chunk edge equals step 0 memory",
          i is not None and fresh["h"]["valid"][i] is None
          and fresh["data"][i].tobytes() == copy0[r1s][a - SOLDIER - r1s:a - SOLDIER - r1s + W])
    a_end, a_start = w.special[0] + SOLDIER + ST_FAT, w.special[1] + ST_FAT
    cut = r2s + r2n - (a_end - SOLDIER)
    ok = True
    for d in (fresh, run):
        ie, i0 = idx.get(a_end), idx.get(a_start)
        ok &= (ie is not None and d["h"]["valid"][ie] == [[0, cut]] and not d["data"][ie, cut:].any()
               and i0 is not None and d["h"]["valid"][i0] == [[SOLDIER - ST_FAT, W]]
               and not d["data"][i0, :SOLDIER - ST_FAT].any())
    check("windows over a region end or start are cut and marked invalid", ok)

    p1, p2 = write_dump(fresh, os.path.join(tmp, "dumps")), write_dump(run, os.path.join(tmp, "dumps"))
    back = read_dump(p1)
    check("dump file round trip", back["h"] == fresh["h"] and np.array_equal(back["data"], fresh["data"])
          and np.array_equal(back["mask"], fresh["mask"]))

    _, r = analyze_dumps(back, read_dump(p2))
    check("analyze: object start = fatigue - 0x%x" % ST_FAT, r.get("vt_rel") == -ST_FAT, r.get("vt_rel"))
    check("analyze: vtable RVA", r.get("vt_rva") == ST_VT, r.get("vt_rva"))
    starts = set(s[0] for s in w.sold)
    exp = 100.0 * np.mean([s[0] + SOLDIER in starts for s in w.sold if s[1] == "A"])
    check("analyze: stride check share", abs(r.get("stride_pct", -1) - exp) < 1e-6, (r.get("stride_pct"), exp))
    check("analyze: unit pointer and decoy among constant heap pointers",
          sorted(r.get("unit_cands", [])) == [ST_UNIT, ST_DECOY], r.get("unit_cands"))
    check("analyze: position offset ranked first", r.get("pos", [None])[0] == ST_POS - ST_FAT, r.get("pos"))
    ch = set(r.get("changed", []))
    check("analyze: changed offsets hold fatigue, x and z",
          {0, ST_POS - ST_FAT, ST_POS + 8 - ST_FAT} <= ch, sorted(ch)[:10])

    w.kill("A", 5)
    w.kill("B", 3)
    d1, _ = do_sweep(m, ST_VT, 0, SOLDIER, "st_before", fat_off=ST_FAT, unit_off=ST_UNIT, pos_off=ST_POS)
    check("sweep finds every object", d1["anchors"] == sorted(starts), d1["h"]["count"])
    rows = unit_table(d1, ST_FAT, ST_UNIT, ST_POS)
    truth = []
    for u in ("A", "B"):
        fats = [m.get(s[0] + ST_FAT) for s in w.sold if s[1] == u]
        truth.append((w.units[u], len(fats), float(np.mean(fats))))
    check("sweep unit table matches", len(rows) == 2 and all(
        x[0] == t[0] and x[1] == t[1] and abs(x[2] - t[2]) < 0.01 for x, t in zip(rows, truth)), rows)
    _, r1 = analyze_dumps(d1)
    check("groups: two units of 60 and 40", r1.get("groups") == [(ST_UNIT, [60, 40])], r1.get("groups"))

    w.kill("A", 4)
    w.kill("B", 2)
    w.act("A", 3000, 300, (30.0, 0.1, -20.0))
    w.act("B", 3000, 300, (-25.0, 0.1, 35.0))
    dead = [s for s in w.sold if not s[2]]
    for s, v in zip(dead[:2], (0, 0x02012345)):     # one freed, one reused
        s[3] = True
        m.put(s[0], v, "<I")
    d2, _ = do_sweep(m, ST_VT, 0, SOLDIER, "st_after", fat_off=ST_FAT, unit_off=ST_UNIT, pos_off=ST_POS)
    _, r2 = analyze_dumps(d1, d2)
    check("alive marker: byte at obj+0x%x" % ST_ALIVE, (r2.get("alive") or [None])[0] == (ST_ALIVE, 1),
          (r2.get("alive") or [])[:3])
    ndead = sum(1 for s in w.sold if not s[2] and not s[3])
    check("alive marker: dead count", r2.get("dead") == ndead, (r2.get("dead"), ndead))
    check("vanished vtable objects reported", r2.get("vanished") == sorted(s[0] for s in w.sold if s[3]),
          r2.get("vanished"))

    v = FakeWorld(np, 11, 8)
    fs = FindSession(v.m, os.path.join(tmp, "find2"), say=lambda *a: None, wait=v.wait)
    try:
        fs.step0()
        v.find_step1()
        fs.step1()
        v.find_step2()
        fs.step2()
        fs.stable()
        fr, rn = fs.dumps("v")
    finally:
        fs.close()
    _, rv = analyze_dumps(fr, rn)
    check("vtable at obj+8: analyze sees it at fatigue - 0x%x" % (ST_FAT - 8), rv.get("vt_rel") == 8 - ST_FAT,
          rv.get("vt_rel"))
    dv, _ = do_sweep(v.m, ST_VT, 8, SOLDIER, "v_sweep", fat_off=ST_FAT)
    fv, fok = column(dv, ST_FAT, "<i4")
    check("sweep with --vt-off 8 gives the object starts and fatigue",
          dv["anchors"] == sorted(s[0] for s in v.sold) and fok.all()
          and fv.tolist() == [v.m.get(s + ST_FAT) for s in dv["anchors"]])
    _, rs = analyze_dumps(dv)
    check("analyze on that sweep dump: vtable at obj+0x8", rs.get("vt_rel") == 8, rs.get("vt_rel"))


def run_selftest(args):
    np = _np()
    t0, results = time.time(), []

    def check(name, ok, info=None):
        results.append(bool(ok))
        print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok or info is None else "  (%s)" % (info,)))

    tmp = tempfile.mkdtemp(prefix="twai_fatself_")
    try:
        _selftest(np, check, tmp)
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("selftest ran to the end (%s)" % e, False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    fails = results.count(False)
    print("time %.1f s" % (time.time() - t0))
    print("selftest: %d passed, %d failed" % (len(results) - fails, fails))
    return fails


MODES = {"pack": run_pack, "scan": run_scan, "watch": run_watch, "modules": run_modules, "find": run_find,
         "analyze": run_analyze, "sweep": run_sweep, "selftest": run_selftest, "refilter": run_refilter,
         "peek": run_peek}
MENU = ["pack", "scan", "modules", "find", "analyze", "sweep", "selftest", "refilter"]


def main(argv):
    mode, rest = (argv[0], argv[1:]) if argv else ("", [])
    if mode not in MODES:
        print("twai_fatigue_probe: 1 = build test packs (guessed flags), 2 = memory scan, 3 = modules,")
        print("  4 = find soldiers of one unit, 5 = analyze dumps, 6 = sweep by vtable, 7 = selftest,")
        print("  8 = refilter a find log")
        pick = input("choice> ").strip()
        mode = MENU[int(pick) - 1] if pick.isdigit() and 1 <= int(pick) <= len(MENU) else ""
        if mode in ("analyze", "sweep", "refilter"):
            rest = input("arguments (for example dump file names)> ").split()
    rc = MODES[mode](rest) if mode else 0
    if not argv:
        input("\nEnter to close.")
    return rc or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
