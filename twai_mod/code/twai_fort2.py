"""twai_fort2.py - FORT2 (owner answers of 28.11. to the FORT1 questions): fort battles, second step.

1. Detection: every encampment tile of the map dump (encampments/* in the FORT1 packs, not only the first one) gets its
   palisade square fitted from its fort_wall pieces, whatever its turn and shift: the turn from the piece directions
   (four fold circular mean, the direction convention picked by the minimum area box of the piece positions), then the
   wall lines, gaps (openings of about 20 m), screens, sides and the inside box in that frame. A wall set that is no
   closed square or rectangle (two long lines each way, covering their sides) is no fort (a village palisade). The
   FORT1 deployment check stays (judge); the other tiles are judged when the first one does not fit (judge_alts).
2. Palisades cannot be climbed; fire missiles and artillery can break them. breacher: artillery, or a missile type with
   a flaming projectile (twai_siege.flaming_projectile). Attacker: logged as an option (no order: the palisade pieces
   have no building number in the state). Defender: a breach can only come from such units; the harassing riders take
   them first among his uncovered missiles.
3. Towers (capture points capture_point_tower_only of the tile, radius from the map): defender archers hold the most
   threatened tower areas first (then the FORT1 wall places); towers_update tracks who holds each area (a side change
   after FORT2_TAKE_S with only the other side in it); attacker: staging points and waiting riders and general stand
   out of the range of his towers (twai_siege.ATT_TOWER_RANGE_M, as city towers), a unit inside takes a tower area
   when the local power ratio is at least twai_sitprofile.STRONG. FORT2b (owner 29.11.): any unit kind takes a tower
   (foot, riders, the general), every tower starts on the defender side, the owner model (holder) is the one source;
   the defender retakes a lost tower the same way (the general only without a shock threat near him).
4. Defence mode (decided once): mass (more men and cost per man under twai_sitprofile.QUAL_HIGH, the VIL1 attack_mode
   rule) with a power ratio at least twai_sitprofile.WEAK goes out and fights a field battle in front of the palisade
   (no FORT1 group, the anchor moves out); else it stays inside (FORT1 defence).
5. Riders ride out only when their power against his riders is at least WEAK; the general rides with them when it is
   at least STRONG (part switch FORT2_GENERAL) and comes back when it falls under WEAK.
6. A rider inside goes out again after FORT2_AGAIN_S when no threat stands near it or at its flank spot, no enemy is
   inside and a gap is free.
7. Give-up: a fort battle keeps kind field and its campaign battle type, so twai_giveup gives the field profile and the
   hopeless groups run before the fort groups (checked in test_twai_fort2).
Switch FORT2_ON (default True): off, FORT1 runs as before. Never raises into the tick (the FORT1 hooks catch). No import
of twai_tactics. Numbers marked guessed are TWAI guesses; owner values come from the existing constants named above."""
import glob
import math
import os
import sys

import twai_village as VIL

FORT2_ON = True
FORT2_GENERAL = True          # part switch: the general may ride out with the riders (owner 28.11., answer 5)
FORT2_SNAP_DEG = 0.05         # a palisade turned less than this counts as not turned (keeps the FORT1 numbers exact)
FORT2_LINE_TOL = 1.5          # map units, as FORT1 wall_lines: pieces this close across a line are one line
FORT2_SQUARE_COVER = 0.6      # guessed: each side of the box is at least this share covered by wall pieces
FORT2_SQUARE_ASPECT = 2.0     # guessed: the longer side of the box is at most this many times the shorter
FORT2_AGAIN_S = 30            # guessed (owner to confirm): a rider back inside may go out again this long after
FORT2_TAKE_S = 30             # owner 29.11.: a unit (any kind) alone in a tower area this long has taken the tower
FORT2_TOWER_LOCAL_M = 60.0    # guessed: the power ratio for a tower take counts units this close to the tower
FORT2_RANGE_MARGIN_M = 10.0   # guessed: waiting places stand this far beyond the tower range
SRC = "FORT2"


def on():
    F = sys.modules.get("twai_fort")
    return bool(FORT2_ON and (F is None or F.FORT1_ON))


def _F():
    return sys.modules.get("twai_fort") or __import__("twai_fort")


def _SP():
    try:
        return sys.modules.get("twai_sitprofile") or __import__("twai_sitprofile")
    except Exception:  # noqa
        return None


def _val(name, default):
    sp = _SP()
    return float(getattr(sp, name, default)) if sp is not None else default


def tower_range():
    """Tower range of city towers (twai_siege.ATT_TOWER_RANGE_M, owner 05.11.: 160 m, upgraded 190 m)."""
    try:
        return float((sys.modules.get("twai_siege") or __import__("twai_siege")).ATT_TOWER_RANGE_M)
    except Exception:  # noqa
        return 190.0


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _add(p, v, k=1.0):
    return (p[0] + v[0] * k, p[1] + v[1] * k)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _snap(v):
    return tuple(0.0 if abs(c) < 1e-12 else c for c in v)


def _say(tac, s, key, text):
    if key not in s["said"]:
        s["said"].add(key)
        tac.log(text)


# ---------------------------------------------------------------- 1. the palisade square, any turn and shift

def _phi(d, conv):
    """Running direction of a wall piece (degrees, map frame) from its dir: convention A as FORT1 (|sin dir| > 0.7
    runs along x), B the mirrored one."""
    return (90.0 - d) if conv == "A" else (d - 90.0)


def _mean4(angles):
    """Four fold circular mean (degrees, in -45..45): the turn of a set of square directions."""
    sx = sum(math.cos(math.radians(4 * a)) for a in angles)
    sy = sum(math.sin(math.radians(4 * a)) for a in angles)
    if abs(sx) < 1e-12 and abs(sy) < 1e-12:
        return 0.0
    return math.degrees(math.atan2(sy, sx)) / 4.0


def _box_area(pts, th):
    c, s = math.cos(math.radians(th)), math.sin(math.radians(th))
    us = [x * c + y * s for x, y in pts]
    vs = [-x * s + y * c for x, y in pts]
    return (max(us) - min(us)) * (max(vs) - min(vs))


def pos_angle(pts):
    """Turn (degrees, -45..45) of the minimum area box of the points: 1 degree steps, then 0.05 near the best."""
    best = min(range(-45, 45), key=lambda a: _box_area(pts, a))
    fine = [best + k * 0.05 for k in range(-20, 21)]
    a = min(fine, key=lambda a: _box_area(pts, a))
    return ((a + 45.0) % 90.0) - 45.0


def _adiff(a, b):
    return abs(((a - b + 45.0) % 90.0) - 45.0)


def fit_angle(walls):
    """(turn in degrees, convention) of the palisade: the piece directions give the exact turn, the position box picks
    the direction convention. A turn under FORT2_SNAP_DEG is 0."""
    pts = [(b["x"], b["y"]) for b in walls]
    tp = pos_angle(pts) if len(pts) >= 3 else 0.0
    best = None
    for conv in ("A", "B"):
        ta = _mean4([_phi(b.get("dir") or 0.0, conv) for b in walls])
        dd = _adiff(ta, tp)
        if best is None or dd < best[0] - 1e-9:
            best = (dd, ta, conv)
    th = best[1]
    if abs(th) < FORT2_SNAP_DEG:
        th = 0.0
    return th, best[2]


class Frame:
    """Map frame turned by th degrees: local (u, v) <-> map (x, y) <-> game (x, z)."""

    def __init__(self, th, conv="A"):
        self.th, self.conv = th, conv
        self.c, self.s = math.cos(math.radians(th)), math.sin(math.radians(th))
        if th == 0.0:
            self.c, self.s = 1.0, 0.0

    def local(self, x, y):
        return x * self.c + y * self.s, -x * self.s + y * self.c

    def map(self, u, v):
        return u * self.c - v * self.s, u * self.s + v * self.c

    def game(self, u, v):
        return VIL._S().to_game(*self.map(u, v))

    def along_u(self, b):
        return abs(math.cos(math.radians(_phi(b.get("dir") or 0.0, self.conv) - self.th))) > 0.7


def lines(walls, fr):
    """Palisade lines in the local frame: (main lines, screens, piece spacing), each line horiz (runs along u), c (the
    fixed coordinate), vals (sorted)."""
    F = _F()
    out = []
    for b in walls:
        horiz = fr.along_u(b)
        u, v = fr.local(b["x"], b["y"])
        c, val = (v, u) if horiz else (u, v)
        ln = next((l for l in out if l["horiz"] == horiz and abs(l["c"] - c) <= FORT2_LINE_TOL), None)
        if ln is None:
            ln = {"horiz": horiz, "c": c, "vals": []}
            out.append(ln)
        ln["vals"].append(val)
    diffs = []
    for l in out:
        l["vals"].sort()
        diffs += [b - a for a, b in zip(l["vals"], l["vals"][1:]) if b - a > 0.5]
    step = sorted(diffs)[len(diffs) // 2] if diffs else 5.0
    main = [l for l in out if len(l["vals"]) > F.FORT1_SCREEN_MAX]
    return main, [l for l in out if len(l["vals"]) <= F.FORT1_SCREEN_MAX], step


def square_ok(main, step):
    """(True, why) when the main lines close a square or rectangle: two long lines each way at the box edges, each
    covering FORT2_SQUARE_COVER of its side, the box not longer than FORT2_SQUARE_ASPECT times its width."""
    hz = sorted(l["c"] for l in main if l["horiz"])
    vt = sorted(l["c"] for l in main if not l["horiz"])
    if len(hz) < 2 or len(vt) < 2:
        return False, "%d and %d long wall lines (need 2 each way)" % (len(hz), len(vt))
    lu, lv = vt[-1] - vt[0], hz[-1] - hz[0]
    if min(lu, lv) < 4 * step or max(lu, lv) > FORT2_SQUARE_ASPECT * min(lu, lv):
        return False, "box %.0f x %.0f map units is no square" % (lu, lv)
    for l in main:
        if l["c"] not in (hz[0], hz[-1], vt[0], vt[-1]):
            continue
        side = lu if l["horiz"] else lv
        lo, hi = (vt[0], vt[-1]) if l["horiz"] else (hz[0], hz[-1])
        cover = sum(1 for x in l["vals"] if lo - step <= x <= hi + step) * step
        if cover < FORT2_SQUARE_COVER * side:
            return False, "a side is only %.0f %% walled" % (100.0 * cover / max(side, 1e-6))
    if len(hz) > 2 or len(vt) > 2:
        inner = [c for c in hz[1:-1] + vt[1:-1]]
        if inner:
            return False, "%d long wall lines inside the box" % len(inner)
    return True, "square %.0f x %.0f m" % (2 * lu, 2 * lv)


def fit(m, walls):
    """FortModel geometry (FORT1 finish, generalised): frame, main lines, screens, step, box (local), rect (game box
    round the corners), centre, half, sides, gaps, ring, inside frame. False when the walls close no square."""
    S = VIL._S()
    th, conv = fit_angle(walls) if walls else (0.0, "A")
    fr = m.fr2 = Frame(th, conv)
    m.main, m.screens, m.step = lines(walls, fr)
    ok, why = square_ok(m.main, m.step)
    m.square_why = why
    if not ok:
        m.main, m.sides, m.gaps, m.ring, m.box = [], [], [], [], (0.0, 0.0, 0.0, 0.0)
        m.rect, m.centre, m.half, m.ring_r, m.frame2 = (0.0, 0.0, 0.0, 0.0), m.plaza, 0.0, 0.0, None
        m.tower_areas, m.def_zone = [], None
        return False
    hz = [l["c"] for l in m.main if l["horiz"]]
    vt = [l["c"] for l in m.main if not l["horiz"]]
    u0, u1, v0, v1 = min(vt), max(vt), min(hz), max(hz)
    m.box = (u0, u1, v0, v1)
    corners = [fr.game(u0, v0), fr.game(u1, v0), fr.game(u1, v1), fr.game(u0, v1)]
    xs, zs = [p[0] for p in corners], [p[1] for p in corners]
    m.rect = (min(xs), max(xs), min(zs), max(zs))
    m.centre = fr.game((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    o = corners[0]
    eu, ev = _sub(corners[1], o), _sub(corners[3], o)
    lu, lv = math.hypot(*eu), math.hypot(*ev)
    m.frame2 = (o, (eu[0] / lu, eu[1] / lu), (ev[0] / lv, ev[1] / lv), lu, lv)
    m.half = max(lu, lv) / 2.0
    if not m.inside_tol(m.plaza, 0.0):
        m.plaza = m.centre
    m.sides = _sides(m, fr)
    m.gaps = _gaps(m, fr)
    m.ring = corners
    m.ring_r = max([g["dist"] for g in m.gaps] or [_d(m.plaza, corners[2])])
    m.tower_areas = _tower_areas(m)
    dz = [al for al, qs in m.zones.items() if VIL.in_zone(m.plaza, qs)]
    m.def_zone = dz[0] if len(dz) == 1 and len(m.zones) >= 2 else None
    return True


def inside(m, p, tol):
    o, eu, ev, lu, lv = m.frame2
    q = _sub(p, o)
    a, b = _dot(q, eu), _dot(q, ev)
    return -tol <= a <= lu + tol and -tol <= b <= lv + tol


def _sides(m, fr):
    S = VIL._S()
    out = []
    u0, u1, v0, v1 = m.box
    for l in m.main:
        lo, hi = (u0, u1) if l["horiz"] else (v0, v1)
        a = fr.game(lo, l["c"]) if l["horiz"] else fr.game(l["c"], lo)
        b = fr.game(hi, l["c"]) if l["horiz"] else fr.game(l["c"], hi)
        mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        n = _sub(fr.game(0.0, 1.0), fr.game(0.0, 0.0)) if l["horiz"] else _sub(fr.game(1.0, 0.0), fr.game(0.0, 0.0))
        k = math.hypot(*n)
        n = (n[0] / k, n[1] / k)
        if _dot(_sub(mid, m.centre), n) < 0:
            n = (-n[0], -n[1])
        n = _snap(n)
        out.append({"name": S.NAME8[S._dir_idx(n[0], n[1])] + " wall", "a": a, "b": b, "mid": mid, "out": n, "line": l})
    return out


def _gaps(m, fr):
    """FORT1 fort_gaps in the fitted frame: openings between neighbouring pieces of the main lines, screens in front."""
    F, S = _F(), VIL._S()
    step = m.step
    raw = []
    u0, u1, v0, v1 = m.box
    for sd in m.sides:
        l = sd["line"]
        lo, hi = (u0, u1) if l["horiz"] else (v0, v1)
        vals = l["vals"]
        ext = ([lo] if vals[0] - lo > 1.0 else []) + vals + ([hi] if hi - vals[-1] > 1.0 else [])
        for a, b in zip(ext, ext[1:]):
            if b - a <= F.FORT1_GAP_K * step:
                continue
            mid = (a + b) / 2.0
            pt = fr.game(mid, l["c"]) if l["horiz"] else fr.game(l["c"], mid)
            out = sd["out"]
            lat = _snap((out[1], -out[0]))
            screen, lats = None, []
            for sc in m.screens:
                if sc["horiz"] != l["horiz"]:
                    continue
                qs = [fr.game(v, sc["c"]) if sc["horiz"] else fr.game(sc["c"], v) for v in sc["vals"]]
                so = _dot(_sub(qs[0], pt), out)
                sl = [_dot(_sub(q, pt), lat) for q in qs]
                if so > 1.0 and min(sl) - step < (b - a) and max(sl) + step > -(b - a):
                    screen, lats = so, sl
                    break
            if screen is not None:
                half = 2 * step / 2.0
                ways = [_add(_add(pt, out, screen / 2.0), lat, max(lats) + half + F.FORT1_ROUND_M),
                        _add(_add(pt, out, screen / 2.0), lat, min(lats) - half - F.FORT1_ROUND_M)]
            else:
                ways = [_add(pt, out, 15.0)]
            raw.append({"nodes": [], "pt": pt, "width": 2.0 * max(0.0, b - a - step), "out": out, "lat": lat,
                        "inner": _add(pt, out, -25.0), "dist": _d(pt, m.plaza), "screen": screen, "ways": ways,
                        "side": sd["name"], "dir": S._dir_idx(pt[0] - m.plaza[0], pt[1] - m.plaza[1])})
    raw.sort(key=lambda g: (g["dir"], g["dist"]))
    cnt, seen = {}, {}
    for g in raw:
        cnt[g["dir"]] = cnt.get(g["dir"], 0) + 1
    for g in raw:
        nm = S.NAME8[g["dir"]] + " gap"
        if cnt[g["dir"]] > 1:
            seen[g["dir"]] = seen.get(g["dir"], 0) + 1
            nm += " %d" % seen[g["dir"]]
        g["name"] = nm
    return raw


def _tower_areas(m):
    """Tower areas: the capture points of the towers (key with "tower", radius from the map, metres = 2 map units)."""
    S = VIL._S()
    out = []
    for p in getattr(m.city, "capture", None) or []:
        if "tower" not in (p.get("key") or "") or not p.get("radius"):
            continue
        pt = S.to_game(p["x"], p["y"])
        nm = S.NAME8[S._dir_idx(pt[0] - m.plaza[0], pt[1] - m.plaza[1])] + " tower"
        out.append({"name": nm, "pt": pt, "r": 2.0 * float(p["radius"])})
    return out


def tiles(karten):
    """The encampment tiles of the map dump: the FORT1 list first, then every other encampments/* folder."""
    F = _F()
    found = list(F.FORT1_TILES)
    for pk in F.FORT1_PACKS:
        for d in sorted(glob.glob(os.path.join(karten, pk, "terrain", "tiles", "battle", "encampments", "*"))):
            t = "encampments/" + os.path.basename(d)
            if os.path.isdir(d) and t not in found:
                found.append(t)
    return found


def _sig(m):
    return (tuple(round(x) for x in m.rect), tuple(sorted((round(g["pt"][0]), round(g["pt"][1])) for g in m.gaps)),
            tuple(sorted((al, tuple((round(p[0]), round(p[1])) for q in qs for p in q)) for al, qs in m.zones.items())))


def encampments(karten):
    """The first fort model of the map dump with .alts = every distinct fitted palisade (the first included), or
    None."""
    F = _F()
    ms, sigs = [], set()
    for tile in tiles(karten):
        try:
            c = F.load_city(karten, tile)
            m = F.FortModel(karten, tile, tile.split("/")[-1], city=c) if c is not None else None
        except Exception:  # noqa
            m = None
        if m is None or not m.gaps:
            continue
        sg = _sig(m)
        if sg not in sigs:
            sigs.add(sg)
            ms.append(m)
    if not ms:
        return None
    ms[0].alts = ms
    return ms[0]


def judge_alts(m, own, his, txt):
    """FORT1 judge on the other fitted palisades when the first does not fit: (model, side, text)."""
    F = _F()
    for x in getattr(m, "alts", None) or []:
        if x is m:
            continue
        side, t = F.judge(x, own, his)
        if side is not None:
            return x, side, t + " (tile %s)" % x.tile
    return m, None, txt


# ---------------------------------------------------------------- 2. breaches (fire missiles, artillery)

def breacher(tac, u):
    """'artillery' | 'fire' (flaming missiles in the unit data) | None: units that can break a palisade piece."""
    if VIL._role(tac, u) == "artillery":
        return "artillery"
    try:
        mt = ((tac.db.get(u["type"]) or {}).get("missile") or {}).get("type")
        SG = sys.modules.get("twai_siege") or __import__("twai_siege")
        if mt in SG.FLAME_TYPES and SG.flaming_projectile(u["type"], mt)[0]:
            return "fire"
    except Exception:  # noqa
        pass
    return None


def breach_first(tac, units):
    """Harass targets: his breach units first (FORT1 picks the nearest of the list)."""
    b = [e for e in units if breacher(tac, e)]
    return b or units


def breach_log(tac, st, s):
    """One log line per battle: who can break the palisade."""
    if "f2breach" in s["said"]:
        return
    side = s["fort"]
    us = tac.own(st) if side == "attacker" else VIL._his(st)
    if side == "defender" and not us:
        return
    bs = [(u["id"], breacher(tac, u)) for u in us]
    bs = [(i, k) for i, k in bs if k]
    if side == "attacker":
        _say(tac, s, "f2breach", "FORT2: breach possible with %s; no wall order (the palisade pieces have no building "
             "number in the state), the gaps lead" % ", ".join("%s (%s)" % x for x in bs) if bs else
             "FORT2: no fire missiles or artillery: the palisade cannot be broken, only the gaps")
    else:
        _say(tac, s, "f2breach", "FORT2: a breach can only come from %s; the reserve answers what breaks in" % ", ".join(
            "%s (%s)" % x for x in bs) if bs else "FORT2: he has no fire missiles or artillery: he can come in only "
            "through the gaps")


# ---------------------------------------------------------------- 3. towers

def _in_area(p, a):
    return _d(p, a["pt"]) <= a["r"]


def tower_name(a):
    """Short tower name for the log ("Northeast" of "Northeast tower")."""
    n = a["name"]
    return n[:-6] if n.endswith(" tower") else n


def holder(s, a):
    """Owner model (owner 29.11.), the single source of who holds a tower: every tower starts on the defender side (the
    state has no b= lines in a fort battle); towers_update changes it."""
    return (s.get("f2towers") or {}).get(a["name"], {}).get("holder", "defender")


def towers_update(tac, st, s, m):
    """Who holds each tower area: the defender at the start; the other side after FORT2_TAKE_S (owner 29.11.: 30 s)
    with only its units (any kind) in the area."""
    areas = getattr(m, "tower_areas", None) or []
    if not areas:
        return
    now = st.get("tick") or 0
    tw = s.setdefault("f2towers", {})
    own = [u for u in tac.own(st)]
    his = VIL._his(st)
    for a in areas:
        r = tw.setdefault(a["name"], {"holder": "defender", "since": None, "by": None})
        mine = [u for u in own if _in_area(VIL._pos(u), a)]
        theirs = [e for e in his if _in_area(VIL._pos(e), a)]
        me = s["fort"]
        other = "attacker" if r["holder"] == "defender" else "defender"
        occ = mine if me == other else theirs
        hold = theirs if me == other else mine
        if occ and not hold:
            if r["since"] is None:
                r["since"], r["by"] = now, occ[0]["id"]
            elif now - r["since"] >= FORT2_TAKE_S:
                r["holder"], r["since"] = other, None
                tac.log("FORT2: tower %s now %s (%s stood %d s alone in its area)" % (
                    tower_name(a), other, r["by"], FORT2_TAKE_S))
        else:
            r["since"] = None


def _held_by(s, a, side):
    return holder(s, a) == side


def tower_archers(tac, st, s, m, his, foes, arch, used, out, now):
    """Defender: archers hold the most threatened tower areas (his power by distance), one each; returns the rest."""
    areas = getattr(m, "tower_areas", None) or []
    if not areas or not his:
        return arch
    rk = sorted(areas, key=lambda a: -sum(VIL._power(tac, e) / max(30.0, _d(VIL._pos(e), a["pt"])) for e in his))
    left = list(arch)
    for a in rk:
        if not left:
            break
        u = min(left, key=lambda x: _d(VIL._pos(x), a["pt"]))
        left.remove(u)
        face = _add(a["pt"], _sub(a["pt"], m.plaza), 1.0)
        _say(tac, s, "f2tw" + u["id"] + a["name"], "FORT2: %s holds the %s area (%d m), shoots over the walls" % (
            u["id"], a["name"], round(a["r"])))
        VIL._shoot_or_stand(tac, s, out, used, u, a["pt"], face, foes, "archers %s %s" % (a["name"], u["id"]), now,
                            place=_F()._place(u["id"], a["pt"]))   # FORT1f: a free single point
    return left


def _out_of_range(tac, s, m, p, v, base):
    """Distance along v from p (at least base) where no tower of his reaches (tower_range plus a margin)."""
    side = "attacker" if s["fort"] == "defender" else "defender"
    tws = [a["pt"] for a in (getattr(m, "tower_areas", None) or []) if _held_by(s, a, side)]
    if not tws:
        return base
    R = tower_range() + FORT2_RANGE_MARGIN_M
    d = base
    while d < R + base:
        q = _add(p, v, d)
        if all(_d(q, t) >= R for t in tws):
            return d
        d += 5.0
    return d


def attack_prep(tac, st, s, m):
    """Attacker: the staging distance of each gap out of the range of his towers (VIL1 reads s["stage_m"])."""
    s["stage_m"] = {g["name"]: _out_of_range(tac, s, m, g["pt"], g["out"], VIL.VIL1_STAGE_M) for g in m.gaps}
    _say(tac, s, "f2stage", "FORT2: fort attack, staging out of tower range (%d m): %s" % (round(tower_range()), "; ".join(
        "%s %d m out" % (k, round(v)) for k, v in sorted(s["stage_m"].items()))))


def attack_post(tac, st, s, m, out, foes, now):
    """Attacker: waiting riders and the general out of tower range; a unit inside (any kind) takes a tower area when
    the local power ratio is good (twai_sitprofile.STRONG)."""
    for g in out:
        nm = g["name"]
        if g.get("task") == "move" and (nm.endswith(" lurk") or nm.startswith("FORT1 general ")) and g.get("to"):
            gp = min(m.gaps, key=lambda x: _d(x["pt"], g["to"]))
            d = _out_of_range(tac, s, m, gp["pt"], gp["out"], _d(gp["pt"], g["to"]))
            if d > _d(gp["pt"], g["to"]) + 1.0:
                g["to"] = list(_add(gp["pt"], gp["out"], d))
    return _take(tac, st, s, m, out, foes, "takes", lambda nm: not nm.endswith(" fight"))


def defend_post(tac, st, s, m, out, foes, now):
    """Defender (owner 29.11.): a unit inside (any kind, not a gap holder) retakes a tower area he holds when the
    local power ratio is good; the general only without a shock threat near him."""
    return _take(tac, st, s, m, out, foes, "retakes", lambda nm: not (
        nm.startswith("FORT1 hold ") or nm.startswith("FORT1 out ") or nm.startswith("FORT1 back in ")
        or nm.endswith(" fight")))


def _general_threat(tac, u, his):
    """Why the general must not go for a tower (twai_fort.threat: his riders or spears near and strong), or None."""
    if not VIL._is_general(tac, u):
        return None
    try:
        return _F().threat(tac, u, his, None)
    except Exception:  # noqa
        return None


def _take(tac, st, s, m, out, foes, word, may):
    """The tower areas the other side holds (owner model): the nearest free unit inside whose group may go (may(name))
    takes one when the power ratio within FORT2_TOWER_LOCAL_M is at least STRONG; it gives up under 1.0, in contact,
    or (the general) with a shock threat."""
    areas = [a for a in (getattr(m, "tower_areas", None) or []) if not _held_by(s, a, s["fort"])]
    tk = s.setdefault("f2take", {})
    for k in [k for k in tk if k not in {a["name"] for a in areas}]:
        tk.pop(k, None)
    if not areas:
        return out
    by = {g["units"][0]: g for g in out if g.get("units")}
    own = tac.own(st)
    his = VIL._his(st)
    strong = _val("STRONG", 1.1)
    cm = VIL._contact()

    def engaged(u):
        return any(_d(VIL._pos(e), VIL._pos(u)) < cm * 1.4 for e in foes)
    for a in areas:
        po = sum(VIL._power(tac, u) for u in own if _d(VIL._pos(u), a["pt"]) <= FORT2_TOWER_LOCAL_M)
        ph = sum(VIL._power(tac, e) for e in his if _d(VIL._pos(e), a["pt"]) <= FORT2_TOWER_LOCAL_M)
        uid = tk.get(a["name"])
        if uid is None:
            cands = []
            for g in out:
                u = by_u(own, g["units"][0]) if g.get("units") else None
                if (u is None or not may(g["name"]) or g["units"][0] in tk.values()
                        or not m.is_inside(*VIL._pos(u)) or engaged(u) or _general_threat(tac, u, his)
                        or min(areas, key=lambda x: _d(x["pt"], VIL._pos(u))) is not a):
                    continue
                cands.append(g)
            if not cands:
                continue
            g = min(cands, key=lambda x: _d(VIL._pos(by_u(own, x["units"][0])), a["pt"]))
            u = by_u(own, g["units"][0])
            pt = po + (0.0 if _d(VIL._pos(u), a["pt"]) <= FORT2_TOWER_LOCAL_M else VIL._power(tac, u))
            ratio = pt / ph if ph > 0 else 9.9
            if ratio < strong:
                continue
            uid = tk[a["name"]] = u["id"]
            tac.log("FORT2: %s %s the %s area (%s, local power ratio %.2f >= %.2f)" % (
                uid, word, a["name"], "general" if VIL._is_general(tac, u) else (u.get("kind") or "unit"), ratio, strong))
        u = by_u(own, uid)
        g = by.get(uid)
        if u is None or g is None or engaged(u) or (ph > 0 and po / ph < 1.0) or _general_threat(tac, u, his):
            tk.pop(a["name"], None)
            continue
        for k in ("target", "on_target_lost", "waypoints", "attack_from", "keep_range_m", "width"):
            g.pop(k, None)
        g.update(task="move", to=list(a["pt"]), face=list(_add(a["pt"], _sub(a["pt"], m.plaza), 1.0)), shape="line",
                 run=_d(VIL._pos(u), a["pt"]) > 40.0, name="FORT1 tower %s %s" % (a["name"], uid))
    return out


def by_u(units, uid):
    return next((u for u in units if u["id"] == uid), None)


# ---------------------------------------------------------------- 4. stay inside or go out

def defence_mode(tac, st, s):
    """"in" (quality, or mass with a bad power ratio) or "out" (mass): decided once his army is seen."""
    if s.get("f2mode") is not None:
        return s["f2mode"]
    own = [u for u in st.get("units") or [] if u.get("side") == "A" and VIL._alive(u)]
    his = VIL._his(st)
    if not own or not his:
        return "in"
    mo, mh = sum(u.get("men", 0) for u in own), sum(u.get("men", 0) for u in his)
    po, ph = sum(VIL._power(tac, u) for u in own), sum(VIL._power(tac, u) for u in his)
    cpm = ((po / mo) / (ph / mh)) if mo and mh and ph else 1.0
    ratio = po / ph if ph > 0 else 9.9
    qh, weak = _val("QUAL_HIGH", 1.25), _val("WEAK", 0.9)
    nums = "men %d vs %d, cost per man %.2f (quality from %.2f), power %.2f" % (mo, mh, cpm, qh, ratio)
    if mo > mh and cpm < qh and ratio >= weak:
        s["f2mode"] = "out"
        tac.log("FORT2: goes out (mass: %s >= %.2f): field battle in front of the palisade" % (nums, weak))
    elif mo > mh and cpm < qh:
        s["f2mode"] = "in"
        tac.log("FORT2: stays inside (mass, but %s < %.2f: no field battle with a bad ratio)" % (nums, weak))
    else:
        s["f2mode"] = "in"
        tac.log("FORT2: stays inside (quality: %s)" % nums)
    s["f2nums"] = (mo, mh, cpm, ratio)
    return s["f2mode"]


def out_point(m, his):
    hc = VIL._mean(VIL._pos(e) for e in his)
    if hc is None:
        return None, None
    v = VIL._norm(hc[0] - m.plaza[0], hc[1] - m.plaza[1]) or (0.0, -1.0)
    return _add(m.plaza, v, (getattr(m, "half", None) or m.ring_r or 70.0) + VIL.VIL1_FIELD_OUT_M), hc


def field_out(tac, st, s, m):
    """Defender: True when the army goes out (no FORT1 group); an anchor inside the palisade moves in front of it."""
    if defence_mode(tac, st, s) != "out":
        return False
    fp, hc = out_point(m, VIL._his(st))
    a = getattr(tac, "anchor", None)
    if fp is not None and a is not None and m.inside_tol(a, 20.0):
        tac.anchor, tac.face = (fp[0], fp[1]), (hc[0], hc[1])
        tac.log("FORT2: anchor (%d, %d) inside the palisade moved in front of it to (%d, %d), the field step leads" % (
            round(a[0]), round(a[1]), round(fp[0]), round(fp[1])))
    return True


# ---------------------------------------------------------------- 5. and 6. riders and the general

def his_riders(tac, his):
    F = _F()
    return [e for e in his if VIL._is_cav(tac, e) or VIL._role(tac, e) in F.LARGE]


def rider_ratio(tac, ours, his):
    """Power of our riders that take part against all his riders (twai_sitprofile.CAP when he has none)."""
    ph = sum(VIL._power(tac, e) for e in his_riders(tac, his))
    po = sum(VIL._power(tac, u) for u in ours)
    return po / ph if ph > 0 else _val("CAP", 9.9)


def _rec(tac, s, u):
    return s["riders"].setdefault(u["id"], {"st": None, "gap": None, "spot": None, "ways": [],
                                            "men0": (getattr(tac, "init_men", None) or {}).get(u["id"]) or u.get("men")})


def riders(tac, st, s, m, his, riders_, pool, now):
    """FORT1 rider list with the FORT2 rules: the power ratio gates every sortie, the general rides with good riders,
    riders inside go out again after FORT2_AGAIN_S without a threat."""
    F = _F()
    weak, strong = _val("WEAK", 0.9), _val("STRONG", 1.1)
    healthy = [u for u in riders_ if not (_rec(tac, s, u)["men0"] and u.get("men", 0) < F.FORT1_LOW_SHARE
                                          * _rec(tac, s, u)["men0"])]
    ratio = rider_ratio(tac, healthy, his) if his else None
    out = list(riders_)
    gen = next((u for u in pool if VIL._is_general(tac, u)), None)
    if gen is not None and FORT2_GENERAL and his:
        r = _rec(tac, s, gen)
        if r["st"] in ("out", "harass", "back"):
            out.append(gen)
            if r["st"] != "back" and ratio < weak:
                r["force"] = "rider power ratio %.2f < %.2f" % (ratio, weak)
        elif r["st"] is None and healthy and ratio >= strong:
            out.append(gen)
            tac.log("FORT2: the general %s rides out with the riders (rider power ratio %.2f >= %.2f)" % (
                gen["id"], ratio, strong))
        elif r["st"] is None:
            r["st"] = "in"
            _say(tac, s, "f2gen", "FORT2: the general stays at the centre (rider power ratio %.2f < %.2f)" % (
                ratio, strong))
        if r["st"] == "in" and healthy:
            _again(tac, st, s, m, his, gen, r, now, ratio, strong, out)
    if not his:
        return out
    for u in riders_:
        r = _rec(tac, s, u)
        if r["st"] is None and ratio < weak:
            r["st"] = "in"
            _say(tac, s, "f2rin" + u["id"], "FORT2: %s stays inside (rider power ratio %.2f < %.2f)" % (
                u["id"], ratio, weak))
        if r["st"] == "in":
            _again(tac, st, s, m, his, u, r, now, ratio, weak, None)
        else:
            r.pop("t_in", None)
    return out


def _again(tac, st, s, m, his, u, r, now, ratio, need, out):
    """6.: a rider inside goes out again after FORT2_AGAIN_S when no threat stands near it or at its flank spot."""
    F = _F()
    t_in = r.setdefault("t_in", now)
    if now - t_in < FORT2_AGAIN_S or ratio is None or ratio < need:
        return
    if any(m.is_inside(*VIL._pos(e)) for e in his) or not any(F.gap_free(m, g, his) for g in m.gaps):
        return
    spot = min(F.flank_spots(m, his), key=lambda q: _d(q, VIL._pos(u)))
    why = F.threat(tac, u, his, r["men0"]) or F.threat(tac, dict(u, x=spot[0], z=spot[1]), his, r["men0"])
    if why:
        return
    r["st"], r["again"] = None, r.get("again", 0) + 1
    r.pop("t_in", None)
    tac.log("FORT2: %s goes out again (inside %d s, no threat near it or at the flank, rider power ratio %.2f)" % (
        u["id"], now - t_in, ratio))
    if out is not None and u not in out:
        out.append(u)


def force_back(r):
    """The reason the general must come back (rider ratio fell), once."""
    return r.pop("force", None)


# ---------------------------------------------------------------- texts and the level easy plan

def play_text(tac, st, side):
    """The FORT PLAY line of the START PLAN DATA under FORT2."""
    F = _F()
    s = F.state(tac)
    if side == "defender":
        mode = defence_mode(tac, st, s) if st else "in"
        if mode == "out":
            return ("FORT PLAY (engine, FORT2): more mass than quality: the army goes out and fights a field battle in "
                    "front of the palisade (anchor in front, the field step leads).")
        return ("FORT PLAY (engine, FORT1/FORT2): quality: your pikes, then heavy foot hold the gaps facing out, "
                "archers hold the corner tower areas and stand behind the walls, riders, chariots and elephants go out "
                "to harass only when their power beats his riders (the general with them when clearly better) and "
                "come back in through a free gap when threatened; a lost tower is retaken when stronger there; the "
                "palisade cannot be climbed, only fire missiles and artillery break it.")
    return ("FORT PLAY (engine, FORT1/FORT2): the foot waits out of tower range, then attacks the gaps (mass on all, "
            "quality through one), missiles shoot from behind the main gap, riders wait outside another gap for his "
            "rear; a unit inside takes a tower area when stronger there; fire missiles and artillery could "
            "break the palisade.")


def local_out(tac, st, m):
    """Level easy plan of a defender that goes out, or None."""
    F = _F()
    s = F.state(tac)
    if defence_mode(tac, st, s) != "out":
        return None
    fp, hc = out_point(m, VIL._his(st))
    if fp is None:
        return None
    return {"intent": "Local plan (fort, FORT2): more mass than quality: go out and fight a field battle in front of "
                      "the palisade, the line faces his army.", "keep_plan": False, "posture": "defend",
            "anchor": [fp[0], fp[1]], "face": [hc[0], hc[1]], "min_reserve": 1}
