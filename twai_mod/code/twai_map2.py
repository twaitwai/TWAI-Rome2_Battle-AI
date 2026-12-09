"""twai_map2.py - MAP2 (owner 07.12.: "TWAI should always see everything"): the TERR2 battle map with the tile
detail heights, and a small frame search before a drop.

Root cause (game tests 20261206_185149, 20261207_114542, 20261207_191928): the TERR2a map took the campaign LF height
map alone. The game's battle ground is LF plus the battle tiles' hf detail (proven in TERR2c to 0.1 m, not wired).
On flat ground near the first test places the detail is about 1 m (rms 1.0 m, attached); on hills it is 10 to 16 m,
so the live check dropped the map (rms 9.2 to 21 m). The frame (centre px, axes, no rotation) was right: with LF + hf
the logged unit heights fit to 0.04 to 0.96 m on every battle whose centre was the battle's own.

Fix: the background load builds one raster of LF + hf (twai_terrground.sample with tile_hf, the TERR2c placement)
over the map plus SEARCH_M on each side; the map is its centre crop (frame unchanged, rot 0). Cells without a tile
(sea, a missing file) keep the LF height. The live check limit is CHECK_RMS_M (3 m) instead of TERR2's 8 m: a true
frame now fits to about 1 m, a centre 128 m off still passed 8 m.
Safety net: when the live check fails, the live cells are scored against the raster for the 8 orientations (4 quarter
turns, with and without a mirror) and shifts of whole cells up to SEARCH_M. The best one is attached as a guess when
its rms is at most GUESS_RMS_M on at least GUESS_MIN_CELLS cells, it is not on the edge of the search and no other
orientation is nearly as good (GAP_RATIO); the map and the TERR2c ground are rebuilt in that frame (the frame dict
stays rot 0, so every TR1 reader and the live check see the same grid; no hint lines on a guess). A guess is checked again every RECHECK_TICKS ticks; with SURE_CELLS cells
under GUESS_RMS_M it is confirmed, over CHECK_RMS_M it is dropped. MX4 and MX5 run once more for the
guessed map (their flags are reset).
Hooks: twai_battlemap.load (raster and map), twai_battlemap._update (rescue before a drop, recheck of a guess).
Switch MAP2_ON (off: LF only, drop as before). Log prefix "MAP2:". Never raises into the tactician.
"""
import math

MAP2_ON = True

CHECK_RMS_M = 3.0       # live check limit with the tile detail (guess: true frames fit to 0.2 to 1.0 m, a centre
                        # 128 m off to 6.6 m, which twai_battlemap.CHECK_RMS_M 8 m let through)
SEARCH_M = 256.0        # shift search radius (m) around the save frame (guess: one tile map pixel)
GUESS_RMS_M = 2.0       # a searched frame is taken at most at this rms (guess: true frames 0.4 to 1.3 m through
                        # the live cells on the 07.12. logs, the best wrong one 2.9 m; the brief's 2.5 m was too close)
GUESS_MIN_CELLS = 6     # ... on at least this many live cells (twai_battlemap.CHECK_MIN_CELLS)
GAP_RATIO = 1.5         # ... and the best other orientation at least this many times worse (guess)
RECHECK_TICKS = 30      # a guessed frame is checked again this often (ticks)
SURE_CELLS = 20         # ... and confirmed with this many live cells under GUESS_RMS_M (guess)
MAX_CELLS = 300         # live cells used by the search (the newest are as good as all)


def _np():
    import numpy as np
    return np


# ---------------------------------------------------------------- raster (background load)

def raster(game_dir, plan, q, u0, v0, half, cell, margin=SEARCH_M):
    """(R, H, hf_share): LF + tile hf heights (m) of n2 x n2 cells, row 0 north, over +-H = half + margin.
    q, u0, v0: an LF window (twai_battlemap.read_window) wide enough for H."""
    import twai_battlemap as BM
    import twai_terrground as TG
    np = _np()
    H = half + margin
    n2 = int(round(2 * H / cell))
    c = (np.arange(n2) + 0.5) * cell - H
    X, Z = np.meshgrid(c, -c)
    R = BM.heights(q, plan["px"], plan["py"], X.ravel(), Z.ravel(), u0, v0)
    share = 0.0
    try:
        PX = plan["px"] + X.ravel() / TG.PX_M
        PY = plan["py"] - Z.ravel() / TG.PX_M
        win, _why = TG.read_window(game_dir, plan["folder"], int(math.floor(PX.min())) - 1,
                                   int(math.floor(PY.min())) - 1, int(math.floor(PX.max())) + 1,
                                   int(math.floor(PY.max())) + 1)
        if win is not None:
            hf, _g = TG.sample(win, PX, PY, TG.tile_hf, TG._img_of(game_dir))
            ok = ~np.isnan(hf)
            R = np.where(ok, R + np.where(ok, hf, 0.0), R)
            share = float(ok.mean())
    except Exception:  # noqa: BLE001  (no tiles: LF only, as before)
        share = 0.0
    return R.reshape(n2, n2), H, share


def transform(x, z, T):
    """Map point (metres from the save centre, x east, z north) of a battle point in frame T = (rot, mir, sx, sz):
    mirror x, then rot quarter turns counter-clockwise, then the shift."""
    rot, mir, sx, sz = T
    x = -x if mir else x
    for _ in range(int(rot) % 4):
        x, z = -z, x
    return x + sx, z + sz


def lookup(R, H, cell, mx, mz):
    """Raster values at map points (nearest cell, as twai_battlemap.map_height); NaN outside."""
    np = _np()
    i = np.floor((np.asarray(mx, float) + H) / cell).astype(int)
    j = np.floor((H - np.asarray(mz, float)) / cell).astype(int)
    n = R.shape[0]
    ok = (i >= 0) & (i < n) & (j >= 0) & (j < n)
    out = np.full(i.shape, np.nan)
    out[ok] = R[j[ok], i[ok]]
    return out


def tile_for(R, H, cell, half, T=(0, 0, 0.0, 0.0)):
    """(tile, frame) of the map (n x n cells over +-half, row 0 north) in frame T."""
    import twai_mapfiles as M
    np = _np()
    n = int(round(2 * half / cell))
    c = (np.arange(n) + 0.5) * cell - half
    X, Z = np.meshgrid(c, -c)
    mx, mz = transform(X.ravel(), Z.ravel(), T)
    hv = lookup(R, H, cell, mx, mz)
    tile = M.TileTerrain(M.Grid(n, n, [float(v) for v in hv], cell), cell=cell)
    return tile, {"x0": -half, "z0": half, "cell": cell, "rot": 0.0, "dh": 0.0}


def build(game_dir, plan, half, cell):
    """Background load: (tile, frame, why). The map with the tile detail; tile.map2 keeps the raster for the search."""
    import twai_battlemap as BM
    margin = SEARCH_M
    w, why = BM.read_window(game_dir, plan["folder"], plan["px"], plan["py"], half + margin)
    if w is None:   # near the map edge: the map without the search margin (the search then finds nothing)
        margin = 0.0
        w, why = BM.read_window(game_dir, plan["folder"], plan["px"], plan["py"], half)
    if w is None:
        return None, None, why
    R, H, share = raster(game_dir, plan, w[0], w[1], w[2], half, cell, margin)
    tile, frame = tile_for(R, H, cell, half)
    tile.map2 = {"R": R, "H": H, "cell": cell, "half": half, "share": share, "pack": w[3], "game_dir": game_dir}
    return tile, frame, ""


# ---------------------------------------------------------------- frame search (tactician side)

def search(R, H, cell, pts):
    """Best frames for live points [(x, z, h)]: list of (rms, n, T) per orientation, best first."""
    np = _np()
    P = np.asarray(pts, float)[-MAX_CELLS:]
    if len(P) == 0:
        return []
    k = int(round(SEARCH_M / cell))
    n = R.shape[0]
    out = []
    for rot in range(4):
        for mir in (0, 1):
            mx, mz = transform(P[:, 0], P[:, 1], (rot, mir, 0.0, 0.0))
            i = np.floor((mx + H) / cell).astype(int)
            j = np.floor((H - mz) / cell).astype(int)
            acc = np.zeros((2 * k + 1, 2 * k + 1))
            cnt = np.zeros((2 * k + 1, 2 * k + 1))
            for ii, jj, h in zip(i, j, P[:, 2]):
                # shift (a, b) cells east and north: raster cell (jj - b, ii + a)
                j0, j1, i0, i1 = jj - k, jj + k + 1, ii - k, ii + k + 1
                if j0 < 0 or i0 < 0 or j1 > n or i1 > n:
                    continue
                sub = R[j0:j1, i0:i1][::-1, :]      # row index = b + k (north shift), column = a + k
                acc += (sub - h) ** 2
                cnt += 1
            if not cnt.max():
                continue
            m = np.where(cnt >= max(1, cnt.max()), acc / np.maximum(cnt, 1), np.inf)
            b, a = np.unravel_index(int(np.argmin(m)), m.shape)
            out.append((math.sqrt(m[b, a]), int(cnt[b, a]), (rot, mir, float((a - k) * cell), float((b - k) * cell))))
    out.sort(key=lambda r: r[0])
    return out


def pick(found):
    """(rms, n, T) of a searched frame that may be attached as a guess, else (None, why)."""
    if not found:
        return None, "no live cell on the search raster"
    best = found[0]
    if best[1] < GUESS_MIN_CELLS:
        return None, "%d live cells (need %d)" % (best[1], GUESS_MIN_CELLS)
    if best[0] > GUESS_RMS_M:
        return None, "best frame rms %.1f m over %.1f m" % (best[0], GUESS_RMS_M)
    if max(abs(best[2][2]), abs(best[2][3])) >= SEARCH_M - 1e-6:
        return None, "best frame at the edge of the search (%.0f m)" % SEARCH_M
    if len(found) > 1 and found[1][0] <= GAP_RATIO * best[0]:
        return None, "two frames fit alike (%.1f m and %.1f m)" % (best[0], found[1][0])
    return best, ""


def _ground(game_dir, plan, tile, frame, T):
    """TERR2c ground on the guessed frame (tile.terr2c), the same sampling as twai_terrground.build."""
    import twai_terrground as TG
    tile.terr2c, tile.terr2c_why = None, "switch off"
    if not TG.TERR2C_ON:
        return
    try:
        np = _np()
        half, cell, n = -float(frame["x0"]), float(frame["cell"]), tile.w
        c = (np.arange(n * TG.SUB) + 0.5) * (cell / TG.SUB) - half
        X, Z = np.meshgrid(c, -c)
        mx, mz = transform(X.ravel(), Z.ravel(), T)
        PX, PY = plan["px"] + mx / TG.PX_M, plan["py"] - mz / TG.PX_M
        win, why = TG.read_window(game_dir, plan["folder"], int(math.floor(PX.min())) - 1,
                                  int(math.floor(PY.min())) - 1, int(math.floor(PX.max())) + 1,
                                  int(math.floor(PY.max())) + 1)
        if win is None:
            tile.terr2c_why = why
            return
        codes, groups = TG.sample(win, PX, PY, TG.tile_codes, TG._img_of(game_dir))
        sub = codes.reshape(n, TG.SUB, n, TG.SUB).transpose(0, 2, 1, 3).reshape(n * n, TG.SUB * TG.SUB)
        tile.terr2c = TG.Layer(TG.vote(sub).tolist(), n, cell, half, {"groups": len(groups), "tiles": [],
                                                                       "folder": plan["folder"]})
        tile.terr2c_why = ""
    except Exception as e:  # noqa: BLE001
        tile.terr2c, tile.terr2c_why = None, "%s: %s" % (type(e).__name__, e)


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _fit(tile, frame, samples):
    import twai_battlemap as BM
    res = [m - h for x, z, h in samples for m in (BM.map_height(tile, frame, x, z),) if m is not None]
    return (math.sqrt(sum(r * r for r in res) / len(res)) if res else None), len(res)


def rescue(tac, d, samples, tick):
    """twai_battlemap._update before a drop: True when a searched frame was attached as a guess."""
    if not MAP2_ON:
        return False
    try:
        old = d.get("map")
        m2 = getattr(old[0], "map2", None) if old else None
        if not m2:
            return False
        found = search(m2["R"], m2["H"], m2["cell"], samples)
        best, why = pick(found)
        if best is None:
            _log(tac, "MAP2: no frame found (%s): map dropped" % why)
            return False
        rms, n, T = best
        tile, frame = tile_for(m2["R"], m2["H"], m2["cell"], m2["half"], T)
        tile.terr2, tile.map2 = dict(getattr(old[0], "terr2", {}) or {}, map2_frame=T), m2
        plan = d.get("plan") or {}
        _ground(m2.get("game_dir"), plan, tile, frame, T)
        tile.hints, tile.hints_why = None, "MAP2 guessed frame: no hint lines"
        tac.tr1_game = (tile, frame)
        d.update(map=tac.tr1_game, state="checked", map2={"T": T, "rms": rms, "n": n, "tick": tick, "guess": True})
        d.pop("mx4", None)
        d.pop("mx5", None)
        _log(tac, "MAP2: frame guessed (turn %d x 90 deg, mirror %s, shift %.0f m east %.0f m north; rms %.1f m on %d "
                  "live cells, next frame %s): map attached as a guess" % (
                      T[0], "yes" if T[1] else "no", T[2], T[3], rms, n,
                      "%.1f m" % found[1][0] if len(found) > 1 else "none"))
        return True
    except Exception as e:  # noqa: BLE001
        _log(tac, "MAP2 error: %s: %s (map dropped as before)" % (type(e).__name__, e))
        return False


def recheck(tac, d, samples, tick):
    """twai_battlemap._update on a guessed map: check it again with more live cells; confirm or drop."""
    g = d.get("map2") or {}
    if not MAP2_ON or not g.get("guess") or tick - g.get("tick", tick) < RECHECK_TICKS:
        return
    g["tick"] = tick
    try:
        if tac.__dict__.get("tr1_game") is not d.get("map"):
            g["guess"] = False   # someone else replaced it
            return
        rms, n = _fit(d["map"][0], d["map"][1], samples)
        if rms is None:
            return
        if rms > CHECK_RMS_M:
            g["guess"] = False
            d["state"] = "dropped"
            tac.__dict__["tr1_game"] = None
            _log(tac, "MAP2: guessed frame dropped (rms %.1f m on %d live cells): live heights only" % (rms, n))
        elif n >= SURE_CELLS and rms <= GUESS_RMS_M:
            g["guess"] = False
            _log(tac, "MAP2: guessed frame confirmed (rms %.1f m on %d live cells)" % (rms, n))
    except Exception as e:  # noqa: BLE001
        g["guess"] = False
        _log(tac, "MAP2 error: %s: %s (guess kept unchecked)" % (type(e).__name__, e))
