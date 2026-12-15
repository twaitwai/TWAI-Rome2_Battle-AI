"""test_twai_lnd1k.py - LND1 fix 08.12. (10) (owner game test 20261208_204318, walled port city, TWAI defends: "the ships
first did not go to the harbour, then stood around in the harbour").
1. The first sail order took both ships 400 m WEST, away from their water point (277, 287); they stood 60 s at (-280, 644)
   unseen by Z13z11b's 40 s still window: twai_landing.sail_watch (hook in Tactician.ship_handover's sail stage) sends a
   ship that sails away over a back point, re-sails a ship that stands still, hands a ship that stands still near its
   water point over at once.
2. The landing probe started 687 m off the water point after the 150 s timeout: no probe farther than LND1_PROBE_NEAR_M
   while the sail stage has time (LND1_SAIL_TOTAL_S).
3. Pull guard N=1 false alarms (A1.2: a new street cav target, it stood still; A1.7: a passed street knot on its way):
   pull_real counts a drift only when the unit really walked away since the guard window opened; the real pulls of
   20261208_180118 and 20261208_154932 still count.
4. Way C retries LND1_PROBE_RETRY_N times after an army pull.
Start: python twai_dev\\tests\\test_twai_lnd1k.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_RULEB_ON = False   # LND1 fix 13.12.: these checks pin the old pull guard (rule B has its own test, test_twai_lnd1rb.py)
import twai_tactics as T  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


OFF, Q, LAND = (277.0, 287.0), (252.0, 211.0), (264.0, 176.0)   # A1.17 in 20261208_204318
START = (134.0, 655.0)


def ship(x, z):
    return PF.un("A1.17", "3c_Aux_Archers", x, z, kind="ship")


def foe():
    return PF.un("E1.2", "Rom_Hastati", 600.0, -400.0, kind="inf")


def new_tac():
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.ship_hand["A1.17"] = {"stage": "sail", "t": 1, "q": Q, "off": OFF, "land": LAND, "p0": START, "chk": 1,
                            "pc": START, "n": 0, "far": 0.0, "up": 0}
    return t, lg


def sail(path, ticks, t=None, lg=None, hook=None):
    """path(k, t) -> ship position at tick k. Runs Tactician.ship_handover alone. Returns (t, logs, {tick: lines})."""
    if t is None:
        t, lg = new_tac()
    out = {}
    for k in range(1, ticks + 1):
        t.extra_lines = []
        if hook:
            hook(t, k)
        p = path(k, t)
        t.ship_handover(PF.mkst([ship(*p), foe()], k))
        out[k] = list(t.extra_lines)
    return t, lg, out


def first(out, word):
    return next((k for k in sorted(out) if any(word in x for x in out[k])), None)


def moves_to(out, k):
    for x in out.get(k, ()):
        f = x[2:].split(",")
        if f[0] == "A1.17" and f[1] == "move":
            return float(f[2]), float(f[3])
    return None


# ---- 1. the west drift of 20261208_204318: back point east of the start, then the water point --------------------
def west(k, t):
    """12 s turning at the start, then 5.5 m/s west (as the trace), until a back order comes; then towards it."""
    w = (t.ship_hand["A1.17"].get("sw") or {})
    via = w.get("via")
    if via is not None:
        here = west.pos
        dd = d(here, via)
        st = min(dd, 8.0)
        west.pos = (here[0] + (via[0] - here[0]) / dd * st, here[1] + (via[1] - here[1]) / dd * st) if dd > 0 else via
        return west.pos
    if west.back:
        return west.pos
    west.pos = START if k <= 12 else (START[0] - 5.5 * (k - 12), START[1] + 0.2 * (k - 12))
    return west.pos


west.pos, west.back = START, False
t1, lg1, o1 = sail(west, 90)
j1 = t1.ship_hand["A1.17"]
check("first sail order (Z13z11b) goes to the water point", moves_to(o1, 1) == OFF, o1.get(1))
kv = next((k for k in sorted(o1) if k > 1 and moves_to(o1, k)), None)
via = moves_to(o1, kv) if kv else None
check("a ship that sails away from its water point gets a new order before 40 s", kv is not None and kv <= 40, kv)
check("the new leg goes over a back point east of its start (against the west course)",
      via is not None and via[0] > START[0] + 100 and abs(d(via, START) - LND.LND1_SAIL_BACK_M) < 5, via)
kw = next((k for k in sorted(o1) if kv and k > kv and moves_to(o1, k) == OFF), None)
check("at the back point the water point order goes out again", kw is not None, [(k, o1[k]) for k in o1 if o1[k]][:6])
check("no landing probe while it sails round", first(o1, ",land,") is None and j1["stage"] == "sail", j1["stage"])

# ---- 1b. it then stands still 99 m short (the water point is not reachable): handed over at once, probe near --------
STUCK = (368.0, 326.0)
west.pos, west.back = START, False
t2, lg2, o2 = sail(lambda k, t: west(k, t) if k <= 90 else STUCK, 140)
kl = first(o2, ",land,")
j2 = t2.ship_hand["A1.17"]
check("a ship that stands still 99 m from its water point is handed over (landing probe)",
      kl is not None and j2["stage"] == "self", (kl, j2["stage"]))
check("... after the still time, not before", kl is not None and 91 + LND.LND1_SAIL_STILL_S <= kl <= 91 + 3 *
      LND.LND1_SAIL_STILL_S, kl)

# ---- 2. stuck far off (-280, 644): re-sail, no probe -----------------------------------------------------------------
FAR = (-280.0, 644.0)
t3, lg3, o3 = sail(lambda k, t: FAR, 60)
ks = [k for k in sorted(o3) if k > 1 and moves_to(o3, k) == OFF]
check("a ship that stands still 660 m off sails again to its water point", bool(ks), [(k, o3[k]) for k in o3 if o3[k]])
check("log: stands still, sails again (re-sail)", any("stands still" in x and "sails again" in x for x in lg3),
      [x for x in lg3 if "LND1s" in x][:2])
check("no landing probe 660 m off", first(o3, ",land,") is None and t3.ship_hand["A1.17"]["stage"] == "sail")


# ---- 2b. far at the 150 s timeout but on its way: it sails on; the probe only at the total cap -------------------------
def slow(k, t):
    a = (-600.0, 900.0)
    f = min(1.0, 1.2 * k / d(a, OFF))
    return (a[0] + (OFF[0] - a[0]) * f, a[1] + (OFF[1] - a[1]) * f)


t4, lg4, o4 = sail(slow, T.SHIP_SAIL_MAX_S + 20)
check("150 s timeout far off the water point: no landing probe, it sails on",
      first(o4, ",land,") is None and t4.ship_hand["A1.17"]["stage"] == "sail", t4.ship_hand["A1.17"]["stage"])
t4, lg4, o4 = sail(slow, LND.LND1_SAIL_TOTAL_S + 5, *new_tac())
kp = first(o4, ",land,")
check("after LND1_SAIL_TOTAL_S the old hand-over comes (bounded)", kp is not None and kp <= LND.LND1_SAIL_TOTAL_S + 5
      and kp >= T.SHIP_SAIL_MAX_S + LND.LND1_SAIL_MORE_S, kp)

# ---- 2c. a held ship (keeps distance) stands on purpose: no re-sail ---------------------------------------------------
t5, lg5, o5 = sail(lambda k, t: FAR, 60,
                   hook=lambda t, k: t.ship_hand["A1.17"].update(hold=1) if k == 3 else None)
check("a held ship (fix (7)) gets no re-sail", not any(moves_to(o5, k) for k in o5 if k > 1),
      [(k, o5[k]) for k in o5 if o5[k]][:3])

# ---- 2d. switch off: the old flow (probe 660 m off after 150 s) ------------------------------------------------------
LND.LND1_SAIL_ON = False
try:
    t6, lg6, o6 = sail(lambda k, t: START if k <= 5 else FAR, T.SHIP_SAIL_MAX_S + 5)
finally:
    LND.LND1_SAIL_ON = True
check("LND1_SAIL_ON off: the old timeout hands over far off (as in the game test)",
      first(o6, ",land,") is not None and not any("LND1s: ship A1.17 stands still" in x for x in lg6))


# ---- 3. pull guard: false alarms of 20261208_204318 ignored, real pulls still count ----------------------------------
def guard(p0, now, msgs, enemies=()):
    t, lg = new_tac()
    s = LND.state(t)
    j = t.ship_hand["A1.17"]
    j["stage"] = "self"
    j["own"] = {"step": "probe", "t": 1, "t0": 1, "p": FAR}
    st0 = PF.mkst([ship(*FAR)] + [PF.un(u, "Rom_Hastati", x, z, kind="inf") for u, (x, z) in p0.items()], 10)
    t.extra_lines = []
    LND._plan_start(t, st0, st0["by_id"]["A1.17"], j, j["own"], "test")
    units = [ship(*FAR)] + [PF.un(u, "Rom_Hastati", x, z, kind="inf") for u, (x, z) in now.items()]
    units += [PF.un("E1.%d" % (i + 2), "Rom_Hastati", x, z, kind="inf") for i, (x, z) in enumerate(enemies)]
    LND.drift_seen(t, PF.mkst(units, 14), msgs)
    return t, lg, s


t7, lg7, s7 = guard({"A1.2": (99, 34)}, {"A1.2": (99, 33)}, ["A1.2 60 m from (120, 90) after 56 m"])
check("window start keeps where the land units stood (not the ship)", s7.get("p0", {}).get("A1.2") == (99.0, 34.0)
      and "A1.17" not in s7.get("p0", {}), s7.get("p0"))
check("A1.2 (new street cav target, stood still) is no pull", "A1.2" not in (s7.get("drift") or {}),
      s7.get("drift"))
check("log: the guard ignores the drift, moved only", any("ignores the drift of A1.2" in x and "moved only" in x
                                                         for x in lg7), [x for x in lg7 if "LND1p" in x][-1:])
t8, lg8, s8 = guard({"A1.7": (-40, -76)}, {"A1.7": (29, -6)}, ["A1.7 63 m from (-4, -59) after 43 m"])
check("A1.7 (passed street knot, on its way to its slot) is no pull", "A1.7" not in (s8.get("drift") or {}),
      [x for x in lg8 if "LND1p" in x][-1:])
t9, lg9, s9 = guard({"A1.4": (50, 50)}, {"A1.4": (110, 50)}, ["A1.4 70 m from (0, 50) after 50 m"],
                    enemies=[(0, 50)])
check("a drift from an attack target (an enemy) is no pull", "A1.4" not in (s9.get("drift") or {}))
p0 = {"A1.1": (45, -170), "A1.13": (70, -175), "A1.14": (62, -161)}
now = {"A1.1": (-17, -145), "A1.13": (25, -154), "A1.14": (10, -150)}
t10, lg10, s10 = guard(p0, now, ["A1.1 71 m from (50, -170) after 43 m", "A1.13 53 m from (70, -175) after 47 m",
                                 "A1.14 54 m from (60, -160) after 42 m"])
check("real pull 20261208_180118 (A1.1, A1.13, A1.14) still counts",
      set(s10.get("drift") or {}) == {"A1.1", "A1.13", "A1.14"}, s10.get("drift"))
t11, lg11, s11 = guard({"A1.9": (135, 90), "A1.1": (45, -169)}, {"A1.9": (96, 108), "A1.1": (10, -150)},
                       ["A1.9 74 m from (159, 70) after 43 m", "A1.1 46 m from (50, -170) after 41 m"])
check("real pull 20261208_154932 (A1.9, A1.1 near the 40 m edge) still counts",
      set(s11.get("drift") or {}) == {"A1.9", "A1.1"}, (s11.get("drift"), [x for x in lg11 if "ignores" in x]))
t12, lg12, s12 = guard({"A1.2": (99, 34)}, {"A1.2": (99, 33)}, ["A1.2 60 m from (120, 90) after 56 m"])
LND.drift_seen(t12, {"tick": 15}, ["A1.3 60 m from (0, 0) after 45 m"])
check("no unit in the state (old callers): the drift counts as before", "A1.3" in (s12.get("drift") or {}))
LND.LND1_PULL_STRICT_ON = False
try:
    t13, lg13, s13 = guard({"A1.2": (99, 34)}, {"A1.2": (99, 33)}, ["A1.2 60 m from (120, 90) after 56 m"])
finally:
    LND.LND1_PULL_STRICT_ON = True
check("LND1_PULL_STRICT_ON off: the old count", "A1.2" in (s13.get("drift") or {}))
# a unit routs inside the window, rallies 150 m off, walks back past a street knot near its old slot: no pull
t15, lg15, s15 = guard({"A1.5": (0, 0)}, {"A1.5": (0, 0)}, [])
s15["drift"] = {}
for k, (pp, rout) in ((11, ((0, -150), True)), (12, ((0, -150), False))):
    u5 = PF.un("A1.5", "Rom_Hastati", pp[0], pp[1], kind="inf")
    u5["routing"] = rout
    LND.pull_check(t15, PF.mkst([ship(*FAR), u5], k))
LND.drift_seen(t15, PF.mkst([ship(*FAR), PF.un("A1.5", "Rom_Hastati", 60, 45, kind="inf")], 14),
               ["A1.5 60 m from (20, 0) after 42 m"])
check("routed in the window, rallied, walks back past a knot: its start is the rally point, no pull",
      s15["p0"].get("A1.5") == (0.0, -150.0) and "A1.5" not in (s15.get("drift") or {}), (s15["p0"], s15.get("drift")))


# ---- 4. way C retries LND1_PROBE_RETRY_N times after an army pull -------------------------------------------------
def pull_round(t, s, k):
    j = t.ship_hand["A1.17"]
    j["own"].update(step="planner")
    s["plan_t0"], s["plan_until"] = k - 5, k + 20
    s["drift"] = {"A1.1": k}
    t.extra_lines = []
    LND.pull_check(t, PF.mkst([ship(*FAR)], k))


t14, lg14, s14 = guard(p0, p0, [])
rounds = []
for r in range(LND.LND1_PROBE_RETRY_N + 1):
    pull_round(t14, s14, 100 + 100 * r)
    rounds.append(bool(s14.get("pulled")))
check("way C: %d retries after a pull, then no more planner" % LND.LND1_PROBE_RETRY_N,
      rounds == [False] * LND.LND1_PROBE_RETRY_N + [True], (rounds, [x for x in lg14 if "army pulled" in x]))

print("\nRESULT lnd1k: %d failures" % len(fails))
sys.exit(len(fails))
