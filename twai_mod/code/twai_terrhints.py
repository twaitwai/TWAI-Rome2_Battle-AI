"""twai_terrhints.py - HINT1 (30.11.): the game's ai_hint polylines of the battle tiles of a FIELD battle map, placed on
the TERR2 battle frame as a layer of the battle map (base layer only: the consumers RIV, AM, FORT, cover and TERR1
come in later packages, Nachtrag_HINT1).

Source: every battle tile variant folder (terrain\\tiles\\battle\\<set>\\<size>\\<variant>) may carry
ai_hint_polyline_marker.markers and ai_hint_polyline_list_marker.markers (format and type numbers: twai_stadt,
Z13z6/Z13z7; parsed by twai_stadt.read_types, the type names are twai_stadt.HINT_TYPES, unknown numbers stay
"type_<n>"). Points are in tile samples (2 m, TILE_SPP per tile map pixel) of the unturned tile, x east and y from the
north edge downward (the city map rule x_game = 2 x - 1024, z_game = 1024 - 2 y of a 2048 m tile). Proof 30.11.: on
all river tiles of the game the river_edge points lie 10 m (median) from the tile's own water, read the other way
round 52 m (beyond the search radius).
Placement: the TERR2c rule (twai_terrground.tile_uv) forward: turn the point the tile's quarter turns clockwise inside
the turned group, lay it from the group origin; tile map pixel (PX, PY) -> battle (x, z) = ((PX - px) * 256,
(py - PY) * 256) around the TERR2 centre (px, py).
Layer: tile.hints = {type name: [polyline [(x, z), ...], ...]} with every polyline that has a point within the map
square; tile.hints_why says why there is none, tile.hints_info counts. Query: hints(), near(), crossings().
Hooks: twai_battlemap.load (attach in the background load), twai_battlemap._update (one log line "HINT1: ..."),
twai_terraintac.brief_lines (a short part for Claude's start briefing). Switch HINT1_ON. Never raises.
"""
import math
import struct
import time

import twai_mapfiles as M
import twai_stadt as S
import twai_terrground as TG

HINT1_ON = True        # HINT1 (owner wish: every new switch on); off = no hints layer, no log line, no briefing part
HINT_FILES = ("ai_hint_polyline_marker.markers", "ai_hint_polyline_list_marker.markers")
UNIT_M = TG.PX_M / TG.TILE_SPP   # metres per hint unit (one tile sample, 2 m)
CACHE_TILES = 256      # tile hint sets kept in memory
TEXT_NEAR_M = 400.0    # briefing: only lines within this distance of a unit (chosen by us)
TEXT_MAX_LINES = 8     # briefing: at most this many lines, header included
TEXT_MAX_ITEMS = 3     # briefing: positions per type
TEXT_LINE_CHARS = 160  # briefing: cap per line
TEXT_ORDER = ("bridge_crossing", "river_edge", "beach_landing", "beach_landing_fort_approach", "fort_approach",
              "fort_perimeter", "siege_palisade_edge", "cover_line", "default_deployment_line", "ambush_melee_line",
              "ambush_missile_line", "ambush_cavalry_line", "ambush_assault_area", "ambush_defender_initial_path",
              "ambush_fireball_line")
BS = chr(92)
_TILE = {}             # (game_dir, tile folder, variant) -> {type name: [polyline in tile units]}


# ---------------------------------------------------------------- names and files

def type_name(t):
    """Type name of a hint type number (or name): twai_stadt.HINT_TYPES, else "type_<n>"."""
    if isinstance(t, str):
        if not t.isdigit():
            return t
        t = int(t)
    return S.HINT_TYPES.get(int(t), "type_%d" % int(t))


def parse(b):
    """{type name: [polyline [(x, y) tile units]]} of the bytes of one .markers file; {} when empty or unreadable."""
    if not b:
        return {}
    try:
        _nm, out, types = S.read_types(b)
    except (ValueError, struct.error, IndexError, AssertionError, UnicodeDecodeError, TypeError):
        return {}
    res = {}
    for t, ix in types.items():
        for i in ix:
            for pl in (out[i] if 0 <= i < len(out) else ()):
                if pl:
                    res.setdefault(type_name(t), []).append([(float(x), float(y)) for x, y in pl])
    return res


def tile_hints(game_dir, name, var):
    """Hint polylines of one tile variant (both files merged, tile units, cached); {} when it has none."""
    key = (game_dir, M.norm(name), var)
    if key in _TILE:
        return _TILE[key]
    out = {}
    v = TG._variant(game_dir, name, var)
    if v is not None:
        for fn in HINT_FILES:
            for k, pls in parse(M.find_game_file(game_dir, M.norm(name) + BS + v + BS + fn)).items():
                out.setdefault(k, []).extend(pls)
    if len(_TILE) >= CACHE_TILES:
        _TILE.clear()
    _TILE[key] = out
    return out


# ---------------------------------------------------------------- placement

def place(g, x, y, spp=TG.TILE_SPP):
    """Tile map pixel (PX, PY) of the hint point (x, y) (tile units, unturned tile, y from the north edge down) of the
    tile group g: the forward of twai_terrground.tile_uv (tile_uv(place(...)) = (x, size_h * spp - y))."""
    sw, sh = g["size"]
    w, h = sw * spp, sh * spp
    u, v = float(x), float(y)
    for _ in range(g["rot"] % 4):   # one clockwise quarter turn of a w x h picture: (u, v) -> (h - v, u)
        u, v = h - v, u
        w, h = h, w
    return g["ox"] + u / spp, g["oy"] + v / spp


def to_battle(plan, PX, PY):
    """Battle (x east, z north) of a tile map pixel around the TERR2 centre of the plan."""
    return (PX - plan["px"]) * TG.PX_M, (plan["py"] - PY) * TG.PX_M


def build(win, plan, half, hints_of):
    """(lines {type name: [polyline [(x, z)]]}, info) of the tiles of the window: every polyline with a point within
    +-half of the centre. hints_of(name, var) -> tile hints."""
    lines, roots, with_h = {}, set(), 0
    for Y in range(win["y0"], win["y1"] + 1):
        for X in range(win["x0"], win["x1"] + 1):
            g = TG.group(win, X, Y)
            if g is None or g["root"] in roots:
                continue
            roots.add(g["root"])
            th = hints_of(g["name"], g["var"])
            with_h += bool(th)
            for t, pls in th.items():
                for pl in pls:
                    pts = [to_battle(plan, *place(g, x, y)) for x, y in pl]
                    if any(abs(px) <= half and abs(pz) <= half for px, pz in pts):
                        lines.setdefault(t, []).append(pts)
    return lines, {"tiles": len(roots), "tiles_with_hints": with_h}


def attach(game_dir, plan, tile, frame):
    """TERR2a load hook (background thread): tile.hints = the layer ({} when the tiles have none), else None and
    tile.hints_why."""
    tile.hints, tile.hints_why, tile.hints_info = None, "switch off", {}
    if not HINT1_ON:
        return None
    t0 = time.time()
    try:
        half = -float(frame["x0"])
        win, why = TG.window_for(game_dir, plan, half)
        if win is None:
            tile.hints_why = why
            return None
        lines, info = build(win, plan, half, lambda name, var: tile_hints(game_dir, name, var))
        info["secs"] = time.time() - t0
        tile.hints, tile.hints_info = lines, info
        tile.hints_why = "" if lines else "no hint lines in the %d battle tiles" % info["tiles"]
        return lines
    except Exception as e:  # noqa: BLE001  (a broken file: no hints, the map stays)
        tile.hints, tile.hints_why = None, "%s: %s" % (type(e).__name__, e)
        return None


# ---------------------------------------------------------------- query

def _layer(src):
    """The hints dict of a tile, (tile, frame), TR1 game source (.t), a tactician (its TERR2 map) or the dict itself."""
    if not HINT1_ON or src is None:
        return None
    if isinstance(src, dict):
        return src
    if isinstance(src, (tuple, list)) and src:
        return _layer(src[0])
    h = getattr(src, "hints", None)
    if isinstance(h, dict):
        return h
    if getattr(src, "t", None) is not None and not hasattr(src, "own"):
        return _layer(src.t)
    d = getattr(src, "__dict__", {}).get("terr2")
    if isinstance(d, dict) and d.get("state") in ("attached", "checked") and d.get("map"):
        return _layer(d["map"][0])
    return None


def hints(src, type=None):  # noqa: A002  (the brief's name)
    """All hint lines {type name: [polyline]} of the battle map, or the polylines of one type (name or number)."""
    lay = _layer(src) or {}
    if type is None:
        return lay
    return lay.get(type_name(type), [])


def _seg(p, a, b):
    """(distance, nearest point) of p to the segment a-b."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dz * dz
    s = 0.0 if L <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L))
    q = (a[0] + s * dx, a[1] + s * dz)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q


def line_dist(p, pl):
    """(distance, nearest point, segment index) of p to a polyline (one point: that point)."""
    if len(pl) == 1:
        return math.hypot(p[0] - pl[0][0], p[1] - pl[0][1]), tuple(pl[0]), 0
    best = None
    for i in range(len(pl) - 1):
        d, q = _seg(p, pl[i], pl[i + 1])
        if best is None or d < best[0]:
            best = (d, q, i)
    return best


def near(src, p, type=None, radius=None):  # noqa: A002
    """Nearest hint line point to p (x, z): {"type", "point", "dist", "seg" (a, b), "line"} or None (none within
    radius). type: one name or number, a list of them, or None for every type."""
    lay = _layer(src) or {}
    if type is None:
        names = list(lay)
    elif isinstance(type, (list, tuple, set)):
        names = [type_name(t) for t in type]
    else:
        names = [type_name(type)]
    best = None
    for t in names:
        for pl in lay.get(t, ()):
            if not pl:
                continue
            d, q, i = line_dist(p, pl)
            if (radius is None or d <= radius) and (best is None or d < best["dist"]):
                best = {"type": t, "point": q, "dist": d, "seg": (tuple(pl[i]), tuple(pl[min(i + 1, len(pl) - 1)])),
                        "line": pl}
    return best


def crossing_of(pl):
    """Crossing point of one bridge_crossing polyline: {"pos", "ends", "width", "length"}. A closed box of 4 corners:
    pos = its centre, ends = the midpoints of the two short sides (the way over), width = the short side; an open line:
    pos = the midpoint of its ends, ends = its ends, width 0."""
    pts = [tuple(q) for q in pl]
    if len(pts) > 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-6:
        pts = pts[:-1]
    if len(pts) == 4:
        sides = [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
        ln = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in sides]
        k = 0 if ln[0] + ln[2] <= ln[1] + ln[3] else 1   # the short pair of sides
        ends = [((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0) for a, b in (sides[k], sides[k + 2])]
        return {"pos": ((ends[0][0] + ends[1][0]) / 2.0, (ends[0][1] + ends[1][1]) / 2.0), "ends": ends,
                "width": (ln[k] + ln[k + 2]) / 2.0, "length": math.hypot(ends[1][0] - ends[0][0], ends[1][1] - ends[0][1])}
    a, b = pts[0], pts[-1]
    return {"pos": ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0), "ends": [a, b], "width": 0.0,
            "length": math.hypot(b[0] - a[0], b[1] - a[1])}


def crossings(src):
    """The bridge_crossing points of the battle map (crossing_of each line)."""
    return [crossing_of(pl) for pl in hints(src, "bridge_crossing") if len(pl) >= 2]


# ---------------------------------------------------------------- log and briefing

def counts(lay):
    """[(type name, lines)] most lines first."""
    return sorted(((t, len(v)) for t, v in (lay or {}).items() if v), key=lambda kv: (-kv[1], kv[0]))


def summary(tile):
    """One log line per battle: "HINT1: <n> lines: river_edge 3, bridge_crossing 1, ..."."""
    lay = getattr(tile, "hints", None)
    if lay is None:
        return "HINT1: no hint lines (%s)" % (getattr(tile, "hints_why", "") or "not built")
    c = counts(lay)
    info = getattr(tile, "hints_info", {}) or {}
    return "HINT1: %d lines: %s (%d of %d tiles carry hints, %.2f s)" % (
        sum(n for _t, n in c), ", ".join("%s %d" % tc for tc in c) or "none", info.get("tiles_with_hints", 0),
        info.get("tiles", 0), info.get("secs", 0.0))


def text_lines(lay, points, near_m=TEXT_NEAR_M, max_lines=TEXT_MAX_LINES):
    """Briefing part: the named hint types with a line within near_m of one of the points (unit positions), at most
    max_lines lines including the header; unnamed types (type_<n>) are left out (meaning unknown)."""
    if not lay or not points or max_lines < 2:
        return []
    out = []
    for t in TEXT_ORDER:
        hit = []
        for pl in lay.get(t, ()):
            best = min((line_dist(p, pl) for p in points), key=lambda r: r[0])
            if best[0] <= near_m:
                hit.append((best[0], best[1], pl))
        if not hit:
            continue
        hit.sort(key=lambda h: h[0])
        if t == "bridge_crossing":
            items = ["(%.0f, %.0f) width %.0f m" % (c["pos"][0], c["pos"][1], c["width"])
                     for c in (crossing_of(h[2]) for h in hit[:TEXT_MAX_ITEMS])]
            s = "- %s: %s" % (t, ", ".join(items))
        else:
            s = "- %s: %d line%s, nearest points %s" % (t, len(hit), "" if len(hit) == 1 else "s", ", ".join(
                "(%.0f, %.0f) %.0f m from a unit" % (h[1][0], h[1][1], h[0]) for h in hit[:TEXT_MAX_ITEMS]))
        out.append(s[:TEXT_LINE_CHARS])
        if len(out) >= max_lines - 1:
            break
    if not out:
        return []
    return ["GAME MAP HINTS (map maker's lines within %.0f m, x, z in m; ambush_* = hiding spots, not seen enemies):"
            % near_m] + out


def brief_lines(tac, st):
    """TR1 briefing hook: text_lines of the tactician's TERR2 map around the units now."""
    if not HINT1_ON:
        return []
    try:
        lay = _layer(tac)
        if not lay:
            return []
        pts = [(u["x"], u["z"]) for u in list(tac.own(st)) + list(tac.foes(st)) if u.get("x") is not None]
        return text_lines(lay, pts or [(0.0, 0.0)])
    except Exception:  # noqa: BLE001  (the briefing never fails for the hints)
        return []
