"""test_twai_dpl3b.py - DPL3b: deployables reader in the fatmem helper (twai_mod/code/twai_dplmem.py).
Synthetic memory: a game DLL header, item objects (three vtable words, definition record, key string, position, hit
points), decoys with a wrong vtable or key, a chunk boundary, a fake clock. No live game. Start: python test_twai_dpl3b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import struct
import tempfile
import time

import twai_dplmem as D
import twai_fatmem as FMEM

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


DLLB, H, HSIZE = 0x10000000, 0x20000000, 0x40000
KEYS = {"st": b"deployable_stakes", "ba": b"deployable_barricade", "bad": b"building_house"}
REC = {"st": H + 0x2000, "ba": H + 0x2100, "bad": H + 0x2200}
KEYSTR = {"st": H + 0x3000, "ba": H + 0x3100, "bad": H + 0x3200}


def header(ts, size=0x2000000):
    head = bytearray(D.PAGE)
    head[0:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x80)
    head[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<I", head, 0x88, ts)
    struct.pack_into("<I", head, 0x80 + 24 + 56, size)
    return head


class Mem:
    def __init__(self, ts=FMEM.DLL_TS, mods=True, hdr=True, dllb=DLLB, size=0x2000000):
        self.dllb, self.size, self.mods, self.reads, self.hook = dllb, size, mods, 0, None
        self.blocks = {H: bytearray(HSIZE)}
        if hdr:
            self.blocks[dllb] = header(ts, size)
        self.extra_regions = []
        self.fail = False
        for k, rec in REC.items():
            self.put(rec + 0x44, "<I", KEYSTR[k])
            self.put_bytes(KEYSTR[k], KEYS[k] + b"\0")

    def regions(self):
        return [(H, HSIZE)] + self.extra_regions

    def modules(self):
        return [{"name": "Empire.Retail.dll", "base": self.dllb, "size": self.size, "ts": None}] if self.mods else []

    def read(self, addr, n):
        self.reads += 1
        if self.fail:
            raise RuntimeError("boom")
        if self.hook:
            self.hook(addr)
        for b, d in self.blocks.items():
            if b <= addr and addr + n <= b + len(d):
                return bytes(d[addr - b:addr - b + n])
        return None

    def put(self, addr, fmt, *v):
        for b, d in self.blocks.items():
            if b <= addr < b + len(d):
                struct.pack_into(fmt, d, addr - b, *v)
                return
        raise KeyError(hex(addr))

    def put_bytes(self, addr, data):
        self.blocks[H][addr - H:addr - H + len(data)] = data


def put_item(m, addr, kind, ident, x, z, hp, flags=0x10000, c=1.0, s=0.0, vt3=None):
    m.put(addr, "<I", m.dllb + D.ITEM_VT)
    m.put(addr + 0x0C, "<I", m.dllb + D.ITEM_VT2)
    m.put(addr + 0x20, "<I", m.dllb + D.ITEM_COMP if vt3 is None else vt3)
    m.put(addr + 0x10, "<I", REC[kind])
    m.put(addr + 0x1C, "<I", ident)
    m.put(addr + 0x34, "<I", flags)
    m.put(addr + 0x38, "<fff", x, 12.0, z)
    m.put(addr + 0x5C, "<ff", c, s)
    m.put(addr + 0x84, "<i", hp)


A_ST, A_B1, A_B2 = H + 0x10000, H + 0x10200, H + 0x10400


def world(**kw):
    m = Mem(**kw)
    put_item(m, A_ST, "st", 3029, -74.1, 368.2, 150)
    put_item(m, A_B1, "ba", 3036, -89.6, 408.9, 4000, c=0.6, s=0.8)
    put_item(m, A_B2, "ba", 3037, -90.9, 407.6, 4000)
    return m


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Rig:
    """DplMem over a Mem with a fake clock, a mutable (active, phase) and an out file."""
    def __init__(self, m=None, chunk=0x10000, **kw):
        self.m, self.clock, self.state = m or world(), Clock(), [True, "battle"]
        self.dir = tempfile.mkdtemp(prefix="dpl3b_")
        self.path = os.path.join(self.dir, D.OUT_NAME)
        self.lines = []
        self.d = D.DplMem(self.m, self.clock, lambda: tuple(self.state), self.path, self.lines.append, chunk=chunk)

    def step(self, dt=1.0):
        self.clock.t += dt
        self.d.step()

    def doc(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)


def by_kind(doc):
    out = {}
    for it in doc["items"]:
        out.setdefault(it["kind"], []).append(it)
    return out


# ---- 1. image: module list, header fallback, nothing
img, img2 = D.find_image(world()), D.find_image(world(mods=False))
check("image from the module list, else from the PE header at 0x10000000 (date checked)",
      img and img["base"] == DLLB and img["ts"] == FMEM.DLL_TS and img["source"] == "module"
      and img2 and img2["base"] == D.CLASSIC_BASE and img2["ts"] == FMEM.DLL_TS and img2["source"] == "header", (img, img2))
rnd = Rig(world(mods=False, hdr=False))
rnd.step()
check("no DLL anywhere: no image, status no_dll, no scan; DLL name and date equal twai_fatmem's",
      D.find_image(world(mods=False, hdr=False)) is None and rnd.doc()["status"] == "no_dll" and rnd.d.scans == 0
      and D.DLL_TS == FMEM.DLL_TS and D.DLL == FMEM.DLL, rnd.doc())

# ---- 2. scan: items, kinds, fields
r = Rig()
r.step()
doc = r.doc()
bk = by_kind(doc)
check("scan finds 3 items (1 stakes, 2 barricades) and logs its duration with the prefix",
      len(doc["items"]) == 3 and len(bk["deployable_stakes"]) == 1 and len(bk["deployable_barricade"]) == 2
      and any(l.startswith("DPL3b: scan battle start: 3 items") and " s, " in l for l in r.lines), (doc["items"], r.lines))
st = bk["deployable_stakes"][0]
b1 = next(i for i in bk["deployable_barricade"] if i["id"] == 3036)
check("item fields: id, x, z, hp, flags, rotation cos/sin", st["id"] == 3029 and abs(st["x"] + 74.1) < 0.01
      and abs(st["z"] - 368.2) < 0.01 and st["hp"] == 150.0 and st["flags"] == 0x10000 and st["gone"] is False
      and abs(b1["cos"] - 0.6) < 1e-3 and abs(b1["sin"] - 0.8) < 1e-3 and b1["hp"] == 4000.0, (st, b1))
check("json format: keys, v 1, t, status ok, scan_s, item key set",
      list(doc) == ["v", "t", "status", "scan_s", "items"] and doc["v"] == 1 and doc["t"] == r.clock.t
      and doc["status"] == "ok" and isinstance(doc["scan_s"], float)
      and all(sorted(i) == sorted(["id", "kind", "x", "z", "cos", "sin", "hp", "flags", "gone"]) for i in doc["items"]), doc)

# ---- 3. rejects: wrong vtable word, wrong kind key, non-finite position
m = world()
put_item(m, H + 0x11000, "st", 1, 5.0, 5.0, 10, vt3=DLLB + 0x1234)            # third vtable word wrong
put_item(m, H + 0x11200, "bad", 2, 6.0, 6.0, 10)                              # key does not start with deployable_
put_item(m, H + 0x11400, "st", 3, float("nan"), 6.0, 10)                      # position not finite
m.put(H + 0x11600, "<I", DLLB + D.ITEM_VT)                                    # only the first vtable word
r = Rig(m)
r.step()
check("scan rejects wrong vtable, wrong key, NaN position, lone vtable word", len(r.doc()["items"]) == 3, r.doc()["items"])

# ---- 4. chunk boundary
m = world()
edge = H + 0x20000 - 8                                                        # item starts 8 bytes before the chunk end
put_item(m, edge, "ba", 3100, 1.5, 2.5, 4000)
r = Rig(m, chunk=0x10000)
r.step()
check("item across a chunk boundary is found once", sorted(i["id"] for i in r.doc()["items"]) == [3029, 3036, 3037, 3100],
      r.doc()["items"])

# ---- 5. DLL problems
r = Rig(world(ts=0x12345678))
r.step()
r.step()
r.step()
check("wrong DLL date: status off, no scan, one log line", r.doc()["status"] == "off" and r.doc()["items"] == []
      and sum(1 for l in r.lines if "off, game DLL date 0x12345678" in l) == 1 and r.d.scans == 0, r.lines)
r = Rig(Mem(dllb=0x7FF600000000))
r.step()
check("pointer size from the image (below 4 GB 4, else 8); other than 4: status off, one log line",
      D.pointer_size({"base": 0x10000000, "size": 0x2000000}) == 4 and r.doc()["status"] == "off" and r.d.scans == 0
      and sum(1 for l in r.lines if "pointer size 8" in l) == 1, r.lines)

# ---- 6. battle state, status scanning
r = Rig()
r.state[:] = [False, None]
r.step()
check("no battle: no scan, empty list, status ok", r.d.scans == 0 and r.doc()["items"] == [] and r.doc()["status"] == "ok")
r.state[:] = [True, "deploy"]
r.step()
check("first scan of a battle ran, status ok afterwards; scanning until it has finished",
      r.d.scans == 1 and r.doc()["status"] == "ok" and len(r.doc()["items"]) == 3 and D.DplMem.doc(
          type("X", (), {"status": "ok", "active": True, "first_scan": False, "scan_s": 0.0, "items": {}})(),
          5.0)["status"] == "scanning")
r.state[:] = [False, None]
r.step()
check("leaving the battle clears the items", r.doc()["items"] == [] and r.d.items == {})

# ---- 7. re-read every second, flags and hp
r = Rig()
r.step()
r.m.put(A_ST + 0x34, "<I", 0x10101)
r.m.put(A_ST + 0x84, "<i", 90)
r.step(1.0)
st = by_kind(r.doc())["deployable_stakes"][0]
n = r.m.reads
r.step(0.3)
check("re-read picks up flags and hit points; no second read within READ_EVERY",
      st["flags"] == 0x10101 and st["hp"] == 90.0 and r.m.reads == n, st)

# ---- 8. gone handling
r = Rig()
r.step()
r.m.put(A_B2, "<I", 0)
r.step(1.0)
b = {i["id"]: i for i in r.doc()["items"]}
check("vtable gone: item stays listed with gone true", b[3037]["gone"] is True and b[3036]["gone"] is False, b)
r.step(20.0)
kept = any(i["id"] == 3037 for i in r.doc()["items"])
r.step(15.0)
check("gone item still listed after 20 s, dropped after GONE_KEEP", kept
      and all(i["id"] != 3037 for i in r.doc()["items"]) and len(r.doc()["items"]) == 2, r.doc()["items"])

# ---- 9. re-sweep and end-of-deployment scan
r = Rig()
r.state[:] = [True, "deploy"]
r.step()
put_item(r.m, H + 0x12000, "st", 3200, 9.0, 9.0, 150)
r.step(30.0)
early = len(r.doc()["items"]) == 3 and r.d.scans == 1
r.step(31.0)
check("no re-sweep before 60 s; the re-sweep after 60 s finds the new item",
      early and len(r.doc()["items"]) == 4 and r.d.scans == 2)
r = Rig()
r.state[:] = [True, "deploy"]
r.step()
put_item(r.m, H + 0x12000, "st", 3200, 9.0, 9.0, 150)
r.state[:] = [True, "battle"]
r.step(2.0)
check("deployment end (deploy -> battle) triggers one extra scan", len(r.doc()["items"]) == 4 and r.d.scans == 2
      and any("deployment end" in l for l in r.lines), r.lines)

# ---- 10. ids
m = world()
put_item(m, H + 0x12000, "st", 3029, 9.0, 9.0, 150)                          # same id as another item
put_item(m, H + 0x12200, "st", 0, 8.0, 8.0, 150)                             # no id
r = Rig(m)
r.step()
ids = [i["id"] for i in r.doc()["items"]]
check("ids are unique: a repeated or empty id falls back to the address", len(ids) == 5 and len(set(ids)) == 5
      and H + 0x12000 in ids and H + 0x12200 in ids, ids)

# ---- 11. time budget: a cut scan resumes at its region
m = world()
m.blocks[H + 0x100000] = bytearray(0x10000)
m.extra_regions = [(H + 0x100000, 0x10000)]
put_item(m, H + 0x100000 + 0x100, "st", 3300, 3.0, 3.0, 150)
r = Rig(m)
r.d.resume = 0
old = D.SCAN_BUDGET_S
D.SCAN_BUDGET_S = 5.0
m.hook = lambda addr: setattr(r.clock, "t", r.clock.t + 100.0) if addr >= H + 0x30000 and addr < H + 0x40000 else None
r.step()
D.SCAN_BUDGET_S = old
check("budget cut: scan stops, logs it, resumes at the cut region, late item not yet seen",
      any("cut by the time budget" in l for l in r.lines) and r.d.resume == 1
      and all(i["id"] != 3300 for i in r.doc()["items"]) and len(r.doc()["items"]) == 3, (r.lines, r.d.resume))
m.hook = None
r.step(61.0)
check("second scan covers the rest, the late item appears, resume back to 0",
      any(i["id"] == 3300 for i in r.doc()["items"]) and r.d.resume == 0, r.doc()["items"])

# ---- 12. exception safety, write failure
r = Rig()
r.step()
r.m.fail = True
try:
    r.step(2.0)
    r.step(2.0)
    ok = True
except Exception as e:  # noqa
    ok = False
err = sum(1 for l in r.lines if l.startswith("DPL3b: error"))
r = Rig()
r.d.out_path = os.path.join(r.dir, "missing_dir", "x.json")
r.step()
check("step never raises when reads raise (one error line); unwritable output is logged, not raised",
      ok and err == 1 and r.d.scans == 1 and any("cannot write" in l for l in r.lines), (err, r.lines))

# ---- 13. switch off, attach, hook
class Core:
    def __init__(self, src):
        self.src, self.clock = src, time.time

    def battle(self, now):
        return True


tmp = tempfile.mkdtemp(prefix="dpl3b_game_")
with open(os.path.join(tmp, "twai_state.txt"), "w") as f:
    f.write("tick=1\nphase=battle\nend\n")
import twai_paths  # noqa: E402
twai_paths.exchange_dir = lambda: None
old_on = D.DPL3B_ON
D.DPL3B_ON = False
res = D.attach(Core(world()), tmp, lambda l: None)
D.DPL3B_ON = old_on
check("switch off: attach does nothing, no file", res is None and not os.path.exists(os.path.join(tmp, D.OUT_NAME)))
lines = []
res = D.attach(Core(world()), tmp, lines.append)
t_end = time.time() + 5
while res and time.time() < t_end and not (os.path.exists(os.path.join(tmp, D.OUT_NAME))
                                           and json.load(open(os.path.join(tmp, D.OUT_NAME))).get("items")):
    time.sleep(0.1)
if res:
    res.stop.set()
try:
    got = json.load(open(os.path.join(tmp, D.OUT_NAME)))
except Exception:  # noqa
    got = {}
check("attach starts the thread, the file gets the 3 items next to the game folder",
      res is not None and len(got.get("items", [])) == 3 and got.get("status") == "ok", got)
with open(os.path.join(_twaipath.MOD_CODE, "twai_fatmem.py"), encoding="utf-8") as f:
    src_text = f.read()
check("log lines carry the DPL3b: prefix; fatmem hook is one import name and one attach line; reader never writes memory",
      lines and all(l.startswith("DPL3b:") for l in lines) and src_text.count("DPL.attach(") == 1
      and src_text.count("twai_dplmem as DPL") == 1
      and "WriteProcessMemory" not in open(D.__file__, encoding="utf-8").read(), lines)

# ---- 14. exchange-folder setup (XDIR1): fatmem does not see the DLL in its module list, its loop keeps running
xd = tempfile.mkdtemp(prefix="dpl3b_xd_")                                     # the --dir folder the starter passes
state_file = os.path.join(xd, "twai_state.txt")
with open(state_file, "w") as f:
    f.write("tick=1\nphase=battle\nend\n")
fm_src = world(mods=False)                                                    # DLL only reachable by its header
core = FMEM.FatMem(fm_src, time.time, lambda: os.path.getmtime(state_file), lambda l: None, 1)
dpl = D.attach(core, xd, lambda l: None)
calls, fm_out = [0], os.path.join(xd, FMEM.OUT_NAME)


def alive():
    calls[0] += 1
    os.utime(state_file, None)                                                # the battle state file stays fresh
    return calls[0] <= 5


rc = FMEM.loop(core, fm_out, lambda l: None, alive, sleep=lambda dt: time.sleep(0.4))
dpl.stop.set()
fat, dep = json.load(open(fm_out)), json.load(open(os.path.join(xd, D.OUT_NAME)))
check("fatmem loop keeps running without its own DLL (no_game) while DPL3b runs; its output is in the --dir folder",
      rc == 0 and calls[0] == 6 and fat["status"] == "no_game" and fat["units"] == [] and dep["status"] == "ok"
      and len(dep["items"]) == 3 and not os.path.exists(os.path.join(tmp, "twai_fatigue_mem.json")), (rc, fat, dep))

# ---- 15. fix 19.12. (game test 20261219_163739): the scan finds the whole pool; only placed items are written
mp = world()
put_item(mp, H + 0x10600, "ba", 3035, 0.0, 0.0, 4000, flags=0x20000000)      # pool item: not placed, no position
put_item(mp, H + 0x10800, "st", 3022, 0.0, 0.0, 150, flags=0x10000)          # placed bit but (0, 0): never written
rp = Rig(mp)
rp.step()
ids = sorted(i["id"] for i in rp.doc()["items"])
check("unplaced pool items (no 0x10000 bit) and items at (0, 0) are not written, but stay watched",
      ids == [3029, 3036, 3037] and len(rp.d.items) == 5, (ids, len(rp.d.items)))
put_item(mp, H + 0x10600, "ba", 3035, -167.8, 383.1, 4000, flags=0x20010000)  # placed later in the deployment
rp.step(2.0)
it = [i for i in rp.doc()["items"] if i["id"] == 3035]
check("an item placed later in the deployment is written with its position",
      len(it) == 1 and abs(it[0]["x"] + 167.8) < 0.01 and abs(it[0]["z"] - 383.1) < 0.01, rp.doc()["items"])

print("RESULT %d: %s" % (len(fails), "OK" if not fails else "FAIL " + ", ".join(fails)))
raise SystemExit(len(fails))
