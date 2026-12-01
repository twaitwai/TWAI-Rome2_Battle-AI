"""twai_chokepick.py - SB2: where the street blockade of the siege defence stands (owner, 18.11.).

Session 20261118_164847, Brundisium (greek_port_a small), defence at 17:51: the passage holder A1.4 and later the fall
back line stood on S15 (n21 South gate inside - n22, 21 m, the narrowest street of the fastest way). The enemy walked
round it on S38-S14 (E1.1, E1.5, E1.7 came out at n22 behind it) and on S5 (E1.13). The owner's rule: block the narrow
point most enemy ways lead to, seen from the enemy, but not blindly where all ways meet (that is always the square).
Per entry knot of an attack point (the knot CityModel.chokes starts from):
1. all ways through the game's street net from the entry knot to the square at most SB2_LEN_TOL longer than the fastest;
2. ways that run in the direction of the fastest from where they split from it (heading over the first SB2_DIR_PROBE_M
   after the split, street centre lines, within SB2_DIR_DEG) form its bundle; they merge at their first common knot
   after the split;
3. the block goes on the bundle's common start or on its shared trunk from that merge towards the square: narrow first,
   close to the enemy (width + SB2_NEAR_K * metres along the way). A merge only within SB2_SQUARE_M of the square is no
   merge: then the fastest way alone gets its own narrow point near its start;
4. ways in another direction stay apart: each such group gets a pick on its own branch (before it rejoins the bundle,
   never a street at the square), offered to the next attack point after the main pick (the dedup in choke_assign).
The pick is a pure function of the net per entry knot (no bouncing); the enemy comes in through the attack points (fight
sectors, threatened gates) as before. Hooks: twai_tactics.Tactician.choke_assign and .fallback_line. Never raises: any
error gives the old choice."""
import heapq
import math

SB2_ON = True            # owner rule 17.11.: new switches default ON
SB2_LEN_TOL = 0.25       # a second way at most this much longer than the fastest counts as similar length
SB2_DIR_DEG = 45.0       # ... and as the same direction when its heading is within this angle of the fastest way's
SB2_DIR_PROBE_M = 60.0   # heading of a way: from where its first street leaves the entry knot to the point this far along
SB2_NEAR_K = 0.1         # score of a block point: width (m) + this * metres along the way (narrow first, near the enemy)
SB2_SQUARE_M = 60.0      # streets this close to the square are no merge and no pick of a side branch
SB2_ENTRY_M = 120.0      # an attack point belongs to the knot within this distance (as CityModel.chokes)
SB2_NO_WIDTH_M = 30.0    # width of a street without kerbs (as CityModel.chokes)
SB2_MAX_WAYS = 12        # ways examined per entry knot
SB2_STEPS_MAX = 20000    # search steps per entry knot (safety)
SB2_FB_SQUARE_M = 25.0   # a fall back line at least this far from the square (as fallback_line)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _k(e):
    return (e.get("kind"), e.get("id"))


def _w(e):
    return e["width"] if e.get("width") is not None else SB2_NO_WIDTH_M


def _ang(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _adj(c):
    adj = {}
    for e in list(getattr(c, "streets", None) or []) + list(getattr(c, "links", None) or []):
        if e.get("a") is None or e.get("b") is None or e["a"] == e["b"]:
            continue
        adj.setdefault(e["a"], []).append((e["b"], e))
        adj.setdefault(e["b"], []).append((e["a"], e))
    return adj


def _to_target(adj, b):
    """Dijkstra from b: metres from every knot to b along the net."""
    best, q = {b: 0.0}, [(0.0, b)]
    while q:
        d, n = heapq.heappop(q)
        if d > best.get(n, 1e18):
            continue
        for m, e in adj.get(n, []):
            nd = d + float(e.get("len") or 0.0)
            if nd < best.get(m, 1e18):
                best[m] = nd
                heapq.heappush(q, (nd, m))
    return best


def ways(c, a, b):
    """All simple ways from knot a to knot b at most SB2_LEN_TOL longer than the fastest, fastest first:
    [(metres, [edge with frm/to in travel order, ...]), ...] (at most SB2_MAX_WAYS)."""
    adj = _adj(c)
    lb = _to_target(adj, b)
    if a is None or b is None or a == b or a not in lb:
        return []
    bound = lb[a] * (1.0 + SB2_LEN_TOL) + 1e-6
    out, steps = [], [0]

    def dfs(n, L, path, seen):
        steps[0] += 1
        if steps[0] > SB2_STEPS_MAX:
            return
        if n == b:
            out.append((L, list(path)))
            return
        for m, e in adj.get(n, []):
            if m in seen:
                continue
            nl = L + float(e.get("len") or 0.0)
            if nl + lb.get(m, 1e18) > bound:
                continue
            seen.add(m)
            path.append(dict(e, frm=n, to=m))
            dfs(m, nl, path, seen)
            path.pop()
            seen.discard(m)
    dfs(a, 0.0, [], {a})
    out.sort(key=lambda w: w[0])
    return out[:SB2_MAX_WAYS]


def _poly(c, way):
    """Points of a way in travel order: street centre lines (turned when walked from b to a); a passage (link) runs from
    knot centre over its middle to the next knot centre (its own line lies across the way)."""
    pts = []
    for e in way:
        ln = e.get("line") or []
        if e.get("kind") == "street" and len(ln) >= 2:
            ln = list(ln) if e["frm"] == e["a"] else list(reversed(ln))
        else:
            ln = [c.nodes[e["frm"]]["c"], e["pt"], c.nodes[e["to"]]["c"]]
        pts.extend((float(p[0]), float(p[1])) for p in ln)
    return pts


def heading(c, way):
    """Bearing (degrees, atan2(dx, dz)) from the start of the way to the point SB2_DIR_PROBE_M along it; None if unknown."""
    pts = _poly(c, way)
    if len(pts) < 2:
        return None
    left, prev, q = SB2_DIR_PROBE_M, pts[0], pts[-1]
    for p in pts[1:]:
        L = _d(prev, p)
        if L > 0 and L >= left:
            q = (prev[0] + (p[0] - prev[0]) * left / L, prev[1] + (p[1] - prev[1]) * left / L)
            break
        left -= L
        prev = p
    if _d(pts[0], q) < 1.0:
        return None
    return math.degrees(math.atan2(q[0] - pts[0][0], q[1] - pts[0][1]))


def analyse(c, a, b):
    """The ways from entry knot a to the square knot b, split into the bundle of the fastest way and the other
    directions. {"ways", "head", "bundle" (indices), "merge" (knot or None), "trunk" [(edge, metres along)],
    "branches" [(group indices, [(edge, metres along)])]} or None. Cached per city (the net does not change)."""
    key = (a, b, SB2_LEN_TOL, SB2_DIR_DEG, SB2_DIR_PROBE_M, SB2_SQUARE_M, SB2_MAX_WAYS, SB2_NEAR_K)
    cache = c.__dict__.setdefault("_sb2_cache", {})
    if key in cache:
        return cache[key]
    ws = ways(c, a, b)
    res = None
    if ws:
        W = [w for _L, w in ws]
        ids = [set(_k(e) for e in w) for w in W]
        hd = [heading(c, w) for w in W]

        def pre(i, j):     # number of first streets ways i and j share (they split after them)
            n = 0
            while n < min(len(W[i]), len(W[j])) and _k(W[i][n]) == _k(W[j][n]):
                n += 1
            return n

        def same(i, j):    # same direction, measured from where the two ways split
            n = pre(i, j)
            hi, hj = heading(c, W[i][n:]), heading(c, W[j][n:])
            return hi is not None and hj is not None and _ang(hi, hj) <= SB2_DIR_DEG
        bundle = [0] + [i for i in range(1, len(ws)) if same(i, 0)]
        along, s = [], 0.0
        for e in W[0]:
            along.append((e, s))
            s += float(e.get("len") or 0.0)
        n0 = min(pre(0, i) for i in bundle) if len(bundle) > 1 else len(W[0])
        post = [(e, s) for e, s in along[n0:] if all(_k(e) in ids[i] for i in bundle)]
        if len(bundle) > 1 and not any(_d(e["pt"], c.plaza) >= SB2_SQUARE_M for e, _s in post):
            bundle, n0, post = [0], len(W[0]), []    # they meet again only at the square: the fastest way alone
        trunk = along[:n0] + post                     # the common start, then the shared trunk after the merge
        merge = post[0][0]["frm"] if len(bundle) > 1 and post else None
        bset = set(k for i in bundle for k in ids[i])
        knots = set(x for i in bundle for e in W[i] for x in (e["frm"], e["to"])) - {a}
        groups = []
        for i in range(len(ws)):
            if i in bundle:
                continue
            g = next((g for g in groups if same(i, g[0])), None)
            if g is None:
                groups.append([i])
            else:
                g.append(i)
        branches = []
        for g in groups:
            br, s, on = [], 0.0, False
            for e in W[g[0]]:
                L = float(e.get("len") or 0.0)
                if not on and _k(e) in bset:
                    s += L      # still on the bundle's streets (common start)
                    continue
                on = True
                br.append((e, s))
                s += L
                if e["to"] in knots:
                    break       # rejoins the bundle here
            br = [(e, s) for e, s in br if all(_k(e) in ids[i] for i in g)] or br
            branches.append((g, br))
        res = {"ways": ws, "head": hd, "bundle": bundle, "merge": merge, "trunk": trunk, "branches": branches,
               "entry": a, "start": [e for e, _s in along[:n0]] if len(bundle) > 1 else []}
    cache[key] = res
    return res


def _pick(items, ok):
    best = None
    for e, s in items:
        if not ok(tuple(e["pt"])):
            continue
        k = (_w(e) + SB2_NEAR_K * s, s)
        if best is None or k < best[0]:
            best = (k, e)
    return best[1] if best else None


def _out(c, e):
    """Same dict as CityModel.chokes: face = the knot on the enemy side of the edge."""
    return {"id": e["id"], "kind": e["kind"], "pt": tuple(e["pt"]), "width": e.get("width"),
            "face": tuple(c.nodes[e["frm"]]["c"]), "frm": e["frm"], "to": e["to"]}


def ename(e):
    a, b = (e.get("a"), e.get("b")) if e.get("a") is not None else (e.get("frm"), e.get("to"))
    return "%s%s n%s-n%s" % ("S" if e.get("kind") == "street" else "L", e.get("id"), a, b)


def kname(c, i):
    try:
        import twai_streetnet as SNN
        return "n%s %s" % (i, SNN.knot_name(c, i))
    except Exception:
        return "n%s" % i


def _sn(e):
    return "%s%s" % ("S" if e["kind"] == "street" else "L", e["id"])


def _way_txt(res, i):
    """The streets of way i after the common start up to the merge."""
    out, n = [], len(res["start"])
    for e in res["ways"][i][1][n:]:
        out.append(_sn(e))
        if e["to"] == res["merge"]:
            break
    return "-".join(out)


def why(c, res, e):
    """Log reason: entry, merged ways, width, other directions."""
    st = ("all start on %s, " % "-".join(_sn(x) for x in res["start"])) if res["start"] else ""
    if res["merge"] is not None:
        m = "%d ways %s%s merge at %s" % (len(res["bundle"]), st, " / ".join(_way_txt(res, i) for i in res["bundle"]),
                                           kname(c, res["merge"]))
    elif res["start"]:
        m = "%d ways %sthen split" % (len(res["bundle"]), st)
    else:
        m = "one fastest way (%.0f m)" % res["ways"][0][0]
    other = ", ".join("-".join(_sn(x) for x, _s in br)
                      + " (%.0f m)" % res["ways"][g[0]][0] for g, br in res["branches"])
    return "entry %s: %s; %s wide%s" % (kname(c, res["entry"]), m,
                                        "%.0f m" % e["width"] if e.get("width") is not None else "?",
                                        "; kept apart (other direction): " + other if other else "")


def _say(tac, key, text):
    """Log once per key (entry knot and pick): sources at one knot share it, no line per tick."""
    try:
        mem = tac.__dict__.setdefault("_sb2_said", set())
        if key not in mem:
            mem.add(key)
            tac.log(text)
    except Exception:
        pass


def _entry(c, p):
    return c.node_at(p[0], p[1], near_m=SB2_ENTRY_M), c.node_at(c.plaza[0], c.plaza[1], near_m=SB2_ENTRY_M)


def chokes(tac, p, min_from_m, gate_m):
    """SB2 for Tactician.choke_assign: the list CityModel.chokes(p, min_from_m) would give, with the SB2 picks first
    (main pick of the entry, then one pick per other direction); choke_assign keeps its filters and takes the first."""
    c = getattr(tac, "city", None)
    try:
        old = c.chokes(p, min_from_m=min_from_m)
    except Exception:
        return []
    try:
        a, b = _entry(c, p)
        res = analyse(c, a, b) if a is not None and b is not None else None
        if not res:
            return old
        gates = [tuple(g["pos"]) for g in (getattr(c, "gates", None) or [])]

        def ok(pt):
            return _d(pt, p) >= min_from_m and c.is_inside(pt[0], pt[1]) is True and all(_d(pt, g) >= gate_m for g in gates)
        main = (len(res["bundle"]) > 1 and _pick([(e, s) for e, s in res["trunk"]
                                                  if _d(e["pt"], c.plaza) >= SB2_SQUARE_M], ok)) \
            or _pick(res["trunk"], ok)    # owner: merged ways are blocked where they meet, not at the square
        if main is None:
            return old
        picks, seen = [main], {_k(main)}
        for _g, br in res["branches"]:
            e = _pick([(e, s) for e, s in br if _d(e["pt"], c.plaza) >= SB2_SQUARE_M], ok)
            if e is not None and _k(e) not in seen:
                picks.append(e)
                seen.add(_k(e))
        out = [_out(c, e) for e in picks] + [ch for ch in old if (ch.get("kind"), ch.get("id")) not in seen]
        was = next((ch for ch in old if c.is_inside(*ch["pt"]) is True and all(_d(ch["pt"], g) >= gate_m for g in gates)),
                   None)
        _say(tac, ("choke", a, _k(main)), "SB2: block at %s (%.0f, %.0f) (%s; old pick %s)" % (
            ename(main), main["pt"][0], main["pt"][1], why(c, res, main),
            ("%s%s at (%.0f, %.0f)" % ("S" if was["kind"] == "street" else "L", was["id"], was["pt"][0], was["pt"][1]))
            if was else "none"))
        return out
    except Exception:
        return old


def fallback_line(tac, foes_in, cands, ahead_m):
    """SB2 for Tactician.fallback_line: the next fall back line on the trunk of the enemy's ways from the knot most
    enemies inside stand at, with the old rules (at least ahead_m from every enemy inside, SB2_FB_SQUARE_M from the
    square, closer to the square than the nearest enemy). Without such a point: the old choice (None = the square)."""
    c = getattr(tac, "city", None)
    old = None
    try:
        old = max(cands, key=lambda k: _d(k["pt"], c.plaza)) if cands else None
        if not foes_in:
            return old
        P = [(float(e["x"]), float(e["z"])) for e in foes_in]
        cnt = {}
        for q in P:
            k = c.node_at(q[0], q[1], near_m=SB2_ENTRY_M)
            if k is not None:
                cnt[k] = cnt.get(k, 0) + 1
        if cnt:
            a = max(sorted(cnt), key=lambda k: (cnt[k], -_d(c.nodes[k]["c"], c.plaza)))
        else:
            a = c.node_at(sum(q[0] for q in P) / len(P), sum(q[1] for q in P) / len(P), near_m=SB2_ENTRY_M)
        b = c.node_at(c.plaza[0], c.plaza[1], near_m=SB2_ENTRY_M)
        res = analyse(c, a, b) if a is not None and b is not None else None
        if not res:
            return old
        near_sq = min(_d(q, c.plaza) for q in P)

        def ok(pt):
            return all(_d(pt, q) >= ahead_m for q in P) and SB2_FB_SQUARE_M <= _d(pt, c.plaza) < near_sq
        main = _pick(res["trunk"], ok)
        if main is None:
            return old
        tac.log("SB2: fall back line at %s (%.0f, %.0f) (%s; old pick %s)" % (
            ename(main), main["pt"][0], main["pt"][1], why(c, res, main),
            ("%s%s at (%.0f, %.0f)" % ("S" if old["kind"] == "street" else "L", old["id"], old["pt"][0], old["pt"][1]))
            if old else "the square"))
        return _out(c, main)
    except Exception:
        return old
