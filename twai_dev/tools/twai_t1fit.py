"""twai_t1fit.py - TR1-T1 dev tool: fits the frame of a campaign land battle on the campaign LF height map from the
unit heights the game logged (reads only, changes nothing).

The frame maps game (x, z) in metres to LF sample coordinates (u column, v row of
terrain\\battles\\<campaign>\\lf_height_map.data, row 0 at the top = north):
    z' = -z if mirror else z
    u = u0 + (x cos(rot) - z' sin(rot)) / s        v = v0 - (x sin(rot) + z' cos(rot)) / s
    height = raw_q(u, v) * lf_height / 65535 + b   (raw_q bilinear, integer u, v = sample centre)
rot in degrees (counterclockwise on the map, north up), s metres per LF sample, b the height offset (fitted; the
tile database says vertical_offset 20, the tile hf detail moves it further).
LF values: the raw u16 q of each sample. The old twai_mapfiles.Chmf.value rescaled a section by its qmin/qmax, which
broke every LF section with qmin > 0 (seam jumps of about 1100 raw units against 26 for raw q); fixed in TR0b, so
Chmf.value now gives raw q for the LF map too. This tool reads raw q directly.

Samples: twai_heights_log.txt (tick id x z alt, both sides, TR1 logger) and twai_trace_log.txt ("(x,z) h=", own side).
The battle is the last one of the session folder (last heights log segment, else last trace segment) with a fresh
twai_prebattle.txt of a land battle. Segments of other sessions with the same start signature (A1.1 at the same place
and height) are the same map at the same place and are added with --scan.

Usage (game folder from twai_paths.game_dir()):
  python twai_t1fit.py <session folder> [--scan <sessions root>] [--radius N] [--json <out file>]
  python twai_t1fit.py <session folder> --ref <reference session folder> [--scan <sessions root>]
      registers the battle against the logged heights of a reference battle (no LF map, no tile detail needed):
      rotation, mirror and offset of its frame in the reference frame, when both covered common ground.
Prints the best and second best frame, rms, R2, the residual map, a hold-out check (fit on one half of the sources,
test on the other) and ACCEPTED / NOT ACCEPTED with the reasons. Exit code 0 when accepted, 1 when not, 2 on errors.
"""
import base64
import collections
import json
import math
import os
import re
import sys
import zlib

import numpy as np

_CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "twai_mod", "code")
if os.path.isdir(_CODE) and _CODE not in sys.path:
    sys.path.insert(0, _CODE)
import twai_mapfiles as M  # noqa: E402

CAMPAIGN = "main_rome_map"
DISPLAY_W, DISPLAY_H = 678.5, 555.09   # campaign_map_playable_areas of main_rome_map (display units)
LF_HEIGHT_DEFAULT, VOFF_DEFAULT = 3000.0, 20.0   # _tile_database\_settings.xml RENDER_PARAMS (read when present)
CELL_M = 16.0            # samples are averaged per cell of this size
SCALES = (48, 52, 56, 60, 64, 68, 72, 80)   # coarse metres per LF sample
RADIUS = 70              # coarse centre search, LF samples around the display midpoint
COARSE_N = 160           # points used in the coarse search
ORIENT = [(k * 90.0, mir) for mir in (False, True) for k in range(4)]
ACCEPT_RMS_M = 8.0       # accept: rms under this ...
ACCEPT_R2 = 0.9          # ... R2 over this ...
UNIQUE_RATIO = 1.3       # ... second best distinct solution at least this much worse ...
HOLDOUT_ROT_DEG = 2.0    # ... both hold-out halves agree on the rotation within this ...
HOLDOUT_RMS_M = 8.0      # ... and each half predicts the other within this rms
SIG_XY_M, SIG_H_M = 8.0, 0.6   # same start signature: A1.1 within these distances
B_TOL_M = 20.0           # plausible frame: b within this of -vertical_offset ...
S_RANGE = (52.0, 72.0)   # ... metres per LF sample in this range (256 m per tile_map pixel = 64) ...
CENTRE_TOL = 24          # ... centre within this many LF samples (1.5 km) of the display midpoint

TRACE = re.compile(r"^(\d\d:\d\d:\d\d) t=(\d+) (\S+) \S+ \((-?\d+),(-?\d+)\) h=(-?[\d.]+)")


# ---------------------------------------------------------------- session files

def read_prebattle(path):
    """{key: value} of twai_prebattle.txt, None when missing."""
    if not os.path.exists(path):
        return None
    out = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if "=" in line:
            k, v = line.rstrip("\n").split("=", 1)
            out[k.strip()] = v.strip()
    return out


def prebattle_positions(pb):
    """((attacker display x, y), (defender display x, y)) or None."""
    try:
        return ((float(pb["attacker.display_position_x"]), float(pb["attacker.display_position_y"])),
                (float(pb["defender.display_position_x"]), float(pb["defender.display_position_y"])))
    except (KeyError, TypeError, ValueError):
        return None


def _segment(segs, uid, x, z, h):
    s = segs[-1]
    s["rows"].append((x, z, h))
    s["first"].setdefault(uid, (x, z, h))


def read_heights_log(path):
    """Segments (one per battle) of twai_heights_log.txt: [{'rows': [(x, z, h)], 'first': {id: (x, z, h)}}].
    A new segment starts at a header line or when the tick goes back."""
    segs, last = [], None
    if not os.path.exists(path):
        return segs
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("#"):
            last = None
            continue
        p = line.split()
        if len(p) < 5:
            continue
        try:
            t, x, z, h = int(p[0]), float(p[2]), float(p[3]), float(p[4])
        except ValueError:
            continue
        if last is None or t < last - 5:
            segs.append({"rows": [], "first": {}, "kind": "heights"})
        last = t
        _segment(segs, p[1], x, z, h)
    return segs


def read_trace_log(path):
    """Segments of twai_trace_log.txt (own units only), split where the game tick goes back."""
    segs, last = [], None
    if not os.path.exists(path):
        return segs
    for line in open(path, encoding="utf-8", errors="replace"):
        m = TRACE.match(line)
        if not m:
            continue
        t = int(m.group(2))
        if last is None or t < last - 5:
            segs.append({"rows": [], "first": {}, "kind": "trace", "clock": m.group(1)})
        last = t
        _segment(segs, m.group(3), float(m.group(4)), float(m.group(5)), float(m.group(6)))
    return segs


def signature(seg):
    return seg["first"].get("A1.1") or (next(iter(seg["first"].values())) if seg["first"] else None)


def same_place(a, b):
    return (a is not None and b is not None and abs(a[0] - b[0]) <= SIG_XY_M and abs(a[1] - b[1]) <= SIG_XY_M
            and abs(a[2] - b[2]) <= SIG_H_M)


def session_segments(folder):
    return (read_heights_log(os.path.join(folder, "twai_heights_log.txt")),
            read_trace_log(os.path.join(folder, "twai_trace_log.txt")))


def gather(folder, scan_root=None):
    """(rows, sources, prebattle) of the last battle of a session folder. sources: [(label, n rows)] in order."""
    pb = read_prebattle(os.path.join(folder, "twai_prebattle.txt"))
    hs, ts = session_segments(folder)
    last = hs[-1] if hs else (ts[-1] if ts else None)
    if last is None:
        return [], [], pb
    sig = signature(last)
    folders = [folder]
    if scan_root:
        folders += [os.path.join(scan_root, d) for d in sorted(os.listdir(scan_root))
                    if os.path.isdir(os.path.join(scan_root, d))
                    and os.path.normcase(os.path.abspath(os.path.join(scan_root, d))) != os.path.normcase(os.path.abspath(folder))]
    rows, sources = [], []
    for f in folders:
        h2, t2 = (hs, ts) if f == folder else session_segments(f)
        for k, seg in enumerate(h2 + t2):
            if same_place(signature(seg), sig):
                rows += [r + (len(sources),) for r in seg["rows"]]
                sources.append(("%s/%s%d" % (os.path.basename(os.path.normpath(f)), seg["kind"], k), len(seg["rows"])))
    return rows, sources, pb


def cells(rows, c=CELL_M):
    """Mean (x, z, h, source) per c x c metre cell (source: the lowest source index of the cell)."""
    d = collections.defaultdict(list)
    for r in rows:
        d[(int(math.floor(r[0] / c)), int(math.floor(r[1] / c)))].append(r)
    out = []
    for v in d.values():
        a = np.array(v, dtype=float)
        out.append((a[:, 0].mean(), a[:, 1].mean(), a[:, 2].mean(), a[:, 3].min() if a.shape[1] > 3 else 0))
    return np.array(out) if out else np.zeros((0, 4))


# ---------------------------------------------------------------- LF map

def lf_chmf(game_dir, campaign=CAMPAIGN):
    data = M.find_game_file(game_dir, "\\".join(("terrain", "battles", campaign, "lf_height_map.data")), ("terrain",))
    return M.Chmf(data) if data else None


def render_params(game_dir):
    """(lf_height, vertical_offset) of the battle tile database, defaults when the file is missing."""
    data = M.find_game_file(game_dir, "\\".join(("terrain", "tiles", "battle", "_tile_database", "_settings.xml")),
                            ("tiles",)) if game_dir else None
    txt = data.decode("latin-1") if data else ""
    lf = re.search(r"RENDER_PARAMS[^>]*lf_height='([-\d.]+)'", txt)
    vo = re.search(r"RENDER_PARAMS[^>]*vertical_offset='([-\d.]+)'", txt)
    return (float(lf.group(1)) if lf else LF_HEIGHT_DEFAULT), (float(vo.group(1)) if vo else VOFF_DEFAULT)


def lf_raw_window(ch, x0, y0, x1, y1):
    """Raw q of the LF samples x0 <= u < x1, y0 <= v < y1 as a float array [v - y0, u - x0] (0 outside the map)."""
    out = np.zeros((y1 - y0, x1 - x0))
    for s in ch.sections:
        sx, sy, sw, sh = s["x"], s["y"], s["w"], s["h"]
        if sx >= x1 or sy >= y1 or sx + sw <= x0 or sy + sh <= y0:
            continue
        q = np.array(ch.section_q(s), dtype=float).reshape(sh, sw)
        ax0, ay0, ax1, ay1 = max(x0, sx), max(y0, sy), min(x1, sx + sw), min(y1, sy + sh)
        out[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = q[ay0 - sy:ay1 - sy, ax0 - sx:ax1 - sx]
    return out


def seam_jumps(ch, limit=400):
    """Mean seam jump (raw units) between neighbour sections with qmin > 0: (raw q, the old rescale by qmin/qmax)."""
    secs = {(s["x"], s["y"]): s for s in ch.sections}
    jr, jc = [], []
    for (x, y), s in secs.items():
        for nb in ((x + s["w"], y), (x, y + s["h"])):
            s2 = secs.get(nb)
            if s2 is None or (s["qmin"] == 0 and s2["qmin"] == 0) or s["qmax"] <= s["qmin"] or s2["qmax"] <= s2["qmin"]:
                continue
            q1 = np.array(ch.section_q(s), float).reshape(s["h"], s["w"])
            q2 = np.array(ch.section_q(s2), float).reshape(s2["h"], s2["w"])
            c1 = 65535.0 * (q1 - s["qmin"]) / (s["qmax"] - s["qmin"])
            c2 = 65535.0 * (q2 - s2["qmin"]) / (s2["qmax"] - s2["qmin"])
            if nb[0] != x:
                jr.append(np.abs(q2[:, 0] - q1[:, -1]).mean()); jc.append(np.abs(c2[:, 0] - c1[:, -1]).mean())
            else:
                jr.append(np.abs(q2[0, :] - q1[-1, :]).mean()); jc.append(np.abs(c2[0, :] - c1[-1, :]).mean())
            if len(jr) >= limit:
                return float(np.mean(jr)), float(np.mean(jc)), len(jr)
    return (float(np.mean(jr)) if jr else 0.0), (float(np.mean(jc)) if jc else 0.0), len(jr)


def display_to_lf(dx, dy, w, h):
    """LF sample coordinates (u, v) of a campaign display position (w x h samples over the playable area)."""
    return dx * w / DISPLAY_W, (DISPLAY_H - dy) * h / DISPLAY_H


def encode_window(q):
    """Compact JSON-safe form of a raw window (test data)."""
    return base64.b64encode(zlib.compress(np.asarray(q, dtype="<u2").tobytes(), 9)).decode("ascii")


def decode_window(text, w, h):
    return np.frombuffer(zlib.decompress(base64.b64decode(text)), dtype="<u2").astype(float).reshape(h, w)


# ---------------------------------------------------------------- frame model and fit

class Window:
    """Raw LF window Q with origin (qx0, qy0) in LF samples and the vertical scale a (metres per raw unit)."""

    def __init__(self, q, qx0, qy0, a):
        self.q, self.qx0, self.qy0, self.a = q, qx0, qy0, a

    def at(self, u, v):
        """Bilinear raw q at LF coordinates; NaN outside the window."""
        uu, vv = np.asarray(u, float) - self.qx0, np.asarray(v, float) - self.qy0
        fu, fv = np.floor(uu).astype(int), np.floor(vv).astype(int)
        ok = (fu >= 0) & (fv >= 0) & (fu + 1 < self.q.shape[1]) & (fv + 1 < self.q.shape[0])
        fu, fv = np.where(ok, fu, 0), np.where(ok, fv, 0)
        wu, wv = uu - fu, vv - fv
        q = self.q
        val = (q[fv, fu] * (1 - wu) + q[fv, fu + 1] * wu) * (1 - wv) + (q[fv + 1, fu] * (1 - wu) + q[fv + 1, fu + 1] * wu) * wv
        return np.where(ok, val, np.nan)


def to_uv(x, z, u0, v0, rot, s, mirror):
    x, z = np.asarray(x, float), np.asarray(z, float)
    if mirror:
        z = -z
    a = math.radians(rot)
    return u0 + (x * math.cos(a) - z * math.sin(a)) / s, v0 - (x * math.sin(a) + z * math.cos(a)) / s


def residuals(P, win, frame, b=None):
    """(h - model, b): b fitted (mean) when None. NaN rows (outside the window) count as large errors."""
    u, v = to_uv(P[:, 0], P[:, 1], frame["u0"], frame["v0"], frame["rot"], frame["s"], frame["mirror"])
    r = P[:, 2] - win.a * win.at(u, v)
    r = np.where(np.isnan(r), 1e4, r)
    if b is None:
        b = float(np.median(r))
    return r - b, b


def _penalty(lim, b, s, u0, v0):
    """0 inside the plausible limits, else metres-like growth (keeps the constrained fit inside)."""
    if not lim:
        return 0.0
    return (max(0.0, abs(b - lim["b0"]) - B_TOL_M) + 5.0 * max(0.0, S_RANGE[0] - s, s - S_RANGE[1])
            + max(0.0, math.hypot(u0 - lim["mid"][0], v0 - lim["mid"][1]) - CENTRE_TOL))


def plausible(fr, lim):
    return _penalty(lim, fr["b"], fr["s"], fr["u0"], fr["v0"]) <= 1e-6


def _loss(P, win, p, mirror, kind, lim=None):
    if p[3] <= 1.0:
        return 1e9
    r, b = residuals(P, win, {"u0": p[0], "v0": p[1], "rot": p[2], "s": p[3], "mirror": mirror})
    pen = _penalty(lim, b, p[3], p[0], p[1])
    if kind == "l1":
        return float(np.mean(np.abs(r))) + pen
    r = r - r.mean()
    return float(np.sqrt(np.mean(r * r))) + pen


def nelder_mead(f, x0, steps, iters=500):
    n = len(x0)
    pts = [np.array(x0, float)] + [np.array(x0, float) + np.eye(n)[i] * steps[i] for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        o = np.argsort(vals)
        pts, vals = [pts[i] for i in o], [vals[i] for i in o]
        if vals[-1] - vals[0] < 1e-6 * (1.0 + abs(vals[0])) and np.max(np.abs(np.array(pts) - pts[0])) < 1e-3:
            break
        c = np.mean(pts[:-1], axis=0)
        xr = c + (c - pts[-1]); fr = f(xr)
        if fr < vals[0]:
            xe = c + 2 * (c - pts[-1]); fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c); fc = f(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0]] + [pts[0] + 0.5 * (p - pts[0]) for p in pts[1:]]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    i = int(np.argmin(vals))
    return pts[i], vals[i]


def coarse(P, win, cu, cv, radius=RADIUS, scales=SCALES, orient=ORIENT, keep=2, lim=None):
    """Grid search of the centre (1 sample steps) per orientation and scale, b free: [(rms, rot, mirror, s, u0, v0)].
    With lim the rms gets the plausibility penalty for b (scales and radius are chosen by the caller)."""
    h = P[:, 2]
    n = len(h)
    U = np.arange(cu - radius, cu + radius + 1, dtype=float)
    V = np.arange(cv - radius, cv + radius + 1, dtype=float)
    out = []
    for rot, mir in orient:
        for s in scales:
            du, dv = to_uv(P[:, 0], P[:, 1], 0.0, 0.0, rot, s, mir)
            s1 = np.zeros((len(V), len(U))); s2 = np.zeros_like(s1); bad = np.zeros_like(s1)
            for i in range(n):
                val = win.at(U[None, :] + du[i], V[:, None] + dv[i])
                r = h[i] - win.a * val
                bad += np.isnan(r)
                r = np.nan_to_num(r)
                s1 += r; s2 += r * r
            rms = np.sqrt(np.maximum(s2 / n - (s1 / n) ** 2, 0)) + bad * 1e3
            if lim:
                rms = rms + np.maximum(0.0, np.abs(s1 / n - lim["b0"]) - B_TOL_M)
            flat = rms.ravel()
            for j in np.argsort(flat)[:keep]:
                iv, iu = divmod(int(j), len(U))
                out.append((float(flat[j]), rot, mir, float(s), float(U[iu]), float(V[iv])))
    out.sort(key=lambda o: o[0])
    return out


def refine(P, win, start, kind="l1", rot_starts=(-8.0, 0.0, 8.0), lim=None):
    """Nelder-Mead over (u0, v0, rot, s) from a coarse start; returns the frame dict with rms, R2, b, median."""
    rms0, rot, mir, s, u0, v0 = start
    best = None
    for dr in rot_starts:
        f = lambda p: _loss(P, win, p, mir, kind, lim)
        p, v = nelder_mead(f, [u0, v0, rot + dr, s], [1.0, 1.0, 3.0, 3.0])
        p, v = nelder_mead(f, p, [0.3, 0.3, 1.0, 1.0])
        if best is None or v < best[1]:
            best = (p, v)
    p = best[0]
    fr = {"u0": float(p[0]), "v0": float(p[1]), "rot": float(((p[2] + 180.0) % 360.0) - 180.0), "s": float(p[3]),
          "mirror": bool(mir)}
    return score(P, win, fr)


def score(P, win, frame, b=None):
    """Frame plus rms, R2, b (median offset when not given), median |r|. With b given (hold-out test) the rms uses that
    b; else the rms is the spread around the mean offset."""
    given = b is not None
    r, b = residuals(P, win, frame, b)
    var = float(P[:, 2].var()) if len(P) else 0.0
    rr = r if given else r - (r.mean() if len(r) else 0.0)
    rms = float(np.sqrt(np.mean(rr * rr))) if len(r) else 0.0
    out = dict(frame)
    out.update({"rms": rms, "r2": (1.0 - rms * rms / var) if var > 0 else 0.0, "b": float(b),
                "median": float(np.median(np.abs(r))) if len(r) else 0.0, "n": int(len(P))})
    return out


def distinct(a, b, centre_tol=3.0, rot_tol=20.0):
    d = abs(((a["rot"] - b["rot"]) + 180.0) % 360.0 - 180.0)
    return a["mirror"] != b["mirror"] or d > rot_tol or math.hypot(a["u0"] - b["u0"], a["v0"] - b["v0"]) > centre_tol


def fit(P, win, cu, cv, radius=RADIUS, scales=SCALES, orient=ORIENT, seed=1, lim=None):
    """Best frames, one per orientation of the coarse search, refined and sorted by rms. lim (b0, mid): keep b, s and
    the centre inside the plausible limits (B_TOL_M, S_RANGE, CENTRE_TOL)."""
    if len(P) == 0:
        return []
    if lim:
        radius = min(radius, CENTRE_TOL)
        scales = [s for s in scales if S_RANGE[0] <= s <= S_RANGE[1]] or list(scales)
    idx = np.random.RandomState(seed).choice(len(P), min(COARSE_N, len(P)), replace=False)
    cs = coarse(P[idx], win, cu, cv, radius, scales, orient, lim=lim)
    out = []
    for rot, mir in orient:
        starts = [c for c in cs if c[1] == rot and c[2] == mir][:2]
        cand = [refine(P, win, st, lim=lim) for st in starts]
        if cand:
            out.append(min(cand, key=lambda c: c["rms"]))
    out.sort(key=lambda c: c["rms"])
    return out


def second_best(sols):
    return next((s for s in sols[1:] if distinct(sols[0], s)), None) if sols else None


def holdout(rows, win, best, lim=None):
    """Fit each half of the sources (rows split by source index, cells per half) from the best frame and test it on
    the other half. None with one source or a half under 30 cells."""
    srcs = sorted(set(r[3] for r in rows))
    if len(srcs) < 2:
        return None
    cut = srcs[len(srcs) // 2]
    halves = (cells([r for r in rows if r[3] < cut]), cells([r for r in rows if r[3] >= cut]))
    if min(len(h) for h in halves) < 30:
        return None
    start = (best["rms"], best["rot"], best["mirror"], best["s"], best["u0"], best["v0"])
    out = []
    for k in (0, 1):
        tr, te = halves[k], halves[1 - k]
        fr = refine(tr, win, start, lim=lim)
        test = score(te, win, fr, b=fr["b"])
        out.append({"train": fr, "test_rms": test["rms"], "test_r2": test["r2"], "test_median": test["median"],
                    "n_train": int(len(tr)), "n_test": int(len(te))})
    return out


def verdict(best, second, ho, lim=None, free=None):
    """(accepted, reasons). lim: the best frame must be plausible; free: the best unconstrained frame."""
    why = []
    if best is None:
        return False, ["no samples"]
    if lim and not plausible(best, lim):
        why.append("best frame implausible (b %.1f m, s %.1f m, centre %.1f samples from the display midpoint)" % (
            best["b"], best["s"], math.hypot(best["u0"] - lim["mid"][0], best["v0"] - lim["mid"][1])))
    if free is not None and free["rms"] < 0.7 * best["rms"]:
        why.append("an implausible frame fits much better (rms %.2f m): the LF map alone does not explain the "
                   "heights here" % free["rms"])
    if best["rms"] >= ACCEPT_RMS_M:
        why.append("rms %.2f m not under %.1f m" % (best["rms"], ACCEPT_RMS_M))
    if best["r2"] <= ACCEPT_R2:
        why.append("R2 %.3f not over %.2f" % (best["r2"], ACCEPT_R2))
    if second is not None and second["rms"] < UNIQUE_RATIO * best["rms"]:
        why.append("not unique: second best rms %.2f under %.1f x best" % (second["rms"], UNIQUE_RATIO))
    if ho is None:
        why.append("no hold-out (one source only)")
    else:
        d = abs(((ho[0]["train"]["rot"] - ho[1]["train"]["rot"]) + 180.0) % 360.0 - 180.0)
        if d > HOLDOUT_ROT_DEG:
            why.append("hold-out halves disagree on the rotation by %.1f deg (limit %.1f)" % (d, HOLDOUT_ROT_DEG))
        for h in ho:
            if h["test_rms"] >= HOLDOUT_RMS_M:
                why.append("hold-out test rms %.2f m not under %.1f m" % (h["test_rms"], HOLDOUT_RMS_M))
    return not why, why


def residual_map(P, win, frame, grid=128.0):
    r, _ = residuals(P, win, frame, frame.get("b"))
    m = collections.defaultdict(list)
    for (x, z), e in zip(P[:, :2], r):
        m[(int(math.floor(x / grid)), int(math.floor(z / grid)))].append(e)
    if not m:
        return []
    xs = range(min(k[0] for k in m), max(k[0] for k in m) + 1)
    lines = ["residual (logged - model) per %d m cell, x from %d m, rows north to south" % (grid, xs[0] * grid)]
    for zz in range(max(k[1] for k in m), min(k[1] for k in m) - 1, -1):
        lines.append("z%6d " % (zz * grid) + " ".join("%4.0f" % np.mean(m[(xx, zz)]) if (xx, zz) in m else "   ."
                                                       for xx in xs))
    return lines


def _grid(P, c=8.0):
    g = collections.defaultdict(list)
    for x, z, h in P[:, :3]:
        g[(int(math.floor(x / c)), int(math.floor(z / c)))].append(h)
    return {k: float(np.mean(v)) for k, v in g.items()}, c


def match(A, ref_grid, rot, mirror, tx, tz, tol=0.5):
    """(overlap, good, median |dh|): new cells A mapped into the reference frame; overlap = cells that land on a
    reference cell, good = those with |dh| under tol."""
    g, c = ref_grid
    a = math.radians(rot)
    z = A[:, 1] * (-1.0 if mirror else 1.0)
    X = A[:, 0] * math.cos(a) - z * math.sin(a) + tx
    Z = A[:, 0] * math.sin(a) + z * math.cos(a) + tz
    d = [abs(h - g[k]) for x, zz, h in zip(X, Z, A[:, 2])
         for k in [(int(math.floor(x / c)), int(math.floor(zz / c)))] if k in g]
    return len(d), sum(1 for e in d if e < tol), (float(np.median(d)) if d else 99.0)


def register(rows_new, rows_ref, dh=0.3, rot_step=2, bin_m=32.0, cell=24.0, keep=12):
    """Data-to-data registration: (rot, mirror, tx, tz) that maps the new battle (x, z) onto the reference battle
    (rot as in to_uv, then + t) where both logged equal heights. Pairs of cells with |dh| under dh vote for the
    translation per rotation; the best vote candidates are refined locally (+-3 deg, +-32 m) by the number of 8 m
    cells with equal height (|dh| under 0.5 m). Returns (candidates best first, the best distinct one or None)."""
    A, R = cells(rows_new, cell), cells(rows_ref, cell)
    if len(A) == 0 or len(R) == 0:
        return [], None
    ia, ir = np.nonzero(np.abs(A[:, 2][:, None] - R[:, 2][None, :]) < dh)
    votes = []
    for mir in (False, True):
        for rot in range(0, 360, rot_step):
            a = math.radians(rot)
            x, z = A[ia, 0], A[ia, 1] * (-1.0 if mir else 1.0)
            tx = R[ir, 0] - (x * math.cos(a) - z * math.sin(a))
            tz = R[ir, 1] - (x * math.sin(a) + z * math.cos(a))
            if len(tx) == 0:
                continue
            kx, kz = np.floor((tx + 8192) / bin_m).astype(int), np.floor((tz + 8192) / bin_m).astype(int)
            keys, cnt = np.unique(kx * 4096 + kz, return_counts=True)
            j = int(np.argmax(cnt))
            votes.append((int(cnt[j]), mir, float(rot), float((keys[j] // 4096) * bin_m - 8192 + bin_m / 2),
                          float((keys[j] % 4096) * bin_m - 8192 + bin_m / 2)))
    votes.sort(key=lambda o: -o[0])
    fine, ref_grid = cells(rows_new, 8.0), _grid(cells(rows_ref, 8.0))
    out = []
    for v, mir, rot, tx, tz in votes[:keep]:
        best = None
        for dr in (-3, -2, -1, 0, 1, 2, 3):
            for dx in range(-32, 33, 8):
                for dz in range(-32, 33, 8):
                    m = match(fine, ref_grid, rot + dr, mir, tx + dx, tz + dz)
                    if best is None or (m[1], -m[2]) > (best[0][1], -best[0][2]):
                        best = (m, rot + dr, tx + dx, tz + dz)
        (ov, good, med), r, x, z = best
        out.append({"votes": v, "good": good, "overlap": ov, "median_dh": med, "rot": float(((r + 180) % 360) - 180),
                    "mirror": mir, "tx": x, "tz": z})
    out.sort(key=lambda o: (-o["good"], o["median_dh"]))
    if not out:
        return [], None
    b = out[0]
    other = next((o for o in out[1:] if o["mirror"] != b["mirror"] or abs(((o["rot"] - b["rot"]) + 180) % 360 - 180) > 10
                  or math.hypot(o["tx"] - b["tx"], o["tz"] - b["tz"]) > 100), None)
    return out[:5], other


def _reg_quality(o):
    return o["good"] >= 30 and o["good"] >= 0.7 * o["overlap"] and o["median_dh"] <= 0.35


def clear_match(reg, other):
    """True when the best registration is clear: at least 30 equal cells, 70 % of the overlap and a median |dh| up to
    0.35 m (logged heights of one place agree to about 0.2 m), while the best distinct candidate fails that quality
    or has under half the equal cells."""
    if not reg or not _reg_quality(reg[0]):
        return False
    return other is None or not _reg_quality(other) or reg[0]["good"] >= 2 * other["good"]


def fmt(fr):
    return ("rms %.2f m R2 %.4f median|r| %.2f m | u0 %.2f v0 %.2f rot %.2f mirror %d s %.2f m/sample b %.1f m" % (
        fr["rms"], fr["r2"], fr["median"], fr["u0"], fr["v0"], fr["rot"], fr["mirror"], fr["s"], fr["b"]))


# ---------------------------------------------------------------- command line

def analyse(rows, win, mid, voff, radius=RADIUS, log=print):
    """Fit, uniqueness, hold-out and verdict for rows (x, z, h, source) on a raw LF Window. mid: display midpoint (u, v)
    on the LF map. Returns the result dict (best, second, free, holdout, accepted, reasons, residual_map)."""
    P = cells(rows)
    cu, cv = int(round(mid[0])), int(round(mid[1]))
    lim = {"b0": -voff, "mid": (float(mid[0]), float(mid[1]))}
    free = fit(P, win, cu, cv, radius)
    sols = fit(P, win, cu, cv, radius, lim=lim)
    best, second = (sols[0] if sols else None), second_best(sols)
    ho = holdout(rows, win, best, lim) if best else None
    ok, why = verdict(best, second, ho, lim, free[0] if free else None)
    log("%d cells of %d m, height %.1f .. %.1f m (std %.1f)" % (len(P), CELL_M, P[:, 2].min(), P[:, 2].max(),
                                                                P[:, 2].std()))
    log("best:   " + fmt(best))
    log("second: " + (fmt(second) if second else "none"))
    log("free:   " + (fmt(free[0]) if free else "none") + "  (no plausibility limits)")
    log("centre minus display midpoint: du %.2f dv %.2f samples; b %.1f m against -vertical_offset %.1f m" % (
        best["u0"] - mid[0], best["v0"] - mid[1], best["b"], -voff))
    for s in sols[1:]:
        log("   other orientation: " + fmt(s))
    if ho:
        for k, h in enumerate(ho):
            log("hold-out half %d (%d cells) -> other half (%d): %s | test rms %.2f R2 %.4f median|r| %.2f" % (
                k + 1, h["n_train"], h["n_test"], fmt(h["train"]), h["test_rms"], h["test_r2"], h["test_median"]))
    rmap = residual_map(P, win, best)
    for line in rmap:
        log(line)
    log(("ACCEPTED" if ok else "NOT ACCEPTED: " + "; ".join(why)))
    return {"accepted": ok, "reasons": why, "best": best, "second": second, "free": free[0] if free else None,
            "others": sols[1:], "holdout": ho, "residual_map": rmap, "display_mid_lf": [float(mid[0]), float(mid[1])],
            "vertical_offset": voff}


def run(folder, scan_root=None, radius=RADIUS, game_dir=None, out_json=None, log=print):
    """Load the last battle of a session folder and the LF map, then analyse(). None when the data is missing."""
    import twai_paths
    game_dir = game_dir or twai_paths.game_dir()
    rows, sources, pb = gather(folder, scan_root)
    if pb is None or not str(pb.get("pb.battle_type", "")).startswith("land"):
        log("no fresh land battle prebattle (battle_type %s): the T1 fit needs a field battle" %
            (pb or {}).get("pb.battle_type"))
        return None
    pos = prebattle_positions(pb)
    if not rows or pos is None:
        log("no samples or no prebattle positions")
        return None
    ch = lf_chmf(game_dir)
    if ch is None:
        log("LF height map not found in the game packs")
        return None
    lf_h, voff = render_params(game_dir)
    (ax, ay), (dx, dy) = pos
    ua, va = display_to_lf(ax, ay, ch.width, ch.height)
    ud, vd = display_to_lf(dx, dy, ch.width, ch.height)
    mid = ((ua + ud) / 2, (va + vd) / 2)
    cu, cv = int(round(mid[0])), int(round(mid[1]))
    m = radius + 80
    win = Window(lf_raw_window(ch, cu - m, cv - m, cu + m, cv + m), cu - m, cv - m, lf_h / 65535.0)
    log("battle: %s, region %s, %d rows from %d sources" % (pb.get("pb.battle_type"), pb.get("attacker.region"),
                                                            len(rows), len(sources)))
    log("display midpoint on the LF map: u %.1f v %.1f (attacker %.1f %.1f, defender %.1f %.1f)" % (
        mid[0], mid[1], ua, va, ud, vd))
    jr, jc, nj = seam_jumps(ch, 100)
    log("LF decode check: %d seams of sections with qmin > 0, mean jump raw q %.0f, old qmin/qmax rescale %.0f" % (
        nj, jr, jc))
    res = analyse(rows, win, mid, voff, radius, log)
    res.update({"sources": sources, "lf_height": lf_h, "region": pb.get("attacker.region"),
                "battle_type": pb.get("pb.battle_type"), "attacker_display": [ax, ay], "defender_display": [dx, dy]})
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
    return res


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    folder, scan, radius, out, ref = argv[0], None, RADIUS, None, None
    i = 1
    while i < len(argv):
        if argv[i] == "--ref":
            ref, i = argv[i + 1], i + 2
        elif argv[i] == "--scan":
            scan, i = argv[i + 1], i + 2
        elif argv[i] == "--radius":
            radius, i = int(argv[i + 1]), i + 2
        elif argv[i] == "--json":
            out, i = argv[i + 1], i + 2
        else:
            print("unknown argument " + argv[i])
            return 2
    if ref:
        rows, src, _ = gather(folder, scan)
        rrows, rsrc, _ = gather(ref, scan)
        reg, other = register(rows, rrows)
        print("registration of %d rows (%d sources) on the reference (%d rows, %d sources):" % (
            len(rows), len(src), len(rrows), len(rsrc)))
        for r in reg:
            print("   good %d of %d overlapping cells (median dh %.2f m), votes %d: rot %.0f mirror %d offset (%.0f, %.0f) m"
                  % (r["good"], r["overlap"], r["median_dh"], r["votes"], r["rot"], r["mirror"], r["tx"], r["tz"]))
        if other:
            print("   best distinct: good %d of %d (median dh %.2f m) rot %.0f mirror %d offset (%.0f, %.0f) m" % (
                other["good"], other["overlap"], other["median_dh"], other["rot"], other["mirror"], other["tx"],
                other["tz"]))
        clear = clear_match(reg, other)
        print("CLEAR MATCH" if clear else "NO CLEAR MATCH (no common ground, or a different place)")
        return 0 if clear else 1
    res = run(folder, scan, radius, out_json=out)
    return 2 if res is None else (0 if res["accepted"] else 1)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
