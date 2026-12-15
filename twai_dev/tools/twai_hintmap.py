"""twai_hintmap.py - draw a village map (houses, deployment zones, AI hint polylines, gaps) and the unit positions of a
session as PNG files.

Usage (from any folder):
  python twai_dev\\tools\\twai_hintmap.py <session folder> [map name] [--karten <twai_karten folder>]
                                        [--times 10:31:50,10:35:14,10:36:10]
                                        [--tracks <csv> [--out <png>] [--title <text>]] [--rot <deg> [--off <x,z>]]
--tracks: columns t,uid,x,z (a header row is allowed). Draws the map once with the track of every unit as a coloured
polyline (start = dot, end = square, label = unit id, a time tick every 60 s) into --out (default hintmap_tracks.png
in the session folder); the moments sheet is then not drawn.
--rot / --off (VIL1 fix 15.12.): the map as the game placed it turned by <deg> (counterclockwise, x east, z north) about
the tile centre and moved by <x,z> m, the turned model of twai_village.load (the transform the fingerprint match logs).
map name: the tile of the VIL1 pick, e.g. roman_minor_city_c (default: read from the VIL1 line of twai_general_log.txt).
Writes into the session folder: hintmap_clean.png (map + hints only) and hintmap_moments.png (one panel per time).
Coordinates are the battle coordinates of the logs: x east, z north (north is up), metres.
Sources: hint polylines, houses, cliffs, deployment zones and gaps come from the map dump (twai_karten) through
twai_village.VillageModel / twai_stadt.City, the same code the AI uses. Unit positions come from twai_heights_log.txt
(both sides, the last logged position of each unit up to the time); tick and clock time are tied by the lines of twai_trace_log.txt.
Needs Pillow (no matplotlib)."""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "twai_mod", "code")
sys.path.insert(0, CODE)

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import twai_paths as P  # noqa: E402
import twai_stadt as S  # noqa: E402
import twai_village as V  # noqa: E402

# colour per hint type name (chosen here for readability)
COL = {
    "siege_street_edge": (30, 30, 30),
    "siege_area_node": (60, 150, 60),
    "siege_intersection_node": (200, 120, 0),
    "siege_entry_node": (210, 0, 160),
    "siege_area_connection_edge": (0, 150, 190),
    "fort_approach": (130, 70, 20),
    "fort_perimeter": (150, 150, 150),
    "beach_landing": (0, 120, 255),                  # type 19: the lines the game's landings use (LND1 last metre slot)
    "beach_landing_fort_approach": (255, 0, 200),   # type 36: the town approach path next to a beach line
}
RED, BLUE = (205, 30, 30), (30, 70, 215)
MARGIN_M = 60.0
PANEL_W = 1100


def font(size):
    for n in ("arial.ttf", "DejaVuSans.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default()


# ---------------------------------------------------------------- map data

def load_model(karten, name, xf=None):
    cand = [(t, z) for t, z in V.minor_maps(karten) if t.split("/")[-1] == name or t == name]
    if not cand:
        raise SystemExit("map %s not found in %s" % (name, karten))
    return V.load(karten, *cand[0], xf)


def hint_lines(m):
    """{type name: [polyline [(x, z)]]} of both hint files, game coordinates (every polyline of every item)."""
    res = {}
    for _f, (_nm, out, types) in m.city.hints.items():
        for t, ix in types.items():
            for i in ix:
                for pl in (out[i] if 0 <= i < len(out) else ()):
                    if len(pl) >= 2:
                        res.setdefault(S.HINT_TYPES.get(t, "type_%d" % t), []).append([S.to_game(x, y) for x, y in pl])
    return res


# ---------------------------------------------------------------- session data

def vil_map_name(session):
    with open(os.path.join(session, "twai_general_log.txt"), encoding="utf-8", errors="replace") as f:
        for ln in f:
            r = re.search(r"VIL1: village map picked (\S+) ", ln)
            if r:
                return r.group(1)
    return None


def secs(h):
    a = [int(v) for v in h.split(":")]
    return a[0] * 3600 + a[1] * 60 + (a[2] if len(a) > 2 else 0)


def tick_clock(session):
    """[(clock seconds, tick)] from the trace lines 'hh:mm:ss t=<tick> ...'."""
    rows = {}
    rx = re.compile(r"^(\d\d:\d\d:\d\d) t=(\d+) ")
    with open(os.path.join(session, "twai_trace_log.txt"), encoding="utf-8", errors="replace") as f:
        for ln in f:
            r = rx.match(ln)
            if r:
                rows[int(r.group(2))] = secs(r.group(1))
    return sorted((s, t) for t, s in rows.items())


def positions(session):
    """{tick: {unit id: (x, z)}} of twai_heights_log.txt (lines 'tick id x z alt')."""
    res = {}
    with open(os.path.join(session, "twai_heights_log.txt"), encoding="utf-8", errors="replace") as f:
        for ln in f:
            p = ln.split()
            if len(p) >= 4 and p[0].isdigit() and (p[1].startswith("A1.") or p[1].startswith("E1.")):
                res.setdefault(int(p[0]), {})[p[1]] = (float(p[2]), float(p[3]))
    return res


def units_at(clock, ticks, pos):
    """Unit positions at a clock time: the tick of the nearest trace line, then the nearest logged tick at or before it."""
    s = secs(clock)
    tk = min(ticks, key=lambda a: abs(a[0] - s))[1]
    cur, last = {}, None
    for t in sorted(pos):   # the log holds only some units per tick: the last known position of each unit up to the tick
        if t > tk:
            break
        cur.update(pos[t])
        last = t
    return (last if last is not None else tk), cur


# ---------------------------------------------------------------- drawing

class View:
    def __init__(self, bbox, width):
        self.x0, self.x1, self.z0, self.z1 = bbox
        self.k = width / (self.x1 - self.x0)
        self.w = width
        self.h = int((self.z1 - self.z0) * self.k)

    def px(self, p):
        return ((p[0] - self.x0) * self.k, (self.z1 - p[1]) * self.k)


def draw_map(m, hl, view, units=None, title="", tracks=None):
    """One image: background, cliffs, zones, houses, hints, gaps, legend, axes, optional units."""
    pad_l, pad_b, pad_t = 70, 50, 40
    img = Image.new("RGB", (view.w + pad_l + 20, view.h + pad_b + pad_t), (255, 255, 255))
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d, o = ImageDraw.Draw(img), ImageDraw.Draw(ov)
    F, FS = font(15), font(12)

    def P_(p):
        a = view.px(p)
        return (a[0] + pad_l, a[1] + pad_t)
    d.rectangle([pad_l, pad_t, pad_l + view.w, pad_t + view.h], fill=(238, 240, 232), outline=(120, 120, 120))
    # grid every 100 m
    gx = int(view.x0 // 100 + 1) * 100
    while gx < view.x1:
        a, b = P_((gx, view.z0)), P_((gx, view.z1))
        d.line([a, b], fill=(214, 216, 208))
        d.text((a[0] - 12, pad_t + view.h + 6), str(gx), fill=(60, 60, 60), font=FS)
        gx += 100
    gz = int(view.z0 // 100 + 1) * 100
    while gz < view.z1:
        a, b = P_((view.x0, gz)), P_((view.x1, gz))
        d.line([a, b], fill=(214, 216, 208))
        d.text((pad_l - 40, a[1] - 7), str(gz), fill=(60, 60, 60), font=FS)
        gz += 100
    d.text((pad_l + view.w // 2 - 60, pad_t + view.h + 26), "x east (m)", fill=(0, 0, 0), font=F)
    d.text((4, pad_t + view.h // 2), "z (m)", fill=(0, 0, 0), font=F)
    d.text((pad_l, 8), title, fill=(0, 0, 0), font=F)
    # cliffs (terrain outlines) light grey, houses brown
    for poly in m.city.cliffs or []:
        if len(poly) > 2:
            o.polygon([P_(S.to_game(x, y)) for x, y in poly], fill=(150, 150, 150, 70))
    for h in m.houses:
        o.polygon([P_(q) for q in h[4]], fill=(160, 110, 70, 190), outline=(100, 60, 30, 255))
    img.paste(Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"))
    d = ImageDraw.Draw(img)
    # deployment zones: outlines only (zone 0 = attacker side box, the other = the village zone)
    for al, qs in m.zones.items():
        for q in qs:
            if len(q) >= 3:
                pts = [P_(p) for p in q] + [P_(q[0])]
                d.line(pts, fill=(235, 150, 0) if al else (120, 120, 120), width=2)
    # hints
    order = ["fort_perimeter", "siege_area_node", "siege_area_connection_edge", "siege_street_edge",
             "siege_intersection_node", "siege_entry_node", "fort_approach"]
    for t in order + [k for k in hl if k not in order]:
        for pl in hl.get(t, []):
            d.line([P_(p) for p in pl], fill=COL.get(t, (90, 90, 200)),
                   width=5 if t.startswith("beach_landing") else 3 if t == "siege_street_edge" else 2)
    # gaps and plaza
    for g in m.gaps:
        a = P_(g["pt"])
        d.ellipse([a[0] - 7, a[1] - 7, a[0] + 7, a[1] + 7], outline=(210, 0, 160), width=3)
        d.text((a[0] + 9, a[1] - 18), "%s %dm" % (g["name"], round(g["width"])), fill=(150, 0, 110), font=F)
    c = P_(m.plaza)
    d.polygon([(c[0], c[1] - 9), (c[0] + 9, c[1]), (c[0], c[1] + 9), (c[0] - 9, c[1])], fill=(255, 215, 0), outline=(0, 0, 0))
    d.text((c[0] + 11, c[1] - 7), "plaza", fill=(0, 0, 0), font=F)
    # units
    for uid, (x, z) in sorted((units or {}).items()):
        a = P_((x, z))
        col = RED if uid.startswith("A") else BLUE
        d.ellipse([a[0] - 6, a[1] - 6, a[0] + 6, a[1] + 6], fill=col, outline=(255, 255, 255))
        d.text((a[0] + 7, a[1] - 7), uid, fill=col, font=FS)
    if tracks:
        draw_tracks(d, P_, tracks, FS)
    # legend
    items = [(t, COL.get(t, (90, 90, 200))) for t in order + [k for k in hl if k not in order] if t in hl]
    items += [("house", (160, 110, 70)), ("deployment zone (village)", (235, 150, 0)), ("gap / entry", (210, 0, 160))]
    if units:
        items += [("A1.x AI", RED), ("E1.x player", BLUE)]
    lx, ly = pad_l + view.w - 250, pad_t + 8
    d.rectangle([lx - 8, ly - 6, lx + 245, ly + 18 * len(items) + 2], fill=(255, 255, 255), outline=(150, 150, 150))
    for n, col in items:
        d.rectangle([lx, ly + 3, lx + 22, ly + 11], fill=col)
        d.text((lx + 30, ly), n, fill=(0, 0, 0), font=FS)
        ly += 18
    return img


TRACK_COLS = [(205, 30, 30), (30, 70, 215), (0, 140, 60), (230, 120, 0), (140, 0, 170), (0, 150, 190), (120, 80, 20),
              (200, 0, 120), (90, 90, 90), (170, 150, 0), (0, 0, 0), (110, 190, 40)]


def read_tracks(path):
    """{uid: [(t, x, z)]} of a csv with the columns t,uid,x,z (header row allowed), sorted by t."""
    res = {}
    with open(path, encoding="utf-8") as f:
        for ln in f:
            p = ln.strip().split(",")
            if len(p) < 4:
                continue
            try:
                row = (float(p[0]), float(p[2]), float(p[3]))
            except ValueError:
                continue
            res.setdefault(p[1], []).append(row)
    return {k: sorted(v) for k, v in res.items()}


def draw_tracks(d, P_, tracks, FS):
    """Polyline per unit (colour by order of the ids), dot at the start, square at the end, a small tick every 60 s."""
    for i, uid in enumerate(sorted(tracks, key=lambda u: (u[0], int(u.split(".")[-1]) if u.split(".")[-1].isdigit() else 0))):
        pts = tracks[uid]
        col = TRACK_COLS[i % len(TRACK_COLS)]
        if len(pts) >= 2:
            d.line([P_((x, z)) for _t, x, z in pts], fill=col, width=3)
        last_k = -1
        for t, x, z in pts:
            if int(t // 60) != last_k:
                last_k = int(t // 60)
                a = P_((x, z))
                d.ellipse([a[0] - 2, a[1] - 2, a[0] + 2, a[1] + 2], fill=col)
        a, b = P_(pts[0][1:]), P_(pts[-1][1:])
        d.ellipse([a[0] - 5, a[1] - 5, a[0] + 5, a[1] + 5], fill=col, outline=(255, 255, 255))
        d.rectangle([b[0] - 5, b[1] - 5, b[0] + 5, b[1] + 5], fill=col, outline=(255, 255, 255))
        d.text((a[0] + 7, a[1] - 7), uid, fill=col, font=FS)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("session")
    ap.add_argument("map", nargs="?")
    ap.add_argument("--karten")
    ap.add_argument("--times", default="10:31:50,10:35:14,10:36:10")
    ap.add_argument("--tracks")
    ap.add_argument("--out")
    ap.add_argument("--title", default="")
    ap.add_argument("--rot", type=float, default=None)
    ap.add_argument("--off", default="0,0")
    a = ap.parse_args()
    ses = os.path.abspath(a.session)
    name = a.map or vil_map_name(ses)
    if not name:
        raise SystemExit("no map name given and no VIL1 pick in twai_general_log.txt")
    karten = a.karten or P.data_path(P.game_dir(), "twai_karten") if P.game_dir() else a.karten
    if not karten or not os.path.isdir(karten):
        karten = os.path.join(os.path.dirname(os.path.dirname(HERE)), "twai_mod", "data", "twai_karten")
    xf = None
    if a.rot is not None:
        ox, oz = (float(v) for v in a.off.split(","))
        xf = (a.rot, ox, oz)
    m = load_model(karten, name.split("/")[-1], xf)
    hl = hint_lines(m)
    print("map %s %s: houses %d%s" % (m.tile, m.size, len(m.houses),
                                      (", turned by %.0f deg, offset (%.0f, %.0f) m" % m.xf) if getattr(m, "xf", None) else ""))
    for t, pls in sorted(hl.items()):
        print("  hint %-28s %3d polylines" % (t, len(pls)))
    if a.tracks:
        tr = read_tracks(a.tracks)
        pts = [p for h in m.houses for p in h[4]] + [g["pt"] for g in m.gaps]   # the far hint lines would shrink the tracks
        pts += [(x, z) for v in tr.values() for _t, x, z in v]
        xs, zs = [p[0] for p in pts], [p[1] for p in pts]
        view = View((min(xs) - MARGIN_M, max(xs) + MARGIN_M, min(zs) - MARGIN_M, max(zs) + MARGIN_M), PANEL_W)
        title = a.title or "%s (%s)%s  unit tracks" % (m.tile.split("/")[-1], m.size,
                                                      (" turned %.0f deg" % m.xf[0]) if getattr(m, "xf", None) else "")
        out = a.out or os.path.join(ses, "hintmap_tracks.png")
        draw_map(m, hl, view, None, title, tr).save(out)
        print("wrote", out)
        n_in = sum(1 for v in tr.values() for _t, x, z in v if m.in_house(x, z))
        print("track points inside houses: %d of %d" % (n_in, sum(len(v) for v in tr.values())))
        return
    pos = positions(ses)
    ticks = tick_clock(ses)
    pts = [p for pls in hl.values() for pl in pls for p in pl] + [g["pt"] for g in m.gaps]
    for t in pos:
        pts += list(pos[t].values())
    xs, zs = [p[0] for p in pts], [p[1] for p in pts]
    view = View((min(xs) - MARGIN_M, max(xs) + MARGIN_M, min(zs) - MARGIN_M, max(zs) + MARGIN_M), PANEL_W)
    title = "%s (%s)  hint polylines of the map dump, battle coordinates" % (m.tile.split("/")[-1], m.size)
    out1 = os.path.join(ses, "hintmap_clean.png")
    draw_map(m, hl, view, None, title).save(out1)
    imgs = []
    for c in a.times.split(","):
        t, u = units_at(c.strip(), ticks, pos)
        imgs.append(draw_map(m, hl, view, u, "%s  |  %s (tick %d)" % (title.split("  ")[0], c.strip(), t)))
    W, H = imgs[0].size
    sheet = Image.new("RGB", (W, H * len(imgs)), (255, 255, 255))
    for i, im in enumerate(imgs):
        sheet.paste(im, (0, i * H))
    out2 = os.path.join(ses, "hintmap_moments.png")
    sheet.save(out2)
    print("wrote", out1)
    print("wrote", out2)


if __name__ == "__main__":
    main()
