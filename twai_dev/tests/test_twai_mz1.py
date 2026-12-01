"""test_twai_mz1.py - MZ1: map calibration with the red AI and the yellow player deployment zone (twai_mapzones.py).
Real map crops of the game test 12.11. (20261112_154618_fight6: dark red AI edge, yellow player zone;
20261112_144818_fight13: no red at all). Start: python twai_dev\\tests\\test_twai_mz1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import cmath
import json
import math
import os
import tempfile

import twai_diag as td
import twai_mapzones as MZ
import twai_terrain as TR

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "testdata")
MOD_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(TR.__file__))), "data")
fails = []
MZ.MAPZONES_ON = True   # the checks below need the switch on, whatever the default in the module


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, side, x, z):
    return {"id": uid, "side": side, "x": x, "z": z, "men": 100, "kind": "inf"}


# deployment of 20261112_154020: AI line about 365 m north of the centre, player about 280 m south
ST = {"units": [unit("A1.%d" % i, "A", -100 + 50 * i, 365) for i in range(5)] +
               [unit("E1.%d" % i, "E", -100 + 50 * i, -280) for i in range(5)]}
CAL = {"player_colors": ["yellow", "orange", "gold", "amber"], "ai_colors": ["red", "crimson", "maroon", "dark red"],
       "mirror": False}
with open(os.path.join(DATA, "mz1_fight6_terrain.json"), encoding="utf-8") as f:
    TER6 = json.load(f)

# 1. pixel scan
z6 = MZ.scan(os.path.join(DATA, "mz1_fight6_map.png"))
z13 = MZ.scan(os.path.join(DATA, "mz1_fight13_map.png"))
red_rows = [e["pos"] for e in z6["red"] if e["o"] == "h"]
yel_rows = [e["pos"] for e in z6["yellow"] if e["o"] == "h"]
check("fight6: dark red AI edge at grid row 7.5 +- 0.5", any(abs(r - 7.5) <= 0.5 for r in red_rows), z6["red"])
check("fight6: yellow player edge at grid row 15 +- 0.5", any(abs(r - 15) <= 0.5 for r in yel_rows), z6["yellow"])
check("fight6: no vertical red edge (map not rotated)", not [e for e in z6["red"] if e["o"] == "v"], z6["red"])
check("fight6: red box above the yellow box", z6["boxes"]["red"][2] < z6["boxes"]["yellow"][0], z6["boxes"])
check("fight13: no red pixels edge at all", z13["red"] == [], z13["red"])
check("scan_safe: missing file gives None", MZ.scan_safe(os.path.join(DATA, "mz1_missing.png")) is None)

# 2. calibration with Claude's single yellow marker plus the zone scan
ter = dict(TER6, zones=z6)
fr, why = TR.calibrate(ter, ST, CAL)
check("fight6: calibrated, no E305", fr is not None, why)
rot = math.degrees(cmath.phase(fr.a)) if fr else None
check("fight6: rotation 0", fr is not None and abs(rot) < 0.5, why)
check("fight6: about 85 m per cell (75..92)", fr is not None and 75 <= fr.cell_m <= 92, why)
row, col = fr.to_cell(0, 365) if fr else (None, None)
check("fight6: AI line z=365 lies on the red edge (cell row 7 +- 0.6)", fr is not None and abs(row - 7.0) <= 0.6,
      (row, col))
fr2, why2 = TR.calibrate({"armies": [], "zones": z6}, ST, CAL)
check("zones only (no Claude marker): 85 m per cell +- 4", fr2 is not None and abs(fr2.cell_m - 86) <= 4, why2)

# 3. fight13: no red, must still fail cleanly with E305 text
ter13 = {"armies": [{"cell": [14, 20], "color": "yellow", "side": "unknown"}], "zones": z13}
fr13, why13 = TR.calibrate(ter13, ST, CAL)
check("fight13: no red zone -> not unambiguous (E305)", fr13 is None and "not unambiguous" in why13, why13)

# 4. colours
pl, en = MZ.split([{"cell": [15, 13], "color": "yellow", "side": "unknown"},
                   {"cell": [3, 12], "color": "dark red", "side": "unknown"}], z6, CAL)
check("Claude red marker used when present (not the scan)", len(en) == 1 and en[0]["cell"] == [3, 12], en)
pl, en = MZ.split([{"cell": [15, 13], "color": "yellow"}, {"cell": [3, 12], "color": "purple"}], None,
                  {"ai_colors": ["purple"]})
check("ai_colors from the calibration json honoured", len(en) == 1 and en[0]["color"] == "purple", en)
pl, en = MZ.split([{"cell": [15, 13], "color": "yellow"}, {"cell": [3, 12], "color": "red"}], None,
                  {"ai_colors": ["purple"]})
check("colour outside ai_colors is not the AI", en == [], en)
check("twai_map_calib.json has ai_colors with red",
      "red" in (json.load(open(os.path.join(MOD_DATA, "twai_map_calib.json"), encoding="utf-8")).get("ai_colors") or []))
check("pass 2 prompt names the RED AI zone", "RED box" in TR.terrain_prompt("x.png"))

# 5. deployment state for the calibration
seen = []
w = MZ.wrap(lambda st, quiet=False: seen.append(st["units"][0]["z"]) or "txt")
w.see(ST)                                                     # deployment
moved = {"units": [dict(u, z=u["z"] - 300) for u in ST["units"]]}
w.see(moved, True)                                            # battle start: frozen with the start positions
w.see({"units": [dict(u, z=0) for u in ST["units"]]}, True)  # later ticks change nothing
w({"units": [dict(u, z=-999) for u in ST["units"]]}, True)
check("DeployState: calibration uses the battle start positions, not the live state", seen == [65], seen)

# 6. diag item 13: pass 1 skipped is not "not found"
game = tempfile.mkdtemp()
with open(os.path.join(game, "twai_terrain_log.txt"), "w") as f:
    f.write("12:00 Photo (fight): x.png\n12:00 Pass 1 skipped: remembered crop [1, 2, 3, 4] for 3440x1440\n"
            "12:01 Pass 2 (20 s): 0 hills -> x_terrain.json\n")
rep = td.report(game)
check("diag: pass 1 skipped -> item 13 not ERROR, item 14 OK",
      "ERROR   13." not in rep and "OK      14." in rep, [l for l in rep.splitlines() if "13." in l or "14." in l])

# 7. switch off = old behaviour
MZ.MAPZONES_ON = False
fr_off, why_off = TR.calibrate(ter, ST, CAL)
check("switch off: old E305 with only the yellow marker", fr_off is None and "not unambiguous" in why_off, why_off)
check("switch off: prompt without zone note, wrap returns the function",
      "RED box" not in TR.terrain_prompt("x.png") and MZ.wrap(len) is len)
MZ.MAPZONES_ON = True

if fails:
    print("RESULT mz1: %d FAILED: %s" % (len(fails), ", ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT mz1: OK (0 errors)")
