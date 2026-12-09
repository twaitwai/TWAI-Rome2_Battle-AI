# -*- coding: utf-8 -*-
"""Data folder <game>\\twai\\data (twai_paths.py): lookup order, writing, game folder from a photo path, terrain and general2 find the files.
Game folder (game_dir): TWAI_GAME, config.json (TWAI_CONFIG, <code>\\..\\config.json, <code>\\config.json), Steam auto-detect;
data folder <code>\\..\\data of the future layout.
Run: python test_twai_paths.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.pop("TWAI_DATA", None)
import twai_paths as P

FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


g = tempfile.mkdtemp(prefix="twai_paths_")
REAL_CODE_DIR, REAL_STEAM = P.CODE_DIR, P.STEAM_DEFAULT
# a code folder without ..\data\twai_karten next to it, so the real folder layout does not change the results
MOD_TMP = tempfile.mkdtemp(prefix="twai_paths_mod_")
P.CODE_DIR = os.path.join(MOD_TMP, "code")
os.makedirs(P.CODE_DIR)
try:
    j = os.path.join
    print("--- without a data folder everything stays in the game folder")
    check("read path = game folder", P.data_path(g, "twai_units.json") == j(g, "twai_units.json"))
    check("write path = game folder", P.data_path(g, "twai_maps", write=True) == j(g, "twai_maps"))
    print("--- with a data folder")
    d = j(g, "twai", "data")
    os.makedirs(d)
    open(j(g, "twai_units.json"), "w").write("{}")
    check("existing only in the game folder: read from there (fallback while moving by hand)",
          P.data_path(g, "twai_units.json") == j(g, "twai_units.json"))
    open(j(d, "twai_units.json"), "w").write("{}")
    check("existing in both: data folder first", P.data_path(g, "twai_units.json") == j(d, "twai_units.json"))
    check("new things are written to the data folder", P.data_path(g, "twai_map_box.json", write=True) == j(d, "twai_map_box.json"))
    check("exists nowhere: data folder", P.data_path(g, "twai_karten") == j(d, "twai_karten"))
    check("existing in the game folder, writing: data folder", P.data_path(g, "twai_units.json", write=True) == j(d, "twai_units.json"))
    check("game folder from a photo path in the data folder", P.game_of(j(d, "twai_maps", "x.png")) == g, P.game_of(j(d, "twai_maps", "x.png")))
    check("game folder from a photo path in the game folder", P.game_of(j(g, "twai_maps", "x.png")) == g)
    os.environ["TWAI_DATA"] = j(g, "elsewhere")
    os.makedirs(j(g, "elsewhere"))
    check("TWAI_DATA overrides the folder", P.data_path(g, "twai_karten", write=True) == j(g, "elsewhere", "twai_karten"))
    del os.environ["TWAI_DATA"]

    print("--- twai_terrain: newest_map, box cache, calibration, regions in the data folder")
    import twai_terrain as tt
    os.makedirs(j(d, "twai_maps"))
    sample = j(HERE, "testtools", "sample_terrain.json")
    if os.path.exists(sample):
        shutil.copy(sample, j(d, "twai_maps", "x_terrain.json"))
        check("newest_map finds the map in the data folder (not in the game folder)", isinstance(tt.newest_map(g), dict))
    tt._save_box(g, "k", [1, 2, 3, 4])
    check("box cache is written into the data folder", os.path.exists(j(d, "twai_map_box.json")) and not os.path.exists(j(g, "twai_map_box.json")))
    check("box cache is read from there", tt._box_cache(g).get("k") == [1, 2, 3, 4])
    json.dump({"mirror": True}, open(j(d, "twai_map_calib.json"), "w"))
    check("calibration is read from the data folder", tt.load_calib(g).get("mirror") is True)
    os.makedirs(j(d, "twai_karten"))
    open(j(g, "twai_prebattle.txt"), "w").write("")
    check("regions file is read and written in twai_karten of the data folder", tt.load_regions(g) == {})

    print("--- game folder: TWAI_GAME, config.json, Steam auto-detect")
    saved_env = {k: os.environ.pop(k, None) for k in ("TWAI_GAME", "TWAI_CONFIG", "TWAI_DATA")}
    mod = os.path.dirname(P.CODE_DIR)
    steam = j(g, "Steam")
    P.STEAM_DEFAULT = steam
    check("no config.json anywhere: config_path is None", P.config_path() is None, P.config_path())
    check("no config.json: load_config is empty", P.load_config() == {})
    check("nothing anywhere: game_dir is None", P.game_dir() is None, P.game_dir())
    game1 = j(steam, "steamapps", "common", "Total War Rome II")
    os.makedirs(j(game1, "data"))
    check("PACK2 fix 09.12.: a leftover game folder with only an empty data folder is no game (player: game on D:, "
          "a leftover folder on C: was taken)", P.game_dir() is None and not P.is_game_dir(game1), P.game_dir())
    open(j(game1, "data", "data.pack"), "w").write("")
    check("auto-detect: game in the Steam default folder", P.game_dir() == game1, P.game_dir())
    shutil.rmtree(game1)
    lib = j(g, "Lib2")
    game2 = j(lib, "steamapps", "common", "Total War Rome II")
    os.makedirs(game2)
    open(j(game2, "Rome2.exe"), "w").write("")
    vdf = '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % (
        steam.replace("\\", "\\\\"), lib.replace("\\", "\\\\"))
    os.makedirs(j(steam, "steamapps"), exist_ok=True)
    open(j(steam, "steamapps", "libraryfolders.vdf"), "w").write(vdf)
    libs = P.steam_libraries()
    check("libraryfolders.vdf: two libraries, no duplicate of the Steam folder", len(libs) == 2 and os.path.normcase(libs[1]) == os.path.normcase(lib), libs)
    check("auto-detect: game in a second Steam library (Rome2.exe only)", P.game_dir() == game2, P.game_dir())
    os.makedirs(j(steam, "steamapps", "common", "Total War Rome II", "data"))   # a leftover on the Steam drive
    check("PACK2 fix 09.12.: a leftover folder in the first library does not hide the real game in the second",
          P.game_dir() == game2, P.game_dir())
    other = j(g, "OtherGame")
    os.makedirs(j(other, "data"))
    open(j(other, "data", "data.pack"), "w").write("")
    open(j(mod, "config.json"), "w").write(json.dumps({"game_dir": other}))
    check("config.json next to the code folder (<code>\\..) is found", P.config_path() == os.path.normpath(j(mod, "config.json")), P.config_path())
    check("config.json game_dir beats auto-detect", P.game_dir() == other, P.game_dir())
    open(j(P.CODE_DIR, "config.json"), "w").write(json.dumps({"game_dir": game2}))
    check("<code>\\..\\config.json comes before <code>\\config.json", P.game_dir() == other, P.game_dir())
    os.remove(j(mod, "config.json"))
    check("<code>\\config.json is used when <code>\\.. has none", P.config_path() == j(P.CODE_DIR, "config.json"), P.config_path())
    os.remove(j(P.CODE_DIR, "config.json"))
    cfg = j(g, "cfg", "my_config.json")
    os.makedirs(os.path.dirname(cfg))
    open(cfg, "w", encoding="utf-8-sig").write(json.dumps({"game_dir": other}))
    os.environ["TWAI_CONFIG"] = cfg
    check("TWAI_CONFIG: config.json read (also with a BOM)", P.game_dir() == other, P.game_dir())
    open(cfg, "w").write(json.dumps({"game_dir": j(g, "no_such_game")}))
    check("config game_dir that is no game folder: auto-detect instead", P.game_dir() == game2, P.game_dir())
    open(cfg, "w").write("{not json")
    check("broken config.json: empty, auto-detect", P.load_config() == {} and P.game_dir() == game2, P.game_dir())
    os.environ["TWAI_CONFIG"] = j(g, "cfg", "missing.json")
    check("TWAI_CONFIG points to a missing file: empty, auto-detect", P.load_config() == {} and P.game_dir() == game2, P.game_dir())
    open(cfg, "w").write(json.dumps({"game_dir": other}))
    os.environ["TWAI_CONFIG"] = cfg
    os.environ["TWAI_GAME"] = j(g, "from_env")
    check("TWAI_GAME beats config.json and is taken as given", P.game_dir() == j(g, "from_env"), P.game_dir())
    del os.environ["TWAI_GAME"]
    del os.environ["TWAI_CONFIG"]

    print("--- data folder of the future layout (<code>\\..\\data)")
    fut = j(mod, "data")
    os.makedirs(fut)
    check("<code>\\..\\data without twai_karten: <game>\\twai\\data as today", P.data_dir(g) == j(g, "twai", "data"), P.data_dir(g))
    os.makedirs(j(fut, "twai_karten"))
    check("<code>\\..\\data with twai_karten: that folder", P.data_dir(g) == os.path.normpath(fut), P.data_dir(g))
    check("data_path reads from the future data folder", P.data_path(g, "twai_karten") == j(os.path.normpath(fut), "twai_karten"))
    os.environ["TWAI_DATA"] = j(g, "elsewhere")
    check("TWAI_DATA still beats the future data folder", P.data_dir(g) == j(g, "elsewhere"))
    del os.environ["TWAI_DATA"]
    P.STEAM_DEFAULT = REAL_STEAM
    real = j(REAL_STEAM, "steamapps", "common", "Total War Rome II")
    if P.is_game_dir(real):
        check("this PC: auto-detect finds the real game folder", os.path.normcase(P.find_game() or "") == os.path.normcase(real), P.find_game())
    for k, v in saved_env.items():
        if v is not None:
            os.environ[k] = v
finally:
    P.CODE_DIR, P.STEAM_DEFAULT = REAL_CODE_DIR, REAL_STEAM
    shutil.rmtree(g, ignore_errors=True)
    shutil.rmtree(MOD_TMP, ignore_errors=True)

print("\n%d failed" % len(FAILS) if FAILS else "\nall checks passed")
sys.exit(1 if FAILS else 0)
