"""twai_vilseal.py - VIL8 (owner 19.12., game test 20261219_101944, Iol, the AI defends a village): seal the wide gaps.

Owner: "the gaps are blocked by one unit each. One unit is often not enough or not set up wide enough to seal it. Then
either several units are needed, or a spot further towards the plaza that is narrower should be blocked."

Why one unit per gap at Iol: VIL6 (twai_vilthreat.deal) found one hot gap (Southeast gap 1) and gave it ceil(width /
VIL1_ONE_UNIT_M) = 1 holder; the six quiet gaps got one watcher each by design; VIL6b had no street narrower than 0.7 x 8 m.
And the 8 m were wrong: a gap whose entry knot has no street kerb width takes min(bbox) of the knot polygon
(twai_village.find_gaps), the depth of a thin strip (91 x 8 m), not its width across the way in.

Rule (switch VIL8_ON, VIL1 source only, FORT1 unchanged; hooks in twai_village._holder_plan, holder_spot, inside_foes):
1. Seal width (seal_w): a real gap: the kerb width of a street at its entry knot as before, else the extent of the knot
   polygon across the gap's outward direction; merged entries add their spread; never under the model width. A VIL6b
   street block or another post: its width. The model width g["width"] is not changed (VIL6, VIL6b, VIL4d read it).
2. Frontage of a holder (frontage): its line width ceil(men / json rank_depth) x the json file spacing (DP1's numbers,
   VIL8_FILE_M without one), or the bridge width (state field "width") when wider; without rank_depth the bridge width,
   else twai_streets.SN_UNIT_W. A post is sealed when the summed frontage of its melee holders reaches the seal width plus
   VIL8_MARGIN_M.
3. Not sealed, a real gap: a narrower spot further in (inner): a street with a kerb width on EVERY way from the gap's entry
   knots to the square knot (twai_chokepick.ways, as VIL6b), its spot VIL8_INSET_M into that street, at most VIL8_DEPTH_M
   in (net or straight from the gap point, the longer), at least SB2_SQUARE_M from the plaza, narrower than the seal width. The nearest spot
   the holders seal wins: the post moves there under the same name (the gap point stays VIL6's threat reference; the
   holders, the missiles behind them, SPR1 and the gap fight use the post). Else the narrowest such spot is the target.
4. Still not sealed and the post is hot (a VIL6 hot post; every post under the old deal): more holders, side by side
   across the width (spot), up to VIL8_MAX_PER_POST: first the reserve (holders VIL1 left over, but VIL8_KEEP_SPARE stay:
   the common.10 spare and VIL6's helper), then a surplus holder of a sealed post, then (VIL6 only) the melee watcher of
   the quiet gap he reaches last, a walk within VIL6_WALK_MAX_M first. A hot post VIL6 left empty is filled the same way.
   Nothing left: best effort and one log line.
5. recheck (only on the ticks VIL6 re-checks): a post VIL6 turned hot since is sealed the same way once (donors: free
   holders but the spare, then quiet watchers, none in contact). Holder plan names resolve through twai_village.post_of
   (VIL6's _post_of and VIL4e's presence test see the moved post). VIL4e (too few holders: the square's street entries)
   runs before VIL1's plan and is unchanged.
Log prefix "VIL8:", one line per post and battle. Never raises: an error leaves the plan unchanged."""
import math
import sys

VIL8_ON = True              # owner 19.12.: new switches default ON
VIL8_MARGIN_M = 2.0         # guessed: the holders' summed frontage must reach the seal width plus this (1 m at each side)
VIL8_DEPTH_M = 80.0         # owner brief 19.12. (60 to 80 m): a narrower spot at most this far in (net or straight, the longer)
VIL8_INSET_M = 10.0         # chosen: the inner spot stands this far into its street (at most half the street length)
VIL8_MAX_PER_POST = 3       # as VIL6_MAX_PER_GAP: most melee holders on one post
VIL8_FILE_M = 1.0           # measured at Iol (20261219_101944, t=282): 200 men in 8 ranks stood 24 to 29 m wide; used
#                             when the unit json has no file spacing (DP1's "spacing")
VIL8_KEEP_SPARE = 1         # common.10: this many free holders stay in the reserve (the spare that refills a fallen gap and
#                             VIL6's helper for a quiet gap that turns hot)
LBL = "VIL8: "


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _VT():
    return sys.modules.get("twai_vilthreat") or __import__("twai_vilthreat")


def _VW():
    return sys.modules.get("twai_vilway") or __import__("twai_vilway")


def _CP():
    return sys.modules.get("twai_chokepick") or __import__("twai_chokepick")


def _STR():
    return sys.modules.get("twai_streets") or __import__("twai_streets")


def mem(s):
    """VIL8's memory in VIL1's state: posts ({name: post copy} the moved or widened posts), done (post names sealed as hot),
    ways ({gap: [ways]} cache), outer_e / outer_n (streets and knots between a moved gap and its spot), said, err."""
    v = s.get("vil8")
    if v is None:
        v = s["vil8"] = {"posts": {}, "done": set(), "ways": {}, "outer_e": set(), "outer_n": set(), "said": set(),
                         "err": False}
    return v


def _say(tac, s, key, text):
    v = mem(s)
    if key not in v["said"]:
        v["said"].add(key)
        tac.log(LBL + text)


def _err(tac, s, where, e):
    v = mem(s)
    if not v["err"]:
        v["err"] = True
        tac.log(LBL + "error %s in %s: %s (the plan stays as dealt)" % (type(e).__name__, where, e))


def _on(s):
    V = _V()
    return VIL8_ON and s is not None and V._src(s) == V.SRC


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if x > 0 and math.isfinite(x) else None


# ---------------------------------------------------------------- widths

def frontage(tac, u):
    """Metres one holder covers across a street in its line: ceil(men / json rank_depth) files x the json file spacing
    (DP1's numbers, VIL8_FILE_M without one), or the bridge width when that is wider (a unit ordered wider). The bridge
    width alone is no measure: a unit on the march reports its column (Iol t=146: 200 men, 16 m; in line 24 to 29 m).
    Without rank_depth: the bridge width, else SN_UNIT_W."""
    w = _num(u.get("width"))
    line = None
    try:
        d = (tac.db.get(u.get("type")) or {}) if getattr(tac, "db", None) is not None else {}
        rd, men = _num(d.get("rank_depth")), _num(u.get("men"))
        if rd and men:
            DP = sys.modules.get("twai_depth") or __import__("twai_depth")
            sp = DP.spacing(tac, u)[0] or VIL8_FILE_M
            line = math.ceil(men / rd) * float(sp)
    except Exception:  # noqa: BLE001
        line = None
    if line is not None:
        return max(line, w or 0.0)
    if w is not None and w >= 3.0:
        return w
    return float(_STR().SN_UNIT_W)


def _melee(tac, us):
    V = _V()
    return [u for u in us if V.holder_rank(tac, u) is not None]


def _cover(tac, us):
    return sum(frontage(tac, u) for u in _melee(tac, us))


def seal_w(m, g):
    """The width a post must be sealed across: kerb width of a street at the entry knot, else the knot polygon across
    the gap's outward direction, plus the spread of merged entries; never under g["width"]. Posts without knots: width."""
    w0 = float(g.get("width") or 0.0)
    nodes = [i for i in (g.get("nodes") or ()) if i in (getattr(m, "nodes", None) or {})]
    if g.get("pseudo") or g.get("vil8_inner") or not nodes:
        return w0
    edges = list(getattr(m, "streets", []) or []) + list(getattr(m, "links", []) or [])
    o = g.get("out") or (0.0, 0.0)
    lat = (-o[1], o[0])
    ws, pts = [], []
    for i in nodes:
        n = m.nodes[i]
        pts.append(tuple(n["c"]))
        kerb = [e["width"] for e in edges if i in (e.get("a"), e.get("b")) and e.get("width")]
        if kerb:
            ws.append(min(kerb))
            continue
        poly = n.get("poly") or []
        if len(poly) >= 3 and lat != (0.0, 0.0):
            pr = [q[0] * lat[0] + q[1] * lat[1] for q in poly]
            ws.append(max(pr) - min(pr))
    if not ws:
        return w0
    V = _V()
    spread = max([V._d(a, b) for a in pts for b in pts] or [0.0])
    return max(w0, max(ws) + spread)


# ---------------------------------------------------------------- the narrower spot inside

def _ways(tac, s, m, g):
    v = mem(s)
    k = g["name"]
    if k not in v["ways"]:
        ws = []
        n0 = _VT()._VS()._shr()._sq_node(tac, m)
        if n0 is not None:
            for i in g.get("nodes") or ():
                ws += [w for _L, w in _CP().ways(m, i, n0) if w]
        v["ways"][k] = ws
    return v["ways"][k]


def _along_line(m, e, d):
    """The point d metres into edge e from its frm end (centre line, else the straight knot line)."""
    ln = [tuple(q) for q in (e.get("line") or [])]
    a = tuple(m.nodes[e["frm"]]["c"])
    if len(ln) >= 2:
        V = _V()
        if V._d(ln[-1], a) < V._d(ln[0], a):
            ln = ln[::-1]
    else:
        ln = [a, tuple(m.nodes[e["to"]]["c"])]
    left = d
    for p, q in zip(ln, ln[1:]):
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        if L >= left and L > 0:
            k = left / L
            return (p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k)
        left -= L
    return ln[-1]


def inner(tac, s, m, g, w):
    """Narrower spots further in for gap g of seal width w: [{"e", "width", "in_m", "pt", "out"}] sorted by depth. Each
    street lies on every way from the gap's entry knots to the square knot. Depth in_m: the metres along the net (edge
    lengths) or the straight line from the gap point to the spot, whichever is longer (the net's edge lengths run short:
    Iol East gap to S26 summed 64 m, straight 109 m)."""
    CP, V = _CP(), _V()
    ws = _ways(tac, s, m, g)
    if not ws:
        return []
    ids = [set(CP._k(e) for e in way) for way in ws]
    best = {}
    for way in ws:
        s0 = 0.0
        for e in way:
            L = float(e.get("len") or 0.0)
            k = CP._k(e)
            s0b = s0
            s0 += L
            if e.get("width") is None or not all(k in x for x in ids) or float(e["width"]) >= w:
                continue
            ins = min(VIL8_INSET_M, L / 2.0)
            if k not in best or s0b + ins < best[k]["in_m"]:
                best[k] = {"e": e, "width": float(e["width"]), "in_m": s0b + ins, "ins": ins}
    out = []
    for c in best.values():
        e = c["e"]
        pt = _along_line(m, e, c["ins"])
        if V._d(pt, m.plaza) < CP.SB2_SQUARE_M:
            continue
        c["in_m"] = max(c["in_m"], V._d(pt, g["pt"]))
        if c["in_m"] > VIL8_DEPTH_M:
            continue
        c["pt"] = pt
        c["out"] = _VW().axis_out(m, e, pt, tuple(m.nodes[e["frm"]]["c"]))
        out.append(c)
    out.sort(key=lambda c: (c["in_m"], c["width"]))
    return out


def _outer(s, g, e):
    """The streets and knots between gap g and its inner street e: not "inside" for the reserve (before)."""
    v, CP = mem(s), _CP()
    for w in v["ways"].get(g["name"]) or ():
        hit = next((k for k, x in enumerate(w) if CP._k(x) == CP._k(e)), None)
        if hit is None:
            continue
        v["outer_e"] |= {x["id"] for x in w[:hit]}
        v["outer_n"] |= {x["frm"] for x in w[:hit + 1]}


def before(tac, m, e):
    """True when enemy e stands between a moved gap and its inner spot (VIL8): not "inside" for the reserve."""
    try:
        s = tac.__dict__.get("_vil1")
        v = (s or {}).get("vil8")
        if not VIL8_ON or not v or not (v["outer_e"] or v["outer_n"]) or s.get("model") is not m:
            return False
        k = _STR().locate(m, _V()._pos(e))
        if k is None:
            return False
        return (k[1] in v["outer_e"]) if k[0] == "e" else (k[1] in v["outer_n"])
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- the post layout

def posts(s):
    """{name: post copy} of the moved or widened posts (VIL8 off or another source: {})."""
    if not VIL8_ON or s is None or _V()._src(s) != _V().SRC:
        return {}
    return dict((s.get("vil8") or {}).get("posts") or {})


def spot(g, k, n):
    """Holder k of n at a VIL8 post: the first vil8_side side by side across vil8_w, evenly; the rest behind them in
    VIL7_DEPTH_M rows (as VIL7's narrow street blocks)."""
    V = _V()
    spot0 = V._add(g["pt"], g["out"], -V.VIL1_HOLD_IN_M)
    side = max(1, min(n, int(g.get("vil8_side") or 1)))
    w = float(g.get("vil8_w") or g.get("width") or 0.0)
    lat = (g["out"][1], -g["out"][0])
    col, row = (k, 0) if k < side else ((k - side) % side, (k - side) // side + 1)
    off = 0.0 if side == 1 else (col - (side - 1) / 2.0) * (w / side)
    return V._add(V._add(spot0, g["out"], -V.VIL7_DEPTH_M * row), lat, off)


def _side(tac, us, need):
    """How many of the holders us (in plan order) stand side by side: the fewest whose frontage reaches need, else all."""
    f, mel = 0.0, _melee(tac, us)
    for i, u in enumerate(mel):
        f += frontage(tac, u)
        if f >= need:
            return i + 1
    return max(1, len(mel))


# ---------------------------------------------------------------- the seal

def _names(tac, us):
    return ", ".join(u["id"] for u in us) or "open"


def _seal_one(tac, s, m, p, plan, hot, donors, need_of):
    """Seal post p (dict) of plan {name: [units]} in place. donors(target): yields (unit, from post name or None, why) in
    the order they may be taken. need_of(name): the seal need of another post (a surplus donor keeps it sealed). Returns
    the post copy to use (moved or widened) or None (the post stays as dealt)."""
    V = _V()
    k = p["name"]
    us = list(plan.get(k) or [])
    if not _melee(tac, us) and not hot:
        return None   # a quiet post without a melee watcher stays as dealt
    w = seal_w(m, p)
    f0 = f = _cover(tac, us)
    cand = None
    if f < w + VIL8_MARGIN_M and not p.get("pseudo") and not p.get("vil8_inner") and p.get("nodes"):
        cs = inner(tac, s, m, p, w)
        ok = [c for c in cs if c["width"] + VIL8_MARGIN_M <= f]
        cand = ok[0] if ok else (min(cs, key=lambda c: (c["width"], c["in_m"])) if cs and hot else None)
    tw = cand["width"] if cand is not None else w
    added = []
    if hot and f < tw + VIL8_MARGIN_M:
        it = donors(p if cand is None else dict(p, pt=tuple(cand["pt"])))
        while f < tw + VIL8_MARGIN_M and len(_melee(tac, us)) < VIL8_MAX_PER_POST:   # no pull past the need
            got = next(it, None)
            if got is None:
                break
            u, frm, why = got
            if frm is not None:
                if why == "surplus" and _cover(tac, [x for x in plan[frm] if x["id"] != u["id"]]) < need_of(frm):
                    continue
                plan[frm] = [x for x in plan[frm] if x["id"] != u["id"]]
            us.append(u)
            f += frontage(tac, u)
            added.append((u, frm, why))
    plan[k] = us
    need = tw + VIL8_MARGIN_M
    mel = _melee(tac, us)
    if not mel:
        return None   # a hot post nobody could reach: VIL6 and VIL4e decide as before
    if cand is None and not added:
        if f >= need:
            _say(tac, s, "cover " + k, "%s %d m: %s cover %d m" % (k, round(w), _names(tac, mel), round(f)))
            if len(mel) > 1 and p.get("pseudo") and frontage(tac, mel[0]) < need:
                return dict(p, vil8=True, vil8_w=w, vil8_side=_side(tac, us, need))   # side by side, not a column
            return None
        _say(tac, s, "cover " + k, "%s %d m: %s cover %d m (best effort: no narrower spot inside%s)" % (
            k, round(w), _names(tac, mel), round(f), " and no holder left to add" if hot else ", a quiet watcher"))
        return dict(p, vil8=True, vil8_w=w, vil8_side=_side(tac, us, need)) if len(mel) > 1 else None
    if cand is not None:
        e = cand["e"]
        q = dict(p, pt=tuple(cand["pt"]), width=cand["width"], out=tuple(cand["out"]), dist=V._d(cand["pt"], m.plaza),
                 vil8=True, vil8_inner=True, vil8_w=cand["width"], gap_pt=tuple(p["pt"]), gap_w=w, edge=e["id"],
                 in_m=cand["in_m"])
        _outer(s, p, e)
        _say(tac, s, "moved " + k, "%s too wide (%d m for %d m): held at %s (%d, %d) %d m, %d m further in" % (
            k, round(w), round(f0), _CP().ename(e).split()[0], round(cand["pt"][0]), round(cand["pt"][1]),
            round(cand["width"]), round(cand["in_m"])))
    else:
        q = dict(p, vil8=True, vil8_w=w)
    q["vil8_side"] = _side(tac, us, need)
    more = "".join(" + %s (%s)" % (u["id"], "the reserve" if frm is None else (
        "from the quiet %s" % frm if why == "quiet" else "from the %s" % frm)) for u, frm, why in added)
    _say(tac, s, "cover " + k, "%s%s %d m: %s cover %d m%s%s" % (
        k, " (inside)" if cand is not None else "", round(tw), _names(tac, mel), round(f),
        (" (more holders side by side:%s)" % more) if added else "",
        "" if f >= need else " (best effort: %s)" % ("at most %d holders" % VIL8_MAX_PER_POST if len(mel) >= VIL8_MAX_PER_POST
                                                   else "no holder left to add")))
    return q


def _quiet_order(names, hot):
    """Quiet post names, the one he reaches last first (VIL6 ranks quiet gaps by his arrival)."""
    return [k for k in reversed(names) if k not in hot]


def seal(tac, st, s, m, ranked, plan, rest):
    """Hook twai_village._holder_plan right after assign_holders: (ranked, plan, rest) with the wide posts moved in or
    widened. Unchanged with the switch off, FORT1 or on an error."""
    if not _on(s) or m is None or not ranked:
        return ranked, plan, rest
    try:
        V, VT = _V(), _VT()
        v = mem(s)
        v6 = s.get("vil6") if VT.VIL6_ON else None
        names = [g["name"] for g in ranked]
        hot = set(v6["posts"]) & set(names) if v6 and v6.get("posts") else set(names)
        line = ((v6 or {}).get("line") or {}).get("name")
        plan = {k: list(us) for k, us in plan.items()}
        rest = list(rest)
        by = {g["name"]: g for g in ranked}
        needs = {}

        def need_of(k):
            if k not in needs:
                g = v["posts"].get(k) or by.get(k)
                needs[k] = (seal_w(m, g) if g is not None else 0.0) + VIL8_MARGIN_M
            return needs[k]

        def donors(tgt):
            res = sorted(_melee(tac, rest), key=lambda u: (V._d(V._pos(u), tgt["pt"]), u["id"]))
            out = [(u, None, "reserve") for u in res[:max(0, len(res) - VIL8_KEEP_SPARE)]]   # common.10: the spare stays
            for k in names:   # a surplus holder of another hot post that stays sealed without it
                if k != tgt["name"] and k in hot and len(_melee(tac, plan.get(k) or [])) > 1:
                    out += [(u, k, "surplus") for u in reversed(_melee(tac, plan[k]))]
            if v6 and v6.get("posts"):
                qs = [k for k in _quiet_order(names, hot) if k != tgt["name"]]
                far = lambda k: min([V._d(V._pos(u), tgt["pt"]) for u in _melee(tac, plan.get(k) or [])] or [1e9]) > \
                    VT.VIL6_WALK_MAX_M
                for k in sorted(qs, key=lambda k: (far(k), qs.index(k))):
                    out += [(u, k, "quiet") for u in _melee(tac, plan.get(k) or [])]
            for u, frm, why in out:
                if frm is None and u not in rest:
                    continue
                if frm is not None and u not in (plan.get(frm) or []):
                    continue
                if frm is None:
                    rest.remove(u)
                yield u, frm, why

        for g in ranked:
            if g["name"] == line:
                continue
            q = _seal_one(tac, s, m, g, plan, g["name"] in hot, donors, need_of)
            if q is not None:
                v["posts"][g["name"]] = q
                needs.pop(g["name"], None)
            if g["name"] in hot:
                v["done"].add(g["name"])
        return ranked, plan, rest
    except Exception as e:  # noqa: BLE001
        _err(tac, s, "seal", e)
        return ranked, plan, rest


def recheck(tac, st, s, m, hp, free, foes):
    """Hook twai_village._holder_plan right after VIL6's recheck: a post that turned hot since gets the seal once (donors:
    free unplanned holders, then quiet watchers, none in contact); a released post may be sealed again later."""
    if not _on(s) or m is None or not hp:
        return
    try:
        V, VT = _V(), _VT()
        v6 = s.get("vil6") if VT.VIL6_ON else None
        if not v6 or not v6.get("posts") or s.get("vil4e_latch"):
            return
        v = mem(s)
        hot = set(v6["posts"])
        if v.get("v6next") == v6.get("next"):
            return   # only on the ticks VIL6 re-checked (every VIL4E_RECHECK_S)
        v["v6next"] = v6.get("next")
        v["done"] &= hot
        new = [k for k in hp["ranked"] if k in hot and k not in v["done"] and k in hp["plan"]]
        if not new:
            return
        cm = V._contact() * 1.4
        by = {u["id"]: u for u in free}
        gl = {g["name"]: g for g in m.gaps}
        gl.update(v6.get("pseudo") or {})
        gl.update(v["posts"])
        planned = {x for ids in hp["plan"].values() for x in ids}
        pool = [u for u in free if u["id"] not in planned and V.holder_rank(tac, u) is not None
                and V._nearest(u, foes, within=cm) is None]
        plan = {k: [by[x] for x in ids if x in by] for k, ids in hp["plan"].items()}
        quiet = [k for k in reversed(hp["ranked"]) if k not in hot]

        def donors(tgt):
            for u in sorted(pool, key=lambda u: (V._d(V._pos(u), tgt["pt"]), u["id"])):
                if u in pool and len(pool) > VIL8_KEEP_SPARE:   # common.10: the spare stays
                    pool.remove(u)
                    yield u, None, "reserve"
            for k in quiet:
                for u in list(_melee(tac, plan.get(k) or [])):
                    if V._nearest(u, foes, within=cm) is None:
                        yield u, k, "quiet"

        for k in new:
            v["done"].add(k)
            g = gl.get(k)
            if g is None:
                continue
            before_ids = {kk: [u["id"] for u in us] for kk, us in plan.items()}
            q = _seal_one(tac, s, m, g, plan, True, donors, lambda _k: 1e9)
            if q is not None:
                v["posts"][k] = q
            for kk, us in plan.items():   # write the moves back; units not free this tick stay where they were
                if [u["id"] for u in us] != before_ids.get(kk):
                    keep = [x for x in hp["plan"].get(kk, []) if x not in by]
                    hp["plan"][kk] = keep + [u["id"] for u in us]
    except Exception as e:  # noqa: BLE001
        _err(tac, s, "recheck", e)
