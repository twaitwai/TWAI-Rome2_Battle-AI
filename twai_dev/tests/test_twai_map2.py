"""test_twai_map2.py - MAP2: the TERR2 battle map with the tiles' hf detail and a frame search before a drop
(twai_map2.py). Synthetic rasters for the search, and the logged unit heights of the 04.12. to 07.12. game tests
(testdata/map2_samples.json) against the installed game's main_emperor map (those checks pass as SKIP without it).
Start: python twai_dev\\tests\\test_twai_map2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import shutil
import sys
import tempfile

import numpy as np

import twai_battlemap as BM
import twai_map2 as MP
import twai_paths
import twai_tactics as T
import twai_terrground as TG

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(twai_paths.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
CASES = json.load(open(os.path.join(HERE, "testdata", "map2_samples.json")))["cases"]
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


try:
    GD = twai_paths.game_dir()
    HAVE_GAME = bool(GD) and BM.read_window(GD, "main_emperor", 698.0, 758.0)[0] is not None
except Exception:  # noqa: BLE001
    GD, HAVE_GAME = None, False


def game_check(name, fn):
    if not HAVE_GAME:
        print("PASS  %s  (SKIP: no installed game with main_emperor)" % name)
        return
    ok, info = fn()
    check(name, ok, info)


def plan_of(px, py):
    return {"folder": "main_emperor", "px": float(px), "py": float(py), "half": BM.MAP_HALF_M, "source": "save",
            "type": "land_normal"}


_BUILT = {}


def mapp(px, py):
    k = (px, py)
    if k not in _BUILT:
        tile, frame, why = MP.build(GD, plan_of(px, py), BM.MAP_HALF_M, BM.MAP_CELL_M)
        _BUILT[k] = (tile, frame)
    return _BUILT[k]


def rms_of(m, pts):
    return MP._fit(m[0], m[1], pts)


def lf_only(c, part="early"):
    w, _why = BM.read_window(GD, "main_emperor", c["px"], c["py"], BM.MAP_HALF_M)
    t, f = BM.build(w[0], w[1], w[2], c["px"], c["py"])
    return rms_of((t, f), c[part])


class Live:
    def __init__(self, pts):
        self.pts = [tuple(p) for p in pts]

    def samples(self):
        return list(self.pts)


class BT:
    def __init__(self, pts):
        self.live = Live(pts)


class Tac:
    def __init__(self, logs):
        self.log = logs.append
        self.game_dir = GD


def attached(tac, m, plan):
    d = {"state": "attached", "tick": 0, "plan": plan, "map": m, "mx4": True, "mx5": True}
    tac.__dict__["terr2"] = d
    tac.tr1_game = m
    return d


# ---------------------------------------------------------------- 1-5 search logic (synthetic, no game)
check("1 switch MAP2_ON on; a guess needs a tighter rms than the live check",
      MP.MAP2_ON is True and MP.GUESS_RMS_M < MP.CHECK_RMS_M < BM.CHECK_RMS_M and MP.GUESS_MIN_CELLS >= BM.CHECK_MIN_CELLS,
      (MP.MAP2_ON, MP.GUESS_RMS_M))
x1, z1 = MP.transform(np.array([10.0]), np.array([0.0]), (1, 0, 0.0, 0.0))
x2, z2 = MP.transform(np.array([10.0]), np.array([5.0]), (0, 1, 8.0, -16.0))
check("2 transform: a quarter turn takes east to north; mirror then shift", (round(float(x1[0]), 6), round(float(z1[0]), 6))
      == (0.0, 10.0) and (float(x2[0]), float(z2[0])) == (-2.0, -11.0), (x1, z1, x2, z2))
rng = np.random.default_rng(7)
CELL, HALF = 8.0, 400.0
H = HALF + MP.SEARCH_M
n2 = int(round(2 * H / CELL))
g = np.linspace(-3, 3, n2)
GX, GZ = np.meshgrid(g, g)
RS = 300.0 + 20.0 * np.sin(1.7 * GX + 0.4) * np.cos(1.1 * GZ - 0.3) + 6.0 * GX + 3.0 * GZ ** 2
TT = (1, 1, 64.0, -40.0)
P = rng.uniform(-300, 300, (40, 2))
mx, mz = MP.transform(P[:, 0], P[:, 1], TT)
PTS = [(float(a), float(b), float(h)) for a, b, h in zip(P[:, 0], P[:, 1], MP.lookup(RS, H, CELL, mx, mz))]
found = MP.search(RS, H, CELL, PTS)
best, why = MP.pick(found)
check("3 synthetic map: the search finds turn, mirror and shift (rms 0) and picks it",
      best is not None and best[2] == TT and best[0] < 0.01, (found[:2], why))
flat = np.full((n2, n2), 50.0)
FLATP = [(x, z, 50.0 + float(rng.normal(0, 0.3))) for x, z, _h in PTS[:10]]
fb, fwhy = MP.pick(MP.search(flat, H, CELL, FLATP))
check("4 flat ground: no clear frame -> no guess", fb is None, fwhy)
few, wfew = MP.pick(MP.search(RS, H, CELL, PTS[:4]))
edge, wedge = MP.pick([(0.5, 30, (0, 0, MP.SEARCH_M, 0.0)), (5.0, 30, (1, 0, 0.0, 0.0))])
check("5 too few live cells or a frame at the search edge -> no guess", few is None and "cells" in wfew and edge is None
      and "edge" in wedge, (wfew, wedge))

# ---------------------------------------------------------------- 6-13 the game tests' heights (installed game)
DROPPED = ("dropped_185149", "marginal_114542c", "dropped_191928")
ATT = ("attached_b1", "attached_b2", "attached_b3_hill")
game_check("6 root cause: LF alone misses the dropped battles (rms over 8 m in the live check window)",
           lambda: (all(lf_only(CASES[k])[0] > 6.0 for k in DROPPED) and lf_only(CASES["dropped_191928"])[0] > 8.0,
                    [round(lf_only(CASES[k])[0], 1) for k in DROPPED]))
for i, k in enumerate(DROPPED + ("unchecked_114542d",)):
    game_check("%d %s: LF + tile hf fits the logged heights (early and all cells under 1.5 m)" % (7 + i, k),
               lambda k=k: (max(rms_of(mapp(CASES[k]["px"], CASES[k]["py"]), CASES[k][p])[0]
                                for p in ("early", "all") if CASES[k][p]) < 1.5,
                            [rms_of(mapp(CASES[k]["px"], CASES[k]["py"]), CASES[k][p]) for p in ("early", "all")]))
game_check("11 the attached battles still fit (under 1.5 m) and the tile detail covers the maps (share over 0.8)",
           lambda: (all(rms_of(mapp(CASES[k]["px"], CASES[k]["py"]), CASES[k][p])[0] < 1.5 for k in ATT
                        for p in ("early", "all")) and all(mapp(CASES[k]["px"], CASES[k]["py"])[0].map2["share"] > 0.8
                                                           for k in ATT + DROPPED),
                    [round(rms_of(mapp(CASES[k]["px"], CASES[k]["py"]), CASES[k]["all"])[0], 2) for k in ATT]))


def no_false_fit():
    out = []
    for k, (px, py) in (("wrong_settlement_185149", (None, None)), ("dropped_191928", (600, 622)), ("attached_b1", (670, 700)),
                        ("unknown_114542a", (None, None))):
        c = CASES[k]
        m = mapp(*(px and (px, py) or (c["px"], c["py"])))
        for p in ("early", "all"):
            if c[p]:
                r = rms_of(m, c[p])[0]
                b, why = MP.pick(MP.search(m[0].map2["R"], m[0].map2["H"], BM.MAP_CELL_M, c[p]))
                out.append((k, p, round(r, 1), b is None, why))
    return all(r > BM.CHECK_RMS_M and none for _k, _p, r, none, _w in out), out


game_check("12 a wrong map (settlement battle on the defender rule, other places' heights, the unknown 11:53 battle) "
           "still fails the check and the search finds no frame", no_false_fit)


def rescue_case():
    c = CASES["dropped_191928"]
    plan = plan_of(c["px"] + 0.5, c["py"])       # the centre 128 m east of the true one
    m = MP.build(GD, plan, BM.MAP_HALF_M, BM.MAP_CELL_M)[:2]
    logs = []
    tac = Tac(logs)
    tac.tr1 = BT(c["all"])
    d = attached(tac, m, plan)
    BM._update(tac, {"tick": 20})
    g = d.get("map2") or {}
    rms = rms_of(tac.tr1_game, c["all"])[0] if tac.tr1_game else None
    return tac, d, logs, g, rms, m


def t13():
    tac, d, logs, g, rms, m = rescue_case()
    ok = (d["state"] == "checked" and g.get("guess") and g["T"][:2] == (0, 0) and g["T"][2] == -128.0
          and abs(g["T"][3]) <= 8.0 and rms is not None and rms < 1.5 and tac.tr1_game is not m
          and "mx4" not in d and "mx5" not in d and any("MAP2: frame guessed" in s for s in logs)
          and not any("map dropped" in s for s in logs))
    return ok, (d["state"], g, rms, logs)


game_check("13 live check fails on a centre 128 m off: the search attaches the shifted frame as a guess, MX4 and MX5 "
           "run again", t13)


def t14():
    tac, d, logs, g, rms, m = rescue_case()
    c = CASES["dropped_191928"]
    MP.recheck(tac, d, c["all"], 20 + MP.RECHECK_TICKS - 1)
    early = list(logs)
    MP.recheck(tac, d, c["all"], 20 + MP.RECHECK_TICKS)
    ok1 = early == logs[:len(early)] and len(logs) == len(early) + 1 and "confirmed" in logs[-1] and not d["map2"]["guess"]
    tac2, d2, logs2, _g, _r, _m = rescue_case()
    bad = [(x, z, h + 30.0) for x, z, h in c["all"]]
    MP.recheck(tac2, d2, bad, 20 + MP.RECHECK_TICKS)
    ok2 = d2["state"] == "dropped" and tac2.__dict__.get("tr1_game") is None and "guessed frame dropped" in logs2[-1]
    return ok1 and ok2, (logs[-2:], logs2[-1:])


game_check("14 a guess is checked again after RECHECK_TICKS: confirmed with many cells, dropped when the heights "
           "disagree", t14)


def t15():
    c = CASES["marginal_114542c"]
    plan = plan_of(c["px"], c["py"])
    tile, frame = mapp(c["px"], c["py"])
    TG.attach(GD, plan, tile, frame)
    ident = np.array(tile.terr2c.codes).reshape(tile.h, tile.w)
    t0, f0 = MP.tile_for(tile.map2["R"], tile.map2["H"], 8.0, BM.MAP_HALF_M, (0, 0, 0.0, 0.0))
    MP._ground(GD, plan, t0, f0, (0, 0, 0.0, 0.0))
    t2, f2 = MP.tile_for(tile.map2["R"], tile.map2["H"], 8.0, BM.MAP_HALF_M, (2, 0, 0.0, 0.0))
    MP._ground(GD, plan, t2, f2, (2, 0, 0.0, 0.0))
    a0 = np.array(t0.terr2c.codes).reshape(t0.h, t0.w)
    a2 = np.array(t2.terr2c.codes).reshape(t2.h, t2.w)
    h0 = np.array(t0.height.vals).reshape(t0.h, t0.w)
    h2 = np.array(t2.height.vals).reshape(t2.h, t2.w)
    forest = int((a2 == 0).sum())
    return (np.array_equal(ident, a0) and np.array_equal(a2, a0[::-1, ::-1]) and np.allclose(h2, h0[::-1, ::-1])
            and forest > 0), (forest, int((ident != a0).sum()), int((a2 != a0[::-1, ::-1]).sum()))


game_check("15 TERR2c ground follows the frame: same codes as TERR2c on the save frame, turned with a half turn "
           "(forest included)", t15)


def t16():
    c = CASES["dropped_191928"]
    BM._MAPS.clear()
    MP.MAP2_ON = False
    try:
        m, _w = BM.load(GD, plan_of(c["px"], c["py"]))
        r_off = rms_of(m, c["early"])[0]
        no_raster = getattr(m[0], "map2", None) is None
        logs = []
        tac = Tac(logs)
        tac.tr1 = BT(c["early"])
        d = attached(tac, m, plan_of(c["px"], c["py"]))
        BM._update(tac, {"tick": 20})
        dropped = d["state"] == "dropped" and not any("MAP2" in s for s in logs) and "map dropped" in logs[-1]
    finally:
        MP.MAP2_ON = True
        BM._MAPS.clear()
    m2, _w = BM.load(GD, plan_of(c["px"], c["py"]))
    return no_raster and r_off > 8.0 and dropped and getattr(m2[0], "map2", None) is not None, (r_off, logs)


game_check("16 switch off: LF-only map as before (rms over 8 m here) and a failed check drops it without a search", t16)


def t17():
    c = CASES["dropped_191928"]
    plan = plan_of(c["px"], c["py"])
    m, _w = BM.load(GD, plan)
    logs = []
    tac = Tac(logs)
    tac.tr1 = BT(c["early"])
    d = attached(tac, m, plan)
    BM._update(tac, {"tick": 20})
    return d["state"] == "checked" and not d.get("map2") and "map attached" in logs[-1], logs


game_check("17 the dropped battle 20261207_191928 now attaches on the save frame (no guess needed)", t17)

def t20():
    import twai_terrainmap as TM
    out = []
    for k in ATT + DROPPED + ("unchecked_114542d",):
        L = TM.LiveHeights()
        for x, z, h in CASES[k]["early"]:
            L.add(x, z, h)
        out.append((k, round(rms_of(mapp(CASES[k]["px"], CASES[k]["py"]), L.samples())[0], 2)))
    c = CASES["dropped_191928"]
    L = TM.LiveHeights()
    for x, z, h in c["early"]:
        L.add(x, z, h)
    t, _f = MP.build(GD, plan_of(c["px"] + 0.5, c["py"]), BM.MAP_HALF_M, BM.MAP_CELL_M)[:2]
    b, why = MP.pick(MP.search(t.map2["R"], t.map2["H"], BM.MAP_CELL_M, L.samples()))
    return (all(r < MP.CHECK_RMS_M - 1.0 for _k, r in out) and b is not None and b[2][2] == -128.0), (out, b, why)


game_check("20 through the 20 m live cells (the runtime samples): true frames 1 m under the check, the 128 m shift "
           "still found", t20)

# ---------------------------------------------------------------- 18-19 full Tactician.step guard
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal", "text": "Field battle (test)."}
PRI, HAS = "Rom_Principes_Early_Allied", "Rom_Hastati_Early_Allied"


def army(truth):
    out = []
    for i in range(8):
        for side, z0 in (("A", 250.0), ("E", -200.0)):
            uid = "%s1.%d" % (side, i + 1)
            x, z = -150.0 + 40.0 * i, z0
            h = BM.map_height(truth[0], truth[1], x, z)
            out.append({"id": uid, "side": side, "type": HAS if i % 2 else PRI, "kind": "inf", "x": x, "z": z,
                        "bearing": 180.0 if side == "A" else 0.0, "men": 150, "routing": False, "moving": False,
                        "visible": True, "ammo": None, "general": i == 0, "width": 30.0, "hidden": False,
                        "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": h,
                        "ability": None})
    return out


def guard(on):
    c = CASES["dropped_191928"]
    truth = mapp(c["px"], c["py"])
    plan = plan_of(c["px"] + 0.5, c["py"])
    tmp = tempfile.mkdtemp(prefix="twai_map2_")
    logs = []
    MP.MAP2_ON = on
    err = None
    try:
        t = T.Tactician(DB, log=logs.append)
        t.battle = dict(FIELD)
        t.gabil.avail = {}
        t.gabil.known = True
        t.game_dir = tmp
        wrong = MP.build(GD, plan, BM.MAP_HALF_M, BM.MAP_CELL_M)[:2]
        d = attached(t, wrong, plan)
        d["tick"] = 1
        for k in range(1, 16):
            us = army(truth)
            t.step({"tick": k, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
                    "caps": None, "phase": "battle", "last_seq": None})
    except Exception as e:  # noqa: BLE001
        err = "%s: %s" % (type(e).__name__, e)
    finally:
        MP.MAP2_ON = True
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [s for s in logs if "MAP2 error" in s or "TERR2 error" in s or "TR1 error" in s]
    want = "MAP2: frame guessed" if on else "TERR2: map attached"
    return err is None and not bad and any(want in s for s in logs) and (on or not any("MAP2" in s for s in logs)), (err, bad, [s for s in logs if "MAP2" in s or "TERR2" in s])


game_check("18 Tactician.step, MAP2 on: no exception, the wrong centre is found as a guess", lambda: guard(True))
game_check("19 Tactician.step, MAP2 off: no exception, no search, the old 8 m check passes the 128 m frame as before",
           lambda: guard(False))

print("RESULT: %s (%d)" % ("OK" if not fails else "FAILED", len(fails)))
sys.exit(len(fails))
