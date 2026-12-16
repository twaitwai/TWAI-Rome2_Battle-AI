"""twai_cspair.py - the pairing of the first rider charge: every own rider its OWN opponent, attacking roughly as one line
(CS1 fix 15.12. e, owner, game test session 20261215_221429; switch CS1_PAIR_ON in twai_cavsweep).

Owner, literal: "try at the first charge that every rider gets his OWN opponent, so that they do not cross much but attack
roughly as ONE LINE; crossing is allowed sometimes, but as parallel as possible" and "when all opponents are given out, a
(spare) rider rides AROUND."

What (pure analysis, the writes stay in twai_cavsweep):
- both sides are ordered along the axis perpendicular to the attack direction (own centroid towards his centroid) and paired
  left to right one to one. Order preserving, so no pair crosses another; the least total distance is found exactly (n and m
  are small): fewer own riders than his: the dynamic programme over "which of his riders"; more own than his: the spare riders
  are the OUTERMOST ones (every split of the spare count between the two ends is tried), so a spare never has to ride through
  the line;
- the matchup (twai_cavsweep._loses, the briefing table) may break the order only where it clearly matters: a rider whose
  pair "loses" swaps with its neighbour in the line when that removes the loss for him and creates none for the neighbour;
  at most ONE swap (one crossing) per assignment;
- spare riders (more own than his) get no pair of the line: they ride round to the rear of the nearest enemy rider
  (attack_from rear, the CS1 wrap way) and arrive with or after the line;
- latched: the assignment is made at the first charge and kept (`latch`); a pair ends only when the target died, routed or left
  the list, then that rider takes the nearest enemy rider no other own rider has (or the nearest one). Riders that join later
  take the nearest free enemy rider. The caller logs `text` as "CS1: pairs ...".
CS1_PAIR_M and similar values are chosen, not owner values. Never raises into the caller (the caller catches).
"""
import math

from twai_unitq import xz_float as _p
from twai_unitq import dist_pt as _d

PAIR_SWAP_MAX = 1       # owner: "crossing is allowed sometimes": at most this many swaps (crossings) against the order
PAIR_STALE_S = 4        # a latched assignment older than this without a call is dropped (a new charge pairs again)
PAIR_TAKEN_M = 300.0   # chosen: a spare rides this much farther for an enemy that has no opponent yet
PAIR_CROSS_M = 200.0   # chosen: ... and this much farther to not cross one ride of the line (two crossings cost more than a free enemy)


def _axis(own, his):
    """(unit attack direction, lateral unit) from the own centroid towards the centroid of his riders."""
    oc = (sum(float(u["x"]) for u in own) / len(own), sum(float(u["z"]) for u in own) / len(own))
    hc = (sum(float(e["x"]) for e in his) / len(his), sum(float(e["z"]) for e in his) / len(his))
    dx, dz = hc[0] - oc[0], hc[1] - oc[1]
    n = math.hypot(dx, dz)
    f = (dx / n, dz / n) if n > 1.0 else (0.0, 1.0)
    return f, (-f[1], f[0])


def _lat(p, lat):
    return p[0] * lat[0] + p[1] * lat[1]


def _fewer(own, his):
    """n <= m: order preserving matching of all own riders to a subset of his riders, least total distance (DP)."""
    n, k = len(own), len(his)
    inf = float("inf")
    cost = [[_d(_p(own[i]), _p(his[j])) for j in range(k)] for i in range(n)]
    best = [[inf] * (k + 1) for _ in range(n + 1)]
    for j in range(k + 1):
        best[0][j] = 0.0
    for i in range(1, n + 1):
        for j in range(i, k + 1):
            best[i][j] = min(best[i][j - 1] if j - 1 >= i else inf, best[i - 1][j - 1] + cost[i - 1][j - 1])
    out, i, j = [], n, k
    while i > 0:
        if j - 1 >= i and best[i][j] == best[i][j - 1]:
            j -= 1
            continue
        out.append((i - 1, j - 1))
        i, j = i - 1, j - 1
    return sorted(out), []


def _more(own, his):
    """n > m: every enemy rider one own rider; the spare riders are the outermost ones (a split of the spare count between
    the left and right end, least total distance)."""
    n, k = len(own), len(his)
    s = n - k
    best = None
    for left in range(s + 1):
        pairs = [(left + j, j) for j in range(k)]
        c = sum(_d(_p(own[i]), _p(his[j])) for i, j in pairs)
        if best is None or c < best[0] - 1e-9:
            best = (c, pairs, [i for i in range(n) if i < left or i >= left + k])
    return best[1], best[2]


def crossings(own, his, pairs):
    """Number of pair crossings: pairs (i, j) whose enemy order is inverted against the own order (lateral order lists)."""
    n = 0
    ps = sorted(pairs)
    for a in range(len(ps)):
        for b in range(a + 1, len(ps)):
            if ps[a][1] > ps[b][1]:
                n += 1
    return n


def assign(own, his, loses=None):
    """({own id: enemy id}, [spare own ids], crossings, swaps) for the own riders `own` (unit dicts) against the enemy riders
    `his`. loses(u, e) -> True when the pair clearly loses (the briefing table). Empty input: ({}, [], 0, 0)."""
    if not own or not his:
        return {}, [], 0, 0
    f, lat = _axis(own, his)
    o = sorted(own, key=lambda u: (_lat(_p(u), lat), u["id"]))
    h = sorted(his, key=lambda e: (_lat(_p(e), lat), e["id"]))
    pairs, spare = _fewer(o, h) if len(o) <= len(h) else _more(o, h)
    swaps = 0
    if loses is not None:
        for _ in range(PAIR_SWAP_MAX):
            done = False
            for a in range(len(pairs) - 1):
                (i1, j1), (i2, j2) = pairs[a], pairs[a + 1]
                bad1, bad2 = loses(o[i1], h[j1]), loses(o[i2], h[j2])
                if not (bad1 or bad2):
                    continue
                if not (loses(o[i1], h[j2]) or loses(o[i2], h[j1])) and (bad1 or bad2):
                    pairs[a], pairs[a + 1] = (i1, j2), (i2, j1)
                    swaps, done = swaps + 1, True
                    break
            if not done:
                break
    out = {o[i]["id"]: h[j]["id"] for i, j in pairs}
    cr = crossings(o, h, [(i, j) for i, j in pairs])
    return out, [o[i]["id"] for i in spare], cr, swaps


def _cross(a, b, c, d):
    """True when the way a-b crosses the way c-d (a shared end is no crossing)."""
    def s(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return s(a, b, c) * s(a, b, d) < 0 and s(c, d, a) * s(c, d, b) < 0


def _pick(u, his, a, spare, own=()):
    """The enemy rider for u: the one with the fewest own riders on it (a spare counts double), then one whose ride crosses the
    fewest rides of the others, then the nearest. So a spare takes an enemy without a spare while there is one (also his riders
    that come on a little later), never a pile on the first arrival."""
    load = {}
    for k, e in a.items():
        load[e] = load.get(e, 0) + (2 if k in spare else 1)
    return min(his, key=lambda e: (load.get(e["id"], 0), _crossed(u, e, his, a, own), _d(_p(u), _p(e)), e["id"]))["id"]


def _crossed(u, e, his, a, own):
    """How many rides of the other riders the ride of u at e crosses."""
    hp, op = {x["id"]: _p(x) for x in his}, {o["id"]: _p(o) for o in own}
    return sum(1 for k, x in a.items() if k != u["id"] and x != e["id"] and k in op and x in hp
               and _cross(_p(u), _p(e), op[k], hp[x]))


def _spares(us, his, a, own):
    """{spare id: enemy id} for the first charge: at most one spare per enemy, in the lateral order (exact, like the pairs), the
    cheapest by ride length plus PAIR_TAKEN_M for an enemy that has its partner already plus PAIR_CROSS_M for every ride of the
    line it crosses. So his riders that come on a little later get their own opponent first, from the near end of the line, and
    the spare of the far end rides round its own end. Riders beyond the number of enemies stay out (the caller picks)."""
    if not us or not his:
        return {}
    _f, lat = _axis(own, his)
    o = sorted(us, key=lambda u: (_lat(_p(u), lat), u["id"]))[:len(his)]
    h = sorted(his, key=lambda e: (_lat(_p(e), lat), e["id"]))
    taken = set(a.values())
    best = {(0, j): (0.0, ()) for j in range(len(h) + 1)}
    for i in range(1, len(o) + 1):
        for j in range(i, len(h) + 1):
            e = h[j - 1]
            c, w = best[(i - 1, j - 1)]
            c += _d(_p(o[i - 1]), _p(e)) + (PAIR_TAKEN_M if e["id"] in taken else 0.0)
            c += PAIR_CROSS_M * _crossed(o[i - 1], e, his, a, own)
            got = (c, w + (e["id"],))
            best[(i, j)] = min(got, best[(i, j - 1)]) if (i, j - 1) in best and j - 1 >= i else got
    return {u["id"]: e for u, e in zip(o, best[(len(o), len(h))][1])}


def latch(m, now, own, his, loses=None, first=None, alive=None):
    """The latched assignment {own id: enemy id} and the set of spare ids for this tick, kept in m["pair"]. Made at the first
    call (the first charge) from `first` (his riders in reach, default `his`); spare riders take the enemy riders of `his` (all
    that live) one each while there are some without a spare. Kept while the target lives and while its rider lives (`alive`:
    ids of all own units: a rider in its own contact keeps its entry and its enemy stays taken); a pair whose target died or left
    `his` and a rider without a pair take the enemy rider with the fewest own riders on it. Returns (assign, spare, fresh, info)
    with fresh True on the tick the assignment was made."""
    ids_h = {e["id"]: e for e in his}
    st = m.get("pair")
    if not isinstance(st, dict) or now - st.get("t", now) > PAIR_STALE_S or now < st.get("t0", now) or not st["a"]:
        a, spare, cr, sw = assign(own, first or his, loses)
        sp = set(spare)
        a.update(_spares([x for x in own if x["id"] in sp], his, a, own))
        for u in sorted((x for x in own if x["id"] in sp and x["id"] not in a), key=lambda x: x["id"]):
            a[u["id"]] = _pick(u, his, a, sp, own)
        st = m["pair"] = {"a": a, "spare": sp, "t0": now, "t": now}
        return dict(a), set(sp), True, (cr, sw)
    st["t"] = now
    a, spare = st["a"], st["spare"]
    keep = {u["id"] for u in own} | set(alive or ())
    for uid in [k for k in a if k not in keep]:
        del a[uid]
        spare.discard(uid)
    for u in own:
        uid = u["id"]
        if uid in a and a[uid] in ids_h:
            continue
        a.pop(uid, None)
        a[uid] = _pick(u, his, a, spare, own)
    return dict(a), set(spare), False, None


def text(a, spare, info):
    """The log line of a fresh assignment."""
    return "pairs %s%s (%d crossing%s%s)" % (
        ", ".join("%s-%s" % (u, e) for u, e in sorted(a.items()) if u not in spare),
        ("; spare %s rides round" % ", ".join(sorted(spare))) if spare else "",
        info[0], "" if info[0] == 1 else "s", (", %d swap by matchup" % info[1]) if info[1] else "")
