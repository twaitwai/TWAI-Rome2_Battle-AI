"""twai_streetexit.py - SX1 (rebuild package 22, owner answer A9 of 04.12.2026): rider and general exits in the streets
of a siege (RX1, CX1, GE1 in the city). Switch SX1_ON.

Why: the field exits (CX1 losing exit, RX1 way out, ARB7c exit point, F5T1 rider table, GE1 escape) are field only.
In a siege a losing rider in the city kept its attack, and the general's escape leg (Tactician.general_escape,
Tactician.escape_point) ran a straight line, into the houses when the street turned.
Rules (siege attack and defence, own units inside the city on the ground; never ships):
1. Whether a rider leaves (CX1 and F5T1, no copy of their numbers): an own rider (non-general, json role shock, melee
   or missile cavalry as SN3a) in contact (twai_noretreat.touching) that loses (twai_cavexit.losing). F5T1 row A4b:
   against an enemy rider in contact as fast or faster (speed_run) it stays unless own free spears on our side are
   within CX1_CHARGE_M (twai_ridertable.spears_near) and no help wins together; then it leaves toward them. With help
   there or coming that wins together (twai_cavexit.helped, not while wavering) it stays. A rider with a Claude
   directive, withdrawn or on a sortie keeps its order (as SN3a).
2. Where (RX1 in streets): the way out follows the street it came by: back along its own trail of street knots (the
   knots it passed in the city, SX1_TRAIL_N). The first knot that is not free ends the way. A knot is free when it is
   walkable on the city grid, inside the city and no live enemy edge is within RX1_FOE_CLEAR_M of its centre; each leg
   keeps the ARB7c rules (twai_exitpoint.way_bad: no unit body, no pike or spear front, no own fighter passed). No free
   first knot: the shortest street way (twai_streets.path) over streets with no enemy on them toward the A4b spears,
   else the nearest own foot unit not in melee, else the square (defence) or the nearest gate (attack). None either:
   the least bad neighbour knot (farthest from the enemies in contact). Exit points are only knot centres, so never
   inside a house block. The way is cut once it is RX1_OUT_M long. One knot per order (as SN3a), run.
3. The exit holds the rider at its last knot until CX1_MAX_S after the start (else the siege reaction sends it back at
   once); losing again at the end of the way: a new way from there.
4. SN3a riders (twai_streetcav record riding, fighting or pulling out): a losing one takes SN3a's own home ride (its
   route knots reversed, SN3a _end with home); SN3a is unchanged otherwise.
5. The general (GE1 in streets): defence: the "General escapes" group of Tactician.general_escape keeps its name, its
   point becomes the next knot of a street way toward GE1's point behind the nearest own foot unit (twai_genescape
   _foot and _point), else the square. Attack: the general inside the city in contact (GENERAL_ESC_CONTACT_M) with no
   directive gets the same street escape (the siege attack had none).
Hooks: Tactician.siege_finish after the SN3a SC.groups call, Tactician.siege_attack_finish after SiegeAttack.step.
State tac._sx1. Log "SX1:" once per unit and episode. Never raises (one "SX1 error" line, today's orders).
"""
import math
import sys

SX1_ON = True             # owner 04.12.2026 (A9: rider and general exits in streets are allowed in sieges)
SX1_TRAIL_N = 8           # chosen: street knots remembered per rider (the street it came by)


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _T(tac):   # the tactician's module (tests load it under other names, not always in sys.modules)
    import importlib
    return sys.modules.get(type(tac).__module__) or importlib.import_module("twai_tactics")


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac, now):
    m = tac.__dict__.get("_sx1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle: fresh memory
        m = tac.__dict__["_sx1"] = {"tick": None, "trail": {}, "ep": {}, "gen": {}, "said": set(), "err": False}
    m["tick"] = now
    return m


def _err(tac, e):
    m = tac.__dict__.get("_sx1") or {}
    if not m.get("err"):
        m["err"] = True
        try:
            tac.log("SX1 error: %s: %s (today's siege orders)" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _say(tac, m, key, text):
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)


def _move(uid, p, name=None):
    return {"name": name or "SX1 %s" % uid, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": True, "free_form": True}


def _in_city(tac, u):
    return tac.city.is_inside(u["x"], u["z"]) is True and tac.elevated(u) is not True


def _free(tac, st, u):
    """No Claude directive running, not withdrawn, not on a sortie (SN3a's rider_ok rule)."""
    if u["id"] in (getattr(tac, "withdrawn", None) or ()) or u["id"] in (getattr(tac, "sally", None) or ()):
        return False
    dv = (getattr(tac, "directives", None) or {}).get(u["id"])
    return not (dv and len(dv) > 1 and dv[1] is not None and dv[1] >= st["tick"])


def _alive(u):
    return (u.get("men") or 0) > 0 and not u.get("routing")


def is_rider(tac, u):
    SC = _m("twai_streetcav")
    return not tac.is_general(u) and tac.eff_role(u) in SC.RIDER_ROLES


# ---------------------------------------------------------------- hook
def groups(tac, st, foes, groups, used):
    """Siege hook: losing street riders and the general leave along street knots. Returns the groups."""
    if not SX1_ON or st is None:
        return groups
    try:
        return _run(tac, st, foes, groups, used)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return groups


def _run(tac, st, foes, groups, used):
    c = getattr(tac, "city", None)
    if c is None or not getattr(c, "nodes", None):
        return groups
    now = st["tick"]
    m = _mem(tac, now)
    own = tac.own(st)
    live = [e for e in foes if _alive(e)]
    riders = [u for u in own if _alive(u) and is_rider(tac, u)]
    _trail(tac, c, m, riders)
    mine = {}
    for u in riders:
        g = _rider(tac, st, c, m, u, live, own, now)
        if g is not None:
            mine[u["id"]] = g
    for u in own:
        if tac.is_general(u) and _alive(u):
            g = _general(tac, st, c, m, u, groups, live, own, now)
            if g is not None:
                mine[u["id"]] = g
    ids = {u["id"] for u in riders}
    for uid in [k for k in m["ep"] if k not in ids]:
        m["ep"].pop(uid)
    if not mine:
        return groups
    out = [dict(g, units=[x for x in g["units"] if x not in mine]) for g in groups]
    out = [g for g in out if g["units"]] + list(mine.values())
    used |= set(mine)
    return out


def _trail(tac, c, m, riders):
    """The street knots each rider passed in the city (the street it came by), newest last."""
    seen = set()
    for u in riders:
        uid = u["id"]
        seen.add(uid)
        if not _in_city(tac, u):
            m["trail"].pop(uid, None)
            continue
        n = c.node_at(u["x"], u["z"])
        if n is None:
            continue
        t = m["trail"].setdefault(uid, [])
        if not t or t[-1] != n:
            t.append(n)
            del t[:-SX1_TRAIL_N]
    for uid in [k for k in m["trail"] if k not in seen]:
        m["trail"].pop(uid)


# ---------------------------------------------------------------- 1. whether a rider leaves
def stay_rule(tac, st, u, near, foes, own, now):
    """("stay", why, None) or ("out", why, own spear unit or None): F5T1 row A4b and CX1's help rule (siege)."""
    NR, CX, RT, T = _m("twai_noretreat"), _m("twai_cavexit"), _m("twai_ridertable"), _T(tac)
    su = NR.speed(tac, u) or 0.0
    riders = []
    for e in near:
        se = NR.speed(tac, e)
        if T.is_cav(CX._role(tac, e)) and se is not None and se >= su:
            riders.append((se, e))
    lv = _m("twai_spearsongen")._level(tac, u["id"]) or 0
    wav = lv >= getattr(_m("twai_spearring"), "SR1_WAVER_LEVEL", 4)
    if riders:
        se, e = max(riders, key=lambda r: r[0])
        how = "%s is %s (%.1f vs %.1f m/s)" % (e["id"], "faster" if se > su else "as fast", se, su)
        sp = RT.spears_near(tac, st, u, foes, e)
        if sp is None:
            return "stay", "%s, no own spears within %.0f m" % (how, float(CX.CX1_CHARGE_M)), None
        hp = None if wav else CX.helped(tac, st, u, near, foes, own, now)
        if hp is not None:
            return "stay", "%s, help %s, together ratio %.1f" % (how, "+".join(hp[1]), hp[0]), None
        return "out", "own spears %s %.0f m away" % (sp[1]["id"], sp[0]), sp[1]
    hp = None if wav else CX.helped(tac, st, u, near, foes, own, now)
    if hp is not None:
        return "stay", "help %s, together ratio %.1f" % ("+".join(hp[1]), hp[0]), None
    return "out", "losing", None


def _sn3a(tac, uid):
    rec = ((tac.__dict__.get("_streetcav") or {}).get("rec") or {}).get(uid)
    return rec


# ---------------------------------------------------------------- 2. and 3. the rider's way
def _rider(tac, st, c, m, u, foes, own, now):
    NR, CX = _m("twai_noretreat"), _m("twai_cavexit")
    uid = u["id"]
    ep = m["ep"].get(uid)
    if not _in_city(tac, u) or not _free(tac, st, u):
        m["ep"].pop(uid, None)
        return None
    near = NR.touching(u, foes)
    if ep is not None:
        if now - ep["t0"] > CX.CX1_MAX_S:
            m["ep"].pop(uid)
            _say(tac, m, (uid, "over", ep["t0"]), "SX1: %s street exit over after %d s, old orders" % (
                uid, CX.CX1_MAX_S))
            return None
        K = ep["way"]
        while ep["k"] < len(K) - 1 and _d(_p(u), K[ep["k"]]) <= CX.CX1_REACHED_M:
            ep["k"] += 1
        at_end = ep["k"] >= len(K) - 1 and _d(_p(u), K[-1]) <= CX.CX1_REACHED_M
        if (at_end and near and CX.losing(tac, u, near, now)) or not knot_free(c, K[ep["k"]], foes):
            way, src = _way(tac, st, c, m, u, near, foes, own, None)
            if way:
                ep.update(way=way, k=0, src=src)
                _say(tac, m, (uid, "again", now), "SX1: %s new street way from (%.0f, %.0f): %s" % (
                    uid, u["x"], u["z"], _names(c, way)))
        tac.notes[uid] = "SX1: leaves along the streets to (%.0f, %.0f)" % tuple(ep["way"][ep["k"]])
        return _move(uid, ep["way"][ep["k"]])
    rec = _sn3a(tac, uid)
    if not near or (rec is not None and rec.get("ph") == "home"):
        return None
    if not CX.losing(tac, u, near, now):
        return None
    ids = ", ".join(e["id"] for e in near)
    rule = stay_rule(tac, st, u, near, foes, own, now)
    if rule[0] == "stay":
        _say(tac, m, (uid, "stay", now // 30), "SX1: %s loses against %s but stays: %s" % (uid, ids, rule[1]))
        return None
    if rec is not None:   # SN3a rider: its own home ride, the route knots reversed
        SC = _m("twai_streetcav")
        sm = SC._mem(tac)
        SC._end(tac, sm, uid, now, "loses against %s (SX1): rides back by street the way it came" % ids, home=True)
        r2 = sm["rec"].get(uid)
        _say(tac, m, (uid, "sn3a", now), "SX1: %s (street cav) loses against %s: SN3a home ride back the street "
                                         "it came by" % (uid, ids))
        return SC._rider(tac, st, sm, u, r2, own, SC.live(tac, st)) if r2 is not None else None
    way, src = _way(tac, st, c, m, u, near, foes, own, rule[2])
    if not way:
        _say(tac, m, (uid, "noway", now // 30), "SX1: %s loses against %s: no street knot to leave by, old orders" % (
            uid, ids))
        return None
    m["ep"][uid] = {"way": way, "k": 0, "t0": now, "src": src}
    _say(tac, m, (uid, "out", now), "SX1: %s loses against %s (%s): out along %s via %s" % (
        uid, ids, rule[1], {"trail": "the street it came by", "street": "a free street",
                            "least": "the least bad street"}[src], _names(c, way)))
    tac.notes[uid] = "SX1: leaves along the streets to (%.0f, %.0f)" % tuple(way[0])
    return _move(uid, way[0])


def _names(c, way):
    return ", ".join("n%s (%.0f, %.0f)" % (c.node_at(p[0], p[1]), p[0], p[1]) for p in way)


def knot_free(c, p, foes):
    """A knot centre the exit may use: walkable (no house block), inside the city, no live enemy edge near it."""
    SG, RX = _m("twai_siege"), _m("twai_riderexit")
    if not SG.walkable(c, p) or c.is_inside(p[0], p[1]) is not True:
        return False
    return not any(_d(p, _p(e)) - RX._half(e) < RX.RX1_FOE_CLEAR_M for e in foes)


def _centre(c, n):
    q = c.nodes[n]["c"]
    return (float(q[0]), float(q[1]))


def _along(c, ctx, here, nodes, foes):
    """Points of the knots in order while each is free and each leg keeps the ARB7c rules; cut at RX1_OUT_M."""
    EP, RX = _m("twai_exitpoint"), _m("twai_riderexit")
    pts, prev, L = [], here, 0.0
    for n in nodes:
        if n not in c.nodes:
            break
        p = _centre(c, n)
        if not knot_free(c, p, foes) or EP.way_bad(ctx, prev, p) is not None:
            break
        pts.append(p)
        L += _d(prev, p)
        prev = p
        if L >= RX.RX1_OUT_M:
            break
    return pts


def _src(c, here):
    """Start knots {node: metres}: the knot the unit stands in, else both ends of its street, else the nearest knot."""
    STR = _m("twai_streets")
    n = c.node_at(here[0], here[1])
    if n is not None:
        return {n: 0.0}, n
    k = STR.locate(c, here)
    if k and k[0] == "e":
        e = next((x for x in STR.edges(c) if x["id"] == k[1]), None)
        if e is not None:
            return {e["a"]: _d(here, _centre(c, e["a"])), e["b"]: _d(here, _centre(c, e["b"]))}, None
    if k and k[0] == "n":
        return {k[1]: _d(here, _centre(c, k[1]))}, None
    return {}, None


def street_way(c, ctx, here, goal, foes):
    """Points of the shortest street way toward goal over streets with no live enemy on them (RX1: where no enemy
    is), each knot free and each leg by the ARB7c rules; cut at RX1_OUT_M. [] when there is none."""
    STR, RX = _m("twai_streets"), _m("twai_riderexit")
    src, cur = _src(c, here)
    dst = c.node_at(goal[0], goal[1], near_m=STR.SN_NODE_NEAR_M) if goal is not None else None
    if not src or dst is None:
        return []
    avoid = {e["id"] for e in STR.edges(c) for f in foes
             if STR.edge_dist(e, _p(f)) <= (e.get("width") or 30.0) / 2.0 + RX.RX1_FOE_CLEAR_M}
    if dst in src:
        nodes = [] if dst == cur else [dst]
    else:
        r = STR.path(c, src, dst, avoid=avoid)
        if r is None:
            return []
        es = r[1]
        nodes = ([] if es[0]["frm"] == cur else [es[0]["frm"]]) + [e["to"] for e in es]
    return _along(c, ctx, here, nodes, foes)


def _least(c, ctx, here, near, foes):
    """The least bad knot next to the unit (never a stand still): walkable, inside, a clean leg first, then the
    farthest from the enemies in contact."""
    STR, SG, EP = _m("twai_streets"), _m("twai_siege"), _m("twai_exitpoint")
    src, cur = _src(c, here)
    cand = set(k for k in src if k != cur)
    for e in STR.edges(c):
        for a, b in ((e["a"], e["b"]), (e["b"], e["a"])):
            if a in src:
                cand.add(b)
    best = None
    for n in cand:
        if n not in c.nodes:
            continue
        p = _centre(c, n)
        if not SG.walkable(c, p) or c.is_inside(p[0], p[1]) is not True:
            continue
        key = (EP.way_bad(ctx, here, p) is None, min([_d(p, _p(e)) for e in near] or [0.0]))
        if best is None or key > best[0]:
            best = (key, p)
    return [best[1]] if best else []


def _goal(tac, st, c, u, foes, spear):
    """Where a street way goes when the street it came by is not free: the A4b spears, the nearest own foot unit not
    in melee, the square (defence) or the nearest gate (attack)."""
    NR = _m("twai_noretreat")
    if spear is not None:
        return _p(spear)
    T = _T(tac)
    best = None
    for a in tac.own(st):
        if a["id"] == u["id"] or not _alive(a) or T.is_cav(tac.eff_role(a)) or tac.is_general(a):
            continue
        if tac.eff_role(a) in ("artillery", "elephant", "chariot") or NR.touching(a, foes):
            continue
        if c.is_inside(a["x"], a["z"]) is not True:
            continue
        dd = _d(_p(u), _p(a))
        if best is None or dd < best[0]:
            best = (dd, _p(a))
    if best is not None:
        return best[1]
    if tac.siege_att() and c.gates:
        return tuple(min(c.gates, key=lambda g: _d(_p(u), g["pos"]))["pos"])
    return tuple(c.plaza)


def _way(tac, st, c, m, u, near, foes, own, spear):
    """(points, source): the street it came by, else a free street way, else the least bad knot."""
    EP = _m("twai_exitpoint")
    here = _p(u)
    ctx = EP._ctx(tac, st, u)
    if spear is None:
        back = list(reversed(m["trail"].get(u["id"]) or []))
        n = c.node_at(here[0], here[1])
        if back and back[0] == n:
            back = back[1:]
        way = _along(c, ctx, here, back, foes)
        if way:
            return way, "trail"
    way = street_way(c, ctx, here, _goal(tac, st, c, u, foes, spear), foes)
    if way:
        return way, "street"
    return _least(c, ctx, here, near, foes), "least"


# ---------------------------------------------------------------- 5. the general
def _general(tac, st, c, m, g, groups, foes, own, now):
    uid = g["id"]
    T = _T(tac)
    esc = next((x for x in groups if x.get("name") == "General escapes" and uid in (x.get("units") or ())), None)
    on = [e for e in foes if _d(_p(g), _p(e)) < T.GENERAL_ESC_CONTACT_M]
    if esc is None and not (tac.siege_att() and on and _free(tac, st, g)):
        m["gen"].pop(uid, None)
        return None
    if not _in_city(tac, g):
        m["gen"].pop(uid, None)
        return None
    CX, EP, GE = _m("twai_cavexit"), _m("twai_exitpoint"), _m("twai_genescape")
    ep = m["gen"].get(uid)
    if ep is not None:
        K = ep["way"]
        while ep["k"] < len(K) - 1 and _d(_p(g), K[ep["k"]]) <= CX.CX1_REACHED_M:
            ep["k"] += 1
        done = ep["k"] >= len(K) - 1 and _d(_p(g), K[-1]) <= CX.CX1_REACHED_M
        if done or not knot_free(c, K[ep["k"]], foes):
            ep = None
    if ep is None:
        ch = min(on or foes, key=lambda e: _d(_p(g), _p(e))) if (on or foes) else None
        goal = None
        if ch is not None:
            cand = GE._foot(tac, st, g, ch)
            if cand:
                a = min(cand, key=lambda x: x[1])[0]
                goal = GE._point(tac, a, ch, g)
        goal = goal or (tuple(c.plaza) if not tac.siege_att() else _goal(tac, st, c, g, foes, None))
        ctx = EP._ctx(tac, st, g)
        way = street_way(c, ctx, _p(g), goal, foes) or _least(c, ctx, _p(g), on, foes)
        if not way:
            return None
        ep = m["gen"][uid] = {"way": way, "k": 0, "t0": now}
        _say(tac, m, (uid, "gen", now), "SX1: general %s escapes along the streets via %s toward (%.0f, %.0f)%s" % (
            uid, _names(c, way), goal[0], goal[1], "" if esc is not None else " (siege attack, in melee in the city)"))
    p = ep["way"][ep["k"]]
    tac.notes[uid] = "SX1: the general escapes along the streets to (%.0f, %.0f)" % tuple(p)
    out = dict(esc) if esc is not None else _move(uid, p, "General escapes")
    out.update(units=[uid], to=[p[0], p[1]], positions=[{"unit": uid, "x": p[0], "z": p[1]}], run=True)
    return out
