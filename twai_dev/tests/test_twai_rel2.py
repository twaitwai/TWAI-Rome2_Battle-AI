"""test_twai_rel2.py - REL2: no derived game or DeI data in the release; TWAI builds it on the player's PC.
Checks: the derived name list (twai_derived), the ammo table and building categories from the packs, the wall model
filter, the AB1 template (reference set dei built first, named sets, raw values without DeI), a first build on a fresh
empty data folder (temp game with small fake packs, TWAI_DATA and TWAI_GAME on temp folders, fake units build), the
installer step, the release check (exit 5). The real game folder and twai_mod/data are never written.
Option --real: also one real AB1 build from the installed game's packs into a temp copy (read only, about 1 minute).
Start: python twai_dev\\tests\\test_twai_rel2.py [--real]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import zipfile

TMP = tempfile.mkdtemp(prefix="twai_rel2_")
GAME = os.path.join(TMP, "steamapps", "common", "Rome2")
DATA, DUMP = os.path.join(TMP, "data"), os.path.join(TMP, "dump")
REAL_GAME = os.environ.get("TWAI_GAME")
for d in (os.path.join(GAME, "data"), DATA, DUMP):
    os.makedirs(d)
os.environ["TWAI_DATA"], os.environ["TWAI_GAME"] = DATA, GAME   # every data path of this test goes to temp folders
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(_twaipath.TESTS)), "twai_mod", "start"))

import twai_autobuild as AB   # noqa: E402
import twai_derived as D   # noqa: E402
import twai_fatigue_probe as FP   # noqa: E402
import twai_install as TI   # noqa: E402
import twai_release as R   # noqa: E402
import twai_stadt as S   # noqa: E402
import twai_unitset as US   # noqa: E402
import twai_units_build as B   # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(AB.__file__))
DEI = ["___divide_et_impera_010_part1.pack", "___divide_et_impera_010_part9.pack",
       "___divide_et_impera_010_part10.pack"]
TMPL = D.load_template(MOD_CODE)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def names(builds):
    return [b[0] for b in builds]


class StubDB:
    """index/rows of a few tables, all_rows from a table dict (no dump files)."""
    def __init__(self, t):
        self.t, self.packs, self.dump, self.schema, self.errors = t, [], "", None, []

    def rows(self, table):
        return self.t.get(table, [])

    def index(self, table, key="key"):
        return {r[key]: r for r in self.rows(table)}


try:
    # 1. the derived name list
    der = ["twai_mod/code/twai_units.json", "twai_mod/data/twai_units_dei_naval.json", "twai_mod/code/twai_ammo.json",
           "twai_mod/data/twai_abilities_dei.json", "twai_mod/data/twai_general_effects.json",
           "twai_mod/data/twai_ships_NORMAL.json", "twai_mod/code/twai_building_cats.json", "twai_mod/data/twai_unitsets.json",
           "twai_mod/data/twai_mauer_objekte.zip", "twai_mod/data/twai_karten/p/a.xml", "twai_mod/data/twai_maps/x.png",
           "twai_mod/data/twai_packdump/data.pack/db/t", "twai_mod/data/twai_autobuild_state.json"]
    check("is_derived: unit, ammo, ability, effect, ship, category json, manifest, wall zip, maps, dump, state",
          all(D.is_derived(r) for r in der), [r for r in der if not D.is_derived(r)])
    keep = ["twai_mod/data/schema_rom2.ron", "twai_mod/code/twai_unitsets_template.json", "twai_mod/code/twai_map_legend.json",
            "twai_mod/data/twai_map_box.json", "twai_mod/data/twai_map_calib.json", "twai_mod/code/twai_units_build.py"]
    check("is_derived: schema, template, map legend, map box and calibration, code stay",
          not any(D.is_derived(r) for r in keep), [r for r in keep if D.is_derived(r)])

    # 2. ammo table and building categories from the packs
    db = StubDB({"main_units": [{"unit": "u_bow", "land_unit": "l_bow"}, {"unit": "u_art", "land_unit": "l_art"},
                                {"unit": "u_inf", "land_unit": "l_inf"}],
                 "land_units": [{"key": "l_bow", "primary_missile_weapon": "bow", "engine": None},
                                {"key": "l_art", "primary_missile_weapon": "none", "engine": "eng"},
                                {"key": "l_inf", "primary_missile_weapon": "none", "engine": None}],
                 "missile_weapons": [{"key": "bow", "default_projectile": "arrow"},
                                     {"key": "onager", "default_projectile": "stone"}],
                 "battlefield_engines": [{"key": "eng", "missile_weapon": "onager"}],
                 "projectiles": [{"key": k, "shot_type": st, "effective_range": 150, "minimum_range": 0, "damage": 30,
                                  "ap_damage": 5, "bonus_v_infantry": 0, "can_damage_buildings": k == "stone"}
                                 for k, st in (("arrow", "small_arm_default"), ("arrow_fire", "small_arm_flaming"),
                                               ("arrow_whistle", "small_arm_whistling"), ("stone", "artillery_default"),
                                               ("stone_fire", "artillery_flammable"))],
                 "battlefield_buildings": [{"key": "fort_wall_a", "category": "fort_wall"}]})
    real_all_rows = D.all_rows
    D.all_rows = lambda _db, t: [{"missile_weapon": "bow", "projectile": "arrow_fire"},
                                 {"missile_weapon": "bow", "projectile": "arrow_whistle"},
                                 {"missile_weapon": "onager", "projectile": "stone_fire"}]
    a = D.ammo_table(db, {"units": {"u_bow": {"d": "old"}, "u_gone": {"d": "x"}}, "proj": {"old_p": [1]}})
    D.all_rows = real_all_rows
    check("ammo: default and alternatives by shot type, artillery via the engine with art=1, no entry without missile",
          a["units"].get("u_bow") == {"d": "arrow", "flaming": "arrow_fire", "whistling": "arrow_whistle"}
          and a["units"].get("u_art") == {"d": "stone", "art": 1, "flaming": "stone_fire"} and "u_inf" not in a["units"]
          and a["proj"]["stone"][5] == 1 and a["shots"]["arrow_fire"] == "small_arm_flaming", a)
    check("ammo: the packs win, a base file only fills gaps", a["units"]["u_gone"] == {"d": "x"}
          and a["proj"]["old_p"] == [1] and a["units"]["u_bow"]["d"] == "arrow")
    # all_rows: the junction rows of every table file, also a file that a higher pack replaces by name (Z13x rule)
    import twai_db
    for p, rows in (("hi.pack", [{"missile_weapon": "bow", "projectile": "a1"}]),
                    ("lo.pack", [{"missile_weapon": "bow", "projectile": "a2"},
                                 {"missile_weapon": "bow", "projectile": "a1"}])):
        f = os.path.join(TMP, "jd", p, "db", "missile_weapons_to_projectiles_tables", "same_name")
        os.makedirs(os.path.dirname(f))
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(rows, fh)
    real_rt = twai_db.read_table
    twai_db.read_table = lambda b, t, s: (0, json.loads(b.decode("utf-8")))
    jdb = StubDB({})
    jdb.packs, jdb.dump = ["hi.pack", "lo.pack"], os.path.join(TMP, "jd")
    rows = D.all_rows(jdb, "missile_weapons_to_projectiles")
    twai_db.read_table = real_rt
    check("all_rows: rows of both same-named files, a duplicate once", sorted(r["projectile"] for r in rows) == ["a1", "a2"],
          rows)
    with open(os.path.join(DATA, D.CATS), "w", encoding="utf-8") as f:
        json.dump({"old_key": "generic", "fort_wall_a": "generic"}, f)
    n = D.write_building_cats(db, DATA, B.write_json)
    cats = json.load(open(os.path.join(DATA, D.CATS), encoding="utf-8"))
    check("building categories merged into the data folder: this build wins, old keys stay",
          n == 1 and cats == {"fort_wall_a": "fort_wall", "old_key": "generic"}, cats)
    S._CATS = None
    got = S.categories()
    os.remove(os.path.join(DATA, D.CATS))
    S._CATS = None
    check("twai_stadt reads the categories of the data folder first", got.get("fort_wall_a") == "fort_wall", got)
    check("wall filter: fort, wall, tower, gate models (tech and zone files) only",
          D.wall_wanted("rigidmodels/buildings/roman_fort_tower/roman_fort_tower_tech.cs2.parsed")
          and D.wall_wanted("rigidmodels\\buildings\\greek_wall_x\\greek_wall_x_zone_tech.xml")
          and not D.wall_wanted("rigidmodels/buildings/cart_1/cart_1_tech.cs2.parsed")
          and not D.wall_wanted("rigidmodels/buildings/roman_fort_tower/roman_fort_tower.rigid_model_v2"))

    # 3. AB1 plan with the template
    uni = {"battle_pack_universe": [DEI[0], "other_battle.pack"]}
    b, _a = AB.plan_builds(dict(uni), ["TWAI_Claude_Rome2.pack"] + DEI, [], "um", DATA, TMPL)
    check("fresh PC, DeI alone: one build named dei from used_mods.txt (no auto set)",
          [(x[0], x[1][0]) for x in b] == [("dei", "--used-mods")], b)
    b, _a = AB.plan_builds(dict(uni), ["other_battle.pack"] + DEI, [], "um", DATA, TMPL)
    auto = AB.auto_name(["other_battle.pack", DEI[0]])
    check("fresh PC, DeI and another battle mod: reference set dei first (template packs), then the auto set",
          names(b) == ["dei", auto] and b[0][1] == ["--packs"] + TMPL["sets"]["dei"]["packs"], b)
    b, _a = AB.plan_builds(dict(uni), ["other_battle.pack"], [], "um", DATA, TMPL)
    check("fresh PC without DeI: only the auto set (raw values, no maps, no dei build)",
          names(b) == [AB.auto_name(["other_battle.pack"])], b)
    open(os.path.join(DATA, "twai_units_dei.json"), "w").write("{}")
    built = dict(uni, sets={"dei": {"packs": DEI, "battle_packs": [DEI[0]], "files": {"units": "twai_units_dei.json"}}})
    check("dei already built: the template changes nothing",
          AB.plan_builds(built, DEI, [], "um", DATA, TMPL) == AB.plan_builds(built, DEI, [], "um", DATA, None))
    os.remove(os.path.join(DATA, "twai_units_dei.json"))
    open(os.path.join(DATA, "twai_units_%s.json" % auto), "w").write("{}")
    old = dict(uni, sets={auto: {"packs": ["other_battle.pack"] + DEI, "battle_packs": ["other_battle.pack", DEI[0]],
                                 "files": {"units": "twai_units_%s.json" % auto}, "maps": {}}})
    b, _a = AB.plan_builds(old, ["other_battle.pack"] + DEI, [], "um", DATA, TMPL)
    check("auto set built before the reference set: dei first, then the auto set again (gets its maps)",
          names(b) == ["dei", auto], b)
    os.remove(os.path.join(DATA, "twai_units_%s.json" % auto))

    # 4. first build on a fresh empty data folder (temp game, fake packs, fake units build)
    def write_pack(path, files, mtime=1000):
        with open(path, "wb") as f:
            f.write(FP.pack_pfh4(files))
        os.utime(path, (mtime, mtime))

    def used_mods(mods):
        with open(os.path.join(GAME, US.USED_MODS), "w", encoding="utf-8") as f:
            f.write("".join('mod "%s";\n' % m for m in mods))

    for p in ("data.pack", "local_en.pack", DEI[1], DEI[2], "TWAI_Claude_Rome2.pack"):
        write_pack(os.path.join(GAME, "data", p), [("text/db/x.loc", b"l" * 8)])
    for p in (DEI[0], "other_battle.pack"):
        write_pack(os.path.join(GAME, "data", p), [("db/land_units_tables/" + p[:6], b"x" * 40)])
    used_mods(["TWAI_Claude_Rome2.pack", "other_battle.pack"] + DEI)
    cfg = {"dump": DUMP, "schema": os.path.join(TMP, "schema.ron")}
    open(cfg["schema"], "w").close()
    for f in os.listdir(DATA):
        os.remove(os.path.join(DATA, f))
    CALLS = []
    MAN = os.path.join(DATA, US.MANIFEST)

    def fake_build(c, argv):
        CALLS.append(list(argv))
        name, known = argv[argv.index("--set") + 1], B.battle_packs_of_dump(DUMP)
        packs = argv[argv.index("--packs") + 1:] if "--packs" in argv else \
            [m for m in US.read_used_mods(GAME) if m.lower() in AB.dumped_in_folder(DUMP)] + list(B.BASE_PACKS)
        man = AB._read_json(MAN) or {}
        man.setdefault("sets", {})[name] = {"packs": packs, "battle_packs": [p for p in packs if p in known],
                                            "files": {"units": "twai_units_%s.json" % name}, "maps": {}}
        man["ref"] = argv[argv.index("--ref") + 1]
        man["battle_pack_universe"] = sorted(set(man.get("battle_pack_universe", [])) | set(known))
        B.write_json(os.path.join(DATA, "twai_units_%s.json" % name), {"u": {}})
        B.write_json(MAN, man, compact=False)

    real_build, AB.run_build = AB.run_build, fake_build
    ch0 = US.choose(GAME, TMP)   # a player PC: no manifest, no old twai_units.json next to the code
    check("before the first build: choose() gives no units file and a warning, no crash",
          "units" not in ch0["files"] and ch0["warn"], ch0)
    st0 = AB.status(GAME, MOD_CODE, cfg)
    LOG = []
    r, res = AB.install_build(GAME, MOD_CODE, LOG.append, cfg, timeout=60)
    man = AB._read_json(MAN) or {}
    check("fresh data folder: status new, then the build runs and ends done without an error",
          st0 == "new" and r.get("status") == "build" and (res or {}).get("status") == "done", (st0, r, res, LOG))
    check("reference set dei built first with the template packs, then the auto set",
          [a[a.index("--set") + 1] for a in CALLS] == ["dei", auto]
          and CALLS[0][CALLS[0].index("--packs") + 1:] == TMPL["sets"]["dei"]["packs"]
          and all(a[a.index("--ref") + 1] == "dei" for a in CALLS), CALLS)
    check("files present: manifest with both sets, their units files, state file; status same",
          set(man.get("sets", {})) == {"dei", auto} and os.path.isfile(os.path.join(DATA, "twai_units_dei.json"))
          and os.path.isfile(os.path.join(DATA, AB.STATE)) and AB.status(GAME, MOD_CODE, cfg) == "same", man)
    used_mods(["TWAI_Claude_Rome2.pack"] + DEI)
    check("mod list changed: status changed (the start script shows its message once)",
          AB.status(GAME, MOD_CODE, cfg) == "changed")

    # 5. installer step
    class FakeAB:
        def __init__(self, ret=None, err=None):
            self.ret, self.err = ret, err

        def install_build(self, game, log=print):
            if self.err:
                raise self.err
            return self.ret

    out = []
    st = TI.build_units(GAME, FakeAB(({"status": "build"}, {"status": "done"})), out.append)
    check("installer: message in English only (owner 09.12.), then done", st == "done"
          and out[:len(TI.MSG_UNITS)] == list(TI.MSG_UNITS) and "about 1 minute" in out[0]
          and not any("etwa" in x for x in out), out)
    out = []
    st2 = TI.build_units(GAME, FakeAB(({"status": "no used_mods"}, None)), out.append)
    st3 = TI.build_units(GAME, FakeAB(err=RuntimeError("boom")), out.append)
    check("installer: no used_mods.txt gives a hint, an error never stops the installer",
          st2 == "no used_mods" and st3 == "error" and any("first game start" in x for x in out), out)
    rows = {i: (ok, req) for i, ok, req, _h in TI.checks(GAME, have=lambda m: True, which=lambda x: None, reqs=[],
                                                         karten=os.path.join(TMP, "nokarten"), units=True)}
    check("installer list: unit data and wall models are optional rows",
          rows.get("Unit data (built from your game and mods)") == (True, False)
          and rows.get("Wall models %s" % TI.WALL_ZIP) == (False, False), rows)
    AB.run_build = real_build

    # 6. release check
    check("release: excluded() drops derived data, keeps the template and the schema",
          R.excluded("twai_mod/code/twai_units.json") and R.excluded("twai_mod/data/twai_ships_dei.json")
          and not R.excluded("twai_mod/code/twai_unitsets_template.json") and not R.excluded("twai_mod/data/schema_rom2.ron"))
    zp = os.path.join(TMP, "planted.zip")
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr(R.TOP + "/twai_mod/code/twai_ok.py", "x")
        z.writestr(R.TOP + "/twai_mod/data/twai_ammo_dei.json", "{}")
    check("release: zip_derived finds a derived entry in a written zip",
          R.zip_derived(zp) == [R.TOP + "/twai_mod/data/twai_ammo_dei.json"], R.zip_derived(zp))
    tree = {"1 Install TWAI.bat": b"@echo off\n", "NOTICE.md": b"# NOTICE\n", "LICENSE": b"MIT License\n",
            "twai_mod/code/twai_general2.py": b"x = 1\n", "twai_mod/code/twai_unitsets_template.json": b"{}\n",
            "twai_mod/data/schema_rom2.ron": b"(version: 5)\n", "twai_mod/code/twai_units.json": b"{}\n",
            "twai_mod/data/twai_unitsets.json": b"{}\n"}
    real_tree, real_pack, real_exc = R.head_tree, R.check_pack_file, R.excluded
    R.head_tree, R.check_pack_file = (lambda repo: dict(tree)), (lambda p, c: [])
    pk = os.path.join(TMP, "p.pack")
    open(pk, "wb").write(b"PFH4")

    def run(args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = R.main(args)
        return rc, buf.getvalue()

    base = ["--repo", TMP, "--pack", pk, "--version", "t2", "--token", "zzqqxx"]
    R.excluded = lambda rel: real_exc(rel) and not D.is_derived(rel)   # a rule that lets derived data through
    rc, log = run(base + ["--out", os.path.join(TMP, "out_bad")])
    check("release: derived data that slips through the selection aborts with exit 5, no zip",
          rc == 5 and "DERIVED  twai_mod/code/twai_units.json" in log and not os.path.exists(os.path.join(TMP, "out_bad")),
          (rc, log[-400:]))
    R.excluded = real_exc
    rc, log = run(base + ["--out", os.path.join(TMP, "out_ok")])
    zn = os.path.join(TMP, "out_ok", "TWAI_Rome2_t2.zip")
    zl = zipfile.ZipFile(zn).namelist() if os.path.isfile(zn) else []
    check("release: normal run exits 0, the zip has the template, schema and LICENSE but no derived data",
          rc == 0 and R.TOP + "/twai_mod/code/twai_unitsets_template.json" in zl and R.TOP + "/LICENSE" in zl
          and R.TOP + "/twai_mod/data/schema_rom2.ron" in zl and not R.zip_derived(zn), (rc, zl, log[-400:]))
    R.head_tree, R.check_pack_file = real_tree, real_pack

    # 7. --real: one real AB1 build from the installed game's packs (read only) into a temp copy
    if "--real" in sys.argv and REAL_GAME is None:
        import twai_paths as P
        os.environ.pop("TWAI_GAME")
        REAL_GAME = P.game_dir()
    if "--real" in sys.argv and REAL_GAME and os.path.isfile(os.path.join(REAL_GAME, US.USED_MODS)):
        code = os.path.join(TMP, "real", "twai_mod", "code")
        rdata = os.path.join(TMP, "real", "twai_mod", "data")
        shutil.copytree(MOD_CODE, code, ignore=shutil.ignore_patterns("__pycache__", "fatigue_probe_out", "*.json"))
        shutil.copy2(os.path.join(MOD_CODE, D.TEMPLATE), code)
        os.makedirs(rdata)
        shutil.copy2(os.path.join(os.path.dirname(MOD_CODE), "data", "schema_rom2.ron"), rdata)
        os.environ["TWAI_DATA"], os.environ["TWAI_GAME"] = rdata, REAL_GAME
        import subprocess
        before = sorted(os.listdir(REAL_GAME))
        t0 = time.time()
        p = subprocess.run([sys.executable, os.path.join(code, "twai_autobuild.py"), "build", "--dir", REAL_GAME],
                           capture_output=True, text=True, timeout=1800, cwd=code)
        secs = time.time() - t0
        rman = AB._read_json(os.path.join(rdata, US.MANIFEST)) or {}
        rmods = US.read_used_mods(REAL_GAME) or []
        print("real build: %.0f s, sets %s" % (secs, sorted(rman.get("sets", {}))))
        check("real: build ends done on a fresh data folder", p.returncode == 0 and "done" in p.stdout, p.stdout[-400:])
        if DEI[0] in rmods:
            dei = (rman.get("sets") or {}).get("dei") or {}
            check("real: DeI active, reference set dei built with scale maps",
                  bool(dei.get("maps", {}).get("armour")) and os.path.isfile(os.path.join(rdata, "twai_units_dei.json")),
                  dei.get("maps"))
        check("real: ammo, categories and abilities built, nothing written into the game folder",
              all(os.path.isfile(os.path.join(rdata, f)) for f in (D.CATS,))
              and any(f.startswith("twai_ammo_") for f in os.listdir(rdata))
              and sorted(os.listdir(REAL_GAME)) == before, os.listdir(rdata))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

if fails:
    print("RESULT rel2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT rel2: OK (0 errors)")
