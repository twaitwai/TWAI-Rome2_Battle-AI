"""twai_cavroute.py - package SN4 (cavalry street route by score), 2026-11-16. Session 20261116_000814 (siege attack,
00:22:16): equites A1.13 took the shortest street way to E1.11, E1.13, E1.14, met them in the front and never looked
again on its 662 m ride. Owner: cavalry never charges the front of spears or a phalanx; the best way is not always
the fastest, one street further into the rear is better.
- ways(): every approach to a place of the street net (one per street into an area, or either end of a street).
- score(): ride metres + a penalty for a flank or front arrival (front of spears or pikes: forbidden) + a penalty for a
  free enemy spear near the arrival point whose front faces it (forbidden within CR_SPEAR_NEAR_M).
- pick(): twai_streetcav.plan_route (SN3a, SN3b) takes the lowest score of the approaches that pass its hard filters.
- replan(): during a ride every CR_REPLAN_S the route is scored again; a clearly better way (hysteresis) or a forbidden
  arrival changes it, a forbidden arrival without an allowed way ends the ride (old orders).
- front_ways() / bad_way() / drop_now(): the same rules for the siege attack cavalry (twai_streets.Spread._cav_step).
Switch CR_ON (default off: the shortest way as before). No import of twai_tactics; twai_streetcav only inside functions
(it imports this module)."""
import math

import twai_dplroute as DPC   # DPL3c: trap streets closed for riders, barricades cost time (DPC.DPL3C_ON)
import twai_route as RT
import twai_streets as STR

CR_ON = True               # switch SN4: score street routes and replan during the ride (off: the shortest, as SN3a)
CR_REAR_DEG = 120.0        # arrival this many degrees or more off the target's front: rear (no penalty)
CR_FRONT_DEG = 60.0        # ... less than this: front; in between: flank
CR_FLANK_M = 80.0          # penalty in metres of ride for a flank arrival
CR_FRONT_M = 400.0         # penalty for a front arrival (a target with spears or pikes: forbidden)
CR_SPEAR_SEE_M = 100.0     # a free enemy spear (not pinned by own foot) this near to the arrival point ...
CR_SPEAR_FACE_DEG = 70.0   # ... with the arrival point within this angle of its front (no bearing: counts as facing)
CR_SPEAR_M = 300.0         # ... costs this much
CR_SPEAR_NEAR_M = 40.0     # ... and within this distance the arrival is forbidden
CR_REPLAN_S = 5            # during a ride the route is scored again this often (as twai_streetcav.SC_REPLAN_S)
CR_BETTER = 0.75           # hysteresis: a new route needs at most this share of the current score ...
CR_BETTER_M = 40.0         # ... and at least this many metres less (both), unless the current arrival is forbidden
CR_SAME_M = 10.0           # a new route arriving this near to the current arrival point is the same route
dist, pos = STR.dist, STR.pos


def _sc():
    import twai_streetcav as SC    # here, not at the top: twai_streetcav imports this module
    return SC


def off_front(u, p):
    """Degrees between the facing of u (bearing clockwise from +z, as twai_tactics.facing_vec) and the direction from u
    to p: 0 = straight in front, 180 = straight behind. None without a bearing or when p is on u."""
    b = u.get("bearing")
    v = (p[0] - u["x"], p[1] - u["z"])
    n = math.hypot(*v)
    if b is None or n < 1.0:
        return None
    r = math.radians(b)
    c = (math.sin(r) * v[0] + math.cos(r) * v[1]) / n
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def side(t, a):
    g = off_front(t, a)
    return "?" if g is None else ("rear" if g >= CR_REAR_DEG else ("flank" if g >= CR_FRONT_DEG else "front"))


def score(tac, st, t, a, L, own=None, foes=None):
    """(score, side, why forbidden or None) of an arrival at point a in front of target t after L metres of ride."""
    SC = _sc()
    own = tac.own(st) if own is None else own
    s, sd, why = L, side(t, a), None
    if sd == "flank":
        s += CR_FLANK_M
    elif sd == "front":
        s += CR_FRONT_M
        if STR.Spread.spear(tac, t) and not SC.is_foe_cav(tac, t):
            why = "front of spear %s" % t["id"]
    for f in (SC.live(tac, st) if foes is None else foes):
        if f["id"] == t["id"] or not SC.free_spear(tac, own, f):
            continue
        d, g = dist(pos(f), a), off_front(f, a)
        if d > CR_SPEAR_SEE_M or (g is not None and g > CR_SPEAR_FACE_DEG):
            continue
        s += CR_SPEAR_M
        if d <= CR_SPEAR_NEAR_M and why is None:
            why = "free spear %s faces the arrival (%.0f m)" % (f["id"], d)
    return s, sd, why


def ways(c, src, k, avoid, extra=None):
    """Every approach to the place k (twai_streets.locate key): [(cost, edges, last_node)] ending on another street into
    its area, or at either end of its street (moved here from twai_streetcav._ways)."""
    if k is None:
        return []
    avoid, extra = DPC.cav_net(c, avoid, extra)   # DPL3c: never a street with a trap (both ways), barricade break time
    out = []
    if k[0] == "n":
        N = k[1]
        if src.get(N) == 0.0:
            return []                     # the rider is in the same open area
        for E in STR.edges(c):
            if N not in (E["a"], E["b"]) or E["id"] in avoid or E["a"] == E["b"]:
                continue
            F = E["b"] if E["a"] == N else E["a"]
            r = STR.path(c, src, F, set(avoid) | {E["id"]}, extra)
            if r is not None:
                out.append((r[0] + E["len"], r[1] + [dict(E, frm=F, to=N)], False))
        return out
    E = next(x for x in STR.edges(c) if x["id"] == k[1])
    for n in (E["a"], E["b"]):
        r = STR.path(c, src, n, set(avoid) | {E["id"]}, extra)
        if r is not None:
            out.append((r[0], r[1], True))
    return out


def pick(tac, st, t, cands, why):
    """plan_route: cands are the approaches that pass the hard filters, shortest first. Switch off: the shortest. On:
    the lowest score of those not forbidden; the route keeps "score", "side" and "short" (side, score of the shortest)."""
    if not cands or not CR_ON:
        return (cands[0] if cands else None), why
    own, foes = tac.own(st), _sc().live(tac, st)
    for rt in cands:
        rt["score"], rt["side"], rt["bad"] = score(tac, st, t, rt["arrive"], rt["L"], own, foes)
    ok = [rt for rt in cands if rt["bad"] is None]
    if not ok:
        return None, cands[0]["bad"]
    best = min(ok, key=lambda rt: (len(rt.get("thru") or ()), rt["score"]))   # DPL6: a way through traps: the fewest trap items first
    if best is not cands[0]:
        best["short"] = (cands[0]["bad"] or cands[0]["side"], cands[0]["score"])
    return best, why


def note(tac, uid, t, rt, label="Street cav"):
    """Log line when the chosen route is not the shortest (once per new ride or directive)."""
    if rt and rt.get("short"):
        tac.log("%s: %s route %s (%s of %s, score %.0f) instead of the shortest (%s, %.0f)" % (
            label, uid, rt["names"], rt["side"], t["id"], rt["score"], rt["short"][0], rt["short"][1]))


def better(new, cur):
    """Hysteresis: a new route replaces the current one only when its score is clearly lower."""
    return new <= CR_BETTER * cur and cur - new >= CR_BETTER_M


def _busy(tac, st, u, t, w, foes):
    """No new look at the route: striking, at the target or in melee."""
    SC = _sc()
    return bool(w.get("strike")) or dist(pos(u), pos(t)) <= SC.SC_HIT_M or any(
        f["id"] != u["id"] and dist(pos(u), pos(f)) <= SC.SC_HIT_M * 1.4 for f in foes)


def _due(r, now):
    if r.get("rp") is None:
        r["rp"] = now
    if now - r["rp"] < CR_REPLAN_S:
        return False
    r["rp"] = now
    return True


def replan(tac, st, u, t, r, walker, label="Street cav"):
    """During a ride (record r with "knots"; walker: twai_route.Walker that walks them): every CR_REPLAN_S the rest of
    the route is scored again against a new plan_route. A new route only when it is clearly better (CR_BETTER and
    CR_BETTER_M) or when the current arrival is forbidden. Returns "new", "end" (forbidden, no allowed way) or None."""
    now, uid, K = st["tick"], u["id"], r.get("knots") or []
    if not CR_ON or not K:
        return None
    first = r.get("rp") is None
    if not _due(r, now):
        if first:
            r["side"] = side(t, K[-1])
        return None
    SC, w = _sc(), walker.rec.get(uid) or {}
    foes = SC.live(tac, st)
    if _busy(tac, st, u, t, w, foes):
        return None
    own, k = tac.own(st), min(w.get("k", r.get("k", 0)), len(K) - 1)
    L = dist(pos(u), K[k]) + sum(dist(K[i], K[i + 1]) for i in range(k, len(K) - 1)) + dist(K[-1], pos(t))
    cur, sd, bad = score(tac, st, t, K[-1], L, own, foes)
    bad = bad or (None if DPC.thru_ok(uid, now) else DPC.knots_trap(K, k, pos(u)))   # DPL3c: the rest of the ride passes a trap: forbidden (DPL6: not a ride planned through traps)
    old, r["side"] = r.get("side"), sd
    ps = SC.pinners(tac, own, t)
    rt, _why = SC.plan_route(tac, st, u, t, min(ps, key=lambda a: dist(pos(a), pos(t))) if ps else None)
    if rt is not None and dist(rt["arrive"], K[-1]) <= CR_SAME_M:
        rt = None
    if rt is None:
        if bad:
            tac.log("%s: %s ends the ride: %s, no allowed way to %s, old orders" % (label, uid, bad, t["id"]))
            return "end"
        return None
    if bad is None and not better(rt["score"], cur):
        return None
    why = bad or ("%s turned" % t["id"] if old not in (None, sd) else "a better way")
    tac.log("%s: %s changes route on the way: %s, arrival now %s via %s (score %.0f < %.0f)" % (
        label, uid, why, rt["side"], rt["names"], rt["score"], cur))
    walker.drop(uid)
    walker.start(uid, t["id"], rt["knots"], now)
    r["pre"] = r.get("pre", []) + list(K[:k])      # knots already ridden: the way home (twai_streetcav._end)
    r["knots"], r["k"], r["side"] = list(rt["knots"]), 0, rt["side"]
    return "new"


# ---------------------------------------------------------------- siege attack (twai_streets.Spread)
def _arrive(c, es, last, src):
    K = RT.knots(c, es, None, last_node=last) if es else []
    return K[-1] if K else tuple(c.nodes[next(iter(src))]["c"])


def front_ways(tac, st, fr, soft, src, avoid):
    """Spread._cav_step 1.: every allowed approach to the front fr (its soft targets soft): [(score, metres, edges,
    last_node)], each arrival scored against the soft enemy nearest to it; at most SN_MAX_EXTRA_M longer than the
    shortest. Empty: every approach is forbidden."""
    c = tac.city
    k = ("e", fr["edge"]["id"]) if fr["edge"] is not None else ("n", fr["node"])
    if k[0] == "n" and src.get(k[1]) == 0.0:
        return [(0.0, 0.0, [], False)]   # already in the same open area: as before
    ws = ways(c, src, k, avoid)
    if not ws:
        return []
    own, foes, lo, out = tac.own(st), _sc().live(tac, st), min(w[0] for w in ws), []
    for L, es, last in ws:
        if L - lo > STR.SN_MAX_EXTRA_M:
            continue
        a = _arrive(c, es, last, src)
        t = min(soft, key=lambda f: dist(pos(f), a))
        s, _sd, bad = score(tac, st, t, a, L + dist(a, pos(t)), own, foes)
        if bad is None:
            out.append((s, L, es, last))
    return out


def bad_way(tac, st, w, foes):
    """Spread._cav_step 2.: why the round way w (twai_streets.round_way) arrives forbidden, or None (or switch off)."""
    if not CR_ON or not w:
        return None
    a = _arrive(tac.city, w["es"], w["last"], w["src"])
    return score(tac, st, min(foes, key=lambda f: dist(pos(f), a)), a, 0.0)[2]


def drop_now(tac, st, u, r, walker, by):
    """Spread.keep: True when the arrival of a riding cavalry unit has become forbidden (its target turned its spears to
    it, a free spear moved in front); the way is dropped and _cav_step plans anew in the same tick."""
    if not CR_ON or not r.get("knots"):
        return False
    w = walker.rec.get(u["id"]) or {}
    t = by.get(w.get("eid"))
    if t is None or not _due(r, st["tick"]):
        return False
    foes = _sc().live(tac, st)
    if _busy(tac, st, u, t, w, foes):
        return False
    bad = score(tac, st, t, r["knots"][-1], 0.0, None, foes)[2]
    if bad:
        tac.log("Siege attack: street net: cavalry %s drops its way to %s: %s, plans anew" % (u["id"], t["id"], bad))
    return bool(bad)
