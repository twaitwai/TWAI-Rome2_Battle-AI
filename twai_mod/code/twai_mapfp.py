"""twai_mapfp.py - the village map from the game's buildings (VIL1 fix 15.12., owner: get the map from the game instead of
guessing): the building fingerprint the Lua bridge writes against the map dump.

Why (owner game test 20261214_005304, battle 1): VIL1 guessed the map from unit positions and movement. Many minor maps share a
ground plan (greek_minor_port_c and roman_minor_port_b, roman_minor_port_a and greek_minor_port_d, greek_minor_city_pergamon and
greek_minor_city_a share 93 to 97 % of their building places), the guess was wrong and the landing used a wrong map.

Bridge (twai_battle4f.lua, section "VIL1 fix mapfp"): once per battle from tick 2 it writes twai_buildings_map.txt into the
exchange folder (where twai_state.txt is): "pending" at load, then
    count=<bm:buildings():count()>
    getters=<the item getters it found: name position central_position>
    b=<k>,<px>,<pz>,<cx>,<cz>,<name>    (a sample of at most 150 items spread over 1..count; p = position, c = central_position,
                                         x east and z north as the unit positions; "nil" when a getter gave nothing)
    end=<number of b lines>
or "off=<why>". Item k of bm:buildings() is entry k - 1 of the map's building_list (Z13s, test 6: item(1) = object 0).

Match (match): every map of the dump against the sample, map points by twai_stadt.to_game (the hint map transform), within
MAPFP_TOL_M and with the same key when the bridge gave names, through the point that fits better (position or central_position):
  index way: item k against building k - 1 - shift, shift within MAPFP_SHIFT (objects the game may put before the list). Two maps
             with the same ground plan list their buildings in another order (at most 4 % of the sample agree), so this way
             tells them apart;
  pair way:  neighbour items of the sample keep their index gap on the map (a few objects left out or added anywhere in the
             list; maps with the same ground plan: at most 5 % of the pairs);
  set way:   item against the nearest building of the map, order ignored (last fallback; same ground plan maps reach 70 to
             97 %, so it decides only with a clear lead).
The first way in this order whose best map holds MAPFP_MIN and leads the next map by MAPFP_MARGIN wins; else no match (two
maps equal or nothing fits). With no match the line also names the best rigid fit
(rotation and offset by least squares over the index pairs of the map whose keys agree best) so a rotated placement shows up.
VIL1 fix 15.12. (owner test 20261214_160005, switch VIL1_MAPROT_ON): when the three ways fail,
  tie way:    maps of the same ground plan (set way within MAPFP_MARGIN of the best, all at MAPFP_MIN) are told apart by the
              index way (order and keys) with a lead of MAPFP_MARGIN and by the building count (battle 3: roman_minor_port_b
              by place 100 %, greek_minor_port_c 97 %, by index 53 % against 2 %, count 2766 against 2762 / 2872);
  turned map: the game may place a tile turned (battle 1: barbarian_minor_port_b by 180 degrees). The map whose keys agree
              best by index (MAPFP_ROT_KEYS, lead MAPFP_MARGIN; without names the smallest rigid rest) gets its rigid fit
              (fitted angle and 0 / 90 / 180 / 270 degrees, rest under MAPFP_ROT_REST_M, offset under MAPFP_ROT_MAX_OFF_M);
              the sample moved back by that fit must then pass the ways above for the same map. The answer is the turned
              village model (twai_village VillageModel.turned, angle and offset in battle coordinates), the line says
              "<map> turned by <a> deg, offset (<x>, <z>) m".

Hook: twai_village._loader asks match() before choose(); a match is VIL1's pick with sure "buildings" (decisive: twai_mapgate
lets it pass even when the main building family disagrees, and logs that). No file, no match or a tie: everything as before.
Switch VIL1_MAPFP_ON (default ON). Log "VIL1 map from the game: <map> (<n> of <m> buildings matched)" or "VIL1 map from the
game: no match (<reason>)". Never raises.
"""
import math
import os
import time

VIL1_MAPFP_ON = True     # fix 15.12.: off = no fingerprint read, VIL1 picks as before
MAPFP_FILE = "twai_buildings_map.txt"
MAPFP_TOL_M = 2.0        # guessed: metres between a live building and its map building (gates calibrated under 1 m)
MAPFP_MIN = 0.8          # guessed: share of the sample on the map's buildings
MAPFP_MARGIN = 0.3       # guessed: lead over the next map (same ground plan maps: 0.04 by index, up to 0.96 by set)
MAPFP_SHIFT = 5          # guessed: items the game may put before the map's building_list
MAPFP_GAP_SLACK = 3      # guessed: index slack of the pair way between two neighbour items of the sample
MAPFP_DRIFT = 10         # guessed: the pair way allows item k on building k - 1 +- (MAPFP_DRIFT + MAPFP_DRIFT_SHARE * k)
MAPFP_DRIFT_SHARE = 0.05  # guessed: up to 5 % of the list left out or added before item k
MAPFP_MIN_ITEMS = 20     # fewer sample lines: no settlement map (field battles have 1 to 7 buildings)
MAPFP_WAIT_S = 10.0      # the loader waits so long for a file that is still "pending"
MAPFP_MAX_AGE_S = 1800.0  # an older file is from another battle
CELL = 4.0
LBL = "VIL1 map from the game: "
VIL1_MAPROT_ON = True    # VIL1 fix 15.12.: tie way and turned maps (off = old: neither, twai_village.load ignores a transform)
MAPFP_ROT_KEYS = 0.9     # guessed: a turned map needs this share of the sampled keys to agree by index (battle 1: 100 %)
MAPFP_ROT_REST_M = 3.0   # guessed: rms rest of the rigid fit of a turned map (battle 1: 0.0 m)
MAPFP_ROT_MAX_OFF_M = 30.0  # guessed: the game turns a tile about its centre (battle 1: 1 m); a larger offset is no turned map
MAPFP_ROT_SNAP_DEG = 3.0  # a fitted angle this close to a right angle is the right angle
MAPFP_TIE_COUNT = 0.02   # guessed: tie way: the battle's building count within 2 % of the map's (battles 1 and 3: 4 more)

_PTS = {}   # (tile, size, xf) -> [(x, z, key)] in building_list order
_GRID = {}  # (tile, size, xf) -> {cell: [(x, z, key)]}


def _num(s):
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def parse(text):
    """The file text as {"count", "getters", "items": [(k, p, c, name)]} or a reason text (pending, off, no end line)."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return "the file is empty"
    if lines[0].startswith("off"):
        return "the bridge part is off (%s)" % lines[0][4:].strip()
    if lines[0] == "pending" and len(lines) == 1:
        return "pending"
    out = {"count": None, "getters": [], "items": [], "end": None}
    for ln in lines:
        if ln.startswith("count="):
            c = _num(ln[6:])
            out["count"] = int(c) if c is not None else None
        elif ln.startswith("getters="):
            out["getters"] = ln[8:].split()
        elif ln.startswith("end="):
            out["end"] = ln[4:]
        elif ln.startswith("b="):
            f = ln[2:].split(",")
            if len(f) < 5:
                continue
            k = _num(f[0])
            px, pz, cx, cz = (_num(v) for v in f[1:5])
            name = f[5] if len(f) > 5 and f[5] not in ("", "nil") else None
            if k is None:
                continue
            p = (px, pz) if px is not None and pz is not None else None
            c = (cx, cz) if cx is not None and cz is not None else None
            if p or c:
                out["items"].append((int(k), p, c, name))
    if out["end"] is None:
        return "the file has no end line (the bridge is still writing it)"
    import twai_attmaps as AM   # CITY-ATT: Attila bridge filler lines out (Rome II: unchanged)
    out["items"] = AM.drop_repeats(out["items"])
    return out


def _path(gd):
    return os.path.join(gd, MAPFP_FILE) if gd else None


def read(gd, wait_s=0.0, now=None):
    """The fingerprint of this battle from the exchange folder gd, or a reason text. Waits up to wait_s while it is pending."""
    p = _path(gd)
    if not p or not os.path.exists(p):
        return "no %s (the bridge of the pack is older than this fix)" % MAPFP_FILE
    t0 = time.time()
    while True:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                r = parse(f.read())
        except OSError as ex:
            r = "%s not readable (%s)" % (MAPFP_FILE, type(ex).__name__)
        waiting = r == "pending" or (isinstance(r, str) and r.startswith("the file has no end"))
        if not waiting or time.time() - t0 >= wait_s:
            break
        time.sleep(0.2)
    if r == "pending":
        return "the bridge has not written it after %.0f s" % wait_s
    if isinstance(r, str):
        return r
    try:
        mt = os.path.getmtime(p)
        pb = os.path.join(gd, "twai_prebattle.txt")
        if os.path.exists(pb) and mt < os.path.getmtime(pb) - 5:
            return "%s is older than twai_prebattle.txt (another battle)" % MAPFP_FILE
        if (now if now is not None else time.time()) - mt > MAPFP_MAX_AGE_S:
            return "%s is %.0f min old (another battle)" % (MAPFP_FILE, ((now or time.time()) - mt) / 60)
    except OSError:
        pass
    return r


def _short(m):
    return str(getattr(m, "tile", "?")).replace("\\", "/").split("/")[-1]


def points(m):
    """[(x, z, key)] of the map's building_list in game coordinates (twai_stadt.to_game), cached."""
    key = (m.tile, m.size, getattr(m, "xf", None))
    if key not in _PTS:
        import twai_stadt as S
        _PTS[key] = [(lambda g: (g[0], g[1], b.get("key")))(S.to_game(b["x"], b["y"])) for b in m.city.buildings]
    return _PTS[key]


def _grid(m):
    key = (m.tile, m.size, getattr(m, "xf", None))
    if key not in _GRID:
        g = {}
        for j, (x, z, k) in enumerate(points(m)):
            g.setdefault((int(math.floor(x / CELL)), int(math.floor(z / CELL))), []).append((x, z, k, j))
        _GRID[key] = g
    return _GRID[key]


def _near(a, x, z, tol):
    return a is not None and (a[0] - x) ** 2 + (a[1] - z) ** 2 <= tol * tol


def _hit(item, x, z, key, tol):
    """Which live point of the item sits on the map point (x, z, key): "p", "c" or None (names must agree when given)."""
    _k, p, c, name = item
    if name is not None and key is not None and name != key:
        return None
    if _near(p, x, z, tol):
        return "p"
    if _near(c, x, z, tol):
        return "c"
    return None


def score_index(m, items, tol=MAPFP_TOL_M, shift=MAPFP_SHIFT):
    """(share, shift, via) of the index way: item k against building k - 1 - shift, the best shift."""
    pts = points(m)
    best = (0.0, 0, "-")
    for s in range(0, shift + 1):
        hp = hc = 0
        for it in items:
            j = it[0] - 1 - s
            if 0 <= j < len(pts):
                h = _hit(it, *pts[j], tol=tol)
                hp += h == "p"
                hc += h == "c"
        sh = (hp + hc) / float(len(items))
        if sh > best[0]:
            best = (sh, s, "position" if hp >= hc else "central_position")
    return best


def _cands(m, it, tol):
    """{map index j: "p" or "c"} of every building of m that the item sits on (order ignored)."""
    g, out = _grid(m), {}
    for a in (it[1], it[2]):
        if a is None:
            continue
        cx, cz = int(math.floor(a[0] / CELL)), int(math.floor(a[1] / CELL))
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                for x, z, k, j in g.get((cx + dx, cz + dz), ()):
                    h = _hit(it, x, z, k, tol)
                    if h and j not in out:
                        out[j] = h
    return out


def score_set(m, items, tol=MAPFP_TOL_M, cands=None):
    """(share, via) of the set way: item against any building of the map within tol, order ignored."""
    cs = cands or [_cands(m, it, tol) for it in items]
    hp = sum(1 for c in cs if c and "p" in c.values())
    hc = sum(1 for c in cs if c and "p" not in c.values())
    return (hp + hc) / float(len(items)), "position" if hp >= hc else "central_position"


def score_pairs(m, items, tol=MAPFP_TOL_M, cands=None):
    """Share of the pair way: neighbour items k1 < k2 of the sample whose map buildings j1, j2 keep the gap (j2 - j1 = k2 - k1
    within MAPFP_GAP_SLACK + 5 % of the gap) and stay near their own index (MAPFP_DRIFT). Holds when the game leaves out or adds
    a few objects anywhere in the list (the index way needs one shift for the whole list); maps with the same ground plan list
    their buildings in another order or at other indices."""
    cs = cands or [_cands(m, it, tol) for it in items]
    ok = 0
    for i in range(len(items) - 1):
        gap = items[i + 1][0] - items[i][0]
        d = MAPFP_GAP_SLACK + 0.05 * abs(gap)
        dr = MAPFP_DRIFT + MAPFP_DRIFT_SHARE * items[i][0]
        if any(abs((j2 - j1) - gap) <= d and abs(j1 - (items[i][0] - 1)) <= dr for j1 in cs[i] for j2 in cs[i + 1]):
            ok += 1
    return ok / float(max(1, len(items) - 1))


def _pairs(m, items, shift=0, keys=False):
    """[(live point, map point)] of the index way: item k against building k - 1 - shift (keys: only where the names agree)."""
    pts = points(m)
    pr = []
    for it in items:
        j = it[0] - 1 - shift
        a = it[1] or it[2]
        if a is not None and 0 <= j < len(pts) and (not keys or (it[3] is not None and it[3] == pts[j][2])):
            pr.append((a, pts[j][:2]))
    return pr


def _fit(pr, th=None):
    """Least squares rotation th (radians, fitted when None) and offset that move the live points onto the map points:
    (angle deg, dx, dz, rms m, pairs) or None below 3 pairs."""
    if len(pr) < 3:
        return None
    ax = sum(p[0][0] for p in pr) / len(pr)
    az = sum(p[0][1] for p in pr) / len(pr)
    bx = sum(p[1][0] for p in pr) / len(pr)
    bz = sum(p[1][1] for p in pr) / len(pr)
    if th is None:
        sxx = sum((p[0][0] - ax) * (p[1][0] - bx) + (p[0][1] - az) * (p[1][1] - bz) for p in pr)
        sxy = sum((p[0][0] - ax) * (p[1][1] - bz) - (p[0][1] - az) * (p[1][0] - bx) for p in pr)
        th = math.atan2(sxy, sxx)
    ct, sn = math.cos(th), math.sin(th)
    dx, dz = bx - (ct * ax - sn * az), bz - (sn * ax + ct * az)
    se = sum((ct * p[0][0] - sn * p[0][1] + dx - p[1][0]) ** 2 + (sn * p[0][0] + ct * p[0][1] + dz - p[1][1]) ** 2 for p in pr)
    return math.degrees(th), dx, dz, math.sqrt(se / len(pr)), len(pr)


def rigid(m, items, shift=0):
    """Least squares rotation and offset that move the live points (position, else central) onto the map's buildings k - 1 -
    shift: (angle deg, dx, dz, rms m, pairs). The answer to "is the map placed rotated or shifted?"."""
    return _fit(_pairs(m, items, shift))


def _names_agree(m, items, s):
    pts = points(m)
    n = [it for it in items if it[3] is not None and 0 <= it[0] - 1 - s < len(pts)]
    return sum(1 for it in n if pts[it[0] - 1 - s][2] == it[3]) / float(len(n)) if n else 0.0


def _rigid_note(models, items):
    """The best rigid fit over the maps whose keys agree best by index (names given), else over all maps by the smallest rms."""
    named = any(it[3] for it in items)
    rows = []
    for m in models:
        try:
            if named:
                s = max(range(0, MAPFP_SHIFT + 1), key=lambda q: _names_agree(m, items, q))
                rows.append((-_names_agree(m, items, s), 0, m, s))
            else:
                r = rigid(m, items)
                rows.append((0, r[3] if r else 1e9, m, 0))
        except Exception:  # noqa: BLE001
            continue
    if not rows:
        return ""
    rows.sort(key=lambda r: (r[0], r[1]))
    _a, _b, m, s = rows[0]
    r = rigid(m, items, s)
    if not r:
        return ""
    return "; best rigid fit %s: rotation %.0f deg, offset (%.0f, %.0f) m, rest %.1f m over %d pairs%s" % (
        _short(m), r[0], r[1], r[2], r[3], r[4], (", keys agree %.0f %%" % (100 * -rows[0][0])) if named else "")


def _decide(rows):
    """rows [(share, m, info)] best first: the winner when it holds MAPFP_MIN and leads the next by MAPFP_MARGIN, else None."""
    if not rows or rows[0][0] < MAPFP_MIN:
        return None
    nxt = rows[1][0] if len(rows) > 1 else 0.0
    return rows[0] if rows[0][0] - nxt >= MAPFP_MARGIN else None


def _ways(models, items):
    """(idx, prs, st): the rows [(share, m, info)] of the index, pair and set way over all maps, best first."""
    idx, prs, st = [], [], []
    for m in models:
        try:
            si = score_index(m, items)
            cs = [_cands(m, it, MAPFP_TOL_M) for it in items]
            ss = score_set(m, items, cands=cs)
            sp = score_pairs(m, items, cands=cs)
        except Exception:  # noqa: BLE001
            continue
        idx.append((si[0], m, si))
        prs.append((sp, m, ss))
        st.append((ss[0], m, ss))
    for rows in (idx, prs, st):
        rows.sort(key=lambda r: -r[0])
    return idx, prs, st


def _tie(idx, st, n):
    """VIL1 fix 15.12. (battle 3 of 20261214_160005, roman_minor_port_b by place 100 %, greek_minor_port_c 97 %): maps of the
    same ground plan hold the same places; the order of the list (index way, keys when names come) and the building count
    tell them apart. Among the maps of the set way within MAPFP_MARGIN of the best one: the map that holds MAPFP_MIN, leads
    the others by index by MAPFP_MARGIN and (with a count from the bridge) whose count lies nearest to the battle's, within
    MAPFP_TIE_COUNT. (row of the set way, its index share, the next map's row by index, its index share) or None."""
    if not st or st[0][0] < MAPFP_MIN:
        return None
    tied = [r for r in st if st[0][0] - r[0] < MAPFP_MARGIN]
    if len(tied) < 2:
        return None
    ix = {id(r[1]): r[0] for r in idx}
    tied.sort(key=lambda r: -ix.get(id(r[1]), 0.0))
    w, nx = tied[0], tied[1]
    if w[0] < MAPFP_MIN or ix.get(id(w[1]), 0.0) - ix.get(id(nx[1]), 0.0) < MAPFP_MARGIN:
        return None
    if isinstance(n, (int, float)):
        dw = abs(n - len(points(w[1])))
        if dw > MAPFP_TIE_COUNT * len(points(w[1])) or any(abs(n - len(points(r[1]))) < dw for r in tied[1:]):
            return None
    return w, ix.get(id(w[1]), 0.0), nx, ix.get(id(nx[1]), 0.0)


def _unturn(items, th_deg, dx, dz):
    """The items moved by the rigid fit (map ~ R(th) live + d) into the frame of the unturned map."""
    t = math.radians(th_deg)
    ct, sn = math.cos(t), math.sin(t)

    def f(a):
        return None if a is None else (ct * a[0] - sn * a[1] + dx, sn * a[0] + ct * a[1] + dz)
    return [(k, f(p), f(c), nm) for k, p, c, nm in items]


def _turned(models, items):
    """VIL1 fix 15.12. (battle 1 of 20261214_160005, barbarian_minor_port_b turned by 180 degrees): the turned map of the
    sample. Named items: the map whose keys agree best by index (any turn keeps the order), at least MAPFP_ROT_KEYS and
    MAPFP_MARGIN ahead of the next map; without names the map with the smallest rigid rest. Its rigid fit over the index
    pairs (with names only where the keys agree) is tried at the fitted angle and at 0, 90, 180 and 270 degrees (a right
    angle within MAPFP_ROT_SNAP_DEG or as good is taken); rest under MAPFP_ROT_REST_M, offset under MAPFP_ROT_MAX_OFF_M.
    (m, fit (angle, dx, dz, rms, pairs), keys share) or (None, reason)."""
    named = any(it[3] for it in items)
    rows = []
    for m in models:
        try:
            if named:
                s = max(range(0, MAPFP_SHIFT + 1), key=lambda q: _names_agree(m, items, q))
                rows.append((_names_agree(m, items, s), m, s))
            else:
                r = rigid(m, items)
                rows.append((-(r[3] if r else 1e9), m, 0))
        except Exception:  # noqa: BLE001
            continue
    if not rows:
        return None, "no map"
    rows.sort(key=lambda r: -r[0])
    ka, m, s = rows[0]
    if named and ka < MAPFP_ROT_KEYS:
        return None, "keys agree %.0f %% by index on %s" % (100 * ka, _short(m))
    if named and len(rows) > 1 and ka - rows[1][0] < MAPFP_MARGIN:
        return None, "keys of %s (%.0f %%) do not lead %s (%.0f %%)" % (_short(m), 100 * ka, _short(rows[1][1]), 100 * rows[1][0])
    pr = _pairs(m, items, s, keys=named)
    best = _fit(pr)
    if best is None:
        return None, "too few pairs"
    for a in (0.0, 90.0, 180.0, -90.0):
        r = _fit(pr, math.radians(a))
        dd = abs((best[0] - a + 180.0) % 360.0 - 180.0)
        if r and (dd <= MAPFP_ROT_SNAP_DEG or r[3] <= best[3] + 0.1):
            best = r
            break
    if best[3] > MAPFP_ROT_REST_M:
        return None, "rigid fit of %s rests %.1f m" % (_short(m), best[3])
    xf = to_battle(best)
    if math.hypot(xf[1], xf[2]) > MAPFP_ROT_MAX_OFF_M:
        return None, "rigid fit of %s moves it by %.0f m" % (_short(m), math.hypot(xf[1], xf[2]))
    return m, best, ka if named else None


def to_battle(fit):
    """The battle transform (angle deg, ox, oz) of a rigid fit (map ~ R(th) live + d): battle = R(-th) (map - d)."""
    t = -math.radians(fit[0])
    ct, sn = math.cos(t), math.sin(t)
    a = (math.degrees(t) + 180.0) % 360.0 - 180.0
    a = 180.0 if abs(a + 180.0) < 1e-6 else a
    return a, -(ct * fit[1] - sn * fit[2]), -(sn * fit[1] + ct * fit[2])


def _pick(idx, prs, st, n, nm):
    """(winning row, way text, the rows of that way) of the first way that decides (index, pair, set; VIL1 fix 15.12.: the
    tie way of the same ground plan), else (None, None, None)."""
    w = _decide(idx)
    if w is not None:
        return w, "index way, shift %d, via %s, %s" % (w[2][1], w[2][2], nm), idx
    w = _decide(prs)
    if w is not None:
        return w, "pair way, via %s, %s, %.0f %% of the neighbour pairs keep their gap" % (w[2][1], nm, 100 * w[0]), prs
    w = _decide(st)
    if w is not None:
        return w, "set way, via %s, %s" % (w[2][1], nm), st
    t = _tie(idx, st, n) if VIL1_MAPROT_ON else None
    if t is not None:
        w, iw, nx, inx = t
        return w, "tie way, via %s, %s: same ground plan as %s (by place %.0f / %.0f %%), by index %.0f %% against %.0f %%, " \
                  "count %s against %d / %d" % (w[2][1], nm, _short(nx[1]), 100 * w[0], 100 * nx[0], 100 * iw, 100 * inx, n,
                                                len(points(w[1])), len(points(nx[1]))), \
            [w] + [r for r in st if r is not w]
    return None, None, None


def match(models, gd, wait_s=None):
    """(model, log line) of the battle map from the game's buildings; (None, line) without a unique match; (None, None) with the
    switch off. models: the VillageModels of the dump (twai_village.load). Never raises."""
    if not VIL1_MAPFP_ON:
        return None, None
    try:
        fp = read(gd, MAPFP_WAIT_S if wait_s is None else wait_s)
        if isinstance(fp, str):
            return None, LBL + "no match (%s)" % fp
        items, n = fp["items"], fp.get("count")
        if len(items) < MAPFP_MIN_ITEMS:
            return None, LBL + "no match (%s buildings in the battle, %d in the sample: no settlement map)" % (n, len(items))
        if not models:
            return None, LBL + "no match (no minor map in the dump)"
        idx, prs, st = _ways(models, items)
        nm = "names" if any(it[3] for it in items) else "no names"
        w, way, rows = _pick(idx, prs, st, n, nm)
        turn = None
        if w is None and VIL1_MAPROT_ON:   # VIL1 fix 15.12.: the map placed turned
            tm = _turned(models, items)
            if tm[0] is None:
                turn = "no turned map: %s" % tm[1]
            else:
                m0, fit, ka = tm
                i2, p2, s2 = _ways(models, _unturn(items, *fit[:3]))
                w2, way2, rows2 = _pick(i2, p2, s2, n, nm)
                xf = to_battle(fit)
                same = w2 is not None and w2[1] is m0
                tmod = m0.turned(xf) if same and hasattr(m0, "turned") else None
                if tmod is None or getattr(tmod, "xf", None) is None:
                    turn = "no turned map: %s fits turned by %.0f deg, offset (%.0f, %.0f) m, but %s" % (
                        _short(m0), xf[0], xf[1], xf[2],
                        ("the moved sample names %s" % (_short(w2[1]) if w2 else "no map")) if not same else
                        "that is no turn" if tmod is not None else "the model cannot turn")
                else:
                    w, rows = w2, rows2
                    way = "%s on the turned map; rigid fit rest %.1f m over %d pairs%s" % (
                        way2, fit[3], fit[4], (", keys agree %.0f %%" % (100 * ka)) if ka is not None else "")
                    turn = (tmod, xf)
        if w is None:
            def top(rows):
                return ", ".join("%s %.0f %%" % (_short(r[1]), 100 * r[0]) for r in rows[:2])
            why = "no map holds %.0f %% of the %d buildings with a lead of %.0f %%: by index %s; by pairs %s; by place %s%s%s" % (
                100 * MAPFP_MIN, len(items), 100 * MAPFP_MARGIN, top(idx), top(prs), top(st), _rigid_note(models, items),
                ("; " + turn) if isinstance(turn, str) else "")
            return None, LBL + "no match (%s)" % why
        m = w[1]
        nxt = rows[1] if len(rows) > 1 else None
        hit = int(round((w[0] if way.startswith("index") else w[2][0]) * len(items)))
        name = _short(m)
        if isinstance(turn, tuple):
            m = turn[0]
            name += " turned by %.0f deg, offset (%.0f, %.0f) m" % turn[1]
        cnt = len(points(m))
        return m, LBL + "%s (%d of %d buildings matched, %s; next %s %.0f %%; %s buildings in the battle, %d in the map)" % (
            name, hit, len(items), way, _short(nxt[1]) if nxt else "-", 100 * nxt[0] if nxt else 0, n, cnt)
    except Exception as ex:  # noqa: BLE001
        return None, LBL + "no match (error %s: %s)" % (type(ex).__name__, ex)


def write_file(path, items, count=None, getters="name position central_position"):
    """A fingerprint file as the bridge writes it (tests and tools). items: [(k, p, c, name)]."""
    def f(v):
        return "nil" if v is None else "%.1f" % v
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("count=%s\ngetters=%s\n" % (count if count is not None else len(items), getters))
        for k, p, c, name in items:
            fh.write("b=%d,%s,%s,%s,%s,%s\n" % (k, f(p[0] if p else None), f(p[1] if p else None), f(c[0] if c else None),
                                                f(c[1] if c else None), name or "nil"))
        fh.write("end=%d\n" % len(items))
