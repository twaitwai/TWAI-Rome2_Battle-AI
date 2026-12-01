"""test_twai_ph1b.py - PH1 fix 22.11. (twai_phalanx.PH1_BLOCK_FIX_ON): no phalanx speed evidence for PHX1 block
members and for units PKW1 or CO1 hold. Game test 20261122_133832: Tactician.abilities (PH1) runs before the late pass
(PKW1, CO1), so the group PH1 sees keeps its run flag and move job while the wall halts the unit; "Phalanx: A1.3 seen
on (1.3 m/s, run 2.50 m/s)" was followed at once by "off (marches 75 m)" (39 readings, 62 toggle lines for 3 units).
Scene: testdata/ph1_state_t667.txt as test_twai_ph1.py (A1.6 GAR_Gre_Citizen_Militia, key dylans_test_2, factor 0.55).
Start: python twai_dev\\tests\\test_twai_ph1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_phalanx as PH
import twai_pikewall as PKW
import twai_tactics as T
import twai_phaltruth as PHT
PHT.PH3_ON = False   # PH3 pin (owner 23.11.: phalanx stays on when running or charging): the old speed reading is checked here
PHT.PH4_ON = False   # PH4 pin (owner 23.11.: latch near his foot): the old march-off and rally guess are checked here

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(TD, "ph1_state_t667.txt"), "r", encoding="utf-8") as f:
    TEXT = f.read()
KEY = "dylans_test_2"
T.PHALANX2_ON = True
PKW.PKW1_ON = True
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def scene(tick):
    st = X.parse_state(TEXT)
    st["tick"] = tick
    return st


def tactician(logs, kind="land"):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": kind, "ai": "defender"}
    return t


def call(t, st, uid, g, foes=()):
    u = st["by_id"][uid]
    keys = set(DB.get(u["type"]).get("active_abilities") or [])
    out = []
    PH.unit(t, u, g, keys, list(foes), st, out)
    return out


def march(t, st, uid, v, t0, t1):
    u = st["by_id"][uid]
    x0 = u["x"] - v * (t1 - t0)
    t.siege_motion.h[uid] = [(k, x0 + v * (k - t0), u["z"], u.get("alt")) for k in range(t0, t1 + 1)][-40:]


def block(t, k, ids, wait=()):
    """The PKW1 pass of tick k - 1 (it runs after Tactician.abilities): block members and waiting pikes."""
    t.__dict__["_pkw1"] = {"said": {}, "wait": set(wait), "bc": None, "claims": set(), "order": None,
                           "tick": k - 1, "members": set(ids), "phal": set(ids), "mt": k - 1}


def co1(t, k, wait):
    t.__dict__["_co1"] = {"tick": k - 1, "wait": set(wait), "said": {}}


G_WALK = {"task": "move", "to": [60.0, 78.0], "run": False}   # A1.6 walks 100 m east, no enemy within 40 m
G_RUN = {"task": "move", "to": [60.0, 78.0], "run": True}


def walk(fix, setup=None, uid="A1.6", ticks=(700, 710, 714), v=0.72, g=G_WALK, kind="land"):
    """The P2 walk of test_twai_ph1 (two slow readings). Returns (sent lines, logs, PH1 state)."""
    old = PH.PH1_BLOCK_FIX_ON
    PH.PH1_BLOCK_FIX_ON = fix
    try:
        logs = []
        t = tactician(logs, kind)
        sent = []
        for k in ticks:
            st = scene(k)
            st["by_id"][uid]["x"] = -40.0 + v * (k - ticks[0])
            march(t, st, uid, v, k - 20, k)
            if setup:
                setup(t, k)
            sent += call(t, st, uid, g)
        return sent, logs, PH.state(t)
    finally:
        PH.PH1_BLOCK_FIX_ON = old


print("--- 1. the old behaviour (flag off): a slow walk reads 'on', then the march toggles it off")
s0, l0, S0 = walk(False, lambda t, k: block(t, k, {"A1.6"}))
check("1a flag off, block member: 'seen on' and one off toggle (the game test flicker)",
      any(x.startswith("Phalanx: A1.6 seen on") for x in l0) and s0 == ["o=A1.6,ability,%s" % KEY], (s0, l0))

print("--- 2. block member (flag on)")
s1, l1, S1 = walk(True, lambda t, k: block(t, k, {"A1.6"}))
check("2a no 'seen' reading for the block member", not any("seen" in x for x in l1), l1)
check("2b no toggle line", s1 == [], s1)
check("2c belief stays off (battle start)", S1.belief.get("A1.6") == "off", S1.belief)
check("2d no evidence state kept (job and reads empty)", "A1.6" not in S1.job and "A1.6" not in S1.reads,
      (S1.job, S1.reads))
check("2e log once: 'PH1: A1.6 is in the phalanx block: no speed evidence while the wall waits'",
      l1.count("PH1: A1.6 is in the phalanx block: no speed evidence while the wall waits") == 1, l1)
s2, l2, _S = walk(True, lambda t, k: block(t, k, {"A1.6"}), v=1.3, g=G_RUN)
check("2f run order 1.3 m/s (PKW1 walks the wall): no reading, no toggle (14:05:54 A1.3)",
      s2 == [] and not any("seen" in x for x in l2), (s2, l2))

print("--- 3. units PKW1 or CO1 hold")
s3, l3, _S = walk(True, lambda t, k: co1(t, k, {"A1.6"}))
check("3a CO1 holds A1.6 (not in the block): no reading, no toggle", s3 == [] and not any("seen" in x for x in l3),
      (s3, l3))
check("3b CO1 log once", l3.count("PH1: A1.6 is held by CO1: no speed evidence while it waits") == 1, l3)
s4, l4, _S = walk(True, lambda t, k: t.__dict__.__setitem__("_pkw1", {"tick": k - 1, "wait": {"A1.6"}, "mt": None}))
check("3c PKW1 wait without a fresh block pass: no reading", s4 == [] and not any("seen" in x for x in l4), (s4, l4))
PKW.PH2_ON = False   # PH2 pin: the old 2-tick freshness (PH2 counts a pass PKW1_FRESH_TICKS old, see test_twai_ph2)
s5, l5, _S = walk(True, lambda t, k: co1(t, k - 5, {"A1.6"}))
PKW.PH2_ON = True
check("3d a CO1 pass 6 ticks old does not count: reading and toggle as before", s5 == s0
      and any(x.startswith("Phalanx: A1.6 seen on") for x in l5), (s5, l5))


print("--- 4. 20 ticks of wait and walk")


def wait_walk(fix):
    old = PH.PH1_BLOCK_FIX_ON
    PH.PH1_BLOCK_FIX_ON = fix
    try:
        logs, sent = [], []
        t = tactician(logs)
        x = -40.0
        hist = []
        for k in range(700, 741):
            moving = (k // 5) % 2 == 0   # 5 s walk at 1.3 m/s, 5 s wait (PKW1 halts it) ...
            x += 1.3 if moving else 0.0
            hist.append((k, x, 78.0, None))
            st = scene(k)
            st["by_id"]["A1.6"]["x"] = x
            t.siege_motion.h["A1.6"] = hist[-40:]
            block(t, k, {"A1.6"}, wait=() if moving else {"A1.6"})
            sent += call(t, st, "A1.6", G_RUN)   # ... while the pre-PKW1 group keeps the run job
        return sent, logs
    finally:
        PH.PH1_BLOCK_FIX_ON = old


w0, wl0 = wait_walk(False)
w1, wl1 = wait_walk(True)
check("4a flag off: the wait and walk reads 'on' (0.65 m/s of run 2.5) at least once", any("seen on" in x for x in wl0),
      wl0)
check("4b flag on: no toggle over 40 ticks of wait and walk", w1 == [], w1)
check("4c flag on: no 'seen' line", not any("seen" in x for x in wl1), wl1)

print("--- 5. non-block units and the siege unchanged")
s6, l6, _S = walk(True, lambda t, k: block(t, k, {"A1.3"}))
s6b, l6b, _S = walk(False, lambda t, k: block(t, k, {"A1.3"}))
check("5a A1.6 not in the block (A1.3 is): reading and toggle as with the flag off", s6 == s6b == s0 and l6 == l6b
      and any(x.startswith("Phalanx: A1.6 seen on") for x in l6), (s6, l6, l6b))
s7, l7, _S = walk(True)
s8, l8, _S = walk(False)
check("5b no PKW1/CO1 state: flag on = flag off", s7 == s8 and l7 == l8, (s7, l7, l8))
s9, l9, _S = walk(True, lambda t, k: block(t, k, {"A1.6"}), kind="siege")
s10, l10, _S = walk(False, lambda t, k: block(t, k, {"A1.6"}), kind="siege")
check("5c siege with stale PKW1 state: flag on = flag off (no PH1 fix line)", s9 == s10 and l9 == l10
      and not any(x.startswith("PH1:") for x in l9), (l9, l10))
check("5d flag off with the block: no 'PH1:' line", not any(x.startswith("PH1:") for x in l0), l0)

print("%d checks, %d failed" % (18, len(fails)))
raise SystemExit(len(fails))
