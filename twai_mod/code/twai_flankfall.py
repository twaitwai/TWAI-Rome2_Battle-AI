"""twai_flankfall.py - FR2 (orchestrator 23.11., game test 20261123_014110): FR1 blocked both ways, attack a bound enemy.

FR1 (twai_flankround.order) left A1.7 idle 28 times with "both ways round the phalanx E1.7 blocked". FR2 gives such a
unit work: when both ways round are blocked and the target block is bound in melee with own units (R-FL1:
twai_flankrule.bound), the unit attacks the nearest enemy that is in melee with an own unit (FL.bound, the mover's
group mates only in contact) and that it reaches without its lane crossing an own unit's body.
- Candidates: living, not routing, visible enemy land units on the same level (FL._alt_ok) within FR2_MAX_M, bound,
  PA.may_engage (no pike or spear front charge, SW1 waits), and no pike or phalanx block (FR._block) seen from its
  front sector (FR2_BLOCK_DEG off its facing or less: that would be the frontal attack FR1 refuses; the target itself
  is excluded this way while the unit stands in front of it).
- Free fronts (orchestrator 23.11.): no candidate whose straight lane passes within FR2_FRONT_M (plus its half width)
  in front of a free (not bound) enemy foot unit (kind inf or other: melee foot, pike, spear and hoplite blocks).
- Lane: from the mover to the candidate, cut FL.FL1_BOUND_M short of it (the own unit fighting it stands there); an own
  unit (not the mover) blocks when its centre lies on that leg within its half width plus the mover's half width.
- Latch: the chosen enemy is kept while it stays a candidate (no ping-pong between two bound enemies), else the
  nearest one is taken. keep (4 more hook lines before FR1's route pick) goes on with the latched attack even when a
  way round opens near the enemy (FR1_NEAR_FOE_M), so the unit does not turn away just before contact.
- Not for line 1 members while the line is closed (LH1, st["lh1_line"]): FR2 does nothing for them.
- No candidate: None (FR1's halt stands), with one log line per FR2_SAY_S.
Order: ("attack", <E>, Executor.attack_mode). Log (through FR1's lines, flushed by FR.publish) once per new enemy:
"FR2: <unit> both ways round blocked: attacks <E> (in melee with <own>)". Hooks in twai_flankround.order: keep before the
route pick (4 lines), blocked where both ways are blocked, before the halt (4 lines).
Switch FR2_ON (False: FR1 exactly as before). Never raises (None on errors).
Fix 05.12. (game test 20261205_130221, switch FR2W_ON): A1.7 was sent to relieve pike A1.2 (in melee with E1.2, E1.3,
E1.5) but stood 100 m behind for 100 s: FR1's halt froze it where it stood and every enemy was beyond FR2_MAX_M from
it. Now, with no candidate, a mover farther than FR2_MAX_M from the friend (the own unit binding t) walks up to MX1's
post behind the friend (twai_line2help.MX1_BACK_M, seen from its enemies; through PA.via) and looks again every tick;
not when the mover stands on the enemy side of the fight or the walk passes a free enemy front. Candidates that fight
the friend come first, then the ones seen from their flank or rear, then the nearest. New filter (block_front): no
candidate behind a nearer pike or phalanx block whose front the lane crosses (from the post the lane to E1.5 crossed
the phalanx E1.3). FR2W_ON False: FR2 as on 23.11.
This module imports twai_flankround, twai_flankrule and twai_patharound only inside the functions (twai_exec imports
twai_flankround at load time)."""
import math

FR2_ON = True             # FR2 (orchestrator 23.11., owner go for everything): blocked both ways, attack a bound enemy
FR2_MAX_M = 60.0          # guessed (orchestrator 23.11.): a candidate at most this far (centre to centre)
FR2_FRONT_M = 35.0        # guessed (orchestrator): the lane never passes this close in front of a free enemy foot unit
FR2_BLOCK_DEG = 90.0      # a pike or phalanx block only from more than this off its facing (twai_spearguard.PIKE_MIN_DEG)
FR2_SAY_S = 20            # the "no enemy" line at most this often per unit
FR2W_ON = True            # fix 05.12. (game test 20261205_130221): out of reach of the fight, walk up behind the friend
FR2_POST_NEAR_M = 10.0    # chosen: the walk up ends this close to the post behind the friend


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _alive(e):
    return e is not None and e.get("men", 0) > 0 and not e.get("routing")


def _own(u, st):
    return [a for a in st.get("units") or () if a.get("side") == u.get("side") and a["id"] != u["id"]
            and a.get("kind") != "ship" and _alive(a)]


def binder(st, e, u, mates=()):
    """The nearest own unit (not u) that binds e (FL rules: FL1_BOUND_M, a mate only within FL1_MATE_M), or None."""
    import twai_flankrule as FL
    best = None
    for a in _own(u, st):
        lim = FL.FL1_MATE_M if a["id"] in mates else FL.FL1_BOUND_M
        d = _d(a, e)
        if d < lim and FL._alt_ok(a, e) and (best is None or d < best[0]):
            best = (d, a)
    return best[1]["id"] if best else None


def lane_blocker(u, e, st):
    """The first own unit whose body the lane u -> e crosses (cut FL1_BOUND_M short of e), or None."""
    import twai_flankrule as FL
    import twai_patharound as PA
    L = _d(u, e)
    top = L - FL.FL1_BOUND_M
    if L < 1e-6 or top <= 0:
        return None
    v = ((e["x"] - u["x"]) / L, (e["z"] - u["z"]) / L)
    hu = PA.half_width(u)
    best = None
    for a in _own(u, st):
        q = (a["x"] - u["x"], a["z"] - u["z"])
        s, lat = q[0] * v[0] + q[1] * v[1], abs(q[0] * v[1] - q[1] * v[0])
        if 0.0 < s < top and lat < PA.half_width(a) + hu and (best is None or s < best[0]):
            best = (s, a)
    return best[1]["id"] if best else None


def free_front(u, e, st, mates=()):
    """The first free enemy foot unit (not e, not bound: FL.bound) whose front the lane u -> e passes within its half
    width plus FR2_FRONT_M (the nearest lane point in its front half; no bearing: counted), or None."""
    import twai_flankrule as FL
    import twai_patharound as PA
    a, b = (u["x"], u["z"]), (e["x"], e["z"])
    ab = (b[0] - a[0], b[1] - a[1])
    n = ab[0] ** 2 + ab[1] ** 2
    for x in st.get("units") or ():
        if x.get("side") == u.get("side") or x["id"] == e["id"] or x.get("kind") not in ("inf", "other")                 or not _alive(x) or x.get("visible") is False or not FL._alt_ok(u, x) or FL.bound(st, x, u, mates):
            continue
        k = 0.0 if n < 1e-9 else max(0.0, min(1.0, ((x["x"] - a[0]) * ab[0] + (x["z"] - a[1]) * ab[1]) / n))
        c = (a[0] + k * ab[0], a[1] + k * ab[1])
        if math.hypot(c[0] - x["x"], c[1] - x["z"]) > PA.half_width(x) + FR2_FRONT_M:
            continue
        if x.get("bearing") is not None:
            r = math.radians(x["bearing"])
            if (c[0] - x["x"]) * math.sin(r) + (c[1] - x["z"]) * math.cos(r) <= 0:
                continue   # behind its front line
        return x["id"]
    return None


def block_front(u, e, st):
    """Fix 05.12.: the first pike or phalanx block (not e, nearer to u than e) whose centre lies within its half width
    plus u's half width of the lane u -> e and that sees u from its front (FR2_BLOCK_DEG), or None. From the post behind
    the friend the lane to an enemy beyond a fighting block crosses that block's front (FR1 refuses that attack)."""
    import twai_flankrule as FL
    import twai_flankround as FR
    import twai_patharound as PA
    de = _d(u, e)
    for x in st.get("units") or ():
        if (x.get("side") == u.get("side") or x["id"] == e["id"] or x.get("kind") == "ship" or not _alive(x)
                or not FR._block(x, st) or _d(u, x) >= de or not FL._alt_ok(u, x)):
            continue
        lat = FR._seg_dist((x["x"], x["z"]), (u["x"], u["z"]), (e["x"], e["z"]))
        if lat < PA.half_width(x) + PA.half_width(u) and abs(FR.angle(x, u, st)) <= FR2_BLOCK_DEG:
            return x["id"]
    return None


def _rank(u, e, d, st, friend):
    """Sort key (fix 05.12.): an enemy in melee with the friend first, then one seen from its flank or rear, then d."""
    import twai_flankrule as FL
    import twai_flankround as FR
    mine = friend is not None and _d(friend, e) < FL.FL1_BOUND_M and FL._alt_ok(friend, e)
    try:
        side = abs(FR.angle(e, u, st)) > FR2_BLOCK_DEG
    except Exception:  # noqa
        side = False
    return (0 if mine else 1, 0 if side else 1, d)


def candidates(u, st, mates=(), friend=None):
    """[(distance, enemy, own binder)] of the enemies FR2 may attack, nearest first (fix 05.12., FR2W_ON and a friend
    given: the friend's enemies first, then flank or rear, then the nearest)."""
    import twai_flankrule as FL
    import twai_flankround as FR
    import twai_patharound as PA
    out = []
    for e in st.get("units") or ():
        if e.get("side") == u.get("side") or e.get("kind") == "ship" or not _alive(e) or e.get("visible") is False:
            continue
        d = _d(u, e)
        if d > FR2_MAX_M or not FL._alt_ok(u, e) or not FL.bound(st, e, u, mates):
            continue
        if FR._block(e, st) and abs(FR.angle(e, u, st)) <= FR2_BLOCK_DEG:
            continue   # the front of a pike or phalanx block: FR1 refuses that attack
        if not PA.may_engage(u, e, st) or lane_blocker(u, e, st) is not None                 or free_front(u, e, st, mates) is not None:
            continue
        if FR2W_ON and block_front(u, e, st) is not None:
            continue   # fix 05.12.: the lane crosses the front of a pike or phalanx block
        b = binder(st, e, u, mates)
        if b is not None:
            out.append((d, e, b))
    if FR2W_ON and friend is not None:
        out.sort(key=lambda x: _rank(u, x[1], x[0], st, friend))
    else:
        out.sort(key=lambda x: x[0])
    return out


def _back_m():
    try:
        import twai_line2help as MX   # MX1: idle line 2 waits this far behind a fighting line 1 unit
        return float(MX.MX1_BACK_M)
    except Exception:  # noqa
        return 25.0


def post(st, f, u):
    """(post, fight centre): MX1_BACK_M behind the friend f, away from the centre of the enemies within FL1_BOUND_M
    of it (none: toward the mover u)."""
    import twai_flankrule as FL
    es = [e for e in st.get("units") or () if e.get("side") not in (None, f.get("side")) and e.get("kind") != "ship"
          and _alive(e) and e.get("visible") is not False and _d(f, e) < FL.FL1_BOUND_M and FL._alt_ok(f, e)]
    c = (sum(e["x"] for e in es) / len(es), sum(e["z"] for e in es) / len(es)) if es else (f["x"], f["z"])
    dx, dz = f["x"] - c[0], f["z"] - c[1]
    n = math.hypot(dx, dz)
    if n < 1.0:
        dx, dz = u["x"] - f["x"], u["z"] - f["z"]
        n = max(1e-6, math.hypot(dx, dz))
    k = _back_m() / n
    return (f["x"] + dx * k, f["z"] + dz * k), c


def walk_up(ex, u, m, t, st, f, mates, mem, foes=None, gait=None):
    """Fix 05.12.: no candidate. The mover farther than FR2_MAX_M from the friend f (the own unit binding t; or already
    walking up to it) walks to the post behind f: an order (PA.via round blocks, else a move), or None (FR1's halt
    stands: near the post, mover on the enemy side of the fight, the walk passes a free enemy front)."""
    if f is None:
        mem["walk"] = None
        return None
    p, c = post(st, f, u)
    dp = math.hypot(p[0] - u["x"], p[1] - u["z"])
    if dp <= FR2_POST_NEAR_M or (mem.get("walk") != f["id"] and _d(u, f) <= FR2_MAX_M) \
            or dp >= math.hypot(c[0] - u["x"], c[1] - u["z"]) \
            or free_front(u, {"id": None, "x": p[0], "z": p[1]}, st, mates) is not None:
        mem["walk"] = None
        return None
    g = (m or {}).get("group") or {}
    gait = gait or ("run" if g.get("run") else "walk")
    o = None
    if foes is not None:
        import twai_patharound as PA
        o = PA.via(ex, u, m, p, t, foes, st, gait)
    import twai_flankround as FR
    o = o or ("move", p[0], p[1], gait, FR._bearing(p, (t["x"], t["z"])))
    uid = u["id"]
    if mem.get("walk") != f["id"]:
        mem["walk"] = f["id"]
        FR._say("FR2: %s both ways round %s blocked, no reachable enemy within %.0f m: walks up behind %s (%.0f m "
                "to the post %.0f m behind it)" % (uid, t["id"], FR2_MAX_M, f["id"], dp, _back_m()))
    try:
        ex.status[uid] = "FR2: both ways round %s blocked, walks up behind %s" % (t["id"], f["id"])
    except Exception:  # noqa
        pass
    return o


def keep(ex, u, m, t, st):
    """FR1 hook before the route pick: the latched FR2 attack while its enemy is still a candidate (no flip back to
    FR1's walk when a way round opens near the enemy, FR1_NEAR_FOE_M), else None (FR1 as usual)."""
    if not FR2_ON or not ((m or {}).get("fr2") or {}).get("eid"):
        return None
    return blocked(ex, u, m, t, st, latched=True)


def blocked(ex, u, m, t, st, latched=False, foes=None, gait=None):
    """FR1 hook (both ways round t blocked): an attack order on a bound enemy, a walk up behind the friend (fix 05.12.),
    or None (FR1's halt stands). foes and gait: the executor's (PA.via round blocks on the walk up)."""
    try:
        if not FR2_ON or u["id"] in (st.get("lh1_line") or ()):
            return None   # LH1: a line 1 member of the closed line is not sent sideways
        import twai_flankrule as FL
        import twai_flankround as FR
        g = (m or {}).get("group") or {}
        mates = set(g.get("units") or ())
        if not FL.bound(st, t, u, mates):
            return None
        mem = m.setdefault("fr2", {})
        now = st.get("tick") or 0
        f = (st.get("by_id") or {}).get(binder(st, t, u, mates)) if FR2W_ON else None   # fix 05.12.: the friend
        cand = candidates(u, st, mates, friend=f)
        pick = next((c for c in cand if c[1]["id"] == mem.get("eid")), None)
        if latched:
            if pick is None:
                mem["eid"] = None   # the latched enemy is no candidate any more: FR1 decides again
                return None
        else:
            pick = pick or (cand[0] if cand else None)
        uid = u["id"]
        if pick is None:
            mem["eid"] = None
            o = walk_up(ex, u, m, t, st, f, mates, mem, foes, gait) if FR2W_ON else None
            if o is not None:
                return o
            if mem.get("said") is None or now - mem["said"] >= FR2_SAY_S:
                mem["said"] = now
                FR._say("FR2: %s both ways round %s blocked: no reachable enemy in melee with own units, holds" % (
                    uid, t["id"]))
            return None
        _d0, e, own = pick
        mem.pop("walk", None)
        if mem.get("eid") != e["id"]:
            mem["eid"] = e["id"]
            FR._say("FR2: %s both ways round blocked: attacks %s (in melee with %s)" % (uid, e["id"], own))
        try:
            ex.status[uid] = "FR2: both ways round %s blocked, attacks %s (in melee with %s)" % (t["id"], e["id"], own)
        except Exception:  # noqa
            pass
        try:
            mode = ex.attack_mode(u, g)
        except Exception:  # noqa
            mode = None
        return ("attack", e["id"], mode)
    except Exception:  # noqa
        return None
