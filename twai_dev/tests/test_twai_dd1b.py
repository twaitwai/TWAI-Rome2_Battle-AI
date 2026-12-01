"""test_twai_dd1b.py - DD1 fix 22.11. (twai_detail.DD1_BLOCK_FIX_ON): the PHX1 phalanx block does not join the DD1
holding line while enemy foot is within ENGAGE_DIST of a block member. Game test 20261122_133832, battle 2: right after
"PR1: contact ... A1.2 - E1.7 (59 m)" DD1 put A1.2, A1.3, A1.6 into the holding line; the block walked about 100 m
sideways and attacked only at t=961. Synthetic field scenes (metres, types from twai_units.json); the PKW1 pass of the
last tick is given as tac._pkw1 (block_ids reads it). Start: python twai_dev\\tests\\test_twai_dd1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_detail as DD
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PKW.PKW1_ON = True
fails = []
COUNT = [0]

TYP = {"gen": ("Rom_General", "cav"), "hast": ("Rom_Hastati", "inf"), "eq": ("Rom_Equites", "cav")}


def check(name, ok, info=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, routing=False):
    t, kind = TYP[typ]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": DB.get(t).get("men") or 100, "routing": routing,
            "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": 20.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


ROLES = {"A1.1": "general", "A1.2": "line2", "A1.3": "line2", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1",
         "A1.7": "hammer_left", "A1.10": "reserve"}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.battle = {"kind": "field"}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def own():
    return [unit("A1.1", "gen", 0, -200), unit("A1.2", "hast", -20, 0), unit("A1.3", "hast", 2, 0),
            unit("A1.4", "hast", 40, 0), unit("A1.5", "hast", -60, 0), unit("A1.6", "hast", 80, 0),
            unit("A1.7", "eq", -130, -20), unit("A1.10", "eq", 0, -90)]


def far():
    return [unit("E1.%d" % i, "hast", -80 + 40 * i, 420) for i in range(6, 11)]


def block(t, k, ids=("A1.2", "A1.3"), age=1):
    t.__dict__["_pkw1"] = {"said": {}, "wait": set(), "bc": None, "claims": set(), "order": None, "tick": k - age,
                           "members": set(ids), "phal": set(ids), "mt": k - age}


def run(fix, near_units, blk=True, age=1, ids=("A1.2", "A1.3")):
    """_cands with the flag; returns (candidate ids, logs, tactician, state)."""
    old = DD.DD1_BLOCK_FIX_ON
    DD.DD1_BLOCK_FIX_ON = fix
    try:
        logs = []
        t = tactician(logs)
        st = scene(500, own() + near_units + far())
        if blk:
            block(t, 500, ids, age)
        c = [u["id"] for u, _r, _c in DD._cands(t, st, t.foes(st), set())]
        return c, logs, t, st
    finally:
        DD.DD1_BLOCK_FIX_ON = old


NEAR_FOOT = [unit("E1.7", "hast", -20, 59)]   # 59 m in front of the block (the PR1 contact pairing)
MSG = "DD1: the phalanx block (A1.2, A1.3) stays on the near enemy foot (E1.7 59 m): not in the holding line"

print("--- 1. candidates (_cands)")
c0, l0, _t, _s = run(False, NEAR_FOOT, blk=False)
c1, l1, t1, st1 = run(True, NEAR_FOOT)
check("1a enemy foot 59 m from the block: A1.2 and A1.3 are no candidates", "A1.2" not in c1 and "A1.3" not in c1, c1)
check("1b the other units stay candidates in the same order", c1 == [x for x in c0 if x not in ("A1.2", "A1.3")],
      (c0, c1))
check("1c log line once with the nearest enemy foot", l1.count(MSG) == 1, l1)
DD._cands(t1, st1, t1.foes(st1), set())
check("1d second call: no second log line", l1.count(MSG) == 1 and len([x for x in l1 if "phalanx block" in x]) == 1, l1)
c2, l2, _t, _s = run(True, [unit("E1.7", "hast", -10, 200)])
check("1e enemy foot 200 m away (beyond ENGAGE_DIST 90): block members allowed", "A1.2" in c2 and "A1.3" in c2
      and not any("phalanx block" in x for x in l2), (c2, l2))
c3, l3, _t, _s = run(True, [unit("E1.7", "eq", -10, 59)])
check("1f only enemy cavalry near: block members allowed", "A1.2" in c3 and "A1.3" in c3, c3)
c4, _l, _t, _s = run(True, [unit("E1.7", "hast", -10, 59, routing=True)])
check("1g routing enemy foot near: block members allowed", "A1.2" in c4 and "A1.3" in c4, c4)
import twai_pikewall as PKW  # noqa: E402
PKW.PH2_ON = False   # PH2 pin: the old 2-tick freshness (PH2 counts a pass 6 ticks old, test_twai_ph2)
c5, _l, _t, _s = run(True, NEAR_FOOT, age=5)
PKW.PH2_ON = True
check("1h PKW1 pass 5 ticks old (no block): block members allowed", "A1.2" in c5 and "A1.3" in c5, c5)
c6, l6, _t, _s = run(True, NEAR_FOOT, blk=False)
check("1i no PKW1 state: flag on = flag off", c6 == c0 and l6 == l0, (c6, c0))
c7, l7, _t, _s = run(False, NEAR_FOOT)
check("1j flag off with the block: identical to the old code, no log", c7 == c0 and l7 == l0, (c7, l7))
c8, _l, _t, _s = run(True, [unit("E1.7", "hast", 120, 40)], ids=("A1.6",))
check("1k enemy foot 49 m from A1.6 only (block A1.6): A1.6 skipped, A1.2, A1.3 stay", "A1.6" not in c8
      and "A1.2" in c8 and "A1.3" in c8, c8)


def split(fix, near_units, blk=True):
    old = DD.DD1_BLOCK_FIX_ON
    DD.DD1_BLOCK_FIX_ON = fix
    try:
        logs = []
        t = tactician(logs)
        st = scene(500, own() + near_units + far())
        if blk:
            block(t, 500)
        foes = t.foes(st)
        s = DD.state(t)
        fr = [e for e in foes if e["id"] in ("E1.6", "E1.7", "E1.8", "E1.9", "E1.10") and e["z"] > 300]
        own_ = [u for u in t.own(st) if not t.is_general(u)]
        oc = DD._c(own_)
        lead = min(fr, key=lambda e: DD._d(DD._p(e), oc))
        g = DD._split(t, st, s, foes, fr, lead, oc, 25.0, 1.0, set(), set(), 500)
        return (g or {}).get("units") or [], logs
    finally:
        DD.DD1_BLOCK_FIX_ON = old


NEAR2 = [unit("E2.1", "hast", -10, 59)]   # the near enemy foot (not of the far group E1.6..E1.10)
print("--- 2. holding line (_split)")
h0, hl0 = split(False, NEAR2)
h1, hl1 = split(True, NEAR2)
check("2a flag off: the line 2 block members go into the holding line (the game test bug)",
      "A1.2" in h0 and "A1.3" in h0, h0)
check("2b flag on: no block member in the holding line", "A1.2" not in h1 and "A1.3" not in h1, h1)
check("2c flag on: the holding line is still filled from the other units", len(h1) >= 2, h1)
check("2d flag on: 'holding line against the far group' lists no block member",
      not any(x.startswith("DD1: holding line against") and ("A1.2" in x or "A1.3" in x) for x in hl1), hl1)
h2, _hl = split(True, [unit("E2.1", "hast", -10, 250)])
check("2e no enemy foot near the block: holding line as with the flag off", h2 == split(False, [unit("E2.1", "hast", -10, 250)])[0], h2)

def split_then_near(fix):
    """Tick 500: holding line formed with no enemy foot near the block; tick 501: enemy foot 59 m in front of it."""
    old = DD.DD1_BLOCK_FIX_ON
    DD.DD1_BLOCK_FIX_ON = fix
    try:
        logs = []
        t = tactician(logs)
        s = DD.state(t)
        out = []
        for k, nz in ((500, 250), (501, 59)):
            st = scene(k, own() + [unit("E2.1", "hast", -20, nz)] + far())
            block(t, k)
            foes = t.foes(st)
            fr = [e for e in foes if e["id"].startswith("E1.")]
            own_ = [u for u in t.own(st) if not t.is_general(u)]
            oc = DD._c(own_)
            lead = min(fr, key=lambda e: DD._d(DD._p(e), oc))
            g = DD._split(t, st, s, foes, fr, lead, oc, 25.0, 1.0, set(), set(), k)
            out.append(list((g or {}).get("units") or []))
        return out, logs
    finally:
        DD.DD1_BLOCK_FIX_ON = old


print("--- 3. block members already in the holding line (return round 1)")
(a0, b0), ll0 = split_then_near(False)
(a1, b1), ll1 = split_then_near(True)
LEFT = "DD1: the phalanx block (A1.2, A1.3) leaves the holding line: enemy foot E2.1 59 m in front"
check("3a in the line before the contact, then enemy foot 59 m: A1.2, A1.3 leave, log once",
      "A1.2" in a1 and "A1.3" in a1 and "A1.2" not in b1 and "A1.3" not in b1 and ll1.count(LEFT) == 1, (a1, b1, ll1))
check("3b the other holding line units stay", all(x in b1 for x in a1 if x not in ("A1.2", "A1.3")) and len(b1) >= 2,
      (a1, b1))
check("3c flag off: the block stays in the holding line, no log", a0 == a1 and "A1.2" in b0 and "A1.3" in b0
      and not any("phalanx block" in x for x in ll0), (a0, b0, ll0))

print("%d checks, %d failed" % (COUNT[0], len(fails)))
raise SystemExit(len(fails))
