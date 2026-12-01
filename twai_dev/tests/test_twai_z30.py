"""test_twai_z30.py - Z30: unit values from the active load order at every start (twai_unitload.py).
Temp game folder with small fake PFH4 packs (real twai_packdump.dump_packs), temp dump and data folders (TWAI_DATA); the
build subprocess is replaced by a fake that writes the manifest entry like twai_units_build.py. Row priority is checked
with synthetic _kv_rules tables (twai_dbmerge.DB) and, on a PC with the pack dump, with the real DeI and game tables.
Start: python twai_dev\\tests\\test_twai_z30.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import json
import os
import shutil
import struct
import tempfile
import threading

TMP = tempfile.mkdtemp(prefix="twai_z30_")
GAME = os.path.join(TMP, "steamapps", "common", "Rome2")
WS = os.path.join(TMP, "steamapps", "workshop", "content", "214950")
DATA, DUMP, SYN = os.path.join(TMP, "data"), os.path.join(TMP, "dump"), os.path.join(TMP, "syn")
for d in (os.path.join(GAME, "data"), os.path.join(WS, "111"), os.path.join(WS, "222"), DATA, DUMP, SYN):
    os.makedirs(d)
os.environ["TWAI_DATA"] = DATA   # never the real data folder (manifest and state files are live game files)

import twai_autobuild as AB  # noqa: E402
import twai_dbmerge as DBM  # noqa: E402
import twai_fatigue_probe as FP  # noqa: E402
import twai_packdump as PD  # noqa: E402
import twai_unitload as UL  # noqa: E402
import twai_unitset as US  # noqa: E402
import twai_units_build as B  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(UL.__file__))
TWAI = os.path.dirname(os.path.dirname(MOD_CODE))
SCHEMA = next((p for p in (os.path.join(os.path.dirname(MOD_CODE), "data", "schema_rom2.ron"),
                           os.path.join(TWAI, "twai_dev", "data", "schema_rom2.ron")) if os.path.isfile(p)), None)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


CFG = {"dump": DUMP, "schema": SCHEMA or os.path.join(TMP, "schema.ron"), "ammo": os.path.join(TMP, "no_ammo.json")}
MAN = os.path.join(DATA, US.MANIFEST)
BATTLE = [("db/land_units_tables/mod_units", b"x" * 40)]
TWAI_PACK = "TWAI_Claude_Rome2.pack"


def write_pack(path, files, mtime, ptype=3):
    blob = FP.pack_pfh4(files)
    if ptype != 3:
        blob = blob[:4] + struct.pack("<I", ptype) + blob[8:]
    with open(path, "wb") as f:
        f.write(blob)
    os.utime(path, (mtime, mtime))


def used_mods(mods):
    with open(os.path.join(GAME, US.USED_MODS), "w", encoding="utf-8") as f:
        f.write("".join('add_working_directory "%s";\n' % os.path.join(WS, w) for w in ("111", "222")))
        f.write("".join('mod "%s";\n' % m for m in mods))


def kv_table(rows):
    """Synthetic _kv_rules table (version 0: key StringU8, value F32)."""
    b = b"\x01" + struct.pack("<I", len(rows))
    for k, v in rows:
        b += struct.pack("<H", len(k)) + k.encode("utf-8") + struct.pack("<f", v)
    return b


def syn_file(pack, name, rows):
    p = os.path.join(SYN, pack, "db", "_kv_rules_tables", name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(kv_table(rows))


# the game, the TWAI pack and a battle mod (reference set "dei") already dumped on this PC
write_pack(os.path.join(GAME, "data", "data.pack"), [("db/land_units_tables/data__", b"d" * 30)], 1000)
write_pack(os.path.join(GAME, "data", "local_en.pack"), [("text/db/land_units.loc", b"l" * 8)], 1000)
write_pack(os.path.join(GAME, "data", TWAI_PACK), [("script/twai_battle4f.lua", b"-- lua")], 1000)
write_pack(os.path.join(WS, "111", "mod_a.pack"), BATTLE, 1000)
write_pack(os.path.join(WS, "222", "mod b.pack"), BATTLE, 1000)
for p, rel in (("data.pack", "db/land_units_tables/data__"), ("local_en.pack", "text/db/land_units.loc"),
               ("mod_a.pack", "db/land_units_tables/mod_units")):
    os.makedirs(os.path.dirname(os.path.join(DUMP, p, rel)), exist_ok=True)
    open(os.path.join(DUMP, p, rel), "wb").close()
with open(os.path.join(DUMP, "_bericht.json"), "w", encoding="utf-8") as f:
    json.dump({"packs": []}, f)

BLOCK = {"ev": None, "fail": None, "half": False, "units": 7}
CALLS = {"build": [], "dump": []}
LOG, DIAG = [], []


class FakeDiag:
    def warn(self, code, detail=""):
        DIAG.append((code, detail))


def write_units(name, n):
    with open(os.path.join(DATA, "twai_units_%s.json" % name), "w", encoding="utf-8") as f:
        json.dump({"u%d" % i: {"men": 100} for i in range(n)}, f)


def units_count(name):
    return len(json.load(open(os.path.join(DATA, "twai_units_%s.json" % name), encoding="utf-8")))


def fake_build(c, argv):
    """Writes what twai_units_build.py --used-mods/--packs writes into the manifest (no real tables)."""
    CALLS["build"].append(list(argv))
    if BLOCK["ev"]:
        BLOCK["ev"].wait(10)
    name = argv[argv.index("--set") + 1]
    if BLOCK["fail"]:
        if BLOCK["half"]:
            write_units(name, 1)   # a build that dies after the units file
        raise RuntimeError(BLOCK["fail"])
    known = B.battle_packs_of_dump(DUMP)
    have = AB.dumped_in_folder(DUMP)
    if "--used-mods" in argv:
        packs = [m for m in US.read_used_mods(GAME) if m.lower() in have] + list(B.BASE_PACKS)
    else:
        packs = argv[argv.index("--packs") + 1:]
    man = json.load(open(MAN, encoding="utf-8"))
    man["battle_pack_universe"] = sorted(set(man["battle_pack_universe"]) | set(known))
    write_units(name, BLOCK["units"])
    man["sets"][name] = {"packs": packs, "battle_packs": [p for p in packs if p in known],
                         "files": {"units": "twai_units_%s.json" % name}, "note": argv[argv.index("--note") + 1]}
    B.write_json(MAN, man, compact=False)


def spy_dump(items, dump):
    CALLS["dump"].append([os.path.basename(p) for _w, p in items])
    return real_dump(items, dump)


real_dump, real_build = AB.run_dump, AB.run_build
AB.run_dump, AB.run_build = spy_dump, fake_build
write_units("dei", 5)
B.write_json(MAN, {"ref": "dei", "default": "dei", "battle_pack_universe": ["mod_a.pack"],
                   "dumped": ["data.pack", "local_en.pack", "mod_a.pack"],
                   "sets": {"dei": {"packs": ["mod_a.pack", "data.pack", "local_en.pack"], "battle_packs": ["mod_a.pack"],
                                    "files": {"units": "twai_units_dei.json"}, "note": "reference"}}}, compact=False)


def prep(wait=10):
    return UL.prepare(GAME, None, LOG.append, FakeDiag(), cfg=CFG, wait=wait)


try:
    # 1. load order parsing
    used_mods([TWAI_PACK, "mod b.pack", "mod_a.pack"])
    check("used_mods.txt: mod lines in load order, names with spaces",
          US.read_used_mods(GAME) == [TWAI_PACK, "mod b.pack", "mod_a.pack"], US.read_used_mods(GAME))
    check("used_mods.txt: workshop folders of add_working_directory",
          AB.working_dirs(os.path.join(GAME, US.USED_MODS)) == [os.path.join(WS, "111"), os.path.join(WS, "222")])

    # 2. the pack highest in the load order wins per row (synthetic tables, real twai_dbmerge.DB)
    syn_file("hi.pack", "hi_rules", [("x", 1.0)])
    syn_file("lo.pack", "lo_rules", [("x", 2.0), ("y", 5.0)])
    syn_file("data.pack", "_kv_rules", [("x", 3.0), ("y", 6.0), ("z", 7.0)])
    if SCHEMA:
        rows = lambda packs: {k: r["value"] for k, r in DBM.DB(SYN, packs, SCHEMA).index("_kv_rules").items()}  # noqa
        r1, r2 = rows(["hi.pack", "lo.pack", "data.pack"]), rows(["lo.pack", "hi.pack", "data.pack"])
        check("row priority: first pack wins, lower packs fill the other rows", r1 == {"x": 1.0, "y": 5.0, "z": 7.0}, r1)
        check("row priority: another load order, another winner", r2["x"] == 2.0, r2)
        syn_file("lo.pack", "_kv_rules", [("w", 9.0)])
        r3 = rows(["lo.pack", "data.pack"])
        check("same file path in a higher pack replaces the game file", r3 == {"w": 9.0, "x": 2.0, "y": 5.0}, r3)
    else:
        print("SKIP  row priority checks (schema_rom2.ron not found)")

    # 3. an unknown mod with a graphics-like name in the data folder is still dumped
    write_pack(os.path.join(GAME, "data", "terrain_units.pack"), BATTLE, 1000)
    write_pack(os.path.join(GAME, "data", "terrain_x.pack"), BATTLE, 1000, ptype=1)
    out = os.path.join(TMP, "pd")
    ra = PD.dump_one("data", os.path.join(GAME, "data", "terrain_units.pack"), out, verbose=False)
    rb = PD.dump_one("data", os.path.join(GAME, "data", "terrain_x.pack"), out, verbose=False)
    check("packdump: a mod pack named terrain_* keeps its tables, a game pack of that name is skipped",
          ra.get("taken") == 1 and "skipped" not in ra and "skipped" in rb, (ra, rb))

    # 4. vanilla: no battle mod, only the TWAI pack: set "vanilla" from data.pack and local_en.pack
    used_mods([TWAI_PACK])
    ch = prep()
    vb = [a for a in CALLS["build"] if a[a.index("--set") + 1] == "vanilla"]
    check("vanilla: built as set vanilla with --used-mods", len(vb) == 1 and "--used-mods" in vb[0], CALLS["build"])
    check("vanilla: chosen exact, 7 types, status rebuilt now",
          ch["set"] == "vanilla" and ch["exact"] and ch["z30"]["types"] == 7 and ch["z30"]["status"] == "rebuilt now",
          (ch["set"], ch["exact"], ch.get("z30")))
    check("vanilla: start line names the packs that gave the values",
          LOG and LOG[-1] == "Unit data: built from 2 packs (data.pack, local_en.pack), 7 types, rebuilt now (set vanilla)",
          LOG[-3:])
    last = json.load(open(os.path.join(DATA, UL.STATE), encoding="utf-8"))
    check("vanilla: remembered as the last good set", last.get("set") == "vanilla" and last.get("types") == 7, last)

    # 5. cache hit: same mods, same packs: no dump, no build, line logged once
    nb, nd, nl = len(CALLS["build"]), len(CALLS["dump"]), len(LOG)
    ch = prep()
    ch2 = prep()
    check("cache hit: no dump and no build, status cache fresh",
          len(CALLS["build"]) == nb and len(CALLS["dump"]) == nd and ch2["z30"]["status"] == "cache fresh",
          (CALLS, ch2.get("z30")))
    check("cache hit: the start line is logged once per change", len(LOG) == nl + 1 and "cache fresh" in LOG[-1],
          LOG[nl:])

    # 6. an unknown battle mod is dumped and included by itself
    used_mods([TWAI_PACK, "mod b.pack", "mod_a.pack"])
    ch = prep()
    auto = AB.auto_name(["mod b.pack", "mod_a.pack"])
    check("unknown mod: dumped and built into a new set", ch["set"] == auto and ch["exact"]
          and any("mod b.pack" in d for d in CALLS["dump"]), (ch["set"], CALLS["dump"]))
    check("unknown mod: start line lists both mods before the game packs", ch["z30"]["packs"] == [
        "mod b.pack", "mod_a.pack", "data.pack", "local_en.pack"], ch["z30"])

    # 7. the same mods in another load order: the set is built again in the new order
    used_mods([TWAI_PACK, "mod_a.pack", "mod b.pack"])
    nb = len(CALLS["build"])
    ch = prep()
    rb = [a for a in CALLS["build"][nb:] if a[a.index("--set") + 1] == auto]
    bp = json.load(open(MAN, encoding="utf-8"))["sets"][auto]["battle_packs"]
    check("load order change: set rebuilt with --used-mods, battle packs in the new order",
          len(rb) == 1 and "--used-mods" in rb[0] and bp == ["mod_a.pack", "mod b.pack"] and ch["exact"], (rb, bp))
    check("load order change: log line names it", any("new order" in x for x in LOG), LOG[-4:])

    # 8. a pack update refreshes the set
    BLOCK["units"] = 9
    write_pack(os.path.join(WS, "222", "mod b.pack"), BATTLE + [("db/melee_weapons_tables/w", b"w" * 9)], 2000)
    ch = prep()
    check("pack update: redumped and rebuilt, new values taken",
          ch["set"] == auto and ch["z30"]["types"] == 9 and units_count(auto) == 9, (ch["set"], ch.get("z30")))

    # 9. a broken units file: E604, the last good set, one rebuild in the background
    used_mods([TWAI_PACK])
    ch = prep()   # vanilla again: last good set vanilla
    used_mods([TWAI_PACK, "mod_a.pack", "mod b.pack"])
    with open(os.path.join(DATA, "twai_units_%s.json" % auto), "w", encoding="utf-8") as f:
        f.write("{broken")
    nd = len(DIAG)
    ch = prep()
    check("broken units file: E604 and the last good set (not the default set)",
          any(c == "E604" for c, _d in DIAG[nd:]) and ch["set"] == "vanilla" and ch["z30"]["types"] == 7
          and "fallback" in LOG[-1], (DIAG[nd:], ch["set"], LOG[-1:]))
    AB.wait(10)
    ch = prep()
    check("broken units file: rebuilt in the background, the next load takes it",
          ch["set"] == auto and ch["exact"] and ch["z30"]["types"] == 9, (ch["set"], ch.get("z30")))

    # 10. a failed build keeps the last good files of the set (E603)
    BLOCK.update(fail="fake build error", half=True)
    write_pack(os.path.join(WS, "222", "mod b.pack"), BATTLE, 3000)
    ch = prep()
    BLOCK.update(fail=None, half=False)
    check("build failure: E603, the half written units file is put back",
          any(c == "E603" for c, _d in DIAG) and units_count(auto) == 9, (DIAG[-2:], units_count(auto)))
    check("build failure: plays on with the old files of the set",
          ch["set"] == auto and ch["z30"]["types"] == 9 and "build failed" in ch["z30"]["status"], ch.get("z30"))

    # 11. a slow build: TWAI plays with the set it has and takes the new one later
    BLOCK["ev"] = threading.Event()
    write_pack(os.path.join(WS, "111", "mod_a.pack"), BATTLE, 4000)
    ch = prep(wait=0.2)
    slow = ch["z30"]["status"]
    BLOCK["ev"].set()
    AB.wait(10)
    BLOCK["ev"] = None
    ch2 = prep()
    check("slow build: plays with the old files meanwhile, then cache fresh",
          slow == "building in the background" and ch["set"] == auto and ch["z30"]["types"] == 9
          and ch2["z30"]["status"] == "cache fresh", (slow, ch2.get("z30")))

    # 12. the hook in twai_general2.load_units, switch default on
    src = open(os.path.join(MOD_CODE, "twai_general2.py"), encoding="utf-8").read()
    check("hook: load_units calls UL.prepare only with Z30_ON, else the AB1 lines; Z30_ON default True",
          UL.Z30_ON is True and "if UL.Z30_ON:" in src and "ch = UL.prepare(args.dir, HERE, log, diag)" in src
          and "AB.check(args.dir, HERE, ch, log, diag)" in src)

    # 13. real tables (only on a PC with the pack dump): DeI build equals today's json, DeI rows win over the game
    dump = os.path.join(TWAI, "twai_dev", "data", "twai_packdump")
    ref = os.path.join(os.path.dirname(MOD_CODE), "data", "twai_units_dei.json")
    dei = "___divide_et_impera_010_part1.pack"
    if SCHEMA and os.path.isdir(os.path.join(dump, dei)) and os.path.isfile(ref):
        out = os.path.join(TMP, "real")
        os.makedirs(out)
        with contextlib.redirect_stdout(io.StringIO()):
            B.main(["--dump", dump, "--schema", SCHEMA, "--set", "dei", "--out", out,
                    "--packs", dei, "data.pack", "local_en.pack"])
        new = json.load(open(os.path.join(out, "twai_units_dei.json"), encoding="utf-8"))
        old = json.load(open(ref, encoding="utf-8"))
        sample = ["Rom_Hastati", "Rom_Principes", "Rom_Triarii", "3c_Afr_Ballista", "Aux_Ita_Socii_Extraordinarii"]
        check("real dump: DeI build equals today's twai_units_dei.json (5 sample units, type count)",
              all(new.get(k) == old.get(k) and k in new for k in sample) and len(new) == len(old),
              [k for k in sample if new.get(k) != old.get(k)])
        lu = lambda packs: DBM.DB(dump, packs, SCHEMA).index("land_units")["Rom_Hastati"]["charge_bonus"]  # noqa
        a, b = lu([dei, "data.pack"]), lu(["data.pack", dei])
        check("real dump: DeI first gives the DeI row (json value), the game first its own row",
              a == old["Rom_Hastati"].get("charge") and a != b, (a, b, old["Rom_Hastati"].get("charge")))
    else:
        print("SKIP  real dump checks (no twai_dev/data/twai_packdump with DeI part1 on this PC)")
finally:
    AB.wait(10)
    AB.run_dump, AB.run_build = real_dump, real_build
    shutil.rmtree(TMP, ignore_errors=True)

if fails:
    print("RESULT z30: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT z30: all checks passed")
