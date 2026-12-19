"""twai_vilhigh.py - VILH1: village missiles on the plaza wall and the high ground (design VILHIGH_1712, game test 20261217_134551).
The plaza of a village on a plateau (nordic_city_b: plaza 785 m, streets 761 to 766 m) lies about 20 m above the streets that
lead to it, and the map has the game's own wall walkway round it (hint type 28, kept as VillageModel.wall_lines, NOT in
hint_lines: no walled-city module and not twai_landing may see it). Today VIL1 and VIL4e put missile units one block behind
the holders in the street (VIL7 missile_spot). This module offers the ONE extension point of that function a better place:
  1. a wall point (type 28) within 0.85 x the unit's range (twai_unitq.unit_range, from the unit database) of the threatened
     street point (the post the caller serves: VIL6 hot post or block, else the ranked gap or the square entry), picked by
     twai_siege.free_wall_spot itself (Z13y, the walled city's rule) on a copy of the wall lines without the places near a
     ramp; sent as task "zone" (Lua occupy_zone needs only the point: o=ID,zone,x,z; no zone id), then no order (task keep,
     the walled city's docked archers: they shoot at will, so no target flips);
  2. without a wall line: the highest walkable point (street line, knot, plaza) on the near side of the plateau with at least
     VILH1_DROP_M drop in building height h towards the street (VIL2g's height source), as a plain move;
  3. none: None, and the street spot of VIL7 stays.
Every spot keeps VILH1_TAKEN_M from the other wall spots and VILH1_RAMP_M off the ramp edges (street edges that climb onto
the plateau, found by building height, so the archers do not plug the ramps of the riders). Owner 17.12.: the archers come
down only when enemy melee reaches their wall section (a non-missile enemy within VILH1_DOWN_M of the spot): they then take
the VIL7 street spot for VILH1_DOWN_S s. Walled sieges, field battles and the attack side never call this. Switch VILH1_ON.
Log prefix "VILH1:". State: the village state dict s["vilh"]."""
import math
import sys
from types import SimpleNamespace

VILH1_ON = True
VILH1_ZONE_ON = True        # wall spots go out as task zone (occupy_zone); off: a plain move to the wall point
VILH1_KEEP_K = 1.0          # guessed: a unit keeps its spot while the street point stays within this share of its range
VILH1_NEAR_M = 60.0         # the walled city's ladder_keep_m: the wall place about this far from the street point
VILH1_TAKEN_M = 20.0        # owner design: at least this far from the other missile places (Z13y taken_m)
VILH1_RAMP_M = 10.0         # owner design: at least this far from the ramp edges
VILH1_RAMP_DH = 10.0        # guessed: a street edge whose two knots differ by this much in building h is a ramp (S19 18 m, S46 19 m, S21 11 m)
VILH1_DROP_M = 8.0          # owner design: the height fallback needs this drop in h towards the street
VILH1_DOWN_M = 40.0         # owner 17.12.: enemy melee this near the spot sends the archers down
VILH1_DOWN_S = 30           # guessed: they stay down this long (no up and down flip)
VILH1_ARRIVE_M = 35.0       # the walled city's SIEGE_ZONE_ARRIVE_M (a docked unit spans the zone): this close to a zone point = on the wall
VILH1_HOLD_M = 15.0         # the walled city's hold band (tol + 15): once on keep, the unit stays on keep until it is this much farther away
VILH1_CELL_M = 20.0         # height query radius (VIL2g VIL2G_R_M)
VILH1_STEP_M = 15.0         # sampling step of the fallback places along the streets
VILH1_STALE_S = 10          # a spot record not asked for this long is dropped (a dead or reassigned unit)
LBL = "VILH1: "
_NOT_MELEE = ("missile_inf", "javelin_inf", "artillery", "ship")


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _SG():
    return sys.modules.get("twai_siege") or __import__("twai_siege")


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _pos(u):
    return (float(u["x"]), float(u["z"]))


def _seg(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dz * dz
    k = 0.0 if L <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L))
    return math.hypot(p[0] - (a[0] + k * dx), p[1] - (a[1] + k * dz))


def _line_d(p, line):
    return min(_seg(p, line[i], line[i + 1]) for i in range(len(line) - 1))


# ---------------------------------------------------------------- heights (building h, VIL2g's source) and ramps
def _hgrid(m):
    """{(i, j): [(x, z, h)]} of the model's buildings with a height in cells of VILH1_CELL_M (cached on the model)."""
    g = m.__dict__.get("_vilh_hg")
    if g is None:
        S = sys.modules.get("twai_stadt") or __import__("twai_stadt")
        g = {}
        for b in (getattr(getattr(m, "city", None), "buildings", None) or ()):
            if b.get("h") is None:
                continue
            x, z = S.to_game(b["x"], b["y"])
            g.setdefault((int(x // VILH1_CELL_M), int(z // VILH1_CELL_M)), []).append((x, z, float(b["h"])))
        m.__dict__["_vilh_hg"] = g
    return g


def height(m, p):
    """Median building h within VILH1_CELL_M of p, or None without a building there (a map without heights: None)."""
    g, i, j = _hgrid(m), int(p[0] // VILH1_CELL_M), int(p[1] // VILH1_CELL_M)
    hs = sorted(h for a in (-1, 0, 1) for b in (-1, 0, 1) for x, z, h in g.get((i + a, j + b), ()) if math.hypot(x - p[0], z - p[1]) <= VILH1_CELL_M)
    return hs[len(hs) // 2] if hs else None


def ramps(m):
    """[(line, half width)] of the street edges whose two knots differ by VILH1_RAMP_DH or more in building height (cached)."""
    r = m.__dict__.get("_vilh_ramps")
    if r is None:
        r = []
        for e in list(getattr(m, "streets", None) or []):
            a, b = (m.nodes.get(e.get("a")) or {}).get("c"), (m.nodes.get(e.get("b")) or {}).get("c")
            if a is None or b is None:
                continue
            ha, hb = height(m, a), height(m, b)
            if ha is None or hb is None or abs(ha - hb) < VILH1_RAMP_DH:
                continue
            line = [tuple(q) for q in (e.get("line") or ())] or [tuple(a), tuple(b)]
            r.append((line, (e.get("width") or 0.0) / 2.0))
        m.__dict__["_vilh_ramps"] = r
    return r


def off_ramps(m, p):
    """True when p is at least VILH1_RAMP_M from every ramp edge (half the street width from its centre line, plus the margin)."""
    return all(_line_d(p, line) >= hw + VILH1_RAMP_M for line, hw in ramps(m) if len(line) >= 2)


def _walls(m):
    """The shim city free_wall_spot reads: line 28 = the model's wall lines without the places near a ramp (cached on the model)."""
    w = m.__dict__.get("_vilh_walls")
    if w is None:
        SG, runs = _SG(), []
        for pl in (getattr(m, "wall_lines", None) or ()):
            run = []
            for q, _s in SG._samples(pl):
                if off_ramps(m, q):
                    run.append(q)
                else:
                    runs += [run] if len(run) >= 2 else []
                    run = []
            runs += [run] if len(run) >= 2 else []
        w = SimpleNamespace(hint_lines={28: runs})
        m.__dict__["_vilh_walls"] = w
    return w


# ---------------------------------------------------------------- the spot
def _melee(tac, e):
    try:
        return tac.foe_role(e) not in _NOT_MELEE and e.get("kind") != "ship" and e.get("men", 1) > 0 and not e.get("routing")
    except Exception:  # noqa: BLE001
        return False


def _high(tac, m, focus, rng, avoid, taken, here):
    """The height fallback: the highest walkable place (street line, knot, plaza) within 0.85 x range of the street point and on
    its side of the plateau, at least VILH1_DROP_M higher than the street point, off the ramps, clear of enemy melee and of the
    other spots; None on a map without heights or without such a place."""
    h0 = height(m, focus)
    if h0 is None:
        return None
    cands = [tuple(m.plaza)] + [tuple(n["c"]) for n in m.nodes.values()]
    for e in list(getattr(m, "streets", None) or []) + list(getattr(m, "links", None) or []):
        ln = e.get("line") or ()
        for i in range(len(ln) - 1):
            L = _d(ln[i], ln[i + 1])
            for k in range(max(1, int(L / VILH1_STEP_M))):
                f = k * VILH1_STEP_M / L if L > 0 else 0.0
                cands.append((ln[i][0] + f * (ln[i + 1][0] - ln[i][0]), ln[i][1] + f * (ln[i + 1][1] - ln[i][1])))
    best, side = None, _d(m.plaza, focus) + 10.0
    for p in cands:
        d = _d(p, focus)
        if d > 0.85 * rng or d > side or m.in_house(p[0], p[1]) or not off_ramps(m, p):
            continue
        if any(_d(p, a) < VILH1_DOWN_M for a in avoid) or any(_d(p, t) < VILH1_TAKEN_M for t in taken):
            continue
        h = height(m, p)
        if h is None or h - h0 < VILH1_DROP_M:
            continue
        key = (-round(h), abs(d - VILH1_NEAR_M) + 0.25 * _d(p, here), round(p[0], 1), round(p[1], 1))
        if best is None or key < best[0]:
            best = (key, p)
    return best[1] if best else None


def _mem(s):
    return s.setdefault("vilh", {"rec": {}, "down": {}})


def spot(tac, s, m, g, foes, u, now):
    """The wall or high-ground spot of missile unit u for the post g (None: the caller's street spot). Sticky: a unit keeps its
    spot while the street point stays within reach and no enemy melee is within VILH1_DOWN_M of it."""
    if not VILH1_ON or u is None or now is None:
        return None
    try:
        return _spot(tac, s, m, g, foes, u, now)
    except Exception as e:  # noqa: BLE001  never break the village defence
        tac.log(LBL + "error %r, the street spot" % (e,))
        return None


def _spot(tac, s, m, g, foes, u, now):
    mem, uid = _mem(s), u["id"]
    rec, down = mem["rec"], mem["down"]
    for k in [k for k, r in rec.items() if now - r["seen"] > VILH1_STALE_S]:
        rec.pop(k)
    if down.get(uid, -1) > now:
        return None
    focus = tuple(g.get("pt") or g["slot"])
    rng = _V()._range(tac, u)
    melee = [_pos(e) for e in foes if _melee(tac, e)]
    r = rec.get(uid)
    if r is not None:
        top = height(m, r["pt"])   # only enemy melee on the spot's level counts: one assaulting below the rim is the archers' best target
        hit = [a for a in melee if _d(a, r["pt"]) < VILH1_DOWN_M and (top is None or height(m, a) is None or height(m, a) >= top - VILH1_DROP_M)]
        if hit:
            rec.pop(uid)
            down[uid] = now + VILH1_DOWN_S
            tac.log(LBL + "%s comes down from its %s spot (%.0f, %.0f): enemy melee %.0f m from it, the street spot for %d s" % (
                uid, r["kind"], r["pt"][0], r["pt"][1], min(_d(a, r["pt"]) for a in hit), VILH1_DOWN_S))
            return None
        if _d(r["pt"], focus) <= VILH1_KEEP_K * rng:
            r["seen"] = now
            return r["pt"]
        rec.pop(uid)
    taken = [x["pt"] for k, x in rec.items() if k != uid]
    pt, kind = None, None
    if getattr(m, "wall_lines", None):
        pt = _SG().free_wall_spot(_walls(m), focus, rng, melee, VILH1_DOWN_M, taken, VILH1_TAKEN_M, _pos(u), (), 45.0, VILH1_NEAR_M)
        kind = "zone" if VILH1_ZONE_ON else "wall"
    else:
        pt, kind = _high(tac, m, focus, rng, melee, taken, _pos(u)), "high"
    if pt is None:
        return None
    pt = (float(pt[0]), float(pt[1]))
    rec[uid] = {"pt": pt, "kind": kind, "seen": now}
    tac.log(LBL + "%s %s spot (%.0f, %.0f), %.0f m from the street point (%.0f, %.0f), range %.0f m" % (
        uid, {"zone": "wall (zone)", "wall": "wall (move)", "high": "high ground"}[kind], pt[0], pt[1], _d(pt, focus), focus[0], focus[1], rng))
    return pt


def order(s, u, spot, tac=None):
    """Group fields for the zone case of _shoot_or_stand: the unit at its wall spot gets no order (task keep: the game finishes
    the slots, it shoots at will), on its way the zone order; None for every other unit and spot (the normal order)."""
    r = ((s.get("vilh") or {}).get("rec") or {}).get(u["id"])
    if not VILH1_ON or r is None or r["kind"] != "zone" or _d(r["pt"], spot) > 1.0:
        return None
    if tac is not None and not tac.zone_ok():   # the walled city's rule: no zone call without SIEGE_ZONE_ON and the bridge cap, a plain move
        return None
    dd = _d(_pos(u), r["pt"])
    if dd <= VILH1_ARRIVE_M or (r.get("on") and dd <= VILH1_ARRIVE_M + VILH1_HOLD_M):
        r["on"] = True   # no zone and keep flip at the edge: every zone resend re-slots the unit and stops its shooting (Z13z2)
        return {"task": "keep"}
    r["on"] = False
    return {"task": "zone", "to": [r["pt"][0], r["pt"][1]], "run": _d(_pos(u), r["pt"]) > 60.0}


def keeps(s, uid):
    """True for a unit on a VILH1 spot: it keeps its target (the VIL4e rule, the rim is 45 to 70 m from the street)."""
    return VILH1_ON and uid in ((s.get("vilh") or {}).get("rec") or {})
