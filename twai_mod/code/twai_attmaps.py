"""twai_attmaps.py - CITY-ATT: Attila city and fort maps for the siege chain (owner game test 18.12., session
20261218_121926: MK1212, the player storms a walled city, TWAI knew the siege but formed field lines).

Cause chain (CFP1 said "no match (no turned map)", so no city model, so the field step led):
1. twai_stadt looked only in STADT_PACKS (tiles4.pack) and in settlement_* sets. The MK1212 mod "Custom cities beta.pack"
   overrides vanilla city maps and brings its own in assembly_kit/<name>/<size> (this battle: krakau small/battlefield).
2. Attila keeps the gates, towers and capture points of many cities only in bmd_data_escalation1.xml (nordic_city_b small,
   the MK1212 cities). The game lists those buildings first (live item 1 = its first gate), then building_list. Without
   them a walled map reads "No wall: open settlement".
3. Attila files towers under the category gate (40 keys; Rome II: 6 gateways). A tower would be read as a gate.
4. 100 of the 150 sample lines of the bridge were "archerytarget" at one spot (a filler, not a building), so no map reached
   the match shares. The map was also turned by 180 degrees and its live order drifts (the game leaves out a few dozen
   buildings), so the index ways fail: set_turned finds it by position and name, order ignored.
Fort: the Attila encampment palisade siege_barricade_wall_*_encampment is category generic; it is read as fort_wall.

Game constants live in twai_game.py (CITY_*, BASE_TILE_PACKS, GATE_KEY_WORDS, FORT_*, MAPFP_REPEAT_MAX). Rome II has no
twai_game module: every function here then returns its input or the Rome II default (Rome II unchanged).
Hooks: twai_stadt (City dirs, all_cities, City.load, walk_grid), twai_mapfp.parse, twai_cityfp.find, twai_fort.FORT1_TILES,
twai_fort2.fit, twai_install (pulls the maps again when an active mod brings new battle maps).
Switch CITYATT_ON. Log text prefix "CITY-ATT:" (inside the CFP1 line).
"""
import math
import os
import re

try:
    import twai_game as GM   # Attila only
except ImportError:          # Rome II: no game constants, defaults below
    GM = None

CITYATT_ON = True
TWIN_SHARE = 0.05    # chosen: maps whose set share is this near the best one are twins; the building count decides
COUNT_SHARE = 0.05   # chosen: only maps whose building count is this near the battle's are tried (twai_cityfp.TURN_COUNT)
ANGLES = (180.0, 90.0, -90.0, 0.0)   # the game turns a tile by a right angle about its centre
LBL = "CITY-ATT: "
_PACKS = {}
_UM = {}


def _gm(name, default=None):
    if not CITYATT_ON or GM is None:
        return default
    return getattr(GM, name, default)


# ---------------------------------------------------------------- packs and tile sets of the map dump

def used_mods():
    """Mod packs of the game's used_mods.txt in load order (first = highest priority), or None (no file, no game)."""
    try:
        import twai_paths as P
        import twai_unitset as US
        gd = P.game_dir()
        p = P.used_mods_path(P.game_root(gd)) if gd else None   # ATT64
        mt = os.path.getmtime(p) if p and os.path.exists(p) else None
        if mt is None:
            return None
        if _UM.get("key") != (p, mt):
            _UM["key"], _UM["mods"] = (p, mt), US.read_used_mods(gd)
        return _UM["mods"]
    except Exception:  # noqa: BLE001  (no game folder: the pack folders of the dump decide)
        return None


def packs(karten, base, mods=-1):
    """Pack folders of the map dump to read city maps from, highest priority first. CITY_MOD_PACKS_ON: the mod packs found
    in the dump (load order of used_mods.txt; without that file every non-base pack folder there), then base. Otherwise
    base (Rome II). mods: a list for tests, -1 = read used_mods.txt."""
    base = tuple(base)
    if not _gm("CITY_MOD_PACKS_ON", False) or not karten or not os.path.isdir(karten):
        return base
    mods = used_mods() if mods == -1 else mods
    key = (karten, tuple(mods) if mods is not None else None, base)
    if key not in _PACKS:
        skip = {p.lower() for p in base + tuple(_gm("BASE_TILE_PACKS", ()))}
        have = {d.lower(): d for d in os.listdir(karten)
                if d.lower().endswith(".pack") and os.path.isdir(os.path.join(karten, d, "terrain", "tiles", "battle"))}
        if mods is not None:
            out = [have[m.lower()] for m in mods if m.lower() in have and m.lower() not in skip]
        else:
            out = sorted(d for k, d in have.items() if k not in skip)
        _PACKS[key] = tuple(out) + base
    return _PACKS[key]


def new_tile_packs(game, karten, read_index):
    """Active mod packs (used_mods.txt) with battle map files that the dump (karten/_liste.txt) has not read yet: a map mod
    installed after TWAI (MK1212 "Custom cities beta.pack"); twai_install then pulls the maps again. Only the pack index
    is read (read_index = twai_mapdump.read_index). []: Rome II, no used_mods.txt, no dump list, nothing new."""
    if not _gm("CITY_MOD_PACKS_ON", False) or not game or not karten:
        return []
    liste = os.path.join(karten, "_liste.txt")
    try:
        import twai_unitset as US
        mods = US.read_used_mods(game) or []
        with open(liste, encoding="utf-8", errors="replace") as f:
            seen = {ln.split("\t", 1)[0].lower() for ln in f if "\t" in ln}
    except (OSError, ImportError):
        return []
    want = {m.lower() for m in mods} - seen - {p.lower() for p in _gm("BASE_TILE_PACKS", ())}
    out = []
    for where in ("data", os.path.join("..", "..", "workshop", "content", str(_gm("STEAM_APP_ID", "")))):
        for root, _d, files in os.walk(os.path.normpath(os.path.join(game, where))):
            for n in files:
                if n.lower() not in want or n in out:
                    continue
                try:
                    with open(os.path.join(root, n), "rb") as f:
                        idx = read_index(f)[0] or []
                except (OSError, ValueError):
                    continue
                if any(x[0].lower().replace("/", "\\").startswith("terrain\\tiles\\battle\\") for x in idx):
                    out.append(n)
    return out


def city_set(name):
    """True for a tile set with city maps: settlement_* (Rome II), with CITY_SETS also assembly_kit (mod maps)."""
    return any(name.startswith(w) for w in _gm("CITY_SETS", ("settlement_",)))


# ---------------------------------------------------------------- escalation file and categories

def escalation(city):
    """(buildings, capture points) of the city's escalation file (CITY_ESCALATION), as twai_stadt.buildings and
    capture_points give them; ([], []) without the file or in Rome II."""
    name = _gm("CITY_ESCALATION")
    p = city.file(name) if name else None
    if not p:
        return [], []
    try:
        with open(p, encoding="latin1") as f:
            t = f.read()
    except OSError:
        return [], []
    return parse_escalation(t)


def _f(s, d=0.0):
    try:
        return float(s)
    except (TypeError, ValueError):
        return d


def parse_escalation(t):
    """Buildings (key, x, h, y, dir as twai_stadt.buildings) and capture points (as twai_stadt.capture_points) of an
    escalation xml text. Map units: position x = map x, z = map y; orientation is a quaternion (j about the up axis)."""
    out = []
    bl = re.search(r"<BATTLEFIELD_BUILDING_LIST.*?</BATTLEFIELD_BUILDING_LIST>", t, re.S)
    for m in re.finditer(r"<BUILDING [^>]*building_key='([^']*)'[^>]*>(.*?)</BUILDING>", bl.group(0) if bl else "", re.S):
        pos = re.search(r"<position x='([-\d.eE]+)' y='([-\d.eE]+)' z='([-\d.eE]+)'", m.group(2))
        if not pos:
            continue
        o = re.search(r"<orientation i='([-\d.eE]+)' j='([-\d.eE]+)' k='([-\d.eE]+)' w='([-\d.eE]+)'", m.group(2))
        qy, qw = (_f(o.group(2)), _f(o.group(4), 1.0)) if o else (0.0, 1.0)
        out.append({"key": m.group(1), "x": _f(pos.group(1)), "h": _f(pos.group(2)), "y": _f(pos.group(3)),
                    "dir": math.degrees(2 * math.atan2(qy, qw))})
    cap = []
    for m in re.finditer(r"<CAPTURE_LOCATION ([^>]*)>(.*?)</CAPTURE_LOCATION>", t, re.S):
        a = dict(re.findall(r"(\w+)='([^']*)'", m.group(1)))
        loc = re.search(r"<location x='([-\d.eE]+)' y='([-\d.eE]+)'", m.group(2))
        if not loc:
            continue
        cap.append({"key": a.get("database_key"), "type": a.get("capture_point_type_v2") or a.get("capture_point_type"),
                    "x": _f(loc.group(1)), "y": _f(loc.group(2)), "radius": _f(a.get("radius")),
                    "buildings": [int(i) for i in re.findall(r"index='(\d+)'", m.group(2))]})
    return out, cap


def cat(key, c, cats=None):
    """The category TWAI uses for a building key: Attila towers filed under gate count as fort_tower (GATE_KEY_WORDS), the
    encampment palisade (FORT_WALL_KEYS) as fort_wall, a key without a row that is a variant of a known key (MK1212 custom
    cities: mk_sly_tower_square_v2, CAT_VARIANT_RE) as that key. Rome II: c unchanged."""
    rx = _gm("CAT_VARIANT_RE")
    if c == "?" and cats and rx:
        c = cats.get(re.sub(rx, "", key), "?")
    words = _gm("GATE_KEY_WORDS")
    if c == "gate" and words and not any(w in key for w in words):
        return "fort_tower"
    if key in _gm("FORT_WALL_KEYS", ()):
        return "fort_wall"
    return c


def go_obstacles(go):
    """The go outlines twai_stadt.walk_grid draws as obstacles. Attila (GO_OUTLINES_BLOCK False): none, they are area
    outlines there (toulouse small 1: one band along the whole wall, across the gates, and a ring round the square;
    nordic_city_b small: one polygon over the whole town), so 2 of 3 gates had no path to the square. Rome II: all."""
    return go if _gm("GO_OUTLINES_BLOCK", True) else []


def fort_axis_walls(walls, fr, phi, adiff):
    """twai_fort2.fit: (palisade pieces along the fitted axes, the other pieces). The Attila eastern encampment closes its
    corners with curved pieces (15, 45, 75 degrees); in the line fit they made short outer lines ("a side is only 15 %
    walled"). FORT_AXIS_TOL_DEG None (Rome II): (walls, [])."""
    tol = _gm("FORT_AXIS_TOL_DEG")
    if not tol:
        return walls, []
    on, off = [], []
    for b in walls:
        (on if adiff(phi(b.get("dir") or 0.0, fr.conv), fr.th) <= tol else off).append(b)
    return on, off


def fort_open_gaps(gaps, off, to_game):
    """The gaps without those a curved corner piece closes: a curved piece within half the gap width plus
    FORT_CURVE_GAP_M of the gap point (eastern encampment: 8 false corner gaps, 4 true ones). Rome II (off empty): gaps."""
    if not off:
        return gaps
    pts = [to_game(b["x"], b["y"]) for b in off]
    pad = _gm("FORT_CURVE_GAP_M", 10.0)
    return [g for g in gaps
            if min(math.hypot(p[0] - g["pt"][0], p[1] - g["pt"][1]) for p in pts) > (g.get("width") or 0.0) / 2.0 + pad]


def fort_tiles(default):
    """FORT1's encampment tiles: FORT_TILES of the game, else default (Rome II)."""
    return tuple(_gm("FORT_TILES", default))


# ---------------------------------------------------------------- the bridge sample

def drop_repeats(items):
    """The sample without filler lines: a (name, position) seen more than MAPFP_REPEAT_MAX times (20261218_121926: 100 lines
    "archerytarget" at (-432.0, 100.5)) is no building of the map. Rome II: items unchanged."""
    lim = _gm("MAPFP_REPEAT_MAX")
    if not lim or not items:
        return items
    n = {}
    for it in items:
        k = (it[3], it[1])
        n[k] = n.get(k, 0) + 1
    return [it for it in items if n[(it[3], it[1])] <= lim]


# ---------------------------------------------------------------- the turned map by the set way

def set_turned(cands, items, n, F):
    """(cand, fit, share, twins) or (None, reason): the map that holds the sample turned back by a right angle about the
    tile centre, by position and name, order ignored (twai_mapfp set way). The best share must reach F.MAPFP_MIN; maps
    within TWIN_SHARE of it are twins and the nearest building count wins. The angle and offset come from a rigid fit over
    the hits (rest under F.MAPFP_ROT_REST_M, offset under F.MAPFP_ROT_MAX_OFF_M). Rome II (no CITY_SETS): None."""
    if not _gm("CITY_SETS") or not items:
        return None, "off"
    rows = []
    for m in cands:
        try:
            if n and abs(len(m.city.buildings) - n) > COUNT_SHARE * n:
                continue
            for a in ANGLES:
                its = F._unturn(items, a, 0.0, 0.0)
                cs = [F._cands(m, it, F.MAPFP_TOL_M) for it in its]
                rows.append((F.score_set(m, its, cands=cs)[0], a, m, cs))
        except Exception:  # noqa: BLE001  (one unreadable map never stops the others)
            continue
    if not rows:
        return None, "no map near %s buildings" % n
    top = max(r[0] for r in rows)
    if top < F.MAPFP_MIN:
        r = max(rows, key=lambda r: r[0])
        return None, "best %s turned %.0f deg holds %.0f %%" % (F._short(r[2]), r[1], 100 * top)
    twins = [r for r in rows if top - r[0] <= TWIN_SHARE]
    sh, a, m, cs = min(twins, key=lambda r: (abs(len(r[2].city.buildings) - (n or 0)), -r[0]))
    pts = F.points(m)
    pr = []
    for it, c in zip(items, cs):
        if c:
            j = min(c, key=lambda j: 0 if c[j] == "p" else 1)
            pr.append((it[1] if c[j] == "p" else it[2], pts[j][:2]))
    fit = F._fit(pr, math.radians(a))
    if fit is None:
        return None, "too few pairs on %s" % F._short(m)
    if fit[3] > F.MAPFP_ROT_REST_M:
        return None, "rigid fit of %s rests %.1f m" % (F._short(m), fit[3])
    xf = F.to_battle(fit)
    if math.hypot(xf[1], xf[2]) > F.MAPFP_ROT_MAX_OFF_M:
        return None, "rigid fit of %s moves it by %.0f m" % (F._short(m), math.hypot(xf[1], xf[2]))
    return m, fit, sh, len({id(r[2]) for r in twins})
