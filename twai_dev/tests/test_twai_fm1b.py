"""test_twai_fm1b.py - FM1b: fatigue reader from Rome2 memory (twai_fatmem.py). Offline with a fake memory:
fake Empire.Retail.dll PE header, soldier objects of several units scattered over fake regions, unit objects.
Start: python twai_dev\\tests\\test_twai_fm1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import re
import struct
import tempfile
import time

import twai_fatmem as FM

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- fake memory
BASE = 0x10000000
SVT, UVT = BASE + FM.SOLDIER_VT, BASE + FM.UNIT_VT
REGIONS = [(0x02000000, 0x40000), (0x02400000, 0x30000), (0x09000000, 0x20000)]
UREG = (0x30000000, 0x6000)
UA, UB, UC, UD, UE = 0x30000100, 0x30001100, 0x30002100, 0x30003000, 0x30004100


def fake_pe(ts):
    h = bytearray(FM.PAGE)
    h[0:2] = b"MZ"
    struct.pack_into("<I", h, 0x3C, 0x80)
    h[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HHI", h, 0x84, 0x14C, 0, ts)
    return bytes(h)


class FakeMem:
    def __init__(self, ts=FM.DLL_TS):
        self.reg, self.img, self.fail = {}, {BASE: bytearray(fake_pe(ts))}, False
        self.mods = [("Empire.Retail.dll", BASE, 0x2000000), ("Rome2.exe", 0x400000, 0x100000)]
        self.img[0x400000] = bytearray(FM.PAGE)

    def add(self, start, size):
        self.reg[start] = bytearray(size)

    def regions(self):
        return sorted((s, len(b)) for s, b in self.reg.items())

    def _at(self, addr):
        for d in (self.reg, self.img):
            for s, b in d.items():
                if s <= addr < s + len(b):
                    return s, b
        return None, None

    def read(self, addr, size):
        if self.fail:
            raise RuntimeError("fake read failure")
        s, b = self._at(addr)
        if b is None or addr - s + size > len(b):
            return None
        return bytes(b[addr - s:addr - s + size])

    def put(self, a, v, fmt="<I"):
        s, b = self._at(a)
        struct.pack_into(fmt, b, a - s, v)

    def modules(self):
        return [{"name": n, "base": b, "ts": FM.parse_pe(self, b)} for n, b, s in self.mods]


def soldier(mem, a, unit, fat, x, z, dead=None):
    mem.put(a, SVT)
    mem.put(a + FM.O_UNIT, unit)
    mem.put(a + FM.O_FAT, fat, "<i")
    mem.put(a + FM.O_POS, x, "<f")
    mem.put(a + FM.O_POS + 4, 1.5, "<f")
    mem.put(a + FM.O_POS + 8, z, "<f")
    mem.put(a + FM.O_LIVE, 0 if dead == "live0" else 77)
    mem.put(a + FM.O_DEADBYTE, 0x81 if dead == "bit" else 0x01, "<B")


def unit(mem, a, level, pts, vt=UVT):
    mem.put(a, vt)
    mem.put(a + FM.U_LEVEL, level, "<i")
    mem.put(a + FM.U_PTS, pts, "<i")


def world(ts=FM.DLL_TS, with_soldiers=True):
    mem = FakeMem(ts)
    for s, n in REGIONS:
        mem.add(s, n)
    mem.add(*UREG)
    unit(mem, UA, 1, 39495)
    unit(mem, UB, 2, 41000)
    unit(mem, UC, 1, 30000, vt=0x12345678)
    unit(mem, UD, 7, 30000)
    unit(mem, UE, 0, 1000)
    mem.addrs, cur = [], [s + 0x40 for s, _ in REGIONS]
    if not with_soldiers:
        return mem

    def place(*a, **k):
        i = len(mem.addrs) % len(REGIONS)
        soldier(mem, cur[i], *a, **k)
        mem.addrs.append(cur[i])
        cur[i] += FM.OBJ_SIZE + 0x48 * (1 + len(mem.addrs) % 3)
    for i in range(8):
        place(UA, 40000 + 10 * i, 5.0 + i, 200.0 - i)
    place(UA, 10000, 999.0, 999.0, dead="live0")
    place(UA, 10000, 999.0, 999.0, dead="bit")
    for i in range(8):
        place(UB, 42000, -50.0, 30.0)
    for i in range(4):
        place(UC, 30000, 0.0, 0.0)
        place(UD, 30000, 0.0, 0.0)
    for i in range(3):
        place(UE, 5000, 0.0, 0.0, dead="bit")
    mem.put(REGIONS[2][0] + 0x10002, SVT)            # unaligned decoy, must not be found
    return mem


class Env:
    def __init__(self, mem):
        self.t, self.m, self.lines = 1000000.0, None, []
        self.core = FM.FatMem(mem, lambda: self.t, lambda: self.m, self.lines.append, 5)

    def step(self, dt=5.0, battle=True):
        self.t += dt
        self.m = self.t - 0.5 if battle else self.t - 30.0
        return self.core.cycle()


def ptrs(doc):
    return {int(u["ptr"], 16) for u in doc["units"]}


def by_ptr(doc, p):
    return next((u for u in doc["units"] if int(u["ptr"], 16) == p), None)


# ---------------------------------------------------------------- checks
src = open(FM.__file__, encoding="utf-8").read()
bad = [w for w in ("WriteProcessMemory", "VM_WRITE", "VM_OPERATION", "VirtualProtect", "VirtualAlloc",
                   "CreateRemoteThread", "PROCESS_ALL_ACCESS") if w in src]
opens = [ln for ln in src.splitlines() if "OpenProcess(" in ln]
check("read only: no write API named, OpenProcess only with READ_ACCESS 0x0410",
      not bad and FM.READ_ACCESS == 0x0410 and opens and all("READ_ACCESS" in ln for ln in opens), (bad, opens))
check("module at most 400 lines", src.count("\n") <= 400, src.count("\n"))

e = Env(world(ts=0x5E000000))
d = e.step()
check("wrong dll: status wrong_dll, both dates in msg, no sweep, no units",
      d["status"] == "wrong_dll" and "0x5e000000" in d["msg"] and "0x69ce2041" in d["msg"]
      and e.core.sweeps == 0 and d["units"] == [] and d["sweep_time"] is None, d)

e = Env(world())
d = e.step(battle=False)
check("no battle (state file old): status no_battle, no sweep", d["status"] == "no_battle" and e.core.sweeps == 0
      and d["units"] == [], d)
d = e.step()
check("battle start: one sweep finds all 29 soldier objects, not the decoy",
      d["status"] == "ok" and e.core.sweeps == 1 and d["objects"] == 29
      and e.core.known == sorted(e.core.src.addrs) and any("0x69ce2041" in ln for ln in e.lines),
      (d["objects"], e.lines))
check("units: only A and B written", ptrs(d) == {UA, UB}, ptrs(d))
check("wrong unit vtable (C), invalid level 7 (D) and all dead (E) not written",
      not ({UC, UD, UE} & ptrs(d)), ptrs(d))
a = by_ptr(d, UA) or {}
check("A: objs 10, alive 8 (dead by +0x26c == 0 and by bit 0x80), pts and level from the unit object",
      a.get("objs") == 10 and a.get("alive") == 8 and a.get("pts") == 39495 and a.get("level") == 1, a)
check("A: mean_alive is the int mean over living", a.get("mean_alive") == 40035 and type(a.get("mean_alive")) is int, a)
check("A: x, z mean over living only", a.get("x") == 8.5 and a.get("z") == 196.5, a)
b = by_ptr(d, UB) or {}
check("B: alive 8, level 2, x -50.0, z 30.0", b.get("alive") == 8 and b.get("level") == 2
      and b.get("x") == -50.0 and b.get("z") == 30.0, b)
d = e.step()
check("second cycle within 60 s: no new sweep", e.core.sweeps == 1 and d["objects"] == 29, e.core.sweeps)
check("invalid level logged once only", sum("0x%x dropped" % UD in ln for ln in e.lines) == 1, e.lines)
d = e.step(56.0)
check("60 s after the sweep: sweep again", e.core.sweeps == 2 and d["status"] == "ok", e.core.sweeps)

mem = e.core.src
mem.put(mem.addrs[0], 0)
d = e.step()
check("one object lost (under 20 %): dropped, no sweep", e.core.sweeps == 2 and d["objects"] == 28, d["objects"])
for adr in mem.addrs[:12]:
    mem.put(adr, 0)
new = 0x09000000 + 0x18000
for i in range(4):
    soldier(mem, new + i * FM.OBJ_SIZE, UB, 42000, -50.0, 30.0)
d = e.step()
check("more than 20 % lost: immediate sweep finds the new objects", e.core.sweeps == 3 and d["objects"] == 21
      and (by_ptr(d, UB) or {}).get("objs") == 10, (e.core.sweeps, d["objects"]))
d = e.step(battle=False)
check("battle end: no_battle, known objects forgotten", d["status"] == "no_battle" and d["objects"] == 0
      and d["units"] == [], d)
d = e.step()
check("next battle start: sweep again", e.core.sweeps == 4 and d["status"] == "ok", e.core.sweeps)

e = Env(world(with_soldiers=False))
d1, d2 = e.step(), e.step()
check("empty sweep: ok without units, next cycle sweeps again", d1["status"] == "ok" and d1["units"] == []
      and d1["objects"] == 0 and e.core.sweeps == 2, (d1, e.core.sweeps))

TOP = {"ver": int, "time": float, "status": str, "msg": str, "dll_ts": str, "sweep_time": float, "sweep_s": float,
       "objects": int, "interval": int, "units": list}
UNIT = {"ptr": str, "objs": int, "alive": int, "x": float, "z": float, "pts": int, "level": int, "mean_alive": int}
tmp = tempfile.mkdtemp(prefix="fm1b_")
out = os.path.join(tmp, FM.OUT_NAME)
e = Env(world())
doc = e.step()
calls, real_replace = [], os.replace
os.replace = lambda s, t: (calls.append((s, t)), real_replace(s, t))
ok = FM.write_json(out, doc, 1234.5)
os.replace = real_replace
j = json.load(open(out, encoding="utf-8"))
check("json written atomically (.tmp then os.replace, no .tmp left)", ok and calls == [(out + ".tmp", out)]
      and not os.path.exists(out + ".tmp"), calls)
check("json top level: exact keys and types, ver 1, dll_ts 0x69ce2041", set(j) == set(TOP)
      and all(type(j[k]) is t for k, t in TOP.items()) and j["ver"] == 1 and j["dll_ts"] == "0x69ce2041"
      and j["time"] == 1234.5, {k: type(v).__name__ for k, v in j.items()})
# MOR2: the shipped morale layout adds "morale" and "rflag" to each unit (checked in test_twai_mor2.py); FORM1 "form"
check("json units: exact keys and types, ptr hex string", len(j["units"]) == 2 and all(
    set(u) - {"morale", "rflag", "form"} == set(UNIT) and all(type(u[k]) is t for k, t in UNIT.items()) and re.match(r"^0x[0-9a-f]+$", u["ptr"])
    for u in j["units"]), j["units"])

# main --once without the game: quick no_game
FM.find_pid = lambda exe="Rome2.exe": None
t0 = time.time()
rc = FM.main(["--once", "--dir", tmp])
j = json.load(open(out, encoding="utf-8"))
check("--once without game: status no_game quickly, units []", rc == 0 and j["status"] == "no_game"
      and j["units"] == [] and j["sweep_time"] is None and time.time() - t0 < 3, (rc, j))

# loop: read error does not crash, game end writes no_game and returns
e = Env(world())
e.m = e.t
e.core.src.fail = True
seq = [True, False]
rc = FM.loop(e.core, out, e.lines.append, lambda: seq.pop(0), sleep=lambda s: None)
j = json.load(open(out, encoding="utf-8"))
check("loop: read error logged, game end writes final no_game and exits", rc == 0 and j["status"] == "no_game"
      and any("error: cycle" in ln for ln in e.lines), (rc, j["status"], e.lines))

logp = os.path.join(tmp, "log.txt")
with open(logp, "w", encoding="utf-8") as f:
    f.writelines("line %d\n" % i for i in range(2500))
FM.Log(logp)("start")
lines = open(logp, encoding="utf-8").read().splitlines()
check("log truncated to the last 2000 lines at start", len(lines) == 2001 and lines[0] == "line 500", len(lines))

if fails:
    print("RESULT fm1b: %d FAILED: %s" % (len(fails), ", ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fm1b: OK (0 errors)")
