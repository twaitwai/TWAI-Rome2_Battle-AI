"""test_twai_stadt.py - checks for the city maps from the game data (twai_stadt.py, wiring into twai_terrain.py
and twai_tactics.py). Needs twai_karten in the game folder (twai_mapdump.bat) and the photos of the siege of
Brundisium of 2026-11-05 in twai_maps. If something is missing, the checks concerned are skipped.
Start: python test_twai_stadt.py      (other game folder: environment variable TWAI_GAME)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import twai_stadt as TS
import twai_terrain as tt

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
import twai_paths as P
KARTEN = P.data_path(GAME, "twai_karten")   # data folder <game>\twai\data if it exists, else the game folder
MAPS = P.data_path(GAME, "twai_maps")
BRUND = ("settlement_greek_ports/greek_port_a", "small")

fails, skipped = [], []


def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def skip(name, why):
    print("SKIP " + name + "  (" + why + ")")
    skipped.append(name)


# 1. Conversion (without data)
for p in ((0, 0), (512, 512), (1024, 0), (565, 388)):
    g = TS.to_game(*p)
    m = TS.to_map(*g)
    check("conversion there and back %s" % (p,), abs(m[0] - p[0]) < 1e-6 and abs(m[1] - p[1]) < 1e-6, (g, m))
check("tile centre is game centre", TS.to_game(512, 512) == (0.0, 0.0))
check("tower from test 6 (415,-132) lies on object 0 of Brundisium (720,578)",
      max(abs(a - b) for a, b in zip(TS.to_map(415, -132), (720, 578))) < 1.0)

if not os.path.isdir(KARTEN):
    skip("all checks with map data", "no folder %s" % KARTEN)
else:
    # 2. All cities readable, categories complete
    cats = TS.categories()
    check("categories loaded", len(cats) > 900, len(cats))
    n = bad = unknown = 0
    for tile, size in TS.all_cities(KARTEN):
        try:
            c = TS.City(KARTEN, tile, size).load(cats)
            n += 1
            unknown += sum(1 for b in c.buildings if b["cat"] == "?")
        except Exception as e:  # noqa
            bad += 1
            print("     ", tile, size, e)
    check("all cities readable (%d)" % n, n >= 120 and bad == 0, (n, bad))
    check("no building without a category", unknown == 0, unknown)

    # 3. Brundisium: calibration probe 13:19 (units 7 to 11 m in front of the gates)
    m = TS.CityModel(KARTEN, *BRUND)
    names = sorted(g["name"] for g in m.gates)
    check("Brundisium: 3 gates north, south, west", names == ["North gate", "South gate", "West gate"], names)
    probe = {"North gate": (104.5, 256.6), "West gate": (-112.8, 115.1), "South gate": (51.2, -236.0)}
    for g in m.gates:
        x, z = probe[g["name"]]
        d = ((x - g["pos"][0]) ** 2 + (z - g["pos"][1]) ** 2) ** 0.5
        check("calibration probe %s: unit %.0f m in front of the gate" % (g["name"], d), 3 <= d <= 15, d)
        check("calibration probe %s: place 'at the %s, outside'" % (g["name"], g["name"]), m.place_of(x, z) == "at the %s, outside" % g["name"],
              m.place_of(x, z))

    # 4. Walkability (owner 13:28: from outside only through the gates)
    from collections import deque

    def reach(free, a, b):
        dist, _p = TS._bfs(free, a)
        return dist[b[1], b[0]] >= 0
    outside, plaza = (100, 400), TS._nearest_free(m.free, *m._cell(*TS.to_map(*m.plaza)))
    closed = TS.walk_grid(m.city, ())
    check("gates closed: square not reachable from outside", not reach(closed, outside, plaza))
    for g in m.gates:
        check("%s open: square reachable" % g["name"], reach(TS.walk_grid(m.city, [g["map"]]), outside, plaza))
    check("inner ways to all gates", all(g.get("route") and 150 <= g["route"]["m"] <= 500 for g in m.gates),
          [(g["name"], g.get("route")) for g in m.gates])

    # 5. Deployment 11:16 (defenders in the city or on the wall, attackers in front of it)
    defn = [(118, 39), (-158, 45), (-64, 146), (-118, 92), (-162, 24), (-94, 116), (-94, 74), (-78, 90), (38, 25),
            (65, 214), (-64, 76), (31, -161), (-63, 107), (27, 13)]
    att = [(-390, 190), (-406, 167), (-422, 140), (-412, 103)]
    bad_d = [(p, m.place_of(*p)) for p in defn if "in front of the city" in m.place_of(*p) or m.place_of(*p).endswith("outside")]
    check("defenders 11:16 not in front of the city", not bad_d, bad_d)
    check("attackers 11:16 in front of the city", all(m.place_of(*p).startswith("in front of the city") for p in att),
          [m.place_of(*p) for p in att])
    check("east quarter behind the cliff counts as city", m.is_inside(*TS.to_game(742, 506)) is True)
    txt = m.text()
    check("text: square, gates, ways", "Square (victory point) at (136,37)" in txt and sum(1 for l in txt.splitlines() if l.startswith("- ") and " gate at (" in l) == 3 and "to the square" in txt,
          txt[:300])
    check("text short (under 2500 characters)", len(txt) < 2500, len(txt))

    # 5b. Probe targets for the bridge 4f
    pt = TS.probe_targets(m, "defender")
    lines = dict((l.split("=", 1)[0], l) for l in pt.splitlines() if "=" in l)
    check("probe targets: 3 gates with building number", pt.count("\ngate=") == 3 and "gate=7,106.0,248.0,North gate" in pt, pt[:300])
    check("probe targets: gate number points to a gate in building_list",
          all(m.city.buildings[int(l.split("=")[1].split(",")[0]) - 1]["cat"] == "gate" for l in pt.splitlines() if l.startswith("gate=")))
    check("probe targets: tower 1 is the tower from test 6", "tower=1,416.0,-132.0" in pt)
    check("probe targets: wall piece, block and free point", all(k in lines for k in ("wall", "blocked", "free")), list(lines))
    bx, bz = [float(v) for v in lines["blocked"].split("=")[1].split(",")]
    fx, fz = [float(v) for v in lines["free"].split("=")[1].split(",")]
    cb, cf = m._cell(*TS.to_map(bx, bz)), m._cell(*TS.to_map(fx, fz))
    check("probe targets: block not walkable, free point walkable", (not m.free[cb[1], cb[0]]) and m.free[cf[1], cf[0]])
    tmpd = tempfile.mkdtemp(prefix="twai_pb_")
    for role, pl, att, de in (("defender", "rom_rome", "rom_rome", "rom_epirus"), ("attacker", "rom_rome", "rom_epirus", "rom_rome")):
        pb = os.path.join(tmpd, "pb.txt")
        with open(pb, "w") as f:
            f.write("player_faction=%s\nattacker.faction=%s\ndefender.faction=%s\n" % (pl, att, de))
        check("role of the AI from twai_prebattle.txt: %s" % role, TS.ai_role_from_prebattle(pb) == role)
    shutil.rmtree(tmpd, ignore_errors=True)
    # old move test of 03.11. (test 4): 250/-135 failed in the game, 170/-135 worked
    c1, c2 = m._cell(*TS.to_map(250, -135)), m._cell(*TS.to_map(170, -135))
    check("test 4 of 03.11.: 250/-135 not walkable, 170/-135 walkable", (not m.free[c1[1], c1[0]]) and m.free[c2[1], c2[0]])

    # 6. Recognition
    f2 = os.path.join(MAPS, "20261105_111552_fight2_map.png")
    f1 = os.path.join(MAPS, "20261105_111549_fight1_map.png")
    feld = os.path.join(MAPS, "20261105_103932_fight2_map.png")
    if os.path.exists(f2):
        r = TS.recognize(f2, KARTEN)
        check("recognition Brundisium", r["ok"] and (r["tile"], r["size"]) == BRUND and r["score"] > 0.95, r)
    else:
        skip("recognition Brundisium", "photo missing")
    if os.path.exists(f1):
        check("photo without a map is not recognised", not TS.recognize(f1, KARTEN)["ok"])
    if os.path.exists(feld):
        r = TS.recognize(feld, KARTEN)
        check("field battle 10:39 is no city", not r["ok"], r)

    # 7. Wiring twai_terrain: analyze without Claude, terrain_text with city
    full = os.path.join(MAPS, "20261105_111552_fight2.png")
    if os.path.exists(full):
        tmp = tempfile.mkdtemp(prefix="twai_stadt_test_")
        saved_data = os.environ.get("TWAI_DATA")
        os.environ["TWAI_DATA"] = os.path.join(tmp, "twai", "data")   # temp game folder keeps its own data folder (else twai_mod\data wins)
        try:
            os.makedirs(os.path.join(tmp, "twai_maps"))
            img = os.path.join(tmp, "twai_maps", "20261105_111552_fight2.png")
            shutil.copy(full, img)
            with open(os.path.join(tmp, "twai_map_box.json"), "w") as f:
                json.dump({"3440x1440": [1464, 466, 1976, 977]}, f)
            old_dir, old_ask = tt.KARTEN_DIR, tt.ask_claude_image
            tt.KARTEN_DIR = os.path.abspath(KARTEN)   # os.path.join with an absolute path takes the absolute one

            def no_claude(*a, **k):
                raise AssertionError("Claude must not be asked for a city")
            tt.ask_claude_image = no_claude
            try:
                with open(os.path.join(tmp, "twai_prebattle.txt"), "w") as f:
                    f.write("player_faction=rom_rome\nattacker.faction=rom_rome\ndefender.faction=rom_epirus\n")
                out = tt.analyze(img, game_dir=tmp, logpath=os.path.join(tmp, "log.txt"))
                check("analyze: city without Claude", out.endswith("_city.json"), out)
                zt = os.path.join(tmp, "twai_stadt_ziele.txt")
                check("analyze: probe targets for the bridge written", os.path.exists(zt) and "ai_role=defender" in open(zt).read())
                c = json.load(open(out))
                check("analyze: city in the result", (c["tile"], c["size"]) == BRUND, c)
                with open(os.path.join(tmp, "twai_fight.txt"), "w") as f:
                    f.write("x")
                os.utime(os.path.join(tmp, "twai_fight.txt"), (time.time() - 30, time.time() - 30))
                logs = []
                txt = tt.terrain_text(tmp, {"units": []}, logs.append)
                check("terrain_text delivers the city", txt and txt.startswith("CITY MAP"), (txt or "")[:200])
                check("terrain_text sets place function and bounds", callable(tt.LAST_PLACE.get(tmp)) and tt.LAST_BOUNDS.get(tmp), logs)
            finally:
                tt.KARTEN_DIR, tt.ask_claude_image = old_dir, old_ask
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            if saved_data is None:
                os.environ.pop("TWAI_DATA", None)
            else:
                os.environ["TWAI_DATA"] = saved_data
    else:
        skip("wiring twai_terrain", "screenshot 11:15 missing")

    # 8. Situation report: place at every unit
    try:
        import test_twai_spieltest3 as S3
        t = S3.tactician()
        t.place_fn = m.place_of
        line = t.unit_line(S3.unit("E1.2", 104.5, 256.6), True)
        check("situation report: place stands at the unit", "at the North gate, outside" in line, line)
        t.place_fn = None
        check("situation report without city as before", " gate" not in t.unit_line(S3.unit("E1.2", 104.5, 256.6), True))
    except ImportError as e:
        skip("situation report", str(e))

print("\nRESULT stadt: %s (%d errors, %d skipped)" % ("OK" if not fails else "FAILED", len(fails), len(skipped)))
sys.exit(1 if fails else 0)
