"""twai_terrainmap.py - TR1a (Plan_TR.md section 5, owner 25.11.): one terrain interface for the tactician, every level.

The tactician, the power and forecast code and the briefing ask one object, tac.__dict__["tr1"] (BattleTerrain):
  height(x, z) metres, slope(x, z) rise over run, steep / cliff (twai_mapfiles.STEEP_SLOPE, CLIFF_SLOPE),
  ground(x, z) ground type name of the db table ground_types (forest, grass, road, shallow_water, deep_water, ...),
  forest, water(x, z) "none" | "ford" | "deep", road, house, blocked, passable, crossings() (for RIV1).
  None means unknown: every caller then behaves as before TR1.
Sources, best first (the active one is logged as "TR1: terrain source ..."):
  1. game: the TR0 game file grid (twai_mapfiles.TileTerrain) matched to the battle. The match is not solved yet (owner
     test T1, Plan_TR section 4); the fit will attach it as tac.tr1_game = (tile, frame), frame {"x0", "z0" (game
     position of sample 0, 0), "rot" (degrees the sample x axis is turned counterclockwise from game +x), "cell"
     (metres per sample), "dh" (height offset), "mirror"}. TERR2a (twai_battlemap) attaches the game's battle
     height map there (heights only; Claude's ground types are kept with it).
  2. vision: Claude's map from the preview (twai_terrain.py, twai_maps/*_terrain.json), levels 2 and 3, once the
     commander has read and calibrated it (twai_terrain.LAST_MAP, the same frame as Claude's text). Height levels 0 to 9
     are turned into metres by a fit against the live heights (else VISION_LEVEL_M per level, a guess).
  3. live: the bridge height h= of every visible unit (u["alt"], both sides), one mean per LIVE_CELL_M cell. Heights
     only where units stood; no ground types. Always kept; it fills heights the other sources lack.
Also here: the ground effects and the height rules of the active load order, read once per battle (effects(tac)), and
the T1 height log twai_heights_log.txt (tick, id, x, z, alt of all units, the data owner test T1 needs).
Switch TR1_ON (all of TR1: twai_terrainmap, twai_groundfx, twai_terraintac). Off: nothing is built, every hook is
skipped. Never raises (one "TR1 error: ..." log line). No import of twai_tactics.
"""
import math
import os
import sys

import twai_battlemap as BM   # TERR2a: game battle map heights (switch BM.TERR2_ON)
import twai_mapfiles as M

TR1_ON = True            # TR1 (owner 25.11.: terrain tactics on every level; owner wish: every new switch on)

LIVE_CELL_M = 20.0       # live height store: one mean height per cell of this size
LIVE_R_M = 60.0          # a live height needs a sample cell within this radius (inverse distance weights)
LIVE_SLOPE_R_M = 80.0    # live slope: plane fit over the sample cells within this radius (at least 3)
VISION_LEVEL_M = 3.0     # guessed metres per height level of the vision grid when the live fit fails
VISION_FIT_MIN = 4       # live sample cells on the vision grid needed for the level fit
VISION_FIT_S = 20        # refit the levels at most this often (game seconds)
HEIGHT_LOG = "twai_heights_log.txt"
HEIGHT_LOG_EVERY_S = 2   # T1 log: a unit again after this many seconds when it moved HEIGHT_LOG_MOVE_M ...
HEIGHT_LOG_MOVE_M = 5.0
HEIGHT_LOG_STILL_S = 30  # ... or after this many seconds anyway
HEIGHT_LOG_MAX = 200000  # lines per battle at most
HEIGHT_KEYS = ("height", "hill")   # kv rows of _kv_rules and _kv_morale read for the height advantage

VISION_GROUND = {"T": "forest", "R": "road", "S": "road", "D": "road", "W": "deep_water", "F": "shallow_water",
                 ".": "grass", "G": "grass", "P": "grass"}
VISION_BLOCKED = "#HM"   # cliffs or impassable, buildings, walls


def _err(tac, e):
    if not tac.__dict__.get("_tr1_err"):
        tac.__dict__["_tr1_err"] = True
        try:
            tac.log("TR1 error: %s: %s (terrain unknown, behaviour as before TR1)" % (type(e).__name__, e))
        except Exception:  # noqa
            pass


# ---------------------------------------------------------------- 3. live heights

class LiveHeights:
    """Mean bridge height per LIVE_CELL_M cell from all unit samples."""

    def __init__(self, cell=LIVE_CELL_M):
        self.cell = cell
        self.cells = {}   # (i, j) -> [sum, n]

    def add(self, x, z, h):
        k = (int(math.floor(x / self.cell)), int(math.floor(z / self.cell)))
        c = self.cells.setdefault(k, [0.0, 0])
        c[0] += h
        c[1] += 1

    @property
    def n(self):
        return len(self.cells)

    def _near(self, x, z, r):
        k = int(math.ceil(r / self.cell))
        ci, cj = int(math.floor(x / self.cell)), int(math.floor(z / self.cell))
        out = []
        for i in range(ci - k, ci + k + 1):
            for j in range(cj - k, cj + k + 1):
                c = self.cells.get((i, j))
                if c:
                    px, pz = (i + 0.5) * self.cell, (j + 0.5) * self.cell
                    d = math.hypot(px - x, pz - z)
                    if d <= r:
                        out.append((px, pz, c[0] / c[1], d))
        return out

    def samples(self):
        return [((i + 0.5) * self.cell, (j + 0.5) * self.cell, c[0] / c[1]) for (i, j), c in self.cells.items()]

    def height(self, x, z, r=LIVE_R_M):
        pts = self._near(x, z, r)
        if not pts:
            return None
        w = [1.0 / max(1.0, d) ** 2 for _x, _z, _h, d in pts]
        return sum(wi * p[2] for wi, p in zip(w, pts)) / sum(w)

    def slope(self, x, z, r=LIVE_SLOPE_R_M):
        """Gradient of a least squares plane through the cells within r (None: fewer than 3 or all on one line)."""
        pts = self._near(x, z, r)
        if len(pts) < 3:
            return None
        n = float(len(pts))
        mx, mz, mh = (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n)
        sxx = sum((p[0] - mx) ** 2 for p in pts)
        szz = sum((p[1] - mz) ** 2 for p in pts)
        sxz = sum((p[0] - mx) * (p[1] - mz) for p in pts)
        sxh = sum((p[0] - mx) * (p[2] - mh) for p in pts)
        szh = sum((p[1] - mz) * (p[2] - mh) for p in pts)
        det = sxx * szz - sxz * sxz
        if det < 1e-6 * max(1.0, sxx * szz):
            return None
        a = (sxh * szz - szh * sxz) / det
        b = (szh * sxx - sxh * sxz) / det
        return math.hypot(a, b)


# ---------------------------------------------------------------- 2. vision grid (Claude's preview map)

class VisionSource:
    name = "vision"

    def __init__(self, ter, frame):
        self.ter, self.frame = ter, frame
        self.rows = ter.get("terrain") or []
        self.lev = ter.get("heights") or []
        self.cell_m = max(1.0, float(frame.cell_m))
        self.level_m, self.base = VISION_LEVEL_M, 0.0
        self.fit_n, self.fit_t, self.fitted = -1, None, False

    def _rc(self, x, z):
        r, c = self.frame.to_cell(x, z)
        r, c = int(round(r)), int(round(c))
        if 0 <= r < len(self.rows) and 0 <= c < len(self.rows[r]):
            return r, c
        return None

    def char(self, x, z):
        rc = self._rc(x, z)
        return None if rc is None else self.rows[rc[0]][rc[1]]

    def level(self, r, c):
        if r < 0 or c < 0:
            return None   # no wrap round to the far edge of the grid
        try:
            return int(self.lev[r][c])
        except (IndexError, ValueError):
            return None

    def fit(self, live, now=None):
        """Metres per level and base height from the live samples on the grid (least squares, slope 0.5 to 30 m)."""
        if live.n == self.fit_n or (now is not None and self.fit_t is not None and now - self.fit_t < VISION_FIT_S):
            return
        self.fit_n, self.fit_t = live.n, now
        pts = []
        for x, z, h in live.samples():
            rc = self._rc(x, z)
            lv = self.level(*rc) if rc else None
            if lv is not None:
                pts.append((lv, h))
        if not pts:
            return
        n = float(len(pts))
        ml, mh = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
        sll = sum((p[0] - ml) ** 2 for p in pts)
        if len(pts) >= VISION_FIT_MIN and sll > 0.5:
            b = sum((p[0] - ml) * (p[1] - mh) for p in pts) / sll
            if 0.5 <= b <= 30.0:
                self.level_m, self.fitted = b, True
        self.base = mh - self.level_m * ml

    def height(self, x, z):
        rc = self._rc(x, z)
        lv = self.level(*rc) if rc else None
        return None if lv is None else self.base + self.level_m * lv

    def slope(self, x, z):
        rc = self._rc(x, z)
        if rc is None:
            return None
        if self.rows[rc[0]][rc[1]] == "#":
            return M.CLIFF_SLOPE
        lv = self.level(*rc)
        if lv is None:
            return None
        diffs = [abs(lv - o) for o in (self.level(rc[0] + dr, rc[1] + dc) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                                       if 0 <= rc[0] + dr < len(self.lev)) if o is not None]
        return (max(diffs) * self.level_m / self.cell_m) if diffs else 0.0

    def ground(self, x, z):
        return VISION_GROUND.get(self.char(x, z))

    def water(self, x, z):
        ch = self.char(x, z)
        return None if ch is None else ("deep" if ch == "W" else "ford" if ch == "F" else "none")

    def house(self, x, z):
        ch = self.char(x, z)
        return None if ch is None else ch == "H"

    def blocked(self, x, z):
        ch = self.char(x, z)
        return None if ch is None else ch in VISION_BLOCKED

    def bounds(self):
        n = len(self.rows)
        pts = [self.frame.to_game(r, c) for r, c in ((-0.5, -0.5), (-0.5, n - 0.5), (n - 0.5, -0.5), (n - 0.5, n - 0.5))]
        return min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)

    def crossings(self):
        out = []
        for c in self.ter.get("crossings") or []:
            try:
                x, z = self.frame.to_game(c["cell"][0], c["cell"][1])
                out.append({"pos": (x, z), "kind": "bridge" if c.get("kind") == "bridge" else "ford",
                            "width": self.cell_m})
            except (KeyError, TypeError, IndexError):
                continue
        return out


# ---------------------------------------------------------------- 1. game file grid (TR0), matched by the T1 fit

class GameSource:
    name = "game"

    def __init__(self, tile, frame, eff=None):
        self.t, self.f, self.eff = tile, dict(frame or {}), eff
        self.cell = float(self.f.get("cell") or tile.cell)
        a = math.radians(float(self.f.get("rot") or 0.0))
        self.ca, self.sa = math.cos(a), math.sin(a)
        self.x0, self.z0 = float(self.f.get("x0") or 0.0), float(self.f.get("z0") or 0.0)
        self.dh, self.mirror = float(self.f.get("dh") or 0.0), bool(self.f.get("mirror"))

    def _i(self, x, z):
        dx, dz = x - self.x0, z - self.z0
        lx, lz = dx * self.ca + dz * self.sa, -dx * self.sa + dz * self.ca
        ix, iy = int(math.floor(lx / self.cell)), int(math.floor((lz if self.mirror else -lz) / self.cell))
        if 0 <= ix < self.t.w and 0 <= iy < self.t.h:
            return ix, iy, iy * self.t.w + ix
        return None

    def height(self, x, z):
        p = self._i(x, z)
        return None if p is None else self.t.height.vals[p[2]] + self.dh

    def slope(self, x, z):
        p = self._i(x, z)
        return None if p is None else self.t.slope[p[2]] * self.t.cell / self.cell

    def ground(self, x, z):
        p = self._i(x, z)
        if p is None or self.t.ground is None:
            return None
        if self.t.water_class(p[2]) == 2:
            return "deep_water"
        return M.ground_names(self.eff, self.t.ground_at(p[0], p[1]), self.t.depth[p[2]])

    def water(self, x, z):
        p = self._i(x, z)
        return None if p is None else ("none", "ford", "deep")[self.t.water_class(p[2])]

    def house(self, x, z):
        return None   # building_list is not decoded (TR0); blocked outlines stand in

    def blocked(self, x, z):
        p = self._i(x, z)
        return None if p is None else bool(self.t.blocked[p[2]])

    def _to_game(self, ix, iy):
        """Game (x, z) of sample coordinates (ix, iy): the inverse of _i."""
        lx, lz = ix * self.cell, (iy if self.mirror else -iy) * self.cell
        return self.x0 + lx * self.ca - lz * self.sa, self.z0 + lx * self.sa + lz * self.ca

    def bounds(self):
        pts = [self._to_game(ix, iy) for ix, iy in ((0, 0), (self.t.w, 0), (0, self.t.h), (self.t.w, self.t.h))]
        return min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)

    def crossings(self):
        """RIV1 input: clusters of ford samples (coarse 8 x 8 cells with shallow water), centre and width."""
        out = []
        for c in self.t.coarse(8):
            if c["shallow"] > 0.2:
                out.append({"pos": self._to_game((c["x"] + 0.5) * 8, (c["y"] + 0.5) * 8), "kind": "ford",
                            "width": 8 * self.cell})
        return out


# ---------------------------------------------------------------- the interface

class BattleTerrain:
    """One terrain for the battle: the best source plus the live heights (see the module text)."""

    def __init__(self):
        self.live = LiveHeights()
        self.src = None
        self.name, self.why = "live", "start"

    def height(self, x, z):
        h = self.src.height(x, z) if self.src is not None else None
        return h if h is not None else self.live.height(x, z)

    def slope(self, x, z):
        s = self.src.slope(x, z) if self.src is not None else None
        return s if s is not None else self.live.slope(x, z)

    def steep(self, x, z):
        s = self.slope(x, z)
        return None if s is None else s >= M.STEEP_SLOPE

    def cliff(self, x, z):
        s = self.slope(x, z)
        return None if s is None else s >= M.CLIFF_SLOPE

    def _q(self, fn, x, z):
        return getattr(self.src, fn)(x, z) if self.src is not None else None

    def ground(self, x, z):
        return self._q("ground", x, z)

    def forest(self, x, z):
        g = self.ground(x, z)
        return None if g is None else g == "forest"

    def water(self, x, z):
        return self._q("water", x, z)

    def road(self, x, z):
        g = self.ground(x, z)
        return None if g is None else g == "road"

    def house(self, x, z):
        return self._q("house", x, z)

    def blocked(self, x, z):
        return self._q("blocked", x, z)

    def features(self):
        """True when the source knows ground, water and obstacles (game or vision), not only heights."""
        return self.src is not None

    def passable(self, x, z):
        """False on a cliff, in deep water, on blocked ground or in houses; True otherwise (also when unknown)."""
        if self.water(x, z) == "deep" or self.blocked(x, z) or self.house(x, z):
            return False
        if self.src is not None and self.cliff(x, z):
            return False
        return True

    def bounds(self):
        return self.src.bounds() if self.src is not None else None

    def crossings(self):
        return self.src.crossings() if self.src is not None else []


def terrain(tac):
    """The battle terrain of this tactician (None with the switch off)."""
    if not TR1_ON:
        return None
    bt = tac.__dict__.get("tr1")
    if bt is None:
        bt = tac.__dict__["tr1"] = BattleTerrain()
    return bt


def _field(tac):
    """Field-like battle: no city model, no siege (twai_engineposture.is_field)."""
    if getattr(tac, "city", None) is not None:
        return False
    try:
        import twai_engineposture as PS
        return PS.is_field(tac)
    except Exception:  # noqa
        return True


def _vision(tac):
    """(ter, frame) of Claude's calibrated map for this battle, else None (twai_terrain.LAST_MAP)."""
    tm = sys.modules.get("twai_terrain")
    if tm is None or getattr(tac, "map_bounds", None) is None:
        return None
    m = (getattr(tm, "LAST_MAP", None) or {}).get(getattr(tac, "game_dir", None))
    if not m:
        return None
    try:
        b = tm.bounds(m[0], m[1])
        if max(abs(p - q) for p, q in zip(b, tac.map_bounds)) > 1.0:
            return None   # the commander took another map (city) or none of this battle
    except Exception:  # noqa
        return None
    return m


def update(tac, st):
    """Every tick (hook after the start of Tactician.step): live heights, source choice, T1 height log."""
    if not TR1_ON:
        return
    try:
        _update(tac, st)
    except Exception as e:  # noqa
        _err(tac, e)


def _update(tac, st):
    bt = terrain(tac)
    now = st.get("tick") or 0
    for u in st.get("units") or ():
        if u.get("alt") is None or u.get("kind") == "ship" or (u.get("men") or 0) <= 0 or u.get("visible") is False:
            continue
        bt.live.add(u["x"], u["z"], u["alt"])
    _height_log(tac, st, now)
    src, why = None, "live heights of the units only"
    if not _field(tac):
        why = "no field battle (siege or settlement map): live heights only"
    else:
        if BM.TERR2_ON:   # TERR2a: the game's battle height map as tac.tr1_game (twai_battlemap)
            BM.update(tac, st)
        g = tac.__dict__.get("tr1_game")
        if g:
            if not isinstance(bt.src, GameSource) or bt.src.t is not g[0]:
                bt.src = None
            src = bt.src or GameSource(g[0], g[1], effects(tac))
            why = "game map files matched to the battle (T1 frame)"
            if BM.TERR2_ON and getattr(g[0], "terr2", None):   # TERR2a: Claude's ground stays with the map heights
                src, why = BM.source(tac, src, _vision(tac))
        else:
            v = _vision(tac)
            if v:
                if not isinstance(bt.src, VisionSource) or bt.src.ter is not v[0]:
                    bt.src = None
                src = bt.src or VisionSource(v[0], v[1])
                src.fit(bt.live, now)
                why = "Claude's map of the preview, %s" % ("%.1f m per height level (fit)" % src.level_m
                                                           if src.fitted else "%.0f m per height level (guess)"
                                                           % src.level_m)
            else:
                why = "live heights of the units only (game map frame not matched yet, owner test T1; no Claude map)"
    bt.src = src
    name = src.name if src is not None else "live"
    if name != bt.name or bt.why == "start":
        tac.log("TR1: terrain source %s (%s)" % (name, why))
    bt.name, bt.why = name, why


def _height_log(tac, st, now):
    """T1 data (Plan_TR section 4): (tick, id, x, z, alt) of all units, both sides, to twai_heights_log.txt."""
    gd = getattr(tac, "game_dir", None)
    if not gd:
        return
    s = tac.__dict__.setdefault("_tr1_hlog", {"last": {}, "n": 0})
    if s["n"] >= HEIGHT_LOG_MAX:
        return
    out = []
    for u in st.get("units") or ():
        if u.get("alt") is None or u.get("kind") == "ship":
            continue
        last = s["last"].get(u["id"])
        if last is not None:
            dt = now - last[0]
            if dt < HEIGHT_LOG_EVERY_S or (dt < HEIGHT_LOG_STILL_S and math.hypot(u["x"] - last[1], u["z"] - last[2])
                                           < HEIGHT_LOG_MOVE_M):
                continue
        s["last"][u["id"]] = (now, u["x"], u["z"])
        out.append("%s %s %.1f %.1f %.2f\n" % (now, u["id"], u["x"], u["z"], u["alt"]))
    if not out:
        return
    try:
        with open(os.path.join(gd, HEIGHT_LOG), "a", encoding="utf-8") as f:
            if s["n"] == 0:
                f.write("# TR1 height log (owner test T1): tick id x z alt, all units, both sides\n")
            f.writelines(out)
        s["n"] += len(out)
    except OSError:
        s["n"] = HEIGHT_LOG_MAX


# ---------------------------------------------------------------- ground effects and height rules of the load order

_RULES = {}   # game folder -> (signature, {kv key: value})


def height_rules(game_dir):
    """kv rows about height of the active load order (_kv_rules, _kv_morale; highest pack first), cached in memory:
    e.g. melee_height_damage_modifier_max_coefficient 0.1 (DeI) or 0.3 (vanilla). {} when nothing is readable."""
    try:
        packs = M.active_db_packs(game_dir)
        if not packs:
            return {}
        sig = M._signature(packs, M.read_used_mods(game_dir)[2])
        hit = _RULES.get(game_dir)
        if hit and hit[0] == sig:
            return hit[1]
        import twai_db as TD
        schema = TD.load_schema(M.schema_path(game_dir))
        out = {}
        for t in ("_kv_rules_tables", "_kv_morale_tables"):
            src = []
            for n, p in packs:
                files = {inner.rsplit("\\", 1)[-1]: M.read_pack_file(p, inner) for inner in M.pack_files(p, "db\\%s\\" % t)}
                if files:
                    src.append((n, files))
            for r in (M.merge_rows(src, t, schema) if src else []):
                k = str(r.get("key") or "")
                if any(w in k for w in HEIGHT_KEYS) and k not in out:
                    out[k] = r.get("value")
                    out.setdefault("_from", {})[k] = r.get("_pack")
        _RULES[game_dir] = (sig, out)
        return out
    except Exception:  # noqa
        return {}


def effects(tac):
    """Ground effects (twai_mapfiles.ground_effects) plus "height" (height_rules) of the active load order, read once per
    battle; None without a game folder. A test may set tac._tr1_eff itself."""
    if not TR1_ON:
        return None
    if "_tr1_eff" in tac.__dict__:
        return tac.__dict__["_tr1_eff"]
    eff = None
    gd = getattr(tac, "game_dir", None)
    if gd:
        try:
            e = M.ground_effects(gd)
            if e:
                eff = dict(e)
                eff["height"] = height_rules(gd)
        except Exception as ex:  # noqa
            _err(tac, ex)
    tac.__dict__["_tr1_eff"] = eff
    if eff:
        st_ = eff.get("stat") or {}
        combat = sorted({k for g in st_.values() for k in g if k != "stat_speed"})
        tac.log("TR1: ground effects of the load order (%s): forest speed %s, cavalry in forest %s, combat stats per "
                "ground %s; height rules %s" % (
                    ", ".join((eff.get("from") or {}).get("ground_type_to_stat_effects") or ["?"]),
                    M.ground_factor(eff, "forest"), M.move_factor(eff, "cavalry", "forest"),
                    ", ".join(combat) or "none", ", ".join("%s %s" % (k, v) for k, v in sorted(
                        (eff.get("height") or {}).items()) if k != "_from") or "none"))
        import twai_groundall as GA
        GA.log_once(tac, eff)   # GRD2: every ground stat, group, immunity and kv ground rule, once per battle
    return eff
