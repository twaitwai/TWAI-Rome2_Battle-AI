"""twai_ownrear.py - PA3: a unit passes its own line on the rear side (away from the enemy), never in front of it.

Why (owner 01.12., battle 3, session 20261201_000321, general log lines 1071 to 2304): "at the start the spearmen
walked back and forth oddly in front of the phalanx line". The Sikeliotai A1.8 (spear foot, line 2) left its slot behind
the block at (335,-46) for the left end of the line and walked through and in front of the block to (237,-51), about
45 m ahead of the line (00:29:36 to 00:30:57, trace "PA1: goes round A1.6/A1.2 (own)"). PA1 (twai_patharound._route)
takes the shorter free side, or with LA1c (twai_linewait.pick) the side toward the own line centre on a near tie. It
had no rule "pass an own line on its rear side": the front side was a few metres shorter and won.

Rule. Hook in twai_patharound._route right after the side pick. Depth is measured along the direction from the first
blocker to the enemy centre (centroid of the visible, not routing enemy units within PA3_NEAR_M of the nearest one).
PA3 acts when every blocker of both side blocks is an own unit, the mover and its goal lie at most PA3_AHEAD_M deeper
than the first blocker (a walk along or behind the line, no attack or move out in front of it) and the two side points
differ by at least PA3_MIN_M in depth. Then the rear side (the shallower side point) wins when it is free and at most
PA3_LONG times as long as a free front side (owner brief: "unless that side is blocked or about 1.5 times longer"; a
closed rear side gives way to PA1's pick: a kept closed rear side against a long front once tried changed the seed 1
battle of test_twai_cmd6b). A side PA1 already keeps for this block is never turned round (hysteresis, no flips). A
hold of PA1 (None) stays. With no seen enemy nothing changes. Routing round enemy units is untouched (an enemy among the blockers: PA1 decides).
While PA3 holds the mover on the rear side against PA1's pick its status reads "PA3: round <unit> (own) behind the
line to <target>" (trace log "doing:"), else PA1's text stays.
Never raises. Switch PA3_ON.
"""
import math

PA3_ON = True        # owner 17.11.: new switches on
PA3_LONG = 1.5       # the rear side is taken while it is at most this many times as long as the free front side (owner brief)
PA3_MIN_M = 10.0     # the two side points must differ this much in depth toward the enemy, else both sides are level
PA3_AHEAD_M = 20.0   # mover and goal at most this much deeper (toward the enemy) than the first blocker (guessed)
PA3_NEAR_M = 150.0   # the enemy centre: visible enemies within this of the nearest one to the first blocker (guessed)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(ex):
    m = ex.__dict__.get("_pa3")
    if m is None:
        m = ex._pa3 = {}
    return m


def enemy_centre(st, p):
    """Centroid of the visible, not routing enemy units within PA3_NEAR_M of the one nearest to p, or None."""
    es = [(u["x"], u["z"]) for u in (st or {}).get("units") or () if u.get("side") not in (None, "A")
          and (u.get("men") or 0) > 0 and not u.get("routing") and u.get("visible") is not False
          and u.get("kind") != "ship"]
    if not es:
        return None
    d0 = min(_d(p, e) for e in es)
    near = [e for e in es if _d(p, e) <= d0 + PA3_NEAR_M]
    return sum(e[0] for e in near) / len(near), sum(e[1] for e in near) / len(near)


def rear_side(st, sides, b0, bl, here=None, goal=None):
    """The rear side (+1.0 / -1.0) of an all own block passed along or behind the line, or None (an enemy blocker, no
    enemy, sides level, mover or goal out in front of the blocker)."""
    own = {b["id"]: b["own"] for b in bl}
    ids = set(sides[1.0][2]) | set(sides[-1.0][2]) | {b0["id"]}
    if not all(own.get(i, False) for i in ids):
        return None
    c = enemy_centre(st, (b0["x"], b0["z"]))
    if c is None:
        return None
    L = _d(c, (b0["x"], b0["z"]))
    if L < 1.0:
        return None
    f = ((c[0] - b0["x"]) / L, (c[1] - b0["z"]) / L)
    depth = lambda p: (p[0] - b0["x"]) * f[0] + (p[1] - b0["z"]) * f[1]   # noqa: E731
    if any(p is not None and depth(p) > PA3_AHEAD_M for p in (here, goal)):
        return None
    dep = {sg: depth(sides[sg][0]) for sg in (1.0, -1.0)}
    if abs(dep[1.0] - dep[-1.0]) < PA3_MIN_M:
        return None
    return 1.0 if dep[1.0] < dep[-1.0] else -1.0


def rear(ex, st, uid, sides, b0, bl, pick, keep=None, here=None, goal=None):
    """PA1's pick, or the rear side of an all own block (see the module doc). Notes the side for status() when PA3 turned
    PA1's pick round, and keeps the note while the walk goes on on that side."""
    try:
        was = _mem(ex).pop(uid, None)
        if not PA3_ON or pick is None:
            return pick
        sg = rear_side(st, sides, b0, bl, here, goal)
        if sg is None or (keep is not None and keep != sg):
            return pick   # no all own block passed along the line, or PA1 keeps the front side for this block
        if not sides[sg][3] or (sides[-sg][3] and sides[sg][1] > PA3_LONG * sides[-sg][1]):
            return pick   # the rear side is closed, or a long detour against a free front side
        if pick != sg or was == sg:
            _mem(ex)[uid] = sg
        return sg
    except Exception:  # noqa
        return pick


def status(ex, uid, who, to):
    """The mover's status while PA3 holds it on the rear side against PA1's pick, else None (PA1's own text stays)."""
    if not PA3_ON or (ex.__dict__.get("_pa3") or {}).get(uid) is None:
        return None
    return "PA3: round %s behind the line to %s" % (who, to)
