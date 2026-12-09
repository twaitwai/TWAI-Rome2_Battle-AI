"""twai_riderexit.py - RX1 (owner 01.12.2026): the exit of a rider after a hammer (a flank or rear charge), the general
included. Out the way it came in. When an enemy now stands on that way: another direction where no enemy is, never
through the own unit that fights the hammered enemy (nor other own units fighting there), never across an enemy pike or
spear front. When no way is free: the least bad one (largest enemy distance), never a stand still.

What existed and stays (owner: never build twice):
- CYC1 (twai_strikecycle): the approach record (mark) and the reverse-in point (out_point, CYC1_OUT_M 80 m).
- F5 (twai_cavcycle._cav): the CYC1 point, else away_point (away from the enemy, bent toward the own foot), then CX1.
- CX1 (twai_cavexit.exit_to): keeps a caller point with a clear straight way (first_block), else samples 24 ways.
- GEN3 (twai_genrear._end): the CYC1 point, else back to his place.
- PIKE1 (twai_pikefront.crossed): the front test of pike walls and free spears.
RX1 is the scoring layer on top of these. Candidates: the CYC1 reverse-in point first, then bearings every
RX1_STEP_DEG around the rider at the same length. A candidate is out when
  a. the way passes through the body of the enemy it leaves (CX.first_block), or
  b. another live enemy comes within RX1_FOE_CLEAR_M (edge) of the point or of the way ahead, or
  c. the way comes within RX1_OWN_CLEAR_M (edge) of an own unit in melee, or
  d. the way crosses an enemy pike or free spear front (PIKE1 crossed).
Among the free ones the way in first, else the one closest in angle to the way in (or to the own army or the goal).
No free one: the least bad (no front or body crossed first, then the largest enemy distance to the middle and the end).
Hooks (each behind RX1_ON, the old point when off or on an error):
1. twai_cavcycle._cav (F5 time or break pull out after a CYC1 flank or rear charge): f5_exit before away_point; the
   point goes on to CX.exit_to as the caller point (CX1 keeps a clear one).
2. twai_genrear._end (GEN3 back phase): gen3_exit after the CYC1 out point.
3. twai_pikefront.pa1 (executor side, no tac): hold_exit where a rider on a move (no target) or the general would hold.
4. Tactician.general_escape after G4.pull_point: gen_escape keeps the point when it is free and brings him no farther
   from his own troops (the nearest own unit not in melee), else the free RX1 point nearest to them. Cause of the west
   runs of 22:18:08 and 22:18:20 (session 20261201_220837): behind the enemy line escape_point weighs "away from the
   enemy" above "toward the own troops", and GEN4 F6 then pulls "along the facing" of the spear unit in contact, which
   faces him, so away from his army.
Memory: tac.__dict__["_rx1"] (log throttle), ex.__dict__["_rx1x"] (kept hold exit points of the executor).
"""
import math
import sys

RX1_ON = True             # owner 01.12.2026 (new switches on); False = F5, GEN3, PIKE1 and general_escape as before
RX1_OUT_M = 80.0          # as CYC1_OUT_M and F5_OUT_M (owner): the exit point lies this far away
RX1_STEP_DEG = 30.0       # brief: candidate bearings every 30 deg
RX1_FOE_CLEAR_M = 25.0    # guessed, owner to tune: no enemy edge this close to the exit point or the way ahead
RX1_OWN_CLEAR_M = 15.0    # guessed, owner to tune: the way passes no own unit in melee closer than this (edge)
RX1_CLOSE_M = 5.0         # guessed, owner to tune: the enemy he leaves blocks only a way closing in on it this much
RX1_ESC_SLACK_M = 10.0    # guessed, owner to tune: an escape point this much farther from his own troops is no run away
RX1_EDGE = 0.5            # as CX1.sample: a point the map edge cuts below this share of the length is no candidate
RX1_HOLD_S = 10           # guessed: a PA1 hold exit point is kept this long (or until reached or no longer free)
RX1_REACHED_M = 15.0      # as CYC1_REACHED_M: a kept hold exit point is reached this close
RX1_SAY_S = 10            # the same log kind for the same unit at most this often
INF = float("inf")
CYC1_WHY = "another enemy near the way in (CYC1)"


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _norm(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-6 else None


def _off(a, b):
    """Angle in degrees between the unit vectors a and b."""
    return math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))))


def _alive(u):
    return (u.get("men") or 0) > 0 and not u.get("routing") and u.get("kind") != "ship"


def _half(u):
    return _m("twai_cavexit")._half(u)


def _say(tac, uid, kind, now, text):
    try:
        m = tac.__dict__.setdefault("_rx1", {})
        k = (uid, kind)
        if k in m and 0 <= now - m[k] < RX1_SAY_S:
            return
        m[k] = now
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- the rules

def _near_way(p, q, o, pad, close=False):
    """o (edge) within pad of the point q or of the way p -> q ahead of p (CX.first_block with another pad). close (the
    enemy he leaves, he stands in its edge): a way that comes at most RX1_CLOSE_M closer to it (along its side) is free."""
    r = _half(o) + pad
    if _d(q, _p(o)) < r:
        return True
    L = _d(p, q)
    if L < 1e-6:
        return False
    dx, dz = (q[0] - p[0]) / L, (q[1] - p[1]) / L
    vx, vz = o["x"] - p[0], o["z"] - p[1]
    t = vx * dx + vz * dz
    lat = abs(vx * dz - vz * dx)
    return 0.0 < t <= L and lat < r and (not close or math.hypot(vx, vz) - lat > RX1_CLOSE_M)


def fighters(own, foes, uid):
    """Own units (not uid) in melee: an enemy within contact (twai_noretreat.touching)."""
    NR = _m("twai_noretreat")
    live = [e for e in foes or () if _alive(e)]
    return [o for o in own or () if o["id"] != uid and _alive(o) and NR.touching(o, live)]


def block(here, q, foes, fight, skip, d, cav=True):
    """Why the way here -> q is not free (text), else None (rules a to d)."""
    CX = _m("twai_cavexit")
    for e in foes or ():
        if not _alive(e):
            continue
        if e["id"] in skip:
            if _near_way(here, q, e, CX.CX1_PAD_M, True):   # its body (CX1 pad), not a way along its side
                return "through %s" % e["id"]
            continue
        if _near_way(here, q, e, RX1_FOE_CLEAR_M):
            return "%s near the way" % e["id"]
    for o in fight or ():
        if _near_way(here, q, o, RX1_OWN_CLEAR_M):
            return "own %s fights there" % o["id"]
    if d:
        z = _m("twai_pikefront").crossed(d, here, q, cav)
        if z:
            return "the front of %s" % z
    return None


def _room(here, q, foes, skip):
    """Least bad measure: the smallest edge distance of an enemy (not in skip) to the middle or the end of the way."""
    mid = ((here[0] + q[0]) / 2.0, (here[1] + q[1]) / 2.0)
    r = INF
    for e in foes or ():
        if _alive(e) and e["id"] not in skip:
            r = min(r, min(_d(mid, _p(e)), _d(q, _p(e))) - _half(e))
    return r


def choose(here, foes, own, ref, length, uid, skip=(), rev=None, d=None, clamp=None, blockers=None, rev_why=None,
           cost=None):
    """The exit point: {"to", "kind" ("way in", "free", "least bad"), "off" (deg off ref), "why" (why the way in, else
    the straight way along ref, is out)} or None (no candidate). rev: the way in point (first candidate); rev_why: a
    reason given by the caller why the way in is out (CYC1). blockers: with them a way through no unit at all comes
    first among the free ones (CX1 keeps such a point). cost(q): among the free ones the lowest cost first instead of
    the smallest angle (general_escape: the distance to his own troops)."""
    skip = set(skip or ())
    fight = fighters(own, foes, uid)
    cands = [(tuple(rev), 0.0, True)] if rev is not None else []
    base = math.atan2(ref[1], ref[0])
    n = max(4, int(round(360.0 / RX1_STEP_DEG)))
    for k in range(n):
        a = base + 2.0 * math.pi * k / n
        v = (math.cos(a), math.sin(a))
        q = (here[0] + v[0] * length, here[1] + v[1] * length)
        if clamp is not None:
            q = tuple(clamp(q))
        if _d(here, q) < RX1_EDGE * length:
            continue
        cands.append(((float(q[0]), float(q[1])), _off(v, ref), False))
    CX = _m("twai_cavexit")
    bl = [b for b in blockers or () if b["id"] not in skip]
    free, bad, first = None, None, None
    for q, off, is_rev in cands:
        why = (rev_why if is_rev else None) or block(here, q, foes, fight, skip, d)
        hit = CX.first_block(here, q, bl) if (why is None and bl) else None
        if first is None:
            first = why or ("%s on the way (CX1)" % hit[1]["id"] if hit else "")
        if why is None:
            key = (0 if hit is not None else 1, -(cost(q) if cost else off))
            if free is None or key > free[0]:
                free = (key, q, off, "way in" if is_rev else "free")
        else:
            hard = why.startswith("the front") or why.startswith("through")
            key = (0 if hard else 1, _room(here, q, foes, skip))
            if bad is None or key > bad[0]:
                bad = (key, q, off, "least bad")
    best = free or bad
    if best is None:
        return None
    return {"to": best[1], "kind": best[3], "off": best[2], "why": first or None}


# ---------------------------------------------------------------- hooks

def _after_strike(tac, st, u, foes, skip, rev_why, length, cx):
    """F5 and GEN3: the exit after a flank or rear charge with a CYC1 approach record, else None."""
    CY = _m("twai_strikecycle")
    rec = CY._mem(tac)["a"].get(u["id"])
    if rec is None:
        return None
    here = _p(u)
    rev = CY.out_point(tac, u["id"], length, here, None, ())   # the raw way in point (no enemy check)
    if rev is None:
        return None
    ref = _norm((-rec[1][0], -rec[1][1])) or _norm((rev[0] - here[0], rev[1] - here[1]))
    if ref is None:
        return None
    CX = _m("twai_cavexit")
    return choose(here, foes, tac.own(st), ref, length, u["id"], skip, rev, _m("twai_pikefront")._data(st, tac),
                  lambda q: CX._clamp(tac, q), CX._blockers(st, u) if cx else None, rev_why)


def _line(tac, st, u, r, who):
    _say(tac, u["id"], who, st.get("tick") or 0, "RX1: %s %s way in out (%s): exit to (%.0f, %.0f), %.0f deg off the "
         "way in%s" % (u["id"], who, r["why"] or "?", r["to"][0], r["to"][1], r["off"],
                       ", least bad (no free way)" if r["kind"] == "least bad" else ", free way"))


def f5_exit(tac, st, u, foes, near, to):
    """F5 time or break pull out (twai_cavcycle._cav): (point, log text) after a flank or rear charge, else None (the
    old away_point). to: the CYC1 point (None: CYC1 found another enemy near the way in)."""
    if not RX1_ON or u is None:
        return None
    try:
        r = _after_strike(tac, st, u, foes, [e["id"] for e in near or ()], None if to is not None else CYC1_WHY,
                          RX1_OUT_M, True)
        if r is None:
            return None
        if r["kind"] == "way in":
            return r["to"], ", out the way it came"
        _line(tac, st, u, r, "F5")
        return r["to"], ", RX1: the way in is out (%s), %.0f deg off it" % (r["why"], r["off"])
    except Exception as ex:  # noqa: BLE001
        _say(tac, "err", "err", 0, "RX1: error (%s: %s)" % (type(ex).__name__, ex))
        return None


def gen3_exit(tac, st, g, foes, tid, to):
    """GEN3 back phase (twai_genrear._end, before CY.forget): the exit point after his strike, else to (the CYC1 point
    or None = back to his place)."""
    if not RX1_ON or g is None or st is None:
        return to
    try:
        CY = _m("twai_strikecycle")
        r = _after_strike(tac, st, g, foes or [], [tid], None if to is not None else CYC1_WHY, CY.CYC1_OUT_M, False)
        if r is None:
            return to
        if r["kind"] != "way in":
            _line(tac, st, g, r, "GEN3")
        return _m("twai_exitpoint").path_st(tac, st, g, r["to"], "GEN3", [tid])   # ARB7c: the shared way
    except Exception as ex:  # noqa: BLE001
        _say(tac, "err", "err", 0, "RX1: error (%s: %s)" % (type(ex).__name__, ex))
        return to


def hold_exit(ex, u, st, here, goal, d):
    """PIKE1 pa1 (executor side): instead of holding, the free point closest to the direction of the goal, kept
    RX1_HOLD_S while free and not reached; None = hold (off, no direction, no candidate)."""
    if not RX1_ON or u is None:
        return None
    try:
        now = (st or {}).get("tick") or 0
        units = (st or {}).get("units") or ()
        side = u.get("side") or "A"
        foes = [e for e in units if e.get("side") != side and e.get("visible") is not False and _alive(e)]
        own = [o for o in units if o.get("side") == side]
        here = (float(here[0]), float(here[1]))
        skip = {e["id"] for e in _m("twai_noretreat").touching(u, foes)}
        mem = ex.__dict__.setdefault("_rx1x", {})
        k = mem.get(u["id"])
        if k is not None and 0 <= now - k[1] < RX1_HOLD_S and _d(here, k[0]) > RX1_REACHED_M \
                and block(here, k[0], foes, fighters(own, foes, u["id"]), skip, d) is None:
            return k[0]
        ref = _norm((goal[0] - here[0], goal[1] - here[1]))
        if ref is None:
            return None
        r = choose(here, foes, own, ref, RX1_OUT_M, u["id"], skip, None, d)
        if r is None:
            return None
        mem[u["id"]] = (r["to"], now)
        return r["to"]
    except Exception:  # noqa: BLE001
        return None


def gen_escape(tac, st, g, on, p, foes):
    """Tactician.general_escape after G4.pull_point: p when its way is free and it brings him at most RX1_ESC_SLACK_M
    farther from his own troops (the nearest own unit not in melee, all own units when every one fights), else the free
    RX1 point nearest to them (at least GENERAL_ESC_M, as far as p) when it is nearer than p. No free point: p."""
    if not RX1_ON or g is None or p is None or _m("twai_exitpoint").live(tac, st):   # ARB7c live: shared point
        return p
    try:
        here = _p(g)
        own = [a for a in tac.own(st) if a["id"] != g["id"] and _alive(a)]
        live = [e for e in foes or () if _alive(e)]
        fight = fighters(own, live, g["id"])
        safe = [a for a in own if a not in fight] or own
        if not safe:
            return p

        def near(q):
            return min(_d(q, _p(a)) for a in safe)
        a0 = min(safe, key=lambda a: _d(here, _p(a)))
        ref = _norm((a0["x"] - here[0], a0["z"] - here[1]))
        if ref is None:
            return p
        skip = {e["id"] for e in on or ()}
        d = _m("twai_pikefront")._data(st, tac)
        why_p = block(here, p, live, fight, skip, d)
        if why_p is None and near(p) <= near(here) + RX1_ESC_SLACK_M:   # a run along them is no run away
            return p
        L = max(float(getattr(_m("twai_tactics"), "GENERAL_ESC_M", 30.0)), _d(here, p))
        CX = _m("twai_cavexit")
        r = choose(here, live, own, ref, L, g["id"], skip, None, d, lambda q: CX._clamp(tac, q), cost=near)
        if r is None or r["kind"] != "free" or (why_p is None and near(r["to"]) >= near(p)):
            return p
        _say(tac, g["id"], "esc", st.get("tick") or 0, "RX1: general %s escape point (%.0f, %.0f) %s: runs to "
             "(%.0f, %.0f) toward his own troops (%.0f m from them, was %.0f m)" % (
                 g["id"], p[0], p[1], "leads away from his own troops" if why_p is None else "is not free (%s)" % why_p,
                 r["to"][0], r["to"][1], near(r["to"]), near(here)))
        return r["to"]
    except Exception as ex:  # noqa: BLE001
        _say(tac, "err", "err", 0, "RX1: error (%s: %s)" % (type(ex).__name__, ex))
        return p
