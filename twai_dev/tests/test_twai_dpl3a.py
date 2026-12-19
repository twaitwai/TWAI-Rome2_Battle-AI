"""test_twai_dpl3a.py - DPL3a: read-only deployables memory probe (twai_dev/tools/twai_dplmemprobe.py).
Synthetic memory with planted key strings (ASCII, UTF-16 across a chunk boundary), definition records, three
deployable objects (2 barricades, 1 stakes: vtable, kind pointer, position, hit points, army pointer), soldier objects
at the same place (must be filtered), a pointer list and noise. No live game. Start: python test_twai_dpl3a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import random
import re
import struct
import tempfile

import twai_dplmemprobe as P
import twai_fatmem as FMEM

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


P.CHUNK = 0x100000          # small chunks so a string crosses a chunk boundary
DLLB, H, HSIZE = 0x10000000, 0x20000000, 0x300000
VT_RVA = 0x1234560
PA, AA = H + 0x50000, H + 0x50100          # army pointers of the player and the AI


class FakeMem:
    def __init__(self, ts=FMEM.DLL_TS):
        self.ts, self.reads, self.region_calls = ts, 0, 0
        head = bytearray(FMEM.PAGE)
        head[0:2] = b"MZ"
        struct.pack_into("<I", head, 0x3C, 0x80)
        head[0x80:0x84] = b"PE\0\0"
        struct.pack_into("<I", head, 0x88, ts)
        struct.pack_into("<I", head, 0x80 + 24 + 56, 0x2000000)
        self.blocks = {DLLB: head, H: bytearray(HSIZE)}

    def regions(self):
        self.region_calls += 1
        return [(H, HSIZE)]

    def modules(self):
        return [{"name": "Empire.Retail.dll", "base": DLLB, "ts": self.ts}]

    def read(self, addr, n):
        self.reads += 1
        for b, d in self.blocks.items():
            if b <= addr and addr + n <= b + len(d):
                return bytes(d[addr - b:addr - b + n])
        return None

    def alive(self):
        return True

    def put(self, addr, fmt, *v):
        struct.pack_into(fmt, self.blocks[H], addr - H, *v)

    def put_bytes(self, addr, data):
        self.blocks[H][addr - H:addr - H + len(data)] = data


DECOY_RVA = 0x0ABCDE0
RECS = {"st": H + 0x2000, "ba": H + 0x2100, "ca": H + 0x2200}


def plant(m, cells=1, at=H + 0x10000):
    """The 3 placed items (2 barricades, 1 stakes); cells entities per item (multi-cell deployables)."""
    items = [("ba", (402.0, 10.0, 185.0), 4000), ("ba", (305.0, 10.0, 185.0), 4000), ("st", (398.0, 10.0, 190.0), 150)]
    objs = []
    for k, (x, y, z), hp in items:
        for c in range(cells):
            objs.append((at + 0x100 * len(objs), k, (x + 1.5 * c, y, z), hp))
    for base, k, pos, hp in objs:
        m.put(base, "<I", DLLB + VT_RVA)
        m.put(base + 0x8, "<I", RECS[k])
        m.put(base + 0x40, "<fff", *pos)
        m.put(base + 0x60, "<i", hp)
        m.put(base + 0x70, "<I", PA)
    for i, (base, _, _, _) in enumerate(objs):                  # the placed list
        m.put(at + 0x20000 + 4 * i, "<I", base)
    return objs


def world(ts=FMEM.DLL_TS, cells=1, decoy=False, items=True):
    m = FakeMem(ts)
    rnd = random.Random(7)
    m.put_bytes(H + 0x200000, bytes(rnd.getrandbits(8) for _ in range(0x10000)))   # noise
    s_st, s_ca = H + 0x1000, H + 0x1100
    s_ba = H + 0x100000 - 10                                    # UTF-16 key across the chunk boundary
    m.put_bytes(s_st, b"deployable_stakes\0")
    m.put_bytes(s_ca, b"deployable_caltrop\0")
    m.put_bytes(s_ba, "deployable_barricade".encode("utf-16-le") + b"\0\0")
    for k, s in (("st", s_st), ("ba", s_ba), ("ca", s_ca)):
        m.put(RECS[k] + 0x10, "<I", s)
    objs = plant(m, cells) if items else []
    if decoy:                                                   # 3 player-side hits with a vtable, nothing else
        for i, (x, z) in enumerate(((395.0, 205.0), (310.0, 205.0), (404.0, 212.0))):
            m.put(H + 0x40000 + 0x100 * i, "<I", DLLB + DECOY_RVA)
            m.put(H + 0x40000 + 0x100 * i + 0x40, "<fff", x, 2.0, z)
    for i in range(5):                                          # player soldiers right at the deployables
        a = H + 0x20000 + i * 0x800
        m.put(a, "<I", DLLB + FMEM.SOLDIER_VT)
        m.put(a + 0x4C, "<I", PA)
        m.put(a + 0x50, "<fff", 400.0 + i, 0.0, 188.0)
    for i in range(3):
        a = H + 0x24000 + i * 0x800
        m.put(a, "<I", DLLB + FMEM.SOLDIER_VT)
        m.put(a + 0x4C, "<I", AA)
        m.put(a + 0x50, "<fff", 400.0 + i, 0.0, 700.0)
    return m, objs


STATE = ("tick=5\nphase=deploy\n"
         "u=E1.1,cav,dei_general_cav,400.0,200.0,0,40,false,false,1,false,true,false,nil,nil,30,true,true,nil,-\n"
         "u=E1.2,inf,dei_hastati,300.0,200.0,0,120,false,false,1,false,true,false,nil,nil,30,true,false,nil,-\n"
         "u=A1.1,inf,dei_spearmen,400.0,700.0,0,120,false,false,1,false,true,false,nil,nil,30,true,false,nil,-\n"
         "end\n")
KINDS = {"deployable_barricade": 4000, "deployable_stakes": 150, "deployable_caltrop": 100}
PLACED = {"deployable_barricade": 2, "deployable_stakes": 1}


class Clock:
    def __init__(self, step=0.0):
        self.t, self.step, self.hook = 0.0, step, None

    def __call__(self):
        self.t += self.step
        return self.t

    def sleep(self, dt):
        self.t += dt
        if self.hook:
            self.hook(self.t)


quiet = lambda *a: None   # noqa: E731

# ---- 1 inputs
phase, units = P.parse_units(STATE)
check("state: phase and three units with side and general flag",
      phase == "deploy" and [u["id"] for u in units] == ["E1.1", "E1.2", "A1.1"] and units[0]["general"]
      and units[2]["side"] == "A", (phase, units))
check("placed spec: short and full keys", P.parse_placed("barricade=2, deployable_stakes=1,x=0,bad") == PLACED,
      P.parse_placed("barricade=2, deployable_stakes=1,x=0,bad"))

# ---- 2 one scan
mem, objs = world()
check("dll: SizeOfImage from the PE header", P.dll_info(mem) == {"base": DLLB, "size": 0x2000000,
                                                                  "ts": FMEM.DLL_TS, "size_guess": False},
      P.dll_info(mem))
anchors = P.Anchors(units, 60.0)
clk = Clock()
sc = P.scan(mem, "deploy", anchors, KINDS, clk, 100, 4, quiet)
keys = {(s["key"], s["enc"]) for s in sc["strings"]}
check("strings: ASCII key and a UTF-16 key across a chunk boundary found",
      ("deployable_stakes", "ascii") in keys and ("deployable_barricade", "utf16") in keys, keys)
check("pointer chain: a definition record per kind (R1)",
      {r["kind"] for r in sc["r1"]} >= {"deployable_stakes", "deployable_barricade", "deployable_caltrop"}, sc["r1"])
chain = P.def_chain(sc, PLACED)
check("def chain: instance counts fit what was placed (record key at +0x10)",
      chain and chain[0]["delta"] == 0x10 and chain[0]["fit"] == 1.0
      and chain[0]["counts"].get("deployable_barricade") == 2, chain[:2])
sold = [H + 0x20000 + i * 0x800 for i in range(5)] + [H + 0x24000 + i * 0x800 for i in range(3)]
check("soldier objects are found and their positions filtered out",
      sc["stats"]["soldiers"] == 8 and not any(P._inside(sold, h["addr"], FMEM.OBJ_SIZE) for h in sc["hits"])
      and sc["stats"].get("soldier_hits", 0) >= 8, sc["stats"])
P.finish_scan(mem, sc, anchors, PLACED, clk, 100, 4)
g = sc["groups"][0] if sc["groups"] else {}
check("top group: the planted vtable, position at +0x40, 3 members near player units",
      g.get("vt_rva") == VT_RVA and g.get("vt_off") == 0x40 and g.get("layout") == "xyz" and g.get("n") == 3
      and g.get("player_n") == 3, {k: g.get(k) for k in ("vt_rva", "vt_off", "layout", "n", "player_n", "score")})
check("kind field: pointer at position -0x38 in every member", (g.get("kind") or {}).get("rel") == -0x38
      and g["kind"]["share"] == 1.0, g.get("kind"))
check("health field: hit points of the kind at position +0x20", (g.get("hp") or {}).get("rel") == 0x20
      and g["hp"]["share"] == 1.0, g.get("hp"))
check("owner: soldier army pointers map to player and AI, player army pointer at position +0x30",
      sc["armies"].get(PA) == "E" and sc["armies"].get(AA) == "A" and (g.get("army") or {}).get("rel") == 0x30
      and g["army"]["values"] == ["E"], (sc["armies"], g.get("army")))
j = sc["joins"][0] if sc["joins"] else {}
check("join: position 0x38 after the kind pointer, 3 objects", j.get("pos_off") == 0x38 and j.get("n") == 3, j)
li = P.pointer_lists(mem, mem.regions(), clk, clk() + 100, sc["groups"], 4, {})
check("count angle: the pointer list of the 3 objects", li["lists"] and li["lists"][0]["n"] == 3
      and li["lists"][0]["addr"] == H + 0x30000, li)
f = P.fields_of(g, chain, li, None, PLACED)
check("field confidence: position, kind and owner high",
      f["position"]["conf"] == "high" and f["kind"]["conf"] == "high" and f["owner"]["conf"] == "high", f)

# ---- 3 watch: bounded, no regions() call, a falling hit point field
mem2, objs2 = world()
sc2 = P.finish_scan(mem2, P.scan(mem2, "battle", anchors, KINDS, Clock(), 100, 4, quiet), anchors, PLACED, Clock(),
                    100, 4)
clk2 = Clock()
clk2.hook = lambda t: mem2.put(objs2[0][0] + 0x60, "<i", 3500) if t >= 4 else None
rc = mem2.region_calls
w = P.watch(mem2, sc2["groups"], clk2, clk2.sleep, 20, 2, None, None, quiet)
check("watch: stops at its time limit (10 cycles of 2 s in 20 s) and never calls regions()",
      w["cycles"] == 10 and w["seconds"] == 20 and mem2.region_calls == rc, (w["cycles"], rc, mem2.region_calls))
fall = [r for r in w["fields"] if r["group"] == 0 and r["rel"] == 0x20]
check("watch: the hit point field falls, positions stay static", fall and fall[0]["falls"] == 1
      and w["static"].get(0) == 1.0, (w["fields"][:3], w["static"]))

# ---- 4 bounded scan time
mem3, _ = world()
big = Clock(step=1.0)
s3 = P.scan(mem3, "t", anchors, KINDS, big, 2, 4, quiet)
check("scan budget: the float pass stops at its deadline, the chain passes keep their own bounded budget",
      s3["stats"]["truncated"] == "time" and s3["stats"]["r1"] >= 3
      and s3["stats"]["seconds"] <= 2 + P.CHAIN_BUDGET_S + 5, s3["stats"])

# ---- 4b multi-cell items against a decoy; --before diff and the dump of every group
mm, _ = world(cells=2, decoy=True)
sm = P.finish_scan(mm, P.scan(mm, "deploy", anchors, KINDS, Clock(), 100, 4, quiet), anchors, PLACED, Clock(), 100, 4)
top = sm["groups"][0] if sm["groups"] else {}
dec = [x for x in sm["groups"] if x["vt_rva"] == DECOY_RVA]
check("multi-cell items (6 entities for 3 placed) rank above a 3-hit decoy with a vtable",
      top.get("vt_rva") == VT_RVA and top.get("n") == 6 and dec and dec[0]["score"] < top["score"]
      and sm["chain"][0]["fit"] == 1.0, ([(x["vt_rva"], x["n"], x["score"]) for x in sm["groups"]], sm["chain"][:1]))
tmp0 = tempfile.mkdtemp()
mb, _ = world(cells=2, decoy=True, items=False)
rb = P.run(mb, units, PLACED, KINDS, tmp0, clock=Clock(), sleep=Clock().sleep, state_fn=None, before=True,
           ask=lambda prompt: plant(mb, 2), watch_s=0, budget=100, log=quiet)
rows = [json.loads(x) for x in open(os.path.join(tmp0, "dpl3a_candidates.jsonl"), encoding="utf-8")]
grow = {(x["scan"], x["vt_rva"]) for x in rows if x["type"] == "group"}
d0 = rb["scans"][-1]
check("--before: the deploy scan diffs against the empty scan (6 new members), every group is in the dump",
      [x["label"] for x in rb["scans"]] == ["empty", "deploy"] and d0["groups"][0]["vt_rva"] == VT_RVA
      and d0["groups"][0]["new"] == 6 and d0["diff"].get(0) == 6 and ("deploy", DECOY_RVA) in grow
      and ("deploy", VT_RVA) in grow and ("empty", DECOY_RVA) in grow,
      ([(x["vt_rva"], x["new"], x["score"]) for x in d0["groups"]], sorted(grow)))

# ---- 5 full run with report files (deploy -> battle), dll date mismatch, no units
tmp = tempfile.mkdtemp()
mem4, objs4 = world()
seq = iter([("deploy", units)] + [("battle", units)] * 1000)
c4 = Clock()
c4.hook = lambda t: mem4.put(objs4[1][0] + 0x60, "<i", 3000) if t >= 6 else None
res = P.run(mem4, units, PLACED, KINDS, tmp, clock=c4, sleep=c4.sleep, state_fn=lambda: next(seq), watch_s=12,
            interval=2, budget=100, log=quiet)
files = sorted(os.listdir(tmp))
txt = open(os.path.join(tmp, "dpl3a_report.txt"), encoding="utf-8").read()
doc = json.load(open(os.path.join(tmp, "dpl3a_report.json"), encoding="utf-8"))
check("run: deploy and battle scans, four files, report with fields",
      [s["label"] for s in res["scans"]] == ["deploy", "battle"]
      and files == ["dpl3a_candidates.jsonl", "dpl3a_report.json", "dpl3a_report.txt", "dpl3a_watch.jsonl"]
      and "fields (best group" in txt and doc["fields"]["position"]["conf"] == "high", (files, txt[-600:]))
check("run: health confirmed by the fall in the watch", res["fields"]["health"]["conf"] == "high",
      res["fields"]["health"])
tmp2 = tempfile.mkdtemp()
mem5, _ = world(ts=0x12345678)
r5 = P.run(mem5, units, PLACED, KINDS, tmp2, clock=Clock(), sleep=Clock().sleep, state_fn=lambda: ("battle", units),
           watch_s=0, budget=100, log=quiet)
raw = [json.loads(x) for x in open(os.path.join(tmp2, "dpl3a_candidates.jsonl"), encoding="utf-8")]
check("wrong dll date: soldier filter off, noted, candidates still dumped",
      not r5["scans"][-1]["stats"]["soldier_filter"] and any("differs" in n for n in r5["notes"])
      and any(x["type"] == "window" for x in raw), r5["notes"])
tmp3 = tempfile.mkdtemp()
r6 = P.run(world()[0], [], PLACED, KINDS, tmp3, clock=Clock(), sleep=Clock().sleep, state_fn=None, watch_s=0,
           budget=100, log=quiet)
check("no units: position angle skipped, strings found, report written",
      r6["scans"][-1]["groups"] == [] and r6["scans"][-1]["stats"]["strings"] >= 3
      and os.path.isfile(os.path.join(tmp3, "dpl3a_report.txt")), r6["scans"][-1]["stats"])

# ---- 6 output folder and read-only use
root = tempfile.mkdtemp()
os.makedirs(os.path.join(root, "twai_dev", "sessions", "20261201_100000"))
check("output: 'newest' picks the newest session folder, default a new dpl3a_ folder",
      P.resolve_out("newest", root).endswith("20261201_100000")
      and os.path.basename(P.resolve_out(None, root)).startswith("dpl3a_"), P.resolve_out(None, root))
src = open(P.__file__, encoding="utf-8").read()
bad = re.findall(r"WriteProcessMemory|VirtualProtectEx|VirtualAllocEx|CreateRemoteThread|PROCESS_VM_WRITE|"
                 r"PROCESS_VM_OPERATION|PROCESS_ALL_ACCESS|0x1F0FFF|OpenProcess\(", src)
check("read-only: no write or open call in the tool, reader access is 0x0410", not bad
      and FMEM.READ_ACCESS == 0x0410 and "FMEM.Game(" in src, bad)

if fails:
    print("RESULT dpl3a: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT dpl3a: OK (0 errors)")
