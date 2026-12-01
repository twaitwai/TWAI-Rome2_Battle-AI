"""test_twai_fm1c.py: FM1c, measured fatigue from twai_fatigue_mem.json (twai_fatsync.py) sets the twai_fatigue
records. Offline: synthetic json files in a temp folder, a fake wall clock, explicit mtimes.
Start: python twai_dev\\tests\\test_twai_fm1c.py (exit code = number of fails)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile

import twai_fatigue as FA
import twai_fatsync as FS

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TMP = tempfile.mkdtemp(prefix="twai_fm1c_")
PATH = os.path.join(TMP, "twai_fatigue_mem.json")
MISSING = os.path.join(TMP, "missing.json")
NOW = [1.0e9]
MT = [1.0e18]
FS.clock = lambda: NOW[0]
FS.FM1C_ON = True             # this test exercises the module itself


class Tac:
    def __init__(self):
        self.logs = []
        self.log = self.logs.append


def su(uid, x, z, men=150):
    return {"id": uid, "side": uid[0], "type": "t", "kind": "inf", "x": float(x), "z": float(z), "men": men,
            "routing": False, "visible": True, "hidden": False}


def fu(x, z, alive, pts, level=0):
    return {"ptr": "0x1", "objs": 148, "alive": alive, "x": x, "z": z, "pts": pts, "level": level, "mean_alive": pts}


def write(units, status="ok", ver=1, age=0.0, raw=None, same_mtime=False):
    d = {"ver": ver, "time": NOW[0] - age, "status": status, "msg": "m", "dll_ts": "0x69ce2041",
         "sweep_time": NOW[0], "sweep_s": 4.4, "objects": 600, "interval": 5, "units": units}
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(raw if raw is not None else json.dumps(d))
    if not same_mtime:
        MT[0] += 1.0e9
    os.utime(PATH, ns=(int(MT[0]), int(MT[0])))


class Run:
    """A Fatigue object driven tick by tick, one wall clock second per tick."""
    def __init__(self, units, path=PATH):
        self.f, self.tac, self.units, self.tick, self.path = FA.Fatigue(), Tac(), units, 0, path

    def step(self, n=1, dt=1.0):
        FS.FILE_OVERRIDE = self.path
        for _ in range(n):
            NOW[0] += dt
            self.tick += 1
            self.f.update(self.tac, {"tick": self.tick, "phase": "battle", "units": self.units})

    def pts(self, uid):
        return self.f.mem[uid].pts

    def lines(self, word):
        return [s for s in self.tac.logs if word in s]


# ---- 1. exact match, unmatched unit, measured() -------------------------------------------
FOUR = [su("A1.1", 7.0, 197.2), su("A1.2", 300.0, 100.0), su("E1.1", 100.0, 300.0, 120), su("E1.2", -80.0, 250.0, 90)]
FILE4 = [fu(7.0, 197.2, 148, 39495, 1), fu(100.0, 300.0, 118, 9000, 0), fu(-80.0, 250.0, 88, 54000, 3)]
twin = Run(FOUR, MISSING)
twin.f.mem.clear()
twin.step(1)
for r in twin.f.mem.values():
    r.pts = 68.0
twin.step(5)
run = Run(FOUR)
run.step(1)                  # no file yet: the next check is 5 s later
for r in run.f.mem.values():
    r.pts = 68.0
write(FILE4)
run.step(5)
check("exact match sets points (39495 DeI -> about 43.9)", abs(run.pts("A1.1") - 39495 / 900.0) < 0.01, run.pts("A1.1"))
m = FS.measured("A1.1", run.f)
check("measured level about 2.19, tooltip 1", m is not None and abs(m[0] - 2.194) < 0.01 and m[1] == 1, m)
check("module reader measured(uid) uses the last sync", FS.measured("A1.1") == m and FS.measured("A9.9") is None)
check("unmatched unit keeps the calculated points", abs(run.pts("A1.2") - twin.pts("A1.2")) < 1e-9,
      (run.pts("A1.2"), twin.pts("A1.2")))
check("transform x,z logged once, cavalry left out of matching (game test 17.11.)",
      len(run.lines("coordinate transform x,z")) == 1
      and not FS.state_units(run.f, {"units": [dict(su("A1.9", 0, 0), kind="cav")]}), run.tac.logs)

# ---- 2. rate limit and mtime ---------------------------------------------------------------
write([fu(7.0, 197.2, 148, 72000, 4)] + FILE4[1:])
run.step(4)                  # 4 s after the last read: not read
check("5 s rate limit: a new file 4 s after the last read is not read", abs(run.pts("A1.1") - 80.0) > 0.5,
      run.pts("A1.1"))
run.step(1)
check("5 s rate limit: read at 5 s", abs(run.pts("A1.1") - 80.0) < 1e-9, run.pts("A1.1"))
write([fu(7.0, 197.2, 148, 18000, 1)] + FILE4[1:], same_mtime=True)
run.step(6)
p6 = run.pts("A1.1")
run.step(20)
check("mtime unchanged: no re-read; after 15 s without a new file 'stale file' is logged once",
      abs(p6 - 80.0) > 0.5 and abs(p6 - 20.0) > 0.5 and len(run.lines("stale file")) == 1, (p6, run.tac.logs))

# ---- 3. rejects: stale, status, ver, broken json, reason logged once ---------------------
os.remove(PATH)
rej = Run(FOUR)
rej.step(1)
for k, (kw, word) in enumerate(((dict(age=20.0), "stale file"), (dict(status="no_battle"), "status no_battle"),
                                (dict(ver=2), "wrong ver 2"), (dict(raw="{not json"), "broken json"))):
    write(FILE4, **kw)
    rej.step(6)
    check("rejected file (%s) changes nothing" % word,
          abs(rej.pts("A1.1") - 39495 / 900.0) > 0.5 and len(rej.lines(word)) == 1, (rej.pts("A1.1"), rej.tac.logs))
for _ in range(4):
    write(FILE4, raw="{not json")
    rej.step(6)
check("reject reason logged once per change, not every read", len(rej.lines("broken json")) == 1, rej.tac.logs)

# ---- 4. men check ------------------------------------------------------------------------
men = Run([su("A1.1", 0.0, 0.0, 150), su("A1.2", 30.0, 0.0, 60)])
write([fu(2.0, 0.0, 58, 9000), fu(28.0, 0.0, 148, 45000)])
men.step(1)
check("men check: the 150 man unit takes the 148 soldier file unit 28 m away, not the 58 one 2 m away",
      abs(men.pts("A1.1") - 50.0) < 1e-9 and abs(men.pts("A1.2") - 10.0) < 1e-9, (men.pts("A1.1"), men.pts("A1.2")))

# ---- 5. transform x,-z found and locked, then reset with the battle ------------------------
POS = [(-150.0, 200.0), (-50.0, 210.0), (60.0, 190.0), (170.0, 205.0)]
TU = [su("A1.%d" % (i + 1), x, z) for i, (x, z) in enumerate(POS)]
tr = Run(TU)
write([fu(x, -z, 148, 27000 + 900 * i) for i, (x, z) in enumerate(POS)])
tr.step(1)
check("transform x,-z found and logged", tr.f._fm1c.tf == "x,-z" and len(tr.lines("coordinate transform x,-z")) == 1
      and abs(tr.pts("A1.4") - 33.0) < 1e-9, tr.tac.logs)
write([fu(x, -z, 148, 45000) for x, z in POS[:2]])
tr.step(5)
check("locked transform: 2 of 4 matches (50 %) still apply", tr.f._fm1c.tf == "x,-z" and
      abs(tr.pts("A1.1") - 50.0) < 1e-9 and abs(tr.pts("A1.3") - 50.0) > 0.5, (tr.pts("A1.1"), tr.pts("A1.3")))
write([fu(x, -z, 148, 63000) for x, z in POS[:1]])
tr.step(5)
check("under 50 % the transform is dropped and nothing is set", tr.f._fm1c.tf is None and
      abs(tr.pts("A1.1") - 70.0) > 0.5 and len(tr.lines("transform x,-z lost")) == 1, tr.tac.logs)
tr.tick = 0
tr.step(1)
check("battle reset clears the measurements", FS.measured("A1.1", tr.f) is None and tr.f._fm1c.tf is None)

# ---- 6. under 70 %: no transform, no change -------------------------------------------------
low_t = Run(TU, MISSING)
low_t.step(2)
low = Run(TU)
write([fu(x, z, 148, 45000) for x, z in POS[:2]])
low.step(2)
check("2 of 4 matches without a lock: no transform, calculation kept", low.f._fm1c.tf is None and
      all(abs(low.pts(u["id"]) - low_t.pts(u["id"])) < 1e-9 for u in TU), low.tac.logs)

# ---- 7. clamp and log rate --------------------------------------------------------------------
lg = Run(FOUR)
for k in range(12):
    write([fu(7.0, 197.2, 148, 99999, 5)] + FILE4[1:])
    lg.step(5)
write([fu(7.0, 197.2, 148, 99999, 5)] + FILE4[1:])
lg.step(1)                   # read on this tick (5 s after the last read)
summ = lg.lines("units matched (transform")
check("points clamped to 100", abs(lg.pts("A1.1") - 100.0) < 1e-9, lg.pts("A1.1"))
check("summary line every 30 s, not every tick (60 ticks -> 2 lines)", len(summ) == 2, summ)
check("summary line names units, own first", summ and summ[0].startswith("FM1c: 3/4 units matched (transform x,z), "
      "A1.1: mem 5.0 calc") and "lvl exhausted" in summ[0] and summ[0].index("A1.1") < summ[0].index("E1.1"), summ)

# ---- 8. switch off = old behaviour --------------------------------------------------------
calls = []
orig_sync = FS.sync
FS.FM1C_ON = False
FS.sync = lambda *a: calls.append(a)
off = Run(FOUR)
write(FILE4)
off.step(8)
FS.sync = orig_sync
FS.FM1C_ON = True
ref = Run(FOUR, MISSING)
ref.step(8)
check("switch off: the hook is never called and no sync object exists", not calls and "_fm1c" not in off.f.__dict__
      and not off.tac.logs)
check("switch off equals a run without a file", all(abs(off.pts(u["id"]) - ref.pts(u["id"])) < 1e-12 for u in FOUR))

# ---- 9. garbage never raises -------------------------------------------------------------------
gar = Run(FOUR)
write([1, "x", None, {"x": "a"}, {"alive": True, "x": 1, "z": 2, "pts": 3}, fu(float("nan"), 1.0, 148, 9000),
       fu(7.0, 197.2, "many", 9000), [3]])
ok = True
try:
    gar.step(6)
    write(None, raw="[1, 2, 3]")
    gar.step(6)
    FS.sync(object(), Tac(), {"tick": None, "units": [None, 5, {"id": "A1.1", "x": "s", "men": 9}]})

    class Bad(FA.Fatigue):
        @property
        def mem(self):
            raise RuntimeError("boom")

        @mem.setter
        def mem(self, v):
            pass
    bad = Bad()
    bt = Tac()
    write(FILE4)
    for _ in range(3):
        NOW[0] += 6
        FS.sync(bad, bt, {"tick": 5, "phase": "battle", "units": FOUR})
        write(FILE4)
except Exception as ex:   # noqa: BLE001
    ok = False
    print("      exception:", repr(ex))
check("garbage input never raises, error logged once", ok and len([s for s in bt.logs if "FM1c: error" in s]) == 1,
      bt.logs if ok else "")

if fails:
    print("RESULT fm1c: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fm1c: OK (0 errors)")
