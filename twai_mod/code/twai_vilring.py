"""twai_vilring.py - VIL4g fix 15.12. (VIL sides step 2): the walk round the outside of the village ring, and passing fights
that another own group already holds.

Owner report (game test 15.12., battle 2, Patavium): the Southeast group walked one straight order to its stage; on the way
the fight branch (a foe within CONTACT x 1.4) and PA1 detours round E1.8 pulled it into the East gap fight that the East
group already held, so nobody reached the south ("only 2 gaps"). Nothing planned a path round the outside of the ring.

Two small rules for a gap group that walks to its own gap (stage move before the go, through move before the gap):
  1. Outside legs. twai_village._attack asks legs(): the shortest way over waypoints that stay VIL4G_RING_MARGIN_M outside
     the gap ring (the polygon of the gap points) and VIL4G_RING_AVOID_M away from the blocking foes, inside the map. The
     waypoints go into the group order (executor: "waypoints", the same field the through move uses). Latched per unit like
     s["nowp"]: reached legs are dropped for good (the executor re-adds a passed waypoint on every new plan), a latched path
     is replaced only when it became invalid and at most every VIL4G_RING_REPLAN_S s. No path found: the old straight order.
  2. Passing a fight. walk_foes() takes a foe that another own gap group already fights (an own unit of another gap group
     within CONTACT x 2 of it) out of the fight branch of a unit that is still on its way (more than VIL4G_RING_OWN_M from
     its own gap point, not yet through). Exceptions (owner 15.12.): its own unit is attacked (under fire), or the local
     ratio round that foe (own men there plus this unit against his, stats power) is below VIL4G_RING_JOIN_PR.
Blocking foes for the legs: foes held by another group (while the local ratio is not below the join line) and free foe
clusters that the whole gap group could not beat (group power over cluster power below the join line). A weak free foe in the
way is no blocker: the fight branch takes it as before.

3. Houses (switch VIL4G_HOUSE_ON, VIL4g fix 15.12. d, session 20261215_193043, roman_minor_city_c): a ring node (every leg
   waypoint) keeps VIL4G_HOUSE_CLEAR_M (a unit half-width) off the village model's houses (VillageModel.houses, in_house is
   the same polygon test), and no sample of an edge lies in a house. The node of the ring that sat inside the big south-east block, (110, -313), parked eight units
   at (306, -186) for 5 minutes (the game moved them to the nearest reachable point and the drift resend sent them again).
   A node walks outward to the first open point; an edge that crosses or touches a house is no edge. No open way to a gap:
   open_way() is False and the late fill / the stuck re-deal do not offer that gap to the unit.

Switch VIL4G_RING_ON (default on). Off: no waypoints, no filter, as before. Logs "VIL4g ring:". State: s["rleg"]."""
import heapq
import math
import sys

from twai_unitq import contact_m as _contact
from twai_unitq import point_in_poly as _pip
from twai_unitq import power as _power
from twai_unitq import xz_float as _pos

VIL4G_RING_ON = True        # VIL4g fix 15.12.: outside legs to the own gap and passing fights another group holds
VIL4G_RING_MARGIN_M = 40.0  # owner decision 15.12. (orchestrator): legs stay this far outside the gap ring polygon
VIL4G_RING_AVOID_M = 90.0   # chosen: legs stay this far from a blocking foe (beyond CONTACT x 1.4 and javelin reach at a gap mouth)
VIL4G_RING_MIN_M = 120.0    # chosen: within this of its target a unit gets no legs (the old straight order)
VIL4G_RING_OWN_M = 100.0    # chosen: within this of its own gap point a unit fights what is in contact (no passing)
VIL4G_RING_JOIN_PR = 0.8    # owner decision 15.12. (orchestrator): the local ratio below which a passing unit joins a held fight
VIL4G_RING_LOCAL_M = 100.0  # chosen: own and his men within this of the foe make the local ratio
VIL4G_RING_CLUSTER_M = 80.0  # chosen: foes within this of a foe are its block (the free-foe force check)
VIL4G_RING_REPLAN_S = 20.0  # chosen: a latched path that became invalid is replaced at most this often
VIL4G_RING_REACHED_M = 30.0  # a leg counts as reached (the executor's WAYPOINT_REACHED is 25 m)
VIL4G_HOUSE_ON = True       # VIL4g fix 15.12. d: nodes and legs stay out of the houses; a gap without an open way is not offered
VIL4G_HOUSE_NODE_DEG = 10.0  # chosen: with houses the outer nodes sit every 10 degrees (a chord cuts less of a house corner)
VIL4G_HOUSE_CLEAR_M = 10.0  # chosen: a foot unit's half-width (its frontage is 20 m), so a leg does not scrape a house wall
_HOUSE_EXEMPT_M = 15.0      # within this of an end (unit, target) that itself stands in a house the house test of a leg is not made
_STEP_M = 10.0              # sample step along a segment
_EXEMPT_M = 60.0            # near the unit and its target a segment only has to stay outside the ring (not the margin)
_NODE_DEG = 20.0            # outer ring nodes every this many degrees (plus one per gap)
_NODE_SLACK = 1.4           # an outer node sits this x the margin (and avoid distance) out, so the chords between nodes keep them
_EXTRA_R = 150.0            # an outer node may sit at most this far beyond the ring radius and margin


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _segd(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dz)


def _pd(ring, q):
    """Distance of q to the ring polygon, 0 inside."""
    if _pip(q[0], q[1], ring):
        return 0.0
    return min(_segd(q, ring[k], ring[(k + 1) % len(ring)]) for k in range(len(ring)))


def near_house(m, q, clear=None):
    """VIL4g fix 15.12. d: True when q lies in a house of the village model m or within clear metres of one (default
    VIL4G_HOUSE_CLEAR_M). A model without houses (or the switch off): False. Never raises."""
    try:
        if not VIL4G_HOUSE_ON:
            return False
        clear = VIL4G_HOUSE_CLEAR_M if clear is None else clear
        for h in getattr(m, "houses", None) or ():
            if h[0] - clear <= q[0] <= h[1] + clear and h[2] - clear <= q[1] <= h[3] + clear:
                poly = h[4]
                if _pip(q[0], q[1], poly):
                    return True
                if clear > 0 and any(_segd(q, poly[k], poly[(k + 1) % len(poly)]) < clear for k in range(len(poly))):
                    return True
    except Exception:  # noqa
        pass
    return False


def _cross(a, b, c, d):
    """True when the segments a-b and c-d intersect (the orientation test)."""
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2, d3, d4 = o(c, d, a), o(c, d, b), o(a, b, c), o(a, b, d)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


def crosses_house(m, a, b):
    """VIL4g fix 15.12. d: True when the segment a-b crosses an edge of a house polygon of the model m (a thin corner that the
    samples of _seg_ok step over). Never raises."""
    try:
        if not VIL4G_HOUSE_ON:
            return False
        x0, x1, z0, z1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        for h in getattr(m, "houses", None) or ():
            if h[1] < x0 or h[0] > x1 or h[3] < z0 or h[2] > z1:
                continue
            poly = h[4]
            if any(_cross(a, b, poly[k], poly[(k + 1) % len(poly)]) for k in range(len(poly))):
                return True
    except Exception:  # noqa
        pass
    return False


def open_point(m, q, clear=None, step=None, rmax=120.0):
    """VIL4g fix 15.12. d: q itself when it is open, else the nearest point outside the houses (and their clear zone), found
    on growing circles round q (the idea of twai_hammerside.open_point); None when none within rmax."""
    if not near_house(m, q, clear):
        return q
    step = step or _STEP_M
    r = step
    while r <= rmax:
        best = None
        for k in range(int(360.0 / 15.0)):
            a = math.radians(k * 15.0)
            c = (q[0] + r * math.sin(a), q[1] + r * math.cos(a))
            if not near_house(m, c, clear):
                best = c
                break
        if best is not None:
            return best
        r += step
    return None


def _seg_ok(ring, a, b, blk, margin, avoid, ex_a=None, ex_b=None, m=None):
    """The straight a-b stays outside the ring by the margin (just outside it within _EXEMPT_M of ex_a / ex_b) and keeps the
    avoid distance to every blocker point outside _EXEMPT_M of ex_a / ex_b. With the model m (VIL4G_HOUSE_ON) no sample lies in
    a house (not judged within _HOUSE_EXEMPT_M of an end ex_a / ex_b that itself stands in a house polygon). The clear zone of a house
    is for the nodes (the waypoints), not for the edge: a unit that hugs a wall must be able to walk along it."""
    n = max(1, int(math.ceil(_d(a, b) / _STEP_M)))
    hz = m is not None and bool(getattr(m, "houses", None)) and VIL4G_HOUSE_ON
    hin = [e for e in (ex_a, ex_b) if hz and e is not None and near_house(m, e, 0.0)]   # an end that stands in a house polygon
    if hz and not hin and crosses_house(m, a, b):
        return False
    for k in range(0, n + 1):
        q = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
        near = (ex_a is not None and _d(q, ex_a) <= _EXEMPT_M) or (ex_b is not None and _d(q, ex_b) <= _EXEMPT_M)
        if hz and not any(_d(q, e) <= _HOUSE_EXEMPT_M for e in hin) and near_house(m, q, 0.0):
            return False
        pd = _pd(ring, q)
        if pd <= 0.0 or (pd < margin and not near):
            return False
        if not near and any(_d(q, e) < avoid for e in blk):
            return False
    return True


def _nodes(tac, m, blk, margin, avoid):
    """Outer ring nodes [(x, z)] by angle about the plaza: the first point outwards that is margin outside the polygon, avoid
    from every blocker and inside the map (None where none is found)."""
    c, ring = m.plaza, m.ring
    hs = bool(VIL4G_HOUSE_ON and getattr(m, "houses", None))
    angs = {round(a) for a in range(0, 360, int(VIL4G_HOUSE_NODE_DEG if hs else _NODE_DEG))}
    for g in m.gaps:
        angs.add(round(math.degrees(math.atan2(g["pt"][1] - c[1], g["pt"][0] - c[0])) % 360.0))
    angs = sorted(a for a in angs if all(abs((a - b + 180) % 360 - 180) >= 5 or a == b for b in angs if b < a))
    rmax = float(getattr(m, "ring_r", 0.0) or 0.0) + margin + _EXTRA_R
    out = []
    for a in angs:
        dx, dz = math.cos(math.radians(a)), math.sin(math.radians(a))
        r, node = 0.0, None
        while r <= rmax:
            q = (c[0] + dx * r, c[1] + dz * r)
            try:
                q = tuple(float(v) for v in tac.clamp_to_map(q))
            except Exception:  # noqa
                pass
            if _pd(ring, q) >= margin * _NODE_SLACK and all(_d(q, e) >= avoid * _NODE_SLACK for e in blk):
                if hs:   # VIL4g fix 15.12. d: a node in a house (or within its clear zone) moves to the nearest open point
                    q = open_point(m, q, VIL4G_HOUSE_CLEAR_M * _NODE_SLACK)
                    if q is None or _pd(ring, q) < margin or any(_d(q, e) < avoid for e in blk):
                        r += _STEP_M
                        continue
                node = q
                break
            r += _STEP_M
        out.append(node)
    return out


def _path(tac, m, p, to, blk, margin=None, avoid=None):
    """Shortest waypoint list [(x, z)] (without p and to) that keeps the margin and the avoid distance, [] when the straight
    line is fine, None when no path exists. With houses (VIL4G_HOUSE_ON) the ring nodes connect only the long way round a house
    block (Consentia: 1481 m for 477 m straight, 15.12.), so the grid way (_grid_path) leads and the nodes are the fallback."""
    hs, pre = bool(VIL4G_HOUSE_ON and getattr(m, "houses", None)), []
    if hs and near_house(m, p, 0.0):   # the unit stands in a house polygon: its first leg is the nearest open point
        p2 = open_point(m, p) or open_point(m, p, 0.0)
        if p2 is None:
            return None
        p, pre = p2, [p2]
    if not hs:
        return _path_nodes(tac, m, p, to, blk, margin, avoid)
    margin = VIL4G_RING_MARGIN_M if margin is None else margin
    avoid = VIL4G_RING_AVOID_M if avoid is None else avoid
    # units of one gap group stand together and ask in the same step: the way of a unit in the same 20 m cell is the same (cache on the model)
    try:
        cache = m.__dict__.setdefault("_vr_pc", {})
    except Exception:  # noqa
        cache = {}
    key = (round(p[0] / _CELL_M), round(p[1] / _CELL_M), round(to[0]), round(to[1]), tuple((round(e[0]), round(e[1])) for e in blk), margin, avoid,
           getattr(tac, "map_bounds", None))
    if key in cache and _seg_ok(m.ring, p, to, blk, margin, avoid, p, to, m) is False:
        via = cache[key]
    else:
        via = [] if _seg_ok(m.ring, p, to, blk, margin, avoid, p, to, m) else _grid_path(tac, m, p, to, blk, margin, avoid)
        if via is None:   # the grid found no way (a start cell closed in): the ring nodes may still
            via = _path_nodes(tac, m, p, to, blk, margin, avoid)
        if len(cache) >= 64:
            cache.clear()
        cache[key] = via
    return None if via is None else pre + via


def _path_nodes(tac, m, p, to, blk, margin=None, avoid=None):
    """The Dijkstra over the outer ring nodes (the old _path)."""
    margin = VIL4G_RING_MARGIN_M if margin is None else margin
    avoid = VIL4G_RING_AVOID_M if avoid is None else avoid
    ring = m.ring
    if _seg_ok(ring, p, to, blk, margin, avoid, p, to, m):
        return []
    nk, nc = (tuple((round(e[0]), round(e[1])) for e in blk), margin, avoid, getattr(tac, "map_bounds", None)), None
    if VIL4G_HOUSE_ON and getattr(m, "houses", None):   # the nodes do not depend on p: one set per blocker set (cache on the model)
        try:
            nc = m.__dict__.setdefault("_vr_nc", {})
        except Exception:  # noqa
            nc = None
    nodes = nc.get(nk) if nc is not None else None
    if nodes is None:
        nodes = _nodes(tac, m, blk, margin, avoid)
        if nc is not None:
            if len(nc) >= 16:
                nc.clear()
            nc[nk] = nodes
    idx = [i for i, q in enumerate(nodes) if q is not None]
    if len(idx) < 2:
        return None
    pts = {"p": p, "t": to}
    pts.update({i: nodes[i] for i in idx})
    ok = {}

    def edge(a, b):
        k = (a, b) if str(a) < str(b) else (b, a)
        if k not in ok:
            ok[k] = _seg_ok(ring, pts[a], pts[b], blk, margin, avoid, p, to, m)
        return ok[k]
    adj = {"p": [i for i in idx if edge("p", i)], "t": [i for i in idx if edge("t", i)]}
    for j, i in enumerate(idx):   # ring neighbours, cyclic
        adj[i] = [idx[(j + 1) % len(idx)], idx[(j - 1) % len(idx)]]
    best, seen, pq = {"p": 0.0}, set(), [(0.0, 0, "p", ("p",))]
    cnt = 0
    while pq:
        cd, _c, cur, way = heapq.heappop(pq)
        if cur in seen:
            continue
        seen.add(cur)
        if cur == "t":
            return [pts[w] for w in way[1:-1]]
        nb = list(adj.get(cur, []))
        if cur != "p" and cur != "t" and "t" in adj and cur in adj["t"]:
            nb.append("t")
        for w in nb:
            if w in seen or (w != "t" and w not in pts) or not edge(cur, w):
                continue
            nd = cd + _d(pts[cur], pts[w])
            if nd < best.get(w, 1e18):
                best[w] = nd
                cnt += 1
                heapq.heappush(pq, (nd, cnt, w, way + (w,)))
    return None


def _len(p, via, to):
    pts = [p] + list(via) + [to]
    return sum(_d(pts[k], pts[k + 1]) for k in range(len(pts) - 1))


# ------------------------------------------------------------------ foes: held fights and force check
def _local_ratio(tac, e, own, foes, u=None):
    """Own power within VIL4G_RING_LOCAL_M of foe e (plus unit u when it is not there) over his power there."""
    po = sum(_power(tac, x) for x in own if _d(_pos(x), _pos(e)) <= VIL4G_RING_LOCAL_M)
    if u is not None and _d(_pos(u), _pos(e)) > VIL4G_RING_LOCAL_M:
        po += _power(tac, u)
    ph = sum(_power(tac, x) for x in foes if _d(_pos(x), _pos(e)) <= VIL4G_RING_LOCAL_M)
    return po / ph if ph > 0 else 99.0


def ctx(tac, s, m, want, foes, now):
    """The per-step context of _attack (None when the switch is off or there is no ring). Never raises."""
    try:
        if not VIL4G_RING_ON or len(getattr(m, "ring", None) or []) < 3 or not foes:
            return None
        return {"tac": tac, "s": s, "m": m, "want": want, "foes": foes, "now": now, "cm": _contact(), "bound": {},
                "blk": {}}
    except Exception:  # noqa
        return None


def _others(rc, n):
    return [u for k, us in rc["want"].items() if k != n for u in us]


def _bound(rc, n):
    """Foes that an own unit of another gap group than n already fights (within CONTACT x 2 of it)."""
    if n not in rc["bound"]:
        oth = _others(rc, n)
        rc["bound"][n] = [e for e in rc["foes"] if any(_d(_pos(e), _pos(u)) <= rc["cm"] * 2.0 for u in oth)]
    return rc["bound"][n]


def _blockers(rc, n):
    """The foe points the legs of gap group n keep VIL4G_RING_AVOID_M away from: held fights (local ratio at or over the
    join line) and free foe blocks that the group could not beat."""
    if n in rc["blk"]:
        return rc["blk"][n]
    tac, foes = rc["tac"], rc["foes"]
    mine = rc["want"].get(n) or []
    own_all = [u for us in rc["want"].values() for u in us]
    bound = _bound(rc, n)
    gp = sum(_power(tac, u) for u in mine)
    blk = []
    for e in foes:
        if e in bound:
            if _local_ratio(tac, e, own_all, foes) >= VIL4G_RING_JOIN_PR:
                blk.append(_pos(e))
            continue
        ph = sum(_power(tac, x) for x in foes if _d(_pos(x), _pos(e)) <= VIL4G_RING_CLUSTER_M)
        if ph > 0 and gp / ph < VIL4G_RING_JOIN_PR:
            blk.append(_pos(e))
    rc["blk"][n] = blk
    return blk


def walk_foes(rc, u, n, gate, foes):
    """The foes the fight branch of unit u (gap group n) may take: the foes that another own gap group holds are left out
    while u is still on its way (further than VIL4G_RING_OWN_M from its gap point gate, not through) unless u is attacked
    or the local ratio there is below the join line. rc None (switch off): foes as they are. Never raises."""
    try:
        if rc is None or rc["s"]["through"].get(u["id"]) or _d(_pos(u), gate) <= VIL4G_RING_OWN_M:
            return foes
        if u.get("under_fire"):
            return foes
        bound = _bound(rc, n)
        if not bound:
            return foes
        own_all = [x for us in rc["want"].values() for x in us]
        keep = []
        for e in foes:
            if e in bound and _local_ratio(rc["tac"], e, own_all, rc["foes"], u) >= VIL4G_RING_JOIN_PR:
                continue
            keep.append(e)
        return keep
    except Exception:  # noqa
        return foes


# ------------------------------------------------------------------ legs
def legs(rc, u, n, to, now):
    """Remaining outside legs [[x, z], ...] of unit u (gap group n) to the point to, [] for the old straight order. Latched
    per unit in s["rleg"]. Never raises."""
    try:
        if rc is None:
            return []
        tac, s, m = rc["tac"], rc["s"], rc["m"]
        uid, p, to = u["id"], _pos(u), (float(to[0]), float(to[1]))
        store = s.setdefault("rleg", {})
        if _d(p, to) <= VIL4G_RING_MIN_M:
            store.pop(uid, None)
            return []
        blk = _blockers(rc, n)
        key = (n, round(to[0] / 10.0), round(to[1] / 10.0))
        L = store.get(uid)
        if L is not None and L["key"] == key:
            while L["i"] < len(L["pts"]) and _d(p, L["pts"][L["i"]]) <= VIL4G_RING_REACHED_M:
                L["i"] += 1
            rest = L["pts"][L["i"]:]
            chain = [p] + rest + [to]
            if now - L["t"] < VIL4G_RING_REPLAN_S or all(
                    _seg_ok(m.ring, chain[k], chain[k + 1], blk, VIL4G_RING_MARGIN_M, VIL4G_RING_AVOID_M, p, to, m)
                    for k in range(len(chain) - 1)):
                return [list(q) for q in rest]
        via = _path(tac, m, p, to, blk)
        if via is None:
            via = []
            if L is None or L["key"] != key:
                tac.log("VIL4g ring: %s to %s: no outside path (margin %d m, avoid %d m), the straight order stays" % (
                    uid, n, VIL4G_RING_MARGIN_M, VIL4G_RING_AVOID_M))
        elif via and (L is None or L["key"] != key or not L["pts"]):
            tac.log("VIL4g ring: %s to %s by %d outside leg%s (%d m instead of %d m straight), %d foe point%s kept away" % (
                uid, n, len(via), "s" if len(via) > 1 else "", round(_len(p, via, to)), round(_d(p, to)), len(blk),
                "s" if len(blk) != 1 else ""))
        store[uid] = {"key": key, "pts": [tuple(q) for q in via], "i": 0, "t": now}
        return [list(q) for q in via]
    except Exception as ex:  # noqa
        try:
            rc["tac"].log("VIL4g ring error: %s: %s" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass
        return []


# ------------------------------------------------------------------ grid way round the houses
_CELL_M = 20.0
_GRID_PAD_M = 100.0   # the grid reaches this far beyond the deployment bounds (units stand there at the start)
_H_CLEAR, _H_STRICT, _R_MARG, _R_IN = 1, 2, 4, 8   # cell flags: in a house clear zone / in a house / inside the ring margin / in the ring


def _grid(m, margin):
    """The static cell flags of the village model (houses, ring), cached on the model. None when it cannot be built."""
    key = (margin, VIL4G_HOUSE_CLEAR_M, _CELL_M)
    try:
        cache = m.__dict__.setdefault("_vr_grid", {})
    except Exception:  # noqa
        cache = {}
    if key in cache:
        return cache[key]
    b = getattr(m, "bounds", None) or (-1000.0, 1000.0, -1000.0, 1000.0)
    x0, z0 = float(b[0]) - _GRID_PAD_M, float(b[2]) - _GRID_PAD_M
    nx = int(math.ceil((float(b[1]) + _GRID_PAD_M - x0) / _CELL_M))
    nz = int(math.ceil((float(b[3]) + _GRID_PAD_M - z0) / _CELL_M))
    fl = bytearray(nx * nz)
    for iz in range(nz):
        for ix in range(nx):
            q = (x0 + (ix + 0.5) * _CELL_M, z0 + (iz + 0.5) * _CELL_M)
            f = 0
            if near_house(m, q, 0.0):
                f |= _H_STRICT | _H_CLEAR
            elif near_house(m, q):
                f |= _H_CLEAR
            pd = _pd(m.ring, q)
            if pd <= 0.0:
                f |= _R_IN | _R_MARG
            elif pd < margin:
                f |= _R_MARG
            fl[iz * nx + ix] = f
    g = {"x0": x0, "z0": z0, "nx": nx, "nz": nz, "fl": fl, "lab": {}}
    cache[key] = g
    return g


def _cell(g, q):
    ix, iz = int((q[0] - g["x0"]) // _CELL_M), int((q[1] - g["z0"]) // _CELL_M)
    return (ix, iz) if 0 <= ix < g["nx"] and 0 <= iz < g["nz"] else None


def _ctr(g, c):
    return (g["x0"] + (c[0] + 0.5) * _CELL_M, g["z0"] + (c[1] + 0.5) * _CELL_M)


def _pass(g, c, p, to, hin=()):
    """True when cell c may be walked: outside the houses' clear zone and the ring margin (within _HOUSE_EXEMPT_M of p or to
    the clear zone is not judged, within _EXEMPT_M the ring margin is not; hin: the ends that stand in a house, round which the
    house itself is not judged either: the same exemptions as _seg_ok)."""
    f = g["fl"][c[1] * g["nx"] + c[0]]
    if not f:
        return True
    q = _ctr(g, c)
    n15 = _d(q, p) <= _HOUSE_EXEMPT_M or _d(q, to) <= _HOUSE_EXEMPT_M
    n60 = _d(q, p) <= _EXEMPT_M or _d(q, to) <= _EXEMPT_M
    h_ok = not (f & _H_CLEAR) or (n15 and (not f & _H_STRICT or any(_d(q, e) <= _HOUSE_EXEMPT_M for e in hin)))
    return h_ok and (not (f & _R_MARG) or (n60 and not f & _R_IN))


def _onmap(tac, q):
    """True when clamp_to_map keeps q (inside the playable area); True when the tactician cannot tell."""
    try:
        return _d(tuple(float(v) for v in tac.clamp_to_map(q)), q) <= 1e-6
    except Exception:  # noqa
        return True


def _grid_path(tac, m, p, to, blk, margin, avoid):
    """Waypoints round the houses over the cell grid (8 neighbours, cells that pass and lie inside the map: clamp_to_map keeps
    them), pulled straight by _seg_ok. None when no cell way exists. Never raises."""
    try:
        g = _grid(m, margin)
        a, z = _cell(g, p), _cell(g, to)
        if g is None or a is None or z is None:
            return None
        hin = [e for e in (p, to) if near_house(m, e, 0.0)]
        zc = _ctr(g, z)
        best, prev, pq, cnt = {a: 0.0}, {}, [(0.0, 0, 0.0, a)], 0   # A*: the straight distance to the goal cell leads the search
        while pq:
            _f, _c, cd, cur = heapq.heappop(pq)
            if cd > best.get(cur, 1e18):
                continue
            if cur == z:
                break
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                nb = (cur[0] + dx, cur[1] + dz)
                if not (0 <= nb[0] < g["nx"] and 0 <= nb[1] < g["nz"]) or not _pass(g, nb, p, to, hin):
                    continue
                if dx and dz and not (_pass(g, (cur[0] + dx, cur[1]), p, to, hin) and _pass(g, (cur[0], cur[1] + dz), p, to, hin)):
                    continue
                q = _ctr(g, nb)
                if not _onmap(tac, q) and _d(q, p) > _EXEMPT_M and _d(q, to) > _EXEMPT_M:
                    continue   # off the map (a unit that starts in the map margin may walk out of it)
                if blk and _d(q, p) > _EXEMPT_M and _d(q, to) > _EXEMPT_M and any(_d(q, e) < avoid for e in blk):
                    continue
                nd = cd + (1.4142 if dx and dz else 1.0) * _CELL_M
                if nd < best.get(nb, 1e18):
                    best[nb] = nd
                    prev[nb] = cur
                    cnt += 1
                    heapq.heappush(pq, (nd + _d(q, zc), cnt, nd, nb))
        if z not in best:
            return None
        cells = [z]
        while cells[-1] != a:
            cells.append(prev[cells[-1]])
        chain = [p] + [_ctr(g, c) for c in reversed(cells[1:-1])] + [to]
        out, i = [], 0
        while i < len(chain) - 1:
            j = i + 1
            while j + 1 < len(chain) and _seg_ok(m.ring, chain[i], chain[j + 1], blk, margin, avoid, p, to, m):
                j += 1
            if j < len(chain) - 1:
                out.append(chain[j])
            i = j
        return [w for w in out if _onmap(tac, w)]
    except Exception:  # noqa
        return None


def open_way(tac, m, p, to):
    """VIL4g fix 15.12. d: False when the ring has no open way (no house crossing, outside the ring) from p to the point to:
    the straight line is not free and the free cells (outside the houses' clear zone and the ring margin) round p and round the
    point to are not connected. True when the legs are not used (switch off, no ring,
    within VIL4G_RING_MIN_M, p inside the ring) or any way exists. Foes are not counted (they move). Never raises."""
    try:
        if not (VIL4G_RING_ON and VIL4G_HOUSE_ON) or len(getattr(m, "ring", None) or []) < 3:
            return True
        p, to = (float(p[0]), float(p[1])), (float(to[0]), float(to[1]))
        if _d(p, to) <= VIL4G_RING_MIN_M or _pip(p[0], p[1], m.ring):
            return True
        if _seg_ok(m.ring, p, to, [], VIL4G_RING_MARGIN_M, VIL4G_RING_AVOID_M, p, to, m):
            return True
        g = _grid(m, VIL4G_RING_MARGIN_M)
        if _cell(g, p) is None or _cell(g, to) is None:
            return True   # off the grid: nothing known, the gap stays offered
        lab = g["lab"].get("cmp")
        if lab is None:   # the connected parts of the free cells, once per model
            lab, k = {}, 0
            for iz in range(g["nz"]):
                for ix in range(g["nx"]):
                    if (ix, iz) in lab or g["fl"][iz * g["nx"] + ix]:
                        continue
                    k += 1
                    lab[(ix, iz)], st = k, [(ix, iz)]
                    while st:
                        cx, cz = st.pop()
                        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                            nb = (cx + dx, cz + dz)
                            if (0 <= nb[0] < g["nx"] and 0 <= nb[1] < g["nz"] and nb not in lab
                                    and not g["fl"][nb[1] * g["nx"] + nb[0]]):
                                lab[nb] = k
                                st.append(nb)
            g["lab"]["cmp"] = lab

        def near(q):
            c, r = _cell(g, q), int(_EXEMPT_M // _CELL_M)
            return {lab[(c[0] + a, c[1] + b)] for a in range(-r, r + 1) for b in range(-r, r + 1)
                    if (c[0] + a, c[1] + b) in lab and _d(_ctr(g, (c[0] + a, c[1] + b)), q) <= _EXEMPT_M} if c else set()
        return bool(near(p) & near(to))
    except Exception:  # noqa
        return True


def wp(rc, u, n, stage, now):
    """The group order's waypoints for a stage move: {"waypoints": legs} or {} (nothing changes)."""
    lg = legs(rc, u, n, stage, now)
    return {"waypoints": lg} if lg else {}


def through_wp(rc, u, n, stage, now, wps):
    """The waypoints of a through move: the outside legs, the stage point, then the old ones (the gap point)."""
    lg = legs(rc, u, n, stage, now)
    return (lg + [[float(stage[0]), float(stage[1])]] + list(wps)) if lg else wps
