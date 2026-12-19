"""twai_vilway.py - VIL6b (owner 17.12., design note VILGAP_1712): block his ways where the street is narrow, inside the
village, instead of at the wide gaps.

twai_chokepick (SB2) finds the narrow point of the ways from ONE entry knot to the square knot. His ways from two hot gaps
share streets: S46 (19 m) cuts the North way and two Northeast ways, S19 (18 m) the other two Northeast ways (nordic_city_b),
two blocks of 15 to 19 m against 47 + 48 m of gap. cover() is the union the single-knot analyse cannot see:
1. CP.ways from every entry knot of every hot gap to the square knot (the ways he could take to the plaza);
2. greedy cover: the street that serves most gaps, then cuts most of the ways still open, the best SB2 score (width + SB2_NEAR_K x metres along,
   CP._pick's key) first, never a street within SB2_SQUARE_M of the square, until every way is cut;
3. a pick counts only when it is narrower than VIL6B_NARROW_K x the narrowest gap it covers (else that gap stays at the gap),
   a gap is replaced only when every one of its ways is cut by a counting pick, and the blocks must not outnumber the gaps
   they replace.
Each block is a pseudo gap {name, pt, width, out (towards the enemy knot of the street), nodes [], pseudo, covers} in the shape
of a model gap, so twai_village._defend places and faces the holders unchanged. before_pick() tells twai_village.inside_foes
which foes stand between a gap and its block (they are not "inside" for the reserve). Log prefix "VIL6b:". Switch VIL6B_ON
(False = the hot gaps stay as they are). Never raises: any error gives the real gaps."""
import math
import sys

VIL6B_ON = True              # owner 17.12.: new switches default ON
VIL6B_NARROW_K = 0.7         # owner decision 17.12.: a block inside the village only when narrower than this x the gap width
LBL = "VIL6b: "


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _VT():
    return sys.modules.get("twai_vilthreat") or __import__("twai_vilthreat")


def _CP():
    return sys.modules.get("twai_chokepick") or __import__("twai_chokepick")


def _STR():
    return sys.modules.get("twai_streets") or __import__("twai_streets")


def axis_out(m, e, pt, toward):
    """VIL7 (design VILGAP2 item 7): the unit vector along the centre line of street edge e at pt, pointing towards the
    point `toward` (his side). The old out pointed at the enemy knot centre (S46: 43 degrees off the street axis, the holders
    stood skewed and faced the houses). No usable line: the straight direction to `toward`."""
    V = _V()
    d0 = V._norm(toward[0] - pt[0], toward[1] - pt[1])
    try:
        ln = [tuple(q) for q in (e.get("line") or [])]
        if e.get("kind") not in (None, "street") or len(ln) < 2:
            return d0
        STR = _STR()
        k = min(range(len(ln) - 1), key=lambda i: STR._seg_d(pt, ln[i], ln[i + 1]))
        d = V._norm(ln[k + 1][0] - ln[k][0], ln[k + 1][1] - ln[k][1])
        if d == (0.0, 0.0):
            return d0
        return d if d[0] * d0[0] + d[1] * d0[1] >= 0.0 else (-d[0], -d[1])
    except Exception:  # noqa: BLE001
        return d0


def cover(tac, st, s, m, hot, arr):
    """The hot gaps as posts: [post dict, ...] ordered by his arrival (arr {gap name: s}); a post is a real gap or a pseudo
    gap (a street block) that replaces gaps. The real gaps unchanged on any problem or with the switch off."""
    if not VIL6B_ON or not hot:
        return list(hot)
    V, vt = _V(), _VT()
    try:
        key = (tuple(g["name"] for g in hot), id(m))
        mem = vt.mem(s)
        if mem["cover"] is not None and mem["cover"][0] == key:
            return list(mem["cover"][1])
        CP = _CP()
        n0 = vt._VS()._shr()._sq_node(tac, m)
        if n0 is None:
            return list(hot)
        ways = {}                 # (gap name, i) -> [edges in travel order]
        for g in hot:
            for i in g.get("nodes") or ():
                for _L, w in CP.ways(m, i, n0):
                    if w:
                        ways[(g["name"], len(ways))] = w
        cand = {}                 # edge id -> {"e", "ways", "along"}
        for wk, w in ways.items():
            s0 = 0.0
            for e in w:
                if V._d(tuple(e["pt"]), m.plaza) >= CP.SB2_SQUARE_M:
                    c = cand.setdefault(e["id"], {"e": e, "ways": set(), "along": s0})
                    c["ways"].add(wk)
                    c["along"] = min(c["along"], s0)
                s0 += float(e.get("len") or 0.0)
        score = lambda c: CP._w(c["e"]) + CP.SB2_NEAR_K * c["along"]
        gw = {g["name"]: g for g in hot}
        cuts = {id(c): {wk[0] for wk in c["ways"]} for c in cand.values()}
        # only a street narrower than VIL6B_NARROW_K x the narrowest gap it covers may replace those gaps (the gap street
        # itself, common to all the ways of its gap, is never narrow enough and must not win the greedy count)
        pool = [c for c in cand.values() if CP._w(c["e"]) < VIL6B_NARROW_K * min(gw[k]["width"] for k in cuts[id(c)])]
        left, narrow = set(ways), []
        while left:
            best = max(pool, key=lambda c: (len({wk[0] for wk in c["ways"] & left}), len(c["ways"] & left), -score(c),
                                            -c["e"]["id"]), default=None)   # most gaps first, then most ways, then SB2's score
            if best is None or not best["ways"] & left:
                break
            narrow.append(best)
            left -= best["ways"]
        done = set()
        for g in hot:
            mine = [wk for wk in ways if wk[0] == g["name"]]
            if mine and all(any(wk in p["ways"] for p in narrow) for wk in mine):
                done.add(g["name"])
        use = [p for p in narrow if cuts[id(p)] & done]
        if not done or len(use) > len(done):
            mem["cover"] = (key, list(hot))
            return list(hot)
        posts = []
        for p in use:
            e = p["e"]
            c0 = m.nodes[e["frm"]]["c"]
            out = axis_out(m, e, tuple(e["pt"]), c0)   # VIL7: along the street, not at the knot centre
            cov = sorted(cuts[id(p)] & done)
            posts.append({"name": "block " + CP.ename(e).split()[0], "pt": tuple(e["pt"]), "width": CP._w(e), "out": out,
                          "nodes": [], "pseudo": True, "covers": cov, "edge": e["id"], "dist": V._d(tuple(e["pt"]), m.plaza)})
        posts += [g for g in hot if g["name"] not in done]
        t = lambda p: min(arr.get(k, 1e9) for k in (p.get("covers") or [p["name"]]))
        posts.sort(key=lambda p: (t(p), p["name"]))
        _outer(mem, m, ways, use, done)
        mem["cover"] = (key, list(posts))
        tac.log(LBL + "%s held at %d street block(s) inside the village instead of %s: %s" % (
            ", ".join(sorted(done)), len(use), " + ".join("%d m" % round(gw[k]["width"]) for k in sorted(done)),
            "; ".join("%s (%d, %d) %d m, %d m from the plaza, facing %d deg" % (
                p["name"], round(p["pt"][0]), round(p["pt"][1]), round(p["width"]), round(p["dist"]),
                round(math.degrees(math.atan2(p["out"][1], p["out"][0])))) for p in posts if p.get("pseudo"))))
        return list(posts)
    except Exception as e:  # noqa: BLE001
        if not vt.mem(s)["err"]:
            vt.mem(s)["err"] = True
            tac.log(LBL + "error %s: %s (the real gaps)" % (type(e).__name__, e))
        return list(hot)


def _outer(mem, m, ways, use, done):
    """The streets and knots between a replaced gap and its block (his side of the block): outer_e, outer_n of mem."""
    out_e, out_n, in_e = set(), set(), set()
    ids = {p["e"]["id"] for p in use}
    for (gk, _i), w in ways.items():
        if gk not in done:
            continue
        hit = next((k for k, e in enumerate(w) if e["id"] in ids), None)
        if hit is None:
            continue
        out_e |= {e["id"] for e in w[:hit]}
        out_n |= {e["frm"] for e in w[:hit + 1]}
        in_e |= {e["id"] for e in w[hit + 1:]}
    mem["outer_e"], mem["outer_n"] = out_e - in_e - ids, out_n


def before_pick(tac, m, e):
    """True when enemy e stands between a replaced gap and its street block (VIL6b): not "inside" for the reserve."""
    try:
        s = tac.__dict__.get("_vil1")
        v = (s or {}).get("vil6")
        if not VIL6B_ON or not v or not v["pseudo"] or s.get("model") is not m:
            return False
        k = _STR().locate(m, _V()._pos(e))
        if k is None:
            return False
        return (k[1] in v["outer_e"]) if k[0] == "e" else (k[1] in v["outer_n"])
    except Exception:  # noqa: BLE001
        return False
