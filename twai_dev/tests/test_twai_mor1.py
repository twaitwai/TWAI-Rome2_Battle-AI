"""test_twai_mor1.py - MOR1: morale from game memory (twai_moralemem.py, the probe in twai_fatmem.py and the analysis
tool twai_dev/tools/twai_moraleprobe.py). Offline: a fake memory with unit objects whose morale field drops under fire
arrows and flank charges, recovers and sits near 0 while routing, next to decoys (men counter, stress value, timer,
positions, pointers, kills, ammo). Start: python twai_dev\\tests\\test_twai_mor1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import random
import shutil
import struct
import tempfile
import time

import twai_combatstate as CS
import twai_fatmem as FM
import twai_fatsync as FS
import twai_moralemem as MM
import twai_moraleprobe as MP
import twai_tactics as T

MM.MOR1_OFFSET = None   # MOR2 ships the offset 0x8f0; these MOR1 checks start from "no offset" (MOR2: test_twai_mor2.py)
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TMP = tempfile.mkdtemp(prefix="twai_mor1_")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def write_cfg(name, data):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps(data) + "\n")
    return p


OLD_CFG = os.environ.get("TWAI_CONFIG")
CFG_OFF, CFG_ON = write_cfg("cfg_off.json", {"game_dir": "x"}), write_cfg("cfg_on.json", {"mor1_probe": True})
os.environ["TWAI_CONFIG"] = CFG_OFF      # the real config.json is never read


# ---------------------------------------------------------------- fake memory and a simulated battle
class Mem:
    def __init__(self):
        self.reg = {}

    def add(self, start, size):
        self.reg[start] = bytearray(size)

    def regions(self):
        return sorted((s, len(b)) for s, b in self.reg.items())

    def _at(self, a):
        for s, b in self.reg.items():
            if s <= a < s + len(b):
                return s, b
        return None, None

    def read(self, a, n):
        s, b = self._at(a)
        return None if b is None or a - s + n > len(b) else bytes(b[a - s:a - s + n])

    def put(self, a, v, fmt="<I"):
        s, b = self._at(a)
        struct.pack_into(fmt, b, a - s, v)


O_MOR, O_FLAG, O_MEN, O_KILL, O_TIME, O_X, O_Z, O_PTR, O_AMMO, O_STRESS = (
    0x9A0, 0x9B4, 0x9C0, 0x9C4, 0x9D0, 0xA00, 0xA08, 0xA20, 0xA30, 0xA40)
UBASE = 0x30000000
PTRS = [UBASE + i * 0x2000 for i in range(4)]
UIDS, BASE = ["A1.2", "A1.3", "E1.1", "E1.2"], [62.0, 58.0, 65.0, 60.0]
FIRE, FLANK, ROUT = {0: (60, 70), 2: (150, 160)}, {1: (120, 135), 2: (190, 200)}, {2: (200, 260)}
LOWS = {(0, "fire"): 22.0, (2, "fire"): 40.0, (1, "flank"): 30.0, (2, "flank"): 15.0}
LAG = [3, 1, 4, 2]          # the bridge reads under fire only every 5 ticks: the truth flag comes late
T0 = time.mktime((2026, 11, 25, 20, 0, 0, 0, 0, -1))
LAYOUT = (FM.O_UNIT, FM.O_LIVE, FM.O_DEADBYTE)


def active(table, i, s):
    w = table.get(i)
    return bool(w and w[0] <= s < w[1])


def simulate(tag, morale_kind="f32", seconds=300):
    """Runs the battle, writes the probe file through MM.Probe and the truth file. Returns (probe, truth, mem)."""
    rnd = random.Random(7)
    mem = Mem()
    mem.add(UBASE, 0x10000)
    probe_path, truth_path = os.path.join(TMP, tag + "_probe.jsonl"), os.path.join(TMP, tag + "_truth.jsonl")
    core = type("Core", (), {})()
    core.src, core.dll_ts, core.probe = mem, FM.DLL_TS, MM.Probe(probe_path)
    mor, men, stress, pos = list(BASE), [150.0] * 4, [0.0] * 4, [[i * 40.0, 0.0] for i in range(4)]
    cap, kills, ammo = list(BASE), [0] * 4, [400] * 4
    sold = []                                       # (address, unit index)
    for i in range(4):
        for k in range(3):
            sold.append((0x50000000 + (i * 3 + k) * 0x800, i))
    truth = [json.dumps({"type": "start", "t": T0})]
    mem.values = {}
    for s in range(seconds):
        t = T0 + s
        for i in range(4):
            fire, flank, rout = active(FIRE, i, s), active(FLANK, i, s), active(ROUT, i, s)
            if rout:
                mor[i] = max(0.0, mor[i] - 30.0)
                men[i] -= 0.5
                stress[i] = max(0.0, stress[i] - 4.0)
            elif fire or flank:
                low = LOWS[(i, "fire" if fire else "flank")]
                mor[i] = max(low, mor[i] - 10.0)
                men[i] -= 3.0 if fire else 1.0
                cap[i] = BASE[i] - 10.0
                stress[i] = 40.0
            else:
                mor[i] = min(cap[i], mor[i] + 0.5)
                stress[i] = max(0.0, stress[i] - 4.0)
            if (i == 3 and s % 10 == 0) or flank:
                kills[i] += 1
            if i == 3 and (active(FIRE, 0, s) or active(FIRE, 2, s)):
                ammo[i] -= 4
            pos[i][0] += rnd.uniform(-0.5, 0.5)
            pos[i][1] += rnd.uniform(-0.5, 0.5)
            m = mor[i] + rnd.uniform(-0.1, 0.1) if not rout else rnd.uniform(0.0, 2.0)
            p = PTRS[i]
            mem.put(p, 0x11111111)
            mem.put(p + FM.U_LEVEL, min(5, s // 60), "<i")
            mem.put(p + FM.U_PTS, 100 * s, "<i")
            if morale_kind == "f32":
                mem.put(p + O_MOR, m, "<f")
            else:
                mem.put(p + O_MOR, int(round((100.0 - m) * 100)), "<i")   # stored as a loss, rises when bad
            mem.values[(i, s)] = m
            mem.put(p + O_FLAG, 3 if rout else 0)
            mem.put(p + O_MEN, int(men[i]), "<i")
            mem.put(p + O_KILL, kills[i], "<i")
            mem.put(p + O_TIME, float(s), "<f")
            mem.put(p + O_X, pos[i][0], "<f")
            mem.put(p + O_Z, pos[i][1], "<f")
            if s % 20 == 0:
                mem.put(p + O_PTR, 0x0A000000 + rnd.randrange(0, 0xFFFF) * 16)
            mem.put(p + O_AMMO, ammo[i], "<i")
            mem.put(p + O_STRESS, stress[i], "<f")
        known, objs = [], []
        for a, i in sold:
            d = bytearray(FM.OBJ_SIZE)
            struct.pack_into("<I", d, 0, 0x22222222)
            struct.pack_into("<fff", d, FM.O_POS, pos[i][0] + rnd.uniform(-1, 1), 1.0, pos[i][1])
            struct.pack_into("<I", d, FM.O_UNIT, PTRS[i])
            struct.pack_into("<i", d, FM.O_FAT, 100 * s)
            struct.pack_into("<I", d, FM.O_LIVE, 77)
            struct.pack_into("<f", d, 0x300, rnd.uniform(0, 360))          # an angle, noise
            known.append(a)
            objs.append(bytes(d))
        units = [{"ptr": "0x%x" % PTRS[i], "x": round(pos[i][0], 1), "z": round(pos[i][1], 1),
                  "alive": int(men[i]), "pts": 100 * s} for i in range(4)]
        core.known = known
        MM.helper_step(core, t, units, objs, LAYOUT)
        rows = []
        for i in range(4):
            fire, flank, rout = active(FIRE, i, s - LAG[i]), active(FLANK, i, s), active(ROUT, i, s)
            h1 = 100 if rout else min(99, int(10 + (150 - men[i]) / 3 + (30 if fire or flank else 0)))
            rec = {"id": UIDS[i], "side": UIDS[i][0], "ptr": "0x%x" % PTRS[i], "men": int(men[i]),
                   "rout": int(rout), "fire": int(fire), "h1": h1, "flank": int(flank), "est": None,
                   "x": round(pos[i][0], 1), "z": round(pos[i][1], 1), "kind": "inf"}
            rows.append([rec[c] for c in MM.TRUTH_COLS])
        truth.append(json.dumps({"t": t, "tick": s, "u": rows}))
    with open(truth_path, "w", encoding="utf-8") as f:
        f.write("\n".join(truth) + "\n")
    return probe_path, truth_path, mem


def lines(p):
    with open(p, encoding="utf-8") as f:
        return f.readlines()


# ---------------------------------------------------------------- switch, config and helper side
print("-- probe switch and helper side")
os.environ["TWAI_CONFIG"] = CFG_ON
on = MM.probe_wanted()
os.environ["TWAI_CONFIG"] = CFG_OFF
check("probe on only with config.json mor1_probe true", on and not MM.probe_wanted())

orig = '{"game_dir": "C:\\\\Games\\\\Total War Rome II"}\n'
cp = os.path.join(TMP, "config.json")
with open(cp, "w", encoding="utf-8") as f:
    f.write(orig)
MP.set_probe(True, cp)
mid = json.load(open(cp, encoding="utf-8"))
MP.set_probe(False, cp)
check("twai_moraleprobe on/off sets the key and restores the file exactly",
      mid.get("mor1_probe") is True and mid.get("game_dir") and open(cp, encoding="utf-8").read() == orig, mid)

edge = Mem()
edge.add(0x40000000, 0x2000)
segs = MM.read_segments(edge, 0x40001800, 0x1000)
check("a window over an unreadable page keeps the readable part",
      len(segs) == 1 and segs[0][0] == 0 and len(segs[0][1]) == 0x800, [(o, len(d)) for o, d in segs])

PROBE, TRUTH, MEM = simulate("main")
pl = lines(PROBE)
first, later = json.loads(pl[0]), [json.loads(x) for x in pl[5:9]]
check("probe file: battle start line, keyframes first, then small deltas",
      first.get("type") == "start" and "k" in json.loads(pl[1])["u"] and all("d" in r["u"] for r in later)
      and max(len(x) for x in pl[5:9]) < len(pl[1]) // 4, (first, [len(x) for x in pl[1:9]]))

logs = []
cap_probe = MM.Probe(os.path.join(TMP, "cap.jsonl"), logs.append, max_mb=0.01)
core = type("Core", (), {})()
core.src, core.known, core.probe, core.dll_ts = MEM, [], cap_probe, None
for s in range(10):
    MM.helper_step(core, T0 + s, [{"ptr": "0x%x" % p, "x": 0, "z": 0, "alive": 1, "pts": 0} for p in PTRS], [],
                   LAYOUT)
check("probe size limit stops writing and logs once",
      cap_probe.full and len([x for x in logs if "size limit" in x]) == 1
      and os.path.getsize(cap_probe.path) < 0.01 * 1048576 + 30000, (logs, os.path.getsize(cap_probe.path)))

# FatMem.cycle with the real hook line: a fake game with Empire.Retail.dll, soldier objects and one unit object
BASE_DLL, UPTR = 0x10000000, 0x30000100


class Game(Mem):
    def modules(self):
        return [{"name": "Empire.Retail.dll", "base": BASE_DLL, "ts": FM.DLL_TS}]


g = Game()
g.add(0x02000000, 0x20000)
g.add(0x30000000, 0x4000)
SVT = (BASE_DLL + FM.SOLDIER_VT) & 0xFFFFFFFF
g.put(UPTR, (BASE_DLL + FM.UNIT_VT) & 0xFFFFFFFF)
g.put(UPTR + FM.U_LEVEL, 1, "<i")
g.put(UPTR + FM.U_PTS, 20000, "<i")
g.put(UPTR + O_MOR, 47.5, "<f")
for k in range(5):
    a = 0x02000040 + k * 0x800
    g.put(a, SVT)
    g.put(a + FM.O_UNIT, UPTR)
    g.put(a + FM.O_FAT, 20000, "<i")
    g.put(a + FM.O_LIVE, 77)
    g.put(a + FM.O_POS, 10.0 + k, "<f")
    g.put(a + FM.O_POS + 8, 20.0, "<f")
clk = [1000.0]
fm = FM.FatMem(g, lambda: clk[0], lambda: clk[0] - 0.5, None, 5)
plain = fm.cycle()
MM.attach(fm, TMP, wanted=True)
clk[0] += 1
fm.cycle()
pf = [json.loads(x) for x in lines(os.path.join(TMP, MM.PROBE_NAME))]
check("FatMem.cycle: probe off writes no morale; probe on runs every 1 s and samples the unit",
      plain["status"] == "ok" and "morale" not in plain["units"][0] and fm.interval == 1
      and pf[0].get("type") == "start" and pf[1]["p"] == "0x%x" % UPTR and "s" in pf[1], (plain, pf[:2]))

SAVE = (MM.MOR1_SPACE, MM.MOR1_OFFSET, MM.MOR1_KIND, MM.MOR1_FULL, MM.MOR1_ZERO)
MM.MOR1_SPACE, MM.MOR1_OFFSET, MM.MOR1_KIND, MM.MOR1_FULL, MM.MOR1_ZERO = "u", O_MOR, "f32", 60.0, 0.0
clk[0] += 1
doc = FM.make_doc("ok", "x", 5, units=fm.cycle()["units"])
doc["time"] = clk[0]
fus, why, _ = FS.parse(json.dumps(doc), clk[0])
check("configured: the fatigue file carries the raw morale and FM1c still accepts it (ver 1)",
      doc["units"][0].get("morale") == 47.5 and why is None and len(fus) == 1, (doc, why))

# ---------------------------------------------------------------- analysis tool
print("-- analysis tool")
res = MP.analyze(lines(PROBE), lines(TRUTH), top=1000)
units, _ = MP.load_probe(lines(PROBE))
u0 = units[(1, "0x%x" % PTRS[0])]
m, ok = MP.dense(u0, "u", [O_MOR])
v = MP.as_float(m, ok, "f32")[:, 0]
check("probe round trip: keyframes and deltas give back the stored value",
      all(abs(v[s] - struct.unpack("<f", struct.pack("<f", MEM.values[(0, s)]))[0]) < 1e-6 for s in (0, 64, 100, 299)),
      [v[s] for s in (0, 64, 100)])
best = res["best"] or {}
check("analysis ranks u+0x9a0 f32 (falls) first with a strong verdict",
      (best.get("space"), best.get("off"), best.get("kind"), best.get("sign")) == ("u", O_MOR, "f32", 1)
      and res["verdict"].startswith("strong"), (res["ranking"][:3], res["verdict"]))


def score_of(off, sp="u"):
    return max([r["score"] for r in res["ranking"] if r["off"] == off and r["space"] == sp] or [0.0])


check("men counter decoy (falls under fire, never recovers) ranks far below",
      score_of(O_MEN) < best.get("score", 0) - 0.2, (score_of(O_MEN), best.get("score")))
check("stress decoy (jumps at hits and decays, not low while routing) ranks below",
      score_of(O_STRESS) < best.get("score", 0) - 0.1, (score_of(O_STRESS), best.get("score")))
check("known fatigue fields 0x944 and 0x948 are never candidates",
      not [r for r in res["ranking"] if r["space"] == "u" and r["off"] in (FM.U_LEVEL, FM.U_PTS)])
c = res["config"] or {}


def paused(rows, at, gap):
    """The same battle with a pause: samples from second `at` on come `gap` s later (a new probe block)."""
    out, cut = [], T0 + at
    for x in rows:
        r = json.loads(x)
        if r.get("t", 0) >= cut and r.get("type") != "start":
            if not out or json.loads(out[-1]).get("t", 0) < cut:
                out.append(json.dumps({"type": "start", "t": cut + gap}))
            r["t"] += gap
        out.append(json.dumps(r))
    return out


rg = MP.analyze(paused(lines(PROBE), 100, 60), paused(lines(TRUTH), 100, 60), top=3)
cg = rg["config"] or {}
check("config values: fresh about 61 (median of 62, 58, 65, 60), routing near 0, also after a 60 s pause",
      c.get("MOR1_OFFSET") == O_MOR and abs((c.get("MOR1_FULL") or 0) - 61.0) < 1.5 and (c.get("MOR1_ZERO") or 9) < 2.5
      and rg["info"]["units"] == 4 and cg.get("MOR1_OFFSET") == O_MOR and abs((cg.get("MOR1_FULL") or 0) - 61.0) < 1.5,
      (c, cg, rg["info"]))
fl = res["flags"][0] if res["flags"] else {}
check("rout flag candidate u+0x9b4 byte 0 (calm 0, routing 3)",
      (fl.get("space"), fl.get("off"), fl.get("byte"), fl.get("calm"), fl.get("rout_val")) == ("u", O_FLAG, 0, 0, 3),
      res["flags"])
txt = MP.report(res)
check("report prints the config lines and the evidence",
      "MOR1_OFFSET = 0x9a0" in txt and 'MOR1_KIND = "f32"' in txt and "fire 20:01:03 A1.2" in txt, txt[-900:])
P2, T2, _ = simulate("inv", morale_kind="i32")
r2 = MP.analyze(lines(P2), lines(T2), top=5)
b2 = r2["best"] or {}
check("morale stored as an int loss (rises when bad) is found as i32, sign rises",
      (b2.get("off"), b2.get("kind"), b2.get("sign")) == (O_MOR, "i32", -1) and r2["verdict"].startswith("strong"),
      (r2["ranking"][:2], r2["verdict"]))
r3 = MP.analyze(lines(PROBE), [], marks=["20:01:00", "20:02:30"], top=3)


def no_ptr(rows):
    out = []
    for x in rows:
        r = json.loads(x)
        for row in r.get("u") or []:
            row[MM.TRUTH_COLS.index("ptr")] = None
        out.append(json.dumps(r))
    return out


r4 = MP.analyze(lines(PROBE), no_ptr(lines(TRUTH)), top=3)
check("truth without pointers is matched again by position; owner clock times alone put u+0x9a0 in the top 3",
      O_MOR in [r["off"] for r in r3["ranking"] if r["space"] == "u"] and r4["info"]["rematched"] > 1000
      and (r4["best"] or {}).get("off") == O_MOR and r4["verdict"].startswith("strong"),
      (r3["ranking"], r4["info"], r4["verdict"]))

# ---------------------------------------------------------------- reader in H1
print("-- reader in H1")
TYPES = {"A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False,
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, routing=False):
    us = [unit("A1.2", 0, 0), unit("A1.3", 30, 0, routing=routing), unit("E1.1", 0, 200)]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class Fat:
    def level(self, uid, default=None):
        return 0.0


NOW, FAT_FILE, MTIME = [T0], os.path.join(TMP, "fat.json"), [10 ** 15]
MM.clock, MM.FILE_OVERRIDE, MM.TRUTH_OVERRIDE = lambda: NOW[0], FAT_FILE, os.path.join(TMP, "truth_h1.jsonl")


def fat_file(morale=(15.0, 60.0, 45.0)):
    us = [{"ptr": "0x%x" % (0x100 * (k + 1)), "alive": 100, "x": x, "z": z, "pts": 0, "level": 0, "morale": mv}
          for k, ((x, z), mv) in enumerate(zip(((0, 0), (30, 0), (0, 200)), morale))]
    with open(FAT_FILE, "w", encoding="utf-8") as f:
        json.dump({"ver": 1, "time": NOW[0], "status": "ok", "units": us}, f)
    MTIME[0] += 10 ** 9
    os.utime(FAT_FILE, ns=(MTIME[0], MTIME[0]))


def run(ticks, routing=False, rewrite=True, log=None):
    t = T.Tactician(DB, log=(log.append if log is not None else None))
    t.fatigue = Fat()
    for k in range(1, ticks + 1):
        NOW[0] += 1.0
        if rewrite:
            fat_file()
        CS.update(t, scene(k, routing))
    return t


fat_file()
MM.MOR1_SPACE, MM.MOR1_OFFSET, MM.MOR1_KIND, MM.MOR1_FULL, MM.MOR1_ZERO = SAVE
base = run(3)
b_a2, b_a3 = base.h1.score("A1.2"), base.h1.score("A1.3")
lg0 = []
none_t = run(3, log=lg0)
check("no offset configured: H1 scores exactly as today, no MOR1 line",
      none_t.h1.score("A1.2") == b_a2 and not [x for x in lg0 if x.startswith("MOR1")], (none_t.h1.score("A1.2"), lg0))
MM.MOR1_SPACE, MM.MOR1_OFFSET, MM.MOR1_KIND, MM.MOR1_FULL, MM.MOR1_ZERO = "u", O_MOR, "f32", 60.0, 0.0
MM.MOR1_ON = False
off_t = run(3)
MM.MOR1_ON = True
check("switch MOR1_ON False: H1 scores exactly as today", off_t.h1.score("A1.2") == b_a2, off_t.h1.score("A1.2"))
lg1 = []
on_t = run(3, log=lg1)
want = round(MM.MOR1_WEIGHT * 75.0 + (1 - MM.MOR1_WEIGHT) * b_a2)
mline = [x for x in lg1 if x.startswith("MOR1: A1.2")]
check("fresh memory value: H1 takes the blend and logs 'MOR1: A1.2 morale 25 (memory) vs break estimate'",
      abs(on_t.h1.score("A1.2") - want) <= 1 and mline and mline[0].startswith("MOR1: A1.2 morale 25 (memory) vs "
                                                                               "break estimate %d" % b_a2),
      (on_t.h1.score("A1.2"), want, lg1))
for k in range(4, 30):
    NOW[0] += 1.0
    CS.update(on_t, scene(k))
check("stale file (no new file for 26 s): back to the estimate", on_t.h1.score("A1.2") == b_a2,
      (on_t.h1.score("A1.2"), b_a2))
rt = run(3, routing=True)
check("a routing unit keeps break 100", rt.h1.score("A1.3") == 100, rt.h1.score("A1.3"))
MM.MOR1_FULL, MM.MOR1_ZERO = 0.0, 100.0
inv = MM.percent(25.0)
MM.MOR1_FULL, MM.MOR1_ZERO = 60.0, 0.0
check("scale works both ways (raw rises when bad)", inv == 75.0 and MM.percent(15.0) == 25.0, inv)
MM.MOR1_SPACE, MM.MOR1_OFFSET, MM.MOR1_KIND, MM.MOR1_FULL, MM.MOR1_ZERO = SAVE
if os.path.exists(MM.TRUTH_OVERRIDE):
    os.remove(MM.TRUTH_OVERRIDE)
run(3)
no_truth = not os.path.exists(MM.TRUTH_OVERRIDE)
os.environ["TWAI_CONFIG"] = CFG_ON
run(3)
os.environ["TWAI_CONFIG"] = CFG_OFF
tr = [json.loads(x) for x in lines(MM.TRUTH_OVERRIDE)] if os.path.exists(MM.TRUTH_OVERRIDE) else []
row = dict(zip(MM.TRUTH_COLS, tr[-1]["u"][0])) if len(tr) > 1 else {}
check("truth file only with the probe on: unit, matched pointer, routing, under fire, H1 score",
      no_truth and tr and tr[0].get("type") == "start" and row.get("id") == "A1.2" and row.get("ptr") == "0x100"
      and row.get("rout") == 0 and row.get("h1") == b_a2, (no_truth, tr[:2]))

MM.clock, MM.FILE_OVERRIDE, MM.TRUTH_OVERRIDE = time.time, None, None
shutil.rmtree(TMP, ignore_errors=True)
if OLD_CFG is None:
    os.environ.pop("TWAI_CONFIG", None)
else:
    os.environ["TWAI_CONFIG"] = OLD_CFG
print("RESULT mor1: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
