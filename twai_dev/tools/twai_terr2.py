"""twai_terr2.py - TERR2 research tool (read only; the runtime reader is twai_mod/code/twai_battlemap.py): the battle
frame of a campaign land battle on the game's own battle height map, and its proof against logged unit heights.

Findings (Nachtrag_TERR2, twai_dev/docs/TERR2_research.md):
- The game writes the battle setup into %APPDATA%/The Creative Assembly/Rome2/resume/resume (a campaign save, CAAB
  ESF with an LZMA block) when a campaign battle starts, and into replays/auto_save.replay when it ends. Its record
  AUTO_GENERATOR_INPUT holds the battle terrain folder (terrain/battles/main_emperor/ for the grand campaign) and the
  battle centre as a share of the tile map (x from the west, y from the north edge), plus the map size (2048 m).
- Without that file: centre pixel = (2 dx, 2 (719 - dy)) with (dx, dy) the defender's logical position of
  twai_prebattle.txt (3 Cosentia places, land_normal; ambush battles do not follow it).
- Height = lf_height_map.dds raw q * lf_height / 65535 - vertical_offset (3000 and 20 from the tile database
  _settings.xml), 4 LF samples per tile map pixel, 64 m per sample, battle x east = +u, z north = -v, no rotation.

Usage (from the TWAI_Rome2 folder):
  python twai_dev\\tools\\twai_terr2.py setup [resume or replay file]      battle setup of the file (default: resume)
  python twai_dev\\tools\\twai_terr2.py proof <session folder> [--seg N] [--file resume|replay] [--px X,Y]
      LF heights on the frame against the unit heights of the session (heights log, else trace log; --seg is the
      0-based battle segment, -1 = last, the only one the session's prebattle surely belongs to);
      frame: --px, else --file, else the defender rule of the session's twai_prebattle.txt.
Test: twai_dev\\tests\\test_twai_terr2.py.
"""
import json
import math
import os
import struct
import sys

import numpy as np

_CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "twai_mod", "code")
if os.path.isdir(_CODE) and _CODE not in sys.path:
    sys.path.insert(0, _CODE)
import twai_mapfiles as M  # noqa: E402
# TERR2a: the CAAB reader, the frame and the height formula live in the runtime module (re-exported here)
from twai_battlemap import (CAMPAIGN_FOLDER, Esf, LF_HEIGHT, LF_PER_PX, SAMPLE_M, TILE_H, TILE_W, VOFF,  # noqa: E402,F401
                            battle_setup, centre_px, default_resume, heights, unpack_save)

BS = chr(92)


def load_lf(folder, game_dir=None):
    """Raw q of lf_height_map.dds of a battle terrain folder as a uint16 array [v, u] (L16 DDS, 128 byte header)."""
    if game_dir is None:
        import twai_paths
        game_dir = twai_paths.game_dir()
    b = M.find_game_file(game_dir, BS.join(("terrain", "battles", folder, "lf_height_map.dds")), ("terrain",))
    if not b or b[:4] != b"DDS ":
        return None
    h, w = struct.unpack_from("<II", b, 12)
    return np.frombuffer(b, dtype="<u2", offset=128, count=w * h).reshape(h, w)


def crop(lf, px, py, radius=64):
    """(float window, u0, v0): LF samples within radius samples of the centre pixel (4 km for 64)."""
    u0 = max(0, int(LF_PER_PX * px) - radius)
    v0 = max(0, int(LF_PER_PX * py) - radius)
    return np.asarray(lf[v0:v0 + 2 * radius + 1, u0:u0 + 2 * radius + 1], dtype=float), u0, v0


def heights(lf, px, py, x, z, u0=0, v0=0):
    """Map heights (m) at battle points: bilinear LF at u = 4 px + x / 64, v = 4 py - z / 64 (lf may be a crop
    whose sample [0, 0] is LF (u0, v0))."""
    u = LF_PER_PX * px + np.asarray(x, float) / SAMPLE_M - u0
    v = LF_PER_PX * py - np.asarray(z, float) / SAMPLE_M - v0
    fu, fv = np.floor(u).astype(int), np.floor(v).astype(int)
    wu, wv = u - fu, v - fv
    q = np.asarray(lf, dtype=float)
    val = (q[fv, fu] * (1 - wu) + q[fv, fu + 1] * wu) * (1 - wv) + (q[fv + 1, fu] * (1 - wu) + q[fv + 1, fu + 1] * wu) * wv
    return val * LF_HEIGHT / 65535.0 - VOFF


def compare(lf, px, py, pts, u0=0, v0=0):
    """rms, R2, median abs, max abs (m) of logged heights minus map heights (no fitted parameter), and the offset
    that a fit would add (median)."""
    r = pts[:, 2] - heights(lf, px, py, pts[:, 0], pts[:, 1], u0, v0)
    return {"rms": float(np.sqrt((r ** 2).mean())), "r2": float(1 - (r ** 2).mean() / max(1e-9, pts[:, 2].var())),
            "med": float(np.median(np.abs(r))), "max": float(np.abs(r).max()), "b_extra": float(np.median(r)),
            "n": int(len(pts))}


def search(lf, px, py, pts, radius=24, step=1.0, u0=0, v0=0):
    """Blind centre search on the theory scale (64 m, no rotation, no fitted offset): best and second best distinct
    (more than 4 samples away) as (rms, du, dv) in LF samples from the given centre."""
    best = []
    for du in np.arange(-radius, radius + 1e-9, step):
        for dv in np.arange(-radius, radius + 1e-9, step):
            e = pts[:, 2] - heights(lf, px + du / LF_PER_PX, py + dv / LF_PER_PX, pts[:, 0], pts[:, 1], u0, v0)
            best.append((float(np.sqrt((e ** 2).mean())), float(du), float(dv)))
    best.sort()
    second = next((b for b in best if math.hypot(b[1] - best[0][1], b[2] - best[0][2]) > 4), None)
    return best[0], second


# ---------------------------------------------------------------- session data

def session_points(folder, seg=-1):
    """(cells array [x, z, h], source text) of one battle segment of a session: heights log, else trace log."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import twai_t1fit as T1
    segs = T1.read_heights_log(os.path.join(folder, "twai_heights_log.txt"))
    src = "heights log"
    if not segs:
        segs, src = T1.read_trace_log(os.path.join(folder, "twai_trace_log.txt")), "trace log"
    if not segs:
        return None, src
    return T1.cells(np.array(segs[seg]["rows"]))[:, :3], "%s segment %d of %d" % (src, (seg % len(segs)) + 1, len(segs))


def main(argv):
    if not argv or argv[0] not in ("setup", "proof"):
        print(__doc__)
        return 2
    if argv[0] == "setup":
        path = argv[1] if len(argv) > 1 else default_resume()
        s = battle_setup(path) if os.path.exists(path) else None
        if s:
            c = centre_px(s)
            s["centre_px"] = [round(c[0], 2), round(c[1], 2)]
        print(json.dumps(s, indent=1, default=str))
        return 0 if s else 1
    folder = argv[1]
    opt = dict(zip(argv[2::2], argv[3::2]))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import twai_t1fit as T1
    pb = T1.read_prebattle(os.path.join(folder, "twai_prebattle.txt"))
    setup = battle_setup(opt["--file"]) if "--file" in opt else None
    if "--px" in opt:
        px, py = (float(a) for a in opt["--px"].split(","))
        how = "given"
    else:
        c = centre_px(setup, pb)
        if c is None:
            print("no frame: give --px, --file or a session with twai_prebattle.txt")
            return 1
        px, py, how = c
    camp = (setup or {}).get("folder") or CAMPAIGN_FOLDER["main_rome_map"]
    lf = load_lf(camp)
    pts, src = session_points(folder, int(opt.get("--seg", -1)))
    if lf is None or pts is None:
        print("no LF map or no unit heights")
        return 1
    win, u0, v0 = crop(lf, px, py)
    r = compare(win, px, py, pts, u0, v0)
    b1, b2 = search(win, px, py, pts, u0=u0, v0=v0)
    print("TERR2 proof %s: %s, frame %s, centre px (%.1f, %.1f) on %s" % (os.path.basename(folder.rstrip(BS + "/")), src,
                                                                          how, px, py, camp))
    print("  %d cells, logged height std %.1f m: rms %.2f m, R2 %.3f, median %.2f m, max %.1f m, a fit would add %.1f m"
          % (r["n"], pts[:, 2].std(), r["rms"], r["r2"], r["med"], r["max"], r["b_extra"]))
    print("  blind centre search: best d(%.0f, %.0f) LF samples rms %.2f m; second %s"
          % (b1[1], b1[2], b1[0], "d(%.0f, %.0f) rms %.2f m" % (b2[1], b2[2], b2[0]) if b2 else "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
