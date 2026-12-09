"""twai_linemeasure.py - line cohesion per battle from a game session's trace log (22.11., owner: "the army advances closed").

Usage: python twai_dev\\tools\\twai_linemeasure.py [session folder ...]   (no argument: the newest folder in twai_dev\\sessions)

Per battle (a new battle starts when the trace time t falls back) it reads the line role units (role starts with "line")
and prints the line spread (largest distance between two line units at one tick: median and p90) and the share of line
unit samples whose task is not a line task (Line, fights, H2, holds, PKW1, CO1, LC1, PR1, PR2). It streams the log and
never prints it. Reference values: 20261111_182324 battle 1 p90 93 m, 10 % away; 20261121_142115 battle 2 145 m, 18 %;
20261121_202222 135 m, 10 %.
The depth is the largest spread of the line units along the forward direction (towards the enemy): the direction from
the line centroid to the enemy centroid at that tick when the trace has E1 lines, otherwise the direction from the line
centroid at the first tick of the battle to the one at the last tick (the army advances).
"""
import collections
import math
import os
import re
import statistics
import sys

PAT = re.compile(r"^(\S+) t=(\d+) (A1\.\d+) (\S+) \((-?[\d.]+),(-?[\d.]+)\).*?\| task: (.*?) \| doing:")
ENEMY_PAT = re.compile(r"^(\S+) t=(\d+) (E1\.\d+) (\S+) \((-?[\d.]+),(-?[\d.]+)\)")
LINE_TASKS = ("Line", "fights", "H2", "holds", "PKW1", "CO1", "LC1", "PR1", "PR2", "PHX1")
MIN_TICKS = 5


def battles(path):
    """[(line, enemy)] per battle. line is {tick: {uid: (x, z, task)}} for the line role units,
    enemy is {tick: [(x, z), ...]} for the E1 units (empty when the trace has none)."""
    out, cur, last = [], None, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = PAT.match(line)
            e = None if m else ENEMY_PAT.match(line)
            if not m and not e:
                continue
            t = int(m.group(2) if m else e.group(2))
            if last is None or t < last - 20:
                cur = (collections.defaultdict(dict), collections.defaultdict(list))
                out.append(cur)
            last = t
            if m:
                if m.group(4).startswith("line"):
                    cur[0][t][m.group(3)] = (float(m.group(5)), float(m.group(6)), m.group(7))
            else:
                cur[1][t].append((float(e.group(5)), float(e.group(6))))
    return out


def measure(b):
    """(ticks, median spread, p90 spread, away share in percent) of one battle, or None when too short."""
    spreads, away, n = [], 0, 0
    for t in sorted(b):
        pts = list(b[t].values())
        if len(pts) > 1:
            spreads.append(max(math.dist(a[:2], c[:2]) for a in pts for c in pts))
        for v in pts:
            n += 1
            if not v[2].split(":")[0].startswith(LINE_TASKS):
                away += 1
    if len(spreads) < MIN_TICKS or not n:
        return None
    q = sorted(spreads)
    return len(b), statistics.median(spreads), q[int(len(q) * 0.9)], 100.0 * away / n


def centroid(points):
    """Mean (x, z) of a non-empty list of points."""
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def depths(line, enemy):
    """([depth per tick], mode). Depth is the max minus min of the line units' projection on the forward
    direction. Mode is 'enemy' when the battle has enemy samples (forward = line centroid to enemy centroid
    at that tick, ticks without enemy samples are skipped), else 'fallback' (one fixed direction per battle)."""
    ticks = sorted(t for t in line if len(line[t]) > 1)
    mode = "enemy" if enemy else "fallback"
    fallback = (0.0, 0.0)
    if mode == "fallback":
        starts = [t for t in sorted(line) if line[t]]
        if not starts:
            return [], mode
        a = centroid([v[:2] for v in line[starts[0]].values()])
        c = centroid([v[:2] for v in line[starts[-1]].values()])
        fallback = (c[0] - a[0], c[1] - a[1])
    out = []
    for t in ticks:
        pts = [v[:2] for v in line[t].values()]
        if mode == "enemy":
            if t not in enemy:
                continue
            ec, lc = centroid(enemy[t]), centroid(pts)
            fx, fz = ec[0] - lc[0], ec[1] - lc[1]
        else:
            fx, fz = fallback
        norm = math.hypot(fx, fz)
        if norm == 0:
            continue
        fx, fz = fx / norm, fz / norm
        dots = [x * fx + z * fz for x, z in pts]
        out.append(max(dots) - min(dots))
    return out, mode


def newest_session(root):
    names = sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))
    return os.path.join(root, names[-1]) if names else None


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.join(os.path.dirname(here), "sessions")
    if not os.path.isdir(root) and os.path.isdir(os.path.join(os.path.dirname(here), "sitzungen")):  # EN1: old folder name
        root = os.path.join(os.path.dirname(here), "sitzungen")
    folders = argv or [newest_session(root)]
    for folder in folders:
        if not folder:
            print("no session folder")
            continue
        path = os.path.join(folder, "twai_trace_log.txt")
        if not os.path.isfile(path):
            print("%s: no twai_trace_log.txt" % os.path.basename(folder))
            continue
        for i, (line, enemy) in enumerate(battles(path)):
            r = measure(line)
            if r:
                text = ("%s battle %d: %d samples, line spread median %.0f m, p90 %.0f m, %.0f %% of line samples away"
                        % ((os.path.basename(folder.rstrip("/\\")), i + 1) + r))
                d, mode = depths(line, enemy)
                if len(d) >= MIN_TICKS:
                    ds = sorted(d)
                    depth = "depth median %.0f m, p90 %.0f m" % (statistics.median(d), ds[int(len(ds) * 0.9)])
                else:
                    depth = "depth n/a"
                print("%s, %s (fwd %s)" % (text, depth, mode))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
