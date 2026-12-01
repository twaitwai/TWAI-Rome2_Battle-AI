"""twai_terr2c.py - TERR2c research tool (read only; the runtime reader is twai_mod/code/twai_terrground.py): the
ground layer of the game's battle tiles on the TERR2 frame, and its proof against a session's live data.

Usage (from the TWAI_Rome2 folder, game folder from twai_paths.game_dir()):
  python twai_dev\\tools\\twai_terr2c.py map <px> <py> [step]
      ground layer around a battle centre (tile map pixels, e.g. 698 756): one letter per step cells (8 m each).
  python twai_dev\\tools\\twai_terr2c.py proof <session folder> <px> <py> [--seg N]
      heights: LF alone and LF + tile hf (TERR2c placement) against the live unit heights of one battle segment
      (heights log, else trace log; -1 = last); speed: marching speed of own units per ground type of the layer,
      relative to the same unit on grass (trace log).
Legend: T forest . grass , mud s sand : scrub W deep water F shallow water (ford) r rock R road B wooden floor
(bridge) * snow x sharp stones ? unknown.
"""
import collections
import math
import os
import re
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_CODE = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "twai_mod", "code")
for _p in (_CODE, _HERE):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)
import twai_battlemap as BM  # noqa: E402
import twai_terrground as TG  # noqa: E402

CH = {0: "T", 1: ".", 2: ",", 3: "s", 4: ":", 6: "W", 7: "r", 8: "R", 9: "B", 10: "*", 12: "x", TG.SHALLOW: "F",
      TG.UNKNOWN: "?"}
TRACE = re.compile(r"^(\d\d:\d\d:\d\d) t=(\d+) (\S+) \S+ \((-?\d+),(-?\d+)\) h=(-?[\d.]+).*doing: (.*)$")


def layer(game_dir, px, py, half=BM.MAP_HALF_M):
    plan = {"folder": BM.DEFENDER_FOLDER, "px": px, "py": py, "type": "land_normal", "source": "tool", "half": half}
    m, why = BM.load(game_dir, plan)
    if m is None:
        return None, None, why
    if getattr(m[0], "terr2c", None) is None:
        TG.attach(game_dir, plan, m[0], m[1])
    return m, m[0].terr2c, m[0].terr2c_why


def proof_heights(game_dir, pts, px, py):
    """(rms LF, rms LF + hf, cells with hf, n) of the live points [x, z, h] (no fitted parameter)."""
    plan = {"folder": BM.DEFENDER_FOLDER, "px": px, "py": py}
    w, why = BM.read_window(game_dir, plan["folder"], px, py, 1400.0)
    if w is None:
        return None
    lf = BM.heights(w[0], px, py, pts[:, 0], pts[:, 1], w[1], w[2])
    win, why = TG.window_for(game_dir, plan, 1400.0)
    hf, _g = TG.sample(win, px + pts[:, 0] / TG.PX_M, py - pts[:, 1] / TG.PX_M, TG.tile_hf, TG._img_of(game_dir))
    r0 = pts[:, 2] - lf
    ok = ~np.isnan(hf)
    r1 = r0[ok] - hf[ok]
    return (float(np.sqrt((r0 ** 2).mean())), float(np.sqrt((r1 ** 2).mean())) if ok.any() else None, int(ok.sum()),
            len(pts))


def speeds(trace_path, lay, seg=-1):
    """{ground: (median speed ratio to the unit's grass speed, steps)} of marching own units in one trace segment."""
    segs, last = [], None
    for line in open(trace_path, encoding="utf-8", errors="replace"):
        m = TRACE.match(line)
        if not m:
            continue
        t = int(m.group(2))
        if last is None or t < last - 5:
            segs.append([])
        last = t
        segs[-1].append((t, m.group(3), float(m.group(4)), float(m.group(5)), m.group(7)))
    if not segs:
        return {}
    rows = segs[seg]
    prev, per = {}, collections.defaultdict(list)
    for t, uid, x, z, doing in rows:
        p = prev.get(uid)
        prev[uid] = (t, x, z)
        if p is None or not 1 <= t - p[0] <= 6 or "marching" not in doing:   # the trace logs every 5 ticks
            continue
        d = math.hypot(x - p[1], z - p[2]) / (t - p[0])
        if d < 0.5:
            continue
        per[uid].append((lay.code((x + p[1]) / 2, (z + p[2]) / 2), d))
    out = collections.defaultdict(list)
    for uid, st in per.items():
        grass = [d for c, d in st if c == 1]
        if len(grass) < 5:
            continue
        g0 = float(np.median(grass))
        for c, d in st:
            out[TG.name_of(c) or "unknown"].append(d / g0)
    return {k: (float(np.median(v)), len(v)) for k, v in out.items()}


def main(argv):
    import twai_paths
    if len(argv) < 3 or argv[0] not in ("map", "proof"):
        print(__doc__)
        return 2
    g = twai_paths.game_dir()
    if argv[0] == "map":
        px, py = float(argv[1]), float(argv[2])
        step = int(argv[3]) if len(argv) > 3 else 5
        m, lay, why = layer(g, px, py)
        if lay is None:
            print("no layer: %s" % why)
            return 1
        print(TG.summary(m[0]))
        for iy in range(0, lay.n, step):
            print("".join(CH.get(lay.codes[iy * lay.n + ix], "%") for ix in range(0, lay.n, step)))
        return 0
    folder, px, py = argv[1], float(argv[2]), float(argv[3])
    opt = dict(zip(argv[4::2], argv[5::2]))
    seg = int(opt.get("--seg", -1))
    import twai_t1fit as T1
    segs = T1.read_heights_log(os.path.join(folder, "twai_heights_log.txt"))
    src = "heights log"
    if not segs:
        segs, src = T1.read_trace_log(os.path.join(folder, "twai_trace_log.txt")), "trace log"
    if not segs:
        print("no unit heights in %s" % folder)
        return 1
    pts = T1.cells(np.array(segs[seg]["rows"]), 8.0)[:, :3]
    r = proof_heights(g, pts, px, py)
    print("TERR2c proof %s, %s segment %d of %d, centre px (%.1f, %.1f):" % (
        os.path.basename(folder.rstrip("\\/")), src, seg % len(segs) + 1, len(segs), px, py))
    if r:
        print("  heights on %d cells of 8 m: LF alone rms %.2f m, LF + tile hf rms %s m (%d cells with a tile)" % (
            r[3], r[0], "%.2f" % r[1] if r[1] is not None else "-", r[2]))
    m, lay, why = layer(g, px, py)
    tp = os.path.join(folder, "twai_trace_log.txt")
    if lay is not None and os.path.exists(tp):
        sp = speeds(tp, lay, seg if src == "trace log" else -1 if seg == -1 else seg)
        print("  marching speed per ground (median ratio to the unit on grass, steps): " + ", ".join(
            "%s %.2f (%d)" % (k, v[0], v[1]) for k, v in sorted(sp.items(), key=lambda kv: -kv[1][1])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
