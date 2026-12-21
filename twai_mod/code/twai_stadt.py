"""twai_stadt.py - reads the city maps from twai_karten (changes nothing). Status 2026-11-05.

Formats (decoded on greek_port_a/small = Brundisium, all 82 cities readable):
  Coordinates of all files: map units 0 to 1024, x to the right, y downwards,
  exactly congruent with loading_screen_radar.jpg (512 px, so 2 units = 4 m per pixel).
  Game coordinates of the bridge (calibrated 05.11. in Brundisium at three gates, remainder under 1 m,
  confirmed by the tower from test 6 and the deployment of 05.11. 11:16):
      x_game = 2 * x_map - 1024      z_game = 1024 - 2 * y_map
  One map unit is therefore 2 m, the tile is 2048 m large, its centre is (0, 0).
  building_list            ESF (CAAB). Per object: key, position (x, height, y), rotation as quaternion
                           (direction in the picture = cos/sin of 2*atan2(qy, qw)), size, 1 number, 6 switches, 1 number, 1 number.
                           Category (fort_wall, gate, fort_tower, generic, ...) from battlefield_buildings.
  non_terrain_outlines.xml Outlines of the house blocks (not walkable, even where the picture shows lanes).
  terrain_outlines.xml     Outlines of steep slopes and cliffs.
  go_outlines.xml          Outlines of non-walkable areas, mostly beach and shore (without them a path along the harbour
                           led into the city in Brundisium; according to the owner there is none).
  capture_location_list.xml Square (MAJOR, radius) and side points at gates and towers with numbers in building_list.
  deployment_areas.xml     Deployment zones per alliance.
  ai_hint_polyline_marker.markers / ai_hint_polyline_list_marker.markers
                           AI hint lines of the game with type number (meaning of the numbers open,
                           type 35 is the wall ring in Brundisium).
  zones.xml                Zone outlines (only in the older pack).
Order: tiles4_rome2.pack first (the game uses it, image comparison 0.98 against 0.88), missing files from tiles4.pack.
Still to check: whether the conversion holds for all tiles (second city).

New 05.11. afternoon (plan B1 to B3):
  recognize()   recognizes the city in the map picture of the loading screen (comparison with all radar pictures, 0 tokens).
  CityModel     Gates named by direction from the square, square, inside/outside, paths inside from gate to square,
                point in front of each gate, place_of(x, z) for the situation report, text() for Claude.
  Categories of the buildings from twai_building_cats.json (base game, extra tables and DeI merged).
  Commands: python twai_stadt.py check | erkenne <image> | text <city> <size> | bild <city> <size> [png]
           e.g. python twai_stadt.py bild settlement_greek_ports/greek_port_a small
"""
import json
import math
import os
import re
import struct
import twai_attmaps as AM   # CITY-ATT: Attila city maps (mod packs, escalation file, tower category)
import sys
from twai_unitq import point_in_poly   # P2b T12 M1

PACKS = ("tiles4_rome2.pack", "tiles4.pack")
# Z13z6: names of the ai_hint polyline types (enum BMD_AI_HINT_TYPE, string table in empire.retail.dll, display names in
# the Assembly Kit's EmpireUtility.AssemblyKit.dll); the number in the .markers files is the index. claude/Befund_KI_Hinweislinien.md
HINT_TYPES = {17: "fort_approach", 18: "bridge_crossing", 19: "beach_landing", 20: "river_edge", 21: "siege_area_node",
              22: "siege_intersection_node", 23: "siege_street_edge", 24: "capture_point_major", 25: "capture_point_minor",
              26: "siege_wall_area_node", 27: "siege_area_connection_edge", 28: "siege_wall_edge", 29: "cover_line",
              30: "siege_entry_node", 31: "ambush_melee_line", 32: "ambush_missile_line", 33: "ambush_cavalry_line",
              34: "ambush_defender_initial_path", 35: "fort_perimeter", 36: "beach_landing_fort_approach",
              37: "ambush_assault_area", 38: "ambush_fireball_line", 39: "default_deployment_line", 40: "siege_palisade_edge"}


def to_game(x, y):
    """Map point -> game coordinate (x, z) of the bridge."""
    return 2.0 * x - 1024.0, 1024.0 - 2.0 * y


def to_map(x, z):
    """Game coordinate (x, z) -> map point."""
    return (x + 1024.0) / 2.0, (1024.0 - z) / 2.0


def xf_norm(xf):
    """VIL1 fix 15.12. (rotated village maps): a battle transform (angle deg, ox, oz) rounded (0.1 deg, 0.1 m), the angle in
    (-180, 180]; None for no transform or the identity."""
    if not xf:
        return None
    a = round(float(xf[0]), 1) % 360.0
    a = a - 360.0 if a > 180.0 else a
    ox, oz = round(float(xf[1]), 1), round(float(xf[2]), 1)
    if abs(a) < 0.05 and abs(ox) < 0.05 and abs(oz) < 0.05:
        return None
    return a, ox, oz


def xf_game(xf, x, z):
    """Game point (x, z) of the unturned map -> battle point of the map placed with xf: R(angle) (x, z) + (ox, oz)."""
    a = math.radians(xf[0])
    ca, sa = math.cos(a), math.sin(a)
    return ca * x - sa * z + xf[1], sa * x + ca * z + xf[2]


def turn_city(city, xf):
    """VIL1 fix 15.12. (owner test 20261214_160005: the game placed barbarian_minor_port_b turned by 180 degrees): a copy of
    the loaded City whose map coordinates are those of the battle when the tile lies turned by xf = (angle deg, ox, oz),
    battle (x, z) = R(angle) to_game(map) + (ox, oz). Buildings (and their direction), house blocks, cliffs, go outlines,
    capture points, deployment zones and hint polylines are turned, so every reader of city data (the village model with
    its gaps, plaza, houses and zones, LND1's beach lines, VIL2g's heights, the hint map tool) sees the battle geometry
    through the plain to_game / to_map. The city itself stays unchanged. The radar picture is not turned (minor maps have
    none): water_grid refuses a turned city."""
    import copy
    xf = xf_norm(xf)
    c = copy.copy(city)
    c.xf = xf
    if xf is None:
        return c

    def f(x, y):
        return to_map(*xf_game(xf, *to_game(x, y)))

    def poly(p):
        return [f(x, y) for x, y in p]

    c.buildings = []
    for b in getattr(city, "buildings", None) or []:
        nb = dict(b)
        nb["x"], nb["y"] = f(b["x"], b["y"])
        if "dir" in b:
            nb["dir"] = b["dir"] - xf[0]   # map picture angle (y down): the game angle is -dir
        c.buildings.append(nb)
    for k in ("blocks", "cliffs", "go"):
        setattr(c, k, [poly(p) for p in getattr(city, k, None) or []])
    c.capture = [dict(p, x=f(p["x"], p["y"])[0], y=f(p["x"], p["y"])[1]) for p in getattr(city, "capture", None) or []]
    c.deploy = {al: [poly(q) for q in qs] for al, qs in (getattr(city, "deploy", None) or {}).items()}
    c.hints = {fn: (nm, [[poly(pl) for pl in grp] for grp in out], types)
               for fn, (nm, out, types) in (getattr(city, "hints", None) or {}).items()}
    return c

import struct

def cauleb(b, o):
    v = 0
    while True:
        c = b[o]; o += 1
        v = (v << 7) | (c & 0x7f)
        if not c & 0x80:
            return v, o

class ESF:
    def __init__(self, data):
        self.b = data
        assert data[:4] == b"\xca\xab\x00\x00", data[:4]
        self.names_off = struct.unpack_from("<I", data, 12)[0]
        self._read_tables()

    def _read_tables(self):
        b, o = self.b, self.names_off
        n = struct.unpack_from("<H", b, o)[0]; o += 2
        self.names = []
        for _ in range(n):
            l = struct.unpack_from("<H", b, o)[0]; o += 2
            self.names.append(b[o:o+l].decode("latin1")); o += l
        self.utf16 = {}
        n = struct.unpack_from("<I", b, o)[0]; o += 4
        for _ in range(n):
            l = struct.unpack_from("<H", b, o)[0]; o += 2
            s = b[o:o+2*l].decode("utf-16-le"); o += 2*l
            i = struct.unpack_from("<I", b, o)[0]; o += 4
            self.utf16[i] = s
        self.ascii = {}
        n = struct.unpack_from("<I", b, o)[0]; o += 4
        for _ in range(n):
            l = struct.unpack_from("<H", b, o)[0]; o += 2
            s = b[o:o+l].decode("latin1"); o += l
            i = struct.unpack_from("<I", b, o)[0]; o += 4
            self.ascii[i] = s
        self.tables_end = o

    def root(self):
        b = self.b
        o = 16
        assert b[o] & 0x80
        name = struct.unpack_from("<H", b, o+1)[0]; ver = b[o+3]
        size, o = cauleb(b, o+4)
        return (self.names[name], self._nodes(o, o+size))

    def _nodes(self, o, end):
        out = []
        while o < end:
            v, o = self._node(o)
            out.append(v)
        assert o == end, (o, end)
        return out

    def _node(self, o):
        b = self.b
        t = b[o]; o += 1
        if t & 0x80:
            if t & 0x20:
                name = struct.unpack_from("<H", b, o)[0]; o += 3
            else:
                info = (t << 8) | b[o]; o += 1
                name = info & 0x1ff
            nm = self.names[name]
            if t & 0x40:
                size, o = cauleb(b, o)
                cnt, o = cauleb(b, o)
                end = o + size
                items = []
                for _ in range(cnt):
                    s, o = cauleb(b, o)
                    items.append(self._nodes(o, o+s)); o += s
                assert o == end, (o, end)
                return (nm, items), o
            size, o = cauleb(b, o)
            return (nm, self._nodes(o, o+size)), o + size
        U = struct.unpack_from
        if t == 0x01: return bool(b[o]), o+1
        if t == 0x02: return U("<b", b, o)[0], o+1
        if t == 0x03: return U("<h", b, o)[0], o+2
        if t == 0x04: return U("<i", b, o)[0], o+4
        if t == 0x05: return U("<q", b, o)[0], o+8
        if t == 0x06: return b[o], o+1
        if t == 0x07: return U("<H", b, o)[0], o+2
        if t == 0x08: return U("<I", b, o)[0], o+4
        if t == 0x09: return U("<Q", b, o)[0], o+8
        if t == 0x0a: return U("<f", b, o)[0], o+4
        if t == 0x0b: return U("<d", b, o)[0], o+8
        if t == 0x0c: return U("<2f", b, o), o+8
        if t == 0x0d: return U("<3f", b, o), o+12
        if t == 0x0e: return self.utf16.get(U("<I", b, o)[0]), o+4
        if t == 0x0f: return self.ascii.get(U("<I", b, o)[0]), o+4
        if t == 0x10: return U("<H", b, o)[0], o+2
        if t == 0x12: return True, o
        if t == 0x13: return False, o
        if t == 0x14: return 0, o
        if t == 0x15: return 1, o
        if t == 0x16: return b[o], o+1
        if t == 0x17: return U("<H", b, o)[0], o+2
        if t == 0x18: return int.from_bytes(b[o:o+3], "little"), o+3
        if t == 0x19: return 0, o
        if t == 0x1a: return U("<b", b, o)[0], o+1
        if t == 0x1b: return U("<h", b, o)[0], o+2
        if t == 0x1c: return int.from_bytes(b[o:o+3], "little", signed=True), o+3
        if t == 0x1d: return 0.0, o
        if 0x40 <= t < 0x60:
            size, o = cauleb(b, o)
            return ("array", t, b[o:o+size]), o+size
        raise ValueError("unknown type %02x at %d" % (t, o-1))

def _bytes(path):
    """HINT1: the parsers take a file path or the file bytes (field tiles are read from the game packs)."""
    return bytes(path) if isinstance(path, (bytes, bytearray)) else open(path, "rb").read()


def read_polylines(path):
    b = _bytes(path)
    # find second name start: marker kind string after BASE_MARKER_REPOSITORY block
    k = b.find(b"A\x00I\x00_\x00H\x00I\x00N\x00T\x00")
    n = struct.unpack_from("<H", b, k-2)[0]
    name = b[k:k+2*n].decode("utf-16-le")
    o = k + 2*n
    o += 12  # zero padding
    _id, one, cnt = struct.unpack_from("<3I", b, o); o += 12
    def poly(o):
        m = struct.unpack_from("<I", b, o)[0]; o += 4
        pts = list(struct.iter_unpack("<2f", b[o:o+8*m])); o += 8*m
        return pts, o
    out = []
    if name == "AI_HINT_POLYLINE_MARKER":
        for _ in range(cnt):
            p, o = poly(o); out.append([p])
    else:
        for _ in range(cnt):
            g = struct.unpack_from("<I", b, o)[0]; o += 4
            grp = []
            for _ in range(g):
                p, o = poly(o); grp.append(p)
            out.append(grp)
    return name, out, o, len(b)

def read_types(path):
    name, out, o, L = read_polylines(path)
    b = _bytes(path)
    nt = struct.unpack_from("<H", b, o)[0]; o += 2
    types = {}
    for _ in range(nt):
        _one, t, c = struct.unpack_from("<HII", b, o); o += 10
        idx = list(struct.unpack_from("<%dI" % c, b, o)); o += 4*c
        types[t] = idx
    assert o == L, (o, L)
    return name, out, types


def outlines(path):
    if not path or not os.path.exists(path):
        return []
    t = open(path, encoding="latin1").read()
    return [[(float(x), float(y)) for x, y in re.findall(r"x='(-?[\d.]+)' y='(-?[\d.]+)'", blk)]
            for blk in re.findall(r"<OUTLINE>(.*?)</OUTLINE>", t, re.S)]


def capture_points(path):
    out = []
    if not path or not os.path.exists(path):
        return out
    t = open(path, encoding="latin1").read()
    for m in re.finditer(r"<CAPTURE_LOCATION (.*?)/>", t, re.S):
        a = dict(re.findall(r"(\w+)='([^']*)'", m.group(1)))
        out.append({"key": a.get("database_key"), "type": a.get("capture_point_type_v2"),
                    "x": float(a["position_x"]), "y": float(a["position_y"]), "radius": float(a.get("radius", 0)),
                    "buildings": [int(i) for i in a.get("building_list", "").split(";") if i.strip()]})
    return out


def deployment(path):
    out = {}
    if not path or not os.path.exists(path):
        return out
    t = open(path, encoding="latin1").read()
    for al, body in re.findall(r"<ALLIANCE id='(\d+)'>(.*?)</ALLIANCE>", t, re.S):
        out[int(al)] = [[(float(x), float(y)) for x, y in re.findall(r"x='(-?[\d.]+)' y='(-?[\d.]+)'", b)]
                        for b in re.findall(r"<boundary[^>]*>(.*?)</boundary>", body, re.S)]
    return out


def buildings(path):
    e = ESF(open(path, "rb").read())
    _nm, nodes = e.root()
    out = []
    for it in nodes[0][1]:
        qx, qy, qz, qw = it[2:6]
        out.append({"key": it[0], "x": it[1][0], "h": it[1][1], "y": it[1][2],
                    "dir": math.degrees(2 * math.atan2(qy, qw))})
    return out


class City:
    """A city map, e.g. City(karten, 'settlement_greek_ports/greek_port_a', 'small')."""

    def __init__(self, karten, tile, size):
        self.dirs = [os.path.join(karten, p, "terrain", "tiles", "battle", *tile.split("/"), size)
                     for p in AM.packs(karten, PACKS)]   # CITY-ATT: mod packs of the dump first (Rome II: PACKS)
        self.tile, self.size = tile, size

    def file(self, name):
        for d in self.dirs:
            p = os.path.join(d, name)
            if os.path.exists(p):
                return p
        return None

    def load(self, categories=None):
        self.buildings = buildings(self.file("building_list"))
        esc_b, esc_cap = AM.escalation(self)   # CITY-ATT: the game lists the escalation buildings first (Rome II: none)
        self.esc_n = len(esc_b)   # WSH1: the escalation block the game lists first
        self.buildings = esc_b + self.buildings
        if categories:
            for b in self.buildings:
                b["cat"] = AM.cat(b["key"], categories.get(b["key"], "?"), categories)   # CITY-ATT: Attila towers, palisade
        self.blocks = outlines(self.file("non_terrain_outlines.xml"))
        self.cliffs = outlines(self.file("terrain_outlines.xml"))
        self.go = outlines(self.file("go_outlines.xml"))
        self.capture = capture_points(self.file("capture_location_list.xml")) or esc_cap   # CITY-ATT
        self.deploy = deployment(self.file("deployment_areas.xml"))
        self.hints = {}
        for f in ("ai_hint_polyline_marker.markers", "ai_hint_polyline_list_marker.markers"):
            p = self.file(f)
            if p:
                self.hints[f] = read_types(p)
        return self


def all_cities(karten):
    seen = set()
    for p in AM.packs(karten, PACKS):   # CITY-ATT: mod packs of the dump too (Rome II: PACKS)
        root = os.path.join(karten, p, "terrain", "tiles", "battle")
        if not os.path.isdir(root):
            continue
        for s in sorted(os.listdir(root)):
            if not AM.city_set(s):   # CITY-ATT: settlement_*, in Attila also assembly_kit (mod maps)
                continue
            for t in sorted(os.listdir(os.path.join(root, s))):
                if not os.path.isdir(os.path.join(root, s, t)):   # CITY-ATT: mod sets may hold loose files
                    continue
                for z in sorted(os.listdir(os.path.join(root, s, t))):
                    if os.path.exists(os.path.join(root, s, t, z, "building_list")):
                        seen.add((s + "/" + t, z))
    return sorted(seen)


def _segd(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(ax + t * dx - px, ay + t * dy - py)


def water_grid(city, cell=2.0):
    """Water from the radar picture as numpy grid (True = water), one cell = cell map units, rows = map y, cols = map x
    (walk_grid's water; LND1 fix 08.12. (12) routes the ships over it)."""
    import numpy as np
    from PIL import Image, ImageFilter
    if getattr(city, "xf", None) and getattr(city, "radar_base", None) is not None:   # CFP1: a walled map placed turned
        return _turned_water(city, cell)
    if getattr(city, "xf", None):   # VIL1 fix 15.12.: the radar picture is not turned with the map (minor maps have none)
        raise ValueError("no radar water for a turned map")
    n = int(round(1024 / cell))
    a = np.asarray(Image.open(city.file("loading_screen_radar.jpg")).convert("RGB").resize((n, n)), dtype=int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    w = ((g >= r - 2) & (r < 95) & (r + g + b > 110)).astype(np.uint8) * 255
    return np.asarray(Image.fromarray(w).filter(ImageFilter.MedianFilter(5))) > 127


def _turned_water(city, cell):
    """CFP1: the water of the unturned map (city.radar_base) read through the turn of the battle (nearest cell)."""
    import numpy as np
    base = water_grid(city.radar_base, cell)
    n, (a, ox, oz) = base.shape[0], city.xf
    c, s = xf_game((a, 0.0, 0.0), 1.0, 0.0)       # the battle direction of the map's x axis
    mid = (np.arange(n) + 0.5) * cell
    x, z = 2.0 * mid[None, :] - 1024.0 - ox, 1024.0 - 2.0 * mid[:, None] - oz
    col = np.floor((x * c + z * s + 1024.0) / 2.0 / cell).astype(int)     # back turn: the transposed rotation
    row = np.floor((1024.0 - (z * c - x * s)) / 2.0 / cell).astype(int)
    ok = (col >= 0) & (col < n) & (row >= 0) & (row < n)
    return np.where(ok, base[np.clip(row, 0, n - 1), np.clip(col, 0, n - 1)], False)


def walk_grid(city, open_gates=(), cell=2.0, cliffs=True):
    """Walkability as numpy grid (True = walkable), one cell = cell map units (2 = 4 m).
    Obstacles: water (from the radar picture), house blocks, cliffs, go outlines, wall chain.
    open_gates: map points of open or destroyed gates. Needs city.load(categories)."""
    import numpy as np
    from PIL import Image, ImageDraw
    n = int(round(1024 / cell))
    try:
        water = water_grid(city, cell)
    except (OSError, AttributeError):   # CFP1: four walled maps (hb_carthage large and three ports) have no radar picture: no water known
        water = np.zeros((n, n), dtype=bool)
    im = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(im)
    for p in city.blocks + (city.cliffs if cliffs else []) + AM.go_obstacles(city.go):   # CITY-ATT: not in Attila
        if len(p) > 2:
            d.polygon([(x / cell, y / cell) for x, y in p], fill=1)
    og = [tuple(p) for p in open_gates]
    P = [(b_["x"], b_["y"]) for b_ in city.buildings if b_.get("cat") in ("fort_wall", "fort_tower", "gate")
         and not (b_.get("cat") == "gate" and min([math.hypot(b_["x"] - gx, b_["y"] - gy) for gx, gy in og] or [99]) < 3)]
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            (xa, ya), (xb, yb) = P[i], P[j]
            dd = math.hypot(xa - xb, ya - yb)
            if 0 < dd <= 23 and not any(_segd(gx, gy, xa, ya, xb, yb) < 4 for gx, gy in og):
                d.line([(xa / cell, ya / cell), (xb / cell, yb / cell)], fill=1, width=3)
    return ~(water | (np.asarray(im) > 0))


# ---------------------------------------------------------------- categories, recognition

HERE = os.path.dirname(os.path.abspath(__file__))
CATS_FILE = os.path.join(HERE, "twai_building_cats.json")
RADAR_INDEX = "_radar_index.npz"
MODEL_DIR = "_stadtmodelle"
MODEL_VERSION = 1
_CATS = None


def categories():
    """Key -> category from battlefield_buildings (base game, extra tables, DeI), status 05.11."""
    global _CATS
    if _CATS is None:
        import twai_derived as D   # REL2: built on this PC into the data folder first, then the code folder
        for p in (D.cats_paths(HERE) if D.REL2_ON else [CATS_FILE]):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    _CATS = json.load(f)
                break
            except (OSError, ValueError):
                continue
        if not _CATS:
            _CATS = None   # REL2: not built yet: no categories now, look again at the next call
            return {}
    return _CATS


def _feat(img, n=48):
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGB").resize((n, n), Image.BILINEAR), dtype=np.float32)
    a = a - a.mean(axis=(0, 1))
    return (a / (np.linalg.norm(a) + 1e-9)).ravel()


def radar_index(karten, rebuild=False):
    """(names, features) of all radar pictures. Cached in twai_karten."""
    import numpy as np
    from PIL import Image
    path = os.path.join(karten, RADAR_INDEX)
    if not rebuild and os.path.exists(path):
        try:
            d = np.load(path, allow_pickle=False)
            return [str(x) for x in d["names"]], d["feats"]
        except Exception:  # noqa
            pass
    names, feats = [], []
    for tile, size in all_cities(karten):
        p = City(karten, tile, size).file("loading_screen_radar.jpg")
        if p:
            names.append(tile + "|" + size)
            feats.append(_feat(Image.open(p)))
    feats = np.array(feats, dtype=np.float32)
    try:
        np.savez(path, names=np.array(names), feats=feats)
    except OSError:
        pass
    return names, feats


def recognize(image, karten, min_score=0.85, min_margin=0.05):
    """Map picture from the loading screen (path or PIL image, crop with the map only) against all radar pictures.
    Returns {"ok", "tile", "size", "score", "second", "second_name"}. Brundisium 05.11.: 0.98 against 0.66."""
    from PIL import Image
    img = Image.open(image) if isinstance(image, str) else image
    names, feats = radar_index(karten)
    if not names:
        return {"ok": False, "why": "no radar pictures in %s" % karten}
    s = feats @ _feat(img)
    order = s.argsort()[::-1]
    b, c = int(order[0]), int(order[1]) if len(order) > 1 else int(order[0])
    tile, size = names[b].split("|")
    res = {"tile": tile, "size": size, "score": round(float(s[b]), 3), "second": round(float(s[c]), 3),
           "second_name": names[c]}
    res["ok"] = res["score"] >= min_score and res["score"] - res["second"] >= min_margin
    return res


# ---------------------------------------------------------------- city model

DIR8 = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
NAME8 = ("North", "Northeast", "East", "Southeast", "South", "Southwest", "West", "Northwest")
SIZE_DE = {"small": "small", "medium": "medium", "large": "large"}


def _dir_idx(dx, dz):
    """Game direction (dx, dz) -> 0..7 (0 = north = +z, clockwise)."""
    return int(((math.degrees(math.atan2(dx, dz)) + 360 + 22.5) % 360) // 45)


def _bfs(free, start, diag=True):
    """Steps and predecessors from start (cell col, row) over free cells."""
    import numpy as np
    from collections import deque
    n = free.shape[0]
    dist = np.full(free.shape, -1, dtype=np.int32)
    prev = np.full(free.shape, -1, dtype=np.int32)
    c0, r0 = start
    dist[r0, c0] = 0
    q = deque([(c0, r0)])
    nb = ((1, 0), (-1, 0), (0, 1), (0, -1)) + (((1, 1), (1, -1), (-1, 1), (-1, -1)) if diag else ())
    while q:
        c, r = q.popleft()
        d = dist[r, c] + 1
        for a, b in nb:
            u, v = c + a, r + b
            if 0 <= u < n and 0 <= v < n and free[v, u] and dist[v, u] < 0:
                if a and b and not (free[r, u] and free[v, c]):
                    continue   # do not slip through corners
                dist[v, u] = d
                prev[v, u] = r * n + c
                q.append((u, v))
    return dist, prev


def _nearest_free(free, c, r, rmax=12):
    n = free.shape[0]
    for k in range(rmax + 1):
        for a in range(-k, k + 1):
            for b in range(-k, k + 1):
                if max(abs(a), abs(b)) != k:
                    continue
                u, v = c + a, r + b
                if 0 <= u < n and 0 <= v < n and free[v, u]:
                    return u, v
    return None


def _simplify(pts, tol=6.0):
    """Douglas-Peucker on map points."""
    if len(pts) < 3:
        return list(pts)
    (ax, ay), (bx, by) = pts[0], pts[-1]
    best, bi = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = _segd(pts[i][0], pts[i][1], ax, ay, bx, by) if (ax, ay) != (bx, by) else math.hypot(pts[i][0] - ax, pts[i][1] - ay)
        if d > best:
            best, bi = d, i
    if best <= tol:
        return [pts[0], pts[-1]]
    return _simplify(pts[:bi + 1], tol)[:-1] + _simplify(pts[bi:], tol)


class CityModel:
    """Finished city for TWAI: gates with names, square, paths inside, inside/outside, place descriptions, text for Claude.
    All outputs in game coordinates (x, z) as in twai_state.txt."""

    CELL = 2.0   # map units per grid cell (= 4 m)

    def __init__(self, karten, tile, size):
        self.karten, self.tile, self.size = karten, tile, size
        self.city = City(karten, tile, size).load(categories())
        self.inside = None
        self._build()

    # -- construction
    def _cell(self, mx, my):
        n = int(round(1024 / self.CELL))
        return min(n - 1, max(0, int(mx / self.CELL))), min(n - 1, max(0, int(my / self.CELL)))

    def _build(self):
        import numpy as np
        c = self.city
        maj = [p for p in c.capture if p["type"] == "CAPTURE_LOCATION_MAJOR"]
        pl = maj[0] if maj else None
        walls = [b for b in c.buildings if b.get("cat") in ("fort_wall", "fort_tower", "gate", "unbreachable_fort_wall")]
        gates = [b for b in c.buildings if b.get("cat") == "gate"]
        towers = [b for b in c.buildings if b.get("cat") == "fort_tower"]
        # Z13s: every wall piece with its number k as in bm:buildings():item(k) (k = position in building_list + 1)
        bidx = {id(b): i + 1 for i, b in enumerate(c.buildings)}
        self.pieces = [{"k": bidx[id(b)], "key": b["key"], "cat": b.get("cat"), "pos": to_game(b["x"], b["y"]),
                        "map": (b["x"], b["y"])} for b in walls]
        # Z13s: the game's own hint lines along the wall (claude/Befund_Mauerlinien.md): type 28 about 4 m inside the
        # wall pieces, type 35 about 4 m outside (90 of 92 walled maps), as polylines in game coordinates
        self.hint_lines = {}
        for _f, (_nm, out, types) in c.hints.items():
            for t, ix in types.items():
                if t in (19, 28, 35, 36):   # Z13z7: 19 = beach landing (ships of the defence land there); Z13z9: 36 = beach to town
                    self.hint_lines.setdefault(t, []).extend(
                        [[to_game(x, y) for x, y in pl] for i in ix for pl in out[i] if len(pl) >= 2])
        # Z13z7: the game's own street layout of the siege AI (claude/Befund_KI_Hinweislinien.md)
        try:
            self._street_graph()
        except Exception:  # noqa
            self.nodes, self.streets, self.links, self.entries = {}, [], [], []
        if pl:
            pmx, pmy, prad = pl["x"], pl["y"], pl["radius"]
        elif walls:
            pmx, pmy, prad = sum(b["x"] for b in walls) / len(walls), sum(b["y"] for b in walls) / len(walls), 0
        else:
            pmx, pmy, prad = 512.0, 512.0, 0
        self.plaza = to_game(pmx, pmy)
        self.plaza_r = 2 * prad
        self.walled = bool(gates)
        # wall chain as segments in game coordinates (for "at the wall")
        wp = [to_game(b["x"], b["y"]) for b in walls]
        self.wall_segs = [(wp[i], wp[j]) for i in range(len(wp)) for j in range(i + 1, len(wp))
                          if 0 < math.hypot(wp[i][0] - wp[j][0], wp[i][1] - wp[j][1]) <= 46]
        self.n_towers = len(towers)
        self.tower_pts = [to_game(b["x"], b["y"]) for b in towers]   # walkable wall points (game coordinates)
        self.n_blocks = len(c.blocks)
        # playing field from the deployment zones
        pts = [p for zs in c.deploy.values() for z in zs for p in z]
        if pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            gx0, gz1 = to_game(min(xs), min(ys))
            gx1, gz0 = to_game(max(xs), max(ys))
            self.bounds = (gx0, gx1, gz0, gz1)
        else:
            self.bounds = (-1000.0, 1000.0, -1000.0, 1000.0)
        # name the gates (direction from the square)
        self.gates = []
        used = {}
        for g in gates:
            gx, gz = to_game(g["x"], g["y"])
            k = _dir_idx(gx - self.plaza[0], gz - self.plaza[1])
            nm = NAME8[k] + " gate"
            used[nm] = used.get(nm, 0) + 1
            self.gates.append({"name": nm, "map": (g["x"], g["y"]), "pos": (round(gx), round(gz)), "dir": k,
                               "k": bidx[id(g)]})
        for nm, cnt in used.items():
            if cnt > 1:
                for i, g in enumerate([g for g in self.gates if g["name"] == nm]):
                    g["name"] = "%s %d" % (nm, i + 1)
        # side points
        self.points = []
        for p in c.capture:
            if p["type"] == "CAPTURE_LOCATION_MAJOR":
                continue
            gx, gz = to_game(p["x"], p["y"])
            near = min(self.gates, key=lambda g: math.hypot(g["map"][0] - p["x"], g["map"][1] - p["y"]), default=None)
            what = "Tower" if "tower_only" in (p["key"] or "") else "Gate and towers"
            self.points.append({"key": p["key"], "what": what, "pos": (round(gx), round(gz)),
                                "gate": near["name"] if near and math.hypot(near["map"][0] - p["x"], near["map"][1] - p["y"]) < 40 else None})
        # grid: inside = reachable from the square with closed gates
        closed = walk_grid(c, ())
        pc = _nearest_free(closed, *self._cell(pmx, pmy))
        # inside/outside without cliffs: a quarter on a slope behind a cliff still belongs to the city
        ring = walk_grid(c, (), cliffs=False)
        pr = _nearest_free(ring, *self._cell(pmx, pmy))
        if self.walled and pr:
            d, _p = _bfs(ring, pr)
            inside = d >= 0
            if inside.mean() > 0.5:   # ring not closed: inside/outside not reliable
                inside = None
        else:
            inside = None
        # Z13v: the dock line (hint type 35) is one closed ring around the city on every walled map (survey 06.11.):
        # where the grid ring leaks (37 of 96 walled maps had no inside, or a leaking one) the ring decides
        self.inside_src = "grid" if inside is not None else None
        ring_in = self._ring_inside() if self.walled else None
        if ring_in is not None:
            if inside is None:
                inside, self.inside_src = ring_in, "ring35"
            else:
                base = int(ring_in.sum())
                if base and int((inside & ~ring_in).sum()) > 0.25 * base:
                    inside, self.inside_src = ring_in, "ring35 (grid leaked)"
        self.inside = inside
        self.free = walk_grid(c, [g["map"] for g in self.gates]) if self.walled else closed
        # paths inside from gate to square (all gates open)
        self.routes = {}
        if pc:
            dist, prev = _bfs(self.free, pc)
            n = self.free.shape[0]
            for g in self.gates:
                gc = _nearest_free(self.free, *self._cell(*g["map"]))
                if not gc or dist[gc[1], gc[0]] < 0:
                    g["route"] = None
                    continue
                path, k = [], gc[1] * n + gc[0]
                while k >= 0:
                    r, cc = divmod(k, n)
                    path.append(((cc + 0.5) * self.CELL, (r + 0.5) * self.CELL))
                    k = prev[r, cc]
                simp = _simplify(path, 6.0)
                length = sum(math.hypot(simp[i + 1][0] - simp[i][0], simp[i + 1][1] - simp[i][1]) for i in range(len(simp) - 1)) * 2
                g["route"] = {"m": int(round(length / 10.0) * 10), "via": [tuple(round(v) for v in to_game(*p)) for p in simp[1:-1]][:6]}
        # point in front of the gate (outside, 30 m from the gate away from the square)
        for g in self.gates:
            vx, vy = g["map"][0] - pmx, g["map"][1] - pmy
            L = math.hypot(vx, vy) or 1.0
            out = None
            for step in range(8, 40, 2):
                mx, my = g["map"][0] + vx / L * step, g["map"][1] + vy / L * step
                cc = self._cell(mx, my)
                if self.free[cc[1], cc[0]] and (self.inside is None or not self.inside[cc[1], cc[0]]):
                    out = to_game(mx, my)
                    if step >= 15:
                        break
            g["outside"] = tuple(round(v) for v in out) if out else None

    # -- Z13z7: street graph from the hint lines (types 21/22/26/30 nodes, 23 streets, 27 connection edges)
    NODE_KINDS = {21: "area", 22: "crossing", 26: "wall_area", 30: "entry"}

    def _street_graph(self):
        """Z13z7: the siege AI layout the game brings with every settlement map (ai_hint_polyline_list_marker): nodes =
        areas (21), the main crossing (22), wall areas (26), entries without wall (30); each item holds a short quad (the
        node) and the outline. Streets (23): first polyline = centre line between two nodes, the next two = both kerbs
        (width = kerb distance). Connection edges (27): a short line (10-18 m) where two areas touch: a narrow passage.
        All in game coordinates. self.nodes {id: {kind, c, poly}}, self.streets / self.links [{a, b, pt, width, len, line}]."""
        self.nodes, self.streets, self.links, self.entries = {}, [], [], []
        hint = None
        for _f, (nm, out, types) in self.city.hints.items():
            if nm == "AI_HINT_POLYLINE_LIST_MARKER":
                hint = (out, types)
        if hint is None:
            return
        out, types = hint
        G = lambda pl: [to_game(x, y) for x, y in pl]
        for t, kind in self.NODE_KINDS.items():
            for i in types.get(t, []):
                grp = out[i]
                if not grp:
                    continue
                short = G(grp[0])
                poly = G(grp[1]) if len(grp) > 1 and len(grp[1]) >= 3 else short
                c = (sum(p[0] for p in short) / len(short), sum(p[1] for p in short) / len(short))
                self.nodes[i] = {"id": i, "kind": kind, "c": c, "poly": poly}
                if kind == "entry":
                    self.entries.append(i)

        def seglen(line):
            return sum(math.hypot(line[k + 1][0] - line[k][0], line[k + 1][1] - line[k][1]) for k in range(len(line) - 1))

        def near_pt(p, line):
            best = None
            for k in range(len(line) - 1):
                a, b = line[k], line[k + 1]
                dx, dz = b[0] - a[0], b[1] - a[1]
                L2 = dx * dx + dz * dz or 1e-9
                t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
                q = (a[0] + t * dx, a[1] + t * dz)
                d = math.hypot(p[0] - q[0], p[1] - q[1])
                if best is None or d < best[0]:
                    best = (d, q)
            return best
        for i in types.get(23, []):
            grp = [G(pl) for pl in out[i] if len(pl) >= 2]
            if not grp:
                continue
            ctr = grp[0]
            a, b = self.node_at(*ctr[0]), self.node_at(*ctr[-1])
            if a is None or b is None or a == b:
                continue
            L = seglen(ctr)
            pt, width = None, None
            if len(grp) >= 3:
                # width = narrowest distance between the two kerbs (samples every 3 m along the first kerb); the block point
                # is the middle between the two kerb points there
                k1, k2 = grp[1], grp[2]
                L1 = seglen(k1)
                for k in range(int(L1 / 3.0) + 1):
                    q1 = self._along(k1, k * 3.0)
                    d, q2 = near_pt(q1, k2)
                    if d < 3.0:
                        continue
                    if width is None or d < width:
                        pt, width = ((q1[0] + q2[0]) / 2.0, (q1[1] + q2[1]) / 2.0), d
            if pt is None:
                pt = self._along(ctr, L / 2.0)
            self.streets.append({"id": i, "kind": "street", "a": a, "b": b, "pt": pt, "width": width, "len": L,
                                 "line": ctr})
        for i in types.get(27, []):
            line = G(out[i][0]) if out[i] else []
            if len(line) < 2:
                continue
            p, q = line[0], line[-1]
            mid = ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0)
            L = math.hypot(q[0] - p[0], q[1] - p[1]) or 1.0
            # the line points from one area into the next (G13w6 check on Brundisium: its ends lie in the two areas)
            nx, nz = (p[0] - q[0]) / L, (p[1] - q[1]) / L
            a = b = None
            for off in (0.0, 4.0, 8.0, 14.0, 22.0, 32.0):
                h = L / 2.0 + off
                if a is None:
                    a = self.node_at(mid[0] + nx * h, mid[1] + nz * h)
                if b is None or b == a:
                    b = self.node_at(mid[0] - nx * h, mid[1] - nz * h)
            for side, sg in ((0, 1.0), (1, -1.0)):
                if (a if side == 0 else b) is None:
                    # nearest node centre on that side of the line
                    cand = [n for n in self.nodes.values() if ((n["c"][0] - mid[0]) * nx + (n["c"][1] - mid[1]) * nz) * sg > 0
                            and n["id"] != (b if side == 0 else a)]
                    if cand:
                        n = min(cand, key=lambda n: math.hypot(n["c"][0] - mid[0], n["c"][1] - mid[1]))
                        if math.hypot(n["c"][0] - mid[0], n["c"][1] - mid[1]) < 150.0:
                            if side == 0:
                                a = n["id"]
                            else:
                                b = n["id"]
            if a is None or b is None or a == b:
                continue
            self.links.append({"id": i, "kind": "link", "a": a, "b": b, "pt": mid, "width": L,
                               "len": math.hypot(self.nodes[a]["c"][0] - self.nodes[b]["c"][0],
                                                 self.nodes[a]["c"][1] - self.nodes[b]["c"][1]), "line": [p, q]})

    @staticmethod
    def _along(line, s):
        for k in range(len(line) - 1):
            a, b = line[k], line[k + 1]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if s <= L or k == len(line) - 2:
                t = 0.0 if L <= 0 else min(1.0, s / L)
                return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            s -= L
        return tuple(line[-1])

    _pip = staticmethod(point_in_poly)   # P2b T12 M1

    def node_at(self, x, z, near_m=0.0):
        """Z13z7: id of the street-graph node whose outline holds (x, z) (the smallest one), else the nearest node centre
        within near_m, else None."""
        hit = [n for n in self.nodes.values() if self._pip(x, z, n["poly"])]
        if hit:
            def area(n):
                p = n["poly"]
                return abs(sum(p[k][0] * p[(k + 1) % len(p)][1] - p[(k + 1) % len(p)][0] * p[k][1] for k in range(len(p))))
            return min(hit, key=area)["id"]
        if near_m > 0 and self.nodes:
            n = min(self.nodes.values(), key=lambda n: math.hypot(n["c"][0] - x, n["c"][1] - z))
            if math.hypot(n["c"][0] - x, n["c"][1] - z) <= near_m:
                return n["id"]
        return None

    def street_path(self, a, b, avoid=()):
        """Z13z7: shortest list of edges (streets and connection edges) from node a to node b, or None. Z13z9: edges whose
        id is in avoid are left out (a second way to the square)."""
        import heapq
        if a is None or b is None or a not in self.nodes or b not in self.nodes:
            return None
        if a == b:
            return []
        adj = {}
        for e in self.streets + self.links:
            if e.get("id") in avoid:
                continue
            adj.setdefault(e["a"], []).append((e["b"], e))
            adj.setdefault(e["b"], []).append((e["a"], e))
        best, prev, q = {a: 0.0}, {}, [(0.0, a)]
        while q:
            d, n = heapq.heappop(q)
            if n == b:
                break
            if d > best.get(n, 1e18):
                continue
            for m, e in adj.get(n, []):
                nd = d + e["len"]
                if nd < best.get(m, 1e18):
                    best[m], prev[m] = nd, (n, e)
                    heapq.heappush(q, (nd, m))
        if b not in prev:
            return None
        path, n = [], b
        while n != a:
            p, e = prev[n]
            path.append(dict(e, frm=p, to=n))
            n = p
        return list(reversed(path))

    def chokes(self, p_from, p_to=None, min_from_m=0.0):
        """Z13z7: the narrow passages on the street path from the point p_from to p_to (default the square), narrowest
        first: [{"id", "kind", "pt", "width" (m, None unknown), "face" (point to face: towards p_from's side), "frm",
        "to"}]. Edges whose point is closer than min_from_m to p_from are skipped (no block inside the melee)."""
        p_to = p_to or self.plaza
        a = self.node_at(*p_from, near_m=120.0)
        b = self.node_at(*p_to, near_m=120.0)
        path = self.street_path(a, b)
        if not path:
            return []
        out = []
        for e in path:
            if math.hypot(e["pt"][0] - p_from[0], e["pt"][1] - p_from[1]) < min_from_m:
                continue
            fc = self.nodes[e["frm"]]["c"]
            out.append({"id": e["id"], "kind": e["kind"], "pt": tuple(e["pt"]), "width": e["width"], "face": fc,
                        "frm": e["frm"], "to": e["to"]})
        return sorted(out, key=lambda c: (c["width"] if c["width"] is not None else 30.0))

    # -- queries
    RING_EROSION_M = 8.0   # Z13v: cells this close to the dock ring count as outside (the ring runs ~10 m outside the wall)

    def _ring_inside(self):
        """Z13v: grid mask (like self.inside) of the cells inside the closed dock-line ring (type 35), without the band
        of RING_EROSION_M along it; None without a closed ring or when the square is not inside."""
        import numpy as np
        rings = [pl for pl in self.hint_lines.get(35, []) if len(pl) >= 4 and math.hypot(pl[0][0] - pl[-1][0], pl[0][1] - pl[-1][1]) < 5.0]
        if not rings:
            return None
        ring = max(rings, key=len)
        n = int(round(1024 / self.CELL))
        cen = (np.arange(n) + 0.5) * self.CELL
        gx = 2 * cen - 1024                      # game x of the cell columns
        gz = 1024 - 2 * cen                      # game z of the cell rows
        X, Z = np.meshgrid(gx, gz)               # [row, col]
        inside = np.zeros((n, n), dtype=bool)
        dmin = np.full((n, n), 1e9)
        for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1]):
            cross = ((az > Z) != (bz > Z))
            with np.errstate(divide="ignore", invalid="ignore"):
                xi = ax + (Z - az) * (bx - ax) / (bz - az if bz != az else 1e-9)
            inside ^= cross & (X < xi)
            dx, dz = bx - ax, bz - az
            L = dx * dx + dz * dz
            t = np.clip(((X - ax) * dx + (Z - az) * dz) / L, 0, 1) if L > 0 else 0
            d = np.hypot(X - ax - t * dx, Z - az - t * dz)
            dmin = np.minimum(dmin, d)
        inside &= dmin >= self.RING_EROSION_M
        pc, pr = self._cell(*to_map(*self.plaza))
        if not inside[pr, pc]:
            return None
        return inside

    def is_inside(self, x, z):
        """True inside, False outside, None unknown (no wall or ring not closed)"""
        if self.inside is None:
            return None
        c, r = self._cell(*to_map(x, z))
        n = self.inside.shape[0]
        win = self.inside[max(0, r - 2):min(n, r + 3), max(0, c - 2):min(n, c + 3)]
        return bool(win.any()) if not self.free[r, c] else bool(self.inside[r, c])

    def wall_dist(self, x, z):
        return min((_segd(x, z, a[0], a[1], b[0], b[1]) for a, b in self.wall_segs), default=1e9)

    def place_of(self, x, z):
        """Short place description for the situation report, e.g. 'at the West gate, outside' or 'in the city, 80 m north of the square'.
        Up to 12 m from the wall line it says 'at the wall' (units on the wall walk stand exactly there), at a gate up to 4 m
        'on the wall' (gate and towers), farther away inside or outside (calibration probe 13:19: 6 to 11 m in front of the gate)."""
        ins = self.is_inside(x, z)
        wd = self.wall_dist(x, z) if self.walled else 1e9
        on_wall = wd <= 12.0
        for g in self.gates:
            d = math.hypot(x - g["pos"][0], z - g["pos"][1])
            if d <= 45:
                # at the gate: up to 4 m from the wall line on gate or towers, otherwise in front of or behind it
                side = "on the wall" if wd <= 4.0 else {True: "inside", False: "outside", None: ""}[ins]
                return "at the %s%s" % (g["name"], (", " + side) if side else "")
        if on_wall:
            k = _dir_idx(x - self.plaza[0], z - self.plaza[1])
            return "at the wall, %d m %s of the square" % (int(round(math.hypot(x - self.plaza[0], z - self.plaza[1]) / 10.0) * 10), DIR8[k])
        dp = math.hypot(x - self.plaza[0], z - self.plaza[1])
        if dp <= max(40.0, self.plaza_r + 20) and ins is not False:
            return "at the square"
        where = {True: "in the city", False: "in front of the city", None: ""}[ins]
        k = _dir_idx(x - self.plaza[0], z - self.plaza[1])
        return "%s%d m %s of the square" % ((where + ", ") if where else "", int(round(dp / 10.0) * 10), DIR8[k])

    def text(self):
        """City description for Claude (once per battle)."""
        L = ["CITY MAP from the game data (exact, no estimate): map %s, size %s. Coordinates as for the "
             "units, north is high z, east is high x." % (self.tile.split("/")[-1], SIZE_DE.get(self.size, self.size))]
        L.append("Square (victory point) at (%d,%d)%s. Whoever holds it gets bonuses, its loss can decide the battle. "
                 "A routed army loses just the same: do not put everything on the square." % (
                     round(self.plaza[0]), round(self.plaza[1]),
                     (", radius %d m" % self.plaza_r) if self.plaza_r else ""))
        if self.walled:
            L.append("Wall ring with %d gates and %d towers. In only through gates, over the wall, through breaches or from the "
                     "water with ships. Inside one can walk along the wall." % (len(self.gates), self.n_towers))
            L.append("Gates (path inside to the square, all gates assumed open):")
            for g in self.gates:
                r = g.get("route")
                rt = ("%d m to the square via %s" % (r["m"], " ".join("(%d,%d)" % p for p in r["via"])) if r and r["via"]
                      else ("%d m to the square" % r["m"]) if r else "no path to the square found")
                L.append("- %s at (%d,%d): %s. In front of the gate: %s." % (
                    g["name"], g["pos"][0], g["pos"][1], rt, ("(%d,%d)" % g["outside"]) if g.get("outside") else "-"))
            ch = []
            for g in self.gates:
                cs = self.chokes(g["pos"], min_from_m=40.0)[:2]
                if cs:
                    ch.append("from the %s: %s" % (g["name"], ", ".join(
                        "(%d,%d) %s m wide" % (round(c["pt"][0]), round(c["pt"][1]),
                                               "%d" % round(c["width"]) if c["width"] is not None else "?") for c in cs)))
            if ch:
                L.append("Narrow passages of the game's street layout on the way to the square (good places for a solid "
                         "block, narrowest first): " + "; ".join(ch) + ".")
            if self.points:
                L.append("Side points (whoever holds them controls gate or tower): " + "; ".join(
                    "%s%s (%d,%d)" % (p["what"], (" at the " + p["gate"]) if p["gate"] else "", p["pos"][0], p["pos"][1])
                    for p in self.points) + ".")
        else:
            L.append("No wall: open settlement.")
        L.append("The %d house blocks are not walkable, even where the map picture shows lanes. In the city one can move "
                 "only along the streets, gates and lanes are chokepoints. Every unit has its place in words." % self.n_blocks)
        x0, x1, z0, z1 = self.bounds
        L.append("Playing field about x %d to %d, z %d to %d." % (x0, x1, z0, z1))
        return "\n".join(L)

    # -- cache (only for the text, the grid is rebuilt)
    @classmethod
    def get(cls, karten, tile, size, _mem={}):
        key = (karten, tile, size)
        if key not in _mem:
            _mem[key] = cls(karten, tile, size)
        return _mem[key]


def probe_targets(model, ai_role="unknown"):
    """Targets for the siege probe of bridge 4f (twai_stadt_ziele.txt), game coordinates.
    Numbers as in bm:buildings():item(k): k = position in building_list + 1 (test 6: item(1) = object 0)."""
    import time as _t
    c = model.city
    L = ["time=%d" % int(_t.time()), "tile=%s|%s" % (model.tile, model.size), "ai_role=%s" % ai_role]
    idx = {id(b): i for i, b in enumerate(c.buildings)}
    for g in model.gates:
        b = next(b for b in c.buildings if b.get("cat") == "gate" and (b["x"], b["y"]) == g["map"])
        L.append("gate=%d,%.1f,%.1f,%s" % (idx[id(b)] + 1, g["pos"][0], g["pos"][1], g["name"].replace(",", " ")))
    for b in c.buildings:
        if b.get("cat") == "fort_tower":
            x, z = to_game(b["x"], b["y"])
            L.append("tower=%d,%.1f,%.1f" % (idx[id(b)] + 1, x, z))
    # straight wall pieces 20 to 70 m next to each gate (no joiners, no tower)
    for g in model.gates:
        best = None
        for b in c.buildings:
            if b.get("cat") != "fort_wall" or "straight" not in b["key"] or "door" in b["key"]:
                continue
            x, z = to_game(b["x"], b["y"])
            d = math.hypot(x - g["pos"][0], z - g["pos"][1])
            if 20 <= d <= 70 and (best is None or abs(d - 40) < abs(best[0] - 40)):
                best = (d, idx[id(b)] + 1, x, z)
        if best:
            L.append("wall=%d,%.1f,%.1f,%s" % (best[1], best[2], best[3], g["name"]))
    # Z13s: every wall piece, for the building state lines b= of the bridge (health, owner)
    for b in c.buildings:
        if b.get("cat") in ("fort_wall", "unbreachable_fort_wall"):
            x, z = to_game(b["x"], b["y"])
            L.append("piece=%d,%.1f,%.1f" % (idx[id(b)] + 1, x, z))
    # command probe: centre of the largest house block in the city and a free point next to it
    if model.inside is not None:
        blocks = []
        for p in c.blocks:
            if len(p) < 3:
                continue
            a = 0.5 * abs(sum(p[i][0] * p[i - 1][1] - p[i - 1][0] * p[i][1] for i in range(len(p))))
            mx, my = sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p)
            ins = [model.is_inside(*to_game(q[0], q[1])) for q in p]
            if ins.count(True) > len(ins) / 2:
                blocks.append((a, mx, my))
        if blocks:
            _a, mx, my = max(blocks)
            cc = model._cell(mx, my)
            if not model.free[cc[1], cc[0]]:
                fc = _nearest_free(model.free, *cc, rmax=20)
                L.append("blocked=%.1f,%.1f" % to_game(mx, my))
                if fc:
                    L.append("free=%.1f,%.1f" % to_game((fc[0] + 0.5) * model.CELL, (fc[1] + 0.5) * model.CELL))
    L.append("end")
    return "\n".join(L) + "\n"


def ai_role_from_prebattle(path):
    """'attacker' or 'defender' for the AI from twai_prebattle.txt, otherwise 'unknown'."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            kv = dict(l.strip().split("=", 1) for l in f if "=" in l)
    except OSError:
        return "unknown"
    pl = kv.get("player_faction")
    if not pl:
        return "unknown"
    if kv.get("attacker.faction") == pl:
        return "defender"
    if kv.get("defender.faction") == pl:
        return "attacker"
    return "unknown"


def render_png(model, path, scale=2):
    """Control picture: radar picture, obstacles, walls, gates with names, paths to the square."""
    import numpy as np
    from PIL import Image, ImageDraw
    c = model.city
    im = Image.open(c.file("loading_screen_radar.jpg")).convert("RGB").resize((512 * scale, 512 * scale))
    im = Image.blend(im, Image.new("RGB", im.size, (255, 255, 255)), 0.35)
    d = ImageDraw.Draw(im)
    k = scale / 2.0

    def P(mx, my):
        return mx * k, my * k
    blocked = ~model.free
    ov = np.zeros((blocked.shape[0], blocked.shape[1], 4), dtype=np.uint8)
    ov[blocked] = (200, 40, 40, 110)
    if model.inside is not None:
        ov[model.inside & model.free] = (60, 160, 60, 60)
    im.paste(Image.fromarray(ov, "RGBA").resize(im.size, Image.NEAREST), (0, 0), Image.fromarray(ov, "RGBA").resize(im.size, Image.NEAREST))
    for b in c.buildings:
        col = {"fort_wall": (0, 0, 0), "fort_tower": (150, 0, 150), "gate": (240, 170, 0)}.get(b.get("cat"))
        if col:
            r = 5 if b["cat"] != "fort_wall" else 2.5
            x, y = P(b["x"], b["y"])
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    pm = P(*to_map(*model.plaza))
    d.ellipse([pm[0] - 9, pm[1] - 9, pm[0] + 9, pm[1] + 9], outline=(255, 255, 255), width=4)
    cols = [(0, 90, 255), (0, 170, 0), (230, 0, 0), (200, 0, 200), (0, 170, 170), (120, 60, 0)]
    for i, g in enumerate(model.gates):
        col = cols[i % len(cols)]
        r = g.get("route")
        if r:
            pts = [g["map"]] + [to_map(*p) for p in r["via"]] + [to_map(*model.plaza)]
            d.line([P(*p) for p in pts], fill=col, width=4)
        gx, gy = P(*g["map"])
        d.text((gx + 8, gy - 6), "%s %s" % (g["name"], ("%d m" % r["m"]) if r else ""), fill=col)
        if g.get("outside"):
            ox, oy = P(*to_map(*g["outside"]))
            d.ellipse([ox - 4, oy - 4, ox + 4, oy + 4], outline=col, width=2)
    im.save(path)
    return path


# ---------------------------------------------------------------- program

def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="City maps of Rome 2 (twai_karten)")
    ap.add_argument("cmd", choices=["check", "erkenne", "text", "bild"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--karten", default=None, help="folder twai_karten (default: twai_karten in the data folder of "
                    "twai_paths.py, else <game folder>\\twai_karten)")
    a = ap.parse_args(argv)
    if not a.karten:
        import twai_paths
        a.karten = twai_paths.data_path(twai_paths.game_dir() or ".", "twai_karten")
    if a.cmd == "check":
        ok = bad = 0
        for tile, size in all_cities(a.karten):
            try:
                c = City(a.karten, tile, size).load(categories())
                ok += 1
                print("%-50s %-8s %5d objects %3d blocks %3d cliffs %2d points" % (tile, size, len(c.buildings), len(c.blocks), len(c.cliffs), len(c.capture)))
            except Exception as e:  # noqa
                bad += 1
                print("%-50s %-8s ERROR %s" % (tile, size, e))
        print("readable: %d, errors: %d" % (ok, bad))
        names, _f = radar_index(a.karten, rebuild=True)
        print("Radar pictures for recognition: %d (saved in %s)" % (len(names), os.path.join(a.karten, RADAR_INDEX)))
        return 0 if not bad else 1
    if a.cmd == "erkenne":
        print(json.dumps(recognize(a.args[0], a.karten), ensure_ascii=False))
        return 0
    m = CityModel(a.karten, a.args[0], a.args[1])
    if a.cmd == "text":
        print(m.text())
    else:
        out = a.args[2] if len(a.args) > 2 else "stadt_%s_%s.png" % (a.args[0].split("/")[-1], a.args[1])
        print(render_png(m, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
