"""test_twai_vil2g.py - VIL2g: a village map tie is broken by the live unit heights (twai_vilheight).
Consentia (session 20261206_185149, the AI attacks the player's village): live height minus campaign ground equals
the building h of the true layout (roman_minor_city_a = greek_minor_city_c). The tick 6 deployment heights and the
campaign ground under each unit are in testdata/vil2g_consentia.json (numbers only). The campaign ground reader
(twai_vilheight.ground) is replaced by those numbers; the resume save is a temporary file and twai_battlemap.battle_setup
is replaced: the real save in APPDATA is never read. Needs the map dump (twai_karten); without it the replay checks
pass empty.
Start: python twai_dev\\tests\\test_twai_vil2g.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import shutil
import tempfile
import time

import twai_battlefield as BF
import twai_battlemap as BM
import twai_giveup as GU
import twai_paths as P
import twai_tactics as T
import twai_terrain as TT
import twai_village as V
import twai_vilheight as H
import twai_vilmove as VM

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (H.VIL2G_ON, V.VIL2E_ON, V.VIL2D_ON, V.VIL2D_RESUME, V.VIL1B_FILE, VM.VIL2F_ON)
TMP = tempfile.mkdtemp(prefix="twai_vil2g_")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")
V.VIL2D_RESUME = os.path.join(TMP, "resume")             # never the real resume save
PB = os.path.join(TMP, BM.PREBATTLE)
CONS = "20261206_185149_consentia"
DEP = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))[CONS]
ROWS = json.load(open(os.path.join(HERE, "testdata", "vil2g_consentia.json"), encoding="utf-8"))["rows"]
GROUND = {(round(x, 1), round(z, 1)): g for x, z, _a, g in ROWS}
ALT = {(round(x, 1), round(z, 1)): a for x, z, a, _g in ROWS}
SETUP = {"v": None}
REAL_SETUP, REAL_GROUND = BM.battle_setup, H.ground
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def fake_ground(gd, setup, xs, zs):
    """The campaign ground of the test data, only with a save share (as the real reader)."""
    if not isinstance(setup, dict) or not setup.get("share"):
        return None
    return [GROUND.get((round(x, 1), round(z, 1)), 558.8) for x, z in zip(xs, zs)]


def save(main, share=(0.3445, 0.5414)):
    for p, age in ((PB, 60.0), (V.VIL2D_RESUME, 30.0)):
        with open(p, "w", encoding="utf-8") as f:
            f.write("x\n")
        t = time.time() - age
        os.utime(p, (t, t))
    SETUP["v"] = {"folder": "main_emperor", "share": share, "type": "settlement_unfortified", "main": main}


def unit(r, alt=True):
    uid, typ, kind, men, x, z = r
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 90.0 if uid[0] == "A" else 270.0, "men": men, "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    if alt:
        u["alt"] = ALT[(round(x, 1), round(z, 1))]
    return u


def scene(alt=True):
    us = [unit(r, alt) for r in DEP["units"]]
    st = {"tick": 6, "phase": "deploy", "buildings": {}, "units": us, "by_id": {u["id"]: u for u in us}}
    d = [(u["x"], u["z"]) for u in us if u["side"] == "E"]        # the AI attacks: the player (E) holds the village
    a = [(u["x"], u["z"]) for u in us if u["side"] == "A"]
    return st, d, a


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified", "text": "x"}
    t.game_dir = TMP
    GU.profile(t)
    return t, logs


def live_pick(main, alt=True, share=(0.3445, 0.5414)):
    save(main, share)
    st, _d, _a = scene(alt)
    t, logs = tactician()
    V.model(t, st)
    for _i in range(800):
        if isinstance(V.state(t).get("load"), dict):
            break
        time.sleep(0.02)
    V.model(t, st)
    return t, logs, V.state(t).get("load") or {}, st


def name(r):
    m = r.get("model") if isinstance(r, dict) else r
    return m.tile.split("/")[-1] if m is not None else None


class Fake:
    """A layout with buildings only near a few units (too few to be scored)."""
    def __init__(self, pts):
        self.tile, self.size = "fake_minor_city_z", "minor_z"
        self.city = type("C", (), {"buildings": [{"x": (x + 1024.0) / 2.0, "y": (1024.0 - z) / 2.0, "h": 3.0}
                                                 for x, z in pts for _k in range(3)]})()


try:
    KARTEN = P.data_path(P.game_dir(), "twai_karten")
    REAL = [V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN)]
except Exception:  # noqa
    REAL = []
BY = {m.tile.split("/")[-1]: m for m in REAL}
TT.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None
BM.battle_setup = lambda path: SETUP["v"]
H.ground = fake_ground
PTS = [(x, z, a - g) for x, z, a, g in ROWS]
LIVE = [(x, z, a) for x, z, a, _g in ROWS]
GREEN = "greek_minor_city_c"
LAY = V.layout(BY[GREEN]) if GREEN in BY else None


def refine(fam, live=LIVE, setup=None, region=None, mem=None, r=None):
    st, d, a = scene()
    r = r or V.choose(REAL, d, a, None, None, V.block_centre(d), fam)
    H.refine(r, REAL, live, {"share": (0.3, 0.5), "folder": "main_emperor"} if setup is None else setup, TMP, fam,
             d, a, region, mem)
    return r


try:
    # ------------------------------------------------------------ 1. switch and pure rule
    check("switch: VIL2G_ON default True, values as the brief (6 units, 20 m, relief 2 m, offset 3 m)",
          DEFAULTS[0] is True and H.VIL2G_UNITS == 6 and H.VIL2G_R_M == 20.0 and H.VIL2G_RELIEF_M == 2.0
          and H.VIL2G_OFFSET_M == 3.0 and H.VIL2G_CORR == 0.9, DEFAULTS)
    st, d, a = scene()
    cn = H.candidates(REAL, d, a, None)
    check("Consentia candidates without a culture: barbarian_c, greek_c (= roman_a layout), egyptian_c",
          not REAL or sorted(name(c) for c in cn) == ["barbarian_minor_city_c", "egyptian_minor_city_c", GREEN],
          [name(c) for c in cn])
    mt, txt = H.decide(cn, PTS)
    check("decide: greek_c layout matches (8 units, corr 0.97, slope 0.94, rms 0.67), barbarian_c out by offset "
          "8.3 m, egyptian_c out by corr -0.68",
          not REAL or (mt and mt["lay"] == V.layout(BY["roman_minor_city_a"]) and "corr 0.97" in txt
                       and "barbarian_minor_city_c minor_c (offset 8.3 m)" in txt
                       and "egyptian_minor_city_c minor_c (corr -0.68)" in txt), txt)

    # ------------------------------------------------------------ 2. refine on the loader result
    r0 = refine(None)
    check("Consentia, no culture: greek_c taken from the heights, not sure (VIL2e cannot agree), one VIL2g line",
          not REAL or (name(r0) == GREEN and r0["sure"] is None and "VIL2g: greek_minor_city_c" in r0["text"]
                       and r0.get("vil2g", "").startswith("VIL2g: village map greek_minor_city_c")
                       and "not sure" in r0["vil2g"]), (name(r0), r0.get("vil2g")))
    mem = os.path.join(TMP, "_mem.json")
    rh = refine("greek|egyptian", region="emp_italia_cosentia", mem=mem)
    check("Consentia, Hellenistic (greek 3.50 vs egyptian 3.40 tied): greek_c sure 'heights', remembered for the "
          "region, VIL2f candidates pruned to the greek layout",
          not REAL or (name(rh) == GREEN and rh["sure"] == "heights" and "remembered for the region" in rh["vil2g"]
                       and V.recall(mem, "emp_italia_cosentia")["tile"].endswith(GREEN)
                       and [c["lay"] for c in rh["vil2f"]["cands"]] == [LAY]), (name(rh), rh.get("vil2g")))
    rr = refine("roman")
    check("Consentia, Roman: one layout in play (roman_a, unsure lead 0.57): VIL2g silent, pick unchanged",
          not REAL or (name(rr) == "roman_minor_city_a" and rr["sure"] is None and "vil2g" not in rr), rr.get("vil2g"))
    rb = V.choose(REAL, d, a, None, None, V.block_centre(d), None)
    if REAL:
        rb["model"] = BY["barbarian_minor_city_c"]
    refine(None, r=rb)
    check("an unsure pick already set (barbarian_c): never overturned, only the note 'heights disagree'",
          not REAL or (name(rb) == "barbarian_minor_city_c" and rb["sure"] is None
                       and rb.get("vil2g", "").startswith("VIL2g: the heights disagree with the pick")), rb.get("vil2g"))
    rs = V.choose(REAL, d, a, None, None, V.block_centre(d), None)
    rs["sure"] = "deployment"
    refine(None, r=rs)
    check("a sure pick: VIL2g never runs", rs["model"] is None and "vil2g" not in rs, rs.get("vil2g"))

    # ------------------------------------------------------------ 3. silent cases
    flat = [(x, z, g + 4.5) for x, z, _a, g in ROWS]
    rf = refine(None, live=flat)
    check("flat live heights (every unit 4.5 m over the ground): silent, no map (heights never confirm a flat map)",
          rf["model"] is None and "vil2g" not in rf, rf.get("vil2g"))
    if REAL:   # drop 3 of the 8 units near the greek buildings: 5 left, below VIL2G_UNITS
        hs = H._houses(BY[GREEN])
        ni = [k for k, (x, z, _a) in enumerate(LIVE)
              if sum(math.hypot(hx - x, hz - z) <= H.VIL2G_R_M for hx, hz, _h in hs) >= H.VIL2G_HOUSES]
        few = [p_ for k, p_ in enumerate(LIVE) if k not in ni[:3]]
    else:
        few = LIVE
    sc = H.score(BY[GREEN], [(x, z, al - GROUND[(round(x, 1), round(z, 1))]) for x, z, al in few]) if REAL else {}
    rfw = refine(None, live=few)
    check("too few units near the buildings (%s of the greek layout): silent" % sc.get("n"),
          not REAL or (sc.get("n", 9) < H.VIL2G_UNITS and rfw["model"] is None and "vil2g" not in rfw),
          (sc, rfw.get("vil2g")))
    noise = [(x, z, g + 0.3 * math.sin(7.0 * k)) for k, (x, z, _a, g) in enumerate(ROWS)]
    ramp = [(x, z, g + 0.02 * x + 0.3 * math.cos(5.0 * k)) for k, (x, z, _a, g) in enumerate(ROWS)]
    rn, rp = refine(None, live=noise), refine(None, live=ramp)
    check("field controls (synthetic: open ground with 0.3 m noise, a 2 % ramp): silent, no map",
          rn["model"] is None and rp["model"] is None and "vil2g" not in rn and "vil2g" not in rp,
          (rn.get("vil2g"), rp.get("vil2g")))
    H.VIL2G_ON = False
    roff = refine("greek|egyptian")
    H.VIL2G_ON = True
    check("switch off: the old result (Hellenistic tie, no map, both layouts left for VIL2f)",
          roff["model"] is None and "vil2g" not in roff
          and (not REAL or len(roff["vil2f"]["cands"]) == 2), roff.get("vil2g"))
    rl, rn2 = refine(None, live=[]), refine(None, setup={"share": None, "folder": "main_emperor"})
    check("no live heights, or a save without share: silent, no map",
          rl["model"] is None and rn2["model"] is None and "vil2g" not in rl and "vil2g" not in rn2)
    check("real ground reader: no setup, no share, no folder or no game folder gives None (no file read)",
          REAL_GROUND(TMP, None, [0], [0]) is None and REAL_GROUND(TMP, {"share": None, "folder": "x"}, [0], [0]) is None
          and REAL_GROUND(TMP, {"share": (0.3, 0.5)}, [0], [0]) is None
          and REAL_GROUND(None, {"share": (0.3, 0.5), "folder": "x"}, [0], [0]) is None)
    if REAL:
        fk = Fake([(x, z) for x, z, _r in PTS[10:13]])
        cf = [{"model": BY[GREEN], "lay": LAY, "points": 3.5}, {"model": fk, "lay": "fake", "points": 3.4}]
        mf, tf_ = H.decide(cf, PTS)
    check("a rival with too few units near its buildings cannot be scored: it stays, silent",
          not REAL or (mf is None and tf_ == "more than one layout left"), tf_ if REAL else "")

    # ------------------------------------------------------------ 4. live: model() with the save
    tg, lg, ldg, _s = live_pick("level1_rom_Hellenistic")
    check("live Hellenistic: battle_setup_type passes share and folder, the loader takes greek_c sure 'heights' and "
          "logs 'VIL1: village map picked' plus one 'VIL2g: village map greek_minor_city_c' line",
          not REAL or (V.state(tg)["vil2d"].get("share") and V.state(tg)["vil2d"].get("folder") == "main_emperor"
                       and name(ldg) == GREEN and ldg["sure"] == "heights"
                       and any(x.startswith("VIL1: village map picked greek_minor_city_c") for x in lg)
                       and sum(x.startswith("VIL2g: village map greek_minor_city_c") for x in lg) == 1),
          (name(ldg), [x for x in lg if x.startswith(("VIL1", "VIL2"))]))
    tn, ln_, ldn, _s = live_pick("level1_rom_Hellenistic", alt=False)
    check("live without unit heights (alt): the old tie, no map, no VIL2g line",
          ldn.get("model") is None and not any(x.startswith("VIL2g") for x in ln_), ldn.get("text"))
    ts, ls, lds, _s = live_pick("level1_rom_Hellenistic", share=None)
    check("live with a save without share: the old tie, no map, no VIL2g line",
          lds.get("model") is None and not any(x.startswith("VIL2g") for x in ls), lds.get("text"))
    tr, lr, ldr, _s = live_pick("level1_rom_Roman")
    check("live Roman: roman_minor_city_a as VIL2e picks it, no VIL2g line",
          not REAL or (name(ldr) == "roman_minor_city_a" and not any(x.startswith("VIL2g") for x in lr)),
          [x for x in lr if x.startswith(("VIL1", "VIL2"))])

    # ------------------------------------------------------------ 5. full Tactician.step (KNOWN_FIXES guard)
    got = {}
    for on in (True, False):
        H.VIL2G_ON = on
        tf, lf, ldf, stf = live_pick("level1_rom_Hellenistic")
        tf.gabil.avail, tf.gabil.known = {}, True
        n_ex = 0
        for k, tick in enumerate((6, 10, 20, 24, 25, 26)):
            BF.check(tf, terrain_json={}, st=stf, game_dir=TMP, log=lf.append, pending=False, now=1000.0 + 2.0 * k)
            ex, _ab = tf.step(dict(stf, tick=tick, phase="deploy" if tick < 24 else "battle"))
            n_ex += 1 if ex else 0
        got[on] = (name(V.state(tf).get("model")), tf.battle.get("kind"), tf.battle.get("ai"), n_ex,
                   any(x.startswith("VIL2f error") or x.startswith("VIL2g error") for x in lf))
    H.VIL2G_ON = True
    check("full step Hellenistic: switch on greek_c, off no map; both keep the village (siege, attacker), give "
          "orders, no VIL2f or VIL2g error",
          not REAL or (got[True][0] == GREEN and got[False][0] is None
                       and all(g[1:3] == ("siege", "attacker") and g[3] >= 1 and not g[4] for g in got.values())), got)
finally:
    BM.battle_setup, H.ground = REAL_SETUP, REAL_GROUND
    H.VIL2G_ON, V.VIL2E_ON, V.VIL2D_ON, V.VIL2D_RESUME, V.VIL1B_FILE, VM.VIL2F_ON = DEFAULTS
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
