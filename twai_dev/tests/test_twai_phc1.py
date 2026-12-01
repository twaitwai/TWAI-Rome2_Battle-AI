"""test_twai_phc1.py - PHC1: a calm NR1d phalanx hold ends with one melee attack, phalanx on (twai_phalclose.py).
Scenes from game test 20261130_151845 battle 1 (TWAI attacks), synthetic positions in metres (bearing 0 = facing +z):
- phase b (t=619-717): A1.2 (pike) held "phalanx holds in melee (NR1d)" 14 to 20 m from E1.2 for 100 s, lost 6 men;
  here A1.2 at (0, 0), E1.2 17 m in front, A1.3 and A1.6 beside it, no losses on either side.
- phase a (t=737/804): H2 sent A1.3 back to its line slot at contact, PH3 switched its phalanx off ("disengage").
- phase a (540-726): BA2 slot targets flipped every ~8 s.
Start: python twai_dev\\tests\\test_twai_phc1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_blocktarget as BT
import twai_exec as X
import twai_noretreat as NR
import twai_phalanx as PH
import twai_phalclose as PHC
import twai_phaltruth as PHT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, SWORD = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=25.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, e2=17.0, men2=200, extra=()):
    us = [unit("A1.2", PIKE, 0, 0, men2), unit("A1.3", PIKE, -27, 0, 200), unit("A1.6", PIKE, 27, 0, 200),
          unit("E1.2", SWORD, 0, e2, 120), unit("E1.7", SWORD, 30, 60, 120)] + list(extra)
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "attacker"}
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    return t


def held(t, st, since=600):
    """A1.2 held by NR1d since `since` (latch set the tick before), no losses on either side."""
    t._nr = {"pair": {}, "said": set(), "ph": {"A1.2": st["tick"] - 1}}
    for u in st["units"]:
        t.hist[u["id"]] = [(since, u["men"])]


SLOT = ("move", 0.0, -10.0, "walk", 0.0)   # the wall slot behind it (what the executor sends)


def run(t, ex, st, orders, t0, t1):
    """Gate each tick t0..t1 (the NR1d latch carried over); returns {tick: order of A1.2}."""
    out = {}
    for k in range(t0, t1 + 1):
        st["tick"] = k
        o = NR.gate(t, ex, st, orders)
        out[k] = o["A1.2"]
        ex.order_lines(st, o)
    return out


print("--- 1. B1 phase b: the calm NR1d hold ends with one melee attack")
logs = []
st = scene(640)
t, ex = tactician(logs), X.Executor()
held(t, st)
r = run(t, ex, st, {"A1.2": SLOT}, 640, 646)
check("1a: ticks 640-645 (calm under %d s): NR1d keep as before" % PHC.PHC1_CALM_S,
      all(r[k] == ("keep",) for k in range(640, 646)), r)
check("1b: tick 646 (no enemy within 8 m, no losses for 6 s): one melee attack on E1.2 in front",
      r[646] == ("attack", "E1.2", "melee"), r[646])
check("1c: log 'PHC1: A1.2 ends the NR1d hold' and status 'closes on E1.2 (PHC1)'",
      any(l.startswith("PHC1: A1.2 ends the NR1d hold") and "phalanx on" in l for l in logs)
      and ex.status.get("A1.2") == "closes on E1.2 (PHC1)", (logs, ex.status))
r2 = run(t, ex, st, {"A1.2": SLOT}, 647, 660)
check("1d: next ticks keep (the attack runs, no slot march, no second attack within %d s)" % PHC.PHC1_REARM_S,
      all(v == ("keep",) for v in r2.values()), r2)
r3 = run(t, ex, st, {"A1.2": SLOT}, 661, 661)
check("1e: still calm %d s later: the attack goes out again" % PHC.PHC1_REARM_S, r3[661] == ("attack", "E1.2", "melee"), r3)
check("1f: phalanx wish on within %d s of the attack, none after" % PHC.PHC1_ON_S,
      (PHC.wish(t, st["by_id"]["A1.2"], dict(st, tick=670)) or ("",))[0] == "on"
      and PHC.wish(t, st["by_id"]["A1.2"], dict(st, tick=661 + PHC.PHC1_ON_S + 1)) is None)

st = scene(640)
st["units"].append(unit("E1.9", SWORD, 20, 12, 40))
st["by_id"]["E1.9"] = st["units"][-1]
t, ex = tactician([]), X.Executor()
held(t, st)
r = run(t, ex, st, {"A1.2": ("attack", "E1.9", "melee")}, 640, 646)
check("1g: its own attack order on E1.9 in contact (PR1 pair) is the one sent (not the front pick)",
      r[646] == ("attack", "E1.9", "melee"), r)

print("--- 2. no closing attack while the melee is real or the value is bad")
st = scene(640, e2=6.0)
t, ex = tactician([]), X.Executor()
held(t, st)
r = run(t, ex, st, {"A1.2": SLOT}, 640, 650)
check("2a: enemy within %d m: NR1d keep, no PHC1 attack" % NR.NR_CLOSE_M, all(v == ("keep",) for v in r.values()), r)
st = scene(640)
t, ex = tactician([]), X.Executor()
held(t, st)
t.hist["A1.2"] = [(600, 210), (641, 205), (645, 200)]
r = run(t, ex, st, {"A1.2": SLOT}, 640, 648)
check("2b: own men lost in the last 6 s: keep", r[646] == ("keep",) and r[648] == ("keep",), r)
st = scene(640)
t, ex = tactician([]), X.Executor()
held(t, st)
t.hist["E1.2"] = [(600, 130), (643, 125), (645, 120)]
r = run(t, ex, st, {"A1.2": SLOT}, 640, 648)
check("2c: his men lost in the last 6 s (a fight goes on): keep", r[646] == ("keep",) and r[648] == ("keep",), r)
logs = []
st = scene(640, men2=15)
t, ex = tactician(logs), X.Executor()
held(t, st)
r = run(t, ex, st, {"A1.2": SLOT}, 640, 648)
check("2d: value under %.1f (15 men left): NR1d keep, logged once" % PHC.PHC1_MIN_R,
      all(v == ("keep",) for v in r.values())
      and sum(1 for l in logs if l.startswith("PHC1: A1.2 stays in the NR1d hold")) == 1, (r, logs))
PHC.PHC1_ON = False
try:
    st = scene(640)
    t, ex = tactician([]), X.Executor()
    held(t, st)
    r = run(t, ex, st, {"A1.2": SLOT}, 640, 650)
finally:
    PHC.PHC1_ON = True
check("2e: PHC1_ON off: the old endless NR1d keep", all(v == ("keep",) for v in r.values()), r)

print("--- 3. phase a: no PH3 disengage for a block member that keeps its slot")


def pull_twice(t, st, g):
    S = PH.state(t)
    PH._set(t, S, "A1.3", "on", None, None)
    u = st["by_id"]["A1.3"]
    foes = [st["by_id"]["E1.2"]]
    w = None
    for k in (700, 701):
        st["tick"] = k
        w = PHT.adjust(t, S, u, g, foes, st, "on", "x")
    return w


WALLG = {"task": "move", "name": "Line 1 pike wall", "to": [-27.0, -40.0], "units": ["A1.3"]}
st = scene(700)
st["by_id"]["E1.2"].update(x=-27.0, z=12.0)
t = tactician([])
t._pkw1 = {"members": {"A1.3", "A1.2", "A1.6"}, "phal": {"A1.3", "A1.2", "A1.6"}, "mt": 700}
w = pull_twice(t, st, WALLG)
check("3a: wall slot 40 m behind, his foot 12 m: the phalanx stays on (no 'pulls out')",
      w[0] != "off" and not str(w[1]).startswith(PHT.PULL), w)
st = scene(700)
st["by_id"]["E1.2"].update(x=-27.0, z=12.0)
t = tactician([])
t._pkw1 = {"members": {"A1.3", "A1.2", "A1.6"}, "phal": {"A1.3", "A1.2", "A1.6"}, "mt": 700}
w = pull_twice(t, st, dict(WALLG, name="Free flank A1.3"))
check("3b: the same move in another group (no slot of its own): pulls out, off as before (owner: off to pull out)",
      w[0] == "off" and str(w[1]).startswith(PHT.PULL), w)
check("3c: keeps_slot only for a block member in a 'Line 1...' move", PHC.keeps_slot(t, st["by_id"]["A1.3"], WALLG, st)
      and not PHC.keeps_slot(t, st["by_id"]["E1.2"], WALLG, st)
      and not PHC.keeps_slot(t, st["by_id"]["A1.3"], dict(WALLG, task="withdraw"), st))

print("--- 4. BA2 slot targets kept at least %d s" % PHC.PHC1_BA2_KEEP_S)


def ba2(t, st, tick):
    st["tick"] = tick
    block = [st["by_id"][x] for x in ("A1.3", "A1.2", "A1.6")]
    slot_lat = {"A1.3": -27.0, "A1.2": 0.0, "A1.6": 27.0}
    foes = [u for u in st["units"] if u["side"] == "E"]
    out = BT.assign(t, st, block, slot_lat, foes, 0.0, 90.0, (0.0, 0.0), (0.0, 1.0), (1.0, 0.0))
    return {k: v["id"] for k, v in (out or {}).items()}


logs = []
st = scene(540, e2=40.0)
st["by_id"]["E1.7"].update(x=27.0, z=40.0)
t = tactician(logs)
a0 = ba2(t, st, 540)
st["by_id"]["E1.2"].update(x=-8.0)    # E1.2 drifts left (still in A1.2's lane), E1.9 comes in at x=10: BA2 alone
st["units"].append(unit("E1.9", SWORD, 10, 40, 120))   # would re-pair A1.3-E1.2, A1.2-E1.9 (the 8 s flip)
st["by_id"]["E1.9"] = st["units"][-1]
a1 = ba2(t, st, 548)
check("4a: 8 s later the first targets stay (A1.2 on %s, A1.6 on %s)" % (a0.get("A1.2"), a0.get("A1.6")),
      a0.get("A1.2") == "E1.2" and a1.get("A1.2") == "E1.2" and a1.get("A1.6") == a0.get("A1.6"), (a0, a1))
check("4b: no two members on one enemy after the keep", len(set(a1.values())) == len(a1), a1)
check("4c: log 'PHC1: BA2 target of A1.2 stays E1.2'", any(l.startswith("PHC1: BA2 target of A1.2 stays E1.2")
                                                           for l in logs), [l for l in logs if "PHC1" in l or "BA2" in l])
a2 = ba2(t, st, 561)
check("4d: after %d s BA2 may change the pairing again" % PHC.PHC1_BA2_KEEP_S, a2.get("A1.2") == "E1.9", a2)
t2 = tactician([])
st = scene(540, e2=40.0)
st["by_id"]["E1.7"].update(x=27.0, z=40.0)
b0 = ba2(t2, st, 540)
st["by_id"]["E1.2"].update(routing=True)
b1 = ba2(t2, st, 545)
check("4e: a kept target that routs is dropped at once", b0.get("A1.2") == "E1.2" and b1.get("A1.2") != "E1.2", (b0, b1))
PHC.PHC1_ON = False
try:
    t3 = tactician([])
    st = scene(540, e2=40.0)
    st["by_id"]["E1.7"].update(x=27.0, z=40.0)
    c0 = ba2(t3, st, 540)
    st["by_id"]["E1.2"].update(x=-8.0)
    st["units"].append(unit("E1.9", SWORD, 10, 40, 120))
    st["by_id"]["E1.9"] = st["units"][-1]
    c1 = ba2(t3, st, 548)
finally:
    PHC.PHC1_ON = True
check("4f: PHC1 off: BA2 re-pairs at once (the old flip)", c1.get("A1.2") != c0.get("A1.2"), (c0, c1))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
