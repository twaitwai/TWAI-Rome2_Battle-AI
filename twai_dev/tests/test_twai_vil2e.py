"""test_twai_vil2e.py - VIL2e: the main building culture of the game's battle setup picks the village map family.
Consentia (session 20261206_185149, 19:19, the AI attacks the player's village): five maps tied within 0.11 points
(barbarian_minor_city_c 3.51, roman_minor_city_a 3.50, greek_minor_city_c 3.50, ...), no map. The resume save's
AUTO_GENERATOR_INPUT held level1_rom_Roman (the main building, owner: it decides the map; the houses were Roman):
with VIL2e on the pick is roman_minor_city_a. The resume save is a temporary file, twai_battlemap.battle_setup (or its
save reader) is replaced: the real save in APPDATA is never read. Needs the map dump (twai_karten) for the replays;
without it those checks pass empty.
Start: python twai_dev\\tests\\test_twai_vil2e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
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

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (V.VIL2E_ON, dict(V.VIL2E_FAMILY), V.VIL2D_ON, V.VIL2D_RESUME, V.VIL1B_FILE)
TMP = tempfile.mkdtemp(prefix="twai_vil2e_")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")        # absolute: os.path.join(karten, it) gives this temp file
V.VIL2D_RESUME = os.path.join(TMP, "resume")             # never the real resume save
PB = os.path.join(TMP, BM.PREBATTLE)
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))
OLD = json.load(open(os.path.join(HERE, "testdata", "vil2_deployments.json"), encoding="utf-8"))
# the strings of the Consentia AUTO_GENERATOR_INPUT record (resume save of 20261206_185149, 19:19)
CONS_AGI = ["settlement_unfortified", "terrain/battles/main_emperor/", "rom_Roman", "level1_rom_Roman", "town_greek"]
SETUP = {"v": None}
REAL_SETUP, REAL_UNPACK, REAL_ESF = BM.battle_setup, BM.unpack_save, BM.Esf
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class FakeEsf:
    """Stands in for the save reader: one AUTO_GENERATOR_INPUT record with the stored strings."""
    def __init__(self, data):
        self.data = data

    def find(self, name, long_only=False):
        if name == "AUTO_GENERATOR_INPUT" and long_only:
            yield 1, list(self.data)


def fake_setup(path):
    return SETUP["v"]


def save(main, kind="settlement_unfortified"):
    """A fresh prebattle file and a newer resume save in the temp game folder; the fake setup gives main."""
    for p, age in ((PB, 60.0), (V.VIL2D_RESUME, 30.0)):
        with open(p, "w", encoding="utf-8") as f:
            f.write("x\n")
        t = time.time() - age
        os.utime(p, (t, t))
    SETUP["v"] = {"folder": "main_emperor", "share": None, "type": kind, "main": main}


def unit(uid, x, z, typ="Rom_Principes_Early_Allied", kind="inf", men=150):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 90.0 if uid[0] == "A" else 270.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def replay(key):
    """(state, defenders, attackers, ai) of a logged battle; the defenders are the side that holds the village."""
    b = DATA.get(key) or OLD[key]
    ai = b["ai"]
    dside = "A" if ai == "defender" else "E"
    if "units" in b:
        us = [unit(r[0], r[4], r[5], typ=r[1], kind=r[2], men=r[3]) if len(r) == 6 else unit(r[0], r[1], r[2])
              for r in b["units"]]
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


def live_pick(key, main, on=True):
    """The pick as in the game: model() starts the battle setup read and the loader; (tac, logs, load dict)."""
    save(main)
    V.VIL2E_ON = on
    st, _d, _a, ai = replay(key)
    t, logs = tactician(ai)
    V.model(t, st)
    for _i in range(800):
        if isinstance(V.state(t).get("load"), dict):
            break
        time.sleep(0.02)
    V.model(t, st)   # logs the pick
    return t, logs, V.state(t).get("load") or {}, st


def name(r):
    m = r.get("model") if isinstance(r, dict) else r
    return m.tile.split("/")[-1] if m is not None else None


try:
    KARTEN = P.data_path(P.game_dir(), "twai_karten")
    REAL = [V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN)]
except Exception:  # noqa
    REAL = []
BY = {m.tile.split("/")[-1]: m for m in REAL}
TT.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None   # no city or terrain map of this battle
CONS = "20261206_185149_consentia"

try:
    # ------------------------------------------------------------ 1. switch, culture parsing
    check("switch: VIL2E_ON default True, the culture table as the owner said (Hellenistic: greek or egyptian)",
          DEFAULTS[0] is True and DEFAULTS[1] == {"rom_Roman": "roman", "rom_Hellenistic": "greek|egyptian", "rom_Barbarian": "barbarian", "rom_Eastern": "persian"}, DEFAULTS[:2])
    check("main_culture: level1_rom_Roman -> rom_Roman, level3_rom_Hellenistic -> rom_Hellenistic",
          V.main_culture("level1_rom_Roman") == "rom_Roman"
          and V.main_culture("level3_rom_Hellenistic") == "rom_Hellenistic")
    check("main_culture: missing entry or junk gives None (None, '', town_greek, rom_Roman, level_rom_Roman, 7)",
          all(V.main_culture(x) is None for x in (None, "", "town_greek", "rom_Roman", "level_rom_Roman",
                                                 "levelx_rom_Roman", 7)))
    check("family: roman_minor_city_a -> roman, a tile path, persian_minor_port_b -> persian, a major city -> None",
          V.family("roman_minor_city_a") == "roman"
          and V.family("terrain/tiles/battle/settlement_roman_cities/roman_minor_city_a") == "roman"
          and V.family("persian_minor_port_b") == "persian" and V.family("roman_city_a") is None)
    check("setup_family: rom_Roman main -> roman; rom_Nomad (unmapped), no main, 'running', None -> None",
          V.setup_family({"type": "x", "main": "level1_rom_Roman"}) == "roman"
          and V.setup_family({"type": "x", "main": "level2_rom_Nomad"}) is None
          and V.setup_family({"type": "x"}) is None and V.setup_family("running") is None
          and V.setup_family(None) is None)

    # ------------------------------------------------------------ 2. the save reader gives the main building
    rs = os.path.join(TMP, "resume_agi")
    with open(rs, "wb") as fh:
        fh.write(b"x")
    BM.unpack_save, BM.Esf = (lambda raw: CONS_AGI), FakeEsf
    try:
        b = BM.battle_setup(rs)
    finally:
        BM.unpack_save, BM.Esf = REAL_UNPACK, REAL_ESF
    check("battle_setup on the Consentia record: main level1_rom_Roman (not town_greek, not the bare rom_Roman), "
          "type settlement_unfortified, folder main_emperor",
          b and b.get("main") == "level1_rom_Roman" and b.get("type") == "settlement_unfortified"
          and b.get("folder") == "main_emperor", b)
    BM.battle_setup = fake_setup
    save("level1_rom_Roman")
    gs = V.battle_setup_type(TMP)
    check("battle_setup_type passes main on (save of this battle); an older save gives no main",
          gs.get("main") == "level1_rom_Roman" and gs.get("type") == "settlement_unfortified"
          and V.battle_setup_type(TMP, now=time.time() + 4000).get("main") is None, gs)

    # ------------------------------------------------------------ 3. Consentia
    st, d, a, _ = replay(CONS)
    blk = V.block_centre(d)
    r0 = V.choose(REAL, d, a, None, None, blk)
    check("Consentia, no culture: the old pick (no map, barbarian_minor_city_c 3.51 too close to the next map)",
          not REAL or (r0["model"] is None and "barbarian_minor_city_c minor_c: points 3.51" in r0["text"]
                       and "too close" in r0["text"] and r0.get("vil2e") is None), r0.get("text"))
    r1 = V.choose(REAL, d, a, None, None, blk, "roman")
    check("Consentia, main building Roman: roman_minor_city_a picked (lead over the next roman layout 0.57, not "
          "sure), VIL2e text names the best other map barbarian_minor_city_c 3.51",
          not REAL or (name(r1) == "roman_minor_city_a" and r1["sure"] is None and abs(r1["lead"] - 0.57) < 0.01
                       and "VIL2e: main building roman, only roman maps (best other map barbarian_minor_city_c"
                       in (r1.get("vil2e") or "")), (name(r1), r1.get("lead"), r1.get("vil2e")))
    tl, ll, ld, _s = live_pick(CONS, "level1_rom_Roman")
    check("Consentia live (model() starts the setup read, the loader waits for it): roman_minor_city_a and the log "
          "lines 'VIL1: village map picked roman_minor_city_a' and 'VIL2e: main building roman'",
          not REAL or (name(ld) == "roman_minor_city_a"
                       and any(x.startswith("VIL1: village map picked roman_minor_city_a") for x in ll)
                       and any(x.startswith("VIL2e: main building roman, only roman maps") for x in ll)),
          (name(ld), [x for x in ll if x.startswith(("VIL1:", "VIL2e:"))]))
    to, lo, ldo, _s = live_pick(CONS, "level1_rom_Roman", on=False)
    check("Consentia live, switch off: undecided as before (no map), no VIL2e line",
          not REAL or (ld and ldo.get("model") is None and "too close" in ldo.get("text", "")
                       and not any(x.startswith("VIL2e") for x in lo)), (name(ldo), ldo.get("text")))
    te, le, lde, _s = live_pick(CONS, "level1_rom_Nomad")
    check("Consentia live, an unmapped culture (rom_Nomad): the old pick, one 'VIL2e: ... has no map family' line",
          not REAL or (lde.get("model") is None
                       and any(x.startswith("VIL2e: main building culture rom_Nomad has no map family") for x in le)),
          [x for x in le if x.startswith("VIL2e")])
    check("fam_in: greek and egyptian belong to greek|egyptian, roman does not, None never",
          V.fam_in("greek", "greek|egyptian") and V.fam_in("egyptian", "greek|egyptian")
          and not V.fam_in("roman", "greek|egyptian") and not V.fam_in(None, "roman") and not V.fam_in("roman", None))
    th, lh, ldh, _s = live_pick(CONS, "level1_rom_Hellenistic")
    check("Consentia live, Hellenistic main building: greek_minor_city_c 3.50 and egyptian_minor_city_c 3.40 are too close: no map, only greek|egyptian left for VIL2f",
          not REAL or (ldh.get("model") is None and any("only greek|egyptian maps" in x for x in lh)), (name(ldh), [x for x in lh if x.startswith("VIL2e")]))
    tn, ln, ldn, _s = live_pick(CONS, None)
    check("Consentia live, a save without a main building: the old pick, no VIL2e line",
          not REAL or (ldn.get("model") is None and not any(x.startswith("VIL2e") for x in ln)), ldn.get("text"))

    # ------------------------------------------------------------ 4. other scenes: not worse
    same, notworse = [], []
    for key in [k for k in list(DATA) + list(OLD) if not k.startswith("_")]:
        bb = DATA.get(key) or OLD[key]
        if not ("units" in bb or "defenders" in bb):
            continue
        _st, dd, aa, ai = replay(key)
        bl = V.block_centre(dd) if ai == "attacker" else None
        old = V.choose(REAL, dd, aa, None, None, bl)
        V.VIL2E_ON = False
        off = V.choose(REAL, dd, aa, None, None, bl, None)
        V.VIL2E_ON = True
        same.append((key, name(old), name(off), old["lead"] == off["lead"]))
        if key == CONS:
            continue
        rr = V.choose(REAL, dd, aa, None, None, bl, "roman")
        ok = (old["model"] is None and rr["model"] is None) or (
            old["model"] is not None and rr["model"] is not None and V.layout(old["model"]) == V.layout(rr["model"])
            and (rr["sure"] or not old["sure"]))
        notworse.append((key, name(old), name(rr), old["sure"], rr["sure"], ok))
    check("every recorded village scene without a culture: the same pick as before (VIL2E_ON off or on)",
          all(x[1] == x[2] and x[3] for x in same), same)
    check("every other recorded scene with main building Roman: the same village layout (or none as before), a "
          "sure pick stays sure (231709: roman_minor_city_c, the same layout as egyptian_minor_city_a)",
          not REAL or (len(notworse) == 5 and all(x[5] for x in notworse)
                       and [x for x in notworse if x[0] == "20261130_231709"][0][2] == "roman_minor_city_c"),
          notworse)
    fr, ftxt = V.family_rows(sorted(((V.fit(m, d, a), m) for m in REAL), key=lambda r: -r[0][0]), "roman")
    rows_far = [((r[0][0] + (0.7 if V.family(r[1]) != "roman" else 0.0),) + tuple(r[0][1:]), r[1])
                for r in sorted(((V.fit(m, d, a), m) for m in REAL), key=lambda r: -r[0][0])]
    rows_far.sort(key=lambda r: -r[0][0])
    fr2, ftxt2 = V.family_rows(rows_far, "roman")
    check("family_rows: another family ahead by VIL1B_SURE_MARGIN or more (a sure pick) is not overridden; a family "
          "without maps changes nothing",
          not REAL or (fr2 is rows_far and "behind, pick unchanged" in ftxt2
                       and V.family_rows(rows_far, "nubian")[0] is rows_far and all(V.family(r[1]) == "roman"
                                                                                    for r in fr)), (ftxt, ftxt2))

    # ------------------------------------------------------------ 5. VIL1b recall
    mem = os.path.join(TMP, "_mem.json")
    gc = BY.get("greek_minor_city_c")
    if gc is not None:
        V.remember(mem, "emp_italia_cosentia", gc)
    rg = V.choose(REAL, d, a, "emp_italia_cosentia", mem, blk, "roman")
    rh = V.choose(REAL, d, a, "emp_italia_cosentia", mem, blk, None)
    check("VIL1b recall: a remembered greek map is not taken with a Roman main building (pick roman_minor_city_a, note "
          "'no roman map, not taken'); without a culture it is taken from the region as before",
          not REAL or (name(rg) == "roman_minor_city_a" and rg["sure"] is None
                       and "VIL2e: the map greek_minor_city_c remembered for the region" in rg["text"]
                       and name(rh) == "greek_minor_city_c" and rh["sure"] == "region"), (rg.get("text"), name(rh)))
    rm_ = BY.get("roman_minor_city_a")
    if rm_ is not None:
        V.remember(mem, "emp_italia_cosentia", rm_)
    rr2 = V.choose(REAL, d, a, "emp_italia_cosentia", mem, blk, "roman")
    check("VIL1b recall: a remembered roman map is taken with a Roman main building (sure 'region')",
          not REAL or (name(rr2) == "roman_minor_city_a" and rr2["sure"] == "region"), rr2.get("text"))

    # ------------------------------------------------------------ 6. full step (KNOWN_FIXES guard)
    got = {}
    for on in (True, False):
        tf, lf, ldf, stf = live_pick(CONS, "level1_rom_Roman", on=on)
        tf.gabil.avail, tf.gabil.known = {}, True
        n_ex = 0
        for k, tick in enumerate((6, 10, 20, 24, 25, 26)):
            BF.check(tf, terrain_json={}, st=stf, game_dir=TMP, log=lf.append, pending=False, now=1000.0 + 2.0 * k)
            ex, _ab = tf.step(dict(stf, tick=tick, phase="deploy" if tick < 24 else "battle"))
            n_ex += 1 if ex else 0
        got[on] = (name(V.state(tf).get("model")), tf.battle.get("kind"), tf.battle.get("ai"), n_ex)
    check("Consentia full step with the save: VIL2e on uses roman_minor_city_a, off no map; both keep the village "
          "(kind siege, AI attacker) and give orders",
          not REAL or (got[True][0] == "roman_minor_city_a" and got[False][0] is None
                       and all(g[1:3] == ("siege", "attacker") and g[3] >= 1 for g in got.values())), got)
finally:
    BM.battle_setup, BM.unpack_save, BM.Esf = REAL_SETUP, REAL_UNPACK, REAL_ESF
    V.VIL2E_ON, V.VIL2D_ON, V.VIL2D_RESUME, V.VIL1B_FILE = DEFAULTS[0], DEFAULTS[2], DEFAULTS[3], DEFAULTS[4]
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
