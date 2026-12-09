"""twai_exitpoint.py - ARB7c (rebuild package 15, owner 04.12.2026: live): one exit point. Switch ARB7C_MODE.

Before ARB7c each exit family decided its own point: CX1 (exit_to: around units), RX1 (no pike or spear front, no own
fighters), Tactician.escape_point (away from the enemies, toward the own troops), GEN4 F6 pull_point (straight out of
pike reach), GE1 (behind an own foot unit), PK4 (back to PK1's hold spot), RW1 (the general's cover spot behind the own
line), R2 (hopeless missile riders to the map edge). ARB7c is one rule set for all of them:
  a. the way passes through no unit body (CX1 first_block, CX1_PAD_M beyond half its width),
  b. it never crosses an enemy pike or free spear front (PIKE1 crossed),
  c. it never passes an own unit that fights (RX1_OWN_CLEAR_M edge of the way).
A caller point that keeps the three rules is kept. Else the candidates of RX1 (choose: bearings every RX1_STEP_DEG,
RX1's rules a to d, a way through no unit first) at the caller's length; an end inside a pike or spear front zone or
next to an enemy ranks last. No free candidate: the caller point, unless it crosses a front and the least bad way
does not.
Three kinds:
- rider(): CX1's exit_to in live (F5 time and break outs, CYC1 way in through RX1 f5_exit, SR1, GN1, SPG1 fall back
  and the CX1 losing exit, F5T1 spear_exit as the caller point: a rider that leaves because own spears are near keeps
  heading toward them). CX1's episode keeps the point (one exit point per exit).
- escape(): Tactician.escape_point (the general's escape, withdraw escape legs). The point lies `length` away, free,
  nearest to his own troops not in melee (RX1 fix: never away from them), not inside a pike or spear front and not
  next to an enemy (GEN4 F6: out of their reach). GEN4 pull_point and RX1 gen_escape step aside. Kept EP_KEEP_S.
- path(): callers with a destination (GE1 behind the own foot, PK4 hold spot, RW1 endgame cover, R2 map edge leg,
  RX1 GEN3 back point). The destination stays; when its straight way breaks a rule, a free waypoint first (kept
  EP_KEEP_S while the straight way stays blocked).
RW1 withdraw itself is the game's withdraw order (WF1: any move order would end it): no Python point, unchanged.
Modes: "off" = exactly today; "shadow" = compute and log only ("ARB7c shadow:"), callers keep today's point; "live".
Field battles only (twai_arbclaim.field); sieges and st None keep today's code. Never raises (one "ARB7c error" line
per battle, the caller's point). Memory tac._arb7c. Executor side (PIKE1 hold_exit, DG1 repeats) unchanged (ZR2).
"""
import math
import sys

ARB7C_MODE = "live"       # owner 04.12.2026 (everything ON and live); "off" = today; "shadow" = log only
MODES = ("off", "shadow", "live")
EP_KEEP_S = 10            # as RX1_HOLD_S: a chosen escape point or waypoint is kept this long ...
EP_REACHED_M = 15.0       # ... until reached this close (as RX1_REACHED_M, CX1_REACHED_M)
EP_DEST_M = 20.0          # a kept waypoint belongs to the same destination while it moved at most this far
EP_PEN = 1000.0           # cost rank: an end inside a front zone or next to an enemy comes after every other free point
EP_AWAY_SLACK_M = 5.0     # chosen: a PK4 waypoint lies at most this much nearer to the pikes than the hold spot
EP_SAY_S = 10             # the same line for the same unit and caller at most this often
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _norm(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-6 else None


def mode():
    return ARB7C_MODE if ARB7C_MODE in MODES else "off"


def on(tac, st):
    """ARB7c runs: mode not "off", a state, a field battle."""
    if mode() == "off" or st is None or tac is None:
        return False
    if any(x.get("kind") == "ship" for x in st.get("units") or ()):   # no naval hooks (TARGET L16, L42)
        return False
    try:
        return bool(_mod("twai_arbclaim").field(tac))
    except Exception:  # noqa: BLE001
        return False


def live(tac, st):
    return mode() == "live" and on(tac, st)


def _mem(tac, now):
    m = tac.__dict__.get("_arb7c")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_arb7c"] = {"tick": None, "keep": {}, "said": {}, "n": {}, "err": False}
    m["tick"] = now
    return m


def _err(tac, e):
    m = tac.__dict__.get("_arb7c") or {}
    if not m.get("err"):
        m["err"] = True
        try:
            tac.log("ARB7c error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _say(tac, m, key, now, text):
    t = m["said"].get(key)
    if t is not None and 0 <= now - t < EP_SAY_S:
        return
    m["said"][key] = now
    tac.log(text)


def _count(m, src):
    m["n"][src] = m["n"].get(src, 0) + 1


def _ctx(tac, st, u):
    RX, PF, CX = _mod("twai_riderexit"), _mod("twai_pikefront"), _mod("twai_cavexit")
    side = u.get("side") or "A"
    units = st.get("units") or ()
    foes = [e for e in units if e.get("side") != side and e.get("visible") is not False and RX._alive(e)]
    own = [o for o in units if o.get("side") == side]
    return {"foes": foes, "own": own, "fight": RX.fighters(own, foes, u["id"]), "d": PF._data(st, tac),
            "cav": PF._cav(tac, u), "bl": CX._blockers(st, u)}


def way_bad(c, here, q, skip=()):
    """Why the straight way here -> q breaks a rule (a body crossed, a front crossed, an own fighter passed), else
    None. skip: units whose body does not count (the unit the mover hides behind, the enemy it leaves)."""
    CX, RX, PF = _mod("twai_cavexit"), _mod("twai_riderexit"), _mod("twai_pikefront")
    hit = CX.first_block(here, q, [b for b in c["bl"] if b["id"] not in skip])
    if hit is not None:
        return "through %s" % hit[1]["id"]
    for o in c["fight"]:
        if o["id"] not in skip and RX._near_way(here, q, o, RX.RX1_OWN_CLEAR_M):
            return "own %s fights there" % o["id"]
    z = PF.crossed(c["d"], here, q, c["cav"])
    if z:
        return "the front of %s" % z
    return None


def _in_front(c, q):
    """q lies inside an enemy pike or free spear front zone (rider width, the reach GEN4 F6 pulls out of)."""
    PF, d = _mod("twai_pikefront"), c["d"]
    if not d:
        return False
    for z in d["zones"] + d["spears"]:
        if PF._seg(q, q, z, -PF.PIKE1_BODY_M, PF._front_of(z, True), z["hw"] + PF.PIKE1_LAT_M):
            return True
    return False


def _pen(c, q, close_m=0.0):
    """Cost rank of an end point: inside a front zone, or within close_m (edge) of a live enemy."""
    RX = _mod("twai_riderexit")
    p = EP_PEN if _in_front(c, q) else 0.0
    if close_m > 0 and any(_d(q, _p(e)) - RX._half(e) < close_m for e in c["foes"]):
        p += EP_PEN
    return p


def _choose(tac, c, u, here, ref, length, skip, cost, blockers=True):
    RX, CX = _mod("twai_riderexit"), _mod("twai_cavexit")
    return RX.choose(here, c["foes"], c["own"], ref, length, u["id"], skip, None, c["d"],
                     lambda q: CX._clamp(tac, q), c["bl"] if blockers else None, cost=cost)


def _angle_cost(c, here, ref, extra=None):
    RX = _mod("twai_riderexit")

    def cost(q):
        v = _norm((q[0] - here[0], q[1] - here[1]))
        off = RX._off(v, ref) if v is not None else 180.0
        return off + _pen(c, q) + (extra(q) if extra else 0.0)
    return cost


def _resolve(tac, c, u, here, default, skip, length, ref, extra=None, cskip=None):
    """(point, why or None) for a caller point: kept when its way keeps the rules, else the free candidate nearest in
    angle to it (the caller point when none is free, unless it crosses a front and the least bad way does not).
    skip: bodies the caller way may pass; cskip: the enemies it leaves (RX1 choose, rule a)."""
    why = way_bad(c, here, default, skip)
    if why is None:
        return default, None
    r = _choose(tac, c, u, here, ref, length, skip if cskip is None else cskip, _angle_cost(c, here, ref, extra))
    if r is None:
        return default, why
    if r["kind"] == "least bad":
        PF = _mod("twai_pikefront")
        if not (why.startswith("the front") and not PF.crossed(c["d"], here, r["to"], c["cav"])):
            return default, why
    return (float(r["to"][0]), float(r["to"][1])), why


# ---------------------------------------------------------------- CX1 exit_to (riders in contact)

def rider(tac, st, u, foes, default, now, src, bl=None):
    """twai_cavexit.exit_to: (point, why text, hit) in live, None in "off" and "shadow" (exit_to goes on as today;
    shadow logs the shared point first). hit is None when the caller point was kept (no new CX1 line)."""
    if not on(tac, st) or u is None:
        return None
    try:
        m = _mem(tac, now)
        NR, CX = _mod("twai_noretreat"), _mod("twai_cavexit")
        here, c = _p(u), _ctx(tac, st, u)
        if bl is not None:
            c["bl"] = bl
        skip = [e["id"] for e in NR.touching(u, foes)]
        if default is not None:
            ref = _norm((default[0] - here[0], default[1] - here[1]))
            length = min(max(_d(here, default), CX.CX1_OUT_M / 2.0), CX.CX1_OUT_M)   # a far caller point: first leg
        else:
            ref, length = None, CX.CX1_OUT_M
        if ref is None:
            ref = CX._away(tac, st, u, foes, NR.touching(u, foes))
            if ref is None:
                try:
                    f = tac.axes()[0]
                    ref = (-f[0], -f[1])
                except Exception:  # noqa: BLE001
                    ref = (0.0, -1.0)
        if default is not None:
            to, why = _resolve(tac, c, u, here, (float(default[0]), float(default[1])), (), length, ref, None, skip)
            hit = why
        else:
            r = _choose(tac, c, u, here, ref, length, skip, _angle_cost(c, here, ref))
            to, why, hit = (r["to"] if r else None), "sampled", "sampled"
            if to is None:
                to, h2 = CX.sample(tac, st, u, foes, c["bl"])
        to = (float(to[0]), float(to[1]))
        if mode() == "shadow":
            if hit is not None:
                _say(tac, m, (u["id"], src, "sh"), now, "ARB7c shadow: %s exit for %s would go to (%.0f, %.0f) (%s)" % (
                    u["id"], src, to[0], to[1], why))
            return None
        _count(m, "rider")
        if hit is None:
            text = "%s way clear" % src
        elif why.startswith("through "):   # CX1's wording
            text = "%s way blocked by %s, ARB7c shared point" % (src, why[8:])
        else:
            text = "%s way: %s, ARB7c shared point" % (src, why)
        if hit is not None:   # a kept caller point is no new line
            kept = default is not None and to == (float(default[0]), float(default[1]))
            _say(tac, m, (u["id"], src), now, "ARB7c: %s exit for %s (%s): to (%.0f, %.0f), %s" % (
                u["id"], src, why, to[0], to[1], "no free way, the caller point kept" if kept else
                "around units, no front crossed"))
        return to, text, hit
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- Tactician.escape_point

def _foe_m(c, q):
    """Distance of q to the nearest live enemy centre."""
    return min([_d(q, _p(e)) for e in c["foes"]] or [INF])


def _esc_pick(tac, c, u, here, ref, length, skip, near, close):
    """The escape candidate ({"to", "kind"}) of RX1's bearings. In melee: toward his own troops (RX1_ESC_SLACK_M) and
    no front, own fighter or enemy body crossed first (out of melee: nothing hard crossed, then no nearer to the
    enemies); then a free way (RX1 rules a to d); then no end in a front zone or next to
    an enemy (GEN4 F6 reach); then the nearest to his own troops (without own troops: the smallest angle to ref)."""
    RX, CX, PF = _mod("twai_riderexit"), _mod("twai_cavexit"), _mod("twai_pikefront")
    n = max(4, int(round(360.0 / RX.RX1_STEP_DEG)))
    base = math.atan2(ref[1], ref[0])
    h0 = near(here) if near else None
    f0 = _foe_m(c, here)
    best = None
    for k in range(n):
        a = base + 2.0 * math.pi * k / n
        v = (math.cos(a), math.sin(a))
        q = CX._clamp(tac, (here[0] + v[0] * length, here[1] + v[1] * length))
        if _d(here, q) < RX.RX1_EDGE * length:
            continue
        soft = RX.block(here, q, c["foes"], c["fight"], skip, c["d"])
        hard = (soft or "").startswith(("through", "the front", "own ")) or bool(PF.crossed(c["d"], here, q, True))             or any(RX._near_way(here, q, o, RX.RX1_OWN_CLEAR_M) for o in c["fight"])
        toward = h0 is None or near(q) <= h0 + RX.RX1_ESC_SLACK_M
        last = (-(near(q) if near else RX._off(_norm((q[0] - here[0], q[1] - here[1])), ref))
                if soft is None else RX._room(here, q, c["foes"], skip))
        if skip:   # in melee (owner, RX1): toward his own troops first
            key = (1 if toward and not hard else 0, 1 if soft is None else 0, -_pen(c, q, close), last)
        else:   # a leg out of melee (withdraw escape leg): away from the enemies first (escape_point's weight)
            key = (0 if hard else 1, 1 if _foe_m(c, q) >= f0 else 0, 1 if soft is None else 0, -_pen(c, q, close), last)
        if best is None or key > best[0]:
            best = (key, q, "free" if soft is None else "least bad")
    return None if best is None else {"to": best[1], "kind": best[2]}


def escape(tac, st, u, length):
    """Tactician.escape_point in live: the shared escape point (see the head), None in "off", "shadow" (logs) or
    without a candidate (escape_point decides as today)."""
    if not on(tac, st) or u is None:
        return None
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        T, RX = _mod("twai_tactics"), _mod("twai_riderexit")
        here, c = _p(u), _ctx(tac, st, u)
        close = float(getattr(T, "GENERAL_ESC_CONTACT_M", 20.0))
        skip = [e["id"] for e in c["foes"] if _d(here, _p(e)) < close + RX._half(e)]
        own = [a for a in c["own"] if a["id"] != u["id"] and RX._alive(a)]
        safe = [a for a in own if a not in c["fight"]] or own
        k = m["keep"].get((u["id"], "ESC"))
        if k is not None and mode() == "live" and 0 <= now - k[1] < EP_KEEP_S and _d(here, k[0]) > EP_REACHED_M \
                and RX.block(here, k[0], c["foes"], c["fight"], skip, c["d"]) is None and _pen(c, k[0], close) == 0:
            _count(m, "escape")
            return k[0]
        near, ref = None, None
        if safe:
            def near(q):
                return min(_d(q, _p(a)) for a in safe)
            a0 = min(safe, key=lambda a: _d(here, _p(a)))
            ref = _norm((a0["x"] - here[0], a0["z"] - here[1]))
        if ref is None:
            near = None
            ref = _mod("twai_cavexit")._away(tac, st, u, c["foes"], [e for e in c["foes"] if e["id"] in skip])
            if ref is None:
                return None
        r = _esc_pick(tac, c, u, here, ref, float(length), skip, near, close)
        if r is None:
            return None
        to = (float(r["to"][0]), float(r["to"][1]))
        if mode() == "shadow":
            _say(tac, m, (u["id"], "ESC", "sh"), now, "ARB7c shadow: %s escape point would be (%.0f, %.0f) (%s)" % (
                u["id"], to[0], to[1], r["kind"]))
            return None
        m["keep"][(u["id"], "ESC")] = (to, now)
        _count(m, "escape")
        _say(tac, m, (u["id"], "ESC"), now, "ARB7c: %s escape point (%.0f, %.0f), %s way%s" % (
            u["id"], to[0], to[1], "free" if r["kind"] != "least bad" else "least bad",
            ", %.0f m from his own troops (was %.0f m)" % (near(to), near(here)) if near else ""))
        return to
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- callers with a destination

def path(tac, st, u, dest, now, src, skip=(), away=None):
    """The point to send u to now: dest when its straight way keeps the rules, else a free waypoint toward it (kept
    EP_KEEP_S while the straight way stays blocked). away: an enemy unit (PK4's pikes) the waypoint must not come
    closer to. Off, shadow (logs), siege, an error: dest."""
    if dest is None or u is None or not on(tac, st):
        return dest
    try:
        m = _mem(tac, now)
        here, c = _p(u), _ctx(tac, st, u)
        dest = (float(dest[0]), float(dest[1]))
        skip = set(skip or ())
        why = way_bad(c, here, dest, skip)
        key = (u["id"], src)
        if why is None:
            m["keep"].pop(key, None)
            return dest
        k = m["keep"].get(key)
        if k is not None and mode() == "live" and 0 <= now - k[1] < EP_KEEP_S and _d(k[2], dest) <= EP_DEST_M \
                and _d(here, k[0]) > EP_REACHED_M and way_bad(c, here, k[0], skip) is None:
            _count(m, src)
            return k[0]
        ref = _norm((dest[0] - here[0], dest[1] - here[1]))
        if ref is None:
            return dest
        extra = None
        if away is not None:   # PK4: a waypoint never closer to the pikes than the hold spot (no walk along the front)
            a0 = max(_d(here, _p(away)), _d(dest, _p(away)) - EP_AWAY_SLACK_M)

            def extra(q):
                return EP_PEN if _d(q, _p(away)) < a0 else 0.0
        length = max(_d(here, dest), 30.0)
        cskip = skip | {e["id"] for e in _mod("twai_noretreat").touching(u, c["foes"])}
        to, why2 = _resolve(tac, c, u, here, dest, skip, length, ref, extra, cskip)
        if to == dest:
            return dest
        if mode() == "shadow":
            _say(tac, m, (u["id"], src, "sh"), now, "ARB7c shadow: %s way for %s to (%.0f, %.0f) %s: would go via "
                 "(%.0f, %.0f)" % (u["id"], src, dest[0], dest[1], why, to[0], to[1]))
            return dest
        m["keep"][key] = (to, now, dest)
        _count(m, src)
        _say(tac, m, key, now, "ARB7c: %s way for %s to (%.0f, %.0f) %s: via (%.0f, %.0f) first" % (
            u["id"], src, dest[0], dest[1], why, to[0], to[1]))
        return to
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return dest


def path_st(tac, st, u, dest, src, skip=(), away=None):
    """path() with the tick of st (callers without now)."""
    return path(tac, st, u, dest, (st or {}).get("tick") or 0, src, skip, away)


def stats(tac):
    """Uses of the shared point per caller in this battle (tests, summary)."""
    return dict((tac.__dict__.get("_arb7c") or {}).get("n") or {})
