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

# ---- 5b (fix 19.12.) game DLL not in the module list, kind chain first, deploy guard, filters
class HeaderOnly(FakeMem):
    """The module list holds only a main module above 4 GB; the game DLL image sits at its classic base."""
    def modules(self):
        return [{"name": "main.exe", "base": 0x7FF600000000, "size": 0x1000000, "ts": 1}]


mh, _ = world()
mh.__class__ = HeaderOnly
img = P.game_image(mh)
sh = P.scan(mh, "deploy", anchors, KINDS, Clock(), 100, P.resolve_ptr(0, img), quiet, img)
check("game DLL found by its PE header when not in the module list: pointer size auto 4, soldier filter on",
      img["source"] == "header" and img["base"] == DLLB and img["size"] == 0x2000000 and P.resolve_ptr(0, img) == 4
      and P.resolve_ptr(8, img) == 8 and sh["stats"]["soldier_filter"] and sh["stats"]["soldiers"] == 8,
      ({k: img[k] for k in ("source", "base", "size")}, sh["stats"]))

mv, _ = world()
mv.__class__ = HeaderOnly
del mv.blocks[DLLB]                                         # header page unreadable
mv.blocks[DLLB + FMEM.SOLDIER_VT] = bytearray(struct.pack("<II", DLLB + 0x1000, DLLB + 0x1010))
iv = P.game_image(mv)
sv = P.scan(mv, "deploy", anchors, KINDS, Clock(), 100, P.resolve_ptr(0, iv), quiet, iv)
check("header page unreadable: the soldier vtable at the classic base still gives the range, auto 4, filter on",
      iv["source"] == "vtable" and iv["base"] == DLLB and iv["size_guess"] and P.resolve_ptr(0, iv) == 4
      and sv["stats"]["soldier_filter"] and sv["stats"]["soldiers"] == 8, ({k: iv[k] for k in ("source", "base")},
                                                                         sv["stats"]))

mk, _ = world()
mk.put_bytes(H + 0x1200, b"deployable_stakes_piece01_destruct01_anim\0")
sk = P.scan(mk, "deploy", anchors, KINDS, Clock(), 100, 4, quiet)
check("only base kind keys are stored; model and animation names are only counted (no string cap in low memory)",
      {s["key"] for s in sk["strings"]} == set(KINDS)
      and sk["key_counts"].get("deployable_stakes_piece01_destruct01_anim/ascii") == 1, sk["key_counts"])

np_ = P._np()
a1 = P.Anchors([{"id": "E1.9", "side": "E", "x": 0.5, "z": 190.0, "general": False}], 60.0)
tiny = np_.frombuffer(struct.pack("<II", 0x117C25B4, 0x433E0000), "<f4")        # tag word, 190.0
real = np_.frombuffer(struct.pack("<ff", 2.0, 190.0), "<f4")
check("float filter: a pointer read as a tiny float is no position, a real one is",
      len(P._floats(np_, tiny, 0, 0, 8, a1, 1)[0]) == 0 and len(P._floats(np_, real, 0, 0, 8, a1, 1)[0]) == 1)

tmp5 = tempfile.mkdtemp()
mc, _ = world(cells=2, decoy=True, items=False)
rc5 = P.run(mc, units, PLACED, KINDS, tmp5, clock=Clock(), sleep=Clock().sleep, state_fn=None, before=True,
            ask=lambda prompt: plant(mc, 2), watch_s=0, budget=100, log=quiet)
dc = rc5["scans"][-1]
g0 = dc["groups"][0] if dc["groups"] else {}
check("kind chain first: new instances since the empty scan fit what was placed, their group ranks first",
      dc["chain"][0]["delta"] == 0x10 and dc["chain"][0]["new"] == {"deployable_barricade": 4, "deployable_stakes": 2}
      and dc["chain"][0]["fit"] == 1.0 and g0.get("chain") and g0.get("n") == 6 and g0.get("new") == 6
      and len(dc["inst_dump"]) == 6 and all(r["new"] and r["pos"][0] == 0x38 for r in dc["inst_dump"]),
      (dc["chain"][:1], {k: g0.get(k) for k in ("src", "n", "new", "score")}))

tmp6 = tempfile.mkdtemp()
mg, _ = world(items=False)
flag = {"placed": False}


def place_late(prompt):
    plant(mg)
    flag["placed"] = True


logs = []
rg = P.run(mg, units, PLACED, KINDS, tmp6, clock=Clock(), sleep=Clock().sleep,
           state_fn=lambda: ("battle" if flag["placed"] else "deploy", units), before=True, ask=place_late,
           watch_s=0, budget=100, log=logs.append)
check("deploy guard: battle already started at Enter -> announced, one honest 'deploy_late' scan, no silent skip",
      [s["label"] for s in rg["scans"]] == ["empty", "deploy_late"]
      and any("battle has started" in x for x in logs) and any("deploy_late" in n for n in rg["notes"])
      and all(s.get("wall") and s.get("units") for s in rg["scans"]), ([s["label"] for s in rg["scans"]], logs))


class Fake8:
    """Pointer size 8: heap above 4 GB, vtables in the main module, no game DLL, no soldier layout."""
    MAIN, H8 = 0x140000000, 0x200000000

    def __init__(self):
        self.blocks = {self.H8: bytearray(HSIZE)}

    def regions(self):
        return [(self.H8, HSIZE)]

    def modules(self):
        return [{"name": "game.exe", "base": self.MAIN, "size": 0x4000000, "ts": None}]

    def read(self, addr, n):
        b = self.H8
        d = self.blocks[b]
        return bytes(d[addr - b:addr - b + n]) if b <= addr and addr + n <= b + len(d) else None

    def alive(self):
        return True

    def put(self, addr, fmt, *v):
        struct.pack_into(fmt, self.blocks[self.H8], addr - self.H8, *v)


m8 = Fake8()
H8 = Fake8.H8
rec8 = {"st": H8 + 0x2000, "ba": H8 + 0x2100}
for k, s_, key in (("st", H8 + 0x1000, b"deployable_stakes\0"), ("ba", H8 + 0x1100, b"deployable_barricade\0")):
    m8.blocks[H8][s_ - H8:s_ - H8 + len(key)] = key
    m8.put(rec8[k] + 0x10, "<Q", s_)


def plant8(prompt=None):
    for i, (k, (x, y, z), hp) in enumerate([("ba", (402.0, 10.0, 185.0), 4000), ("ba", (305.0, 10.0, 185.0), 4000),
                                             ("st", (398.0, 10.0, 190.0), 150)]):
        b = H8 + 0x10000 + 0x100 * i
        m8.put(b, "<Q", Fake8.MAIN + VT_RVA)
        m8.put(b + 0x8, "<Q", rec8[k])
        m8.put(b + 0x40, "<fff", x, y, z)
        m8.put(b + 0x60, "<i", hp)


tmp8 = tempfile.mkdtemp()
r8 = P.run(m8, units, PLACED, KINDS, tmp8, clock=Clock(), sleep=Clock().sleep, state_fn=None, before=True,
           ask=plant8, watch_s=0, budget=100, wsize=0, log=quiet)
d8 = r8["scans"][-1]
g8 = d8["groups"][0] if d8["groups"] else {}
check("pointer size 8 (auto): main module as vtable range, chain group with vtable, position +0x40, 3 new members",
      r8["ptr"] == 8 and r8["dll"]["source"] == "main" and not d8["stats"]["soldier_filter"] and g8.get("chain")
      and g8.get("vt_rva") == VT_RVA and g8.get("vt_off") == 0x40 and g8.get("n") == 3 and g8.get("new") == 3
      and d8["chain"][0]["fit"] == 1.0, ({k: g8.get(k) for k in ("src", "vt_rva", "vt_off", "n", "new")},
                                          r8["ptr"], d8["chain"][:1]))
check("pointer size 8: kind pointer at -0x38 and hit points at +0x20 in every member, fields high",
      (g8.get("kind") or {}).get("rel") == -0x38 and (g8.get("hp") or {}).get("rel") == 0x20
      and g8["hp"]["share"] == 1.0 and r8["fields"]["kind"]["conf"] == "high"
      and r8["fields"]["position"]["conf"] == "high", (g8.get("kind"), g8.get("hp"), r8["fields"]))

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

# ---- 7 run 3 mode "items": the item class found in run 2 (vtables at +0x00, +0x0c, +0x20)
def items_world():
    m = FakeMem()
    keys = {"ba": (H + 0x3000, H + 0x3100), "st": (H + 0x3200, H + 0x3300)}   # (key string, definition record)
    for k, (s, rec) in keys.items():
        m.put_bytes(s, (b"deployable_barricade" if k == "ba" else b"deployable_stakes") + b"\0")
        m.put(rec + P.DEF_KEY, "<I", s)
    objs = []
    for i, (k, x, z, hp) in enumerate((("ba", 402.0, 185.0, 4000), ("ba", 305.0, 185.0, 4000),
                                       ("st", 398.0, 190.0, 150))):
        a = H + 0x60000 + 0x400 * i
        m.put(a, "<I", DLLB + P.ITEM_VT)
        m.put(a + 0x0C, "<I", DLLB + P.ITEM_VT2)
        m.put(a + 0x20, "<I", DLLB + P.ITEM_COMP)
        m.put(a + P.IT_DEF, "<I", keys[k][1])
        m.put(a + P.IT_MGR, "<I", PA)
        m.put(a + P.IT_ID, "<I", 3000 + i)
        m.put(a + P.IT_POS, "<fff", x, 10.0, z)
        m.put(a + P.IT_ROT, "<ff", 1.0, 0.0)
        m.put(a + P.IT_HP, "<i", hp)
        m.put(H + 0x68000 + 4 * i, "<I", a)                       # the container: an array of item pointers
        objs.append(a)
    d = H + 0x70000                                               # decoy: outer vtable only
    m.put(d, "<I", DLLB + P.ITEM_VT)
    m.put(d + P.IT_POS, "<fff", 400.0, 10.0, 186.0)
    for i in range(5):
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


mi, io = items_world()
ck = Clock()
out_i = tempfile.mkdtemp()
logs = []


def ride_in(t):
    if 4.0 <= t < 5.0:                                            # the stakes is hit: flags and hit points change
        mi.put(io[2] + P.IT_FLAGS, "<I", 0x101)
        mi.put(io[2] + P.IT_HP, "<i", 120)


ck.hook = ride_in
ri = P.run_items(mi, units, PLACED, out_i, clock=ck, sleep=ck.sleep, budget=60, watch_s=10, interval=1.0,
                 state_fn=lambda: ("battle", units), log=logs.append, wall=lambda: 0.0)
its = {it["addr"]: it for it in ri["items"]}
check("items: the 3 objects of the class are found by their three vtables, the decoy with one vtable is not",
      sorted(its) == io, [hex(a) for a in its])
check("items: kind from the definition record (+0x10 -> record +0x44 -> key), position at +0x38, hit points +0x84",
      ri["counts"] == PLACED and its[io[2]]["kind"] == "deployable_stakes" and (its[io[2]]["x"], its[io[2]]["z"])
      == (398.0, 190.0) and its[io[0]]["hp"] == 4000, (ri["counts"], its[io[2]]))
check("items: army map saved, the player army pointer at +0x08 is reported as an owner word of side E",
      ri["armies"].get(hex(PA)) == "E" and ri["armies"].get(hex(AA)) == "A"
      and all(it["owner"] == [[P.IT_MGR, "E"]] for it in ri["items"]), (ri["armies"], ri["items"][0]["owner"]))
check("items: the container (array of 3 item pointers) is found, each pointer has the 2 others next to it",
      sum(1 for r in ri["refs"] if r["near"] == 3) == 3, [(hex(r["ref"]), r["near"]) for r in ri["refs"]])
wl = [json.loads(x) for x in open(os.path.join(out_i, "dpl3a_items_watch.jsonl"), encoding="utf-8")]
check("items watch: the stakes change is logged once with clock, phase, nearest unit, hit points and flags",
      len(wl) == 1 and wl[0]["addr"] == io[2] and wl[0]["phase"] == "battle" and wl[0]["near"][0] == "E1.1"
      and sorted(c[0] for c in wl[0]["ch"]) == [P.IT_FLAGS, P.IT_HP]
      and any("hp 0x96 -> 0x78" in s for s in logs), (wl, logs[-3:]))
check("items: read_item never raises and rejects unreadable or foreign bytes; report files written",
      P.read_item(mi, 0x7FFF0000, DLLB) is None and P.read_item(mi, H + 0x70000, DLLB) is None
      and P.read_item(mi, io[0], DLLB, data=b"\x01\x02") is None
      and all(os.path.exists(os.path.join(out_i, f)) for f in ("dpl3a_items.json", "dpl3a_items.txt")), out_i)

if fails:
    print("RESULT dpl3a: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT dpl3a: OK (0 errors)")
