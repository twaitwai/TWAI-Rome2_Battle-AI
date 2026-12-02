"""test_twai_form1.py - FORM1: formation state from game memory (twai_formmem.py, tool twai_dev/tools/twai_formprobe.py,
hook in twai_phalanx.unit, switch twai_formmem.FORM1_ON). Synthetic probe data: three phalanx units toggled by TWAI,
three own units without a formation that march, two enemies. Planted: a formation flag (u+0x101 bit 2) among a decoy
order word (changes at every toggle and at every march), a second counter and positions. Then the reader on a fake
memory and PH1 on the scene of test_twai_ph1.py (P8: field battle, A1.3 holds with E1.4 in front).
Start: python twai_dev\\tests\\test_twai_form1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import base64
import contextlib
import io
import json
import os
import shutil
import struct
import tempfile
import time

import twai_exec as X
import twai_fatsync as FS
import twai_formmem as FMM
FMM.FORM1_OFFSET, FMM.FORM1_ON_VALUES, FMM.FORM1_OFF_VALUES = None, (), ()   # the checks start from the unset reader (the module default is the found field since 02.12.)
import twai_formprobe as FP
import twai_phalanx as PH
import twai_phaltruth as PHT
import twai_tactics as T

PHT.PH3_ON = False   # as test_twai_ph1.py: the field start is "assumed off (battle start)" and one "on" toggle follows
PHT.PH4_ON = False
HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TMP = tempfile.mkdtemp(prefix="twai_form1_")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- synthetic probe, truth and logs
T0 = time.mktime((2026, 12, 2, 20, 0, 0, 0, 0, -1)) + 0.3
PTR = {"A1.2": 0x1000, "A1.3": 0x2000, "A1.4": 0x3000, "A1.5": 0x4000, "A1.6": 0x5000, "A1.7": 0x6000,
       "E1.1": 0x7000, "E1.2": 0x8000}
FLAG, DECOY, COUNTER, POSX, KIND = 0x100, 0x200, 0x204, 0x208, 0x20c
TOGGLES = [(60, "A1.2", "on"), (90, "A1.3", "on"), (120, "A1.4", "on"), (150, "A1.2", "off"), (200, "A1.3", "off"),
           (240, "A1.2", "on"), (260, "A1.4", "off"), (300, "A1.3", "on"), (330, "A1.2", "off"), (400, "A1.4", "on")]
REFUSED = (500, "A1.4", "off")      # logged, the game did not do it: speed evidence at 520 says "seen on"
MARCHES = [(t, uid) for t in range(30, 590, 40) for uid in ("A1.5", "A1.6", "A1.7")]


def hms(t):
    return time.strftime("%H:%M:%S", time.localtime(T0 + t))


def make(toggles=TOGGLES, refused=(REFUSED,), marches=MARCHES, enemy=(), dur=600):
    """Probe lines, truth lines, general log lines, bridge log lines. enemy: [(t, uid, on)] formation changes of
    enemy units (the owner's own toggles, unit unknown to TWAI)."""
    form = {u: 0 for u in PTR}
    order = {u: 0 for u in PTR}
    x = {u: 100.0 * i for i, u in enumerate(PTR)}
    flips = {}
    for t, uid, s in toggles:
        flips.setdefault(t + 1, []).append((uid, 1 if s == "on" else 0))   # the game does it one tick later
    for t, uid, on in enemy:
        flips.setdefault(t + 1, []).append((uid, on))
    orders = {}
    for t, uid, _s in list(toggles) + list(refused):
        orders.setdefault(t, []).append(uid)
    for t, uid in marches:
        orders.setdefault(t, []).append(uid)
    probe, truth, prev = ['{"type":"start","t":%.3f}' % T0], [json.dumps({"type": "start", "t": T0})], {}
    for s in range(dur):
        for uid, on in flips.get(s, ()):
            form[uid] = on
        for uid in orders.get(s, ()):
            order[uid] += 1
            if uid in ("A1.5", "A1.6", "A1.7"):
                x[uid] += 5.0
        rows = []
        for uid, p in PTR.items():
            w = {FLAG: 0x11 | (0x400 if form[uid] else 0), DECOY: order[uid], COUNTER: s,
                 POSX: struct.unpack("<I", struct.pack("<f", x[uid]))[0], KIND: 7 + (p >> 12)}
            rec = {"t": round(T0 + s, 3), "p": "0x%x" % p, "x": x[uid], "z": 0.0, "a": 100, "f": 0}
            old = prev.get(uid)
            if old is None:
                buf = bytearray(0x400)
                struct.pack_into("<I", buf, 0, 0xABCDEF)
                for o, v in w.items():
                    struct.pack_into("<I", buf, o, v)
                rec["u"] = {"k": [[0, base64.b64encode(bytes(buf)).decode("ascii")]]}
            else:
                rec["u"] = {"d": [[o, v] for o, v in sorted(w.items()) if old[o] != v]}
            prev[uid] = w
            probe.append(json.dumps(rec, separators=(",", ":")))
            rows.append([uid, uid[0], "0x%x" % p, 100, 0, 0, 1, 0, None, x[uid], 0.0, "inf"])
        truth.append(json.dumps({"t": round(T0 + s, 3), "tick": s, "u": rows}))
    glog = ["%s Phalanx: %s assumed off (battle start)" % (hms(0), u) for u in ("A1.2", "A1.3", "A1.4")]
    blog = []
    for t, uid, s in sorted(list(toggles) + list(refused), key=lambda x: x[0]):
        glog.append("%s Phalanx: %s %s (holds the line, E1.1 in front 40 m)" % (hms(t), uid, s))
        blog.append("%s [battle4f] PH4: %s after toggle dylans_test_2: sa=none (1 tick: none, before: none)"
                    % (hms(t + 1), uid))
    for t, uid, _s in refused:
        glog.append("%s Phalanx: %s seen on (0.6 m/s, walk 1.10 m/s)" % (hms(t + 20), uid))
    glog.append("%s Phalanx: A1.2 back on the ground: dylans_test_2 may be tried again" % hms(5))
    blog.append("%s [battle4f] PH4: A1.5 after toggle steady_retreat: sa=none (1 tick: none, before: none)" % hms(101))
    return probe, truth, sorted(glog), blog


probe, truth, glog, blog = make()
print("-- analyzer")
recs = FP.parse_logs(glog + blog)
check("A1 log parser: 11 toggles, 1 speed reading, 12 bridge lines; 'assumed' and 'back on the ground' ignored",
      sum(r["kind"] == "toggle" for r in recs) == 11 and sum(r["kind"] == "seen" for r in recs) == 1
      and sum(r["kind"] == "key" for r in recs) == 12, [r for r in recs if r["kind"] == "toggle"][:2])
tg, seen, others = FP.build_events(FP.parse_logs(glog + blog), T0)
check("A2 bridge lines merged into their toggles (key dylans_test_2), steady_retreat kept apart, the refused toggle "
      "is contradicted by the speed reading", len(tg) == 11 and all(g["key"] == "dylans_test_2" for g in tg)
      and [o["key"] for o in others] == ["steady_retreat"]
      and [g["check"] for g in tg if g["check"]] == ["contradicts"], [(g["uid"], g["key"], g["check"]) for g in tg])
res = FP.analyze(probe, truth, glog + blog, (), 10)
top = res["rank"][0] if res["rank"] else {}
check("A3 the planted flag ranks first: u+0x100, 10 of 10 toggles, 3 units, no change without toggles",
      top.get("field") == "u+0x100" and top.get("hits") == 10 and top.get("units") == 3 and top.get("quiet") == 0
      and res["mapped"] == 10 and res["contradicts"] == 1, (top.get("field"), top.get("hits"), res.get("mapped")))
check("A4 verdict strong; config: byte 0x101 bit 2, on (1,), off (0,)",
      res["verdict"] == "strong" and res["config"] == {
          "FORM1_SPACE": "u", "FORM1_OFFSET": 0x101, "FORM1_KIND": "bit", "FORM1_BIT": 2, "FORM1_ON_VALUES": (1,),
          "FORM1_OFF_VALUES": (0,)}, (res["verdict"], res["config"]))
rej = {r["field"]: r for r in res["rejected"]}
check("A5 the decoy order word (changes at every toggle and every march) is rejected, not ranked",
      "u+0x200" in rej and rej["u+0x200"]["hits"] == 10 and rej["u+0x200"]["prec"] < FP.MIN_PREC
      and "u+0x200" not in [r["field"] for r in res["rank"]], rej.get("u+0x200"))
check("A6 noise is never ranked (counter, position, constant), the flag leads the state separation list",
      not {"u+0x204", "u+0x208", "u+0x20c"} & {r["field"] for r in res["rank"]}
      and res["state"] and res["state"][0]["field"] == "u+0x100" and res["state"][0]["sep"] > 0.95,
      ([r["field"] for r in res["rank"]], res["state"][:2]))
text = FP.report(res)
check("A7 report: ranking, strong verdict and the config lines to paste",
      "Verdict: strong" in text and "FORM1_OFFSET = 0x101" in text and "FORM1_BIT = 2" in text, text[-400:])
# owner marks: no TWAI toggle at all, the owner switches a shield wall on enemy unit E1.1 three times
p2, t2, _g, _b = make(toggles=(), refused=(), enemy=[(100, "E1.1", 1), (200, "E1.1", 0), (300, "E1.1", 1)])
r2 = FP.analyze(p2, t2, (), [hms(100), hms(200), hms(300)], 10)
check("A8 owner marks only (his shield wall, unit unknown): the flag ranks first with 3 mark hits, the counter is "
      "rejected", r2["rank"] and r2["rank"][0]["field"] == "u+0x100" and r2["rank"][0]["mark_hits"] == 3
      and "u+0x204" in {r["field"] for r in r2["rejected"]}, [(r["field"], r["mark_hits"]) for r in r2["rank"][:3]])
r3 = FP.analyze(probe, truth, (), (), 10)
check("A9 no logs, no marks: verdict none with a note", r3["verdict"] == "none" and r3["notes"], r3["notes"])
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = FP.main(["steps"])
check("A10 'steps' prints the German owner steps (probe on, battle, marks, analyse, probe off)",
      rc == 0 and "mor1_probe" in buf.getvalue() and "--mark" in buf.getvalue() and " off" in buf.getvalue())

# ---------------------------------------------------------------- reader, helper side
print("-- reader")


class Src:
    def __init__(self, mem):
        self.mem, self.reads = mem, []

    def read(self, a, n):
        self.reads.append((a, n))
        for base, b in self.mem.items():
            if base <= a and a + n <= base + len(b):
                return bytes(b[a - base:a - base + n])
        return None


class Core:
    def __init__(self, mem):
        self.src = Src(mem)


mem = {0x10000: bytearray(0x200), 0x20000: bytearray(0x200)}
mem[0x10000][0x101] = 0x04 | 0x01
mem[0x20000][0x101] = 0x01
units = [{"ptr": "0x10000", "alive": 50}, {"ptr": "0x20000", "alive": 50}]
core = Core(mem)
FMM.helper_step(core, 0.0, units, [], (0x200, 0x26C, 0x1D6))
check("R1 no offset: the helper reads nothing and adds no key; formation_fact None; no state on the tactician",
      not core.src.reads and all("form" not in u for u in units) and not FMM.configured()
      and FMM.formation_fact(T.Tactician(DB), "A1.3", {"tick": 1, "units": []}) is None)
FMM.FORM1_OFFSET, FMM.FORM1_KIND, FMM.FORM1_BIT, FMM.FORM1_ON_VALUES, FMM.FORM1_OFF_VALUES = 0x101, "bit", 2, (1,), (0,)
FMM.helper_step(core, 0.0, units, [], (0x200, 0x26C, 0x1D6))
check("R2 offset 0x101 bit 2: one byte read per unit, form 1 and 0",
      [u.get("form") for u in units] == [1, 0] and core.src.reads == [(0x10101, 1), (0x20101, 1)],
      (units, core.src.reads))
FMM.FORM1_SPACE, FMM.FORM1_KIND, FMM.FORM1_OFFSET = "s", "i32", 0x10
objs = []
for unit_ptr, v in ((0x10000, 4), (0x10000, 4), (0x10000, 0), (0x20000, 0)):
    d = bytearray(0x300)
    struct.pack_into("<I", d, 0x200, unit_ptr)
    struct.pack_into("<I", d, 0x26C, 1)
    struct.pack_into("<i", d, 0x10, v)
    objs.append(bytes(d))
us2 = [{"ptr": "0x10000"}, {"ptr": "0x20000"}]
FMM.helper_step(core, 0.0, us2, objs, (0x200, 0x26C, 0x1D6))
check("R3 soldier space, i32: the most common value of the living men (4, 0); fact_of: 4 unknown with both lists",
      [u.get("form") for u in us2] == [4, 0] and FMM.fact_of(4) is None and FMM.fact_of(1) is True
      and FMM.fact_of(0) is False, us2)
FMM.FORM1_SPACE, FMM.FORM1_KIND, FMM.FORM1_OFFSET = "u", "bit", None

# ---------------------------------------------------------------- PH1 on the test_twai_ph1 scene
print("-- PH1")
with open(os.path.join(HERE, "testdata", "ph1_state_t667.txt"), "r", encoding="utf-8") as f:
    TEXT = f.read()
KEY = "dylans_test_2"
NOW, FILE, MT = [T0], os.path.join(TMP, "fat.json"), [10 ** 15]
FMM.clock, FMM.FILE_OVERRIDE = lambda: NOW[0], FILE


def scene(tick):
    st = X.parse_state(TEXT)
    st["tick"] = tick
    return st


def write_file(t, st, form_a13):
    out = []
    for k, u in enumerate(FS.state_units(t.fatigue, st)):
        out.append({"ptr": "0x%x" % (0x100000 * (k + 1)), "alive": u["men"], "x": u["x"], "z": u["z"], "pts": 0,
                    "level": 0, "form": form_a13 if u["id"] == "A1.3" else 0})
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump({"ver": 1, "time": NOW[0], "status": "ok", "units": out}, f)
    MT[0] += 10 ** 9
    os.utime(FILE, ns=(MT[0], MT[0]))


def run(ticks, form=None, logs=None):
    """P8 of test_twai_ph1: A1.3 holds the line, E1.4 40 m in front. form: {tick: raw form of A1.3} written before
    that tick. Returns the sent lines, the logs and the tactician."""
    logs = [] if logs is None else logs
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "land", "ai": "defender"}
    sent = []
    for k in ticks:
        NOW[0] += 1.0
        st = scene(k)
        if form and k in form:
            write_file(t, st, form[k])
        u = st["by_id"]["A1.3"]
        keys = set(DB.get(u["type"]).get("active_abilities") or [])
        PH.unit(t, u, {"task": "halt"}, keys, t.foes(st), st, sent)
    return sent, logs, t


T.PHALANX2_ON = True
sent, logs, t = run((667, 668, 680), {667: 1})
check("P1 offset None: PH1 exactly as before (one 'on' toggle), no FORM1 line, no reader state",
      sent == ["o=A1.3,ability,%s" % KEY] and not any("FORM1" in ln for ln in logs) and "_form1" not in t.__dict__,
      (sent, logs))
FMM.FORM1_OFFSET = 0x101
sent, logs, t = run((667, 668, 680), {667: 1})
check("P2 offset set, memory says A1.3 is in phalanx: no toggle, belief on (sure), one FORM1 line",
      sent == [] and PH.state(t).belief["A1.3"] == "on" and PH.state(t).sure["A1.3"]
      and [ln for ln in logs if ln.startswith("FORM1:")] == ["FORM1: A1.3 phalanx on (game memory, belief was off)"],
      (sent, [ln for ln in logs if "FORM1" in ln or "Phalanx" in ln]))
FMM.FORM1_ON = False
sent, logs, t = run((667, 668, 680), {667: 1})
check("P3 FORM1_ON False: the belief again (one 'on' toggle although memory says on), no FORM1 line",
      sent == ["o=A1.3,ability,%s" % KEY] and not any("FORM1" in ln for ln in logs), (sent, logs))
FMM.FORM1_ON = True
sent, logs, t = run((667, 668, 669, 680), {667: 0, 668: 0})
check("P4 memory says off: TWAI sends 'on' once; the older 'off' reading (written before its toggle) does not undo "
      "it: no second toggle, belief stays on", sent == ["o=A1.3,ability,%s" % KEY]
      and PH.state(t).belief["A1.3"] == "on" and not any(ln.startswith("FORM1:") for ln in logs), (sent, logs))
NOW[0] += 1.0
fm = t._form1
fm.read["A1.3"] = (1, NOW[0])
fresh = FMM.formation_fact(t, "A1.3")
fm.read["A1.3"] = (1, NOW[0] - FMM.STALE_S - 5)
check("P5 a reading written after the toggle is the fact (True); a stale one is None",
      fresh is True and FMM.formation_fact(t, "A1.3") is None, fresh)

# ---------------------------------------------------------------- static guards
src = open(os.path.join(MOD_CODE, "twai_phalanx.py"), encoding="utf-8").read()
hook = [ln for ln in src.splitlines() if "FMM." in ln]
fsrc = open(os.path.join(MOD_CODE, "twai_fatmem.py"), encoding="utf-8").read()
check("S1 hooks: twai_phalanx 3 lines behind FMM.FORM1_ON (import, if, call); twai_fatmem calls FMM.helper_step and "
      "stays at most 400 lines", len(hook) == 3 and "if FMM.FORM1_ON:" in src and "FMM.helper_step(" in fsrc
      and fsrc.count("\n") <= 400, (hook, fsrc.count("\n")))

FMM.FORM1_OFFSET, FMM.FORM1_ON_VALUES, FMM.FORM1_OFF_VALUES = None, (), ()
FMM.FILE_OVERRIDE, FMM.clock = None, time.time
shutil.rmtree(TMP, ignore_errors=True)
print("RESULT form1: %s (%d errors)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
