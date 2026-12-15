"""test_twai_vil2d.py - VIL2d: a village whose map stays unsure is still a village for the sally check (SO1).
Replays of session 20261206_185149 (testdata/vil2d_deployments.json): Consentia (19:19, the AI attacks the player's
village; two different layouts tie 3.51 to 3.50, the garrison block 88 m from the nearest capture point, SO1 played a
field battle "AI defends") and Beneventum (18:57, the player attacks, the pick ran on spawn positions, the game's battle
setup said land_normal: a real open-ground sally). The three Arretium sallies of 30.11. (testdata/vil2_deployments.json)
stay field battles. The resume save is a temporary file and twai_battlemap.battle_setup is replaced: the real save in
APPDATA is never read. Needs the map dump (twai_karten) for the replays; without it those checks pass empty.
Start: python twai_dev\\tests\\test_twai_vil2d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import itertools
import json
import math
import os
import shutil
import tempfile
import time

import twai_battlefield as BF
BF.SO1R_ON = False   # SO1 fix 15.12.: this test is about the old attacker/defender flip of a sally (see test_twai_so1r.py for the kept role)
import twai_battlemap as BM
import twai_giveup as GU
import twai_paths as P
import twai_tactics as T
import twai_terrain as TT
import twai_village as V

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (V.VIL2D_ON, V.VIL2D_FIT2, V.VIL2D_TYPES, V.VIL2D_RESUME)
TMP = tempfile.mkdtemp(prefix="twai_vil2d_")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")        # absolute: os.path.join(karten, it) gives this temp file
V.VIL2D_RESUME = os.path.join(TMP, "resume")             # never the real resume save
PB = os.path.join(TMP, BM.PREBATTLE)
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))
OLD = json.load(open(os.path.join(HERE, "testdata", "vil2_deployments.json"), encoding="utf-8"))
SETUP = {"v": None, "calls": 0}
REAL_SETUP = BM.battle_setup
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def fake_setup(path):
    SETUP["calls"] += 1
    if SETUP["v"] == "raise":
        raise ValueError("COMPRESSED_DATA not found")
    return SETUP["v"]


def save(kind, pb_age=60.0, rs_age=30.0):
    """The prebattle file and the resume save of the temp game folder; kind: battle type of the save, None: no setup."""
    for p, age in ((PB, pb_age), (V.VIL2D_RESUME, rs_age)):
        if age is None:
            if os.path.exists(p):
                os.remove(p)
            continue
        with open(p, "w", encoding="utf-8") as f:
            f.write("x\n")
        t = time.time() - age
        os.utime(p, (t, t))
    SETUP["v"] = kind if kind in (None, "raise") else {"folder": "main_emperor", "share": (0.34, 0.54), "type": kind}


def unit(uid, x, z, typ="Rom_Principes_Early_Allied", kind="inf", men=150):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 90.0 if uid[0] == "A" else 270.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def replay(key, gmen=None):
    """(state, defenders, attackers, ai) of a logged battle; the defenders are the side that holds the village."""
    b = DATA.get(key) or OLD[key]
    ai = b["ai"]
    dside = "A" if ai == "defender" else "E"
    if "units" in b:
        us = []
        for r in b["units"]:
            if len(r) == 6:
                men = gmen if (gmen and r[0][0] == "E") else r[3]
                us.append(unit(r[0], r[4], r[5], typ=r[1], kind=r[2], men=men))
            else:
                us.append(unit(r[0], r[1], r[2]))
    else:
        us = [unit("%s1.%d" % (dside, i + 1), x, z) for i, (x, z) in enumerate(b["defenders"])]
        oside = "E" if dside == "A" else "A"
        us += [unit("%s1.%d" % (oside, i + 1), x, z) for i, (x, z) in enumerate(b["attackers"])]
    st = {"tick": 6, "phase": "deploy", "buildings": {}, "units": us}
    st["by_id"] = {u["id"]: u for u in us}
    d = [(u["x"], u["z"]) for u in us if u["side"] == dside]
    a = [(u["x"], u["z"]) for u in us if u["side"] != dside]
    return st, d, a, ai


def tactician(ai):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": ai, "battle_type": "settlement_unfortified", "text": "x"}
    t.game_dir = TMP
    GU.profile(t)
    return t, logs


def sally(key, on, kind="settlement_unfortified", gmen=None, **ages):
    """The sally check of a replay as in the game: the deployment pick (as the loader gives it), then BF.check every
    2 s until decided (the save is read in its thread between the checks). (tac, logs, first check result, st)."""
    save(kind, **ages)
    V.VIL2D_ON = on
    st, d, a, ai = replay(key, gmen)
    t, logs = tactician(ai)
    V.state(t)["load"] = V.choose(REAL, d, a, None, None, V.defender_block(t, d))
    first = "-"
    for k in range(6):
        BF.check(t, terrain_json={}, st=st, game_dir=TMP, log=logs.append, pending=False, now=1000.0 + 2.0 * k)
        if first == "-":
            first = BF.decision(t)
        for _i in range(200):
            if isinstance(V.state(t).get("vil2d"), dict) or V.state(t).get("vil2d") is None:
                break
            time.sleep(0.01)
        if BF.decision(t):
            break
    return t, logs, first, st


def house_cells(m, cell=4.0):
    s = set()
    for (x0, x1, z0, z1, poly) in m.houses:
        for i in range(int(math.floor(x0 / cell)), int(math.floor(x1 / cell)) + 1):
            for j in range(int(math.floor(z0 / cell)), int(math.floor(z1 / cell)) + 1):
                if V._pip((i + 0.5) * cell, (j + 0.5) * cell, poly):
                    s.add((i, j))
    return s


def gaps_matched(a, b, tol=20.0):
    pa, pb = [g["pt"] for g in a.gaps], [g["pt"] for g in b.gaps]
    return (sum(1 for p in pa if pb and min(V._d(p, q) for q in pb) <= tol),
            sum(1 for p in pb if pa and min(V._d(p, q) for q in pa) <= tol))


try:
    KARTEN = P.data_path(P.game_dir(), "twai_karten")
    REAL = [V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN)]
except Exception:  # noqa
    REAL = []
BY = {m.tile.split("/")[-1]: m for m in REAL}
TT.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None   # no city or terrain map of this battle
BM.battle_setup = fake_setup
CONS, BENE = "20261206_185149_consentia", "20261206_185149_beneventum"

try:
    # ------------------------------------------------------------ 1. switch, equivalent layouts
    check("switches: VIL2D_ON and VIL2D_FIT2 default True, settlement types 'settlement_', the real resume save path "
          "by default", DEFAULTS == (True, True, ("settlement_",), None), DEFAULTS)
    cells = {k: house_cells(m) for k, m in BY.items()}
    bad = []
    for x, y in itertools.combinations(sorted(BY), 2):
        iou = len(cells[x] & cells[y]) / float(len(cells[x] | cells[y]) or 1)
        ga, gb = gaps_matched(BY[x], BY[y])
        copy = iou >= 0.5 and ga >= 0.8 * len(BY[x].gaps) and gb >= 0.8 * len(BY[y].gaps)
        if copy != (V.layout(BY[x]) == V.layout(BY[y])) or (not copy and iou > 0.3):
            bad.append((x, y, round(iou, 2), ga, gb))
    check("Q1: layout() already folds every copy: over all %d map pairs the layout key is equal exactly when the houses "
          "overlap by 0.5 or more and 80 %% of the gaps have a partner within 20 m; every other pair overlaps 0.3 or "
          "less"
          % (len(BY) * (len(BY) - 1) // 2), not REAL or (len(BY) == 28 and not bad), bad)

    # ------------------------------------------------------------ 2. Consentia: two different villages tie
    st, d, a, _ = replay(CONS)
    V.VIL2D_ON = False
    r0 = V.choose(REAL, d, a, None, None, V.block_centre(d))
    V.VIL2D_ON = True
    check("Consentia replay (heights log tick 6), switch off: exactly the logged line (barbarian_minor_city_c 3.51, "
          "next greek_minor_city_c 3.50, too close, no map)",
          not REAL or (r0["model"] is None and ("not found: " + r0["text"] + " (28 minor maps checked)")
                       in DATA[CONS]["logged"]), r0.get("text"))
    bc, gc = BY.get("barbarian_minor_city_c"), BY.get("greek_minor_city_c")
    iou = (len(cells["barbarian_minor_city_c"] & cells["greek_minor_city_c"])
           / float(len(cells["barbarian_minor_city_c"] | cells["greek_minor_city_c"]))) if REAL else 0.0
    check("Q1 Consentia: the tie is between two different villages (capture points 145 m apart, houses overlap 0.14, "
          "no gap within 20 m of a gap of the other)",
          not REAL or (round(V._d(bc.plaza, gc.plaza)) == 145 and round(iou, 2) == 0.14
                       and gaps_matched(bc, gc) == (0, 0)), (iou, gaps_matched(bc, gc) if REAL else None))
    blk = V.block_centre(d)
    ok_maps = [m for m in REAL if V.rules_ok(V.fit(m, d, a), need_zone=True)]
    near = min([V._d(blk, m.plaza) for m in ok_maps] or [0.0]) if blk else None
    pm = BY.get("persian_minor_port_a")
    check("Q2 Consentia: the player's 11 garrison units stand as one block (centre about (168,-193)), but the nearest "
          "capture point of a map that passes the pick rules is 88 m away (over VIL2_PZ_R 45 m), VIL2's tie break "
          "cannot act; the only one within 45 m (persian_minor_port_a, 44 m) puts 38 %% of the units in houses",
          blk is not None and len(d) == 11 and abs(blk[0] - 167.9) < 1 and abs(blk[1] + 193.4) < 1
          and (not REAL or (round(near) == 88 and "VIL2 defender block" not in r0["text"]
                            and round(V._d(blk, pm.plaza)) == 44 and round(V.fit(pm, d, a)[3], 2) == 0.38)),
          (blk, near))
    r1 = V.choose(REAL, d, a, None, None, V.block_centre(d))
    check("Consentia: both best layouts pass the pick rules with their zones (fit2 barbarian_minor_city_c, "
          "greek_minor_city_c), the pick itself stays 'no map'",
          not REAL or (r1["model"] is None and r1["fit2"] == ("barbarian_minor_city_c minor_c", "greek_minor_city_c minor_c")),
          r1.get("fit2"))

    # ------------------------------------------------------------ 3. Consentia through the sally check
    t0, l0, _f, _s = sally(CONS, False)
    check("Consentia, switch off: today's result: field battle 'AI defends' / 'you defend' (the logged lines)",
          not REAL or (t0.battle.get("kind") == "field" and t0.battle.get("ai") == "defender"
                       and any(x.startswith("Sally out") and x.endswith("AI defends") for x in l0)
                       and any(x.startswith("BATTLE TYPE FIELD") and x.endswith("you defend") for x in l0)), l0)
    SETUP["calls"] = 0
    t1, l1, f1, _s = sally(CONS, True)
    check("Consentia, VIL2d on, the game's battle setup says settlement_unfortified: the first check waits for the "
          "save (undecided), then the village stays (kind siege, the AI attacks, no sally) with the VIL2d reason",
          not REAL or (f1 is None and BF.decision(t1) == "kept" and t1.battle.get("kind") == "siege"
                       and t1.battle.get("ai") == "attacker" and not t1.battle.get("sally")
                       and any(x.startswith("Sally check") and "VIL2d: the game's battle setup says "
                               "settlement_unfortified" in x for x in l1)), (t1.battle, l1))
    check("the resume save is read once per battle (in a thread)", not REAL or SETUP["calls"] == 1, SETUP["calls"])
    t2, l2, _f, _s = sally(CONS, True, kind="settlement_unfortified", pb_age=60.0, rs_age=120.0)
    check("Consentia, save older than twai_prebattle.txt (not this battle): the fallback keeps the village (the AI "
          "attacks, two villages fit), log names why the save was not used",
          not REAL or (BF.decision(t2) == "kept" and any("VIL2d: two villages fit the deployment" in x
                                                         and "resume save older than" in x for x in l2)), l2)
    t3, l3, _f, _s = sally(CONS, True, kind="land_normal")
    check("Consentia, a save of this battle that says land_normal: no evidence, the field battle as today",
          not REAL or (BF.decision(t3) == "field" and t3.battle.get("ai") == "defender"
                       and any("VIL2d: the game's battle setup says land_normal: no village evidence" in x
                               for x in l3)), l3)
    V.VIL2D_FIT2 = False
    t4, l4, _f, _s = sally(CONS, True, kind=None)
    V.VIL2D_FIT2 = True
    check("Consentia without a battle setup and VIL2D_FIT2 off: the field battle as today",
          not REAL or BF.decision(t4) == "field", l4)

    # ------------------------------------------------------------ 4. save rules
    res = {}
    for name, kw in (("fresh", {}), ("stale", {"pb_age": 4000.0, "rs_age": 3000.0}),
                     ("older", {"rs_age": 120.0}), ("no prebattle", {"pb_age": None}), ("no save", {"rs_age": None})):
        save("settlement_unfortified", **kw)
        res[name] = V.battle_setup_type(TMP)
    save("raise")
    tr, _ = tactician("attacker")
    s = V.state(tr)
    V.game_setup(tr, s)
    for _i in range(200):
        if isinstance(s.get("vil2d"), dict):
            break
        time.sleep(0.01)
    res["unreadable"] = s.get("vil2d")
    tn, _ = tactician("attacker")
    tn.game_dir = None
    res["no folder"] = V.game_setup(tn, V.state(tn))
    check("save rules: only a save newer than a fresh twai_prebattle.txt counts (stale prebattle, older save, missing "
          "files, an unreadable save, no game folder: no type)",
          res["fresh"]["type"] == "settlement_unfortified"
          and all(res[k]["type"] is None for k in ("stale", "older", "no prebattle", "no save", "unreadable",
                                                   "no folder"))
          and "unreadable" in res["unreadable"]["why"] and "older than 30 min" in res["stale"]["why"], res)
    ta, _ = tactician("attacker")
    td, _ = tactician("defender")
    ld = {"model": None, "fit2": ("a", "b")}
    nosave = {"type": None, "why": "no resume save"}
    check("fallback 'two villages fit' only when the AI attacks in the campaign (every open-ground sally of the logs "
          "had an AI defender) and no save of this battle names a type",
          bool(V.vil2d_evidence(ta, V.state(ta), nosave, ld, 0.0))
          and V.vil2d_evidence(td, V.state(td), nosave, ld, 0.0) is None
          and V.vil2d_evidence(ta, V.state(ta), {"type": "land_normal", "why": ""}, ld, 0.0) is None
          and V.vil2d_evidence(ta, V.state(ta), "running", ld, 0.0) == V.PENDING)

    # ------------------------------------------------------------ 5. Beneventum 18:57 and Arretium: open ground stays
    st, d, a, _ = replay(BENE)
    V.VIL2D_ON = False
    rb = V.choose(REAL, d, a, None, None, None)
    V.VIL2D_ON = True
    check("Beneventum 18:57 replay (spawn positions, the pick before the Deployment event), switch off: exactly the "
          "logged line (barbarian_minor_port_a 2.65, next persian_minor_city_c 2.50, no map); the two are different "
          "villages (capture points 174 m apart, 1 of 12 gaps matched)",
          not REAL or (rb["model"] is None and ("not found: " + rb["text"] + " (28 minor maps checked)")
                       in DATA[BENE]["logged"] and round(V._d(BY["barbarian_minor_port_a"].plaza,
                                                              BY["persian_minor_city_c"].plaza)) == 174
                       and gaps_matched(BY["barbarian_minor_port_a"], BY["persian_minor_city_c"]) == (1, 1)),
          rb.get("text"))
    outs = {}
    for on in (False, True):
        tb, lb, _f, _s = sally(BENE, on, kind="land_normal")
        outs[on] = (BF.decision(tb), tb.battle.get("ai"), [x for x in lb if not x.startswith(("VIL2d", "SO1b"))])
    check("Beneventum 18:57 (save land_normal, AI defender): field battle 'AI attacks' with VIL2d on and off, the same "
          "log lines", not REAL or (outs[True] == outs[False] and outs[True][0] == "field"
                                    and outs[True][1] == "attacker"), outs)
    for key in ("20261130_151845_b3", "20261130_220542", "20261130_232141_b2"):
        outs = {}
        for on in (False, True):
            ta, la, _f, _s = sally(key, on, kind=None)
            outs[on] = (BF.decision(ta), ta.battle.get("ai"), [x for x in la if not x.startswith(("VIL2d", "SO1b"))])
        check("%s Arretium sally (AI defender, no battle setup): field battle 'AI attacks' with VIL2d on and off, "
              "the same log lines" % key,
              not REAL or (outs[True] == outs[False] and outs[True][0] == "field" and outs[True][1] == "attacker"),
              outs)

    tk, lk, _f, stk = sally(BENE, True, kind="settlement_unfortified")   # the player attacks, the game says village
    tk.gabil.avail, tk.gabil.known = {}, True
    n_k = sum(1 for tick in (6, 12, 13, 14) if tk.step(dict(stk, tick=tick, phase="deploy" if tick < 12 else "battle"))[0])
    check("an AI defender whose map stays unsure and whose save says settlement_unfortified (Beneventum positions): the "
          "village stays (kind siege, the AI defends as the campaign said, no sally to field), a full step gives orders",
          not REAL or (BF.decision(tk) == "kept" and tk.battle.get("kind") == "siege"
                       and tk.battle.get("ai") == "defender" and n_k >= 1), (tk.battle, n_k))

    # ------------------------------------------------------------ 6. full step (KNOWN_FIXES guard)
    got = {}
    for on in (True, False):
        tf, lf, _f, stf = sally(CONS, on, gmen=100)   # the logged men rule said attack: a smaller garrison
        tf.gabil.avail, tf.gabil.known = {}, True
        n_ex = 0
        for tick in (6, 10, 20, 24, 25, 26, 27, 28):
            ex, _ab = tf.step(dict(stf, tick=tick, phase="deploy" if tick < 24 else "battle"))
            n_ex += 1 if ex else 0
        got[on] = (tf.battle.get("kind"), tf.battle.get("ai"), (tf.plan or {}).get("posture"), n_ex,
                   [g["name"] for g in (tf.last_groups or [])])
    check("Consentia full step, VIL2d on: the village stays (kind siege, the AI attacks), orders go out, the default "
          "plan attacks; switch off: today's field battle (AI 'defends', orders out)",
          not REAL or (got[True][:3] == ("siege", "attacker", "attack") and got[True][3] >= 1 and got[True][4]
                       and got[False][:2] == ("field", "defender") and got[False][3] >= 1), got)
    VC = __import__("twai_vilcmd")
    v3 = VC.VIL3_ON
    try:
        VC.VIL3_ON = True
        tv, lv, _f, stv = sally(CONS, True)   # the large garrison: the men rule alone says defend
        tv.gabil.avail, tv.gabil.known = {}, True
        for tick in (6, 10, 24, 25):
            tv.step(dict(stv, tick=tick, phase="deploy" if tick < 24 else "battle"))
    finally:
        VC.VIL3_ON = v3
    check("Consentia kept without a map and VIL3 on: PS1 decides by power (2.69 on stats, STR1b 09.12. (owner); cost said 4.21; attack although the men rule says "
          "defend) and the CMD1 board runs, as in today's field battle",
          not REAL or ((tv.plan or {}).get("posture") == "attack" and any(x.startswith("PS1: power ratio 2.69") for x in lv)
                       and any(x.startswith("CMD1:") for x in lv)), [x for x in lv if x.startswith(("PS1", "VIL3"))])
finally:
    BM.battle_setup = REAL_SETUP
    V.VIL2D_ON, V.VIL2D_FIT2, V.VIL2D_TYPES, V.VIL2D_RESUME = DEFAULTS
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
