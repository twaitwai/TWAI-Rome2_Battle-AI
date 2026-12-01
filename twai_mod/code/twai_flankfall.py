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
This module imports twai_flankround, twai_flankrule and twai_patharound only inside the functions (twai_exec imports
twai_flankround at load time)."""
import math

FR2_ON = True             # FR2 (orchestrator 23.11., owner go for everything): blocked both ways, attack a bound enemy
FR2_MAX_M = 60.0          # guessed (orchestrator 23.11.): a candidate at most this far (centre to centre)
FR2_FRONT_M = 35.0        # guessed (orchestrator): the lane never passes this close in front of a free enemy foot unit
FR2_BLOCK_DEG = 90.0      # a pike or phalanx block only from more than this off its facing (twai_spearguard.PIKE_MIN_DEG)
FR2_SAY_S = 20            # the "no enemy" line at most this often per unit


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


def candidates(u, st, mates=()):
    """[(distance, enemy, own binder)] of the enemies FR2 may attack, nearest first."""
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
        b = binder(st, e, u, mates)
        if b is not None:
            out.append((d, e, b))
    out.sort(key=lambda x: x[0])
    return out


def keep(ex, u, m, t, st):
    """FR1 hook before the route pick: the latched FR2 attack while its enemy is still a candidate (no flip back to
    FR1's walk when a way round opens near the enemy, FR1_NEAR_FOE_M), else None (FR1 as usual)."""
    if not FR2_ON or not ((m or {}).get("fr2") or {}).get("eid"):
        return None
    return blocked(ex, u, m, t, st, latched=True)


def blocked(ex, u, m, t, st, latched=False):
    """FR1 hook (both ways round t blocked): an attack order on a bound enemy, or None (FR1's halt stands)."""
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
        cand = candidates(u, st, mates)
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
            if mem.get("said") is None or now - mem["said"] >= FR2_SAY_S:
                mem["said"] = now
                FR._say("FR2: %s both ways round %s blocked: no reachable enemy in melee with own units, holds" % (
                    uid, t["id"]))
            return None
        _d0, e, own = pick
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
