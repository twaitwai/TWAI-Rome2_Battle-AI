"""test_twai_z30b.py - Z30b: the commander's main loop watches used_mods.txt (twai_unitload.watch_mods).
Temp game and data folders (TWAI_DATA); UL.prepare is replaced by a recorder for the watch checks, one check runs the
real prepare on a game folder without used_mods.txt (it must set the watch baseline).
Start: python twai_dev\\tests\\test_twai_z30b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import tempfile

TMP = tempfile.mkdtemp(prefix="twai_z30b_")
GAME, DATA = os.path.join(TMP, "game"), os.path.join(TMP, "data")
for d in (os.path.join(GAME, "data"), DATA):
    os.makedirs(d)
os.environ["TWAI_DATA"] = DATA   # never the real data folder

import twai_unitload as UL  # noqa: E402
import twai_unitset as US  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


UM = os.path.join(GAME, US.USED_MODS)
CALLS, LOG = [], []
REAL_PREPARE = UL.prepare


def fake_prepare(game, here=None, log=print, diag=None, cfg=None, wait=None):
    CALLS.append({"game": game, "wait": wait})
    UL._WATCH["sig"] = UL.mods_sig(game)
    return {}


def write_mods(text, mtime):
    with open(UM, "w", encoding="utf-8") as f:
        f.write(text)
    os.utime(UM, (mtime, mtime))


def reset():
    UL._WATCH.update({"next": 0.0, "sig": "unset"})
    del CALLS[:]
    del LOG[:]


def watch(now):
    return UL.watch_mods(GAME, None, LOG.append, None, now=now)


try:
    check("switch: Z30B_ON default True, watch every 5 s", UL.Z30B_ON is True and UL.WATCH_EVERY_S == 5.0)

    # real prepare without used_mods.txt sets the baseline to None (the watch compares with what the check saw)
    reset()
    UL._RUN["first"] = False
    ch = REAL_PREPARE(GAME, None, LOG.append, None, wait=0)
    check("real prepare: never raises, baseline set (no file = None)", isinstance(ch, dict) and UL._WATCH["sig"] is None,
          UL._WATCH)

    UL.prepare = fake_prepare
    del LOG[:]
    # file missing: no call, no crash
    r = watch(100.0)
    check("missing file: no check, no crash", r is False and CALLS == [], CALLS)

    # Steam writes used_mods.txt after the start: detected once
    write_mods('mod "a.pack";\n', 1000)
    r = watch(106.0)
    check("new file: check started once with wait=0", r is True and CALLS == [{"game": GAME, "wait": 0}], CALLS)
    check("new file: log line", LOG == ["Z30b: used_mods.txt changed, unit data check started"], LOG)
    check("no change: no second call", watch(112.0) is False and len(CALLS) == 1, CALLS)

    # at most every 5 s: a change inside the window waits for the next look
    write_mods('mod "a.pack";\nmod "b.pack";\n', 2000)
    check("throttle: no stat inside 5 s", watch(113.0) is False and len(CALLS) == 1, CALLS)
    check("changed size and mtime: detected once after 5 s", watch(117.5) is True and len(CALLS) == 2
          and watch(123.0) is False and len(CALLS) == 2, CALLS)

    # same size, new mtime (Steam rewrote the same length)
    write_mods('mod "c.pack";\nmod "b.pack";\n', 3000)
    check("mtime only change: detected", watch(130.0) is True and len(CALLS) == 3, CALLS)

    # file removed: no call, and a new file after that is a change again
    os.remove(UM)
    check("file removed: no call, no crash", watch(140.0) is False and len(CALLS) == 3, CALLS)
    write_mods('mod "c.pack";\n', 4000)
    check("file back: detected", watch(150.0) is True and len(CALLS) == 4, CALLS)

    # no baseline yet (prepare never ran): the first look only takes the baseline
    reset()
    check("no baseline: first look takes it, no call", watch(200.0) is False and CALLS == [] and
          UL._WATCH["sig"] == UL.mods_sig(GAME), UL._WATCH)

    # switch off: nothing happens, not even a stat
    reset()
    UL._WATCH["sig"] = None
    UL.Z30B_ON = False
    r = watch(300.0)
    UL.Z30B_ON = True
    check("Z30B_ON off: no call, no look", r is False and CALLS == [] and UL._WATCH["next"] == 0.0, UL._WATCH)
    UL.Z30_ON = False
    r = watch(300.0)
    UL.Z30_ON = True
    check("Z30_ON off: no call", r is False and CALLS == [], CALLS)

    # a failing prepare never reaches the main loop
    def boom(*a, **k):
        raise RuntimeError("x")
    UL.prepare = boom
    UL._WATCH.update({"next": 0.0, "sig": None})
    check("prepare raises: watch returns False", watch(400.0) is False)

    src = open(os.path.join(os.path.dirname(os.path.abspath(UL.__file__)), "twai_general2.py"), encoding="utf-8").read()
    check("hook: main loop calls UL.watch_mods behind Z30_ON, not with --units",
          "if UL.Z30_ON and not args.units:" in src and "UL.watch_mods(args.dir, HERE, log, diag)" in src)
finally:
    UL.prepare = REAL_PREPARE
    shutil.rmtree(TMP, ignore_errors=True)

if fails:
    print("RESULT z30b: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT z30b: all checks passed")
