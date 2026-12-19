"""twai_vilthreat.py - VIL6 (owner 17.12., game test 20261217_115610, design note VILGAP_1712): village gap holders by the
direction his army comes from.

Fault: twai_village.assign_holders dealt one holder to every gap in the order of his distance, so six gaps got six holders
while his whole army stood north. Only pikes and hoplites could be a second holder (spears and swords never), the best
holder went to the top gap wherever it stood (A1.3 walked 350 m, A1.14 269 m), hold_check and VIL4e counted all gaps and
the plan was fixed once, so a quiet gap that became threatened got nothing.

Now (VIL1 source only, FORT1 keeps the old deal; hook at the top of twai_village.assign_holders):
1. Hot gaps: his earliest arrival at each gap (his foot, json run speed; round the ring outside the village by
   twai_village._walk_way, straight inside) within VIL6_HOT_S of his earliest, or his threat share (twai_village._threat)
   of at least VIL6_SHARE. A hot gap stays hot (no flip-flop). No unit of his in sight: his deployment zone of the model.
2. VIL6b (twai_vilway.cover) may turn the hot gaps into fewer, narrower street blocks inside the village (pseudo gaps).
3. The deal: one holder per hot post (arrival order), then second and third holders on the hot posts by threat share
   (every holder rank, up to the width of the post), then one watcher per quiet gap (foot left over, else a missile unit,
   else open). Holders are matched to the places by walk time (min cost assignment: walk seconds, the holder class on
   a hot post, a walk over VIL6_WALK_MAX_M only when no closer fit exists).
4. recheck (twai_village._holder_plan, every VIL4E_RECHECK_S): a quiet gap turns hot when his reach time is under the
   walk time of the nearest spare or surplus hot holder plus VIL6_QUIET_MARGIN_S (the VIL4h quiet rule); that holder goes
   there. only_hot gives hold_check and VIL4e (twai_vilsquare) the hot posts only.
VIL7 (owner 17.12., game test 20261217_134551, design VILGAP2_1712): the re-check was repaired and gets a release.
 - A post turns hot only by the analyse rule: each of his movers counts for the first post he reaches (t1), and only while
   he closes in on it (VIL4h _heading) or stands near it; our walk decides WHO goes, never IF.
 - Reserves fill new posts: the helper is a free (unplanned) holder or the watcher of a quiet post that stays quiet, never a
   holder of a hot post, never a unit on its way (not yet at its post) or one that arrived less than VIL6_SETTLE_S ago.
 - A hot post that is quiet for VIL6_RELEASE_S (the walled SIEGE_CHOKE_KEEP_S rule) is released: all but one holder go back to
   the reserve, the last one stays as its watcher. A released street block turns hot again by its covered gaps.
 - Walk times and his arrival run over the street net (twai_streets.path), straight when a point is off the net.
 - Under the VIL4e square latch nothing is dealt or re-checked (fault 3). A middle fall back line (VIL7_LINE_ON): see line().
Log prefix "VIL6:". Switch VIL6_ON (False = the old deal exactly). Never raises: any error gives the old deal."""
import math
import sys

VIL6_ON = True               # owner 17.12.: new switches default ON
VIL6_HOT_S = 30.0            # owner decision 17.12.: hot = his arrival within this long of his earliest arrival
VIL6_SHARE = 0.30            # guessed: or his threat share (twai_village._threat) of at least this
VIL6_QUIET_MARGIN_S = 10.0   # guessed: a quiet gap turns hot when his reach is under the holder's walk plus this
VIL6_WALK_MAX_M = 150.0      # owner decision 17.12.: no holder walks farther unless no closer fit exists
VIL6_RANK_S = 15.0           # guessed: walk seconds one holder class step is worth (hot: strong first, watcher: weak)
VIL6_MAX_PER_GAP = 3         # guessed: most holders on one post
VIL6_RELEASE_S = 30.0        # owner 17.12.: a post quiet this long is released (the walled SIEGE_CHOKE_KEEP_S)
VIL6_SETTLE_S = 20.0         # guessed: a holder that arrived at its post holds it at least this long (no donor, no release)
VIL6_NEAR_M = 60.0           # a mover this near a gap point counts as there (VIL4H_QUIET_M), closing in or not
VIL6_QUIET_ARR_S = 15.0      # release: his arrival over the earliest plus VIL6_HOT_S plus this
VIL6_SHARE_GAP = 0.1         # release: his threat share under VIL6_SHARE minus this
VIL7_LINE_ON = True          # owner 17.12. Q2: one middle fall back line (walled Z13z9 fallback_line) before the square
VIL7_LINE_MIN_M = 40.0       # the middle line lies at least this much nearer the plaza than the block it replaces
LBL = "VIL6: "
_FAR = 1000.0                # cost added for a walk over VIL6_WALK_MAX_M (a closer fit always wins)


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _VS():
    return sys.modules.get("twai_vilsquare") or __import__("twai_vilsquare")


def _VW():
    return sys.modules.get("twai_vilway") or __import__("twai_vilway")


def _STR():
    return sys.modules.get("twai_streets") or __import__("twai_streets")


def _CP():
    return sys.modules.get("twai_chokepick") or __import__("twai_chokepick")


def mem(s):
    """VIL6's memory in VIL1's state: hot (real gap names), posts (hot post names in order), pseudo ({name: post dict}),
    next (recheck time), cover (cache), outer_e / outer_n (the ways between a gap and its block). VIL7: since ({post: tick it
    turned hot}), quiet ({post: tick it was first quiet}), arrived ({uid: (post, tick it got there)}), line (the middle fall
    back line post dict, or None)."""
    v = s.get("vil6")
    if v is None:
        v = s["vil6"] = {"hot": set(), "posts": [], "pseudo": {}, "next": None, "cover": None, "outer_e": set(),
                         "outer_n": set(), "said": set(), "err": False}
    for k, f in (("since", dict), ("quiet", dict), ("arrived", dict), ("line", lambda: None)):
        if k not in v:
            v[k] = f()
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
        tac.log(LBL + "error %s in %s: %s (the old deal)" % (type(e).__name__, where, e))


# ---------------------------------------------------------------- his arrival and threat per gap

def movers(tac, st, m):
    """([(point, speed m/s, id)] of his foot (all his units when no foot), his units): the units that decide where he
    arrives. Nothing of his known: the middles of the other deployment zones of the model at the march speed."""
    V = _V()
    his = [e for e in V._his(st) if not e.get("routing")]
    foot = [e for e in his if not V._is_cav(tac, e) and not V._is_general(tac, e) and V._role(tac, e) not in V.MISSILE_FOOT]
    use = foot or his
    if use:
        return [(V._pos(e), V._speed(tac, e), e["id"]) for e in use], his
    dz = getattr(m, "def_zone", None)
    az = [q for al, qs in (getattr(m, "zones", None) or {}).items() if al != dz for q in qs]
    mid = [tuple(V._mean(list(q))) for q in az if q]
    return [(c, V.VIL4D_WALK_MPS, "zone") for c in mid if not m.is_inside(c[0], c[1])], []   # a zone in the village is no direction


def street_m(m, p, q):
    """VIL7: metres from p to q over the street net (twai_streets.path), never less than the straight line; straight when a
    point is off the net or there is no way (the net covers only the inside of the village)."""
    V = _V()
    d = V._d(p, q)
    try:
        import twai_streets as STR
        import twai_streetcav as SC
        ka, sa = SC._src(m, p)
        kb, sb = SC._src(m, q)
        if ka is None or kb is None or ka == kb:
            return d
        best = None
        for dn, dm in sb.items():
            r = STR.path(m, sa, dn)
            if r and (best is None or r[0] + dm < best):
                best = r[0] + dm
        return max(d, best) if best is not None else d
    except Exception:  # noqa: BLE001
        return d


def _times(m, mv, gaps):
    """VIL7: ({gap name: (earliest arrival s, id)} of all movers, {gap name: [(s, id)] of the movers that reach it FIRST}):
    one foe counts for the post he reaches first, not for every post (fault 1 cause 3)."""
    V = _V()
    tall, first = {}, {}
    for p, sp, uid in mv:
        ins = m.is_inside(p[0], p[1])
        row = []
        for g in gaps:
            w = street_m(m, p, g["pt"]) if ins else V._walk_way(m, p, g, 0.0)
            row.append((w / max(0.5, sp), g["name"]))
        for t, k in row:
            if k not in tall or t < tall[k][0]:
                tall[k] = (t, uid)
        t, k = min(row)
        first.setdefault(k, []).append((t, uid))
    return tall, first


def arrival(m, mv, g):
    """(seconds, id) of the earliest of the movers at gap g: the street net inside the village, round the ring outside."""
    V = _V()
    best = None
    for p, sp, uid in mv:
        w = street_m(m, p, g["pt"]) if m.is_inside(p[0], p[1]) else V._walk_way(m, p, g, 0.0)
        t = w / max(0.5, sp)
        if best is None or t < best[0]:
            best = (t, uid)
    return best


def analyse(tac, st, s, m, gaps):
    """{gap name: {"t": arrival s, "who": id, "share": threat share, "t1": arrival of the movers that reach it first,
    "firsts": [ids], "rule": hot by the rule alone}} and the hot names (sticky until the release pass drops them), or None."""
    V = _V()
    mv, his = movers(tac, st, m)
    if not mv:
        return None
    tall, first = _times(m, mv, gaps)
    info = {}
    for g in gaps:
        a = tall[g["name"]]
        fs = sorted(first.get(g["name"], ()))
        info[g["name"]] = {"t": a[0], "who": a[1], "share": 0.0, "t1": fs[0][0] if fs else 9999.0,
                           "firsts": [u for _t, u in fs]}
    th = {g["name"]: V._threat(tac, his, g) for g in gaps} if his else {}
    tot = sum(th.values())
    for k, x in th.items():
        info[k]["share"] = x / tot if tot > 0 else 0.0
    t0 = min(x["t"] for x in info.values())
    for x in info.values():
        x["rule"] = x["t1"] <= t0 + VIL6_HOT_S or x["share"] >= VIL6_SHARE
    v = mem(s)
    hot = {k for k, x in info.items() if x["rule"]} | (v["hot"] & set(info))
    return info, hot


# ---------------------------------------------------------------- the min cost assignment

def _hungarian(c):
    """Column per row of the cheapest assignment of n rows to m >= n columns (cost matrix c, list of lists)."""
    n = len(c)
    m = len(c[0]) if n else 0
    inf = 1e18
    u, v, p, way = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = [inf] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], inf, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = c[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    res = [None] * n
    for j in range(1, m + 1):
        if p[j]:
            res[p[j] - 1] = j - 1
    return res


def _match(rows, cols, cost):
    """[(row, col)] of the cheapest matching of the shorter list into the longer one."""
    if not rows or not cols:
        return []
    if len(rows) <= len(cols):
        r = _hungarian([[cost(a, b) for b in cols] for a in rows])
        return [(rows[i], cols[j]) for i, j in enumerate(r) if j is not None]
    r = _hungarian([[cost(a, b) for a in rows] for b in cols])
    return [(rows[j], cols[i]) for i, j in enumerate(r) if j is not None]


def _walk(tac, u, post):
    """(metres, seconds) of unit u to the post: over the street net (VIL7), straight when the model has none."""
    V = _V()
    m = (tac.__dict__.get("_vil1") or {}).get("model")
    a = V._pos(u)
    d = street_m(m, a, post["pt"]) if m is not None else V._d(a, post["pt"])
    return d, d / max(0.5, V._speed(tac, u))


# ---------------------------------------------------------------- the deal

def _cap(post):
    V = _V()
    return min(VIL6_MAX_PER_GAP, max(1, int(math.ceil(post["width"] / V.VIL1_ONE_UNIT_M))) + (1 if post.get("pseudo") else 0))


def deal(tac, st, gaps, units, hold, spare, s):
    """The VIL6 deal for VIL1: (ranked posts, {post name: [units]}, rest) in the shape of twai_village.assign_holders, or
    None (switch off, FORT1, no map, an error: the old deal). hold = the holder units by class (the spare already out)."""
    V = _V()
    if not VIL6_ON or s is None or V._src(s) != V.SRC or len(gaps) < 2 or s.get("vil4e_latch"):   # VIL7: not under the latch
        return None
    try:
        m = s.get("model")
        if m is None:
            return None
        got = analyse(tac, st, s, m, gaps)
        if got is None:
            return None
        info, hot = got
        v = mem(s)
        ln = v.get("line") if VIL7_LINE_ON else None   # VIL7: the middle fall back line is the only post
        if ln:
            hot = {g["name"] for g in gaps}
        byname = {g["name"]: g for g in gaps}
        hot_gaps = sorted([byname[k] for k in hot if k in byname], key=lambda g: (info[g["name"]]["t"], g["name"]))
        quiet = sorted([g for g in gaps if g["name"] not in hot], key=lambda g: (info[g["name"]]["t"], g["name"]))
        posts = [ln] if ln else _VW().cover(tac, st, s, m, hot_gaps, {k: x["t"] for k, x in info.items()})
        for p in posts:
            if p.get("pseudo"):
                v["pseudo"][p["name"]] = p
        share = {p["name"]: sum(info[k]["share"] for k in (p.get("covers") or [p["name"]]) if k in info) for p in posts}
        slots = [(p, "hot") for p in posts]
        want = {p["name"]: _cap(p) - 1 for p in posts}
        while any(want.values()):
            for p in sorted(posts, key=lambda p: (-share[p["name"]], posts.index(p))):
                if want[p["name"]] > 0:
                    want[p["name"]] -= 1
                    slots.append((p, "hot"))
        n_hot = len(slots)
        slots += [(g, "watch") for g in quiet]
        pool = list(hold) + list(spare)   # common.10: the spare stays one unit, but the walk decides which one (the unmatched)
        use = slots[:len(hold)]

        def cost(u, sl):
            post, kind = sl
            d, t = _walk(tac, u, post)
            r = V.holder_rank(tac, u)
            return t + VIL6_RANK_S * (r if kind == "hot" else 3 - r) + (_FAR if d > VIL6_WALK_MAX_M else 0.0)
        plan = {p["name"]: [] for p in posts + quiet}
        placed = set()
        for u, (post, _k) in _match(pool, use, cost):
            plan[post["name"]].append(u)
            placed.add(u["id"])
        empty = [g for g in quiet if not plan[g["name"]]]
        if empty:   # no foot left for a quiet gap: a missile unit watches it
            mis = [u for u in units if u["id"] not in placed and V.holder_rank(tac, u) is None and not V._is_cav(tac, u)
                   and not V._is_general(tac, u) and V._role(tac, u) in V.MISSILE_FOOT]
            for u, g in _match(mis, empty, lambda a, b: _walk(tac, a, b)[1] + (_FAR if _walk(tac, a, b)[0] > VIL6_WALK_MAX_M
                                                                               else 0.0)):
                d, tw = _walk(tac, u, g)
                if d <= VIL6_WALK_MAX_M and tw <= info[g["name"]]["t"]:   # missiles: a hard cap, and there before him; else the reserve
                    plan[g["name"]].append(u)
                    placed.add(u["id"])
        rk = lambda u: (V.holder_rank(tac, u) if V.holder_rank(tac, u) is not None else 9, -V._power(tac, u), u["id"])
        for k in plan:
            plan[k].sort(key=rk)
        ranked = posts + quiet
        rest = [u for u in pool if u["id"] not in placed]
        v["hot"] = {k for k in hot}
        v["posts"] = [p["name"] for p in posts]
        v["since"] = {k: t for k, t in v["since"].items() if k in v["posts"]}   # VIL7: when each hot post turned hot
        for k in v["posts"]:
            v["since"].setdefault(k, st.get("tick") or 0)
        _log(tac, s, info, hot, posts, quiet, plan, n_hot)
        return ranked, plan, rest
    except Exception as e:  # noqa: BLE001
        _err(tac, s, "deal", e)
        return None


def _log(tac, s, info, hot, posts, quiet, plan, n_hot):
    key = ("deal", tuple(p["name"] for p in posts), tuple(sorted(hot)))
    txt = "hot: " + "; ".join("%s (%s %d s, share %.2f): %s" % (
        p["name"], info[(p.get("covers") or [p["name"]])[0]]["who"], round(min(info[k]["t"] for k in (p.get("covers") or [p["name"]]))),
        sum(info[k]["share"] for k in (p.get("covers") or [p["name"]])), ", ".join(u["id"] for u in plan[p["name"]]) or "open")
        for p in posts)
    if quiet:
        txt += " | quiet: " + "; ".join("%s (%d s): %s" % (g["name"], round(info[g["name"]]["t"]), ", ".join(
            "%s%s" % (u["id"], "" if _V().holder_rank(tac, u) is not None else " missiles") for u in plan[g["name"]]) or "open")
            for g in quiet)
    _say(tac, s, key, txt)


# ---------------------------------------------------------------- hot posts for the counts

def posts_of(tac, gaps):
    """The hot post dicts (real gaps and pseudo gaps) when gaps is VIL1's own model gap list and VIL6 dealt, else None."""
    try:
        if not VIL6_ON:
            return None
        s = tac.__dict__.get("_vil1")
        m = (s or {}).get("model")
        v = (s or {}).get("vil6")
        if not v or not v.get("posts") or m is None or gaps is not m.gaps:
            return None
        by = {g["name"]: g for g in m.gaps}
        by.update(v["pseudo"])
        return [by[k] for k in v["posts"] if k in by]
    except Exception:  # noqa: BLE001
        return None


def only_hot(tac, gaps):
    """gaps for hold_check and the VIL4e count: the hot posts only (VIL6), else gaps unchanged."""
    p = posts_of(tac, gaps)
    return p if p else gaps


def hot_units(tac, s, plan):
    """The units of {post name: [units]} the hold check counts: the hot posts' holders (VIL6), else all of them."""
    v = s.get("vil6") if VIL6_ON else None
    names = set(v["posts"]) if v and v.get("posts") else None
    return [u for k, us in plan.items() for u in us if names is None or k in names]


def hot_pairs(tac, s, pairs):
    """[(unit, post name)] of VIL4e's gap holders, the holders of quiet gaps dropped (VIL6), else all."""
    try:
        v = s.get("vil6") if VIL6_ON else None
        if not v or not v.get("posts"):
            return pairs
        names = set(v["posts"])
        return [(u, k) for u, k in pairs if k in names]
    except Exception:  # noqa: BLE001
        return pairs


def hot_entries(tac, s, ents):
    """VIL4e's street entries the hot gaps' ways end through (VIL6b); all entries when none is left."""
    try:
        v = s.get("vil6") if VIL6_ON else None
        if not v or not v.get("hot"):
            return ents
        got = [x for x in ents if set(x.get("gaps") or ()) & v["hot"]]
        return got or ents
    except Exception:  # noqa: BLE001
        return ents


# ---------------------------------------------------------------- the middle fall back line (VIL7, owner Q2)

def fell(tac, s, k, now):
    """Hook twai_village._holder_plan: every holder of post k is gone (dead or routed): a hot block fell (VIL4e city.7 rule)."""
    try:
        v = mem(s)
        if k in v["posts"]:
            v["fell"] = dict(v.get("fell") or {}, **{k: now})
    except Exception:  # noqa: BLE001
        pass


def line(tac, st, s, m, foes, why):
    """VIL7 (VIL7_LINE_ON, owner 17.12. Q2): one middle fall back line between the hot blocks and the square: the Z13z9 pick
    (Tactician.fallback_line, the trunk where his ways merge, SB2) read on the village through twai_vilcity.scope. Taken only
    when it lies at least VIL7_LINE_MIN_M nearer the plaza than the nearest hot post (else None: the square). The line is the
    only hot post of VIL6 from now on (a pseudo post covering every gap); the holders are dealt anew like LR1 does: a holder
    in melee stays where it fights (the rear guard), the others walk to the line. True when the line is set."""
    if not (VIL6_ON and VIL7_LINE_ON):
        return False
    v = mem(s)
    if v.get("line") or v.get("line_tried"):
        return False
    v["line_tried"] = True   # one try per battle: no line at the second fall back
    try:
        V = _V()
        VC = sys.modules.get("twai_vilcity") or __import__("twai_vilcity")
        with VC.scope(tac, True, st) as ok:
            if not ok:
                return False
            fi = [e for e in foes if not e.get("routing") and m.is_inside(*V._pos(e)) is True]
            if not fi:
                posts = [_post_of(m, v, k, s) for k in v["posts"]]
                fi = [e for e in foes if not e.get("routing") and any(p and V._d(V._pos(e), p["pt"]) <= 3 * V.VIL1_FIGHT_M
                                                                    for p in posts)]
            k = tac.fallback_line(fi) if fi else None
        if k is None:
            return False
        hot = [p for p in (_post_of(m, v, n, s) for n in v["posts"]) if p]
        dl = V._d(tuple(k["pt"]), m.plaza)
        if not hot or dl + VIL7_LINE_MIN_M > min(V._d(tuple(p["pt"]), m.plaza) for p in hot):
            return False
        edge = next((e for e in _STR().edges(m) if e["id"] == k["id"] and e.get("kind") == k.get("kind")), None) or {}
        out = _VW().axis_out(m, edge, tuple(k["pt"]), tuple(k["face"]))
        nm = "line " + _CP().ename(edge or k).split()[0]
        post = {"name": nm, "pt": tuple(k["pt"]), "width": k.get("width") or 30.0, "out": out, "nodes": [], "pseudo": True,
                "covers": [g["name"] for g in m.gaps], "edge": k["id"], "dist": dl, "line": True}
        v["pseudo"][nm] = post
        v["line"] = post
        v["hot"] = {g["name"] for g in m.gaps}
        v["posts"] = [nm]
        v["since"] = {nm: st.get("tick") or 0}
        v["quiet"] = {}
        tac.log(LBL + "fall back to ONE middle line (%s): %s at (%d, %d), %d m wide, %d m from the plaza, at least %d m nearer "
                "than the block at %s; holders in melee stay as the rear guard" % (
                    why, nm, round(post["pt"][0]), round(post["pt"][1]), round(post["width"]), round(dl), VIL7_LINE_MIN_M,
                    ", ".join(sorted(p["name"] for p in hot))))
        LK = sys.modules.get("twai_lrkinds") or __import__("twai_lrkinds")
        LK._redeal(tac, st, s, "village")
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, s, "line", e)
        v["line"] = None
        return False


# ---------------------------------------------------------------- re-check: quiet post turns hot, hot post is released

def _post_of(m, v, name, s=None):
    """The post dict of a name: a VIL8 post (s given: moved inside or widened), a street block (pseudo) or a model gap."""
    p8 = _V()._v8().posts(s).get(name) if s is not None else None
    return p8 or v["pseudo"].get(name) or next((g for g in m.gaps if g["name"] == name), None)


def _covers(v, name):
    p = v["pseudo"].get(name)
    return list(p.get("covers") or [name]) if p else [name]


def _at(tac, u, post, foes):
    """True when the holder u stands at its post (within VIL4E_AT_GAP_M of it, or fights there)."""
    V = _V()
    return V._d(V._pos(u), post["pt"]) <= _VS().VIL4E_AT_GAP_M or V.gap_fight(u, post, foes) is not None


def _closing(tac, by_foe, g, info, now):
    """VIL7: True when one of his movers that reach gap g first stands near it (VIL6_NEAR_M) or closes in on it (VIL4h
    _heading), False when every one of them has a position history and none does, None when a mover has no history yet (the
    first seconds: neither hot nor quiet). A zone mover (no unit yet) counts as closing."""
    V, vd = _V(), _VS()._vdf()
    known = True
    for uid in info[g["name"]]["firsts"]:
        e = by_foe.get(uid)
        if e is None or V._d(V._pos(e), g["pt"]) <= VIL6_NEAR_M:
            return True
        ph = (getattr(tac, "poshist", None) or {}).get(uid) or []
        if not any(now - x[0] >= vd.VIL4H_HEAD_S for x in ph):
            known = False
        elif vd._heading(tac, e, g["pt"], now):
            return True
    return False if known else None


def recheck(tac, st, s, m, hp, free, foes):
    """Every VIL4E_RECHECK_S (VIL7 repair of fault 1, release). 1. Release: a hot post that is quiet for VIL6_RELEASE_S (no
    first mover near or closing, his arrival over the earliest + VIL6_HOT_S + VIL6_QUIET_ARR_S, share under VIL6_SHARE -
    VIL6_SHARE_GAP, no holder in contact, hot for VIL6_SETTLE_S) keeps one holder as its watcher, the others go back to the
    reserve. 2. A quiet post turns hot by the analyse rule while he closes in on it and takes the nearest helper: a free
    holder or the watcher of a quiet post that stays quiet (never a hot post's holder, never a unit on its way or one that
    arrived less than VIL6_SETTLE_S ago). Edits hp in place."""
    if not VIL6_ON:
        return
    v = s.get("vil6")
    if not v or s.get("src") not in (None, _V().SRC) or s.get("vil4e_latch") or v.get("line"):   # VIL7: also with no hot post left
        return
    try:
        V = _V()
        v = mem(s)
        now = st.get("tick") or 0
        if v["next"] is not None and now < v["next"]:
            return
        v["next"] = now + _VS().VIL4E_RECHECK_S
        got = analyse(tac, st, s, m, m.gaps)
        if got is None:
            return
        info, _hot = got
        by_foe = {e["id"]: e for e in V._his(st)}
        by = {u["id"]: u for u in free}
        cm = V._contact() * 1.4
        t0 = min(x["t"] for x in info.values())
        names = [k for k in hp["ranked"] if k in hp["plan"]]
        for k in names:   # who stands at its post since when (the settle time)
            post = _post_of(m, v, k, s)
            for x in hp["plan"][k]:
                u = by.get(x)
                if u is None or post is None:
                    continue
                if _at(tac, u, post, foes):
                    if v["arrived"].get(x, (None,))[0] != k:
                        v["arrived"][x] = (k, now)
                else:
                    v["arrived"].pop(x, None)
        settled = lambda x, k: (v["arrived"].get(x) or (None, now))[0] == k and now - v["arrived"][x][1] >= VIL6_SETTLE_S

        gd = {g["name"]: g for g in m.gaps}

        def rule(k):   # the post's gaps: (hot by the rule while he closes in, quiet for the release)
            gs = [g for g in _covers(v, k) if g in info]
            hot = any((info[g]["t1"] <= t0 + VIL6_HOT_S or info[g]["share"] >= VIL6_SHARE) and _closing(
                tac, by_foe, gd[g], info, now) is True for g in gs)
            calm = all(info[g]["t1"] > t0 + VIL6_HOT_S + VIL6_QUIET_ARR_S and info[g]["share"] < VIL6_SHARE - VIL6_SHARE_GAP
                       and _closing(tac, by_foe, gd[g], info, now) is False for g in gs)
            return hot, calm
        # 1. release
        for k in [k for k in v["posts"] if k in hp["plan"]]:
            hot, calm = rule(k)
            ids = [x for x in hp["plan"][k] if x in by]
            fight = any(V._nearest(by[x], foes, within=cm) is not None for x in ids)
            if not calm or fight or now - v["since"].get(k, now) < VIL6_SETTLE_S:
                v["quiet"].pop(k, None)
                continue
            v["quiet"].setdefault(k, now)
            if now - v["quiet"][k] < VIL6_RELEASE_S:
                continue
            keep = max(ids, key=lambda x: (9 if V.holder_rank(tac, by[x]) is None else V.holder_rank(tac, by[x]),
                                           -V._power(tac, by[x]), x)) if ids else None
            back = [x for x in ids if x != keep]
            hp["plan"][k] = [x for x in hp["plan"][k] if x not in back]
            v["posts"].remove(k)
            v["hot"] -= set(_covers(v, k))
            v["quiet"].pop(k, None)
            v["since"].pop(k, None)
            tac.log(LBL + "the %s is quiet again for %d s: %s back to the reserve%s" % (
                k, VIL6_RELEASE_S, ", ".join(back) or "nobody", (", %s stays as its watcher" % keep) if keep else ""))
        # 2. a quiet post turns hot
        quiet = [k for k in names if k not in v["posts"]]
        turning = []
        for k in quiet:
            hot, _calm = rule(k)
            if hot:
                turning.append((min(info[g]["t1"] for g in _covers(v, k) if g in info), k))
        turning = [k for _t, k in sorted(turning)]
        planned = {x for ids in hp["plan"].values() for x in ids}
        for k in turning:
            post = _post_of(m, v, k, s)
            gs = [g for g in _covers(v, k) if g in info]
            a = min((info[g]["t"], info[g]["who"]) for g in gs)
            cands = []   # (cost, walk s, unit, donor post or None): the reserve first, then a quiet post's settled watcher
            for u in free:
                if u["id"] in planned or V.holder_rank(tac, u) is None or V._nearest(u, foes, within=cm) is not None:
                    continue
                d, t = _walk(tac, u, post)
                cands.append((t + (_FAR if d > VIL6_WALK_MAX_M else 0.0), t, u, None))
            for q in quiet:
                if q == k or q in turning:
                    continue
                dp = _post_of(m, v, q, s)
                for x in hp["plan"].get(q, ()):
                    u = by.get(x)
                    if u is None or dp is None or not settled(x, q) or V._nearest(u, foes, within=cm) is not None:
                        continue
                    d, t = _walk(tac, u, post)
                    cands.append((t + (_FAR if d > VIL6_WALK_MAX_M else 0.0), t, u, q))
            best = min(cands, key=lambda c: (c[0], c[2]["id"])) if cands else None
            v["hot"].update(_covers(v, k))
            v["posts"].append(k)
            v["since"][k] = now
            v["quiet"].pop(k, None)
            if best is None:
                tac.log(LBL + "the %s turns hot (%s reaches it in %d s), no holder to send" % (k, a[1], round(a[0])))
                continue
            _c, _t, u, donor = best
            if donor is not None:
                hp["plan"][donor] = [x for x in hp["plan"][donor] if x != u["id"]]
            hp["plan"][k].append(u["id"])
            planned.add(u["id"])
            tac.log(LBL + "the %s turns hot (%s reaches it in %d s, the holder needs %d s): %s goes there%s" % (
                k, a[1], round(a[0]), round(_t), u["id"], (" from the quiet " + donor) if donor else " (the reserve)"))
    except Exception as e:  # noqa: BLE001
        _err(tac, s, "recheck", e)
