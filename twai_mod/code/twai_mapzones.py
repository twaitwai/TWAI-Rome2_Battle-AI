"""twai_mapzones.py - MZ1: deployment zones on the battle map photo.

The owner (fact): on the preview map the AI army always stands in the RED box (AI deployment zone), the player in the
YELLOW/ORANGE box. Claude often misses the red box because it is drawn very dark (about RGB 33,10,6). This module
  - scans the map crop with PIL for red and yellow box edges (rows or columns with >= 50 % coverage),
  - sorts Claude's army markers into player and AI by side and colour (ai_colors / player_colors from
    twai_map_calib.json),
  - builds a missing AI marker from the red edge that faces the player (the AI deploys in a line on that edge) and
    a missing player marker from the yellow edge that faces the AI,
  - keeps the deployment state for the calibration (DeployState), so it does not use the live state of a running fight.
Switch: MAPZONES_ON. Off = old behaviour (no scan, old colour fallback, live state)."""

MAPZONES_ON = True

GRID = 24
AI_COLORS = ["red", "crimson", "maroon", "dark red"]          # default when twai_map_calib.json has no ai_colors
PLAYER_COLORS = ["yellow", "orange", "gold", "amber"]
COVER = 0.5          # share of a row (column) that must have the zone colour to count as a box edge
RED_MIN_R = 25       # dark red tolerant: R >= 25, R >= 2.4 G, R >= 3 B
RED_RG = 2.4
RED_RB = 3.0
YEL_MIN_R = 25       # yellow/orange: R >= 25, 0.45 R <= G <= 1.05 R, B <= 0.25 R
YEL_G_LO, YEL_G_HI, YEL_B = 0.45, 1.05, 0.25

PROMPT_NOTE = ("  Deployment zones: a RED box or line is the AI's deployment zone (side \"enemy\"), a YELLOW or ORANGE box "
               "is the player's zone (side \"player\").\n  Report faint or dark edges too (the red edge is often very "
               "dark), one marker per zone at the middle of the edge that faces the other zone.\n")


def is_red(r, g, b):
    return r >= RED_MIN_R and r >= RED_RG * g and r >= RED_RB * b


def is_yellow(r, g, b):
    return r >= YEL_MIN_R and YEL_G_LO * r <= g <= YEL_G_HI * r and b <= YEL_B * r


def _lines(count, sumpos, length, n, k, orient):
    """Groups neighbouring rows (columns) with enough coverage into edges. Position in grid units (0..GRID)."""
    out, run = [], []
    for i in range(n + 1):
        if i < n and count[i] >= COVER * length:
            run.append(i)
            continue
        if run:
            c = sum(count[j] for j in run)
            mid = sum(sumpos[j] for j in run) / float(c) if c else length / 2.0
            out.append({"o": orient, "pos": round((sum(run) / float(len(run)) + 0.5) * k, 2),
                        "mid": round((mid + 0.5) * GRID / length, 2), "px": [run[0], run[-1]]})
            run = []
    return out


def scan(path):
    """Pixel scan of the map crop. Returns {"size": [w, h], "red": [edges], "yellow": [edges], "boxes": {...}};
    an edge is {"o": "h"|"v", "pos": grid row (h) or column (v), "mid": middle along the edge, "px": [first, last]}."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    w, h = im.size
    data = list(im.getdata())
    res = {"size": [w, h]}
    for name, f in (("red", is_red), ("yellow", is_yellow)):
        rc, rs, cc, cs = [0] * h, [0] * h, [0] * w, [0] * w
        for i, (r, g, b) in enumerate(data):
            if f(r, g, b):
                y, x = divmod(i, w)
                rc[y] += 1
                rs[y] += x
                cc[x] += 1
                cs[x] += y
        res[name] = _lines(rc, rs, w, h, GRID / float(h), "h") + _lines(cc, cs, h, w, GRID / float(w), "v")
    res["boxes"] = {n: box(res[n]) for n in ("red", "yellow")}
    return res


def scan_safe(path):
    try:
        return scan(path)
    except Exception:  # noqa  (no PIL, unreadable file: no zones, old behaviour)
        return None


def box(edges):
    """Zone box [row0, col0, row1, col1] in grid units from the edges of one colour (missing side = map edge)."""
    if not edges:
        return None
    hs = [e["pos"] for e in edges if e["o"] == "h"]
    vs = [e["pos"] for e in edges if e["o"] == "v"]
    r0, r1 = (min(hs), max(hs)) if len(hs) > 1 else (0.0, float(GRID))
    c0, c1 = (min(vs), max(vs)) if len(vs) > 1 else (0.0, float(GRID))
    if len(hs) == 1 and not vs:
        r0 = r1 = hs[0]
    if len(vs) == 1 and not hs:
        c0 = c1 = vs[0]
    return [r0, c0, r1, c1]


def _has(m, colors):
    c = str(m.get("color", "")).lower()
    return any(x.lower() in c for x in colors)


def _centre(ms):
    """Middle of markers in grid units (cell [r, c] has its middle at r + 0.5, c + 0.5)."""
    return (sum(m["cell"][0] for m in ms) / len(ms) + 0.5, sum(m["cell"][1] for m in ms) / len(ms) + 0.5)


def _box_centre(edges):
    b = box(edges)
    return ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0) if b else None


def marker_from(edges, ref, color, side):
    """Marker on the edge nearest to ref (row, col in grid units); without ref at the middle of the zone box."""
    if not edges:
        return None
    if ref is None:
        r, c = _box_centre(edges)
    else:
        e = min(edges, key=lambda e: abs(e["pos"] - (ref[0] if e["o"] == "h" else ref[1])))
        # the army stands on that edge, opposite the other army (column of the reference on a row edge)
        r, c = (e["pos"], ref[1]) if e["o"] == "h" else (ref[0], e["pos"])
    return {"cell": [round(r - 0.5, 2), round(c - 0.5, 2)], "color": color, "side": side, "source": "zone scan"}


def split(armies, zones=None, calib=None):
    """Player and AI markers. AI = side "enemy" or an AI colour; player = side "player" or a player colour.
    Missing markers come from the zone scan. Returns (player, enemy) lists."""
    calib = calib or {}
    ai_cols = calib.get("ai_colors") or AI_COLORS
    pl_cols = calib.get("player_colors") or PLAYER_COLORS
    armies = [m for m in (armies or []) if isinstance(m, dict) and m.get("cell")]
    player = [m for m in armies if m.get("side") == "player" or (m.get("side") != "enemy" and _has(m, pl_cols))]
    enemy = [m for m in armies if m not in player and (m.get("side") == "enemy" or _has(m, ai_cols))]
    zones = zones or {}
    red, yel = zones.get("red") or [], zones.get("yellow") or []
    if not enemy and red:
        ref = _centre(player) if player else _box_centre(yel)
        m = marker_from(red, ref, "red", "enemy")
        if m:
            enemy = [m]
    if not player and yel and enemy:
        m = marker_from(yel, _centre(enemy), "yellow", "player")
        if m:
            player = [m]
    return player, enemy


# ---------------------------------------------------------------- deployment state for the calibration

def _both_sides(st):
    us = (st or {}).get("units") or []
    alive = [u for u in us if u.get("men", 0) > 0 and u.get("kind") != "ship"]
    return any(u.get("side") == "A" for u in alive) and any(u.get("side") == "E" for u in alive)


class DeployState:
    """Wraps the terrain function of twai_general2: calibrates with the positions at deployment (the last state with
    both armies before the battle starts), not with the live state of the fight. Falls back to the live state."""

    def __init__(self, fn):
        self.fn, self.st0, self.frozen = fn, None, False

    def see(self, st, last=False):
        if self.frozen:
            return
        if _both_sides(st):
            self.st0 = dict(st, units=[dict(u) for u in st.get("units", [])])
        if last and self.st0 is not None:
            self.frozen = True

    def __call__(self, st, quiet=False):
        return self.fn(self.st0 if self.st0 is not None else st, quiet)


def wrap(fn):
    return DeployState(fn) if (MAPZONES_ON and fn is not None) else fn


def see(fn, st, last=False):
    """Hook for twai_general2: deployment phase (last False) and every battle tick (last True, freezes once)."""
    if isinstance(fn, DeployState):
        fn.see(st, last)
