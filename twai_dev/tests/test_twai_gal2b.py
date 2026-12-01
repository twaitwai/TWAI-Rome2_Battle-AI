"""test_twai_gal2b.py - GAL2b: a gallery crew that still moves its gallery after the GAL1 drop line gets one short
withdraw, cancelled on the next tick by a normal move order (twai_galwithdraw.py, switch GAL2B_ON, hooks in
twai_galdrop._step, _watch and lines). Synthetic scene with a fake tactician and siege attack: crew A1.5 at gallery
vehicle 5. The commander's withdraw filter (twai_general2 Commander.tick: a unit with a withdraw line goes to
tac.hands_off and gets no later line) is replayed on the lines of every tick.
Start: python twai_dev\\tests\\test_twai_gal2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_galdrop as GD
import twai_galwithdraw as GW

MOD_CODE = os.path.dirname(os.path.abspath(GD.__file__))   # runtime code (twai_mod/code)
fails = []
UID = "A1.5"


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac(object):
    def __init__(self, caps=("drop", "withdraw"), bounds=(-500.0, 500.0, -500.0, 500.0)):
        self.caps, self.logs = set(caps), []
        self.hands_off, self.withdrawn, self.retreating, self.kick = set(), set(), {}, set()
        self.tick, self.poshist, self.map_bounds, self.city, self.siege_attack = 0, {}, bounds, None, None

    def cap(self, k):
        return bool(self.caps) and k in self.caps

    def log(self, text):
        self.logs.append(text)


class SA(object):
    def __init__(self, tac):
        self.tac, self.open_gates, self.docked, self.phase, self.kinds = tac, set(), {}, "assault", {}
        tac.siege_attack = self


def commander(tac, out):
    """The keep rule of Commander.tick for tac.hands_off (Z13z8 absolute flight)."""
    fresh = []
    for l in out:
        f = l[2:].split(",")
        if len(f) >= 2 and f[1] in ("withdraw", "rout") and f[0] not in tac.hands_off:
            tac.hands_off.add(f[0])
            fresh.append(l)
    return [l for l in out if l[2:].split(",", 1)[0] not in tac.hands_off or l in fresh]


def scene(**kw):
    tac = Tac(**kw)
    sa = SA(tac)
    m = GD._mem(sa)
    m["watch"][UID] = {"i": 5, "tries": 1, "t": 0, "p": (0.0, 0.0), "why": "test", "hold": 20.0}
    return tac, sa, m


def tick(tac, sa, m, t, unit, gal, own=True):
    """One siege attack tick: GAL1 watch (inside SE2), then GD.lines (siege_attack_finish), then the commander filter."""
    tac.tick = t
    if own:
        tac.poshist.setdefault(UID, []).append((t, unit[0], unit[1]))
    o = {UID: {"id": UID, "x": unit[0], "z": unit[1]}} if own else {}
    m["now"], m["pos"] = t, {k: (u["x"], u["z"]) for k, u in o.items()}
    GD._watch(sa, m, {5: {"x": gal[0], "z": gal[1]}}, o, t)
    return commander(tac, GD.lines(tac))


def has(tac, text):
    return any(text in l for l in tac.logs)


# ---------------------------------------------------------------- 1. module and hooks
print("--- 1. module, switch, hooks")
src = open(os.path.join(MOD_CODE, "twai_galdrop.py"), encoding="utf-8").read()
hook = [l for l in src.splitlines() if "GW." in l or "twai_galwithdraw" in l]
check("switch GAL2B_ON is True by default, docstring head names GAL2b",
      GW.GAL2B_ON is True and (GW.__doc__ or "").startswith("twai_galwithdraw.py - GAL2b "))
check("hook in twai_galdrop: import plus 5 calls behind GW.GAL2B_ON, at most 10 lines",
      len(hook) <= 10 and sum("if GW.GAL2B_ON" in l for l in hook) == 5, hook)

# ---------------------------------------------------------------- 2. the crew still moves its gallery: withdraw, cancel
print("--- 2. still moves after the drop line: withdraw, cancel on the next tick, kick, new watch")
tac, sa, m = scene()
out7 = tick(tac, sa, m, 7, (10.0, 0.0), (9.0, 0.0))
out8 = tick(tac, sa, m, 8, (12.0, 0.0), (10.0, 0.0))
check("t=7 (before GAL1_CHECK_S) nothing", out7 == [], out7)
check("t=8 the gallery moved 10 m with its crew: one withdraw line, no drop line, log 'GAL2b: A1.5 withdraw to let "
      "go of gallery v5'", out8 == ["o=A1.5,withdraw"] and has(tac, "GAL2b: A1.5 withdraw to let go of gallery v5"),
      (out8, tac.logs))
check("the commander marked the unit hands_off on the withdraw tick (absolute flight)", UID in tac.hands_off)
out9 = tick(tac, sa, m, 9, (14.0, 0.0), (12.0, 0.0))
check("t=9 the cancel order passes the commander filter: move to where the unit stands, walk",
      out9 == ["o=A1.5,move,14.0,0.0,walk"], out9)
check("t=9 the unit left tac.hands_off again, log 'GAL2b: A1.5 cancel withdraw'",
      UID not in tac.hands_off and has(tac, "GAL2b: A1.5 cancel withdraw"), (tac.hands_off, tac.logs))
check("t=9 GAL1 did not judge the crew while the withdraw was pending (no drop line, tries 1)",
      m["watch"][UID]["tries"] == 1 and not any(",drop" in l for l in out9))
out10 = tick(tac, sa, m, 10, (14.0, 0.0), (12.0, 0.0))
out11 = tick(tac, sa, m, 11, (14.0, 0.0), (12.0, 0.0))
out12 = tick(tac, sa, m, 12, (14.0, 0.0), (12.0, 0.0))
check("the unit stands after the cancel: no kick before GAL2B_GUARD_S, at t=12 tac.kick (the executor sends its own "
      "order again), no GAL2b line", out10 == out11 == out12 == [] and UID in tac.kick, (tac.kick, out10, out12))
out13 = tick(tac, sa, m, 13, (14.0, 0.0), (12.0, 0.0))
check("t=13 the GAL1 watch starts again from the gallery position then",
      m["watch"][UID]["t"] == 13 and m["watch"][UID]["p"] == (12.0, 0.0), m["watch"][UID])
# the gallery stays, the unit walks back to the staging line on its own order: let go, no guard reaction
outs = [tick(tac, sa, m, t, (14.0, -3.0 * (t - 13)), (12.0, 0.0)) for t in range(14, 44)]
check("no second withdraw or cancel line in 30 s (its own walk after the kick is no withdraw)",
      not any(o for o in outs) and not has(tac, "still withdrawing"), outs)
check("result line 'GAL2b: A1.5 let go of gallery v5 by withdraw' with the GAL1 line",
      has(tac, "GAL2b: A1.5 let go of gallery v5 by withdraw") and has(tac, "GAL1: A1.5 let go of gallery v5"), tac.logs)

# ---------------------------------------------------------------- 3. still holds after the withdraw
print("--- 3. still holds after the withdraw: GAL1 goes on, no second withdraw")
tac, sa, m = scene()
for t in (8, 9, 10, 11, 12, 13):
    tick(tac, sa, m, t, (12.0, 0.0), (10.0, 0.0))
lines = []
for t in range(14, 35):
    lines += tick(tac, sa, m, t, (12.0 - 2 * (t - 13), 0.0), (10.0 - 2 * (t - 13), 0.0))
check("log 'GAL2b: A1.5 still holds gallery v5 after withdraw'",
      has(tac, "GAL2b: A1.5 still holds gallery v5 after withdraw"), tac.logs)
check("then the GAL1 drop line again (2 of 3), never a second withdraw (one try per crew)",
      "o=A1.5,drop" in lines and not any("withdraw" in l for l in lines), lines)

# ---------------------------------------------------------------- 4. guard: still withdrawing after the cancel
print("--- 4. guard: the unit runs on after the cancel")
tac, sa, m = scene()
tick(tac, sa, m, 8, (12.0, 0.0), (10.0, 0.0))
tick(tac, sa, m, 9, (12.0, -5.0), (10.0, 0.0))
tick(tac, sa, m, 10, (12.0, -10.0), (10.0, 0.0))
tick(tac, sa, m, 11, (12.0, -16.0), (10.0, 0.0))
out12 = tick(tac, sa, m, 12, (12.0, -22.0), (10.0, 0.0))
check("3 s after the cancel 17 m on: the cancel order again, no kick, log 'GAL2b: A1.5 still withdrawing'",
      out12 == ["o=A1.5,move,12.0,-22.0,walk"] and UID not in tac.kick and has(tac, "GAL2b: A1.5 still withdrawing"),
      (out12, tac.kick, tac.logs))
z, n = -22.0, 0
for t in range(13, 40):
    z -= 6.0
    n += sum("move" in l for l in tick(tac, sa, m, t, (12.0, z), (10.0, 0.0)))
check("at most GAL2B_RECANCEL cancel orders again, then 'keeps withdrawing' and the kick anyway",
      n + 1 == GW.GAL2B_RECANCEL and has(tac, "GAL2b: A1.5 keeps withdrawing") and UID in tac.kick,
      (n, tac.kick, tac.logs[-3:]))

# ---------------------------------------------------------------- 5. no withdraw: cap, switch, hands_off, gone
print("--- 5. no withdraw without cap withdraw, with the switch off, for a game AI unit; gone unit")
tac, sa, m = scene(caps=("drop",))
out8 = tick(tac, sa, m, 8, (12.0, 0.0), (10.0, 0.0))
check("no cap withdraw: the GAL1 drop line again as before", out8 == ["o=A1.5,drop"] and not has(tac, "GAL2b"),
      (out8, tac.logs))
GW.GAL2B_ON = False
try:
    tac, sa, m = scene()
    out8 = tick(tac, sa, m, 8, (12.0, 0.0), (10.0, 0.0))
    out9 = tick(tac, sa, m, 9, (12.0, 0.0), (10.0, 0.0))
    check("switch off: the old GAL1 behaviour (drop line again, no GAL2b state or log)",
          out8 == ["o=A1.5,drop"] and out9 == [] and getattr(sa, "gal2b", None) is None and not has(tac, "GAL2b"),
          (out8, out9, tac.logs))
finally:
    GW.GAL2B_ON = True
tac, sa, m = scene()
tac.hands_off.add(UID)
out8 = tick(tac, sa, m, 8, (12.0, 0.0), (10.0, 0.0))
check("a unit in tac.hands_off (the game AI keeps it) gets no withdraw", not has(tac, "GAL2b") and
      not any("withdraw" in l for l in GD.lines(tac)), tac.logs)
tac, sa, m = scene()
tick(tac, sa, m, 8, (12.0, 0.0), (10.0, 0.0))
out9 = tick(tac, sa, m, 9, (12.0, 0.0), (10.0, 0.0), own=False)
out10 = tick(tac, sa, m, 10, (12.0, 0.0), (10.0, 0.0), own=False)
check("unit not in this tick's state (stale position): the cancel still goes out to its last known place, "
      "next tick 'is gone after the cancel'", out9 == ["o=A1.5,move,12.0,0.0,walk"] and UID not in tac.hands_off
      and out10 == [] and has(tac, "GAL2b: A1.5 is gone after the cancel"), (out9, out10, tac.logs))

# ---------------------------------------------------------------- 6. without cap drop: watch from SE2's free, withdraw
print("--- 6. bridge without cap drop: the crew is watched at an open gate and gets the withdraw")
tac, sa, m = Tac(caps=("withdraw",)), None, None
sa = SA(tac)
sa.open_gates = {"gate 1"}
se2 = {"gal": {5: {"i": 5, "uid": UID, "state": "push", "off": 3.0}}}
own = {UID: {"id": UID, "x": 3.0, "z": 0.0}}
veh = {5: {"x": 0.0, "z": 0.0}}
tac.tick = 5
r = GD._step(sa, se2, {"tick": 5, "vehicles": veh}, [], own, lambda *a: None, 5, lambda *a: None, lambda *a: None)
m = sa.gal1
check("GD._step returns False (SE2 frees as before) and GAL2b watches the crew",
      r is False and UID in m["watch"] and has(tac, "GAL2b: A1.5 holds gallery v5 and the bridge has no drop call"),
      (r, m["watch"], tac.logs))
out13 = tick(tac, sa, m, 13, (13.0, 0.0), (10.0, 0.0))
check("8 s later the gallery moved with it: the withdraw line", out13 == ["o=A1.5,withdraw"], out13)
sa.open_gates = set()
tac2 = Tac(caps=("withdraw",))
sa2 = SA(tac2)
sa2.docked = {21: {"since": 3, "by": "A1.2"}}
GD._step(sa2, {"gal": {5: {"i": 5, "uid": UID, "state": "push", "off": 3.0}}}, {"tick": 5, "vehicles": veh}, [], own,
         lambda *a: None, 5, lambda *a: None, lambda *a: None)
check("without cap drop a docked ladder alone (SE2 keeps pushing) starts no watch",
      not sa2.gal1["watch"] and not has(tac2, "GAL2b"), (sa2.gal1["watch"], tac2.logs))

# ---------------------------------------------------------------- 7. robustness
print("--- 7. never raises")
try:
    GW.tick(object(), {"lines": []})
    GW.tick(Tac(), None)
    ok = GD.lines(object()) == []
except Exception as e:  # noqa
    ok = False
check("tick and lines with a broken tactician do not raise", ok)

if fails:
    print("RESULT gal2b: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT gal2b: OK (0 errors)")
