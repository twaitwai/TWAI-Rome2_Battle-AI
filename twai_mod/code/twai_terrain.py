"""twai_terrain.py - terrain map from the map preview before the battle.

Flow:
  1. The campaign script twai_campaign2.lua writes twai_fight.txt when Attack is clicked in the preview window
     (new 2026-11-04 late: according to the owner the map appears only on the loading screen of the battle,
     not in the preview window).
  2. This program sees the new file and takes photos 2 / 4.5 / 8 / 12 s later. The first photo is evaluated at once
     while the further ones are made (2026-11-05: before, only after the last photo, 10 s wasted).
     The next photos are evaluated only if the first one showed no map.
  3. Claude looks for the map in the photo (pass 1), then reads the crop (pass 2) and returns a
     grid: terrain (forest, water, ford, road, houses, impassable), height levels from the
     contour lines, hills, wood patches, crossings, army markers.
  4. Result: twai_maps/<time>_terrain.json. twai_general.py takes the newest map, calibrates it with the
     positions of the armies at the start of the battle and sends it to Claude in the first message.

Commands:
  python twai_terrain.py watch --dir "<game folder>"     waits for twai_prebattle.txt (runs along in the starter)
  python twai_terrain.py snap --dir "<game folder>" --delay 5   photo by hand after 5 s, with evaluation
  python twai_terrain.py analyze <image.png>              evaluate only
  python twai_terrain.py show <map_terrain.json>          show the grid as text

New 2026-11-05 (game test 3):
  - Legend in twai_map_legend.json (classes for grid, lines and points, also for sieges: wall, gate,
    tower, square, lane). The task for Claude and the text for the commander are built from it.
  - Roads are dark brown to black in the preview image, water is blue. Claude had read a road as a river.
  - The crop of the map is remembered per screen size (twai_map_box.json): pass 1 is then skipped.
  - State in twai_terrain_status.json (photo, evaluation, done, failed). twai_general2.py uses it to wait
    with the battle plan until the map is read and calibrated.
  - Calibration: rotation is rounded to multiples of 90 degrees when it is close to one (twai_map_calib.json:
    rotation_snap_deg, rotation_snap_tol_deg). The army markers are centres of the deployment zones, not of the armies;
    the estimated rotation therefore varied (03:49: 1 degree, 04:39: -20 degrees on the same map).

New 2026-11-05 afternoon (city maps from the game data, twai_stadt.py):
  - Before pass 2 the map image is compared with all radar images of the city maps in twai_karten. If it is a
    city (match from 0.85, distance to the next from 0.05), Claude's evaluation is skipped: <image>_city.json
    is made, and terrain_text() returns the city from the game data (gates, square, paths, inside/outside) with a
    fixed conversion, without army markers. LAST_PLACE[game_dir] then gives a place in words for every position.
  - Without twai_karten or without a hit everything runs as before.

New 2026-11-05 evening (siege of Brundisium 14:23, plan B0):
  - After the click, photos continue every FIGHT_MORE_EVERY s until a map is recognized, at most FIGHT_MAX_S
    (14:23: all 4 photos still showed the campaign map or an empty map field). The newest photo is always
    evaluated, older ones are skipped.
  - An empty map field (remembered crop almost one dark colour) is recognized without Claude: no call, 0 tokens.
  - Region to city map in twai_karten/_regionen.json: remembered after every city recognition in a siege
    (region from twai_prebattle.txt). If no photo recognizes a city until FALLBACK_AFTER_S, the map comes from this
    list (<time>_region_city.json). If the region is known, this program does not ask Claude about the map image in
    sieges (the 24 x 24 grid is no good for cities).

Calibration (image -> game coordinates): via the army markers of the preview and the centres of gravity of the armies
at the first state of the battle. Whether the image is mirrored is still unknown; that is in
twai_map_calib.json ("mirror": false or true) and will be fixed in the first test with real images.
"""

import argparse
import cmath
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

import twai_paths as P
import time

from twai_diag import Diag, NullDiag, find_claude
import twai_mapzones as MZ   # MZ1: red AI zone, yellow player zone

HERE = os.path.dirname(os.path.abspath(__file__))
GRID = 24
MAP_MAX_AGE_S = 10 * 60   # older maps do not belong to this battle
FIGHT_SHOTS = (2.0, 4.5, 8.0, 12.0)   # seconds after the click on Attack (owner 2026-11-05: first after 2 s)
FIGHT_MORE_EVERY = 4.0    # then on every so many seconds as long as no map is recognized ...
FIGHT_MAX_S = 60.0        # ... at most this long after the click (siege 14:23: map came later)
FALLBACK_AFTER_S = 30.0   # siege with known region: this long after the click without a recognized city -> replacement
BLANK_STD = 15.0          # map field empty if the brightness varies this little (empty 6.7; maps 40 to 60)
REGIONS_FILE = "_regionen.json"   # in twai_karten: region from twai_prebattle.txt -> city map
PREBATTLE_MAX_AGE_S = 30 * 60
STATUS_FILE = "twai_terrain_status.json"
KARTEN_DIR = "twai_karten"
BOX_FILE = "twai_map_box.json"

_FALLBACK_LEGEND = {"cells": [
    {"char": ".", "key": "open", "label": "open", "use": "both", "hint": "open ground", "effect": "walkable"},
    {"char": "R", "key": "road", "label": "Road", "use": "both", "hint": "dark brown or black line = road, not river",
     "effect": "faster march"},
    {"char": "W", "key": "water", "label": "Water", "use": "both", "hint": "blue water", "effect": "passable only at a ford"},
    {"char": "F", "key": "crossing", "label": "Ford or bridge", "use": "both", "hint": "ford or bridge", "effect": "choke point"},
    {"char": "T", "key": "forest", "label": "Forest", "use": "both", "hint": "tree symbols", "effect": "hides, slows"},
    {"char": "G", "key": "grass", "label": "Tall grass", "use": "field", "hint": "long grass", "effect": "hides"},
    {"char": "#", "key": "blocked", "label": "Impassable", "use": "both", "hint": "cliffs", "effect": "impassable"},
    {"char": "H", "key": "buildings", "label": "Buildings", "use": "both", "hint": "buildings", "effect": "not walkable"}],
    "lines": [{"key": "road", "label": "Road", "hint": "roads"}, {"key": "river", "label": "River", "hint": "rivers"}],
    "points": [{"key": "hill", "label": "Hilltop", "hint": "hill top"}]}


def load_legend(path=None):
    """Legend from twai_map_legend.json (next to this script), otherwise a small built-in one."""
    for p in [path, os.path.join(HERE, "twai_map_legend.json")]:
        if p and os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    leg = json.load(f)
                if leg.get("cells"):
                    return leg
            except (OSError, ValueError):
                pass
    return _FALLBACK_LEGEND


LEGEND = load_legend()
TERRAIN_CHARS = {c["char"]: c["label"] for c in LEGEND["cells"]}

LOCATE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["map_visible", "box"],
    "properties": {
        "map_visible": {"type": "boolean"},
        "box": {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4},
        "notes": {"type": "string"},
    },
}

_cell = {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2}
TERRAIN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["map_visible", "terrain", "heights", "hills", "woods", "crossings", "armies", "lines", "points"],
    "properties": {
        "map_visible": {"type": "boolean"},
        "lines": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                  "required": ["kind", "cells"],
                  "properties": {"kind": {"type": "string", "enum": [l["key"] for l in LEGEND.get("lines", [])] or ["road"]},
                                 "cells": {"type": "array", "items": _cell}}}},
        "points": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                   "required": ["kind", "cell"],
                   "properties": {"kind": {"type": "string", "enum": [p["key"] for p in LEGEND.get("points", [])] or ["hill"]},
                                  "cell": _cell, "label": {"type": "string"}}}},
        "terrain": {"type": "array", "items": {"type": "string"}, "minItems": GRID, "maxItems": GRID},
        "heights": {"type": "array", "items": {"type": "string"}, "minItems": GRID, "maxItems": GRID},
        "hills": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                  "required": ["cell", "height", "radius"],
                  "properties": {"cell": _cell, "height": {"type": "integer"}, "radius": {"type": "number"}}}},
        "woods": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                  "required": ["cell", "radius"], "properties": {"cell": _cell, "radius": {"type": "number"}}}},
        "crossings": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                      "required": ["cell", "kind"], "properties": {"cell": _cell, "kind": {"type": "string"}}}},
        "armies": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                   "required": ["cell", "color", "side"],
                   "properties": {"cell": _cell, "color": {"type": "string"},
                                  "side": {"type": "string", "enum": ["player", "enemy", "unknown"]}}}},
        "notes": {"type": "string"},
    },
}

LOCATE_PROMPT = """Read the image file {name}. It is a screenshot of Total War: Rome II, taken a few seconds after a
campaign battle was started, usually while the battle is loading. The loading screen may show a top-down map of the
battlefield (with terrain colours and usually contour lines), possibly small or at the side. Find it. Artwork, tips and
the 3D view are not the map. Answer map_visible (true or false) and box = [left, top, right, bottom]
in pixels of the full screenshot ({w} x {h} pixels), tight around the map itself without frames or buttons."""

def terrain_prompt(name, g=GRID, legend=None):
    """Task for Claude for pass 2, built from the legend."""
    leg = legend or LEGEND
    cells = "\n".join("  %s %s: %s" % (c["char"], c["key"], c["hint"]) for c in leg["cells"])
    lines = "\n".join("  %s: %s" % (l["key"], l["hint"]) for l in leg.get("lines", []))
    points = "\n".join("  %s: %s" % (p["key"], p["hint"]) for p in leg.get("points", []))
    return """Read the image file %(name)s. It should be a top-down map of a Total War: Rome II battlefield, cut out of the
loading screen. If it is not such a map (artwork, 3D view, text), answer map_visible false and empty lists.
Translate it into a grid of %(g)d rows and %(g)d columns. Row 0 is the top edge of the image, column 0 the left edge.
terrain: %(g)d strings of exactly %(g)d characters, one per row, one character per cell from this legend:
%(cells)s
  Important: on these maps ROADS are dark brown or nearly black bands; WATER is blue or teal. Do not call a dark line
  a river. Mark forest cells with T in the grid as well as listing the patches under woods.
heights: %(g)d strings of exactly %(g)d digits 0 to 9 from the contour lines and shading: 0 lowest ground on this map,
  9 highest. Use the same digit across flat areas. Coloured deployment zones and shadows are not height.
hills: every distinct hill or ridge top: cell [row, col] of its top, height digit, radius in cells.
woods: every distinct forest patch: cell [row, col] of its middle, radius in cells.
crossings: every bridge or ford: cell [row, col] and kind ("bridge" or "ford").
lines: linear features, each as kind and cells [[row, col], ...] in order along it (every 2 to 3 cells is enough):
%(lines)s
points: single features, each as kind, cell [row, col] and an optional short label:
%(points)s
armies: army markers, banners, deployment zones or unit icons you can see: cell [row, col] of their middle, their colour,
  and side if the image makes it clear which is the player's ("player") and which the enemy's ("enemy"), else "unknown".
%(zones)snotes: one or two sentences on anything important that the grid cannot show (for example: the map is rotated,
  part of it is hidden, or which army is the player's and why).
Be faithful to the image. Do not invent features. If unsure, prefer what the colours show most clearly.""" % {
        "name": name, "g": g, "cells": cells, "lines": lines, "points": points,
        "zones": MZ.PROMPT_NOTE if MZ.MAPZONES_ON else ""}   # MZ1


def log(msg, path=None):
    line = time.strftime("%H:%M:%S ") + str(msg)
    print(line)
    if path:
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass


# ---------------------------------------------------------------- Photo

SNAP_METHOD = None   # how the last photo was taken, for the log


_CAM = None


def snap_dxcam(path):
    """Photo via DXGI Desktop Duplication (package dxcam). Sees the image that is really on the screen,
    even when the game draws past Windows (fullscreen, borderless window with Independent Flip, DLSS extra).
    2026-11-04: Pillow ImageGrab returned the loading screen from the game start instead of the preview in windowed mode,
    while the overlay at the top right was up to date. So the game picture did not come through Windows."""
    global _CAM
    import dxcam   # needs opencv (cv2); was missing on 2026-11-04, the starter now installs it too
    from PIL import Image
    if _CAM is None:
        _CAM = dxcam.create(output_color="RGB")
    cam = _CAM
    if cam is None:
        raise RuntimeError("dxcam.create returned nothing")
    frame = None
    end = time.time() + 2.0
    while frame is None and time.time() < end:   # grab returns None as long as there is no new frame
        frame = cam.grab()
        if frame is None:
            time.sleep(0.05)
    if frame is None:
        raise RuntimeError("dxcam: no frame in 2 s")
    Image.fromarray(frame).save(path)
    return path


def snap(path):
    """Screenshot of the main screen: first dxcam, then Pillow ImageGrab, finally mss."""
    global SNAP_METHOD
    errs = []
    try:
        snap_dxcam(path)
        SNAP_METHOD = "dxcam"
        return path
    except Exception as e:  # noqa
        errs.append("dxcam: %s" % e)
    try:
        from PIL import ImageGrab
        ImageGrab.grab().save(path)
        SNAP_METHOD = "ImageGrab, may return an old picture in the game; " + errs[0]
        return path
    except Exception as e:  # noqa
        errs.append("ImageGrab: %s" % e)
    try:
        import mss
        with mss.mss() as m:
            m.shot(mon=1, output=path)
        SNAP_METHOD = "mss"
        return path
    except Exception as e:  # noqa
        errs.append("mss: %s" % e)
    raise RuntimeError("Screenshot not possible: " + " / ".join(errs))


# ---------------------------------------------------------------- Claude reads the image

def ask_claude_image(image_path, prompt, schema, model="sonnet", timeout=180):
    """One claude -p call that has only the read tool and reads the image in its own folder."""
    exe = find_claude() or "claude"
    work = tempfile.mkdtemp(prefix="twai_map_")
    name = os.path.basename(image_path)
    shutil.copy(image_path, os.path.join(work, name))
    cmd = [exe, "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(schema), "--model", model,
           "--tools", "Read", "--allowedTools", "Read", "--strict-mcp-config", "--no-session-persistence"]
    t0 = time.time()
    r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        raise RuntimeError("claude did not answer JSON: %s %s" % (r.stdout[:300], r.stderr[:300]))
    res = out.get("structured_output")
    if not isinstance(res, dict):
        raise RuntimeError("no structured result: %s" % str(out.get("result"))[:300])
    res["_seconds"] = round(time.time() - t0, 1)
    return res


def _box_cache(game_dir):
    if not game_dir:
        return {}
    try:
        with open(P.data_path(game_dir, BOX_FILE), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_box(game_dir, key, box):
    if not game_dir:
        return
    c = _box_cache(game_dir)
    c[key] = box
    try:
        with open(P.data_path(game_dir, BOX_FILE, write=True), "w", encoding="utf-8") as f:
            json.dump(c, f)
    except OSError:
        pass


def is_blank(img):
    """True if the image is almost one colour (empty map field on the loading screen, 14:23:53)."""
    try:
        import numpy as np
        a = np.asarray(img.convert("L"), dtype=np.float32)
        return float(a.std()) < BLANK_STD
    except Exception:  # noqa
        return False


def analyze(image_path, model="sonnet", logpath=None, game_dir=None, claude_ok=True):
    """Find the map (pass 1, skipped when a crop is remembered), then read the crop (pass 2).
    Saves <image>_terrain.json or <image>_city.json.
    claude_ok=False: only the city recognition (0 tokens), Claude is not asked."""
    from PIL import Image
    img = Image.open(image_path)
    w, h = img.size
    base = os.path.splitext(image_path)[0]
    key = "%dx%d" % (w, h)
    cached = _box_cache(game_dir).get(key)
    tries = [("remembered", cached)] if cached else []
    if claude_ok or not cached:
        tries.append(("suchen", None))
    if not claude_ok and not cached:
        raise RuntimeError("no map in the image (no remembered crop, Claude not asked)")
    last_err = None
    for how, box in tries:
        if box is None:
            loc = ask_claude_image(image_path, LOCATE_PROMPT.format(name=os.path.basename(image_path), w=w, h=h),
                                   LOCATE_SCHEMA, model)
            log("Pass 1 (%.0f s): map %s at %s" % (loc["_seconds"], "visible" if loc["map_visible"] else "NOT visible",
                                                           loc.get("box")), logpath)
            if not loc["map_visible"]:
                raise RuntimeError("no map in the image: %s" % loc.get("notes", ""))
            box = loc["box"]
        else:
            log("Pass 1 skipped: remembered crop %s for %s" % (box, key), logpath)
        l, t, r, b = box
        l, t, r, b = max(0, l), max(0, t), min(w, r), min(h, b)
        if r - l < 50 or b - t < 50:
            last_err = RuntimeError("Map crop too small: %s" % box)
            continue
        crop_path = base + "_map.png"
        crop = img.crop((l, t, r, b))
        if how == "remembered" and is_blank(crop):
            # empty map field: the map is still loading. Do not search, do not ask Claude (0 tokens).
            log("Map field empty (%s), without Claude" % os.path.basename(image_path), logpath)
            raise RuntimeError("no map in the image (map field empty)")
        if max(crop.size) < 900:  # enlarge a small preview so that contour lines stay readable
            k = 900.0 / max(crop.size)
            crop = crop.resize((int(crop.size[0] * k), int(crop.size[1] * k)), Image.LANCZOS)
        crop.save(crop_path)
        city = try_city(crop, game_dir or P.game_of(image_path), logpath)
        if city:
            city.update({"box": [l, t, r, b], "screen": [w, h], "image": os.path.basename(image_path), "created": time.time()})
            out_path = base + "_city.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(city, f, ensure_ascii=False, indent=1)
            if how == "suchen":
                _save_box(game_dir, key, [l, t, r, b])
            log("City recognized: %s %s (match %.2f, next %.2f %s), map from the game data, no "
                "evaluation by Claude -> %s" % (city["tile"], city["size"], city["score"], city["second"],
                                                  city["second_name"], out_path), logpath)
            gd = game_dir or P.game_of(image_path)
            remember_region(gd, city, logpath)
            write_probe_targets(gd, city, logpath)
            return out_path
        if not claude_ok:
            last_err = RuntimeError("no map in the image (no city recognized, Claude not asked)")
            continue
        ter = ask_claude_image(crop_path, terrain_prompt(os.path.basename(crop_path)), TERRAIN_SCHEMA, model)
        if not ter.get("map_visible", True):
            last_err = RuntimeError("no map in the image (crop %s, %s)" % (how, ter.get("notes", "")))
            log("Pass 2: no map in the crop (%s)" % how, logpath)
            continue
        ter = clean_terrain(ter)
        if MZ.MAPZONES_ON:  # MZ1: deployment zone edges by pixel scan of the crop
            ter["zones"] = MZ.scan_safe(crop_path)
        ter["box"] = [l, t, r, b]
        ter["screen"] = [w, h]
        ter["image"] = os.path.basename(image_path)
        ter["created"] = time.time()
        out_path = base + "_terrain.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(ter, f, ensure_ascii=False, indent=1)
        if how == "suchen":
            _save_box(game_dir, key, [l, t, r, b])
        roads = sum(1 for x in ter.get("lines", []) if x.get("kind") == "road")
        rivers = sum(1 for x in ter.get("lines", []) if x.get("kind") == "river")
        log("Pass 2 (%.0f s): %d hills, %d wood patches, %d roads, %d rivers, %d crossings, %d points, "
            "%d army markers -> %s" % (ter["_seconds"], len(ter["hills"]), len(ter["woods"]), roads, rivers,
                                     len(ter["crossings"]), len(ter.get("points", [])), len(ter["armies"]), out_path),
            logpath)
        return out_path
    raise last_err or RuntimeError("no map in the image")


def try_city(img, game_dir, logpath=None):
    """Recognize a city map in the map image (twai_stadt.recognize). None if it is not a certain city."""
    karten = P.data_path(game_dir, KARTEN_DIR) if game_dir else None
    if not karten or not os.path.isdir(karten):
        return None
    try:
        import twai_stadt
        res = twai_stadt.recognize(img, karten)
    except Exception as e:  # noqa
        log("City recognition failed: %s" % e, logpath)
        return None
    if not res.get("ok"):
        if res.get("score", 0) >= 0.6:
            log("no city recognized with certainty (best %s %s %.2f, next %.2f)" % (
                res.get("tile"), res.get("size"), res.get("score", 0), res.get("second", 0)), logpath)
        return None
    return res


def read_prebattle(game_dir, max_age=PREBATTLE_MAX_AGE_S):
    """twai_prebattle.txt as dict, only if at most max_age seconds old. Otherwise {}."""
    p = os.path.join(game_dir, "twai_prebattle.txt")
    try:
        if max_age is not None and time.time() - os.path.getmtime(p) > max_age:
            return {}
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l)
    except OSError:
        return {}


def siege_region(kv):
    """Region of the besieged settlement (e.g. emp_italia_brundisium) or None if it is not a siege."""
    if kv.get("pb.seige_battle") != "true" and not str(kv.get("pb.battle_type", "")).startswith("settlement"):
        return None
    for k in ("defender.region", "attacker.region"):
        v = kv.get(k)
        if v and v not in ("-", "nil"):
            return v
    return None


def load_regions(game_dir):
    try:
        with open(os.path.join(P.data_path(game_dir, KARTEN_DIR), REGIONS_FILE), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def remember_region(game_dir, city, logpath=None):
    """After a city recognition in a siege: remember region -> city map (replacement when no photo matches)."""
    region = siege_region(read_prebattle(game_dir))
    if not region:
        return
    d = load_regions(game_dir)
    new = {"tile": city["tile"], "size": city["size"], "score": city.get("score"), "seen": time.strftime("%Y-%m-%d %H:%M")}
    old = d.get(region)
    if old and (old.get("tile"), old.get("size")) == (new["tile"], new["size"]):
        return
    d[region] = new
    try:
        tmp = os.path.join(P.data_path(game_dir, KARTEN_DIR), REGIONS_FILE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, os.path.join(P.data_path(game_dir, KARTEN_DIR), REGIONS_FILE))
        log("Region remembered: %s is %s %s%s" % (region, new["tile"], new["size"],
                                               (" (before %s %s)" % (old["tile"], old["size"])) if old else ""), logpath)
    except OSError as e:
        log("Region not remembered: %s" % e, logpath)


def region_city(game_dir):
    """City map from the remembered region of the upcoming siege, or None."""
    region = siege_region(read_prebattle(game_dir))
    if not region:
        return None
    hit = load_regions(game_dir).get(region)
    if not hit or not hit.get("tile") or not hit.get("size"):
        return None
    if not os.path.isdir(P.data_path(game_dir, KARTEN_DIR)):
        return None
    return {"ok": True, "tile": hit["tile"], "size": hit["size"], "score": 0.0, "second": 0.0,
            "second_name": "-", "source": "region", "region": region}


def write_region_city(game_dir, logpath=None):
    """Replacement: <time>_region_city.json in twai_maps from the remembered region. Path or None."""
    city = region_city(game_dir)
    if not city:
        return None
    city.update({"image": None, "created": time.time()})
    maps = P.data_path(game_dir, "twai_maps", write=True)
    os.makedirs(maps, exist_ok=True)
    out = os.path.join(maps, "%s_region_city.json" % time.strftime("%Y%m%d_%H%M%S"))
    with open(out, "w", encoding="utf-8") as f:
        json.dump(city, f, ensure_ascii=False, indent=1)
    log("City recognized: %s %s from the region %s (no photo matched), map from the game data -> %s" % (
        city["tile"], city["size"], city["region"], out), logpath)
    write_probe_targets(game_dir, city, logpath)
    return out


PROBE_TARGETS = "twai_stadt_ziele.txt"


def write_probe_targets(game_dir, city, logpath=None):
    """Targets for the siege probe of bridge 4f (gates, towers, wall pieces, house block) into the game folder."""
    try:
        import twai_stadt
        m = twai_stadt.CityModel.get(P.data_path(game_dir, KARTEN_DIR), city["tile"], city["size"])
        role = twai_stadt.ai_role_from_prebattle(os.path.join(game_dir, "twai_prebattle.txt"))
        txt = twai_stadt.probe_targets(m, role)
        tmp = os.path.join(game_dir, PROBE_TARGETS + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(txt)
        os.replace(tmp, os.path.join(game_dir, PROBE_TARGETS))
        log("Probe targets written for the bridge (%d lines, AI is %s)" % (txt.count("\n"), role), logpath)
    except Exception as e:  # noqa
        log("Probe targets not written: %s" % e, logpath)


def clean_terrain(t):
    """Bring lines to GRID characters, treat unknown characters as open."""
    def fix(rows, allowed, fill):
        rows = list(rows)[:GRID] + [fill * GRID] * max(0, GRID - len(rows))
        return [("".join(c if c in allowed else fill for c in r) + fill * GRID)[:GRID] for r in rows]
    t["terrain"] = fix(t.get("terrain", []), set(TERRAIN_CHARS), ".")
    t["heights"] = fix(t.get("heights", []), set("0123456789"), "0")
    t.setdefault("lines", [])
    t.setdefault("points", [])
    # wood patches also in the grid (game test 3: forest was only in the list)
    rows = [list(r) for r in t["terrain"]]
    for wd in t.get("woods") or []:
        try:
            r0, c0 = wd["cell"]
            rad = max(0.5, float(wd.get("radius") or 1))
        except (KeyError, TypeError, ValueError):
            continue
        for r in range(max(0, int(r0 - rad)), min(GRID, int(r0 + rad) + 1)):
            for c in range(max(0, int(c0 - rad)), min(GRID, int(c0 + rad) + 1)):
                if (r - r0) ** 2 + (c - c0) ** 2 <= rad * rad and rows[r][c] == ".":
                    rows[r][c] = "T"
    t["terrain"] = ["".join(r) for r in rows]
    return t


# ---------------------------------------------------------------- Calibration

def load_calib(game_dir):
    try:
        with open(P.data_path(game_dir, "twai_map_calib.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class MapFrame:
    """Mapping grid cell (row, col) -> game coordinate (x, z) as a similarity transform:
    same scale in both directions, rotation allowed, mirroring according to twai_map_calib.json."""

    def __init__(self, a, b, mirror):
        self.a, self.b, self.mirror = a, b, mirror

    def _w(self, row, col):
        # image: column to the right, row downwards. Without mirroring: row downwards = game z falls.
        return complex(col + 0.5, -(row + 0.5)) if not self.mirror else complex(col + 0.5, row + 0.5)

    def to_game(self, row, col):
        p = self.a * self._w(row, col) + self.b
        return p.real, p.imag

    def to_cell(self, x, z):
        w = (complex(x, z) - self.b) / self.a
        col = w.real - 0.5
        row = (-w.imag if not self.mirror else w.imag) - 0.5
        return row, col

    @property
    def cell_m(self):
        return abs(self.a)


def calibrate(ter, st, calib=None):
    """Calibrates via the army markers. Returns (MapFrame or None, reason)."""
    calib = calib or {}
    mirror = bool(calib.get("mirror", False))
    if "a" in calib and "b" in calib:  # fixed calibration by hand
        return MapFrame(complex(*calib["a"]), complex(*calib["b"]), mirror), "fixed calibration from twai_map_calib.json"
    mine = [u for u in st["units"] if u["side"] == "A" and u["men"] > 0 and u["kind"] != "ship"]
    foes = [u for u in st["units"] if u["side"] == "E" and u["men"] > 0 and u["kind"] != "ship"]
    if not mine or not foes:
        return None, "no two armies in the state"
    ai_c = complex(sum(u["x"] for u in mine) / len(mine), sum(u["z"] for u in mine) / len(mine))
    pl_c = complex(sum(u["x"] for u in foes) / len(foes), sum(u["z"] for u in foes) / len(foes))
    armies = ter.get("armies") or []
    player = [m for m in armies if m["side"] == "player"]
    enemy = [m for m in armies if m["side"] == "enemy"]
    if not (player and enemy):
        # Owner 2026-11-05: on the preview map the AI is always red, the player yellow/orange
        colors = calib.get("player_colors") or ["yellow", "orange", "gold", "amber"]
        player = [m for m in armies if any(c in m["color"].lower() for c in colors)]
        enemy = [m for m in armies if m not in player]
    if MZ.MAPZONES_ON:  # MZ1: AI = side enemy or ai_colors, player = player_colors; missing ones from the zone scan
        player, enemy = MZ.split(armies, ter.get("zones"), calib)
    if not (player and enemy):
        return None, "Army markers not unambiguous (player and AI not distinguishable)"

    def mean_cell(ms):
        return sum(m["cell"][0] for m in ms) / len(ms), sum(m["cell"][1] for m in ms) / len(ms)
    frame0 = MapFrame(1, 0, mirror)
    w_pl = frame0._w(*mean_cell(player))
    w_ai = frame0._w(*mean_cell(enemy))
    if abs(w_pl - w_ai) < 1.0:
        return None, "Army markers lie too close together"
    a = (pl_c - ai_c) / (w_pl - w_ai)
    m = abs(a)
    if not (5.0 <= m <= 300.0):
        return None, "implausible scale %.1f m per cell" % m
    rot = math.degrees(cmath.phase(a))
    snap = float(calib.get("rotation_snap_deg", 90) or 0)
    tol = float(calib.get("rotation_snap_tol_deg", 35))
    note = ""
    if snap > 0:
        k = round(rot / snap) * snap
        if abs(rot - k) <= tol:
            if abs(rot - k) > 0.5:
                note = ", estimated %.0f degrees, rounded" % rot
            rot = k
            a = cmath.rect(m, math.radians(rot))
    # put the middle between the markers on the middle between the armies
    b = (pl_c + ai_c) / 2 - a * (w_pl + w_ai) / 2
    return MapFrame(a, b, mirror), "Calibration via army markers: %.0f m per cell, rotation %.0f degrees%s" % (m, rot, note)


# ---------------------------------------------------------------- Text for Claude

def render(ter, frame, n=GRID):
    """Terrain map in game coordinates: north (high z) at the top, east (high x) to the right."""
    corners = [frame.to_game(r, c) for r, c in ((-0.5, -0.5), (-0.5, GRID - 0.5), (GRID - 0.5, -0.5), (GRID - 0.5, GRID - 0.5))]
    xs, zs = [p[0] for p in corners], [p[1] for p in corners]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    step = max(x1 - x0, z1 - z0) / n
    rows_t, rows_h = [], []
    for i in range(n):
        z = z1 - (i + 0.5) * step
        lt, lh = [], []
        for j in range(n):
            x = x0 + (j + 0.5) * step
            r, c = frame.to_cell(x, z)
            r, c = int(round(r)), int(round(c))
            if 0 <= r < GRID and 0 <= c < GRID:
                lt.append(ter["terrain"][r][c])
                lh.append(ter["heights"][r][c])
            else:
                lt.append(" ")
                lh.append(" ")
        rows_t.append("".join(lt))
        rows_h.append("".join(lh))

    def g(cell):
        x, z = frame.to_game(cell[0], cell[1])
        return "(%d,%d)" % (round(x / 5) * 5, round(z / 5) * 5)
    out = ["TERRAIN MAP (from the map preview, rough; north = high z at the top, east = high x to the right)",
           "Each character is a field of %d m. First column x=%d, last x=%d. Top row z=%d, bottom row z=%d." % (
               round(step), round(x0 + step / 2), round(x1 - step / 2), round(z1 - step / 2), round(z0 + step / 2)),
           "Characters: " + legend_text(ter) + ". Empty: outside the map.",
           "", "Terrain:"] + ["  " + r for r in rows_t] + ["", "Height (0 low to 9 high):"] + ["  " + r for r in rows_h]
    if ter.get("hills"):
        out += ["", "Hills: " + "; ".join("Top at %s height %d, radius %d m" % (g(h["cell"]), h["height"],
                                                                                    h["radius"] * frame.cell_m)
                                           for h in sorted(ter["hills"], key=lambda h: -h["height"]))]
    if ter.get("woods"):
        out += ["Wood patches: " + "; ".join("Centre %s radius %d m" % (g(w["cell"]), w["radius"] * frame.cell_m)
                                            for w in ter["woods"])]
    if ter.get("crossings"):
        out += ["Crossings: " + "; ".join("%s at %s" % ("bridge" if c["kind"] == "bridge" else "ford", g(c["cell"]))
                                           for c in ter["crossings"])]
    names_l = {l["key"]: l["label"] for l in LEGEND.get("lines", [])}
    for ln in ter.get("lines") or []:
        pts = ln.get("cells") or []
        if len(pts) < 2:
            continue
        if len(pts) > 8:   # at most 8 points per line, start and end are kept
            idx = sorted({round(i * (len(pts) - 1) / 7.0) for i in range(8)})
            pts = [pts[i] for i in idx]
        out += ["%s via %s" % (names_l.get(ln.get("kind"), ln.get("kind")), " - ".join(g(c) for c in pts))]
    names_p = {p["key"]: p["label"] for p in LEGEND.get("points", [])}
    pts = [p for p in ter.get("points") or [] if p.get("cell")]
    if pts:
        out += ["Points: " + "; ".join("%s%s at %s" % (names_p.get(p.get("kind"), p.get("kind")),
                                                      (" " + p["label"]) if p.get("label") else "", g(p["cell"]))
                                       for p in pts[:20])]
    if ter.get("notes"):
        out += ["Note on the map: " + ter["notes"]]
    return "\n".join(out)


def legend_text(ter):
    """Only the characters that occur on this map, with their effect."""
    used = set("".join(ter.get("terrain") or []))
    parts = []
    for c in LEGEND["cells"]:
        if c["char"] in used or c["char"] == ".":
            parts.append("%s %s" % (c["char"], c.get("effect") or c["label"]))
    return "; ".join(parts)


def bounds(ter, frame):
    """Rectangle of the map in game coordinates (x0, x1, z0, z1)."""
    corners = [frame.to_game(r, c) for r, c in ((-0.5, -0.5), (-0.5, GRID - 0.5), (GRID - 0.5, -0.5), (GRID - 0.5, GRID - 0.5))]
    xs, zs = [p[0] for p in corners], [p[1] for p in corners]
    return min(xs), max(xs), min(zs), max(zs)


# ---------------------------------------------------------------- State for the commander

def write_status(game_dir, **kw):
    kw["t"] = time.time()
    try:
        tmp = os.path.join(game_dir, STATUS_FILE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(kw, f)
        os.replace(tmp, os.path.join(game_dir, STATUS_FILE))
    except OSError:
        pass


def read_status(game_dir):
    try:
        with open(os.path.join(game_dir, STATUS_FILE), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def map_pending(game_dir, now=None):
    """True as long as the map is still being made after the last click on Attack (at most 3 minutes ago)."""
    now = now or time.time()
    stt = read_status(game_dir)
    if not stt or now - stt.get("fight", 0) > 180:
        return False
    return stt.get("state") in ("shooting", "analyzing")


def newest_map(game_dir, now=None, pattern="*_terrain.json"):
    files = sorted(glob.glob(os.path.join(P.data_path(game_dir, "twai_maps"), pattern)), key=os.path.getmtime)
    if not files:
        return None
    path = files[-1]
    if (now or time.time()) - os.path.getmtime(path) > MAP_MAX_AGE_S:
        return None
    # map must have been made after the last click on Attack, otherwise it belongs to the previous battle
    try:
        fight = os.path.getmtime(os.path.join(game_dir, "twai_fight.txt"))
        if os.path.getmtime(path) < fight - 5:
            return None
    except OSError:
        pass
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def terrain_text(game_dir, st, logfn=print, diag=None, quiet=False):
    """For twai_general.py: load the newest map, calibrate, as text. None if nothing usable is there.
    quiet: later attempts in the same battle, without log and warning, as long as no map is there."""
    diag = diag or NullDiag()
    try:
        city = newest_map(game_dir, pattern="*_city.json")
    except (OSError, ValueError):
        city = None
    if city:
        txt = city_text(game_dir, city, logfn, diag)
        if txt:
            return txt
    try:
        ter = newest_map(game_dir)
    except (OSError, ValueError) as e:
        logfn("Map not readable: %s" % e)
        diag.error("E306", "Map file not readable: %s" % e)
        return None
    if not ter:
        if quiet:
            return None
        if _game_map(game_dir):   # TERR2c: the game battle map gives heights and ground: no warning E306
            logfn("no photo map (photos %s): heights and ground from the game battle map (TERR2, TERR2c)"
                  % ("off" if not PHOTO_ON else "without a map"))
            return None
        logfn("no current terrain map (the evaluation after the click on Attack may still be running)")
        diag.warn("E306", "no *_terrain.json of the last %d minutes in twai_maps" % (MAP_MAX_AGE_S // 60))
        return None
    frame, why = calibrate(ter, st, load_calib(game_dir))
    logfn("Terrain map %s: %s" % (ter.get("image"), why))
    if frame is None:
        diag.warn("E305", "%s: %s; army markers according to the map: %s" % (ter.get("image"), why, ter.get("armies")))
        return None
    LAST_BOUNDS[game_dir] = bounds(ter, frame)
    LAST_MAP[game_dir] = (ter, frame)   # TR1: the grid with the same frame for the tactician (twai_terrainmap)
    return render(ter, frame)


def _game_map(game_dir):
    """True when the coming battle gets heights and ground from the game files (twai_terrground.game_map_expected)."""
    try:
        import twai_terrground as TG
        return TG.game_map_expected(game_dir)
    except Exception:  # noqa
        return False


LAST_BOUNDS = {}   # game folder -> map rectangle of the last calibrated map (for the general's retreat)
LAST_MAP = {}      # game folder -> (map dict, MapFrame) of the last calibrated field map (TR1 vision source)
LAST_PLACE = {}    # game folder -> function (x, z) -> place in words (only for city maps)
LAST_CITY = {}     # game folder -> twai_stadt.CityModel (only for city maps, for the tactician's siege mode)


def city_text(game_dir, city, logfn=print, diag=None):
    """City from the game data as text for Claude. Sets LAST_BOUNDS and LAST_PLACE."""
    diag = diag or NullDiag()
    try:
        import twai_stadt
        m = twai_stadt.CityModel.get(P.data_path(game_dir, KARTEN_DIR), city["tile"], city["size"])
        txt = m.text()
    except Exception as e:  # noqa
        logfn("City map %s %s not readable: %s" % (city.get("tile"), city.get("size"), e))
        diag.error("E307", "%s %s: %s" % (city.get("tile"), city.get("size"), e), e)
        return None
    LAST_BOUNDS[game_dir] = m.bounds
    LAST_PLACE[game_dir] = m.place_of
    m.source = city.get("source")   # "region": from the remembered region, the tactician then checks all sizes
    LAST_CITY[game_dir] = m
    how = ("from the region %s" % city.get("region")) if city.get("source") == "region" else (
        "recognized %.2f" % (city.get("score") or 0))
    logfn("City map %s %s from the game data (%s): %d gates, square at (%d,%d)" % (
        city["tile"], city["size"], how, len(m.gates), m.plaza[0], m.plaza[1]))
    return txt


# ---------------------------------------------------------------- Photo series after the click

def shot_times():
    """Times of the photos after the click (seconds)."""
    out = list(FIGHT_SHOTS)
    t = out[-1] + FIGHT_MORE_EVERY
    while t <= FIGHT_MAX_S + 1e-6:
        out.append(round(t, 1))
        t += FIGHT_MORE_EVERY
    return out


SHOT_PURGE_ON = True      # owner 25.11.: a new battle deletes every photo of the last one in twai_maps (8 GB grew)
SHOT_STOP_ON = True       # owner 25.11.: photos of the loading screen only, none once the battle runs
PHOTO_ON = False          # TERR2c (owner 30.11.: no more photos): off = no loading screen photo after the click; the
#                           game battle map gives heights and ground (twai_battlemap, twai_terrground), a siege with a
#                           known region still gets its city map (no_photos). On = the photo series as before.
SIEGE_PHOTO_ON = True     # TERR2c fix 30.11.: a siege of a region not remembered yet still takes photos (only
#                           source of the city recognition so far; every region is new for a new player).
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp")


def purge_shots(game_dir, logpath=None):
    """Deletes every photo (png, jpg, bmp) in twai_maps; json and txt files stay. Returns the number deleted."""
    if not SHOT_PURGE_ON:
        return 0
    n = 0
    try:
        maps = P.data_path(game_dir, "twai_maps")
        for name in os.listdir(maps):
            if name.lower().endswith(IMAGE_EXT):
                try:
                    os.remove(os.path.join(maps, name))
                    n += 1
                except OSError:
                    pass
    except OSError:
        return n
    if n:
        log("Photos of the last battle deleted: %d" % n, logpath)
    return n


def battle_running(game_dir, t_click):
    """True once the bridge writes twai_state.txt after the click: the loading screen is over, no more photos."""
    if not SHOT_STOP_ON:
        return False
    try:
        return os.path.getmtime(os.path.join(game_dir, "twai_state.txt")) > t_click + 1.0
    except OSError:
        return False


def on_click(t_click, shoot, take, game_dir, logpath=None):
    """Click on Attack: the photo series (burst) when PHOTO_ON, else no_photos. Returns what they return.
    TERR2c fix 30.11.: a siege whose region is not remembered yet still takes the photo series (SIEGE_PHOTO_ON):
    the city recognition has no other source yet, and a new player knows no region."""
    if PHOTO_ON or (SIEGE_PHOTO_ON and siege_region(read_prebattle(game_dir)) and region_city(game_dir) is None):
        return burst(t_click, shoot, take, game_dir, logpath)
    return no_photos(t_click, game_dir, logpath)


def no_photos(t_click, game_dir, logpath=None):
    """TERR2c: no photo after the click (dxcam, Pillow and mss stay unused). A siege with a remembered region gets
    its city map at once (as the photo series did after FALLBACK_AFTER_S). Returns "region" or "off"."""
    purge_shots(game_dir, logpath)
    city = write_region_city(game_dir, logpath)
    if city:
        write_status(game_dir, state="done", fight=t_click, image=os.path.basename(city), source="region")
        return "region"
    write_status(game_dir, state="off", fight=t_click)
    log("Photos off (TERR2c): no loading screen photo; field battles take heights and ground from the game battle map",
        logpath)
    return "off"


def burst(t_click, shoot, take, game_dir, logpath=None, clock=time.time, sleep=time.sleep):
    """Photo series (see fight_burst). shoot(reason, suffix) -> path or None; take(reason, img, last, claude_ok)
    -> True if a map. clock and sleep only for tests. Returns "photo", "region" or "failed"."""
    import threading
    purge_shots(game_dir, logpath)
    write_status(game_dir, state="shooting", fight=t_click)
    siege_known = region_city(game_dir) is not None
    if siege_known:
        log("Siege, region known: photos only for the city recognition, without Claude", logpath)
    lock = threading.Lock()
    box = {"newest": None, "done": False, "ok": False, "busy": False}
    wake = threading.Event()

    def worker():
        while True:
            wake.wait(0.5)
            wake.clear()
            with lock:
                item = box["newest"]
                box["newest"] = None
                done = box["done"]
            if box["ok"]:
                return
            if item is None:
                if done:
                    return
                continue
            img, last = item
            last = last or done
            box["busy"] = True
            write_status(game_dir, state="analyzing", fight=t_click, image=os.path.basename(img))
            if take("Loading screen", img, last=last and not siege_known, claude_ok=not siege_known):
                box["ok"] = True
                write_status(game_dir, state="done", fight=t_click, image=os.path.basename(img))
                box["busy"] = False
                return
            box["busy"] = False
    th = threading.Thread(target=worker, daemon=True)
    th.start()
    times = shot_times()
    fallback = None
    for k, at in enumerate(times):
        if box["ok"]:
            break
        if siege_known and fallback is None and at >= FALLBACK_AFTER_S:
            fallback = write_region_city(game_dir, logpath)
            if fallback:
                write_status(game_dir, state="done", fight=t_click, image=os.path.basename(fallback), source="region")
        sleep(max(0.0, t_click + at - clock()))
        if box["ok"]:
            break
        if battle_running(game_dir, t_click):
            log("Loading screen over (the bridge runs): no more photos", logpath)
            break
        img = shoot("Loading screen +%.1f s" % at, "fight%d" % (k + 1))
        if img:
            with lock:
                if box["newest"] is not None:
                    log("Photo %s skipped (newer one there)" % os.path.basename(box["newest"][0]), logpath)
                box["newest"] = (img, k == len(times) - 1)
            wake.set()
    with lock:
        box["done"] = True
    wake.set()
    if SNAP_METHOD and not SNAP_METHOD.startswith("dxcam"):
        log("WARNING: photos not via dxcam, they may show an old picture", logpath)
    th.join(timeout=240)
    if box["ok"]:
        return "photo"
    if fallback is None:
        fallback = write_region_city(game_dir, logpath)
    if fallback:
        write_status(game_dir, state="done", fight=t_click, image=os.path.basename(fallback), source="region")
        return "region"
    if siege_known:
        log("no city recognized in the photo", logpath)
    write_status(game_dir, state="failed", fight=t_click)
    return "failed"


# ---------------------------------------------------------------- Program

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["watch", "snap", "analyze", "show"])
    ap.add_argument("path", nargs="?")
    ap.add_argument("--dir", default=".", help="Game folder")
    ap.add_argument("--delay", type=float, default=2.0, help="Seconds between trigger and photo")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--no-analyze", action="store_true", help="only take photos")
    ap.add_argument("--preview", action="store_true", help="also photograph the preview window (old)")
    ap.add_argument("--no-claude", action="store_true",
                    help="Z13z7: level easy: city recognition only, Claude never reads a map image (0 tokens)")
    args = ap.parse_args()
    maps = P.data_path(args.dir, "twai_maps", write=True)
    logpath = os.path.join(args.dir, "twai_terrain_log.txt")
    diag = Diag(args.dir, "terrain", echo=lambda m: log(m, logpath))

    if args.cmd == "analyze":
        analyze(args.path, args.model, logpath)
        return
    if args.cmd == "show":
        with open(args.path, "r", encoding="utf-8") as f:
            t = json.load(f)
        print("\n".join(t["terrain"]))
        print()
        print("\n".join(t["heights"]))
        return

    os.makedirs(maps, exist_ok=True)

    def shoot(reason, suffix="preview"):
        stamp = time.strftime("%Y%m%d_%H%M%S")
        img = os.path.join(maps, "%s_%s.png" % (stamp, suffix))
        try:
            snap(img)
        except Exception as e:  # noqa
            diag.error("E302", str(e))
            return None
        pre = os.path.join(args.dir, "twai_prebattle.txt")
        if os.path.exists(pre):
            shutil.copy(pre, os.path.join(maps, stamp + "_prebattle.txt"))
        log("Photo (%s, %s): %s" % (reason, SNAP_METHOD, img), logpath)
        return img

    def take(reason, img=None, last=True, claude_ok=True):
        """Evaluate photo (or finished image). True if a map was found."""
        if args.no_claude:
            claude_ok = False   # Z13z7 (G13w6 at level easy: "Pass 2" asked Claude for every field map, unused)
        img = img or shoot(reason)
        if img is None:
            return False
        if not args.no_analyze:
            try:
                analyze(img, args.model, logpath, args.dir, claude_ok=claude_ok)
                return True
            except Exception as e:  # noqa
                if "no map in the image" in str(e) and not last:
                    log("no map on %s, next photo" % os.path.basename(img), logpath)
                    return False
                if args.no_claude and "Claude not asked" in str(e):
                    log("No city on %s: field map not read (level easy, no Claude, 0 tokens)" % os.path.basename(img), logpath)
                    return False
                log("Evaluation failed: %s" % e, logpath)
                msg = str(e)
                if "no map in the image" in msg:
                    diag.warn("E303", "%s: %s" % (os.path.basename(img), msg))
                elif isinstance(e, (subprocess.TimeoutExpired, FileNotFoundError)) or "claude" in msg:
                    diag.error("E304", "%s: %s" % (os.path.basename(img), msg), e)
                else:
                    diag.error("E304", "%s: %s" % (os.path.basename(img), msg), e)
        return False

    def fight_burst(t_click):
        """Photos 2 / 4.5 / 8 / 12 s after the click, then every FIGHT_MORE_EVERY s up to FIGHT_MAX_S, as long as no
        map is recognized. The newest photo is evaluated each time (older ones are skipped) while the next
        ones are made. Siege with remembered region: Claude is not asked, and after FALLBACK_AFTER_S
        without a hit the city map comes from the region."""
        burst(t_click, shoot, take, args.dir, logpath)

    if args.cmd == "snap":
        log("Photo in %.0f s ..." % args.delay)
        time.sleep(args.delay)
        take("by hand")
        return

    pre = os.path.join(args.dir, "twai_prebattle.txt")
    fight = os.path.join(args.dir, "twai_fight.txt")

    def mtime(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return None
    seen_pre, seen_fight = mtime(pre), mtime(fight)
    log("twai_terrain: waiting for %s (click on Attack)" % fight, logpath)
    started = time.time()
    warned = False
    while True:
        time.sleep(0.25)
        try:
            mf = mtime(fight)
            if mf is not None and mf != seen_fight:
                seen_fight = mf
                log("Attack clicked", logpath)
                on_click(time.time(), shoot, take, args.dir, logpath)   # TERR2c: photos only with PHOTO_ON
                continue
            mp = mtime(pre)
            if mp is not None and mp != seen_pre:
                seen_pre = mp
                if args.preview and PHOTO_ON:
                    time.sleep(args.delay)
                    take("Preview")
            if mf is None and not warned and time.time() - started > 1800:
                # after 30 minutes without a trigger warn once: campaign script 2 probably not active
                warned = True
                diag.warn("E301", "no twai_fight.txt for 30 minutes (click on Attack not recognized?)")
        except Exception as e:  # noqa
            diag.error("E902", "Waiting loop", e)


if __name__ == "__main__":
    sys.exit(main())
