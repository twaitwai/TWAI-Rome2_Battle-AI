"""test_twai_camp1.py - PACK2 fix / AB1 fix 08.12.: the pack is built from the player's own game files, the start check,
data_rome2.pack before data.pack for the unit data, long dump paths, the campaign name (twai_campaign.txt).
Fake game trees in temp folders only (the real game folder is never written). Start: python test_twai_camp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import sys
import tempfile
import time

TWAI = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
START = os.path.join(TWAI, "twai_mod", "start")
if START not in sys.path:
    sys.path.append(START)

import twai_autobuild as AB      # noqa: E402
import twai_campaign as CMP      # noqa: E402
import twai_dbmerge as DBM       # noqa: E402
import twai_packbuild as PB      # noqa: E402
import twai_packdump as PD       # noqa: E402
import twai_packlocal as PL      # noqa: E402
import twai_paths as P           # noqa: E402
import twai_units_build as B     # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


ALL = PB.VANILLA_INNER
HDR = PB.HEADER_INNER
VAN_NEW = b"-- all_scripted of the patch pack (newer)\r\nlocal x = 1\r\n"
VAN_OLD = b"-- all_scripted of the release pack (older)\r\n"
HDR_SRC = b"-- campaign_script_header of the release pack\r\n"
TMP = tempfile.mkdtemp(prefix="twai_camp1_")


def fake_game(name, rome2_all=VAN_NEW, header=True, all_scripted=True):
    """<TMP>/<name>/data with data.pack (release), data_rome2.pack (patch), a DLC, a graphics pack and a mod pack."""
    g = os.path.join(TMP, name)
    d = os.path.join(g, "data")
    os.makedirs(d)
    rel = [("db\\land_units_tables\\data__", b"x")] + ([(ALL, VAN_OLD)] if all_scripted else []) + \
          ([(HDR, HDR_SRC)] if header else [])
    PB.write_pack(os.path.join(d, "data.pack"), rel, ptype=1)
    PB.write_pack(os.path.join(d, "data_rome2.pack"), [(ALL, rome2_all)] if all_scripted else [("db\\a_tables\\a", b"a")],
                  ptype=2)
    PB.write_pack(os.path.join(d, "data_dlc.pack"), [("db\\b_tables\\b", b"b")], ptype=1)
    PB.write_pack(os.path.join(d, "models_x.pack"), [(ALL, b"-- never read")], ptype=1)
    PB.write_pack(os.path.join(d, "a_mod.pack"), [(ALL, b"-- a mod's copy")], ptype=3)
    PB.write_pack(os.path.join(d, "local_en.pack"), [("text\\db\\x.loc", b"t")], ptype=1)
    return g


def entries(path):
    return {n.lower(): b for n, b in PB.read_pack(path)[1]}


# ---------------------------------------------------------------- local pack build (decision 1)
g1 = fake_game("g1")
vp = PB.vanilla_packs(g1)
check("load order: patch data_rome2 first, then the release packs by name; graphics and mod packs left out",
      vp[:2] == ["data_rome2.pack", "data.pack"] and "data_dlc.pack" in vp and "models_x.pack" not in vp
      and "a_mod.pack" not in vp, vp)
check("all_scripted.lua from data_rome2.pack (the newest), the header from data.pack (only it carries it)",
      PB.vanilla_file(ALL, g1) == ("data_rome2.pack", VAN_NEW) and PB.vanilla_file(HDR, g1) == ("data.pack", HDR_SRC),
      (PB.vanilla_file(ALL, g1)[0], PB.vanilla_file(HDR, g1)[0]))
out1 = os.path.join(TMP, "out1", PL.PACK)
path, rows, written, origin = PB.build_local(g1, out1)
check("local build written without problem rows", written and rows == [], rows)
e1 = entries(out1)
a1, h1 = e1.get(ALL.lower(), b""), e1.get(HDR.lower(), b"")
check("pack all_scripted / header = the player's own vanilla files + exactly one TWAI line each",
      a1 == VAN_NEW + PB.ADDED and a1.count(PB.BOOT_LINE) == 1 and h1 == HDR_SRC + PB.ADDED_HEADER
      and h1.count(b"TWAI_HOOK =") == 1, (a1[-80:], h1[-80:]))
with open(os.path.join(PB.CODE, "twai_boot.lua"), "rb") as f:
    boot_src = f.read()
check("the TWAI Lua comes from twai_mod\\code; the shipped vanilla copy is not used",
      e1.get("lua_scripts\\twai_boot.lua") == boot_src and origin == {ALL: "data_rome2.pack", HDR: "data.pack"},
      origin)
g2 = fake_game("g2", header=False)
_p2, rows2, w2, origin2 = PB.build_local(g2, os.path.join(TMP, "out2", PL.PACK))
check("a game without campaign_script_header: entry left out, build still clean",
      w2 and rows2 == [] and origin2.get(HDR) is None and HDR.lower() not in entries(_p2), (rows2, origin2))
g3 = fake_game("g3", all_scripted=False)
_p3, rows3, w3, _o3 = PB.build_local(g3, os.path.join(TMP, "out3", PL.PACK))
check("a game without all_scripted.lua: nothing written, clear reason",
      not w3 and rows3 and "all_scripted" in rows3[0] and not os.path.exists(_p3), rows3)

# ---------------------------------------------------------------- start check (decision 2)
calls = {"build": 0, "copy": 0}


def builder(game, out, code=PB.CODE):
    calls["build"] += 1
    return PB.build_local(game, out, code)


def copier(game, sources, info=None):
    calls["copy"] += 1
    shutil.copy2(sources[0], os.path.join(game, "data", PL.PACK))
    return "copied"


g4 = fake_game("g4")
loc4 = os.path.join(TMP, "local4")
said = []
r = PL.ensure(g4, local_dir=loc4, say=said.append, builder=builder, copier=copier)
st4 = PL.read_stamp(os.path.join(loc4, PL.STAMP_NAME))
check("first start without a stamp: built, copied into data, stamp written, one PACK2 line",
      r == "copied" and calls == {"build": 1, "copy": 1} and st4 and st4["vanilla"][ALL][0] == "data_rome2.pack"
      and len(said) == 1 and said[0].startswith("PACK2: pack rebuilt"), (r, calls, said))
said.clear()
t0 = time.time()
r = PL.ensure(g4, local_dir=loc4, say=said.append, builder=builder, copier=copier)
check("next start with equal hashes: nothing built, fast", r == "ok" and calls["build"] == 1
      and time.time() - t0 < 2.0 and "fits" in said[0], (r, calls, said))
code5 = os.path.join(TMP, "code5")
shutil.copytree(PB.CODE, code5, ignore=shutil.ignore_patterns("*.json", "*.py", "*.md", "__pycache__"))
with open(os.path.join(code5, "twai_boot.lua"), "ab") as f:
    f.write(b"\r\n-- changed\r\n")
check("changed TWAI Lua (hash): rebuild decided", PL.decide(g4, st4, code5)[0] == "build"
      and "Lua" in PL.decide(g4, st4, code5)[1], PL.decide(g4, st4, code5))
for n in os.listdir(os.path.join(g4, "data")):   # a game update that keeps the vanilla files
    os.utime(os.path.join(g4, "data", n), (time.time() + 100, time.time() + 100))
r = PL.ensure(g4, local_dir=loc4, say=said.append, builder=builder, copier=copier)
check("game packs changed, same vanilla Lua: only the stamp is renewed (no build)",
      r == "ok" and calls["build"] == 1 and PL.read_stamp(os.path.join(loc4, PL.STAMP_NAME))["game_fp"] == PL.game_fp(g4),
      (r, calls))
PB.write_pack(os.path.join(g4, "data", "data_rome2.pack"), [(ALL, VAN_NEW + b"-- beta update\r\n")], ptype=2)
d6 = PL.decide(g4, PL.read_stamp(os.path.join(loc4, PL.STAMP_NAME)))
r = PL.ensure(g4, local_dir=loc4, say=said.append, builder=builder, copier=copier)
check("changed vanilla file in data_rome2.pack: rebuild (reason names it) wrapping the new file",
      d6[0] == "build" and "all_scripted.lua now from data_rome2.pack" in d6[1]
      and r == "copied" and calls["build"] == 2 and entries(os.path.join(g4, "data", PL.PACK))[ALL.lower()]
      == VAN_NEW + b"-- beta update\r\n" + PB.ADDED, (r, calls))
with open(os.path.join(g4, "data", PL.PACK), "ab") as f:
    f.write(b"x")
check("a pack in data that is not the one built here (update, hand copy): rebuild",
      PL.decide(g4, PL.read_stamp(os.path.join(loc4, PL.STAMP_NAME)))[0] == "build")
before = PL.read_stamp(os.path.join(loc4, PL.STAMP_NAME))
r = PL.ensure(g4, local_dir=loc4, say=said.append, builder=builder, copier=lambda *a, **k: "locked")
check("Rome 2 holds the pack: 'locked', stamp unchanged (the next start tries again)",
      r == "locked" and PL.read_stamp(os.path.join(loc4, PL.STAMP_NAME)) == before and "close Rome 2" in said[-1], r)

# ---------------------------------------------------------------- unit data: data_rome2 first (decision 3)
base = AB.base_packs(g1)
check("unit data game packs: data_rome2.pack first, DLC data pack in, local_en.pack last, no mod or graphics pack",
      base[0] == "data_rome2.pack" and base.index("data.pack") < base.index("data_dlc.pack")
      and base[-1] == "local_en.pack" and "a_mod.pack" not in base and "models_x.pack" not in base, base)
check("stored set lists get the current game packs (template lists named data.pack only)",
      AB.with_base(["DeI.pack", "data.pack", "local_en.pack"], base) == ["DeI.pack"] + base)
builds, _act = AB.plan_builds({}, [], [], "used_mods.txt", TMP, None, base)
check("the vanilla build is called with --base-packs, data_rome2.pack first",
      builds and builds[0][0] == AB.VANILLA_SET and builds[0][1][2:] == ["--base-packs"] + base, builds)
schema = next((p for p in (os.path.join(TWAI, "twai_mod", "data", "schema_rom2.ron"),
                           os.path.join(TWAI, "twai_dev", "data", "schema_rom2.ron")) if os.path.isfile(p)), None)
real = os.path.join(TWAI, "twai_dev", "data", "twai_packdump", "data_rome2.pack", "db")
if schema and os.path.isdir(os.path.join(real, "land_units_tables")):
    dump = os.path.join(TMP, "dump")
    for t in ("land_units_tables", "main_units_tables"):
        shutil.copytree(os.path.join(real, t), os.path.join(dump, "data_rome2.pack", "db", t))
    os.makedirs(os.path.join(dump, "data.pack", "db"))   # the beta update: data.pack has no db tables
    old = len(DBM.DB(dump, ["data.pack", "local_en.pack"], schema).rows("land_units"))
    new = len(DBM.DB(dump, ["data_rome2.pack", "data.pack", "local_en.pack"], schema).rows("land_units"))
    check("empty data.pack db + full data_rome2.pack: the old order gave 0 units, the new one all", old == 0 and new > 500,
          (old, new))
else:
    check("empty data.pack db + full data_rome2.pack (dev dump missing: skipped)", True)
seen = {}


class _Stop(Exception):
    pass


class _RecDB(object):
    def __init__(self, dump, packs, schema):
        seen["packs"] = list(packs)
        raise _Stop()


um = os.path.join(TMP, "used_mods.txt")
with open(um, "w", encoding="utf-8") as f:
    f.write('mod "x.pack";\n')
olddb, B.DB = B.DB, _RecDB
try:
    B.main(["--dump", TMP, "--schema", "s", "--used-mods", um, "--base-packs", "data_rome2.pack", "data.pack",
            "local_en.pack", "--out", TMP])
except _Stop:
    pass
finally:
    B.DB = olddb
check("twai_units_build --base-packs: read order data_rome2.pack, data.pack, local_en.pack",
      seen.get("packs") == ["data_rome2.pack", "data.pack", "local_en.pack"], seen)
check("DLC data_*.pack in the dump is no battle mod", B._game_pack_name("data_dlc.pack")
      and B._game_pack_name("data_rome2.pack") and not B._game_pack_name("DeI_part1.pack"))

# ---------------------------------------------------------------- long paths
deep = os.path.join(TMP, "d" * 120, "e" * 60)
lp = P.long_path(os.path.join(deep, "x" * 80))
check("a path over 240 characters gets the long-path prefix, a short one stays",
      (os.name != "nt" or lp.startswith(P.LONG_PREFIX)) and P.long_path(TMP) == TMP, lp[:12])
os.makedirs(P.long_path(deep, force=True))
lpack = os.path.join(TMP, "long_tables.pack")
tname = "special_ability_to_special_ability_phase_junctions_tables"
PB.write_pack(lpack, [("db\\%s\\%s" % (tname, "f" * 40), b"payload")], ptype=3)
rec = PD.dump_one("data", lpack, deep, verbose=False)
tdir = os.path.join(deep, "long_tables.pack", "db", tname)
files = DBM._files(tdir)
ok_read = bool(files) and open(P.long_path(files[0]), "rb").read() == b"payload"
check("the dump writes a file deeper than 260 characters and the table reader finds and reads it",
      rec.get("taken") == 1 and len(files[0]) > 260 and ok_read, (rec, files[:1]))

# ---------------------------------------------------------------- campaign name (decision 4)
xd = os.path.join(TMP, "xdir")
os.makedirs(xd)
no_file = CMP.log_line(xd)
with open(os.path.join(xd, CMP.CAMPAIGN_FILE), "w", encoding="utf-8") as f:
    f.write("main_gaul\npath\n2026-12-08 20:00:00\n")
with open(os.path.join(xd, CMP.PREBATTLE), "w", encoding="utf-8") as f:
    f.write("pb.battle_type=land_normal\n")
check("no file: 'Campaign: none'; file + fresh prebattle: 'Campaign: main_gaul (path)', defender rule off",
      no_file.startswith("Campaign: none (no twai") and CMP.log_line(xd) == "Campaign: main_gaul (path)" and CMP.defender_ok(xd)[0] is False
      and "main_gaul" in CMP.defender_ok(xd)[1], (CMP.log_line(xd), CMP.defender_ok(xd)))
check("custom battle (stale prebattle): no campaign, the last one named; grand campaign keeps the defender rule",
      CMP.log_line(xd, now=time.time() + 4000).startswith("Campaign: none (custom battle")
      and "main_gaul" in CMP.log_line(xd, now=time.time() + 4000) and CMP.defender_ok(xd, now=time.time() + 4000)[0])
with open(os.path.join(PB.CODE, "twai_boot.lua"), "r", encoding="latin-1") as f:
    boot = f.read()
try:
    import twai_luacheck as LC
    lua_err = LC.check(boot.encode("latin-1"))
except ImportError:
    lua_err = None
check("twai_boot.lua writes twai_campaign.txt (name, source) and falls back to the campaign folder; syntax ok",
      'open("twai_campaign.txt", "w")' in boot and "write_campaign(label, lsrc)" in boot
      and 'return cur, "path"' in boot and lua_err is None, lua_err)

shutil.rmtree(P.long_path(TMP, force=True), ignore_errors=True)
if fails:
    print("RESULT camp1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT camp1: OK (0 errors)")
