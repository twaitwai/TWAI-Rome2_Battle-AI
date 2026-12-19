"""test_twai_ab1.py - AB1: automatic unit data for a new or updated battle mod (twai_autobuild.py).
Temp game folder with small fake PFH4 packs (real twai_packdump.dump_packs), temp dump and data folders; the build
(twai_units_build.py subprocess) is replaced by a fake that writes the manifest entry. No real game pack is read.
Start: python twai_dev\\tests\\test_twai_ab1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile
import threading

import twai_autobuild as AB
import twai_fatigue_probe as FP
import twai_unitset as US
import twai_units_build as B

MOD_CODE = os.path.dirname(os.path.abspath(AB.__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TMP = tempfile.mkdtemp(prefix="twai_ab1_")
GAME = os.path.join(TMP, "steamapps", "common", "Rome2")
WS = os.path.join(TMP, "steamapps", "workshop", "content", "214950")
DATA, DUMP = os.path.join(TMP, "data"), os.path.join(TMP, "dump")
for d in (os.path.join(GAME, "data"), os.path.join(WS, "111"), DATA, DUMP):
    os.makedirs(d)
os.environ["TWAI_DATA"] = DATA
CFG = {"dump": DUMP, "schema": os.path.join(TMP, "schema.ron"), "ammo": os.path.join(TMP, "no_ammo.json")}
open(CFG["schema"], "w").close()
MAN = os.path.join(DATA, US.MANIFEST)
BATTLE = [("db/land_units_tables/mod_units", b"x" * 40)]
GFX = [("db/campaign_map_tables/gfx", b"g" * 10), ("variantmeshes/a.rigid_model_v2", b"m" * 50)]


def write_pack(path, files, mtime):
    with open(path, "wb") as f:
        f.write(FP.pack_pfh4(files))
    os.utime(path, (mtime, mtime))


def used_mods(mods, wdirs=()):
    with open(os.path.join(GAME, US.USED_MODS), "w", encoding="utf-8") as f:
        f.write("".join('add_working_directory "%s";\n' % w for w in wdirs))
        f.write("".join('mod "%s";\n' % m for m in mods))


# the game and the reference set "dei" with its battle pack, already dumped (owner's PC)
write_pack(os.path.join(GAME, "data", "data.pack"), [("db/land_units_tables/data__", b"d" * 30)], 1000)
write_pack(os.path.join(GAME, "data", "local_en.pack"), [("text/db/land_units.loc", b"l" * 8)], 1000)
write_pack(os.path.join(WS, "111", "base_mod.pack"), BATTLE, 1000)
for p, rel in (("data.pack", "db/land_units_tables/data__"), ("local_en.pack", "text/db/land_units.loc"),
               ("base_mod.pack", "db/land_units_tables/mod_units")):
    os.makedirs(os.path.dirname(os.path.join(DUMP, p, rel)), exist_ok=True)
    open(os.path.join(DUMP, p, rel), "wb").close()
with open(os.path.join(DUMP, "_bericht.json"), "w", encoding="utf-8") as f:
    json.dump({"packs": [{"pack": "tables_none.pack", "where": "data", "size": 1}]}, f)
open(os.path.join(DATA, "twai_units_dei.json"), "w").write("{}")
open(os.path.join(DATA, "twai_deployables_dei.json"), "w").write("{}")   # ATTFIX1: a set has its deployables file too
B.write_json(MAN, {"ref": "dei", "default": "dei", "battle_pack_universe": ["base_mod.pack"],
                   "dumped": ["base_mod.pack", "data.pack", "local_en.pack"],
                   "sets": {"dei": {"packs": ["base_mod.pack", "data.pack", "local_en.pack"],
                                    "battle_packs": ["base_mod.pack"],
                                    "files": {"units": "twai_units_dei.json", "deployables": "twai_deployables_dei.json"}}}},
             compact=False)
used_mods(["base_mod.pack"], [os.path.join(WS, "111")])

CALLS = {"dump": [], "build": [], "replace": []}
BLOCK = {"ev": None, "fail": None, "units": None}
LOG, DIAG = [], []


class FakeDiag:
    def warn(self, code, detail=""):
        DIAG.append((code, detail))


real_dump, real_replace = AB.run_dump, os.replace


def spy_dump(items, dump):
    CALLS["dump"].append([os.path.basename(p) for _w, p in items])
    return real_dump(items, dump)


def spy_replace(a, b):
    CALLS["replace"].append(os.path.basename(b))
    return real_replace(a, b)


def write_units(name, n):
    with open(os.path.join(DATA, "twai_units_%s.json" % name), "w", encoding="utf-8") as f:
        json.dump({"u%d" % i: {} for i in range(n)}, f)
    open(os.path.join(DATA, "twai_deployables_%s.json" % name), "w").write("{}")   # ATTFIX1


def units_count(name):
    return len(json.load(open(os.path.join(DATA, "twai_units_%s.json" % name), encoding="utf-8")))


def fake_build(c, argv):
    """Writes what twai_units_build.py --used-mods/--packs would write into the manifest (no real tables)."""
    CALLS["build"].append(list(argv))
    if BLOCK["ev"]:
        BLOCK["ev"].wait(10)
    if BLOCK["fail"]:
        raise RuntimeError(BLOCK["fail"])
    name = argv[argv.index("--set") + 1]
    known = B.battle_packs_of_dump(DUMP)
    have = AB.dumped_in_folder(DUMP)
    if "--used-mods" in argv:
        packs = [m for m in US.read_used_mods(GAME) if m.lower() in have] + list(B.BASE_PACKS)
    else:
        packs = argv[argv.index("--packs") + 1:]
    man = json.load(open(MAN, encoding="utf-8"))
    man["battle_pack_universe"] = sorted(set(man["battle_pack_universe"]) | set(known))
    write_units(name, BLOCK["units"] or 0)
    man["sets"][name] = {"packs": packs, "battle_packs": [p for p in packs if p in known],
                         "files": {"units": "twai_units_%s.json" % name, "deployables": "twai_deployables_%s.json" % name},
                         "note": argv[argv.index("--note") + 1]}
    B.write_json(MAN, man, compact=False)


AB.run_dump, AB.run_build, os.replace = spy_dump, fake_build, spy_replace


def run(dry=False):
    for k in CALLS:
        CALLS[k] = []
    r = AB.check(GAME, MOD_CODE, US.choose(GAME, MOD_CODE), LOG.append, FakeDiag(), cfg=CFG, dry=dry)
    AB.wait(10)
    return r


try:
    st_path = os.path.join(DATA, AB.STATE)
    # 1. switch off: nothing happens
    AB.AUTOBUILD_ON = False
    r = run()
    check("switch off: status off, no state file", r["status"] == "off" and not os.path.exists(st_path), r)
    AB.AUTOBUILD_ON = True
    # 2. first run, the set fits: state file only
    r = run()
    check("first run with an exact set: state file only", r["status"] == "state" and os.path.exists(st_path), r)
    check("first run: no dump, no build", not CALLS["dump"] and not CALLS["build"], CALLS)
    st = json.load(open(st_path, encoding="utf-8"))
    check("state: fingerprint with size and mtime of the pack in the add_working_directory (workshop) folder",
          ["base_mod.pack", os.path.getsize(os.path.join(WS, "111", "base_mod.pack")), 1000] in st["fp"]
          and AB.resolve(GAME, "base_mod.pack", AB.working_dirs(os.path.join(GAME, US.USED_MODS)), WS)[0]
          == "workshop/111", st["fp"])
    # 3. nothing changed: no work
    r = run()
    check("no change: status ok, no dump, no build", r["status"] == "ok" and not CALLS["dump"] and not CALLS["build"], r)
    # ATTFIX1: a set that lacks its deployables file (built before) is rebuilt once, also when the mods did not change
    import twai_deployables as DPL
    if DPL.PER_SET:
        os.remove(os.path.join(DATA, "twai_deployables_dei.json"))
        r = run()
        check("ATTFIX1: no change but the set lacks its deployables file: the set is rebuilt",
              any("dei" in a[a.index("--set") + 1:a.index("--set") + 2] for a in CALLS["build"]), (r, CALLS["build"]))
        r = run()
        check("ATTFIX1: after that rebuild: no work", r["status"] == "ok" and not CALLS["build"], r)
    # 4. a new battle pack
    write_pack(os.path.join(GAME, "data", "new_battle.pack"), BATTLE + [("db/unit_abilities_tables/ab", b"a" * 5)], 2000)
    used_mods(["new_battle.pack", "base_mod.pack"], [os.path.join(WS, "111")])
    r = run(dry=True)
    check("dry: plan says build with the new pack, nothing written",
          r["status"] == "build" and r["dump"] == ["new_battle.pack"] and not CALLS["dump"]
          and not os.path.isdir(os.path.join(DUMP, "new_battle.pack")), r)
    r = run()
    auto = AB.auto_name(["base_mod.pack", "new_battle.pack"])
    check("new battle pack: only this pack dumped (game packs present), its tables in the dump",
          CALLS["dump"] == [["new_battle.pack"]]
          and os.path.isfile(os.path.join(DUMP, "new_battle.pack", "db", "land_units_tables", "mod_units")), CALLS)
    man = json.load(open(MAN, encoding="utf-8"))
    check("manifest: new pack in battle_pack_universe and dumped",
          "new_battle.pack" in man["battle_pack_universe"] and "new_battle.pack" in man["dumped"], man)
    check("auto set %s built with --used-mods and --ref dei" % auto,
          len(CALLS["build"]) == 1 and CALLS["build"][0][CALLS["build"][0].index("--set") + 1] == auto
          and "--used-mods" in CALLS["build"][0] and CALLS["build"][0][CALLS["build"][0].index("--ref") + 1] == "dei",
          CALLS["build"])
    check("manifest and state written atomically (os.replace)",
          US.MANIFEST in CALLS["replace"] and AB.STATE in CALLS["replace"], CALLS["replace"])
    check("_bericht.json merged: old records kept, new one added",
          {"tables_none.pack", "new_battle.pack"} <= {p["pack"] for p in json.load(open(os.path.join(DUMP, "_bericht.json"),
                                                                                      encoding="utf-8"))["packs"]})
    ch = US.choose(GAME, MOD_CODE)
    check("next load_units: the auto set is chosen exactly", ch["set"] == auto and ch["exact"], ch)
    check("log: started and done lines", any("auto build started for new_battle.pack" in x for x in LOG)
          and any("auto build done: set %s" % auto in x for x in LOG), LOG[-3:])
    r = run()
    check("after the build: no work", r["status"] == "ok" and not CALLS["build"], r)
    # 4b. the set is in the manifest but its units file is not on this PC (units json is not in git): rebuild it
    os.remove(os.path.join(DATA, "twai_units_%s.json" % auto))
    r = run()
    check("units file of the exact set missing: same set rebuilt, no dump, then no work",
          [a[a.index("--set") + 1] for a in CALLS["build"]] == [auto] and not CALLS["dump"]
          and os.path.isfile(os.path.join(DATA, "twai_units_%s.json" % auto)) and run()["status"] == "ok",
          (r, CALLS))
    # 5. the pack is updated (same name, other size and mtime): redump, rebuild the same set
    write_pack(os.path.join(GAME, "data", "new_battle.pack"), BATTLE + [("db/projectiles_tables/pr", b"p" * 7)], 3000)
    r = run()
    check("updated pack: only it is redumped", CALLS["dump"] == [["new_battle.pack"]], CALLS)
    check("updated pack: old table of the pack is gone, new one there",
          not os.path.exists(os.path.join(DUMP, "new_battle.pack", "db", "unit_abilities_tables"))
          and os.path.isdir(os.path.join(DUMP, "new_battle.pack", "db", "projectiles_tables")))
    check("updated pack: the same set rebuilt, no new set",
          [a[a.index("--set") + 1] for a in CALLS["build"]] == [auto]
          and sorted(json.load(open(MAN, encoding="utf-8"))["sets"]) == sorted(["dei", auto]), CALLS["build"])
    # 6. graphics only new pack: dumped, no set
    write_pack(os.path.join(GAME, "data", "gfx_only.pack"), GFX, 4000)
    used_mods(["gfx_only.pack", "new_battle.pack", "base_mod.pack"], [os.path.join(WS, "111")])
    r = run()
    man = json.load(open(MAN, encoding="utf-8"))
    check("graphics pack: dumped, not a battle pack, no build",
          CALLS["dump"] == [["gfx_only.pack"]] and "gfx_only.pack" not in man["battle_pack_universe"]
          and "gfx_only.pack" in man["dumped"] and not CALLS["build"], (CALLS, man["battle_pack_universe"]))
    check("graphics pack: same set still exact", US.choose(GAME, MOD_CODE)["set"] == auto)
    # 7. only one build at a time
    write_pack(os.path.join(GAME, "data", "second_battle.pack"), BATTLE, 5000)
    used_mods(["second_battle.pack", "base_mod.pack"], [os.path.join(WS, "111")])
    BLOCK["ev"] = threading.Event()
    for k in CALLS:
        CALLS[k] = []
    r1 = AB.check(GAME, MOD_CODE, US.choose(GAME, MOD_CODE), LOG.append, FakeDiag(), cfg=CFG)
    for _ in range(200):   # wait until the fake build runs (dump first)
        if CALLS["build"]:
            break
        threading.Event().wait(0.05)
    r2 = AB.check(GAME, MOD_CODE, US.choose(GAME, MOD_CODE), LOG.append, FakeDiag(), cfg=CFG)
    BLOCK["ev"].set()
    AB.wait(10)
    BLOCK["ev"] = None
    check("one build at a time: second call says running, one build call",
          r1["status"] == "build" and r2["status"] == "running" and len(CALLS["build"]) == 1, (r1, r2, CALLS["build"]))
    # 8. build failure: warning E603, no exception, old set still chosen, no retry with the same mods
    write_pack(os.path.join(GAME, "data", "broken.pack"), BATTLE, 6000)
    used_mods(["broken.pack", "new_battle.pack", "base_mod.pack"], [os.path.join(WS, "111")])
    BLOCK["fail"] = "fake build error"
    r = run()
    BLOCK["fail"] = None
    check("build failure: log line and diag E603",
          any("auto build failed" in x and "fake build error" in x for x in LOG) and DIAG and DIAG[-1][0] == "E603",
          (LOG[-2:], DIAG))
    ch = US.choose(GAME, MOD_CODE)
    check("build failure: TWAI plays on with a set (nearest/default), not exact", ch["set"] and not ch["exact"], ch)
    r = run()
    check("build failure: same mods not tried again in this process", r["status"] == "failed earlier"
          and not CALLS["build"], r)
    check("hook in twai_general2.load_units behind AB.AUTOBUILD_ON, E603 in twai_diag",
          "if AB.AUTOBUILD_ON:" in open(os.path.join(MOD_CODE, "twai_general2.py"), encoding="utf-8").read()
          and '"E603"' in open(os.path.join(MOD_CODE, "twai_diag.py"), encoding="utf-8").read())
    # 9. DB1: lost dump (empty pack folder), shrink guard, set with a pack neither in the dump nor on this PC
    used_mods(["new_battle.pack", "base_mod.pack"], [os.path.join(WS, "111")])
    for root, _d, fs in os.walk(os.path.join(DUMP, "data.pack")):
        for f in fs:
            os.remove(os.path.join(root, f))
    r = run()
    built = [a[a.index("--set") + 1] for a in CALLS["build"]]
    check("DB1 lost dump: the empty data.pack folder is dumped again and the sets are rebuilt",
          any("data.pack" in d for d in CALLS["dump"]) and AB.has_files(os.path.join(DUMP, "data.pack"))
          and auto in built and "dei" in built, (r, CALLS))
    write_units(auto, 10)
    man = json.load(open(MAN, encoding="utf-8"))
    man["sets"][auto]["marker"] = "old"
    B.write_json(MAN, man, compact=False)
    BLOCK["units"] = 2
    write_pack(os.path.join(GAME, "data", "new_battle.pack"), BATTLE, 7000)
    r = run()
    check("DB1 shrink guard: units 2 of 10 keeps the old units file, log line auto build WARNING with the counts",
          units_count(auto) == 10 and any("auto build WARNING: set %s: units 2 of 10" % auto in x for x in LOG),
          (units_count(auto), LOG[-3:]))
    check("DB1 shrink guard: the manifest entry of the set is put back too, the job ends done with the set kept",
          json.load(open(MAN, encoding="utf-8"))["sets"][auto].get("marker") == "old"
          and AB.wait(1) == dict(AB.wait(1), status="done", builds=[], kept=[auto]), AB.wait(1))
    BLOCK["units"] = 6
    write_pack(os.path.join(GAME, "data", "new_battle.pack"), BATTLE, 8000)
    n = len(LOG)
    r = run()
    check("DB1 shrink guard: 6 of 10 (not under 50 %) keeps the new file, no warning",
          units_count(auto) == 6 and not any("WARNING" in x for x in LOG[n:]), LOG[n:])
    man = json.load(open(MAN, encoding="utf-8"))
    man["sets"]["naval"] = {"packs": ["gone.pack", "base_mod.pack", "data.pack", "local_en.pack"],
                            "battle_packs": ["gone.pack", "base_mod.pack"], "files": {"units": "twai_units_naval.json"}}
    B.write_json(MAN, man, compact=False)
    write_pack(os.path.join(WS, "111", "base_mod.pack"), BATTLE, 9000)
    n = len(LOG)
    r = run()
    built = [a[a.index("--set") + 1] for a in CALLS["build"]]
    check("DB1 set with a pack neither in the dump nor on this PC: not built, WARNING, the other sets built",
          "naval" not in built and auto in built and "dei" in built
          and any("auto build WARNING: set naval: gone.pack not in the dump" in x for x in LOG[n:]), (built, LOG[n:]))
finally:
    AB.run_dump, os.replace = real_dump, real_replace
    shutil.rmtree(TMP, ignore_errors=True)

if fails:
    print("RESULT ab1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT ab1: OK (0 errors)")
